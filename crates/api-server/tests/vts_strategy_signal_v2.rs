//! End-to-end binary check for an isolated PostgreSQL 16+ fixture with an admitted
//! historical V3 artifact and sealed Daily chain. Fixture paths and database
//! settings stay outside the repository because their contents include prices.
mod common;
#[allow(dead_code)]
mod owner_beta_daily_support;

use crate::common::Harness;
use axum::http::StatusCode;
use chrono::{Days, NaiveDate, NaiveTime};
use domain::ContentHash;
use job_queue::owner_beta::{
    OWNER_BETA_PRICE_RECOMMENDATION_JOB_TYPE, runner::daily_runtime::DailyProcessMode,
};
use job_queue::{JobQueue, JobStatus};
use serde_json::Value;
use sqlx::{
    ConnectOptions, PgPool,
    postgres::{PgConnectOptions, PgPoolOptions},
};
#[cfg(unix)]
use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
use std::{
    error::Error,
    fs::{self, OpenOptions},
    io::{Read, Write},
    path::{Path, PathBuf},
    process::{Command, Output, Stdio},
};
use uuid::Uuid;

const SIGNAL_BIN: &str = env!("CARGO_BIN_EXE_vts-strategy-signal");
const DEFAULT_VTS_REPO: &str = "/data/workspace/lagrange-vts";

fn required(name: &str) -> Option<String> {
    std::env::var(name).ok().filter(|value| !value.is_empty())
}

fn weight_ppm(value: &str) -> Option<i64> {
    let (whole, fraction) = value.split_once('.')?;
    if fraction.len() != 6 || !fraction.bytes().all(|byte| byte.is_ascii_digit()) {
        return None;
    }
    let whole = whole.parse::<i64>().ok()?;
    if !(0..=1).contains(&whole) {
        return None;
    }
    Some(whole * 1_000_000 + fraction.parse::<i64>().ok()?)
}

fn write_private_file(path: &Path, bytes: &[u8]) -> Result<(), Box<dyn Error + Send + Sync>> {
    let mut options = OpenOptions::new();
    options.write(true).create_new(true);
    #[cfg(unix)]
    options.mode(0o600);
    let mut file = options.open(path)?;
    file.write_all(bytes)?;
    file.sync_all()?;
    #[cfg(unix)]
    fs::set_permissions(path, fs::Permissions::from_mode(0o600))?;
    Ok(())
}

fn create_private_dir(path: &Path) -> Result<(), Box<dyn Error + Send + Sync>> {
    fs::create_dir(path)?;
    #[cfg(unix)]
    fs::set_permissions(path, fs::Permissions::from_mode(0o700))?;
    Ok(())
}

async fn write_daily_process_config(
    h: &common::Harness,
    root: &Path,
) -> Result<(PathBuf, String), Box<dyn Error + Send + Sync>> {
    let (policy_json, policy_sha256, entitlement_reference, entitlement_sha256, first_auto_session): (
        Value,
        String,
        String,
        String,
        chrono::NaiveDate,
    ) = sqlx::query_as(
        "SELECT policy_json,policy_sha256,entitlement_reference,entitlement_sha256,first_auto_session \
         FROM owner_beta_daily_control WHERE owner_user_id=$1 AND id='etf11'",
    )
    .bind(h.owner.user_id)
    .fetch_one(&h.owner_pool)
    .await?;
    let policy_wire: market_data::daily_price_only::DailyPricePolicyV1Wire =
        serde_json::from_value(policy_json)?;
    let policy_bytes = market_data::daily_price_only::encode_daily_price_policy_v1(&policy_wire)?;
    let encoded_policy_sha256 = ContentHash::from_bytes(&policy_bytes).to_string();
    assert_eq!(policy_sha256, encoded_policy_sha256);

    let policy_path = root.join("policy.json");
    write_private_file(&policy_path, &policy_bytes)?;

    let roots = [
        ("historical", root.join("historical")),
        ("raw", root.join("raw")),
        ("candidate", root.join("candidate")),
        ("admission", root.join("admission")),
        ("frontier", root.join("frontier")),
        ("producer-state", root.join("producer-state")),
        ("admitter-state", root.join("admitter-state")),
        ("health", root.join("health")),
    ];
    for (_, path) in &roots {
        create_private_dir(path)?;
    }
    let path = |name: &str| {
        roots
            .iter()
            .find(|(candidate, _)| *candidate == name)
            .expect("configured private root exists")
            .1
            .to_string_lossy()
            .into_owned()
    };
    let config = serde_json::json!({
        "schema": "owner-beta-daily-process-v1",
        "owner": h.owner.user_id,
        "policy_sha256": policy_sha256,
        "policy_path": policy_path,
        "historical_root": path("historical"),
        "raw_root": path("raw"),
        "candidate_root": path("candidate"),
        "admitted_root": path("admission"),
        "frontier_root": path("frontier"),
        "producer_state_root": path("producer-state"),
        "admitter_state_root": path("admitter-state"),
        "raw_owner_uid": 10002,
        "scan": {
            "max_manifest_bytes": 1024,
            "max_manifest_records": 8,
            "max_batches": 8,
            "max_files_per_batch": 8,
            "max_files": 16,
            "max_batch_metadata_bytes": 4096,
            "max_source_file_bytes": 4096,
            "max_retained_bytes": 65536,
            "max_open_descriptors": 64,
            "max_data_root_bytes": 4096,
            "max_data_root_components": 64,
            "max_metadata_json_depth": 32
        },
        "max_artifact_entries": 100,
        "max_replay_admissions": 100,
        "max_cycle_seconds": 60,
        "code_commit": "0000000000000000000000000000000000000000",
        "entitlement_reference": entitlement_reference,
        "entitlement_sha256": entitlement_sha256,
        "first_auto_session": first_auto_session,
    });
    let config_bytes = serde_json::to_vec(&config)?;
    let config_path = root.join("config.json");
    write_private_file(&config_path, &config_bytes)?;
    let config_sha256 = ContentHash::from_bytes(&config_bytes).to_string();
    Ok((config_path, config_sha256))
}

