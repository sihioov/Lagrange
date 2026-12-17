use domain::{BatchId, TradingDate, UtcTimestamp};
use market_data::contract::{
    EOD_RESPONSE_KINDS, FetchMode, MARKET_KR, PROVIDER_KIS, PROVIDER_KIS_CALENDAR,
    PROVIDER_KIS_CALENDAR_NORMALIZED, PROVIDER_KIS_NORMALIZED, PROVIDER_KRX, ResponseKind,
};
use market_data::ingest::{
    IngestError, IngestRequest, ingest_bundle, ingest_kis_bundle,
    ingest_kis_bundle_with_calendar_source, ingest_kis_calendar_with_batch_id,
    verified_existing_kis_eod_publication_source,
};
use market_data::normalize::{
    NormalizationOutcome, NormalizeError, normalize_kis_batch, normalize_retained_kis_batch,
};
use market_data::provider::{EodProvider, ProviderError};
use market_data::providers::kis::{KisProvider, KisRead};
use market_data::publication::{CalendarPublicationBundle, PublicationBundle, PublicationError};
use market_data::storage::{ManifestEntry, RawStore, StoreError};

use crate::calendar_claim::CalendarDayLock;
use crate::sink::{
    CalendarPublicationSink, PublicationSink, PublicationState, PublishOutcome, SinkError,
};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FailureClass {
    Retryable,
    Permanent,
}

impl FailureClass {
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::Retryable => "retryable",
            Self::Permanent => "permanent",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PipelineStage {
    Ingest,
    ReadManifest,
    PublicationState,
    VerifyRaw,
    Publish,
}

#[derive(Debug)]
pub enum PipelineError {
    Ingest {
        source: IngestError,
    },
    Manifest {
        source: StoreError,
    },
    Normalize {
        batch_id: BatchId,
        source: Box<NormalizeError>,
    },
    InvalidRecoveryCursor {
        cursor: BatchId,
    },
    InvalidRecoverySnapshotBoundary {
        batch_id: BatchId,
    },
    InvalidRecoverySnapshotPosition,
    InvalidRecoveryPageSize,
    Publication {
        batch_id: BatchId,
        source: PublicationError,
    },
    Sink {
        batch_id: BatchId,
        stage: PipelineStage,
        source: SinkError,
    },
    PartialPublication {
        batch_id: BatchId,
    },
    UnexpectedPublishOutcome {
        batch_id: BatchId,
        state: PublicationState,
        outcome: PublishOutcome,
    },
}

impl PipelineError {
    pub fn batch_id(&self) -> Option<BatchId> {
        match self {
            Self::Ingest { source } => source.batch_id(),
            Self::Manifest { .. }
            | Self::InvalidRecoveryCursor { .. }
            | Self::InvalidRecoverySnapshotBoundary { .. }
            | Self::InvalidRecoverySnapshotPosition
            | Self::InvalidRecoveryPageSize => None,
            Self::Normalize { batch_id, .. }
            | Self::Publication { batch_id, .. }
            | Self::Sink { batch_id, .. }
            | Self::PartialPublication { batch_id }
            | Self::UnexpectedPublishOutcome { batch_id, .. } => Some(*batch_id),
        }
    }

    /// A bounded, provider-safe description of which typed failure occurred.
    ///
    /// The worker collapses every `PipelineError` into one `PIPELINE_FAILED`
    /// code and the fixed message "research pipeline failed", so an operator
    /// reading a failed run cannot tell a publication-state conflict from a
    /// normalization failure. Diagnosing one such failure previously required
    /// copying the Raw store out of the protected volume and rebuilding the
    /// crate with ad-hoc prints.
    ///
    /// Every component here is either a fixed variant name or a string this
    /// repository itself formatted; no provider response body, header, or
    /// broker message can reach it, so exposing it does not widen the KIS
    /// read-only boundary.
    pub fn diagnostic_detail(&self) -> String {
        match self {
            // IngestError can quote provider transport text, so name the
            // variant without its payload.
            Self::Ingest { .. } => "Ingest".to_owned(),
            Self::Manifest { .. } => "Manifest".to_owned(),
            Self::Normalize { .. } => "Normalize".to_owned(),
            Self::InvalidRecoveryCursor { .. } => "InvalidRecoveryCursor".to_owned(),
            Self::InvalidRecoverySnapshotBoundary { .. } => {
                "InvalidRecoverySnapshotBoundary".to_owned()
            }
            Self::InvalidRecoverySnapshotPosition => "InvalidRecoverySnapshotPosition".to_owned(),
            Self::InvalidRecoveryPageSize => "InvalidRecoveryPageSize".to_owned(),
            Self::Publication { source, .. } => {
                format!("Publication({})", publication_error_variant(source))
            }
            Self::Sink { stage, source, .. } => {
                format!("Sink(stage={stage:?}, {})", sink_error_detail(source))
            }
            Self::PartialPublication { .. } => "PartialPublication".to_owned(),
            Self::UnexpectedPublishOutcome { state, outcome, .. } => {
                format!("UnexpectedPublishOutcome(state={state:?}, outcome={outcome:?})")
            }
        }
    }

    pub const fn stage(&self) -> PipelineStage {
        match self {
            Self::Ingest { .. } => PipelineStage::Ingest,
            Self::Manifest { .. }
            | Self::InvalidRecoveryCursor { .. }
            | Self::InvalidRecoverySnapshotBoundary { .. }
            | Self::InvalidRecoverySnapshotPosition
            | Self::InvalidRecoveryPageSize => PipelineStage::ReadManifest,
            // Normalization verifies immutable Raw before publication.  Keep
            // the existing public stage vocabulary stable; the typed
            // `PipelineError::Normalize` variant carries the distinct stage
            // and source without forcing worker/main exhaustive matches to
            // change in this recovery slice.
            Self::Normalize { .. } => PipelineStage::VerifyRaw,
            Self::Publication { .. } => PipelineStage::VerifyRaw,
            Self::Sink { stage, .. } => *stage,
            Self::PartialPublication { .. } => PipelineStage::PublicationState,
            Self::UnexpectedPublishOutcome { .. } => PipelineStage::Publish,
        }
    }

    pub fn failure_class(&self) -> FailureClass {
        let retryable = match self {
            Self::Ingest { source } => ingest_error_is_retryable(source),
            Self::Manifest { source } => store_failure_class(source) == FailureClass::Retryable,
            Self::Normalize { source, .. } => {
                normalize_failure_class(source) == FailureClass::Retryable
            }
            Self::InvalidRecoveryCursor { .. }
            | Self::InvalidRecoverySnapshotBoundary { .. }
            | Self::InvalidRecoverySnapshotPosition
            | Self::InvalidRecoveryPageSize => false,
            Self::Publication { source, .. } => publication_error_is_retryable(source),
            Self::Sink { source, .. } => source.is_retryable(),
            Self::PartialPublication { .. } => false,
            Self::UnexpectedPublishOutcome { .. } => false,
        };
        if retryable {
            FailureClass::Retryable
        } else {
            FailureClass::Permanent
        }
    }

