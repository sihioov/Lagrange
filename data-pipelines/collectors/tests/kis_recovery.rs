mod common;

use std::collections::HashMap;
use std::error::Error as _;
use std::os::unix::fs::PermissionsExt;
use std::sync::Mutex;

use async_trait::async_trait;
use collectors::{
    CalendarPublicationSink, FailureClass, PipelineError, PipelineStage, PostgresPublicationSink,
    PublicationSink, PublicationState, PublishOutcome, RecoveryScope, SinkError,
    ensure_kis_calendar_source, ingest_normalize_publish_kis,
    ingest_normalize_publish_kis_historical_range,
    ingest_normalize_publish_kis_with_calendar_source, publish_retained_kis_eod,
    recover_kis_normalization, recover_unpublished_normalized_for_date, recover_unpublished_scope,
};
use domain::{BatchId, TradingDate, UtcTimestamp};
use kis_client::{KisError, MarketDataReply};
use market_data::contract::{
    FetchMode, MARKET_KR, PROVIDER_KIS, PROVIDER_KIS_CALENDAR, PROVIDER_KIS_CALENDAR_NORMALIZED,
    PROVIDER_KIS_NORMALIZED, RawEnvelope, RequestMetadata, ResponseKind,
};
use market_data::ingest::{
    IngestError, IngestRequest, ingest_kis_action_range, ingest_kis_bundle,
    ingest_kis_calendar_with_batch_id, ingest_kis_raw_eod_with_calendar_source,
};
use market_data::normalize::NormalizeError;
use market_data::provider::FetchRequest;
use market_data::providers::kis::{KR_ETF_CORE_SYMBOLS, KisActionRangeScope};
use market_data::providers::kis::{KisProvider, KisRead};
use market_data::publication::{CalendarPublicationBundle, PublicationBundle};
use market_data::storage::{BatchSpec, ManifestEntry, RawStore, StoreError};
use serde_json::{Value, json};
use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};
use tempfile::TempDir;

const TARGET_DATE: &str = "2026-08-14";
const OTHER_DATE: &str = "2026-08-13";
const RANGE_SECOND_DATE: &str = "2026-08-15";
const RETRIEVED_AT: &str = "2026-08-14T08:00:00Z";

#[derive(Debug, Clone)]
struct CashKisRead(FakeKisRead);

impl KisRead for CashKisRead {
    async fn get(
        &self,
        path: &str,
        tr: &str,
        query: &[(String, String)],
        continuation: Option<&str>,
    ) -> Result<MarketDataReply, KisError> {
        // The EOD bundle queries KSD per symbol: only the 069500 dividend GET
        // reports the cash dividend, every other symbol answers empty.
        let for_069500 = query
            .iter()
            .any(|(key, value)| key == "SHT_CD" && value == "069500");
        if path.ends_with("/dividend") && for_069500 {
            self.0.calls.fetch_add(1, Ordering::SeqCst);
            return Ok(MarketDataReply {
                body: serde_json::to_vec(&json!({"rt_cd":"0","output1":[{
                    "sht_cd":"069500","record_date":"20260814","divi_kind":"",
                    "face_val":"1000","per_sto_divi_amt":"10","divi_rate":"1",
                    "stk_divi_rate":"0","divi_pay_dt":"","stk_div_pay_dt":"",
                    "odd_pay_dt":"","stk_kind":"주식","high_divi_gb":""
                }]}))
                .unwrap(),
                continuation: Some("E".into()),
            });
        }
        self.0.get(path, tr, query, continuation).await
    }
}