async fn vts_control(h: &Harness, enabled: bool) -> owner_beta_daily_support::TestResult {
    sqlx::query("INSERT INTO data_entitlements(contract_document_sha256,contract_reference,status,covered_datasets,covered_uses,effective_from,effective_until,managed_by) VALUES($1,'daily-fixture','ACTIVE','[\"krx_eod_bars\"]','[\"recommendation\",\"dataset\"]','2016-08-29','2099-12-31',$2)")
  .bind("a".repeat(64)).bind(h.owner.user_id).execute(&h.owner_pool).await?;
    let policy = daily_0060_policy();
    let policy_sha256 = daily_0060_policy_sha256(&policy)?;
    for instrument in policy["instruments"].as_array().ok_or("instruments")? {
        sqlx::query("INSERT INTO instruments(id,symbol,venue,currency) VALUES($1,split_part($1,'.',1),'KRX','KRW') ON CONFLICT DO NOTHING")
   .bind(instrument.as_str().ok_or("instrument")?).execute(&h.owner_pool).await?;
    }
    sqlx::query("INSERT INTO owner_beta_daily_control(owner_user_id,policy_sha256,policy_json,entitlement_reference,entitlement_sha256,first_auto_session,max_jobs_per_owner,lease_seconds,backoff_seconds) VALUES($1,$2,$3,'daily-fixture',$4,'2026-08-29',4,60,1)")
  .bind(h.owner.user_id).bind(policy_sha256).bind(policy).bind(daily_0060_hash_value('a')).execute(&h.owner_pool).await?;
    if enabled {
        sqlx::query("UPDATE owner_beta_daily_control SET enabled=true")
            .execute(&h.owner_pool)
            .await?;
    }
    Ok(())
}
async fn ready_vts_signal_input(h: &Harness) -> owner_beta_daily_support::TestResult<NaiveDate> {
    vts_control(h, true).await?;
    let (end, calendar_end): (NaiveDate, NaiveDate) = sqlx::query_as(
        "WITH sampled AS (SELECT clock_timestamp() AT TIME ZONE 'Asia/Seoul' AS local_now) \
         SELECT local_now::date-CASE WHEN local_now::time<time '16:30' THEN 1 ELSE 0 END, \
                local_now::date+CASE WHEN local_now::time<time '16:30' THEN 0 ELSE 1 END \
         FROM sampled",
    )
    .fetch_one(&h.owner_pool)
    .await?;
    let frontiers = partition_daily_0060_frontiers(end)?;
    let bundles = vts_daily_0060_bundle(&h.owner_pool, &frontiers, calendar_end).await?;
    let admitter = h.daily_input_admitter_pool().await;
    let result = async {
        let mut parent_admission_sha256 = None;
        for (mut input, file, days) in bundles {
            if let Some(parent) = parent_admission_sha256.as_ref() {
                input["manifest"]["parent_admission_sha256"] = serde_json::json!(parent);
                input["admission"]["parent_admission_sha256"] = serde_json::json!(parent);
            }
            let receipt: Uuid = sqlx::query_scalar(
                "SELECT receipt_id FROM public.take_owner_beta_daily_admission_poll_slot()",
            )
            .fetch_one(&admitter)
            .await?;
            let key: String = sqlx::query_scalar(
                "SELECT daily_0060_digest('owner-beta-daily-calendar-source-v1'||chr(10)||owner_user_id::text||chr(10)||policy_sha256||chr(10)||'daily-raw-reconstruction-v1'||chr(10)||daily_0060_file_bytes($1)) FROM owner_beta_daily_control",
            )
            .bind(&file)
            .fetch_one(&h.owner_pool)
            .await?;
            let projected: String = sqlx::query_scalar(
                "SELECT disposition FROM public.project_owner_beta_daily_calendar($1,$2,$3,$4)",
            )
            .bind(receipt)
            .bind(key)
            .bind(file)
            .bind(days)
            .fetch_one(&admitter)
            .await?;
            assert_eq!(projected, "PROJECTED");
            let (admitted, admission_sha256): (String, String) = sqlx::query_as(
                "SELECT disposition, admission_sha256 FROM public.admit_owner_beta_daily_input($1,$2)",
            )
            .bind(receipt)
            .bind(&input)
            .fetch_one(&admitter)
            .await?;
            assert_eq!(admitted, "ADMITTED");
            assert_eq!(input["admission_sha256"], admission_sha256);
            parent_admission_sha256 = Some(admission_sha256);
        }
        Ok::<_, Box<dyn Error + Send + Sync>>(end)
    }
    .await;
    admitter.close().await;
    result
}

fn partition_daily_0060_frontiers(target_end: NaiveDate) -> Result<Vec<NaiveDate>, String> {
    let base = NaiveDate::from_ymd_opt(2026, 8, 28).ok_or("invalid daily frontier base")?;
    if target_end < base {
        return Err("daily frontier target precedes the base".into());
    }
    let mut frontiers = Vec::new();
    let mut previous = base;
    while previous < target_end {
        let next = previous
            .checked_add_days(Days::new(365))
            .ok_or("daily frontier date overflow")?
            .min(target_end);
        frontiers.push(next);
        previous = next;
    }
    Ok(frontiers)
}

