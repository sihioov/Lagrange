//! Migration contract tests for 0073 (source evidence), 0074 (owner-registered
//! equity daily publications), 0075 (typed waiting_reason + daily clock), and
//! 0076 (settled T-1 session cap + overlap-changed isolation).
//!
//! Covers clean empty rollbacks, SQLSTATE 55000 evidence-preserving rollback
//! refusals on unscoped migration connections, role grants, RLS tenant
//! isolation, `owner_equity_daily_publications_guard` window/immutability/T-1
//! enforcement, and `0076` overlap-isolation contracts.

use super::{MIGRATOR, create_contract_db, drop_contract_db, require_db_url, role_pool};
use serde_json::json;
use sqlx::postgres::PgPool;
use sqlx::types::Uuid;
use std::error::Error;

const DOWN_0073: &str =
    include_str!("../../../../migrations/0073_owner_equity_signal_source_evidence.down.sql");
const DOWN_0074: &str =
    include_str!("../../../../migrations/0074_owner_equity_daily_publications.down.sql");
const DOWN_0075: &str =
    include_str!("../../../../migrations/0075_owner_equity_daily_waiting_reason.down.sql");
const DOWN_0076: &str =
    include_str!("../../../../migrations/0076_owner_equity_v2_settled_t1_and_isolation.down.sql");

const CODE_COMMIT: &str = "0123456789abcdef0123456789abcdef01234567";
const ENTITLEMENT_REFERENCE: &str = "krx-2026-01";

async fn set_daily_now(owner: &PgPool, iso_timestamp: &str) -> Result<(), Box<dyn Error>> {
    sqlx::raw_sql(sqlx::AssertSqlSafe(format!(
        "CREATE OR REPLACE FUNCTION public.owner_equity_daily_now() \
         RETURNS timestamptz \
         LANGUAGE sql \
         VOLATILE \
         SECURITY DEFINER \
         SET search_path = pg_catalog, pg_temp \
         AS $owner_equity_daily_now$ \
             SELECT '{iso_timestamp}'::timestamptz \
         $owner_equity_daily_now$;"
    )))
    .execute(owner)
    .await?;
    Ok(())
}

async fn seed_owner_and_entitlement(owner: &PgPool, tag: &str) -> Result<Uuid, Box<dyn Error>> {
    sqlx::query(
        "INSERT INTO public.roles (id, description)
         VALUES ('owner', 'Owner'), ('member', 'Member')
         ON CONFLICT (id) DO NOTHING",
    )
    .execute(owner)
    .await?;

    let user_id = Uuid::new_v4();
    sqlx::query(
        "INSERT INTO public.users (id, issuer, subject, email)
         VALUES ($1, 'daily-0074-contract', $2, $3)",
    )
    .bind(user_id)
    .bind(tag)
    .bind(format!("daily-0074-{tag}@lagrange.test"))
    .execute(owner)
    .await?;

    sqlx::query(
        "INSERT INTO public.user_roles (user_id, role_id, granted_by)
         VALUES ($1, 'owner', $1)",
    )
    .bind(user_id)
    .execute(owner)
    .await?;

    sqlx::query(
        "INSERT INTO public.data_entitlements (
             id, contract_document_sha256, contract_reference, status,
             covered_datasets, covered_uses, effective_from, effective_until, managed_by
         ) VALUES (
             gen_random_uuid(), $1, $2, 'ACTIVE',
             '[\"krx_eod_bars\"]'::jsonb,
             '[\"dataset\",\"factor\",\"recommendation\"]'::jsonb,
             DATE '2026-01-01', DATE '2026-12-31', $3
         )",
    )
    .bind("d".repeat(64))
    .bind(ENTITLEMENT_REFERENCE)
    .bind(user_id)
    .execute(owner)
    .await?;

    Ok(user_id)
}

async fn enable_daily_as_app(
    app: &PgPool,
    owner_user_id: Uuid,
    enabled: bool,
    key: &str,
) -> Result<bool, Box<dyn Error>> {
    let mut tx = app.begin().await?;
    sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
        .bind(owner_user_id.to_string())
        .execute(&mut *tx)
        .await?;
    let effective: bool =
        sqlx::query_scalar("SELECT public.set_owner_equity_daily_enabled($1, $2)")
            .bind(enabled)
            .bind(key)
            .fetch_one(&mut *tx)
            .await?;
    tx.commit().await?;
    Ok(effective)
}

async fn seed_krx_trading_sessions(
    owner: &PgPool,
    sessions: &[&str],
) -> Result<(), Box<dyn Error>> {
    let sha = "c".repeat(64);
    for session_date in sessions {
        sqlx::query(
            "INSERT INTO public.trading_calendars (
                 exchange, session_date, session_type, timezone,
                 source, source_version, source_batch_id, content_sha256, retrieved_at
             ) VALUES (
                 'KRX', $1::text::date, 'TRADING', 'Asia/Seoul',
                 'kis', 'kis-chk-holiday-v1:schema-1',
                 gen_random_uuid(), $2, now()
             )
             ON CONFLICT (exchange, session_date) DO NOTHING",
        )
        .bind(session_date)
        .bind(sha.as_str())
        .execute(owner)
        .await?;
    }
    Ok(())
}

async fn seed_ready_membership(
    app: &PgPool,
    worker: &PgPool,
    owner_user_id: Uuid,
    instrument_id: &str,
    last_session: &str,
) -> Result<(Uuid, Uuid), Box<dyn Error>> {
    let membership_id = Uuid::new_v4();
    let generation_id = Uuid::new_v4();
    let entitlement_sha256 = format!("sha256:{}", "d".repeat(64));
    let raw_sha256 = format!("sha256:{}", "1".repeat(64));
    let artifact_sha256 = format!("sha256:{}", "2".repeat(64));

    let mut app_tx = app.begin().await?;
    sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
        .bind(owner_user_id.to_string())
        .execute(&mut *app_tx)
        .await?;
    sqlx::query(
        "INSERT INTO public.owner_equity_memberships (
             id, owner_user_id, instrument_id, transition_actor_user_id,
             transition_code_commit, transition_entitlement_sha256
         ) VALUES ($1, $2, $3, $2, $4, $5)",
    )
    .bind(membership_id)
    .bind(owner_user_id)
    .bind(instrument_id)
    .bind(CODE_COMMIT)
    .bind(entitlement_sha256.as_str())
    .execute(&mut *app_tx)
    .await?;
    app_tx.commit().await?;

    let mut wtx = worker.begin().await?;
    for (from_state, to_state) in [
        ("REQUESTED", "VALIDATING"),
        ("VALIDATING", "BACKFILLING"),
        ("BACKFILLING", "MATERIALIZING"),
    ] {
        sqlx::query(
            "UPDATE public.owner_equity_memberships
                SET state = $4, transition_actor_user_id = $2,
                    transition_code_commit = $5,
                    transition_entitlement_sha256 = $6,
                    updated_at = now()
              WHERE id = $1 AND owner_user_id = $2 AND state = $3",
        )
        .bind(membership_id)
        .bind(owner_user_id)
        .bind(from_state)
        .bind(to_state)
        .bind(CODE_COMMIT)
        .bind(entitlement_sha256.as_str())
        .execute(&mut *wtx)
        .await?;
    }

    sqlx::query(
        "INSERT INTO public.owner_equity_instrument_generations (
             id, membership_id, owner_user_id, instrument_id, generation,
             target_observed_sessions, minimum_observed_sessions, observed_sessions,
             first_session, last_session
         ) VALUES ($1, $2, $3, $4, 1, 261, 121, 121, DATE '2026-01-02', $5::text::date)",
    )
    .bind(generation_id)
    .bind(membership_id)
    .bind(owner_user_id)
    .bind(instrument_id)
    .bind(last_session)
    .execute(&mut *wtx)
    .await?;

    sqlx::query(
        "INSERT INTO public.owner_equity_generation_admissions (
             generation_id, owner_user_id, membership_id, instrument_id, generation,
             raw_manifest_sha256, artifact_manifest_sha256, entitlement_sha256,
             capture_code_commit, materializer_code_commit
         ) VALUES ($1, $2, $3, $4, 1, $5, $6, $7, $8, $8)",
    )
    .bind(generation_id)
    .bind(owner_user_id)
    .bind(membership_id)
    .bind(instrument_id)
    .bind(raw_sha256)
    .bind(artifact_sha256)
    .bind(entitlement_sha256.as_str())
    .bind(CODE_COMMIT)
    .execute(&mut *wtx)
    .await?;

    sqlx::query(
        "UPDATE public.owner_equity_memberships
            SET state = 'READY', transition_actor_user_id = $2,
                transition_code_commit = $3,
                transition_entitlement_sha256 = $4,
                updated_at = now()
          WHERE id = $1 AND owner_user_id = $2 AND state = 'MATERIALIZING'",
    )
    .bind(membership_id)
    .bind(owner_user_id)
    .bind(CODE_COMMIT)
    .bind(entitlement_sha256.as_str())
    .execute(&mut *wtx)
    .await?;
    wtx.commit().await?;

    Ok((membership_id, generation_id))
}

