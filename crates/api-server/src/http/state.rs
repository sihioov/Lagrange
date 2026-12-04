//! Router state: pools, config, the entitlement service, and the idempotency
//! store. `ApiState` is the `S` for every handler's `State<S>` extractor and
//! implements [`SessionBackend`] so the session extractor can resolve
//! cookies through the admin pool.

use crate::actor_tx::pool_for_actor;
use crate::error::TenancyError;
use crate::http::idempotency::{IdempotencyStore, InMemoryIdempotencyStore};
use crate::http::owner_market_stream_config::MarketStreamReadConfig;
use crate::http::owner_market_stream_delivery::ConsumerRegistry;
use crate::repos::accounts::AccountRepo;
use crate::repos::admin::AdminRepo;
use crate::repos::artifacts::ArtifactRepo;
use crate::repos::audit::AuditWriter;
use crate::repos::backtest_runs::BacktestRunRepo;
use crate::repos::candidates::CandidateRepo;
use crate::repos::entitlements::EntitlementRepo;
use crate::repos::metrics::MetricsRepo;
use crate::repos::ops::OpsRepo;
use crate::repos::paper::PaperRepo;
use crate::repos::parity::ParityRepo;
use crate::repos::pending_targets::PendingTargetRepo;
use crate::repos::rebalance_previews::RebalancePreviewRepo;
use crate::repos::recommendations::RecommendationRepo;
use crate::repos::robustness::RobustnessRepo;
use crate::repos::shared::SharedDataRepo;
use crate::repos::strategies::StrategyCatalogRepo;
use crate::repos::strategy_configs::StrategyConfigRepo;
use auth::entitlement::{Actor, EntitlementService};
use collectors::intraday_quotes::IntradaySessionWindowContract;
use job_queue::JobQueue;
use job_queue::recommendation::input::DatasetPin;
use std::collections::HashMap;
use std::sync::{Arc, Mutex};
use tokio::sync::Semaphore;

/// Pools the session extractor may use to resolve cookies (the admin role's
/// `USING (true)` SELECT policy on `web_sessions` is the documented path).
pub trait SessionBackend: Send + Sync {
    fn admin_pool(&self) -> &sqlx::PgPool;
    fn app_pool(&self) -> &sqlx::PgPool;
}

/// Whether the deployment has activated the temporary owner-only beta access
/// boundary for the ETF recommendation product.  This is intentionally a
/// runtime policy rather than a dataset attribute: enabling it does not
/// attest, publish, or otherwise make a dataset available.
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq, serde::Serialize)]
#[serde(rename_all = "snake_case")]
pub enum OwnerBetaAccessMode {
    /// Preserve the normal multi-user product contract.
    #[default]
    Disabled,
    /// Require an Owner session for recommendation, backtest, and Paper
    /// routes.  The individual handlers still apply their normal entitlement,
    /// dataset, CSRF, and tenancy gates after this boundary.
    OwnerOnly,
}

impl OwnerBetaAccessMode {
    pub const fn requires_owner(self) -> bool {
        matches!(self, Self::OwnerOnly)
    }
}

/// Runtime activation of the invite-only ETF surface. Synthetic mode is
/// accepted only when every API pool resolves to the isolated member database.
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq, serde::Serialize)]
#[serde(rename_all = "snake_case")]
pub enum InvitedEtfMode {
    #[default]
    Disabled,
    Synthetic,
}

impl InvitedEtfMode {
    pub const fn is_synthetic(self) -> bool {
        matches!(self, Self::Synthetic)
    }
}

pub const INVITED_ETF_DATABASE: &str = "lagrange_invited_synthetic";

/// Explicit activation of the Paper surface inside an Owner-only beta.
/// This flag has no effect while [`OwnerBetaAccessMode`] is disabled.
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq, serde::Serialize)]
#[serde(rename_all = "snake_case")]
pub enum OwnerBetaPaperMode {
    #[default]
    Disabled,
    Enabled,
}

impl OwnerBetaPaperMode {
    pub const fn is_enabled(self) -> bool {
        matches!(self, Self::Enabled)
    }
}

/// Explicit activation of the sealed historical price-only recommendation
/// input. A future input contract must introduce a new versioned mode rather
/// than silently inheriting this route's approval assumptions.
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq, serde::Serialize)]
#[serde(rename_all = "snake_case")]
pub enum OwnerBetaPriceInputMode {
    #[default]
    Disabled,
    SealedV1,
}

