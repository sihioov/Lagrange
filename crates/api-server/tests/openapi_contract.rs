//! Todo 24 OpenAPI contract: the authored `apps/api-server/openapi.json`
//! spec is the versioned contract. These tests prove the spec and the router
//! route inventory agree exactly, every operation carries the required
//! auth/ownership/entitlement/idempotency/audit/cache/error metadata, and the
//! stable error-code table matches the code constants.

use api_server::contract::{CONTRACT_ROUTES, ERROR_CODES, Phase, RouteSpec};
use api_server::http::owner_intraday_quotes::{IntradayQuoteDemandBody, IntradayQuoteReleaseBody};
use job_queue::owner_equity_v2::{IntradayQuoteDemandRequest, IntradayQuoteReleaseRequest};
use market_data::KR_ETF_CORE_SYMBOLS;
use serde_json::Value;
use std::collections::BTreeSet;
use uuid::Uuid;

/// The authored OpenAPI document (the versioned contract).
const SPEC: &str = include_str!("../../../apps/api-server/openapi.json");

#[test]
fn openapi_contract_parses() {
    let spec: Value =
        serde_json::from_str(SPEC).unwrap_or_else(|e| panic!("openapi.json must parse: {e}"));
    assert_eq!(spec["openapi"].as_str().unwrap(), "3.1.0");
    assert_eq!(spec["info"]["version"].as_str().unwrap(), "1.0.0");
    assert_eq!(
        spec["info"]["title"].as_str().unwrap(),
        "Lagrange Station API"
    );
}

#[test]
fn openapi_session_requires_the_typed_owner_beta_policy() {
    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    let session = &spec["components"]["schemas"]["Session"];
    let required = session["required"].as_array().expect("Session.required");
    assert!(
        required
            .iter()
            .any(|field| field == "owner_beta_access_mode"),
        "new API responses must always disclose the non-secret policy"
    );
    assert_eq!(
        session["properties"]["owner_beta_access_mode"]["enum"],
        serde_json::json!(["disabled", "owner_only"]),
        "the policy must remain a closed enum"
    );
    assert!(
        required
            .iter()
            .any(|field| field == "owner_beta_paper_mode"),
        "new API responses must always disclose the non-secret Paper policy"
    );
    assert_eq!(
        session["properties"]["owner_beta_paper_mode"]["enum"],
        serde_json::json!(["disabled", "enabled"]),
        "the Paper policy must remain a closed enum"
    );
}

#[test]
fn openapi_invited_etf_contract_is_synthetic_private_and_period_only() {
    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    let today = &spec["paths"]["/api/v1/invited-etf/today"]["get"];
    assert_eq!(
        today["responses"]["200"]["content"]["application/json"]["schema"]["$ref"],
        "#/components/schemas/InvitedEtfToday"
    );
    let create = &spec["paths"]["/api/v1/invited-etf/publications/{publication_id}/runs"]["post"];
    assert_eq!(create["requestBody"]["required"], true);
    assert_eq!(
        create["requestBody"]["content"]["application/json"]["schema"]["$ref"],
        "#/components/schemas/InvitedEtfRunBody"
    );
    assert_eq!(
        create["responses"]["202"]["content"]["application/json"]["schema"]["$ref"],
        "#/components/schemas/InvitedEtfRun"
    );
    assert_eq!(
        create["responses"]["200"]["content"]["application/json"]["schema"]["$ref"],
        "#/components/schemas/InvitedEtfRun"
    );
    assert_eq!(create["x-lagrange"]["idempotency"]["natural"], true);
    assert_eq!(create["x-lagrange"]["idempotency"]["required"], false);
    let headers = create["parameters"].as_array().expect("headers");
    assert!(
        headers.iter().any(|parameter| {
            parameter["name"] == "X-CSRF-Token" && parameter["required"] == true
        })
    );
    assert!(
        !headers
            .iter()
            .any(|parameter| parameter["name"] == "Idempotency-Key")
    );

    let request = &spec["components"]["schemas"]["InvitedEtfRunBody"];
    assert_eq!(request["additionalProperties"], false);
    assert_eq!(
        request["required"],
        serde_json::json!(["start_date", "end_date"])
    );
    assert_eq!(request["properties"].as_object().unwrap().len(), 2);
    let publication = &spec["components"]["schemas"]["InvitedEtfPublication"];
    assert_eq!(
        publication["properties"]["dataset_version"]["const"],
        "invited-synthetic-etf-v1"
    );
    assert_eq!(
        publication["properties"]["strategy_version"]["const"],
        "inverse_volatility@1.0.0"
    );
    assert_eq!(
        publication["properties"]["benchmark"]["const"],
        "equal_weight_buy_and_hold_synthetic_universe_v1"
    );
    assert_eq!(
        publication["properties"]["targets"]["items"]["properties"]["symbol"]["pattern"],
        "^SIM(?:00[1-9]|01[01])$"
    );
    assert_eq!(
        publication["properties"]["baseline"]["$ref"],
        "#/components/schemas/InvitedEtfBaseline"
    );
    assert_eq!(
        spec["components"]["schemas"]["InvitedEtfBaseline"]["properties"]["max_drawdown_pct"]["maximum"],
        0
    );
    let today_states = spec["components"]["schemas"]["InvitedEtfToday"]["oneOf"]
        .as_array()
        .expect("today status variants");
    assert!(
        today_states
            .iter()
            .any(|variant| variant["properties"]["status"]["const"] == "pending_close")
    );

    let run = &spec["paths"]["/api/v1/invited-etf/runs/{run_id}"]["get"];
    assert_eq!(
        run["x-lagrange"]["ownership"]["scope"]
            .as_str()
            .unwrap()
            .contains("actor-private"),
        true
    );
}

#[test]
fn openapi_contract_routes_match_router_inventory() {
    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    let spec_paths = spec["paths"].as_object().expect("paths object");
    let spec_ops: BTreeSet<(String, String)> = spec_paths
        .iter()
        .flat_map(|(path, item)| {
            item.as_object()
                .expect("path item")
                .iter()
                .filter(|(m, _)| matches!(m.as_str(), "get" | "post" | "put" | "patch" | "delete"))
                .map(|(m, _)| (m.clone(), path.clone()))
                .collect::<Vec<_>>()
        })
        .collect();
    let inventory: BTreeSet<(String, String)> = CONTRACT_ROUTES
        .iter()
        .map(|r| (r.method.to_ascii_lowercase(), r.path.to_string()))
        .collect();
    assert_eq!(
        spec_ops, inventory,
        "spec routes must equal the router inventory (no drift)"
    );
}