#[derive(Debug, Clone)]
struct BonusKisRead(FakeKisRead, &'static str);

impl KisRead for BonusKisRead {
    async fn get(
        &self,
        path: &str,
        tr: &str,
        query: &[(String, String)],
        continuation: Option<&str>,
    ) -> Result<MarketDataReply, KisError> {
        let mut reply = self.0.get(path, tr, query, continuation).await?;
        let symbol = FakeKisRead::query_value(query, "SHT_CD");
        if path.ends_with("/bonus-issue") && matches!(symbol, "" | "069500") {
            reply.body = serde_json::to_vec(&json!({"rt_cd":"0","output1":[{
                "sht_cd":"069500","record_date":"20260814","right_dt":"20260817","fix_rate":self.1
            }]}))
            .unwrap();
            reply.continuation = Some("E".into());
        }
        Ok(reply)
    }
}

#[derive(Debug, Clone)]
struct ClosedCalendarKisRead(FakeKisRead);

impl KisRead for ClosedCalendarKisRead {
    async fn get(
        &self,
        path: &str,
        tr: &str,
        query: &[(String, String)],
        continuation: Option<&str>,
    ) -> Result<MarketDataReply, KisError> {
        let mut reply = self.0.get(path, tr, query, continuation).await?;
        if path.ends_with("/chk-holiday") {
            let mut body: Value = serde_json::from_slice(&reply.body).unwrap();
            body["output"][0]["opnd_yn"] = json!("N");
            reply.body = serde_json::to_vec(&body).unwrap();
        }
        Ok(reply)
    }
}

#[tokio::test]
async fn raw_eod_closed_calendar_stops_before_noncalendar_requests() {
    let temp = tempfile::tempdir().unwrap();
    let store = RawStore::new(temp.path().join("data"));
    std::fs::create_dir_all(store.root().join("raw")).unwrap();
    let reader = FakeKisRead::new(false);
    let provider = KisProvider::kr_etf_core(ClosedCalendarKisRead(reader.clone()));
    assert!(
        collectors::eod_raw::capture_eod_source(
            &store,
            &provider,
            &raw_request(),
            "fixture:licensed",
            true
        )
        .await
        .is_err()
    );
    assert_eq!(reader.calls.load(Ordering::SeqCst), 1);
    assert_eq!(reader.calendar_calls.load(Ordering::SeqCst), 1);
    assert!(
        store
            .read_committed_manifest(PROVIDER_KIS, MARKET_KR)
            .unwrap()
            .is_empty()
    );
    // A valid closed-day calendar remains useful evidence; it is not EOD authority.
    assert_eq!(
        store
            .read_committed_manifest(PROVIDER_KIS_CALENDAR, MARKET_KR)
            .unwrap()
            .len(),
        1
    );
}

#[test]
fn raw_eod_check_rejects_committed_closed_day_source() {
    let (_temp, store, _) = seed_kis_store(|files| {
        let calendar = files
            .iter_mut()
            .find(|f| f.kind == ResponseKind::Calendar)
            .unwrap();
        let mut body: Value = serde_json::from_slice(&calendar.bytes).unwrap();
        body["output"][0]["opnd_yn"] = json!("N");
        calendar.bytes = serde_json::to_vec(&body).unwrap();
    });
    let values = empty_raw_values(store.root());
    let manifest = store.manifest_path(PROVIDER_KIS, MARKET_KR);
    let before = std::fs::read(&manifest).unwrap();
    let mut output = Vec::new();
    assert!(
        collectors::check_eod_raw_session_dates_stream(&values, &[raw_request().date], &mut output)
            .is_err()
    );
    assert!(output.is_empty());
    assert_eq!(std::fs::read(&manifest).unwrap(), before);
}

fn raw_request() -> IngestRequest {
    IngestRequest::new(
        MARKET_KR.into(),
        TradingDate::parse(TARGET_DATE).unwrap(),
        UtcTimestamp::parse_rfc3339(RETRIEVED_AT).unwrap(),
    )
}

#[tokio::test]
async fn raw_eod_check_needs_no_credentials_or_db_and_never_reconciles_orphans() {
    let temp = tempfile::tempdir().unwrap();
    let store = RawStore::new(temp.path().join("data"));
    std::fs::create_dir_all(store.root().join("raw")).unwrap();
    let reader = FakeKisRead::new(false);
    let provider = KisProvider::kr_etf_core(reader.clone());
    let source = collectors::eod_raw::capture_eod_source(
        &store,
        &provider,
        &raw_request(),
        "fixture:licensed",
        true,
    )
    .await
    .unwrap();
    let values = HashMap::from([
        ("APP_ENV".into(), "production".into()),
        ("RESEARCH_FETCH_MODE".into(), "credentialed".into()),
        ("LAGRANGE_CODE_COMMIT".into(), "a".repeat(40)),
        (
            "RESEARCH_RAW_ROOT".into(),
            store.root().to_str().unwrap().into(),
        ),
        (
            "RESEARCH_ENTITLEMENT_REFERENCE".into(),
            "fixture:licensed".into(),
        ),
    ]);
    let manifest = store.manifest_path(PROVIDER_KIS, MARKET_KR);
    let before = std::fs::read(&manifest).unwrap();
    let mut output = Vec::new();
    collectors::check_eod_raw_session_dates_stream(
        &values,
        &[TradingDate::parse(OTHER_DATE).unwrap(), raw_request().date],
        &mut output,
    )
    .unwrap();
    let rows: Vec<Value> = String::from_utf8(output)
        .unwrap()
        .lines()
        .map(|line| serde_json::from_str(line).unwrap())
        .collect();
    assert_eq!(rows.len(), 2);
    assert_eq!(rows[0]["source_present"], false);
    assert_eq!(rows[1]["batch_id"], source.batch_id.to_string());
    assert_eq!(rows[1]["source_present"], true);
    assert_eq!(rows[1]["db"], false);
    assert_eq!(rows[1]["ready"], false);
    assert_eq!(std::fs::read(&manifest).unwrap(), before);
    assert_eq!(reader.calls.load(Ordering::SeqCst), 100);
    // A durable orphan remains uncommitted after an observational check.
    std::fs::write(&manifest, []).unwrap();
    output = Vec::new();
    collectors::check_eod_raw_session_dates_stream(&values, &[raw_request().date], &mut output)
        .unwrap();
    assert_eq!(
        serde_json::from_slice::<Value>(&output).unwrap()["source_present"],
        false
    );
    assert!(std::fs::read(&manifest).unwrap().is_empty());
    // Even an absent scope is not created by the check-only command.
    let empty = temp.path().join("absent");
    let mut absent_values = values;
    absent_values.insert("RESEARCH_RAW_ROOT".into(), empty.to_str().unwrap().into());
    assert!(
        collectors::check_eod_raw_session_dates_stream(
            &absent_values,
            &[raw_request().date],
            &mut Vec::new()
        )
        .is_err()
    );
    assert!(!empty.exists());
}

fn empty_raw_values(root: &std::path::Path) -> HashMap<String, String> {
    HashMap::from([
        ("APP_ENV".into(), "production".into()),
        ("RESEARCH_FETCH_MODE".into(), "credentialed".into()),
        ("LAGRANGE_CODE_COMMIT".into(), "a".repeat(40)),
        ("RESEARCH_RAW_ROOT".into(), root.to_str().unwrap().into()),
        (
            "RESEARCH_ENTITLEMENT_REFERENCE".into(),
            "fixture:licensed".into(),
        ),
    ])
}

#[test]
fn raw_eod_check_after_historical_horizon_is_observational_without_writes() {
    let (_temp, store, _) = seed_kis_store(|_| {});
    let values = empty_raw_values(store.root());
    let manifest = store.manifest_path(PROVIDER_KIS, MARKET_KR);
    let before = std::fs::read(&manifest).unwrap();
    let date = TradingDate::parse("2026-08-31").unwrap();
    // The historical normalizer remains deliberately bounded at August28.
    assert!(
        market_data::range_normalize::ExpectedRangeSessions::approved_xkrx(date, date).is_err()
    );
    let mut output = Vec::new();
    assert_eq!(
        collectors::check_eod_raw_session_dates_stream(&values, &[date], &mut output).unwrap(),
        1
    );
    let row: Value = serde_json::from_slice(&output).unwrap();
    assert_eq!(row["source_present"], false);
    assert_eq!(row["target_date"], "2026-08-31");
    assert_eq!(row["ready"], false);
    assert_eq!(row["db"], false);
    assert_eq!(std::fs::read(&manifest).unwrap(), before);
}

#[tokio::test]
async fn raw_eod_capture_after_historical_horizon_reaches_existing_credential_gate() {
    let temp = tempfile::tempdir().unwrap();
    let root = temp.path().join("absent");
    let values = empty_raw_values(&root);
    let error = collectors::run_credentialed_eod_raw_session_dates_stream(
        &values,
        &[TradingDate::parse("2026-08-31").unwrap()],
        &mut Vec::new(),
    )
    .await
    .unwrap_err();
    assert!(matches!(
        error,
        collectors::WorkerError::MissingConfig {
            key: "KIS_APP_KEY_FILE"
        }
    ));
    assert!(!root.exists());
}

#[tokio::test]
async fn raw_eod_rejects_invalid_sequences_before_any_io() {
    let temp = tempfile::tempdir().unwrap();
    let root = temp.path().join("absent");
    let values = empty_raw_values(&root);
    let day = TradingDate::parse("2026-08-31").unwrap();
    let next = day.checked_add_days(1).unwrap();
    let future = collectors::current_kst_date(chrono::Utc::now())
        .checked_add_days(1)
        .unwrap();
    for dates in [
        vec![],
        vec![TradingDate::parse("2016-08-28").unwrap()],
        vec![day, day],
        vec![next, day],
        vec![future],
        vec![day; 10001],
    ] {
        let mut output = Vec::new();
        assert!(
            collectors::check_eod_raw_session_dates_stream(&values, &dates, &mut output).is_err()
        );
        assert!(
            collectors::run_credentialed_eod_raw_session_dates_stream(&values, &dates, &mut output)
                .await
                .is_err()
        );
        assert!(output.is_empty());
        assert!(!root.exists());
    }
}

#[tokio::test]
async fn raw_eod_cash_source_reuses_exact_bytes_without_legacy_publication() {
    let temp = tempfile::tempdir().unwrap();
    let store = RawStore::new(temp.path().join("data"));
    std::fs::create_dir_all(store.root().join("raw")).unwrap();
    let reader = FakeKisRead::new(false);
    let provider = KisProvider::kr_etf_core(CashKisRead(reader.clone()));
    let request = raw_request();
    let (first, first_calendar) = collectors::eod_raw::capture_eod_source_with_calendar(
        &store,
        &provider,
        &request,
        "fixture:licensed",
        true,
        None,
    )
    .await
    .unwrap();
    let first_calendar = first_calendar.unwrap();
    assert!(!first.reused);
    assert!(!first.calendar_claim_preexisting);
    assert_eq!(first.calendar_batch_id, Some(first_calendar.batch_id));
    assert_eq!(reader.calls.load(Ordering::SeqCst), 100);
    let manifest_before = std::fs::read(store.manifest_path(PROVIDER_KIS, MARKET_KR)).unwrap();
    let (second, second_calendar) = collectors::eod_raw::capture_eod_source_with_calendar(
        &store,
        &provider,
        &request,
        "fixture:licensed",
        true,
        None,
    )
    .await
    .unwrap();
    let second_calendar = second_calendar.unwrap();
    assert_eq!(first.batch_id, second.batch_id);
    assert!(second.reused);
    assert!(second.calendar_claim_preexisting);
    assert_eq!(second.calendar_batch_id, Some(first_calendar.batch_id));
    assert_eq!(second_calendar.batch_id, first_calendar.batch_id);
    assert_eq!(reader.calls.load(Ordering::SeqCst), 100);
    assert_eq!(reader.calendar_calls.load(Ordering::SeqCst), 1);
    assert_eq!(
        std::fs::read(store.manifest_path(PROVIDER_KIS, MARKET_KR)).unwrap(),
        manifest_before
    );
    assert!(
        !store
            .manifest_path(PROVIDER_KIS_NORMALIZED, MARKET_KR)
            .exists()
    );
    assert!(
        recover_kis_normalization(&store).is_err(),
        "legacy cash rejection remains"
    );
}

#[tokio::test]
async fn raw_eod_invalid_identity_or_corruption_never_authorizes_refetch() {
    for corrupt in [false, true] {
        let temp = tempfile::tempdir().unwrap();
        let store = RawStore::new(temp.path().join("data"));
        std::fs::create_dir_all(store.root().join("raw")).unwrap();
        let reader = FakeKisRead::new(false);
        let provider = KisProvider::kr_etf_core(reader.clone());
        let request = raw_request();
        let first = collectors::eod_raw::capture_eod_source(
            &store,
            &provider,
            &request,
            "fixture:licensed",
            true,
        )
        .await
        .unwrap();
        if corrupt {
            let batch = store.root().join(format!(
                "raw/provider=kis/market=kr/date={TARGET_DATE}/batch={}",
                first.batch_id
            ));
            let entry = store
                .read_manifest(PROVIDER_KIS, MARKET_KR)
                .unwrap()
                .pop()
                .unwrap();
            let name = &entry
                .files
                .iter()
                .find(|file| file.kind == ResponseKind::Bars)
                .unwrap()
                .file_name;
            std::fs::write(batch.join(name), b"corrupt").unwrap();
        }
        let entitlement = if corrupt {
            "fixture:licensed"
        } else {
            "fixture:other"
        };
        assert!(collectors::eod_raw::capture_eod_source(
            &store, &provider, &request, entitlement, true,
        ).await.is_err());
        assert_eq!(reader.calls.load(Ordering::SeqCst), 100);
    }
}

#[tokio::test]
async fn raw_eod_duplicate_source_and_consumed_missing_calendar_fail_without_network() {
    for missing_calendar in [false, true] {
        let temp = tempfile::tempdir().unwrap();
        let store = RawStore::new(temp.path().join("data"));
        std::fs::create_dir_all(store.root().join("raw")).unwrap();
        let reader = FakeKisRead::new(false);
        let provider = KisProvider::kr_etf_core(reader.clone());
        let request = raw_request();
        collectors::eod_raw::capture_eod_source(
            &store,
            &provider,
            &request,
            "fixture:licensed",
            true,
        )
        .await
        .unwrap();
        if missing_calendar {
            // Synthetic fixture loss: the consumed claim and full EOD survive.
            std::fs::remove_dir_all(store.root().join("raw/provider=kis-calendar")).unwrap();
            std::fs::remove_dir_all(store.root().join("raw/manifests/provider=kis-calendar"))
                .unwrap();
        } else {
            // Existing legacy seam can produce another source when calendar is
            // present; the new command must reject ambiguity, never pick one.
            ingest_kis_bundle(&store, &provider, &request, Some("fixture:licensed"))
                .await
                .unwrap();
        }
        let before = reader.calls.load(Ordering::SeqCst);
        assert!(
            collectors::eod_raw::capture_eod_source(
                &store,
                &provider,
                &request,
                "fixture:licensed",
                true,
            )
            .await
            .is_err()
        );
        assert_eq!(reader.calls.load(Ordering::SeqCst), before);
    }
}

#[tokio::test]
async fn raw_eod_partial_source_is_not_replaced() {
    let (_temp, store, _) = seed_kis_store(|wires| {
        wires.retain(|wire| wire.kind == ResponseKind::Bars);
    });
    let reader = FakeKisRead::new(false);
    let provider = KisProvider::kr_etf_core(reader.clone());
    assert!(
        collectors::eod_raw::capture_eod_source(
            &store,
            &provider,
            &raw_request(),
            "fixture:licensed",
            false,
        )
        .await
        .is_err()
    );
    assert_eq!(reader.calls.load(Ordering::SeqCst), 0);
}

#[tokio::test]
async fn raw_eod_historical_reuse_does_not_create_a_calendar_claim() {
    let temp = tempfile::tempdir().unwrap();
    let store = RawStore::new(temp.path().join("data"));
    std::fs::create_dir_all(store.root().join("raw")).unwrap();
    let reader = FakeKisRead::new(false);
    let provider = KisProvider::kr_etf_core(reader.clone()).with_calendar_snapshot_cache();
    // An already committed legacy source is reused without inventing a new
    // calendar request or claim. New Raw captures use a dedicated original.
    let first = ingest_kis_bundle(&store, &provider, &raw_request(), Some("fixture:licensed"))
        .await
        .unwrap();
    let second = collectors::eod_raw::capture_eod_source(
        &store,
        &provider,
        &raw_request(),
        "fixture:licensed",
        false,
    )
    .await
    .unwrap();
    assert_eq!(first.batch_id, second.batch_id);
    assert!(second.reused);
    assert!(!second.calendar_claim_preexisting);
    assert_eq!(second.calendar_batch_id, None);
    assert_eq!(reader.calls.load(Ordering::SeqCst), 100);
    assert!(
        !store
            .root()
            .join(format!("raw/.calendar-bootstrap/{TARGET_DATE}.json"))
            .exists()
    );
}

#[tokio::test]
async fn raw_eod_historical_dates_share_a_committed_calendar_original() {
    let temp = tempfile::tempdir().unwrap();
    let store = RawStore::new(temp.path().join("data"));
    std::fs::create_dir_all(store.root().join("raw")).unwrap();
    let reader = FakeKisRead::with_calendar_range();
    let provider = KisProvider::kr_etf_core(reader.clone());
    let (first, calendar) = collectors::eod_raw::capture_eod_source_with_calendar(
        &store,
        &provider,
        &raw_request(),
        "fixture:licensed",
        false,
        None,
    )
    .await
    .unwrap();
    let calendar = calendar.unwrap();
    assert!(!first.reused);
    assert!(!first.calendar_claim_preexisting);
    assert_eq!(first.calendar_batch_id, Some(calendar.batch_id));
    let mut second_request = raw_request();
    second_request.date = TradingDate::parse(RANGE_SECOND_DATE).unwrap();
    let (second, same_calendar) = collectors::eod_raw::capture_eod_source_with_calendar(
        &store,
        &provider,
        &second_request,
        "fixture:licensed",
        false,
        Some(&calendar),
    )
    .await
    .unwrap();
    assert!(!second.reused);
    assert!(!second.calendar_claim_preexisting);
    assert_eq!(second.calendar_batch_id, Some(calendar.batch_id));
    assert_eq!(same_calendar.unwrap().batch_id, calendar.batch_id);
    assert_eq!(reader.calls.load(Ordering::SeqCst), 199);
    assert_eq!(reader.calendar_calls.load(Ordering::SeqCst), 1);
    let entries = store
        .read_committed_manifest(PROVIDER_KIS, MARKET_KR)
        .unwrap();
    assert_eq!(entries.len(), 2);
    for entry in entries {
        let copied = entry
            .files
            .iter()
            .find(|file| file.kind == ResponseKind::Calendar)
            .unwrap();
        assert_eq!(copied.request, calendar.files[0].request);
        assert_eq!(copied.content_hash, calendar.files[0].content_hash);
        let origin = copied.copied_from.as_ref().unwrap();
        assert_eq!(origin.batch_id, calendar.batch_id);
        assert_eq!(origin.retrieved_at, calendar.retrieved_at);
        assert_eq!(origin.provider, PROVIDER_KIS_CALENDAR);
        assert_eq!(origin.file_name, calendar.files[0].file_name);
    }
    // The canonical daily API continues to require its own date's source.
    assert!(
        market_data::ingest::ingest_kis_bundle_with_calendar_source(
            &store,
            &provider,
            &second_request,
            Some("fixture:licensed"),
            &calendar,
        )
        .await
        .is_err()
    );
    assert_eq!(reader.calls.load(Ordering::SeqCst), 199);
    // The independent R2 reader must resolve both deliveries back to the
    // committed original; matching copied_from metadata alone is insufficient.
    use market_data::daily_price_only::{
        calendar::project_calendar,
        source::{ApprovedRawScope, CommittedRawReader, ScanLimitValues, ScanLimits},
        verify::{RawEvidenceSnapshots, resolve_original},
    };
    use std::os::unix::fs::MetadataExt;
    // This concurrent test process inherits a developer umask. The immutable
    // reader fixture models production's protected directory modes without
    // changing the process-global umask or weakening the reader.
    fn protect_fixture(path: &std::path::Path) {
        let metadata = std::fs::symlink_metadata(path).unwrap();
        std::fs::set_permissions(
            path,
            std::fs::Permissions::from_mode(metadata.permissions().mode() & !0o022),
        )
        .unwrap();
        if metadata.is_dir() {
            for child in std::fs::read_dir(path).unwrap() {
                protect_fixture(&child.unwrap().path());
            }
        }
    }
    protect_fixture(store.root());
    let uid = std::fs::metadata(store.root()).unwrap().uid();
    let limits = ScanLimitValues {
        max_manifest_bytes: 2_097_152,
        max_manifest_records: 128,
        max_batches: 128,
        max_files_per_batch: 256,
        max_files: 8192,
        max_batch_metadata_bytes: 262_144,
        max_source_file_bytes: 131_072,
        max_retained_bytes: 67_108_864,
        max_open_descriptors: 16_384,
        max_data_root_bytes: 4096,
        max_data_root_components: 32,
        max_metadata_json_depth: 16,
    };
    let scopes = [PROVIDER_KIS, PROVIDER_KIS_CALENDAR].map(|scope| {
        CommittedRawReader::new(store.root())
            .snapshot(
                ApprovedRawScope::new(scope, MARKET_KR, uid).unwrap(),
                ScanLimits::new(limits).unwrap(),
            )
            .unwrap()
    });
    let snapshots = RawEvidenceSnapshots::new(
        &[&scopes[0], &scopes[1]],
        "fixture:licensed",
        UtcTimestamp::now(),
    )
    .unwrap();
    for batch in scopes[0].batches() {
        let file = batch
            .files()
            .find(|file| file.kind() == ResponseKind::Calendar)
            .unwrap();
        let reference = market_data::contract::SourceFileReference {
            provider: PROVIDER_KIS.into(),
            market: MARKET_KR.into(),
            batch_id: batch.batch_id(),
            file_name: file.file_name().into(),
            content_hash: file.content_hash().clone(),
            retrieved_at: batch.retrieved_at(),
        };
        let original = resolve_original(&snapshots, &reference).unwrap();
        let projected = project_calendar(
            &original,
            BatchId::generate().as_uuid(),
            &domain::ContentHash::from_bytes(b"policy"),
        )
        .unwrap();
        assert_eq!(projected.source_file().copied_from.len(), 1);
        assert_eq!(
            projected.source_file().copied_from[0].batch_id,
            calendar.batch_id
        );
        assert_eq!(projected.days().len(), 2);
    }
}

#[tokio::test]
async fn raw_eod_capture_after_calendar_only_claim_preserves_original_provenance() {
    let temp = tempfile::tempdir().unwrap();
    let store = RawStore::new(temp.path().join("data"));
    std::fs::create_dir_all(store.root().join("raw")).unwrap();
    let reader = FakeKisRead::new(false);
    let provider = KisProvider::kr_etf_core(reader.clone());
    let request = raw_request();
    let calendar = collectors::ensure_kis_calendar_source(
        &store,
        &provider,
        &request,
        Some("fixture:licensed"),
    )
    .await
    .unwrap()
    .unwrap();
    assert_eq!(reader.calls.load(Ordering::SeqCst), 1);
    assert_eq!(reader.calendar_calls.load(Ordering::SeqCst), 1);

    let (source, returned_calendar) = collectors::eod_raw::capture_eod_source_with_calendar(
        &store,
        &provider,
        &request,
        "fixture:licensed",
        true,
        None,
    )
    .await
    .unwrap();

    assert!(!source.reused);
    assert!(source.calendar_claim_preexisting);
    assert_eq!(source.calendar_batch_id, Some(calendar.batch_id));
    assert_eq!(returned_calendar.unwrap().batch_id, calendar.batch_id);
    assert_eq!(reader.calls.load(Ordering::SeqCst), 100);
    assert_eq!(reader.calendar_calls.load(Ordering::SeqCst), 1);
}

#[tokio::test]
async fn raw_eod_calendar_missing_target_or_tamper_fails_before_noncalendar_calls() {
    for tamper in [false, true] {
        let temp = tempfile::tempdir().unwrap();
        let store = RawStore::new(temp.path().join("data"));
        std::fs::create_dir_all(store.root().join("raw")).unwrap();
        let reader = FakeKisRead::new(false);
        let provider = KisProvider::kr_etf_core(reader.clone());
        let (_, calendar) = collectors::eod_raw::capture_eod_source_with_calendar(
            &store,
            &provider,
            &raw_request(),
            "fixture:licensed",
            false,
            None,
        )
        .await
        .unwrap();
        let calendar = calendar.unwrap();
        if tamper {
            let path = store
                .batch_dir(
                    PROVIDER_KIS_CALENDAR,
                    MARKET_KR,
                    &calendar.date,
                    &calendar.batch_id,
                )
                .join(&calendar.files[0].file_name);
            std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o600)).unwrap();
            std::fs::write(&path, b"{}").unwrap();
        }
        let mut request = raw_request();
        request.date = TradingDate::parse(RANGE_SECOND_DATE).unwrap();
        assert!(
            collectors::eod_raw::capture_eod_source_with_calendar(
                &store,
                &provider,
                &request,
                "fixture:licensed",
                false,
                Some(&calendar),
            )
            .await
            .is_err()
        );
        assert_eq!(reader.calls.load(Ordering::SeqCst), 100);
        assert_eq!(reader.calendar_calls.load(Ordering::SeqCst), 1);
        assert_eq!(
            store
                .read_committed_manifest(PROVIDER_KIS, MARKET_KR)
                .unwrap()
                .len(),
            1
        );
    }
}