#[cfg(test)]
mod daily_frontier_tests {
    use super::*;

    #[test]
    fn daily_0060_frontiers_bound_each_addition_to_365_days() {
        let recent = NaiveDate::from_ymd_opt(2026, 12, 19).unwrap();
        assert_eq!(
            partition_daily_0060_frontiers(recent).unwrap(),
            vec![recent]
        );

        let target = NaiveDate::from_ymd_opt(2028, 10, 5).unwrap();
        let frontiers = partition_daily_0060_frontiers(target).unwrap();
        assert!(frontiers.len() > 1);
        assert_eq!(frontiers.last(), Some(&target));
        let mut previous = NaiveDate::from_ymd_opt(2026, 8, 28).unwrap();
        for frontier in frontiers {
            let span = (frontier - previous).num_days();
            assert!((1..=365).contains(&span));
            previous = frontier;
        }
    }
}

fn daily_0060_hash_value(digit: char) -> String {
    format!("sha256:{}", digit.to_string().repeat(64))
}

fn daily_0060_policy() -> serde_json::Value {
    use serde_json::json;
    json!({
        "schema":"owner-beta-daily-etf11-policy-v1","capability":"PRICE_RETURN_ONLY",
        "audience":"OWNER_ONLY","vendor_snapshot":true,"strict_pit":false,
        "base":{"kind":"historical_price_only_v3","pins":{
            "candidate_content_sha256":daily_0060_hash_value('1'),"artifact_manifest_sha256":daily_0060_hash_value('2'),
            "stage5_manifest_sha256":daily_0060_hash_value('3'),"action_manifest_sha256":daily_0060_hash_value('4'),"approval_registry_sha256":daily_0060_hash_value('5')}},
        "instruments":["069500.KRX","102110.KRX","114260.KRX","132030.KRX","133690.KRX","143850.KRX","148070.KRX","153130.KRX","192090.KRX","195930.KRX","229200.KRX"],
        "price_semantics":"KIS_FID_ORG_ADJ_PRC_1_RAW_OHLC","cash_action_policy":"CASH_DIVIDENDS_EXCLUDED_NONCASH_BLOCKED_V1",
        "normalizer_version":"daily-raw-reconstruction-v1","materializer_version":"daily-price-only-v1",
        "source_kinds":[{"provider":"kis","market":"kr","kind":"bars"},{"provider":"kis","market":"kr","kind":"calendar"},
            {"provider":"kis","market":"kr","kind":"corporate_actions"},{"provider":"kis","market":"kr","kind":"reference"},{"provider":"kis-calendar","market":"kr","kind":"calendar"}],
        "limits":{"max_policy_bytes":262144,"max_manifest_bytes":16777216,"max_admission_bytes":1048576,"max_normalization_bytes":16777216,
            "max_bars_bytes":134217728,"max_sessions":20000,"max_civil_dates_per_addition":370,"max_action_chains_per_session":32768,
            "max_file_evidence_per_session":262144,"max_source_file_bytes":67108864,"max_normalized_document_bytes":67108864,
            "max_copy_depth":16,"max_pages_per_action_chain":10,"max_cash_rows_per_chain":100000,"max_json_depth":32}
    })
}

fn daily_0060_policy_sha256(
    policy: &serde_json::Value,
) -> owner_beta_daily_support::TestResult<String> {
    let wire: market_data::daily_price_only::DailyPricePolicyV1Wire =
        serde_json::from_value(policy.clone())?;
    let bytes = market_data::daily_price_only::encode_daily_price_policy_v1(&wire)?;
    Ok(ContentHash::from_bytes(&bytes).to_string())
}

fn daily_0060_file_fixture(
    kind: &str,
    date: &str,
    name: &str,
    endpoint: &str,
    tr: &str,
    mut query: Vec<(&str, String)>,
) -> serde_json::Value {
    use serde_json::json;
    query.sort_by(|a, b| a.0.cmp(b.0));
    json!({"provider":"kis","market":"kr","batch_id":format!("00000000-0000-4000-8000-{}0060",date.replace('-',"")),"batch_date":date,
        "batch_json_sha256":daily_0060_hash_value('1'),"manifest_line_sha256":daily_0060_hash_value('2'),"file_name":name,"kind":kind,
        "wire_sha256":daily_0060_hash_value('3'),"size_bytes":1,"request":{"endpoint":format!("/uapi/domestic-stock/v1/{endpoint}"),
            "query":query,"headers":[["appkey","[REDACTED]"],["appsecret","[REDACTED]"],["authorization","[REDACTED]"],["tr_cont",""],["tr_id",tr]],"mode":"credentialed"},
        "response_continuation":null,"retrieved_at":"2026-08-29T00:00:00.000000000Z","retrieval_precision":"batch",
        "original_retrieved_at":"2026-08-29T00:00:00.000000000Z","original_retrieval_precision":"batch","copied_from":[]})
}

fn daily_0060_file_key_fixture(f: &serde_json::Value) -> serde_json::Value {
    serde_json::json!({"provider":f["provider"],"market":f["market"],"batch_id":f["batch_id"],"file_name":f["file_name"],"wire_sha256":f["wire_sha256"]})
}

async fn vts_daily_0060_bundle(
    pool: &PgPool,
    frontiers: &[NaiveDate],
    calendar_end: NaiveDate,
) -> owner_beta_daily_support::TestResult<
    Vec<(serde_json::Value, serde_json::Value, serde_json::Value)>,
