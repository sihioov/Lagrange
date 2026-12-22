//! Provider-wire to provider-neutral normalization for KIS EOD deliveries.
//!
//! KIS responses are deliberately kept in the immutable `provider=kis` raw
//! batch.  This module reads that batch, maps only documented fields into the
//! existing four-document contract, and writes a second immutable
//! `provider=kis-normalized` batch with
//! exactly one document per [`ResponseKind`].  The wire batch is never
//! rewritten or deleted.  Every canonical document carries the complete
//! upstream batch/file/hash lineage in `_lineage` so a normalized row can be
//! traced back without consulting mutable state.

use std::collections::{BTreeMap, BTreeSet};
use std::str::FromStr;
use std::time::Duration;

use domain::{BatchId, ContentHash, FixedPoint, TradingDate};
use serde::{Deserialize, Serialize};
use serde_json::{Map, Number, Value};
use uuid::Uuid;

use crate::contract::{
    FetchMode, MARKET_KR, PROVIDER_KIS, PROVIDER_KIS_CALENDAR, PROVIDER_KIS_CALENDAR_NORMALIZED,
    PROVIDER_KIS_NORMALIZED, RawEnvelope, RequestMetadata, ResponseKind, SourceFileReference,
    StoredFile,
};
use crate::ingest::VerifiedRetainedKisEod;
use crate::providers::kis::{
    CALENDAR_FILE_NAME, CALENDAR_PATH, KR_ETF_CORE_SYMBOLS, calendar_query,
    calendar_request_headers,
};
use crate::storage::{BatchSpec, FileEntry, ManifestEntry, RawOriginalRead, RawStore, StoreError};
use crate::validate::validate_response;

const NORMALIZER: &str = "kis-wire-to-canonical-v2";
const NORMALIZER_SCHEMA_VERSION: u32 = 1;
/// Stable calendar document identity emitted by the KIS `chk-holiday` mapper.
pub const KIS_CALENDAR_DOCUMENT_ID: &str = "kis-chk-holiday-v1";
/// Stable source-version identity used by the calendar publication tables.
pub const KIS_CALENDAR_SOURCE_VERSION: &str = "kis-chk-holiday-v1:schema-1";
/// Stable normalizer identity for the calendar-only canonical scope.
pub const KIS_CALENDAR_NORMALIZER: &str = "kis-calendar-wire-to-canonical-v1";
/// Schema version for [`KIS_CALENDAR_NORMALIZER`].
pub const KIS_CALENDAR_NORMALIZER_SCHEMA_VERSION: u32 = 1;
/// Request-metadata endpoint prefix for calendar-only canonical files.
pub const KIS_CALENDAR_NORMALIZED_ENDPOINT_PREFIX: &str = "kis-calendar.normalized";
const COLLISION_RETRIES: usize = 100;
const COLLISION_RETRY_DELAY: Duration = Duration::from_millis(2);
const DAILY_BARS_ENDPOINT: &str = "/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice";
const REFERENCE_ENDPOINT: &str = "/uapi/domestic-stock/v1/quotations/inquire-price";
const KSD_ENDPOINTS: [&str; 6] = [
    "/uapi/domestic-stock/v1/ksdinfo/paidin-capin",
    "/uapi/domestic-stock/v1/ksdinfo/bonus-issue",
    "/uapi/domestic-stock/v1/ksdinfo/dividend",
    "/uapi/domestic-stock/v1/ksdinfo/merger-split",
    "/uapi/domestic-stock/v1/ksdinfo/rev-split",
    "/uapi/domestic-stock/v1/ksdinfo/cap-dcrs",
];

/// One immutable source file recorded in normalization lineage.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct NormalizationSourceFile {
    pub kind: ResponseKind,
    pub file_name: String,
    pub content_hash: ContentHash,
}

/// The source identity attached to each canonical document.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct NormalizationLineage {
    pub schema_version: u32,
    pub normalizer: String,
    pub upstream_provider: String,
    pub upstream_market: String,
    pub upstream_batch_id: BatchId,
    pub upstream_files: Vec<NormalizationSourceFile>,
}

/// A stored canonical KIS batch and the source identity it was derived from.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct NormalizationOutcome {
    pub source_batch_id: BatchId,
    pub entry: ManifestEntry,
    pub files: Vec<StoredFile>,
    pub lineage: NormalizationLineage,
}

/// Why a KIS wire batch could not be mapped into the neutral contract.
#[derive(Debug, thiserror::Error)]
pub enum NormalizeError {
    #[error(
        "normalization supports only {expected_provider}/{expected_market}, got {provider}/{market}"
    )]
    UnsupportedScope {
        expected_provider: &'static str,
        expected_market: &'static str,
        provider: String,
        market: String,
    },
    #[error("source KIS batch is not credentialed")]
    UnsupportedMode,
    #[error("existing deterministic normalized batch {batch_id} conflicts: {reason}")]
    ExistingBatchConflict { batch_id: BatchId, reason: String },
    #[error("normalized evidence count differs from manifest: expected {expected}, got {actual}")]
    EvidenceCountMismatch { expected: usize, actual: usize },
    #[error("normalized evidence is missing manifest file {file_name}")]
    EvidenceMissing { file_name: String },
    #[error("normalized evidence contains unmanifested file {file_name}")]
    EvidenceUnexpected { file_name: String },
    #[error("normalized evidence hash mismatch for {file_name}: expected {expected}, got {actual}")]
    EvidenceHashMismatch {
        file_name: String,
        expected: String,
        actual: String,
    },
    #[error(
        "normalized evidence size mismatch for {file_name}: expected {expected} bytes, got {actual}"
    )]
    EvidenceSizeMismatch {
        file_name: String,
        expected: u64,
        actual: u64,
    },
    #[error("source Raw read failed: {0}")]
    Store(#[from] StoreError),
    #[error("source KIS batch is missing {kind} response files")]
    MissingKind { kind: ResponseKind },
    #[error("source KIS file {file_name} has unexpected endpoint {endpoint}")]
    UnexpectedEndpoint { file_name: String, endpoint: String },
    #[error("malformed KIS {kind} file {file_name}: {reason}")]
    Malformed {
        kind: ResponseKind,
        file_name: String,
        reason: String,
    },
    #[error("KIS {kind} file {file_name} is missing field {field}")]
    MissingField {
        kind: ResponseKind,
        file_name: String,
        field: String,
    },
    #[error("invalid KIS {kind} field {field} in {file_name}: {value}")]
    InvalidField {
        kind: ResponseKind,
        file_name: String,
        field: String,
        value: String,
    },
    #[error("duplicate {kind} row {key} in KIS source")]
    DuplicateRow { kind: ResponseKind, key: String },
    #[error("conflicting {kind} row {key} in KIS source")]
    ConflictingRow { kind: ResponseKind, key: String },
    #[error("KIS corporate-action row in {file_name} cannot be represented: {reason}")]
    UnsupportedAction { file_name: String, reason: String },
    #[error("canonical {kind} document failed neutral validation: {reason}")]
    CanonicalValidation { kind: ResponseKind, reason: String },
    #[error("canonical {kind} document serialization failed: {reason}")]
    Serialization { kind: ResponseKind, reason: String },
    #[error("calendar has no target-date observation for {target_date}")]
    MissingTargetObservation { target_date: String },
    #[error("calendar source manifest is not the exact one-file contract: {reason}")]
    InvalidCalendarSource { reason: String },
    #[error("calendar source manifest is not the committed source: {reason}")]
    CalendarSourceManifestConflict { reason: String },
    #[error(
        "target-date bar coverage disagrees with calendar for {target_date}: open={calendar_open}, expected={expected}, actual={actual}"
    )]
    TargetBarCoverage {
        target_date: String,
        calendar_open: bool,
        expected: usize,
        actual: usize,
        missing: Vec<String>,
        unexpected: Vec<String>,
    },
}

/// Returns the stable canonical batch identity for one KIS source batch.
///
/// The normalizer version is part of the UUID-v5 name, so a future mapping
/// version cannot silently reuse bytes produced by this version.
pub fn deterministic_kis_normalized_batch_id(source_batch_id: BatchId) -> BatchId {
    let name = format!(
        "provider={PROVIDER_KIS_NORMALIZED}\nnormalizer={NORMALIZER}\nsource_batch={source_batch_id}"
    );
    BatchId::from_uuid(Uuid::new_v5(&Uuid::NAMESPACE_URL, name.as_bytes()))
}

/// Returns the stable canonical batch identity for one calendar-only KIS
/// source batch.
pub fn deterministic_kis_calendar_normalized_batch_id(source_batch_id: BatchId) -> BatchId {
    let name = format!(
        "provider={PROVIDER_KIS_CALENDAR_NORMALIZED}\nnormalizer={KIS_CALENDAR_NORMALIZER}\nsource_batch={source_batch_id}"
    );
    BatchId::from_uuid(Uuid::new_v5(&Uuid::NAMESPACE_URL, name.as_bytes()))
}

/// Reads one stored KIS wire batch, normalizes it, and stores one immutable
/// `provider=kis-normalized` batch. The canonical identity is deterministic
/// for the source batch, so retries return the already verified immutable
/// result instead of appending a second manifest row. The source batch is
/// only read through RawStore's hash verification path and is never changed.
pub fn normalize_kis_batch(
    raw: &RawStore,
    source: &ManifestEntry,
) -> Result<NormalizationOutcome, NormalizeError> {
    validate_source_scope(source)?;
    let stored = raw.read_batch_bytes(&source.provider, &source.market, source)?;
    let batch_id = deterministic_kis_normalized_batch_id(source.batch_id);
    let envelopes = normalize_kis_envelopes_with_store(raw, source, &stored, batch_id)?;
    persist_kis_batch(raw, source, &envelopes)
}

/// Verified canonical readback tied to the wire snapshots used to produce it.
pub struct RetainedKisNormalization<'store> {
    source: VerifiedRetainedKisEod<'store>,
    eod: NormalizationOutcome,
    calendar: Option<NormalizationOutcome>,
}

impl RetainedKisNormalization<'_> {
    pub fn entry(&self) -> &ManifestEntry {
        &self.eod.entry
    }

    pub fn calendar_entry(&self) -> Option<&ManifestEntry> {
        self.calendar.as_ref().map(|batch| &batch.entry)
    }

    pub fn into_entry(self) -> ManifestEntry {
        self.eod.entry
    }

    fn originals(&self) -> impl Iterator<Item = (&ManifestEntry, &[StoredFile])> {
        std::iter::once((&self.eod.entry, self.eod.files.as_slice()))
            .chain(
                self.calendar
                    .iter()
                    .map(|batch| (&batch.entry, batch.files.as_slice())),
            )
            .chain(
                self.source
                    .calendar
                    .iter()
                    .map(|batch| (&batch.entry, batch.files.as_slice())),
            )
    }
}

impl RawOriginalRead for RetainedKisNormalization<'_> {
    fn read_committed_manifest(
        &self,
        provider: &str,
        market: &str,
    ) -> Result<Vec<ManifestEntry>, StoreError> {
        Ok(self
            .originals()
            .filter(|(entry, _)| entry.provider == provider && entry.market == market)
            .map(|(entry, _)| entry.clone())
            .collect())
    }

    fn read_batch_bytes(
        &self,
        provider: &str,
        market: &str,
        entry: &ManifestEntry,
    ) -> Result<Vec<StoredFile>, StoreError> {
        self.originals()
            .find(|(captured, _)| {
                captured.provider == provider && captured.market == market && *captured == entry
            })
            .map(|(_, files)| files.to_vec())
            .ok_or_else(|| StoreError::InvalidBatchMetadata {
                path: format!("{provider}/{market}/{}", entry.batch_id),
                reason: "batch differs from retained publication evidence".to_owned(),
            })
    }
}

