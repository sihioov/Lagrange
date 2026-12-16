# D-08 등록 종목 Daily 추천 구현 계획

Owner가 **내 등록 종목**을 열면 같은 거래일에 발행한 추천 후보와 종목별 목표 비중(%)을 한 행에서 확인한다. 당일 자료가 늦었을 때는 어느 거래일의 결과를 보고 있는지 알 수 있어야 한다. 기준 소스는 `develop`의 `c29c879`다. 표시 범위와 v1 전략 규칙은 2026-12-13에 Owner가 채택했다. D-08/1은 develop `cc4cd46`에서 [#160](https://github.com/sihioov/Lagrange/issues/160)으로 착수했다. [v1 구현 기준](../../decisions/0011-owner-registered-stock-daily.md) [제품 사양과 합성 인수 예시](../specs/2026-12-13-owner-registered-stock-daily.md) · [로드맵 D-08](../../ROADMAP.md#10-후속-범위와-재개-조건)

| 병합 순서 | 시작 기준 | 주 변경 경로 | 그 PR에서 확인할 결과 |
| --- | --- | --- | --- |
| D-08/1 입력과 선정 | 규칙 확정, `develop` | `docs/decisions`, `migrations`, `crates/factor-engine`, `crates/job-queue` | V2가 만든 스냅숏의 계산 버전을 식별하고, 같은 입력으로 같은 후보·비중을 재현한다. |
| D-08/2 거래일 발행 | /1의 입력·선정 소스 | `migrations`, `crates/job-queue`, `deploy/db` | 기존 V2 워커가 적격 입력을 읽어 Owner·설정·거래일당 한 결과를 원자적으로 저장한다. |
| D-08/3 설정과 조회 API | /2의 발행 스키마 | `crates/api-server`, `apps/api-server` | Owner가 설정을 켜고 끄고 당일 상태와 이전 발행을 실제 API에서 조회한다. |
| D-08/4 등록 종목 화면 | /3의 생성 타입 | `apps/web`, `scripts/qa` | Owner가 브라우저에서 후보와 비중을 대조하고 당일 미발행과 정상 0건을 구별한다. |

2026-12-14 Owner의 후속 구현 요청에 따라 /1 위에 [거래일 발행 #162](https://github.com/sihioov/Lagrange/issues/162), [Owner API #163](https://github.com/sihioov/Lagrange/issues/163), [등록 종목 화면 #164](https://github.com/sihioov/Lagrange/issues/164)를 차례로 쌓는다. 검증을 재개하면 각 후보의 결과를 기록한 뒤 표의 순서로 `develop`에 병합한다. [브랜치와 PR 절차](../../runbooks/development-verification.md#branches-and-pull-requests)

## Owner가 채택한 전략 규칙

| 항목 | v1 규칙 | 적용 결과 |
| --- | --- | --- |
| 대상 종목 | Owner가 직접 등록한 활성 READY KRX 종목 전체 | 직접 등록한 ETF도 비교 집합에 들어간다. 보통주만 선택하려면 점수 계산 전에 사용할 분류 근거와 범위를 먼저 정한다. |
| 선정과 비중 | 기존 V2 상승 신호를 통과한 종목 중 최대 5개, 각 20%, 잔여분 현금 | 상승 종목이 3개면 각 20%, 현금 40%다. 모집단이 작아도 비중을 한 종목에 몰아주지 않는다. |
| 발행 시간 | 해당 KRX 거래일의 16:30 이상, 18:30 미만 KST. 최초 성공 1회 | 마감 후에 자료가 도착하면 그날은 미발행으로 기록한다. |

Owner가 선택한 규칙과 새 전략의 연구용 비중 표시 목적을 ADR에 기록한다. 기존 개인 데이터 권리는 ADR-0005를 따르고, 입력·사용자 범위는 ADR-0008에 연결한다. ADR-0011은 새 전략이 사용할 자료와 추천 목적에 필요한 권리 항목을 정한다. R2-05의 대상일 검증과 실제 갱신 기록은 운영 인수의 선행 근거다. 데이터가 지연되는 합성 사례는 이 시점부터 구현·검증할 수 있다. [개인 사용 권리](../../decisions/0005-kis-personal-use-entitlement.md) · [V2 입력 계약](../../decisions/0008-owner-managed-equity-universe-v2.md) · [R2-05 진행 상황](../../ROADMAP.md#6-r2--일일-연구-베타-완성)

## D-08/1. 당일 입력과 후보 선정을 재현한다

2026-12-13 기준 [PR #161](https://github.com/sihioov/Lagrange/pull/161)의 `bbf9fff`에서 선정 단위 검사와 격리 DB 재생이 통과했다. 같은 커밋에서 0073을 되돌렸을 때 기존 행을 보존하는 검사도 통과했다. [Rust 워크스페이스·DB 재생 결과](https://github.com/sihioov/Lagrange/actions/runs/49107295947/job/151059004994) · [PostgreSQL 마이그레이션·권한 결과](https://github.com/sihioov/Lagrange/actions/runs/49107295947/job/151059005049)

- [x] **의존·파일.** 선택된 규칙을 ADR에 기록한다. `crates/factor-engine/src/owner_equity_v2.rs`의 신호 계산과 정렬을 재사용하고 새 전략의 선정·비중 계산을 분리한다. `crates/job-queue/src/owner_equity_v2.rs`의 스냅숏 발행 트랜잭션과 신규 up/down 마이그레이션을 함께 수정한다.
- [x] **입력.** 스냅숏 헤더에 실제 생산자가 사용한 팩터 버전을 고정한다. 현재 헤더에는 기준일, 목록 해시, 행 수, 신호 코드 커밋이 있다. 기존 이력은 읽을 수 있게 두고, 버전을 확인할 수 없는 행은 D-08 입력에서 제외한다. 버전을 코드 커밋이나 현재 기본값으로 추정해 소급 입력하지 않는다. 이미 읽은 승인 세대 자료에서 표시명을 함께 고정하고, 이름이 없는 종목은 코드로 식별한다. [현재 DB 헤더와 행](../../../migrations/0053_owner_managed_equity_universe_v2.up.sql) · [실제 발행 코드](../../../crates/job-queue/src/owner_equity_v2.rs)
- [x] **출력.** 검증된 전체 순위에서 상승 조건을 먼저 적용하고 선정 한도를 적용한다. 모든 평가 행의 코드, 전체 순위, 신호, 선정 여부·사유, 추천 순번과 정수 bp 비중을 반환한다. 현금까지 합해서 10,000bp여야 한다. 입력 오류와 유효한 입력의 선정 0건을 서로 다른 결과로 표현한다.
- [x] **선정 단위 검사.** 중립 1위를 건너뛰고 상승 6위가 선정된다. 상승 여섯 종목이 동점이면 코드순 다섯 종목만 선정된다. 단일 중립 종목은 현금 100%다. 상승 임계값과 바로 인접한 값, 잘못된 기준일·버전·행 수도 검사했다. [선정 테스트](../../../crates/factor-engine/tests/owner_equity_daily.rs)
- [x] **격리 DB 재생.** 합성 여섯 종목을 V2 워커로 발행했다. 같은 발행을 두 번 읽어 B·C·F가 각 2,000bp이고 현금이 4,000bp임을 대조했다. 버전이 기록되지 않은 기존 발행은 V2에서 조회할 수 있고 Daily 선정에서는 거부된다. [DB 통합 테스트](../../../crates/api-server/tests/owner_equity_v2_db.rs)

### 나중에 확인할 테스트

2026-12-16 기준 유예했던 D-08/1~4 격리 테스트 전체와 [#169](https://github.com/sihioov/Lagrange/issues/169) 대기 사유 표시를 [PR #201](https://github.com/sihioov/Lagrange/pull/201)(`a8bb6bd`), [PR #202](https://github.com/sihioov/Lagrange/pull/202)(`3828f38`), [PR #203](https://github.com/sihioov/Lagrange/pull/203)(`10bae31`)으로 `develop`에 병합하고 호스티드 CI에서 통과했다. 운영 배포·활성화와 실제 거래일 Owner 화면 인수만 남아 있다.

| 단계 | 확인할 시나리오 | 통과 기준 | 상태 (2026-12-16) |
| --- | --- | --- | --- |
| /1 호출 수 | 동일한 합성 등록 목록으로 변경 전후의 공급자 GET·DB 조회 횟수 비교 | 추가 공급자 GET 0회, 종목마다 새로 실행되는 DB 조회 0회 | 완료 ([PR #203](https://github.com/sihioov/Lagrange/pull/203) `10bae31`, [워크스페이스 잡](https://github.com/sihioov/Lagrange/actions/runs/49802333389/job/153437691369), `owner_equity_v2_db.rs`) |
| /2 거래일 발행 | 거래일 16:30·18:30 KST 경계, 휴장, 늦은 봉·세대 교체, 동시 실행·재시작 | 16:30부터 18:30 직전까지 완전한 당일 입력으로만 발행. 같은 Owner·설정·거래일의 성공 발행은 1건이며 재시작 후 ID가 같다 | 완료 ([PR #201](https://github.com/sihioov/Lagrange/pull/201) `a8bb6bd` 0075 시계 seam + [PR #203](https://github.com/sihioov/Lagrange/pull/203) `10bae31`, `owner_equity_daily.rs` 7건) |
| /2 당일 달력 근거 | 같은 날짜의 KRX 달력과 원본 해시가 불일치하거나 조회 시점보다 미래·36시간 초과인 사례 | 발행과 상태 API 모두 기준일 확인 불가로 처리한다. 기존 발행 이력은 현재 열람 권리로 조회한다 | 완료 ([PR #203](https://github.com/sihioov/Lagrange/pull/203) `10bae31`, `owner_equity_daily.rs`·`http_owner_equity_daily.rs`) |
| /3 Owner API | 설정 ON/OFF, 다른 Owner·만료된 권리로 상세 조회, 과거 발행 재조회 | OFF에서는 새 발행 0건. 권한 없는 요청은 상세를 볼 수 없고, 권리가 유효한 Owner는 당시 종목·순번·비중을 그대로 읽는다 | 완료 ([PR #203](https://github.com/sihioov/Lagrange/pull/203) `10bae31`, `http_owner_equity_daily.rs` 5건) |
| /4 화면 | 같은 발행의 후보·비중을 확인하고 새로고침. 정상 선정 0건과 당일 자료 지연을 각각 표시 | B·C·F 각 20%와 현금 40%가 재현된다. 정상 0건에는 현금 100%, 자료 지연에는 대기 상태와 마지막 발행 기준일이 표시된다 | 격리 브라우저 완료 ([PR #202](https://github.com/sihioov/Lagrange/pull/202) `3828f38`, [Web 잡](https://github.com/sihioov/Lagrange/actions/runs/49789735673/job/153394556258), `stock-beta.spec.ts` 7건; 실거래일 Owner 화면 대조는 운영 인수 잔존) |
| /2 마이그레이션·복원 | 0073에서 0074·0075 적용, 이전 감사 자료 읽기, 기존 백업 복원 뒤 발행 이력 재조회 | 현행 감사가 0074·0075 및 전용 테이블을 식별하고 이전 백업도 해당 시점의 감사 자료로 열 수 있다. 복원한 발행의 ID·당시 비중이 일치한다. 사용 전에는 되돌릴 수 있고, 저장된 설정·시도·발행 이력이 있으면 롤백이 중단된다 | 완료 ([PR #201](https://github.com/sihioov/Lagrange/pull/201) `a8bb6bd` + [PR #203](https://github.com/sihioov/Lagrange/pull/203) `10bae31`; 0001~0075·감사 [PG 잡](https://github.com/sihioov/Lagrange/actions/runs/49802333389/job/153437691287), `daily_0074.rs` [워크스페이스 잡](https://github.com/sihioov/Lagrange/actions/runs/49802333389/job/153437691369), `owner-beta-daily-backup-docker-self-test.py` [Policy 잡](https://github.com/sihioov/Lagrange/actions/runs/49802333389/job/153437691726)) |
| /3 읽기 권리·멱등성 | 서로 다른 소스 권리를 가진 두 발행, 같은 변경 키를 재전송하거나 반대 설정에 재사용 | 현재 열람 가능한 발행만 상태·목록·상세에 보인다. 같은 키와 같은 본문은 원래 결과를 반환하고 서로 다른 본문은 거절한다. 권리 만료 후에도 Owner가 OFF로 전환할 수 있다. 다른 Owner의 커서는 거절한다 | 완료 ([PR #201](https://github.com/sihioov/Lagrange/pull/201) `a8bb6bd` + [PR #203](https://github.com/sihioov/Lagrange/pull/203) `10bae31`, `http_owner_equity_daily.rs`) |
| /4 화면 경합 | A에서 B로 이력을 전환한 뒤 A의 지연 응답 도착, 읽기 권리 만료, 차트 요청 실패 | B의 화면에는 B의 비중만 보인다. 권리 만료 시 과거 상세가 사라지고 차트 장애 시에도 Daily는 독립적으로 열린다 | 완료 ([PR #202](https://github.com/sihioov/Lagrange/pull/202) `3828f38`, [Web 잡](https://github.com/sihioov/Lagrange/actions/runs/49789735673/job/153394556258), `stock-beta.spec.ts`) |
| 운영 인수 | 배포·활성화 뒤 실제 적격 거래일에 저장된 발행과 Owner 화면 대조 | 발행 ID·거래일·후보별 비중이 일치하고 종목과 현금의 합계가 100%다 | 미실행 (Owner 릴리스 배포·활성화 후 진행) |

## D-08/2. 당일 결과를 한 번만 발행한다

2026-12-14 소스 구현. [#162](https://github.com/sihioov/Lagrange/issues/162)의 워커와 0074에 설정, 시도, 확정 발행과 변경 요청 영수증을 추가했다. 발행·재시작·복원에 대한 검증은 유예했다.

- [x] **의존·파일.** /1의 스냅숏과 선정 함수를 사용한다. 신규 마이그레이션에 Owner별 기본 OFF 설정, 거래일별 실행 상태, 변경 불가능한 발행과 결과 행을 둔다. 워커는 기존 `owner-equity-v2-runner` 안에서 실행한다. 추천 계산은 기존 승인 자료만 읽는다. [스케줄러](../../../crates/job-queue/src/owner_equity_v2/schedule.rs) · [러너의 실행 주기](../../../crates/job-queue/src/bin/owner-equity-v2-runner.rs)
- [x] **거래일.** 실행 시각의 KST 날짜와 검증된 KRX 달력 행의 날짜가 같은지 확인한다. 휴장, 달력 확인 불가, 마감 경과를 구분한다. 기존 증분 수집기는 가장 최근의 적격일을 반환할 수 있다. 그 날짜를 그대로 오늘의 추천일로 쓰면 안 된다. 기존 긴 수집 작업이 끝나야만 발행을 시도하는 구조도 피한다. 입력이 도착한 뒤 남은 시간에 재평가할 수 있게 하고, 저장 직전 DB 시계로 마감과 활성 설정을 확인한다. 기존 워커의 DB 연결 한도 안에서 동시에 한 번만 평가하며, 종료 시 실행 중인 평가를 정리한다.
- [x] **입력 일치.** D의 발행 완료 스냅숏에서 코드·멤버십 ID·최신 승인 세대 ID와 번호·자료 해시·버전을 현재 READY 전체와 대조한다. 같은 코드의 재등록, 승인 행 누락, 전날의 공통 봉, 중복 또는 미래 행은 대기 사유로 남긴다. 승인 행과의 내부 조인으로 누락된 READY 종목을 놓치지 않도록 멤버십에서 전체 집합을 먼저 구한다. READY가 0개면 등록 상태만, 완전한 입력에서 후보가 0개면 현금 100%의 성공 결과를 반환한다. 자료 대기 기록 뒤에도 마감 전에 성공 발행이 가능해야 한다.
- [x] **원자성과 권한.** 중복 키는 Owner·영속 설정 ID·D다. 규칙 버전은 결과에 저장한다. 등록·재등록·세대 교체·권리 철회·설정 변경과 경합하면 기존 API와 동일한 Owner 잠금 및 V2 발행기가 쓰는 멤버십 행 잠금을 호환되는 순서로 획득한다. 마지막으로 설정과 적용 권리 행까지 보호한 상태에서 입력을 다시 읽는다. 종목 등록과 워커의 세대 변경은 서로 다른 경로이므로 두 경합을 따로 검사한다. 고유 키와 한 트랜잭션으로 발행 헤더·행·현금을 함께 저장한다. 커밋 응답을 잃고 재시작하면 기존 발행 ID를 복구한다. 소유권 RLS와 필요한 최소 DB 권한, 마이그레이션·테이블 목록 감사, 복원 검사를 갱신한다. [기존 발행 트랜잭션](../../../crates/job-queue/src/owner_equity_v2.rs) · [DB 감사](../../../deploy/db/owner-beta-paper-audit.sql)
- [x] **단위 검사.** 채택된 창의 시작 직전·시작·마감 직전·마감, 휴장, 한 종목 지연, 규칙 버전 변경 후 같은 날 재기동을 검사한다. 비활성화나 권리 철회가 먼저 커밋된 경우 새 결과를 발행할 수 없어야 한다. (2026-12-16 완료: [PR #201](https://github.com/sihioov/Lagrange/pull/201) `a8bb6bd` `daily.rs` 단위 테스트 + [PR #203](https://github.com/sihioov/Lagrange/pull/203) `10bae31` `crates/job-queue/tests/owner_equity_daily.rs`, [CI](https://github.com/sihioov/Lagrange/actions/runs/49802333389))
- [x] **연결·부하 검사.** 호스팅 DB에서 합성 Owner와 앱·워커 역할로 실제 실행 주기를 구동한다. 두 동시 실행과 커밋 전후 중단을 주입해 발행 1건·동일 ID와 부분 결과 0건을 확인한다. 당일 자료가 늦게 완성되는 경우, 마감 이후에만 완성되는 경우, V2 수집이 오래 걸리는 경우를 각각 구동한다. 각 PR의 시작 기준에서 똑같은 수집 fixture의 공급자 호출을 세고 추천 ON/OFF로 비교한다. 추천으로 늘어난 공급자 GET, OFF 계정의 발행, 한 키의 중복 발행은 각 0건이어야 한다. (2026-12-16 완료: [PR #203](https://github.com/sihioov/Lagrange/pull/203) `10bae31` `owner_equity_daily.rs`·`daily_0074.rs`([워크스페이스 잡](https://github.com/sihioov/Lagrange/actions/runs/49802333389/job/153437691369)), 0001~0075 감사([PG 잡](https://github.com/sihioov/Lagrange/actions/runs/49802333389/job/153437691287)), `owner-beta-daily-backup-docker-self-test.py`([Policy 잡](https://github.com/sihioov/Lagrange/actions/runs/49802333389/job/153437691726)))

## D-08/3. 설정 변경과 발행 조회를 Owner API로 연결한다

2026-12-14 소스 구현. [#163](https://github.com/sihioov/Lagrange/issues/163)에 전용 설정, 상태, 발행 목록과 ID별 상세 API 및 생성 타입을 추가했다. 현재 권리와 소유권에 따른 응답은 후속 DB·HTTP 검사 대상이다.

- [x] **의존·파일.** /2의 설정 및 발행 ID를 `crates/api-server/src/http`와 `repos`의 V2 경로에 연결한다. OpenAPI 원본·JSON·생성 타입을 같은 변경에 넣는다. [V2 라우팅](../../../crates/api-server/src/http/mod.rs) · [기존 V2 조회](../../../crates/api-server/src/repos/owner_equity_v2.rs) · [OpenAPI 원본](../../../apps/api-server/scripts/openapi-spec.mjs)
- [x] **설정과 읽기 계약.** 기존 V2 API 아래에서 전용 설정 조회·변경, 현재 상태, 발행 이력·ID별 상세를 제공한다. 설정 변경은 인증된 Owner의 CSRF·멱등 요청으로 처리한다. 읽기는 매번 해당 Owner와 현재 권리를 확인한다. 타 Owner가 발행 ID를 알아도 존재 여부와 내용을 알 수 없어야 한다. 현재 상태는 기대 거래일·당일 상태·마지막 성공 발행 ID와 기준일을 담는다. 상세는 한 발행의 종목명·코드·순번·이유·비중과 현금을 함께 반환한다.
- [x] **단위 검사.** 기본 OFF, 최초 ON, 동일 변경 재전송, 당일 OFF 후 ON, 권리 만료, Owner 외 사용자, 커서·ID 오용을 검사한다. 버전 미확인 입력을 가진 기존 계정도 기존 종목 신호를 조회할 수 있어야 한다. (2026-12-16 완료: [PR #201](https://github.com/sihioov/Lagrange/pull/201) `a8bb6bd` `repos/owner_equity_daily.rs` 단위 테스트 + [PR #203](https://github.com/sihioov/Lagrange/pull/203) `10bae31` `crates/api-server/tests/http_owner_equity_daily.rs`, [CI](https://github.com/sihioov/Lagrange/actions/runs/49802333389))
- [x] **연결·부하 검사.** 격리 API와 실제 DB에서 설정을 켜고 /2의 합성 당일 결과를 만든 뒤 상태의 발행 ID로 상세를 읽는다. 재등록·설정 해제 뒤에도 권리가 유효하면 같은 ID에서 이전 순번과 비중을 재현한다. 변경 전 등록 종목 API의 쿼리 수를 기록한다. 새 상세는 1종목과 100종목에서 DB 왕복 횟수가 같아야 한다. 한 종목마다 이름·세대·권리를 별도 조회하거나 조회 요청으로 발행이 생기면 실패다. OpenAPI 동기화와 실제 HTTP 응답 형태를 함께 검사한다. (2026-12-16 완료: [PR #203](https://github.com/sihioov/Lagrange/pull/203) `10bae31` `http_owner_equity_daily.rs` 1 vs 100 `pg_stat_user_tables` 단일 스캔·0 삽입·`jsonschema` OpenAPI 검증 + `owner_equity_v2_db.rs` 1 vs 6 검증, [CI](https://github.com/sihioov/Lagrange/actions/runs/49802333389))

## D-08/4. 내 등록 종목 화면에서 결과를 확인한다

2026-12-14 소스 구현. [#164](https://github.com/sihioov/Lagrange/issues/164)에서 내 등록 종목 화면에 설정, 당일 상태, 이력과 종목별 비중을 연결했다. 등록 종목 화면의 TypeScript 타입은 생성된 API 계약과 대조했다. 브라우저 확인과 실제 거래일 인수는 남아 있다.

- [x] **의존·파일.** /3의 생성 타입과 발행 ID를 사용한다. `apps/web/app/(authenticated)/stock-beta/page.tsx`, 등록 종목 컴포넌트, API 클라이언트·화면 문구·테스트를 수정한다. 추천 화면의 데이터 오류가 기존 종목 관리·차트까지 가리지 않도록 한다. [등록 종목 화면](<../../../apps/web/app/(authenticated)/stock-beta/page.tsx>) · [기존 브라우저 시나리오](../../../apps/web/tests/e2e/stock-beta.spec.ts)
- [x] **화면.** 내 등록 종목에서 설정을 켜고, 종목명·코드·추천 순번·목표 비중(%)을 같은 행에서 본다. 선택 근거와 현금 비중, 평가 기준일과 발행 시각을 표시한다. 저조한 신호로 선정 0건, 준비 중·등록 0건, 입력 지연, 미발행, 권리 만료는 구별한다. 이력 선택·새로고침 시 현재 목록이나 다른 발행의 비중을 섞지 않는다.
- [x] **단위 검사.** 서버 결과의 bp를 %로 표시하는지, 대기 중에는 이전 결과에 이전 날짜가 붙는지, 발행 변경·세션 만료 중 늦게 도착한 응답을 폐기하는지 확인한다. (2026-12-16 완료: [PR #202](https://github.com/sihioov/Lagrange/pull/202) `3828f38`, `owner-equity-daily-{contracts,client,surface}.test.ts(x)`·`stock-beta-fixture.test.ts` 및 Vitest 617건, [Web 잡](https://github.com/sihioov/Lagrange/actions/runs/49789735673/job/153394556258))
- [ ] **브라우저·부하 검사.** 호스팅 Chromium에서 로그인한 합성 Owner가 설정을 켜고 B·C·F 각 20%와 현금 40%를 확인한다. 당일 미발행과 정상 0건도 같은 화면에서 확인한다. 동일 경로의 기존 네트워크 요청 수를 먼저 기록한다. 상세 한 번 열 때 해당 발행 상세 GET은 최대 1회, 종목별 추가 GET과 조회 중 발행 쓰기는 0회다. 규모가 1개에서 100개로 늘어도 종목별 요청이 늘면 실패다. `bash scripts/qa/candidate-web-e2e.sh`의 해당 케이스와 요청 횟수를 기록하고 병합 전에 Owner가 화면에서 후보와 비중을 대조한다. (2026-12-16 자동 브라우저·부하 검사 완료: [PR #202](https://github.com/sihioov/Lagrange/pull/202) `3828f38`, [Web 잡](https://github.com/sihioov/Lagrange/actions/runs/49789735673/job/153394556258) `off` 레인 177/177·D-08 7건 통과·flaky 0·`cleanup_ok=true`, 1 vs 100 상세 GET 1회·종목별 GET 0회·조회 중 쓰기 0회; Owner 실화면 대조는 운영 인수 단계 잔존) [프로젝트 브라우저 검증 절차](../../../apps/web/.agents/skills/verify/SKILL.md)

## 병합과 운영 인수

- [x] 각 PR은 별도 작업 트리에서 위의 단위·연결·부하 검사를 수행한다. Rust 변경은 `cargo fmt --all -- --check`와 변경 패키지의 집중 검사를 먼저 수행한다(공유 14 GiB 호스트는 [#194](https://github.com/sihioov/Lagrange/issues/194) 정책에 따라 로컬 Rust 빌드를 기본 차단하고 GitHub Actions CI에서 컴파일·Clippy·워크스페이스·DB 통합을 검증한다). OpenAPI는 `npm run openapi:check --workspace @lagrange/api-server`, 웹 lint는 `npm run lint --workspace @lagrange/web`로 확인했다. `develop-required`와 `pr-route-develop` 통과 후보 SHA: [PR #201](https://github.com/sihioov/Lagrange/pull/201)(후보 `37c6e00`, 병합 `a8bb6bd`, [CI](https://github.com/sihioov/Lagrange/actions/runs/49775492669)), [PR #202](https://github.com/sihioov/Lagrange/pull/202)(후보 `c8b4856`, 병합 `3828f38`, [CI](https://github.com/sihioov/Lagrange/actions/runs/49789735673)), [PR #203](https://github.com/sihioov/Lagrange/pull/203)(후보 `8bf2a84`, 병합 `10bae31`, [CI](https://github.com/sihioov/Lagrange/actions/runs/49802333389)). [검증 절차](../../runbooks/development-verification.md)
- [ ] DB 테이블 그룹 또는 Web·API 계약이 바뀌는 PR에서 해당 PlantUML의 현재 코드 근거와 PNG를 함께 갱신한다. DB 마이그레이션은 설정이 OFF여도 릴리스 적용 때 실행되므로 호스팅 이미지·감사·백업 복원 경로를 확인한다(0074 다이어그램은 PR #166에서 갱신했고 0075는 테이블 그룹·라우트를 추가하지 않았으며 [PR #203](https://github.com/sihioov/Lagrange/pull/203)에서 0001~0075 마이그레이션·감사([PG 잡](https://github.com/sihioov/Lagrange/actions/runs/49802333389/job/153437691287)), `daily_0074.rs` 롤백·RLS·트리거([워크스페이스 잡](https://github.com/sihioov/Lagrange/actions/runs/49802333389/job/153437691369)), Docker 암호화 백업/무망 복원([Policy 잡](https://github.com/sihioov/Lagrange/actions/runs/49802333389/job/153437691726))을 확인했다; 배포 시점 릴리스 이미지 검증 및 설치는 [ADR-0012](../../decisions/0012-track-consolidation-and-operational-policies.md)에 따라 `paper-image-integration` 제외 후 13개 이미지 서명·배포 절차로 Owner가 수행한다).
- [ ] 운영 인수는 Owner가 선택한 릴리스 설치와 전용 설정 활성화 뒤 진행한다. 실제 적격 거래일의 D, READY 집합·세대, 발행 ID, 목표 비중 합계와 화면을 대조한다. 데이터 지연으로 미발행이면 원인과 기준일을 기록하고 다음 적격일의 실제 결과를 기다린다. 롤백 시 설정을 꺼서 새 발행을 멈추고 기존 이력의 재조회를 확인한다. 소스 병합·격리 검증·운영 수신·Owner 인수를 로드맵에 각각 기록한다.

이번 인수에서 백테스트로 확인할 범위는 **저장된 당시 입력으로 종목·순번·비중·현금이 재현되는지**다. 수익률 평가는 체결 시점·비용·미체결에 대한 별도 계약을 따른다. 실제 계좌, 주문과 공급자 호출 예산은 이 작업의 입력이 아니다.
