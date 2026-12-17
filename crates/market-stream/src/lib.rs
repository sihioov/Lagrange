//! Owner market stream storage, calendar proof, runtime, and producer.

mod market_stream_calendar;
pub use market_stream_calendar::{
    IntradaySessionProof, IntradaySessionWindow, MarketStreamCalendarError,
    MarketStreamCalendarErrorClass, MarketStreamCalendarReader,
    OwnerMarketStreamCalendarRepository,
};

#[cfg(any(test, feature = "market-stream-db-tests"))]
mod market_stream_measurements;
#[cfg(feature = "market-stream-db-tests")]
pub use market_stream_measurements::{
    StreamBufferProbeSummary, StreamPublicationProbe, StreamPublicationProbeError,
    StreamPublicationProbeOutcome, StreamPublicationProbeRecord, StreamPublicationProbeSnapshot,
    StreamPublicationProbeSummary,
};

mod market_stream;
pub use market_stream::{
    CommitResult, DesiredSet, DesiredStreamItem, MarketStreamStorageError,
    OwnerMarketStreamRepository, ReleaseOutcome, STREAM_CACHE_RETENTION_HOURS,
    STREAM_LEASE_SECONDS, STREAM_MAX_ACTIVE_IDENTITIES, STREAM_MAX_ACTIVE_LEASES,
    STREAM_MAX_IDENTITIES_PER_LEASE, STREAM_PRODUCER_LEASE_SECONDS,
    STREAM_PRODUCER_RENEW_AFTER_SECONDS, STREAM_PUBLICATION_MAX_AGE, STREAM_RENEW_AFTER_MS,
    STREAM_SCHEMA_VERSION, StreamAvailability, StreamCacheRow, StreamConnectionState,
    StreamDeliveryEvidence, StreamDeliveryRow, StreamFreshness, StreamIdentity, StreamLease,
    StreamLeaseIdentity, StreamLeaseRequest, StreamMarketState, StreamProducerDelivery,
    StreamProducerLease, StreamSessionProof, StreamSnapshot, StreamStatus, StreamStatusCode,
    StreamSubscriptionDelivery, StreamSubscriptionDeliveryState, SubscriptionOperation,
};

mod market_stream_runtime;
pub use market_stream_runtime::{
    MarketStreamRuntimeError, MarketStreamRuntimeExit, OwnerMarketStreamRuntime,
    OwnerMarketStreamRuntimeConfig,
};

mod market_stream_producer;
pub use market_stream_producer::{
    MarketStreamApplyOutcome, MarketStreamControlOutcome, MarketStreamProducerError,
    MarketStreamProducerOutcome, MarketStreamReconcileOutcome, MarketStreamTransportStatus,
    OwnerMarketStreamProducer,
};

#[cfg(all(test, feature = "market-stream-db-tests"))]
#[path = "../tests/owner_market_stream_boundary_support/mod.rs"]
pub(crate) mod owner_market_stream_boundary_support;

#[cfg(all(test, feature = "market-stream-db-tests"))]
mod market_stream_c3a_tests;

#[cfg(test)]
mod market_stream_runtime_storage_tests;

#[cfg(test)]
mod market_stream_producer_tests;