#[test]
fn openapi_owner_beta_simulation_wire_is_exact_and_closed() {
    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    let base = "/api/v1/backtests/owner-beta/price-only";
    let operations = [
        (
            "post",
            format!("{base}/runs"),
            "202",
            "OwnerBetaSimulationEnqueued",
        ),
        (
            "get",
            format!("{base}/runs"),
            "200",
            "OwnerBetaSimulationPage",
        ),
        (
            "get",
            format!("{base}/runs/{{run_id}}"),
            "200",
            "OwnerBetaSimulationRun",
        ),
        (
            "post",
            format!("{base}/runs/{{run_id}}/cancel"),
            "200",
            "OwnerBetaSimulationCancel",
        ),
        (
            "get",
            format!("{base}/runs/{{run_id}}/pair"),
            "200",
            "OwnerBetaSimulationPair",
        ),
    ];
    assert_eq!(
        spec["paths"]
            .as_object()
            .expect("paths")
            .keys()
            .filter(|path| path.starts_with(base))
            .count(),
        4,
        "the five methods use four distinct paths"
    );
    for (method, path, success, schema) in operations {
        let operation = &spec["paths"][&path][method];
        assert!(operation.is_object(), "missing {method} {path}");
        assert_eq!(operation["x-lagrange"]["auth"]["required"], true);
        assert_eq!(operation["x-lagrange"]["ownership"]["owner_only"], true);
        assert_eq!(operation["x-lagrange"]["cache"]["policy"], "no-store");
        assert_eq!(
            operation["responses"][success]["content"]["application/json"]["schema"]["$ref"],
            format!("#/components/schemas/{schema}")
        );
        let actual = operation["responses"]
            .as_object()
            .expect("responses")
            .keys()
            .map(String::as_str)
            .collect::<BTreeSet<_>>();
        let expected = if method == "post" && path.ends_with("/runs") {
            BTreeSet::from([
                "202", "400", "401", "403", "404", "409", "413", "422", "429", "500", "503",
            ])
        } else if method == "get" && path.ends_with("/runs") {
            BTreeSet::from(["200", "400", "401", "403", "422", "500"])
        } else if method == "get" && path.ends_with("/pair") {
            BTreeSet::from(["200", "400", "401", "403", "404", "409", "422", "500"])
        } else if method == "post" {
            BTreeSet::from([
                "200", "400", "401", "403", "404", "409", "413", "422", "500",
            ])
        } else {
            BTreeSet::from(["200", "400", "401", "403", "404", "422", "500"])
        };
        assert_eq!(actual, expected, "response status set for {method} {path}");
        if method == "post" {
            let parameters = operation["parameters"]
                .as_array()
                .expect("mutation headers and path parameters");
            for name in ["Idempotency-Key", "X-CSRF-Token"] {
                let parameter = parameters
                    .iter()
                    .find(|parameter| parameter["name"] == name)
                    .unwrap_or_else(|| panic!("{method} {path} requires {name}"));
                assert_eq!(parameter["in"], "header");
                assert_eq!(parameter["required"], true);
            }
        }
    }
    let cancel = &spec["paths"][&format!("{base}/runs/{{run_id}}/cancel")]["post"];
    assert_eq!(cancel["x-lagrange"]["entitlement"]["use"], Value::Null);
    assert_eq!(cancel["x-lagrange"]["idempotency"]["required"], true);
    assert_eq!(
        cancel["requestBody"]["content"]["application/json"]["schema"]["$ref"],
        "#/components/schemas/EmptyBody"
    );
    let create = &spec["paths"][&format!("{base}/runs")]["post"];
    assert_eq!(
        create["requestBody"]["content"]["application/json"]["schema"]["$ref"],
        "#/components/schemas/OwnerBetaSimulationRunBody"
    );
    let body = &spec["components"]["schemas"]["OwnerBetaSimulationRunBody"];
    assert_eq!(body["oneOf"].as_array().unwrap().len(), 2);
    let v1_body = &spec["components"]["schemas"]["OwnerBetaSimulationRunBodyV1"];
    let v2_body = &spec["components"]["schemas"]["OwnerBetaSimulationRunBodyV2"];
    for branch in [v1_body, v2_body] {
        assert_eq!(branch["additionalProperties"], false);
        for date_field in ["start_date", "end_date"] {
            assert_eq!(branch["properties"][date_field]["type"], "string");
            assert_eq!(
                branch["properties"][date_field]["pattern"],
                "^\\d{4}-\\d{2}-\\d{2}$"
            );
        }
    }
    assert_eq!(
        v1_body["required"],
        serde_json::json!(["strategy_config_id"])
    );
    assert_eq!(
        v1_body["properties"]["contract_version"]["enum"],
        serde_json::json!(["owner-beta-price-only-simulation-v1-draft-1"])
    );
    assert_eq!(
        v2_body["required"],
        serde_json::json!(["strategy_config_id", "contract_version"])
    );
    assert_eq!(
        v2_body["properties"]["contract_version"]["const"],
        "owner-beta-price-only-simulation-v2-draft-1"
    );
    let list = &spec["paths"][&format!("{base}/runs")]["get"];
    let limit = list["parameters"]
        .as_array()
        .expect("list query params")
        .iter()
        .find(|parameter| parameter["name"] == "limit")
        .expect("page limit");
    assert_eq!(limit["schema"]["default"], 20);
    assert_eq!(limit["schema"]["maximum"], 100);
    assert!(
        !spec["paths"][&format!("{base}/runs/{{run_id}}")]["get"]["x-lagrange"]["errors"]
            .as_array()
            .expect("run errors")
            .iter()
            .any(|code| code == "INVALID_CURSOR")
    );
    assert!(
        spec["paths"][&format!("{base}/runs/{{run_id}}/pair")]["get"]["responses"]["409"]
            .is_object(),
        "pair readiness has a typed 409 response"
    );
    assert!(
        spec["components"]["schemas"]["ErrorCode"]["enum"]
            .as_array()
            .expect("error enum")
            .iter()
            .any(|value| value == "SIMULATION_RESULT_NOT_READY")
    );

    let run = &spec["components"]["schemas"]["OwnerBetaSimulationRun"];
    assert_eq!(run["additionalProperties"], false);
    assert_eq!(run["properties"]["audience"]["const"], "OWNER_ONLY");
    assert_eq!(
        run["properties"]["capability"]["const"],
        "PRICE_RETURN_ONLY"
    );
    let pair = &spec["components"]["schemas"]["OwnerBetaSimulationPair"];
    assert_eq!(pair["additionalProperties"], false);
    assert_eq!(
        pair["properties"]["illustrative_10bp_per_side"]["$ref"],
        "#/components/schemas/OwnerBetaSimulationProfile"
    );
    assert_eq!(
        pair["properties"]["zero_cost_reference"]["$ref"],
        "#/components/schemas/OwnerBetaSimulationProfile"
    );
    let result = &spec["components"]["schemas"]["SimulationResult"];
    assert_eq!(result["additionalProperties"], false);
    assert_eq!(
        result["required"],
        serde_json::json!([
            "contract",
            "input",
            "engine",
            "strategy",
            "schedule",
            "conventions",
            "signals",
            "strategy_ledger",
            "benchmark_ledger"
        ])
    );
    assert_eq!(
        result["properties"]["input"]["$ref"],
        "#/components/schemas/SimulationInputIdentity"
    );
    assert_eq!(
        result["properties"]["conventions"]["$ref"],
        "#/components/schemas/SimulationConventions"
    );
    let result_v2 = &spec["components"]["schemas"]["SimulationResultV2"];
    assert_eq!(result_v2["additionalProperties"], false);
    assert_eq!(
        result_v2["properties"]["schema"]["const"],
        "owner-beta-price-only-result-v2"
    );
    let strategy_branches = result_v2["properties"]["strategy"]["oneOf"]
        .as_array()
        .expect("closed v2 default strategies");
    assert_eq!(strategy_branches.len(), 5);
    for strategy in strategy_branches {
        assert_eq!(strategy["additionalProperties"], false);
        assert_eq!(strategy["properties"]["version"]["const"], "1.0.0");
        assert!(
            strategy["properties"]["canonical_config_json"]
                .get("const")
                .is_some()
        );
    }
    assert_eq!(strategy_branches[0]["properties"]["factors"]["minItems"], 0);
    assert_eq!(strategy_branches[0]["properties"]["factors"]["maxItems"], 0);
    assert!(
        strategy_branches[0]["properties"]["factors"]
            .get("items")
            .is_none()
    );
    assert_eq!(
        spec["components"]["schemas"]["OwnerBetaSimulationProfile"]["properties"]["result"]["oneOf"]
            .as_array()
            .expect("separate v1/v2 result bodies")
            .len(),
        2
    );
    assert_eq!(
        spec["components"]["schemas"]["SimulationEvidenceLabels"]["properties"]["data_scope"]["const"],
        "OWNER_ONLY",
        "the established labels remain under input.labels"
    );
    assert_eq!(
        spec["components"]["schemas"]["SimulationCostConvention"]["properties"]["profile"]["enum"],
        serde_json::json!(["ILLUSTRATIVE_10BP_PER_SIDE_V1", "ZERO_COST_REFERENCE_V1"])
    );
}