> {
    use serde_json::json;

    if frontiers.is_empty() {
        return Err("fixture requires at least one daily frontier".into());
    }
    let base_frontier = NaiveDate::from_ymd_opt(2026, 8, 28).ok_or("invalid base frontier")?;
    let base: Vec<String> = sqlx::query_scalar(
        "SELECT d::text FROM (SELECT date '2016-08-29'+n d FROM generate_series(0,2450) n UNION ALL SELECT date '2026-08-28') x ORDER BY d",
    )
    .fetch_all(pool)
    .await?;
    let policy = daily_0060_policy();
    let policy_sha256 = daily_0060_policy_sha256(&policy)?;
    let mut daily_sources = Vec::new();
    let mut bundles = Vec::new();
    let mut total_calendar_days = 0usize;
    let mut previous = base_frontier;

    for (index, frontier) in frontiers.iter().enumerate() {
        let frontier_text = frontier.to_string();
        let previous_text = previous.to_string();
        let interval_start = previous.succ_opt().ok_or("calendar date overflow")?;
        let is_last = index + 1 == frontiers.len();
        let projection_end = if is_last { calendar_end } else { *frontier };
        let calendar = daily_0060_file_fixture(
            "calendar",
            &frontier_text,
            &format!("calendar-{frontier}.json"),
            "quotations/chk-holiday",
            "CTCA0903R",
            vec![
                ("BASS_DT", frontier.format("%Y%m%d").to_string()),
                ("CTX_AREA_FK", String::new()),
                ("CTX_AREA_NK", String::new()),
            ],
        );

        let mut days = Vec::new();
        let mut bindings = Vec::new();
        let mut documents = Vec::new();
        let mut date = interval_start;
        let mut ordinal = 0usize;
        while date <= projection_end {
            let date_text = date.to_string();
            let session_type = if date == *frontier || (is_last && date == calendar_end) {
                "TRADING"
            } else {
                "CLOSED"
            };
            days.push(json!({
                "session_date": date_text,
                "session_type": session_type,
                "evidence_kind": if date == *frontier { "REQUESTED_TARGET" } else { "DERIVED_SURROUNDING" },
                "source_row_ordinal": ordinal,
                "source_row_sha256": daily_0060_hash_value('4')
            }));
            if date <= *frontier {
                bindings.push(json!({
                    "civil_date": date_text,
                    "session_type": session_type,
                    "exchange": "KRX",
                    "timezone": "Asia/Seoul",
                    "source_file": calendar.clone(),
                    "normalized_document_sha256": daily_0060_hash_value('5'),
                    "legacy_projection": null
                }));
                documents.push(json!({
                    "kind": "calendar",
                    "session_date": date_text,
                    "normalizer_version": "daily-raw-reconstruction-v1",
                    "sha256": daily_0060_hash_value('5'),
                    "size_bytes": 1,
                    "row_count": 1,
                    "source_files": [daily_0060_file_key_fixture(&calendar)],
                    "source_evidence_sha256": daily_0060_hash_value('6')
                }));
                total_calendar_days += 1;
            }
            ordinal += 1;
            date = date.succ_opt().ok_or("calendar date overflow")?;
        }

        let mut bars = Vec::new();
        let mut refs = Vec::new();
        for instrument in policy["instruments"]
            .as_array()
            .ok_or("fixture instruments")?
        {
            let symbol = instrument
                .as_str()
                .ok_or("fixture symbol")?
                .split('.')
                .next()
                .ok_or("fixture symbol")?;
            bars.push(daily_0060_file_fixture(
                "bars",
                &frontier_text,
                &format!("bars-{symbol}.json"),
                "quotations/inquire-daily-itemchartprice",
                "FHKST03010100",
                vec![
                    ("FID_COND_MRKT_DIV_CODE", "J".into()),
                    ("FID_INPUT_ISCD", symbol.into()),
                    ("FID_INPUT_DATE_1", frontier.format("%Y%m%d").to_string()),
                    ("FID_INPUT_DATE_2", frontier.format("%Y%m%d").to_string()),
                    ("FID_PERIOD_DIV_CODE", "D".into()),
                    ("FID_ORG_ADJ_PRC", "1".into()),
                ],
            ));
            refs.push(daily_0060_file_fixture(
                "reference",
                &frontier_text,
                &format!("reference-{symbol}.json"),
                "quotations/inquire-price",
                "FHKST01010100",
                vec![
                    ("FID_COND_MRKT_DIV_CODE", "J".into()),
                    ("FID_INPUT_ISCD", symbol.into()),
                ],
            ));
        }

        let mut actions = Vec::new();
        let mut pages = Vec::new();
        for (class, path, tr, extras) in [
            (
                "paidin-subscription",
                "paidin-capin",
                "HHKDB669100C0",
                vec![("GB1", "1".into())],
            ),
            (
                "paidin-record",
                "paidin-capin",
                "HHKDB669100C0",
                vec![("GB1", "2".into())],
            ),
            ("bonus-issue", "bonus-issue", "HHKDB669101C0", vec![]),
            (
                "dividend",
                "dividend",
                "HHKDB669102C0",
                vec![("GB1", "0".into()), ("HIGH_GB", String::new())],
            ),
            ("merger-split", "merger-split", "HHKDB669104C0", vec![]),
            (
                "reverse-split",
                "rev-split",
                "HHKDB669105C0",
                vec![("MARKET_GB", "0".into())],
            ),
            ("capital-decrease", "cap-dcrs", "HHKDB669106C0", vec![]),
        ] {
            let mut query = vec![
                ("CTS", String::new()),
                ("F_DT", interval_start.format("%Y%m%d").to_string()),
                ("T_DT", frontier.format("%Y%m%d").to_string()),
                ("SHT_CD", String::new()),
            ];
            query.extend(extras);
            let page = daily_0060_file_fixture(
                "corporate_actions",
                &frontier_text,
                &format!("{class}-{frontier}.json"),
                &format!("ksdinfo/{path}"),
                tr,
                query,
            );
            actions.push(json!({
                "logical_class": class,
                "scope": "whole_market",
                "symbol": null,
                "range_start": interval_start.to_string(),
                "range_end": frontier_text,
                "pages": [page],
                "cash_dividends": [],
                "cash_dividend_rows_sha256": "sha256:4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945"
            }));
            pages.push(page);
        }
        for (kind, files, rows) in [
            ("bars", &bars, 11),
            ("reference", &refs, 11),
            ("corporate_actions", &pages, 0),
        ] {
            documents.push(json!({
                "kind": kind,
                "session_date": frontier_text,
                "normalizer_version": "daily-raw-reconstruction-v1",
                "sha256": daily_0060_hash_value('7'),
                "size_bytes": 1,
                "row_count": rows,
                "source_files": files.iter().map(daily_0060_file_key_fixture).collect::<Vec<_>>(),
                "source_evidence_sha256": daily_0060_hash_value('8')
            }));
        }

        daily_sources.push(json!({
            "session_date": frontier_text,
            "previous_frontier": previous_text,
            "instruments": policy["instruments"],
            "bars": bars,
            "reference": refs,
            "calendar": bindings,
            "actions": actions,
            "normalized_documents": documents
        }));
        let mut sessions = base.clone();
        sessions.extend(frontiers[..=index].iter().map(ToString::to_string));
        let session_count = sessions.len();
        let added_session_count = index + 1;
        let normalized_document_count = 3 * added_session_count + total_calendar_days;
        let fixture_hash = format!("sha256:{:064x}", index + 1);
        let manifest = json!({
            "schema": "owner-beta-daily-etf11-input-v1",
            "capability": "PRICE_RETURN_ONLY",
            "audience": "OWNER_ONLY",
            "vendor_snapshot": true,
            "strict_pit": false,
            "base": policy["base"],
            "parent_admission_sha256": null,
            "range_start": "2016-08-29",
            "range_end": frontier_text,
            "instruments": policy["instruments"],
            "sessions": sessions,
            "daily_sources": daily_sources.clone(),
            "bars": {
                "file": "bars.ndjson",
                "sha256": daily_0060_hash_value('9'),
                "size_bytes": 1,
                "row_count": 11 * session_count
            },
            "normalization": {
                "file": "normalization.json",
                "sha256": daily_0060_hash_value('9'),
                "size_bytes": 1,
                "row_count": normalized_document_count
            },
            "policy_sha256": policy_sha256,
            "materializer_version": "daily-price-only-v1",
            "code_commit": "0".repeat(40),
            "content_sha256": fixture_hash
        });
        let admission = json!({
            "schema": "owner-beta-daily-etf11-admission-v1",
            "content_sha256": fixture_hash,
            "manifest_sha256": fixture_hash,
            "policy_sha256": policy_sha256,
            "parent_admission_sha256": null,
            "base": policy["base"],
            "verifier_code_commit": "0".repeat(40),
            "normalizer_version": "daily-raw-reconstruction-v1",
            "evidence_sha256": fixture_hash,
            "counts": {
                "instrument_count": 11,
                "session_count": session_count,
                "bar_count": 11 * session_count,
                "added_session_count": added_session_count,
                "source_file_count": 30 * added_session_count,
                "calendar_row_count": total_calendar_days,
                "action_chain_count": 7 * added_session_count,
                "action_page_count": 7 * added_session_count,
                "cash_dividend_row_count": 0,
                "normalized_document_count": normalized_document_count
            }
        });
        bundles.push((
            json!({
                "admission_sha256": fixture_hash,
                "source_frontier_sha256": fixture_hash,
                "admission": admission,
                "manifest": manifest
            }),
            calendar,
            json!(days),
        ));
        previous = *frontier;
    }
    Ok(bundles)
}
fn check_current_command(
    h: &common::Harness,
    config_path: &Path,
    config_sha256: &str,
    config_id: uuid::Uuid,
    schema: &str,
    run_id: uuid::Uuid,
) -> Output {
    Command::new(SIGNAL_BIN)
        .args(["--schema", schema, "--check-current", &run_id.to_string()])
        .env_clear()
        .env("DATABASE_URL", &h.app_url)
        .env(
            "VTS_STRATEGY_SIGNAL_OWNER_USER_ID",
            h.owner.user_id.to_string(),
        )
        .env(
            "VTS_STRATEGY_SIGNAL_STRATEGY_CONFIG_ID",
            config_id.to_string(),
        )
        .env("PRICE_BETA_DAILY_CONFIG_FILE", config_path)
        .env("PRICE_BETA_DAILY_CONFIG_SHA256", config_sha256)
        .env("OWNER_BETA_ACCESS_MODE", "owner_only")
        .env("OWNER_BETA_PRICE_INPUT_MODE", "sealed_v1")
        .env("OWNER_BETA_DAILY_MODE", "owner_only")
        .env("PRICE_BETA_DAILY_MODE", "owner_only")
        .output()
        .expect("compiled vts-strategy-signal check-current starts")
}