    pub fn is_retryable(&self) -> bool {
        self.failure_class() == FailureClass::Retryable
    }
}

impl std::fmt::Display for PipelineError {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Ingest { source } => write!(formatter, "{source}"),
            Self::Manifest { source } => write!(formatter, "read Raw manifest failed: {source}"),
            Self::Normalize { batch_id, source } => {
                write!(formatter, "normalize KIS batch {batch_id} failed: {source}")
            }
            Self::InvalidRecoveryCursor { cursor } => {
                write!(
                    formatter,
                    "recovery cursor {cursor} is not in the canonical Raw manifest"
                )
            }
            Self::InvalidRecoverySnapshotBoundary { batch_id } => write!(
                formatter,
                "recovery snapshot boundary {batch_id} is not in the canonical Raw manifest"
            ),
            Self::InvalidRecoverySnapshotPosition => {
                formatter.write_str("recovery cursor requires an immutable snapshot high-water")
            }
            Self::InvalidRecoveryPageSize => {
                formatter.write_str("recovery page size must be positive")
            }
            Self::Publication { batch_id, source } => {
                write!(formatter, "verify Raw batch {batch_id} failed: {source}")
            }
            Self::Sink {
                batch_id,
                stage,
                source,
            } => write!(
                formatter,
                "publication stage {stage:?} failed for batch {batch_id}: {source}"
            ),
            Self::PartialPublication { batch_id } => {
                write!(
                    formatter,
                    "publication state is partial for batch {batch_id}"
                )
            }
            Self::UnexpectedPublishOutcome {
                batch_id,
                state,
                outcome,
            } => write!(
                formatter,
                "publication state {state:?} returned unexpected outcome {outcome:?} for batch {batch_id}"
            ),
        }
    }
}

impl std::error::Error for PipelineError {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            Self::Ingest { source } => Some(source),
            Self::Manifest { source } => Some(source),
            Self::Normalize { source, .. } => Some(source.as_ref()),
            Self::InvalidRecoveryCursor { .. }
            | Self::InvalidRecoverySnapshotBoundary { .. }
            | Self::InvalidRecoverySnapshotPosition
            | Self::InvalidRecoveryPageSize => None,
            Self::Publication { source, .. } => Some(source),
            Self::Sink { source, .. } => Some(source),
            Self::PartialPublication { .. } => None,
            Self::UnexpectedPublishOutcome { .. } => None,
        }
    }
}

pub fn provider_failure_class(error: &ProviderError) -> FailureClass {
    match error {
        ProviderError::EndpointTimeout { .. } | ProviderError::Io { .. } => FailureClass::Retryable,
        ProviderError::Remote { retryable, .. } => {
            if *retryable {
                FailureClass::Retryable
            } else {
                FailureClass::Permanent
            }
        }
        ProviderError::CredentialsUnavailable { .. }
        | ProviderError::UnsafeFileName { .. }
        | ProviderError::UnsupportedKind(_)
        | ProviderError::InvalidConfiguration { .. }
        | ProviderError::RecordedBundleMissing { .. }
        | ProviderError::RecordedBundleIo { .. }
        | ProviderError::RecordedBundleParse { .. }
        | ProviderError::RecordedBundleInvalid { .. } => FailureClass::Permanent,
    }
}

pub fn store_failure_class(error: &StoreError) -> FailureClass {
    match error {
        StoreError::Io { .. } => FailureClass::Retryable,
        // Cleanup I/O is secondary: callers act on the original operation's class.
        StoreError::CleanupFailed { original, .. } => store_failure_class(original),
        StoreError::IndeterminateBatchCommit { source, .. } => store_failure_class(source),
        StoreError::FileExists { .. }
        | StoreError::UnsafeFileName { .. }
        | StoreError::UnsafeScope { .. }
        | StoreError::ScopeMismatch { .. }
        | StoreError::UnsafePath { .. }
        | StoreError::ContentHashMismatch { .. }
        | StoreError::CorruptManifest { .. }
        | StoreError::CorruptBatchMetadata { .. }
        | StoreError::InvalidBatchMetadata { .. }
        | StoreError::MissingEvidence { .. }
        | StoreError::Serialization { .. }
        | StoreError::ManifestConflict { .. }
        | StoreError::InvalidCommittedManifestReadLimits { .. }
        | StoreError::CommittedManifestReadLimitOverflow
        | StoreError::CommittedManifestReadAllocationFailed { .. }
        | StoreError::CommittedManifestReadByteCountOverflow
        | StoreError::CommittedManifestReadLineCountOverflow
        | StoreError::CommittedManifestReadRecordCountOverflow
        | StoreError::CommittedManifestByteLimitExceeded { .. }
        | StoreError::CommittedManifestRecordLimitExceeded { .. }
        | StoreError::CommittedManifestRecordScopeMismatch { .. }
        | StoreError::InvalidCommittedManifestRecord { .. }
        | StoreError::CommittedManifestRecordConflict { .. } => FailureClass::Permanent,
    }
}

/// Classifies a normalization failure at the pipeline boundary.
///
/// Normalization is deterministic, so schema, scope, evidence, and canonical
/// shape errors stop recovery permanently.  Filesystem failures remain
/// retryable, including a deterministic batch-directory collision: another
/// normalizer may have made the immutable batch visible but not yet appended
/// its manifest line.  The normalizer itself performs the bounded convergence
/// read before returning that collision.
pub fn normalize_failure_class(error: &NormalizeError) -> FailureClass {
    match error {
        NormalizeError::Store(source) => normalize_store_failure_class(source),
        NormalizeError::UnsupportedScope { .. }
        | NormalizeError::UnsupportedMode
        | NormalizeError::InvalidCalendarSource { .. }
        | NormalizeError::CalendarSourceManifestConflict { .. }
        | NormalizeError::ExistingBatchConflict { .. }
        | NormalizeError::EvidenceCountMismatch { .. }
        | NormalizeError::EvidenceMissing { .. }
        | NormalizeError::EvidenceUnexpected { .. }
        | NormalizeError::EvidenceHashMismatch { .. }
        | NormalizeError::EvidenceSizeMismatch { .. }
        | NormalizeError::MissingKind { .. }
        | NormalizeError::UnexpectedEndpoint { .. }
        | NormalizeError::Malformed { .. }
        | NormalizeError::MissingField { .. }
        | NormalizeError::InvalidField { .. }
        | NormalizeError::DuplicateRow { .. }
        | NormalizeError::ConflictingRow { .. }
        | NormalizeError::UnsupportedAction { .. }
        | NormalizeError::CanonicalValidation { .. }
        | NormalizeError::Serialization { .. }
        | NormalizeError::MissingTargetObservation { .. }
        | NormalizeError::TargetBarCoverage { .. } => FailureClass::Permanent,
    }
}