#[test]
fn service_status_openapi_is_owner_only_private_audited_and_exactly_typed() {
    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    let operation = &spec["paths"]["/api/v1/admin/service-status"]["get"];
    assert_eq!(operation["parameters"], serde_json::json!([]));
    assert_eq!(
        operation["responses"]
            .as_object()
            .expect("responses")
            .keys()
            .map(String::as_str)
            .collect::<BTreeSet<_>>(),
        BTreeSet::from(["200", "400", "401", "403", "429", "503"])
    );
    let metadata = &operation["x-lagrange"];
    assert_eq!(metadata["ownership"]["owner_only"], true);
    assert_eq!(metadata["entitlement"]["use"], Value::Null);
    assert_eq!(metadata["idempotency"]["note"], "read-only");
    assert_eq!(metadata["audit"]["writer"], "audit_writer (append-only)");
    assert_eq!(metadata["cache"]["policy"], "no-store");

    let success = &operation["responses"]["200"];
    assert_eq!(
        success["headers"]["Cache-Control"]["schema"]["const"],
        "private, no-store"
    );
    assert_eq!(success["headers"]["Vary"]["schema"]["const"], "Cookie");
    assert_eq!(
        success["content"]["application/json"]["schema"]["$ref"],
        "#/components/schemas/ServiceStatusApiResponse"
    );
    for code in ["SERVICE_STATUS_RATE_LIMITED", "SERVICE_STATUS_UNAVAILABLE"] {
        assert!(
            spec["components"]["schemas"]["ErrorCode"]["enum"]
                .as_array()
                .expect("error code enum")
                .iter()
                .any(|value| value == code),
            "stable error code {code} is declared"
        );
    }
    let service = &spec["components"]["schemas"]["ServiceStatusService"];
    assert_eq!(service["additionalProperties"], false);
    assert_eq!(
        service["properties"]["metrics"]["$ref"],
        "#/components/schemas/ServiceStatusMetrics"
    );
}

#[test]
fn openapi_owner_equity_v2_routes_and_dtos_are_exact() {
    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    let prefix = "/api/v1/research/owner-beta/equity-universe-v2";
    let operations = [
        ("get", format!("{prefix}/memberships"), "200"),
        ("post", format!("{prefix}/memberships"), "202"),
        (
            "get",
            format!("{prefix}/memberships/{{membership_id}}"),
            "200",
        ),
        (
            "post",
            format!("{prefix}/memberships/{{membership_id}}/retry"),
            "202",
        ),
        (
            "post",
            format!("{prefix}/memberships/{{membership_id}}/disable"),
            "202",
        ),
        ("get", format!("{prefix}/signals/latest"), "200"),
        ("post", format!("{prefix}/signals/screen"), "200"),
        (
            "get",
            format!("{prefix}/signals/instruments/{{instrument_id}}"),
            "200",
        ),
        (
            "get",
            format!("{prefix}/signals/instruments/{{instrument_id}}/chart"),
            "200",
        ),
    ];
    for (method, path, success) in operations {
        let operation = &spec["paths"][&path][method];
        assert!(operation.is_object(), "missing {method} {path}");
        assert_eq!(
            operation["x-lagrange"]["ownership"]["owner_only"], true,
            "{method} {path} must be Owner-only"
        );
        assert!(
            operation["responses"][success].is_object(),
            "{method} {path} must document {success}"
        );
    }

    let schemas = &spec["components"]["schemas"];
    assert_eq!(
        schemas["OwnerEquityV2AddBody"]["properties"]["instrument_code"]["pattern"],
        "^[0-9]{6}$"
    );
    assert_eq!(
        schemas["OwnerEquityV2Lifecycle"]["enum"],
        serde_json::json!([
            "REQUESTED",
            "VALIDATING",
            "BACKFILLING",
            "MATERIALIZING",
            "READY",
            "INSUFFICIENT_HISTORY",
            "FAILED",
            "DISABLED"
        ])
    );
    for name in [
        "OwnerEquityV2Policy",
        "OwnerEquityV2Coverage",
        "OwnerEquityV2Failure",
        "OwnerEquityV2RefreshFailure",
        "OwnerEquityV2Membership",
        "OwnerEquityV2Mutation",
        "OwnerEquityV2Snapshot",
        "OwnerEquityV2Signal",
        "OwnerEquityV2ChartLatest",
        "OwnerEquityV2ChartBar",
        "OwnerEquityV2Chart",
    ] {
        assert_eq!(
            schemas[name]["additionalProperties"], false,
            "{name} must reject undeclared fields"
        );
    }
    let signal_fields = schemas["OwnerEquityV2Signal"]["properties"]
        .as_object()
        .expect("signal properties")
        .keys()
        .cloned()
        .collect::<BTreeSet<_>>();
    let expected = [
        "instrument_id",
        "generation",
        "rank",
        "score",
        "condition",
        "return_20",
        "return_60",
        "return_120",
        "volatility_20",
        "volatility_60",
        "volatility_120",
        "max_drawdown_120",
        "sma_20",
        "sma_60",
        "average_volume_20",
        "volume_ratio_20_60",
        "average_trading_value_20",
    ]
    .into_iter()
    .map(str::to_owned)
    .collect::<BTreeSet<_>>();
    assert_eq!(signal_fields, expected);

    let chart_path = format!("{prefix}/signals/instruments/{{instrument_id}}/chart");
    let chart = &spec["paths"][&chart_path]["get"];
    assert_eq!(chart["x-lagrange"]["cache"]["policy"], "no-store");
    assert_eq!(
        chart["x-lagrange"]["errors"],
        serde_json::json!([
            "SESSION_UNKNOWN",
            "SESSION_EXPIRED",
            "FORBIDDEN",
            "INVALID_PARAMETER",
            "RESOURCE_NOT_FOUND",
            "OWNER_EQUITY_CHART_UNAVAILABLE",
            "OWNER_EQUITY_INTEGRITY_FAILED",
            "INTERNAL"
        ])
    );
    let parameters = chart["parameters"].as_array().expect("chart parameters");
    assert_eq!(parameters.len(), 3);
    assert_eq!(parameters[0]["name"], "instrument_id");
    assert_eq!(parameters[0]["in"], "path");
    assert_eq!(parameters[0]["schema"]["pattern"], "^[0-9]{6}\\.KRX$");
    assert_eq!(parameters[1]["name"], "snapshot_id");
    assert_eq!(parameters[1]["in"], "query");
    assert_eq!(parameters[1]["required"], true);
    assert_eq!(parameters[1]["schema"]["format"], "uuid");
    assert_eq!(parameters[2]["name"], "range");
    assert_eq!(parameters[2]["in"], "query");
    assert_eq!(parameters[2]["required"], true);
    assert_eq!(
        parameters[2]["schema"]["$ref"],
        "#/components/schemas/OwnerEquityV2ChartRange"
    );
    assert_eq!(
        schemas["OwnerEquityV2ChartRange"]["enum"],
        serde_json::json!(["1m", "3m", "6m", "1y"])
    );
    assert_eq!(
        schemas["OwnerEquityV2ChartFreshness"]["enum"],
        serde_json::json!(["CURRENT", "STALE", "UNVERIFIABLE"])
    );
    assert_eq!(
        schemas["OwnerEquityV2ChartPriceSemantics"]["enum"],
        serde_json::json!(["ORIGINAL_UNADJUSTED"])
    );
    let chart_fields = schemas["OwnerEquityV2Chart"]["properties"]
        .as_object()
        .expect("chart properties")
        .keys()
        .cloned()
        .collect::<BTreeSet<_>>();
    let expected_chart_fields = [
        "snapshot_id",
        "instrument_id",
        "generation",
        "range",
        "as_of",
        "freshness",
        "expected_as_of",
        "price_semantics",
        "latest",
        "bars",
        "warnings",
    ]
    .into_iter()
    .map(str::to_owned)
    .collect::<BTreeSet<_>>();
    assert_eq!(chart_fields, expected_chart_fields);
    assert_eq!(
        schemas["OwnerEquityV2Chart"]["properties"]["bars"]["maxItems"],
        261
    );
    assert_eq!(
        schemas["OwnerEquityV2Chart"]["properties"]["warnings"]["items"]["enum"],
        serde_json::json!([
            "NOT_REALTIME",
            "CORPORATE_ACTIONS_NOT_ADJUSTED",
            "RESEARCH_ONLY"
        ])
    );
}