struct Wire {
    kind: ResponseKind,
    file_name: String,
    endpoint: String,
    query: Vec<(String, String)>,
    bytes: Vec<u8>,
}

fn seed_kis_store(mutate: impl FnOnce(&mut Vec<Wire>)) -> (TempDir, RawStore, ManifestEntry) {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    let entry = append_kis_batch(&store, TARGET_DATE, mutate);
    (temp, store, entry)
}

fn append_kis_batch(
    store: &RawStore,
    date: &str,
    mutate: impl FnOnce(&mut Vec<Wire>),
) -> ManifestEntry {
    let mut wires = valid_wires_for_date(date);
    mutate(&mut wires);
    let batch_id = BatchId::generate();
    let retrieved_at = UtcTimestamp::parse_rfc3339(RETRIEVED_AT).expect("timestamp");
    let envelopes = wires
        .into_iter()
        .map(|wire| {
            let is_calendar = wire.kind == ResponseKind::Calendar;
            RawEnvelope::new(
                batch_id,
                wire.kind,
                wire.file_name,
                wire.bytes,
                retrieved_at,
                RequestMetadata {
                    endpoint: wire.endpoint,
                    query: wire.query,
                    headers: if is_calendar {
                        vec![
                            ("authorization".into(), "[REDACTED]".into()),
                            ("appkey".into(), "[REDACTED]".into()),
                            ("appsecret".into(), "[REDACTED]".into()),
                            ("tr_id".into(), "CTCA0903R".into()),
                            ("tr_cont".into(), String::new()),
                        ]
                    } else {
                        Vec::new()
                    },
                    mode: FetchMode::Credentialed,
                },
            )
        })
        .collect::<Vec<_>>();
    let date = TradingDate::parse(date).expect("date");
    store
        .store_batch(
            &BatchSpec {
                provider: PROVIDER_KIS,
                market: MARKET_KR,
                date: &date,
                batch_id,
                entitlement_reference: None,
                mode: FetchMode::Credentialed,
            },
            &envelopes,
        )
        .expect("KIS source batch")
}

fn valid_wires_for_date(date: &str) -> Vec<Wire> {
    let mut wires = Vec::new();
    for symbol in KR_ETF_CORE_SYMBOLS {
        wires.push(Wire {
            kind: ResponseKind::Bars,
            file_name: format!("daily-bars-{symbol}.json"),
            endpoint: "/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice".into(),
            query: vec![("FID_INPUT_ISCD".into(), symbol.into())],
            bytes: serde_json::to_vec(&json!({
                "rt_cd": "0",
                "output1": {
                    "hts_kor_isnm": format!("ETF {symbol}"),
                    "stck_shrn_iscd": symbol
                },
                "output2": [{
                    "stck_bsop_date": date,
                    "stck_oprc": "100.00",
                    "stck_hgpr": "102.00",
                    "stck_lwpr": "99.00",
                    "stck_clpr": "101.00",
                    "acml_vol": "1300",
                    "acml_tr_pbmn": "131300"
                }]
            }))
            .expect("bars"),
        });
        wires.push(Wire {
            kind: ResponseKind::Reference,
            file_name: format!("reference-{symbol}.json"),
            endpoint: "/uapi/domestic-stock/v1/quotations/inquire-price".into(),
            query: vec![("FID_INPUT_ISCD".into(), symbol.into())],
            bytes: serde_json::to_vec(&json!({
                "rt_cd": "0",
                "output": {
                    "stck_shrn_iscd": symbol
                }
            }))
            .expect("reference"),
        });
    }
    wires.push(Wire {
        kind: ResponseKind::Calendar,
        file_name: "calendar.json".into(),
        endpoint: "/uapi/domestic-stock/v1/quotations/chk-holiday".into(),
        query: vec![
            ("BASS_DT".into(), date.replace('-', "")),
            ("CTX_AREA_FK".into(), String::new()),
            ("CTX_AREA_NK".into(), String::new()),
        ],
        bytes: serde_json::to_vec(&json!({
            "rt_cd": "0",
            "output": [{"bass_dt": date, "opnd_yn": "Y"}]
        }))
        .expect("calendar"),
    });
    for (index, endpoint) in [
        "/uapi/domestic-stock/v1/ksdinfo/paidin-capin",
        "/uapi/domestic-stock/v1/ksdinfo/bonus-issue",
        "/uapi/domestic-stock/v1/ksdinfo/dividend",
        "/uapi/domestic-stock/v1/ksdinfo/merger-split",
        "/uapi/domestic-stock/v1/ksdinfo/rev-split",
        "/uapi/domestic-stock/v1/ksdinfo/cap-dcrs",
    ]
    .into_iter()
    .enumerate()
    {
        wires.push(Wire {
            kind: ResponseKind::CorporateActions,
            file_name: format!("corporate-actions-{index}.json"),
            endpoint: endpoint.into(),
            query: vec![("F_DT".into(), date.into()), ("T_DT".into(), date.into())],
            bytes: br#"{"rt_cd":"0","output1":[]}"#.to_vec(),
        });
    }
    wires
}

#[derive(Debug, Clone)]
struct FakeKisRead {
    calls: Arc<AtomicUsize>,
    calendar_calls: Arc<AtomicUsize>,
    malformed_first_bar: bool,
    calendar_range: bool,
}

impl FakeKisRead {
    fn new(malformed_first_bar: bool) -> Self {
        Self {
            calls: Arc::new(AtomicUsize::new(0)),
            calendar_calls: Arc::new(AtomicUsize::new(0)),
            malformed_first_bar,
            calendar_range: false,
        }
    }

    fn with_calendar_range() -> Self {
        Self {
            calendar_range: true,
            ..Self::new(false)
        }
    }

    fn query_value<'a>(query: &'a [(String, String)], key: &str) -> &'a str {
        query
            .iter()
            .find(|(query_key, _)| query_key == key)
            .map(|(_, value)| value.as_str())
            .unwrap_or_default()
    }
}

impl KisRead for FakeKisRead {
    async fn get(
        &self,
        path: &str,
        _tr_id: &str,
        query: &[(String, String)],
        _continuation: Option<&str>,
    ) -> Result<MarketDataReply, KisError> {
        self.calls.fetch_add(1, Ordering::SeqCst);
        let symbol = Self::query_value(query, "FID_INPUT_ISCD");
        let bar_date = {
            let value = Self::query_value(query, "FID_INPUT_DATE_1");
            if value.is_empty() { "20260814" } else { value }
        };
        let body = if path.ends_with("inquire-daily-itemchartprice") {
            let mut row = json!({
                "stck_bsop_date": bar_date,
                "stck_oprc": "100.00",
                "stck_hgpr": "102.00",
                "stck_lwpr": "99.00",
                "stck_clpr": "101.00",
                "acml_vol": "1300",
                "acml_tr_pbmn": "131300"
            });
            if self.malformed_first_bar && symbol == KR_ETF_CORE_SYMBOLS[0] {
                row.as_object_mut().expect("bar row").remove("stck_clpr");
            }
            json!({
                "rt_cd": "0",
                "output1": {
                    "hts_kor_isnm": format!("ETF {symbol}"),
                    "stck_shrn_iscd": symbol
                },
                "output2": [row]
            })
        } else if path.ends_with("inquire-price") {
            json!({
                "rt_cd": "0",
                "output": {"stck_shrn_iscd": symbol}
            })
        } else if path.ends_with("chk-holiday") {
            self.calendar_calls.fetch_add(1, Ordering::SeqCst);
            if self.calendar_range {
                json!({
                    "rt_cd": "0",
                    "output": [
                        {"bass_dt": "20260814", "opnd_yn": "Y"},
                        {"bass_dt": "20260815", "opnd_yn": "Y"}
                    ]
                })
            } else {
                json!({
                    "rt_cd": "0",
                    "output": [{"bass_dt": "20260814", "opnd_yn": "Y"}]
                })
            }
        } else {
            json!({"rt_cd": "0", "output1": []})
        };
        // KSD schedule endpoints are documented as single-page.  A missing
        // terminal marker is therefore the expected fixture shape; a
        // non-empty marker is rejected by the provider instead of followed.
        Ok(MarketDataReply {
            body: serde_json::to_vec(&body).expect("fake KIS JSON"),
            continuation: None,
        })
    }
}

#[derive(Default)]
struct ReplaySink {
    states: Mutex<HashMap<BatchId, PublicationState>>,
    calls: Mutex<Vec<(BatchId, String, PublishOutcome)>>,
    calendar_states: Mutex<HashMap<BatchId, PublicationState>>,
    calendar_calls: Mutex<Vec<(BatchId, String, PublishOutcome)>>,
    publish_order: Mutex<Vec<(String, BatchId, PublishOutcome)>>,
}

async fn database_eod_batch_count(db: &common::ScratchDb) -> i64 {
    sqlx::query_scalar::<_, i64>(
        "SELECT count(*) FROM data_batches
         WHERE provider='KRX' AND market='KR' AND fetch_mode='credentialed'",
    )
    .fetch_one(&db.supervisor)
    .await
    .expect("count published EOD batches")
}

#[async_trait]
impl PublicationSink for ReplaySink {
    async fn publication_state(&self, batch_id: BatchId) -> Result<PublicationState, SinkError> {
        Ok(self
            .states
            .lock()
            .expect("states lock")
            .get(&batch_id)
            .copied()
            .unwrap_or(PublicationState::Missing))
    }