/// Build all canonical documents before writing either normalized batch.
pub fn normalize_retained_kis_batch(
    source: VerifiedRetainedKisEod<'_>,
) -> Result<RetainedKisNormalization<'_>, NormalizeError> {
    let entry = source.entry();
    let calendar_file = entry
        .files
        .iter()
        .find(|file| file.kind == ResponseKind::Calendar)
        .expect("verified EOD has one calendar");
    if calendar_file.copied_from.is_none() {
        validate_kis_calendar_request_metadata(&calendar_file.request, entry.date)?;
    }
    let calendar = source
        .calendar
        .as_ref()
        .map(|original| {
            let id = deterministic_kis_calendar_normalized_batch_id(original.entry.batch_id);
            normalize_kis_calendar_envelopes_with_batch_id(&original.entry, &original.files, id)
                .map(|envelopes| (original, envelopes))
        })
        .transpose()?;
    let batch_id = deterministic_kis_normalized_batch_id(entry.batch_id);
    let envelopes =
        normalize_kis_envelopes_with_calendar(entry, &source.source.files, batch_id, |_| {
            let (original, envelopes) = calendar.as_ref().expect("verified copied calendar");
            let spec = kis_calendar_batch_spec(&original.entry, envelopes[0].batch_id);
            let expected = expected_manifest_entry(&original.entry, &spec, envelopes);
            copied_normalized_calendar(&expected, &expected.files[0], &envelopes[0].bytes, batch_id)
        })?;
    let calendar = calendar
        .map(|(original, envelopes)| {
            persist_kis_calendar_batch(source.store, &original.entry, &envelopes)
        })
        .transpose()?;
    let eod = persist_kis_batch(source.store, entry, &envelopes)?;
    Ok(RetainedKisNormalization {
        source,
        eod,
        calendar,
    })
}

fn persist_kis_batch(
    raw: &RawStore,
    source: &ManifestEntry,
    envelopes: &[RawEnvelope],
) -> Result<NormalizationOutcome, NormalizeError> {
    let batch_id = deterministic_kis_normalized_batch_id(source.batch_id);
    let source_files = source_lineage(source);
    let lineage = NormalizationLineage {
        schema_version: NORMALIZER_SCHEMA_VERSION,
        normalizer: NORMALIZER.to_owned(),
        upstream_provider: source.provider.clone(),
        upstream_market: source.market.clone(),
        upstream_batch_id: source.batch_id,
        upstream_files: source_files,
    };

    let spec = BatchSpec {
        provider: PROVIDER_KIS_NORMALIZED,
        market: &source.market,
        date: &source.date,
        batch_id,
        entitlement_reference: source.entitlement_reference.as_deref(),
        mode: FetchMode::Credentialed,
    };
    let expected_entry = expected_manifest_entry(source, &spec, envelopes);

    if let Some(outcome) = load_existing_normalized_batch(
        raw,
        PROVIDER_KIS_NORMALIZED,
        MARKET_KR,
        source,
        &expected_entry,
        envelopes,
        lineage.clone(),
    )? {
        return Ok(outcome);
    }

    match raw.store_batch(&spec, envelopes) {
        Ok(entry) => {
            if entry != expected_entry {
                return Err(existing_batch_conflict(
                    batch_id,
                    "RawStore returned manifest metadata different from the deterministic contract",
                ));
            }
            let files = raw.read_batch_bytes(PROVIDER_KIS_NORMALIZED, MARKET_KR, &entry)?;
            validate_stored_evidence(&entry, &files)?;
            Ok(NormalizationOutcome {
                source_batch_id: source.batch_id,
                entry,
                files,
                lineage,
            })
        }
        Err(error @ StoreError::FileExists { .. }) => {
            // Another caller can create the deterministic directory before its
            // manifest line becomes visible. Re-read a few times so concurrent
            // retries converge once the durable metadata is exposed.
            for _ in 0..COLLISION_RETRIES {
                if let Some(outcome) = load_existing_normalized_batch(
                    raw,
                    PROVIDER_KIS_NORMALIZED,
                    MARKET_KR,
                    source,
                    &expected_entry,
                    envelopes,
                    lineage.clone(),
                )? {
                    return Ok(outcome);
                }
                std::thread::sleep(COLLISION_RETRY_DELAY);
            }
            Err(NormalizeError::Store(error))
        }
        Err(error) => Err(NormalizeError::Store(error)),
    }
}

/// Reads one committed KIS calendar-only Raw batch, maps it to one canonical
/// `calendar.json`, and stores that file under the dedicated normalized scope.
/// The normalized batch id is derived solely from the committed source batch
/// id, so replay verifies and returns the same immutable result.
pub fn normalize_kis_calendar_batch(
    raw: &RawStore,
    source: &ManifestEntry,
) -> Result<NormalizationOutcome, NormalizeError> {
    validate_kis_calendar_source_scope(source)?;
    let committed = raw.read_committed_manifest(PROVIDER_KIS_CALENDAR, MARKET_KR)?;
    let Some(committed_source) = committed
        .iter()
        .find(|entry| entry.batch_id == source.batch_id)
    else {
        return Err(NormalizeError::CalendarSourceManifestConflict {
            reason: "calendar source batch is not committed in its Raw manifest".to_owned(),
        });
    };
    if committed_source != source {
        return Err(NormalizeError::CalendarSourceManifestConflict {
            reason: "caller manifest differs from the committed calendar source".to_owned(),
        });
    }

    let stored = raw.read_batch_bytes(&source.provider, &source.market, source)?;
    let batch_id = deterministic_kis_calendar_normalized_batch_id(source.batch_id);
    let envelopes = normalize_kis_calendar_envelopes_with_batch_id(source, &stored, batch_id)?;
    persist_kis_calendar_batch(raw, source, &envelopes)
}

fn kis_calendar_batch_spec(source: &ManifestEntry, batch_id: BatchId) -> BatchSpec<'_> {
    BatchSpec {
        provider: PROVIDER_KIS_CALENDAR_NORMALIZED,
        market: &source.market,
        date: &source.date,
        batch_id,
        entitlement_reference: source.entitlement_reference.as_deref(),
        mode: FetchMode::Credentialed,
    }
}

fn persist_kis_calendar_batch(
    raw: &RawStore,
    source: &ManifestEntry,
    envelopes: &[RawEnvelope],
) -> Result<NormalizationOutcome, NormalizeError> {
    let batch_id = deterministic_kis_calendar_normalized_batch_id(source.batch_id);
    let lineage = calendar_lineage(source);
    let spec = kis_calendar_batch_spec(source, batch_id);
    let expected_entry = expected_manifest_entry(source, &spec, envelopes);

    if let Some(outcome) = load_existing_normalized_batch(
        raw,
        PROVIDER_KIS_CALENDAR_NORMALIZED,
        MARKET_KR,
        source,
        &expected_entry,
        envelopes,
        lineage.clone(),
    )? {
        return Ok(outcome);
    }

    match raw.store_batch(&spec, envelopes) {
        Ok(entry) => {
            if entry != expected_entry {
                return Err(existing_batch_conflict(
                    batch_id,
                    "RawStore returned manifest metadata different from the deterministic calendar contract",
                ));
            }
            let files =
                raw.read_batch_bytes(PROVIDER_KIS_CALENDAR_NORMALIZED, MARKET_KR, &entry)?;
            validate_stored_evidence(&entry, &files)?;
            Ok(NormalizationOutcome {
                source_batch_id: source.batch_id,
                entry,
                files,
                lineage,
            })
        }
        Err(error @ StoreError::FileExists { .. }) => {
            for _ in 0..COLLISION_RETRIES {
                if let Some(outcome) = load_existing_normalized_batch(
                    raw,
                    PROVIDER_KIS_CALENDAR_NORMALIZED,
                    MARKET_KR,
                    source,
                    &expected_entry,
                    envelopes,
                    lineage.clone(),
                )? {
                    return Ok(outcome);
                }
                std::thread::sleep(COLLISION_RETRY_DELAY);
            }
            Err(NormalizeError::Store(error))
        }
        Err(error) => Err(NormalizeError::Store(error)),
    }
}

/// Normalizes a verified calendar-only source in memory without persisting a
/// canonical batch. The persisted path uses the same document builder and
/// deterministic identity checks.
pub fn normalize_kis_calendar_envelopes(
    source: &ManifestEntry,
    stored: &[StoredFile],
) -> Result<Vec<RawEnvelope>, NormalizeError> {
    validate_kis_calendar_source_manifest(source, stored)?;
    normalize_kis_calendar_envelopes_with_batch_id(source, stored, BatchId::generate())
}

pub(crate) fn normalize_kis_calendar_envelopes_with_batch_id(
    source: &ManifestEntry,
    stored: &[StoredFile],
    batch_id: BatchId,
) -> Result<Vec<RawEnvelope>, NormalizeError> {
    validate_kis_calendar_source_manifest(source, stored)?;
    let lineage = calendar_lineage(source);
    Ok(vec![normalize_calendar_with_contract(
        source,
        stored,
        &lineage,
        batch_id,
        KIS_CALENDAR_NORMALIZER,
        KIS_CALENDAR_NORMALIZED_ENDPOINT_PREFIX,
    )?])
}

fn calendar_lineage(source: &ManifestEntry) -> NormalizationLineage {
    NormalizationLineage {
        schema_version: KIS_CALENDAR_NORMALIZER_SCHEMA_VERSION,
        normalizer: KIS_CALENDAR_NORMALIZER.to_owned(),
        upstream_provider: source.provider.clone(),
        upstream_market: source.market.clone(),
        upstream_batch_id: source.batch_id,
        upstream_files: source_lineage(source),
    }
}

fn validate_kis_calendar_source_scope(source: &ManifestEntry) -> Result<(), NormalizeError> {
    if source.provider != PROVIDER_KIS_CALENDAR || source.market != MARKET_KR {
        return Err(NormalizeError::UnsupportedScope {
            expected_provider: PROVIDER_KIS_CALENDAR,
            expected_market: MARKET_KR,
            provider: source.provider.clone(),
            market: source.market.clone(),
        });
    }
    if source.mode != FetchMode::Credentialed {
        return Err(NormalizeError::UnsupportedMode);
    }
    Ok(())
}

pub(crate) fn validate_kis_calendar_source_manifest(
    source: &ManifestEntry,
    stored: &[StoredFile],
) -> Result<(), NormalizeError> {
    validate_kis_calendar_source_scope(source)?;
    validate_stored_evidence(source, stored)?;
    if source.batch_id.as_uuid().is_nil() {
        return Err(invalid_calendar_source(
            "calendar source batch id must not be nil",
        ));
    }
    if source.files.len() != 1 {
        return Err(invalid_calendar_source(
            "calendar source must contain exactly one file",
        ));
    }
    let file = &source.files[0];
    if file.kind != ResponseKind::Calendar || file.file_name != CALENDAR_FILE_NAME {
        return Err(invalid_calendar_source(
            "calendar source must contain calendar-page-01.json as its only file",
        ));
    }
    if file.copied_from.is_some() {
        return Err(invalid_calendar_source(
            "calendar source may not itself be copied from another source",
        ));
    }
    validate_kis_calendar_request_metadata(&file.request, source.date)?;
    Ok(())
}

fn validate_kis_calendar_request_metadata(
    request: &RequestMetadata,
    target_date: TradingDate,
) -> Result<(), NormalizeError> {
    if request.mode != FetchMode::Credentialed
        || request.endpoint != CALENDAR_PATH
        || request.query != calendar_query(target_date)
        || request.headers != calendar_request_headers()
    {
        return Err(invalid_calendar_source(
            "calendar source request metadata is not the exact single-page contract",
        ));
    }
    Ok(())
}

fn invalid_calendar_source(reason: &str) -> NormalizeError {
    NormalizeError::InvalidCalendarSource {
        reason: reason.to_owned(),
    }
}

fn expected_manifest_entry(
    source: &ManifestEntry,
    spec: &BatchSpec<'_>,
    envelopes: &[RawEnvelope],
) -> ManifestEntry {
    ManifestEntry {
        batch_id: spec.batch_id,
        provider: spec.provider.to_owned(),
        market: spec.market.to_owned(),
        date: *spec.date,
        retrieved_at: source.retrieved_at,
        mode: spec.mode,
        entitlement_reference: spec.entitlement_reference.map(str::to_owned),
        files: envelopes
            .iter()
            .map(|envelope| FileEntry {
                kind: envelope.kind,
                file_name: envelope.file_name.clone(),
                content_hash: envelope.content_hash.clone(),
                size_bytes: envelope.bytes.len() as u64,
                request: envelope.request.clone(),
                response_continuation: envelope.response_continuation.clone(),
                copied_from: envelope.copied_from.clone(),
            })
            .collect(),
    }
}