fn normalize_store_failure_class(error: &StoreError) -> FailureClass {
    match error {
        StoreError::Io { .. } | StoreError::FileExists { .. } => FailureClass::Retryable,
        StoreError::CleanupFailed { original, .. }
        | StoreError::IndeterminateBatchCommit {
            source: original, ..
        } => normalize_store_failure_class(original),
        StoreError::UnsafeFileName { .. }
        | StoreError::UnsafeScope { .. }
        | StoreError::ScopeMismatch { .. }
        | StoreError::UnsafePath { .. }
        | StoreError::ContentHashMismatch { .. }
        | StoreError::CorruptManifest { .. }
        | StoreError::CorruptBatchMetadata { .. }
        | StoreError::InvalidBatchMetadata { .. }
        | StoreError::MissingEvidence { .. }
        | StoreError::Serialization { .. }
        | StoreError::ManifestConflict { .. }
        | StoreError::InvalidCommittedManifestReadLimits { .. }
        | StoreError::CommittedManifestReadLimitOverflow
        | StoreError::CommittedManifestReadAllocationFailed { .. }
        | StoreError::CommittedManifestReadByteCountOverflow
        | StoreError::CommittedManifestReadLineCountOverflow
        | StoreError::CommittedManifestReadRecordCountOverflow
        | StoreError::CommittedManifestByteLimitExceeded { .. }
        | StoreError::CommittedManifestRecordLimitExceeded { .. }
        | StoreError::CommittedManifestRecordScopeMismatch { .. }
        | StoreError::InvalidCommittedManifestRecord { .. }
        | StoreError::CommittedManifestRecordConflict { .. } => FailureClass::Permanent,
    }
}

fn ingest_error_is_retryable(error: &IngestError) -> bool {
    match error {
        IngestError::Provider(source) => provider_failure_class(source) == FailureClass::Retryable,
        IngestError::Store(source) => store_failure_class(source) == FailureClass::Retryable,
        IngestError::Readback { source, .. } => {
            store_failure_class(source) == FailureClass::Retryable
        }
        IngestError::MalformedResponse { .. } | IngestError::ResponseShape { .. } => false,
    }
}

fn publication_error_is_retryable(error: &PublicationError) -> bool {
    match error {
        PublicationError::Store(source) => store_failure_class(source) == FailureClass::Retryable,
        PublicationError::UnsupportedManifestScope { .. }
        | PublicationError::UnsupportedManifestMode { .. }
        | PublicationError::NonCanonicalCalendarManifest { .. }
        | PublicationError::CalendarSourceMissing { .. }
        | PublicationError::InvalidCalendarSource { .. }
        | PublicationError::NonCanonicalNormalizedManifest { .. }
        | PublicationError::InvalidCanonicalFile { .. }
        | PublicationError::InvalidCanonicalProvenance { .. }
        | PublicationError::SizeMismatch { .. }
        | PublicationError::SizeExceedsPostgresBigint { .. }
        | PublicationError::UnexpectedContentHash { .. }
        | PublicationError::NonUtf8StoragePath { .. }
        | PublicationError::ReadbackFileCountMismatch { .. }
        | PublicationError::ReadbackFileNameMismatch { .. }
        | PublicationError::MalformedBars { .. }
        | PublicationError::InvalidBarDate { .. }
        | PublicationError::MalformedCalendar { .. }
        | PublicationError::UnsupportedCalendarTimezone { .. }
        | PublicationError::InvalidCalendarSessionTimes { .. }
        | PublicationError::InvalidCalendarDate { .. }
        | PublicationError::InvalidCalendarTimestamp { .. }
        | PublicationError::InconsistentCalendarInstant { .. }
        | PublicationError::CalendarDateBothSessionAndHoliday { .. }
        | PublicationError::ConflictingCalendarFact { .. }
        | PublicationError::ConflictingCalendarProvenance { .. } => false,
    }
}

/// The only immutable Raw scopes that are eligible for publication recovery.
///
/// Wire KIS (`kis/kr`) deliberately has no variant: it must be normalized into
/// [`Self::KisNormalized`] before it can reach `PublicationBundle` or a sink.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum RecoveryScope {
    Krx,
    KisNormalized,
}

impl RecoveryScope {
    pub const fn provider(self) -> &'static str {
        match self {
            Self::Krx => PROVIDER_KRX,
            Self::KisNormalized => PROVIDER_KIS_NORMALIZED,
        }
    }

    pub const fn market(self) -> &'static str {
        MARKET_KR
    }

    pub const fn is_kis_normalized(self) -> bool {
        matches!(self, Self::KisNormalized)
    }
}

/// Result of reconciling every durable KIS wire source and normalizing each
/// EOD bundle. Corporate-action-only evidence remains in its immutable source
/// scope and is intentionally absent from this price-publication report.
///
/// Entries are returned in the same append order as
/// `read_reconciled_manifest(PROVIDER_KIS, MARKET_KR)`.  A repeated call
/// returns the same deterministic normalized entries; it never re-fetches or
/// removes the wire batches.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct KisNormalizationRecoveryReport {
    pub outcomes: Vec<NormalizationOutcome>,
}

impl KisNormalizationRecoveryReport {
    pub fn entries(&self) -> impl ExactSizeIterator<Item = &ManifestEntry> {
        self.outcomes.iter().map(|outcome| &outcome.entry)
    }

    pub fn normalized_batch_ids(&self) -> impl ExactSizeIterator<Item = BatchId> + '_ {
        self.outcomes.iter().map(|outcome| outcome.entry.batch_id)
    }
}