struct SeededSnapshot {
    membership_id: Uuid,
    generation_id: Uuid,
    snapshot_id: Uuid,
    universe_sha256: String,
    items_json: String,
}

async fn seed_ready_snapshot(
    app: &PgPool,
    worker: &PgPool,
    owner_user_id: Uuid,
    session_date: &str,
    factor_version: Option<&str>,
    display_name: Option<&str>,
) -> Result<SeededSnapshot, Box<dyn Error>> {
    let membership_id = Uuid::new_v4();
    let generation_id = Uuid::new_v4();
    let snapshot_id = Uuid::new_v4();
    let entitlement_sha256 = format!("sha256:{}", "d".repeat(64));
    let raw_sha256 = format!("sha256:{}", "1".repeat(64));
    let artifact_sha256 = format!("sha256:{}", "2".repeat(64));
    let instrument_id = "005930.KRX";

    let mut app_tx = app.begin().await?;
    sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
        .bind(owner_user_id.to_string())
        .execute(&mut *app_tx)
        .await?;
    sqlx::query(
        "INSERT INTO public.owner_equity_memberships (
             id, owner_user_id, instrument_id, transition_actor_user_id,
             transition_code_commit, transition_entitlement_sha256
         ) VALUES ($1, $2, $3, $2, $4, $5)",
    )
    .bind(membership_id)
    .bind(owner_user_id)
    .bind(instrument_id)
    .bind(CODE_COMMIT)
    .bind(entitlement_sha256.as_str())
    .execute(&mut *app_tx)
    .await?;
    app_tx.commit().await?;

    let mut wtx = worker.begin().await?;
    for (from_state, to_state) in [
        ("REQUESTED", "VALIDATING"),
        ("VALIDATING", "BACKFILLING"),
        ("BACKFILLING", "MATERIALIZING"),
    ] {
        sqlx::query(
            "UPDATE public.owner_equity_memberships
                SET state = $4, transition_actor_user_id = $2,
                    transition_code_commit = $5,
                    transition_entitlement_sha256 = $6,
                    updated_at = now()
              WHERE id = $1 AND owner_user_id = $2 AND state = $3",
        )
        .bind(membership_id)
        .bind(owner_user_id)
        .bind(from_state)
        .bind(to_state)
        .bind(CODE_COMMIT)
        .bind(entitlement_sha256.as_str())
        .execute(&mut *wtx)
        .await?;
    }

    sqlx::query(
        "INSERT INTO public.owner_equity_instrument_generations (
             id, membership_id, owner_user_id, instrument_id, generation,
             target_observed_sessions, minimum_observed_sessions, observed_sessions,
             first_session, last_session
         ) VALUES ($1, $2, $3, $4, 1, 261, 121, 121, DATE '2026-08-18', $5::text::date)",
    )
    .bind(generation_id)
    .bind(membership_id)
    .bind(owner_user_id)
    .bind(instrument_id)
    .bind(session_date)
    .execute(&mut *wtx)
    .await?;

    sqlx::query(
        "INSERT INTO public.owner_equity_generation_admissions (
             generation_id, owner_user_id, membership_id, instrument_id, generation,
             raw_manifest_sha256, artifact_manifest_sha256, entitlement_sha256,
             capture_code_commit, materializer_code_commit
         ) VALUES ($1, $2, $3, $4, 1, $5, $6, $7, $8, $8)",
    )
    .bind(generation_id)
    .bind(owner_user_id)
    .bind(membership_id)
    .bind(instrument_id)
    .bind(raw_sha256)
    .bind(artifact_sha256)
    .bind(entitlement_sha256.as_str())
    .bind(CODE_COMMIT)
    .execute(&mut *wtx)
    .await?;

    sqlx::query(
        "UPDATE public.owner_equity_memberships
            SET state = 'READY', transition_actor_user_id = $2,
                transition_code_commit = $3,
                transition_entitlement_sha256 = $4,
                updated_at = now()
          WHERE id = $1 AND owner_user_id = $2 AND state = 'MATERIALIZING'",
    )
    .bind(membership_id)
    .bind(owner_user_id)
    .bind(CODE_COMMIT)
    .bind(entitlement_sha256.as_str())
    .execute(&mut *wtx)
    .await?;

    let universe_sha256: String = sqlx::query_scalar(
        "SELECT 'sha256:' || pg_catalog.encode(
             pg_catalog.sha256(pg_catalog.convert_to($1, 'UTF8')), 'hex'
         )",
    )
    .bind(instrument_id)
    .fetch_one(&mut *wtx)
    .await?;

    sqlx::query(
        "INSERT INTO public.owner_equity_signal_snapshots (
             id, owner_user_id, as_of_session, universe_sha256,
             row_count, signal_code_commit, factor_version
         ) VALUES ($1, $2, $3::text::date, $4, 1, $5, $6)",
    )
    .bind(snapshot_id)
    .bind(owner_user_id)
    .bind(session_date)
    .bind(universe_sha256.as_str())
    .bind(CODE_COMMIT)
    .bind(factor_version)
    .execute(&mut *wtx)
    .await?;

    let source_pins = json!({
        "entitlement_reference": ENTITLEMENT_REFERENCE,
        "entitlement_sha256": entitlement_sha256,
    });
    let signals_json = json!({
        "condition": "Bullish",
        "return_20": 0.08,
        "sma_20": 105.0,
        "sma_60": 100.0,
        "volatility_120": 0.22,
        "source_pins": source_pins,
    });
    sqlx::query(
        "INSERT INTO public.owner_equity_signal_snapshot_rows (
             snapshot_id, owner_user_id, instrument_id, membership_id,
             generation_id, generation, rank, signals_json, display_name
         ) VALUES ($1, $2, $3, $4, $5, 1, 1, $6::text::jsonb, $7)",
    )
    .bind(snapshot_id)
    .bind(owner_user_id)
    .bind(instrument_id)
    .bind(membership_id)
    .bind(generation_id)
    .bind(signals_json.to_string())
    .bind(display_name)
    .execute(&mut *wtx)
    .await?;

    sqlx::query(
        "UPDATE public.owner_equity_signal_snapshots
            SET published_at = now()
          WHERE id = $1 AND owner_user_id = $2 AND published_at IS NULL",
    )
    .bind(snapshot_id)
    .bind(owner_user_id)
    .execute(&mut *wtx)
    .await?;
    wtx.commit().await?;

    let items = json!([{
        "instrument_id": instrument_id,
        "display_name": display_name,
        "rank": 1,
        "condition": "Bullish",
        "reason": "SELECTED",
        "recommendation_order": 1,
        "target_weight_bps": 2000,
        "return_20": 0.08,
        "sma_20": 105.0,
        "sma_60": 100.0,
        "volatility_120": 0.22,
        "membership_id": membership_id,
        "generation_id": generation_id,
        "generation": 1,
        "source": source_pins,
    }]);

    Ok(SeededSnapshot {
        membership_id,
        generation_id,
        snapshot_id,
        universe_sha256,
        items_json: items.to_string(),
    })
}