fn load_existing_normalized_batch(
    raw: &RawStore,
    normalized_provider: &str,
    normalized_market: &str,
    source: &ManifestEntry,
    expected_entry: &ManifestEntry,
    expected_envelopes: &[RawEnvelope],
    lineage: NormalizationLineage,
) -> Result<Option<NormalizationOutcome>, NormalizeError> {
    let existing = raw
        .read_reconciled_manifest(normalized_provider, normalized_market)?
        .into_iter()
        .find(|entry| entry.batch_id == expected_entry.batch_id);
    let Some(entry) = existing else {
        return Ok(None);
    };
    if &entry != expected_entry {
        return Err(existing_batch_conflict(
            entry.batch_id,
            "manifest metadata, canonical shape, lineage, or content hash differs",
        ));
    }
    let files = raw.read_batch_bytes(normalized_provider, normalized_market, &entry)?;
    validate_stored_evidence(&entry, &files)?;
    for expected in expected_envelopes {
        let Some(actual) = files
            .iter()
            .find(|file| file.file_name == expected.file_name)
        else {
            return Err(existing_batch_conflict(
                entry.batch_id,
                format!("canonical file {} is missing", expected.file_name),
            ));
        };
        if actual.bytes != expected.bytes {
            return Err(existing_batch_conflict(
                entry.batch_id,
                format!("canonical file {} bytes differ", expected.file_name),
            ));
        }
    }
    Ok(Some(NormalizationOutcome {
        source_batch_id: source.batch_id,
        entry,
        files,
        lineage,
    }))
}

fn existing_batch_conflict(batch_id: BatchId, reason: impl Into<String>) -> NormalizeError {
    NormalizeError::ExistingBatchConflict {
        batch_id,
        reason: reason.into(),
    }
}

/// Normalizes a verified KIS source batch into exactly four canonical raw
/// envelopes without writing them.  This is useful for dry-run validation and
/// deterministic no-network tests; [`normalize_kis_batch`] persists the same
/// envelopes through the immutable RawStore.
pub fn normalize_kis_envelopes(
    source: &ManifestEntry,
    stored: &[StoredFile],
) -> Result<Vec<RawEnvelope>, NormalizeError> {
    validate_source_scope(source)?;
    normalize_kis_envelopes_with_batch_id(source, stored, BatchId::generate())
}

fn normalize_kis_envelopes_with_batch_id(
    source: &ManifestEntry,
    stored: &[StoredFile],
    batch_id: BatchId,
) -> Result<Vec<RawEnvelope>, NormalizeError> {
    normalize_kis_envelopes_with_calendar(source, stored, batch_id, |_| {
        Err(invalid_calendar_source(
            "copied calendar normalization requires the immutable Raw store",
        ))
    })
}

fn normalize_kis_envelopes_with_store(
    raw: &RawStore,
    source: &ManifestEntry,
    stored: &[StoredFile],
    batch_id: BatchId,
) -> Result<Vec<RawEnvelope>, NormalizeError> {
    normalize_kis_envelopes_with_calendar(source, stored, batch_id, |reference| {
        normalize_reused_calendar(raw, source, reference, batch_id, &|calendar| {
            normalize_kis_calendar_batch(raw, calendar)
        })
    })
}

fn normalize_kis_envelopes_with_calendar(
    source: &ManifestEntry,
    stored: &[StoredFile],
    batch_id: BatchId,
    copy_calendar: impl FnOnce(&SourceFileReference) -> Result<RawEnvelope, NormalizeError>,
) -> Result<Vec<RawEnvelope>, NormalizeError> {
    validate_source_scope(source)?;
    validate_stored_evidence(source, stored)?;
    let source_files = source_lineage(source);
    let lineage = NormalizationLineage {
        schema_version: NORMALIZER_SCHEMA_VERSION,
        normalizer: NORMALIZER.to_owned(),
        upstream_provider: source.provider.clone(),
        upstream_market: source.market.clone(),
        upstream_batch_id: source.batch_id,
        upstream_files: source_files,
    };
    let calendar = if let Some(reference) = source
        .files
        .iter()
        .find(|file| file.kind == ResponseKind::Calendar)
        .and_then(|file| file.copied_from.as_ref())
    {
        copy_calendar(reference)?
    } else {
        normalize_calendar(source, stored, &lineage, batch_id)?
    };
    let envelopes = vec![
        normalize_bars(source, stored, &lineage, batch_id)?,
        normalize_reference(source, stored, &lineage, batch_id)?,
        calendar,
        normalize_actions(source, stored, &lineage, batch_id)?,
    ];
    validate_target_bar_coverage(source, &envelopes)?;
    Ok(envelopes)
}

/// Reconstruct all four canonical documents from the still-borrowed complete
/// originals. This is a read-only algorithm adapter, not a custody constructor.
/// Its caller must keep the checked owners and invocation alive through return.
pub(crate) fn verify_kis_normalized_originals(
    raw: &impl RawOriginalRead,
    normalized: &ManifestEntry,
) -> Result<(), NormalizeError> {
    if normalized.provider != PROVIDER_KIS_NORMALIZED || normalized.market != MARKET_KR {
        return Err(existing_batch_conflict(
            normalized.batch_id,
            "normalized scope differs",
        ));
    }
    let sources = raw.read_committed_manifest(PROVIDER_KIS, MARKET_KR)?;
    let mut matching = sources.iter().filter(|source| {
        deterministic_kis_normalized_batch_id(source.batch_id) == normalized.batch_id
    });
    let source = matching.next().ok_or_else(|| {
        existing_batch_conflict(normalized.batch_id, "wire source original is missing")
    })?;
    if matching.next().is_some() {
        return Err(existing_batch_conflict(
            normalized.batch_id,
            "wire source is ambiguous",
        ));
    }
    validate_source_scope(source)?;
    let stored = raw.read_batch_bytes(PROVIDER_KIS, MARKET_KR, source)?;
    let batch_id = deterministic_kis_normalized_batch_id(source.batch_id);
    let envelopes =
        normalize_kis_envelopes_with_calendar(source, &stored, batch_id, |reference| {
            normalize_reused_calendar(raw, source, reference, batch_id, &|calendar| {
                replay_calendar_original(raw, calendar)
            })
        })?;
    let spec = BatchSpec {
        provider: PROVIDER_KIS_NORMALIZED,
        market: MARKET_KR,
        date: &source.date,
        batch_id: normalized.batch_id,
        entitlement_reference: source.entitlement_reference.as_deref(),
        mode: FetchMode::Credentialed,
    };
    let expected = expected_manifest_entry(source, &spec, &envelopes);
    if normalized != &expected {
        return Err(existing_batch_conflict(
            normalized.batch_id,
            "normalized original differs from replay",
        ));
    }
    require_normalized_original(raw, &expected, &envelopes)?;
    Ok(())
}

fn replay_calendar_original(
    raw: &impl RawOriginalRead,
    source: &ManifestEntry,
) -> Result<NormalizationOutcome, NormalizeError> {
    validate_kis_calendar_source_scope(source)?;
    let source_original = unique_original(raw, PROVIDER_KIS_CALENDAR, source.batch_id)?;
    if &source_original != source {
        return Err(invalid_calendar_source(
            "standalone source original differs",
        ));
    }
    let stored = raw.read_batch_bytes(PROVIDER_KIS_CALENDAR, MARKET_KR, source)?;
    validate_kis_calendar_source_manifest(source, &stored)?;
    let batch_id = deterministic_kis_calendar_normalized_batch_id(source.batch_id);
    let envelopes = normalize_kis_calendar_envelopes_with_batch_id(source, &stored, batch_id)?;
    let spec = BatchSpec {
        provider: PROVIDER_KIS_CALENDAR_NORMALIZED,
        market: MARKET_KR,
        date: &source.date,
        batch_id,
        entitlement_reference: source.entitlement_reference.as_deref(),
        mode: FetchMode::Credentialed,
    };
    let entry = expected_manifest_entry(source, &spec, &envelopes);
    let files = require_normalized_original(raw, &entry, &envelopes)?;
    Ok(NormalizationOutcome {
        source_batch_id: source.batch_id,
        entry,
        files,
        lineage: calendar_lineage(source),
    })
}

fn unique_original(
    raw: &impl RawOriginalRead,
    provider: &str,
    batch_id: BatchId,
) -> Result<ManifestEntry, NormalizeError> {
    let mut entries = raw
        .read_committed_manifest(provider, MARKET_KR)?
        .into_iter()
        .filter(|entry| entry.batch_id == batch_id);
    let entry = entries
        .next()
        .ok_or_else(|| existing_batch_conflict(batch_id, "committed original missing"))?;
    if entries.next().is_some() {
        return Err(existing_batch_conflict(
            batch_id,
            "committed original ambiguous",
        ));
    }
    Ok(entry)
}

fn require_normalized_original(
    raw: &impl RawOriginalRead,
    expected: &ManifestEntry,
    envelopes: &[RawEnvelope],
) -> Result<Vec<StoredFile>, NormalizeError> {
    let actual = unique_original(raw, &expected.provider, expected.batch_id)?;
    if actual != *expected {
        return Err(existing_batch_conflict(
            expected.batch_id,
            "committed metadata differs from replay",
        ));
    }
    let files = raw.read_batch_bytes(&actual.provider, &actual.market, &actual)?;
    validate_stored_evidence(&actual, &files)?;
    if files.len() != envelopes.len()
        || envelopes.iter().any(|expected| {
            files
                .iter()
                .filter(|actual| {
                    actual.file_name == expected.file_name && actual.bytes == expected.bytes
                })
                .count()
                != 1
        })
    {
        return Err(existing_batch_conflict(
            expected.batch_id,
            "committed canonical bytes differ from replay",
        ));
    }
    Ok(files)
}

fn validate_source_scope(source: &ManifestEntry) -> Result<(), NormalizeError> {
    if source.provider != PROVIDER_KIS || source.market != MARKET_KR {
        return Err(NormalizeError::UnsupportedScope {
            expected_provider: PROVIDER_KIS,
            expected_market: MARKET_KR,
            provider: source.provider.clone(),
            market: source.market.clone(),
        });
    }
    if source.mode != FetchMode::Credentialed {
        return Err(NormalizeError::UnsupportedMode);
    }
    Ok(())
}

fn validate_stored_evidence(
    source: &ManifestEntry,
    stored: &[StoredFile],
) -> Result<(), NormalizeError> {
    let expected = source
        .files
        .iter()
        .map(|file| file.file_name.as_str())
        .collect::<BTreeSet<_>>();
    let actual = stored
        .iter()
        .map(|file| file.file_name.as_str())
        .collect::<BTreeSet<_>>();
    if let Some(file_name) = expected.difference(&actual).next() {
        return Err(NormalizeError::EvidenceMissing {
            file_name: (*file_name).to_owned(),
        });
    }
    if let Some(file_name) = actual.difference(&expected).next() {
        return Err(NormalizeError::EvidenceUnexpected {
            file_name: (*file_name).to_owned(),
        });
    }
    if stored.len() != actual.len() || source.files.len() != expected.len() {
        return Err(NormalizeError::EvidenceCountMismatch {
            expected: source.files.len(),
            actual: stored.len(),
        });
    }
    if source.files.len() != stored.len() {
        return Err(NormalizeError::EvidenceCountMismatch {
            expected: source.files.len(),
            actual: stored.len(),
        });
    }
    for metadata in &source.files {
        let file = stored
            .iter()
            .find(|file| file.file_name == metadata.file_name)
            .ok_or_else(|| NormalizeError::EvidenceMissing {
                file_name: metadata.file_name.clone(),
            })?;
        let actual_hash = ContentHash::from_bytes(&file.bytes);
        if actual_hash != metadata.content_hash {
            return Err(NormalizeError::EvidenceHashMismatch {
                file_name: metadata.file_name.clone(),
                expected: metadata.content_hash.to_string(),
                actual: actual_hash.to_string(),
            });
        }
        let actual_size = file.bytes.len() as u64;
        if actual_size != metadata.size_bytes {
            return Err(NormalizeError::EvidenceSizeMismatch {
                file_name: metadata.file_name.clone(),
                expected: metadata.size_bytes,
                actual: actual_size,
            });
        }
    }
    Ok(())
}