/// Reconciles durable KIS wire batches and deterministically materializes the
/// eligible EOD bundles' canonical `kis-normalized/kr` counterparts.
pub fn recover_kis_normalization(
    store: &RawStore,
) -> Result<KisNormalizationRecoveryReport, PipelineError> {
    let sources = store
        .read_reconciled_manifest(PROVIDER_KIS, MARKET_KR)
        .map_err(|source| PipelineError::Manifest { source })?;
    let mut outcomes = Vec::with_capacity(sources.len());
    for source in sources {
        // Historical KSD evidence is stored under the same immutable KIS Raw
        // scope, but it is not an EOD bundle and must never be projected onto
        // the provider-neutral price surface. Keep mixed or empty batches on
        // the fail-closed normalizer path; only a non-empty batch consisting
        // exclusively of typed corporate-action responses is evidence-only.
        if !source.files.is_empty()
            && source
                .files
                .iter()
                .all(|file| file.kind == market_data::contract::ResponseKind::CorporateActions)
        {
            continue;
        }
        let source_batch_id = source.batch_id;
        let outcome =
            normalize_kis_batch(store, &source).map_err(|source| PipelineError::Normalize {
                batch_id: source_batch_id,
                source: Box::new(source),
            })?;
        outcomes.push(outcome);
    }
    Ok(KisNormalizationRecoveryReport { outcomes })
}

/// Replays only the normalized KIS entries for one target date.
///
/// The process worker already drains the full normalized scope through its
/// bounded recovery child.  An ingest retry still needs to repair a crash
/// after normalization and before publication, so it may replay the durable
/// target-date entries here without walking unrelated backlog.  Entries stay
/// in the append order returned by [`recover_kis_normalization`].
pub async fn recover_unpublished_normalized_for_date<S>(
    store: &RawStore,
    sink: &S,
    normalized: &KisNormalizationRecoveryReport,
    target_date: TradingDate,
) -> Result<RecoveryReport, PipelineError>
where
    S: PublicationSink + CalendarPublicationSink + ?Sized,
{
    let mut report = RecoveryReport::default();
    for outcome in normalized
        .outcomes
        .iter()
        .filter(|outcome| outcome.entry.date == target_date)
    {
        let manifest = &outcome.entry;
        let batch_id = manifest.batch_id;
        let state =
            sink.publication_state(batch_id)
                .await
                .map_err(|source| PipelineError::Sink {
                    batch_id,
                    stage: PipelineStage::PublicationState,
                    source,
                })?;
        match state {
            PublicationState::Missing => {
                let bundle = PublicationBundle::from_raw(store, manifest)
                    .map_err(|source| PipelineError::Publication { batch_id, source })?;
                publish_copied_calendar_if_present(store, manifest, sink).await?;
                publish_kis_eod_bundle(sink, &bundle).await?;
                report.recovered.push(batch_id);
            }
            PublicationState::Complete => {
                let bundle = PublicationBundle::from_raw(store, manifest)
                    .map_err(|source| PipelineError::Publication { batch_id, source })?;
                publish_copied_calendar_if_present(store, manifest, sink).await?;
                let outcome = publish_kis_eod_bundle(sink, &bundle).await?;
                if outcome != PublishOutcome::AlreadyPublished {
                    return Err(PipelineError::UnexpectedPublishOutcome {
                        batch_id,
                        state,
                        outcome,
                    });
                }
                report.skipped.push(batch_id);
            }
            PublicationState::Partial => {
                return Err(PipelineError::PartialPublication { batch_id });
            }
        }
    }
    Ok(report)
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RunOutcome {
    pub manifest: ManifestEntry,
    pub published: PublishOutcome,
}

#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct RecoveryReport {
    pub recovered: Vec<BatchId>,
    pub skipped: Vec<BatchId>,
}

/// Stable position within an append-order Raw manifest snapshot. `snapshot_after`
/// excludes the prefix consumed by earlier snapshots; `snapshot_high_water`
/// freezes this snapshot; and `cursor` resumes its canonical sorted page.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub struct RecoveryPosition {
    pub snapshot_after: Option<BatchId>,
    pub snapshot_high_water: Option<BatchId>,
    pub cursor: Option<BatchId>,
}

/// A bounded authoritative replay page. The high-water fixes the append-order
/// snapshot and the cursor is the last exact batch whose outcome was emitted.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct RecoveryPage {
    pub snapshot_high_water: Option<BatchId>,
    pub cursor: Option<BatchId>,
    pub has_more: bool,
}

/// Conservative bound for one contained recovery helper invocation.
pub const RECOVERY_PAGE_SIZE: usize = 16;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RecoveryBatchOutcome {
    Recovered {
        batch_id: BatchId,
        date: TradingDate,
    },
    Skipped {
        batch_id: BatchId,
        date: TradingDate,
    },
}

impl RecoveryBatchOutcome {
    pub const fn batch_id(self) -> BatchId {
        match self {
            Self::Recovered { batch_id, .. } | Self::Skipped { batch_id, .. } => batch_id,
        }
    }

    pub const fn date(self) -> TradingDate {
        match self {
            Self::Recovered { date, .. } | Self::Skipped { date, .. } => date,
        }
    }
}

#[derive(Debug)]
pub enum RecoveryError<E> {
    Pipeline(PipelineError),
    Observer { batch_id: BatchId, source: E },
}

pub async fn ingest_and_publish(
    store: &RawStore,
    provider: &dyn EodProvider,
    request: &IngestRequest,
    entitlement_reference: Option<&str>,
    sink: &dyn PublicationSink,
) -> Result<RunOutcome, PipelineError> {
    let ingested = ingest_bundle(store, provider, request, entitlement_reference)
        .map_err(|source| PipelineError::Ingest { source })?;
    let manifest = ingested.entry;
    let batch_id = manifest.batch_id;
    let bundle = PublicationBundle::from_raw(store, &manifest)
        .map_err(|source| PipelineError::Publication { batch_id, source })?;
    let published = sink
        .publish(&bundle)
        .await
        .map_err(|source| PipelineError::Sink {
            batch_id,
            stage: PipelineStage::Publish,
            source,
        })?;
    Ok(RunOutcome {
        manifest,
        published,
    })
}

/// Fetches one credentialed KIS delivery, durably commits its wire responses,
/// materializes the deterministic canonical batch, and publishes only that
/// canonical scope.
///
/// The wire `kis/kr` batch is always committed by `ingest_kis_bundle` before
/// normalization or publication begins.  The `Normalize` error keeps the
/// source batch id so a retry can reconcile the exact durable wire evidence;
/// publication and sink errors use the canonical batch id that downstream
/// idempotency keys on.
pub async fn ingest_normalize_publish_kis<R: KisRead, S>(
    store: &RawStore,
    provider: &KisProvider<R>,
    request: &IngestRequest,
    entitlement_reference: Option<&str>,
    sink: &S,
) -> Result<RunOutcome, PipelineError>
where
    S: PublicationSink + CalendarPublicationSink + ?Sized,
{
    ingest_normalize_publish_kis_with_calendar_source(
        store,
        provider,
        request,
        entitlement_reference,
        sink,
        None,
    )
    .await
}