    async fn publish(&self, bundle: &PublicationBundle) -> Result<PublishOutcome, SinkError> {
        assert_eq!(bundle.provider, PROVIDER_KIS_NORMALIZED);
        assert_eq!(bundle.market, MARKET_KR);
        let mut states = self.states.lock().expect("states lock");
        let outcome = if states.insert(bundle.source_batch_id, PublicationState::Complete)
            == Some(PublicationState::Complete)
        {
            PublishOutcome::AlreadyPublished
        } else {
            PublishOutcome::Published
        };
        self.calls.lock().expect("calls lock").push((
            bundle.source_batch_id,
            bundle.provider.clone(),
            outcome,
        ));
        self.publish_order.lock().expect("order lock").push((
            bundle.provider.clone(),
            bundle.source_batch_id,
            outcome,
        ));
        Ok(outcome)
    }

    async fn has_eod(&self, _date: TradingDate) -> Result<bool, SinkError> {
        Ok(false)
    }
}

#[async_trait]
impl CalendarPublicationSink for ReplaySink {
    async fn calendar_publication_state(
        &self,
        batch_id: BatchId,
    ) -> Result<PublicationState, SinkError> {
        Ok(self
            .calendar_states
            .lock()
            .expect("calendar states lock")
            .get(&batch_id)
            .copied()
            .unwrap_or(PublicationState::Missing))
    }

    async fn publish_calendar(
        &self,
        bundle: &CalendarPublicationBundle,
    ) -> Result<PublishOutcome, SinkError> {
        assert_eq!(bundle.provider(), PROVIDER_KIS_CALENDAR_NORMALIZED);
        assert_eq!(bundle.market(), MARKET_KR);
        let mut states = self.calendar_states.lock().expect("calendar states lock");
        let outcome = if states.insert(bundle.source_batch_id(), PublicationState::Complete)
            == Some(PublicationState::Complete)
        {
            PublishOutcome::AlreadyPublished
        } else {
            PublishOutcome::Published
        };
        self.calendar_calls
            .lock()
            .expect("calendar calls lock")
            .push((
                bundle.source_batch_id(),
                bundle.provider().to_owned(),
                outcome,
            ));
        self.publish_order.lock().expect("order lock").push((
            bundle.provider().to_owned(),
            bundle.source_batch_id(),
            outcome,
        ));
        Ok(outcome)
    }
}

#[test]
fn kis_recovery_reconciles_wire_source_and_is_idempotent() {
    let (_temp, store, source) = seed_kis_store(|_| {});
    let manifest_path = store.manifest_path(PROVIDER_KIS, MARKET_KR);
    std::fs::remove_file(&manifest_path).expect("simulate manifest crash tail");

    let first = recover_kis_normalization(&store).expect("normalize durable KIS source");
    assert_eq!(first.outcomes.len(), 1);
    assert_eq!(first.outcomes[0].source_batch_id, source.batch_id);
    assert_eq!(first.outcomes[0].entry.provider, PROVIDER_KIS_NORMALIZED);
    assert_eq!(first.outcomes[0].entry.files.len(), 4);
    let second = recover_kis_normalization(&store).expect("idempotent normalization");
    assert_eq!(second.outcomes, first.outcomes);
    assert_eq!(
        store
            .read_reconciled_manifest(PROVIDER_KIS_NORMALIZED, MARKET_KR)
            .expect("normalized manifest")
            .len(),
        1
    );
    assert_eq!(
        store
            .read_reconciled_manifest(PROVIDER_KIS, MARKET_KR)
            .expect("wire manifest")
            .len(),
        1
    );

    let wire = store
        .read_manifest(PROVIDER_KIS, MARKET_KR)
        .expect("wire manifest")
        .pop()
        .expect("wire source");
    assert!(matches!(
        PublicationBundle::from_raw(&store, &wire),
        Err(market_data::PublicationError::UnsupportedManifestScope { .. })
    ));
}

#[test]
fn kis_recovery_ignores_corporate_action_evidence_only_batches() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    let evidence = append_kis_batch(&store, TARGET_DATE, |wires| {
        wires.retain(|wire| wire.kind == ResponseKind::CorporateActions);
    });
    let eod = append_kis_batch(&store, OTHER_DATE, |_| {});

    let normalized = recover_kis_normalization(&store).expect("normalize EOD sources only");
    assert_eq!(normalized.outcomes.len(), 1);
    assert_eq!(normalized.outcomes[0].source_batch_id, eod.batch_id);
    assert_ne!(normalized.outcomes[0].source_batch_id, evidence.batch_id);
    assert_eq!(
        store
            .read_reconciled_manifest(PROVIDER_KIS, MARKET_KR)
            .expect("both immutable KIS sources remain visible")
            .len(),
        2
    );
    assert_eq!(
        store
            .read_reconciled_manifest(PROVIDER_KIS_NORMALIZED, MARKET_KR)
            .expect("only the EOD source is normalized")
            .len(),
        1
    );
}

#[tokio::test]
async fn normalized_scope_recovery_replays_already_published_without_new_manifest() {
    let (_temp, store, _source) = seed_kis_store(|_| {});
    let normalized = recover_kis_normalization(&store)
        .expect("normalize")
        .outcomes
        .pop()
        .expect("normalized outcome");
    let sink = ReplaySink::default();

    let first = recover_unpublished_scope(&store, &sink, RecoveryScope::KisNormalized)
        .await
        .expect("first normalized publication recovery");
    let second = recover_unpublished_scope(&store, &sink, RecoveryScope::KisNormalized)
        .await
        .expect("second normalized publication recovery");

    assert_eq!(first.recovered, vec![normalized.entry.batch_id]);
    assert!(first.skipped.is_empty());
    assert!(second.recovered.is_empty());
    assert_eq!(second.skipped, vec![normalized.entry.batch_id]);
    assert_eq!(
        store
            .read_manifest(PROVIDER_KIS_NORMALIZED, MARKET_KR)
            .unwrap()
            .len(),
        1
    );
    assert_eq!(
        sink.calls.lock().unwrap().as_slice(),
        &[
            (
                normalized.entry.batch_id,
                PROVIDER_KIS_NORMALIZED.into(),
                PublishOutcome::Published
            ),
            (
                normalized.entry.batch_id,
                PROVIDER_KIS_NORMALIZED.into(),
                PublishOutcome::AlreadyPublished
            ),
        ]
    );
}

#[tokio::test]
async fn eod_first_acquisition_claims_one_calendar_and_reuses_it_for_normalization() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    std::fs::create_dir_all(store.root().join("raw")).expect("raw root");
    let reader = FakeKisRead::new(false);
    let provider = KisProvider::kr_etf_core(reader.clone());
    let request = IngestRequest::new(
        MARKET_KR.to_owned(),
        TradingDate::parse(TARGET_DATE).expect("date"),
        UtcTimestamp::parse_rfc3339("2026-08-14T08:00:00Z").expect("now"),
    );
    let source =
        ensure_kis_calendar_source(&store, &provider, &request, Some("entitlement://kis-live"))
            .await
            .expect("calendar claim and capture")
            .expect("dedicated calendar source");
    let sink = ReplaySink::default();
    let outcome = ingest_normalize_publish_kis_with_calendar_source(
        &store,
        &provider,
        &request,
        Some("entitlement://kis-live"),
        &sink,
        Some(&source),
    )
    .await
    .expect("EOD normalization and publication");

    // One calendar call for the durable daily source, then exactly the 99
    // non-calendar KIS EOD calls (11 bars, 11 reference, 77 symbol-scoped KSD).
    // A second chk-holiday request would make 101.
    assert_eq!(reader.calls.load(Ordering::SeqCst), 100);
    assert_eq!(
        store
            .read_reconciled_manifest("kis-calendar", MARKET_KR)
            .expect("calendar manifest")
            .len(),
        1
    );
    assert_eq!(outcome.manifest.files.len(), 4);
    assert_eq!(sink.calendar_calls.lock().unwrap().len(), 1);
    assert_eq!(sink.calls.lock().unwrap().len(), 1);
    let order = sink.publish_order.lock().unwrap();
    assert_eq!(order.len(), 2);
    assert_eq!(order[0].0, PROVIDER_KIS_CALENDAR_NORMALIZED);
    assert_eq!(order[1].0, PROVIDER_KIS_NORMALIZED);
}

#[tokio::test]
async fn bootstrap_first_duplicate_execution_reuses_the_exact_calendar_batch() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    std::fs::create_dir_all(store.root().join("raw")).expect("raw root");
    let reader = FakeKisRead::new(false);
    let provider = KisProvider::kr_etf_core(reader.clone());
    let request = IngestRequest::new(
        MARKET_KR.to_owned(),
        TradingDate::parse(TARGET_DATE).expect("date"),
        UtcTimestamp::parse_rfc3339("2026-08-14T08:00:00Z").expect("now"),
    );

    let first =
        ensure_kis_calendar_source(&store, &provider, &request, Some("entitlement://kis-live"))
            .await
            .expect("first bootstrap")
            .expect("dedicated source");
    let second =
        ensure_kis_calendar_source(&store, &provider, &request, Some("entitlement://kis-live"))
            .await
            .expect("duplicate bootstrap")
            .expect("same dedicated source");

    assert_eq!(second, first);
    assert_eq!(reader.calendar_calls.load(Ordering::SeqCst), 1);
    assert_eq!(reader.calls.load(Ordering::SeqCst), 1);
    assert_eq!(
        store
            .read_reconciled_manifest(PROVIDER_KIS_CALENDAR, MARKET_KR)
            .expect("calendar manifest")
            .len(),
        1
    );
}

#[tokio::test]
async fn concurrent_calendar_contenders_share_one_claim_or_fail_busy_without_recapture() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    std::fs::create_dir_all(store.root().join("raw")).expect("raw root");
    let reader = FakeKisRead::new(false);
    let provider = KisProvider::kr_etf_core(reader.clone());
    let request = IngestRequest::new(
        MARKET_KR.to_owned(),
        TradingDate::parse(TARGET_DATE).expect("date"),
        UtcTimestamp::parse_rfc3339("2026-08-14T08:00:00Z").expect("now"),
    );

    let (first, second) = tokio::join!(
        ensure_kis_calendar_source(&store, &provider, &request, Some("entitlement://kis-live"),),
        ensure_kis_calendar_source(&store, &provider, &request, Some("entitlement://kis-live"),)
    );
    let successful = [first, second]
        .into_iter()
        .filter_map(|result| result.ok().flatten())
        .collect::<Vec<_>>();
    assert!(
        !successful.is_empty(),
        "one contender must acquire the source"
    );
    assert!(successful.iter().all(|source| *source == successful[0]));
    assert_eq!(reader.calendar_calls.load(Ordering::SeqCst), 1);
    assert_eq!(
        store
            .read_reconciled_manifest(PROVIDER_KIS_CALENDAR, MARKET_KR)
            .expect("calendar manifest")
            .len(),
        1
    );
}

#[tokio::test]
async fn claim_only_state_is_indeterminate_and_never_recaptures() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    let raw_root = store.root().join("raw");
    let claim_root = raw_root.join(".calendar-bootstrap");
    std::fs::create_dir_all(&claim_root).expect("claim root");
    std::fs::set_permissions(&claim_root, std::fs::Permissions::from_mode(0o700))
        .expect("claim permissions");
    let claim_path = claim_root.join(format!("{TARGET_DATE}.json"));
    std::fs::write(
        &claim_path,
        serde_json::to_vec(&json!({
            "schema_version": 1,
            "date": TARGET_DATE,
            "source_batch_id": BatchId::generate(),
        }))
        .expect("claim json"),
    )
    .expect("claim file");
    std::fs::set_permissions(&claim_path, std::fs::Permissions::from_mode(0o600))
        .expect("claim file permissions");

    let reader = FakeKisRead::new(false);
    let provider = KisProvider::kr_etf_core(reader.clone());
    let request = IngestRequest::new(
        MARKET_KR.to_owned(),
        TradingDate::parse(TARGET_DATE).expect("date"),
        UtcTimestamp::parse_rfc3339("2026-08-14T08:00:00Z").expect("now"),
    );
    let error =
        ensure_kis_calendar_source(&store, &provider, &request, Some("entitlement://kis-live"))
            .await
            .expect_err("claim without committed source must stop");
    assert!(
        error
            .to_string()
            .contains("KIS_CALENDAR_SOURCE_INDETERMINATE")
    );
    assert_eq!(reader.calls.load(Ordering::SeqCst), 0);
    assert_eq!(reader.calendar_calls.load(Ordering::SeqCst), 0);
}