fn source_lineage(source: &ManifestEntry) -> Vec<NormalizationSourceFile> {
    let mut files = source
        .files
        .iter()
        .map(|file| NormalizationSourceFile {
            kind: file.kind,
            file_name: file.file_name.clone(),
            content_hash: file.content_hash.clone(),
        })
        .collect::<Vec<_>>();
    files.sort_by(|left, right| (left.kind, &left.file_name).cmp(&(right.kind, &right.file_name)));
    files
}

fn normalize_bars(
    source: &ManifestEntry,
    stored: &[StoredFile],
    lineage: &NormalizationLineage,
    batch_id: BatchId,
) -> Result<RawEnvelope, NormalizeError> {
    let files = source_files(source, stored, ResponseKind::Bars)?;
    let mut rows = BTreeMap::<(String, TradingDate), Value>::new();
    let mut symbols = BTreeSet::new();
    for (metadata, file) in files {
        require_endpoint(metadata, DAILY_BARS_ENDPOINT)?;
        let document = parse_object(ResponseKind::Bars, &file.file_name, &file.bytes)?;
        require_rt_ok(ResponseKind::Bars, &file.file_name, &document)?;
        let symbol = query_symbol(ResponseKind::Bars, metadata, &file.file_name)?;
        let instrument = canonical_instrument(&symbol);
        symbols.insert(instrument.clone());
        let output = required_array(ResponseKind::Bars, &file.file_name, &document, "output2")?;
        for row in output {
            let row = row.as_object().ok_or_else(|| {
                malformed(
                    ResponseKind::Bars,
                    &file.file_name,
                    "output2 row must be an object",
                )
            })?;
            let date_text =
                required_string(ResponseKind::Bars, &file.file_name, row, "stck_bsop_date")?;
            let date = parse_kis_date(
                ResponseKind::Bars,
                &file.file_name,
                "stck_bsop_date",
                date_text,
            )?;
            let canonical = canonical_bar(&file.file_name, row, &instrument, date)?;
            // Parse and validate every row, but only carry the requested target
            // date into the neutral document.
            if date != source.date {
                continue;
            }
            let key = (instrument.clone(), date);
            if let Some(previous) = rows.insert(key.clone(), canonical.clone()) {
                if previous == canonical {
                    return Err(NormalizeError::DuplicateRow {
                        kind: ResponseKind::Bars,
                        key: format!("{} {}", key.0, key.1),
                    });
                }
                return Err(NormalizeError::ConflictingRow {
                    kind: ResponseKind::Bars,
                    key: format!("{} {}", key.0, key.1),
                });
            }
        }
    }
    let expected_symbols = KR_ETF_CORE_SYMBOLS
        .iter()
        .map(|symbol| canonical_instrument(symbol))
        .collect::<BTreeSet<_>>();
    if symbols != expected_symbols {
        return Err(NormalizeError::Malformed {
            kind: ResponseKind::Bars,
            file_name: "bars.json".to_owned(),
            reason: "KIS bars did not cover the fixed KR ETF core universe".to_owned(),
        });
    }
    let bars = rows.into_values().collect::<Vec<_>>();
    let instruments = symbols
        .into_iter()
        .map(|symbol| {
            Value::Object(json_object([
                ("symbol", Value::String(symbol)),
                ("currency", Value::String("KRW".to_owned())),
                ("lot_size", Value::Number(Number::from(1))),
            ]))
        })
        .collect::<Vec<_>>();
    let mut document = json_object([
        (
            "dataset_id",
            Value::String(format!("kr-etf-daily-{}", source.date)),
        ),
        ("schema_version", Value::Number(Number::from(1))),
        ("currency", Value::String("KRW".to_owned())),
        ("instruments", Value::Array(instruments)),
        ("bars", Value::Array(bars)),
    ]);
    add_lineage(&mut document, lineage);
    canonical_envelope(
        ResponseKind::Bars,
        "bars.json",
        document,
        source,
        lineage,
        batch_id,
    )
}

pub(crate) fn canonical_bar(
    file_name: &str,
    row: &Map<String, Value>,
    instrument: &str,
    date: TradingDate,
) -> Result<Value, NormalizeError> {
    let mut canonical = json_object([
        ("instrument", Value::String(instrument.to_owned())),
        ("date", Value::String(date.to_iso())),
        (
            "open",
            number_field(ResponseKind::Bars, file_name, row, "stck_oprc")?,
        ),
        (
            "high",
            number_field(ResponseKind::Bars, file_name, row, "stck_hgpr")?,
        ),
        (
            "low",
            number_field(ResponseKind::Bars, file_name, row, "stck_lwpr")?,
        ),
        (
            "close",
            number_field(ResponseKind::Bars, file_name, row, "stck_clpr")?,
        ),
        (
            "volume",
            number_field(ResponseKind::Bars, file_name, row, "acml_vol")?,
        ),
    ]);
    if let Some(value) = optional_number_field(row, "acml_tr_pbmn")? {
        canonical.insert("value".to_owned(), value);
    }
    Ok(Value::Object(canonical))
}

fn normalize_reference(
    source: &ManifestEntry,
    stored: &[StoredFile],
    lineage: &NormalizationLineage,
    batch_id: BatchId,
) -> Result<RawEnvelope, NormalizeError> {
    let names = daily_bar_reference_names(source, stored)?;
    let files = source_files(source, stored, ResponseKind::Reference)?;
    let mut symbols = BTreeSet::new();
    for (metadata, file) in files {
        require_endpoint(metadata, REFERENCE_ENDPOINT)?;
        let document = parse_object(ResponseKind::Reference, &file.file_name, &file.bytes)?;
        require_rt_ok(ResponseKind::Reference, &file.file_name, &document)?;
        let symbol = query_symbol(ResponseKind::Reference, metadata, &file.file_name)?;
        let output = required_object(
            ResponseKind::Reference,
            &file.file_name,
            &document,
            "output",
        )?;
        // Official XLSX sheet 29 documents stck_shrn_iscd on inquire-price,
        // but no product-name field.  This response remains the independent
        // proof that the requested and provider-returned security agree.
        let provider_symbol = required_string(
            ResponseKind::Reference,
            &file.file_name,
            output,
            "stck_shrn_iscd",
        )?;
        if provider_symbol != symbol {
            return Err(NormalizeError::InvalidField {
                kind: ResponseKind::Reference,
                file_name: file.file_name.clone(),
                field: "stck_shrn_iscd".to_owned(),
                value: provider_symbol.to_owned(),
            });
        }
        if !symbols.insert(symbol.clone()) {
            return Err(NormalizeError::DuplicateRow {
                kind: ResponseKind::Reference,
                key: symbol,
            });
        }
    }
    let expected_symbols = KR_ETF_CORE_SYMBOLS
        .iter()
        .map(|symbol| (*symbol).to_owned())
        .collect::<BTreeSet<_>>();
    if symbols != expected_symbols || names.keys().cloned().collect::<BTreeSet<_>>() != symbols {
        return Err(NormalizeError::Malformed {
            kind: ResponseKind::Reference,
            file_name: "reference.json".to_owned(),
            reason:
                "KIS reference and daily-bars names did not agree on the fixed KR ETF core universe"
                    .to_owned(),
        });
    }
    let instruments = symbols
        .into_iter()
        .map(|symbol| {
            let name = names
                .get(&symbol)
                .expect("validated daily-bars name coverage");
            Value::Object(json_object([
                ("symbol", Value::String(canonical_instrument(&symbol))),
                ("name", Value::String(name.clone())),
                ("lot_size", Value::Number(Number::from(1))),
                ("currency", Value::String("KRW".to_owned())),
                ("kind", Value::String("equity-etf".to_owned())),
            ]))
        })
        .collect();
    let mut document = json_object([
        (
            "source",
            Value::String("kis-inquire-price-and-daily-bars-v1".to_owned()),
        ),
        ("instruments", Value::Array(instruments)),
    ]);
    add_lineage(&mut document, lineage);
    canonical_envelope(
        ResponseKind::Reference,
        "reference.json",
        document,
        source,
        lineage,
        batch_id,
    )
}

fn daily_bar_reference_names(
    source: &ManifestEntry,
    stored: &[StoredFile],
) -> Result<BTreeMap<String, String>, NormalizeError> {
    let files = source_files(source, stored, ResponseKind::Bars)?;
    let mut names = BTreeMap::new();
    for (metadata, file) in files {
        require_endpoint(metadata, DAILY_BARS_ENDPOINT)?;
        let document = parse_object(ResponseKind::Bars, &file.file_name, &file.bytes)?;
        require_rt_ok(ResponseKind::Bars, &file.file_name, &document)?;
        let requested_symbol = query_symbol(ResponseKind::Bars, metadata, &file.file_name)?;
        let output = required_object(ResponseKind::Bars, &file.file_name, &document, "output1")?;
        // Official XLSX sheet 40 defines both fields as required.  Names are
        // never sourced from inquire-price or synthesized locally.
        let provider_symbol = required_string(
            ResponseKind::Bars,
            &file.file_name,
            output,
            "stck_shrn_iscd",
        )?;
        if provider_symbol != requested_symbol {
            return Err(NormalizeError::InvalidField {
                kind: ResponseKind::Bars,
                file_name: file.file_name.clone(),
                field: "stck_shrn_iscd".to_owned(),
                value: provider_symbol.to_owned(),
            });
        }
        let name = required_string(ResponseKind::Bars, &file.file_name, output, "hts_kor_isnm")?
            .to_owned();
        if let Some(previous) = names.insert(requested_symbol.clone(), name.clone()) {
            if previous == name {
                return Err(NormalizeError::DuplicateRow {
                    kind: ResponseKind::Reference,
                    key: requested_symbol,
                });
            }
            return Err(NormalizeError::ConflictingRow {
                kind: ResponseKind::Reference,
                key: requested_symbol,
            });
        }
    }
    Ok(names)
}

fn normalize_calendar(
    source: &ManifestEntry,
    stored: &[StoredFile],
    lineage: &NormalizationLineage,
    batch_id: BatchId,
) -> Result<RawEnvelope, NormalizeError> {
    normalize_calendar_with_contract(
        source,
        stored,
        lineage,
        batch_id,
        NORMALIZER,
        "kis.normalized",
    )
}

/// Reuses the deterministic standalone calendar document when the wire EOD
/// calendar was copied from the dedicated daily source. The resulting bytes
/// are taken directly from that committed canonical batch; rebuilding the
/// document with EOD lineage here would silently change its immutable bytes.
fn normalize_reused_calendar(
    raw: &dyn RawOriginalRead,
    source: &ManifestEntry,
    reference: &SourceFileReference,
    batch_id: BatchId,
    calendar_original: &dyn Fn(&ManifestEntry) -> Result<NormalizationOutcome, NormalizeError>,
) -> Result<RawEnvelope, NormalizeError> {
    if reference.provider != PROVIDER_KIS_CALENDAR || reference.market != MARKET_KR {
        return Err(invalid_calendar_source(
            "EOD calendar reuse must identify the dedicated KIS calendar scope",
        ));
    }
    let committed = raw.read_committed_manifest(&reference.provider, &reference.market)?;
    let calendar_source = committed
        .into_iter()
        .find(|entry| entry.batch_id == reference.batch_id)
        .ok_or_else(|| NormalizeError::CalendarSourceManifestConflict {
            reason: "copied KIS calendar source is not committed".to_owned(),
        })?;
    if calendar_source.date != source.date
        || calendar_source.mode != FetchMode::Credentialed
        || calendar_source.entitlement_reference != source.entitlement_reference
        || calendar_source.retrieved_at != reference.retrieved_at
    {
        return Err(invalid_calendar_source(
            "copied KIS calendar source does not match the EOD source identity",
        ));
    }
    let calendar_stored = raw.read_batch_bytes(
        &calendar_source.provider,
        &calendar_source.market,
        &calendar_source,
    )?;
    validate_kis_calendar_source_manifest(&calendar_source, &calendar_stored)?;
    let calendar_file = &calendar_source.files[0];
    if calendar_file.file_name != reference.file_name
        || calendar_file.content_hash != reference.content_hash
    {
        return Err(invalid_calendar_source(
            "copied KIS calendar reference does not identify its source file exactly",
        ));
    }
    let canonical = calendar_original(&calendar_source)?;
    let canonical_file = canonical
        .entry
        .files
        .first()
        .ok_or_else(|| invalid_calendar_source("standalone normalized calendar has no file"))?;
    let canonical_bytes = canonical
        .files
        .iter()
        .find(|file| file.file_name == canonical_file.file_name)
        .ok_or_else(|| {
            invalid_calendar_source("standalone normalized calendar bytes are missing")
        })?;
    copied_normalized_calendar(
        &canonical.entry,
        canonical_file,
        &canonical_bytes.bytes,
        batch_id,
    )
}