impl OwnerBetaPriceInputMode {
    pub const fn is_enabled(self) -> bool {
        matches!(self, Self::SealedV1)
    }
}

/// Explicit activation of the fixed-equity price/volume research snapshot.
/// The version binds this API to the immutable artifact and factor contracts.
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq, serde::Serialize)]
#[serde(rename_all = "snake_case")]
pub enum OwnerBetaEquitySignalsMode {
    #[default]
    Disabled,
    SealedV1,
}

impl OwnerBetaEquitySignalsMode {
    pub const fn is_enabled(self) -> bool {
        matches!(self, Self::SealedV1)
    }
}

/// Non-secret immutable pins required before a V2 mutation may enqueue work.
/// Provider credentials are intentionally absent from API state.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct OwnerEquityV2RuntimePins {
    pub entitlement_reference: String,
    pub entitlement_sha256: String,
}

/// Immutable API-side evidence for the owner-only intraday quote surface.
///
/// The API never owns provider credentials or a session-window path.  It only
/// receives the already validated, hash-pinned provider-free contract during
/// process configuration.  A missing window is therefore distinct from the
/// feature being disabled and remains typed as unavailable evidence.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub enum OwnerIntradayQuoteReadConfig {
    #[default]
    Disabled,
    OwnerOnly {
        window: Option<Arc<IntradaySessionWindowContract>>,
    },
}

/// Runtime configuration of the API surface.
#[derive(Debug, Clone)]
pub struct ApiConfig {
    /// Secret signing pagination cursors (32 bytes).
    pub cursor_secret: [u8; 32],
    /// Per-owner cap on QUEUED+RUNNING jobs (BACKTEST_CAPACITY_EXCEEDED).
    pub max_jobs_per_owner: u32,
    /// Immutable dataset identity selected by deployment configuration for
    /// every manual recommendation. Submission re-attests this exact pin
    /// against `dataset_versions`; it never selects a newer READY version.
    pub recommendation_dataset: DatasetPin,
    /// App-role database URL; actor-GUC pools for queue calls derive from it.
    pub db_url: String,
    /// Max age of the authentication event behind Owner step-up actions.
    pub step_up_max_auth_age_secs: i64,
    /// Read-only artifact tree (mirrors the `/data/artifacts` mount); the
    /// download route hashes files against the manifest before serving.
    pub artifact_root: std::path::PathBuf,
    /// Seoul civil date used by date-sensitive submission/apply gates.
    /// Production supplies [`system_seoul_today`]; tests can pin a date so
    /// calendar fixtures do not expire as wall time advances.
    pub seoul_today: fn() -> chrono::NaiveDate,
    /// Whether the configured Seoul session has crossed the candidate EOD
    /// readiness threshold. Tests pin this independently from the date.
    pub candidate_eod_ready: fn() -> bool,
    /// Immutable API image revision copied to newly-created backtest runs.
    pub code_commit: String,
    /// Explicit, non-secret deployment policy for the temporary owner beta.
    pub owner_beta_access: OwnerBetaAccessMode,
    /// Default-off, isolated synthetic-only member research surface.
    pub invited_etf_mode: InvitedEtfMode,
    /// Separate Paper activation inside the temporary owner-only beta.
    pub owner_beta_paper: OwnerBetaPaperMode,
    pub owner_beta_paper_off_consent_enabled: bool,
    /// Separate activation for the sealed historical price-only input.
    pub owner_beta_price_input: OwnerBetaPriceInputMode,
    pub owner_beta_daily: job_queue::owner_beta::runner::daily_runtime::DailyProcessMode,
    /// Separate activation for the sealed fixed-equity research snapshot.
    pub owner_beta_equity_signals: OwnerBetaEquitySignalsMode,
    /// Absolute root containing content-hash artifact and snapshot directories.
    pub stock_price_beta_artifact_root: std::path::PathBuf,
    /// Missing pins disable V2 mutations without changing any V1 behavior.
    pub owner_equity_v2_pins: Option<OwnerEquityV2RuntimePins>,
    /// Optional, read-only root for V2 admitted candidate artifacts. Its
    /// absence deliberately disables only the chart read route.
    pub owner_equity_v2_api_artifact_root: Option<std::path::PathBuf>,
    /// Default-off, owner-only current-quote read evidence. This contains no
    /// provider or credential state and is immutable after startup.
    pub owner_intraday_quotes: OwnerIntradayQuoteReadConfig,
    /// Separate schema-2 activation; the REST configuration stays disabled
    /// when this immutable market-stream configuration is selected.
    pub owner_market_stream: MarketStreamReadConfig,
    /// Wall clock used by the API's intraday freshness/session evaluation.
    /// Production supplies [`system_intraday_now`]; tests may inject a clock.
    pub intraday_now: fn() -> chrono::DateTime<chrono::Utc>,
}

