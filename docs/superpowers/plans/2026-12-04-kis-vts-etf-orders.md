# 한투 모의계좌 ETF 주문 구현 계획

첫 인수는 Owner가 앱에서 확인한 ETF 1주 주문을 한투 모의계좌에서 찾아 체결 수량·평균가·전후 보유량을 맞춰 보는 것이다. 두 번째 인수는 같은 주문을 최신 ETF 추천의 발행 실행 ID까지 거슬러 확인하는 것이다. 제품 범위와 한투 API 계약은 [VTS-01 사양](../specs/2026-12-04-kis-vts-etf-orders.md)을 따른다.

**착수 순서**는 A, A2, B1, B2, C2다. A2와 C1은 Lagrange의 독립된 읽기 작업이므로 A·B와 병행할 수 있다. C2는 B2와 C1 양쪽이 필요하다. 아래 ID는 계획상의 PR 식별자다.

| PR | 시작 기준 | PR이 끝나면 사용자가 할 수 있는 일 | 수정할 위치 |
| --- | --- | --- | --- |
| VTS-01A | 별도 VTS 프로젝트 기본 브랜치 | 로그인하고 한투 모의계좌의 잔고를 조회한다. | VTS 서버의 인증·계좌 읽기, 계좌 화면, 합성 한투 서버와 브라우저 검사 |
| VTS-01A2 | Lagrange C1 merge `b8d71a1` | 추천 화면에서 버튼을 눌러 설정된 Owner의 한투 모의계좌 예수금과 보유 종목을 확인한다. | Lagrange의 opt-in loopback API, Owner 추천 화면, OpenAPI·i18n·합성 HTTP/browser 검사 |
| VTS-01B1 | A가 병합된 VTS 기본 브랜치 | 1주 주문안을 열고, 한투에서 이미 접수된 주문의 상태와 잔고를 조회한다. | VTS 주문 모델·저장소, 매수 가능 수량·체결 조회, 미리보기·주문 상세 |
| VTS-01B2 | B1 병합 | 주문을 한 번 확인해 전송하고 응답이 끊겨도 같은 주문을 추적한다. | VTS 주문 확인·전송, 원자적 선점, 복구, 주문 상세 |
| VTS-01C1 | Lagrange 기본 브랜치에서 독립 착수. C2와 교환 형식부터 합의 | 정상 로그인으로 선택한 최신 발행 추천을 VTS에 제공할 수 있다. | Lagrange의 Owner 추천 읽기·인증 API, 필요한 Web 동작과 OpenAPI·구조도·검사 |
| VTS-01C2 | B2와 C1 병합. 실제 인수는 R2의 정상 발행 이후 | 추천 비중으로 만든 주문안을 확인하고 발행 기록과 한투 체결을 함께 본다. | VTS 추천 입력·수량 계산, 기존 주문 확인 화면과 주문 상세 |

새 VTS 프로젝트의 제안 경로는 A의 `server/kis/`, `web/account/`, `tests/fixtures/kis/`, B1·B2의 `server/orders/`, `migrations/`, `web/orders/`, C2의 `server/recommendations/`이다. 실제 디렉터리 구조가 정해지면 각 PR에 대응 경로를 적는다. C1과 A2는 Lagrange의 `crates/api-server/src/http/`, `apps/api-server/`, `apps/web/`와 `docs/diagrams/`를 수정한다. C1을 먼저 개발해도 추천 주문 인수는 B2 이후에 진행한다.

