use super::*;

const UP: &str =
    include_str!("../../../../migrations/0072_owner_beta_daily_admission_revalidation.up.sql");
const DOWN: &str =
    include_str!("../../../../migrations/0072_owner_beta_daily_admission_revalidation.down.sql");

pub(super) async fn inflight_admission_revalidation(db: &Daily0060Db) -> Daily0060Result {
    db.control(true).await?;
    let config = db.config(true).await?;
    let verified_receipt = db.slot().await?;
    let end = db.expected().await?;
    let (input, calendar, days) = daily_0060_bundle(db, &end).await?;
    assert_eq!(
        db.project(verified_receipt, &calendar, &days).await?,
        "PROJECTED"
    );
    assert_eq!(db.admit(verified_receipt, &input).await?, "ADMITTED");
    sqlx::query("CREATE TABLE public.validation_daily_clock(wall_time timestamp NOT NULL)")
        .execute(&db.owner)
        .await?;
    sqlx::query("INSERT INTO public.validation_daily_clock VALUES($1::text::date+time '16:30:00')")
        .bind(&end)
        .execute(&db.owner)
        .await?;
    sqlx::raw_sql(
        "CREATE OR REPLACE FUNCTION public.daily_0060_expected(c public.owner_beta_daily_control)
         RETURNS date LANGUAGE sql SET search_path=pg_catalog,pg_temp
         AS $$ SELECT public.daily_0060_expected_at(c,(SELECT wall_time FROM public.validation_daily_clock)) $$",
    )
    .execute(&db.owner)
    .await?;

    let (run, job, disposition) = db.reserve(config, &input).await?;
    assert_eq!(disposition, "RESERVED");
    let run = run.ok_or("daily run")?;
    let job = job.ok_or("daily job")?;
    db.claim(job).await?;

    let revalidation_receipt = db.next_slot().await?;
    let reservation_witness: (bool, bool, bool, bool, bool) = sqlx::query_as(
        "SELECT verified.admission_sha256=reservation.admission_sha256,
                verified.completed_at<=reservation.created_at,
                verified.completed_at>=reservation.created_at-interval '180 seconds',
                revalidation.started_at>reservation.created_at,
                revalidation.completed_at IS NULL AND revalidation.result_code IS NULL
         FROM owner_beta_daily_reservations reservation
         JOIN owner_beta_daily_poll_receipts verified ON verified.receipt_id=$2
         JOIN owner_beta_daily_poll_state state ON state.stage='ADMISSION'
         JOIN owner_beta_daily_poll_receipts revalidation
           ON revalidation.receipt_id=state.latest_receipt_id AND revalidation.receipt_id=$3
         WHERE reservation.run_id=$1",
    )
    .bind(run)
    .bind(verified_receipt)
    .bind(revalidation_receipt)
    .fetch_one(&db.owner)
    .await?;
    assert_eq!(reservation_witness, (true, true, true, true, true));

    // The predecessor gate denies the in-flight scan with its ordinary error.
    daily_0060_expect_state(
        sqlx::query("SELECT lock_owner_beta_daily_run_gate($1)")
            .bind(run)
            .execute(&db.worker)
            .await
            .map_err(Into::into),
        "23514",
    );

    // Apply 0072 against the exact 0071 source and check only the transient case.
    let mut up = db.owner.begin().await?;
    sqlx::raw_sql(UP).execute(&mut *up).await?;
    up.commit().await?;
    expect_gate_state(&db.worker, run, "LR001").await;
    assert_no_publication_claim(db, run).await?;

    // A prior receipt outside the original reservation's freshness window is
    // not enough to turn the new error into an in-flight wait signal.
    let mut expired_previous = db.owner.begin().await?;
    sqlx::query(
        "UPDATE owner_beta_daily_poll_receipts verified
         SET started_at=reservation.created_at-interval '182 seconds',
             completed_at=reservation.created_at-interval '181 seconds'
         FROM owner_beta_daily_reservations reservation
         WHERE reservation.run_id=$1
           AND verified.receipt_id=$2
           AND verified.stage='ADMISSION'",
    )
    .bind(run)
    .bind(verified_receipt)
    .execute(&mut *expired_previous)
    .await?;
    expect_gate_state_on(&mut expired_previous, run, "23514").await;
    expired_previous.rollback().await?;

    // A current receipt with a mismatched activation epoch stays fail-closed.
    let mut mismatched_receipt = db.owner.begin().await?;
    sqlx::query(
        "UPDATE owner_beta_daily_poll_receipts SET activation_epoch=activation_epoch+1
         WHERE receipt_id=$1",
    )
    .bind(revalidation_receipt)
    .execute(&mut *mismatched_receipt)
    .await?;
    expect_gate_state_on(&mut mismatched_receipt, run, "23514").await;
    mismatched_receipt.rollback().await?;

    // Missing the current expected date cannot enter the transient branch.
    let mut missing_expected = db.owner.begin().await?;
    sqlx::raw_sql(
        "ALTER TABLE owner_beta_daily_calendar_days DISABLE TRIGGER USER;
         DELETE FROM owner_beta_daily_calendar_days;
         ALTER TABLE owner_beta_daily_calendar_days ENABLE TRIGGER USER",
    )
    .execute(&mut *missing_expected)
    .await?;
    expect_gate_state_on(&mut missing_expected, run, "23514").await;
    missing_expected.rollback().await?;

    // The down migration restores the predecessor gate exactly.
    let mut down = db.owner.begin().await?;
    sqlx::raw_sql(DOWN).execute(&mut *down).await?;
    down.commit().await?;
    expect_gate_state(&db.worker, run, "23514").await;

    // Apply through the repository migration runner and check the registered
    // migration ledger includes 0072 exactly once.
    MIGRATOR.run_to(72, &db.owner).await?;
    expect_gate_state(&db.worker, run, "LR001").await;
    let ledger: (i64, Option<i64>) =
        sqlx::query_as("SELECT count(*)::bigint,max(version) FROM _sqlx_migrations WHERE success")
            .fetch_one(&db.owner)
            .await?;
    assert_eq!(ledger, (72, Some(72)));

    // A later completed VERIFIED recheck for the same pin may precede another
    // in-flight revalidation; the worker still has to wait and re-run the gate.
    assert_eq!(db.admit(revalidation_receipt, &input).await?, "REPLAY");
    let next_revalidation = db.next_slot().await?;
    expect_gate_state(&db.worker, run, "LR001").await;
    assert_no_publication_claim(db, run).await?;

    // Revoked evidence and a completed terminal receipt retain ordinary errors.
    assert!(
        sqlx::query_scalar::<_, bool>("SELECT revoke_owner_beta_daily_input($1,$2)",)
            .bind(input["admission_sha256"].as_str().ok_or("admission hash")?)
            .bind(daily_0060_hash_value('9'))
            .fetch_one(&db.owner)
            .await?
    );
    expect_gate_state(&db.worker, run, "23514").await;
    sqlx::query("SELECT finish_owner_beta_daily_admission_poll($1,'INPUT_PENDING',NULL)")
        .bind(next_revalidation)
        .execute(&db.admitter)
        .await?;
    expect_gate_state(&db.worker, run, "23514").await;
    assert_no_publication_claim(db, run).await?;

    Ok(())
}

async fn expect_gate_state(pool: &PgPool, run: Uuid, state: &str) {
    daily_0060_expect_state(
        sqlx::query("SELECT lock_owner_beta_daily_run_gate($1)")
            .bind(run)
            .execute(pool)
            .await
            .map_err(Into::into),
        state,
    );
}

async fn expect_gate_state_on(connection: &mut sqlx::PgConnection, run: Uuid, state: &str) {
    daily_0060_expect_state(
        sqlx::query("SELECT lock_owner_beta_daily_run_gate($1)")
            .bind(run)
            .execute(connection)
            .await
            .map_err(Into::into),
        state,
    );
}

async fn assert_no_publication_claim(db: &Daily0060Db, run: Uuid) -> Daily0060Result {
    let (claims, items): (i64, i64) = sqlx::query_as(
        "SELECT (SELECT count(*) FROM owner_beta_daily_publication_claims WHERE run_id=$1),
                (SELECT count(*) FROM owner_beta_recommendation_items WHERE recommendation_run_id=$1)",
    )
    .bind(run)
    .fetch_one(&db.owner)
    .await?;
    assert_eq!((claims, items), (0, 0));
    Ok(())
}