#[tokio::test]
async fn committed_calendar_raw_reconciles_after_manifest_interrupt_without_network() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    let reader = FakeKisRead::new(false);
    let provider = KisProvider::kr_etf_core(reader.clone());
    let request = IngestRequest::new(
        MARKET_KR.to_owned(),
        TradingDate::parse(TARGET_DATE).expect("date"),
        UtcTimestamp::parse_rfc3339("2026-08-14T08:00:00Z").expect("now"),
    );
    let batch_id = BatchId::generate();
    let captured = ingest_kis_calendar_with_batch_id(
        &store,
        &provider,
        &request,
        Some("entitlement://kis-live"),
        batch_id,
    )
    .await
    .expect("committed calendar raw");
    std::fs::remove_file(store.manifest_path(PROVIDER_KIS_CALENDAR, MARKET_KR))
        .expect("interrupt manifest publication");

    let recovered =
        ensure_kis_calendar_source(&store, &provider, &request, Some("entitlement://kis-live"))
            .await
            .expect("reconcile committed raw")
            .expect("calendar source");
    assert_eq!(recovered.batch_id, captured.entry.batch_id);
    assert_eq!(reader.calendar_calls.load(Ordering::SeqCst), 1);
    assert_eq!(
        store
            .read_reconciled_manifest(PROVIDER_KIS_CALENDAR, MARKET_KR)
            .expect("reconciled calendar manifest"),
        vec![captured.entry]
    );
}

#[tokio::test]
async fn retained_claim_uuid_is_reused_without_inventing_a_second_calendar_source() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    let reader = FakeKisRead::new(false);
    let provider = KisProvider::kr_etf_core(reader.clone());
    let request = IngestRequest::new(
        MARKET_KR.to_owned(),
        TradingDate::parse(TARGET_DATE).expect("date"),
        UtcTimestamp::parse_rfc3339("2026-08-14T08:00:00Z").expect("now"),
    );
    let retained_batch_id = BatchId::generate();
    let captured = ingest_kis_calendar_with_batch_id(
        &store,
        &provider,
        &request,
        Some("entitlement://kis-live"),
        retained_batch_id,
    )
    .await
    .expect("calendar source capture");
    let claim_root = store.root().join("raw/.calendar-bootstrap");
    std::fs::create_dir_all(&claim_root).expect("claim root");
    std::fs::set_permissions(&claim_root, std::fs::Permissions::from_mode(0o700))
        .expect("claim permissions");
    let claim_path = claim_root.join(format!("{TARGET_DATE}.json"));
    std::fs::write(
        &claim_path,
        serde_json::to_vec(&json!({
            "schema_version": 1,
            "date": TARGET_DATE,
            "source_batch_id": retained_batch_id,
        }))
        .expect("claim JSON"),
    )
    .expect("claim file");
    std::fs::set_permissions(&claim_path, std::fs::Permissions::from_mode(0o600))
        .expect("claim file permissions");

    let source =
        ensure_kis_calendar_source(&store, &provider, &request, Some("entitlement://kis-live"))
            .await
            .expect("retained claim recovery")
            .expect("retained source");
    assert_eq!(source.batch_id, retained_batch_id);
    assert_eq!(source, captured.entry);
    assert_eq!(reader.calendar_calls.load(Ordering::SeqCst), 1);
    assert_eq!(
        store
            .read_reconciled_manifest(PROVIDER_KIS_CALENDAR, MARKET_KR)
            .expect("calendar manifest")
            .len(),
        1
    );
}

#[tokio::test]
async fn tampered_calendar_source_fails_closed_before_non_calendar_fetches() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    std::fs::create_dir_all(store.root().join("raw")).expect("raw root");
    let reader = FakeKisRead::new(false);
    let provider = KisProvider::kr_etf_core(reader.clone());
    let request = IngestRequest::new(
        MARKET_KR.to_owned(),
        TradingDate::parse(TARGET_DATE).expect("date"),
        UtcTimestamp::parse_rfc3339("2026-08-14T08:00:00Z").expect("now"),
    );
    let source =
        ensure_kis_calendar_source(&store, &provider, &request, Some("entitlement://kis-live"))
            .await
            .expect("capture calendar")
            .expect("dedicated source");
    let source_path = store
        .batch_dir(
            PROVIDER_KIS_CALENDAR,
            MARKET_KR,
            &source.date,
            &source.batch_id,
        )
        .join(&source.files[0].file_name);
    std::fs::write(&source_path, b"tampered calendar bytes").expect("tamper source");

    let sink = ReplaySink::default();
    let error = ingest_normalize_publish_kis_with_calendar_source(
        &store,
        &provider,
        &request,
        Some("entitlement://kis-live"),
        &sink,
        Some(&source),
    )
    .await
    .expect_err("tampered source must fail closed");
    assert!(matches!(error, PipelineError::Ingest { .. }));
    assert_eq!(reader.calendar_calls.load(Ordering::SeqCst), 1);
    assert_eq!(reader.calls.load(Ordering::SeqCst), 1);
    assert!(sink.calls.lock().expect("sink calls").is_empty());
}

#[tokio::test]
async fn historical_range_snapshot_keeps_one_calendar_request_for_covered_targets() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    let reader = FakeKisRead::with_calendar_range();
    let provider = KisProvider::kr_etf_core(reader.clone()).with_calendar_snapshot_cache();
    let sink = ReplaySink::default();

    for (date, retrieved_at) in [
        (TARGET_DATE, "2026-08-14T08:00:00Z"),
        (RANGE_SECOND_DATE, "2026-08-15T08:00:00Z"),
    ] {
        let request = IngestRequest::new(
            MARKET_KR.to_owned(),
            TradingDate::parse(date).expect("range date"),
            UtcTimestamp::parse_rfc3339(retrieved_at).expect("range retrieval"),
        );
        let outcome = ingest_normalize_publish_kis_historical_range(
            &store,
            &provider,
            &request,
            Some("entitlement://kis-live"),
            &sink,
        )
        .await
        .expect("historical range EOD publication");
        assert_eq!(outcome.manifest.files.len(), 4);
    }

    assert_eq!(reader.calendar_calls.load(Ordering::SeqCst), 1);
    assert_eq!(reader.calls.load(Ordering::SeqCst), 199);
    let sources = store
        .read_committed_manifest(PROVIDER_KIS, MARKET_KR)
        .unwrap();
    assert_eq!(sources.len(), 2);
    for source in &sources {
        let calendar = source
            .files
            .iter()
            .find(|file| file.kind == ResponseKind::Calendar)
            .unwrap();
        assert_eq!(
            FakeKisRead::query_value(&calendar.request.query, "BASS_DT"),
            "20260814"
        );
    }
}

#[tokio::test]
async fn composite_raw_normalization_and_publication_recovery_is_idempotent() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    let reader = FakeKisRead::new(false);
    let calls = Arc::clone(&reader.calls);
    let provider = KisProvider::kr_etf_core(reader);
    let request = IngestRequest::new(
        MARKET_KR.to_owned(),
        TradingDate::parse(TARGET_DATE).expect("date"),
        UtcTimestamp::parse_rfc3339(RETRIEVED_AT).expect("retrieved at"),
    );
    let sink = ReplaySink::default();
    let ingested = ingest_kis_bundle(&store, &provider, &request, None)
        .await
        .expect("durable four-file raw EOD");
    std::fs::remove_file(store.manifest_path(PROVIDER_KIS, MARKET_KR))
        .expect("interrupt raw manifest tail");

    let normalized = recover_kis_normalization(&store).expect("recover normalization");
    assert_eq!(normalized.outcomes.len(), 1);
    assert_eq!(
        normalized.outcomes[0].source_batch_id,
        ingested.entry.batch_id
    );
    let first = recover_unpublished_scope(&store, &sink, RecoveryScope::KisNormalized)
        .await
        .expect("recover publication");
    let second = recover_unpublished_scope(&store, &sink, RecoveryScope::KisNormalized)
        .await
        .expect("replay publication");

    assert_eq!(first.recovered.len(), 1);
    assert!(first.skipped.is_empty());
    assert!(second.recovered.is_empty());
    assert_eq!(second.skipped.len(), 1);
    assert_eq!(calls.load(Ordering::SeqCst), 100);
    assert_eq!(
        store
            .read_reconciled_manifest(PROVIDER_KIS, MARKET_KR)
            .expect("reconciled raw manifest")
            .len(),
        1
    );
    assert_eq!(
        store
            .read_reconciled_manifest(PROVIDER_KIS_NORMALIZED, MARKET_KR)
            .expect("reconciled normalized manifest")
            .len(),
        1
    );
}

#[tokio::test]
async fn legacy_complete_eod_recovery_requires_authentic_source_metadata() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    let source = append_kis_batch(&store, TARGET_DATE, |_| {});
    let reader = FakeKisRead::new(false);
    let provider = KisProvider::kr_etf_core(reader.clone());
    let request = IngestRequest::new(
        MARKET_KR.to_owned(),
        TradingDate::parse(TARGET_DATE).expect("date"),
        UtcTimestamp::parse_rfc3339(RETRIEVED_AT).expect("retrieved at"),
    );

    let no_new_claim = ensure_kis_calendar_source(&store, &provider, &request, None)
        .await
        .expect("legacy source inspection");
    assert!(no_new_claim.is_none());
    assert_eq!(reader.calls.load(Ordering::SeqCst), 0);

    let metadata_path = store
        .batch_dir(PROVIDER_KIS, MARKET_KR, &source.date, &source.batch_id)
        .join(source.batch_json_file_name());
    let mut metadata: Value =
        serde_json::from_slice(&std::fs::read(&metadata_path).expect("read source metadata"))
            .expect("source metadata JSON");
    metadata["retrieved_at"] = json!("2026-08-14T08:01:00Z");
    let sealed_permissions = std::fs::metadata(&metadata_path).unwrap().permissions();
    std::fs::set_permissions(&metadata_path, std::fs::Permissions::from_mode(0o600))
        .expect("allow fixture owner to alter sealed metadata");
    std::fs::write(
        &metadata_path,
        serde_json::to_vec(&metadata).expect("tampered metadata JSON"),
    )
    .expect("tamper source metadata");
    std::fs::set_permissions(&metadata_path, sealed_permissions)
        .expect("restore sealed metadata permissions");

    let sink = ReplaySink::default();
    let error = ingest_normalize_publish_kis_with_calendar_source(
        &store, &provider, &request, None, &sink, None,
    )
    .await
    .expect_err("legacy source metadata drift must fail closed");
    assert!(matches!(error, PipelineError::Ingest { .. }));
    assert_eq!(reader.calls.load(Ordering::SeqCst), 0);
    assert!(sink.calls.lock().expect("sink calls").is_empty());
}