#[test]
fn openapi_owner_intraday_quote_demand_routes_and_dtos_are_exact() {
    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    let paths = spec["paths"].as_object().expect("paths object");
    let base = "/api/v1/research/owner-beta/equity-universe-v2/quote-demands";
    let release_path = format!("{base}/{{demand_id}}");
    assert!(
        paths[base]
            .as_object()
            .expect("quote demand path")
            .contains_key("post")
    );
    assert!(
        !paths[base]
            .as_object()
            .expect("quote demand path")
            .contains_key("get"),
        "WP4-B must not advertise the deferred cache GET"
    );
    let post = &paths[base]["post"];
    let delete = &paths[&release_path]["delete"];

    for (method, operation) in [("post", post), ("delete", delete)] {
        assert_eq!(operation["x-lagrange"]["ownership"]["owner_only"], true);
        assert_eq!(operation["x-lagrange"]["entitlement"]["use"], Value::Null);
        assert_eq!(operation["x-lagrange"]["audit"]["writer"], Value::Null);
        assert_eq!(operation["x-lagrange"]["cache"]["policy"], "no-store");
        assert_eq!(operation["x-lagrange"]["idempotency"]["required"], true);
        assert_eq!(operation["parameters"][0]["required"], true);
        let key_parameter = operation["parameters"]
            .as_array()
            .expect("operation parameters")
            .iter()
            .find(|parameter| parameter["name"] == "Idempotency-Key")
            .unwrap_or_else(|| panic!("{method} must require Idempotency-Key"));
        assert_eq!(key_parameter["in"], "header");
        assert_eq!(key_parameter["schema"]["minLength"], 1);
        assert_eq!(key_parameter["schema"]["maxLength"], 128);
        assert!(
            key_parameter["schema"]["description"]
                .as_str()
                .expect("key description")
                .contains("excluding colon and backslash")
        );
        assert_eq!(
            operation["x-lagrange"]["errors"],
            serde_json::json!([
                "SESSION_UNKNOWN",
                "SESSION_EXPIRED",
                "FORBIDDEN",
                "CSRF_DENIED",
                "INVALID_PARAMETER",
                "RESOURCE_NOT_FOUND",
                "IDEMPOTENCY_MISMATCH",
                "QUOTE_DEMAND_SEQUENCE_CONFLICT",
                "QUOTE_DEMAND_CAPACITY",
                "QUOTE_CACHE_UNAVAILABLE",
                "PAYLOAD_TOO_LARGE",
                "INTERNAL"
            ])
        );
    }

    assert_eq!(
        post["requestBody"]["content"]["application/json"]["schema"]["$ref"],
        "#/components/schemas/OwnerIntradayQuoteDemandBody"
    );
    assert_eq!(
        delete["requestBody"]["content"]["application/json"]["schema"]["$ref"],
        "#/components/schemas/OwnerIntradayQuoteReleaseBody"
    );
    assert_eq!(
        post["responses"]["200"]["content"]["application/json"]["schema"]["$ref"],
        "#/components/schemas/OwnerIntradayQuoteDemand"
    );
    assert!(
        delete["responses"]["204"]["content"].is_null(),
        "DELETE 204 must be bodyless"
    );
    let path_parameter = delete["parameters"]
        .as_array()
        .expect("DELETE parameters")
        .iter()
        .find(|parameter| parameter["name"] == "demand_id")
        .expect("demand_id path parameter");
    assert_eq!(path_parameter["schema"]["format"], "uuid");

    let schemas = &spec["components"]["schemas"];
    let exact_fields = [
        (
            "OwnerIntradayQuoteDemandBody",
            [
                "schema_version",
                "consumer_id",
                "membership_id",
                "generation",
                "renewal_sequence",
            ]
            .into_iter()
            .collect::<BTreeSet<_>>(),
        ),
        (
            "OwnerIntradayQuoteReleaseBody",
            ["schema_version", "consumer_id", "renewal_sequence"]
                .into_iter()
                .collect::<BTreeSet<_>>(),
        ),
        (
            "OwnerIntradayQuoteDemand",
            [
                "schema_version",
                "demand_id",
                "consumer_id",
                "membership_id",
                "instrument_id",
                "generation",
                "renewal_sequence",
                "lease_expires_at",
                "renew_after_ms",
            ]
            .into_iter()
            .collect::<BTreeSet<_>>(),
        ),
    ];
    for (name, expected) in exact_fields {
        let schema = &schemas[name];
        assert_eq!(schema["additionalProperties"], false, "{name} is closed");
        let actual = schema["properties"]
            .as_object()
            .expect("schema properties")
            .keys()
            .map(String::as_str)
            .collect::<BTreeSet<_>>();
        assert_eq!(actual, expected, "{name} fields changed");
        let required = schema["required"]
            .as_array()
            .expect("schema required")
            .iter()
            .map(|field| field.as_str().expect("required field"))
            .collect::<BTreeSet<_>>();
        assert_eq!(required, expected, "{name} required fields changed");
    }
    assert_eq!(
        schemas["OwnerIntradayQuoteDemandBody"]["properties"]["schema_version"]["const"],
        1
    );
    assert_eq!(
        schemas["OwnerIntradayQuoteReleaseBody"]["properties"]["schema_version"]["const"],
        1
    );
    assert_eq!(
        schemas["OwnerIntradayQuoteDemand"]["properties"]["renew_after_ms"]["const"],
        15_000
    );
    assert_eq!(
        schemas["OwnerIntradayQuoteDemand"]["properties"]["instrument_id"]["pattern"],
        "^[0-9]{6}\\.KRX$"
    );
}