pub fn system_seoul_today() -> chrono::NaiveDate {
    let offset = chrono::FixedOffset::east_opt(9 * 60 * 60).expect("fixed Seoul offset");
    chrono::Utc::now().with_timezone(&offset).date_naive()
}

/// Production wall clock for intraday quote freshness/session evaluation.
/// This is deliberately separate from the existing EOD/date clocks.
pub fn system_intraday_now() -> chrono::DateTime<chrono::Utc> {
    chrono::Utc::now()
}

/// Shared candidate confirmed-close contract. Daemon wake-up configuration
/// must not change whether the API considers today's KRX EOD publishable.
pub fn system_candidate_eod_ready() -> bool {
    let offset = chrono::FixedOffset::east_opt(9 * 60 * 60).expect("fixed Seoul offset");
    chrono::Utc::now().with_timezone(&offset).time()
        >= chrono::NaiveTime::from_hms_opt(16, 30, 0).expect("valid candidate close threshold")
}

impl ApiConfig {
    pub(crate) fn allows_paper_off_consent(&self) -> bool {
        self.owner_beta_paper_off_consent_enabled
            && self.owner_beta_access.requires_owner()
            && !self.owner_beta_paper.is_enabled()
    }
}

/// The assembled router state.
#[derive(Clone)]
pub struct ApiState {
    pub cfg: Arc<ApiConfig>,
    pub app_pool: sqlx::PgPool,
    pub admin_pool: sqlx::PgPool,
    pub audit_pool: sqlx::PgPool,
    pub entitlements: Arc<EntitlementService>,
    pub idempotency: Arc<dyn IdempotencyStore>,
    /// Bounds concurrent filesystem approval reads. Approval is intentionally
    /// uncached and must run before each enqueue/replay transaction.
    pub(crate) owner_beta_approval: Arc<Semaphore>,
    /// Bounds independent V2 candidate artifact verification. The chart
    /// handler never performs blocking filesystem I/O on an async worker.
    pub(crate) owner_equity_v2_artifact: Arc<Semaphore>,
    /// Private library-test seam for synthetic validated simulation inputs.
    /// This field and its accessors do not exist in production builds.
    #[cfg(test)]
    owner_beta_simulation_test_input: Arc<
        Mutex<
            std::collections::VecDeque<
                job_queue::owner_beta::simulation_execution::SimulationJobInput,
            >,
        >,
    >,
    /// Separate wire-only v2 fixture queue for library HTTP tests. Production
    /// builds have no accessor or synthetic admission path.
    #[cfg(test)]
    owner_beta_simulation_v2_test_input: Arc<
        Mutex<
            std::collections::VecDeque<
                job_queue::owner_beta::simulation_execution::V2SimulationJobInput,
            >,
        >,
    >,
    pub(crate) market_stream_consumers: ConsumerRegistry,
    pub(crate) service_status_runtime: Arc<crate::service_status::ServiceStatusRuntime>,
    actor_pools: Arc<Mutex<HashMap<String, sqlx::PgPool>>>,
}

impl SessionBackend for ApiState {
    fn admin_pool(&self) -> &sqlx::PgPool {
        &self.admin_pool
    }
    fn app_pool(&self) -> &sqlx::PgPool {
        &self.app_pool
    }
}

impl ApiState {
    /// Install one structurally validated synthetic admission input for a
    /// real-router PostgreSQL library test. This cannot be called by an
    /// integration-test crate or a production build.
    #[cfg(test)]
    pub(crate) fn set_owner_beta_simulation_test_input(
        &self,
        input: job_queue::owner_beta::simulation_execution::SimulationJobInput,
    ) {
        if let Ok(mut slot) = self.owner_beta_simulation_test_input.lock() {
            slot.push_back(input);
        }
    }