/// Historical range compatibility seam. A bounded backfill may opt into the
/// provider's reviewed one-response `chk-holiday` snapshot contract so the
/// original request budget is preserved across covered target dates. Current
/// day acquisition must use [`ensure_kis_calendar_source`] instead; this seam
/// is kept as an explicitly named compatibility seam so a production caller
/// cannot accidentally treat it as the normal daily path.
pub async fn ingest_normalize_publish_kis_historical_range<R: KisRead, S>(
    store: &RawStore,
    provider: &KisProvider<R>,
    request: &IngestRequest,
    entitlement_reference: Option<&str>,
    sink: &S,
) -> Result<RunOutcome, PipelineError>
where
    S: PublicationSink + CalendarPublicationSink + ?Sized,
{
    ingest_normalize_publish_kis(store, provider, request, entitlement_reference, sink).await
}

/// Ensures the target date has one durable dedicated calendar source. The
/// caller holds the same day lock used by the standalone bootstrap, so an
/// EOD-first attempt and a bootstrap-first attempt cannot consume two broker
/// calendar allowances. `None` means a complete historical EOD source is
/// being recovered without inventing a new calendar claim.
pub async fn ensure_kis_calendar_source<R: KisRead>(
    store: &RawStore,
    provider: &KisProvider<R>,
    request: &IngestRequest,
    entitlement_reference: Option<&str>,
) -> Result<Option<ManifestEntry>, PipelineError> {
    if request.market != MARKET_KR {
        return Err(PipelineError::Ingest {
            source: IngestError::ResponseShape {
                detail: "KIS calendar source requires market kr".to_owned(),
            },
        });
    }
    let guard =
        CalendarDayLock::acquire(&store.root().join("raw"), request.date).map_err(|_| {
            PipelineError::Ingest {
                source: IngestError::ResponseShape {
                    detail: "KIS_CALENDAR_ATTEMPT_STATE_INVALID_OR_BUSY".to_owned(),
                },
            }
        })?;
    ensure_kis_calendar_source_locked(store, provider, request, entitlement_reference, &guard).await
}

/// The Raw-only EOD command retains this same guard through source capture, so
/// a calendar bootstrap or another source command cannot race its reuse check.
pub(crate) async fn ensure_kis_calendar_source_locked<R: KisRead>(
    store: &RawStore,
    provider: &KisProvider<R>,
    request: &IngestRequest,
    entitlement_reference: Option<&str>,
    guard: &CalendarDayLock,
) -> Result<Option<ManifestEntry>, PipelineError> {
    let claim = guard.existing().map_err(|_| PipelineError::Ingest {
        source: IngestError::ResponseShape {
            detail: "KIS_CALENDAR_ATTEMPT_STATE_INVALID_OR_BUSY".to_owned(),
        },
    })?;
    let calendar_entries = store
        .read_reconciled_manifest(PROVIDER_KIS_CALENDAR, MARKET_KR)
        .map_err(|source| PipelineError::Manifest { source })?;
    let target_sources: Vec<_> = calendar_entries
        .into_iter()
        .filter(|entry| entry.date == request.date)
        .collect();
    if target_sources.len() > 1 {
        return Err(PipelineError::Ingest {
            source: IngestError::ResponseShape {
                detail: "multiple committed KIS calendar sources exist for the target date"
                    .to_owned(),
            },
        });
    }
    if let Some(source) = target_sources.into_iter().next() {
        if claim.is_some_and(|claimed| claimed != source.batch_id) {
            return Err(PipelineError::Ingest {
                source: IngestError::ResponseShape {
                    detail: "KIS_CALENDAR_ATTEMPT_ID_CONFLICT".to_owned(),
                },
            });
        }
        if source.mode != FetchMode::Credentialed
            || source.entitlement_reference.as_deref() != entitlement_reference
            || source.retrieved_at > request.now
            || source.retrieved_at > UtcTimestamp::now()
            || source.files.len() != 1
            || source.files[0].kind != ResponseKind::Calendar
            || source.files[0].copied_from.is_some()
        {
            return Err(PipelineError::Ingest {
                source: IngestError::ResponseShape {
                    detail: "KIS_CALENDAR_SOURCE_IDENTITY_INVALID".to_owned(),
                },
            });
        }
        return Ok(Some(source));
    }
    if claim.is_some() {
        return Err(PipelineError::Ingest {
            source: IngestError::ResponseShape {
                detail: "KIS_CALENDAR_SOURCE_INDETERMINATE".to_owned(),
            },
        });
    }

    // A complete committed EOD batch is a narrow historical recovery path;
    // let ingest_kis_bundle reuse it without creating a second calendar claim.
    let legacy = store
        .read_reconciled_manifest(PROVIDER_KIS, MARKET_KR)
        .map_err(|source| PipelineError::Manifest { source })?
        .into_iter()
        .filter(|entry| {
            entry.date == request.date
                && entry.mode == FetchMode::Credentialed
                && entry.entitlement_reference.as_deref() == entitlement_reference
                && entry.retrieved_at <= request.now
                && entry.retrieved_at <= UtcTimestamp::now()
                && entry.files.len() >= EOD_RESPONSE_KINDS.len()
                && EOD_RESPONSE_KINDS
                    .iter()
                    .all(|kind| entry.files.iter().any(|file| file.kind == *kind))
                && entry
                    .files
                    .iter()
                    .filter(|file| file.kind == ResponseKind::Calendar)
                    .count()
                    == 1
        })
        .collect::<Vec<_>>();
    if legacy.len() > 1 {
        return Err(PipelineError::Ingest {
            source: IngestError::ResponseShape {
                detail: "multiple committed KIS EOD sources exist for the target date".to_owned(),
            },
        });
    }
    if legacy.len() == 1 {
        return Ok(None);
    }

    let source_batch_id = BatchId::generate();
    guard
        .consume(source_batch_id)
        .map_err(|_| PipelineError::Ingest {
            source: IngestError::ResponseShape {
                detail: "KIS_CALENDAR_ATTEMPT_STATE_INVALID_OR_BUSY".to_owned(),
            },
        })?;
    let captured = ingest_kis_calendar_with_batch_id(
        store,
        provider,
        request,
        entitlement_reference,
        source_batch_id,
    )
    .await
    .map_err(|source| PipelineError::Ingest { source })?;
    Ok(Some(captured.entry))
}