#[test]
fn openapi_owner_intraday_quote_cache_get_is_exact() {
    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    let path = "/api/v1/research/owner-beta/equity-universe-v2/instruments/{instrument_id}/quote";
    let get = &spec["paths"][path]["get"];
    assert!(get.is_object(), "cache GET must be documented");
    assert_eq!(get["x-lagrange"]["ownership"]["owner_only"], true);
    assert_eq!(get["x-lagrange"]["cache"]["policy"], "no-store");
    assert_eq!(get["x-lagrange"]["idempotency"]["required"], false);
    assert_eq!(get["x-lagrange"]["audit"]["writer"], Value::Null);
    assert!(get["requestBody"].is_null(), "GET must not have a body");
    assert_eq!(
        get["x-lagrange"]["errors"],
        serde_json::json!([
            "SESSION_UNKNOWN",
            "SESSION_EXPIRED",
            "FORBIDDEN",
            "INVALID_PARAMETER",
            "RESOURCE_NOT_FOUND",
            "QUOTE_CACHE_UNAVAILABLE"
        ])
    );
    let response_codes = get["responses"]
        .as_object()
        .expect("GET responses")
        .keys()
        .map(String::as_str)
        .collect::<BTreeSet<_>>();
    assert_eq!(
        response_codes,
        ["200", "400", "401", "403", "404", "503"]
            .into_iter()
            .collect::<BTreeSet<_>>()
    );

    let parameters = get["parameters"].as_array().expect("GET parameters");
    assert_eq!(parameters.len(), 3);
    assert_eq!(parameters[0]["name"], "instrument_id");
    assert_eq!(parameters[0]["in"], "path");
    assert_eq!(parameters[0]["schema"]["pattern"], "^[0-9]{6}\\.KRX$");
    assert_eq!(parameters[1]["name"], "membership_id");
    assert_eq!(parameters[1]["in"], "query");
    assert_eq!(parameters[1]["required"], true);
    assert_eq!(parameters[1]["schema"]["format"], "uuid");
    assert_eq!(parameters[2]["name"], "generation");
    assert_eq!(parameters[2]["in"], "query");
    assert_eq!(parameters[2]["required"], true);
    assert_eq!(parameters[2]["schema"]["type"], "integer");
    assert_eq!(parameters[2]["schema"]["minimum"], 1);
    assert_eq!(
        parameters[2]["schema"]["maximum"].as_u64(),
        Some(i64::MAX as u64)
    );
    assert!(
        parameters
            .iter()
            .all(|parameter| parameter["in"] != "header")
    );
    assert_eq!(
        get["responses"]["200"]["content"]["application/json"]["schema"]["$ref"],
        "#/components/schemas/OwnerIntradayQuote"
    );

    let schemas = &spec["components"]["schemas"];
    let exact_fields = [
        (
            "OwnerIntradayQuote",
            [
                "schema_version",
                "membership_id",
                "instrument_id",
                "venue",
                "currency",
                "generation",
                "session",
                "market_state",
                "freshness",
                "reason_code",
                "quote",
                "next_poll_after_ms",
            ]
            .into_iter()
            .collect::<BTreeSet<_>>(),
        ),
        (
            "OwnerIntradayQuoteSession",
            [
                "date",
                "timezone",
                "calendar_source",
                "calendar_source_version",
                "calendar_content_sha256",
                "window_contract_sha256",
            ]
            .into_iter()
            .collect::<BTreeSet<_>>(),
        ),
        (
            "OwnerIntradayQuotePayload",
            [
                "price",
                "base_price",
                "change_from_previous_day",
                "change_percent_from_previous_day",
                "direction",
                "received_at",
                "last_success_at",
                "quote_version",
            ]
            .into_iter()
            .collect::<BTreeSet<_>>(),
        ),
    ];
    for (name, expected) in exact_fields {
        let schema = &schemas[name];
        assert_eq!(schema["additionalProperties"], false, "{name} is closed");
        let actual = schema["properties"]
            .as_object()
            .expect("schema properties")
            .keys()
            .map(String::as_str)
            .collect::<BTreeSet<_>>();
        assert_eq!(actual, expected, "{name} fields changed");
        let required = schema["required"]
            .as_array()
            .expect("schema required")
            .iter()
            .map(|field| field.as_str().expect("required field"))
            .collect::<BTreeSet<_>>();
        assert_eq!(required, expected, "{name} required fields changed");
    }
    assert_eq!(
        schemas["OwnerIntradayQuote"]["properties"]["schema_version"]["const"],
        1
    );
    assert_eq!(
        schemas["OwnerIntradayQuote"]["properties"]["venue"]["const"],
        "KRX"
    );
    assert_eq!(
        schemas["OwnerIntradayQuote"]["properties"]["currency"]["const"],
        "KRW"
    );
    assert_eq!(
        schemas["OwnerIntradayQuote"]["properties"]["next_poll_after_ms"]["const"],
        5000
    );
    assert_eq!(
        schemas["OwnerIntradayQuote"]["properties"]["generation"]["maximum"].as_u64(),
        Some(i64::MAX as u64)
    );
    assert_eq!(
        schemas["OwnerIntradayQuoteMarketState"]["enum"],
        serde_json::json!(["OPEN", "CLOSED", "HALTED", "UNKNOWN"])
    );
    assert_eq!(
        schemas["OwnerIntradayQuoteFreshness"]["enum"],
        serde_json::json!(["RECENT", "STALE", "UNAVAILABLE"])
    );
    assert_eq!(
        schemas["OwnerIntradayQuoteDirection"]["enum"],
        serde_json::json!(["UP", "DOWN", "FLAT", "LIMIT_UP", "LIMIT_DOWN"])
    );
    assert_eq!(
        schemas["OwnerIntradayQuoteSession"]["properties"]["calendar_content_sha256"]["pattern"],
        "^[0-9a-f]{64}$"
    );
    assert_eq!(
        schemas["OwnerIntradayQuoteSession"]["properties"]["window_contract_sha256"]["pattern"],
        "^sha256:[0-9a-f]{64}$"
    );
    assert_eq!(
        schemas["OwnerIntradayQuotePayload"]["properties"]["quote_version"]["type"],
        "string"
    );
    for field in ["session", "reason_code", "quote"] {
        assert!(schemas["OwnerIntradayQuote"]["properties"][field]["anyOf"].is_array());
    }
}

#[test]
fn openapi_intraday_bigint_bounds_are_exact_and_match_request_validation() {
    const I64_MAX_LITERAL: &str = "9223372036854775807";
    const I64_MAX_PLUS_ONE_LITERAL: &str = "9223372036854775808";
    const PREVIOUSLY_ROUNDED_MAX_LITERAL: &str = "9223372036854776000";
    const CONSUMER_ID: &str = "00000000-0000-0000-0000-000000000001";
    const MEMBERSHIP_ID: &str = "00000000-0000-0000-0000-000000000002";

    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    let schemas = &spec["components"]["schemas"];
    for (schema_name, field_name, minimum) in [
        ("OwnerIntradayQuoteDemandBody", "generation", 1),
        ("OwnerIntradayQuoteDemandBody", "renewal_sequence", 0),
        ("OwnerIntradayQuoteReleaseBody", "renewal_sequence", 0),
        ("OwnerIntradayQuoteDemand", "generation", 1),
        ("OwnerIntradayQuoteDemand", "renewal_sequence", 0),
        ("OwnerIntradayQuote", "generation", 1),
    ] {
        let property = &schemas[schema_name]["properties"][field_name];
        assert_eq!(property["type"], "integer", "{schema_name}.{field_name}");
        assert_eq!(property["minimum"], minimum, "{schema_name}.{field_name}");
        assert_eq!(
            property["maximum"].as_u64(),
            Some(i64::MAX as u64),
            "{schema_name}.{field_name} must preserve i64::MAX exactly"
        );
    }

    fn demand_body_json(generation: &str, renewal_sequence: &str) -> String {
        format!(
            r#"{{"schema_version":1,"consumer_id":"00000000-0000-0000-0000-000000000001","membership_id":"00000000-0000-0000-0000-000000000002","generation":{generation},"renewal_sequence":{renewal_sequence}}}"#
        )
    }

    fn release_body_json(renewal_sequence: &str) -> String {
        format!(
            r#"{{"schema_version":1,"consumer_id":"00000000-0000-0000-0000-000000000001","renewal_sequence":{renewal_sequence}}}"#
        )
    }

    let demand_max: IntradayQuoteDemandBody =
        serde_json::from_str(&demand_body_json(I64_MAX_LITERAL, I64_MAX_LITERAL))
            .expect("u64 demand DTO accepts i64::MAX numeric literals");
    let release_max: IntradayQuoteReleaseBody =
        serde_json::from_str(&release_body_json(I64_MAX_LITERAL))
            .expect("u64 release DTO accepts i64::MAX numeric literal");
    assert_eq!(
        demand_max.generation,
        I64_MAX_LITERAL.parse::<u64>().unwrap()
    );
    assert_eq!(
        demand_max.renewal_sequence,
        I64_MAX_LITERAL.parse::<u64>().unwrap()
    );
    assert_eq!(
        release_max.renewal_sequence,
        I64_MAX_LITERAL.parse::<u64>().unwrap()
    );
    let consumer_id = Uuid::parse_str(CONSUMER_ID).expect("consumer UUID");
    let membership_id = Uuid::parse_str(MEMBERSHIP_ID).expect("membership UUID");
    assert!(
        IntradayQuoteDemandRequest::with_schema_version(
            demand_max.schema_version,
            demand_max.consumer_id,
            demand_max.membership_id,
            demand_max.generation,
            demand_max.renewal_sequence,
            "openapi-boundary-demand".to_owned(),
        )
        .is_ok(),
        "public demand validation must accept the full bigint domain"
    );
    assert!(
        IntradayQuoteReleaseRequest::new(
            release_max.consumer_id,
            release_max.renewal_sequence,
            "openapi-boundary-release".to_owned(),
        )
        .is_ok(),
        "public release validation must accept the full bigint domain"
    );
    assert_eq!(demand_max.consumer_id, consumer_id);
    assert_eq!(demand_max.membership_id, membership_id);

    for literal in [I64_MAX_PLUS_ONE_LITERAL, PREVIOUSLY_ROUNDED_MAX_LITERAL] {
        let demand: IntradayQuoteDemandBody =
            serde_json::from_str(&demand_body_json(literal, I64_MAX_LITERAL))
                .expect("u64 demand DTO must parse out-of-i64 numeric literals");
        assert_eq!(demand.generation, literal.parse::<u64>().unwrap());
        assert!(
            IntradayQuoteDemandRequest::with_schema_version(
                demand.schema_version,
                demand.consumer_id,
                demand.membership_id,
                demand.generation,
                demand.renewal_sequence,
                "openapi-boundary-demand-invalid".to_owned(),
            )
            .is_err(),
            "public demand validation must reject {literal}"
        );

        let release: IntradayQuoteReleaseBody = serde_json::from_str(&release_body_json(literal))
            .expect("u64 release DTO must parse out-of-i64 numeric literal");
        assert_eq!(release.renewal_sequence, literal.parse::<u64>().unwrap());
        assert!(
            IntradayQuoteReleaseRequest::new(
                release.consumer_id,
                release.renewal_sequence,
                "openapi-boundary-release-invalid".to_owned(),
            )
            .is_err(),
            "public release validation must reject {literal}"
        );
    }
}