    #[cfg(test)]
    pub(crate) fn take_owner_beta_simulation_test_input(
        &self,
    ) -> Option<job_queue::owner_beta::simulation_execution::SimulationJobInput> {
        self.owner_beta_simulation_test_input
            .lock()
            .ok()
            .and_then(|mut slot| slot.pop_front())
    }

    /// Install one calendar-bound synthetic v2 input for API library tests.
    /// It is explicitly a wire fixture and never represents sealed readiness.
    #[cfg(test)]
    pub(crate) fn set_owner_beta_simulation_v2_test_input(
        &self,
        input: job_queue::owner_beta::simulation_execution::V2SimulationJobInput,
    ) {
        if let Ok(mut slot) = self.owner_beta_simulation_v2_test_input.lock() {
            slot.push_back(input);
        }
    }

    #[cfg(test)]
    pub(crate) fn take_owner_beta_simulation_v2_test_input(
        &self,
    ) -> Option<job_queue::owner_beta::simulation_execution::V2SimulationJobInput> {
        self.owner_beta_simulation_v2_test_input
            .lock()
            .ok()
            .and_then(|mut slot| slot.pop_front())
    }

    /// Exercise refresh-capacity denial on this state without changing its
    /// production limits, authentication, policy or trusted snapshot path.
    #[doc(hidden)]
    pub fn hold_service_status_refresh_for_test(
        &self,
    ) -> Option<tokio::sync::OwnedSemaphorePermit> {
        self.service_status_runtime.try_refresh()
    }

    /// Construct a state whose pools do not open connections.  Router unit
    /// tests use this to prove an admission boundary returns before any SQL
    /// path; production and integration-test construction remain unchanged.
    #[cfg(test)]
    pub(crate) fn test_without_database(owner_beta_access: OwnerBetaAccessMode) -> Self {
        Self::test_without_database_with_policy(owner_beta_access, OwnerBetaPaperMode::Disabled)
    }

    #[cfg(test)]
    pub(crate) fn test_without_database_with_policy(
        owner_beta_access: OwnerBetaAccessMode,
        owner_beta_paper: OwnerBetaPaperMode,
    ) -> Self {
        Self::test_without_database_with_all_policy_and_equity_signals(
            owner_beta_access,
            owner_beta_paper,
            OwnerBetaPriceInputMode::Disabled,
            OwnerBetaEquitySignalsMode::Disabled,
        )
    }

    #[cfg(test)]
    pub(crate) fn test_without_database_with_all_policy(
        owner_beta_access: OwnerBetaAccessMode,
        owner_beta_paper: OwnerBetaPaperMode,
        owner_beta_price_input: OwnerBetaPriceInputMode,
    ) -> Self {
        Self::test_without_database_with_all_policy_and_equity_signals(
            owner_beta_access,
            owner_beta_paper,
            owner_beta_price_input,
            OwnerBetaEquitySignalsMode::Disabled,
        )
    }