fn assert_sqlstate(result: Result<sqlx::postgres::PgQueryResult, sqlx::Error>, expected: &str) {
    let err = result.expect_err("statement must fail");
    let actual = err
        .as_database_error()
        .and_then(|db_err| db_err.code())
        .map(std::borrow::Cow::into_owned);
    assert_eq!(
        actual.as_deref(),
        Some(expected),
        "unexpected SQLSTATE: {err}"
    );
}

async fn assert_forced_rls_on_daily_tables(owner: &PgPool) -> Result<(), Box<dyn Error>> {
    let rows: Vec<(String, bool, bool)> = sqlx::query_as(
        "SELECT c.relname::text, c.relrowsecurity, c.relforcerowsecurity
           FROM pg_catalog.pg_class AS c
           JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
          WHERE n.nspname = 'public'
            AND c.relname IN (
                'owner_equity_daily_settings',
                'owner_equity_daily_setting_receipts',
                'owner_equity_daily_publications',
                'owner_equity_daily_attempts'
            )
          ORDER BY c.relname",
    )
    .fetch_all(owner)
    .await?;
    assert_eq!(rows.len(), 4);
    for (table, rls, forced) in rows {
        assert!(rls && forced, "FORCE RLS must remain active on {table}");
    }
    Ok(())
}

#[tokio::test]
async fn daily_0073_0074_0075_clean_rollback_when_empty_and_reapply() {
    let super_url = match require_db_url() {
        Ok(url) => url,
        Err(_) => return,
    };
    let (db, owner) = create_contract_db(&super_url)
        .await
        .expect("create contract db");
    let result: Result<(), Box<dyn Error>> = async {
        MIGRATOR.run(&owner).await?;

        // Clean empty rollback from 0076 -> 0075 -> 0074 -> 0073 -> 0072.
        MIGRATOR.undo(&owner, 72).await?;

        let remaining_relations: i64 = sqlx::query_scalar(
            "SELECT count(*)
               FROM pg_catalog.pg_class AS c
               JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
              WHERE n.nspname = 'public'
                AND c.relname IN (
                    'owner_equity_daily_settings',
                    'owner_equity_daily_setting_receipts',
                    'owner_equity_daily_publications',
                    'owner_equity_daily_attempts',
                    'owner_equity_daily_verified_calendar'
                )",
        )
        .fetch_one(&owner)
        .await?;
        assert_eq!(remaining_relations, 0);

        let remaining_functions: i64 = sqlx::query_scalar(
            "SELECT count(*)
               FROM pg_catalog.pg_proc AS p
               JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
              WHERE n.nspname = 'public'
                AND p.proname IN (
                    'owner_equity_v2_settled_session',
                    'owner_equity_daily_now',
                    'owner_equity_daily_mutable_guard',
                    'owner_equity_daily_append_only_guard',
                    'owner_equity_daily_publications_guard',
                    'lock_owner_equity_daily_owner',
                    'lock_owner_equity_daily_calendar',
                    'lock_owner_equity_daily_entitlements',
                    'set_owner_equity_daily_enabled',
                    'owner_equity_signal_snapshot_factor_version_guard'
                )",
        )
        .fetch_one(&owner)
        .await?;
        assert_eq!(remaining_functions, 0);

        let remaining_0073_columns: i64 = sqlx::query_scalar(
            "SELECT count(*)
               FROM information_schema.columns
              WHERE table_schema = 'public'
                AND (
                    (table_name = 'owner_equity_signal_snapshots' AND column_name = 'factor_version')
                    OR (table_name = 'owner_equity_signal_snapshot_rows' AND column_name = 'display_name')
                )",
        )
        .fetch_one(&owner)
        .await?;
        assert_eq!(remaining_0073_columns, 0);

        // Reapply 0073, 0074, 0075, and 0076 cleanly and verify objects & FORCE RLS return.
        MIGRATOR.run(&owner).await?;
        assert_forced_rls_on_daily_tables(&owner).await?;
        let now_owner: String = sqlx::query_scalar(
            "SELECT pg_get_userbyid(proowner)
               FROM pg_catalog.pg_proc
              WHERE oid = 'public.owner_equity_daily_now()'::regprocedure",
        )
        .fetch_one(&owner)
        .await?;
        assert_eq!(now_owner, "migration_owner");
        let settled_owner: String = sqlx::query_scalar(
            "SELECT pg_get_userbyid(proowner)
               FROM pg_catalog.pg_proc
              WHERE oid = 'public.owner_equity_v2_settled_session(date)'::regprocedure",
        )
        .fetch_one(&owner)
        .await?;
        assert_eq!(settled_owner, "migration_owner");
        Ok(())
    }
    .await;
    owner.close().await;
    let _ = drop_contract_db(&super_url, &db).await;
    if let Err(error) = result {
        panic!("daily_0073_0074_0075_clean_rollback_when_empty_and_reapply failed: {error}");
    }
}

