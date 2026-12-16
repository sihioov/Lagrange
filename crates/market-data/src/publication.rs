//! Typed, transport-neutral publication records derived from immutable Raw batches.

use std::collections::{BTreeMap, BTreeSet};

use chrono::{FixedOffset, TimeZone, Utc};
use domain::{BatchId, TradingDate, UtcTimestamp};
use serde::Deserialize;
use serde_json::Value;

use crate::contract::{
    FetchMode, MARKET_KR, PROVIDER_KIS, PROVIDER_KIS_CALENDAR, PROVIDER_KIS_CALENDAR_NORMALIZED,
    PROVIDER_KIS_NORMALIZED, PROVIDER_KRX, ResponseKind, StoredFile,
};
use crate::normalize::{
    KIS_CALENDAR_NORMALIZED_ENDPOINT_PREFIX, KIS_CALENDAR_NORMALIZER,
    KIS_CALENDAR_NORMALIZER_SCHEMA_VERSION, KIS_CALENDAR_SOURCE_VERSION, NormalizationLineage,
    deterministic_kis_calendar_normalized_batch_id, deterministic_kis_normalized_batch_id,
    normalize_kis_calendar_envelopes_with_batch_id, validate_kis_calendar_source_manifest,
};
use crate::storage::{FileEntry, ManifestEntry, RawStore, StoreError};
use crate::validate::validate_response;

/// Stable batch kind stored by downstream publication sinks.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum DataBatchKind {
    Eod,
    EodUnavailable,
    Reference,
    Calendar,
    CorporateActions,
    InvestorFlow,
    MarketStatus,
    Fundamentals,
    IndexMembership,
    SectorClassification,
}

impl DataBatchKind {
    pub const fn as_db_str(self) -> &'static str {
        match self {
            Self::Eod => "EOD",
            Self::EodUnavailable => "EOD_UNAVAILABLE",
            Self::Reference => "REFERENCE",
            Self::Calendar => "CALENDAR",
            Self::CorporateActions => "CORPORATE_ACTIONS",
            Self::InvestorFlow => "INVESTOR_FLOW",
            Self::MarketStatus => "MARKET_STATUS",
            Self::Fundamentals => "FUNDAMENTALS",
            Self::IndexMembership => "INDEX_MEMBERSHIP",
            Self::SectorClassification => "SECTOR_CLASSIFICATION",
        }
    }
}

/// Stable session type stored by downstream publication sinks.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum CalendarSessionType {
    Trading,
    Closed,
}