    #[cfg(test)]
    pub(crate) fn test_without_database_with_all_policy_and_equity_signals(
        owner_beta_access: OwnerBetaAccessMode,
        owner_beta_paper: OwnerBetaPaperMode,
        owner_beta_price_input: OwnerBetaPriceInputMode,
        owner_beta_equity_signals: OwnerBetaEquitySignalsMode,
    ) -> Self {
        let pool = sqlx::postgres::PgPoolOptions::new()
            .max_connections(1)
            .connect_lazy("postgres://unused:unused@127.0.0.1:1/unused")
            .expect("static lazy PostgreSQL URL");
        ApiState {
            cfg: Arc::new(ApiConfig {
                cursor_secret: [7; 32],
                max_jobs_per_owner: 1,
                recommendation_dataset: DatasetPin {
                    id: uuid::Uuid::nil(),
                    dataset_id: "owner-beta-test".to_owned(),
                    version: "test".to_owned(),
                    curated_version: 1,
                    manifest_sha256: "0".repeat(64),
                },
                db_url: "postgres://unused:unused@127.0.0.1:1/unused".to_owned(),
                step_up_max_auth_age_secs: 900,
                artifact_root: std::path::PathBuf::from("/unused"),
                seoul_today: || chrono::NaiveDate::from_ymd_opt(2026, 8, 24).unwrap(),
                candidate_eod_ready: || false,
                code_commit: "0123456789abcdef0123456789abcdef01234567".to_owned(),
                owner_beta_access,
                invited_etf_mode: InvitedEtfMode::Disabled,
                owner_beta_paper,
                owner_beta_paper_off_consent_enabled: false,
                owner_beta_price_input,
                owner_beta_daily:
                    job_queue::owner_beta::runner::daily_runtime::DailyProcessMode::Disabled,
                owner_beta_equity_signals,
                stock_price_beta_artifact_root: std::path::PathBuf::from("/unused"),
                owner_equity_v2_pins: None,
                owner_equity_v2_api_artifact_root: None,
                owner_intraday_quotes: OwnerIntradayQuoteReadConfig::Disabled,
                owner_market_stream: MarketStreamReadConfig::Disabled,
                intraday_now: system_intraday_now,
            }),
            app_pool: pool.clone(),
            admin_pool: pool.clone(),
            audit_pool: pool,
            entitlements: Arc::new(EntitlementService::new(Vec::new())),
            idempotency: Arc::new(InMemoryIdempotencyStore::default()),
            owner_beta_approval: Arc::new(Semaphore::new(1)),
            owner_equity_v2_artifact: Arc::new(Semaphore::new(1)),
            #[cfg(test)]
            owner_beta_simulation_test_input: Arc::new(Mutex::new(
                std::collections::VecDeque::new(),
            )),
            #[cfg(test)]
            owner_beta_simulation_v2_test_input: Arc::new(Mutex::new(
                std::collections::VecDeque::new(),
            )),
            market_stream_consumers: ConsumerRegistry::default(),
            service_status_runtime: Arc::new(crate::service_status::ServiceStatusRuntime::default()),
            actor_pools: Arc::new(Mutex::new(HashMap::new())),
        }
    }

    /// Build state from the three serving pools, loading the entitlement
    /// service from `data_entitlements` (fail-closed when empty).
    pub async fn from_pools(
        cfg: ApiConfig,
        app_pool: sqlx::PgPool,
        admin_pool: sqlx::PgPool,
        audit_pool: sqlx::PgPool,
    ) -> crate::error::TenancyResult<ApiState> {
        if cfg.invited_etf_mode.is_synthetic() {
            for pool in [&app_pool, &admin_pool, &audit_pool] {
                let database: String = sqlx::query_scalar("SELECT current_database()")
                    .fetch_one(pool)
                    .await
                    .map_err(crate::error::TenancyError::from_sqlx)?;
                if database != INVITED_ETF_DATABASE {
                    return Err(crate::error::TenancyError::InvalidState(
                        "invited ETF requires the isolated synthetic database".to_owned(),
                    ));
                }
            }
        }
        let entitlements = EntitlementRepo::new(app_pool.clone()).load().await?;
        Ok(ApiState {
            cfg: Arc::new(cfg),
            app_pool,
            admin_pool,
            audit_pool,
            entitlements: Arc::new(EntitlementService::new(entitlements)),
            idempotency: Arc::new(InMemoryIdempotencyStore::default()),
            owner_beta_approval: Arc::new(Semaphore::new(1)),
            owner_equity_v2_artifact: Arc::new(Semaphore::new(1)),
            #[cfg(test)]
            owner_beta_simulation_test_input: Arc::new(Mutex::new(
                std::collections::VecDeque::new(),
            )),
            #[cfg(test)]
            owner_beta_simulation_v2_test_input: Arc::new(Mutex::new(
                std::collections::VecDeque::new(),
            )),
            market_stream_consumers: ConsumerRegistry::default(),
            service_status_runtime: Arc::new(crate::service_status::ServiceStatusRuntime::default()),
            actor_pools: Arc::new(Mutex::new(HashMap::new())),
        })
    }

    /// Check every role-scoped pool used by the HTTP process.
    ///
    /// Readiness is deliberately stricter than liveness: an API process is
    /// only ready when the app, admin, and append-only audit connections can
    /// all complete a round trip.  Keeping this check on the state rather
    /// than reaching into individual handlers also makes it impossible for a
    /// deployment probe to accidentally exercise an RLS-sensitive endpoint.
    pub async fn check_readiness(&self) -> Result<(), sqlx::Error> {
        for pool in [&self.app_pool, &self.admin_pool, &self.audit_pool] {
            sqlx::query("SELECT 1").execute(pool).await?;
        }
        Ok(())
    }