fn copied_normalized_calendar(
    canonical: &ManifestEntry,
    canonical_file: &FileEntry,
    bytes: &[u8],
    batch_id: BatchId,
) -> Result<RawEnvelope, NormalizeError> {
    if canonical_file.copied_from.is_some()
        || canonical_file.file_name != "calendar.json"
        || canonical_file.kind != ResponseKind::Calendar
    {
        return Err(invalid_calendar_source(
            "standalone normalized calendar is not the one-file canonical source",
        ));
    }
    Ok(RawEnvelope::new(
        batch_id,
        ResponseKind::Calendar,
        canonical_file.file_name.clone(),
        bytes.to_vec(),
        canonical.retrieved_at,
        canonical_file.request.clone(),
    )
    .with_response_continuation(canonical_file.response_continuation.clone())
    .with_copied_from(Some(SourceFileReference {
        provider: canonical.provider.clone(),
        market: canonical.market.clone(),
        batch_id: canonical.batch_id,
        file_name: canonical_file.file_name.clone(),
        content_hash: canonical_file.content_hash.clone(),
        retrieved_at: canonical.retrieved_at,
    })))
}

fn normalize_calendar_with_contract(
    source: &ManifestEntry,
    stored: &[StoredFile],
    lineage: &NormalizationLineage,
    batch_id: BatchId,
    normalizer: &str,
    endpoint_prefix: &str,
) -> Result<RawEnvelope, NormalizeError> {
    let files = source_files(source, stored, ResponseKind::Calendar)?;
    let mut dates = BTreeMap::<TradingDate, bool>::new();
    for (metadata, file) in files {
        require_endpoint(metadata, CALENDAR_PATH)?;
        let document = parse_object(ResponseKind::Calendar, &file.file_name, &file.bytes)?;
        require_rt_ok(ResponseKind::Calendar, &file.file_name, &document)?;
        let output = document
            .get("output")
            .ok_or_else(|| missing_field(ResponseKind::Calendar, &file.file_name, "output"))?;
        let rows = match output {
            Value::Array(rows) => rows.clone(),
            Value::Object(_) => vec![output.clone()],
            _ => {
                return Err(invalid_field(
                    ResponseKind::Calendar,
                    &file.file_name,
                    "output",
                    output,
                ));
            }
        };
        for row in rows {
            let row = row.as_object().ok_or_else(|| {
                malformed(
                    ResponseKind::Calendar,
                    &file.file_name,
                    "output row must be an object",
                )
            })?;
            let (date, is_open) = validated_kis_calendar_row(row, &file.file_name)?;
            // KIS can return a window around BASS_DT.  The canonical EOD
            // batch is target-date scoped; surrounding rows are validated but
            // are not copied into this batch.
            if date != source.date {
                continue;
            }
            if let Some(previous) = dates.insert(date, is_open) {
                if previous == is_open {
                    return Err(NormalizeError::DuplicateRow {
                        kind: ResponseKind::Calendar,
                        key: date.to_iso(),
                    });
                }
                return Err(NormalizeError::ConflictingRow {
                    kind: ResponseKind::Calendar,
                    key: date.to_iso(),
                });
            }
        }
    }

    if !dates.contains_key(&source.date) {
        return Err(NormalizeError::MissingTargetObservation {
            target_date: source.date.to_iso(),
        });
    }

    let mut sessions = Vec::new();
    let mut holidays = Vec::new();
    for (date, is_open) in dates {
        if is_open {
            sessions.push(Value::Object(json_object([
                ("date", Value::String(date.to_iso())),
                (
                    "open_utc",
                    Value::String(format!("{}T00:00:00Z", date.to_iso())),
                ),
                (
                    "close_utc",
                    Value::String(format!("{}T06:30:00Z", date.to_iso())),
                ),
            ])));
        } else {
            holidays.push(Value::Object(json_object([(
                "date",
                Value::String(date.to_iso()),
            )])));
        }
    }
    let mut document = json_object([
        (
            "calendar_id",
            Value::String(KIS_CALENDAR_DOCUMENT_ID.to_owned()),
        ),
        ("schema_version", Value::Number(Number::from(1))),
        ("source", Value::String("kis".to_owned())),
        ("timezone", Value::String("Asia/Seoul".to_owned())),
        (
            "session_times_local",
            Value::Object(json_object([
                ("open", Value::String("09:00:00".to_owned())),
                ("close", Value::String("15:30:00".to_owned())),
            ])),
        ),
        ("sessions", Value::Array(sessions)),
        ("holidays", Value::Array(holidays)),
    ]);
    add_lineage(&mut document, lineage);
    canonical_envelope_with_contract(
        ResponseKind::Calendar,
        "calendar.json",
        document,
        source,
        lineage,
        batch_id,
        CanonicalEnvelopeContract {
            normalizer,
            endpoint_prefix,
        },
    )
}

/// Pure field mapper shared with the daily verifier. Filtering and duplicate
/// policy remain with each caller; this preserves the generic normalizer's
/// target-date behavior and exact field errors.
pub(crate) fn validated_kis_calendar_row(
    row: &Map<String, Value>,
    file_name: &str,
) -> Result<(TradingDate, bool), NormalizeError> {
    let date_text = required_string(ResponseKind::Calendar, file_name, row, "bass_dt")?;
    let date = parse_kis_date(ResponseKind::Calendar, file_name, "bass_dt", date_text)?;
    let open = required_string(ResponseKind::Calendar, file_name, row, "opnd_yn")?;
    let is_open = match open {
        "Y" => true,
        "N" => false,
        _ => {
            return Err(NormalizeError::InvalidField {
                kind: ResponseKind::Calendar,
                file_name: file_name.to_owned(),
                field: "opnd_yn".to_owned(),
                value: open.to_owned(),
            });
        }
    };
    Ok((date, is_open))
}

fn normalize_actions(
    source: &ManifestEntry,
    stored: &[StoredFile],
    lineage: &NormalizationLineage,
    batch_id: BatchId,
) -> Result<RawEnvelope, NormalizeError> {
    let files = source_files(source, stored, ResponseKind::CorporateActions)?;
    let mut actions = BTreeMap::<String, Value>::new();
    for (metadata, file) in files {
        if !KSD_ENDPOINTS.contains(&metadata.request.endpoint.as_str()) {
            return Err(NormalizeError::UnexpectedEndpoint {
                file_name: metadata.file_name.clone(),
                endpoint: metadata.request.endpoint.clone(),
            });
        }
        let document = parse_object(ResponseKind::CorporateActions, &file.file_name, &file.bytes)?;
        require_rt_ok(ResponseKind::CorporateActions, &file.file_name, &document)?;
        // XLSX sheet 105 row 42 labels paidin-capin as `output`, but its row 58
        // response example and the official generated client use `output1`, as
        // does every other reviewed KSD schedule.  Keep that exact observed
        // field at the wire boundary instead of accepting both spellings.
        let output_field = "output1";
        let output = required_array_or_object(
            ResponseKind::CorporateActions,
            &file.file_name,
            &document,
            output_field,
        )?;
        for (row_index, row) in output.iter().enumerate() {
            let object = row.as_object().ok_or_else(|| {
                malformed(
                    ResponseKind::CorporateActions,
                    &file.file_name,
                    format!("{output_field}[{row_index}] must be an object"),
                )
            })?;
            let Some((key, canonical)) = normalize_kis_action_row(
                &metadata.request.endpoint,
                &file.file_name,
                object,
                source.date,
                source.retrieved_at,
            )?
            else {
                continue;
            };
            if let Some(previous) = actions.get(&key) {
                if previous == &canonical {
                    return Err(NormalizeError::DuplicateRow {
                        kind: ResponseKind::CorporateActions,
                        key,
                    });
                }
                return Err(NormalizeError::ConflictingRow {
                    kind: ResponseKind::CorporateActions,
                    key,
                });
            }
            actions.insert(key, canonical);
        }
    }
    let actions = actions.into_values().collect::<Vec<_>>();
    let mut document = json_object([
        (
            "dataset_id",
            Value::String(format!("kr-etf-daily-{}", source.date)),
        ),
        ("schema_version", Value::Number(Number::from(1))),
        ("actions", Value::Array(actions)),
    ]);
    add_lineage(&mut document, lineage);
    canonical_envelope(
        ResponseKind::CorporateActions,
        "corporate-actions.json",
        document,
        source,
        lineage,
        batch_id,
    )
}

/// Maps one documented KSD row into the existing canonical action contract.
///
/// The KSD endpoints are queried for a single target date, but KIS may return
/// rows keyed by more than one event date.  Every documented field needed to
/// identify a row is validated before the fixed ETF/date filter is applied;
/// malformed data therefore cannot disappear merely because it is out of
/// scope.  Only the bonus-issue event has a documented `권리락일` and a
/// documented allocation rate that can be represented as the existing split
/// action.  The other KSD event classes deliberately remain typed blockers.
pub(crate) struct ValidatedKisActionRow {
    pub(crate) symbol: String,
    pub(crate) record_date: TradingDate,
    pub(crate) event_dates: Vec<TradingDate>,
    pub(crate) bonus: Option<(TradingDate, TradingDate, FixedPoint)>,
    pub(crate) dividend: Option<ValidatedKisDividendRow>,
}

/// Fully validated KIS dividend wire row.
///
/// The KSD dividend endpoint combines cash and stock dividends.  Historical
/// price-only code may classify a row as cash-only only after every official
/// field below has been parsed; the generic daily normalizer still rejects all
/// target-universe dividend rows.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub(crate) struct ValidatedKisDividendRow {
    pub(crate) record_date: TradingDate,
    pub(crate) dividend_kind: String,
    pub(crate) face_value: FixedPoint,
    pub(crate) cash_dividend_amount: FixedPoint,
    pub(crate) cash_dividend_rate: FixedPoint,
    pub(crate) stock_dividend_rate: FixedPoint,
    pub(crate) cash_payment_date: Option<TradingDate>,
    pub(crate) stock_payment_date: Option<TradingDate>,
    pub(crate) odd_lot_payment_date: Option<TradingDate>,
    pub(crate) stock_kind: String,
    pub(crate) high_dividend_flag: String,
}