A~B2의 실제 모의계좌 사용에는 별도 프로젝트 대상, 사양의 **모의 전용** 호스트·메서드·경로·TR 범위, Owner가 설정한 모의 자격 증명이 필요하다. 자격 증명 준비와 거래시간을 기다리는 동안에는 합성 서버로 각 PR을 검증할 수 있다. 실제 VTS 인수는 A의 잔고 대조, B의 수동 체결, C의 추천 체결 순서다. Lagrange 운영 재개, 실전 모드, R5 원장 활성화는 이 계획의 실행 항목에 포함하지 않는다. [KIS 연동 경계](../../../AGENTS.md#kis-open-api-safety-boundary-mandatory) · [운영 중지와 재개 조건](../../ROADMAP.md)

## PR 진행과 증거

한 PR은 한 담당자가 기능과 검사를 함께 맡는다. 각 PR의 작업 트리에서 **단위·계약 검사**, **앱과 합성 한투 서버를 연결한 브라우저 검사**, **호출 수 검사**를 수행한다. 실행 전에는 같은 시나리오를 대상 기본 브랜치에서 한 번 실행해 관측된 수를 기준값으로 기록한다. 기능이 없는 첫 브랜치는 경로 부재와 외부 주문 0건을 기록한다. 요청 수는 앱 로그 추정값 대신 합성 서버가 받은 요청으로 센다. 합성 서버는 응답을 유실시키더라도 자신이 받은 주문은 기록해야 한다.

화면 변경은 병합 전에 Owner가 해당 동작을 확인한다. C1의 서버 간 계약만 바뀌는 경우에는 양쪽 소비자의 계약 검사로 검토한다. PR 검증 결과와 실제 VTS 인수는 로드맵에 따로 기록한다. 기록 단위는 후보 리비전, 시나리오, 거래일, 로컬 주문 참조, 결과, 다음 미확인 항목이다. 한투 주문번호는 개인 화면에서 대조하고 공유 기록에는 계좌 식별자·자격 증명·브로커 원문을 넣지 않는다. [저장소 검증 절차](../../runbooks/development-verification.md#bounded-work-and-recovery)

## VTS-01A · 계좌를 읽는 첫 화면

- [ ] **구현.** 별도 VTS 앱에 Owner 전용 로그인과 계좌 별칭 하나를 연결한다. 주문 경로를 등록하지 않은 상태에서 모의 토큰을 만료 전까지 재사용하고, 잔고의 모든 페이지가 완전할 때만 보유 수량·주문 가능 수량·예수금·조회 시각을 표시한다. 대상 파일은 VTS 인증·계좌 모듈, 계좌 화면, 합성 응답이다.
- [ ] **단위·계약.** 잘못된 호스트·TR·리디렉션, 다른 Owner, 누락 필드, 빈 계좌, 보유 0주를 구분한다. 잔고와 주문 이력의 연속 표시 계약을 각각 검증한다. 사양에 기록한 `F` 해석 차이가 해소되지 않은 경로는 ‘조회 불완전’으로 처리한다. 반복 커서, 페이지 상한 초과, 일시적 조회 실패로 빈 잔고를 확정하면 실패다.
- [ ] **브라우저.** 로그인한 합성 Owner에게 두 페이지에 나뉜 잔고를 제공한다. 두 번째 페이지의 종목이 보이는지, 다음 조회가 실패하면 마지막 성공 시각과 실패 상태가 함께 보이는지 확인한다.
- [ ] **호출 수.** 같은 유효 토큰으로 화면을 두 번 열 때 토큰 추가 발급과 주문 POST는 각각 0건이다. 모의 키당 초당 조회 1회, 한 조회 10페이지, 일시적 읽기 오류 재시도 2회의 사양 예산을 넘으면 실패다. 제한 응답의 대기시간이 더 길면 이를 따른다.
- [ ] **실제 A 인수.** Owner가 직접 설정한 VTS 계좌에서 같은 시점의 한투 화면과 앱의 종목·보유량·예수금 종류를 대조한다. 예수금을 미수 없는 매수 여력으로 표시하면 인수를 보류한다.

## VTS-01B1 · 전송 전에 주문을 추적할 수 있게 하기

- [ ] **구현.** A의 계좌 스냅샷에 당일 주문 이력과 미수 없는 매수 가능 수량을 연결한다. Owner가 지정가를 입력하면 서버가 계좌·종목·방향·수량·가격·거래일을 묶은 주문안 ID를 발급한다. 보유분 매도에는 실제 주문 가능 수량을 사용한다. 이 PR에서 확인 버튼은 전송하지 않는다.
- [ ] **저장 범위.** VTS 저장소에 앱 주문안, 전송 시도, 한투 주문 참조, 누적 체결과 잔고 대사 결과를 분리해 저장한다. 한투에서 조회한 외부 주문은 앱이 낸 주문으로 귀속시키지 않는다. 원주문 날짜·계좌·주문번호와 지점 정보로 대조하고, 유일하게 확인할 수 없으면 다음 주문을 보류한다.
- [ ] **단위·계약.** 미체결, 부분 체결 후 잔량 취소, 명시적 거부, 잔고 반영 지연을 검사한다. 과거 또는 중복 조회 응답이 누적 체결 수량을 되돌리거나 두 번 더하면 실패다. 기존 외부 미체결 주문과 불완전한 조회도 검사한다.
- [ ] **브라우저·호출 수.** 합성 계좌에서 1주 주문안을 열고 뒤로 가기와 새로고침을 반복한다. 주문 POST는 0건이어야 한다. 별도 다수량 합성 이력으로 부분 체결 후 취소를 재현해 체결된 수량이 상세 화면에 남는지 본다. 이 fixture는 실제 1주 전송 한도를 바꾸지 않는다.

## VTS-01B2 · Owner 확인 뒤 1주 전송

- [ ] **구현.** 확인 요청에서 Owner, CSRF, 주문안 버전, 장 운영 여부, 지정가·호가 단위·서버 한도, 최신 잔고·주문 여력을 재검사한다. 계좌당 미해결 주문 하나를 DB 트랜잭션으로 선점한다. 선점 커밋 뒤 주문을 한 번 전송하고 한투의 주문번호·주문조직번호·접수 시각을 주문안에 결합한다. 서비스와 HTTP 클라이언트 양쪽에서 주문 재시도를 끈다.
- [ ] **장애 복구.** 커밋 직후 전송 전에 종료된 경우와 전송 직후 응답을 잃은 경우를 모두 시험한다. 재시작하면 조회만 수행한다. 한투가 원주문을 특정해 주지 않으면 ‘접수 여부 불명’을 유지한다. 빈 조회 결과나 비슷한 시각·수량은 재전송 근거가 될 수 없다. 전송 중지 시 기존 주문의 조회·대사는 계속한다.
- [ ] **단위·DB.** 같은 주문안 동시 확인, 서로 다른 주문안의 같은 계좌 선점, 확인 중 잔고 변경, 장 종료, 확인 토큰 재사용, 권한 철회를 검사한다. 불명·미체결·대사 미완료 주문이 있으면 새 ID를 만들어도 전송이 막혀야 한다.
- [ ] **브라우저·호출 수.** 합성 서버가 POST를 기록한 뒤 응답을 끊도록 한다. 확인 버튼 연타, 앱 재시작, 화면 재접속을 거쳐도 기록된 동일 주문 POST는 정확히 1건이다. 선점 직후 전송 전에 종료한 사례는 0건이다. 두 사례 모두 화면에서 불명 상태를 처리하고, 한투 근거가 생긴 쪽만 주문 상세가 갱신돼야 한다.
- [ ] **실제 B 인수.** 정규장에 지원 여부를 확인한 ETF 1종목을 Owner가 1주 지정가 매수한다. 앱과 한투의 주문번호를 대조한다. 전량 체결되면 두 화면의 평균 체결가·수량과 보유량이 주문 전보다 1주 늘었는지 확인한다. 접수만 됐으면 ‘접수 확인’까지만 기록한다. 임의 재주문 없이 동일 주문을 추적한다.

## VTS-01C1 · 기존 Owner 권한으로 추천 읽기

- [x] **입력 계약.** Lagrange는 로그인한 Owner와 현재 추천 권리를 확인하고, 같은 전략 설정의 `CURRENT` Daily 상태와 성공한 DAILY 상세를 대조한다. 설정 ID·실행 ID·기준일·발행 시각이 모두 같아야 한다. `069500.KRX`의 비-null 목표만 브로커 코드 `069500`으로 보낸다. 제외·누락·중복 목표, 과거 수동 실행, 이전 발행은 거절한다. [Owner Daily 조회](../../../crates/api-server/src/http/owner_beta_daily.rs) · [발행 상태 판정](../../../crates/api-server/src/repos/owner_beta/daily.rs) · [추천 상세 조회](../../../crates/api-server/src/http/owner_beta.rs)
- [x] **요청 경계.** Lagrange 브라우저는 `POST /api/v1/recommendations/owner-beta/price-only/vts-handoff`에 Owner 세션·CSRF·새 nil이 아닌 UUID `Idempotency-Key`를 보낸다. JSON은 `strategy_config_id`, `published_run_id`, `recommendation_as_of`, `published_at`, 고정 `target_instrument_id=069500.KRX`, `purpose`만 허용한다. `purpose`는 `{kind: preview}` 또는 `{kind: final_intent, order_intent_id, order_intent_version}`다. 최종 intent의 ID는 nil이 아닌 UUID, 버전은 양수여야 한다. 미리보기와 최종 intent는 각각 새 요청 ID를 쓴다. 같은 키·본문의 재전송은 두 번째 전달을 하지 않는다. 새 Daily 발행 뒤에는 같은 키의 과거 성공도 현재 발행과 대조해 409로 거절한다.
- [x] **서버 간 봉투.** Lagrange는 고정 경로 `/api/v1/integrations/lagrange/recommendation-handoff`에만 설정된 HTTPS origin으로 POST한다. `audience`는 `vts-recommendation-v1`; HMAC-SHA256은 `POST`, 고정 경로, 정확한 JSON 바이트에 서명한다. 봉투는 발행 시각과 120초 만료, 요청 ID, 키로 만든 불투명 Owner binding, 전략 설정·실행·전략 버전·기준일·발행 시각, 선택한 목표 비중, `order_authority=false`를 가진다. 요청마다 새로 서명하며 리디렉션·재시도는 하지 않는다. 세션 쿠키·provider token·다른 종목·factor·가격·계좌·브로커 응답은 포함하지 않는다. VTS는 서명·audience·만료·등록한 Owner binding·purpose/intent·target·일회 소비를 검증한다. C1 자체는 기본 비활성이고 합성 수신기만 사용한다.
- [ ] **브라우저·계약·호출 수.** 합성 API와 격리된 HMAC 수신기로 정상 preview 한 건, 권리 철회, 새 Daily 발행, `CURRENT` 해제, 다른 Owner, 수동 실행, 제외 또는 null target, 잘못된 서명, 만료, 재사용을 검사한다. 거절된 요청은 유효 전달 0건, 모든 시나리오의 브로커 주문은 0건이다. UI는 Owner가 확인하기 전까지 병합하지 않는다. 실제 VTS 수신처 설정과 화면 인수는 별도 Owner 항목이다. C2는 최종 intent ID/version을 보낸 뒤 같은 intent에 주문안을 하나만 결합한다. OpenAPI와 evidence-bound 두 도표는 Lagrange 변경과 함께 갱신한다.

<a id="vts-01a2-lagrange-owner-paper-balance"></a>

## VTS-01A2 · Lagrange Owner 모의계좌 잔고

- [ ] **구현.** 추천이 없거나 새 실행을 지원하지 않아도 Owner 화면에서 사용할 수 있는 작은 잔고 패널을 둔다. 브라우저의 명시적 `잔고 조회` 클릭만 same-origin `POST /api/v1/recommendations/owner-beta/paper-balance/read`를 보낸다. 최근 Owner step-up, CSRF, `owner_only` 모드와 별도 설정된 단일 Owner ID의 검증을 통과한 뒤에만 API가 `POST /internal/v1/paper-balance/read`로 연결한다. API의 서비스 주소는 고정 `127.0.0.1`과 설정된 포트로 구성하며, 브라우저 요청에서 endpoint를 받지 않는다. 리디렉션·프록시·쿠키·Origin 전달과 재시도는 없다.
- [ ] **서버 전용 설정.** 세 값 모두 없으면 기능은 꺼진다. development/test에서만 `OWNER_BETA_ACCESS_MODE=owner_only`, `VTS_BALANCE_SERVICE_PORT`, `VTS_BALANCE_SERVICE_TOKEN`(64 lowercase hex), `VTS_BALANCE_OWNER_USER_ID`(UUID)를 함께 설정한다. 기본 APP_ENV는 production이므로 로컬 서비스 검증 시 `APP_ENV=development`를 명시한다. production에서는 설정을 거부한다. token과 계좌 값은 browser config, Git, 로그, screenshot, CI artifact에 넣지 않는다.
- [ ] **표시와 상태.** 응답은 VTS가 소유하는 snapshot의 허용된 정규화 필드만 반환한다. 예수금, 전체 보유 종목의 코드·이름·보유/주문 가능 수량, 조회 시각을 표시한다. source가 fixture면 `테스트 데이터`로, `kis-vts`면 한투 모의계좌로 표시한다. 첫 조회 전, 조회 실패, snapshot 없음, 비활성, 빈 보유 종목을 구분한다. 복구 가능한 실패는 이전 성공을 stale로 남기고 Owner/session/access loss에서는 지운다. 브라우저 memory 외에 저장하거나 Lagrange에서 cache하지 않는다.
- [ ] **집중 검사.** 저장소 경로 기준 실행 명령은 `python3 scripts/qa/dev-check.py run --profile rust --stage focused --package api-server`이다. Web의 lint/typecheck는 `npm run lint --workspace @lagrange/web`와 `npm run typecheck --workspace @lagrange/web`, OpenAPI/Vitest는 Web focused stage에서 수행한다. 통합 browser/API fixture 경로는 `NEXT_PUBLIC_DISABLE_REACT_DEVTOOLS=1 bash scripts/qa/candidate-web-e2e.sh`이며, 이 runner는 child Web process에 이 값을 항상 설정한다. 일반 Next development layout은 값이 `1`이 아닐 때 React DevTools 스크립트를 unpkg에서 불러오므로 local browser proof에서도 이를 끈다.
- [ ] **장시간 조회 예산.** API의 private VTS 요청은 58초, 이 경로 전용 Next server handler는 59초, 브라우저 요청은 60초, CSRF 대기를 포함한 UI mutation은 70초로 제한한다. 10페이지 1Hz 조회와 최대 30초 Retry-After 1회를 지원한다. 늦은 응답은 busy 상태로 표시하며 상한 이후에는 이전 같은-source 성공 잔고를 stale로 유지하고 실패를 표시한다. 기존 Next rewrite와 nginx 기본 timeout은 다른 경로에서 유지한다.
- [ ] **Supervisor 결합 경로.** private VTS fixture service를 `127.0.0.1:<VTS_BALANCE_SERVICE_PORT>`에 띄운 다음, Owner-only `APP_ENV=development` Lagrange API를 설정하고 로그인/step-up 뒤 `POST /api/v1/recommendations/owner-beta/paper-balance/read`를 호출한다. API가 service route와 같은 loopback port를 사용하게 한다. 이 저장소는 별도 private service 구현이나 secret을 담지 않는다. VTS fixture의 current/stale 값과 인증 실패를 synthetic data로 검증한다.
- [ ] **실제 Owner 화면 비교.** Owner가 나중에 실제 개인 모의계좌 화면을 대조할 때는 trusted production-built Web 또는 devtools-off localhost 페이지를 쓴다. 실계좌/주문, 배포, real broker network 요청은 이 PR에서 하지 않는다. Private screenshots, account data, provider logs는 repository와 CI artifact에 올리지 않는다. Owner acceptance는 supervisor가 수행한다.

## VTS-01C2 · 추천에서 확인형 주문으로

- [ ] **구현.** C1의 결과로 목표 수량을 구하고 B1의 미리보기와 B2의 확인 경로를 재사용한다. 원화 계산은 고정소수점, 수량은 정수 주다. 목표 비중·기준일·지정가·보유량·목표와의 차이·이번 주문량을 표시한다. 계좌·발행 실행 ID·집행 거래일·종목 조합으로 중복을 막는다.
- [ ] **최종 확인.** Owner가 확인할 때 C1에서 추천을 다시 읽고 한투 잔고·가능 수량을 갱신한다. 실행 ID·전략·확인한 수량이 달라지면 기존 안을 만료시킨다. 추천일의 바로 다음 검증된 KRX 거래일 정규장인지도 따로 확인한다. 기존 Daily 판정은 KST 16:30 기준일 전환과 180초 이내의 입력 검증 기록을 사용한다. 다음 거래일 장중에 실제로 `CURRENT`가 관측되는지 먼저 확인한다. 인증·조회·달력 중 하나라도 확인할 수 없으면 POST는 0건이다. 확인 시각과 전송 시각을 각각 기록한다.
- [ ] **단위·브라우저·호출 수.** 사양의 예시대로 목표 10주·현재 8주에서 첫 주문 1주를 표시한다. 정상 미리보기, 비중 차이 0, 금요일 뒤 휴장, 지정가 변경, 다른 보유 종목, 미해결 주문, 중복 확인을 검증한다. 미리보기만으로는 주문 0건, 유효한 확인 후 같은 추천에 최대 1건이다. 체결 후 잔여 1주를 자동 전송하면 실패다.
- [ ] **실제 C 인수.** R2가 발행한 추천을 정상 로그인 화면에서 확인한다. 다음 유효 거래일에 동일 발행 실행 ID로 만든 주문안을 Owner가 확인하고, 한투의 주문·체결과 앱의 수량·잔고를 대조한다. 당일 신호가 무거래면 무거래 결과를 기록한다. 유효 주문이 생길 때까지 추천 기반 체결 인수는 열어 둔다.

## 첫 착수와 중단 시 처리

첫 구현 작업은 **VTS-01A의 계좌 조회 화면을 합성 서버에 연결하는 것**이다. 첫 실제 확인은 Owner의 모의계좌 잔고를 읽는 것이다. VTS 접속 전의 자격 증명 설정, 실제 주문 확인, 단계별 개인 화면 대조는 Owner 항목으로 남긴다. 각 구현 담당자는 거래시간을 기다리는 동안 자신이 끝낼 수 있는 합성 경로와 복구 검사를 완료한다.

한투와 앱의 수치가 일치하지 않거나 원주문을 특정할 수 없으면 신규 전송을 중지하고 기존 주문을 조회한다. 기록을 삭제하거나 재전송해 맞추지 않는다. A·B는 R2 Daily 장애와 독립적으로 진행하고, C는 최신 추천을 확인할 수 있을 때 인수한다. [VTS-01 로드맵](../../ROADMAP.md#한투-모의계좌-연동-제안)