async fn publish_relative_momentum_fixture(
    h: &common::Harness,
    worker: &PgPool,
    queue: &JobQueue,
    reserved_run: uuid::Uuid,
) -> Result<uuid::Uuid, Box<dyn Error + Send + Sync>> {
    let claim = queue
        .claim_next_for(
            "vts-signal-v2-check-current",
            OWNER_BETA_PRICE_RECOMMENDATION_JOB_TYPE,
        )
        .await?
        .ok_or("daily recommendation job was not queued")?;
    let run_id = claim.job.payload_json["run_id"]
        .as_str()
        .ok_or("queued recommendation has no run id")?
        .parse::<uuid::Uuid>()?;
    assert_eq!(run_id, reserved_run);

    let selected_symbols = ["069500", "102110", "114260"];
    let mut tx = worker.begin().await?;
    queue.lock_claim_in(&mut tx, &claim).await?;
    let allowed: bool = sqlx::query_scalar("SELECT public.lock_owner_beta_daily_run_gate($1)")
        .bind(run_id)
        .fetch_one(&mut *tx)
        .await?;
    assert!(allowed);
    for symbol in market_data::KR_ETF_CORE_SYMBOLS {
        let rank = selected_symbols
            .iter()
            .position(|selected| *selected == symbol)
            .map(|index| index as i32 + 1);
        let selected = rank.is_some();
        let weight = if selected { "0.333300" } else { "0.000000" };
        let reason = if selected {
            "SELECTED_TOP_N"
        } else {
            "NOT_SELECTED_BEYOND_TOP_N"
        };
        sqlx::query(
            "INSERT INTO owner_beta_recommendation_items(\
               recommendation_run_id,owner_user_id,instrument_id,rank,target_weight,reason_codes,\
               factors_json,excluded,exclusion_reason\
             ) VALUES($1,$2,$3,$4,$5::numeric,$6,'{}',$7,$8)",
        )
        .bind(run_id)
        .bind(h.owner.user_id)
        .bind(format!("{symbol}.KRX"))
        .bind(rank)
        .bind(weight)
        .bind(serde_json::json!([reason]))
        .bind(!selected)
        .bind((!selected).then_some(reason))
        .execute(&mut *tx)
        .await?;
    }
    sqlx::query(
        "UPDATE owner_beta_recommendation_runs \
         SET status='SUCCEEDED',factor_snapshot_sha256=$2,target_snapshot_sha256=$3,\
             cash_weight=$4::numeric,error_code=NULL WHERE id=$1",
    )
    .bind(run_id)
    .bind(format!("sha256:{}", "7".repeat(64)))
    .bind(format!("sha256:{}", "8".repeat(64)))
    .bind("0.000100")
    .execute(&mut *tx)
    .await?;
    let settled = queue.settle_success_in(&mut tx, &claim).await?;
    assert!(
        matches!(settled, job_queue::SettleResult::Committed(job) if job.status == JobStatus::Succeeded)
    );
    tx.commit().await?;
    Ok(run_id)
}