impl CalendarSessionType {
    pub const fn as_db_str(self) -> &'static str {
        match self {
            Self::Trading => "TRADING",
            Self::Closed => "CLOSED",
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PublicationBundle {
    pub source_batch_id: BatchId,
    pub provider: String,
    pub market: String,
    pub target_date: TradingDate,
    pub retrieved_at: UtcTimestamp,
    pub fetch_mode: FetchMode,
    /// The immutable calendar evidence identity. For a reused KIS calendar
    /// this points at the standalone canonical calendar batch, not the EOD
    /// batch that happens to carry the four-file publication. A partial
    /// historical/unavailable read with no calendar file has no calendar
    /// evidence and cannot be accepted by the four-file publication sink.
    pub calendar_evidence: Option<CalendarEvidence>,
    pub files: Vec<PublicationFile>,
    pub calendar_facts: Vec<CalendarFact>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CalendarEvidence {
    pub source_batch_id: BatchId,
    pub content_sha256: String,
    pub retrieved_at: UtcTimestamp,
}

/// A validated one-file calendar publication.
///
/// This is intentionally a separate type from [`PublicationBundle`]. Its
/// private fields can only be populated by [`Self::from_raw`] or
/// [`Self::from_retained_kis_calendar`], which verify both the original KIS
/// wire batch and the deterministic canonical `calendar.json`. A one-file
/// calendar batch therefore cannot masquerade as a relaxed four-file EOD
/// publication.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CalendarPublicationBundle {
    provider: String,
    market: String,
    source_batch_id: BatchId,
    target_date: TradingDate,
    retrieved_at: UtcTimestamp,
    fetch_mode: FetchMode,
    calendar_evidence: CalendarEvidence,
    file: PublicationFile,
    calendar_fact: CalendarFact,
    entitlement_reference: Option<String>,
}

impl CalendarPublicationBundle {
    /// Verifies a canonical one-file KIS calendar batch and its immutable Raw
    /// source before creating the trusted sink input.
    pub fn from_raw(store: &RawStore, manifest: &ManifestEntry) -> Result<Self, PublicationError> {
        Self::from_originals(store, manifest)
    }

    /// Build a standalone calendar publication bundle from the held canonical
    /// readback when a retained KIS EOD batch copied its calendar from
    /// `kis-calendar-normalized/kr`.
    pub fn from_retained_kis_calendar(
        retained: &crate::normalize::RetainedKisNormalization<'_>,
    ) -> Result<Option<Self>, PublicationError> {
        retained
            .calendar_entry()
            .map(|calendar_entry| Self::from_originals(retained, calendar_entry))
            .transpose()
    }

    pub(crate) fn from_originals(
        store: &impl crate::storage::RawOriginalRead,
        manifest: &ManifestEntry,
    ) -> Result<Self, PublicationError> {
        validate_calendar_normalized_manifest(manifest)?;
        let committed =
            store.read_committed_manifest(PROVIDER_KIS_CALENDAR_NORMALIZED, MARKET_KR)?;
        let Some(committed_manifest) = committed
            .iter()
            .find(|entry| entry.batch_id == manifest.batch_id)
        else {
            return Err(PublicationError::InvalidCalendarSource {
                reason: "canonical calendar batch is not committed in its Raw manifest".to_owned(),
            });
        };
        if committed_manifest != manifest {
            return Err(PublicationError::InvalidCalendarSource {
                reason: "caller canonical manifest differs from the committed Raw manifest"
                    .to_owned(),
            });
        }
        let stored = store.read_batch_bytes(&manifest.provider, &manifest.market, manifest)?;
        let verified = validate_file_metadata(&manifest.files[0], &stored[0])?;
        validate_response(ResponseKind::Calendar, verified.bytes).map_err(|error| {
            PublicationError::InvalidCanonicalFile {
                kind: ResponseKind::Calendar,
                file_name: verified.entry.file_name.clone(),
                reason: error.to_string(),
            }
        })?;

        let lineage = parse_normalization_lineage(&verified.entry.file_name, verified.bytes)?;
        validate_calendar_lineage(manifest, &verified.entry.file_name, &lineage)?;
        validate_calendar_normalized_request(verified.entry, &lineage)?;

        let source_manifest = store
            .read_committed_manifest(PROVIDER_KIS_CALENDAR, MARKET_KR)?
            .into_iter()
            .find(|entry| entry.batch_id == lineage.upstream_batch_id)
            .ok_or(PublicationError::CalendarSourceMissing {
                batch_id: lineage.upstream_batch_id,
            })?;
        if source_manifest.date != manifest.date {
            return Err(invalid_calendar_source(
                "canonical and source calendar dates differ",
            ));
        }
        if source_manifest.entitlement_reference != manifest.entitlement_reference {
            return Err(invalid_calendar_source(
                "canonical and source entitlement references differ",
            ));
        }
        if source_manifest.retrieved_at != manifest.retrieved_at {
            return Err(invalid_calendar_source(
                "canonical and source retrieval times differ",
            ));
        }
        let source_stored = store.read_batch_bytes(
            &source_manifest.provider,
            &source_manifest.market,
            &source_manifest,
        )?;
        validate_kis_calendar_source_manifest(&source_manifest, &source_stored).map_err(
            |error| invalid_calendar_source(format!("calendar source contract failed: {error}")),
        )?;
        let source_file = &source_manifest.files[0];
        let lineage_file = &lineage.upstream_files[0];
        if lineage_file.kind != source_file.kind
            || lineage_file.file_name != source_file.file_name
            || lineage_file.content_hash != source_file.content_hash
        {
            return Err(invalid_calendar_source(
                "canonical lineage does not identify the immutable source file exactly",
            ));
        }

        // Rebuild the canonical bytes from the verified source. This binds
        // facts, lineage, request metadata, and the deterministic batch id to
        // the reviewed normalizer instead of accepting caller-supplied hashes
        // or UUIDs as proof.
        let expected = normalize_kis_calendar_envelopes_with_batch_id(
            &source_manifest,
            &source_stored,
            manifest.batch_id,
        )
        .map_err(|error| {
            invalid_calendar_source(format!("canonical calendar derivation failed: {error}"))
        })?;
        let expected = expected.first().ok_or_else(|| {
            invalid_calendar_source("canonical calendar derivation produced no file".to_owned())
        })?;
        if expected.bytes != verified.bytes {
            return Err(invalid_calendar_source(
                "canonical calendar bytes differ from deterministic normalization",
            ));
        }
        if expected.content_hash != verified.entry.content_hash
            || expected.file_name != verified.entry.file_name
            || expected.request != verified.entry.request
            || expected.response_continuation != verified.entry.response_continuation
        {
            return Err(invalid_calendar_source(
                "canonical calendar metadata differs from deterministic normalization",
            ));
        }

        let parsed = parse_calendar(
            &verified.entry.file_name,
            verified.bytes,
            &verified.content_sha256,
        )?;
        if parsed.source_version != KIS_CALENDAR_SOURCE_VERSION {
            return Err(invalid_calendar_source(
                "canonical calendar source version is not kis-chk-holiday-v1:schema-1",
            ));
        }
        if parsed.facts.len() != 1 || parsed.facts[0].session_date != manifest.date {
            return Err(invalid_calendar_source(
                "canonical calendar must contain exactly the requested date",
            ));
        }

        Ok(Self {
            provider: manifest.provider.clone(),
            market: manifest.market.clone(),
            source_batch_id: manifest.batch_id,
            target_date: manifest.date,
            retrieved_at: manifest.retrieved_at,
            fetch_mode: manifest.mode,
            calendar_evidence: CalendarEvidence {
                source_batch_id: manifest.batch_id,
                content_sha256: verified.content_sha256.clone(),
                retrieved_at: manifest.retrieved_at,
            },
            file: PublicationFile {
                file_name: verified.entry.file_name.clone(),
                kind: DataBatchKind::Calendar,
                content_sha256: verified.content_sha256.clone(),
                storage_path: verified.storage_path,
                bytes_size: verified.entry.size_bytes,
                calendar_evidence: Some(CalendarEvidence {
                    source_batch_id: manifest.batch_id,
                    content_sha256: verified.content_sha256.clone(),
                    retrieved_at: manifest.retrieved_at,
                }),
            },
            calendar_fact: parsed.facts.into_iter().next().expect("one fact validated"),
            entitlement_reference: manifest.entitlement_reference.clone(),
        })
    }

    pub fn provider(&self) -> &str {
        &self.provider
    }

    pub fn market(&self) -> &str {
        &self.market
    }

    pub fn source_batch_id(&self) -> BatchId {
        self.source_batch_id
    }

    pub fn target_date(&self) -> TradingDate {
        self.target_date
    }

    pub fn retrieved_at(&self) -> UtcTimestamp {
        self.retrieved_at
    }

    pub fn fetch_mode(&self) -> FetchMode {
        self.fetch_mode
    }

    pub fn file(&self) -> &PublicationFile {
        &self.file
    }

    pub fn calendar_evidence(&self) -> &CalendarEvidence {
        &self.calendar_evidence
    }

    pub fn calendar_facts(&self) -> &[CalendarFact] {
        std::slice::from_ref(&self.calendar_fact)
    }

    pub fn entitlement_reference(&self) -> Option<&str> {
        self.entitlement_reference.as_deref()
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PublicationFile {
    pub file_name: String,
    pub kind: DataBatchKind,
    pub content_sha256: String,
    pub storage_path: String,
    pub bytes_size: u64,
    pub calendar_evidence: Option<CalendarEvidence>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CalendarFact {
    pub exchange: String,
    pub session_date: TradingDate,
    pub session_type: CalendarSessionType,
    pub timezone: String,
    pub source: String,
    pub source_version: String,
    pub content_sha256: String,
}

#[derive(Debug, thiserror::Error)]
pub enum PublicationError {
    #[error("verified Raw read failed: {0}")]
    Store(#[from] StoreError),
    #[error("publication supports only {expected_scopes}, got {provider}/{market}")]
    UnsupportedManifestScope {
        expected_scopes: &'static str,
        provider: String,
        market: String,
    },
    #[error("publication scope {provider}/{market} requires {expected} fetch mode, got {actual}")]
    UnsupportedManifestMode {
        provider: String,
        market: String,
        expected: FetchMode,
        actual: FetchMode,
    },
    #[error("noncanonical normalized publication manifest: {reason}")]
    NonCanonicalNormalizedManifest { reason: String },
    #[error("noncanonical calendar publication manifest: {reason}")]
    NonCanonicalCalendarManifest { reason: String },
    #[error("calendar source batch {batch_id} is not committed")]
    CalendarSourceMissing { batch_id: BatchId },
    #[error("calendar source evidence is invalid: {reason}")]
    InvalidCalendarSource { reason: String },
    #[error("canonical {kind} file {file_name} failed validation: {reason}")]
    InvalidCanonicalFile {
        kind: ResponseKind,
        file_name: String,
        reason: String,
    },
    #[error("canonical provenance invalid for {file_name}: {reason}")]
    InvalidCanonicalProvenance { file_name: String, reason: String },
    #[error("manifest size mismatch for {file_name}: manifest={manifest_size}, read={read_size}")]
    SizeMismatch {
        file_name: String,
        manifest_size: u64,
        read_size: u64,
    },
    #[error("file {file_name} size {size} exceeds PostgreSQL bigint")]
    SizeExceedsPostgresBigint { file_name: String, size: u64 },
    #[error("unexpected content hash for {file_name}: {value}")]
    UnexpectedContentHash { file_name: String, value: String },
    #[error("non-UTF8 storage path for {file_name}")]
    NonUtf8StoragePath { file_name: String },
    #[error(
        "verified Raw file count differs from manifest: manifest={manifest_count}, read={read_count}"
    )]
    ReadbackFileCountMismatch {
        manifest_count: usize,
        read_count: usize,
    },
    #[error(
        "verified Raw file name differs from manifest: manifest={manifest_file_name}, read={read_file_name}"
    )]
    ReadbackFileNameMismatch {
        manifest_file_name: String,
        read_file_name: String,
    },
    #[error("malformed bars file {file_name}: {reason}")]
    MalformedBars { file_name: String, reason: String },
    #[error("invalid bar date in {file_name}: {value}")]
    InvalidBarDate { file_name: String, value: String },
    #[error("malformed calendar file {file_name}: {reason}")]
    MalformedCalendar { file_name: String, reason: String },
    #[error("calendar {file_name} has unsupported timezone {timezone}")]
    UnsupportedCalendarTimezone { file_name: String, timezone: String },
    #[error("calendar {file_name} declares unexpected session times {open}/{close}")]
    InvalidCalendarSessionTimes {
        file_name: String,
        open: String,
        close: String,
    },
    #[error("invalid calendar date in {file_name}: {value}")]
    InvalidCalendarDate { file_name: String, value: String },
    #[error("invalid calendar {field} timestamp in {file_name}: {value}")]
    InvalidCalendarTimestamp {
        file_name: String,
        field: String,
        value: String,
    },
    #[error("calendar UTC instant is inconsistent in {file_name} for {date} {field}: {value}")]
    InconsistentCalendarInstant {
        file_name: String,
        date: String,
        field: String,
        value: String,
    },
    #[error("calendar contains a session and holiday for {date} in {file_name}")]
    CalendarDateBothSessionAndHoliday { file_name: String, date: String },
    #[error("conflicting calendar facts for {exchange} {date} from {source_version}")]
    ConflictingCalendarFact {
        exchange: String,
        date: TradingDate,
        source_version: String,
    },
    #[error("conflicting calendar provenance for source version {source_version}")]
    ConflictingCalendarProvenance { source_version: String },
}

#[derive(Deserialize)]
struct BarsDoc {
    bars: Vec<BarsRow>,
}

#[derive(Deserialize)]
struct BarsRow {
    date: String,
}

#[derive(Deserialize)]
struct CalendarDoc {
    calendar_id: String,
    schema_version: i64,
    source: String,
    timezone: String,
    session_times_local: CalendarSessionTimes,
    sessions: Vec<CalendarSession>,
    holidays: Vec<CalendarHoliday>,
}

#[derive(Deserialize)]
struct CalendarSessionTimes {
    open: String,
    close: String,
}

#[derive(Deserialize)]
struct CalendarSession {
    date: String,
    open_utc: String,
    close_utc: String,
}

#[derive(Deserialize)]
struct CalendarHoliday {
    date: String,
}

struct VerifiedRawFile<'a> {
    entry: &'a FileEntry,
    bytes: &'a [u8],
    content_sha256: String,
    storage_path: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct CalendarProvenance {
    source: String,
    timezone: String,
    content_sha256: String,
}

struct ParsedCalendar {
    source_version: String,
    provenance: CalendarProvenance,
    facts: Vec<CalendarFact>,
}

impl PublicationBundle {
    /// Reads every file back through Raw verification before producing any facts.
    pub fn from_raw(store: &RawStore, manifest: &ManifestEntry) -> Result<Self, PublicationError> {
        Self::from_originals(store, manifest)
    }

    /// Build a publication bundle from the held canonical readback and
    /// copied calendar original.
    pub fn from_retained_kis_eod(
        retained: &crate::normalize::RetainedKisNormalization<'_>,
    ) -> Result<Self, PublicationError> {
        Self::from_originals(retained, retained.entry())
    }

    pub(crate) fn from_originals(
        store: &impl crate::storage::RawOriginalRead,
        manifest: &ManifestEntry,
    ) -> Result<Self, PublicationError> {
        let normalized = match (manifest.provider.as_str(), manifest.market.as_str()) {
            (PROVIDER_KRX, MARKET_KR) => false,
            (PROVIDER_KIS_NORMALIZED, MARKET_KR) => {
                if manifest.mode != FetchMode::Credentialed {
                    return Err(PublicationError::UnsupportedManifestMode {
                        provider: manifest.provider.clone(),
                        market: manifest.market.clone(),
                        expected: FetchMode::Credentialed,
                        actual: manifest.mode,
                    });
                }
                validate_normalized_manifest(manifest)?;
                true
            }
            _ => {
                return Err(PublicationError::UnsupportedManifestScope {
                    expected_scopes: "krx/kr or kis-normalized/kr",
                    provider: manifest.provider.clone(),
                    market: manifest.market.clone(),
                });
            }
        };
        let stored = store.read_batch_bytes(&manifest.provider, &manifest.market, manifest)?;
        if stored.len() != manifest.files.len() {
            return Err(PublicationError::ReadbackFileCountMismatch {
                manifest_count: manifest.files.len(),
                read_count: stored.len(),
            });
        }

        let verified_files: Vec<_> = manifest
            .files
            .iter()
            .zip(&stored)
            .map(|(entry, stored_file)| validate_file_metadata(entry, stored_file))
            .collect::<Result<_, _>>()?;
        if normalized {
            validate_normalized_provenance(store, manifest, &verified_files)?;
        }

        let mut files = Vec::with_capacity(verified_files.len());
        let mut calendar_facts = BTreeMap::new();
        let mut calendar_provenance = BTreeMap::new();
        let mut calendar_evidence = None;
        for verified in verified_files {
            if normalized {
                validate_response(verified.entry.kind, verified.bytes).map_err(|error| {
                    PublicationError::InvalidCanonicalFile {
                        kind: verified.entry.kind,
                        file_name: verified.entry.file_name.clone(),
                        reason: error.to_string(),
                    }
                })?;
            }
            let file_calendar_evidence = if verified.entry.kind == ResponseKind::Calendar {
                Some(calendar_evidence_for_file(store, manifest, &verified)?)
            } else {
                None
            };
            let kind = match verified.entry.kind {
                ResponseKind::Bars => {
                    classify_bars(&verified.entry.file_name, verified.bytes, manifest.date)?
                }
                ResponseKind::Reference => DataBatchKind::Reference,
                ResponseKind::Calendar => {
                    let parsed = parse_calendar(
                        &verified.entry.file_name,
                        verified.bytes,
                        &verified.content_sha256,
                    )?;
                    register_calendar_provenance(
                        &mut calendar_provenance,
                        &parsed.source_version,
                        &parsed.provenance,
                    )?;
                    for fact in parsed.facts {
                        insert_calendar_fact(&mut calendar_facts, fact)?;
                    }
                    DataBatchKind::Calendar
                }
                ResponseKind::CorporateActions => DataBatchKind::CorporateActions,
                ResponseKind::InvestorFlow => DataBatchKind::InvestorFlow,
                ResponseKind::MarketStatus => DataBatchKind::MarketStatus,
                ResponseKind::Fundamentals => DataBatchKind::Fundamentals,
                ResponseKind::IndexMembership => DataBatchKind::IndexMembership,
                ResponseKind::SectorClassification => DataBatchKind::SectorClassification,
                ResponseKind::CandidateMaster
                | ResponseKind::DisclosureIndex
                | ResponseKind::DisclosureEntityMaster
                | ResponseKind::DisclosureEntityProfile
                | ResponseKind::DisclosureVersionMembership => {
                    return Err(PublicationError::UnsupportedManifestScope {
                        expected_scopes: "krx/kr or kis-normalized/kr",
                        provider: manifest.provider.clone(),
                        market: manifest.market.clone(),
                    });
                }
            };
            if let Some(evidence) = file_calendar_evidence.as_ref() {
                calendar_evidence = Some(evidence.clone());
            }
            files.push(PublicationFile {
                file_name: verified.entry.file_name.clone(),
                kind,
                content_sha256: verified.content_sha256.clone(),
                storage_path: verified.storage_path,
                bytes_size: verified.entry.size_bytes,
                calendar_evidence: file_calendar_evidence,
            });
        }
        Ok(Self {
            source_batch_id: manifest.batch_id,
            provider: manifest.provider.clone(),
            market: manifest.market.clone(),
            target_date: manifest.date,
            retrieved_at: manifest.retrieved_at,
            fetch_mode: manifest.mode,
            calendar_evidence,
            files,
            calendar_facts: calendar_facts.into_values().collect(),
        })
    }
}

const NORMALIZED_PUBLICATION_FILES: [(ResponseKind, &str); 4] = [
    (ResponseKind::Bars, "bars.json"),
    (ResponseKind::Reference, "reference.json"),
    (ResponseKind::Calendar, "calendar.json"),
    (ResponseKind::CorporateActions, "corporate-actions.json"),
];

fn validate_normalized_manifest(manifest: &ManifestEntry) -> Result<(), PublicationError> {
    if manifest.files.len() != NORMALIZED_PUBLICATION_FILES.len() {
        return Err(PublicationError::NonCanonicalNormalizedManifest {
            reason: format!(
                "expected exactly {} files, got {}",
                NORMALIZED_PUBLICATION_FILES.len(),
                manifest.files.len()
            ),
        });
    }
    for (kind, file_name) in NORMALIZED_PUBLICATION_FILES {
        let matches = manifest
            .files
            .iter()
            .filter(|file| file.kind == kind && file.file_name == file_name)
            .count();
        if matches != 1 {
            return Err(PublicationError::NonCanonicalNormalizedManifest {
                reason: format!(
                    "expected exactly one {kind} file named {file_name}, got {matches}"
                ),
            });
        }
    }
    if manifest
        .files
        .iter()
        .any(|file| file.request.mode != FetchMode::Credentialed)
    {
        return Err(PublicationError::NonCanonicalNormalizedManifest {
            reason: "all normalized file requests must be credentialed".to_owned(),
        });
    }
    Ok(())
}

fn validate_calendar_normalized_manifest(manifest: &ManifestEntry) -> Result<(), PublicationError> {
    if manifest.provider != PROVIDER_KIS_CALENDAR_NORMALIZED || manifest.market != MARKET_KR {
        return Err(PublicationError::UnsupportedManifestScope {
            expected_scopes: "kis-calendar-normalized/kr",
            provider: manifest.provider.clone(),
            market: manifest.market.clone(),
        });
    }
    if manifest.mode != FetchMode::Credentialed {
        return Err(PublicationError::UnsupportedManifestMode {
            provider: manifest.provider.clone(),
            market: manifest.market.clone(),
            expected: FetchMode::Credentialed,
            actual: manifest.mode,
        });
    }
    if manifest.files.len() != 1 {
        return Err(PublicationError::NonCanonicalCalendarManifest {
            reason: format!(
                "expected exactly one canonical calendar file, got {}",
                manifest.files.len()
            ),
        });
    }
    let file = &manifest.files[0];
    if file.kind != ResponseKind::Calendar || file.file_name != "calendar.json" {
        return Err(PublicationError::NonCanonicalCalendarManifest {
            reason: "canonical calendar scope must contain calendar.json as a CALENDAR file"
                .to_owned(),
        });
    }
    if file.copied_from.is_some() {
        return Err(PublicationError::NonCanonicalCalendarManifest {
            reason: "canonical calendar scope may not contain a copied file".to_owned(),
        });
    }
    if file.request.mode != FetchMode::Credentialed || file.response_continuation.is_some() {
        return Err(PublicationError::NonCanonicalCalendarManifest {
            reason: "canonical calendar file request must be credentialed and terminal".to_owned(),
        });
    }
    Ok(())
}

const NORMALIZER: &str = "kis-wire-to-canonical-v2";
const NORMALIZER_SCHEMA_VERSION: u32 = 1;

fn invalid_provenance(file_name: &str, reason: impl Into<String>) -> PublicationError {
    PublicationError::InvalidCanonicalProvenance {
        file_name: file_name.to_owned(),
        reason: reason.into(),
    }
}

fn invalid_calendar_source(reason: impl Into<String>) -> PublicationError {
    PublicationError::InvalidCalendarSource {
        reason: reason.into(),
    }
}

fn parse_normalization_lineage(
    file_name: &str,
    bytes: &[u8],
) -> Result<NormalizationLineage, PublicationError> {
    let document: Value = serde_json::from_slice(bytes)
        .map_err(|error| invalid_provenance(file_name, format!("invalid JSON: {error}")))?;
    let lineage_value = document
        .get("_lineage")
        .ok_or_else(|| invalid_provenance(file_name, "missing _lineage"))?;
    let lineage: NormalizationLineage =
        serde_json::from_value(lineage_value.clone()).map_err(|error| {
            invalid_provenance(file_name, format!("invalid _lineage shape: {error}"))
        })?;
    let canonical_lineage = serde_json::to_value(&lineage).map_err(|error| {
        invalid_provenance(file_name, format!("cannot serialize _lineage: {error}"))
    })?;
    if lineage_value != &canonical_lineage {
        return Err(invalid_provenance(
            file_name,
            "_lineage contains noncanonical or unknown fields",
        ));
    }
    Ok(lineage)
}

fn validate_lineage_fields(
    file_name: &str,
    manifest: &ManifestEntry,
    lineage: &NormalizationLineage,
) -> Result<(), PublicationError> {
    if lineage.schema_version != NORMALIZER_SCHEMA_VERSION {
        return Err(invalid_provenance(
            file_name,
            format!(
                "unsupported normalizer schema version {}",
                lineage.schema_version
            ),
        ));
    }
    if lineage.normalizer != NORMALIZER {
        return Err(invalid_provenance(
            file_name,
            format!("unexpected normalizer {}", lineage.normalizer),
        ));
    }
    if lineage.upstream_provider != PROVIDER_KIS || lineage.upstream_market != MARKET_KR {
        return Err(invalid_provenance(
            file_name,
            format!(
                "unexpected upstream scope {}/{}",
                lineage.upstream_provider, lineage.upstream_market
            ),
        ));
    }
    if deterministic_kis_normalized_batch_id(lineage.upstream_batch_id) != manifest.batch_id {
        return Err(invalid_provenance(
            file_name,
            "normalized batch id does not match upstream batch lineage",
        ));
    }
    if lineage.upstream_batch_id.as_uuid().is_nil() {
        return Err(invalid_provenance(
            file_name,
            "upstream_batch_id must not be nil",
        ));
    }
    if lineage.upstream_files.is_empty() {
        return Err(invalid_provenance(
            file_name,
            "upstream_files must be nonempty",
        ));
    }

    let mut file_names = BTreeSet::new();
    let mut tuples = BTreeSet::new();
    for source_file in &lineage.upstream_files {
        if source_file.file_name.trim().is_empty() {
            return Err(invalid_provenance(
                file_name,
                "upstream file names must be nonempty",
            ));
        }
        if !file_names.insert(source_file.file_name.as_str()) {
            return Err(invalid_provenance(
                file_name,
                format!("duplicate upstream file {}", source_file.file_name),
            ));
        }
        if !tuples.insert((
            source_file.kind,
            source_file.file_name.clone(),
            source_file.content_hash.clone(),
        )) {
            return Err(invalid_provenance(
                file_name,
                format!(
                    "duplicate upstream evidence tuple for {}",
                    source_file.file_name
                ),
            ));
        }
    }

    let mut sorted = lineage.upstream_files.clone();
    sorted.sort_by(|left, right| (left.kind, &left.file_name).cmp(&(right.kind, &right.file_name)));
    if sorted != lineage.upstream_files {
        return Err(invalid_provenance(
            file_name,
            "upstream_files are not in canonical kind/name order",
        ));
    }

    let kinds: BTreeSet<_> = lineage
        .upstream_files
        .iter()
        .map(|source_file| source_file.kind)
        .collect();
    let expected_kinds = [
        ResponseKind::Bars,
        ResponseKind::Reference,
        ResponseKind::Calendar,
        ResponseKind::CorporateActions,
    ]
    .into_iter()
    .collect::<BTreeSet<_>>();
    if !expected_kinds.is_subset(&kinds) {
        return Err(invalid_provenance(
            file_name,
            "upstream_files must contain all four EOD response kinds",
        ));
    }
    Ok(())
}

fn validate_calendar_lineage(
    manifest: &ManifestEntry,
    file_name: &str,
    lineage: &NormalizationLineage,
) -> Result<(), PublicationError> {
    if lineage.schema_version != KIS_CALENDAR_NORMALIZER_SCHEMA_VERSION {
        return Err(invalid_provenance(
            file_name,
            "unsupported calendar normalizer schema version",
        ));
    }
    if lineage.normalizer != KIS_CALENDAR_NORMALIZER {
        return Err(invalid_provenance(
            file_name,
            "unexpected calendar normalizer",
        ));
    }
    if lineage.upstream_provider != PROVIDER_KIS_CALENDAR || lineage.upstream_market != MARKET_KR {
        return Err(invalid_provenance(
            file_name,
            "unexpected calendar upstream scope",
        ));
    }
    if lineage.upstream_batch_id.as_uuid().is_nil()
        || deterministic_kis_calendar_normalized_batch_id(lineage.upstream_batch_id)
            != manifest.batch_id
    {
        return Err(invalid_provenance(
            file_name,
            "calendar canonical batch id does not match its upstream source",
        ));
    }
    if lineage.upstream_files.len() != 1 {
        return Err(invalid_provenance(
            file_name,
            "calendar lineage must contain exactly one upstream file",
        ));
    }
    let source_file = &lineage.upstream_files[0];
    if source_file.kind != ResponseKind::Calendar
        || source_file.file_name != "calendar-page-01.json"
    {
        return Err(invalid_provenance(
            file_name,
            "calendar lineage must identify calendar-page-01.json",
        ));
    }
    Ok(())
}

fn validate_calendar_normalized_request(
    file: &FileEntry,
    lineage: &NormalizationLineage,
) -> Result<(), PublicationError> {
    let expected_endpoint =
        format!("{KIS_CALENDAR_NORMALIZED_ENDPOINT_PREFIX}/{KIS_CALENDAR_NORMALIZER}/calendar");
    if file.request.endpoint != expected_endpoint || file.request.mode != FetchMode::Credentialed {
        return Err(invalid_provenance(
            &file.file_name,
            "unexpected calendar normalized request metadata",
        ));
    }
    if file.request.query.len() != 2
        || file.request.query[0].0 != "upstream_batch_id"
        || file.request.query[0].1 != lineage.upstream_batch_id.to_string()
        || file.request.query[1].0 != "upstream_lineage"
    {
        return Err(invalid_provenance(
            &file.file_name,
            "calendar normalized request query is not canonical",
        ));
    }
    let expected_lineage = serde_json::to_string(lineage).map_err(|error| {
        invalid_provenance(
            &file.file_name,
            format!("cannot serialize calendar lineage: {error}"),
        )
    })?;
    if file.request.query[1].1 != expected_lineage {
        return Err(invalid_provenance(
            &file.file_name,
            "calendar normalized request lineage differs from the document",
        ));
    }
    Ok(())
}

fn validate_normalized_request(
    file: &FileEntry,
    lineage: &NormalizationLineage,
) -> Result<(), PublicationError> {
    if file.request.mode != FetchMode::Credentialed {
        return Err(invalid_provenance(
            &file.file_name,
            "normalized request must be credentialed",
        ));
    }
    let expected_endpoint = format!("kis.normalized/{NORMALIZER}/{}", file.kind);
    if file.request.endpoint != expected_endpoint {
        return Err(invalid_provenance(
            &file.file_name,
            format!(
                "unexpected normalized endpoint {}, expected {expected_endpoint}",
                file.request.endpoint
            ),
        ));
    }

    let mut upstream_batch_id = None;
    let mut upstream_lineage = None;
    if file.request.query.len() != 2 {
        return Err(invalid_provenance(
            &file.file_name,
            "normalized request query must contain exactly upstream_batch_id and upstream_lineage",
        ));
    }
    for (key, value) in &file.request.query {
        match key.as_str() {
            "upstream_batch_id" if upstream_batch_id.is_none() => upstream_batch_id = Some(value),
            "upstream_lineage" if upstream_lineage.is_none() => upstream_lineage = Some(value),
            "upstream_batch_id" | "upstream_lineage" => {
                return Err(invalid_provenance(
                    &file.file_name,
                    format!("duplicate normalized query key {key}"),
                ));
            }
            _ => {
                return Err(invalid_provenance(
                    &file.file_name,
                    format!("unexpected normalized query key {key}"),
                ));
            }
        }
    }
    let expected_batch_id = lineage.upstream_batch_id.to_string();
    if upstream_batch_id != Some(&expected_batch_id) {
        return Err(invalid_provenance(
            &file.file_name,
            "upstream_batch_id query does not match document lineage",
        ));
    }
    let expected_lineage = serde_json::to_string(lineage).map_err(|error| {
        invalid_provenance(
            &file.file_name,
            format!("cannot serialize expected lineage: {error}"),
        )
    })?;
    if upstream_lineage != Some(&expected_lineage) {
        return Err(invalid_provenance(
            &file.file_name,
            "upstream_lineage query does not match document lineage",
        ));
    }
    Ok(())
}

fn calendar_evidence_for_file(
    store: &impl crate::storage::RawOriginalRead,
    manifest: &ManifestEntry,
    verified: &VerifiedRawFile<'_>,
) -> Result<CalendarEvidence, PublicationError> {
    let Some(reference) = verified.entry.copied_from.as_ref() else {
        return Ok(CalendarEvidence {
            source_batch_id: manifest.batch_id,
            content_sha256: verified.content_sha256.clone(),
            retrieved_at: manifest.retrieved_at,
        });
    };
    if reference.provider != PROVIDER_KIS_CALENDAR_NORMALIZED
        || reference.market != MARKET_KR
        || reference.file_name != "calendar.json"
        || reference.batch_id == manifest.batch_id
        || reference.retrieved_at > manifest.retrieved_at
        || reference.retrieved_at > UtcTimestamp::now()
    {
        return Err(invalid_calendar_source(
            "calendar evidence reference is outside the standalone canonical scope",
        ));
    }
    let committed = store.read_committed_manifest(PROVIDER_KIS_CALENDAR_NORMALIZED, MARKET_KR)?;
    let source = committed
        .into_iter()
        .find(|entry| entry.batch_id == reference.batch_id)
        .ok_or(PublicationError::CalendarSourceMissing {
            batch_id: reference.batch_id,
        })?;
    if source.date != manifest.date
        || source.mode != FetchMode::Credentialed
        || source.entitlement_reference != manifest.entitlement_reference
        || source.retrieved_at != reference.retrieved_at
    {
        return Err(invalid_calendar_source(
            "calendar evidence source date, mode, entitlement, or retrieval time differs",
        ));
    }
    validate_calendar_normalized_manifest(&source)?;
    let source_stored = store.read_batch_bytes(&source.provider, &source.market, &source)?;
    let source_verified = validate_file_metadata(&source.files[0], &source_stored[0])?;
    if source.files[0].copied_from.is_some()
        || source.files[0].content_hash != reference.content_hash
        || source.files[0].content_hash != verified.entry.content_hash
        || source.files[0].request != verified.entry.request
        || source.files[0].response_continuation != verified.entry.response_continuation
        || source_verified.bytes != verified.bytes
    {
        return Err(invalid_calendar_source(
            "calendar evidence source file, request metadata, or bytes differ",
        ));
    }
    let source_lineage =
        parse_normalization_lineage(&source.files[0].file_name, source_verified.bytes)?;
    validate_calendar_lineage(&source, &source.files[0].file_name, &source_lineage)?;
    validate_calendar_normalized_request(&source.files[0], &source_lineage)?;
    let wire_source = store
        .read_committed_manifest(PROVIDER_KIS_CALENDAR, MARKET_KR)?
        .into_iter()
        .find(|entry| entry.batch_id == source_lineage.upstream_batch_id)
        .ok_or(PublicationError::CalendarSourceMissing {
            batch_id: source_lineage.upstream_batch_id,
        })?;
    if wire_source.date != source.date
        || wire_source.entitlement_reference != source.entitlement_reference
        || wire_source.retrieved_at != source.retrieved_at
    {
        return Err(invalid_calendar_source(
            "standalone calendar lineage source identity differs",
        ));
    }
    let wire_stored =
        store.read_batch_bytes(&wire_source.provider, &wire_source.market, &wire_source)?;
    validate_kis_calendar_source_manifest(&wire_source, &wire_stored).map_err(|error| {
        invalid_calendar_source(format!("calendar lineage source contract failed: {error}"))
    })?;
    let wire_file = &wire_source.files[0];
    let lineage_file = &source_lineage.upstream_files[0];
    if lineage_file.kind != wire_file.kind
        || lineage_file.file_name != wire_file.file_name
        || lineage_file.content_hash != wire_file.content_hash
    {
        return Err(invalid_calendar_source(
            "standalone calendar lineage does not identify its wire source exactly",
        ));
    }
    let expected =
        normalize_kis_calendar_envelopes_with_batch_id(&wire_source, &wire_stored, source.batch_id)
            .map_err(|error| {
                invalid_calendar_source(format!("calendar derivation failed: {error}"))
            })?
            .into_iter()
            .next()
            .ok_or_else(|| invalid_calendar_source("standalone calendar derivation is empty"))?;
    if expected.bytes != source_verified.bytes
        || expected.request != source.files[0].request
        || expected.response_continuation != source.files[0].response_continuation
    {
        return Err(invalid_calendar_source(
            "standalone calendar bytes or request metadata differ from deterministic derivation",
        ));
    }
    let copied_lineage = parse_normalization_lineage(&verified.entry.file_name, verified.bytes)?;
    if copied_lineage != source_lineage {
        return Err(invalid_calendar_source(
            "copied calendar lineage differs from the standalone canonical source",
        ));
    }
    Ok(CalendarEvidence {
        source_batch_id: source.batch_id,
        content_sha256: verified.content_sha256.clone(),
        retrieved_at: source.retrieved_at,
    })
}

fn validate_normalized_provenance(
    store: &impl crate::storage::RawOriginalRead,
    manifest: &ManifestEntry,
    verified_files: &[VerifiedRawFile<'_>],
) -> Result<(), PublicationError> {
    let mut lineages = Vec::with_capacity(verified_files.len());
    for verified in verified_files {
        if verified.entry.kind == ResponseKind::Calendar && verified.entry.copied_from.is_some() {
            // This helper validates both the standalone source identity and
            // the byte-for-byte copied canonical document. Its lineage is
            // intentionally separate from the three ordinary EOD files.
            calendar_evidence_for_file(store, manifest, verified)?;
            continue;
        }
        let lineage = parse_normalization_lineage(&verified.entry.file_name, verified.bytes)?;
        validate_lineage_fields(&verified.entry.file_name, manifest, &lineage)?;
        validate_normalized_request(verified.entry, &lineage)?;
        lineages.push((verified.entry.file_name.as_str(), lineage));
    }
    let Some((first_file, first_lineage)) = lineages.first() else {
        return Err(invalid_provenance(
            "<manifest>",
            "normalized publication has no files",
        ));
    };
    for (file_name, lineage) in &lineages[1..] {
        if lineage != first_lineage {
            return Err(invalid_provenance(
                file_name,
                format!("lineage differs from canonical file {first_file}"),
            ));
        }
    }
    Ok(())
}

fn validate_file_metadata<'a>(
    entry: &'a FileEntry,
    stored_file: &'a StoredFile,
) -> Result<VerifiedRawFile<'a>, PublicationError> {
    if entry.file_name != stored_file.file_name {
        return Err(PublicationError::ReadbackFileNameMismatch {
            manifest_file_name: entry.file_name.clone(),
            read_file_name: stored_file.file_name.clone(),
        });
    }
    if entry.size_bytes > i64::MAX as u64 {
        return Err(PublicationError::SizeExceedsPostgresBigint {
            file_name: entry.file_name.clone(),
            size: entry.size_bytes,
        });
    }
    let read_size = stored_file.bytes.len() as u64;
    if entry.size_bytes != read_size {
        return Err(PublicationError::SizeMismatch {
            file_name: entry.file_name.clone(),
            manifest_size: entry.size_bytes,
            read_size,
        });
    }
    let content_sha256 = database_hash(&entry.file_name, entry.content_hash.as_str())?;
    let storage_path = stored_file
        .storage_path
        .clone()
        .into_os_string()
        .into_string()
        .map_err(|_| PublicationError::NonUtf8StoragePath {
            file_name: entry.file_name.clone(),
        })?;
    Ok(VerifiedRawFile {
        entry,
        bytes: &stored_file.bytes,
        content_sha256,
        storage_path,
    })
}

fn parse_calendar(
    file_name: &str,
    bytes: &[u8],
    content_sha256: &str,
) -> Result<ParsedCalendar, PublicationError> {
    let doc: CalendarDoc =
        serde_json::from_slice(bytes).map_err(|error| PublicationError::MalformedCalendar {
            file_name: file_name.to_owned(),
            reason: error.to_string(),
        })?;
    if doc.calendar_id.trim().is_empty() {
        return Err(PublicationError::MalformedCalendar {
            file_name: file_name.to_owned(),
            reason: "calendar_id must be nonempty".to_owned(),
        });
    }
    if doc.source.trim().is_empty() {
        return Err(PublicationError::MalformedCalendar {
            file_name: file_name.to_owned(),
            reason: "source must be nonempty".to_owned(),
        });
    }
    if doc.timezone != "Asia/Seoul" {
        return Err(PublicationError::UnsupportedCalendarTimezone {
            file_name: file_name.to_owned(),
            timezone: doc.timezone,
        });
    }
    if doc.session_times_local.open != "09:00:00" || doc.session_times_local.close != "15:30:00" {
        return Err(PublicationError::InvalidCalendarSessionTimes {
            file_name: file_name.to_owned(),
            open: doc.session_times_local.open,
            close: doc.session_times_local.close,
        });
    }

    let source_version = format!("{}:schema-{}", doc.calendar_id, doc.schema_version);
    let mut facts = Vec::with_capacity(doc.sessions.len() + doc.holidays.len());
    let mut session_dates = BTreeSet::new();
    for session in doc.sessions {
        let date = calendar_date(file_name, &session.date)?;
        verify_calendar_instant(file_name, &date, "open_utc", &session.open_utc, 9, 0)?;
        verify_calendar_instant(file_name, &date, "close_utc", &session.close_utc, 15, 30)?;
        session_dates.insert(date);
        facts.push(CalendarFact {
            exchange: "KRX".to_owned(),
            session_date: date,
            session_type: CalendarSessionType::Trading,
            timezone: "Asia/Seoul".to_owned(),
            source: doc.source.clone(),
            source_version: source_version.clone(),
            content_sha256: content_sha256.to_owned(),
        });
    }
    for holiday in doc.holidays {
        let date = calendar_date(file_name, &holiday.date)?;
        if session_dates.contains(&date) {
            return Err(PublicationError::CalendarDateBothSessionAndHoliday {
                file_name: file_name.to_owned(),
                date: date.to_iso(),
            });
        }
        facts.push(CalendarFact {
            exchange: "KRX".to_owned(),
            session_date: date,
            session_type: CalendarSessionType::Closed,
            timezone: "Asia/Seoul".to_owned(),
            source: doc.source.clone(),
            source_version: source_version.clone(),
            content_sha256: content_sha256.to_owned(),
        });
    }
    Ok(ParsedCalendar {
        source_version,
        provenance: CalendarProvenance {
            source: doc.source,
            timezone: doc.timezone,
            content_sha256: content_sha256.to_owned(),
        },
        facts,
    })
}

fn register_calendar_provenance(
    provenances: &mut BTreeMap<String, CalendarProvenance>,
    source_version: &str,
    incoming: &CalendarProvenance,
) -> Result<(), PublicationError> {
    match provenances.get(source_version) {
        Some(existing) if existing == incoming => Ok(()),
        Some(_) => Err(PublicationError::ConflictingCalendarProvenance {
            source_version: source_version.to_owned(),
        }),
        None => {
            provenances.insert(source_version.to_owned(), incoming.clone());
            Ok(())
        }
    }
}

fn calendar_date(file_name: &str, value: &str) -> Result<TradingDate, PublicationError> {
    TradingDate::parse(value).map_err(|_| PublicationError::InvalidCalendarDate {
        file_name: file_name.to_owned(),
        value: value.to_owned(),
    })
}

fn verify_calendar_instant(
    file_name: &str,
    date: &TradingDate,
    field: &str,
    value: &str,
    expected_hour: u32,
    expected_minute: u32,
) -> Result<(), PublicationError> {
    let timestamp = UtcTimestamp::parse_rfc3339(value).map_err(|_| {
        PublicationError::InvalidCalendarTimestamp {
            file_name: file_name.to_owned(),
            field: field.to_owned(),
            value: value.to_owned(),
        }
    })?;
    let seoul_offset = FixedOffset::east_opt(9 * 60 * 60).expect("valid Seoul offset");
    let expected_local = date
        .as_naive_date()
        .and_hms_opt(expected_hour, expected_minute, 0)
        .expect("contract session time is valid");
    let expected_utc = seoul_offset
        .from_local_datetime(&expected_local)
        .single()
        .expect("Asia/Seoul fixed offset has one local instant")
        .with_timezone(&Utc);
    if timestamp.as_datetime() != expected_utc {
        return Err(PublicationError::InconsistentCalendarInstant {
            file_name: file_name.to_owned(),
            date: date.to_iso(),
            field: field.to_owned(),
            value: value.to_owned(),
        });
    }
    Ok(())
}

fn insert_calendar_fact(
    facts: &mut BTreeMap<(TradingDate, String, String), CalendarFact>,
    incoming: CalendarFact,
) -> Result<(), PublicationError> {
    let key = (
        incoming.session_date,
        incoming.exchange.clone(),
        incoming.source_version.clone(),
    );
    if let Some(existing) = facts.get(&key) {
        if existing == &incoming {
            return Ok(());
        }
        return Err(PublicationError::ConflictingCalendarFact {
            exchange: incoming.exchange,
            date: incoming.session_date,
            source_version: incoming.source_version,
        });
    }
    facts.insert(key, incoming);
    Ok(())
}

fn database_hash(file_name: &str, value: &str) -> Result<String, PublicationError> {
    let Some(hex) = value.strip_prefix("sha256:") else {
        return Err(PublicationError::UnexpectedContentHash {
            file_name: file_name.to_owned(),
            value: value.to_owned(),
        });
    };
    if hex.len() != 64
        || !hex.bytes().all(|byte| byte.is_ascii_hexdigit())
        || hex != hex.to_ascii_lowercase()
    {
        return Err(PublicationError::UnexpectedContentHash {
            file_name: file_name.to_owned(),
            value: value.to_owned(),
        });
    }
    Ok(hex.to_owned())
}

fn classify_bars(
    file_name: &str,
    bytes: &[u8],
    target_date: TradingDate,
) -> Result<DataBatchKind, PublicationError> {
    let doc: BarsDoc =
        serde_json::from_slice(bytes).map_err(|error| PublicationError::MalformedBars {
            file_name: file_name.to_owned(),
            reason: error.to_string(),
        })?;
    let mut has_target_date = false;
    for row in doc.bars {
        let date = TradingDate::parse(&row.date).map_err(|_| PublicationError::InvalidBarDate {
            file_name: file_name.to_owned(),
            value: row.date,
        })?;
        has_target_date |= date == target_date;
    }
    Ok(if has_target_date {
        DataBatchKind::Eod
    } else {
        DataBatchKind::EodUnavailable
    })
}