    pub fn strategy_catalog(&self) -> StrategyCatalogRepo {
        StrategyCatalogRepo::new(self.app_pool.clone())
    }
    pub fn strategy_configs(&self) -> StrategyConfigRepo {
        StrategyConfigRepo::new(self.app_pool.clone())
    }
    pub fn accounts(&self) -> AccountRepo {
        AccountRepo::new(self.app_pool.clone())
    }
    /// Invite-group account reads. The admin role has SELECT-only grants and
    /// permissive read policies, while every mutation continues through the
    /// actor-scoped app role.
    pub fn shared_accounts(&self) -> AccountRepo {
        AccountRepo::new(self.admin_pool.clone())
    }
    pub fn shared(&self) -> SharedDataRepo {
        SharedDataRepo::new(self.app_pool.clone())
    }
    pub fn backtest_runs(&self) -> BacktestRunRepo {
        BacktestRunRepo::new(self.app_pool.clone())
    }
    pub fn shared_backtest_runs(&self) -> BacktestRunRepo {
        BacktestRunRepo::new(self.admin_pool.clone())
    }
    pub fn robustness_suites(&self) -> RobustnessRepo {
        RobustnessRepo::new(self.app_pool.clone())
    }
    pub fn artifacts(&self) -> ArtifactRepo {
        ArtifactRepo::new(self.app_pool.clone())
    }
    pub fn recommendations(&self) -> RecommendationRepo {
        RecommendationRepo::new(self.app_pool.clone())
    }
    pub fn owner_beta_recommendations(
        &self,
    ) -> crate::repos::owner_beta::OwnerBetaRecommendationRepo {
        crate::repos::owner_beta::OwnerBetaRecommendationRepo::new(self.app_pool.clone())
    }
    pub fn owner_beta_simulations(
        &self,
    ) -> crate::repos::owner_beta_simulations::OwnerBetaSimulationRepo {
        crate::repos::owner_beta_simulations::OwnerBetaSimulationRepo::new(self.app_pool.clone())
    }
    pub fn owner_equity_v2(&self) -> crate::repos::owner_equity_v2::OwnerEquityV2Repo {
        crate::repos::owner_equity_v2::OwnerEquityV2Repo::new(self.app_pool.clone())
    }
    pub fn owner_intraday_quotes(
        &self,
    ) -> crate::repos::owner_intraday_quotes::OwnerIntradayQuoteRepo {
        crate::repos::owner_intraday_quotes::OwnerIntradayQuoteRepo::new(self.app_pool.clone())
    }
    pub fn candidates(&self) -> CandidateRepo {
        CandidateRepo::with_close_clock(
            self.app_pool.clone(),
            self.cfg.seoul_today,
            self.cfg.candidate_eod_ready,
        )
    }
    pub fn rebalance_previews(&self) -> RebalancePreviewRepo {
        RebalancePreviewRepo::new(self.app_pool.clone())
    }
    /// The Live repository, bound to the calling actor.
    ///
    /// Takes the actor rather than exposing a bare pool: `broker_connections`
    /// is a FORCE-RLS tenant table, so a query without the actor GUC is
    /// refused. Requiring it here means a handler cannot reach these rows
    /// without having established who is asking.
    pub fn live(&self, actor: &auth::entitlement::Actor) -> crate::repos::live::LiveRepo {
        crate::repos::live::LiveRepo::new(self.app_pool.clone(), actor.clone())
    }
    /// Live order intents for one actor.
    pub fn order_intents(
        &self,
        actor: &auth::entitlement::Actor,
        owner_user_id: uuid::Uuid,
    ) -> crate::repos::order_intents::OrderIntentRepo {
        crate::repos::order_intents::OrderIntentRepo::new(
            self.app_pool.clone(),
            actor.clone(),
            owner_user_id,
        )
    }

    /// The Risk Gateway's decision store for one actor.
    pub fn risk(
        &self,
        actor: &auth::entitlement::Actor,
        owner_user_id: uuid::Uuid,
        account_id: Option<uuid::Uuid>,
    ) -> crate::repos::risk::RiskRepo {
        crate::repos::risk::RiskRepo::new(
            self.app_pool.clone(),
            actor.clone(),
            owner_user_id,
            account_id,
        )
    }