#[tokio::test]
async fn daily_0074_0075_rollback_refuses_nonempty_evidence_55000() {
    let super_url = match require_db_url() {
        Ok(url) => url,
        Err(_) => return,
    };
    let (db, owner) = create_contract_db(&super_url)
        .await
        .expect("create contract db");
    let result: Result<(), Box<dyn Error>> = async {
        MIGRATOR.run(&owner).await?;
        let app = role_pool(&super_url, &db, "app").await?;
        let worker = role_pool(&super_url, &db, "worker").await?;
        let owner_user_id = seed_owner_and_entitlement(&owner, "rollback-guard").await?;
        set_daily_now(&owner, "2026-12-16T17:00:00+09:00").await?;
        seed_krx_trading_sessions(&owner, &["2026-12-15", "2026-12-16"]).await?;

        // 1. 0075.down.sql succeeds inside a rolled-back tx when attempts have waiting_reason IS NULL,
        //    and refuses with SQLSTATE 55000 on an unscoped migration_owner connection when waiting_reason IS NOT NULL.
        sqlx::query(
            "INSERT INTO public.owner_equity_daily_attempts (
                 owner_user_id, session_date, reason, waiting_reason
             ) VALUES ($1, DATE '2026-12-16', 'missed', NULL)",
        )
        .bind(owner_user_id)
        .execute(&worker)
        .await?;
        {
            let mut tx = owner.begin().await?;
            sqlx::raw_sql(DOWN_0075).execute(&mut *tx).await?;
            tx.rollback().await?;
        }
        sqlx::query(
            "UPDATE public.owner_equity_daily_attempts
                SET reason = 'waiting_for_inputs',
                    waiting_reason = 'snapshot_missing'
              WHERE owner_user_id = $1 AND session_date = DATE '2026-12-16'",
        )
        .bind(owner_user_id)
        .execute(&worker)
        .await?;
        {
            let mut tx = owner.begin().await?;
            assert_sqlstate(sqlx::raw_sql(DOWN_0075).execute(&mut *tx).await, "55000");
            tx.rollback().await?;
        }
        assert_forced_rls_on_daily_tables(&owner).await?;

        // 2. 0074.down.sql refuses with SQLSTATE 55000 independently for each of the four tables:
        //    Case A: only owner_equity_daily_attempts has a row.
        {
            let mut tx = owner.begin().await?;
            assert_sqlstate(sqlx::raw_sql(DOWN_0074).execute(&mut *tx).await, "55000");
            tx.rollback().await?;
        }

        //    Case B: only owner_equity_daily_settings has a row (isolated inside tx).
        {
            let mut tx = owner.begin().await?;
            sqlx::query(
                "ALTER TABLE public.owner_equity_daily_attempts NO FORCE ROW LEVEL SECURITY",
            )
            .execute(&mut *tx)
            .await?;
            sqlx::query("DELETE FROM public.owner_equity_daily_attempts")
                .execute(&mut *tx)
                .await?;
            sqlx::query("ALTER TABLE public.owner_equity_daily_attempts FORCE ROW LEVEL SECURITY")
                .execute(&mut *tx)
                .await?;
            sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
                .bind(owner_user_id.to_string())
                .execute(&mut *tx)
                .await?;
            sqlx::query(
                "INSERT INTO public.owner_equity_daily_settings (owner_user_id, enabled)
                 VALUES ($1, false)",
            )
            .bind(owner_user_id)
            .execute(&mut *tx)
            .await?;
            // Clear actor GUC to prove unscoped migration_owner rollback still sees tenant rows.
            sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', '', true)")
                .execute(&mut *tx)
                .await?;
            assert_sqlstate(sqlx::raw_sql(DOWN_0074).execute(&mut *tx).await, "55000");
            tx.rollback().await?;
        }

        //    Case C: only owner_equity_daily_setting_receipts has a row (isolated inside tx).
        {
            let mut tx = owner.begin().await?;
            sqlx::query(
                "ALTER TABLE public.owner_equity_daily_attempts NO FORCE ROW LEVEL SECURITY",
            )
            .execute(&mut *tx)
            .await?;
            sqlx::query("DELETE FROM public.owner_equity_daily_attempts")
                .execute(&mut *tx)
                .await?;
            sqlx::query("ALTER TABLE public.owner_equity_daily_attempts FORCE ROW LEVEL SECURITY")
                .execute(&mut *tx)
                .await?;
            sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
                .bind(owner_user_id.to_string())
                .execute(&mut *tx)
                .await?;
            sqlx::query(
                "INSERT INTO public.owner_equity_daily_setting_receipts (
                     owner_user_id, idempotency_key_sha256, requested_enabled, effective_enabled
                 ) VALUES ($1, $2, true, true)",
            )
            .bind(owner_user_id)
            .bind("a".repeat(64))
            .execute(&mut *tx)
            .await?;
            sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', '', true)")
                .execute(&mut *tx)
                .await?;
            assert_sqlstate(sqlx::raw_sql(DOWN_0074).execute(&mut *tx).await, "55000");
            tx.rollback().await?;
        }

        //    Case D: owner_equity_daily_publications has a row, AND 0073.down.sql refuses when
        //    factor_version / display_name evidence is present.
        assert!(enable_daily_as_app(&app, owner_user_id, true, "rb-enable").await?);
        let seeded = seed_ready_snapshot(
            &app,
            &worker,
            owner_user_id,
            "2026-12-15",
            Some("owner-equity-v2-price-volume-factors-v1"),
            Some("Fixture 005930"),
        )
        .await?;
        let setting_id: Uuid = sqlx::query_scalar(
            "SELECT id FROM public.owner_equity_daily_settings WHERE owner_user_id = $1",
        )
        .bind(owner_user_id)
        .fetch_one(&worker)
        .await?;
        sqlx::query(
            "INSERT INTO public.owner_equity_daily_publications (
                 id, owner_user_id, setting_id, session_date,
                 signal_snapshot_id, snapshot_published_at, snapshot_universe_sha256,
                 signal_code_commit, factor_version, rule_version,
                 evaluated_count, selected_count, cash_weight_bps, items
             )
             SELECT gen_random_uuid(), $1, $2, DATE '2026-12-16',
                    s.id, s.published_at, s.universe_sha256,
                    s.signal_code_commit, s.factor_version,
                    'owner-equity-daily-bullish-top5-20pct-v1',
                    1, 1, 8000, $4::text::jsonb
               FROM public.owner_equity_signal_snapshots AS s
              WHERE s.id = $3 AND s.owner_user_id = $1",
        )
        .bind(owner_user_id)
        .bind(setting_id)
        .bind(seeded.snapshot_id)
        .bind(seeded.items_json.as_str())
        .execute(&worker)
        .await?;

        {
            let mut tx = owner.begin().await?;
            assert_sqlstate(sqlx::raw_sql(DOWN_0074).execute(&mut *tx).await, "55000");
            tx.rollback().await?;
        }
        {
            let mut tx = owner.begin().await?;
            assert_sqlstate(sqlx::raw_sql(DOWN_0073).execute(&mut *tx).await, "55000");
            tx.rollback().await?;
        }
        assert_forced_rls_on_daily_tables(&owner).await?;

        worker.close().await;
        app.close().await;
        Ok(())
    }
    .await;
    owner.close().await;
    let _ = drop_contract_db(&super_url, &db).await;
    if let Err(error) = result {
        panic!("daily_0074_0075_rollback_refuses_nonempty_evidence_55000 failed: {error}");
    }
}