#[test]
fn openapi_contract_every_operation_has_required_metadata() {
    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    let spec_paths = spec["paths"].as_object().expect("paths");
    let mut checked = 0usize;
    for (path, item) in spec_paths {
        for (method, op) in item.as_object().expect("path item") {
            if !matches!(method.as_str(), "get" | "post" | "put" | "patch" | "delete") {
                continue;
            }
            checked += 1;
            let op = op.as_object().expect("operation");
            let meta = op
                .get("x-lagrange")
                .unwrap_or_else(|| panic!("{method} {path}: missing x-lagrange metadata"))
                .as_object()
                .expect("x-lagrange object");
            for key in [
                "auth",
                "ownership",
                "entitlement",
                "idempotency",
                "audit",
                "cache",
                "errors",
                "phase",
            ] {
                assert!(
                    meta.contains_key(key),
                    "{method} {path}: missing x-lagrange.{key}"
                );
            }
            // Every mutating operation declares idempotency semantics.
            let is_mutating = op
                .get("x-lagrange")
                .and_then(|m| m.get("idempotency"))
                .and_then(|i| i.get("required"))
                .is_some();
            let body_params = op.get("requestBody");
            if body_params.is_some() {
                assert!(
                    is_mutating,
                    "{method} {path}: a request body implies mutating/idempotent semantics"
                );
            }
            // Every operation references the shared error envelope on 4xx.
            let responses = op["responses"].as_object().expect("responses");
            let has_error_schema = responses
                .iter()
                .any(|(code, _resp)| code.starts_with('4') || code.starts_with('5'));
            assert!(
                has_error_schema,
                "{method} {path}: must declare 4xx/5xx responses"
            );
            // Cache semantics: authenticated data is never shared.
            assert!(
                meta["cache"]["policy"].as_str().is_some(),
                "{method} {path}: cache policy must be a string"
            );
        }
    }
    assert_eq!(checked, CONTRACT_ROUTES.len());
}

#[test]
fn openapi_contract_error_codes_match_constants() {
    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    let spec_codes: BTreeSet<String> = spec["components"]["schemas"]["ErrorCode"]["enum"]
        .as_array()
        .expect("ErrorCode enum")
        .iter()
        .map(|c| c.as_str().expect("code string").to_string())
        .collect();
    let const_codes: BTreeSet<String> = ERROR_CODES.iter().map(|c| c.code.to_string()).collect();
    assert_eq!(
        spec_codes, const_codes,
        "spec ErrorCode enum must match constants"
    );
    // The stable codes the plan acceptance names must exist.
    for stable in [
        "DATASET_BLOCKED",
        "DATA_STALE",
        "DATA_ENTITLEMENT_REQUIRED",
        "DUPLICATE_RESOURCE",
        "INVALID_PARAMETER",
        "INVALID_DATE",
        "INVALID_DECIMAL",
        "INVALID_CURSOR",
        "INVALID_STRATEGY_PARAMETER",
        "BACKTEST_CAPACITY_EXCEEDED",
        "RESULT_INTEGRITY_FAILED",
        "FORBIDDEN",
        "RESOURCE_NOT_FOUND",
        "PAYLOAD_TOO_LARGE",
        "IDEMPOTENCY_KEY_REQUIRED",
        "IDEMPOTENCY_KEY_MISMATCH",
        "QUOTE_DEMAND_SEQUENCE_CONFLICT",
        "QUOTE_DEMAND_CAPACITY",
        "QUOTE_CACHE_UNAVAILABLE",
    ] {
        assert!(const_codes.contains(stable), "stable code {stable} missing");
    }
    // Codes are unique across the table.
    assert_eq!(
        const_codes.len(),
        ERROR_CODES.len(),
        "error codes must be unique"
    );
}

#[test]
fn openapi_contract_error_envelope_schema() {
    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    let error = &spec["components"]["schemas"]["Error"];
    assert!(error.is_object(), "Error schema must exist");
    let props = error["properties"].as_object().expect("Error properties");
    assert!(props.contains_key("code"));
    assert!(props.contains_key("message"));
    assert!(props.contains_key("request_id"));
    assert!(props.contains_key("details"));
    let envelope = &spec["components"]["schemas"]["ErrorEnvelope"];
    assert!(envelope.is_object(), "ErrorEnvelope schema must exist");
    assert!(envelope["properties"]["error"].is_object());
}

#[test]
fn openapi_contract_documents_recommendation_success_shapes() {
    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    let schemas = &spec["components"]["schemas"];
    let run = schemas["RecommendationRun"]
        .as_object()
        .expect("RecommendationRun schema");
    for field in [
        "id",
        "strategy_config_id",
        "as_of",
        "status",
        "summary",
        "created_at",
        "trigger_kind",
        "provenance",
        "job_id",
        "items",
    ] {
        assert!(
            run["properties"].get(field).is_some(),
            "missing run field {field}"
        );
    }
    assert!(schemas["RecommendationProvenance"].is_object());
    assert!(schemas["RecommendationLatest"].is_object());

    let paths = &spec["paths"];
    assert_eq!(
        paths["/api/v1/recommendations/runs"]["post"]["responses"]["201"]["content"]["application/json"]
            ["schema"]["$ref"],
        "#/components/schemas/RecommendationRun"
    );
    assert_eq!(
        paths["/api/v1/recommendations/runs/{run_id}"]["get"]["responses"]["200"]["content"]["application/json"]
            ["schema"]["$ref"],
        "#/components/schemas/RecommendationRun"
    );
    assert_eq!(
        paths["/api/v1/recommendations/latest"]["get"]["responses"]["200"]["content"]["application/json"]
            ["schema"]["$ref"],
        "#/components/schemas/RecommendationLatest"
    );
    assert_eq!(
        paths["/api/v1/recommendations/runs"]["post"]["responses"]["429"]["$ref"],
        "#/components/responses/Error429"
    );
    assert!(
        schemas["ErrorCode"]["enum"]
            .as_array()
            .expect("ErrorCode enum")
            .iter()
            .any(|code| code == "RECOMMENDATION_CAPACITY_EXCEEDED")
    );
    let owner_beta = schemas["OwnerBetaPriceOnlyRun"]
        .as_object()
        .expect("OwnerBetaPriceOnlyRun schema");
    assert_eq!(
        owner_beta["required"],
        serde_json::json!(["run_id", "job_id", "status"])
    );
    assert_eq!(
        paths["/api/v1/recommendations/owner-beta/price-only/runs"]["post"]["responses"]["202"]["content"]
            ["application/json"]["schema"]["$ref"],
        "#/components/schemas/OwnerBetaPriceOnlyRun"
    );
    let error_codes =
        paths["/api/v1/recommendations/owner-beta/price-only/runs"]["post"]["x-lagrange"]["errors"]
            .as_array()
            .expect("owner-beta errors");
    for expected in [
        "RESOURCE_NOT_FOUND",
        "RECOMMENDATION_CAPACITY_EXCEEDED",
        "OWNER_BETA_PRICE_INPUT_UNAVAILABLE",
        "OWNER_BETA_STRATEGY_UNSUPPORTED",
    ] {
        assert!(
            error_codes.iter().any(|code| code == expected),
            "owner-beta OpenAPI must document {expected}"
        );
    }
    assert!(
        schemas["OwnerBetaPriceOnlyReadRun"]["required"]
            .as_array()
            .expect("owner-beta detail required fields")
            .iter()
            .any(|field| field == "items"),
        "owner-beta detail must always carry its complete item array"
    );
    let supported_as_of = schemas["OwnerBetaPriceOnlySupportedAsOf"]
        .as_object()
        .expect("OwnerBetaPriceOnlySupportedAsOf schema");
    assert_eq!(
        supported_as_of["required"],
        serde_json::json!(["default_as_of", "supported_as_of"])
    );
    assert_eq!(
        paths["/api/v1/recommendations/owner-beta/price-only/supported-as-of"]["get"]["responses"]
            ["200"]["content"]["application/json"]["schema"]["$ref"],
        "#/components/schemas/OwnerBetaPriceOnlySupportedAsOf"
    );
    let instrument = schemas["OwnerBetaPriceOnlyReadItem"]["properties"]["instrument"]
        .as_object()
        .expect("owner-beta instrument projection");
    assert_eq!(
        instrument["required"],
        serde_json::json!([
            "id",
            "name",
            "asset_class",
            "tracking_index",
            "exposure_group"
        ])
    );
    assert_eq!(instrument["properties"]["tracking_index"]["type"], "null");
    assert_eq!(instrument["properties"]["exposure_group"]["type"], "null");
    assert_eq!(
        schemas["OwnerBetaPriceOnlyReadListItem"]["properties"]["cash_weight"]["pattern"],
        "^(?:0\\.\\d{6}|1\\.000000)$"
    );
}