pub async fn ingest_normalize_publish_kis_with_calendar_source<R: KisRead, S>(
    store: &RawStore,
    provider: &KisProvider<R>,
    request: &IngestRequest,
    entitlement_reference: Option<&str>,
    sink: &S,
    calendar_source: Option<&ManifestEntry>,
) -> Result<RunOutcome, PipelineError>
where
    S: PublicationSink + CalendarPublicationSink + ?Sized,
{
    let ingested = match calendar_source {
        Some(source) => {
            ingest_kis_bundle_with_calendar_source(
                store,
                provider,
                request,
                entitlement_reference,
                source,
            )
            .await
        }
        None => ingest_kis_bundle(store, provider, request, entitlement_reference).await,
    }
    .map_err(|source| PipelineError::Ingest { source })?;
    normalize_and_publish_kis_eod(store, &ingested.entry, sink).await
}

/// Publish canonical files for one retained trading day. Cumulative Curated
/// recovery is a separate operation with its own history requirements.
pub async fn publish_retained_kis_eod<S>(
    store: &RawStore,
    request: &IngestRequest,
    entitlement: &str,
    sink: &S,
) -> Result<RunOutcome, PipelineError>
where
    S: PublicationSink + CalendarPublicationSink + ?Sized,
{
    let source = verified_existing_kis_eod_publication_source(store, request, entitlement)
        .map_err(|source| PipelineError::Ingest { source })?
        .ok_or_else(|| PipelineError::Ingest {
            source: IngestError::ResponseShape {
                detail: "EOD_RAW_SOURCE_MISSING".to_owned(),
            },
        })?;
    let batch_id = source.entry().batch_id;
    let normalized =
        normalize_retained_kis_batch(source).map_err(|source| PipelineError::Normalize {
            batch_id,
            source: Box::new(source),
        })?;
    let batch_id = normalized.entry().batch_id;
    let bundle = PublicationBundle::from_retained_kis_eod(&normalized)
        .map_err(|source| PipelineError::Publication { batch_id, source })?;
    let calendar_bundle = CalendarPublicationBundle::from_retained_kis_calendar(&normalized)
        .map_err(|source| PipelineError::Publication {
            batch_id: normalized
                .calendar_entry()
                .map_or(batch_id, |entry| entry.batch_id),
            source,
        })?;
    if let Some(calendar_bundle) = calendar_bundle.as_ref() {
        publish_kis_calendar_bundle(sink, calendar_bundle).await?;
    }
    let published = publish_kis_eod_bundle(sink, &bundle).await?;
    Ok(RunOutcome {
        manifest: normalized.into_entry(),
        published,
    })
}

async fn normalize_and_publish_kis_eod<S>(
    store: &RawStore,
    source: &ManifestEntry,
    sink: &S,
) -> Result<RunOutcome, PipelineError>
where
    S: PublicationSink + CalendarPublicationSink + ?Sized,
{
    let source_batch_id = source.batch_id;
    let normalized =
        normalize_kis_batch(store, source).map_err(|source| PipelineError::Normalize {
            batch_id: source_batch_id,
            source: Box::new(source),
        })?;
    let manifest = normalized.entry;
    let batch_id = manifest.batch_id;
    let bundle = PublicationBundle::from_raw(store, &manifest)
        .map_err(|source| PipelineError::Publication { batch_id, source })?;
    publish_copied_calendar_if_present(store, &manifest, sink).await?;
    let published = publish_kis_eod_bundle(sink, &bundle).await?;
    Ok(RunOutcome {
        manifest,
        published,
    })
}

async fn publish_copied_calendar_if_present<S>(
    store: &RawStore,
    manifest: &ManifestEntry,
    sink: &S,
) -> Result<(), PipelineError>
where
    S: CalendarPublicationSink + ?Sized,
{
    let calendar_bundle = copied_calendar_publication_bundle(store, manifest)?;
    if let Some(calendar_bundle) = calendar_bundle.as_ref() {
        publish_kis_calendar_bundle(sink, calendar_bundle).await?;
    }
    Ok(())
}

fn copied_calendar_publication_bundle(
    store: &RawStore,
    manifest: &ManifestEntry,
) -> Result<Option<CalendarPublicationBundle>, PipelineError> {
    let Some(reference) = manifest
        .files
        .iter()
        .find(|file| file.kind == ResponseKind::Calendar)
        .and_then(|file| file.copied_from.as_ref())
    else {
        return Ok(None);
    };
    let batch_id = reference.batch_id;
    if reference.provider != PROVIDER_KIS_CALENDAR_NORMALIZED
        || reference.market != MARKET_KR
        || reference.file_name != "calendar.json"
    {
        return Err(PipelineError::Publication {
            batch_id: manifest.batch_id,
            source: PublicationError::InvalidCalendarSource {
                reason: "calendar evidence reference is outside the standalone canonical scope"
                    .to_owned(),
            },
        });
    }
    let committed = store
        .read_committed_manifest(PROVIDER_KIS_CALENDAR_NORMALIZED, MARKET_KR)
        .map_err(|source| PipelineError::Publication {
            batch_id,
            source: PublicationError::Store(source),
        })?;
    let calendar_manifest = committed
        .into_iter()
        .find(|entry| entry.batch_id == batch_id)
        .ok_or(PipelineError::Publication {
            batch_id,
            source: PublicationError::CalendarSourceMissing { batch_id },
        })?;
    CalendarPublicationBundle::from_raw(store, &calendar_manifest)
        .map(Some)
        .map_err(|source| PipelineError::Publication { batch_id, source })
}

async fn publish_kis_calendar_bundle<S>(
    sink: &S,
    bundle: &CalendarPublicationBundle,
) -> Result<PublishOutcome, PipelineError>
where
    S: CalendarPublicationSink + ?Sized,
{
    sink.publish_calendar(bundle)
        .await
        .map_err(|source| PipelineError::Sink {
            batch_id: bundle.source_batch_id(),
            stage: PipelineStage::Publish,
            source,
        })
}

async fn publish_kis_eod_bundle<S>(
    sink: &S,
    bundle: &PublicationBundle,
) -> Result<PublishOutcome, PipelineError>
where
    S: PublicationSink + ?Sized,
{
    sink.publish(bundle)
        .await
        .map_err(|source| PipelineError::Sink {
            batch_id: bundle.source_batch_id,
            stage: PipelineStage::Publish,
            source,
        })
}