#[tokio::test]
async fn retained_eod_publication_preserves_an_earlier_dividend_gap() {
    let temp = tempfile::tempdir().unwrap();
    let store = RawStore::new(temp.path());
    std::fs::create_dir_all(store.root().join("raw")).unwrap();
    let entitlement = "entitlement://kis-live";
    let now = UtcTimestamp::parse_rfc3339(RETRIEVED_AT).unwrap();
    let earlier = IngestRequest::new(MARKET_KR.to_owned(), TARGET_DATE.parse().unwrap(), now);
    let later = IngestRequest::new(
        MARKET_KR.to_owned(),
        RANGE_SECOND_DATE.parse().unwrap(),
        UtcTimestamp::parse_rfc3339("2026-08-15T08:00:00Z").unwrap(),
    );
    let reader = FakeKisRead::with_calendar_range();
    let cash_provider = KisProvider::kr_etf_core(CashKisRead(reader.clone()));
    let earlier_source = ingest_kis_bundle(&store, &cash_provider, &earlier, Some(entitlement))
        .await
        .unwrap()
        .entry;
    let provider = KisProvider::kr_etf_core(reader.clone());
    let calendar = ensure_kis_calendar_source(&store, &provider, &later, Some(entitlement))
        .await
        .unwrap()
        .unwrap();
    let source = ingest_kis_raw_eod_with_calendar_source(
        &store,
        &provider,
        &later,
        Some(entitlement),
        &calendar,
    )
    .await
    .unwrap()
    .entry;
    let captures = reader.calls.load(Ordering::SeqCst);
    let sink = ReplaySink::default();

    assert!(matches!(
        recover_kis_normalization(&store),
        Err(PipelineError::Normalize { source, .. })
            if matches!(*source, NormalizeError::UnsupportedAction { .. })
    ));
    assert!(matches!(
        publish_retained_kis_eod(&store, &earlier, entitlement, &sink).await,
        Err(PipelineError::Normalize { source, .. })
            if matches!(*source, NormalizeError::UnsupportedAction { .. })
    ));
    assert!(sink.calls.lock().unwrap().is_empty());
    assert!(sink.calendar_calls.lock().unwrap().is_empty());
    let first = publish_retained_kis_eod(&store, &later, entitlement, &sink)
        .await
        .unwrap();
    assert_eq!(first.published, PublishOutcome::Published);
    assert_eq!(first.manifest.date, later.date);
    assert_eq!(first.manifest.files.len(), 4);
    let calendar_batch_id = first
        .manifest
        .files
        .iter()
        .find(|file| file.kind == ResponseKind::Calendar)
        .and_then(|file| file.copied_from.as_ref())
        .expect("copied calendar provenance")
        .batch_id;
    let replay = publish_retained_kis_eod(&store, &later, entitlement, &sink)
        .await
        .unwrap();
    assert_eq!(replay.published, PublishOutcome::AlreadyPublished);
    assert_eq!(replay.manifest, first.manifest);
    assert_eq!(
        sink.publish_order.lock().unwrap().as_slice(),
        &[
            (
                PROVIDER_KIS_CALENDAR_NORMALIZED.to_owned(),
                calendar_batch_id,
                PublishOutcome::Published,
            ),
            (
                PROVIDER_KIS_NORMALIZED.to_owned(),
                first.manifest.batch_id,
                PublishOutcome::Published,
            ),
            (
                PROVIDER_KIS_CALENDAR_NORMALIZED.to_owned(),
                calendar_batch_id,
                PublishOutcome::AlreadyPublished,
            ),
            (
                PROVIDER_KIS_NORMALIZED.to_owned(),
                first.manifest.batch_id,
                PublishOutcome::AlreadyPublished,
            ),
        ]
    );
    assert_eq!(reader.calls.load(Ordering::SeqCst), captures);
    assert_eq!(
        store
            .read_committed_manifest(PROVIDER_KIS, MARKET_KR)
            .unwrap(),
        vec![earlier_source, source],
    );
    let first_manifest_batch_id = first.manifest.batch_id;
    assert_eq!(
        store
            .read_committed_manifest(PROVIDER_KIS_NORMALIZED, MARKET_KR)
            .unwrap(),
        vec![first.manifest],
    );
    if let Some(db) = common::ScratchDb::create().await {
        let sink = PostgresPublicationSink::new(db.writer.clone());
        let published = publish_retained_kis_eod(&store, &later, entitlement, &sink).await;
        let replayed = publish_retained_kis_eod(&store, &later, entitlement, &sink).await;
        let batches = sqlx::query_as::<_, (chrono::NaiveDate, i64)>(
            "SELECT batch_date, count(*) FROM data_batches
             WHERE provider='KRX' AND market='KR' AND fetch_mode='credentialed'
             GROUP BY batch_date ORDER BY batch_date",
        )
        .fetch_all(&db.supervisor)
        .await;
        let standalone_calendar_batch = sqlx::query_scalar::<_, uuid::Uuid>(
            "SELECT batch.source_batch_id
               FROM trading_calendars AS calendar
               JOIN data_batches AS batch
                 ON batch.source_batch_id = calendar.source_batch_id
                AND batch.provider = 'KRX'
                AND batch.market = 'KR'
                AND batch.batch_date = calendar.session_date
                AND batch.kind = 'CALENDAR'
                AND batch.source_file_name = 'calendar.json'
                AND batch.fetch_mode = 'credentialed'
              WHERE calendar.exchange = 'KRX'
                AND calendar.session_date = $1",
        )
        .bind(later.date.as_naive_date())
        .fetch_optional(&db.supervisor)
        .await;
        let earlier_published = sink
            .has_eod_for_mode(earlier.date, FetchMode::Credentialed)
            .await;
        let later_published = sink
            .has_eod_for_mode(later.date, FetchMode::Credentialed)
            .await;
        db.drop_db().await;
        assert_eq!(published.unwrap().published, PublishOutcome::Published);
        assert_eq!(
            replayed.unwrap().published,
            PublishOutcome::AlreadyPublished
        );
        assert_eq!(batches.unwrap(), vec![(later.date.as_naive_date(), 5)]);
        assert_eq!(
            standalone_calendar_batch.unwrap(),
            Some(calendar_batch_id.as_uuid())
        );
        assert_ne!(calendar_batch_id, first_manifest_batch_id);
        assert!(!earlier_published.unwrap());
        assert!(later_published.unwrap());
    }
}

#[tokio::test]
async fn retained_eod_rejects_conflicting_complete_action_range_before_normalization() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    std::fs::create_dir_all(store.root().join("raw")).expect("raw root");
    let entitlement = "entitlement://kis-live";
    let request = raw_request();
    let empty_reader = FakeKisRead::new(false);
    let eod = ingest_kis_bundle(
        &store,
        &KisProvider::kr_etf_core(empty_reader),
        &request,
        Some(entitlement),
    )
    .await
    .expect("selected EOD with empty actions")
    .entry;
    let selected_actions = store
        .read_batch_bytes(PROVIDER_KIS, MARKET_KR, &eod)
        .expect("read selected EOD actions");
    let empty_eod_dividend = selected_actions
        .iter()
        .find(|file| file.file_name.contains("dividend") && file.file_name.contains("069500"))
        .expect("selected 069500 dividend response");
    let empty_document: Value =
        serde_json::from_slice(&empty_eod_dividend.bytes).expect("selected dividend JSON");
    assert_eq!(empty_document["output1"], json!([]));

    let action_reader = FakeKisRead::new(false);
    let action_range = ingest_kis_action_range(
        &store,
        &KisProvider::kr_etf_core(CashKisRead(action_reader.clone())),
        MARKET_KR,
        request.date,
        request.date,
        request.now,
        KisActionRangeScope::FixedEtf11,
        Some(entitlement),
    )
    .await
    .expect("overlapping complete per-symbol action range");
    assert!(
        action_range
            .entry
            .files
            .iter()
            .all(|file| file.kind == ResponseKind::CorporateActions)
    );
    assert_eq!(action_range.entry.files.len(), 77);
    let positive_dividend = store
        .read_batch_bytes(PROVIDER_KIS, MARKET_KR, &action_range.entry)
        .expect("read committed action range")
        .into_iter()
        .find(|file| file.file_name.contains("dividend") && file.file_name.contains("069500"))
        .expect("069500 dividend response");
    let positive_document: Value =
        serde_json::from_slice(&positive_dividend.bytes).expect("dividend JSON");
    assert_eq!(positive_document["output1"][0]["sht_cd"], "069500");
    assert_eq!(positive_document["output1"][0]["record_date"], "20260814");
    assert_eq!(action_reader.calls.load(Ordering::SeqCst), 77);

    let raw_manifest = store.manifest_path(PROVIDER_KIS, MARKET_KR);
    let raw_before = std::fs::read(&raw_manifest).expect("raw manifest before publication");
    let normalized_manifest = store.manifest_path(PROVIDER_KIS_NORMALIZED, MARKET_KR);
    assert!(!normalized_manifest.exists());
    let replay_sink = ReplaySink::default();

    for _ in 0..2 {
        let error = publish_retained_kis_eod(&store, &request, entitlement, &replay_sink)
            .await
            .expect_err("conflicting complete action evidence must stop publication");
        assert!(matches!(
            error,
            PipelineError::Ingest {
                source: IngestError::ResponseShape { detail }
            } if detail == "EOD_ACTION_SOURCE_CONFLICT"
        ));
        assert_eq!(std::fs::read(&raw_manifest).unwrap(), raw_before);
        assert_no_retained_normalization(&store);
    }
    let raw_entries = store
        .read_committed_manifest(PROVIDER_KIS, MARKET_KR)
        .unwrap();
    assert_eq!(raw_entries.len(), 2);
    assert!(raw_entries.contains(&eod));
    assert!(raw_entries.contains(&action_range.entry));
    assert!(replay_sink.calls.lock().unwrap().is_empty());
    assert_eq!(action_reader.calls.load(Ordering::SeqCst), 77);
    if let Some(db) = common::ScratchDb::create().await {
        let postgres_sink = PostgresPublicationSink::new(db.writer.clone());
        let error = publish_retained_kis_eod(&store, &request, entitlement, &postgres_sink)
            .await
            .expect_err("conflicting action evidence must stop before the database sink");
        assert!(matches!(
            error,
            PipelineError::Ingest {
                source: IngestError::ResponseShape { detail }
            } if detail == "EOD_ACTION_SOURCE_CONFLICT"
        ));
        assert_eq!(std::fs::read(&raw_manifest).unwrap(), raw_before);
        assert!(!normalized_manifest.exists());
        let count = database_eod_batch_count(&db).await;
        db.drop_db().await;
        assert_eq!(count, 0);
    }
}

fn assert_no_retained_normalization(store: &RawStore) {
    for provider in [PROVIDER_KIS_NORMALIZED, PROVIDER_KIS_CALENDAR_NORMALIZED] {
        assert!(!store.manifest_path(provider, MARKET_KR).exists());
        assert!(!store.provider_dir(provider, MARKET_KR).exists());
    }
}

#[tokio::test]
async fn retained_eod_compares_bonus_rows_and_publishes_only_agreed_splits() {
    let entitlement = "entitlement://kis-live";
    let request = raw_request();
    for conflicting in [false, true] {
        let temp = tempfile::tempdir().unwrap();
        let store = RawStore::new(temp.path());
        std::fs::create_dir_all(store.root().join("raw")).unwrap();
        let reader = FakeKisRead::new(false);
        let agreed = KisProvider::kr_etf_core(BonusKisRead(reader.clone(), "100.00"));
        ingest_kis_bundle(&store, &agreed, &request, Some(entitlement))
            .await
            .expect("selected EOD with a bonus issue and an inline calendar");
        let other = KisProvider::kr_etf_core(BonusKisRead(reader.clone(), "50.00"));
        let range_start = OTHER_DATE.parse().unwrap();
        for (provider, scope, rights) in [
            (&agreed, KisActionRangeScope::FixedEtf11, entitlement),
            (
                if conflicting { &other } else { &agreed },
                KisActionRangeScope::WholeMarket,
                entitlement,
            ),
            (
                &other,
                KisActionRangeScope::FixedEtf11,
                "entitlement://old-kis",
            ),
        ] {
            ingest_kis_action_range(
                &store,
                provider,
                MARKET_KR,
                range_start,
                request.date,
                request.now,
                scope,
                Some(rights),
            )
            .await
            .expect("complete cross-date bonus evidence");
        }

        let calls = reader.calls.load(Ordering::SeqCst);
        let sink = ReplaySink::default();
        let result = publish_retained_kis_eod(&store, &request, entitlement, &sink).await;
        if conflicting {
            assert!(matches!(
                result,
                Err(PipelineError::Ingest {
                    source: IngestError::ResponseShape { detail }
                }) if detail == "EOD_ACTION_SOURCE_CONFLICT"
            ));
            assert_no_retained_normalization(&store);
            assert!(sink.calls.lock().unwrap().is_empty());
        } else {
            let result = result.expect("agreed bonus issue is eligible for canonical publication");
            assert_eq!(result.published, PublishOutcome::Published);
            let files = store
                .read_batch_bytes(PROVIDER_KIS_NORMALIZED, MARKET_KR, &result.manifest)
                .unwrap();
            let actions = files
                .iter()
                .find(|file| file.file_name == "corporate-actions.json")
                .unwrap();
            let document: Value = serde_json::from_slice(&actions.bytes).unwrap();
            assert_eq!(
                document["actions"],
                json!([{
                    "instrument": "069500.KRX",
                    "type": "split",
                    "ex_date": "2026-08-17",
                    "record_date": "2026-08-14",
                "ratio": "2.0000:1",
                "split_factor": "2.0000",
                    "currency": "KRW",
                    "available_at": RETRIEVED_AT,
                }])
            );
            assert!(sink.calendar_calls.lock().unwrap().is_empty());
            assert_eq!(sink.calls.lock().unwrap().len(), 1);
        }
        assert_eq!(reader.calls.load(Ordering::SeqCst), calls);
    }
}