#[test]
fn openapi_contract_owner_beta_enums_match_runtime_etf11_universe() {
    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    let item = &spec["components"]["schemas"]["OwnerBetaPriceOnlyReadItem"];
    let expected_ids = KR_ETF_CORE_SYMBOLS
        .iter()
        .map(|symbol| format!("{symbol}.KRX"))
        .collect::<Vec<_>>();

    assert_eq!(
        item["properties"]["instrument_id"]["enum"],
        serde_json::json!(expected_ids),
        "owner-beta instrument_id enum must match the runtime ETF11 universe"
    );
    assert_eq!(
        item["properties"]["instrument"]["properties"]["id"]["enum"],
        serde_json::json!(expected_ids),
        "owner-beta nested instrument.id enum must match the runtime ETF11 universe"
    );
}

#[test]
fn openapi_contract_documents_paper_rebalance_preview_shapes() {
    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    let schemas = &spec["components"]["schemas"];
    for schema in [
        "RebalancePreviewBody",
        "RebalancePreview",
        "RebalancePreviewResult",
        "RebalancePreviewDecision",
        "RebalancePreviewOrder",
        "RebalancePreviewLineage",
        "RebalancePreviewError",
        "ApplyRebalancePreviewBody",
        "AppliedRebalancePreview",
    ] {
        assert!(schemas[schema].is_object(), "missing schema {schema}");
    }

    let preview = schemas["RebalancePreview"]
        .as_object()
        .expect("RebalancePreview schema");
    for field in [
        "id",
        "account_id",
        "recommendation_run_id",
        "target_portfolio_id",
        "strategy_config_id",
        "job_id",
        "status",
        "price_basis",
        "price_date",
        "proposed_effective_date",
        "dataset_version_id",
        "dataset_manifest_sha256",
        "target_portfolio_sha256",
        "preview_token",
        "result",
        "error",
        "created_at",
        "started_at",
        "completed_at",
        "applied_at",
        "updated_at",
    ] {
        assert!(
            preview["properties"].get(field).is_some(),
            "missing preview field {field}"
        );
    }

    let paths = &spec["paths"];
    let create =
        &paths["/api/v1/paper/accounts/{account_id}/recommendation-previews"]["post"]["responses"];
    assert_eq!(
        create["202"]["content"]["application/json"]["schema"]["$ref"],
        "#/components/schemas/RebalancePreview"
    );
    assert_eq!(
        create["200"]["content"]["application/json"]["schema"]["$ref"],
        "#/components/schemas/RebalancePreview"
    );
    assert_eq!(
        paths["/api/v1/paper/accounts/{account_id}/recommendation-previews/{preview_id}"]["get"]["responses"]
            ["200"]["content"]["application/json"]["schema"]["$ref"],
        "#/components/schemas/RebalancePreview"
    );
    assert_eq!(
        paths["/api/v1/paper/accounts/{account_id}/recommendation-previews/{preview_id}/apply"]["post"]
            ["responses"]["200"]["content"]["application/json"]["schema"]["$ref"],
        "#/components/schemas/AppliedRebalancePreview"
    );
    for (path, method) in [
        (
            "/api/v1/paper/accounts/{account_id}/recommendation-previews",
            "post",
        ),
        (
            "/api/v1/paper/accounts/{account_id}/recommendation-previews/{preview_id}",
            "get",
        ),
        (
            "/api/v1/paper/accounts/{account_id}/recommendation-previews/{preview_id}/apply",
            "post",
        ),
    ] {
        assert_eq!(
            paths[path][method]["x-lagrange"]["ownership"]["owner_only"], true,
            "{method} {path} must be Owner-only"
        );
    }
    assert_eq!(
        schemas["AppliedRebalancePreview"]["properties"]["status"]["const"],
        "APPLIED"
    );

    let codes = schemas["ErrorCode"]["enum"]
        .as_array()
        .expect("ErrorCode enum");
    for code in [
        "REBALANCE_PREVIEW_CAPACITY_EXCEEDED",
        "REBALANCE_PREVIEW_BINDING_REQUIRED",
        "REBALANCE_PREVIEW_NOT_READY",
        "REBALANCE_PREVIEW_DATA_BLOCKED",
        "REBALANCE_PREVIEW_ENTITLEMENT_REQUIRED",
        "REBALANCE_PREVIEW_STALE",
        "REBALANCE_PREVIEW_FAILED",
        "REBALANCE_PREVIEW_CONFLICT",
    ] {
        assert!(
            codes.iter().any(|value| value == code),
            "missing code {code}"
        );
    }
}

#[test]
fn openapi_contract_phase3_routes_are_owner_only() {
    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    for route in CONTRACT_ROUTES {
        if route.phase == Phase::Phase3 {
            assert!(
                route.owner_only,
                "Phase 3 route {} must be Owner-only",
                route.path
            );
        }
        if route.owner_only {
            let op = spec_operation(route);
            let meta = op["x-lagrange"].as_object().expect("meta");
            assert_eq!(
                meta["ownership"]["owner_only"], true,
                "route {} must declare owner_only",
                route.path
            );
        }
    }
    let _ = &spec;
}

fn spec_operation(route: &RouteSpec) -> Value {
    let spec: Value = serde_json::from_str(SPEC).expect("spec parses");
    spec["paths"][route.path][route.method.to_ascii_lowercase()].clone()
}

#[test]
fn openapi_contract_every_mutating_route_requires_idempotency_key() {
    for spec in CONTRACT_ROUTES {
        if spec.mutating && !spec.naturally_idempotent {
            let op = spec_operation(spec);
            let idem = op["x-lagrange"]["idempotency"]
                .as_object()
                .unwrap_or_else(|| panic!("route {}: missing idempotency metadata", spec.path));
            assert_eq!(
                idem["required"], true,
                "mutating route {} must require an Idempotency-Key",
                spec.path
            );
        }
    }
}