pub async fn recover_unpublished<S>(
    store: &RawStore,
    sink: &S,
) -> Result<RecoveryReport, PipelineError>
where
    S: PublicationSink + CalendarPublicationSink + ?Sized,
{
    let mut report = RecoveryReport::default();
    let result = recover_unpublished_with(store, sink, |outcome| {
        match outcome {
            RecoveryBatchOutcome::Recovered { batch_id, .. } => report.recovered.push(batch_id),
            RecoveryBatchOutcome::Skipped { batch_id, .. } => report.skipped.push(batch_id),
        }
        Ok::<_, std::convert::Infallible>(())
    })
    .await;
    match result {
        Ok(()) => Ok(report),
        Err(RecoveryError::Pipeline(error)) => Err(error),
        Err(RecoveryError::Observer { source, .. }) => match source {},
    }
}

pub async fn recover_unpublished_with<S, E, F>(
    store: &RawStore,
    sink: &S,
    observer: F,
) -> Result<(), RecoveryError<E>>
where
    S: PublicationSink + CalendarPublicationSink + ?Sized,
    F: FnMut(RecoveryBatchOutcome) -> Result<(), E>,
{
    recover_unpublished_with_scope(store, sink, RecoveryScope::Krx, observer).await
}

/// Replays every unpublished batch in one explicit publication scope.
///
/// The scope is part of the function contract rather than a caller-provided
/// provider string, so `kis/kr` cannot accidentally be sent to publication.
pub async fn recover_unpublished_with_scope<S, E, F>(
    store: &RawStore,
    sink: &S,
    scope: RecoveryScope,
    mut observer: F,
) -> Result<(), RecoveryError<E>>
where
    S: PublicationSink + CalendarPublicationSink + ?Sized,
    F: FnMut(RecoveryBatchOutcome) -> Result<(), E>,
{
    let mut position = RecoveryPosition::default();
    loop {
        let page = recover_unpublished_page_with_scope(
            store,
            sink,
            scope,
            position,
            RECOVERY_PAGE_SIZE,
            |outcome, _snapshot_high_water| observer(outcome),
        )
        .await?;
        if page.has_more {
            position.snapshot_high_water = page.snapshot_high_water;
            position.cursor = page.cursor;
            continue;
        }
        if page.snapshot_high_water == position.snapshot_after && page.cursor.is_none() {
            return Ok(());
        }
        position = RecoveryPosition {
            snapshot_after: page.snapshot_high_water,
            snapshot_high_water: None,
            cursor: None,
        };
    }
}

/// Returns a report after replaying every unpublished batch in one explicit
/// publication scope.
pub async fn recover_unpublished_scope<S>(
    store: &RawStore,
    sink: &S,
    scope: RecoveryScope,
) -> Result<RecoveryReport, PipelineError>
where
    S: PublicationSink + CalendarPublicationSink + ?Sized,
{
    let mut report = RecoveryReport::default();
    recover_unpublished_with_scope(store, sink, scope, |outcome| {
        match outcome {
            RecoveryBatchOutcome::Recovered { batch_id, .. } => report.recovered.push(batch_id),
            RecoveryBatchOutcome::Skipped { batch_id, .. } => report.skipped.push(batch_id),
        }
        Ok::<_, std::convert::Infallible>(())
    })
    .await
    .map_err(|error| match error {
        RecoveryError::Pipeline(error) => error,
        RecoveryError::Observer { source, .. } => match source {},
    })?;
    Ok(report)
}

pub async fn recover_unpublished_page_with<S, E, F>(
    store: &RawStore,
    sink: &S,
    position: RecoveryPosition,
    page_size: usize,
    observer: F,
) -> Result<RecoveryPage, RecoveryError<E>>
where
    S: PublicationSink + CalendarPublicationSink + ?Sized,
    F: FnMut(RecoveryBatchOutcome, BatchId) -> Result<(), E>,
{
    recover_unpublished_page_with_scope(
        store,
        sink,
        RecoveryScope::Krx,
        position,
        page_size,
        observer,
    )
    .await
}