#[tokio::test]
async fn retained_eod_rejects_oversized_wire_manifests_and_payloads() {
    let request = raw_request();
    let entitlement = "entitlement://kis-live";
    let db = common::ScratchDb::create().await;
    let postgres_sink = db
        .as_ref()
        .map(|db| PostgresPublicationSink::new(db.writer.clone()));
    let replay_sink = ReplaySink::default();
    for (scope, manifest) in [
        (PROVIDER_KIS, true),
        (PROVIDER_KIS, false),
        (PROVIDER_KIS_CALENDAR, true),
        (PROVIDER_KIS_CALENDAR, false),
    ] {
        let temp = tempfile::tempdir().unwrap();
        let store = RawStore::new(temp.path());
        std::fs::create_dir_all(store.root().join("raw")).unwrap();
        let provider = KisProvider::kr_etf_core(FakeKisRead::new(false));
        let calendar = ensure_kis_calendar_source(&store, &provider, &request, Some(entitlement))
            .await
            .unwrap()
            .unwrap();
        let eod = ingest_kis_raw_eod_with_calendar_source(
            &store,
            &provider,
            &request,
            Some(entitlement),
            &calendar,
        )
        .await
        .unwrap()
        .entry;
        let (path, size) = if manifest {
            (store.manifest_path(scope, MARKET_KR), 8 * 1024 * 1024 + 1)
        } else {
            let batch = if scope == PROVIDER_KIS {
                &eod
            } else {
                &calendar
            };
            let file = batch
                .files
                .iter()
                .find(|file| file.kind == ResponseKind::Calendar)
                .unwrap();
            // Leave the committed size and hash unchanged. Check the opened
            // source against the limit even when its metadata looks small.
            assert!(file.size_bytes < 131_072);
            (
                store
                    .batch_dir(scope, MARKET_KR, &batch.date, &batch.batch_id)
                    .join(&file.file_name),
                131_073,
            )
        };
        let permissions = std::fs::metadata(&path).unwrap().permissions();
        std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o600)).unwrap();
        std::fs::OpenOptions::new()
            .write(true)
            .open(&path)
            .unwrap()
            .set_len(size)
            .unwrap();
        std::fs::set_permissions(&path, permissions).unwrap();

        let error = match postgres_sink.as_ref() {
            Some(sink) => publish_retained_kis_eod(&store, &request, entitlement, sink).await,
            None => publish_retained_kis_eod(&store, &request, entitlement, &replay_sink).await,
        }
        .expect_err("oversized retained input must fail before normalization");
        assert!(
            matches!(&error, PipelineError::Ingest { source: IngestError::ResponseShape { detail } }
                if detail == &format!("EOD_RAW_SNAPSHOT:{scope}:SOURCE_SCAN_LIMIT")),
            "{scope} {manifest} returned {error}"
        );
        assert_no_retained_normalization(&store);
    }
    assert!(replay_sink.calls.lock().unwrap().is_empty());
    if let Some(db) = db {
        let count = database_eod_batch_count(&db).await;
        db.drop_db().await;
        assert_eq!(count, 0);
    }
}

#[tokio::test]
async fn retained_eod_rejects_wrong_inline_calendar_request_metadata() {
    for wrong_field in ["tr_id", "bass_dt", "tr_cont"] {
        let temp = tempfile::tempdir().expect("tempdir");
        let store = RawStore::new(temp.path().join("data"));
        std::fs::create_dir_all(store.root().join("raw")).expect("raw root");
        let entitlement = "entitlement://kis-live";
        let request = raw_request();
        let reader = FakeKisRead::new(false);
        let provider = KisProvider::kr_etf_core(reader.clone());
        let mut envelopes = provider
            .fetch(&FetchRequest::new(
                MARKET_KR.to_owned(),
                request.date,
                request.now,
            ))
            .await
            .expect("fixture EOD response");
        let calendar = envelopes
            .iter_mut()
            .find(|envelope| envelope.kind == ResponseKind::Calendar)
            .expect("inline calendar response");
        let calendar_document: Value =
            serde_json::from_slice(&calendar.bytes).expect("calendar JSON");
        assert_eq!(calendar_document["output"][0]["bass_dt"], "20260814");
        assert_eq!(calendar_document["output"][0]["opnd_yn"], "Y");
        match wrong_field {
            "tr_id" => {
                calendar
                    .request
                    .headers
                    .iter_mut()
                    .find(|(key, _)| key == "tr_id")
                    .expect("calendar TR-ID metadata")
                    .1 = "FHKST03010100".to_owned();
            }
            "bass_dt" => {
                calendar
                    .request
                    .query
                    .iter_mut()
                    .find(|(key, _)| key == "BASS_DT")
                    .expect("calendar target-date metadata")
                    .1 = "20260813".to_owned();
            }
            "tr_cont" => {
                calendar
                    .request
                    .headers
                    .iter_mut()
                    .find(|(key, _)| key == "tr_cont")
                    .expect("calendar continuation metadata")
                    .1 = "N".to_owned();
            }
            _ => unreachable!(),
        }
        let batch_id = envelopes[0].batch_id;
        let source = store
            .store_batch(
                &BatchSpec {
                    provider: PROVIDER_KIS,
                    market: MARKET_KR,
                    date: &request.date,
                    batch_id,
                    entitlement_reference: Some(entitlement),
                    mode: FetchMode::Credentialed,
                },
                &envelopes,
            )
            .expect("commit fixture EOD with bad calendar request metadata");
        let calls = reader.calls.load(Ordering::SeqCst);
        let raw_manifest = store.manifest_path(PROVIDER_KIS, MARKET_KR);
        let raw_before = std::fs::read(&raw_manifest).expect("raw manifest before publication");
        let sink = ReplaySink::default();

        for _ in 0..2 {
            let error = publish_retained_kis_eod(&store, &request, entitlement, &sink)
                .await
                .expect_err("wrong calendar request metadata must fail before publication");
            assert!(matches!(
                error,
                PipelineError::Normalize { source, .. }
                    if matches!(*source, NormalizeError::InvalidCalendarSource { .. })
            ));
            assert_eq!(std::fs::read(&raw_manifest).unwrap(), raw_before);
            assert_no_retained_normalization(&store);
            assert!(sink.calls.lock().unwrap().is_empty());
        }
        assert_eq!(
            store
                .read_committed_manifest(PROVIDER_KIS, MARKET_KR)
                .unwrap(),
            vec![source],
        );
        assert_eq!(reader.calls.load(Ordering::SeqCst), calls);
    }
}

#[tokio::test]
async fn retained_eod_rejects_earlier_origin_calendar_before_normalization() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    std::fs::create_dir_all(store.root().join("raw")).expect("raw root");
    let entitlement = "entitlement://kis-live";
    let reader = FakeKisRead::with_calendar_range();
    let provider = KisProvider::kr_etf_core(reader.clone());
    let original_request = raw_request();
    let calendar =
        ensure_kis_calendar_source(&store, &provider, &original_request, Some(entitlement))
            .await
            .expect("capture same-day calendar original")
            .expect("calendar original");
    let target_request = IngestRequest::new(
        MARKET_KR.to_owned(),
        RANGE_SECOND_DATE.parse().expect("target date"),
        UtcTimestamp::parse_rfc3339("2026-08-15T08:00:00Z").expect("target retrieval time"),
    );
    let source = ingest_kis_raw_eod_with_calendar_source(
        &store,
        &provider,
        &target_request,
        Some(entitlement),
        &calendar,
    )
    .await
    .expect("collection may retain the earlier original without relabeling")
    .entry;
    let copied_calendar = source
        .files
        .iter()
        .find(|file| file.kind == ResponseKind::Calendar)
        .expect("copied calendar file");
    let origin = copied_calendar
        .copied_from
        .as_ref()
        .expect("preserved source provenance");
    assert_eq!(origin.batch_id, calendar.batch_id);
    assert_eq!(calendar.date, original_request.date);
    assert_ne!(calendar.date, target_request.date);
    let calls = reader.calls.load(Ordering::SeqCst);
    let raw_manifest = store.manifest_path(PROVIDER_KIS, MARKET_KR);
    let raw_before = std::fs::read(&raw_manifest).expect("raw manifest before publication");
    let calendar_manifest = store.manifest_path(PROVIDER_KIS_CALENDAR, MARKET_KR);
    let calendar_before = std::fs::read(&calendar_manifest).expect("calendar manifest before");
    let sink = ReplaySink::default();

    for _ in 0..2 {
        let error = publish_retained_kis_eod(&store, &target_request, entitlement, &sink)
            .await
            .expect_err("retained CLI must reject earlier-origin calendar provenance up front");
        assert!(matches!(
            error,
            PipelineError::Ingest {
                source: IngestError::ResponseShape { detail }
            } if detail == "EOD_CALENDAR_ORIGIN_INVALID"
        ));
        assert_eq!(std::fs::read(&raw_manifest).unwrap(), raw_before);
        assert_eq!(std::fs::read(&calendar_manifest).unwrap(), calendar_before);
        assert_no_retained_normalization(&store);
        assert!(sink.calls.lock().unwrap().is_empty());
    }
    assert_eq!(reader.calls.load(Ordering::SeqCst), calls);
}

#[tokio::test]
async fn target_date_normalized_replay_does_not_publish_other_backlog_or_refetch() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    let _target_source = append_kis_batch(&store, TARGET_DATE, |_| {});
    let _other_source = append_kis_batch(&store, OTHER_DATE, |_| {});
    let normalized = recover_kis_normalization(&store).expect("normalize durable KIS sources");
    assert_eq!(normalized.outcomes.len(), 2);
    let target_batch_id = normalized
        .outcomes
        .iter()
        .find(|outcome| outcome.entry.date == TradingDate::parse(TARGET_DATE).unwrap())
        .expect("target normalized entry")
        .entry
        .batch_id;
    let other_batch_id = normalized
        .outcomes
        .iter()
        .find(|outcome| outcome.entry.date == TradingDate::parse(OTHER_DATE).unwrap())
        .expect("other normalized entry")
        .entry
        .batch_id;
    let sink = ReplaySink::default();

    let first = recover_unpublished_normalized_for_date(
        &store,
        &sink,
        &normalized,
        TradingDate::parse(TARGET_DATE).expect("target date"),
    )
    .await
    .expect("target-date recovery");
    assert_eq!(first.recovered, vec![target_batch_id]);
    assert!(first.skipped.is_empty());
    assert_eq!(
        sink.calls
            .lock()
            .expect("sink calls")
            .iter()
            .map(|(batch_id, _, _)| *batch_id)
            .collect::<Vec<_>>(),
        vec![target_batch_id],
        "ingest retry must not publish another date or refetch the target"
    );

    let second = recover_unpublished_normalized_for_date(
        &store,
        &sink,
        &normalized,
        TradingDate::parse(TARGET_DATE).expect("target date"),
    )
    .await
    .expect("idempotent target-date recovery");
    assert!(second.recovered.is_empty());
    assert_eq!(second.skipped, vec![target_batch_id]);
    assert!(
        !sink
            .calls
            .lock()
            .expect("sink calls")
            .iter()
            .any(|(batch_id, _, _)| *batch_id == other_batch_id)
    );
}