#[tokio::test]
async fn daily_0074_0075_rls_grants_and_publication_guard_immutability() {
    let super_url = match require_db_url() {
        Ok(url) => url,
        Err(_) => return,
    };
    let (db, owner) = create_contract_db(&super_url)
        .await
        .expect("create contract db");
    let result: Result<(), Box<dyn Error>> = async {
        MIGRATOR.run(&owner).await?;
        let app = role_pool(&super_url, &db, "app").await?;
        let worker = role_pool(&super_url, &db, "worker").await?;

        // 1. Verify narrow privilege matrix across all production roles.
        let roles = ["app", "worker", "admin", "audit_writer", "research_writer"];
        for role in roles {
            let settings_privs: (bool, bool, bool, bool) = sqlx::query_as(
                "SELECT has_table_privilege($1, 'public.owner_equity_daily_settings', 'SELECT'),
                        has_table_privilege($1, 'public.owner_equity_daily_settings', 'INSERT'),
                        has_table_privilege($1, 'public.owner_equity_daily_settings', 'UPDATE'),
                        has_table_privilege($1, 'public.owner_equity_daily_settings', 'DELETE')",
            )
            .bind(role)
            .fetch_one(&owner)
            .await?;
            assert_eq!(
                settings_privs,
                (matches!(role, "app" | "worker"), false, false, false),
                "owner_equity_daily_settings grants for {role}"
            );

            let receipts_privs: (bool, bool, bool, bool) = sqlx::query_as(
                "SELECT has_table_privilege($1, 'public.owner_equity_daily_setting_receipts', 'SELECT'),
                        has_table_privilege($1, 'public.owner_equity_daily_setting_receipts', 'INSERT'),
                        has_table_privilege($1, 'public.owner_equity_daily_setting_receipts', 'UPDATE'),
                        has_table_privilege($1, 'public.owner_equity_daily_setting_receipts', 'DELETE')",
            )
            .bind(role)
            .fetch_one(&owner)
            .await?;
            assert_eq!(
                receipts_privs,
                (false, false, false, false),
                "owner_equity_daily_setting_receipts grants for {role}"
            );

            let pubs_privs: (bool, bool, bool, bool) = sqlx::query_as(
                "SELECT has_table_privilege($1, 'public.owner_equity_daily_publications', 'SELECT'),
                        has_table_privilege($1, 'public.owner_equity_daily_publications', 'INSERT'),
                        has_table_privilege($1, 'public.owner_equity_daily_publications', 'UPDATE'),
                        has_table_privilege($1, 'public.owner_equity_daily_publications', 'DELETE')",
            )
            .bind(role)
            .fetch_one(&owner)
            .await?;
            assert_eq!(
                pubs_privs,
                (
                    matches!(role, "app" | "worker"),
                    role == "worker",
                    false,
                    false
                ),
                "owner_equity_daily_publications grants for {role}"
            );

            let attempts_privs: (bool, bool, bool, bool) = sqlx::query_as(
                "SELECT has_table_privilege($1, 'public.owner_equity_daily_attempts', 'SELECT'),
                        has_table_privilege($1, 'public.owner_equity_daily_attempts', 'INSERT'),
                        has_table_privilege($1, 'public.owner_equity_daily_attempts', 'UPDATE'),
                        has_table_privilege($1, 'public.owner_equity_daily_attempts', 'DELETE')",
            )
            .bind(role)
            .fetch_one(&owner)
            .await?;
            assert_eq!(
                attempts_privs,
                (
                    matches!(role, "app" | "worker"),
                    role == "worker",
                    role == "worker",
                    false
                ),
                "owner_equity_daily_attempts grants for {role}"
            );

            let cal_select: bool = sqlx::query_scalar(
                "SELECT has_table_privilege($1, 'public.owner_equity_daily_verified_calendar', 'SELECT')",
            )
            .bind(role)
            .fetch_one(&owner)
            .await?;
            assert_eq!(
                cal_select,
                role == "app",
                "owner_equity_daily_verified_calendar SELECT for {role}"
            );

            let fn_exec: (bool, bool, bool, bool, bool, bool) = sqlx::query_as(
                "SELECT has_function_privilege($1, 'public.set_owner_equity_daily_enabled(boolean,text)', 'EXECUTE'),
                        has_function_privilege($1, 'public.lock_owner_equity_daily_owner(uuid)', 'EXECUTE'),
                        has_function_privilege($1, 'public.lock_owner_equity_daily_calendar(date)', 'EXECUTE'),
                        has_function_privilege($1, 'public.lock_owner_equity_daily_entitlements(uuid,text,text[],text[],date)', 'EXECUTE'),
                        has_function_privilege($1, 'public.owner_equity_daily_now()', 'EXECUTE'),
                        has_function_privilege($1, 'public.owner_equity_v2_settled_session(date)', 'EXECUTE')",
            )
            .bind(role)
            .fetch_one(&owner)
            .await?;
            assert_eq!(
                fn_exec,
                (
                    role == "app",
                    role == "worker",
                    role == "worker",
                    role == "worker",
                    matches!(role, "app" | "worker"),
                    matches!(role, "app" | "worker" | "admin"),
                ),
                "function EXECUTE grants for {role}"
            );
        }

        // 2. Seed Owner A and Owner B and verify guard rejections before valid insert.
        let owner_a = seed_owner_and_entitlement(&owner, "rls-owner-a").await?;
        let owner_b = seed_owner_and_entitlement(&owner, "rls-owner-b").await?;
        set_daily_now(&owner, "2026-12-16T16:30:00+09:00").await?;
        seed_krx_trading_sessions(&owner, &["2026-12-15", "2026-12-16"]).await?;
        assert!(enable_daily_as_app(&app, owner_a, true, "a-enable").await?);

        let seeded = seed_ready_snapshot(
            &app,
            &worker,
            owner_a,
            "2026-12-15",
            Some("owner-equity-v2-price-volume-factors-v1"),
            Some("Fixture 005930"),
        )
        .await?;
        let setting_a: Uuid = sqlx::query_scalar(
            "SELECT id FROM public.owner_equity_daily_settings WHERE owner_user_id = $1",
        )
        .bind(owner_a)
        .fetch_one(&worker)
        .await?;

        // 0075 CHECK constraints on owner_equity_daily_attempts.
        assert_sqlstate(
            sqlx::query(
                "INSERT INTO public.owner_equity_daily_attempts (
                     owner_user_id, session_date, reason, waiting_reason
                 ) VALUES ($1, DATE '2026-12-16', 'published', 'snapshot_missing')",
            )
            .bind(owner_a)
            .execute(&worker)
            .await,
            "23514",
        );
        assert_sqlstate(
            sqlx::query(
                "INSERT INTO public.owner_equity_daily_attempts (
                     owner_user_id, session_date, reason, waiting_reason
                 ) VALUES ($1, DATE '2026-12-16', 'waiting_for_inputs', 'unknown_reason')",
            )
            .bind(owner_a)
            .execute(&worker)
            .await,
            "23514",
        );

        const INSERT_PUB_SQL: &str = "INSERT INTO public.owner_equity_daily_publications (
                 id, owner_user_id, setting_id, session_date,
                 signal_snapshot_id, snapshot_published_at, snapshot_universe_sha256,
                 signal_code_commit, factor_version, rule_version,
                 evaluated_count, selected_count, cash_weight_bps, items
             )
             SELECT $1, $2, $3, $4::text::date,
                    s.id, s.published_at, s.universe_sha256,
                    s.signal_code_commit, s.factor_version,
                    'owner-equity-daily-bullish-top5-20pct-v1',
                    1, 1, 8000, $6::text::jsonb
               FROM public.owner_equity_signal_snapshots AS s
              WHERE s.id = $5 AND s.owner_user_id = $2";

        // Out-of-window (16:29:59 KST) -> 55000.
        set_daily_now(&owner, "2026-12-16T16:29:59+09:00").await?;
        assert_sqlstate(
            sqlx::query(INSERT_PUB_SQL)
                .bind(Uuid::new_v4())
                .bind(owner_a)
                .bind(setting_a)
                .bind("2026-12-16")
                .bind(seeded.snapshot_id)
                .bind(seeded.items_json.as_str())
                .execute(&worker)
                .await,
            "55000",
        );

        // At cutoff (18:30:00 KST) -> 55000.
        set_daily_now(&owner, "2026-12-16T18:30:00+09:00").await?;
        assert_sqlstate(
            sqlx::query(INSERT_PUB_SQL)
                .bind(Uuid::new_v4())
                .bind(owner_a)
                .bind(setting_a)
                .bind("2026-12-16")
                .bind(seeded.snapshot_id)
                .bind(seeded.items_json.as_str())
                .execute(&worker)
                .await,
            "55000",
        );

        // Mismatched date (clock on 2026-12-17 while snapshot/session_date is 2026-12-16) -> 55000.
        set_daily_now(&owner, "2026-12-17T17:00:00+09:00").await?;
        assert_sqlstate(
            sqlx::query(INSERT_PUB_SQL)
                .bind(Uuid::new_v4())
                .bind(owner_a)
                .bind(setting_a)
                .bind("2026-12-16")
                .bind(seeded.snapshot_id)
                .bind(seeded.items_json.as_str())
                .execute(&worker)
                .await,
            "55000",
        );

        // Tampered item target_weight_bps inside window -> 23514.
        set_daily_now(&owner, "2026-12-16T17:00:00+09:00").await?;
        let tampered_items = json!([{
            "instrument_id": "005930.KRX",
            "display_name": "Fixture 005930",
            "rank": 1,
            "condition": "Bullish",
            "reason": "SELECTED",
            "recommendation_order": 1,
            "target_weight_bps": 4000,
            "return_20": 0.08,
            "sma_20": 105.0,
            "sma_60": 100.0,
            "volatility_120": 0.22,
            "membership_id": seeded.membership_id,
            "generation_id": seeded.generation_id,
            "generation": 1,
            "source": {
                "entitlement_reference": ENTITLEMENT_REFERENCE,
                "entitlement_sha256": format!("sha256:{}", "d".repeat(64)),
            },
        }])
        .to_string();
        assert_sqlstate(
            sqlx::query(INSERT_PUB_SQL)
                .bind(Uuid::new_v4())
                .bind(owner_a)
                .bind(setting_a)
                .bind("2026-12-16")
                .bind(seeded.snapshot_id)
                .bind(tampered_items)
                .execute(&worker)
                .await,
            "23514",
        );

        // Disabled setting refuses insert -> 42501.
        assert!(!enable_daily_as_app(&app, owner_a, false, "a-disable-temp").await?);
        assert_sqlstate(
            sqlx::query(INSERT_PUB_SQL)
                .bind(Uuid::new_v4())
                .bind(owner_a)
                .bind(setting_a)
                .bind("2026-12-16")
                .bind(seeded.snapshot_id)
                .bind(seeded.items_json.as_str())
                .execute(&worker)
                .await,
            "42501",
        );
        assert!(enable_daily_as_app(&app, owner_a, true, "a-reenable").await?);

        // Valid insert inside window succeeds, stamps published_at = owner_equity_daily_now().
        let pub_id = Uuid::new_v4();
        sqlx::query(INSERT_PUB_SQL)
            .bind(pub_id)
            .bind(owner_a)
            .bind(setting_a)
            .bind("2026-12-16")
            .bind(seeded.snapshot_id)
            .bind(seeded.items_json.as_str())
            .execute(&worker)
            .await?;
        let matches_clock: bool = sqlx::query_scalar(
            "SELECT published_at = public.owner_equity_daily_now()
                    AND snapshot_universe_sha256 = $2
               FROM public.owner_equity_daily_publications
              WHERE id = $1",
        )
        .bind(pub_id)
        .bind(seeded.universe_sha256.as_str())
        .fetch_one(&worker)
        .await?;
        assert!(matches_clock);

        // Duplicate (owner_user_id, setting_id, session_date) -> 23505.
        assert_sqlstate(
            sqlx::query(INSERT_PUB_SQL)
                .bind(Uuid::new_v4())
                .bind(owner_a)
                .bind(setting_a)
                .bind("2026-12-16")
                .bind(seeded.snapshot_id)
                .bind(seeded.items_json.as_str())
                .execute(&worker)
                .await,
            "23505",
        );

        // Record an attempt row for Owner A too so RLS checks cover all 3 readable tables.
        sqlx::query(
            "INSERT INTO public.owner_equity_daily_attempts (
                 owner_user_id, session_date, reason, waiting_reason
             ) VALUES ($1, DATE '2026-12-16', 'published', NULL)",
        )
        .bind(owner_a)
        .execute(&worker)
        .await?;

        // 3. Immutability guards reject UPDATE/DELETE even for migration_owner (with actor GUC).
        {
            let mut tx = owner.begin().await?;
            sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
                .bind(owner_a.to_string())
                .execute(&mut *tx)
                .await?;
            assert_sqlstate(
                sqlx::query(
                    "UPDATE public.owner_equity_daily_publications
                        SET cash_weight_bps = 8000
                      WHERE id = $1",
                )
                .bind(pub_id)
                .execute(&mut *tx)
                .await,
                "42501",
            );
            tx.rollback().await?;
        }
        {
            let mut tx = owner.begin().await?;
            sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
                .bind(owner_a.to_string())
                .execute(&mut *tx)
                .await?;
            assert_sqlstate(
                sqlx::query("DELETE FROM public.owner_equity_daily_publications WHERE id = $1")
                    .bind(pub_id)
                    .execute(&mut *tx)
                    .await,
                "42501",
            );
            tx.rollback().await?;
        }
        {
            let mut tx = owner.begin().await?;
            sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
                .bind(owner_a.to_string())
                .execute(&mut *tx)
                .await?;
            assert_sqlstate(
                sqlx::query("DELETE FROM public.owner_equity_daily_setting_receipts WHERE owner_user_id = $1")
                    .bind(owner_a)
                    .execute(&mut *tx)
                    .await,
                "42501",
            );
            tx.rollback().await?;
        }
        {
            let mut tx = owner.begin().await?;
            sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
                .bind(owner_a.to_string())
                .execute(&mut *tx)
                .await?;
            assert_sqlstate(
                sqlx::query(
                    "UPDATE public.owner_equity_daily_settings
                        SET id = gen_random_uuid()
                      WHERE owner_user_id = $1",
                )
                .bind(owner_a)
                .execute(&mut *tx)
                .await,
                "42501",
            );
            tx.rollback().await?;
        }
        assert_sqlstate(
            sqlx::query("DELETE FROM public.owner_equity_daily_publications WHERE id = $1")
                .bind(pub_id)
                .execute(&worker)
                .await,
            "42501",
        );

        // 4. RLS isolation: unscoped app and Owner B see 0 rows; Owner A sees exact rows.
        for table in [
            "owner_equity_daily_settings",
            "owner_equity_daily_attempts",
            "owner_equity_daily_publications",
        ] {
            let unscoped: i64 = sqlx::query_scalar(sqlx::AssertSqlSafe(format!(
                "SELECT count(*) FROM public.{table}"
            )))
            .fetch_one(&app)
            .await?;
            assert_eq!(unscoped, 0, "unscoped app must see 0 rows in {table}");

            let mut tx_b = app.begin().await?;
            sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
                .bind(owner_b.to_string())
                .execute(&mut *tx_b)
                .await?;
            let seen_by_b: i64 = sqlx::query_scalar(sqlx::AssertSqlSafe(format!(
                "SELECT count(*) FROM public.{table}"
            )))
            .fetch_one(&mut *tx_b)
            .await?;
            tx_b.rollback().await?;
            assert_eq!(seen_by_b, 0, "Owner B must see 0 rows in {table}");

            let mut tx_a = app.begin().await?;
            sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
                .bind(owner_a.to_string())
                .execute(&mut *tx_a)
                .await?;
            let seen_by_a: i64 = sqlx::query_scalar(sqlx::AssertSqlSafe(format!(
                "SELECT count(*) FROM public.{table}"
            )))
            .fetch_one(&mut *tx_a)
            .await?;
            tx_a.rollback().await?;
            assert_eq!(seen_by_a, 1, "Owner A must see 1 row in {table}");
        }

        worker.close().await;
        app.close().await;
        Ok(())
    }
    .await;
    owner.close().await;
    let _ = drop_contract_db(&super_url, &db).await;
    if let Err(error) = result {
        panic!("daily_0074_0075_rls_grants_and_publication_guard_immutability failed: {error}");
    }
}