pub(crate) fn validate_kis_action_row_fields(
    endpoint: &str,
    file_name: &str,
    row: &Map<String, Value>,
) -> Result<ValidatedKisActionRow, NormalizeError> {
    let kind = ResponseKind::CorporateActions;
    let symbol = required_string(kind, file_name, row, "sht_cd")?;
    // Official KSD response examples include domestic short codes such as
    // `11138K`.  This wire field is exactly six ASCII uppercase alphanumeric
    // bytes; membership in the numeric fixed ETF universe is checked only
    // after the rest of the row has been validated.
    if symbol.len() != 6
        || !symbol
            .bytes()
            .all(|byte| byte.is_ascii_uppercase() || byte.is_ascii_digit())
    {
        return Err(NormalizeError::InvalidField {
            kind,
            file_name: file_name.to_owned(),
            field: "sht_cd".to_owned(),
            value: symbol.to_owned(),
        });
    }

    let (record_date, event_dates, bonus, dividend) = if endpoint.ends_with("/bonus-issue") {
        let record_date = required_kis_date(kind, file_name, row, "record_date")?;
        let right_date = required_kis_date(kind, file_name, row, "right_dt")?;
        let (_, rate) = required_kis_decimal(kind, file_name, row, "fix_rate")?;
        if rate <= FixedPoint::ZERO {
            return Err(NormalizeError::InvalidField {
                kind,
                file_name: file_name.to_owned(),
                field: "fix_rate".to_owned(),
                value: rate.to_string(),
            });
        }
        // The fixed daily publication is keyed by the documented 기준일
        // (record_date).  The 권리락일 is retained as the canonical ex-date
        // and may legitimately be a later session; filtering by right_dt
        // would silently lose an event on the record-date delivery.
        (
            record_date,
            vec![record_date],
            Some((record_date, right_date, rate)),
            None,
        )
    } else if endpoint.ends_with("/paidin-capin") {
        let record_date = required_kis_date(kind, file_name, row, "record_date")?;
        let right_date = required_kis_date(kind, file_name, row, "right_dt")?;
        let _ = required_kis_decimal(kind, file_name, row, "fix_rate")?;
        (record_date, vec![record_date, right_date], None, None)
    } else if endpoint.ends_with("/dividend") {
        let record_date = required_kis_date(kind, file_name, row, "record_date")?;
        let dividend_kind = required_present_string(kind, file_name, row, "divi_kind")?;
        let (_, face_value) = required_kis_decimal(kind, file_name, row, "face_val")?;
        let (_, cash_dividend_amount) =
            required_kis_decimal(kind, file_name, row, "per_sto_divi_amt")?;
        let (_, cash_dividend_rate) = required_kis_decimal(kind, file_name, row, "divi_rate")?;
        let (_, stock_dividend_rate) = required_kis_decimal(kind, file_name, row, "stk_divi_rate")?;
        let cash_payment_date = documented_optional_kis_date(kind, file_name, row, "divi_pay_dt")?;
        let stock_payment_date =
            documented_optional_kis_date(kind, file_name, row, "stk_div_pay_dt")?;
        let odd_lot_payment_date =
            documented_optional_kis_date(kind, file_name, row, "odd_pay_dt")?;
        let stock_kind = required_present_string(kind, file_name, row, "stk_kind")?;
        let high_dividend_flag = required_present_string(kind, file_name, row, "high_divi_gb")?;
        for (field, value) in [
            ("face_val", face_value),
            ("per_sto_divi_amt", cash_dividend_amount),
            ("divi_rate", cash_dividend_rate),
            ("stk_divi_rate", stock_dividend_rate),
        ] {
            if value < FixedPoint::ZERO {
                return Err(NormalizeError::InvalidField {
                    kind,
                    file_name: file_name.to_owned(),
                    field: field.to_owned(),
                    value: value.to_string(),
                });
            }
        }
        if stock_dividend_rate == FixedPoint::ZERO
            && (stock_payment_date.is_some() || odd_lot_payment_date.is_some())
        {
            return Err(NormalizeError::InvalidField {
                kind,
                file_name: file_name.to_owned(),
                field: "stk_div_pay_dt".to_owned(),
                value: "stock payment date without stock dividend".to_owned(),
            });
        }
        let dividend = ValidatedKisDividendRow {
            record_date,
            dividend_kind,
            face_value,
            cash_dividend_amount,
            cash_dividend_rate,
            stock_dividend_rate,
            cash_payment_date,
            stock_payment_date,
            odd_lot_payment_date,
            stock_kind,
            high_dividend_flag,
        };
        (
            record_date,
            event_dates(record_date, cash_payment_date),
            None,
            Some(dividend),
        )
    } else if endpoint.ends_with("/merger-split") {
        let record_date = required_kis_date(kind, file_name, row, "record_date")?;
        let list_date = documented_optional_kis_date(kind, file_name, row, "list_dt")?;
        let _ = required_kis_decimal(kind, file_name, row, "merge_rate")?;
        (record_date, event_dates(record_date, list_date), None, None)
    } else if endpoint.ends_with("/rev-split") {
        let record_date = required_kis_date(kind, file_name, row, "record_date")?;
        let list_date = documented_optional_kis_date(kind, file_name, row, "list_dt")?;
        let _ = required_kis_decimal(kind, file_name, row, "inter_bf_face_amt")?;
        let _ = required_kis_decimal(kind, file_name, row, "inter_af_face_amt")?;
        (record_date, event_dates(record_date, list_date), None, None)
    } else if endpoint.ends_with("/cap-dcrs") {
        let record_date = required_kis_date(kind, file_name, row, "record_date")?;
        let list_date = documented_optional_kis_date(kind, file_name, row, "list_dt")?;
        let _ = required_kis_decimal(kind, file_name, row, "reduce_cap_rate")?;
        (record_date, event_dates(record_date, list_date), None, None)
    } else {
        return Err(NormalizeError::UnexpectedEndpoint {
            file_name: file_name.to_owned(),
            endpoint: endpoint.to_owned(),
        });
    };

    Ok(ValidatedKisActionRow {
        symbol: symbol.to_owned(),
        record_date,
        event_dates,
        bonus,
        dividend,
    })
}

fn normalize_kis_action_row(
    endpoint: &str,
    file_name: &str,
    row: &Map<String, Value>,
    target_date: TradingDate,
    retrieved_at: domain::UtcTimestamp,
) -> Result<Option<(String, Value)>, NormalizeError> {
    let kind = ResponseKind::CorporateActions;
    let validated = validate_kis_action_row_fields(endpoint, file_name, row)?;

    // A valid, non-target KIS security is intentionally outside this fixed
    // dataset.  It is not treated as an unknown/malformed row: all required
    // fields above were validated before this filter.
    if !KR_ETF_CORE_SYMBOLS.contains(&validated.symbol.as_str())
        || !validated.event_dates.contains(&target_date)
    {
        return Ok(None);
    }

    let Some((record_date, right_date, rate)) = validated.bonus else {
        let reason = if endpoint.ends_with("/dividend") {
            "dividend output supplies record/pay dates but no documented ex-date or announcement timestamp"
        } else if endpoint.ends_with("/paidin-capin") {
            "paid-in output describes a rights subscription, not a canonical split or cash dividend"
        } else if endpoint.ends_with("/merger-split") {
            "merger/split output is a security relationship, not a one-instrument split ratio"
        } else if endpoint.ends_with("/rev-split") {
            "par-value change output does not document a share-count ratio or ex-date"
        } else {
            "capital-reduction output does not document a canonical split ratio or ex-date"
        };
        return Err(NormalizeError::UnsupportedAction {
            file_name: file_name.to_owned(),
            reason: reason.to_owned(),
        });
    };

    // KIS documents `fix_rate` as a percentage (for example `100.00` means a
    // 100% bonus allocation). The canonical split factor is the old share plus
    // that percentage: 5% => 1.05, 100% => 2. Keep the conversion exact.
    let split_factor =
        bonus_split_factor_from_percent(rate).map_err(|error| NormalizeError::InvalidField {
            kind,
            file_name: file_name.to_owned(),
            field: "fix_rate".to_owned(),
            value: error.to_string(),
        })?;
    let split_factor_string = split_factor.to_string();
    let instrument = canonical_instrument(&validated.symbol);
    let key = format!("{instrument}|split|{}", right_date.to_iso());
    let canonical = Value::Object(json_object([
        ("instrument", Value::String(instrument)),
        ("type", Value::String("split".to_owned())),
        ("ex_date", Value::String(right_date.to_iso())),
        ("record_date", Value::String(record_date.to_iso())),
        ("ratio", Value::String(format!("{split_factor_string}:1"))),
        ("split_factor", Value::String(split_factor_string)),
        ("currency", Value::String("KRW".to_owned())),
        ("available_at", Value::String(retrieved_at.to_rfc3339())),
    ]));
    Ok(Some((key, canonical)))
}

pub(crate) fn bonus_split_factor_from_percent(
    rate_percent: FixedPoint,
) -> Result<FixedPoint, domain::DomainError> {
    let allocation =
        rate_percent.checked_mul(&FixedPoint::parse("0.01").expect("exact percent multiplier"))?;
    allocation.checked_add(&FixedPoint::parse("1").expect("one"))
}

fn required_kis_date(
    kind: ResponseKind,
    file_name: &str,
    row: &Map<String, Value>,
    field: &str,
) -> Result<TradingDate, NormalizeError> {
    let value = required_string(kind, file_name, row, field)?;
    parse_kis_date(kind, file_name, field, value)
}

fn documented_optional_kis_date(
    kind: ResponseKind,
    file_name: &str,
    row: &Map<String, Value>,
    field: &str,
) -> Result<Option<TradingDate>, NormalizeError> {
    // Official XLSX response examples explicitly contain blank secondary dates:
    // dividend sheet 96 (`divi_pay_dt`), merger sheet 109 (`list_dt`),
    // rev-split sheet 95 (`list_dt`), and cap-dcrs sheet 90 (`list_dt`).  The
    // field itself remains required and every nonblank value remains typed.
    let value = row
        .get(field)
        .and_then(Value::as_str)
        .ok_or_else(|| missing_field(kind, file_name, field))?;
    if value.trim().is_empty() {
        return Ok(None);
    }
    let normalized = if value.len() == 10
        && value.as_bytes()[4] == b'/'
        && value.as_bytes()[7] == b'/'
        && value
            .bytes()
            .enumerate()
            .all(|(index, byte)| matches!(index, 4 | 7) || byte.is_ascii_digit())
    {
        value.replace('/', "-")
    } else {
        value.to_owned()
    };
    parse_kis_date(kind, file_name, field, &normalized).map(Some)
}

fn event_dates(record_date: TradingDate, secondary_date: Option<TradingDate>) -> Vec<TradingDate> {
    let mut dates = vec![record_date];
    if let Some(date) = secondary_date {
        dates.push(date);
    }
    dates
}

fn required_kis_decimal(
    kind: ResponseKind,
    file_name: &str,
    row: &Map<String, Value>,
    field: &str,
) -> Result<(String, FixedPoint), NormalizeError> {
    let value = required_string(kind, file_name, row, field)?;
    let parsed = FixedPoint::parse(value).map_err(|error| NormalizeError::InvalidField {
        kind,
        file_name: file_name.to_owned(),
        field: field.to_owned(),
        value: error.to_string(),
    })?;
    Ok((parsed.to_string(), parsed))
}

fn validate_target_bar_coverage(
    source: &ManifestEntry,
    envelopes: &[RawEnvelope],
) -> Result<(), NormalizeError> {
    let bars = envelopes
        .iter()
        .find(|envelope| envelope.kind == ResponseKind::Bars)
        .expect("normalization always creates bars");
    let calendar = envelopes
        .iter()
        .find(|envelope| envelope.kind == ResponseKind::Calendar)
        .expect("normalization always creates calendar");
    let bars: Value = serde_json::from_slice(&bars.bytes).map_err(|error| {
        NormalizeError::CanonicalValidation {
            kind: ResponseKind::Bars,
            reason: error.to_string(),
        }
    })?;
    let calendar: Value = serde_json::from_slice(&calendar.bytes).map_err(|error| {
        NormalizeError::CanonicalValidation {
            kind: ResponseKind::Calendar,
            reason: error.to_string(),
        }
    })?;
    let target = source.date.to_iso();
    let calendar_open = calendar["sessions"]
        .as_array()
        .is_some_and(|sessions| sessions.iter().any(|row| row["date"] == target));
    let target_bars = bars["bars"]
        .as_array()
        .map(|rows| {
            rows.iter()
                .filter(|row| row["date"] == target)
                .filter_map(|row| row["instrument"].as_str().map(str::to_owned))
                .collect::<BTreeSet<_>>()
        })
        .unwrap_or_default();
    let expected_symbols = if calendar_open {
        KR_ETF_CORE_SYMBOLS
            .iter()
            .map(|symbol| canonical_instrument(symbol))
            .collect::<BTreeSet<_>>()
    } else {
        BTreeSet::new()
    };
    // A provider may legitimately answer before the requested session's EOD
    // is published.  Preserve that delivery as an empty canonical bars file;
    // PublicationBundle will classify it as EOD_UNAVAILABLE.  Partial target
    // coverage remains a hard integrity failure: trading-day publication is
    // all-or-nothing for the fixed ETF universe.
    if target_bars.is_empty() {
        return Ok(());
    }
    if target_bars != expected_symbols {
        return Err(NormalizeError::TargetBarCoverage {
            target_date: target,
            calendar_open,
            expected: expected_symbols.len(),
            actual: target_bars.len(),
            missing: expected_symbols.difference(&target_bars).cloned().collect(),
            unexpected: target_bars.difference(&expected_symbols).cloned().collect(),
        });
    }
    Ok(())
}