    /// Reconciliation runs and readiness for one actor.
    ///
    /// Takes the owner id explicitly rather than parsing it out of the actor,
    /// because a non-uuid actor id cannot address a tenant row at all and the
    /// caller has already resolved the Owner by the time it asks.
    pub fn reconciliation(
        &self,
        actor: &auth::entitlement::Actor,
        owner_user_id: uuid::Uuid,
    ) -> crate::repos::reconciliation::ReconciliationRepo {
        crate::repos::reconciliation::ReconciliationRepo::new(
            self.app_pool.clone(),
            actor.clone(),
            owner_user_id,
        )
    }
    pub fn metrics(&self) -> MetricsRepo {
        MetricsRepo::new(self.app_pool.clone())
    }
    pub fn shared_metrics(&self) -> MetricsRepo {
        MetricsRepo::new(self.admin_pool.clone())
    }
    pub fn paper(&self) -> PaperRepo {
        PaperRepo::new(self.app_pool.clone())
    }
    pub fn shared_paper(&self) -> PaperRepo {
        PaperRepo::new(self.admin_pool.clone())
    }
    pub fn pending_targets(&self) -> PendingTargetRepo {
        PendingTargetRepo::new(self.app_pool.clone())
    }
    pub fn shared_pending_targets(&self) -> PendingTargetRepo {
        PendingTargetRepo::new(self.admin_pool.clone())
    }
    pub fn parity(&self) -> ParityRepo {
        ParityRepo::new(self.app_pool.clone())
    }
    pub fn shared_parity(&self) -> ParityRepo {
        ParityRepo::new(self.admin_pool.clone())
    }

    /// The backtest-vs-Paper parity report for one account and session,
    /// computed on read (never stored, so it cannot go stale).
    pub async fn parity_report(
        &self,
        actor: &Actor,
        account_id: uuid::Uuid,
        as_of: &str,
    ) -> crate::error::TenancyResult<result_model::paper_parity::ParityReport> {
        self.parity().report(actor, account_id, as_of).await
    }
    pub async fn shared_parity_report(
        &self,
        actor: &Actor,
        account_id: uuid::Uuid,
        as_of: &str,
    ) -> crate::error::TenancyResult<result_model::paper_parity::ParityReport> {
        self.shared_parity().report(actor, account_id, as_of).await
    }
    pub fn ops(&self) -> OpsRepo {
        OpsRepo::new(
            self.admin_pool.clone(),
            self.audit_pool.clone(),
            self.cfg.db_url.clone(),
        )
    }
    pub fn admin(&self) -> AdminRepo {
        AdminRepo::new(
            self.admin_pool.clone(),
            AuditWriter::new(self.audit_pool.clone()),
        )
    }
    pub fn audit_writer(&self) -> AuditWriter {
        AuditWriter::new(self.audit_pool.clone())
    }

    pub fn notifier(&self) -> crate::notify::Notifier {
        crate::notify::Notifier::new(self.app_pool.clone(), self.admin_pool.clone())
    }

    /// A job-queue client whose statements run under the actor's RLS context.
    /// The queue opens its own transactions, so the actor GUC rides in via
    /// per-actor connection pools (the documented T23 P1 wiring); pools are
    /// cached per user id.
    pub async fn queue_for(&self, actor: &Actor) -> crate::error::TenancyResult<JobQueue> {
        let user = actor.user_id.0.clone();
        let pool = match self.actor_pools.lock() {
            Ok(map) => map.get(&user).cloned(),
            Err(_) => None,
        };
        let pool = match pool {
            Some(p) => p,
            None => {
                let p = pool_for_actor(&self.cfg.db_url, &user, 2).await?;
                if let Ok(mut map) = self.actor_pools.lock() {
                    map.insert(user.clone(), p.clone());
                }
                p
            }
        };
        Ok(JobQueue::new(
            pool,
            Some(self.audit_pool.clone()),
            Default::default(),
        ))
    }

    /// Load the job by id through an actor-scoped queue (RLS-scoped read).
    pub async fn queue_get(
        &self,
        actor: &Actor,
        job_id: uuid::Uuid,
    ) -> Result<Option<job_queue::Job>, TenancyError> {
        let queue = self.queue_for(actor).await?;
        match queue.get_by_id(job_id).await {
            Ok(job) => Ok(Some(job)),
            Err(job_queue::QueueError::JobNotFound(_)) => Ok(None),
            Err(job_queue::QueueError::Database(e)) => Err(TenancyError::Database(e)),
            Err(e) => Err(TenancyError::Database(sqlx::Error::Protocol(e.to_string()))),
        }
    }
}