#[tokio::test]
async fn copied_calendar_crash_recovery_publishes_standalone_calendar_row() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    std::fs::create_dir_all(store.root().join("raw")).expect("raw root");
    let entitlement = "entitlement://kis-live";
    let provider = KisProvider::kr_etf_core(FakeKisRead::with_calendar_range());
    let target_date = TradingDate::parse(RANGE_SECOND_DATE).expect("target date");
    let request = IngestRequest::new(
        MARKET_KR.to_owned(),
        target_date,
        UtcTimestamp::parse_rfc3339("2026-08-15T08:00:00Z").expect("retrieved at"),
    );

    let calendar = ensure_kis_calendar_source(&store, &provider, &request, Some(entitlement))
        .await
        .expect("ensure calendar source")
        .expect("standalone calendar claim");
    let _raw_eod = ingest_kis_raw_eod_with_calendar_source(
        &store,
        &provider,
        &request,
        Some(entitlement),
        &calendar,
    )
    .await
    .expect("raw eod with copied calendar");
    let normalized = recover_kis_normalization(&store).expect("normalize durable KIS source");
    assert_eq!(normalized.outcomes.len(), 1);
    let eod_manifest = &normalized.outcomes[0].entry;
    let eod_batch_id = eod_manifest.batch_id;
    let calendar_batch_id = eod_manifest
        .files
        .iter()
        .find(|file| file.kind == ResponseKind::Calendar)
        .and_then(|file| file.copied_from.as_ref())
        .expect("copied calendar provenance")
        .batch_id;
    assert_ne!(calendar_batch_id, eod_batch_id);

    let expected_missing_and_replay_order = [
        (
            PROVIDER_KIS_CALENDAR_NORMALIZED.to_owned(),
            calendar_batch_id,
            PublishOutcome::Published,
        ),
        (
            PROVIDER_KIS_NORMALIZED.to_owned(),
            eod_batch_id,
            PublishOutcome::Published,
        ),
        (
            PROVIDER_KIS_CALENDAR_NORMALIZED.to_owned(),
            calendar_batch_id,
            PublishOutcome::AlreadyPublished,
        ),
        (
            PROVIDER_KIS_NORMALIZED.to_owned(),
            eod_batch_id,
            PublishOutcome::AlreadyPublished,
        ),
    ];

    // 1. Target-date crash recovery (`Missing` -> `Complete` idempotent replay).
    let date_sink = ReplaySink::default();
    let first_date =
        recover_unpublished_normalized_for_date(&store, &date_sink, &normalized, target_date)
            .await
            .expect("target-date crash recovery");
    assert_eq!(first_date.recovered, vec![eod_batch_id]);
    assert!(first_date.skipped.is_empty());
    let second_date =
        recover_unpublished_normalized_for_date(&store, &date_sink, &normalized, target_date)
            .await
            .expect("idempotent target-date recovery");
    assert!(second_date.recovered.is_empty());
    assert_eq!(second_date.skipped, vec![eod_batch_id]);
    assert_eq!(
        date_sink
            .publish_order
            .lock()
            .expect("order lock")
            .as_slice(),
        expected_missing_and_replay_order.as_slice()
    );

    // 2. Scoped page crash recovery (`Missing` -> `Complete` idempotent replay).
    let scope_sink = ReplaySink::default();
    let first_scope = recover_unpublished_scope(&store, &scope_sink, RecoveryScope::KisNormalized)
        .await
        .expect("scoped crash recovery");
    assert_eq!(first_scope.recovered, vec![eod_batch_id]);
    assert!(first_scope.skipped.is_empty());
    let second_scope = recover_unpublished_scope(&store, &scope_sink, RecoveryScope::KisNormalized)
        .await
        .expect("idempotent scoped recovery");
    assert!(second_scope.recovered.is_empty());
    assert_eq!(second_scope.skipped, vec![eod_batch_id]);
    assert_eq!(
        scope_sink
            .publish_order
            .lock()
            .expect("order lock")
            .as_slice(),
        expected_missing_and_replay_order.as_slice()
    );

    // 3. Legacy backfill when EOD was already published (`Complete`) without standalone calendar.
    let eod_bundle =
        PublicationBundle::from_raw(&store, eod_manifest).expect("normalized EOD bundle");
    let backfill_date_sink = ReplaySink::default();
    assert_eq!(
        backfill_date_sink
            .publish(&eod_bundle)
            .await
            .expect("pre-publish EOD only"),
        PublishOutcome::Published
    );
    let backfill_date = recover_unpublished_normalized_for_date(
        &store,
        &backfill_date_sink,
        &normalized,
        target_date,
    )
    .await
    .expect("target-date legacy calendar backfill");
    assert!(backfill_date.recovered.is_empty());
    assert_eq!(backfill_date.skipped, vec![eod_batch_id]);
    assert_eq!(
        backfill_date_sink
            .publish_order
            .lock()
            .expect("order lock")
            .as_slice(),
        &[
            (
                PROVIDER_KIS_NORMALIZED.to_owned(),
                eod_batch_id,
                PublishOutcome::Published,
            ),
            (
                PROVIDER_KIS_CALENDAR_NORMALIZED.to_owned(),
                calendar_batch_id,
                PublishOutcome::Published,
            ),
            (
                PROVIDER_KIS_NORMALIZED.to_owned(),
                eod_batch_id,
                PublishOutcome::AlreadyPublished,
            ),
        ]
    );

    let backfill_scope_sink = ReplaySink::default();
    assert_eq!(
        backfill_scope_sink
            .publish(&eod_bundle)
            .await
            .expect("pre-publish EOD only"),
        PublishOutcome::Published
    );
    let backfill_scope =
        recover_unpublished_scope(&store, &backfill_scope_sink, RecoveryScope::KisNormalized)
            .await
            .expect("scoped legacy calendar backfill");
    assert!(backfill_scope.recovered.is_empty());
    assert_eq!(backfill_scope.skipped, vec![eod_batch_id]);
    assert_eq!(
        backfill_scope_sink
            .publish_order
            .lock()
            .expect("order lock")
            .as_slice(),
        &[
            (
                PROVIDER_KIS_NORMALIZED.to_owned(),
                eod_batch_id,
                PublishOutcome::Published,
            ),
            (
                PROVIDER_KIS_CALENDAR_NORMALIZED.to_owned(),
                calendar_batch_id,
                PublishOutcome::Published,
            ),
            (
                PROVIDER_KIS_NORMALIZED.to_owned(),
                eod_batch_id,
                PublishOutcome::AlreadyPublished,
            ),
        ]
    );

    // 4. Real PostgreSQL verification for both Missing crash recovery and Complete legacy backfill.
    let exact_join_sql = "SELECT batch.source_batch_id
           FROM trading_calendars AS calendar
           JOIN data_batches AS batch
             ON batch.source_batch_id = calendar.source_batch_id
            AND batch.provider = 'KRX'
            AND batch.market = 'KR'
            AND batch.batch_date = calendar.session_date
            AND batch.kind = 'CALENDAR'
            AND batch.source_file_name = 'calendar.json'
            AND batch.fetch_mode = 'credentialed'
          WHERE calendar.exchange = 'KRX'
            AND calendar.session_date = $1";

    if let Some(db) = common::ScratchDb::create().await {
        let sink = PostgresPublicationSink::new(db.writer.clone());
        let recovered =
            recover_unpublished_normalized_for_date(&store, &sink, &normalized, target_date).await;
        let replayed =
            recover_unpublished_normalized_for_date(&store, &sink, &normalized, target_date).await;
        let count = database_eod_batch_count(&db).await;
        let joined = sqlx::query_scalar::<_, uuid::Uuid>(exact_join_sql)
            .bind(target_date.as_naive_date())
            .fetch_optional(&db.supervisor)
            .await;
        db.drop_db().await;
        let recovered = recovered.expect("PG target-date crash recovery");
        assert_eq!(recovered.recovered, vec![eod_batch_id]);
        assert!(recovered.skipped.is_empty());
        let replayed = replayed.expect("PG target-date replay");
        assert!(replayed.recovered.is_empty());
        assert_eq!(replayed.skipped, vec![eod_batch_id]);
        assert_eq!(count, 5);
        assert_eq!(
            joined.expect("exact join"),
            Some(calendar_batch_id.as_uuid())
        );
    }

    if let Some(db) = common::ScratchDb::create().await {
        let sink = PostgresPublicationSink::new(db.writer.clone());
        let legacy_pre = sink.publish(&eod_bundle).await;
        let count_before = database_eod_batch_count(&db).await;
        let joined_before = sqlx::query_scalar::<_, uuid::Uuid>(exact_join_sql)
            .bind(target_date.as_naive_date())
            .fetch_optional(&db.supervisor)
            .await;
        let backfilled =
            recover_unpublished_scope(&store, &sink, RecoveryScope::KisNormalized).await;
        let replayed = recover_unpublished_scope(&store, &sink, RecoveryScope::KisNormalized).await;
        let count_after = database_eod_batch_count(&db).await;
        let joined_after = sqlx::query_scalar::<_, uuid::Uuid>(exact_join_sql)
            .bind(target_date.as_naive_date())
            .fetch_optional(&db.supervisor)
            .await;
        db.drop_db().await;
        assert_eq!(
            legacy_pre.expect("legacy EOD-only publish"),
            PublishOutcome::Published
        );
        assert_eq!(count_before, 4);
        assert_eq!(joined_before.expect("pre-backfill join"), None);
        let backfilled = backfilled.expect("PG scoped legacy backfill");
        assert!(backfilled.recovered.is_empty());
        assert_eq!(backfilled.skipped, vec![eod_batch_id]);
        let replayed = replayed.expect("PG scoped replay");
        assert!(replayed.recovered.is_empty());
        assert_eq!(replayed.skipped, vec![eod_batch_id]);
        assert_eq!(count_after, 5);
        assert_eq!(
            joined_after.expect("post-backfill join"),
            Some(calendar_batch_id.as_uuid())
        );
    }
}

#[tokio::test]
async fn kis_ingest_normalize_publish_is_canonical_and_recovery_is_idempotent() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    let reader = FakeKisRead::new(false);
    let calls = Arc::clone(&reader.calls);
    let provider = KisProvider::kr_etf_core(reader);
    let request = market_data::IngestRequest::new(
        MARKET_KR.to_owned(),
        TradingDate::parse(TARGET_DATE).expect("target date"),
        UtcTimestamp::parse_rfc3339(RETRIEVED_AT).expect("retrieved at"),
    );
    let sink = ReplaySink::default();

    let first = ingest_normalize_publish_kis(&store, &provider, &request, None, &sink)
        .await
        .expect("KIS fake ingest and publication");
    assert_eq!(first.manifest.provider, PROVIDER_KIS_NORMALIZED);
    assert_eq!(first.manifest.mode, FetchMode::Credentialed);
    assert_eq!(first.published, PublishOutcome::Published);
    assert_eq!(calls.load(Ordering::SeqCst), 100);
    assert_eq!(
        store
            .read_reconciled_manifest(PROVIDER_KIS, MARKET_KR)
            .expect("wire manifest")
            .len(),
        1
    );
    assert_eq!(
        store
            .read_reconciled_manifest(PROVIDER_KIS_NORMALIZED, MARKET_KR)
            .expect("normalized manifest")
            .len(),
        1
    );

    let normalized = recover_kis_normalization(&store).expect("replay normalization");
    assert_eq!(normalized.outcomes.len(), 1);
    let recovery = recover_unpublished_scope(&store, &sink, RecoveryScope::KisNormalized)
        .await
        .expect("replay publication");
    assert!(recovery.recovered.is_empty());
    assert_eq!(recovery.skipped, vec![first.manifest.batch_id]);
    assert_eq!(
        store
            .read_reconciled_manifest(PROVIDER_KIS_NORMALIZED, MARKET_KR)
            .expect("normalized manifest after replay")
            .len(),
        1
    );
    assert_eq!(calls.load(Ordering::SeqCst), 100);
}

#[tokio::test]
async fn malformed_kis_normalization_is_permanent_after_wire_commit_and_never_publishes() {
    let temp = tempfile::tempdir().expect("tempdir");
    let store = RawStore::new(temp.path().join("data"));
    let provider = KisProvider::kr_etf_core(FakeKisRead::new(true));
    let request = market_data::IngestRequest::new(
        MARKET_KR.to_owned(),
        TradingDate::parse(TARGET_DATE).expect("target date"),
        UtcTimestamp::parse_rfc3339(RETRIEVED_AT).expect("retrieved at"),
    );
    let sink = ReplaySink::default();

    let error = ingest_normalize_publish_kis(&store, &provider, &request, None, &sink)
        .await
        .expect_err("malformed canonical field");
    assert_eq!(error.failure_class(), FailureClass::Permanent);
    assert_eq!(error.stage(), PipelineStage::VerifyRaw);
    assert!(matches!(error, PipelineError::Normalize { .. }));
    assert_eq!(
        store
            .read_reconciled_manifest(PROVIDER_KIS, MARKET_KR)
            .expect("durable wire batch")
            .len(),
        1
    );
    assert!(
        store
            .read_reconciled_manifest(PROVIDER_KIS_NORMALIZED, MARKET_KR)
            .expect("normalized manifest")
            .is_empty()
    );
    assert!(sink.calls.lock().expect("sink calls").is_empty());
}

#[test]
fn malformed_normalization_is_permanent_and_preserves_source() {
    let (_temp, store, source) = seed_kis_store(|wires| {
        let bar = wires
            .iter_mut()
            .find(|wire| wire.kind == ResponseKind::Bars)
            .expect("bar");
        let mut document: Value = serde_json::from_slice(&bar.bytes).expect("bar json");
        document["output2"][0]
            .as_object_mut()
            .expect("bar row")
            .remove("stck_clpr");
        bar.bytes = serde_json::to_vec(&document).expect("malformed bar");
    });
    let error = recover_kis_normalization(&store).expect_err("malformed KIS source");
    assert_eq!(error.batch_id(), Some(source.batch_id));
    assert_eq!(error.stage(), PipelineStage::VerifyRaw);
    assert_eq!(error.failure_class(), FailureClass::Permanent);
    assert!(matches!(error, PipelineError::Normalize { .. }));
    assert!(store.manifest_path(PROVIDER_KIS, MARKET_KR).is_file());
    assert!(
        store
            .read_manifest(PROVIDER_KIS_NORMALIZED, MARKET_KR)
            .unwrap()
            .is_empty()
    );
}

#[test]
fn normalization_store_io_and_collision_are_retryable_but_schema_is_not() {
    let batch_id = BatchId::generate();
    let io = PipelineError::Normalize {
        batch_id,
        source: Box::new(NormalizeError::Store(StoreError::Io {
            context: "test".into(),
            source: std::io::Error::other("offline"),
        })),
    };
    assert_eq!(io.failure_class(), FailureClass::Retryable);
    assert!(io.is_retryable());
    assert!(io.source().is_some());
    assert!(io.to_string().contains(&batch_id.to_string()));

    let collision = PipelineError::Normalize {
        batch_id,
        source: Box::new(NormalizeError::Store(StoreError::FileExists {
            path: "batch".into(),
        })),
    };
    assert!(collision.is_retryable());

    let malformed = PipelineError::Normalize {
        batch_id,
        source: Box::new(NormalizeError::Malformed {
            kind: ResponseKind::Bars,
            file_name: "bars.json".into(),
            reason: "schema drift".into(),
        }),
    };
    assert_eq!(malformed.failure_class(), FailureClass::Permanent);
    assert!(!malformed.is_retryable());
}

#[test]
fn recovery_scope_owns_the_only_publishable_provider_pairs() {
    assert_eq!(RecoveryScope::Krx.provider(), "krx");
    assert_eq!(RecoveryScope::Krx.market(), MARKET_KR);
    assert_eq!(
        RecoveryScope::KisNormalized.provider(),
        PROVIDER_KIS_NORMALIZED
    );
    assert_eq!(RecoveryScope::KisNormalized.market(), MARKET_KR);
    assert!(RecoveryScope::KisNormalized.is_kis_normalized());
}