fn source_files<'a>(
    source: &'a ManifestEntry,
    stored: &'a [StoredFile],
    kind: ResponseKind,
) -> Result<Vec<(&'a FileEntry, &'a StoredFile)>, NormalizeError> {
    let mut selected = source
        .files
        .iter()
        .filter(|metadata| metadata.kind == kind)
        .map(|metadata| {
            let file = stored
                .iter()
                .find(|file| file.file_name == metadata.file_name)
                .ok_or_else(|| NormalizeError::EvidenceMissing {
                    file_name: metadata.file_name.clone(),
                })?;
            Ok((metadata, file))
        })
        .collect::<Result<Vec<_>, NormalizeError>>()?;
    selected.sort_by(|left, right| left.0.file_name.cmp(&right.0.file_name));
    if selected.is_empty() {
        return Err(NormalizeError::MissingKind { kind });
    }
    Ok(selected)
}

fn canonical_envelope(
    kind: ResponseKind,
    file_name: &str,
    document: Map<String, Value>,
    source: &ManifestEntry,
    lineage: &NormalizationLineage,
    batch_id: BatchId,
) -> Result<RawEnvelope, NormalizeError> {
    canonical_envelope_with_contract(
        kind,
        file_name,
        document,
        source,
        lineage,
        batch_id,
        CanonicalEnvelopeContract {
            normalizer: NORMALIZER,
            endpoint_prefix: "kis.normalized",
        },
    )
}

struct CanonicalEnvelopeContract<'a> {
    normalizer: &'a str,
    endpoint_prefix: &'a str,
}

fn canonical_envelope_with_contract(
    kind: ResponseKind,
    file_name: &str,
    document: Map<String, Value>,
    source: &ManifestEntry,
    lineage: &NormalizationLineage,
    batch_id: BatchId,
    contract: CanonicalEnvelopeContract<'_>,
) -> Result<RawEnvelope, NormalizeError> {
    let CanonicalEnvelopeContract {
        normalizer,
        endpoint_prefix,
    } = contract;
    let bytes = serde_json::to_vec(&Value::Object(document)).map_err(|error| {
        NormalizeError::Serialization {
            kind,
            reason: error.to_string(),
        }
    })?;
    validate_response(kind, &bytes).map_err(|error| NormalizeError::CanonicalValidation {
        kind,
        reason: error.reason,
    })?;
    let lineage_query =
        serde_json::to_string(lineage).map_err(|error| NormalizeError::Serialization {
            kind,
            reason: error.to_string(),
        })?;
    Ok(RawEnvelope::new(
        batch_id,
        kind,
        file_name,
        bytes,
        source.retrieved_at,
        RequestMetadata {
            endpoint: format!("{endpoint_prefix}/{normalizer}/{kind}"),
            query: vec![
                ("upstream_batch_id".to_owned(), source.batch_id.to_string()),
                ("upstream_lineage".to_owned(), lineage_query),
            ],
            headers: Vec::new(),
            mode: FetchMode::Credentialed,
        },
    ))
}

fn add_lineage(document: &mut Map<String, Value>, lineage: &NormalizationLineage) {
    document.insert(
        "_lineage".to_owned(),
        serde_json::to_value(lineage).expect("lineage is serializable"),
    );
}

fn require_endpoint(metadata: &FileEntry, expected: &str) -> Result<(), NormalizeError> {
    if metadata.request.endpoint != expected {
        return Err(NormalizeError::UnexpectedEndpoint {
            file_name: metadata.file_name.clone(),
            endpoint: metadata.request.endpoint.clone(),
        });
    }
    Ok(())
}

fn parse_object(
    kind: ResponseKind,
    file_name: &str,
    bytes: &[u8],
) -> Result<Map<String, Value>, NormalizeError> {
    let value: Value = serde_json::from_slice(bytes)
        .map_err(|error| malformed(kind, file_name, format!("invalid JSON: {error}")))?;
    value
        .as_object()
        .cloned()
        .ok_or_else(|| malformed(kind, file_name, "response must be an object"))
}

fn require_rt_ok(
    kind: ResponseKind,
    file_name: &str,
    object: &Map<String, Value>,
) -> Result<(), NormalizeError> {
    if object.get("rt_cd").and_then(Value::as_str) != Some("0") {
        return Err(NormalizeError::InvalidField {
            kind,
            file_name: file_name.to_owned(),
            field: "rt_cd".to_owned(),
            value: object
                .get("rt_cd")
                .map(ToString::to_string)
                .unwrap_or_else(|| "<missing>".to_owned()),
        });
    }
    Ok(())
}

fn required_array<'a>(
    kind: ResponseKind,
    file_name: &str,
    object: &'a Map<String, Value>,
    field: &str,
) -> Result<&'a Vec<Value>, NormalizeError> {
    object
        .get(field)
        .and_then(Value::as_array)
        .ok_or_else(|| missing_field(kind, file_name, field))
}

fn required_array_or_object(
    kind: ResponseKind,
    file_name: &str,
    object: &Map<String, Value>,
    field: &str,
) -> Result<Vec<Value>, NormalizeError> {
    match object.get(field) {
        Some(Value::Array(rows)) => Ok(rows.clone()),
        Some(Value::Object(row)) if row.is_empty() => Ok(Vec::new()),
        Some(Value::Object(row)) => Ok(vec![Value::Object(row.clone())]),
        Some(value) => Err(invalid_field(kind, file_name, field, value)),
        None => Err(missing_field(kind, file_name, field)),
    }
}

fn required_object<'a>(
    kind: ResponseKind,
    file_name: &str,
    object: &'a Map<String, Value>,
    field: &str,
) -> Result<&'a Map<String, Value>, NormalizeError> {
    object
        .get(field)
        .and_then(Value::as_object)
        .ok_or_else(|| missing_field(kind, file_name, field))
}

fn required_string<'a>(
    kind: ResponseKind,
    file_name: &str,
    object: &'a Map<String, Value>,
    field: &str,
) -> Result<&'a str, NormalizeError> {
    object
        .get(field)
        .and_then(Value::as_str)
        .filter(|value| !value.trim().is_empty())
        .ok_or_else(|| missing_field(kind, file_name, field))
}

fn required_present_string(
    kind: ResponseKind,
    file_name: &str,
    object: &Map<String, Value>,
    field: &str,
) -> Result<String, NormalizeError> {
    object
        .get(field)
        .and_then(Value::as_str)
        .map(|value| value.trim().to_owned())
        .ok_or_else(|| missing_field(kind, file_name, field))
}

fn query_symbol(
    kind: ResponseKind,
    metadata: &FileEntry,
    file_name: &str,
) -> Result<String, NormalizeError> {
    let value = metadata
        .request
        .query
        .iter()
        .find(|(key, _)| key == "FID_INPUT_ISCD")
        .map(|(_, value)| value.as_str())
        .filter(|value| value.len() == 6 && value.bytes().all(|byte| byte.is_ascii_digit()))
        .ok_or_else(|| missing_field(kind, file_name, "FID_INPUT_ISCD"))?;
    Ok(value.to_owned())
}

fn canonical_instrument(symbol: &str) -> String {
    format!("{symbol}.KRX")
}

pub(crate) fn parse_kis_date(
    kind: ResponseKind,
    file_name: &str,
    field: &str,
    value: &str,
) -> Result<TradingDate, NormalizeError> {
    let normalized = if value.len() == 8 && value.bytes().all(|byte| byte.is_ascii_digit()) {
        format!("{}-{}-{}", &value[..4], &value[4..6], &value[6..])
    } else {
        value.to_owned()
    };
    TradingDate::parse(&normalized).map_err(|_| NormalizeError::InvalidField {
        kind,
        file_name: file_name.to_owned(),
        field: field.to_owned(),
        value: value.to_owned(),
    })
}

fn number_field(
    kind: ResponseKind,
    file_name: &str,
    object: &Map<String, Value>,
    field: &str,
) -> Result<Value, NormalizeError> {
    let value = object
        .get(field)
        .ok_or_else(|| missing_field(kind, file_name, field))?;
    canonical_number(kind, file_name, field, value)
}

fn optional_number_field(
    object: &Map<String, Value>,
    field: &str,
) -> Result<Option<Value>, NormalizeError> {
    object
        .get(field)
        .map(|value| canonical_number(ResponseKind::Bars, "<bar>", field, value))
        .transpose()
}

fn canonical_number(
    kind: ResponseKind,
    file_name: &str,
    field: &str,
    value: &Value,
) -> Result<Value, NormalizeError> {
    match value {
        Value::Number(number) => Ok(Value::Number(number.clone())),
        Value::String(value) if !value.trim().is_empty() => Number::from_str(value)
            .map(Value::Number)
            .map_err(|_| NormalizeError::InvalidField {
                kind,
                file_name: file_name.to_owned(),
                field: field.to_owned(),
                value: value.to_owned(),
            }),
        _ => Err(invalid_field(kind, file_name, field, value)),
    }
}

fn json_object<const N: usize>(fields: [(&str, Value); N]) -> Map<String, Value> {
    fields
        .into_iter()
        .map(|(key, value)| (key.to_owned(), value))
        .collect()
}

fn malformed(kind: ResponseKind, file_name: &str, reason: impl Into<String>) -> NormalizeError {
    NormalizeError::Malformed {
        kind,
        file_name: file_name.to_owned(),
        reason: reason.into(),
    }
}

fn missing_field(kind: ResponseKind, file_name: &str, field: &str) -> NormalizeError {
    NormalizeError::MissingField {
        kind,
        file_name: file_name.to_owned(),
        field: field.to_owned(),
    }
}

fn invalid_field(
    kind: ResponseKind,
    file_name: &str,
    field: &str,
    value: &Value,
) -> NormalizeError {
    NormalizeError::InvalidField {
        kind,
        file_name: file_name.to_owned(),
        field: field.to_owned(),
        value: value.to_string(),
    }
}

#[cfg(test)]
pub(crate) mod archive_replay_tests {
    use super::*;
    use domain::UtcTimestamp;
    use serde_json::json;