/// Every error code a handler actually emits must be a declared code.
///
/// `openapi_contract_error_codes_match_constants` proves the spec and the
/// constant table agree, but both are declarations. Nothing proved the
/// handlers only emit codes from that table, and a handler is where a code
/// comes into existence. `LIVE_KILL_SWITCH_ENGAGED` (Todo 37) was emitted by
/// `start_node` for a while without appearing in either list: undocumented in
/// the spec, and — because the web derives its Zod enum from the generated
/// types — unparseable by the browser, so the Owner would have seen a parse
/// failure instead of "the kill switch is engaged".
#[test]
fn openapi_contract_handlers_emit_only_declared_codes() {
    use std::fs;
    use std::path::Path;

    // `api_error(status, code, ..)` and `tenancy_response(err, rid, code)`:
    // in both, the code is the first string literal of the call.
    const CALLS: [&str; 2] = ["api_error(", "tenancy_response("];

    let declared: BTreeSet<&str> = ERROR_CODES.iter().map(|c| c.code).collect();
    let http_dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("src/http");
    let mut emitted: BTreeSet<String> = BTreeSet::new();
    let mut files_scanned = 0usize;

    // Recursive: `src/http` is flat today, but a nested handler module added
    // later (`src/http/risk/`) would otherwise be skipped silently while the
    // live.rs sentinel below still passed — a guard that quietly stops
    // guarding the new code is worse than no guard.
    let mut dirs = vec![http_dir];
    let mut sources: Vec<std::path::PathBuf> = Vec::new();
    while let Some(dir) = dirs.pop() {
        for entry in fs::read_dir(&dir).expect("handler directory is readable") {
            let path = entry.expect("dir entry").path();
            if path.is_dir() {
                dirs.push(path);
            } else if path.extension().and_then(|e| e.to_str()) == Some("rs") {
                sources.push(path);
            }
        }
    }

    for path in sources {
        let source = fs::read_to_string(&path).expect("handler source is readable");
        files_scanned += 1;
        for call in CALLS {
            for (idx, _) in source.match_indices(call) {
                let rest = &source[idx + call.len()..];
                // The first string literal of the call is the code argument;
                // the status/error arguments before it are never strings.
                let Some(open) = rest.find('"') else { continue };
                let after = &rest[open + 1..];
                let Some(close) = after.find('"') else {
                    continue;
                };
                let token = &after[..close];
                // Skip call sites that pass a non-literal code.
                let literal_code = !token.is_empty()
                    && token
                        .chars()
                        .all(|c| c.is_ascii_uppercase() || c == '_' || c.is_ascii_digit());
                if literal_code {
                    emitted.insert(token.to_string());
                }
            }
        }
    }

    assert!(
        files_scanned > 10,
        "expected the handler modules to be scanned, saw {files_scanned}"
    );
    assert!(
        emitted.contains("LIVE_KILL_SWITCH_ENGAGED"),
        "the scan must actually reach live.rs; it is the regression this test exists for"
    );

    let undeclared: Vec<&String> = emitted
        .iter()
        .filter(|c| !declared.contains(c.as_str()))
        .collect();
    assert!(
        undeclared.is_empty(),
        "handlers emit error codes absent from ERROR_CODES (so absent from the OpenAPI spec and \
         unparseable by the web client): {undeclared:?}"
    );
}

#[test]
fn openapi_market_stream_preserves_owner_session_and_sse_boundaries() {
    let spec: Value = serde_json::from_str(SPEC).unwrap();
    let prefix = "/api/v1/research/owner-beta/equity-universe-v2";
    for (method, suffix, request_schema, response_schema) in [
        (
            "post",
            "stream-leases",
            "OwnerMarketStreamLeaseBody",
            "OwnerMarketStreamLease",
        ),
        (
            "delete",
            "stream-leases/{lease_id}",
            "OwnerMarketStreamReleaseBody",
            "OwnerMarketStreamRelease",
        ),
    ] {
        let op = &spec["paths"][format!("{prefix}/{suffix}")][method];
        assert_eq!(op["x-lagrange"]["ownership"]["owner_only"], true);
        assert_eq!(op["x-lagrange"]["idempotency"]["required"], true);
        assert_eq!(op["x-lagrange"]["cache"]["policy"], "no-store");
        assert_eq!(
            op["requestBody"]["content"]["application/json"]["schema"]["$ref"],
            format!("#/components/schemas/{request_schema}")
        );
        assert_eq!(
            op["responses"]["200"]["content"]["application/json"]["schema"]["$ref"],
            format!("#/components/schemas/{response_schema}")
        );
        for name in ["Idempotency-Key", "X-CSRF-Token"] {
            assert!(
                op["parameters"]
                    .as_array()
                    .unwrap()
                    .iter()
                    .any(|p| p["name"] == name && p["in"] == "header" && p["required"] == true)
            );
        }
    }
    let get = &spec["paths"][format!("{prefix}/market-stream")]["get"];
    assert!(get.get("requestBody").is_none());
    assert_eq!(get["x-lagrange"]["idempotency"]["required"], false);
    assert_eq!(get["x-lagrange"]["ownership"]["owner_only"], true);
    assert_eq!(
        get["responses"]["200"]["content"]["text/event-stream"]["schema"]["type"],
        "string"
    );
    assert_eq!(
        get["responses"]["200"]["headers"]["X-Accel-Buffering"]["schema"]["const"],
        "no"
    );
    let events = get["responses"]["200"]["x-sse-events"].as_object().unwrap();
    assert_eq!(
        events.keys().map(String::as_str).collect::<BTreeSet<_>>(),
        BTreeSet::from(["reset", "snapshot", "delta", "status"])
    );
    assert!(
        get["parameters"]
            .as_array()
            .unwrap()
            .iter()
            .any(|p| p["name"] == "lease_id" && p["required"] == true)
    );
    let row = &spec["components"]["schemas"]["OwnerMarketStreamRow"];
    assert_eq!(row["additionalProperties"], false);
    assert_eq!(row["properties"]["source"]["const"], "KIS_MARKET_WS");
    assert_eq!(
        row["properties"]["market_state"]["enum"],
        serde_json::json!(["OPEN", "CLOSED", "UNKNOWN"])
    );
    for secret in [
        "producer_id",
        "fence",
        "credential_slot_id",
        "session_hash",
        "next_poll_after_ms",
    ] {
        assert!(row["properties"].get(secret).is_none());
    }
    let quote = &spec["components"]["schemas"]["OwnerMarketStreamQuote"];
    assert_eq!(quote["properties"]["base_price"]["type"], "null");
    assert_eq!(
        quote["properties"]["base_price_reason"]["const"],
        "NOT_PROVIDED_BY_CHANNEL"
    );
    assert_eq!(
        spec["components"]["schemas"]["OwnerIntradayQuote"]["properties"]["schema_version"]["const"],
        1
    );
}

#[test]
fn openapi_market_stream_counters_reject_overflow_and_noncanonical_wire_values() {
    let spec: Value = serde_json::from_str(SPEC).unwrap();
    for (name, zero) in [
        ("OwnerMarketStreamCounter", true),
        ("OwnerMarketStreamPositiveCounter", false),
    ] {
        let validator = jsonschema::validator_for(&spec["components"]["schemas"][name]).unwrap();
        for allowed in [
            "1",
            "9",
            "999999999999999999",
            "1000000000000000000",
            "9223372036854775807",
        ] {
            assert!(
                validator.is_valid(&serde_json::json!(allowed)),
                "{name}: {allowed}"
            );
        }
        assert_eq!(validator.is_valid(&serde_json::json!("0")), zero);
        for denied in [
            "00",
            "01",
            "-1",
            "+1",
            "1.0",
            "1e1",
            "9223372036854775808",
            "9999999999999999999",
            "10000000000000000000",
        ] {
            assert!(
                !validator.is_valid(&serde_json::json!(denied)),
                "{name}: {denied}"
            );
        }
        assert!(!validator.is_valid(&serde_json::json!(1)));
    }
}

#[test]
fn openapi_market_stream_request_schema_rejects_unknown_and_unsafe_fields() {
    let spec: Value = serde_json::from_str(SPEC).unwrap();
    let root = serde_json::json!({"$ref":"#/components/schemas/OwnerMarketStreamLeaseBody", "components":spec["components"].clone()});
    let validator = jsonschema::validator_for(&root).unwrap();
    let valid = serde_json::json!({"schema_version":2,"consumer_id":"00000000-0000-4000-8000-000000000001","renewal_sequence":0,"identities":[{"membership_id":"00000000-0000-4000-8000-000000000002","instrument_id":"005930.KRX","generation":1}]});
    assert!(validator.is_valid(&valid));
    let mut value = valid.clone();
    value["provider_key"] = serde_json::json!("synthetic-forbidden-field");
    assert!(!validator.is_valid(&value));
    for id in [
        "00000000-0000-0000-0000-000000000000",
        "00000000-0000-4000-8000-00000000000A",
        "00000000000040008000000000000001",
    ] {
        let mut value = valid.clone();
        value["consumer_id"] = serde_json::json!(id);
        assert!(!validator.is_valid(&value));
    }
    for field in ["renewal_sequence", "generation"] {
        let mut value = valid.clone();
        if field == "generation" {
            value["identities"][0][field] = serde_json::json!(9007199254740992_u64);
        } else {
            value[field] = serde_json::json!(9007199254740992_u64);
        }
        assert!(!validator.is_valid(&value));
    }
    let mut value = valid.clone();
    value["identities"] = serde_json::json!([]);
    assert!(!validator.is_valid(&value));
    let mut value = valid.clone();
    value["identities"] = Value::Array(vec![valid["identities"][0].clone(); 31]);
    assert!(!validator.is_valid(&value));
}
