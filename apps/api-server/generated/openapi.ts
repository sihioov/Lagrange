export interface paths {
    "/api/v1/research/owner-beta/equity-universe-v2/stream-leases": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * POST /api/v1/research/owner-beta/equity-universe-v2/stream-leases
         * @description Schema 2 only. Configured same origin, Owner cookie session and current database authorization are required. Authentication precedes semantic parsing. Legacy schema-1 quote routes are unchanged.
         */
        post: operations["post__api_v1_research_owner_beta_equity_universe_v2_stream_leases"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/stream-leases/{lease_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * DELETE /api/v1/research/owner-beta/equity-universe-v2/stream-leases/{lease_id}
         * @description Schema 2 only. Configured same origin, Owner cookie session and current database authorization are required. Authentication precedes semantic parsing. Legacy schema-1 quote routes are unchanged.
         */
        delete: operations["delete__api_v1_research_owner_beta_equity_universe_v2_stream_leases__lease_id_"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/market-stream": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * GET /api/v1/research/owner-beta/equity-universe-v2/market-stream
         * @description Schema 2 only. Configured same origin, Owner cookie session and current database authorization are required. Authentication precedes semantic parsing. Legacy schema-1 quote routes are unchanged.
         */
        get: operations["get__api_v1_research_owner_beta_equity_universe_v2_market_stream"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/service-status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/admin/service-status */
        get: operations["get__api_v1_admin_service_status"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/session": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/auth/session */
        get: operations["get__api_v1_auth_session"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/auth/logout */
        post: operations["post__api_v1_auth_logout"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/csrf": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/auth/csrf */
        get: operations["get__api_v1_auth_csrf"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/step-up-check": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/auth/step-up-check */
        get: operations["get__api_v1_auth_step_up_check"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/strategies": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/strategies */
        get: operations["get__api_v1_strategies"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/strategies/{strategy_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/strategies/{strategy_id} */
        get: operations["get__api_v1_strategies__strategy_id_"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/strategies/{strategy_id}/configs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/strategies/{strategy_id}/configs */
        post: operations["post__api_v1_strategies__strategy_id__configs"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/strategy-configs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/strategy-configs */
        get: operations["get__api_v1_strategy_configs"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/strategy-configs/{config_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/strategy-configs/{config_id} */
        get: operations["get__api_v1_strategy_configs__config_id_"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** PATCH /api/v1/strategy-configs/{config_id} */
        patch: operations["patch__api_v1_strategy_configs__config_id_"];
        trace?: never;
    };
    "/api/v1/recommendations/owner-beta/price-only/daily-state": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/recommendations/owner-beta/price-only/daily-state */
        get: operations["get__api_v1_recommendations_owner_beta_price_only_daily_state"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/recommendations/owner-beta/price-only/vts-handoff": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/recommendations/owner-beta/price-only/vts-handoff */
        post: operations["post__api_v1_recommendations_owner_beta_price_only_vts_handoff"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/recommendations/owner-beta/paper-balance/read": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * POST /api/v1/recommendations/owner-beta/paper-balance/read
         * @description Bodyless manual read from the fixed private IPv4 loopback VTS service. No broker request is made by Lagrange; the service token is server-only. Responses are private and no-store.
         */
        post: operations["post__api_v1_recommendations_owner_beta_paper_balance_read"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/recommendations/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/recommendations/runs */
        get: operations["get__api_v1_recommendations_runs"];
        put?: never;
        /** POST /api/v1/recommendations/runs */
        post: operations["post__api_v1_recommendations_runs"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/recommendations/owner-beta/price-only/supported-as-of": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/recommendations/owner-beta/price-only/supported-as-of */
        get: operations["get__api_v1_recommendations_owner_beta_price_only_supported_as_of"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/recommendations/owner-beta/price-only/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/recommendations/owner-beta/price-only/runs */
        get: operations["get__api_v1_recommendations_owner_beta_price_only_runs"];
        put?: never;
        /** POST /api/v1/recommendations/owner-beta/price-only/runs */
        post: operations["post__api_v1_recommendations_owner_beta_price_only_runs"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/recommendations/owner-beta/price-only/runs/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/recommendations/owner-beta/price-only/runs/{run_id} */
        get: operations["get__api_v1_recommendations_owner_beta_price_only_runs__run_id_"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/recommendations/runs/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/recommendations/runs/{run_id} */
        get: operations["get__api_v1_recommendations_runs__run_id_"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/recommendations/latest": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/recommendations/latest */
        get: operations["get__api_v1_recommendations_latest"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-price-signals/latest": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/research/owner-beta/equity-price-signals/latest */
        get: operations["get__api_v1_research_owner_beta_equity_price_signals_latest"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-price-signals/screen": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/research/owner-beta/equity-price-signals/screen */
        post: operations["post__api_v1_research_owner_beta_equity_price_signals_screen"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-price-signals/instruments/{instrument_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/research/owner-beta/equity-price-signals/instruments/{instrument_id} */
        get: operations["get__api_v1_research_owner_beta_equity_price_signals_instruments__instrument_id_"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/memberships": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/research/owner-beta/equity-universe-v2/memberships */
        get: operations["get__api_v1_research_owner_beta_equity_universe_v2_memberships"];
        put?: never;
        /** POST /api/v1/research/owner-beta/equity-universe-v2/memberships */
        post: operations["post__api_v1_research_owner_beta_equity_universe_v2_memberships"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/memberships/{membership_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/research/owner-beta/equity-universe-v2/memberships/{membership_id} */
        get: operations["get__api_v1_research_owner_beta_equity_universe_v2_memberships__membership_id_"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/memberships/{membership_id}/retry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/research/owner-beta/equity-universe-v2/memberships/{membership_id}/retry */
        post: operations["post__api_v1_research_owner_beta_equity_universe_v2_memberships__membership_id__retry"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/memberships/{membership_id}/disable": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/research/owner-beta/equity-universe-v2/memberships/{membership_id}/disable */
        post: operations["post__api_v1_research_owner_beta_equity_universe_v2_memberships__membership_id__disable"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/quote-demands": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/research/owner-beta/equity-universe-v2/quote-demands */
        post: operations["post__api_v1_research_owner_beta_equity_universe_v2_quote_demands"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/quote-demands/{demand_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** DELETE /api/v1/research/owner-beta/equity-universe-v2/quote-demands/{demand_id} */
        delete: operations["delete__api_v1_research_owner_beta_equity_universe_v2_quote_demands__demand_id_"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/instruments/{instrument_id}/quote": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/research/owner-beta/equity-universe-v2/instruments/{instrument_id}/quote */
        get: operations["get__api_v1_research_owner_beta_equity_universe_v2_instruments__instrument_id__quote"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/signals/latest": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/research/owner-beta/equity-universe-v2/signals/latest */
        get: operations["get__api_v1_research_owner_beta_equity_universe_v2_signals_latest"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/signals/screen": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/research/owner-beta/equity-universe-v2/signals/screen */
        post: operations["post__api_v1_research_owner_beta_equity_universe_v2_signals_screen"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/signals/instruments/{instrument_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/research/owner-beta/equity-universe-v2/signals/instruments/{instrument_id} */
        get: operations["get__api_v1_research_owner_beta_equity_universe_v2_signals_instruments__instrument_id_"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/signals/instruments/{instrument_id}/chart": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/research/owner-beta/equity-universe-v2/signals/instruments/{instrument_id}/chart */
        get: operations["get__api_v1_research_owner_beta_equity_universe_v2_signals_instruments__instrument_id__chart"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/daily/state": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/research/owner-beta/equity-universe-v2/daily/state */
        get: operations["get__api_v1_research_owner_beta_equity_universe_v2_daily_state"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/daily/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** PUT /api/v1/research/owner-beta/equity-universe-v2/daily/settings */
        put: operations["put__api_v1_research_owner_beta_equity_universe_v2_daily_settings"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/daily/publications": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/research/owner-beta/equity-universe-v2/daily/publications */
        get: operations["get__api_v1_research_owner_beta_equity_universe_v2_daily_publications"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/research/owner-beta/equity-universe-v2/daily/publications/{publication_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/research/owner-beta/equity-universe-v2/daily/publications/{publication_id} */
        get: operations["get__api_v1_research_owner_beta_equity_universe_v2_daily_publications__publication_id_"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/candidates/feed/latest": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/candidates/feed/latest */
        get: operations["get__api_v1_candidates_feed_latest"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/candidates/feed/{date}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/candidates/feed/{date} */
        get: operations["get__api_v1_candidates_feed__date_"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/stocks/{instrument_id}/analysis": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/stocks/{instrument_id}/analysis */
        get: operations["get__api_v1_stocks__instrument_id__analysis"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/screener/query": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/screener/query */
        post: operations["post__api_v1_screener_query"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/screener/screens": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/screener/screens */
        get: operations["get__api_v1_screener_screens"];
        put?: never;
        /** POST /api/v1/screener/screens */
        post: operations["post__api_v1_screener_screens"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/screener/screens/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/screener/screens/{id} */
        get: operations["get__api_v1_screener_screens__id_"];
        /** PUT /api/v1/screener/screens/{id} */
        put: operations["put__api_v1_screener_screens__id_"];
        post?: never;
        /** DELETE /api/v1/screener/screens/{id} */
        delete: operations["delete__api_v1_screener_screens__id_"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/backtests": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/backtests */
        get: operations["get__api_v1_backtests"];
        put?: never;
        /** POST /api/v1/backtests */
        post: operations["post__api_v1_backtests"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/backtests/owner-beta/price-only/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/backtests/owner-beta/price-only/runs */
        get: operations["get__api_v1_backtests_owner_beta_price_only_runs"];
        put?: never;
        /** POST /api/v1/backtests/owner-beta/price-only/runs */
        post: operations["post__api_v1_backtests_owner_beta_price_only_runs"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/backtests/owner-beta/price-only/runs/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/backtests/owner-beta/price-only/runs/{run_id} */
        get: operations["get__api_v1_backtests_owner_beta_price_only_runs__run_id_"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/backtests/owner-beta/price-only/runs/{run_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/backtests/owner-beta/price-only/runs/{run_id}/cancel */
        post: operations["post__api_v1_backtests_owner_beta_price_only_runs__run_id__cancel"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/backtests/owner-beta/price-only/runs/{run_id}/pair": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/backtests/owner-beta/price-only/runs/{run_id}/pair */
        get: operations["get__api_v1_backtests_owner_beta_price_only_runs__run_id__pair"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/backtests/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/backtests/{run_id} */
        get: operations["get__api_v1_backtests__run_id_"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/backtests/{run_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/backtests/{run_id}/cancel */
        post: operations["post__api_v1_backtests__run_id__cancel"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/backtests/{run_id}/metrics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/backtests/{run_id}/metrics */
        get: operations["get__api_v1_backtests__run_id__metrics"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/backtests/{run_id}/equity": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/backtests/{run_id}/equity */
        get: operations["get__api_v1_backtests__run_id__equity"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/backtests/{run_id}/trades": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/backtests/{run_id}/trades */
        get: operations["get__api_v1_backtests__run_id__trades"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/backtests/{run_id}/robustness": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/backtests/{run_id}/robustness */
        post: operations["post__api_v1_backtests__run_id__robustness"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/backtests/compare": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/backtests/compare */
        post: operations["post__api_v1_backtests_compare"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/owner-beta/state": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * GET /api/v1/paper/owner-beta/state
         * @description Owner-only state read. When Owner-beta Paper is disabled, returns a typed DISABLED state without reading the database or runtime config. An ENABLED control is projected as BLOCKED if the protected API runtime and Current binding do not match its Owner, account, strategy, epoch, cohort, and process-config digest; this read does not mutate control state.
         */
        get: operations["get__api_v1_paper_owner_beta_state"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/owner-beta/consent": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * POST /api/v1/paper/owner-beta/consent
         * @description Owner-only explicit consent event. Consent grants recheck Paper and recommendation rights; revocation remains possible after rights withdrawal. Consent does not activate Paper.
         */
        post: operations["post__api_v1_paper_owner_beta_consent"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/owner-beta/previews": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * POST /api/v1/paper/owner-beta/previews
         * @description Queues a Daily T-close preview for the bound Owner account. The API selects all runtime and source pins; clients cannot submit them.
         */
        post: operations["post__api_v1_paper_owner_beta_previews"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/owner-beta/previews/{preview_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * GET /api/v1/paper/owner-beta/previews/{preview_id}
         * @description Owner-scoped computed Paper preview with strict Daily lineage and persisted calculation output.
         */
        get: operations["get__api_v1_paper_owner_beta_previews__preview_id_"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/owner-beta/previews/{preview_id}/apply": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * POST /api/v1/paper/owner-beta/previews/{preview_id}/apply
         * @description Applies a computed MANUAL preview only after current protected runtime, rights, account, source, token and epoch checks. No fill is created here.
         */
        post: operations["post__api_v1_paper_owner_beta_previews__preview_id__apply"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/owner-beta/sessions/{pending_target_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * GET /api/v1/paper/owner-beta/sessions/{pending_target_id}
         * @description Owner-scoped Paper session detail with actual processing and valuation observations; incomparable backtest results are not copied into Paper.
         */
        get: operations["get__api_v1_paper_owner_beta_sessions__pending_target_id_"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/accounts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/paper/accounts */
        get: operations["get__api_v1_paper_accounts"];
        put?: never;
        /** POST /api/v1/paper/accounts */
        post: operations["post__api_v1_paper_accounts"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/accounts/{account_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/paper/accounts/{account_id} */
        get: operations["get__api_v1_paper_accounts__account_id_"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/accounts/{account_id}/bind-strategy": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/paper/accounts/{account_id}/bind-strategy */
        post: operations["post__api_v1_paper_accounts__account_id__bind_strategy"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/accounts/{account_id}/recommendation-previews": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/paper/accounts/{account_id}/recommendation-previews */
        post: operations["post__api_v1_paper_accounts__account_id__recommendation_previews"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/accounts/{account_id}/recommendation-previews/{preview_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/paper/accounts/{account_id}/recommendation-previews/{preview_id} */
        get: operations["get__api_v1_paper_accounts__account_id__recommendation_previews__preview_id_"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/accounts/{account_id}/recommendation-previews/{preview_id}/apply": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/paper/accounts/{account_id}/recommendation-previews/{preview_id}/apply */
        post: operations["post__api_v1_paper_accounts__account_id__recommendation_previews__preview_id__apply"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/accounts/{account_id}/orders": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/paper/accounts/{account_id}/orders */
        get: operations["get__api_v1_paper_accounts__account_id__orders"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/accounts/{account_id}/positions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/paper/accounts/{account_id}/positions */
        get: operations["get__api_v1_paper_accounts__account_id__positions"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/accounts/{account_id}/equity": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/paper/accounts/{account_id}/equity */
        get: operations["get__api_v1_paper_accounts__account_id__equity"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/accounts/{account_id}/performance": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/paper/accounts/{account_id}/performance */
        get: operations["get__api_v1_paper_accounts__account_id__performance"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/accounts/{account_id}/lineage": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/paper/accounts/{account_id}/lineage */
        get: operations["get__api_v1_paper_accounts__account_id__lineage"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/paper/accounts/{account_id}/parity": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/paper/accounts/{account_id}/parity */
        get: operations["get__api_v1_paper_accounts__account_id__parity"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/datasets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/admin/datasets */
        get: operations["get__api_v1_admin_datasets"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/datasets/{dataset_id}/approve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/admin/datasets/{dataset_id}/approve */
        post: operations["post__api_v1_admin_datasets__dataset_id__approve"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/datasets/{dataset_id}/block": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/admin/datasets/{dataset_id}/block */
        post: operations["post__api_v1_admin_datasets__dataset_id__block"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/admin/jobs */
        get: operations["get__api_v1_admin_jobs"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/jobs/{job_id}/retry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/admin/jobs/{job_id}/retry */
        post: operations["post__api_v1_admin_jobs__job_id__retry"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/workers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/admin/workers */
        get: operations["get__api_v1_admin_workers"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/users": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/admin/users */
        get: operations["get__api_v1_admin_users"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/audit-logs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/admin/audit-logs */
        get: operations["get__api_v1_admin_audit_logs"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/notifications/deliveries": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/admin/notifications/deliveries */
        get: operations["get__api_v1_admin_notifications_deliveries"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/notifications": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/notifications */
        get: operations["get__api_v1_notifications"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/notifications/subscriptions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/notifications/subscriptions */
        get: operations["get__api_v1_notifications_subscriptions"];
        /** PUT /api/v1/notifications/subscriptions */
        put: operations["put__api_v1_notifications_subscriptions"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/notifications/test": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/notifications/test */
        post: operations["post__api_v1_notifications_test"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/live/connections": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/admin/live/connections */
        get: operations["get__api_v1_admin_live_connections"];
        put?: never;
        /** POST /api/v1/admin/live/connections */
        post: operations["post__api_v1_admin_live_connections"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/live/orders": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/admin/live/orders */
        post: operations["post__api_v1_admin_live_orders"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/live/connections/{connection_id}/start": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/admin/live/connections/{connection_id}/start */
        post: operations["post__api_v1_admin_live_connections__connection_id__start"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/live/nodes/{node_id}/stop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/admin/live/nodes/{node_id}/stop */
        post: operations["post__api_v1_admin_live_nodes__node_id__stop"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/live/kill-switch/enable": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/admin/live/kill-switch/enable */
        post: operations["post__api_v1_admin_live_kill_switch_enable"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/live/kill-switch/disable": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** POST /api/v1/admin/live/kill-switch/disable */
        post: operations["post__api_v1_admin_live_kill_switch_disable"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/live/reconciliation": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/admin/live/reconciliation */
        get: operations["get__api_v1_admin_live_reconciliation"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/licensing-status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/licensing-status */
        get: operations["get__api_v1_licensing_status"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/metrics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/metrics */
        get: operations["get__api_v1_metrics"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/artifacts/{artifact_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/artifacts/{artifact_id} */
        get: operations["get__api_v1_artifacts__artifact_id_"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/artifacts/{artifact_id}/download": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** GET /api/v1/artifacts/{artifact_id}/download */
        get: operations["get__api_v1_artifacts__artifact_id__download"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** Format: date-time */
        ServiceStatusTimestamp: string;
        /** @enum {string} */
        ServiceStatusStatus: "healthy" | "waiting" | "degraded" | "failed" | "unknown" | "disabled";
        /** @enum {string} */
        ServiceStatusReason: "PROCESS_RUNNING" | "PROCESS_STARTING" | "PROCESS_UNHEALTHY" | "PROCESS_FAILED" | "PROCESS_MISSING" | "PROCESS_INACTIVE" | "HOST_MISSING" | "HOST_STALE" | "HOST_INVALID" | "HOST_FUTURE" | "HOST_TIMEOUT" | "HOST_COMMAND_UNAVAILABLE" | "HOST_PERMISSION_DENIED" | "HOST_DEADLINE" | "HOST_REBOOTED" | "POLICY_MISSING" | "POLICY_MISMATCH" | "UNEXPECTED_ACTIVE" | "TIMER_MISSING" | "TIMER_DISABLED" | "TIMER_INACTIVE" | "NEXT_RUN_MISSING" | "RUN_ACTIVE" | "RUN_FAILED" | "RUN_RESULT_UNKNOWN" | "RUN_HISTORY_EMPTY" | "RUN_OVERDUE" | "DAEMON_MODE_CONFLICT" | "OLD_UNIT_IGNORED" | "DB_TIMEOUT" | "DB_UNAVAILABLE" | "SCHEMA_DRIFT" | "SOURCE_FUTURE" | "QUERY_LIMIT" | "QUEUE_IDLE" | "QUEUE_ACTIVE" | "QUEUE_PENDING" | "QUEUE_DELAYED" | "CLAIM_EXPIRED" | "RECENT_JOB_FAILURE" | "RECOVERED" | "NO_HISTORY" | "CALENDAR_UNAVAILABLE" | "CALENDAR_STALE" | "CALENDAR_LINEAGE_INVALID" | "CALENDAR_COVERAGE_GAP" | "SESSION_WINDOW_UNAVAILABLE" | "SESSION_WINDOW_INVALID" | "SESSION_CLOSED" | "SESSION_PREOPEN" | "NO_ACTIVE_DEMAND" | "PRODUCER_UNAVAILABLE" | "PRODUCER_STALE" | "STREAM_DISCONNECTED" | "STREAM_CONNECTING" | "STREAM_BACKOFF" | "STREAM_GAP" | "QUOTE_PENDING" | "QUOTE_STALE" | "QUOTE_LINEAGE_INVALID" | "INSTRUMENT_HALTED" | "DATA_CURRENT" | "EOD_PENDING" | "EOD_STALE" | "RAW_ONLY" | "DATA_BLOCKED" | "V2_COVERAGE_INCOMPLETE" | "SNAPSHOT_STALE" | "SCHEDULER_DISABLED" | "SCHEDULER_UNAVAILABLE" | "FEATURE_DISABLED" | "NOT_APPLICABLE" | "OBSERVATION_EXPIRED" | "API_UNAVAILABLE" | "EXECUTION_INTERRUPTED" | "AWAITING_FIRST_TRADE" | "CONNECTION_LOST" | "RECONNECT_GAP" | "SUBSCRIPTION_PENDING" | "SUBSCRIPTION_REJECTED" | "SUBSCRIPTION_AMBIGUOUS" | "APPROVAL_UNAVAILABLE" | "BUDGET_EXHAUSTED" | "PIPELINE_LAG" | "WIRE_SCHEMA_MISMATCH" | "PROVIDER_RESPONSE_INVALID" | "QUOTE_VALUE_INVALID" | "MARKET_CLASS_UNSUPPORTED" | "LOCAL_INGRESS_LIMIT" | "RESYNC_REQUIRED" | "ACCESS_REVOKED" | "STREAM_BINDING_UNAVAILABLE";
        ServiceStatusSource: {
            /** @enum {string} */
            result: "ok" | "missing" | "timeout" | "unavailable" | "denied" | "invalid" | "future" | "stale" | "limit" | "partial";
            observed_at: components["schemas"]["ServiceStatusTimestamp"] | null;
            valid_until: components["schemas"]["ServiceStatusTimestamp"] | null;
        };
        ServiceStatusMetrics: {
            last_attempt_at: components["schemas"]["ServiceStatusTimestamp"] | null;
            last_success_at: components["schemas"]["ServiceStatusTimestamp"] | null;
            last_failure_at: components["schemas"]["ServiceStatusTimestamp"] | null;
            last_received_at: components["schemas"]["ServiceStatusTimestamp"] | null;
            next_run_at: components["schemas"]["ServiceStatusTimestamp"] | null;
            data_due_at: components["schemas"]["ServiceStatusTimestamp"] | null;
            data_as_of: string | null;
            expected_session: string | null;
            raw_as_of: string | null;
            v2_data_as_of: string | null;
            v2_snapshot_as_of: string | null;
            queued: number | null;
            running: number | null;
            recent_failed: number | null;
            expired_claims: number | null;
            active_demand: number | null;
            live_identities: number | null;
            halted_identities: number | null;
            required_identities: number | null;
            covered_identities: number | null;
            /** @enum {string} */
            queue_scope: "actor_shared" | "actor" | "not_applicable";
            /** @enum {string} */
            calendar_status: "ready" | "closed" | "missing" | "stale" | "invalid" | "unknown" | "not_applicable";
            /** @enum {string} */
            window_status: "ready" | "closed" | "missing" | "invalid" | "unknown" | "not_applicable";
            last_state_change_at: components["schemas"]["ServiceStatusTimestamp"] | null;
            oldest_provider_event_at: components["schemas"]["ServiceStatusTimestamp"] | null;
        };
        ServiceStatusCandidateUniverseInput: {
            /** @enum {string} */
            universe_key: "kospi200" | "kosdaq150";
            membership_snapshot_as_of: string | null;
        };
        ServiceStatusCandidateInputs: {
            /** @enum {string} */
            evaluation_state: "evaluable" | "no_calendar" | "scheduler_disabled" | "scheduler_unavailable" | "limit";
            calendar_session: string | null;
            universes: components["schemas"]["ServiceStatusCandidateUniverseInput"][] | null;
        };
        ServiceStatusService: {
            /** @enum {string} */
            id: "postgres" | "reverse-proxy" | "web" | "api-server" | "owner-equity-v2-runner" | "owner-beta-runner" | "candidate-runner" | "recommendation-runner" | "nt-backtest-worker-1" | "nt-backtest-worker-2" | "research-worker" | "kis-eod" | "market-stream" | "intraday-calendar" | "production-backup" | "production-backup-verify" | "tls-renewal" | "docker" | "tailscaled" | "paper-scheduler" | "metrics" | "live-node-owner";
            /** @enum {string} */
            kind: "capability" | "daemon" | "execution" | "host" | "optional" | "scheduled";
            /** @enum {string} */
            expected_mode: "always" | "daily" | "daemon" | "capability" | "disabled" | "unknown";
            /** @enum {string} */
            process_status: "running" | "starting" | "inactive" | "failed" | "missing" | "unknown" | "not_applicable" | "disabled";
            /** @enum {string} */
            work_status: "active" | "idle" | "scheduled" | "closed" | "no_demand" | "current" | "pending" | "stale" | "degraded" | "failed" | "unknown" | "disabled" | "not_applicable";
            status: components["schemas"]["ServiceStatusStatus"];
            reason_codes: components["schemas"]["ServiceStatusReason"][];
            observed_at: components["schemas"]["ServiceStatusTimestamp"] | null;
            valid_until: components["schemas"]["ServiceStatusTimestamp"] | null;
            sources: {
                host: components["schemas"]["ServiceStatusSource"] | null;
                database: components["schemas"]["ServiceStatusSource"] | null;
                window: components["schemas"]["ServiceStatusSource"] | null;
            };
            metrics: components["schemas"]["ServiceStatusMetrics"];
            /** @description Included only when requested with Prefer: include="candidate-inputs". This is scheduler-eligible input evidence, not candidate-run readiness. */
            candidate_inputs?: components["schemas"]["ServiceStatusCandidateInputs"] | null;
        } & unknown;
        ServiceStatusApiResponse: {
            /** @constant */
            schema_version: "service-status.api.v1";
            generated_at: components["schemas"]["ServiceStatusTimestamp"];
            overall_status: components["schemas"]["ServiceStatusStatus"];
            /** @enum {string} */
            policy_state: "verified" | "unavailable" | "mismatch";
            services: components["schemas"]["ServiceStatusService"][];
        };
        OwnerBetaSimulationRunBody: components["schemas"]["OwnerBetaSimulationRunBodyV1"] | components["schemas"]["OwnerBetaSimulationRunBodyV2"];
        OwnerBetaSimulationRunBodyV1: {
            /** Format: uuid */
            strategy_config_id: string;
            /** @enum {string} */
            contract_version?: "owner-beta-price-only-simulation-v1-draft-1";
            /** @description Omit to use the approved-calendar default; explicit null is invalid. */
            start_date?: string;
            /** @description Omit to use the approved-calendar default; explicit null is invalid. */
            end_date?: string;
        };
        OwnerBetaSimulationRunBodyV2: {
            /** Format: uuid */
            strategy_config_id: string;
            /** @constant */
            contract_version: "owner-beta-price-only-simulation-v2-draft-1";
            /** @description Omit to use the approved-calendar default; explicit null is invalid. */
            start_date?: string;
            /** @description Omit to use the approved-calendar default; explicit null is invalid. */
            end_date?: string;
        };
        OwnerBetaSimulationEnqueued: {
            /** Format: uuid */
            run_id: string;
            /** Format: uuid */
            job_id: string;
            /** @constant */
            status: "PENDING";
        };
        OwnerBetaSimulationRun: {
            /** Format: uuid */
            id: string;
            /** Format: uuid */
            job_id: string;
            /** Format: uuid */
            strategy_config_id: string;
            /** @enum {string} */
            strategy_id: "buy_and_hold" | "trend_following" | "relative_momentum" | "dual_momentum" | "inverse_volatility";
            /** @constant */
            strategy_version: "1.0.0";
            start_date: string;
            end_date: string;
            evaluation_session_count: number;
            /** @enum {string} */
            status: "PENDING" | "RUNNING" | "SUCCEEDED" | "FAILED" | "CANCELED";
            /** @constant */
            audience: "OWNER_ONLY";
            /** @constant */
            capability: "PRICE_RETURN_ONLY";
            /** @constant */
            vendor_snapshot: true;
            /** @constant */
            strict_pit: false;
            /** @enum {string} */
            contract_version: "owner-beta-price-only-simulation-v1-draft-1" | "owner-beta-price-only-simulation-v2-draft-1";
            contract_document_sha256: string;
            /** @enum {string} */
            result_schema_version: "owner-beta-price-only-result-v1" | "owner-beta-price-only-result-v2";
            /** Format: date-time */
            created_at: string;
            started_at: string | null;
            finished_at: string | null;
            /** Format: date-time */
            updated_at: string;
            error_code: ("SIMULATION_INPUT_INVALID" | "SIMULATION_ENTITLEMENT_DENIED" | "SIMULATION_PROVENANCE_INVALID" | "SIMULATION_RESULT_INVALID" | "SIMULATION_COMPUTATION_TIMED_OUT" | "SIMULATION_COMPUTATION_FAILED" | "SIMULATION_INFRASTRUCTURE_UNAVAILABLE" | "SIMULATION_ATTEMPTS_EXHAUSTED" | "CANCELED") | null;
        };
        OwnerBetaSimulationPage: {
            items: components["schemas"]["OwnerBetaSimulationRun"][];
            next_cursor: string | null;
            has_more: boolean;
        };
        OwnerBetaSimulationCancel: {
            /** Format: uuid */
            run_id: string;
            /** Format: uuid */
            job_id: string;
            /**
             * @description Acknowledgement only; GET returns current queue/run truth.
             * @constant
             */
            status: "CANCEL_REQUESTED";
        };
        OwnerBetaSimulationProfile: {
            result_content_sha256: string;
            result: components["schemas"]["SimulationResult"] | components["schemas"]["SimulationResultV2"];
        };
        OwnerBetaSimulationPair: {
            /** Format: uuid */
            run_id: string;
            /** @constant */
            status: "SUCCEEDED";
            illustrative_10bp_per_side: components["schemas"]["OwnerBetaSimulationProfile"];
            zero_cost_reference: components["schemas"]["OwnerBetaSimulationProfile"];
        };
        SimulationResult: {
            contract: components["schemas"]["SimulationContractIdentity"];
            input: components["schemas"]["SimulationInputIdentity"];
            engine: components["schemas"]["SimulationEngineIdentity"];
            strategy: components["schemas"]["SimulationStrategyIdentity"];
            schedule: components["schemas"]["SimulationSchedule"];
            conventions: components["schemas"]["SimulationConventions"];
            signals: components["schemas"]["SimulationSignal"][];
            strategy_ledger: components["schemas"]["SimulationStrategyLedger"];
            benchmark_ledger: components["schemas"]["SimulationBenchmarkLedger"];
        };
        SimulationContractIdentity: {
            /** @constant */
            contract_version: "owner-beta-price-only-simulation-v1-draft-1";
            contract_document_sha256: string;
            /** @constant */
            result_schema_version: "owner-beta-price-only-result-v1";
        };
        SimulationInputIdentity: {
            pins: components["schemas"]["SimulationApprovedPins"];
            bars_sha256: string;
            approved_start_date: string;
            approved_end_date: string;
            /** @constant */
            session_count: 2452;
            /** @constant */
            bar_count: 26972;
            instruments: ("069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX")[];
            labels: components["schemas"]["SimulationEvidenceLabels"];
        };
        SimulationApprovedPins: {
            candidate_content_sha256: string;
            artifact_manifest_sha256: string;
            stage5_manifest_sha256: string;
            action_manifest_sha256: string;
            approval_registry_sha256: string;
        };
        SimulationEvidenceLabels: {
            /** @constant */
            data_scope: "OWNER_ONLY";
            /** @constant */
            return_basis: "PRICE_RETURN_ONLY";
            /** @constant */
            vendor_snapshot: true;
            /** @constant */
            strict_pit: false;
        };
        SimulationEngineIdentity: {
            git_commit: string;
            binary_sha256: string;
            toolchain: string;
            target: string;
            profile: string;
        };
        SimulationStrategyIdentity: {
            /** @constant */
            strategy_id: "trend_following";
            /** @constant */
            version: "1.0.0";
            config: components["schemas"]["SimulationTrendConfig"];
            strategy_snapshot_sha256: string;
            factor_definition: components["schemas"]["SimulationFactorDefinition"];
        };
        SimulationTrendConfig: {
            /** @constant */
            benchmark_instrument: "069500.KRX";
            /** @constant */
            fast_ma: 50;
            /** @constant */
            slow_ma: 200;
            /** @constant */
            target_rule: "BUY_069500_IF_TREND_50_LT_TREND_200_ELSE_CASH";
        };
        SimulationFactorDefinition: {
            version: string;
            sha256: string;
        };
        SimulationSchedule: {
            warmup_sessions: string[];
            signal_execution: components["schemas"]["SimulationSignalExecution"][];
            evaluation_sessions: string[];
            phase_order: components["schemas"]["SimulationLedgerPhase"][];
        };
        SimulationSignalExecution: {
            signal_date: string;
            execution_date: string;
        };
        /** @enum {string} */
        SimulationLedgerPhase: "INITIAL_CASH" | "PRE_OPEN_MARK" | "SELL" | "BUY" | "CLOSE_MARK" | "SIGNAL_FOR_NEXT_SESSION";
        SimulationSignal: {
            signal_date: string;
            factor_snapshot_sha256: string;
            target_snapshot_sha256: string;
            targets: components["schemas"]["SimulationInstrumentTarget"][];
            cash_weight_ppm: number;
        };
        SimulationInstrumentTarget: {
            /** @enum {string} */
            instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
            weight_ppm: number;
        };
        SimulationConventions: {
            precision: components["schemas"]["SimulationPrecisionConvention"];
            portfolio: components["schemas"]["SimulationPortfolioConvention"];
            pricing: components["schemas"]["SimulationPricingConvention"];
            cost: components["schemas"]["SimulationCostConvention"];
            benchmark: components["schemas"]["SimulationBenchmarkConvention"];
            turnover: components["schemas"]["SimulationTurnoverConvention"];
            metrics: components["schemas"]["SimulationMetricsConvention"];
        };
        SimulationPrecisionConvention: {
            /** @constant */
            price_scale: 4;
            /** @constant */
            money_scale: 4;
            /** @constant */
            ratio_scale: 12;
            /** @constant */
            quantity_scale: 0;
            /** @constant */
            target_weight_scale_ppm: 1000000;
            /** @constant */
            ratio_rounding: "TIES_TO_EVEN";
            /** @constant */
            negative_zero: "NORMALIZE_TO_ZERO";
        };
        SimulationPortfolioConvention: {
            /** @constant */
            initial_capital: "10000000.0000";
            /** @constant */
            currency: "KRW";
            /** @constant */
            quantity_unit: "WHOLE_SHARES";
            /** @constant */
            share_sizing: "MAXIMUM_COST_INCLUSIVE_WHOLE_SHARES";
            /** @constant */
            target_transition: "FULL_POSITION_OR_CASH_ONLY_ON_TARGET_CHANGE";
            /** @constant */
            residual_cash: "NO_ADDITIONAL_PURCHASE_AFTER_INITIAL_FILL";
            /** @constant */
            borrowing: false;
            /** @constant */
            short_selling: false;
            /** @constant */
            cash_interest: "NONE";
            /** @constant */
            additional_cash_flows: false;
            /** @constant */
            dividends: "EXCLUDED";
        };
        SimulationPricingConvention: {
            /** @constant */
            signal_price: "ADJUSTED_CLOSE";
            /** @constant */
            execution_price: "RAW_OPEN";
            /** @constant */
            valuation_price: "RAW_CLOSE";
            /** @constant */
            corporate_actions: "REJECT_NONCASH_AND_REQUIRE_RAW_ADJUSTED_OHLC_EQUAL";
            /** @constant */
            missing_data: "FAIL_WHOLE_RUN_NO_CARRY_FORWARD";
            /** @constant */
            volume: "REQUIRE_POSITIVE_VOLUME_WHEN_TRADING";
            /** @constant */
            market_impact: "NONE";
            /** @constant */
            partial_fills: false;
            /** @constant */
            trade_order: "SELL_BEFORE_BUY";
            /** @constant */
            ending: "FINAL_CLOSE_NO_LIQUIDATION";
            /** @constant */
            warmup_returns_included: false;
            /** @constant */
            market_timezone: "Asia/Seoul";
            /** @constant */
            timestamp_fields_included: false;
        };
        SimulationCostConvention: {
            /** @enum {string} */
            profile: "ILLUSTRATIVE_10BP_PER_SIDE_V1" | "ZERO_COST_REFERENCE_V1";
            per_side_rate_numerator: number;
            per_side_rate_denominator: number;
            minimum_cost: string;
            separate_tax: string;
            price_slippage: string;
            /** @constant */
            rounding: "CEILING_TO_MONEY_SCALE";
        };
        SimulationBenchmarkConvention: {
            /** @constant */
            instrument_id: "069500.KRX";
            /** @constant */
            policy: "BUY_AND_HOLD_AT_START_OPEN";
            /** @constant */
            initial_purchase: "COST_INCLUSIVE_MAXIMUM_WHOLE_SHARES";
            /** @constant */
            rebalancing: false;
            /** @constant */
            additional_cash_purchases: false;
            /** @constant */
            forced_final_liquidation: false;
            /** @constant */
            same_cost_profile: true;
        };
        SimulationTurnoverConvention: {
            /** @constant */
            formula: "SUM_DAILY_BUY_PLUS_SELL_OVER_TWICE_PRETRADE_OPEN_NAV";
            /** @constant */
            include_initial_trade: true;
            /** @constant */
            fees_and_deposits_included: false;
            /** @constant */
            annualized: false;
        };
        SimulationMetricsConvention: {
            /** @constant */
            minimum_evaluation_sessions: 2;
            allowed_metrics: ("daily_returns" | "period_return" | "ending_nav" | "ending_cash" | "ending_holdings" | "cumulative_costs" | "buy_notional" | "sell_notional" | "maximum_drawdown" | "period_turnover" | "fill_count" | "benchmark_return_difference")[];
            /** @constant */
            cagr_included: false;
            /** @constant */
            annualized_volatility_included: false;
            /** @constant */
            sharpe_included: false;
            /** @constant */
            sortino_included: false;
            /** @constant */
            win_rate_included: false;
            /** @constant */
            trade_return_included: false;
            /** @constant */
            monthly_metrics_included: false;
        };
        SimulationStrategyLedger: {
            initial_cash: string;
            records: components["schemas"]["SimulationLedgerRecord"][];
            metrics: components["schemas"]["SimulationLedgerMetrics"];
            benchmark_return_difference: string;
        };
        SimulationBenchmarkLedger: {
            initial_cash: string;
            records: components["schemas"]["SimulationLedgerRecord"][];
            metrics: components["schemas"]["SimulationLedgerMetrics"];
        };
        SimulationLedgerRecord: {
            session_date: string;
            phase: components["schemas"]["SimulationLedgerPhase"];
            events: components["schemas"]["SimulationTradeEvent"][];
            /** @enum {string} */
            unfilled_reason: "NOT_APPLICABLE" | "NO_ORDER_REQUIRED" | "ZERO_SHARE_QUANTITY" | "FILLED";
            cash: string;
            positions: components["schemas"]["SimulationPosition"][];
            nav: string;
        };
        SimulationTradeEvent: {
            instrument_id: string;
            /** @enum {string} */
            side: "BUY" | "SELL";
            quantity: number;
            price: string;
            notional: string;
            cost: string;
            cash_after: string;
            position_after: number;
        };
        SimulationPosition: {
            instrument_id: string;
            quantity: number;
            price: string;
            market_value: string;
        };
        SimulationLedgerMetrics: {
            daily_returns: components["schemas"]["SimulationDailyReturn"][];
            period_return: string;
            ending_nav: string;
            ending_cash: string;
            ending_holdings: components["schemas"]["SimulationHolding"][];
            cumulative_costs: string;
            buy_notional: string;
            sell_notional: string;
            maximum_drawdown: string;
            period_turnover: string;
            fill_count: number;
        };
        SimulationDailyReturn: {
            session_date: string;
            value: string;
        };
        SimulationHolding: {
            instrument_id: string;
            quantity: number;
        };
        SimulationResultV2: {
            /** @constant */
            schema: "owner-beta-price-only-result-v2";
            /** @constant */
            contract_version: "owner-beta-price-only-simulation-v2-draft-1";
            /** @constant */
            contract_sha256: "sha256:20dabf650deaff751d8d34a7fea98773e6843b879ed20e6002475fc70c243ee3";
            input: {
                /** @constant */
                candidate_content_sha256: "sha256:b0fb82f6a580f3def13a1e1e34bea68e30d95dc720306e7ee54b6c3199cf402d";
                /** @constant */
                artifact_manifest_sha256: "sha256:53587f32ce67ae1a8488b9c00096465185d03e35b1b38a04f39ed5462da7f6b6";
                /** @constant */
                stage5_manifest_sha256: "sha256:5b2900594e03e322d4e81adaa79fc6c40ae70035213786972ed5cb7a22870d2a";
                /** @constant */
                action_manifest_sha256: "sha256:080d38142a6506f741114eb75a77a36c23c2554a0d39eba8843ff62bfb484550";
                /** @constant */
                approval_registry_sha256: "sha256:5d3aa2b354d8c0c51d0d7d029e9fd3f92e0570fe074262bfc900829a5a2bb707";
                /** @constant */
                bars_sha256: "sha256:23354c54708d7a458aadc4f2cb2fca77469969e91256b6d3b119101ebae98ffe";
                /** @constant */
                ownership_scope: "OWNER_ONLY";
                /** @constant */
                return_method: "PRICE_RETURN_ONLY";
                /** @constant */
                vendor_snapshot: true;
                /** @constant */
                strict_pit: false;
            };
            strategy: {
                /** @constant */
                strategy: "buy_and_hold";
                /** @constant */
                version: "1.0.0";
                /** @constant */
                canonical_config_json: "{\"benchmark_instrument\":\"069500.KRX\",\"rebalance_cadence\":\"none\",\"target_weight\":1.0}";
                snapshot_sha256: string;
                factors: unknown[];
            } | {
                /** @constant */
                strategy: "trend_following";
                /** @constant */
                version: "1.0.0";
                /** @constant */
                canonical_config_json: "{\"benchmark_instrument\":\"069500.KRX\",\"fast_ma\":50,\"slow_ma\":200}";
                snapshot_sha256: string;
                factors: ({
                    /** @constant */
                    name: "trend_50";
                    version: string;
                    sha256: string;
                } | {
                    /** @constant */
                    name: "trend_200";
                    version: string;
                    sha256: string;
                })[];
            } | {
                /** @constant */
                strategy: "relative_momentum";
                /** @constant */
                version: "1.0.0";
                /** @constant */
                canonical_config_json: "{\"lookback_months\":12,\"top_n\":3}";
                snapshot_sha256: string;
                factors: {
                    /** @constant */
                    name: "momentum_12_1";
                    version: string;
                    sha256: string;
                }[];
            } | {
                /** @constant */
                strategy: "dual_momentum";
                /** @constant */
                version: "1.0.0";
                /** @constant */
                canonical_config_json: "{\"absolute_threshold\":0.0,\"lookback_months\":12}";
                snapshot_sha256: string;
                factors: {
                    /** @constant */
                    name: "return_12m";
                    version: string;
                    sha256: string;
                }[];
            } | {
                /** @constant */
                strategy: "inverse_volatility";
                /** @constant */
                version: "1.0.0";
                /** @constant */
                canonical_config_json: "{\"max_weight\":0.3,\"vol_window\":60}";
                snapshot_sha256: string;
                factors: {
                    /** @constant */
                    name: "vol_60";
                    version: string;
                    sha256: string;
                }[];
            };
            engine: components["schemas"]["SimulationEngineIdentity"];
            schedule: {
                /** @enum {string} */
                strategy: "buy_and_hold" | "trend_following" | "relative_momentum" | "dual_momentum" | "inverse_volatility";
                preparation_session_count: number;
                first_signal_date: string;
                preparation_sessions: string[];
                evaluation_sessions: string[];
                decisions: {
                    signal_date: string;
                    execution_date: string;
                    /** @enum {string} */
                    kind: "INITIAL_COMMON_SESSION" | "DAILY_TREND_TRANSITION_CHECK" | "MONTH_END_SIGNAL";
                }[];
            };
            /** @enum {string} */
            cost_profile: "ILLUSTRATIVE_10BP_PER_SIDE_V1" | "ZERO_COST_REFERENCE_V1";
            ledger: {
                /** @enum {string} */
                profile: "ILLUSTRATIVE_10BP_PER_SIDE_V1" | "ZERO_COST_REFERENCE_V1";
                /** @constant */
                initial_capital: "10000000.0000";
                daily_records: {
                    date: string;
                    opening_cash: string;
                    opening_positions: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        quantity: number;
                    }[];
                    opening_marks: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        price: string;
                    }[];
                    opening_nav: string;
                    closing_cash: string;
                    closing_positions: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        quantity: number;
                    }[];
                    close_marks: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        price: string;
                    }[];
                    closing_nav: string;
                    target_lineage: {
                        target_sha256: string;
                        allocation_sha256: string;
                        lineage_sha256: string;
                        weights: {
                            /** @enum {string} */
                            instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                            weight_ppm: number;
                        }[];
                        cash_weight_ppm: number;
                    } | null;
                }[];
                rebalances: {
                    signal_date: string;
                    execution_date: string;
                    /** @enum {string} */
                    decision_kind: "INITIAL_COMMON_SESSION" | "DAILY_TREND_TRANSITION_CHECK" | "MONTH_END_SIGNAL";
                    target: {
                        target_sha256: string;
                        allocation_sha256: string;
                        lineage_sha256: string;
                        weights: {
                            /** @enum {string} */
                            instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                            weight_ppm: number;
                        }[];
                        cash_weight_ppm: number;
                    };
                    pre_trade_nav: string;
                    open_prices: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        open: string;
                        close: string;
                        volume: number;
                    }[];
                    target_quantities: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        quantity: number;
                    }[];
                    orders: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        /** @enum {string} */
                        side: "BUY" | "SELL";
                        requested_quantity: number;
                        filled_quantity: number;
                        price: string;
                        notional: string;
                        cost: string;
                        cash_after: string;
                        position_after: number;
                        unfilled_reason: "INSUFFICIENT_COST_INCLUSIVE_BUDGET" | null;
                    }[];
                    cash_after: string;
                    positions_after: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        quantity: number;
                    }[];
                    session_costs: string;
                    buy_notional: string;
                    sell_notional: string;
                }[];
                market_sessions: {
                    date: string;
                    prices: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        open: string;
                        close: string;
                        volume: number;
                    }[];
                }[];
                target_observations: {
                    signal_date: string;
                    execution_date: string;
                    /** @enum {string} */
                    decision_kind: "INITIAL_COMMON_SESSION" | "DAILY_TREND_TRANSITION_CHECK" | "MONTH_END_SIGNAL";
                    target: {
                        target_sha256: string;
                        allocation_sha256: string;
                        lineage_sha256: string;
                        weights: {
                            /** @enum {string} */
                            instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                            weight_ppm: number;
                        }[];
                        cash_weight_ppm: number;
                    };
                }[];
                metrics: {
                    daily_returns: {
                        session_date: string;
                        value: string;
                    }[];
                    period_return: string;
                    ending_nav: string;
                    ending_cash: string;
                    ending_holdings: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        quantity: number;
                    }[];
                    cumulative_costs: string;
                    buy_notional: string;
                    sell_notional: string;
                    maximum_drawdown: string;
                    period_turnover: string;
                    fill_count: number;
                };
            };
            benchmark: {
                /** @enum {string} */
                profile: "ILLUSTRATIVE_10BP_PER_SIDE_V1" | "ZERO_COST_REFERENCE_V1";
                /** @constant */
                initial_capital: "10000000.0000";
                daily_records: {
                    date: string;
                    opening_cash: string;
                    opening_positions: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        quantity: number;
                    }[];
                    opening_marks: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        price: string;
                    }[];
                    opening_nav: string;
                    closing_cash: string;
                    closing_positions: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        quantity: number;
                    }[];
                    close_marks: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        price: string;
                    }[];
                    closing_nav: string;
                    target_lineage: {
                        target_sha256: string;
                        allocation_sha256: string;
                        lineage_sha256: string;
                        weights: {
                            /** @enum {string} */
                            instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                            weight_ppm: number;
                        }[];
                        cash_weight_ppm: number;
                    } | null;
                }[];
                rebalances: {
                    signal_date: string;
                    execution_date: string;
                    /** @enum {string} */
                    decision_kind: "INITIAL_COMMON_SESSION" | "DAILY_TREND_TRANSITION_CHECK" | "MONTH_END_SIGNAL";
                    target: {
                        target_sha256: string;
                        allocation_sha256: string;
                        lineage_sha256: string;
                        weights: {
                            /** @enum {string} */
                            instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                            weight_ppm: number;
                        }[];
                        cash_weight_ppm: number;
                    };
                    pre_trade_nav: string;
                    open_prices: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        open: string;
                        close: string;
                        volume: number;
                    }[];
                    target_quantities: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        quantity: number;
                    }[];
                    orders: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        /** @enum {string} */
                        side: "BUY" | "SELL";
                        requested_quantity: number;
                        filled_quantity: number;
                        price: string;
                        notional: string;
                        cost: string;
                        cash_after: string;
                        position_after: number;
                        unfilled_reason: "INSUFFICIENT_COST_INCLUSIVE_BUDGET" | null;
                    }[];
                    cash_after: string;
                    positions_after: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        quantity: number;
                    }[];
                    session_costs: string;
                    buy_notional: string;
                    sell_notional: string;
                }[];
                market_sessions: {
                    date: string;
                    prices: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        open: string;
                        close: string;
                        volume: number;
                    }[];
                }[];
                target_observations: {
                    signal_date: string;
                    execution_date: string;
                    /** @enum {string} */
                    decision_kind: "INITIAL_COMMON_SESSION" | "DAILY_TREND_TRANSITION_CHECK" | "MONTH_END_SIGNAL";
                    target: {
                        target_sha256: string;
                        allocation_sha256: string;
                        lineage_sha256: string;
                        weights: {
                            /** @enum {string} */
                            instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                            weight_ppm: number;
                        }[];
                        cash_weight_ppm: number;
                    };
                }[];
                metrics: {
                    daily_returns: {
                        session_date: string;
                        value: string;
                    }[];
                    period_return: string;
                    ending_nav: string;
                    ending_cash: string;
                    ending_holdings: {
                        /** @enum {string} */
                        instrument_id: "069500.KRX" | "102110.KRX" | "114260.KRX" | "132030.KRX" | "133690.KRX" | "143850.KRX" | "148070.KRX" | "153130.KRX" | "192090.KRX" | "195930.KRX" | "229200.KRX";
                        quantity: number;
                    }[];
                    cumulative_costs: string;
                    buy_notional: string;
                    sell_notional: string;
                    maximum_drawdown: string;
                    period_turnover: string;
                    fill_count: number;
                };
            };
            benchmark_return_difference: string;
        };
        Error: {
            code: components["schemas"]["ErrorCode"];
            message: string;
            /** @description X-Request-Id echoed into the envelope */
            request_id: string;
            details?: {
                [key: string]: unknown;
            };
        };
        ErrorEnvelope: {
            error: components["schemas"]["Error"];
        };
        /** @enum {string} */
        ErrorCode: "FEATURE_DISABLED" | "MARKET_STREAM_UNAVAILABLE" | "STREAM_LEASE_SEQUENCE_CONFLICT" | "STREAM_LEASE_CAPACITY" | "STREAM_CONSUMER_CAPACITY" | "SERVICE_STATUS_RATE_LIMITED" | "SERVICE_STATUS_UNAVAILABLE" | "SESSION_UNKNOWN" | "SESSION_EXPIRED" | "FORBIDDEN" | "DATA_ENTITLEMENT_REQUIRED" | "OWNER_ONLY_DEVELOPMENT_PATH" | "CSRF_DENIED" | "STEP_UP_NOT_OWNER" | "STEP_UP_MFA_REQUIRED" | "STEP_UP_AUTH_TIME_ABSENT" | "STEP_UP_AUTH_TIME_STALE" | "RESOURCE_NOT_FOUND" | "INVALID_PARAMETER" | "INVALID_DATE" | "INVALID_DECIMAL" | "INVALID_CURSOR" | "IDEMPOTENCY_KEY_REQUIRED" | "IDEMPOTENCY_KEY_MISMATCH" | "DUPLICATE_RESOURCE" | "PAYLOAD_TOO_LARGE" | "DATASET_BLOCKED" | "DATA_STALE" | "INVALID_STRATEGY_PARAMETER" | "UNSUPPORTED_MARKET_CURRENCY" | "BACKTEST_CAPACITY_EXCEEDED" | "ROBUSTNESS_CAPACITY_EXCEEDED" | "SIMULATION_RESULT_NOT_READY" | "RECOMMENDATION_CAPACITY_EXCEEDED" | "OWNER_BETA_PRICE_INPUT_UNAVAILABLE" | "OWNER_BETA_VTS_HANDOFF_UNAVAILABLE" | "OWNER_PAPER_BALANCE_DISABLED" | "OWNER_PAPER_BALANCE_UNAVAILABLE" | "OWNER_BETA_VTS_HANDOFF_REJECTED" | "OWNER_BETA_VTS_TARGET_EXCLUDED" | "OWNER_BETA_DAILY_NOT_CURRENT" | "OWNER_BETA_STRATEGY_UNSUPPORTED" | "OWNER_BETA_EQUITY_SIGNALS_UNAVAILABLE" | "OWNER_BETA_EQUITY_SIGNALS_INTEGRITY_FAILED" | "OWNER_EQUITY_POLICY_UNAVAILABLE" | "OWNER_EQUITY_CAPACITY_EXCEEDED" | "OWNER_EQUITY_MEMBERSHIP_NOT_FOUND" | "OWNER_EQUITY_INVALID_STATE" | "OWNER_EQUITY_ENTITLEMENT_UNAVAILABLE" | "OWNER_EQUITY_INTEGRITY_FAILED" | "OWNER_EQUITY_CHART_UNAVAILABLE" | "OWNER_EQUITY_SNAPSHOT_UNAVAILABLE" | "IDEMPOTENCY_MISMATCH" | "QUOTE_DEMAND_SEQUENCE_CONFLICT" | "QUOTE_DEMAND_CAPACITY" | "QUOTE_CACHE_UNAVAILABLE" | "REBALANCE_PREVIEW_CAPACITY_EXCEEDED" | "REBALANCE_PREVIEW_BINDING_REQUIRED" | "REBALANCE_PREVIEW_NOT_READY" | "REBALANCE_PREVIEW_DATA_BLOCKED" | "REBALANCE_PREVIEW_ENTITLEMENT_REQUIRED" | "REBALANCE_PREVIEW_STALE" | "REBALANCE_PREVIEW_FAILED" | "REBALANCE_PREVIEW_CONFLICT" | "PAPER_DISABLED" | "PAPER_UNBOUND" | "PAPER_STALE" | "PAPER_CONFLICT" | "PAPER_NOT_READY" | "PAPER_RIGHTS_BLOCKED" | "PAPER_SOURCE_BLOCKED" | "PAPER_COMMIT_UNKNOWN" | "RESULT_INTEGRITY_FAILED" | "LIVE_RECONCILIATION_REQUIRED" | "LIVE_KILL_SWITCH_ENGAGED" | "LIVE_CONNECTION_NOT_CONFIGURED" | "RISK_LIMIT_EXCEEDED" | "ORDER_STATE_UNKNOWN" | "NOT_IMPLEMENTED" | "INTERNAL";
        Page: {
            items: Record<string, never>[];
            /** @description opaque signed cursor; null when the last page */
            next_cursor: string | null;
            has_more: boolean;
        };
        Strategy: {
            id: string;
            display_name: string;
            description?: string;
            risk_description?: string;
            /** @enum {string} */
            state: "Draft" | "Validated" | "Paper" | "LiveCandidate" | "Retired";
            latest_version?: string | null;
            /** @description JSON Schema constraining this version's configurable parameters */
            parameter_schema?: {
                [key: string]: unknown;
            };
            /** @description Defaults from the exact embedded baseline package when its schema matches */
            default_parameters?: {
                [key: string]: unknown;
            };
        };
        StrategyConfig: {
            /** Format: uuid */
            id: string;
            strategy_id: string;
            strategy_version: string;
            /** @description schema-bound parameters only; code is never accepted */
            config: {
                [key: string]: unknown;
            };
            is_active: boolean;
            owner_beta_daily_enabled: boolean;
            readonly owner_beta_daily_epoch: number;
            /** Format: date-time */
            created_at?: string;
            /** Format: date-time */
            updated_at?: string;
        };
        NewStrategyConfigBody: {
            strategy_version: string;
            config: {
                [key: string]: unknown;
            };
            /** @default true */
            is_active: boolean;
            /** @default false */
            owner_beta_daily_enabled: boolean;
        };
        UpdateStrategyConfigBody: {
            config?: {
                [key: string]: unknown;
            };
            is_active?: boolean;
            owner_beta_daily_enabled?: boolean;
        };
        OwnerBetaHistoricalPins: {
            candidate_content_sha256: string;
            artifact_manifest_sha256: string;
            stage5_manifest_sha256: string;
            action_manifest_sha256: string;
            approval_registry_sha256: string;
        };
        OwnerBetaHistoricalReadInput: {
            /** @constant */
            kind: "historical";
            candidate_content_sha256: string;
            artifact_manifest_sha256: string;
            stage5_manifest_sha256: string;
            action_manifest_sha256: string;
            approval_registry_sha256: string;
        };
        OwnerBetaDailyReadInput: {
            /** @constant */
            kind: "daily";
            content_sha256: string;
            manifest_sha256: string;
            admission_sha256: string;
            policy_sha256: string;
            base: components["schemas"]["OwnerBetaHistoricalPins"];
        };
        OwnerBetaDailyState: {
            enabled: boolean;
            runtime_enabled: boolean;
            /** Format: date */
            expected_session: string | null;
            /** Format: date */
            data_support_end: string | null;
            /** Format: date */
            recommendation_as_of: string | null;
            /** Format: uuid */
            published_run_id: string | null;
            /** Format: date-time */
            published_at: string | null;
            /** @enum {string|null} */
            input_kind: "owner_beta_daily_etf11_price_only_v1" | null;
            /** @enum {string|null} */
            trigger_kind: "DAILY" | null;
            /** Format: uuid */
            current_reservation_run_id: string | null;
            /** @enum {string} */
            state: "DISABLED" | "UNVERIFIABLE" | "INPUT_PENDING" | "INPUT_BLOCKED" | "QUEUED" | "RUNNING" | "RETRYING" | "FAILED" | "CURRENT" | "STALE";
            /** @enum {string|null} */
            reason_code: "RUNTIME_DISABLED" | "CONFIG_DISABLED" | "CONFIG_INACTIVE" | "CONTROL_UNAVAILABLE" | "CALENDAR_COVERAGE_GAP" | "VERIFICATION_EXPIRED" | "INPUT_UNAVAILABLE" | "INPUT_NOT_READY" | "BEFORE_ACTIVATION" | "AWAITING_SCHEDULE" | "JOB_QUEUED" | "JOB_RUNNING" | "JOB_RETRYING" | "JOB_FAILED" | "CAPACITY_EXCEEDED" | "SUPERSEDED" | "CONFIGURATION_CHANGED" | "FUTURE_EVIDENCE" | "SOURCE_CONFLICT" | "SEALED_SOURCE_CHANGED" | "SOURCE_REVOKED" | "SOURCE_INTEGRITY" | "CALENDAR_CONFLICT" | "NONCASH_ACTION" | null;
            /** Format: date-time */
            data_due_at: string | null;
            /** Format: date-time */
            observed_at: string;
        };
        OwnerBetaVtsHandoffPurpose: {
            /** @constant */
            kind: "preview";
        } | {
            /** @constant */
            kind: "final_intent";
            /** Format: uuid */
            order_intent_id: string;
            order_intent_version: number;
        };
        OwnerBetaVtsHandoffBody: {
            /** Format: uuid */
            strategy_config_id: string;
            /** Format: uuid */
            published_run_id: string;
            /** @example 2026-01-31 */
            recommendation_as_of: string;
            /** Format: date-time */
            published_at: string;
            /** @constant */
            target_instrument_id: "069500.KRX";
            purpose: components["schemas"]["OwnerBetaVtsHandoffPurpose"];
        };
        OwnerBetaVtsHandoffAccepted: {
            /** Format: uuid */
            request_id: string;
            /** Format: date-time */
            expires_at: string;
            /** @constant */
            status: "accepted";
        };
        RecommendationItem: {
            /** @example 069500.KRX */
            instrument_id: string;
            rank?: number | null;
            /** @description decimal string (scale 6) */
            target_weight?: string | null;
            excluded: boolean;
            exclusion_reason?: string | null;
            reason_codes?: string[];
            factors?: {
                [key: string]: unknown;
            };
        };
        RecommendationRun: {
            /** Format: uuid */
            id: string;
            /** Format: uuid */
            strategy_config_id: string | null;
            /** @example 2026-01-31 */
            as_of: string;
            /** @enum {string} */
            status: "PENDING" | "SUCCEEDED" | "FAILED" | "BLOCKED";
            summary: {
                [key: string]: unknown;
            };
            /** Format: date-time */
            created_at: string;
            /** @enum {string} */
            trigger_kind: "MANUAL" | "SCHEDULED";
            provenance: components["schemas"]["RecommendationProvenance"];
            /** Format: uuid */
            job_id?: string | null;
            items?: components["schemas"]["RecommendationItem"][];
        };
        RecommendationProvenance: {
            /** Format: uuid */
            dataset_version_id?: string;
            dataset_manifest_sha256?: string;
        };
        RecommendationRunPage: {
            items: components["schemas"]["RecommendationRun"][];
            next_cursor: string | null;
            has_more: boolean;
        };
        RecommendationLatest: {
            run: components["schemas"]["RecommendationRun"] | null;
            latest_run: components["schemas"]["RecommendationRun"];
        };
        RecommendationRunBody: {
            /** Format: uuid */
            strategy_config_id: string;
            /** @example 2026-01-31 */
            as_of: string;
        };
        OwnerBetaPriceOnlyRun: {
            /** Format: uuid */
            run_id: string;
            /** Format: uuid */
            job_id: string;
            /** @enum {string} */
            status: "PENDING";
        };
        OwnerBetaPriceOnlyRunBody: {
            /** Format: uuid */
            strategy_config_id: string;
            /** @example 2026-01-31 */
            as_of: string;
        };
        OwnerBetaPriceOnlySupportedAsOf: {
            /** @example 2026-08-19 */
            default_as_of: string;
            supported_as_of: string[];
        };
        OwnerBetaPriceOnlyReadItem: {
            /** @enum {string} */
            instrument_id: "069500.KRX" | "102110.KRX" | "229200.KRX" | "143850.KRX" | "133690.KRX" | "195930.KRX" | "192090.KRX" | "148070.KRX" | "114260.KRX" | "153130.KRX" | "132030.KRX";
            instrument: {
                /** @enum {string} */
                id: "069500.KRX" | "102110.KRX" | "229200.KRX" | "143850.KRX" | "133690.KRX" | "195930.KRX" | "192090.KRX" | "148070.KRX" | "114260.KRX" | "153130.KRX" | "132030.KRX";
                name: string | null;
                asset_class: string | null;
                tracking_index: null;
                exposure_group: null;
            };
            rank?: number | null;
            target_weight?: string | null;
            excluded: boolean;
            /** @enum {string|null} */
            exclusion_reason?: "SELECTED_TOP_N" | "NOT_SELECTED_BEYOND_TOP_N" | "EXCLUDED_MANDATORY_FACTOR_NULL" | "ALL_CASH_NO_ELIGIBLE" | "WEIGHT_CAPPED_AT_MAX" | "WEIGHT_ROUNDING_RESIDUE_TO_CASH" | "CASH_FLOOR_APPLIED" | "BENCHMARK_HELD" | "TREND_POSITIVE" | "TREND_NEGATIVE_CASH" | "ABSOLUTE_MOMENTUM_PASSED" | "DEFENSIVE_CASH_SELECTED" | "INVERSE_VOL_WEIGHTED" | "NOT_SELECTED_BY_STRATEGY" | null;
            reason_codes: ("SELECTED_TOP_N" | "NOT_SELECTED_BEYOND_TOP_N" | "EXCLUDED_MANDATORY_FACTOR_NULL" | "ALL_CASH_NO_ELIGIBLE" | "WEIGHT_CAPPED_AT_MAX" | "WEIGHT_ROUNDING_RESIDUE_TO_CASH" | "CASH_FLOOR_APPLIED" | "BENCHMARK_HELD" | "TREND_POSITIVE" | "TREND_NEGATIVE_CASH" | "ABSOLUTE_MOMENTUM_PASSED" | "DEFENSIVE_CASH_SELECTED" | "INVERSE_VOL_WEIGHTED" | "NOT_SELECTED_BY_STRATEGY")[];
            factors: {
                [key: string]: string;
            };
        };
        OwnerBetaPriceOnlyReadRun: ({
            /** Format: uuid */
            id: string;
            /** Format: uuid */
            job_id: string;
            /** Format: uuid */
            strategy_config_id: string;
            strategy_id: string;
            strategy_version: string;
            /** @example 2026-01-31 */
            as_of: string;
            /** @enum {string} */
            status: "PENDING" | "RUNNING" | "SUCCEEDED" | "FAILED" | "CANCELED";
            /** @enum {string} */
            input_kind: "owner_beta_historical_price_only_v1" | "owner_beta_daily_etf11_price_only_v1";
            /** @enum {string} */
            trigger_kind: "MANUAL" | "DAILY";
            input: components["schemas"]["OwnerBetaHistoricalReadInput"] | components["schemas"]["OwnerBetaDailyReadInput"];
            /** @constant */
            capability: "PRICE_RETURN_ONLY";
            /** @constant */
            audience: "OWNER_ONLY";
            /** @constant */
            vendor_snapshot: true;
            /** @constant */
            strict_pit: false;
            strategy_config_sha256: string;
            candidate_content_sha256?: string;
            artifact_manifest_sha256?: string;
            stage5_manifest_sha256?: string;
            action_manifest_sha256?: string;
            approval_registry_sha256?: string;
            factor_snapshot_sha256?: string | null;
            target_snapshot_sha256?: string | null;
            cash_weight?: string | null;
            error_code?: string | null;
            /** Format: date-time */
            created_at: string;
            /** Format: date-time */
            started_at?: string | null;
            /** Format: date-time */
            finished_at?: string | null;
            /**
             * Format: date-time
             * @description Present only for SUCCEEDED, equal to finished_at.
             */
            published_at?: string;
            /** Format: date-time */
            updated_at: string;
            items: components["schemas"]["OwnerBetaPriceOnlyReadItem"][];
        } & unknown) & ({
            /** @constant */
            input_kind?: "owner_beta_historical_price_only_v1";
            /** @constant */
            trigger_kind?: "MANUAL";
            input?: components["schemas"]["OwnerBetaHistoricalReadInput"];
        } | {
            /** @constant */
            input_kind?: "owner_beta_daily_etf11_price_only_v1";
            /** @constant */
            trigger_kind?: "DAILY";
            input?: components["schemas"]["OwnerBetaDailyReadInput"];
        });
        OwnerBetaPriceOnlyReadListItem: ({
            /** Format: uuid */
            id: string;
            /** Format: uuid */
            job_id: string;
            /** Format: uuid */
            strategy_config_id: string;
            strategy_id: string;
            strategy_version: string;
            /** @example 2026-01-31 */
            as_of: string;
            /** @enum {string} */
            status: "PENDING" | "RUNNING" | "SUCCEEDED" | "FAILED" | "CANCELED";
            /** @enum {string} */
            input_kind: "owner_beta_historical_price_only_v1" | "owner_beta_daily_etf11_price_only_v1";
            /** @enum {string} */
            trigger_kind: "MANUAL" | "DAILY";
            input: components["schemas"]["OwnerBetaHistoricalReadInput"] | components["schemas"]["OwnerBetaDailyReadInput"];
            /** @constant */
            capability: "PRICE_RETURN_ONLY";
            /** @constant */
            audience: "OWNER_ONLY";
            /** @constant */
            vendor_snapshot: true;
            /** @constant */
            strict_pit: false;
            strategy_config_sha256: string;
            candidate_content_sha256?: string;
            artifact_manifest_sha256?: string;
            stage5_manifest_sha256?: string;
            action_manifest_sha256?: string;
            approval_registry_sha256?: string;
            factor_snapshot_sha256?: string | null;
            target_snapshot_sha256?: string | null;
            cash_weight?: string | null;
            error_code?: string | null;
            /** Format: date-time */
            created_at: string;
            /** Format: date-time */
            started_at?: string | null;
            /** Format: date-time */
            finished_at?: string | null;
            /**
             * Format: date-time
             * @description Present only for SUCCEEDED, equal to finished_at.
             */
            published_at?: string;
            /** Format: date-time */
            updated_at: string;
        } & unknown) & ({
            /** @constant */
            input_kind?: "owner_beta_historical_price_only_v1";
            /** @constant */
            trigger_kind?: "MANUAL";
            input?: components["schemas"]["OwnerBetaHistoricalReadInput"];
        } | {
            /** @constant */
            input_kind?: "owner_beta_daily_etf11_price_only_v1";
            /** @constant */
            trigger_kind?: "DAILY";
            input?: components["schemas"]["OwnerBetaDailyReadInput"];
        });
        OwnerBetaPriceOnlyReadPage: {
            items: components["schemas"]["OwnerBetaPriceOnlyReadListItem"][];
            /** @description opaque signed cursor; null when the last page */
            next_cursor: string | null;
            has_more: boolean;
        };
        /** @enum {string} */
        OwnerEquityDailyStatus: "off" | "no_instruments" | "no_ready_instruments" | "market_holiday" | "calendar_unverified" | "outside_window" | "waiting_for_inputs" | "rights_unavailable" | "published" | "missed";
        OwnerEquityDailyPublicationSummary: {
            /** Format: uuid */
            publication_id: string;
            /** @example 2026-01-31 */
            session_date: string;
            /** Format: date-time */
            published_at: string;
            evaluated_count: number;
            selected_count: number;
            cash_weight_bps: number;
        };
        /** @enum {string} */
        OwnerEquityDailyWaitingReason: "evaluation_pending" | "ready_bars_pending" | "snapshot_missing" | "snapshot_generation_mismatch" | "snapshot_version_unsupported" | "snapshot_verification_failed";
        OwnerEquityDailyState: {
            /** @example 2026-01-31 */
            session_date: string;
            enabled: boolean;
            status: components["schemas"]["OwnerEquityDailyStatus"];
            waiting_reason: components["schemas"]["OwnerEquityDailyWaitingReason"] | null;
            active_count: number;
            ready_count: number;
            /** Format: date-time */
            cutoff_at: string;
            latest_publication: components["schemas"]["OwnerEquityDailyPublicationSummary"] | null;
        };
        OwnerEquityDailySettingsBody: {
            enabled: boolean;
        };
        OwnerEquityDailySettingsResponse: {
            enabled: boolean;
        };
        OwnerEquityDailyPublicationPage: {
            items: components["schemas"]["OwnerEquityDailyPublicationSummary"][];
            next_cursor: string | null;
            has_more: boolean;
        };
        /** @enum {string} */
        OwnerEquityDailyCondition: "Bullish" | "Neutral" | "Bearish";
        /** @enum {string} */
        OwnerEquityDailySelectionReason: "SELECTED" | "CONDITION_NOT_BULLISH" | "SELECTION_LIMIT_REACHED";
        OwnerEquityDailyItem: {
            instrument_id: string;
            display_name: string | null;
            rank: number;
            condition: components["schemas"]["OwnerEquityDailyCondition"];
            reason: components["schemas"]["OwnerEquityDailySelectionReason"];
            recommendation_order: number | null;
            target_weight_bps: number;
            return_20: number;
            sma_20: number;
            sma_60: number;
            volatility_120: number;
            /** Format: uuid */
            membership_id: string;
            /** Format: uuid */
            generation_id: string;
            generation: number;
        };
        OwnerEquityDailyPublicationDetail: {
            /** Format: uuid */
            publication_id: string;
            /** @example 2026-01-31 */
            session_date: string;
            /** Format: date-time */
            published_at: string;
            evaluated_count: number;
            selected_count: number;
            cash_weight_bps: number;
            /** Format: uuid */
            signal_snapshot_id: string;
            factor_version: string;
            rule_version: string;
            items: components["schemas"]["OwnerEquityDailyItem"][];
        };
        OwnerBetaEquitySignalsLatest: {
            provenance: components["schemas"]["OwnerBetaEquitySignalsProvenance"];
            rows: components["schemas"]["OwnerBetaEquitySignalRow"][];
            top5: components["schemas"]["OwnerBetaEquitySignalRow"][];
        };
        OwnerBetaEquitySignalsScreen: {
            provenance: components["schemas"]["OwnerBetaEquitySignalsProvenance"];
            rows: components["schemas"]["OwnerBetaEquitySignalRow"][];
        };
        OwnerBetaEquitySignalsDetail: {
            provenance: components["schemas"]["OwnerBetaEquitySignalsProvenance"];
            signal: components["schemas"]["OwnerBetaEquitySignalRow"];
            factor_explanations: components["schemas"]["OwnerBetaEquitySignalFactor"][];
            condition_reasons: components["schemas"]["OwnerBetaEquitySignalReasonClause"][];
        };
        OwnerBetaEquitySignalsProvenance: {
            audience: string;
            capability: string;
            selection_basis: string;
            index_membership: string;
            redistribution: string;
            publication_status: string;
            materialization_status: string;
            registration_status: string;
            universe_sha256: string;
            entitlement_sha256: string;
            registry_sha256: string;
            artifact_content_sha256: string;
            snapshot_content_sha256: string;
            batch_id: string;
            as_of: string;
            factor_version: string;
            vendor_snapshot: boolean;
            strict_pit: boolean;
            original_price: boolean;
            warning: components["schemas"]["OwnerBetaEquitySignalWarning"];
            activity_proxy: string;
        };
        OwnerBetaEquitySignalRow: {
            instrument_id: string;
            instrument_name: string;
            rank: number;
            score: number;
            condition: components["schemas"]["OwnerBetaEquitySignalCondition"];
            return_20: number;
            return_60: number;
            return_120: number;
            volatility_20: number;
            volatility_60: number;
            volatility_120: number;
            max_drawdown_120: number;
            sma_20: number;
            sma_60: number;
            average_volume_20: number;
            volume_ratio_20_60: number;
            average_trading_value_20: number;
        };
        OwnerBetaEquitySignalFactor: {
            factor: string;
            value: number;
            interpretation: string;
        };
        OwnerBetaEquitySignalWarning: string;
        OwnerBetaEquitySignalReasonClause: string;
        /** @enum {string} */
        OwnerBetaEquitySignalCondition: "BULLISH" | "NEUTRAL" | "BEARISH";
        OwnerBetaEquitySignalsScreenBody: {
            instrument_ids?: string[] | null;
            conditions?: components["schemas"]["OwnerBetaEquitySignalsScreenConditions"];
            condition?: components["schemas"]["OwnerBetaEquitySignalCondition"][] | null;
        };
        OwnerBetaEquitySignalsScreenConditions: {
            score?: components["schemas"]["OwnerBetaEquitySignalsFiniteRange"] | null;
            return_20?: components["schemas"]["OwnerBetaEquitySignalsFiniteRange"] | null;
            return_60?: components["schemas"]["OwnerBetaEquitySignalsFiniteRange"] | null;
            return_120?: components["schemas"]["OwnerBetaEquitySignalsFiniteRange"] | null;
            volatility_20?: components["schemas"]["OwnerBetaEquitySignalsFiniteRange"] | null;
            volatility_60?: components["schemas"]["OwnerBetaEquitySignalsFiniteRange"] | null;
            volatility_120?: components["schemas"]["OwnerBetaEquitySignalsFiniteRange"] | null;
            max_drawdown_120?: components["schemas"]["OwnerBetaEquitySignalsFiniteRange"] | null;
            average_trading_value_20?: components["schemas"]["OwnerBetaEquitySignalsFiniteRange"] | null;
            trend_up?: boolean | null;
        };
        OwnerBetaEquitySignalsFiniteRange: {
            min?: number | null;
            max?: number | null;
        };
        OwnerEquityV2AddBody: {
            /** @example 005930 */
            instrument_code: string;
        };
        /** @description Canonical decimal integer in 0..9223372036854775807. */
        OwnerMarketStreamCounter: string;
        /** @description Canonical decimal integer in 1..9223372036854775807. */
        OwnerMarketStreamPositiveCounter: string;
        OwnerMarketStreamIdentity: {
            /** Format: uuid */
            membership_id: string;
            instrument_id: string;
            generation: number;
        };
        /** @description Maximum JSON body 16384 bytes. Initial sequence is 0; each replacement or renewal increments the prior sequence by one. Entire set is replaced atomically. */
        OwnerMarketStreamLeaseBody: {
            /** @constant */
            schema_version: 2;
            /** Format: uuid */
            consumer_id: string;
            renewal_sequence: number;
            /** @description Ascending canonical membership UUID order; no repeated membership or instrument. */
            identities: components["schemas"]["OwnerMarketStreamIdentity"][];
        };
        /** @description Release carries the last accepted renewal sequence. A released consumer cannot be resurrected; use a fresh consumer UUID. */
        OwnerMarketStreamReleaseBody: {
            /** @constant */
            schema_version: 2;
            /** Format: uuid */
            consumer_id: string;
            renewal_sequence: number;
        };
        OwnerMarketStreamLease: {
            /** @constant */
            schema_version: 2;
            /** Format: uuid */
            lease_id: string;
            /** Format: uuid */
            consumer_id: string;
            renewal_sequence: number;
            /** Format: date-time */
            lease_expires_at: string;
            /** @constant */
            renew_after_ms: 15000;
            /** @description Ascending canonical membership UUID order; no repeated membership or instrument. */
            identities: components["schemas"]["OwnerMarketStreamIdentity"][];
        };
        OwnerMarketStreamRelease: {
            /** @constant */
            schema_version: 2;
            /** Format: uuid */
            lease_id: string;
            /** @constant */
            released: true;
        };
        /** @enum {string} */
        OwnerMarketStreamConnection: "DISCONNECTED" | "CONNECTING" | "CONNECTED" | "BACKOFF" | "STOPPED";
        /** @enum {string} */
        OwnerMarketStreamReasonCode: "FEATURE_DISABLED" | "NO_ACTIVE_DEMAND" | "CALENDAR_UNAVAILABLE" | "SESSION_WINDOW_UNAVAILABLE" | "SESSION_CLOSED" | "AWAITING_FIRST_TRADE" | "QUOTE_STALE" | "CONNECTION_LOST" | "RECONNECT_GAP" | "SUBSCRIPTION_PENDING" | "SUBSCRIPTION_REJECTED" | "SUBSCRIPTION_AMBIGUOUS" | "APPROVAL_UNAVAILABLE" | "BUDGET_EXHAUSTED" | "PRODUCER_UNAVAILABLE" | "PIPELINE_LAG" | "WIRE_SCHEMA_MISMATCH" | "PROVIDER_RESPONSE_INVALID" | "QUOTE_VALUE_INVALID" | "MARKET_CLASS_UNSUPPORTED" | "LOCAL_INGRESS_LIMIT" | "RESYNC_REQUIRED" | "ACCESS_REVOKED";
        OwnerMarketStreamSession: {
            /** Format: date */
            date: string;
            /** @constant */
            timezone: "Asia/Seoul";
            /** @constant */
            calendar_source: "kis";
            /** @constant */
            calendar_source_version: "kis-chk-holiday-v1:schema-1";
            calendar_content_sha256: string;
            window_contract_sha256: string;
        };
        /** @description A same-day authorized capture retains its original timestamps, epoch and versions when shown as LAST_KNOWN. */
        OwnerMarketStreamQuote: {
            price: string;
            base_price: null;
            /** @constant */
            base_price_reason: "NOT_PROVIDED_BY_CHANNEL";
            change_from_previous_day: string;
            change_percent_from_previous_day: string;
            /** @enum {string} */
            direction: "UP" | "DOWN" | "FLAT" | "LIMIT_UP" | "LIMIT_DOWN";
            trade_volume: string;
            cumulative_volume: string;
            /** @description Halt observation as of this quote; does not assert current tradability. */
            halted: boolean;
            /** Format: date */
            business_date: string;
            trade_time: string;
            /** Format: date-time */
            provider_trade_at: string;
            /** Format: date-time */
            received_at: string;
            /** Format: date-time */
            committed_at: string;
            /** Format: uuid */
            epoch: string;
            quote_version: components["schemas"]["OwnerMarketStreamPositiveCounter"];
            receive_ordinal: components["schemas"]["OwnerMarketStreamPositiveCounter"];
        };
        OwnerMarketStreamRow: {
            /** Format: uuid */
            membership_id: string;
            instrument_id: string;
            generation: number;
            /** Format: uuid */
            row_generation: string;
            /** @constant */
            venue: "KRX";
            /** @constant */
            currency: "KRW";
            /** @constant */
            source: "KIS_MARKET_WS";
            /** @constant */
            wire_version: "kis-h0stcnt0-20260914-v1";
            session: components["schemas"]["OwnerMarketStreamSession"] | null;
            /** @enum {string} */
            subscription: "DESIRED" | "PENDING" | "ACKED" | "REJECTED" | "ABSENT";
            connection: components["schemas"]["OwnerMarketStreamConnection"];
            /** @enum {string} */
            market_state: "OPEN" | "CLOSED" | "UNKNOWN";
            /** @enum {string} */
            freshness: "RECENT" | "STALE" | "UNAVAILABLE";
            /** @enum {string} */
            availability: "LIVE" | "LAST_KNOWN" | "AWAITING_FIRST_TRADE" | "UNAVAILABLE";
            reason_code: components["schemas"]["OwnerMarketStreamReasonCode"] | null;
            state_version: components["schemas"]["OwnerMarketStreamCounter"];
            gap_open: boolean;
            session_has_gap: boolean;
            gap_generation: components["schemas"]["OwnerMarketStreamCounter"];
            quote: components["schemas"]["OwnerMarketStreamQuote"] | null;
        };
        OwnerMarketStreamSnapshotBody: {
            /** Format: uuid */
            lease_id: string;
            /** Format: date-time */
            lease_expires_at: string;
            /** @description Ascending canonical membership UUID order; memberships and instruments must each be unique. Delta rows completely replace their previous row. */
            rows: components["schemas"]["OwnerMarketStreamRow"][];
        };
        OwnerMarketStreamDeltaBody: {
            /** @description Ascending canonical membership UUID order; memberships and instruments must each be unique. Delta rows completely replace their previous row. */
            rows: components["schemas"]["OwnerMarketStreamRow"][];
        };
        OwnerMarketStreamStatusBody: {
            connection: components["schemas"]["OwnerMarketStreamConnection"];
            reason_code: components["schemas"]["OwnerMarketStreamReasonCode"] | null;
            gap_open: boolean;
            session_has_gap: boolean;
            gap_generation: components["schemas"]["OwnerMarketStreamCounter"];
        };
        OwnerMarketStreamResetBody: {
            /** @constant */
            reason_code: "RESYNC_REQUIRED";
        };
        /** @description The SSE event field supplies the event kind; the SSE id is stream_id:event_sequence. This cursor is not a broker sequence or replay authorization. */
        OwnerMarketStreamSnapshotEvent: {
            /** @constant */
            schema_version: 2;
            /** Format: uuid */
            stream_id: string;
            event_sequence: components["schemas"]["OwnerMarketStreamPositiveCounter"];
            /** Format: date-time */
            server_time: string;
            body: components["schemas"]["OwnerMarketStreamSnapshotBody"];
        };
        /** @description The SSE event field supplies the event kind; the SSE id is stream_id:event_sequence. This cursor is not a broker sequence or replay authorization. */
        OwnerMarketStreamDeltaEvent: {
            /** @constant */
            schema_version: 2;
            /** Format: uuid */
            stream_id: string;
            event_sequence: components["schemas"]["OwnerMarketStreamPositiveCounter"];
            /** Format: date-time */
            server_time: string;
            body: components["schemas"]["OwnerMarketStreamDeltaBody"];
        };
        /** @description The SSE event field supplies the event kind; the SSE id is stream_id:event_sequence. This cursor is not a broker sequence or replay authorization. */
        OwnerMarketStreamStatusEvent: {
            /** @constant */
            schema_version: 2;
            /** Format: uuid */
            stream_id: string;
            event_sequence: components["schemas"]["OwnerMarketStreamPositiveCounter"];
            /** Format: date-time */
            server_time: string;
            body: components["schemas"]["OwnerMarketStreamStatusBody"];
        };
        /** @description The SSE event field supplies the event kind; the SSE id is stream_id:event_sequence. This cursor is not a broker sequence or replay authorization. */
        OwnerMarketStreamResetEvent: {
            /** @constant */
            schema_version: 2;
            /** Format: uuid */
            stream_id: string;
            event_sequence: components["schemas"]["OwnerMarketStreamPositiveCounter"];
            /** Format: date-time */
            server_time: string;
            body: components["schemas"]["OwnerMarketStreamResetBody"];
        };
        OwnerIntradayQuoteDemandBody: {
            /** @constant */
            schema_version: 1;
            /** Format: uuid */
            consumer_id: string;
            /** Format: uuid */
            membership_id: string;
            generation: number;
            renewal_sequence: number;
        };
        OwnerIntradayQuoteReleaseBody: {
            /** @constant */
            schema_version: 1;
            /** Format: uuid */
            consumer_id: string;
            renewal_sequence: number;
        };
        OwnerIntradayQuoteDemand: {
            /** @constant */
            schema_version: 1;
            /** Format: uuid */
            demand_id: string;
            /** Format: uuid */
            consumer_id: string;
            /** Format: uuid */
            membership_id: string;
            instrument_id: string;
            generation: number;
            renewal_sequence: number;
            /** Format: date-time */
            lease_expires_at: string;
            /** @constant */
            renew_after_ms: 15000;
        };
        /** @enum {string} */
        OwnerIntradayQuoteDirection: "UP" | "DOWN" | "FLAT" | "LIMIT_UP" | "LIMIT_DOWN";
        /** @enum {string} */
        OwnerIntradayQuoteMarketState: "OPEN" | "CLOSED" | "HALTED" | "UNKNOWN";
        /** @enum {string} */
        OwnerIntradayQuoteFreshness: "RECENT" | "STALE" | "UNAVAILABLE";
        /** @enum {string} */
        OwnerIntradayQuoteReasonCode: "NO_ACTIVE_DEMAND" | "QUOTE_PENDING" | "QUOTE_STALE" | "PROVIDER_TIMEOUT" | "PROVIDER_RATE_LIMITED" | "PROVIDER_UNAVAILABLE" | "PROVIDER_RESPONSE_INVALID" | "QUOTE_VALUE_INVALID" | "QUOTE_BUDGET_EXHAUSTED" | "CALENDAR_UNAVAILABLE" | "SESSION_WINDOW_UNAVAILABLE" | "SESSION_CLOSED" | "INSTRUMENT_HALTED" | "PRODUCER_UNAVAILABLE" | "FEATURE_DISABLED";
        OwnerIntradayQuoteSession: {
            /** @example 2026-01-31 */
            date: string;
            /** @constant */
            timezone: "Asia/Seoul";
            /** @constant */
            calendar_source: "kis";
            /** @constant */
            calendar_source_version: "kis-chk-holiday-v1:schema-1";
            calendar_content_sha256: string;
            window_contract_sha256: string;
        };
        OwnerIntradayQuotePayload: {
            price: string;
            base_price: string;
            change_from_previous_day: string;
            change_percent_from_previous_day: string;
            direction: components["schemas"]["OwnerIntradayQuoteDirection"];
            /** Format: date-time */
            received_at: string;
            /** Format: date-time */
            last_success_at: string;
            quote_version: string;
        };
        OwnerIntradayQuote: {
            /** @constant */
            schema_version: 1;
            /** Format: uuid */
            membership_id: string;
            instrument_id: string;
            /** @constant */
            venue: "KRX";
            /** @constant */
            currency: "KRW";
            generation: number;
            session: components["schemas"]["OwnerIntradayQuoteSession"] | null;
            market_state: components["schemas"]["OwnerIntradayQuoteMarketState"];
            freshness: components["schemas"]["OwnerIntradayQuoteFreshness"];
            reason_code: components["schemas"]["OwnerIntradayQuoteReasonCode"] | null;
            quote: components["schemas"]["OwnerIntradayQuotePayload"] | null;
            /** @constant */
            next_poll_after_ms: 5000;
        };
        /** @enum {string} */
        OwnerEquityV2Lifecycle: "REQUESTED" | "VALIDATING" | "BACKFILLING" | "MATERIALIZING" | "READY" | "INSUFFICIENT_HISTORY" | "FAILED" | "DISABLED";
        OwnerEquityV2Policy: {
            max_active_instruments: number;
            active_instruments: number;
            remaining_capacity: number;
            target_observed_sessions: number;
            minimum_observed_sessions: number;
        };
        OwnerEquityV2Coverage: {
            observed_sessions: number;
            target_observed_sessions: number;
            minimum_observed_sessions: number;
            /** @example 2026-01-31 */
            first_session?: string;
            /** @example 2026-01-31 */
            last_session?: string;
        };
        OwnerEquityV2Failure: {
            code: string;
            retryable: boolean;
        };
        /** @description Earliest trading date with differing fields in this incremental job, in open, high, low, close, volume order. */
        OwnerEquityV2OverlapConflict: {
            /** @example 2026-01-31 */
            session_date: string;
            changed_fields: ("open" | "high" | "low" | "close" | "volume")[];
        };
        /** @description Latest incremental attempt for the next admitted generation failed. READY data remains usable. Omitted after a newer non-failed attempt, successful admission or disable; no retry authority is implied. */
        OwnerEquityV2RefreshFailure: {
            code: string;
            /** @example 2026-01-31 */
            requested_through: string;
            /** Format: date-time */
            failed_at: string;
            /** @description Failed incremental overlap jobs for this Owner, membership, instrument and next generation. Available on a negotiated membership GET when its latest job failed with this code. */
            overlap_failure_count?: number;
            /** @description Available when the latest overlap job recorded conflict details and the Owner requested them. */
            first_conflict?: components["schemas"]["OwnerEquityV2OverlapConflict"];
        };
        OwnerEquityV2Membership: {
            /** Format: uuid */
            id: string;
            instrument_id: string;
            lifecycle: components["schemas"]["OwnerEquityV2Lifecycle"];
            generation: number;
            coverage: components["schemas"]["OwnerEquityV2Coverage"];
            failure?: components["schemas"]["OwnerEquityV2Failure"];
            refresh_failure?: components["schemas"]["OwnerEquityV2RefreshFailure"];
            /** Format: date-time */
            requested_at: string;
            /** Format: date-time */
            disabled_at?: string;
            /** Format: date-time */
            updated_at: string;
        };
        OwnerEquityV2MembershipList: {
            policy: components["schemas"]["OwnerEquityV2Policy"];
            memberships: components["schemas"]["OwnerEquityV2Membership"][];
        };
        OwnerEquityV2MembershipStatus: {
            policy: components["schemas"]["OwnerEquityV2Policy"];
            membership: components["schemas"]["OwnerEquityV2Membership"];
        };
        OwnerEquityV2Mutation: {
            resource: components["schemas"]["OwnerEquityV2Membership"];
            /** Format: uuid */
            job_id: string;
            duplicate_active: boolean;
        };
        OwnerEquityV2Snapshot: {
            /** Format: uuid */
            snapshot_id: string;
            /** @example 2026-01-31 */
            as_of: string;
            universe_sha256: string;
            row_count: number;
            /** Format: date-time */
            published_at: string;
        };
        OwnerEquityV2Signal: {
            instrument_id: string;
            generation: number;
            rank: number;
            score: number;
            condition: components["schemas"]["OwnerBetaEquitySignalCondition"];
            return_20: number;
            return_60: number;
            return_120: number;
            volatility_20: number;
            volatility_60: number;
            volatility_120: number;
            max_drawdown_120: number;
            sma_20: number;
            sma_60: number;
            average_volume_20: number;
            volume_ratio_20_60: number;
            average_trading_value_20: number;
        };
        OwnerEquityV2LatestSignals: {
            snapshot: components["schemas"]["OwnerEquityV2Snapshot"];
            rows: components["schemas"]["OwnerEquityV2Signal"][];
            top5: components["schemas"]["OwnerEquityV2Signal"][];
        };
        OwnerEquityV2ScreenSignals: {
            snapshot: components["schemas"]["OwnerEquityV2Snapshot"];
            rows: components["schemas"]["OwnerEquityV2Signal"][];
        };
        OwnerEquityV2SignalDetail: {
            snapshot: components["schemas"]["OwnerEquityV2Snapshot"];
            signal: components["schemas"]["OwnerEquityV2Signal"];
        };
        /** @enum {string} */
        OwnerEquityV2ChartRange: "1m" | "3m" | "6m" | "1y";
        /** @enum {string} */
        OwnerEquityV2ChartFreshness: "CURRENT" | "STALE" | "UNVERIFIABLE";
        /** @enum {string} */
        OwnerEquityV2ChartPriceSemantics: "ORIGINAL_UNADJUSTED";
        OwnerEquityV2ChartLatest: {
            /** @example 2026-01-31 */
            session_date: string;
            close: number;
            change: number;
            change_rate: number;
            volume: number;
        };
        OwnerEquityV2ChartBar: {
            /** @example 2026-01-31 */
            session_date: string;
            open: number;
            high: number;
            low: number;
            close: number;
            volume: number;
            sma_20: number | null;
            sma_60: number | null;
        };
        OwnerEquityV2Chart: {
            /** Format: uuid */
            snapshot_id: string;
            instrument_id: string;
            generation: number;
            range: components["schemas"]["OwnerEquityV2ChartRange"];
            /** @example 2026-01-31 */
            as_of: string;
            freshness: components["schemas"]["OwnerEquityV2ChartFreshness"];
            /** Format: date */
            expected_as_of: string | null;
            price_semantics: components["schemas"]["OwnerEquityV2ChartPriceSemantics"];
            latest: components["schemas"]["OwnerEquityV2ChartLatest"];
            bars: components["schemas"]["OwnerEquityV2ChartBar"][];
            warnings: ("NOT_REALTIME" | "CORPORATE_ACTIONS_NOT_ADJUSTED" | "RESEARCH_ONLY")[];
        };
        OwnerEquityV2ScreenBody: {
            instrument_ids?: string[] | null;
            conditions?: components["schemas"]["OwnerBetaEquitySignalCondition"][] | null;
        };
        CandidateDatasetPins: {
            /** Format: uuid */
            universe_snapshot_id: string;
            price: {
                /** Format: uuid */
                dataset_version_id: string;
                curated_version: number;
                manifest_sha256: string;
            };
            market_status: components["schemas"]["CandidateSourcePin"];
            flow: components["schemas"]["CandidateSourcePin"];
            fundamental: components["schemas"]["CandidateSourcePin"];
            /** Format: uuid */
            sector_version_id: string;
            input_identity_sha256: string;
        };
        /**
         * @description Point-in-time candidate universe; omitted API queries default to kospi200.
         * @enum {string}
         */
        UniverseKey: "kospi200" | "kosdaq150";
        CandidateSourcePin: {
            /** Format: uuid */
            dataset_version_id: string;
            manifest_sha256: string;
        };
        CandidateScores: {
            flow: number | null;
            fundamental: number | null;
            technical: number | null;
            total: number | null;
        };
        CandidateCoverage: {
            flow: number;
            fundamental: number;
            technical: number;
        };
        CandidateAnalysis: {
            /** Format: uuid */
            analysis_id: string;
            /** Format: uuid */
            run_id: string;
            universe: components["schemas"]["UniverseKey"];
            /** @example 005930.KRX */
            instrument_id: string;
            name?: string | null;
            sector_code: string;
            /**
             * @description Versioned fundamental scoring profile selected for the instrument.
             * @enum {string}
             */
            fundamental_profile: "candidate-non-financial-v1" | "candidate-financial-v1" | "unsupported";
            eligible: boolean;
            exclusion_codes: string[];
            scores: components["schemas"]["CandidateScores"];
            coverage: components["schemas"]["CandidateCoverage"];
            /** @enum {string} */
            evidence_strength: "STRONG" | "MODERATE" | "WEAK";
            rank?: number | null;
            /** @enum {string} */
            normalization_scope: "SECTOR" | "UNIVERSE_FALLBACK" | "UNAVAILABLE";
            factors: {
                [key: string]: unknown;
            };
            /** @description Deterministic upside/neutral/downside trigger records; never probabilities or target prices. */
            scenarios: {
                [key: string]: unknown;
            };
            provenance: {
                [key: string]: unknown;
            };
            content_sha256: string;
        };
        CandidateResearchEnvelope: {
            universe?: components["schemas"]["UniverseKey"] | null;
            /** @enum {string} */
            state: "READY" | "STALE";
            /** @example 2026-01-31 */
            as_of: string;
            /** Format: date-time */
            cutoff_at: string;
            scoring_config: {
                version: string;
                sha256: string;
            };
            dataset_pins: components["schemas"]["CandidateDatasetPins"];
            license_attributions: components["schemas"]["CandidateLicenseAttribution"][];
            disclaimer: string;
        };
        CandidateLicenseAttribution: {
            /** @enum {string} */
            source: "price" | "universe" | "market_status" | "flow" | "fundamental" | "sector";
            dataset_id: string;
            license_ref: string;
            /** Format: uuid */
            entitlement_id: string;
            contract_reference: string;
            contract_document_sha256: string;
        };
        CandidateFeed: components["schemas"]["CandidateResearchEnvelope"] & {
            /** Format: uuid */
            feed_id: string;
            universe: components["schemas"]["UniverseKey"];
            /** Format: date-time */
            published_at: string;
            computation_seq: number;
            items: components["schemas"]["CandidateAnalysis"][];
        };
        StockAnalysisResponse: components["schemas"]["CandidateResearchEnvelope"] & {
            universe: components["schemas"]["UniverseKey"];
            analysis: components["schemas"]["CandidateAnalysis"];
        };
        ScreenCriteria: {
            /** @description One or both universes; omitted defaults to kospi200. */
            universes?: components["schemas"]["UniverseKey"][];
            sectors?: string[];
            evidence_strength?: ("STRONG" | "MODERATE" | "WEAK")[];
            min_total_score?: number | null;
            min_flow_score?: number | null;
            min_fundamental_score?: number | null;
            min_technical_score?: number | null;
        };
        ScreenerQueryBody: {
            /**
             * Format: uuid
             * @description Legacy exact single-universe run pin; incompatible with both universes.
             */
            run_id?: string | null;
            /** @example 2026-01-31 */
            as_of?: string;
            criteria: components["schemas"]["ScreenCriteria"];
            /** @description opaque HMAC-signed frozen run-set/universe/decimal-score/instrument cursor (v2; legacy v1 is KOSPI-only) */
            cursor?: string | null;
            /** @default 25 */
            limit: number | null;
        };
        ScreenerResult: components["schemas"]["CandidateResearchEnvelope"] & {
            universe?: components["schemas"]["UniverseKey"] | null;
            universes: components["schemas"]["UniverseKey"][];
            /** Format: uuid */
            run_id?: string | null;
            run_ids: {
                universe: components["schemas"]["UniverseKey"];
                /** Format: uuid */
                run_id: string;
            }[];
            items: components["schemas"]["CandidateAnalysis"][];
            next_cursor: string | null;
        };
        SavedScreenBody: {
            name: string;
            criteria: components["schemas"]["ScreenCriteria"];
        };
        SavedScreen: {
            /** Format: uuid */
            id: string;
            name: string;
            /** @enum {integer} */
            criteria_schema_version: 1 | 2;
            criteria: components["schemas"]["ScreenCriteria"];
            /** Format: date-time */
            created_at: string;
            /** Format: date-time */
            updated_at: string;
        };
        SavedScreenList: {
            items: components["schemas"]["SavedScreen"][];
        };
        DeleteSavedScreenResult: {
            /** Format: uuid */
            id: string;
            /** @constant */
            deleted: true;
        };
        BacktestRun: {
            /** Format: uuid */
            id: string;
            /** Format: uuid */
            owner_user_id: string;
            /** @description Whether the current actor may mutate or cancel this run */
            can_manage: boolean;
            strategy_id: string;
            strategy_version: string;
            dataset_version?: string;
            engine?: string;
            engine_version?: string;
            /** @enum {string} */
            status: "PENDING" | "RUNNING" | "SUCCEEDED" | "FAILED" | "CANCELED";
            /** Format: uuid */
            job_id?: string | null;
            config_sha256?: string;
            benchmark?: string | null;
            start_date?: string | null;
            end_date?: string | null;
            /** Format: date-time */
            started_at?: string | null;
            /** Format: date-time */
            finished_at?: string | null;
            /** Format: date-time */
            created_at?: string;
            summary?: {
                [key: string]: unknown;
            };
        };
        BacktestBody: {
            /** Format: uuid */
            strategy_config_id: string;
            /** Format: uuid */
            dataset_version_id: string;
            /** @example 2026-01-31 */
            start_date: string;
            /** @example 2026-01-31 */
            end_date: string;
            initial_cash: {
                /**
                 * @description KRW first; unsupported currencies are 422 UNSUPPORTED_MARKET_CURRENCY
                 * @enum {string}
                 */
                currency: "KRW";
                /** @description fixed-point decimal string */
                amount: string;
            };
            /**
             * @description member of the fixed Korean ETF v1 universe
             * @example 069500.KRX
             */
            benchmark: string;
            /**
             * @description Same identities as an account's profile; CUSTOM is not yet selectable and is rejected rather than substituted
             * @enum {string}
             */
            cost_profile_id: "KRX_ETF_DEFAULT" | "CUSTOM";
            /** @example daily-close-next-open@1 */
            execution_profile: string;
            /** @default false */
            robustness: boolean;
        };
        Metric: {
            metric_key: string;
            /** @description decimal string */
            metric_value: string;
        };
        Artifact: {
            /** Format: uuid */
            id: string;
            /** Format: uuid */
            run_id: string;
            /** @enum {string} */
            artifact_type: "EQUITY_CURVE" | "DRAWDOWN_CURVE" | "MONTHLY_RETURNS" | "ORDERS" | "FILLS" | "POSITIONS" | "CASH_LEDGER" | "FEES" | "BENCHMARK";
            row_count: number;
            sha256: string;
            size_bytes: number;
            summary?: {
                [key: string]: unknown;
            };
            /** @description versioned API path; never a filesystem URL */
            download_path: string;
        };
        Equity: {
            /** Format: uuid */
            run_id: string;
            artifact: components["schemas"]["Artifact"];
            summary: {
                [key: string]: unknown;
            };
        };
        Trade: {
            /** Format: uuid */
            run_id: string;
            artifact_type: string;
            artifact: components["schemas"]["Artifact"];
        };
        Compare: {
            run_ids: string[];
            runs: {
                /** Format: uuid */
                run_id?: string;
                strategy_id?: string;
                status?: string;
                summary?: Record<string, never>;
            }[];
            deltas: {
                [key: string]: string;
            };
        };
        CompareBody: {
            run_ids: string[];
        };
        Cancel: {
            /** Format: uuid */
            run_id: string;
            /** Format: uuid */
            job_id?: string | null;
            /** @enum {string} */
            status: "CANCEL_REQUESTED";
        };
        /** @description One entry per requested derived-run child; each entry changes exactly one axis (design 9.5). Omitting axes runs the standard adverse/extreme cost-stress pair. A canceled parent run cascades to every child job through the existing cancel route. */
        RobustnessSuiteBody: {
            axes?: {
                /** @enum {string} */
                axis: "parameter_neighborhood" | "cost_stress" | "period_split" | "walk_forward" | "execution_delay" | "benchmark_comparison";
                parameter?: string;
                delta?: unknown;
                profile_id?: string;
                profile_version?: number;
                /** @example 2026-01-31 */
                train_end?: string;
                /** @example 2026-01-31 */
                validation_end?: string;
                window_sessions?: number;
                step_sessions?: number;
                delay_sessions?: number;
                benchmark_id?: string;
            }[];
            /** @description The train/validation boundary a period_split child must never read past (FR-ROB-001). */
            holdout?: {
                /** @example 2026-01-31 */
                train_end: string;
                /** @example 2026-01-31 */
                validation_end: string;
            };
        };
        Robustness: {
            /** Format: uuid */
            run_id: string;
            /** Format: uuid */
            suite_id: string;
            children: {
                /** Format: uuid */
                run_id: string;
                /** Format: uuid */
                job_id: string;
                axis: string;
                /** @enum {string} */
                status: "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED" | "CANCELED";
            }[];
        };
        Account: {
            /** Format: uuid */
            id: string;
            /** Format: uuid */
            owner_user_id: string;
            /** @description Whether the current actor may change this account */
            can_manage: boolean;
            /**
             * @description LIVE accounts are Phase 3 Owner-only and never creatable via this route
             * @enum {string}
             */
            account_type: "PAPER";
            name: string;
            /** @enum {string} */
            currency: "KRW";
            /** @enum {string} */
            status: "ACTIVE" | "SUSPENDED" | "CLOSED";
            /** @description The opening deposit; current cash is derived from cash_ledger, never cached here */
            initial_cash?: string | null;
            /** @enum {string} */
            cost_profile_id: "KRX_ETF_DEFAULT" | "CUSTOM";
            cost_profile_version: number;
            /** Format: date-time */
            created_at?: string;
            /** Format: date-time */
            updated_at?: string;
        };
        NewAccountBody: {
            name: string;
            /** @enum {string} */
            currency: "KRW";
            /** @example 100000000 */
            initial_cash: string;
            /**
             * @description Defaults to KRX_ETF_DEFAULT; CUSTOM is not yet configurable through this route
             * @enum {string}
             */
            cost_profile_id?: "KRX_ETF_DEFAULT" | "CUSTOM";
        };
        BindStrategy: {
            /** Format: uuid */
            account_id: string;
            /** Format: uuid */
            strategy_config_id: string;
            strategy_id: string;
            strategy_version: string;
            /** Format: date-time */
            bound_at: string;
        };
        PerformancePoint: {
            /** @example 2026-01-31 */
            trading_date: string;
            /** @example 100000000 */
            equity: string;
            /** @example 100000000 */
            cash: string;
            /** @example 100000000 */
            positions_value: string;
            /** @enum {string} */
            currency: "KRW";
            /** @description Day-over-day return, computed on read from ledger-derived equity; absent on the first point */
            return_pct?: string | null;
            /** @description Whether cash agrees with cash_ledger, the authority, as of this date */
            cash_reconciled: boolean;
        };
        Performance: {
            /** Format: uuid */
            account_id: string;
            points: components["schemas"]["PerformancePoint"][];
            /** @description Rendered verbatim; Paper results are simulated and never a guarantee of future returns */
            disclaimer: string;
        };
        Lineage: {
            /** Format: uuid */
            account_id: string;
            /** @description Immutable strategy-binding history; a rebind closes the old row and opens a new one (branching lineage) */
            bindings: {
                /** Format: uuid */
                strategy_config_id: string;
                strategy_id: string;
                strategy_version: string;
                /** Format: date-time */
                bound_at: string;
                /** Format: date-time */
                unbound_at?: string | null;
                active: boolean;
            }[];
            /** @description Each close(T) computation and the session T+1 it executed at */
            targets: {
                /** Format: uuid */
                id: string;
                /** @example 2026-01-31 */
                computed_on: string;
                /** @example 2026-01-31 */
                effective_date: string;
                /** @enum {string} */
                status: "PENDING" | "EXECUTED" | "SKIPPED";
                /** Format: date-time */
                executed_at?: string | null;
            }[];
        };
        /** @description Computed on read, never stored, so it cannot go stale against the lineage it describes. */
        Parity: {
            /** Format: uuid */
            account_id: string;
            /** @example 2026-01-31 */
            as_of: string;
            /**
             * @description NOT_COMPARABLE means the two sides came from different strategy/data/as-of inputs, so no parity claim is meaningful
             * @enum {string}
             */
            status: "MATCH" | "DIVERGENT" | "NOT_COMPARABLE";
            lineage: {
                [key: string]: unknown;
            };
            divergences: {
                [key: string]: unknown;
            }[];
            /** @description Stated on every report: backtest fills come from the NT engine, Paper fills are modeled at the next raw open plus slippage */
            fill_model_difference: string;
            /** @description True for DIVERGENT and NOT_COMPARABLE (design 15.3 grades a Paper divergence WARNING) */
            warrants_alert: boolean;
        };
        /** @description One feed row plus every attempt made to deliver it, so an outage is visible to the recipient and not only in the Owner's admin view (FR-RPT-002). */
        Notification: {
            /** Format: uuid */
            id: string;
            /** @enum {string} */
            kind: "job" | "recommendation" | "backtest" | "alert";
            title: string;
            body: string;
            /** Format: date-time */
            read_at?: string | null;
            /** Format: date-time */
            created_at: string;
            deliveries: {
                /** @enum {string} */
                channel: "web" | "email" | "admin";
                /** @enum {string} */
                status: "SUCCESS" | "FAILED";
                /** @description present only on FAILED; a recorded outage is never silent */
                error_detail?: string;
            }[];
        };
        BindStrategyBody: {
            /** Format: uuid */
            strategy_config_id: string;
        };
        OwnerBetaPaperConsentBody: {
            opt_in: boolean;
            /** Format: int64 */
            expected_epoch: number;
        };
        OwnerBetaPaperPreviewBody: {
            /** Format: uuid */
            recommendation_run_id: string;
            /** Format: int64 */
            expected_epoch: number;
        };
        OwnerBetaPaperApplyBody: {
            preview_token: string;
            /** Format: int64 */
            expected_epoch: number;
        };
        OwnerBetaPaperDailyPins: {
            admission_sha256: string;
            content_sha256: string;
            manifest_sha256: string;
            policy_sha256: string;
        };
        OwnerBetaPaperTargetWeight: {
            instrument_id: string;
            /** @example 100000000 */
            weight: string;
        };
        OwnerBetaPaperLineage: {
            /** Format: uuid */
            recommendation_run_id: string;
            /** Format: uuid */
            strategy_config_id: string;
            /** @example 2026-01-31 */
            signal_date: string;
            /** @example 2026-01-31 */
            effective_session: string;
            /** Format: int64 */
            control_epoch: number;
            /** Format: int64 */
            config_epoch: number;
            /** Format: int64 */
            daily_activation_epoch: number;
            cohort_sha256: string;
            daily_pins: components["schemas"]["OwnerBetaPaperDailyPins"];
            factor_snapshot_sha256: string;
            target_snapshot_sha256: string;
            signal_allocation_sha256: string;
            target_weights: components["schemas"]["OwnerBetaPaperTargetWeight"][];
        };
        OwnerBetaPaperObservedPrice: {
            instrument_id: string;
            /** @example 2026-01-31 */
            session_date: string;
            /** Format: date-time */
            observed_at: string;
        };
        OwnerBetaPaperCalculationResult: {
            /** @constant */
            schema: "owner-beta-paper-preview-result-v1";
            target_snapshot_sha256: string;
            signal_allocation_sha256: string;
            /** @enum {string} */
            plan_status: "REBALANCE" | "NO_TRADE";
            no_trade_reasons: string[];
            /** @example 100000000 */
            equity: string;
            /** @example 100000000 */
            cash_before: string;
            /** @example 100000000 */
            available_cash: string;
            /** @example 100000000 */
            leftover_cash: string;
            /** @example 100000000 */
            buy_notional: string;
            /** @example 100000000 */
            sell_notional: string;
            /** @example 100000000 */
            explicit_fees: string;
            /** @example 100000000 */
            informational_slippage: string;
            decisions: components["schemas"]["RebalancePreviewDecision"][];
            orders: components["schemas"]["RebalancePreviewOrder"][];
            cost_profile_id: string;
            cost_profile_version: number;
            price_observations: components["schemas"]["OwnerBetaPaperObservedPrice"][];
        };
        OwnerBetaPaperPreviewError: {
            code: string;
        };
        OwnerBetaPaperPreview: {
            /** @constant */
            schema: "owner-beta-paper-preview-v1";
            /** Format: uuid */
            preview_id: string;
            /** Format: uuid */
            job_id: string;
            /** Format: uuid */
            account_id: string;
            /** @enum {string} */
            status: "PENDING" | "RUNNING" | "READY" | "FAILED" | "APPLIED";
            /** @example 2026-01-31 */
            signal_date: string;
            /** @example 2026-01-31 */
            effective_session: string;
            /** Format: int64 */
            control_epoch: number;
            /** Format: int64 */
            config_epoch: number;
            /** Format: int64 */
            daily_activation_epoch: number;
            lineage: components["schemas"]["OwnerBetaPaperLineage"];
            preview_token: string | null;
            cost_profile_id: string | null;
            cost_profile_version: number | null;
            result: components["schemas"]["OwnerBetaPaperCalculationResult"] | null;
            error: components["schemas"]["OwnerBetaPaperPreviewError"] | null;
            /** Format: date-time */
            created_at: string;
            /** Format: date-time */
            started_at: string | null;
            /** Format: date-time */
            completed_at: string | null;
            /** Format: date-time */
            applied_at: string | null;
            /** Format: date-time */
            updated_at: string;
        };
        OwnerBetaPaperSessionSummary: {
            /** Format: uuid */
            pending_target_id: string;
            /** @example 2026-01-31 */
            effective_session: string;
            /** @enum {string} */
            state: "PENDING" | "WAITING_PRICE" | "WAITING_ADMISSION" | "HELD" | "BLOCKED" | "RECOVERY_REQUIRED" | "SETTLED_TRADE" | "SETTLED_NO_TRADE" | "VALUED";
            /** @enum {string|null} */
            settlement_kind: "TRADE" | "NO_TRADE" | null;
            reason_code: string | null;
            /** Format: date-time */
            source_original_retrieved_at: string | null;
            /** Format: date-time */
            input_admitted_at: string | null;
            /** Format: date-time */
            usable_at: string | null;
            /** Format: date-time */
            settled_at: string | null;
            /** Format: date-time */
            valued_at: string | null;
        };
        OwnerBetaPaperState: {
            /** @constant */
            schema: "owner-beta-paper-state-v1";
            /** @enum {string} */
            state: "DISABLED" | "UNBOUND" | "OFF" | "ENABLED" | "DRAINING" | "RESTORED_OFF" | "BLOCKED";
            /** Format: uuid */
            account_id: string | null;
            /** Format: uuid */
            strategy_config_id: string | null;
            strategy_id: string | null;
            strategy_version: string | null;
            /** Format: int64 */
            control_epoch: number | null;
            consent_present: boolean;
            daily_cohort_sha256: string | null;
            process_binding_sha256: string | null;
            sessions: components["schemas"]["OwnerBetaPaperSessionSummary"][];
        };
        OwnerBetaPaperConsent: {
            /** @constant */
            schema: "owner-beta-paper-consent-v1";
            /** Format: uuid */
            account_id: string;
            /** Format: uuid */
            event_id: string;
            /** Format: int64 */
            control_epoch: number;
            opt_in: boolean;
            consent_present: boolean;
            replayed: boolean;
        };
        OwnerBetaPaperApply: {
            /** @constant */
            schema: "owner-beta-paper-apply-v1";
            /** Format: uuid */
            preview_id: string;
            /** Format: uuid */
            pending_target_id: string;
            /** Format: uuid */
            lineage_id: string;
            /** @example 2026-01-31 */
            effective_session: string;
            /** Format: int64 */
            control_epoch: number;
            /** @constant */
            status: "APPLIED";
            replayed: boolean;
        };
        OwnerBetaPaperSessionAmounts: {
            cash_after: string | null;
            valuation_cash: string | null;
            positions_value: string | null;
            equity: string | null;
        };
        OwnerBetaPaperOrderReference: {
            /** Format: uuid */
            order_ref: string;
            /** Format: uuid */
            fill_ref: string;
        };
        OwnerBetaPaperComparison: {
            /** @enum {string} */
            disposition: "PRICE_RETURN_ONLY" | "NOT_COMPARABLE";
            reason: string;
        };
        OwnerBetaPaperSessionDetail: {
            /** @constant */
            schema: "owner-beta-paper-session-v1";
            /** Format: uuid */
            pending_target_id: string;
            /** @example 2026-01-31 */
            signal_date: string;
            /** @example 2026-01-31 */
            effective_session: string;
            /** @enum {string} */
            state: "PENDING" | "WAITING_PRICE" | "WAITING_ADMISSION" | "HELD" | "BLOCKED" | "RECOVERY_REQUIRED" | "SETTLED_TRADE" | "SETTLED_NO_TRADE" | "VALUED";
            /** @enum {string} */
            processing_origin: "MANUAL" | "AUTO" | "RECOVERY";
            lineage: components["schemas"]["OwnerBetaPaperLineage"];
            /** Format: date-time */
            source_original_retrieved_at: string | null;
            /** Format: date-time */
            input_admitted_at: string | null;
            /** Format: date-time */
            usable_at: string | null;
            /** Format: date-time */
            settled_at: string | null;
            /** Format: date-time */
            valued_at: string | null;
            /** @enum {string|null} */
            settlement_kind: "TRADE" | "NO_TRADE" | null;
            reason_code: string | null;
            amounts: components["schemas"]["OwnerBetaPaperSessionAmounts"];
            order_references: components["schemas"]["OwnerBetaPaperOrderReference"][];
            comparison: components["schemas"]["OwnerBetaPaperComparison"];
        };
        RebalancePreviewBody: {
            /** Format: uuid */
            recommendation_run_id: string;
        };
        ApplyRebalancePreviewBody: {
            preview_token: string;
        };
        RebalancePreviewLineage: {
            /** Format: uuid */
            account_id: string;
            /** Format: uuid */
            recommendation_run_id: string;
            /** Format: uuid */
            target_portfolio_id: string;
            /** Format: uuid */
            strategy_config_id: string;
            /** Format: uuid */
            dataset_version_id: string;
            curated_version: number;
            dataset_manifest_sha256: string;
            /** Format: int64 */
            account_state_version: number;
            account_state_sha256: string;
            target_portfolio_sha256: string;
        };
        RebalancePreviewDecision: {
            /** @example 069500.KRX */
            instrument_id: string;
            /** @example 100000000 */
            current_quantity: string;
            /** @example 100000000 */
            current_value: string;
            /** @example 100000000 */
            current_weight: string;
            /** @example 100000000 */
            target_value: string;
            /** @example 100000000 */
            target_weight: string;
            /** @example 100000000 */
            delta_value: string;
            /** @enum {string} */
            action: "BUY" | "SELL" | "SKIP";
            /** @enum {string|null} */
            skip_reason: "BELOW_REBALANCE_THRESHOLD" | "BELOW_MIN_TRADE" | "NO_AVAILABLE_CASH" | "NO_AFFORDABLE_LOT" | null;
        };
        RebalancePreviewOrder: {
            /** @example 069500.KRX */
            instrument_id: string;
            /** @enum {string} */
            side: "BUY" | "SELL";
            /** @example 100000000 */
            quantity: string;
            /** @example 100000000 */
            raw_price: string;
            /** @example 100000000 */
            estimated_execution_price: string;
            /** @example 100000000 */
            notional: string;
            /** @example 100000000 */
            commission: string;
            /** @example 100000000 */
            tax: string;
            /** @example 100000000 */
            informational_slippage: string;
        };
        RebalancePreviewResult: {
            /** @constant */
            schema_version: 1;
            /** @constant */
            price_basis: "RECOMMENDATION_CLOSE";
            /** @example 2026-01-31 */
            price_date: string;
            /** @example 2026-01-31 */
            proposed_effective_date: string;
            /** @example 100000000 */
            equity: string;
            /** @example 100000000 */
            cash_before: string;
            /** @example 100000000 */
            available_cash: string;
            /** @example 100000000 */
            leftover_cash: string;
            /** @example 100000000 */
            buy_notional: string;
            /** @example 100000000 */
            sell_notional: string;
            /** @example 100000000 */
            explicit_fees: string;
            /** @example 100000000 */
            informational_slippage: string;
            decisions: components["schemas"]["RebalancePreviewDecision"][];
            orders: components["schemas"]["RebalancePreviewOrder"][];
            /** @constant */
            warning_code: "INDICATIVE_NEXT_OPEN_REPLAN_REQUIRED";
            lineage: components["schemas"]["RebalancePreviewLineage"];
        };
        RebalancePreviewError: {
            code: string;
            message: string;
        };
        RebalancePreview: {
            /** Format: uuid */
            id: string;
            /** Format: uuid */
            account_id: string;
            /** Format: uuid */
            recommendation_run_id: string;
            /** Format: uuid */
            target_portfolio_id: string;
            /** Format: uuid */
            strategy_config_id: string;
            /** Format: uuid */
            job_id: string;
            /** @enum {string} */
            status: "PENDING" | "RUNNING" | "READY" | "FAILED" | "APPLIED";
            /** @constant */
            price_basis: "RECOMMENDATION_CLOSE";
            /** @example 2026-01-31 */
            price_date: string;
            proposed_effective_date: string | null;
            /** Format: uuid */
            dataset_version_id: string;
            dataset_manifest_sha256: string;
            target_portfolio_sha256: string;
            preview_token: string | null;
            result?: components["schemas"]["RebalancePreviewResult"];
            error?: components["schemas"]["RebalancePreviewError"];
            /** Format: date-time */
            created_at: string;
            /** Format: date-time */
            started_at: string | null;
            /** Format: date-time */
            completed_at: string | null;
            /** Format: date-time */
            applied_at: string | null;
            /** Format: date-time */
            updated_at: string;
        };
        AppliedRebalancePreview: {
            /** Format: uuid */
            preview_id: string;
            /** Format: uuid */
            pending_target_id: string;
            /** @example 2026-01-31 */
            effective_date: string;
            /** @constant */
            source_kind: "MANUAL_RECOMMENDATION";
            /** @constant */
            status: "APPLIED";
        };
        Order: {
            /** Format: uuid */
            id: string;
            order_ref: string;
            instrument_id: string;
            /** @enum {string} */
            side: "BUY" | "SELL";
            /** @description decimal string (scale 4) */
            quantity: string;
            price?: string | null;
            status: string;
            /** Format: date-time */
            submitted_at?: string | null;
            /** Format: date-time */
            created_at?: string;
        };
        Position: {
            instrument_id: string;
            quantity: string;
            avg_price?: string | null;
            /** Format: date-time */
            updated_at?: string;
        };
        EquityPoint: {
            /** @example 2026-01-31 */
            trading_date: string;
            equity: string;
            cash: string;
            positions_value: string;
            currency: string;
            /** @description Whether cash agrees with cash_ledger, the authority, as of this date */
            cash_reconciled: boolean;
        };
        AdminDataset: {
            /** Format: uuid */
            id: string;
            dataset_id: string;
            version: string;
            /** @enum {string} */
            status: "READY" | "WARNING" | "BLOCKED";
            manifest_sha256?: string;
            /** Format: date-time */
            created_at?: string;
            blocking_issues?: {
                issue_code?: string;
                severity?: string;
                detail?: Record<string, never>;
            }[];
        };
        DatasetVerdict: {
            dataset_id: string;
            version: string;
            status: string;
            verdict: string;
            reason: string;
        };
        Job: {
            /** Format: uuid */
            id: string;
            job_type: string;
            /** @enum {string} */
            status: "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED" | "CANCELED";
            priority?: number;
            idempotency_key?: string | null;
            attempt_count?: number;
            /** Format: date-time */
            created_at?: string;
            /** Format: date-time */
            started_at?: string | null;
            /** Format: date-time */
            finished_at?: string | null;
            error_code?: string | null;
            error_message?: string | null;
        };
        Worker: {
            worker_id: string;
            /** Format: date-time */
            last_heartbeat_at?: string | null;
            active_job_count: number;
        };
        AuditEntry: {
            /** Format: uuid */
            id: string;
            action: string;
            actor_role: string;
            /** Format: uuid */
            actor_user_id?: string | null;
            target_type?: string | null;
            target_id?: string | null;
            reason?: string | null;
            correlation_id?: string | null;
            /** Format: date-time */
            created_at: string;
        };
        LicensingStatus: {
            /** @example 2026-01-31 */
            as_of: string;
            datasets: {
                dataset_id: string;
                use_kind: string;
                /** @enum {string} */
                state: "PENDING" | "ACTIVE" | "EXPIRED" | "REVOKED";
                effective_from?: string | null;
                effective_until?: string | null;
                covered: boolean;
            }[];
        };
        Session: {
            /** Format: uuid */
            user_id: string;
            /** @enum {string} */
            role: "owner" | "member";
            expires_at_secs: number;
            auth_time_secs?: number;
            /** @enum {string} */
            owner_beta_access_mode: "disabled" | "owner_only";
            /** @enum {string} */
            owner_beta_paper_mode: "disabled" | "enabled";
            owner_beta_paper_off_consent_enabled?: boolean;
            /** @description True only for the configured Owner session when the private VTS balance service is enabled. */
            owner_vts_paper_balance_enabled?: boolean;
        };
        OwnerVtsPaperBalance: {
            /** @enum {string} */
            state: "current" | "stale" | "unavailable";
            /** @enum {string} */
            source: "fixture" | "kis-vts";
            /** @description Must be present for every state; unavailable requires null and current/stale require a full snapshot. */
            lastSuccess: null | {
                /** Format: date-time */
                observedAt: string;
                depositKrw: string;
                holdings: {
                    code: string;
                    name: string;
                    quantity: string;
                    orderableQuantity: string;
                }[];
            };
        };
        EmptyBody: Record<string, never>;
    };
    responses: {
        /** @description 400 typed error envelope */
        Error400: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/json": components["schemas"]["ErrorEnvelope"];
            };
        };
        /** @description 401 typed error envelope */
        Error401: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/json": components["schemas"]["ErrorEnvelope"];
            };
        };
        /** @description 403 typed error envelope */
        Error403: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/json": components["schemas"]["ErrorEnvelope"];
            };
        };
        /** @description 404 typed error envelope */
        Error404: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/json": components["schemas"]["ErrorEnvelope"];
            };
        };
        /** @description 409 typed error envelope */
        Error409: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/json": components["schemas"]["ErrorEnvelope"];
            };
        };
        /** @description 413 typed error envelope */
        Error413: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/json": components["schemas"]["ErrorEnvelope"];
            };
        };
        /** @description 422 typed error envelope */
        Error422: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/json": components["schemas"]["ErrorEnvelope"];
            };
        };
        /** @description 429 typed error envelope */
        Error429: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/json": components["schemas"]["ErrorEnvelope"];
            };
        };
        /** @description 500 typed error envelope */
        Error500: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/json": components["schemas"]["ErrorEnvelope"];
            };
        };
        /** @description 501 typed error envelope */
        Error501: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/json": components["schemas"]["ErrorEnvelope"];
            };
        };
        /** @description 503 typed error envelope */
        Error503: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/json": components["schemas"]["ErrorEnvelope"];
            };
        };
    };
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    post__api_v1_research_owner_beta_equity_universe_v2_stream_leases: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
                "X-CSRF-Token": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OwnerMarketStreamLeaseBody"];
            };
        };
        responses: {
            /** @description Current durable consumer lease and complete replaced identity set */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerMarketStreamLease"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            500: components["responses"]["Error500"];
            503: components["responses"]["Error503"];
        };
    };
    delete__api_v1_research_owner_beta_equity_universe_v2_stream_leases__lease_id_: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
                "X-CSRF-Token": string;
            };
            path: {
                lease_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OwnerMarketStreamReleaseBody"];
            };
        };
        responses: {
            /** @description Consumer-bound durable release or authorized tombstone replay */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerMarketStreamRelease"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            500: components["responses"]["Error500"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_research_owner_beta_equity_universe_v2_market_stream: {
        parameters: {
            query: {
                lease_id: string;
            };
            header?: {
                "Last-Event-ID"?: string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Read-only SSE. Each connection starts with reset followed by the full current snapshot. Complete replacement deltas and revalidated status at least once per second; comment heartbeat every 15 seconds. No demand renewal or provider calls. Each emitted batch is authorized again. Access loss purges queued data and closes after a typed status; bytes already in flight cannot be recalled. At most 20 consumers per Owner; 5 seconds without delivery progress closes the consumer. No shared caching or buffered proxy delivery. */
            200: {
                headers: {
                    "Cache-Control"?: "no-store";
                    "X-Accel-Buffering"?: "no";
                    [name: string]: unknown;
                };
                content: {
                    "text/event-stream": string;
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            500: components["responses"]["Error500"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_admin_service_status: {
        parameters: {
            query?: never;
            header?: {
                Prefer?: "include=\"candidate-inputs\"";
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Current Owner service and source status, re-evaluated at response time */
            200: {
                headers: {
                    "Cache-Control"?: "private, no-store";
                    /**
                     * @description Includes Cookie and Prefer.
                     * @example Cookie, Prefer
                     */
                    Vary?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ServiceStatusApiResponse"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            429: components["responses"]["Error429"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_auth_session: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_auth_logout: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_auth_csrf: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_auth_step_up_check: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_strategies: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_strategies__strategy_id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                strategy_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_strategies__strategy_id__configs: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                strategy_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NewStrategyConfigBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_strategy_configs: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_strategy_configs__config_id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                config_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    patch__api_v1_strategy_configs__config_id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                config_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UpdateStrategyConfigBody"];
            };
        };
        responses: {
            /** @description Actor-owned strategy configuration updated */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StrategyConfig"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_recommendations_owner_beta_price_only_daily_state: {
        parameters: {
            query: {
                strategy_config_id: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Owner daily input and recommendation state with independent dates */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaDailyState"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_recommendations_owner_beta_price_only_vts_handoff: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
                "X-CSRF-Token": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OwnerBetaVtsHandoffBody"];
            };
        };
        responses: {
            /** @description One-time private read-only handoff accepted by the fixed VTS recipient */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaVtsHandoffAccepted"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_recommendations_owner_beta_paper_balance_read: {
        parameters: {
            query?: never;
            header: {
                "X-CSRF-Token": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Latest VTS-owned paper balance snapshot, explicitly read by the bound Owner */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerVtsPaperBalance"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_recommendations_runs: {
        parameters: {
            query?: {
                cursor?: string;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Recommendation run history */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RecommendationRunPage"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_recommendations_runs: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RecommendationRunBody"];
            };
        };
        responses: {
            /** @description Recommendation run accepted */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RecommendationRun"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_recommendations_owner_beta_price_only_supported_as_of: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Supported owner-beta price-only artifact sessions */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaPriceOnlySupportedAsOf"];
                };
            };
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            500: components["responses"]["Error500"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_recommendations_owner_beta_price_only_runs: {
        parameters: {
            query?: {
                cursor?: string;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Owner-beta price-only recommendation history */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaPriceOnlyReadPage"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_recommendations_owner_beta_price_only_runs: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OwnerBetaPriceOnlyRunBody"];
            };
        };
        responses: {
            /** @description Owner-beta price-only recommendation accepted */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaPriceOnlyRun"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_recommendations_owner_beta_price_only_runs__run_id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Owner-beta price-only recommendation */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaPriceOnlyReadRun"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_recommendations_runs__run_id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Recommendation run */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RecommendationRun"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_recommendations_latest: {
        parameters: {
            query?: {
                strategy_config_id?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Latest recommendation snapshot */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RecommendationLatest"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_research_owner_beta_equity_price_signals_latest: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Latest owner-beta equity price/volume signals */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaEquitySignalsLatest"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_research_owner_beta_equity_price_signals_screen: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OwnerBetaEquitySignalsScreenBody"];
            };
        };
        responses: {
            /** @description Owner-beta equity price/volume signal screen */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaEquitySignalsScreen"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_research_owner_beta_equity_price_signals_instruments__instrument_id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                instrument_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Owner-beta equity price/volume signal detail */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaEquitySignalsDetail"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_research_owner_beta_equity_universe_v2_memberships: {
        parameters: {
            query?: never;
            header?: {
                Prefer?: "include=\"overlap-details\"";
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Owner equity memberships and runtime policy */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerEquityV2MembershipList"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_research_owner_beta_equity_universe_v2_memberships: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OwnerEquityV2AddBody"];
            };
        };
        responses: {
            /** @description Owner equity membership request accepted */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerEquityV2Mutation"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_research_owner_beta_equity_universe_v2_memberships__membership_id_: {
        parameters: {
            query?: never;
            header?: {
                Prefer?: "include=\"overlap-details\"";
            };
            path: {
                membership_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Owner equity membership lifecycle status */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerEquityV2MembershipStatus"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_research_owner_beta_equity_universe_v2_memberships__membership_id__retry: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                membership_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            /** @description Owner equity lifecycle transition accepted */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerEquityV2Mutation"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_research_owner_beta_equity_universe_v2_memberships__membership_id__disable: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                membership_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            /** @description Owner equity lifecycle transition accepted */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerEquityV2Mutation"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_research_owner_beta_equity_universe_v2_quote_demands: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OwnerIntradayQuoteDemandBody"];
            };
        };
        responses: {
            /** @description Owner intraday quote demand lease */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerIntradayQuoteDemand"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            503: components["responses"]["Error503"];
        };
    };
    delete__api_v1_research_owner_beta_equity_universe_v2_quote_demands__demand_id_: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
            };
            path: {
                demand_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OwnerIntradayQuoteReleaseBody"];
            };
        };
        responses: {
            /** @description Owner intraday quote demand lease released; exact replay is also empty */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_research_owner_beta_equity_universe_v2_instruments__instrument_id__quote: {
        parameters: {
            query: {
                membership_id: string;
                generation: number;
            };
            header?: never;
            path: {
                instrument_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Current owner intraday quote cache state */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerIntradayQuote"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_research_owner_beta_equity_universe_v2_signals_latest: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Latest admitted owner equity signal snapshot */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerEquityV2LatestSignals"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_research_owner_beta_equity_universe_v2_signals_screen: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OwnerEquityV2ScreenBody"];
            };
        };
        responses: {
            /** @description Filtered latest admitted owner equity signal snapshot */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerEquityV2ScreenSignals"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_research_owner_beta_equity_universe_v2_signals_instruments__instrument_id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                instrument_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Owner equity signal detail from the latest admitted snapshot */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerEquityV2SignalDetail"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_research_owner_beta_equity_universe_v2_signals_instruments__instrument_id__chart: {
        parameters: {
            query: {
                snapshot_id: string;
                range: components["schemas"]["OwnerEquityV2ChartRange"];
            };
            header?: never;
            path: {
                instrument_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Snapshot-pinned owner equity EOD chart from a verified admitted artifact */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerEquityV2Chart"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_research_owner_beta_equity_universe_v2_daily_state: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Owner's current registered-equity Daily setting and publication state */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerEquityDailyState"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    put__api_v1_research_owner_beta_equity_universe_v2_daily_settings: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
                "X-CSRF-Token": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OwnerEquityDailySettingsBody"];
            };
        };
        responses: {
            /** @description Original effective Daily setting value for this durable settings receipt */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerEquityDailySettingsResponse"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_research_owner_beta_equity_universe_v2_daily_publications: {
        parameters: {
            query?: {
                cursor?: string;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Owner-scoped, rights-filtered immutable Daily publication history */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerEquityDailyPublicationPage"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_research_owner_beta_equity_universe_v2_daily_publications__publication_id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                publication_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description One Owner-scoped immutable Daily publication with every evaluated ranked row */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerEquityDailyPublicationDetail"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_candidates_feed_latest: {
        parameters: {
            query?: {
                universe?: components["schemas"]["UniverseKey"];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Immutable daily stock-research Top-5 feed */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CandidateFeed"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_candidates_feed__date_: {
        parameters: {
            query?: {
                universe?: components["schemas"]["UniverseKey"];
            };
            header?: never;
            path: {
                date: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Immutable daily stock-research Top-5 feed */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CandidateFeed"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_stocks__instrument_id__analysis: {
        parameters: {
            query?: {
                date?: string;
                universe?: components["schemas"]["UniverseKey"];
            };
            header?: never;
            path: {
                instrument_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Point-in-time deep stock analysis */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StockAnalysisResponse"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_screener_query: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ScreenerQueryBody"];
            };
        };
        responses: {
            /** @description Point-in-time candidate screen result */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScreenerResult"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_screener_screens: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Actor-owned saved screens */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SavedScreenList"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_screener_screens: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SavedScreenBody"];
            };
        };
        responses: {
            /** @description Saved screen created */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SavedScreen"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_screener_screens__id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Actor-owned saved screen */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SavedScreen"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    put__api_v1_screener_screens__id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SavedScreenBody"];
            };
        };
        responses: {
            /** @description Actor-owned saved screen */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SavedScreen"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    delete__api_v1_screener_screens__id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Saved screen deleted */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeleteSavedScreenResult"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_backtests: {
        parameters: {
            query?: {
                cursor?: string;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_backtests: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BacktestBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_backtests_owner_beta_price_only_runs: {
        parameters: {
            query?: {
                cursor?: string;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Actor-owned simulation metadata page; every successful pair is checked before status is served */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaSimulationPage"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            422: components["responses"]["Error422"];
            500: components["responses"]["Error500"];
        };
    };
    post__api_v1_backtests_owner_beta_price_only_runs: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
                "X-CSRF-Token": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OwnerBetaSimulationRunBody"];
            };
        };
        responses: {
            /** @description Owner-beta price-only simulation accepted */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaSimulationEnqueued"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_backtests_owner_beta_price_only_runs__run_id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Actor-owned simulation metadata; successful results require a complete checked pair */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaSimulationRun"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            422: components["responses"]["Error422"];
            500: components["responses"]["Error500"];
        };
    };
    post__api_v1_backtests_owner_beta_price_only_runs__run_id__cancel: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
                "X-CSRF-Token": string;
            };
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            /** @description Cancellation request acknowledgement; GET reports current queue/run state */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaSimulationCancel"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            500: components["responses"]["Error500"];
        };
    };
    get__api_v1_backtests_owner_beta_price_only_runs__run_id__pair: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Complete checked illustrative and zero-cost canonical SimulationResult pair */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaSimulationPair"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            422: components["responses"]["Error422"];
            500: components["responses"]["Error500"];
        };
    };
    get__api_v1_backtests__run_id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_backtests__run_id__cancel: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_backtests__run_id__metrics: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_backtests__run_id__equity: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_backtests__run_id__trades: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_backtests__run_id__robustness: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RobustnessSuiteBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_backtests_compare: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_paper_owner_beta_state: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Owner-beta Paper state. An explicitly selected OFF installation exposes only the configured Owner consent state, with no sessions. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaPaperState"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_paper_owner_beta_consent: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
                "X-CSRF-Token": string;
            };
            path?: never;
            cookie?: never;
        };
        /** @description Closed JSON body; requests are limited to 256 KiB. */
        requestBody: {
            content: {
                "application/json": components["schemas"]["OwnerBetaPaperConsentBody"];
            };
        };
        responses: {
            /** @description Durable Owner consent grant or revocation. An explicitly selected OFF installation limits the action to the original configured account. A grant requires current Paper view and recommendation rights. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaPaperConsent"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_paper_owner_beta_previews: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
                "X-CSRF-Token": string;
            };
            path?: never;
            cookie?: never;
        };
        /** @description Closed JSON body; requests are limited to 256 KiB. */
        requestBody: {
            content: {
                "application/json": components["schemas"]["OwnerBetaPaperPreviewBody"];
            };
        };
        responses: {
            /** @description Durable replay of the same Owner-beta Paper preview request */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaPaperPreview"];
                };
            };
            /** @description Owner-beta Paper preview accepted for the dedicated worker */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaPaperPreview"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_paper_owner_beta_previews__preview_id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                preview_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Owner-scoped computed Owner-beta Paper preview */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaPaperPreview"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_paper_owner_beta_previews__preview_id__apply: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
                "X-CSRF-Token": string;
            };
            path: {
                preview_id: string;
            };
            cookie?: never;
        };
        /** @description Closed JSON body; requests are limited to 256 KiB. */
        requestBody: {
            content: {
                "application/json": components["schemas"]["OwnerBetaPaperApplyBody"];
            };
        };
        responses: {
            /** @description Computed MANUAL preview applied as a pending target */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaPaperApply"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_paper_owner_beta_sessions__pending_target_id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                pending_target_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Owner-scoped Paper session settlement and valuation detail */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OwnerBetaPaperSessionDetail"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_paper_accounts: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_paper_accounts: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NewAccountBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_paper_accounts__account_id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                account_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_paper_accounts__account_id__bind_strategy: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                account_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BindStrategyBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_paper_accounts__account_id__recommendation_previews: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                account_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RebalancePreviewBody"];
            };
        };
        responses: {
            /** @description Existing rebalance preview replayed */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RebalancePreview"];
                };
            };
            /** @description Rebalance preview accepted */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RebalancePreview"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_paper_accounts__account_id__recommendation_previews__preview_id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                account_id: string;
                preview_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Paper rebalance preview */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RebalancePreview"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_paper_accounts__account_id__recommendation_previews__preview_id__apply: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                account_id: string;
                preview_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ApplyRebalancePreviewBody"];
            };
        };
        responses: {
            /** @description Rebalance preview queued for Paper execution */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AppliedRebalancePreview"];
                };
            };
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_paper_accounts__account_id__orders: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                account_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_paper_accounts__account_id__positions: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                account_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_paper_accounts__account_id__equity: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                account_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_paper_accounts__account_id__performance: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                account_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_paper_accounts__account_id__lineage: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                account_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_paper_accounts__account_id__parity: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                account_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_admin_datasets: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_admin_datasets__dataset_id__approve: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_admin_datasets__dataset_id__block: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_admin_jobs: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_admin_jobs__job_id__retry: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_admin_workers: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_admin_users: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_admin_audit_logs: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_admin_notifications_deliveries: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_notifications: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_notifications_subscriptions: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    put__api_v1_notifications_subscriptions: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_notifications_test: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_admin_live_connections: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_admin_live_connections: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_admin_live_orders: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_admin_live_connections__connection_id__start: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                connection_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_admin_live_nodes__node_id__stop: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                node_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_admin_live_kill_switch_enable: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    post__api_v1_admin_live_kill_switch_disable: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EmptyBody"];
            };
        };
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_admin_live_reconciliation: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_licensing_status: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_metrics: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_artifacts__artifact_id_: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                artifact_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
    get__api_v1_artifacts__artifact_id__download: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                artifact_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            400: components["responses"]["Error400"];
            401: components["responses"]["Error401"];
            403: components["responses"]["Error403"];
            404: components["responses"]["Error404"];
            409: components["responses"]["Error409"];
            413: components["responses"]["Error413"];
            422: components["responses"]["Error422"];
            429: components["responses"]["Error429"];
            500: components["responses"]["Error500"];
            501: components["responses"]["Error501"];
            503: components["responses"]["Error503"];
        };
    };
}