#[tokio::test]
async fn real_postgres_v2_check_current_accepts_multi_etf_relative_momentum_and_rejects_v1() {
    owner_beta_daily_support::run(
        "vts_signal_v2_check_current",
        DailyProcessMode::OwnerOnly,
        |h| async move {
            let version_num: i32 = sqlx::query_scalar::<_, String>("SHOW server_version_num")
                .fetch_one(&h.owner_pool)
                .await?
                .parse()?;
            assert!(
                version_num >= 160_000,
                "integration DB must be PostgreSQL 16 or newer"
            );
            let migration_count: i64 =
                sqlx::query_scalar("SELECT count(*) FROM public._sqlx_migrations WHERE success")
                    .fetch_one(&h.owner_pool)
                    .await?;
            assert!(
                migration_count >= 76,
                "integration DB has current migrations"
            );

            h.seed_shared(
                "INSERT INTO strategies(id,display_name,description,risk_description,state) \
                 VALUES('relative_momentum','Relative Momentum','top ETF momentum','momentum risk','Validated') \
                 ON CONFLICT(id) DO NOTHING",
            )
            .await;
            h.seed_shared(
                "INSERT INTO strategy_versions(id,strategy_id,version,required_factors,min_lookback,supported_market,cadence) \
                 VALUES(gen_random_uuid(),'relative_momentum','1.0.0','[\"momentum\"]'::jsonb,12,'KRX','daily') \
                 ON CONFLICT(strategy_id,version) DO NOTHING",
            )
            .await;
            h.seed_shared(
                "INSERT INTO strategy_parameter_schemas(id,strategy_id,version,schema_json) \
                 VALUES(gen_random_uuid(),'relative_momentum','1.0.0', \
                   '{\"type\":\"object\",\"properties\":{\"lookback_months\":{\"type\":\"integer\",\"minimum\":1,\"maximum\":120},\"top_n\":{\"type\":\"integer\",\"minimum\":2,\"maximum\":11}},\"additionalProperties\":false,\"required\":[\"lookback_months\",\"top_n\"]}'::jsonb) \
                 ON CONFLICT(strategy_id,version) DO NOTHING",
            )
            .await;

            let response = h
                .post(
                    "/api/v1/strategies/relative_momentum/configs",
                    Some(&h.owner),
                    true,
                    serde_json::json!({
                        "strategy_version": "1.0.0",
                        "config": {"lookback_months": 12, "top_n": 3},
                        "is_active": true,
                        "owner_beta_daily_enabled": true
                    }),
                )
                .await;
            assert_eq!(response.status(), StatusCode::CREATED);
            let config_body = common::Harness::body_json(response).await;
            let config_id = config_body["id"]
                .as_str()
                .expect("created strategy config id")
                .parse::<uuid::Uuid>()?;

            let as_of = ready_vts_signal_input(&h).await?;
            let (worker, queue, reserved_run) = owner_beta_daily_support::reserve(&h).await?;
            let run_id =
                publish_relative_momentum_fixture(&h, &worker, &queue, reserved_run).await?;

            let config_root = tempfile::tempdir()?;
            #[cfg(unix)]
            fs::set_permissions(config_root.path(), fs::Permissions::from_mode(0o700))?;
            let (config_path, config_sha256) =
                write_daily_process_config(&h, config_root.path()).await?;

            let policy_sha256: String = sqlx::query_scalar(
                "SELECT policy_sha256 FROM owner_beta_daily_control \
                 WHERE owner_user_id=$1 AND id='etf11'",
            )
            .bind(h.owner.user_id)
            .fetch_one(&h.owner_pool)
            .await?;
            let repository =
                api_server::repos::owner_beta::OwnerBetaRecommendationRepo::new(h.app_pool.clone());
            let calendar = repository
                .read_vts_signal_calendar(&h.owner.actor(), &policy_sha256, as_of)
                .await?;
            let seoul = chrono::FixedOffset::east_opt(9 * 60 * 60).expect("Seoul offset");
            let local = calendar.observed_at.with_timezone(&seoul);
            let cutoff = NaiveTime::from_hms_opt(16, 30, 0).expect("calendar cutoff");
            let expected_execution_date = as_of.succ_opt().expect("next session date");
            assert_eq!(calendar.execution_date, expected_execution_date);

            let v2 =
                check_current_command(&h, &config_path, &config_sha256, config_id, "v2", run_id);
            let after_check = repository
                .read_vts_signal_calendar(&h.owner.actor(), &policy_sha256, as_of)
                .await?;
            let after_local = after_check.observed_at.with_timezone(&seoul);
            let cutoff_crossed = calendar.today != after_check.today
                || (local.time() < cutoff && after_local.time() >= cutoff);
            if calendar.execution_date == calendar.today
                && local.time() < cutoff
                && !cutoff_crossed
            {
                eprintln!("VTS_V2_CHECK_CURRENT_BRANCH=pre_cutoff_current");
                assert!(v2.status.success(), "v2 check-current failed: {v2:?}");
                assert!(v2.stdout.is_empty());
                assert!(v2.stderr.is_empty());
            } else if cutoff_crossed {
                assert!(
                    v2.status.success()
                        || (v2.status.code() == Some(1)
                            && v2.stdout.is_empty()
                            && v2.stderr == b"VTS_SIGNAL_UNAVAILABLE\n"),
                    "cutoff-crossing check has an invalid result: {v2:?}"
                );
            } else {
                assert_eq!(v2.status.code(), Some(1));
                assert!(v2.stdout.is_empty());
                assert_eq!(v2.stderr, b"VTS_SIGNAL_UNAVAILABLE\n");
            }

            let v1 =
                check_current_command(&h, &config_path, &config_sha256, config_id, "v1", run_id);
            assert_eq!(v1.status.code(), Some(1));
            assert!(v1.stdout.is_empty());
            assert_eq!(v1.stderr, b"VTS_SIGNAL_UNAVAILABLE\n");

            let wrong_run = uuid::Uuid::new_v4();
            let wrong =
                check_current_command(&h, &config_path, &config_sha256, config_id, "v2", wrong_run);
            assert_eq!(wrong.status.code(), Some(1));
            assert!(wrong.stdout.is_empty());
            assert_eq!(wrong.stderr, b"VTS_SIGNAL_UNAVAILABLE\n");

            drop(queue);
            worker.close().await;
            Ok(())
        },
    )
    .await;
}