/// Replays one bounded page from an explicit publication scope.
pub async fn recover_unpublished_page_with_scope<S, E, F>(
    store: &RawStore,
    sink: &S,
    scope: RecoveryScope,
    position: RecoveryPosition,
    page_size: usize,
    mut observer: F,
) -> Result<RecoveryPage, RecoveryError<E>>
where
    S: PublicationSink + CalendarPublicationSink + ?Sized,
    F: FnMut(RecoveryBatchOutcome, BatchId) -> Result<(), E>,
{
    if page_size == 0 {
        return Err(RecoveryError::Pipeline(
            PipelineError::InvalidRecoveryPageSize,
        ));
    }
    if position.cursor.is_some() && position.snapshot_high_water.is_none() {
        return Err(RecoveryError::Pipeline(
            PipelineError::InvalidRecoverySnapshotPosition,
        ));
    }
    let mut entries = store
        .read_reconciled_manifest(scope.provider(), scope.market())
        .map_err(|source| RecoveryError::Pipeline(PipelineError::Manifest { source }))?;
    let boundary_index = position
        .snapshot_after
        .map(|boundary| {
            entries
                .iter()
                .position(|entry| entry.batch_id == boundary)
                .ok_or(RecoveryError::Pipeline(
                    PipelineError::InvalidRecoverySnapshotBoundary { batch_id: boundary },
                ))
        })
        .transpose()?;
    let start_of_snapshot = boundary_index.map_or(0, |index| index + 1);
    let high_water_index = match position.snapshot_high_water {
        Some(high_water) => Some(
            entries
                .iter()
                .position(|entry| entry.batch_id == high_water)
                .ok_or(RecoveryError::Pipeline(
                    PipelineError::InvalidRecoverySnapshotBoundary {
                        batch_id: high_water,
                    },
                ))?,
        ),
        None => entries.len().checked_sub(1),
    };
    if position.snapshot_high_water.is_some()
        && high_water_index.is_some_and(|index| index < start_of_snapshot)
    {
        return Err(RecoveryError::Pipeline(
            PipelineError::InvalidRecoverySnapshotPosition,
        ));
    }
    let snapshot_high_water = high_water_index
        .map(|index| entries[index].batch_id)
        .or(position.snapshot_after);
    let end_of_snapshot = high_water_index
        .map_or(start_of_snapshot, |index| index + 1)
        .max(start_of_snapshot);
    entries[start_of_snapshot..end_of_snapshot].sort_by(|left, right| {
        left.retrieved_at
            .cmp(&right.retrieved_at)
            .then_with(|| left.batch_id.cmp(&right.batch_id))
    });

    let start = match position.cursor {
        Some(cursor) => entries
            .iter()
            .position(|entry| entry.batch_id == cursor)
            .filter(|manifest_position| {
                *manifest_position >= start_of_snapshot && *manifest_position < end_of_snapshot
            })
            .and_then(|_| {
                entries[start_of_snapshot..end_of_snapshot]
                    .iter()
                    .position(|entry| entry.batch_id == cursor)
            })
            .map(|cursor_position| cursor_position + 1)
            .ok_or(RecoveryError::Pipeline(
                PipelineError::InvalidRecoveryCursor { cursor },
            ))?,
        None => 0,
    };
    let snapshot_len = end_of_snapshot - start_of_snapshot;
    let end = start.saturating_add(page_size).min(snapshot_len);
    let has_more = end < snapshot_len;
    let mut cursor = position.cursor;

    for manifest in entries
        .into_iter()
        .skip(start_of_snapshot + start)
        .take(end - start)
    {
        let batch_id = manifest.batch_id;
        let state = sink.publication_state(batch_id).await.map_err(|source| {
            RecoveryError::Pipeline(PipelineError::Sink {
                batch_id,
                stage: PipelineStage::PublicationState,
                source,
            })
        })?;
        match state {
            PublicationState::Missing => {
                let bundle = PublicationBundle::from_raw(store, &manifest).map_err(|source| {
                    RecoveryError::Pipeline(PipelineError::Publication { batch_id, source })
                })?;
                if scope.is_kis_normalized() {
                    publish_copied_calendar_if_present(store, &manifest, sink)
                        .await
                        .map_err(RecoveryError::Pipeline)?;
                }
                publish_kis_eod_bundle(sink, &bundle)
                    .await
                    .map_err(RecoveryError::Pipeline)?;
                observer(
                    RecoveryBatchOutcome::Recovered {
                        batch_id,
                        date: manifest.date,
                    },
                    snapshot_high_water.expect("a non-empty snapshot has a high-water"),
                )
                .map_err(|source| RecoveryError::Observer { batch_id, source })?;
                cursor = Some(batch_id);
            }
            PublicationState::Complete => {
                let bundle = PublicationBundle::from_raw(store, &manifest).map_err(|source| {
                    RecoveryError::Pipeline(PipelineError::Publication { batch_id, source })
                })?;
                if scope.is_kis_normalized() {
                    publish_copied_calendar_if_present(store, &manifest, sink)
                        .await
                        .map_err(RecoveryError::Pipeline)?;
                }
                let outcome = publish_kis_eod_bundle(sink, &bundle)
                    .await
                    .map_err(RecoveryError::Pipeline)?;
                if outcome != PublishOutcome::AlreadyPublished {
                    return Err(RecoveryError::Pipeline(
                        PipelineError::UnexpectedPublishOutcome {
                            batch_id,
                            state,
                            outcome,
                        },
                    ));
                }
                observer(
                    RecoveryBatchOutcome::Skipped {
                        batch_id,
                        date: manifest.date,
                    },
                    snapshot_high_water.expect("a non-empty snapshot has a high-water"),
                )
                .map_err(|source| RecoveryError::Observer { batch_id, source })?;
                cursor = Some(batch_id);
            }
            PublicationState::Partial => {
                return Err(RecoveryError::Pipeline(PipelineError::PartialPublication {
                    batch_id,
                }));
            }
        }
    }
    Ok(RecoveryPage {
        snapshot_high_water,
        cursor,
        has_more,
    })
}

/// Fixed variant name for a publication failure. `PublicationError` messages
/// describe our own canonical contract, but keep this to the variant so the
/// shape of the diagnostic stays stable.
fn publication_error_variant(error: &PublicationError) -> &'static str {
    match error {
        PublicationError::Store(_) => "Store",
        PublicationError::UnsupportedManifestScope { .. } => "UnsupportedManifestScope",
        PublicationError::UnsupportedManifestMode { .. } => "UnsupportedManifestMode",
        PublicationError::NonCanonicalCalendarManifest { .. } => "NonCanonicalCalendarManifest",
        PublicationError::CalendarSourceMissing { .. } => "CalendarSourceMissing",
        PublicationError::InvalidCalendarSource { .. } => "InvalidCalendarSource",
        PublicationError::NonCanonicalNormalizedManifest { .. } => "NonCanonicalNormalizedManifest",
        PublicationError::InvalidCanonicalFile { .. } => "InvalidCanonicalFile",
        PublicationError::InvalidCanonicalProvenance { .. } => "InvalidCanonicalProvenance",
        PublicationError::SizeMismatch { .. } => "SizeMismatch",
        PublicationError::SizeExceedsPostgresBigint { .. } => "SizeExceedsPostgresBigint",
        PublicationError::UnexpectedContentHash { .. } => "UnexpectedContentHash",
        PublicationError::NonUtf8StoragePath { .. } => "NonUtf8StoragePath",
        PublicationError::ReadbackFileCountMismatch { .. } => "ReadbackFileCountMismatch",
        PublicationError::ReadbackFileNameMismatch { .. } => "ReadbackFileNameMismatch",
        PublicationError::MalformedBars { .. } => "MalformedBars",
        PublicationError::InvalidBarDate { .. } => "InvalidBarDate",
        PublicationError::MalformedCalendar { .. } => "MalformedCalendar",
        PublicationError::UnsupportedCalendarTimezone { .. } => "UnsupportedCalendarTimezone",
        PublicationError::InvalidCalendarSessionTimes { .. } => "InvalidCalendarSessionTimes",
        PublicationError::InvalidCalendarDate { .. } => "InvalidCalendarDate",
        PublicationError::InvalidCalendarTimestamp { .. } => "InvalidCalendarTimestamp",
        PublicationError::InconsistentCalendarInstant { .. } => "InconsistentCalendarInstant",
        PublicationError::CalendarDateBothSessionAndHoliday { .. } => {
            "CalendarDateBothSessionAndHoliday"
        }
        PublicationError::ConflictingCalendarFact { .. } => "ConflictingCalendarFact",
        PublicationError::ConflictingCalendarProvenance { .. } => "ConflictingCalendarProvenance",
    }
}

/// `Conflict` and `Invariant` carry strings this repository formatted from its
/// own schema, so they are safe to surface verbatim and are exactly the text
/// an operator needs. The sqlx-backed variants may quote database transport
/// detail, so those are named without their payload.
fn sink_error_detail(error: &SinkError) -> String {
    match error {
        SinkError::Conflict(reason) => format!("SinkError::Conflict: {reason}"),
        SinkError::Invariant(reason) => format!("SinkError::Invariant: {reason}"),
        SinkError::RetryableDatabase(_) => "SinkError::RetryableDatabase".to_owned(),
        SinkError::PermanentDatabase(_) => "SinkError::PermanentDatabase".to_owned(),
        SinkError::DatabaseConflict { context, .. } => {
            format!("SinkError::DatabaseConflict: {context}")
        }
    }
}