#[tokio::test]
async fn migration_0076_settled_t1_and_overlap_isolation_contract() {
    let super_url = match require_db_url() {
        Ok(url) => url,
        Err(_) => return,
    };
    let (db, owner) = create_contract_db(&super_url)
        .await
        .expect("create contract db");
    let result: Result<(), Box<dyn Error>> = async {
        MIGRATOR.run(&owner).await?;

        // 1. Clean 0076 down script and MIGRATOR undo/reapply round-trip.
        {
            let mut tx = owner.begin().await?;
            sqlx::raw_sql(DOWN_0076).execute(&mut *tx).await?;
            let dropped_in_tx: i64 = sqlx::query_scalar(
                "SELECT count(*)
                   FROM pg_catalog.pg_proc AS p
                   JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
                  WHERE n.nspname = 'public'
                    AND p.proname = 'owner_equity_v2_settled_session'",
            )
            .fetch_one(&mut *tx)
            .await?;
            assert_eq!(dropped_in_tx, 0);
            tx.rollback().await?;
        }
        MIGRATOR.undo(&owner, 75).await?;
        let remaining_after_undo: i64 = sqlx::query_scalar(
            "SELECT count(*)
               FROM pg_catalog.pg_proc AS p
               JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
              WHERE n.nspname = 'public'
                AND p.proname = 'owner_equity_v2_settled_session'",
        )
        .fetch_one(&owner)
        .await?;
        assert_eq!(remaining_after_undo, 0);
        MIGRATOR.run(&owner).await?;

        let app = role_pool(&super_url, &db, "app").await?;
        let worker = role_pool(&super_url, &db, "worker").await?;
        let owner_a = seed_owner_and_entitlement(&owner, "m0076-owner").await?;

        // 2. owner_equity_v2_settled_session returns NULL on NULL cutoff, ignores
        //    unprovenanced and CLOSED rows, and resolves T-1 across roles.
        let null_cutoff: Option<String> = sqlx::query_scalar(
            "SELECT public.owner_equity_v2_settled_session(NULL::date)::text",
        )
        .fetch_one(&app)
        .await?;
        assert_eq!(null_cutoff, None);

        sqlx::query(
            "INSERT INTO public.trading_calendars (
                 exchange, session_date, session_type, timezone, source, source_version
             ) VALUES (
                 'KRX', DATE '2026-08-18', 'TRADING', 'Asia/Seoul',
                 'kis', 'kis-chk-holiday-v1:schema-1'
             )",
        )
        .execute(&owner)
        .await?;
        sqlx::query(
            "INSERT INTO public.trading_calendars (
                 exchange, session_date, session_type, timezone,
                 source, source_version, source_batch_id, content_sha256, retrieved_at
             ) VALUES (
                 'KRX', DATE '2026-08-19', 'CLOSED', 'Asia/Seoul',
                 'kis', 'kis-chk-holiday-v1:schema-1',
                 gen_random_uuid(), $1, now()
             )",
        )
        .bind("c".repeat(64))
        .execute(&owner)
        .await?;
        seed_krx_trading_sessions(&owner, &["2026-08-20"]).await?;

        let single_session: Option<String> = sqlx::query_scalar(
            "SELECT public.owner_equity_v2_settled_session(DATE '2026-08-20')::text",
        )
        .fetch_one(&app)
        .await?;
        assert_eq!(single_session, None);

        seed_krx_trading_sessions(&owner, &["2026-08-21"]).await?;
        let settled_as_app: Option<String> = sqlx::query_scalar(
            "SELECT public.owner_equity_v2_settled_session(DATE '2026-08-21')::text",
        )
        .fetch_one(&app)
        .await?;
        assert_eq!(settled_as_app.as_deref(), Some("2026-08-20"));
        let settled_over_weekend: Option<String> = sqlx::query_scalar(
            "SELECT public.owner_equity_v2_settled_session(DATE '2026-08-22')::text",
        )
        .fetch_one(&worker)
        .await?;
        assert_eq!(settled_over_weekend.as_deref(), Some("2026-08-20"));

        // 3. schedule_owner_equity_incremental enforces T-1 cap and suppresses
        //    re-enqueue once expected_generation fails with INCREMENTAL_OVERLAP_CHANGED.
        let (membership_a, gen_a) =
            seed_ready_membership(&app, &worker, owner_a, "005930.KRX", "2026-08-20").await?;
        let (membership_b, gen_b) =
            seed_ready_membership(&app, &worker, owner_a, "000660.KRX", "2026-08-19").await?;
        let entitlement_sha256 = format!("sha256:{}", "d".repeat(64));

        // Same-day T (2026-08-21) is rejected with 55000.
        assert_sqlstate(
            sqlx::query(
                "SELECT job_id, inserted FROM public.schedule_owner_equity_incremental(
                     $1, $2, DATE '2026-08-21', $3, $4, $5
                 )",
            )
            .bind(owner_a)
            .bind(membership_b)
            .bind(CODE_COMMIT)
            .bind(ENTITLEMENT_REFERENCE)
            .bind(entitlement_sha256.as_str())
            .execute(&worker)
            .await,
            "55000",
        );

        // Settled T-1 (2026-08-20) schedules expected_generation = 2 for lagging 000660.KRX.
        let scheduled: Option<(Uuid, bool)> = sqlx::query_as(
            "SELECT job_id, inserted FROM public.schedule_owner_equity_incremental(
                 $1, $2, DATE '2026-08-20', $3, $4, $5
             )",
        )
        .bind(owner_a)
        .bind(membership_b)
        .bind(CODE_COMMIT)
        .bind(ENTITLEMENT_REFERENCE)
        .bind(entitlement_sha256.as_str())
        .fetch_optional(&worker)
        .await?;
        let (overlap_job_id, inserted) = scheduled.ok_or("expected incremental job to schedule")?;
        assert!(inserted);

        sqlx::query(
            "UPDATE public.jobs
                SET status = 'FAILED',
                    error_code = 'INCREMENTAL_OVERLAP_CHANGED',
                    finished_at = now(),
                    updated_at = now()
              WHERE id = $1",
        )
        .bind(overlap_job_id)
        .execute(&worker)
        .await?;

        // Re-scheduling the overlap-isolated membership now returns 0 rows.
        let suppressed: Option<(Uuid, bool)> = sqlx::query_as(
            "SELECT job_id, inserted FROM public.schedule_owner_equity_incremental(
                 $1, $2, DATE '2026-08-20', $3, $4, $5
             )",
        )
        .bind(owner_a)
        .bind(membership_b)
        .bind(CODE_COMMIT)
        .bind(ENTITLEMENT_REFERENCE)
        .bind(entitlement_sha256.as_str())
        .fetch_optional(&worker)
        .await?;
        assert_eq!(suppressed, None);

        // 4. owner_equity_signal_snapshots_guard excludes overlap-isolated 000660.KRX.
        let source_pins = json!({
            "entitlement_reference": ENTITLEMENT_REFERENCE,
            "entitlement_sha256": entitlement_sha256,
        });
        let signals_json = json!({
            "condition": "Bullish",
            "return_20": 0.08,
            "sma_20": 105.0,
            "sma_60": 100.0,
            "volatility_120": 0.22,
            "source_pins": source_pins,
        });
        let two_symbol_hash: String = sqlx::query_scalar(
            "SELECT 'sha256:' || pg_catalog.encode(
                 pg_catalog.sha256(pg_catalog.convert_to($1, 'UTF8')), 'hex'
             )",
        )
        .bind("000660.KRX\n005930.KRX")
        .fetch_one(&worker)
        .await?;
        let bad_snap_id = Uuid::new_v4();
        sqlx::query(
            "INSERT INTO public.owner_equity_signal_snapshots (
                 id, owner_user_id, as_of_session, universe_sha256,
                 row_count, signal_code_commit, factor_version
             ) VALUES (
                 $1, $2, DATE '2026-08-20', $3, 2, $4,
                 'owner-equity-v2-price-volume-factors-v1'
             )",
        )
        .bind(bad_snap_id)
        .bind(owner_a)
        .bind(two_symbol_hash.as_str())
        .bind(CODE_COMMIT)
        .execute(&worker)
        .await?;
        for (rank, instrument_id, membership_id, generation_id, name) in [
            (1_i32, "000660.KRX", membership_b, gen_b, "Fixture 000660"),
            (2_i32, "005930.KRX", membership_a, gen_a, "Fixture 005930"),
        ] {
            sqlx::query(
                "INSERT INTO public.owner_equity_signal_snapshot_rows (
                     snapshot_id, owner_user_id, instrument_id, membership_id,
                     generation_id, generation, rank, signals_json, display_name
                 ) VALUES ($1, $2, $3, $4, $5, 1, $6, $7::text::jsonb, $8)",
            )
            .bind(bad_snap_id)
            .bind(owner_a)
            .bind(instrument_id)
            .bind(membership_id)
            .bind(generation_id)
            .bind(rank)
            .bind(signals_json.to_string())
            .bind(name)
            .execute(&worker)
            .await?;
        }
        assert_sqlstate(
            sqlx::query(
                "UPDATE public.owner_equity_signal_snapshots
                    SET published_at = now()
                  WHERE id = $1 AND owner_user_id = $2",
            )
            .bind(bad_snap_id)
            .bind(owner_a)
            .execute(&worker)
            .await,
            "23514",
        );

        let one_symbol_hash: String = sqlx::query_scalar(
            "SELECT 'sha256:' || pg_catalog.encode(
                 pg_catalog.sha256(pg_catalog.convert_to('005930.KRX', 'UTF8')), 'hex'
             )",
        )
        .fetch_one(&worker)
        .await?;
        let t1_snap_id = Uuid::new_v4();
        let same_day_snap_id = Uuid::new_v4();
        for (snap_id, as_of) in [(t1_snap_id, "2026-08-20"), (same_day_snap_id, "2026-08-21")] {
            sqlx::query(
                "INSERT INTO public.owner_equity_signal_snapshots (
                     id, owner_user_id, as_of_session, universe_sha256,
                     row_count, signal_code_commit, factor_version
                 ) VALUES (
                     $1, $2, $3::text::date, $4, 1, $5,
                     'owner-equity-v2-price-volume-factors-v1'
                 )",
            )
            .bind(snap_id)
            .bind(owner_a)
            .bind(as_of)
            .bind(one_symbol_hash.as_str())
            .bind(CODE_COMMIT)
            .execute(&worker)
            .await?;
            sqlx::query(
                "INSERT INTO public.owner_equity_signal_snapshot_rows (
                     snapshot_id, owner_user_id, instrument_id, membership_id,
                     generation_id, generation, rank, signals_json, display_name
                 ) VALUES ($1, $2, '005930.KRX', $3, $4, 1, 1, $5::text::jsonb, 'Fixture 005930')",
            )
            .bind(snap_id)
            .bind(owner_a)
            .bind(membership_a)
            .bind(gen_a)
            .bind(signals_json.to_string())
            .execute(&worker)
            .await?;
            sqlx::query(
                "UPDATE public.owner_equity_signal_snapshots
                    SET published_at = now()
                  WHERE id = $1 AND owner_user_id = $2",
            )
            .bind(snap_id)
            .bind(owner_a)
            .execute(&worker)
            .await?;
        }

        // 5. owner_equity_daily_publications_guard requires session_date = T to be a
        //    provenanced TRADING day and snapshot.as_of_session = settled T-1.
        set_daily_now(&owner, "2026-08-21T17:00:00+09:00").await?;
        assert!(enable_daily_as_app(&app, owner_a, true, "m0076-enable").await?);
        let setting_a: Uuid = sqlx::query_scalar(
            "SELECT id FROM public.owner_equity_daily_settings WHERE owner_user_id = $1",
        )
        .bind(owner_a)
        .fetch_one(&worker)
        .await?;
        let items_json = json!([{
            "instrument_id": "005930.KRX",
            "display_name": "Fixture 005930",
            "rank": 1,
            "condition": "Bullish",
            "reason": "SELECTED",
            "recommendation_order": 1,
            "target_weight_bps": 2000,
            "return_20": 0.08,
            "sma_20": 105.0,
            "sma_60": 100.0,
            "volatility_120": 0.22,
            "membership_id": membership_a,
            "generation_id": gen_a,
            "generation": 1,
            "source": source_pins,
        }])
        .to_string();
        const INSERT_PUB_SQL: &str = "INSERT INTO public.owner_equity_daily_publications (
                 id, owner_user_id, setting_id, session_date,
                 signal_snapshot_id, snapshot_published_at, snapshot_universe_sha256,
                 signal_code_commit, factor_version, rule_version,
                 evaluated_count, selected_count, cash_weight_bps, items
             )
             SELECT $1, $2, $3, $4::text::date,
                    s.id, s.published_at, s.universe_sha256,
                    s.signal_code_commit, s.factor_version,
                    'owner-equity-daily-bullish-top5-20pct-v1',
                    1, 1, 8000, $6::text::jsonb
               FROM public.owner_equity_signal_snapshots AS s
              WHERE s.id = $5 AND s.owner_user_id = $2";

        // Same-day T snapshot fails with 23514.
        assert_sqlstate(
            sqlx::query(INSERT_PUB_SQL)
                .bind(Uuid::new_v4())
                .bind(owner_a)
                .bind(setting_a)
                .bind("2026-08-21")
                .bind(same_day_snap_id)
                .bind(items_json.as_str())
                .execute(&worker)
                .await,
            "23514",
        );

        // Non-trading session_date (2026-08-22) fails with 23514 even with T-1 snapshot.
        set_daily_now(&owner, "2026-08-22T17:00:00+09:00").await?;
        assert_sqlstate(
            sqlx::query(INSERT_PUB_SQL)
                .bind(Uuid::new_v4())
                .bind(owner_a)
                .bind(setting_a)
                .bind("2026-08-22")
                .bind(t1_snap_id)
                .bind(items_json.as_str())
                .execute(&worker)
                .await,
            "23514",
        );

        // Valid T-1 snapshot on trading day T succeeds.
        set_daily_now(&owner, "2026-08-21T17:00:00+09:00").await?;
        sqlx::query(INSERT_PUB_SQL)
            .bind(Uuid::new_v4())
            .bind(owner_a)
            .bind(setting_a)
            .bind("2026-08-21")
            .bind(t1_snap_id)
            .bind(items_json.as_str())
            .execute(&worker)
            .await?;

        // 6. Admitting generation 2 for 000660.KRX clears overlap isolation so
        //    a 1-symbol snapshot omitting it is rejected with 23514.
        let gen_b2 = Uuid::new_v4();
        sqlx::query(
            "INSERT INTO public.owner_equity_instrument_generations (
                 id, membership_id, owner_user_id, instrument_id, generation,
                 target_observed_sessions, minimum_observed_sessions, observed_sessions,
                 first_session, last_session
             ) VALUES ($1, $2, $3, '000660.KRX', 2, 261, 121, 121, DATE '2026-01-02', DATE '2026-08-20')",
        )
        .bind(gen_b2)
        .bind(membership_b)
        .bind(owner_a)
        .execute(&worker)
        .await?;
        sqlx::query(
            "INSERT INTO public.owner_equity_generation_admissions (
                 generation_id, owner_user_id, membership_id, instrument_id, generation,
                 raw_manifest_sha256, artifact_manifest_sha256, entitlement_sha256,
                 capture_code_commit, materializer_code_commit
             ) VALUES ($1, $2, $3, '000660.KRX', 2, $4, $5, $6, $7, $7)",
        )
        .bind(gen_b2)
        .bind(owner_a)
        .bind(membership_b)
        .bind(format!("sha256:{}", "3".repeat(64)))
        .bind(format!("sha256:{}", "4".repeat(64)))
        .bind(entitlement_sha256.as_str())
        .bind(CODE_COMMIT)
        .execute(&worker)
        .await?;

        let incomplete_snap_id = Uuid::new_v4();
        sqlx::query(
            "INSERT INTO public.owner_equity_signal_snapshots (
                 id, owner_user_id, as_of_session, universe_sha256,
                 row_count, signal_code_commit, factor_version
             ) VALUES (
                 $1, $2, DATE '2026-08-20', $3, 1, $4,
                 'owner-equity-v2-price-volume-factors-v1'
             )",
        )
        .bind(incomplete_snap_id)
        .bind(owner_a)
        .bind(one_symbol_hash.as_str())
        .bind(CODE_COMMIT)
        .execute(&worker)
        .await?;
        sqlx::query(
            "INSERT INTO public.owner_equity_signal_snapshot_rows (
                 snapshot_id, owner_user_id, instrument_id, membership_id,
                 generation_id, generation, rank, signals_json, display_name
             ) VALUES ($1, $2, '005930.KRX', $3, $4, 1, 1, $5::text::jsonb, 'Fixture 005930')",
        )
        .bind(incomplete_snap_id)
        .bind(owner_a)
        .bind(membership_a)
        .bind(gen_a)
        .bind(signals_json.to_string())
        .execute(&worker)
        .await?;
        assert_sqlstate(
            sqlx::query(
                "UPDATE public.owner_equity_signal_snapshots
                    SET published_at = now()
                  WHERE id = $1 AND owner_user_id = $2",
            )
            .bind(incomplete_snap_id)
            .bind(owner_a)
            .execute(&worker)
            .await,
            "23514",
        );

        worker.close().await;
        app.close().await;
        Ok(())
    }
    .await;
    owner.close().await;
    let _ = drop_contract_db(&super_url, &db).await;
    if let Err(error) = result {
        panic!("migration_0076_settled_t1_and_overlap_isolation_contract failed: {error}");
    }
}
