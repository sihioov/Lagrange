# R2 출시 전 개별종목 보완 계획

확정 거래일의 봉이 빠진 증분을 거부하고, 개별종목 상세에서 데이터 기준일과 갱신 실패를 확인할 수 있게 한다. `005930.KRX`의 승인 값을 정정해야 한다는 근거가 확보되면 이전 자료를 보존하는 정정 경로를 추가한다. ETF11 첫 사용은 12월 10일에 인수했다. 이번 작업은 전체 일일 연구 베타의 R2-05와 R2-07을 대상으로 한다. [로드맵](../../ROADMAP.md#6-r2--일일-연구-베타-완성) · [ETF11 인수](../../ROADMAP.md#etf11-first-beta)

## 작업 순서

| 계획 PR | 시작 기준과 의존 | 수정 범위 | 완료 결과 |
| --- | --- | --- | --- |
| R2-05A 대상 거래일 검증 | `develop`에서 독립 착수. 첫 병합 대상 | `crates/market-data/src/owner_equity_v2.rs`, `data-pipelines/collectors/src/owner_equity_v2.rs`의 검사, 관련 증분 회귀 | 대상 봉이 빠진 수집은 Raw 저장 전 실패한다. 승인된 종목 자료와 신호를 계속 읽을 수 있다. |
| R2-07A 상세 상태 표시 | `develop`에서 병행 착수. 기존 API 계약 사용 | `stock-beta/[instrument]/page.tsx`, 종목 상세 컴포넌트, ko·en 문구, Web 검사 | 상세에서 실제 기준일과 검증된 기대일, 실패 사유, 수동 새로고침을 확인한다. 이번 develop 병합은 호스팅 Chromium으로 검증하고 Owner가 병합 후 화면을 확인한다(12/13 결정). |
| R2-05B 승인 정정 | R2-05A 병합 뒤. 보존 자료 대조 결과와 정정 근거가 필요 | Owner V2 수집·검증·admission 코드, 운영자 실행 진입점, 격리 DB 검사와 운영 절차 | 승인한 날짜와 항목으로 같은 멤버십의 새 세대를 발행한다. 이전 세대와 원본을 보존한다. |

2026-12-13 Owner가 구현 진행을 지시했다. R2-05A는 [#155](https://github.com/sihioov/Lagrange/issues/155), R2-07A는 [#156](https://github.com/sihioov/Lagrange/issues/156)에서 진행한다. 두 브랜치는 `develop`의 `98986b4be0c1f24e97dbd51acfef7f6c29c63854`에서 시작한다. R2-05B는 공식 정정 근거와 결정이 확보될 때 착수한다. 팀은 각 PR의 코드와 집중 검증을 한 담당자에게 맡긴다. 첫 두 PR의 작업 트리를 나누고 로드맵 수정은 병합 순서에 맞춘다. 운영 #103 확인과 #104 백업 준비는 병행한다. [브랜치·검증 절차](../../runbooks/development-verification.md#branches-and-pull-requests) · [#103](https://github.com/sihioov/Lagrange/issues/103) · [#104](https://github.com/sihioov/Lagrange/issues/104)

## R2-05A 대상 거래일 검증

2026-12-13 소스·집중 검증과 호스팅 DB·브랜치 CI 완료. 대상은 `e676e9ed034a9417d17fcb11e9610a775a10556f`이다. [검증 기록](../../reviews/2026-12-13-r2-incremental-target.md). PR의 필수 Paper 이미지 검사를 통과해 `c29c879`로 develop에 병합했다. 운영 인수는 남아 있다.

- [x] **근거.** `v0.1.0`의 격리 복사본에서 `market-data` 단위 프로브를 실행했다. 합성 목표일은 `2025-10-29`였다. 전날 봉과 목표일 봉을 모두 주면 `2025-10-29`까지 병합됐다. 전날 봉만 주면 원본 검증과 병합이 성공하고 마지막 관측일은 `2025-10-28`로 남았다. 프로브는 `cargo test --locked --offline --package market-data --lib`의 단일 케이스로 실행했다. 이 결과는 원본 검증과 병합에 한정한다. [현행 Raw 검증](../../../crates/market-data/src/owner_equity_v2.rs#L729) · [현행 병합](../../../crates/market-data/src/owner_equity_v2.rs#L605)
- [x] **구현.** `OwnerEquityCapturePlan::requested_end`를 증분의 확정 목표일로 사용한다. `validate_owner_equity_raw_evidence`가 반환 날짜를 검증한 뒤 해당 봉을 요구하게 한다. `capture_owner_equity_raw`는 이 검증을 통과한 묶음만 저장한다. 같은 검증을 보존 원본의 증분 재사용에도 적용한다. 기존 승인 자료는 그대로 조회할 수 있게 한다. 첫 등록은 기존 범위와 최소 관측 수 규칙을 따른다. [Raw 저장 호출부](../../../data-pipelines/collectors/src/owner_equity_v2.rs#L116) · [대상 누락 정책](../../../AGENTS.md#rate-pagination-and-validation-rules)
- [x] **단위·계약.** 전날 봉만, 빈 응답, 정상 겹침과 목표일 봉, 목표일과 변경된 겹침 봉을 검사한다. 첫 두 경우는 실패하고, 정상 증분은 목표일로 전진하며, 겹침 충돌은 기존 사유를 유지한다. 누락된 응답을 실패로 검사하는 회귀는 수정 전 먼저 실행한다. 첫 등록의 기존 범위 허용 케이스도 실행한다.
- [x] **실행 경로.** 합성 KIS 응답과 임시 Raw 저장소를 쓰는 기존 collector 검사를 확장한다. 목표일이 없으면 신규 Raw 묶음과 manifest 항목이 각각 0개다. 격리 DB에서 작업은 실패로 정산되고 이전 승인 세대와 신호 ID를 계속 읽을 수 있어야 한다. 목표일이 있는 대조군은 보호된 기존 경로로 발행된다. [기존 collector 검사](../../../data-pipelines/collectors/src/owner_equity_v2.rs#L590) · [호스팅 통합 경로](../../runbooks/development-verification.md#staged-workflow)
- [x] **요청 수.** 같은 합성 일일 증분을 기본 브랜치에서 실행해 요청 수를 기록한다. 한 시도에서 기존 기준시세 GET 한 번과 일봉 GET 한 번의 예산을 넘기면 실패다. 입력 누락은 추가 공급자 요청 없이 거부한다. [V2 요청 한도](../../runbooks/owner-managed-equity-universe-v2.md#daily-incremental-run)
- [x] **CI·인수.** `cargo fmt --all -- --check`와 `market-data`, `collectors`의 집중 검사를 실행한다. 한 번에 한 패키지를 공용 로컬 슬롯에서 실행한다. 전체 패키지 검사에 Phase 0 데이터가 필요하면 기존 합성 준비 스크립트를 사용한다. DB 통합과 필수 CI는 호스팅 결과를 확인한다. [로컬 자원 절차](../../runbooks/development-verification.md#explicit-local-heavy-execution)

## R2-07A 종목 상세 상태 표시

2026-12-13 소스와 집중 검증 완료. 대상은 `0c1ec8687e7a75cea7bcd07b515283ca9e406622`이다. [검증 기록](../../reviews/2026-12-13-r2-detail-freshness.md). 호스팅 Web·Chromium은 `0c1ec86`에서 통과했다. 12/13 Owner는 이번 develop 병합에 Chromium 결과를 사용하고 직접 화면 확인은 이후에 진행하기로 했다. 멤버십 조회 실패나 동일 READY 세대가 없으면 최신성을 확인 불가로 두고 차트 조회를 생략한다.

- [x] **구현.** `/stock-beta/[instrument]`에서 `getOwnerEquityV2SignalDetail`의 `snapshot.as_of`를 표시한다. 기존 `getOwnerEquityV2Memberships`에서 같은 종목과 세대의 갱신 실패를 읽는다. 장중 기능이 활성화돼 있으면 같은 응답을 시세 구독의 멤버십 대조에 사용한다. 기대일은 같은 종목·세대·스냅샷에 대한 기존 `getOwnerEquityV2Chart`의 검증된 `expected_as_of`를 사용한다. `requested_through`는 실패한 요청의 대상일로 따로 표시한다. 조회가 불완전하면 확인할 수 있는 기준일과 확인 불가 상태를 표시한다. [상세 진입점](<../../../apps/web/app/(authenticated)/stock-beta/[instrument]/page.tsx>) · [기존 API 클라이언트](../../../apps/web/lib/api/product-client.ts#L308)
- [x] **상호작용.** 상세에 수동 **새로고침**을 연결한다. 한 번 누르면 서버에서 동일한 읽기를 다시 수행한다. 요청이 끝날 때까지 기존 보고서의 기준일을 유지한다. 세션이 만료되면 기존 로그인 복구를 사용한다.
- [x] **단위·계약.** 최신, 오래된 자료, 확인 불가, 실패한 갱신, 세대 불일치, 세션 만료를 검증한다. 기존 차트의 종목·세대·스냅샷 대조를 재사용한다. 장중 시세 OFF 상태의 상세 검사에서 멤버십 조회 1회와 시세 구독 0회를 확인한다.
- [ ] **브라우저·Owner 확인.** 호스팅 `web`의 `bash scripts/qa/candidate-web-e2e.sh`에서 `stock-beta.spec.ts`의 최신성 사례를 확장한다. 시세 OFF, READY 종목만 있는 상태에 `refresh-overlap-failed`를 제공하고 상세 URL을 직접 연다. 기준일 `2026-08-28`, 실패한 요청일 `2026-08-30`, 검증된 기대일 `2026-08-31`을 확인한다. 새 응답을 준비하고 **새로고침**을 누르면 새 기준일과 신호가 함께 표시되고 이전 실패가 사라져야 한다. 세션 만료는 기존 로그인 복구 경로를 거쳐 `/auth/login`에 도달하는지 확인한다. Owner가 변경 화면을 직접 확인한 결과는 병합 후 기록한다. [기존 최신성 사례](../../../apps/web/tests/e2e/stock-beta.spec.ts#L2213) · [Web 검증 드라이버](../../../apps/web/.agents/skills/verify/SKILL.md)
- [x] **요청 수·CI.** 같은 직접 상세 조회의 기본 브랜치 요청을 `stock-beta-intraday-page-seam.test.tsx`에서 센다. 화면 진입이나 한 번의 새로고침당 상세·멤버십 목록·메타데이터용 `1m` 차트 조회는 각각 최대 1회다. 브라우저에서는 클릭당 화면 갱신 요청 1회, 장중 OFF 시 구독 0건, 입력 없이 열린 상세 화면의 반복 조회 0건을 확인한다. Web 워크스페이스 lint·typecheck, OpenAPI, 집중 Vitest, 후보 커밋의 호스팅 Web 검사를 실행한다. [기존 라우트 검사](../../../apps/web/tests/stock-beta-intraday-page-seam.test.tsx#L234)

## R2-05B 공식 근거가 확보된 경우의 정정

2026-12-17 소스·실PG 통합 검증과 호스티드 `develop-required` 완료. 대상은 [PR #206](https://github.com/sihioov/Lagrange/pull/206)(`7bee385`, T-1 확정 거래일·단일 종목 충돌 격리·마이그레이션 `0076`), [PR #207](https://github.com/sihioov/Lagrange/pull/207)(`a1ea06e`, 격리·T-1 웹 UI), [PR #208](https://github.com/sihioov/Lagrange/pull/208)(`04d8bdd`, 0-GET `owner-equity-v2-runner correct-generation` CLI·실PG 통합 테스트·[운영 런북](../../runbooks/owner-managed-equity-universe-v2.md))이다. 운영 릴리스 배포, Owner의 실제 `005380.KRX`·`005930.KRX` 정정 실행과 로그인 화면 대조는 남아 있다.

- [x] **분기 기준.** 2026-12-17 Owner가 1회성 읽기 전용 진단으로 운영 Raw 34묶음(`005380` 3건·`005930` 31건, `all_raw_sha256_ok=True`)을 대조해 10월 6일 종가(`273000→272000`), 12월 11일 종가(`274000→271500`), 당일 `16:30~16:35 KST` 미확정 변동 4건과 다음 거래일 개장 이후 재조회 변동 0건 불변식을 실측 확정했고, Owner가 T-1 확정 거래일·단일 종목 격리·0-GET 세대 정정 3단계 진행을 승인했다. [정정 조건](../../reviews/2026-12-10-r2-retained-eod-recovery.md#owner-decision-and-next-verifiable-check) · [#189](https://github.com/sihioov/Lagrange/issues/189)
- [x] **입력·실행 설계.** `OwnerEquityCaptureKind::PinnedCorrection`, `OwnerEquityCorrectionPin`, `load_pinned_owner_equity_raw_evidence`, `apply_pinned_owner_equity_correction`, KIS 비밀을 열지 않는 구조적 0-GET 진입점 `owner-equity-v2-runner correct-generation`을 구현해 `develop` `04d8bdd`([PR #208](https://github.com/sihioov/Lagrange/pull/208))로 병합했다. 기존 세대·Raw·아티팩트를 보존하고 `--target-through` 꼬리 절단과 `--allow-conflict` 정확 일치를 검증하며 세대·신호 저장 트랜잭션(`publish_snapshot_core_in`)과 소유권 검사를 재사용한다. 운영자 보유 원본은 호스팅 fixture에 사용하지 않았다.
- [x] **단위·격리 실행.** `crates/market-data/src/owner_equity_v2.rs`, `data-pipelines/collectors/src/owner_equity_v2.rs`, `crates/job-queue/src/bin/owner-equity-v2-runner.rs` 단위 테스트와 실PG 통합 테스트(`crates/job-queue/tests/owner_equity_pinned_correction.rs`)에서 승인 필드 단일 변경, 이전 원본·세대 보존, 세대 경합·핀/권리 불일치·비허용 필드 거부, 무쓰기 중복 재실행(`Replayed`·고아 아티팩트 0개), 아티팩트 기록 후 중단 복구, 자동 격리 해제를 검증해 [호스티드 CI](https://github.com/sihioov/Lagrange/actions/runs/49863085733)를 통과했다.
- [ ] **요청 수·운영 인수.** 소스·격리 정정과 재실행의 공급자 GET 0건은 [PR #208](https://github.com/sihioov/Lagrange/pull/208)(`04d8bdd`)에서 구조적으로 검증했다. 운영 릴리스 배포 후 Owner가 `005380.KRX`(`95c99272→8bc5a8c4`, `2026-12-15`, `2026-12-11:close`)와 `005930.KRX`(`2766cbab→028efc4d`, `2026-12-15`, `2026-10-06:close`, `2027-01-14` 이전 100일 창 내 권장) 정정을 실행하고 정상 로그인해 멤버십·신호·차트 기준일과 보존 자료를 대조하는 운영 인수는 남아 있다. [운영 확인 순서](../../reviews/2026-12-10-r2-retained-eod-recovery.md#owner-decision-and-next-verifiable-check)

## 전체 R2 인수

- [ ] 12월 14일 16:30 실행 후 16:50 판독에서 #103의 당일 DB, 달력, 최신성을 확인한다. 같은 거래일의 ETF 입력·추천과 등록 종목 갱신, API·화면 기준일이 모두 맞는 날만 연속 관찰에 센다. [실행 및 판독 계획](../../reviews/2026-12-10-r2-retained-eod-recovery.md#december-13-publication-timer-activation)
- [ ] 후보 릴리스의 필수 CI와 `paper-image-integration`, 현재 릴리스의 백업·격리 복원 및 정상 서비스 복귀를 각각 기록한다. 운영 전환과 화면 인수는 기존 절차에서 확인한다. 백업 확인은 당일 관찰과 병행할 수 있다. [릴리스 인수](../../ROADMAP.md#6-r2--일일-연구-베타-완성)
- [ ] 실제 연속 3거래일과 Owner 사용 결과를 로드맵에 기록한다. 관찰이 끊기면 다음 적격일부터 다시 센다. [R2 종료 기준](../../ROADMAP.md#6-r2--일일-연구-베타-완성)