#[tokio::test]
/// Full schema-v2 replay calls `approve_historical_price_only_artifact`, which enforces the compiled-in V3 base SHA-256 pin.
/// This test remains for Owner-mounted V3 artifacts and sealed Daily-chain environments.
async fn real_postgres_sealed_chain_emits_multi_etf_positive_v2_and_passes_vts_parser() {
    let names = [
        "VTS_STRATEGY_SIGNAL_V2_TEST_DATABASE_URL",
        "VTS_STRATEGY_SIGNAL_V2_TEST_OWNER_USER_ID",
        "VTS_STRATEGY_SIGNAL_V2_TEST_STRATEGY_CONFIG_ID",
        "VTS_STRATEGY_SIGNAL_V2_TEST_DAILY_CONFIG_FILE",
        "VTS_STRATEGY_SIGNAL_V2_TEST_DAILY_CONFIG_SHA256",
        "VTS_STRATEGY_SIGNAL_V2_TEST_PUBLISHED_RUN_ID",
    ];
    let Some(values) = names
        .iter()
        .map(|name| required(name))
        .collect::<Option<Vec<_>>>()
    else {
        eprintln!(
            "SKIP: isolated PostgreSQL 16+ and sealed Daily-chain fixture variables are not configured"
        );
        return;
    };
    let [
        database_url,
        owner_id,
        config_id,
        daily_config,
        daily_config_sha,
        run_id,
    ] = values.as_slice()
    else {
        panic!("fixture variable set is invalid");
    };
    let owner_id = uuid::Uuid::parse_str(owner_id).expect("fixture Owner UUID is valid");
    let config_id = uuid::Uuid::parse_str(config_id).expect("fixture strategy UUID is valid");
    let run_id = uuid::Uuid::parse_str(run_id).expect("fixture publication UUID is valid");

    let options = database_url
        .parse::<PgConnectOptions>()
        .unwrap_or_else(|_| panic!("fixture database URL parses"))
        .log_statements(tracing::log::LevelFilter::Off);
    let pool = PgPoolOptions::new()
        .max_connections(1)
        .connect_with(options)
        .await
        .unwrap_or_else(|_| panic!("isolated fixture PostgreSQL is reachable"));
    let version_num: i32 = sqlx::query_scalar::<_, String>("SHOW server_version_num")
        .fetch_one(&pool)
        .await
        .expect("fixture PostgreSQL version number is readable")
        .parse()
        .expect("fixture PostgreSQL version number is an integer");
    assert!(
        version_num >= 160_000,
        "fixture must use PostgreSQL 16 or newer"
    );
    let migrations: i64 =
        sqlx::query_scalar("SELECT count(*) FROM public._sqlx_migrations WHERE success")
            .fetch_one(&pool)
            .await
            .expect("fixture migration ledger is readable");
    assert!(
        migrations >= 76,
        "fixture must include the current migrations"
    );
    pool.close().await;

    let mut signal = Command::new(SIGNAL_BIN)
        .args(["--schema", "v2"])
        .env_clear()
        .env("DATABASE_URL", database_url)
        .env("VTS_STRATEGY_SIGNAL_OWNER_USER_ID", owner_id.to_string())
        .env(
            "VTS_STRATEGY_SIGNAL_STRATEGY_CONFIG_ID",
            config_id.to_string(),
        )
        .env("PRICE_BETA_DAILY_CONFIG_FILE", daily_config)
        .env("PRICE_BETA_DAILY_CONFIG_SHA256", daily_config_sha)
        .env("OWNER_BETA_ACCESS_MODE", "owner_only")
        .env("OWNER_BETA_PRICE_INPUT_MODE", "sealed_v1")
        .env("OWNER_BETA_DAILY_MODE", "owner_only")
        .env("PRICE_BETA_DAILY_MODE", "owner_only")
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .expect("compiled vts-strategy-signal binary starts");
    let mut signal_stdout = Vec::new();
    signal
        .stdout
        .take()
        .expect("signal stdout is captured")
        .read_to_end(&mut signal_stdout)
        .expect("signal stdout is captured without displaying it");
    let status = signal.wait().expect("vts-strategy-signal child is reaped");
    assert!(
        status.success(),
        "schema v2 binary signal execution succeeds"
    );

    let wire: Value =
        serde_json::from_slice(&signal_stdout).expect("schema v2 binary emits one JSON signal");
    assert_eq!(wire["schema"], "lagrange-vts-strategy-signal-v2");
    assert_eq!(wire["strategy_config_id"], config_id.to_string());
    assert_eq!(wire["published_run_id"], run_id.to_string());
    assert_eq!(wire["strategy_id"], "relative_momentum");
    let targets = wire["targets"]
        .as_array()
        .expect("ETF11 targets are an array");
    assert_eq!(targets.len(), 11);
    let positive = targets
        .iter()
        .filter(|target| {
            target["weight"]
                .as_str()
                .and_then(weight_ppm)
                .is_some_and(|weight| weight > 0)
        })
        .count();
    assert!(
        positive >= 2,
        "fixture publication has multi-ETF positive weights"
    );
    let invested_ppm: i64 = targets
        .iter()
        .map(|target| {
            weight_ppm(target["weight"].as_str().expect("target weight is text"))
                .expect("target weight uses six decimal places")
        })
        .sum();
    let cash_ppm = weight_ppm(wire["cash_weight"].as_str().expect("cash weight is text"))
        .expect("cash weight uses six decimal places");
    assert_eq!(invested_ppm + cash_ppm, 1_000_000);

    let vts_repo = required("VTS_STRATEGY_SIGNAL_V2_TEST_VTS_REPO")
        .unwrap_or_else(|| DEFAULT_VTS_REPO.to_owned());
    let parser_module = PathBuf::from(&vts_repo).join("vts/auto_signal.py");
    assert!(
        parser_module.is_file(),
        "cross-repository VTS parser is present"
    );

    let mut parser = Command::new("python3")
        .arg("-c")
        .arg("import sys; sys.path.insert(0, sys.argv[1]); from vts.auto_signal import parse_portfolio_signal; parse_portfolio_signal(sys.stdin.buffer.read()); print('VTS_PARSE_PORTFOLIO_SIGNAL_PASS')")
        .arg(&vts_repo)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .expect("cross-repository portfolio parser starts");
    parser
        .stdin
        .take()
        .expect("parser stdin is available")
        .write_all(&signal_stdout)
        .expect("captured signal bytes are sent only to the parser");
    let parsed = parser
        .wait_with_output()
        .expect("cross-repository parser is reaped");
    assert!(
        parsed.status.success(),
        "cross-repository VTS parser accepts the signal"
    );
    assert_eq!(parsed.stdout, b"VTS_PARSE_PORTFOLIO_SIGNAL_PASS\n");

    let current = Command::new(SIGNAL_BIN)
        .args(["--schema", "v2", "--check-current", &run_id.to_string()])
        .env_clear()
        .env("DATABASE_URL", database_url)
        .env("VTS_STRATEGY_SIGNAL_OWNER_USER_ID", owner_id.to_string())
        .env(
            "VTS_STRATEGY_SIGNAL_STRATEGY_CONFIG_ID",
            config_id.to_string(),
        )
        .env("PRICE_BETA_DAILY_CONFIG_FILE", daily_config)
        .env("PRICE_BETA_DAILY_CONFIG_SHA256", daily_config_sha)
        .env("OWNER_BETA_ACCESS_MODE", "owner_only")
        .env("OWNER_BETA_PRICE_INPUT_MODE", "sealed_v1")
        .env("OWNER_BETA_DAILY_MODE", "owner_only")
        .env("PRICE_BETA_DAILY_MODE", "owner_only")
        .output()
        .expect("compiled vts-strategy-signal current-publication check starts");
    assert!(
        current.status.success(),
        "schema v2 check-current accepts the publication"
    );
    assert!(
        current.stdout.is_empty(),
        "check-current emits no signal payload"
    );
}