    // SOURCE_ONLY / NOT_RUN. Ordinary small wire fixtures, not an approved
    // historical payload. The read interface deliberately has no write method.
    #[derive(Clone)]
    struct Originals(Vec<(ManifestEntry, Vec<StoredFile>)>);
    impl RawOriginalRead for Originals {
        fn read_committed_manifest(
            &self,
            provider: &str,
            market: &str,
        ) -> Result<Vec<ManifestEntry>, StoreError> {
            Ok(self
                .0
                .iter()
                .filter(|(entry, _)| entry.provider == provider && entry.market == market)
                .map(|(entry, _)| entry.clone())
                .collect())
        }
        fn read_batch_bytes(
            &self,
            provider: &str,
            market: &str,
            entry: &ManifestEntry,
        ) -> Result<Vec<StoredFile>, StoreError> {
            Ok(self
                .0
                .iter()
                .find(|(actual, _)| {
                    actual == entry && actual.provider == provider && actual.market == market
                })
                .map(|(_, files)| files.clone())
                .unwrap_or_default())
        }
    }
    fn originals(raw: &RawStore) -> Originals {
        let mut rows = Vec::new();
        let normalized = raw
            .read_committed_manifest(PROVIDER_KIS_NORMALIZED, MARKET_KR)
            .unwrap();
        let copied = normalized
            .iter()
            .any(|entry| entry.files.iter().any(|file| file.copied_from.is_some()));
        let providers = if copied {
            vec![
                PROVIDER_KIS,
                PROVIDER_KIS_NORMALIZED,
                PROVIDER_KIS_CALENDAR,
                PROVIDER_KIS_CALENDAR_NORMALIZED,
            ]
        } else {
            vec![PROVIDER_KIS, PROVIDER_KIS_NORMALIZED]
        };
        for provider in providers {
            for entry in raw.read_committed_manifest(provider, MARKET_KR).unwrap() {
                let files = raw.read_batch_bytes(provider, MARKET_KR, &entry).unwrap();
                rows.push((entry, files));
            }
        }
        Originals(rows)
    }
    pub(crate) fn replay_fixture(
        copied: bool,
    ) -> (
        tempfile::TempDir,
        RawStore,
        ManifestEntry,
        NormalizationOutcome,
    ) {
        let root = tempfile::tempdir().unwrap();
        let raw = RawStore::new(root.path().join("data"));
        let day = TradingDate::parse("2026-08-14").unwrap();
        let time = UtcTimestamp::parse_rfc3339("2026-08-14T08:00:00Z").unwrap();
        let batch_id = BatchId::generate();
        let request = |endpoint: &str, query: Vec<(String, String)>| RequestMetadata {
            endpoint: endpoint.into(),
            query,
            headers: Vec::new(),
            mode: FetchMode::Credentialed,
        };
        let mut envelopes = Vec::new();
        for symbol in KR_ETF_CORE_SYMBOLS {
            envelopes.push(RawEnvelope::new(batch_id, ResponseKind::Bars, format!("bars-{symbol}.json"),
                serde_json::to_vec(&json!({"rt_cd":"0","output1":{"stck_shrn_iscd":symbol,"hts_kor_isnm":format!("ETF {symbol}")},
                    "output2":[{"stck_bsop_date":"20260814","stck_oprc":"100","stck_hgpr":"102","stck_lwpr":"99",
                        "stck_clpr":"101","acml_vol":"1300","acml_tr_pbmn":"131300"}]})).unwrap(),
                time, request(DAILY_BARS_ENDPOINT, vec![("FID_INPUT_ISCD".into(), symbol.into())])));
            envelopes.push(RawEnvelope::new(
                batch_id,
                ResponseKind::Reference,
                format!("reference-{symbol}.json"),
                serde_json::to_vec(&json!({"rt_cd":"0","output":{"stck_shrn_iscd":symbol}}))
                    .unwrap(),
                time,
                request(
                    REFERENCE_ENDPOINT,
                    vec![("FID_INPUT_ISCD".into(), symbol.into())],
                ),
            ));
        }
        for (i, endpoint) in [
            KSD_ENDPOINTS[0],
            KSD_ENDPOINTS[0],
            KSD_ENDPOINTS[1],
            KSD_ENDPOINTS[2],
            KSD_ENDPOINTS[3],
            KSD_ENDPOINTS[4],
            KSD_ENDPOINTS[5],
        ]
        .into_iter()
        .enumerate()
        {
            envelopes.push(RawEnvelope::new(
                batch_id,
                ResponseKind::CorporateActions,
                format!("actions-{i}.json"),
                br#"{"rt_cd":"0","output1":[]}"#.to_vec(),
                time,
                request(
                    endpoint,
                    vec![
                        ("F_DT".into(), "20260814".into()),
                        ("T_DT".into(), "20260814".into()),
                    ],
                ),
            ));
        }
        let calendar_bytes =
            br#"{"rt_cd":"0","output":[{"bass_dt":"20260814","opnd_yn":"Y"}]}"#.to_vec();
        let calendar_request = RequestMetadata {
            endpoint: CALENDAR_PATH.into(),
            query: calendar_query(day),
            headers: calendar_request_headers(),
            mode: FetchMode::Credentialed,
        };
        let mut calendar = RawEnvelope::new(
            batch_id,
            ResponseKind::Calendar,
            CALENDAR_FILE_NAME,
            calendar_bytes.clone(),
            time,
            calendar_request.clone(),
        );
        if copied {
            let calendar_id = BatchId::generate();
            let source = raw
                .store_batch(
                    &BatchSpec {
                        provider: PROVIDER_KIS_CALENDAR,
                        market: MARKET_KR,
                        date: &day,
                        batch_id: calendar_id,
                        entitlement_reference: Some("recorded-rights"),
                        mode: FetchMode::Credentialed,
                    },
                    &[RawEnvelope::new(
                        calendar_id,
                        ResponseKind::Calendar,
                        CALENDAR_FILE_NAME,
                        calendar_bytes,
                        time,
                        calendar_request,
                    )],
                )
                .unwrap();
            calendar = calendar.with_copied_from(Some(SourceFileReference {
                provider: PROVIDER_KIS_CALENDAR.into(),
                market: MARKET_KR.into(),
                batch_id: calendar_id,
                file_name: CALENDAR_FILE_NAME.into(),
                content_hash: source.files[0].content_hash.clone(),
                retrieved_at: time,
            }));
        }
        envelopes.push(calendar);
        let source = raw
            .store_batch(
                &BatchSpec {
                    provider: PROVIDER_KIS,
                    market: MARKET_KR,
                    date: &day,
                    batch_id,
                    entitlement_reference: Some("recorded-rights"),
                    mode: FetchMode::Credentialed,
                },
                &envelopes,
            )
            .unwrap();
        let normalized = normalize_kis_batch(&raw, &source).unwrap();
        (root, raw, source, normalized)
    }
    #[test]
    fn archived_full_kis_replay_checks_four_exact_envelopes_without_writes() {
        for copied in [false, true] {
            let (_root, raw, source, normalized) = replay_fixture(copied);
            let held = originals(&raw);
            let before = held.0.clone();
            verify_kis_normalized_originals(&held, &normalized.entry).unwrap();
            assert_eq!(held.0, before);
            assert_eq!(originals(&raw).0, before);
            assert_eq!(normalized.files.len(), 4);
            assert_eq!(
                normalized.entry.batch_id,
                deterministic_kis_normalized_batch_id(source.batch_id)
            );
            let calendar = normalized
                .entry
                .files
                .iter()
                .find(|file| file.kind == ResponseKind::Calendar)
                .unwrap();
            assert_eq!(calendar.copied_from.is_some(), copied);
            let bars: Value = serde_json::from_slice(
                &normalized
                    .files
                    .iter()
                    .find(|file| file.file_name == "bars.json")
                    .unwrap()
                    .bytes,
            )
            .unwrap();
            assert_eq!(bars["bars"].as_array().unwrap().len(), 11);
            assert_eq!(bars["bars"][0]["close"], json!(101));
        }
    }
    #[test]
    fn archived_replay_rejects_rehashed_normalized_values_and_metadata() {
        let (_root, raw, _, normalized) = replay_fixture(true);
        for mutation in 0..5 {
            let mut held = originals(&raw);
            let (entry, files) = held
                .0
                .iter_mut()
                .find(|(entry, _)| entry.provider == PROVIDER_KIS_NORMALIZED)
                .unwrap();
            match mutation {
                0 => {
                    let file = files
                        .iter_mut()
                        .find(|file| file.file_name == "bars.json")
                        .unwrap();
                    let mut value: Value = serde_json::from_slice(&file.bytes).unwrap();
                    value["bars"][0]["close"] = json!(100);
                    file.bytes = serde_json::to_vec(&value).unwrap();
                    let meta = entry
                        .files
                        .iter_mut()
                        .find(|meta| meta.file_name == file.file_name)
                        .unwrap();
                    meta.content_hash = ContentHash::from_bytes(&file.bytes);
                    meta.size_bytes = file.bytes.len() as u64;
                }
                1 => entry.files[0]
                    .request
                    .query
                    .push(("unrecorded".into(), "field".into())),
                2 => entry.entitlement_reference = Some("current-instead-of-recorded".into()),
                3 => {
                    entry
                        .files
                        .iter_mut()
                        .find(|file| file.kind == ResponseKind::Calendar)
                        .unwrap()
                        .copied_from
                        .as_mut()
                        .unwrap()
                        .batch_id = BatchId::generate()
                }
                _ => {
                    entry.files.remove(0);
                    files.remove(0);
                }
            }
            let claim = entry.clone();
            assert!(verify_kis_normalized_originals(&held, &claim).is_err());
            assert!(verify_kis_normalized_originals(&held, &normalized.entry).is_err());
        }
    }
    #[test]
    fn archived_copied_calendar_requires_existing_wire_and_canonical_originals() {
        let (_root, raw, _, normalized) = replay_fixture(true);
        for provider in [
            PROVIDER_KIS,
            PROVIDER_KIS_NORMALIZED,
            PROVIDER_KIS_CALENDAR,
            PROVIDER_KIS_CALENDAR_NORMALIZED,
        ] {
            let mut held = originals(&raw);
            held.0.retain(|(entry, _)| entry.provider != provider);
            let before = held.0.clone();
            assert!(verify_kis_normalized_originals(&held, &normalized.entry).is_err());
            assert_eq!(
                held.0, before,
                "read replay must never synthesize the missing batch"
            );
        }
    }
    #[test]
    fn archived_normalized_duplicate_scope_and_canonical_calendar_mutations_fail() {
        let (_root, raw, _, normalized) = replay_fixture(true);
        for mutation in 0..4 {
            let mut held = originals(&raw);
            match mutation {
                0 => {
                    let row = held
                        .0
                        .iter()
                        .find(|(entry, _)| entry.provider == PROVIDER_KIS_NORMALIZED)
                        .unwrap()
                        .clone();
                    held.0.push(row);
                }
                1 => {
                    let row = held
                        .0
                        .iter_mut()
                        .find(|(entry, _)| entry.provider == PROVIDER_KIS_CALENDAR_NORMALIZED)
                        .unwrap();
                    row.0.files[0].request.endpoint.push_str("-changed");
                }
                2 => {
                    let row = held
                        .0
                        .iter_mut()
                        .find(|(entry, _)| entry.provider == PROVIDER_KIS_CALENDAR_NORMALIZED)
                        .unwrap();
                    row.1[0].bytes.push(b' ');
                    row.0.files[0].content_hash = ContentHash::from_bytes(&row.1[0].bytes);
                    row.0.files[0].size_bytes = row.1[0].bytes.len() as u64;
                }
                _ => {
                    let row = held
                        .0
                        .iter_mut()
                        .find(|(entry, _)| entry.provider == PROVIDER_KIS)
                        .unwrap();
                    row.0.market = "foreign".into();
                }
            }
            assert!(verify_kis_normalized_originals(&held, &normalized.entry).is_err());
        }
    }
    #[test]
    fn archived_replay_observes_changed_wire_and_original_reader_errors() {
        let (_root, raw, _, normalized) = replay_fixture(true);
        let mut held = originals(&raw);
        let (entry, files) = held
            .0
            .iter_mut()
            .find(|(entry, _)| entry.provider == PROVIDER_KIS)
            .unwrap();
        let file = files
            .iter_mut()
            .find(|file| file.file_name.starts_with("bars-"))
            .unwrap();
        let mut value: Value = serde_json::from_slice(&file.bytes).unwrap();
        value["output2"][0]["stck_clpr"] = json!("100");
        file.bytes = serde_json::to_vec(&value).unwrap();
        let meta = entry
            .files
            .iter_mut()
            .find(|meta| meta.file_name == file.file_name)
            .unwrap();
        meta.content_hash = ContentHash::from_bytes(&file.bytes);
        meta.size_bytes = file.bytes.len() as u64;
        assert!(verify_kis_normalized_originals(&held, &normalized.entry).is_err());
        struct Interrupted<'a> {
            held: &'a Originals,
            calls: std::cell::Cell<usize>,
            fail_at: usize,
        }
        impl Interrupted<'_> {
            fn check(&self) -> Result<(), StoreError> {
                let call = self.calls.get();
                self.calls.set(call + 1);
                if call == self.fail_at {
                    Err(StoreError::Io {
                        context: "ORIGINAL_CHANGED".into(),
                        source: std::io::Error::other("ORIGINAL_CHANGED"),
                    })
                } else {
                    Ok(())
                }
            }
        }
        impl RawOriginalRead for Interrupted<'_> {
            fn read_committed_manifest(
                &self,
                provider: &str,
                market: &str,
            ) -> Result<Vec<ManifestEntry>, StoreError> {
                self.check()?;
                self.held.read_committed_manifest(provider, market)
            }
            fn read_batch_bytes(
                &self,
                provider: &str,
                market: &str,
                entry: &ManifestEntry,
            ) -> Result<Vec<StoredFile>, StoreError> {
                self.check()?;
                self.held.read_batch_bytes(provider, market, entry)
            }
        }
        let held = originals(&raw);
        let reader = Interrupted {
            held: &held,
            calls: std::cell::Cell::new(0),
            fail_at: usize::MAX,
        };
        verify_kis_normalized_originals(&reader, &normalized.entry).unwrap();
        let calls = reader.calls.get();
        assert!(calls >= 8);
        for fail_at in 0..calls {
            let reader = Interrupted {
                held: &held,
                calls: std::cell::Cell::new(0),
                fail_at,
            };
            assert!(verify_kis_normalized_originals(&reader, &normalized.entry).is_err());
        }
    }
}
