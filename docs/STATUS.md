# Lagrange Station — 상태 종합

> **2026-10-12 이후 개발 우선순위·진행·완료 체크는 [개발 로드맵](ROADMAP.md)에서 관리한다.**
> 이 문서는 날짜별 과거 구현·운영·인계 기록을 보존하는 이력 문서다. 현재 상태와 최신 실행 순서는
> [개발 로드맵](ROADMAP.md)과 [2026-12-15 순차 세션 작업 목록](reviews/2026-12-15-sequential-session-worklist.md)에서
> 확인한다. 아래 기록의 “현재”, “최신”, “남은 작업”은 각 작성 시점의 표현이다.

## 과거 인계 요약 — 2026-11-10 (Asia/Seoul)

- R5-04 기능 목표는 Owner 요청으로 **paused / 미완료**다. source checkpoint `780df1a`와
  [새 세션 인계](reviews/2026-11-10-r5-session-handoff.md)를 기준으로 최신 상태를 확인한다.
- 다이어트 5파일은 [PR #11](https://github.com/sihioov/Lagrange/pull/11), merge `92e47a0`으로 main 반영.
  후보 `6118e6f`의 QA47와 필수 CI는 통과했다. 이는 R5 checkpoint 검증 결과가 아니다.
- PR #12 후보 `81e428a`는 Workspace(Root 포함)·Web·Policy·Clippy·Python과 R5 SQL51개를
  통과했다. 이미지 생산 실패와 서식 1곳 때문에 main 병합은 아직 미완료다.
  [최신 통합 검증 기록](reviews/2026-11-10-r5-merge-validation.md)을 새 세션에서 먼저 확인한다.
- 전체 P5 domain·실제 원본/복원·Owner 인수는 여전히 미완료이고 Production CLOSED/ENABLE=false다.
- 기존 R5 소유자27·두 다이어트 작업자는 각 최종 회수에서 closed/pending0이었다.
  예전 monitor와 만료 예산은 역사 기록이다. 새 세션에서 자동 재가동할 근거가 아니다.

## 과거 진행 요약 — 2026-10-19 (Asia/Seoul)

현재: **Wave114 도구790f1ea 전체 CI 인수; G4 운영 정보·실행안 준비.** Wave114 복구 도구790f1ea의 CI39204199932 attempt1 8작업이05:45:47UTC 성공했고05:46:39UTC 전체8로그/7실제checkout·1464pin/548blob·201필수 결과를 회수했다. 기존41개+신규14개 maintenance55개와 실제 Docker cold restore4개가 통과했다. 승인된 Wave113 조회는12단계까지 회수했으며 유일한 gap인 release lock 부재를 그대로 보존한다. 운영 중단·백업·배포는 실행하지 않았다. 키의 외부 보관 식별명과 외부/수동 writer 유무는 이미 한 번 질문했고 답변 대기다. 정확한 G4 admission/main/recovery 제어와 실행안을 완성한 뒤 필요한 운영 결정을 받는다. 앱e639169/12이미지/실제 통합 인수는 보존하며 G4·백업 전환·배포·Owner·3연속 실제거래일·C_R2는 미완료다.

현재 추적: 후속 추적e3e092a9를05:48:08UTC 별도 active ID로 확인하고 인계0613d80d/registry 저장 후4786839b 삭제를 확인했다.17:00UTC 전/47번째 tick 전 갱신,17:48:08UTC 만료. Native Ralph blocked/no resume API; 동일 에이전트의 제한된 후속 추적이며 worker나 장애 보호가 아니다.

과거 Wave79 부분 회수 당시: 파일/컨트롤러64개·format·strictClippy·Python은 통과했고 실제 PG 전송과 격리 복원의 class setup이 실패했다. SQLSTATE가 버려져 원인은 UNKNOWN이며 다른 job 완료 전 소스는 변경하지 않는다.

Owner의 “R2 끝날때까지 랄프로 계속 진행해” 지시에 따른 R2 전체 목표를 유지한다.
2026-10-17 22:40KST 재개 시 native 목표 상태는 blocked였으며 도구에 resume 기능이 없어
현재 대화의 같은 에이전트 heartbeat가 전체 R2 후속을15분 간격으로 추적한다. 두 번째 승인 뒤 bab15aae로 인계하고 a84ee487을 삭제했다. 빌드 실패·복귀 완료 후 새 후보 검증 heartbeat e9dd6173의 인계를 저장하고 bab15aae를 삭제했다. Wave93 전체 회수 후 Wave94 검증 추적 c4f4db00의 인계를 저장하고 e9dd6173을 삭제했다. Wave94 전체 hosted 검증 완료 후 Wave95 이미지 결정 추적 cad91dfe를03:08UTC에 확인·인계 저장하고 c4f4db00을 삭제했다. Owner의 새 승인 후 실제 빌드·복귀 추적276c42d8을03:22UTC에 확인·인계 저장하고 cad91dfe를 삭제했다. 이미지 전체 회수 후04:28UTC에 후속c1c3697f를 확인·인계 저장하고276c42d8 삭제를 확인했다. 승인된 통합검증1회 실패와 후속 후보899f259 CI 시작 뒤04:49UTC에8cd8622c 인계를 저장하고c1c3697f 삭제를 확인했다. Wave97 전체 hosted 회수 뒤05:48:59UTC에 Wave98 실행안 결정 추적fc826f21을 확인·인계 저장하고8cd8622c 삭제를 확인했다. 새 Owner 승인 후07:11:51UTC 실행 추적5f3cfda2를 확인·인계 저장하고fc826f21 삭제를 확인했다. 이미지 인수·통합 사전점검 차단 뒤07:48:45UTC 후속bf7d2b09의 인계를 저장하고5f3cfda2 삭제를 확인했다. Wave99 전체 hosted 회수와 Wave100 실행안 준비 뒤08:56:43UTC 후속81b4d3b6을 확인·인계 저장하고bf7d2b09 삭제를 확인했다. 새 승인·실제 이미지 시작 뒤09:32:51UTC 후속179ec5a7 인계를 저장하고81b4d3b6 삭제를 확인했다. 이미지 인수·통합 실패 회수 뒤09:50:03UTC 후속04318894 인계를 저장하고179ec5a7 삭제를 확인했다. 후보512625a CI·smoke 시작 후10:01:08UTC 후속44965a67 인계를 저장하고04318894 삭제를 확인했다. 후속33c0cd33을11:10:07.401UTC에 확인하고 인계718e3b6b를 저장한 뒤44965a67 삭제를 확인했다.새 승인·단일 빌드 시작 뒤13:04:02UTC cad36e21 인계c086fcde를 저장하고33c0cd33 삭제를 확인했다.두 단계 종결 후13:24:06UTC f7c37450 인계1f0959ca를 저장하고cad36e21 삭제를 확인했다.정확한 새 후보 검증 시작 후13:33:10UTC6df07fcf 인계a115051c를 저장하고f7c37450 삭제를 확인했다.전체 hosted 회수·새 실행안 준비 후14:23:59UTC64149a8c 인계7c817362를 저장하고6df07fcf 삭제를 확인했다.새 승인 뒤23:08:11UTC9fb748db 인계를 저장하고64149a8c 삭제를 확인했다.두 시도 종결 뒤23:31:28UTC4fbc67c0 인계를 저장하고9fb748db 삭제를 확인했다. 새 후보 CI dispatch 뒤23:56:28UTC f208d6f4 인계를 저장하고4fbc67c0 삭제를 확인했다.전체 hosted 회수·Wave106 실행안 준비 후00:57:46UTC cb45b5b6을 확인하고 인계7fb0ad62를 저장한 뒤 f208d6f4 삭제를 확인했다.이후 승인된 b6 실행·복귀·실패 회수를 마치고 e639169 검증 추적9408eb38로 인계했다. 현재 추적68a23346을02:32:49.330UTC에 확인하고 인계cfb61e58을 저장했다.13:00UTC 전/47번째 tick 전 갱신,14:32:49UTC 만료. 직전 요약의 결과 경로를 명령원장과 일치시켰다. 같은 이름의 heartbeat 생성이 동일 ID를 반환했는데 이를 이전 ID로 잘못 삭제해 약22초 추적 공백이 발생했고, 다른 이름의 새 ID로 즉시 복구했다. 호스트 동작은 없었으며 앞으로 후속 ID가 다른지 확인한 뒤에만 이전 ID를 삭제한다. native Ralph blocked/no resume API; 같은 에이전트의 제한된 후속 추적이며 중단 보호나 새 worker가 아니다. 같은 에이전트의 제한된 후속 추적이며 native Ralph는 blocked이고 daemon 중단을 보호하지 않는다. 실제 ID·만료·갱신 기한은 private owned-workers.json에 유지한다. native 목표가 active라고 주장하지 않는다. 소규모 구현 완료는 전체 완료가 아니며, 기존 실행·권한 경계와 실제 Owner
확인·연속 3거래일 관찰 조건은 유지한다. R3로의 우선순위 전환은 하지 않는다.

S4 가격·기준정보·기업행사 복원은 후보302f29a의 CI38725299504 attempt1 전체 성공과
[범위별 인수](reviews/2026-10-15-r2-daily-provider-reconstruction-acceptance.md)를 완료했다.
새32개·기존 회귀·strict Clippy·PG를 개별 증거와 대조했고 이전48beb25 실패도 보존한다.
S5a/S5b는 `5f5f4e8` / CI38732527740으로 범위별 인수했다. S5c의 이전 실패를 보존하고,
Wave49 `edeaa5d` / CI38750900179에서 fixture·Paper 시계 보정과 일일 parent/frontier/supply를
검증했다. Wave49는 테스트 fixture 가시성 E0603으로 Rust 테스트 미실행·실패,
나머지 결과는 전체 회수했다. Wave50 `1c82592` / CI38755069474 attempt1에서 해당 보정과
I3 새 계산19/20·S5def36/37 통과, 기존 서비스 상태2개를 포함한 총4개 실패를 전체 회수했다.
컴파일·strict Clippy·PG와 실제DB 발행8개는 통과했다. [실패 근거](reviews/2026-10-16-r2-daily-factor-target-ci.md)를 보존하고
Wave51 보정 후보 `bd33596`의 CI38760423300 attempt1 전체 성공을 회수해 [I3/S5cdef 범위별 인수](reviews/2026-10-16-r2-test-correction-ci-acceptance.md)를 완료했다. 423pins/302blobs/7checkout·계산21·artifact/continuation63·서비스 상태38·기존 회귀·PG13단계/발행8개를 대조했다. I4a 후보 `d0536f6` / CI38764564342 attempt1은 테스트 logging 참조 E0433 세 곳으로 실패했다. [전체 회수](reviews/2026-10-16-r2-daily-cycle-ci.md) 후 Wave53 `a72aaa4`의 Rust·Clippy·실제DB 검증이 통과했고 일일 실패/복구12개·스케줄14개를 대조했다. 웹 E2E 실패로 후보 전체는 미인수이며 원인은 UNKNOWN이다. [전체 회수](reviews/2026-10-16-r2-daily-settlement-ci.md)를 보존하고 Wave54 `47c7dbc` / CI38771904166을 한 번 실행해 일일 성공 저장·웹 진단 보완을 검증 중이다. 전체 성공 결과를 회수해 488pins/318blobs/7checkout·새 Rust8·웹 감독34·E2E121+14·기존 Rust/PG를 대조하고 [범위별 인수](reviews/2026-10-16-r2-daily-success-ci.md)했다. Wave55 체인 로더 소스 검토 후 `3073e9e` / CI38776392579 attempt1을 한 번 실행했다. 507pins/321blobs·8jobs/logs/7checkout와 새15개 및 기존 모든 Rust/PG/Web 결과를 대조해 [범위별 인수](reviews/2026-10-16-r2-daily-replay-ci.md)했다. 다음 [Wave56 혼합 실행·DB preflight](reviews/2026-10-16-r2-daily-runner-source.md)는 새12개(실제DB10개)를 작성하고527pins로 고정했다. 후보 `9343706` / [CI38780494397](https://github.com/sihioov/Lagrange/actions/runs/38780494397) attempt1을 기존 실행0·원격 일치 확인 후 한 번 dispatch했다. 전체 실패를 [회수](reviews/2026-10-16-r2-daily-runner-ci.md)했다. 새12개·PG17개 lane 및 이전 필수 Rust는 통과했지만 strict lint와 collector DB bootstrap1개가 실패했다. 후자의 SQLSTATE는 기존 코드가 버려 원인은 UNKNOWN이다. [Wave57 두 테스트 파일 보정](reviews/2026-10-16-r2-daily-runner-lint-correction.md)을 검토하고 후보c4f35bb / CI38784769462 attempt1을 한 번 실행했다. 548pins/328blobs/7checkout·실제DB collector3개·일일 실행12개 및 이전 필수 Rust/PG/Web 전체 성공을 [범위별 인수](reviews/2026-10-16-r2-daily-runner-correction-ci.md)했다. 다음 Wave58은 기존0060을 보존하는0061 superseded 취소와14개 실제DB 회귀다. producer/admitter 연결과 운영 인수는 남아 있다.

| 항목 | 확인된 상태 |
| --- | --- |
| main 통합 | R1 기준 `b0a2579`. 2026-10-14 재조회한 remote main은 별도 개발 속도 개선의 `1286e73`; 이번 R2는 기존 기준의 `excited-dolphin`에서 별도 검증 |
| 검증 대상 | R1은 C3 `862fa954c16d28a617271fe6f613d34226e2d558`로 고정. R2 F1/F2는 초기 `3ee453f`와 보정본 `f8b9296` CI 성공·P2 리뷰 종료; U2 구현 전 부분 후보이며 최종 C_R2와 구분 |
| R1-01~08 | DONE — 동일 C3의 CI 8개 job과 별도 research smoke 통과 |
| main push 검증 | `b0a2579`의 기존 CI `38336666454` 8개 job·smoke `38336666468` functional PASS 최종 회수. 각각 11:44:34·12:16:46 KST success; C3와 별도 근거 |
| R1-09 / 전체 R1 | DONE — 2026-10-13, C3 실제 12개 이미지·V2 manifest 대조, gate 49개 PASS/OOM 0, 기존 Owner V2 정상 복귀·작업 정산 확인 |
| 다음 단계 | Wave113 보정 조회 결정 → G4 소스·중단/복구 실행안 → 배포·Owner·3실제거래일·C_R2. |
| 운영 반영 | 승인된 C3 이미지 준비와 기존 Owner V2의 한시적 정지·동일 컨테이너 복귀 완료. 운영 release는 `fce9b90` 유지; C3 설치·migration·새 provider 요청 미실행 |

검증 수치와 기존 skip·관측 한계는 [C3 최종 인수](reviews/2026-10-12-r1-acceptance.md#candidate-c3-hosted-acceptance),
통합 기록은 [main 반영 기록](reviews/2026-10-12-r1-acceptance.md#main-integration--2026-10-13)에 있다.
정확한 빌드 입력·명령과 운영 적용 전 남은 조건은 [배포 준비 인계](reviews/2026-10-12-r1-release-readiness.md)를 따른다.
실제 image ID·manifest hash·정산·복귀의 [최종 인수](reviews/2026-10-13-r1-c3-images.md)를 확보해 R1을 완료했다.
최신 root·서비스·자원 관측, C3 재검증과 기존 main 실행의 최종 결과는
[R1 재개 기록](reviews/2026-10-13-r1-resumption.md)에 있다.
R2 계획 작성 후 Owner의 실행 요청으로 현재 상태와 소스 계약을 대조했다. current `fce9b90`의 daily
timer는 비활성이며 실행 manifest 대상 중 3개가 일치하고 5개는 과거 이미지다. 원인은 아직 추정하지 않는다.
두 국소 결함은 `3ee453f`로 feature branch에 푸시해 기존 실행 부재 확인 후 CI를 한 번 요청했다.
독립 리뷰의 두 테스트 격리·기간 finding은 보정본 `f8b9296`의 CI와 독립 소스 리뷰로 닫았다. 10월 13일 23:51 KST READ ONLY DB 집계는
59개 migration checksum 일치, ETF11 발행 8월 28일·Owner V2 10월 6일을 확인했다.
날짜 artifact와 daily DB 기록의 차이는 28세션이다. 조회 도구의 앞선 문법 오류·실패를 보존하고
집계·정확한 날짜 차이와 [복구 범위 검토](reviews/2026-10-13-r2-catch-up-readiness.md)를 수용했다. 8월 31일은 기존 EOD의 별도 발행 복구 후보다. 서비스 변경·provider 호출은 미실행이다.
기존 KIS 개인 이용 권리는 ADR-0005로 해결돼 있다. 새 ETF 일일 입력의 독립 검증·자동 추천 계약은 2026-10-14 Owner가 채택했으며, 소스 구현과 후속 운영 검증을 진행한다.
동일 후보 검증·운영 적용, 실제 Owner 사용·연속 3거래일 관찰은 후속 인수 조건이다.
아래 날짜별 운영 관측은 과거 기록이며 이번 재관측과 구분한다.

Wave62의 [전체 CI 회수](reviews/2026-10-16-r2-daily-runtime-connection-ci.md)로 새 실행 연결의 범위별 검증을 인수했다. 실제 운영 성공과 구분하며 I5를 이어간다.

## 날짜별 구현·운영 기록 보존

**아래 보존 기록의 기준 시각: 2026-08-30 (Asia/Seoul), 기준 트리: 당시 기록에 명시된 커밋.**
§0.1~§0.12는 운영·Stage6 진행 당시의 날짜별 스냅샷이고, §0.13~§0.16은 remediation
당시의 기록이다. **보존 기록 당시 상태는 §0.48(고정 30종목 가격·거래량 빠른 베타 운영 배포와 직접 QA),
§0.47(ETF11 10년 Raw 확장·v3 운영 배포와 직접 QA),
§0.46(세션 만료 로그인 복구 운영 배포와 직접 QA),
§0.45(Owner-beta 추천 remediation 운영 배포와 직접 QA),
§0.44(Owner-beta 추천 remediation source-ready closeout),
§0.43.1(실제 Owner 추천 사용자 수용성 실패),
§0.43(Owner 수용성 보정 release 운영 배포),
§0.42(Owner 사용자 수용성 감사와 후속 보정),
§0.41(전략 저장 CSRF/RLS 복구·운영 반영),
§0.40(기준 전략 카탈로그·설정 UI 복구),
§0.39(외부 Owner 접속용 Funnel 분리),
§0.38(owner-beta release 운영 적용·복구 검증),
§0.37(immutable release 설치·approval-check 통과),
§0.36(main 병합 완료·release gate),
§0.35(독립 v2 승인·release audit), §0.29(이틀치 발행 달성),
§0.30(출시 준비도 실측), §0.31(독립 출시 준비도 분석)을 우선한다.** 출시까지의 작업
순서는 §0.15에 정의돼 있고 그 당시 위치는 §0.48에 있다 — 작업 2의 봉인 artifact와
작업 3의 독립 검토 승인 record, 작업 4의 추천 코드 경로, 새 immutable image/release
설치·운영 적용과 설치본의 networkless approval/artifact check까지 완료했다. historical
price-only artifact는 설계대로 `OWNER_ONLY`/`MATERIALIZED`/`UNREGISTERED`/
`NOT_PUBLISHED`를 유지하며 generic dataset v4의 별도 `READY` 경로와 섞지 않는다.
owner-beta 서비스와 기준 전략 카탈로그 release 적용은 완료됐고 실제 소유자 config도
1개 저장됐다. 추천 remediation release도 운영 적용됐고 기존 production run 2건의 durable
`SUCCEEDED`/ETF11 결과를 비식별로 재확인했다. 다만 새 화면의 실제 Auth0 Owner 세션 수용
확인과 Paper/Live는 아직 수행하지 않았다. 검증된 `main`은
`origin/main`에 push해 원격과 동기화했다. §4.2의 남은
소유자 결정 5건은 2026-08-23~24에 owner-only 베타 범위로 모두 해소됐고,
착수 가능한 코드 작업은 §4.3과 승인된 실행 계획에 있다. 이후 §1부터는 설계 목표와 08-17 이전 게이트·구현
이력을 보존한 기록이다. 과거의 "미설치", "KIS credential 없음", "초기 백필 미완료"
같은 문장은 당시에는 사실이었지만 현재 상태를 뜻하지 않는다. 반대로 §0.21·§0.23이
보여주듯 **"완료"·"처음" 같은 서사 문장도 나중에 철회된 전례가 있다** — 새 사실을
쓸 때는 반증이 될 수 있는 가장 가까운 곳을 먼저 열어볼 것(§0.23). 코드가 바뀌면
게이트와 판정은 다시 실행해 갱신해야 한다.

### 0.48 고정 30종목 가격·거래량 빠른 베타 운영 배포와 직접 QA (2026-08-30)

**제품 경계.** 개인종목 확대는 기존 ETF11 추천과 formal six-source PIT candidate를 수정하지
않고 별도 `kr-stock-price-beta-v1` owner-only research vertical로 구현했다. universe는 소유자가
설정한 고정 30종목 목록이며 현재 또는 과거 지수 구성종목이라는 주장을 하지 않는다. 출력은
가격·거래량 기반 조건 신호뿐이고 목표가, 상승확률, 매수·매도, 종목 비중, 주문·계좌 경로는 없다.
원가격(`FID_ORG_ADJ_PRC=1`) vendor snapshot이므로 corporate action 미조정 경고를 항상 보이며,
`OWNER_ONLY`/`PRICE_VOLUME_RESEARCH_ONLY`/`vendor_snapshot=true`/`strict_pit=false`/
`UNREGISTERED`/`NOT_PUBLISHED`를 유지한다.

**실데이터와 봉인 artifact.** KIS daily-bars 허용 GET/TR `FHKST03010100`만 사용해
`2025-08-04..2026-08-28`을 종목당 3 windows, 총 90 GET로 1 rps 순차 수집했다. 계좌·잔고·주문
API는 호출하지 않았다. immutable Raw batch는
`050dfdf3-6a7e-5beb-a9ca-231d5bd457a3`, payload 90개/2,232,505 bytes이고 `batch.json`은
`sha256:fc751254a57cc7b73880eea3df8a7e894c5ed4cc884336ff55170e23df38360c`다. exact 30종목 공통
261 sessions / 7,830 bars artifact는
`sha256:0f79c6feff67d1668c2bc811d4dcb89b82effc4e5c769c5243b23cec4e8a5dc9`, signal snapshot은
`sha256:65e99ff5264bc9e2e97f53bcf7c9b72128ceaf878ce6e555c53b475edd1164ec`다. 별도 approval
registry는 이 batch/source count/range/policy와 두 content pin을 정확히 묶고 설치본의
provider-free checker가 `approval=verified`로 재검증했다.

**구현과 검증.** 20/60/120-session 수익률·실현변동성, 120-session 최대낙폭, 20/60 SMA,
20-session 평균 거래량·거래대금과 20/60 거래량 비율을 deterministic score/rank와
`BULLISH`/`NEUTRAL`/`BEARISH` 조건으로 만든다. 최초 materialization 감사에서 부동소수점
snapshot을 JSON round-trip 전 hashing해 persisted JSON의 self-hash가 달라지는 결함을 발견했고,
canonical JSON round-trip 뒤 hash하도록 수정해 회귀 테스트를 추가했다. factor-engine,
market-data, API 전체 target과 fixed-stock focused 15/15, Web 167 unit/typecheck/lint/production build,
provider-free Playwright 4/4가 통과했다. collectors 전체에서 남은 6개 실패는 QA
`DATABASE_URL` 부재로 시작 전에 중단되는 기존 DB integration뿐이며 fixed-stock 경로 실패는 0이다.

**사용자 기능.** Owner는 `/stock-beta`에서 실제 30종목 순위 전체와 Top 5 카드를 보고, 조건,
수익률·변동성·낙폭 범위, 추세로 필터링하며 종목 상세에서 각 factor 값과 조건 선정 이유,
source/approval provenance를 확인할 수 있다. 최신 snapshot은 2026-08-28 기준이고 실제 분포는
Bullish 3 / Neutral 8 / Bearish 19다. Member에게는 내비게이션과 API가 모두 닫혀 있다. 이는
투자 추천이 아니라 가격·거래량 연구 화면이며, 빠른 베타 범위라 10년 PIT 개인종목 데이터나
corporate-action 조정은 후속 formal product로 남는다.

**운영 배포와 직접 QA.** source commit
`69ad55db478e16306c22bbe41affccc2907f8742`를 `origin/main`에 push하고 exact revision production
image 11개를 순차 빌드했다. root-only `0600` release manifest는 13 lines / 2,374 bytes,
`sha256:e49a7ee6a6539db68a4888b322f95e063445e21454aa9f82cc22ef3ba6ccc52c`이며 11개 image ID/OCI
revision을 독립 대조했다. immutable release를
`/opt/lagrange/releases/69ad55db478e16306c22bbe41affccc2907f8742`에 설치하고 `current`를 원자 전환했다.
production config, 기존 ETF owner-beta gate, DB role/migration/catalog sync, Raw/schema check,
stock artifact check와 Compose release가 모두 PASS했다. application container 8개는 exact
`69ad55d...`, healthy, restart 0, OOM false이고 최근 panic/fatal/OOM match는 0이다. credentialed
EOD freshness gate도 PASS했다.

공개 Funnel은 유지된 reverse-proxy `172.24.0.4`를 가리킨다. 실제 `:8443`에서 `/healthz` 200,
`/` 307 → `/login`, `/login` 303 → 승인된 Auth0, 무효 session의 새 equity-signals API 401
`SESSION_UNKNOWN`, 무효 session으로 `/stock-beta` 새로고침 시 307 → `/login`이며
`We could not load this workspace` 문구가 없음을 확인했다. `/api/v1/admin/live`는 계속 404다.
실제 Auth0 Owner credential/cookie를 추출하거나 가장하지 않았으므로 로그인 후 실화면의 마지막
사용자 수용 확인만 `USER_ACCEPTANCE_PENDING`이고, Paper/Live는 활성화하지 않았다.

**2026-08-30 재QA.** 배포 약 10시간 뒤 설치본 provider-free approval check와 actual artifact의
30 instruments × 261 sessions 완전 행렬, 7,830 bars, factor numeric/bounds, universe 30/30 매핑,
deterministic rank와 Top 5를 다시 검산해 모두 PASS했다. 공개 Funnel의 TLS 검증을 켠 상태에서
health 200, 목록·상세 두 화면의 만료 session 307 → `/login` 303 → Auth0, latest/detail/screen
세 API의 401 `SESSION_UNKNOWN`, Live 404를 확인했다. 실제 Chromium 두 경로에도 workspace 오류가
없었다. 첫 단독 Playwright 호출은 synthetic API를 기동하지 않아 화면 assertion 전에 4건 모두
`ECONNREFUSED`였고, 정식 QA wrapper로 mock과 Next를 함께 소유·기동해 전체 browser regression
48/48을 통과시켰다. Web unit 167/167와 typecheck도 PASS했고 lint는 기존 direct-cookie 경고 2건만
남았다. application container 8개는 계속 healthy/restart 0/OOM false, 12시간 severe/integrity
error 0이며 reverse-proxy access 24건 중 5xx 0, Funnel target `172.24.0.4`, EOD freshness gate가
모두 PASS했다. 실제 Auth0 Owner 로그인 후 시각적 수용 확인은 계속 `USER_ACCEPTANCE_PENDING`이다.

### 0.47 ETF11 10년 Raw 확장·v3 운영 배포와 직접 QA (2026-08-29)

**원인 판정.** `2020-01-31` 시작일은 KIS나 XKRX의 기술적 한계가 아니었다. 최초
fixed-universe v1 범위로 선택된 제품 스코프였고, 2026-08-24 소유자 결정은 이미 수집된
`2020-01-31..2026-08-19` 6.5년 v2를 먼저 owner beta로 출시하면서 설계 SC-02의 10년
목표를 명시적으로 deferred했다. 2026-08-29 소유자 지시가 그 수집 deferral을 해제했다.
과거 v2 artifact와 approval은 회귀·기존 작업 재생을 위해 그대로 보존한다.

**10년 가격 Raw 완료.** 새 승인 범위는 최근 완료 XKRX session 기준 정확히
`2016-08-29..2026-08-28`이다. XKRX calendar를 2,452 sessions로 재생성했고, KIS
daily-bars source batch `d746ef9f-7eed-5333-97db-cb064331bd06`을 새로 수집했다. ETF11
각 25 windows, payload 275개이고 source `batch.json`은
`sha256:1673cdc3f29ecd13cc5117ce15d1d2e26a22db4328fc8b49926608721a67d5e6`다.
정규화는 2,452 sessions 전부 성공했다. source payload는 7,827,445 bytes이고 새
normalized leaf는 4,904 files / 435,534,444 logical bytes다. transient unit
`lagrange-etf11-10y-raw-23a01b49.service`는 `Result=success`; ordinary
`research-worker`는 같은 컨테이너로 healthy 복구됐다.

이 price batch는 `response_continuation` 저장 필드가 추가되기 전 exact capture commit
`23a01b49114943f93b3c8b240843d360c7485e94`에서 생성돼 275개 marker key가 모두
미기록이다. 빈 marker를 사후 생성하지 않는다. 대신 그 capture contract와 당시 focused
tests가 모든 요청 continuation `None`, nonempty response header `M/N/F/unknown/whitespace`
및 body cursor의 Raw visibility를 fail-closed했음을 pin하고 evidence를
`UNRECORDED_CAPTURE_CONTRACT_REJECTED_NONEMPTY_V1`로 명시한다. 현재 collector의 신규
strict test는 빈 response marker `Some("")` 보존도 검증한다. 동일 범위 재수집을 시도한
transient unit `lagrange-etf11-10y-price-marker-0b04fee-v2.service`는 provider construction/
KIS 호출 전에 기존 immutable source 중복 방지 gate의 `KIS_RANGE_BATCH_CONFLICT`로
종료됐고 새 source batch는 0개다. ordinary worker는 healthy 복구됐으며 기존 Raw는
변경되지 않았다.

**10년 action Raw 완료.** 사후 verifier가 KSD pagination 종료를 독립 증명할 수 있도록
`RawEnvelope`/`FileEntry`에 backward-compatible `response_continuation` evidence를
추가했다. `batch.json`, append-only manifest, committed readback와 orphan recovery를
검증했고 `market-data` 전체(153 unit + 모든 integration), action CLI 3/3,
`OPS_STATIC`, `OPS_SELF_TEST`, release build가 통과했다. commit
`8c42a091cedd1031538cb9f3d97ccfeb3a17905c`는 `origin/main`에 push했다.

격리된 root-owned transient unit `lagrange-etf11-10y-action-8c42a09.service`로 fixed
ETF11 × 7 KSD classes를 순차 수집했다. unit은 exit 0/`Result=success`, worker pause와
동일 컨테이너 restore가 모두 PASS다. immutable batch는
`fbec8b5d-d87a-4d62-86fa-7af8ebce982b`, payload 77개/54,981 bytes,
`batch.json sha256:73a6c3e18b4cd90ea8aa2daa5a13a6c7572adc6ceed8cbe074e61bc6b5580cf2`,
manifest-line
`sha256:080d38142a6506f741114eb75a77a36c23c2554a0d39eba8843ff62bfb484550`다.
각 symbol은 정확히 7 classes이고 전부 page 1에서 request `tr_cont=""`, response
`response_continuation="E"`로 terminal이었다. endpoint/TR-ID/range/symbol/redaction/
hash/size metadata QA가 모두 통과했다. 본문을 출력하지 않은 집계는 dividend 157 rows가
모두 cash-only(`stk_divi_rate=0`), positive stock dividend와 다른 6 classes는 0 rows였고
숫자·음수·지급일 모순도 0건이었다.

**v3 Raw replay QA.** 별도 price/action verifier와 `network_mode:none`, Raw read-only,
no-secrets/no-DB/no-backend combined checker를 추가했다. 실제 production Raw readback은
price 275 files / 2,452 observed sessions / 26,972 bars,
`bars_sha256:20c750f0ca415073da37650ae2bb0c942a181b4c86f167defe95895e4499dcf2`;
action 77 files / cash-only 157 rows / normalized action 0,
`cash_rows_sha256:b22a5c9808a8a1a2c892aa3ff46d529672c909620a2c45c0e46d48d0538d17e8`로
통과했다. 두 입력은 `vendor_snapshot=true`, `strict_pit=false`, `PRICE_RETURN_ONLY`로
일치한다. 이는 Raw admission 증명이며 아직 artifact/approval/publication은 아니다.

**v3 artifact와 독립 승인 완료.** production Raw를 provider/network 없이 다시 읽어
deterministic candidate
`sha256:b0fb82f6a580f3def13a1e1e34bea68e30d95dc720306e7ee54b6c3199cf402d`와
artifact-manifest commitment
`sha256:53587f32ce67ae1a8488b9c00096465185d03e35b1b38a04f39ed5462da7f6b6`를
생성했다. 전용 artifact directory는 UID/GID `10001:10001`, mode `0700`, 파일은 `0600`이며
`bars.ndjson`은 7,672,914 bytes / 26,972 rows,
`sha256:23354c54708d7a458aadc4f2cb2fca77469969e91256b6d3b119101ebae98ffe`다.
Raw mount를 제거하고 존재하지 않는 Raw root를 준 `--check`도 같은 candidate/artifact pin으로
통과해 artifact-only readback임을 확인했다.

별도 canonical one-line v3 approval registry는
`sha256:5d3aa2b354d8c0c51d0d7d029e9fd3f92e0570fe074262bfc900829a5a2bb707`이며,
기존 v2 registry bytes/hash
`sha256:4111f51d945a48a7559b22863cc4ed2eae9c760d5ac9288e554aefe5575e3380`는
변경하지 않았다. 기본 resolver는 v3를 선택하고, queue worker는 persisted five-pin의
registry hash로 v2/v3를 정확히 고른다. unknown registry와 어느 하나라도 다른 pin/source/
policy/envelope 값은 artifact open 전에 또는 readback 비교에서 fail-closed한다. focused
approval 9/9, market-data lib 182/182, job-queue compute 2/2, network-none UID 10001 실제
production artifact approval-check가 11 instruments / 2,452 sessions / 26,972 bars로
통과했다.

**운영 배포 완료.** v3 registry와 dual v2/v3 resolver, persisted five-pin replay, v3 artifact
reader를 포함한 source commit `c958c6d277aa5baecdf40577ccc10bb63780a8ca`를
`origin/main`에 push했다. exact revision production image 11개를 빌드했고 root-only `0600`
release manifest는 13 lines / 2,374 bytes,
`sha256:69e404e2b2150a1d2b884db2ca1b8d2960e752689c6f6a006322bd78ee95e0eb`다. 최초 병렬
빌드는 호스트 OOM으로 Paseo daemon이 종료돼 완료 manifest 없이 image 3개만 남았으며,
running production release에는 영향을 주지 않았다. 재시도는 11개 서비스를 순차 빌드한 뒤
공식 manifest builder를 cache-only로 실행해 PASS했다.

릴리스를 `/opt/lagrange/releases/c958c6d277aa5baecdf40577ccc10bb63780a8ca`에
immutable 설치하고 `current`를 원자 전환했다. 설치본 networkless approval-check는 registry
`sha256:5d3aa2b354d8c0c51d0d7d029e9fd3f92e0570fe074262bfc900829a5a2bb707`,
ETF11 / 2,452 sessions / 26,972 bars를 다시 읽어 PASS했다. production config, owner-beta
release gate, DB role bootstrap/migration, strategy catalog sync, Raw/schema check, manifest image
ID/revision 검증과 Compose release가 모두 통과했다. API/Web/research/recommendation/candidate/
owner-beta/backtest application container 8개는 전부 `healthy`, exact `c958c6d...`, 최근
panic/fatal/OOM match 0이다. post-backfill health는 credentialed EOD
`2026-08-28T07:30:00Z`, age 60,642초로 PASS했다.

**현재 사용자 영향과 직접 QA.** 새로 생성하는 owner-beta 추천은 기본 v3 10년 artifact를
사용하고, 기존 v2 five-pin 작업은 v2 registry로 재생 가능하다. 공개 Funnel backend는 새
reverse-proxy IP `172.24.0.4`와 일치한다. `:8443`에서 `/healthz` 200, `/` 307 → `/login`,
`/login` 303 → 승인된 Auth0, 익명 session 및 supported-as-of API 401,
`/api/v1/admin/live` 404를 확인했다. 무효 session cookie로 `/strategies`를 새로고침하면
307 → `/login`이고 `We could not load this workspace` 문구는 없었다. 실제 Auth0 Owner
credential/cookie를 추출하거나 가장하지 않았으므로 로그인 후 새 추천 1회 생성의 브라우저
수용성만 `USER_ACCEPTANCE_PENDING`이다. 범위는 계속 `OWNER_ONLY`,
`vendor_snapshot=true`, `strict_pit=false`, `PRICE_RETURN_ONLY`, `UNREGISTERED`,
`NOT_PUBLISHED`이며 generic READY나 Paper/Live 승격은 아니다.

**2026-08-24 owner-beta execution seam.** The next immutable `research-worker`
image definition now includes historical price beta materialize/check and exposes
it only through the installed-current-release root-only wrapper
`scripts/ops/kis-historical-price-beta-artifact.sh`. It uses the V2 manifest's
exact research-worker image ID/revision, `network none`, UID/GID 10001, no
secrets/DB/provider environment, Raw read-only only for materialize, and the
dedicated artifact leaf read-write/read-only by operation. This closes the
runtime implementation seam only. The currently installed `66b2a8c` release has
not been rebuilt or switched, and this does not approve missing pins, Curated/DB
publication, READY, recommendation use, or live trading.

The separate root-only `--approval-check` mode invokes the compile-time embedded
checker with only the dedicated artifact leaf read-only; it does not chain from
`--check`, accept a registry path, or mount Raw/Curated. One independently
reviewed v2 approval record is now committed locally, but the installed immutable
`research-worker` still embeds the old empty registry. Real approval-check
execution remains pending until a new image/release is built and installed.

**2026-08-24 historical action-evidence execution.** 소유자가
`2020-01-31..2026-08-19`, whole-market, KSD 7개 class, pagination 포함 최대
70 GET의 읽기 전용 운영 수집을 명시적으로 승인했다. 실행은 continuation 없이 정확히
7 GET/7파일로 끝났고 immutable Raw batch
`552c811a-d338-4cd1-96bd-fcd61e641bcb`, manifest
`sha256:6692f7e5dc215ddce145e63e647344f8264724497ef0d6f6c441b06dedd4f0bd`를
커밋했다. 기존 Stage5 manifest
`sha256:6f1414852fd50ccf35c7604c63af70fedc83020fc71685d8db5c2a5c431cbdc4`와
함께 network-none/read-only verifier로 본문을 재인증했다.

whole-market 응답을 고정 ETF11 후보에 투영할 때 타 종목의 정상 행까지 거부하던 결함은,
일일 KIS 정규화기와 같은 원칙(문서화된 모든 필드를 먼저 검증한 뒤 universe 필터)으로
수정했다. Raw 응답이 nonempty였다는 사실도 별도 attestation으로 보존해 이를 거짓
zero-result로 표시하지 않는다. 그 뒤 검증은 ETF11 관련 `dividend` class에서 의도대로
`unsupported_action_dividend`로 차단됐다. KIS dividend 응답만으로는 현재 계약이 요구하는
canonical ex-date/announcement-time을 증명할 수 없으므로 값을 추측하지 않았다. 따라서
sealed artifact 생성, 승인 레지스트리 수정, Curated/DB/READY/추천 연결은 모두 미실행이며,
다음 게이트는 별도 검토된 dividend evidence/mapping 결정이다.

**2026-08-24 historical cash-dividend v2 decision and artifact.** 공식 KIS
workbook의 배당 sheet와 현재 공식 sample은 `dividend` 응답이 현금배당금/률뿐 아니라
`stk_divi_rate`, `stk_div_pay_dt`, `odd_pay_dt`를 함께 제공함을 확인했다. KRX는
주식배당을 주식수·기준가격 조정 사유로 명시한다. 이에 소유자가 위임한 권장안에 따라
기존 generic daily/Stage4B 경계는 그대로 모든 target dividend를 차단하고, 별도
`kis-historical-price-only-beta-v2`에만 다음의 좁은 정책을 확정했다.

- 공식 필드 전부를 universe filter 전에 검증한다. 음수·공백·malformed 비율과
  `stk_divi_rate=0`인데 stock/odd-lot 지급일이 있는 모순은 fail-closed다.
- 고정 ETF11이고 exact range 안의 `record_date`이며 `stk_divi_rate`가 정확한 수치 0인
  cash-only 행만 `PRICE_RETURN_ONLY`에서 제외한다. 현금 credit·재투자·total-return
  factor·추정 ex-date/PIT 시각은 만들지 않는다.
- 양수 stock dividend와 다른 non-bonus class는 계속 typed blocker다. 관측한 cash-only
  행은 zero-result가 아니라 treatment ID, 양수 row count, canonical row hash, source-file
  hash, KSD manifest pin, retrieval time commitment로 후보와 artifact 신원에 포함한다.

network-none/Raw-read-only 재인증 결과는 sessions 1,608, ETF11 bars 17,688,
bonus actions 0, ignored cash-only dividend 1로 성공했다. 그 row commitment는
`sha256:847315aa05b79b520230f82b504e8bf6cf4ecde2bc44e5e6376fd95ce674bc48`다.
전용 owner-only root에 v2 artifact를 원자적으로 생성하고 Raw 없이 read-only reader로
재검증했다. candidate pin은
`sha256:0877d42eab6626de5066c5d38d1c11959b7e2dac005a6c884eff0004c9eab050`, artifact
manifest pin은
`sha256:afd0735dc41e56a5c07403480d66de7baf89fc638d715d0e90507032fb42fc67`다.
상태는 계속 `UNREGISTERED`, `NOT_PUBLISHED`, `ready=false`이며 artifact 생성 과정은
자기 승인하지 않았다. 당시 다음 게이트였던 분리 검토는 2026-08-25에 완료되어 v2 approval
record가 로컬에 커밋됐다(§0.35). 다만 설치된 immutable image는 여전히 이전 empty registry를
embed하므로, 새 image/release build·install과 실제 approval-check가 다음 게이트다.

## 0. 2026-08-19 현재 운영 스냅샷

### 0.1 저장소와 실행 환경

- 운영 저장소는 `/data/workspace/lagrange`, 브랜치는 `main`, 기준 커밋은 `8da8527145505f7068499b6d703f8fada35d3e5f`다.
- `main`은 현재 `origin/main`보다 69개 커밋 앞서 있고 아직 push하지 않았다.
- 추적 파일은 깨끗하다. 공식 KIS 참고 문서 `docs/kis_openapi_entiredocs_20260818_030007.xlsx`만 의도적으로 untracked 상태이며 수정·삭제·커밋하지 않는다.
- Linux 서비스 계정/경로, PostgreSQL 역할과 migration 1~45, DB/KIS/Auth0/crypto secret, Tailscale TLS, 운영 이미지, immutable release, TLS 갱신 timer와 암호화 백업·복원 timer를 준비했다. 실제 secret 값은 이 문서나 Git에 기록하지 않는다.
- 확인 시점에 `lagrange-station-postgres-1`만 의도적으로 실행 중이며 31시간 동안 healthy다. API/Web/recommendation/backtest/Paper/reverse-proxy와 Live/order profile은 아직 기동하지 않았다.
- `/var/lib/lagrange/data`의 현재 실데이터 사용량은 약 411MiB다. Rust `target`, Docker image와 BuildKit cache는 운영 데이터 및 백업 범위가 아니다.

### 0.2 Stage5 KIS 과거 시세 상태

- immutable source Raw batch: `3d4f061f-8b8c-54f3-bb44-4d491b3ad256`
- Raw 파일 187개: 고정 ETF 11종목 × 17개 기간 창
- 정규화 결과: `2020-01-31`부터 `2026-08-19`까지 XKRX 거래일 1,608일, 매 거래일 정확히 11종목
- 승인 XKRX calendar artifact hash: `sha256:467f189584ceeeaa32858d3b3ae87b2cd1e93d049fb091ec623de050dc3bc6e9`
- provider-free recovery state는 `COMPLETED`이며 기존 Raw batch를 재사용했다. recovery 서비스는 `network_mode:none`, Raw read-only 범위, KIS secret/환경변수/DB/backend/egress 없음으로 격리된다.
- 이 데이터의 계약은 계속 `vendor_snapshot=true`, `strict_pit=false`, `ready=false`다. 아직 Production Curated, DB publication, recommendation/backtest/Paper five-pin에 연결하지 않는다.

### 0.3 출시 판정

현재는 운영 기반과 KIS 가격 수집·정규화까지 준비됐지만 **production READY 출시는 아니다**. KIS가 반환한 과거 가격은 수집 시점 vendor snapshot이며, 과거 시점의 종목 상태·기업행사 공개시각·정정/철회 계보를 단독으로 증명하지 못한다. 이 상태에서 five-pin을 만들거나 추천·백테스트·Paper에 연결하면 미래정보 참조 금지 원칙을 위반할 수 있으므로 fail-closed를 유지한다.

**KIS 권리 판정 갱신(2026-08-21).** 소유자가 이 시스템을 개인 단독으로
사용하며 승인된 KIS read-only 데이터의 조회·보존·가공에 필요한 권리가 있음을
확정했다. 다중 사용자 기능이 코드에 남아 있어도 실제 승인 범위는 소유자 1명뿐이며,
그 기능의 존재를 이유로 KIS entitlement를 다시 질문하거나 외부 blocker로 되돌리지
않는다. 결정문과 해시 고정 metadata는 ADR-0005 및
`configs/data-rights/kis.entitlement.json`에 기록했다. 이 결정은 데이터 권리만
해소한다. KIS credential은 소유자가 앞서 등록한 기존 App Key/App Secret을 보호된
secret 경로에서 재사용하며 새 키 등록·발급을 다시 요구하지 않는다. 남은 운영 단계는
기존 secret의 경로·권한 확인과 runtime copy, 실제 endpoint 검증, PIT 교차검증,
backfill, DatasetManifest/five-pin과 운영 배포다.

실거래는 별도 후속 프로젝트다. 계좌·잔고·주문·정정·취소·체결·주문 WebSocket과 Compose `live` profile은 계속 금지한다.

### 0.4 Stage6 공식 데이터 통합 초기 계획 — §0.6 이후 정정됨

사용 목적은 개인 내부용으로 진행한다. 데이터는 API에서 DB로 직접 넣지 않고 다음 경계를 지킨다.

`공식 소스 → immutable Raw → 교차검증/종목 식별 → 승인된 Curated → DB`

소스 역할은 다음처럼 고정한다.

- **KIS**: 고정 ETF 11종목의 주 가격·거래량 소스. 과거 데이터는 strict PIT가 아닌 수집 시점 vendor snapshot으로 표시한다.
- **KRX Open API**: `ETF 일별매매정보` 표면은 deferred 상태이며 KIS 가격의 교차검증·fallback 경로로 자동 선택하지 않는다. 두 번째 price API는 아래 2026-08-21 결정의 명시적 승인이 있어야 한다.
- **KIND**: 신규/추가/변경상장, 상호변경, 시장조치와 게시·정정 관계를 보강한다. 반드시 API일 필요는 없고 공식 Excel/다운로드도 immutable Raw로 수집할 수 있다.
- **OpenDART**: 기업공시 결정 정보, 최초 공시시각, 정정·철회 체인을 제공한다.
- **KSD/SEIBro**: 배당·증자·감자·합병/분할·권리 일정 등 기업행사 세부사항을 제공한다.
- 소스가 충돌하거나 공개시각·효력일·정정 계보가 부족하면 자동 추정하지 않고 Raw만 보존한 채 Curated/READY/pin을 차단한다.

초기 범위는 고정 ETF 11종목, 시작일 `2020-01-31`이다. KIS는 주 가격·거래량 소스이며, 두 번째 price API를 쓰려면 독립적인 cross-check 또는 fallback 목적·우선순위·failure behavior에 대한 별도 소유자 승인이 필요하다. record date·지급일·상장일·권리락일을 `available_at`으로 소급하지 않는다.

### 0.5 Stage6 초기 작업 계획 — 현재 상태는 §0.13~§0.14

아래 목록은 Stage6 구현 전의 historical baseline이다. 완료 여부와 정정된
source 역할은 §0.6~§0.14를 따른다.

1. **(문서화 완료 — 승인 대기, §0.6 참조)** KSD/SEIBro·KRX Open API·OpenDART·KIND의 ETF11 read-only endpoint/파일, 이용 조건, 필드, 페이징, 수정·철회 의미를 공식 문서로 고정한다.
2. KSD/OpenDART부터 fixture 기반 immutable Raw 어댑터를 구현한다. exact request/source metadata, `retrieved_at`, content hash, pagination 완전성을 검증하고 실제 key가 필요한 호출은 별도 운영 gate로 둔다.
3. KRX/KIND 근거로 ETF11 종목 identity와 유효구간을 구성하고 KIS 가격↔KRX 가격, KSD 이벤트↔KIND/OpenDART 공시를 교차검증한다.
4. 효력일·공개시각·정정 계보가 충족된 이벤트만 canonical Curated로 변환한다. 누락·충돌·애매한 기업행사는 typed blocker로 중단한다.
5. `2020-01-31` 이후 ETF11 pilot 백필을 수행해 Raw/lineage/hash/count와 strict PIT 가능 범위를 검수한다.
6. 승인된 DatasetManifest와 five-pin을 확정하고 DB publication 및 recommendation/backtest/Paper의 동일 exact pin 사용을 검증한다.
7. release scope를 적용하고 Auth0/TLS/API/Web/worker/reverse-proxy health, 재부팅, 백업 복원을 최종 확인한다.

실제 구현은 coordinator agent가 총괄하고 Sonnet 5 하위 에이전트가 조사·구현을 수행한다. 조사 결과는 파일로 직접 쓰지 않고 coordinator가 조립하며, 커밋은 coordinator만 수행한다. 모든 편집과 커밋은 `/data/workspace/lagrange`의 `main`에서만 수행하며, 단계별 검토와 검증을 통과한 뒤 다음 단계로 이동한다.

### 0.6 Stage6 Step 1 결과 — 공식 소스 계약 문서화 (2026-08-19)

Step 1을 문서 수준에서 완료했다. 구현·어댑터·신규 API 호출·계정 등록·key 발급·allowlist 변경·DB 변경은 **하나도 수행하지 않았다**. 산출물은 두 개다.

- `docs/decisions/0004-stage6-official-source-contracts.md` — 결정 기록 (Status: Proposed, 운영자 승인 대기)
- `docs/runbooks/stage6-source-contracts.md` — 소스별 증거·인용·gap·운영자 검증 체크리스트 15항목

조사 방법은 공개 문서 페이지 조회로 한정했다. 계정 등록·key 발급·인증 호출·data endpoint 호출·form 제출·로그인은 전부 하지 않았고, 모든 주장에 fetch URL을 붙였으며 확인하지 못한 것은 추론 대신 typed gap으로 남겼다. 결정을 좌우하는 8개 주장은 별도 적대적 검증 패스로 재확인했다.

**§0.4의 전제 3건이 공식 문서와 어긋나므로 정정한다.**

1. **KRX Open API는 상장 효력일·시장조치의 API 기준이 될 수 없다.** 서비스 카탈로그는 7개 분류 31개 항목의 단일 표이며, 상장·상장폐지·상장변경·관리종목·매매거래정지 endpoint가 없고 ETF용 `종목기본정보`도 없다(`종목기본정보`는 유가증권/코스닥/코넥스 주식만). `ETF 일별매매정보`는 `2010-01-04`부터 존재한다. 해당 범주는 `data.krx.co.kr` 이슈통계와 KIND의 공식 다운로드로만 얻을 수 있다.
2. **OpenDART는 최초 공시 *시각*을 제공하지 않는다.** 공시검색 API 응답 15개 필드 중 `rcept_dt`는 `공시 접수일자(YYYYMMDD)`이며 시각 필드가 스키마 어디에도 없다. 정정→원공시를 잇는 구조화 필드도 없고 `rm` 필드의 `정`/`철` 자문 코드만 있다. 배당 *결정* 이벤트 API는 존재하지 않는다(DS002의 `배당에 관한 사항`은 정기보고서의 실현 금액 요약이다).
3. **KSD 직접 연결은 KIS `ksdinfo`에 대한 독립 교차검증이 아니다.** 둘 다 KSD 원천이므로 비교는 중계 충실도 검증이다. KIS 가격↔KRX 가격도 동일하게 KRX 원천이므로 독립 관측이 아니다.

**정정된 가용시점 원칙.** 어떤 공식 소스도 sub-day 공표시각을 문서화하지 않으므로 Stage6는 **일 단위**로 설계한다. 이는 상한이며 추정이 아니다 — 확인된 시각 소스가 나오면 `available_at`을 좁힐 수만 있고 넓힐 수는 없다. `금융위원회_KRX상장종목정보`가 명문화한 "기준일자 익영업일 13시 이후 갱신"은 **서비스 갱신 주기**이지 레코드별 knowledge-time이 아니므로, 이 근거로 admit된 데이터는 `strict_pit`이 아니라 `documented_cadence`로 표시한다. 기업행사는 KSD가 *무엇을*(일정·팩터), 공시 소스가 *언제 알 수 있었는지*를 제공하는 결합으로만 구성하고, 공시 근거 가용일이 없는 이벤트는 Raw에만 남긴다.

**권리 관계는 기록하되 결론내지 않는다.** KRX Open API 약관(2025-12-26 시행)은 비상업적 목적 한정(제6조②), 제3자 제공 금지(제11조②), 키당 1일 10,000회(제8조④)이며, **제11조③은 이용계약 종료 후 이미 제공받은 정보의 이용을 금지**해 immutable Raw 영구보존과 충돌한다. 같은 KRX 원천의 공공데이터포털 금융위 미러는 `이용허락범위: 제한 없음`, 무료이므로 해당 범주에서는 미러를 우선한다. KSD 계열 포털 데이터셋은 KOGL 제2유형(출처표시·상업적 이용금지)이다. 해석과 `entitlement_reference` 확정은 운영자 결정 사항이다.

Stage5 계약 flag는 그대로 `vendor_snapshot=true`, `strict_pit=false`, `ready=false`다. Curated/DB publication/five-pin/추천·백테스트·Paper 연결은 계속 `BLOCKED`다.

**Step 2 착수 — OpenDART fixture 어댑터 (2026-08-19).** 승인된 OpenDART 코어에 대해 Raw-only 어댑터를 구현했다. `ResponseKind`에 `DisclosureIndex`/`DisclosureEntityMaster`/`DisclosureEntityProfile`을 추가했고(`5309ffa`), 이들은 `EOD`/`CANDIDATE`/`CANDIDATE_MASTER`/`ALL_RESPONSE_KINDS` 어디에도 포함되지 않으며 `validate::validate_response`가 명시적으로 거부한다 — `CandidateMaster` 선례와 동일하게 Raw-only 증거를 기존 파이프라인에서 격리한다. 어댑터(`cc268d5`)는 reader trait + fixture 구조로, **HTTP 클라이언트와 네트워크 I/O가 존재하지 않고 의존성 추가도 없다.** live reader는 credential reference 없이 생성 불가한 stub이며 항상 fail-closed다. key는 query parameter이므로 `RequestMetadata` 생성 지점 단 한 곳에서 리댁션하고, sentinel key가 stored bytes·`batch.json`·manifest에 도달하지 않음을 테스트로 증명한다. 페이지네이션은 10페이지 상한, `total_count`/`total_page` 불변, 동일 bytes 거부, `013`은 batch를 만들지 않는 typed empty다. `corpCode.xml`은 ZIP magic 검사 후 바이트 그대로 저장하며 압축을 풀거나 파싱하지 않는다. 게이트는 fmt/clippy `-D warnings` clean, `cargo test -p market-data` 315 passed. **key가 발급되지 않았으므로 실제 요청은 한 건도 발생하지 않았다.**

전체 워크스페이스 실패 21건은 §0.9에서 진단·해소했다. 당시 기록: `cargo test --workspace --no-fail-fast` 1,692 passed / 21 failed, 실패 3개 타깃(`collectors research_worker` 6, `job-queue paper_preview` 3, `job-queue recommendation_compute` 12). 변경 이전 커밋 `603f9c7`에서 동일 재현되어 Stage6와 무관함을 확인했다.

### 0.7 Stage6 D4 판정 — OpenDART는 ETF11을 커버하지 않는다 (2026-08-20)

소유자가 OpenDART key를 제공해 live 경로를 승인했고, **`GET /api/corpCode.xml` 단 1회**를 호출했다. 결과는 결정적이다.

- 응답은 3,596,991바이트 ZIP, 내부 `CORPCODE.xml`은 28,585,431바이트, 엔트리 118,714개, 그중 `stock_code`가 비어 있지 않은 것은 3,984개다.
- **ETF11 종목코드 11개 중 `stock_code`로 등장하는 것은 0개다.**
- 같은 파일의 대조군 `005930`·`000660`·`035420`는 모두 확인되므로 방법론 실패가 아니라 실제 부재다.
- `자산운용`을 포함하는 법인은 458개 존재하지만 **전부 `stock_code`가 없다** — 공시 제출인은 운용사이고 ETF 자체는 공시 대상 법인이 아니다. `KODEX`·`상장지수`는 0건이다.

따라서 **`list.json`과 `company.json`은 `corp_code` 기반이므로 ETF11에 쓸 수 없다.** ADR-0004 D4가 확정됐고, 그 시점에는 ETF11의 공시일 근거로 **KIND만 남아** 게시 시각 granularity와 정정 연계 gap이 critical path로 올라왔다. 게시 시각은 바로 다음 §0.8에서 분 단위로 해소됐고, 정정 체인 추적은 §0.14의 다음 작업으로 남는다. `corpCode.xml` 자체는 이 부재의 증거로, 그리고 발행사가 공시 대상인 개별주식 범위에서는 identity join으로 계속 가치가 있다.

**live 경로 차단 — rustls 비호환 (ADR-0004 D10).** `opendart.fss.or.kr`은 TLS 1.2만 지원하고 순방향 비밀성이 없는 static RSA 암호군(`AES128-GCM-SHA256`)을 선택하며, ECDHE로 제한하면 handshake failure로 거부한다. rustls는 순방향 비밀성 없는 키교환을 구현하지 않으므로, 워크스페이스의 단일 TLS 스택 정책 아래서 in-process 전송 계층은 이 호스트에 도달할 수 없다. 인증서 체인 자체는 정상(GlobalSign Root CA - R3, SAN에 `opendart.fss.or.kr` 포함)이므로 신뢰 문제가 아니라 암호군 비호환이다. 위 `corpCode.xml` 취득은 그래서 **진단 목적의 외부 도구 조회**였고 immutable Raw 배치를 만들지 않았다. 두 번째 TLS 스택 도입은 명시된 단일 스택 규칙을 바꾸는 결정이라 소유자 판단으로 남긴다. D4 결과 때문에 이 표면의 ETF11 용도가 사라졌으므로 차단의 실질 비용은 거의 없다.

### 0.8 KIND 분 단위 공시시각 확인과 결정 3건 확정 (2026-08-20)

D4로 KIND가 ETF11 공시일의 유일한 근거가 된 뒤, 그 KIND가 시각을 제공하는지가 하류 전체의 critical path였다. **제공한다 — 분 단위다.**

KIND 검색은 순수 HTTP로 구동할 수 없다. 검색 타깃(`method=searchDetailsSub`, `forward=details_sub`)은 찾을 수 있지만 POST가 세션 쿠키를 붙여도 거부된다 — 엔드포인트가 페이지 JavaScript가 만드는 상태를 요구한다. 파라미터를 추측해 재구성하는 것은 이 프로젝트가 금지로 규정한 probing이므로, **사이트 자체의 `fnSearch()` 컨트롤을 브라우저 엔진에서 호출**해 확인했다(Playwright + headless Chromium, 저장소 밖 `~/tools/kind-probe`). export 다운로드나 데이터 수집 없이 렌더된 테이블 구조만 읽었고, 페이지 로드는 소량이다.

공시 목록 헤더는 `번호 | 시간 | 회사명 | 공시제목 | 제출인 | 차트/주가`이고 `시간`이 공시별로 `YYYY-MM-DD HH:MM`을 담는다. 부수 관측이 아니라 사용 가능한 값임을 3가지로 검증했다.

- **한 페이지 안에서 값이 다르다** (`2020-03-31 16:11`과 `16:09`) → 상수나 렌더 아티팩트가 아닌 레코드별 값
- **과거에도 존재한다** — 2020-03-31 창에서 15/15 행이 시각을 보유. 범위 시작 `2020-01-31`을 넘어선다
- **날짜 범위가 실제로 도달한다** — 입력 수락에 그치지 않고 2020년 행을 반환한다

따라서 **ADR-0004 D1이 KIND 출처 공시에 대해 분 단위로 조여진다.** D1이 "확인된 시각 소스는 좁힐 수만 있다"고 명시한 그 경우다. 변하지 않는 것: 기준일·지급일·상장일·권리락일 소급 금지, 피드 데이터는 여전히 `documented_cadence`. 남은 부정확성 2건은 가정으로 덮지 않고 기록했다 — **표시 시각의 timezone이 페이지에 명시되지 않았고**, 정정 버전은 날짜 단위로만 열거된다.

체크리스트 11번은 부분 해결이다. 공시 뷰어의 `mainDoc` select가 정정 체인 전체를 순서대로 노출한다(원본 `2025.11.05` → `11.14` → `11.25` → `12.04` → `12.17` → `2026.01.22`). 다만 시각이 없고 `관련공시` 참조도 없으며 `orgDiscls`는 샘플 문서에서 비어 있었다. 12번은 해결됐다.

**정정 사항.** `069500` 검색이 "KODEX 200"을 반환한 것을 ETF11 확인으로 오독한 초기 판독이 있었다. 실제로는 `searchCorpName`도 hidden `repIsuSrtCd`도 필터가 걸리지 않고 미필터 목록의 첫 행이 반환된 것이다(`102110`·`114260`·`132030` 모두 동일 결과가 증거). **ETF는 클래스로 커버되지만 종목 단위 확인은 미해결**이며 체크리스트 17번으로 남겼다.

**확정된 결정 3건 (2026-08-20).**

1. **TLS — 그대로 둔다** (ADR-0004 D10, option 3). 두 번째 TLS 백엔드를 도입하지 않으므로 단일 TLS 스택 규칙이 유지된다. OpenDART는 ETF11에 대해 documentation-only다. `opendart-client`·게이트 CLI·어댑터 계약은 fixture 검증 상태로 트리에 남기며 운영에서 도달 불가다 — 유지 비용이 없고, 발행사가 공시 대상인 개별주식 범위가 열리면 바로 쓸 수 있다.
2. **entitlement reference 확정** — `opendart:tou-art16-art23:personal-internal:2026-08-20`. 소유자가 개인 내부용으로 기록했다. KOGL 제2유형과 KRX 제11조③ 제약 사실 자체는 기록으로 유지한다.
3. **KIND 접근 방식 — 로컬 필터** (ADR-0004 D11). 사이트 팝업 상태를 재현하지 않고, ETF 전용 목록을 날짜 범위로 받아 `종목명`으로 로컬 필터한다. D6는 불변이므로 **KIND 대량·정기 수집은 계속 운영자 주도**이고 여기서 승인된 바 없다. 확정된 것은 수집이 승인될 때 쓸 *메커니즘*과, 항목 10·11·12를 답한 소량 브라우저 진단의 허용이다.

### 0.9 기존 실패 21건 진단과 해소 (2026-08-20)

Stage6와 무관한 별건이지만 저장소 자체 품질 기준(전체 스위트 통과)을 깨고 있었다. **원인은 3개이고 그중 둘이 같은 커밋에서 나왔다.**

커밋 `f815f63`("attest cumulative KIS datasets end to end", 2026-08-19)이 프로덕션을 두 곳에서 바꾸면서 대응 테스트 fixture를 갱신하지 않았다. `f815f63`은 `603f9c7`의 조상이므로 Stage6 이전 결함이 맞다.

1. **`job-queue paper_preview` 3건 — stale fixture, 수정 완료(`b18c982`).** `CurateStore::new(root)`는 root를 그대로 보관하고 `curated_dir()`가 `curated`를 붙인다. `f815f63`이 `load_recommendation_closes`·`attest_preview_dataset`을 bare root를 넘기도록 바꿨는데 테스트의 `write_preview_bars`가 계속 `root.join("curated")`를 넘겨서, fixture는 `root/curated/curated/...`에 쓰이고 프로덕션은 `root/curated/...`를 읽었다. `MissingPrice { instrument_id: "069500.KRX" }`는 실제 부재였다. 테스트 2줄 수정, 프로덕션·어서션 무변경.
2. **`job-queue recommendation_compute` 12건 — 환경 + stale fixture, 수정 완료(`fb6d12e`).** 먼저 Phase-0 fixture 생성기가 `pyarrow` 없는 python으로 죽어 12건이 났다. 저장소 안 `nt/.venv`(pyarrow 25.0.0)를 `PYTHON=`으로 지정하면 **12건이 8건으로 바뀌며 전부 다른 오류**가 된다 — `manifest has no exact curated artifact references`. 즉 pyarrow는 해결책이 아니라 더 깊은 결함을 가리고 있었다. 실제 원인은 테스트가 `artifacts: Vec::new()`로 manifest를 만든 것이다. fixture가 자기가 쓴 curated 파일을 실제 크기·SHA-256·스키마로 열거하도록 고쳤다. 해시는 하드코딩하지 않고 디스크에서 유도한다 — attestation의 존재 의미가 manifest가 실제와 일치하는 것이기 때문이다.
3. **`collectors research_worker` 6건 — 환경, 미해결.** `DATABASE_URL`이 없고 `127.0.0.1:55432`에 아무것도 없으며 docker 소켓 권한이 없다. 이 테스트들은 워크스페이스 다수가 쓰는 `ScratchDb::create() -> Option` 조용한 skip 관례를 따르지 않고 `.expect()`로 패닉한다. **QA PostgreSQL 제공이 필요하고 코드 변경 사항이 아니다.**

**커버리지 함정 2건을 함께 잡았다.** 수정 과정에서 두 테스트가 *엉뚱한 이유로* 통과하게 됐다. `semantically_invalid_parquet_value_is_integrity`는 크기·해시 불일치가 attestation 층에서 `Integrity`를 만족시켜 의미 검사에 도달하지 못했다 — 손상 파일이 여전히 유효 parquet이고 스키마가 그대로이므로 재attest해서 리더 경로를 복원하고, **오류가 attestation 계열이 아님을 어서션으로 고정**했다(향후 short-circuit이 다시 테스트를 공허하게 만들 수 없게). `malformed_parquet_is_integrity_not_a_retryable_store_error`는 임의 바이트가 크기·해시·스키마를 모두 실패하므로 `f815f63` 이후 리더 도달이 원리적으로 불가하다 — `Integrity`는 여전히 옳은 결과이고 더 이른 실패가 의도된 계약이므로, **리더 경로를 더 이상 커버하지 않는다는 사실을 주석으로 남겼다.**

**결과: 1,692 passed / 21 failed → 1,751 passed / 6 failed.** 남은 6건은 전부 `research_worker`의 DB 환경 의존이다. 어떤 테스트도 약화·삭제·`#[ignore]` 처리하지 않았고 프로덕션 코드는 변경하지 않았다.

**남긴 지뢰 1건.** `paper_valuation.rs:362`와 `paper_execution.rs:683`은 `dataset_root.join("curated")`를 쓰고 대응 테스트 fixture도 double-join이라 읽기·쓰기가 자체 정합이므로 현재 실패하지 않는다. 그러나 한 크레이트에 `CurateStore` 관례가 두 개 공존하는 상태다. DB 없이 검증할 수 없어 손대지 않았다. 또한 `ScratchDb::create()`의 조용한 skip 때문에 이 호스트의 "1,751 passed"는 실제 커버리지를 과대표시한다.

### 0.10 KIND 수집 파이프라인 완성과 Stage6 첫 Raw 배치 (2026-08-20)

소유자가 브라우저 구동 KIND 수집을 승인해(ADR-0004 D11) 파이프라인을 완성하고 **Stage6의 첫 immutable Raw 배치를 실제로 생성했다.**

**구조**는 두 단계로 나눴다. 캡처 단계는 필연적으로 브라우저이므로 신뢰하지 않는다 — `data-pipelines/kind-capture/`(Node/Playwright)가 사이트 자체 `fnSearch()`·`fnPageGo()`를 구동해 응답 바이트와 상호작용 기록만 staging에 쓰고, Rust ingest 경로가 **디스크 바이트에서 해시를 재계산**한다. `CapturedPage`에 해시 필드가 아예 없어 캡처 단계가 해시를 주장할 코드 경로가 없다. `kind-capture`는 **npm workspaces 멤버가 아니므로**(root는 `apps/*`만 나열) root install이 Playwright와 브라우저를 dev/CI로 끌어오지 않는다.

**라이브 실행으로 확정한 사실.** 페이지네이션은 페이지 자체 `fnPageGo`이고, **마지막 페이지를 넘기면 KIND가 `pageIndex`를 clamp해 최종 페이지를 반복 반환한다.** 첫 버전이 이 반복을 9개 잡았으므로 종료 조건을 "이전 응답과 바이트 동일"로 고쳐 40 → 정확히 32페이지가 됐다(해석 없는 순수 바이트 비교, ingest 쪽 중복 거부와 같은 기준). `2020-02-03..2020-02-07` 창에서 공시 473건 = 31페이지×15 + 마지막 8행이다. 하루 약 95건이므로 **약 6일이면 40페이지 상한**이라, 백필은 5일 단위 창을 권고한다.

**바이트 안정성이 세션을 넘어 확인됐다** — 독립 실행 2회에서 32/32 페이지 바이트 동일. 재캡처를 이전 배치와 대조할 수 있다.

**첫 배치**: `9dfacd13-1f07-4b5f-8004-cf6b11c1518b`, `provider=kind-disclosure/market=kr`, 32파일, manifest 1행, `ResponseKind::DisclosureIndex`, endpoint `kind.disclosure.etf.list.v1`, entitlement `kind:krx-legal-notice:personal-internal:2026-08-20`. 검증: 저장 파일 32개가 staging 바이트와 전부 동일, page-0001의 재계산 해시가 캡처 시점에 독립 관측한 값과 일치, manifest의 header는 빈 목록, credential 형태 문자열 검색 0건. Raw 루트는 저장소의 `data/`(gitignore 대상)이며 **운영 루트가 아니다** — sudo 제약 때문이고 운영 이관은 별도 판단 사항이다.

**증거 보존.** 이 배치를 만든 staging을 저장소 밖 `~/lagrange-evidence/kind-staging-20260820/`(읽기 전용)에 보존했다. rollup `sha256:38aa2172f7e19a84de56f31410f47ff20d3843cc63edcd30c4b40a8f2e12ab87`(`capture.json` + 32 페이지의 해시 목록을 다시 해시한 값)로 캡처 전체를 한 줄로 고정하며, 보존본 32개가 커밋된 배치와 바이트 동일함을 확인했다. 결함이 있던 40페이지 시행분은 혼동을 막기 위해 삭제했다.

**배치 날짜 의미에 주의.** manifest row의 `date`는 **취득일**(`2026-08-19`)이고 데이터가 덮는 기간(`2020-02-03..2020-02-07`)이 아니다. 커버리지 구간은 기록된 form field(`fromDate`/`toDate`)에만 존재하며 일급 필드가 아니다. 즉 배치를 날짜로 열거하는 하류 단계는 취득일을 보게 된다 — Raw delivery 날짜로는 올바르지만, 백필 시 2020년 데이터 배치들이 모두 취득일을 갖는다는 뜻이므로 정규화 단계에서 커버리지를 명시적으로 다뤄야 한다.

**아직 하지 않은 것**: 정규화·Curated 승격·DB publication·five-pin. Raw는 필터 없이 공식 응답 전체를 보존하며, `종목명` 선택은 되돌릴 수 있는 정규화 단계의 일이다(D11).

### 0.11 KIND 정규화와 현재 상태 (2026-08-20)

**정규화가 실데이터로 동작한다.** `crates/market-data/src/kind_normalize.rs`가 KIND Raw 배치를 공시별 observation으로 파싱하고, `provider=kind-disclosure-normalized` 스코프에 원본 배치에서 결정론적으로 유도한 배치 id로 기록한다. 실측: Raw `9dfacd13-1f07-4b5f-8004-cf6b11c1518b`(32페이지) → 정규화 `576fa1b2-5ebb-5e0e-9a15-0ab35ca2287a`, **473 observations**, seq 473→1 누락 0.

**파서 계약은 아티팩트에서 나왔고, 그 구분이 재작성 비용을 치렀다.** 첫 버전은 표 헤더를 `<th>`에서 읽어 fixture 11개를 통과한 뒤 실제 첫 페이지에서 즉시 실패했다. 저장된 바이트에는 `<th>`가 없다 — 헤더 행이 비어 있고 컬럼명은 클라이언트 스크립트가 주입하므로, 앞서 관찰한 헤더는 브라우저 DOM에만 있었다. fixture가 렌더된 페이지를 흉내내고 코드가 그 fixture에 맞춰진 것이다. 계약을 `<table summary>` 속성으로 옮기고 fixture를 실제 마크업으로 재작성했다. **테스트 통과가 현실을 증명하지 않으며, 실배치 실행 전까지 완료가 아니다.**

**버려지던 식별자 두 개를 살렸다.** 각 행이 `openDisclsViewer('...')`로 **공시 접수번호(14자리)** 를 담는다 — **정정 체인으로 가는 조인 키**이며 D5 요구사항이자 체크리스트 11번의 대상이다. KIND 내부 종목 키도 보존하되 KRX 코드로 오인되지 않게 타입명·doc으로 못 박았다. **접수번호에서 날짜를 파생하지 않는다** — 구조가 문서화되지 않았으므로 파생하면 PIT 증거 조작이며 OpenDART `rcept_no`와 동일 규칙이다.

**timezone은 아는 것만 주장한다.** 지역 시각 원본을 그대로 보존하고 instant는 `Asia/Seoul` 가정을 명시적으로 기록한 채 유도한다(`2020-02-07 14:46` → `2020-02-07T05:46:00Z`, `AssumedAsiaSeoul`). 가정이 붙지 않은 instant를 낼 경로가 없어 확인 시 이력을 다시 쓰지 않고 유도만 고칠 수 있다.

**instrument identity는 차단이고 근거가 강해졌다.** 저장된 바이트에 6자리 KRX 코드가 없다(KIND 내부 키만). `seed_universe` 이름은 placeholder이고 universe 설정은 이름을 KRX에서 해석한다고 적어두며 **KRX는 DEFERRED**다. 실배치 202개 이름 중 `KODEX 200`·`KODEX 200ESG`·`KODEX 200TR`·`KODEX 200가치저변동`·`KODEX 200선물인버스2X`가 함께 있어 **접두어가 겹치므로 이름 매칭이 구조적으로 모호**하다. `InstrumentIdentity::Unresolved { reason }`가 유일한 변형이고 이유를 데이터로 담는다.

파싱은 모든 규칙에서 fail-closed다 — summary 불일치, 셀 개수, 시각 파싱, 빈 종목명·제목, 비정수 `번호`, 배치 전체의 `번호` 누락, 두 식별자 결측·형식오류, 행 0개 — 하나라도 실패하면 아무것도 쓰지 않는다.

### 0.12 2026-08-20 종료 시점 상태 — remediation 이전 스냅샷

- 커밋 30건(`99fb8e9`~`1f592a9`). **`main`에서 직접 작업했고 다른 브랜치에 이 커밋들이 없다.** `origin/main` 대비 **99 ahead / 0 behind**(분기 없음)이며 **push하지 않았다** — 이전 69개 커밋의 미push 상태도 그대로다.
- 당시 게이트: fmt·clippy `-D warnings` clean, `market-data` **347 통과**. 워크스페이스 **1,751 통과 / 6 실패**이고 남은 6건은 `research_worker`의 QA PostgreSQL 환경 의존이다(코드 결함 아님). 이 결과는 아래 remediation closure gate의 현재 상태를 뜻하지 않는다.
- 승인 범위: OpenDART 코어(documentation-only, D10으로 live 차단), KIND 브라우저 구동 수집. KRX 미러 vs 원본, KSD 포함 여부는 계속 DEFERRED.
- 다음에 승인 없이 가능한 것: **정정 체인 추적**(접수번호 조인 키 확보). 소유자 결정 필요: identity 해석(KRX), 백필 요청 예산, KSD. 환경 필요: QA PostgreSQL, push 여부.

### 0.13 Stage6 disclosure review 보완 완료 상태 (2026-08-20)

`f78d033`의 Stage6 disclosure review에 대한 코드·문서 보완을 반영했다.
이는 fixture 기반 및 로컬 검증이며, 이 보완 작업에서 live provider를 호출하지
않았다. 기존의 OpenDART ETF11 비식별 결론, KIS read-only 안전 경계, 권리·
entitlement의 미해결 공백은 변경하지 않는다.

| 항목 | 해소 내용 | 상태 |
|---|---|---|
| F1 | KIND `capture.json`에 필수 `termination` 4종을 기록한다. `clamped_duplicate`만 clean이고, 각 페이지는 두 bounded wait와 그 사이 한 번의 동일 control 재호출을 거친다. configured max(최대 40) 뒤 extra probe의 identical response만 clean이며 distinct response는 incomplete다. 실제 response는 exact HTTPS host/path와 decoded `method`/`forward`/date/page contract로 발행된 페이지에 귀속하고, 늦은 중복의 bytes/ordered fields가 다르거나 body task가 bounded wait 안에 끝나지 않으면 fail-closed한다. `kind-raw`와 `market-data`는 incomplete/missing/unknown termination을 Raw commit 전에 거부한다. termination 없는 옛 staging은 recapture한다. | 해소 |
| F2 | 첫 `<tr>`이 cell 없는 placeholder인지 raw opening `<td>`/`<th>` 기준으로 검사한다. placeholder 누락·정상/미종결 cell 모두 typed whole-batch failure이며 Raw HTML은 error에 담지 않는다. | 해소 |
| F3 | KIND Raw integrity test는 zip 전에 collection cardinality를 고정한다. credential-like field-name test는 각 이름의 exact typed rejection과 zero-write를 검증하며 value redaction 증거로 주장하지 않는다. | 해소 |
| F4 | Paper preview missing-close fixture의 bars deletion root를 writer와 같은 dataset root로 고치고, DB 없는 path regression test를 추가했다. 기존 manifest double-join 관례는 건드리지 않았다. | 코드·비DB 검증 해소; QA DB gate는 아래 환경 차단 |
| F5 | untrusted KIND staging에서 symlink·non-regular file·oversize page를 typed failure로 거부하고 page read를 1 MiB로 제한했다. | 해소 |
| F6 | OpenDART `list.json`의 response `page_no`를 requested page와 비교해 mismatch를 manifest 전에 fail-closed한다. 기존 duplicate-byte guard도 유지한다. | 해소 |
| F7 | OpenDART `--plan`은 실제 renderer가 만드는 text를 검사하며, query parameter value가 출력되지 않음을 sentinel으로 검증한다. | 해소 |
| F8 | arbitrary malformed Parquet bytes는 reader가 아니라 artifact attestation에서 Integrity가 되는 실제 도달 계약에 맞게 test명·assertion을 정렬했다. | 해소 |
| low: transport | connect/timeout/other send failure를 구분하되 원 `reqwest` error는 formatting·저장을 하지 않는 typed coarse classification으로 유지했다. | 해소 |
| low: credential | credential file의 앞뒤 whitespace를 canonicalize하고 empty-after-trim을 거부한다. | 해소 |
| low: OpenDART Debug | `OpenDartRead: Debug`와 맞지 않던 stale comment를 바로잡았고 reader details는 계속 출력하지 않는다. | 해소 |
| low: KIND provenance | `form_fields`를 duplicate name과 순서를 보존하는 ordered URL-decoded pairs로 명시하고 encoded POST body byte fidelity 주장을 제거했다. | 해소 |

**현재 검증.** Node capture logic **20 passed**; collectors `kind-raw`
**31 passed**, `opendart-raw` **10 passed**; market-data KIND normalization
**17 passed**, KIND Raw **14 passed**, OpenDART Raw **24 passed**;
opendart-client **32 passed**; F4의 DB 없는 deletion-path regression test가
passed했다. `pyarrow==25`가 pin된 환경에서 F8 malformed/semantic Parquet 두
focused test와 `recommendation_compute` 전체 **16 passed**, locked child 환경의
`recommendation_child` **17 passed**도 확인했다.
workspace `cargo fmt --check`, all-target/all-feature clippy `-D warnings`,
`git diff --check`가 모두 clean이고, `market-data` 전체 suite도 passed했다.

**아직 green으로 주장하지 않는 항목.** full workspace suite를 실행했으며,
대부분의 target은 passed했지만 QA PostgreSQL 의존 target이 남았다. collectors
`research_worker`는 62 passed / 6 failed이고 여섯 실패 모두
`DATABASE_URL` unset 및 Docker socket permission denied로 QA PostgreSQL을
준비할 수 없어 **BLOCKED_ENV**다. 따라서 F4의 DB 없는 regression과
`paper_preview` 전체 22 passed는 확인했어도, DB-gated preview-worker 경로는
early return되어 실제 QA DB 증거가 아니다. Python 환경은 `uv 0.12.1`, Python
3.12.13에서 `uv sync --project nt --locked`로 복구했고 `pyarrow==25.0.0`을
포함한 locked 의존성을 사용해 `recommendation_compute` 16/16과
`recommendation_child` 17/17을 통과했다. 이 호스트에는 PostgreSQL 실행 파일과
활성 service가 없고, `/var/run/docker.sock`은 root:docker `0660`인데 현재 사용자가
docker group이 아니어서 접근이 거부된다. 권한을 우회하지 않았으므로 QA DB gate는
계속 **BLOCKED_ENV**다. QA PostgreSQL을 갖춘 full workspace 재실행 전에는 전체
green으로 기록하지 않는다.

**2026-08-19 당시의 부분 승인 기록.** 소유자가 OpenDART 코어(`list.json`/`list.xml`, `corpCode.xml`, `company.json`)를 fixture 기반 Raw 어댑터 작업 범위로 승인했다. 나머지 allowlist 행, 모든 계정 등록, 라이선스 해석은 계속 보류였다. 당시에는 어떤 소스에도 key가 발급되지 않아 실제 요청이 없었다. 이후의 key·단일 live `corpCode.xml` 관측과 ETF11 결론은 §0.7 및 ADR-0004 D4를 따른다. KRX 미러 vs 원본 선택, KSD 포함 여부, KOGL 제2유형·KRX 제11조③ `entitlement_reference`의 미결정 기록은 유지한다.

### 0.14 Remediation 이후 현재 worktree와 다음 작업 (2026-08-21)

Remediation commit `90ac83d` and correction commit `460c942` were pushed on
`origin/unspecified-task`. Draft PR #1 was opened only to obtain CI evidence;
the owner subsequently selected reviewed direct-main delivery rather than a PR
merge. Python-focused gates are green. The local host still cannot provide QA
PostgreSQL. Direct-main correction `7966e72`의 GitHub PostgreSQL integration은
green으로 전환됐고, workspace test는 아래의 두 후속 원인 11건만 남겼다. The correction-viewer capture, separate Raw
ingest, and ordered-membership normalizer are implemented in the current change
set. Node tests are 37/37, the Rust correction normalizer tests are 5/5, the Raw
CLI tests are 16/16, workspace strict Clippy is clean, and all workspace test
binaries compile. This is not a READY, point-in-time, or full-workspace-green
claim: the DB-required runtime gate is red and the one observed viewer
does not prove a multi-version correction chain.

**현재 저장소 상태.** canonical repository는 Git remote 기준 `Lagrange`다.
reviewed direct-main merge는
`3ebc288e128b7a08a8434d6293a2b03a1347e1a9`로 완료됐고 첫 CI 보정
`7966e72585a27820b789220a5c85830771d5ac93`도 `main`에 직접 push했다. 기존
`/data/workspace/lagrange` worktree에서 직접 병합했으며 새 worktree나 새 브랜치를
만들지 않았다. `7966e72`의 CI run `32390587037`에서 policy, format, web,
Clippy, PostgreSQL integration은 통과했고 workspace test만 11건 실패했다.
별도 research-smoke run `32390587409`는 profile-gated range service의 필수
`RANGE_RAW_BATCH_ID`를 functional Compose config에 공급하지 않아 실패했다.
따라서 해당 시점에는 전체 workspace green이나 production READY를 주장하지 않는다. 공식 KIS
XLSX는 계속 의도적으로 untracked이며 수정·삭제·커밋하지 않는다.

**Historical remediation-branch comparison — 아래 direct-main CI 보정으로
superseded.** F1~F8/low 코드·문서 보완,
focused offline suites, fmt, strict clippy, diff check, 9개 mutation gate는 이미
완료했다. locked Python environment는 위와 같이 복구됐다. 로컬 QA PostgreSQL은
**BLOCKED_ENV**지만 원격 CI에서는 DB-backed gate가 실제 실행됐고 실패했으므로,
전체 workspace green을 주장하지 않는다. 원격 `main`의 기존 `5b12e0f` CI run
`32325584155`도 policy, PostgreSQL integration, workspace-tests job이 red였으며,
이번 branch run `32358404560` 역시 같은 세 job이 red였다. Sanitized log 대조에서
workspace의 실패 test-name 집합 31개와 PostgreSQL `paper_preview` 실패 test-name
6개가 baseline과 동일했다. F4 경로 수정은 `missing_close`의 기존 ENOENT를 제거했지만
그 뒤의 expected-outcome assertion도 실패했다. 당시 diff에는 관련 runtime source,
SQL migration, DB deployment 변경이 없었으므로 Stage6 회귀 근거는 없었지만,
entitlement와 fixture state의 근본 원인은 아직 확정하지 못했다. 이후 원인과 현재
보정은 아래 `Direct-main CI baseline 보정 진행 상태`에 기록한다.

환경 검증을 수행할 때는 CI와 같은 Python 3.12, `pyarrow==25.0.0`,
`uv==0.12.1`, `uv sync --project nt --locked`, Phase 0 fixture, disposable QA
PostgreSQL 순서를 따른다. 성공 조건은 `recommendation_child` 17/17,
`research_worker` DB-required 6개 통과, F4 DB test가 early return 없이
`PAPER_PREVIEW_CLOSE_MISSING`/permanent failure/zero-output assertion까지 도달하고
`cargo test --workspace --locked --no-fail-fast`가 0으로 끝나는 것이다.

Remediation은 commit으로 닫혔다. 현재 correction feature는 focused
offline gate와 실제 캡처의 read-only `--plan`, 새 `/tmp` Raw 루트를 사용한
one-shot ingest/parser 검증까지 통과했다. 최종 독립 감사도 HIGH/MEDIUM 0건으로
닫혔다. 실제 viewer bytes나 임시 Raw는 Git에 추가하지 않았다. Branch CI의 policy
failure는 기존 계약 불일치(`research-worker-smoke.sh`의 migration ledger 10 대 테스트
기대값 9)였고, 기대값을 실제 migration 수 10으로 맞춘 focused test는 6/6을
통과했다. DB-backed run은 `paper_preview`를 포함한 실패를 실제 노출했으므로 후속 QA
closure가 필요하지만, 이번 Stage6 focused review에서 새 HIGH/MEDIUM 회귀는 남지 않았다.

**KIND correction ordered-membership 구현.** 승인된 KIND correction-viewer 관찰은 list-anchor
acceptance `20200207000058`과 option raw value `20200207000081|Y`를 별도로
해소했을 뿐이다. 14자리 option
acceptance token은 `20200207000081`이다. 실제 다중 버전 correction chain을
증명하지 않는다. Rust ingest·normalizer·tests는
이 두 값을 별도로 보존하며, equality/join,
predecessor/supersedes/withdrawal, time/timezone 의미는 추론하지 않는다.
`|Y`는 opaque로 둔다. 번호에서 날짜를 파생하지 않고, 재구성 HTTP 요청이나
popup-state probing은 금지한다. 잘못된 후보 `20251204000324`는 ETF-list
provenance가 없어 거부됐다. 다음 증거 작업은 owner-gated 저빈도 범위에서 실제
복수 option을 가진 ETF viewer 표본을 확보할 수 있을 때만 진행하며, 그 전에는
“chain 추적 완료”나 predecessor/supersedes 관계를 주장하지 않는다.

**2026-08-20 소유자 결정과 bounded pilot 결과.** 소유자는 FSC mirror를 ETF11
authoritative identity 방향으로 선택하고, KIS event pilot은 `bonus-issue`에만
한정하며, KIND는 한 번의 5-calendar-day 저빈도 pilot만 승인했다. 이 선택은 FSC
endpoint 호출 허가가 아니다. 공식 활용가이드의 exact host/path/method/schema,
registration/key, entitlement reference/hash, 동일 ISIN의 두 과거 기준일 semantics가
확정되기 전에는 FSC adapter나 network call을 만들지 않는다. KIS bonus issue도
KIND availability와 deterministic relation이 없으면 기존 source evidence를 넘어
Curated/PIT로 승격하지 않는다.
이 historical identity 방향은 이후 D14에서 진단·control 소비 완료 및 ETF11 적용성
기각으로 대체됐다. 현재 상태는 아래 2026-08-21 기록을 따른다.

KIND pilot은 종료된 창 `2026-08-15..2026-08-19`를 own-controls capture로 정확히
한 번 실행했다. 40 stored pages 뒤 extra probe가 distinct response를 반환해
`page_bound_reached`로 종료했으므로 전체 staging은 incomplete이며 Raw ingest하지
않았다. 임시 staging의 captured portion을 오프라인 분류해 correction 표시와 exact
handler를 가진 opaque acceptance `20260819000134`, `20260819000124` 두 개를 찾았다.
첫 후보만 `2026-08-19` 단일 날짜 correction capture로 한 번 확인했지만 exact response
body에 target handler가 없어 `missing_target`으로 종료했고 viewer 파일은 생성되지
않았다. 두 번째 후보는 호출하지 않았다. 이 결과는 최근 구간에서 5일 창도 안전한
상한이 아니며 더 좁은 window 승인이 필요하다는 운영 근거일 뿐, correction chain
근거가 아니다. 모든 staging은 `/tmp`에만 있고 Git/Raw/DB에 들어가지 않았다.
이후 list capture CLI도 correction capture와 마찬가지로 exact operator confirmation을
browser launch 전에 요구하며, impossible calendar date를 양쪽 CLI에서 거절한다.

**KIS `bonus-issue` 공식 명세 보정.** 로컬 공식 XLSX의
`예탁원정보(무상증자일정)` sheet를 오프라인 검토했다. `fix_rate`는 소수 비율이
아니라 퍼센트이므로 canonical split factor는 정확한 십진수 연산
`1 + fix_rate * 0.01`로 계산한다. 기존 구현의 `1 + fix_rate`는 공식 예시
`100.00`을 factor `101`로 만들 수 있어 수정했고, `100.00 -> 2.0000` focused
회귀 테스트가 통과했다. 같은 명세는 이 데이터가 KSD 제공 일정임을 확인하지만
공표시각, revision/predecessor/supersedes, correction lineage, 기계 판독 ISIN code는
제공하지 않는다. 따라서 KIS retrieval time만 availability로 유지하며 deterministic
KIND relation 전에는 Curated/PIT 승격이 계속 차단된다. 이 검토에서 KIS/provider
요청은 하지 않았다.

**Direct-main CI baseline 보정 진행 상태.** run `32362557843`은 아래 저장소 내부
회귀를 구체적으로 노출했다. 현재 worktree에서 다음을 보정했다.

- backtest publication recheck의 `LEFT JOIN ... FOR UPDATE`는 nullable join 쪽까지
  잠그지 않도록 `FOR UPDATE OF backtest_runs`로 한정했다;
- Phase-0 생성기, runner path preflight, factor reader가 각각 다르게 사용하던
  `curated/curated` 이중 경로를 `data root/curated` 단일 계약으로 통일했다;
- cumulative artifact attestation 도입 뒤 빈 `artifacts`를 유지하던 candidate,
  recommendation, Paper QA manifest는 실제 Parquet bytes/path/size/schema/SHA-256에서
  exact artifact set을 만들도록 공용 test helper로 갱신했다;
- Paper fixture의 manifest 경로 이중 join을 제거했고, missing-close 테스트는
  attested 파일 삭제가 아니라 유효한 manifest 아래 요청일 행 부재를 구성해 실제
  close-reader 분기를 검증하도록 했다;
- `price_dataset_entitlement_is_valid(uuid,text,date,date)`를 5개 인자로 호출하던
  stale collector 호출을 4개 인자 계약으로 맞췄고, credentialed candidate fixture의
  required uses와 recovery fixture의 instrument FK seed를 보완했다.

이 변경 뒤 `scripts.ci.test_prepare_phase0` 3/3,
`scripts.ci.test_ci_contract` 6/6, `recommendation_compute` 16/16,
backtest path focused test 1/1, `market-data` 357/357, `cargo fmt --check`,
`git diff --check`, workspace all-target/all-feature `--no-run`이 통과했다.
이후 run `32390587037`에서 기존 31개 workspace 실패 중 20개와 PostgreSQL
integration 6개가 닫혔다. 남은 workspace 실패 11개는 (1) Python isolated
worker/golden 경로가 `data_root/curated/bars`에 `curated`를 다시 붙인 backtest 8개,
(2) candidate 실행 역할 `worker`에 읽기 전용
`price_dataset_entitlement_is_valid(uuid,text,date,date)` 실행 권한이 없어
`CANDIDATE_INPUT_UNAVAILABLE`로 닫힌 candidate/API 3개였다. Python 경로 계약을
`data_root` 기준으로 통일했고, 적용된 0046을 수정하지 않고 가역적 0047 migration으로
그 Boolean attestation 함수만 `worker`에 위임했다. `app`/`admin`/`audit_writer`와
직접 entitlement table 접근은 계속 거부한다. 로컬 focused 검증은 Python 35/35,
candidate runner 2/2, candidate HTTP 9/9, migration contract 28/28을 통과했다.

Research smoke의 별도 interpolation 결함도 production Compose의 필수값 계약을
완화하지 않고 Bash/PowerShell QA 스크립트가 동일한 deterministic non-secret UUID를
functional config에 공급하도록 수정했다. CI contract 6/6, Bash static/self-test,
문법 검사는 통과했다. 이 호스트는 Docker daemon과 PowerShell이 없어 functional
Compose/PowerShell 실행은 후속 CI 증거를 사용한다. 전체 green 최종 판정도 후속
`main` CI와 research-smoke가 이 변경을 실제 실행한 결과로만 내린다.

후속 commit `6e8dfbf`의 CI run `32392991765`는 policy, format, web, strict
Clippy, workspace 전체 테스트, PostgreSQL migration/role boundary와 aggregate
required job까지 모두 통과했다. 같은 push의 research-smoke run `32392991751`는
앞선 Compose interpolation 오류를 지나 image build까지 진행했지만,
candidate-runner builder에서 `market-data`가 `include_bytes!`로 요구하는 tracked
XKRX calendar 3개와 승인 manifest 1개를 해당 Dockerfile이 복사하지 않아 실패했다.
`.dockerignore`는 이미 이 네 파일만 정확히 허용하고 있었으므로 build-context 범위를
넓히지 않고, `market-data`를 컴파일할 수 있는 모든 production Rust Dockerfile에 네
exact `COPY`를 추가했다. Research smoke와 production-image static/self-test도 이
계약을 검사한다. 로컬 static/self-test는 통과했고 실제 Docker release build의 최종
판정은 다음 `main` research-smoke 결과로만 내린다.

후속 commit `d409fcd`의 CI run `32396309662`도 required job을 포함해 전부
통과했다. 같은 push의 research-smoke run `32396309756`에서는 앞선 네 파일의
Docker build-context 결함이 닫혀 `research-worker`와 `candidate-runner` release
image가 모두 빌드됐다. 그 다음 실제 one-shot에서 candidate source publication이
`CANDIDATE_PIPELINE_FAILED`로 닫혔다. 원인은 synthetic entitlement가 주석과 달리
`candidate` use만 가지고 있어 가격 publication이 먼저 권리 부족으로 BLOCKED가
됐고, worker가 의도적으로 자동 수행하지 않는 Raw-reference instrument registration도
smoke가 생략해 source row의 instrument FK를 만족하지 못한 것이다. 운영 경계를
완화하지 않고, smoke entitlement에 가격의 네 exact downstream use를 추가하고,
immutable synthetic Raw의 reference hash·batch id·retrieval instant·calendar first
session·instrument master에서 인자를 유도해 `research_writer`의 좁은
`register_candidate_instrument` definer를 publication 전에 호출하도록 보완했다.
보완 commit `e1c3b4b`의 CI run `32400065805`는 policy, format, strict Clippy,
web, workspace 전체 테스트, PostgreSQL migration/role boundary와 required aggregate를
모두 통과했다. 같은 commit의 research-smoke run `32400065786`도 static PASS,
`research-worker`/`candidate-runner` release image build, 실제 synthetic price/source
publication과 두 universe candidate feed를 거쳐 최종 `RESEARCH_WORKER_SMOKE:
functional PASS`로 종료했다. 이전 `CANDIDATE_PIPELINE_FAILED`는 재현되지 않았다.
공식 KIS XLSX는 계속 untracked로 제외했고 provider/browser/live API 호출은 없었다.

**KIS entitlement 갱신(2026-08-21).** 개인 단독 사용 권리는 소유자 확정으로
해소됐고 앞으로 재질문하지 않는다. `kis:owner-attestation:personal-single-user:2026-08-21`
결정문을 SHA-256으로 고정한 ACTIVE metadata에는 `usr_owner` 한 명만 포함했다.
Member-visible KR-derived surface와 Live는 이 결정에 포함되지 않는다.

**FSC KRX상장종목정보 ETF11 적용성 종료(2026-08-21).** 소유자 승인 key와 공식
활용가이드로 exact `GET /1160100/service/GetKrxListedInfoService/getItemInfo`, JSON
`response.header/body`, `basDt`/`isinCd`, `resultType=json`, `A`-prefixed 단축코드
계약을 구현·검증했다. 069500/KR7069500007을 검증된 최근 XKRX 거래일 5개
(`08-20`, `08-19`, `08-18`, `08-14`, `08-13`)에서 비저장 조회했으나 모두
관측 0건이었다. 같은 서비스·`2026-08-19`에서 공식 예제 주식
000020/KR7000020008을 정확히 한 번 조회한 control은 관측됐다. 따라서 key·서비스·
날짜 문제가 아니라 최소 한 개의 필수 ETF가 빠진 것이며, 이 미러는 고정 ETF11의
완전한 identity 원천으로 사용할 수 없다. 응답 본문·provider prose·key는 출력/저장하지
않았고 FSC Raw batch/manifest도 생성되지 않았다(빈 commit lock만 존재). 임시 sudo
grant는 control 성공 직후 자동 회수됐다. 이는 모든 ETF의 영구 부재 주장이 아니라
ETF11 completeness 기각이며, fuzzy/bulk 확인으로 넓히지 않는다.

**FSC 진단·control 소비 완료.** 위 다섯 ETF probe와 정확히 한 번의 non-ETF control은
역사적이고 완전히 소비됐다. FSC `KRX상장종목정보`에 대한 추가 live query나 Raw 수집은
새 명시적 소유자 승인이 없으면 금지한다. 오프라인 fixture/contract 코드는 남을 수 있지만
그 존재가 live 권한을 만들지 않는다.

**가격·거래량 소스 결정(2026-08-21).** KIS read-only daily bars와 reference quotes를
고정 ETF11의 primary price/volume source로 사용한다. 다른 price API를 추가하는 것은
독립적인 cross-check 또는 fallback이라는 목적, 우선순위, failure behavior를 소유자가
명시적으로 승인하고 해당 공식 계약·focused test를 추가한 경우에만 가능하다. FSC의
겹치는 `증권상품시세정보`를 기본 후속 경로로 취급하지 않는다.

**운영 activation 결정.** KIS once-daily incremental EOD는 소유자 승인 범위다. runtime은
commit-suffixed immutable-release unit을 만드는 전용 installer로만 설치하며, 깨진 static
KIS unit/env 파일은 남기거나 대체 경로로 사용하지 않는다. KIND D11은 low-volume manual
operator-gated one-day capture만 허용하며 scheduled/timer/bulk/full-history 실행은 금지한다.

**결정 뒤에도 남은 외부 입력.** 다음 항목은 추측해서 진행하지 않는다.

- FSC `KRX상장종목정보`: registration/key/공식 guide/live control은 해소됐지만 ETF11
  completeness가 기각돼 identity 경로는 종료·소비됐다. 추가 live/Raw는 새 명시적 owner
  approval 없이는 금지한다. `증권상품시세정보`를 포함한 다른 price API는 independent
  cross-check/fallback 목적, priority, failure behavior를 먼저 승인받아야 한다. fuzzy
  name join은 계속 금지한다.
- KIS `bonus-issue`: 공식 field/unit과 lineage 부재는 로컬 KIS XLSX 검토로
  확정했다. 이제 남은 것은 KIND availability와의 deterministic relation이다.
  다른 `ksdinfo` event와 direct KSD/KSD portal은 이번 결정에 포함되지 않는다.
- KIND 추가 수집: 이번 1회 pilot 승인은 소비됐다. 전체 백필 추정 약 475
  captures/15,200 requests/20시간은 계속 승인 밖이며, 추가 window·요청 예산·보존
  위치는 다시 명시적으로 승인한다.

위 결정과 KIND 정정 관계가 확보된 뒤에만 identity/event cross-validation,
fail-closed Curated 후보, pilot backfill, DatasetManifest/DB publication/five-pin,
recommendation/backtest/Paper 연결 순서로 진행한다. 그 전까지 계약은 계속
`vendor_snapshot=true`, `strict_pit=false`, `ready=false`다. OpenDART TLS는
ETF11 critical path가 아니므로 개별주식 범위가 별도 승인되지 않는 한 다음
작업에 포함하지 않는다.

### 0.15 공식 소스 수집기 구현·검증과 main 반영 완료 (2026-08-21)

**Git 전달 상태.** canonical repository `/data/workspace/lagrange`의 `main`에
`3e349bc6e0fd351e1ca2f10856efa2f94a19641d` (`feat(stage6): add bounded
official-source collectors`)를 생성해 `origin/main`으로 push했고, 두 ref가 같은
커밋임을 확인했다. 개발용 `unspecified-task`의 세 커밋은 이미
`3ebc288` 병합을 통해 `main`의 조상이므로 중복 병합 커밋을 만들지 않았다.
작업 전부터 있던 공식 KIS XLSX
`docs/kis_openapi_entiredocs_20260818_030007.xlsx`는 의도한 untracked 파일로
그대로 보존했으며 이번 커밋에 포함하지 않았다.

**이번 커밋으로 완결한 저장소 내부 경계.** 비밀값은 코드·Git·로그·이 문서에
저장하지 않는다.

| 소스/경로 | 현재 구현과 허용 범위 | 아직 하지 않은 것 |
|---|---|---|
| KIS 일일 시세 | `kis-daily-production.sh`, commit-suffixed immutable-release installer와 XKRX calendar refresh를 추가했다. 하루 한 번 `16:30 Asia/Seoul`, `Persistent=true`, 단일 lock, 보호 state, 기존 KIS secret 재사용, read-only EOD 경로만 허용한다. `--plan`/`--check`는 provider를 호출하지 않고 installer `--apply`도 service/timer를 시작하지 않는다. | 실제 release 설치·timer 활성화와 credentialed read-only 첫 실행은 아직 수행하지 않았다. 주문·계좌·잔고·Live profile은 계속 금지한다. |
| KIS KSD 기업행사 범위 | 공식 6 endpoint를 paid-in 두 구분을 포함한 7 logical class로 고정했다. ETF11 기본 scope는 종목 11개 × class 7개 = 초기 77 GET을 순차 실행하며, class별 10-page bound, exact continuation, duplicate bytes·schema·symbol 검증과 전체 원자 Raw commit을 적용한다. | 이번 closure에서 live provider 호출이나 Raw backfill은 하지 않았다. symbol-scoped/multi-page batch는 아직 `bridge-v1` 입력이며, canonical mapping은 bonus issue만 존재한다. 나머지 nonempty class는 fail-closed blocker다. |
| KIND | 날짜별 명시된 opaque 14자리 후보만 받는 manual one-day wrapper, 별도 Raw 권한 경계, `kind-normalize` 실행 파일, 설치/check/self-test와 manual oneshot service를 추가했다. capture → immutable Raw → normalization을 기존 검증기와 연결한다. | timer·scheduled·bulk·full-history 수집은 없다. 추가 browser 실행은 D11의 저빈도 operator 승인 범위에서만 가능하다. |
| 금융위 `KRX상장종목정보` | 별도 `data-go-client`, FSC Raw adapter와 offline CLI를 추가했다. exact endpoint/query, 고정 `resultType=json`, private transport 단계의 `serviceKey`, bounded response/pagination, typed error, key 비노출과 `CandidateMaster` Raw 격리를 검증했다. | §0.14의 ETF11 적용성 기각이 최종 결정이다. 진단/control은 소비됐고 추가 live query·Raw 수집·가격 API 전환은 새 명시적 승인 없이는 금지한다. |

**최종 로컬 검증.** 외부 API·브라우저·운영 DB·systemd는 호출하지 않았다.

- shell syntax와 FSC/KIND/KIS daily provider-free self-test: 모두 PASS
- `data-go-client` 13/13, market-data FSC Raw 6/6, KIS action range 8/8
- collectors FSC CLI 3/3, KIND normalizer CLI 2/2, KIS action-range CLI 3/3
  — focused Rust 합계 35/35 PASS
- `cargo fmt --all -- --check`, workspace all-target/all-feature Clippy
  `-D warnings`, `cargo test --workspace --all-targets --all-features --no-run`,
  `scripts/ops/static-check.sh`, `git diff --check`: 모두 PASS
- `/tmp`의 user quota 때문에 첫 KIND self-test가 파일 쓰기 전에
  `Disk quota exceeded`로 중단됐다. 코드 실패가 아니며 `/data` 아래 새 임시
  디렉터리로 `TMPDIR`만 옮겨 동일 검증을 재실행해 PASS했고, 생성한 빈 임시
  디렉터리는 제거했다. 사용자 소유 `/tmp` 파일은 삭제하지 않았다.

**현재 출시 판정과 다음 순서.** 코드와 오프라인 운영 계약은 `main`에 있지만
실제 운영 activation과 새 데이터 증거는 아직 없다. 따라서 현재 판정은 계속
`vendor_snapshot=true`, `strict_pit=false`, `ready=false`다. 다음 순서는
(1) exact `3e349bc` immutable release 배포, (2) KIS daily installer preflight/check와
16:30 이전 timer 설치, (3) read-only 첫 credentialed daily 실행 및 Raw/정규화/DB
freshness 확인, (4) 별도 operator 확인 아래 ETF11 KIS action-range 최초 Raw 수집,
(5) `bridge-v1`과 KIND availability 증거가 확보된 유형만 canonical/Curated 후보로
승격, (6) DatasetManifest·DB publication·five-pin 후 recommendation/backtest/Paper
연결이다. FSC 상장종목 미러나 OpenDART를 ETF11 identity 경로로 다시 열지 않는다.

### 0.16 독립 read-only 검토 — 미해결 항목 3건 (2026-08-21)

§0.15 이후 상태(`06937a8`, `main` = `origin/main`)를 대상으로 한 독립 검토다.
**provider·브라우저·운영 DB·systemd·CI를 호출하지 않았고 코드도 변경하지 않았다.**
이 검토 환경에서는 shell이 동작하지 않아 확인 수단이 파일 직접 읽기뿐이었다.
따라서 어떤 테스트·게이트도 실행하지 않았으며 green·READY·PIT 주장을 하지
않는다. 아래 3건은 문서 교차검증과 해당 파일 직접 확인으로만 뒷받침된다. 전체
트리에 대한 `TODO`/`unimplemented!` 전수 조사는 검색 도구 부재로 수행하지
못했으므로 이 3건이 미해결 항목의 전부라고 주장하지 않는다.

**A. `CurateStore` 이중 경로가 Paper 런타임에 남아 있다 — §0.9의 지뢰 미해소.**
계약은 `crates/market-data/src/curate.rs:260-265`에 명시돼 있다 —
`CurateStore::new(root)`의 `root`는 `data/` 루트이고 `bars_path()`가 `curated`를
스스로 붙인다. 그런데 `crates/job-queue/src/paper_valuation.rs:362`
(`session_closes`)와 `crates/job-queue/src/paper_execution.rs:683`
(`session_opens`)는 계속 `CurateStore::new(dataset_root.join("curated"))`를 쓴다.
호출자가 넘기는 `dataset_root`가 `data/` 루트라면 두 경로는
`dataset_root/curated/curated/...`를 읽는다. §0.14의 경로 통일은 Phase-0 생성기·
runner path preflight·factor reader·Paper fixture manifest를 대상으로 했고 이 두
런타임 호출부는 포함하지 않았다. 대응 테스트 fixture도 같은 이중 join이라 읽기·
쓰기가 자체 정합이므로 **현재 CI green은 이 자리를 덮지 않는다.** 두 함수는 Paper
체결·종가 평가 경로이므로, 통일된 writer가 만든 실제 curated 트리를 처음 읽는
시점에 `MissingPrice`/`MissingMark`로 닫힐 수 있다. DB와 실데이터가 없어
재현하지 않았고 코드도 고치지 않았다. **§0.15 (3)에서 실데이터가 들어오면 재현
가능하며 (6)의 Paper 연결 전에 닫아야 한다.**

**B. 리밸런싱 미리보기 UI 부재를 확인했다 — §4 항목 7 유효.** 백엔드 표면은
존재한다(`POST /paper/accounts/{id}/recommendation-previews`,
`GET .../{preview_id}`, `POST .../apply`). 그러나
`apps/web/app/(authenticated)/paper/page.tsx`는 holdings·performance·parity·
lineage·bind·notifications만 조립하고 preview를 호출하는 코드가 없다. 따라서
소유자가 추천을 Paper에 적용하기 전 미리보기를 화면에서 확인할 경로가 아직 없다.
§2.5가 기록한 "UI와 Live 주문은 포함하지 않는다"는 `06937a8` 기준으로도 그대로다.

**C. CI가 Python 스위트를 실행하지 않는다 — 탐지 공백.**
`.github/workflows/ci.yml`의 `workspace-tests`는 `pyarrow==25.0.0`/`uv==0.12.1`
설치와 `uv sync --project nt --locked`로 환경만 구성한 뒤
`cargo test --workspace --locked --no-fail-fast`만 실행한다. `pytest` 스텝이 두
workflow 어디에도 없다. 즉 `nt/*/tests/`와 `tests/golden/`(Phase 0 게이트, 5전략
robustness 골든)은 CI 밖이다. 반면 `scripts/verify-all.sh`는 스스로를
"CI / clean containers" 용도로 선언하고 "Every gate is a hard gate"라 적으면서
10단계에 `uv run --project nt pytest -q`, 11단계에 백업 정책 테스트를 포함한다 —
그런데 **어느 workflow도 이 스크립트를 호출하지 않고 CI가 부분집합을 따로
재구현했다.** 미래정보 참조 금지가 §14 위험표 1순위인 저장소에서 골든 회귀가
자동 탐지되지 않는다는 뜻이다. 함께 관찰한 것: `research-smoke.yml`은 `push`/
`workflow_dispatch` 전용이고 `ci.yml`의 `required` 집계에 없으므로 PR을 막지
못한다. `scripts/qa/`의 `phase1|phase2|phase3-gate.sh`, `full-system-gate.sh`,
`failure-suite.sh`, `nginx-hardening.sh`와 `deploy/nginx/auth-route-static-check.sh`,
`deploy/systemd/*-static-check.sh`, `deploy/secrets/runtime-static-check.sh`는 두
workflow에서 직접 참조되지 않는다(다른 스크립트를 통한 간접 호출까지 배제하지는
않았다). `research-worker-smoke.sh`의 `wsl`/`wslpath` 분기는 §2.8이 지적한 뒤에도
남아 있다.

**출시 판정에 대한 영향.** A·B·C 어느 것도 §0.15의 순서나 계약 flag를 바꾸지
않는다. 판정은 계속 `vendor_snapshot=true`, `strict_pit=false`, `ready=false`다.
A는 (6) 이전에 닫을 항목, B는 사용자 가시 기능의 잔여 항목, C는 게이트가 아니라
탐지 수단의 공백이다. 또한 **§2.1 표는 2026-08-17 실행의 역사 증거이며, 08-21
ADR-0005의 ACTIVE KIS metadata로 E1을 재평가한 게이트 재실행은 아직 수행되지
않았다** — 이 재실행은 소유자 결정을 요구하지 않는 유일한 순수 실행 항목이다.

### 0.17 §0.16 A·C 종결과 잔여 코드 작업 4건 완료 (2026-08-22)

`assess-project-status` 브랜치에 네 커밋. provider·브라우저·운영 DB·systemd·CI를
호출하지 않았고 secret을 만들지 않았다. **판정은 그대로 `vendor_snapshot=true`,
`strict_pit=false`, `ready=false`** — 이 작업 중 어느 것도 계약 flag를 바꾸지 않는다.

| 커밋 | 내용 |
|---|---|
| `8e77c7a` | **§0.16 A 종결.** `session_closes`/`session_opens`의 `curated` 이중 join 제거. 픽스처 3곳도 실제 writer 레이아웃으로 정정 |
| `7b07522` | **§0.16 C 종결.** `python-tests` job 신설 + lockfile 검사 + verify-all 드리프트 가드 |
| `79da609` | **§4 항목 7 (=§0.16 B) 종결.** 리밸런싱 미리보기 UI |
| `6138075` | Stage4B evidence package 조립 CLI |

**A에서 실제로 산출한 것은 수정이 아니라 가드다.** 픽스처가 프로덕션과 같은 이중
join으로 *쓰고* 있었기 때문에 수정 전에도 후에도 스위트가 green이었다 — 즉 테스트가
정합성의 증거가 아니었다. 그래서 `session_closes`/`session_opens`를 실제로 호출하고
`curated/curated`가 없음을 단언하는 가드 테스트를 사이트별로 추가했고, **수정 전 트리에서
두 테스트가 실패하는 것을 먼저 확인한 뒤** 프로덕션을 뒤집었다. 이 순서를 지키지 않으면
그 테스트가 무엇을 지키는지 증명할 수 없다.

**C도 배선보다 드리프트 가드가 본체다.** `verify-all.sh`는 자신을 CI용 하드 게이트라고
선언하는데 어느 workflow도 부르지 않고 CI가 부분집합을 재구현했다. 부분집합을 또 늘리는
대신, `test_ci_contract.py`가 verify-all의 각 게이트에 CI 대응물이 있는지와 게이트 수가
매핑 표와 일치하는지를 단언한다. 가드가 실제로 실패하는지는 CI 스텝을 지워보고 확인했다.

**검증 (코디네이터 독립 실행).**

- `cargo fmt --all -- --check`, `cargo clippy --workspace --all-targets --all-features
  --locked -- -D warnings`, `git diff --check`: 모두 PASS
- `uv run --project nt pytest -q`: **357 passed, 2 skipped, 0 failed**
- `python -m unittest scripts.ci.test_ci_contract`: 7/7 PASS
- web `lint`/`typecheck`/`test`/`build`: clean, **75/75 (16 files)**
- `configs/evidence/kis-range-canonical-approved-manifests.json` 무변경 확인
- `cargo test --workspace`: 2개 target 실패, **둘 다 환경 요인이며 이번 변경과 무관함을
  증명했다.** `job-queue::recommendation_compute`는 테스트가 시스템 `python`으로
  `prepare_phase0.py`를 부르는데 거기에 `pyarrow`가 없어서 실패했다 — `PYTHON`을
  `nt/.venv`로 지정하니 **16/16 PASS**. `collectors::research_worker`는 6건이
  `required QA DATABASE_URL ... NotPresent`이며 Docker QA DB가 이 호스트에 없다
  (62 passed / 6 blocked). 해당 파일은 이번에 건드리지 않았다.

**Stage4B CLI의 한계를 명시한다.** `write_evidence_package`는 로더가 역직렬화하는 바로
그 비공개 타입을 직렬화하고 로더 자신의 검증기(`load_action_evidence` 포함)를 먼저
돌리므로, 로드 불가능한 패키지는 애초에 써지지 않는다. 그러나 **승인 목록이 빈 배열인
한 이 CLI의 산출물은 fixture 밖에서 로드되지 않는다.** 이는 결함이 아니라 설계된
게이트다. 다음 단계는 소유자가 출력된 `manifest_sha256`을 검토해 승인 목록에 커밋하는
것이며, 그 행위는 이 작업 범위 밖이다.

**작업 환경에서 치른 비용 하나.** 병렬 워커의 Rust 빌드가 `/tmp`(tmpfs, 7.3G, `usrquota`)
사용자 쿼터를 소진시켜 모든 에이전트의 셸이 `EDQUOT`로 동시에 죽었다. 명령이 출력 없이
exit 1로만 실패해 원인 파악이 늦었다. §5의 함정 표와 같은 계열이며, `TMPDIR`을 `/data`로
옮기는 것만으로는 부족하다 — cargo/rustc가 일부 경로에서 `/tmp`을 직접 쓴다.

### 0.18 §0.17 독립 리뷰와 결함 8건 수정 (2026-08-22)

§0.17의 네 커밋을 커밋별 독립 적대적 리뷰에 걸었다. **세 리뷰 모두
PASS-WITH-FINDINGS였고 MAJOR 6건이 나왔다.** 리뷰를 돌리지 않았으면 전부 출시에
실려 갔을 것들이다. 수정 커밋 `733aca2`, `e16b9da`, `0b34b9f`, 그리고 CI 수정 `f1117fb`.

**가장 중요한 발견 — 미래정보 가드가 실행된 적이 없었다 (`733aca2`).**
`crates/job-queue/src/factor_series.rs:591`이 `data/phase0/curated`에 다시
`curated/bars/...`를 붙여 존재할 수 없는 경로를 검사했다. `phase0_root()`가 항상 `None`을
반환해 **테스트 4개가 아무것도 단언하지 않고 반환**했고, 그중 둘은 bare `return`이라 출력에서
통과와 구분조차 되지 않았다. 그 4개에 `a_factor_value_does_not_change_when_later_bars_exist`
— 주석 스스로 "설계 전체가 딛고 선 속성… 팩터가 trailing이 아니게 되면 하류 어떤 단언도
알아채지 못하는 방식으로 시리즈 전체가 미래정보에 오염된다"고 적은 가드 — 가 포함돼 있었다.
**§0.16 A와 정확히 같은 결함 계열이고, §0.14가 "factor reader를 커버했다"고 적은 그 파일이다**
(`:254/285/368/475`는 고쳤고 `:591`을 놓쳤다). 넷 다 이제 실행되고 전부 통과하므로 뒤에
숨은 결함은 없었다 — 가드가 꺼져 있었을 뿐이다. 증거는 실행 시간이다: 이전 `0.00s`에 SKIP
2줄, 이후 `0.08s`에 SKIP 0줄.

**Stage4B 조립기가 로드 불가능한 패키지를 쓸 수 있었다 (`0b34b9f`).** §0.17이 "로드 불가능한
패키지는 애초에 써지지 않는다"고 적었는데 **거짓이었다.** writer가 `load_action_evidence`는
부르고 짝인 `validate_actions`를 부르지 않았다. 둘은 의도적으로 갈라져 있다 — 앞은 nonempty
non-bonus 응답을 `RangeAction::Unsupported`로 **받아들이고**, 뒤가 그걸 거부한다. 그래서
writer가 해시를 출력하고, 소유자가 그 해시를 승인 목록에 커밋하고, 그제서야 로더가 거부하는
경로가 열려 있었다. 저장소에 단 하나뿐인 수작업 게이트 아티팩트에 **영구히 죽은 pin**을 남기는
것이며 원칙 5가 막으려는 바로 그 일이다. whole-market 범위에서 dividend가 nonempty인 것은
거의 확실하므로 예외 경로가 아니라 주 경로였다. 배치 매처에도 같은 불일치가 있었다 — 로더는
정확히 7파일을 요구하는데 매처는 "7종류 식별"만 봐서 8파일짜리 일일 EOD 번들이 후보가 됐고,
유효한 7파일 배치와 나란히 있으면 **둘 다 ambiguous로 거부**했다. 둘 다 수정 전 실패하는
테스트로 재현했다.

**Paper 페이지가 무관한 권한 하나로 전체가 닫혔다 (`e16b9da`).** §0.17이 추가한
`getRecommendationRuns()`가 페이지의 `Promise.all`에 들어갔는데, 이 엔드포인트만 `recommendation`
use이고 나머지는 전부 `paper_view`다. 즉 선택적 드롭다운 하나가 거부되면 보유·성과·parity·
lineage·알림이 **전부** blocked 셸로 대체됐다. 리뷰어가 probe 테스트로 실증했다. 또한 섹션이
`can_manage`(레코드 소유)로 게이트됐는데 엔드포인트 3개는 Owner **역할**을 요구한다 — member도
자기 Paper 계좌를 만들 수 있으므로 **5명 중 4명에게 전 기능이 403**이었을 것이다. 계좌 전환 시
이전 계좌의 READY 미리보기가 Apply 활성 상태로 남는 문제도 함께 닫았다.

**CI가 첫 실행에서 빨갛게 났고 즉시 고쳤다 (`f1117fb`).** `python-tests` job이 Phase 0 골든
테스트 3건에서 실패했다. 그 테스트들이 manifest에 pin된 code commit을 `git rev-parse`로
해석하는데 그 커밋(`9f319ca`)이 HEAD보다 236커밋 뒤라 `actions/checkout` 기본 depth-1
클론에는 없다. **드리프트가 아니라 클론 아티팩트를 검사하고 있었다.** `--depth 1` 클론에서
동일 실패를 재현하고 같은 클론을 `--unshallow`하니 통과하는 것으로 확정했다. `fetch-depth: 0`.

**리뷰가 확인해준 것도 기록한다.** 승인 목록 게이트는 뚫리지 않았다(`#[cfg(test)]` 핀 로더 유지,
매니페스트 구조체 비공개 유지, 승인 목록 무변경). 미리보기 UI의 zod 스키마 7개는 openapi.json과
필드 단위로 정확히 일치하고, 정밀 소수 문자열이 `number`로 변환되는 곳은 한 군데도 없다.
§0.17 A의 가드 테스트 2개는 **양방향 모두** load-bearing임이 변이 테스트로 증명됐다 —
특히 프로덕션과 픽스처를 함께 뒤집는 경우를 잡는 것은 `!doubled.exists()` 단언 하나뿐이다.

**최종 검증 (전체 재실행).** `cargo fmt`/`git diff --check`/workspace clippy `-D warnings`
PASS. `cargo test --workspace`는 환경 요인 6건(`research_worker`, QA `DATABASE_URL` 부재)만
실패하며 개수 불변. web `lint`/`typecheck`/`build` clean, **86/86**(75→86). pytest **357
passed / 2 skipped**. CI contract 7/7. **GitHub Actions `main` 전 job green.**

### 0.19 탐지 공백 일괄 폐쇄 — 재발 방지 가드와 CI 커버리지 (2026-08-22)

§0.18의 리뷰가 드러낸 것은 개별 결함 6건만이 아니었다. **"게이트라고 선언해놓고 아무도
실행하지 않는다"는 같은 패턴이 세 군데 더 있었다.** 커밋 `6c6e771`, `a6a9438`,
`ba5735b`, `6d54f59`. 전부 `main`에 반영됐고 CI 8 job 전부 green이다.

**1. curated 이중 경로에 저장소 전역 불변식을 걸었다 (`6c6e771`).** 이 결함은 네 번
나왔다 — Paper 리더 2곳, 픽스처 3곳, 그리고 `factor_series.rs:591`. 매번 그 자리만
고쳤고 재발 금지 규칙은 없었다. 그래서 두 겹짜리 가드를 넣었다. 소스 스캔은
`CurateStore::new(`의 **괄호 균형 인자**를 뜯어 마지막 경로 세그먼트가 `curated`인 문자열
리터럴을 거부한다 — 부분문자열이 아니라 리터럴만 보므로 이름만 curated인
`config.curated_root`(실제 값은 data 루트)를 오탐하지 않고, 전체 일치가 아니라 꼬리 일치라
`join("data/phase0/curated")` 같은 복합형도 잡는다. 파일시스템 절반은 생성된 curated 트리에
`curated/curated` 중첩이 없음을 단언하는데, **문자열 검색으로는 절대 못 찾는 두 홉짜리
형태를 잡는 것이 이쪽**이다. 허용 예외는 파일 단위가 아니라 **construction 단위**다 —
`let`으로 바인딩하고 15줄 안에서 `!binding.exists()`를 단언해야만 통과한다. 이중 경로로
읽으려는 코드는 그 단언을 할 수 없다(자기가 필요한 것의 부정이기 때문). 이미 허용된 파일
안에서 결함을 재도입해도 잡히는 것을 확인했다. 양쪽 절반 모두 재도입 시 실패하는 것을
증명하고 복원했다.

**2. e2e 7개 중 1개만 CI에서 돌고 있었다 (`a6a9438`, `ba5735b`).**
`scripts/qa/candidate-web-e2e.sh`가 `candidates.spec.ts` 하나만 실행했다. 돌지 않던 6개에
`no-member-live`와 `live-kill-switch` — **member가 Live 통제에 도달할 수 없음과 kill
switch 동작을 증명하는 스펙** — 이 들어 있었다. `playwright.config.ts`가 `workers: 1`,
`fullyParallel: false`이고 모든 스펙이 같은 synthetic API를 쓰므로 한 번에 직렬 실행이
구조적으로 안전하다. 배선 전에 7개 전부 로컬 실행해 **36 tests 전부 통과**를 확인했다
(하나라도 실패했으면 통과분만 배선하고 실패는 발견 사항으로 보고할 계획이었다). 함께
§0.18의 권한 격리 수정을 실제 브라우저 seam에 고정하는 스펙 2개를 추가했다 — 양방향
모두, 그리고 수정을 되돌리면 실패하는 것을 확인했다.

**3. static-check 22개 중 3개만 CI에 있었다 (`6d54f59`).** 배선되지 않은 것 중에 nginx
auth-route, systemd unit 2개, secret 파일 모드, migration 순서, 나머지 compose 검사가
있었다 — **출시가 딛고 서는 표면 그 자체**다. 10개를 추가했고, 이름이 아니라 **증거로**
골랐다: 깨끗한 체크아웃에서 각각 실행해 통과를 확인했고 Docker·DB·root·secret이 필요
없으며 수 초 안에 끝난다. 나머지 12개는 Docker/root/실 secret/live 호스트가 필요해
operator 실행으로 남긴다.

기록해둘 것 하나 — `scripts/ops/static-check.sh`와 `deploy/secrets/runtime-static-check.sh`는
**이 개발 호스트에서는 실패한다.** 둘 다 정확한 파일 모드를 요구하는데 이 호스트의
`umask 0002`가 체크아웃된 스크립트를 group-writable로 만들어 0755 대신 0775가 된다. git은
`100755`로 기록하고 러너는 umask 0022로 체크아웃하므로, 로컬에서 umask 0022로 클론하면
0755가 나오고 둘 다 통과한다 — 그리고 실제 CI에서 통과했다. **트리의 문제가 아니라 이
워크스테이션의 성질이다.** §5 함정 표에 추가할 만하다.

**검증.** 로컬: `cargo fmt`/`git diff --check` PASS, pytest **357 passed / 2 skipped**,
CI contract 7/7, web **86/86**, 새 가드 2/2. CI: **8 job 전부 green** — 특히 새로 배선한
`web`(e2e 7스펙)과 `policy`(static-check 10개)가 실제로 통과했다.

### 0.20 phase1 게이트 재실행 — VERDICT: APPROVED (2026-08-22)

§0.16이 "소유자 결정을 요구하지 않는 유일한 순수 실행 항목"이라 꼽고 계속 미뤄져 있던
게이트 재실행을 수행했다. 기준 트리 `3ddf1c1`.

| 검사 | 2026-08-17 (`61af2bb`) | 2026-08-22 (`3ddf1c1`) |
|---|---|---|
| **E1** written-rights | `BLOCKED_EXTERNAL` | **PASS** — `kis.entitlement.json` provider=kis ACTIVE, 문서 해시 `b888942df6b0...`, reference `repo://docs/decisions/0005-...` |
| E2 vendor-auth0 | PASS | **PASS** — 콜백 불일치를 고친 뒤(`2ec0460`) 통과 |
| E3 auth0-simulator | PASS | PASS (10) |
| E4 auth0-invite-mfa | PASS | PASS (52) |
| E5 phase1-five-user | PASS | PASS (5) |
| E6 restore-policy | PASS | PASS |
| E7 playwright-phase1 | PASS | PASS — chromium 4/4 |
| **VERDICT** | `BLOCKED_EXTERNAL_DATA_RIGHTS` | **`APPROVED`** |

**판정문 이름이 이제 오해를 부른다.** 게이트 NOTE가 적었듯 이 판정은 "written-rights가
ACTIVE가 아니거나 **vendor Auth0가 통과하지 못할 때**" 나온다. 이번 실행에서 막은 것은
**E2 하나뿐이고 data-rights가 아니다** — E1은 통과했다. 판정 문자열만 보고 권리가 여전히
막혀 있다고 읽으면 틀린다.

**E2도 이어서 닫았다 — 그리고 credential 문제가 아니었다 (`2ec0460`).** 소유자 승인 아래
`LAGRANGE_AUTH0_*`를 주입해 재실행하니 vendor 3개 중 2개는 통과하고
`vendor_authorize_endpoint_engages_oidc`만 실패했다 — `/authorize`가 302 대신 **403**.
**credential은 정상이었다**(confidential client 인증 테스트가 통과했다). 원인은 스위트가
보내던 `https://app.lagrange.local/auth/callback`이 테넌트에 등록돼 있지 않아서다.
`curl`로 직접 확인했다: placeholder는 403, 배포된 Tailscale 콜백은 **302**.

그 호스트는 저장소의 **명시된 placeholder**이고(`scripts/ops/validate-production-config.sh:153`이
production config에 남아 있으면 거부한다) §2.8에서 콜백을 Tailscale 주소로 옮길 때 목록에서
빠진 것으로 보인다. 즉 이 테스트는 "배포된 콜백이 동작한다"가 아니라 **"안 쓰는 placeholder가
아직 등록돼 있다"**를 검증하고 있었다. 콜백은 배포 종속 값이므로 domain·client_id와 똑같이
`LAGRANGE_AUTH0_REDIRECT_URI`로 받게 했다. Tailscale 호스트명을 저장소에 박으면 이 기계를
스위트에 고정시키고 주소가 바뀌면 또 깨진다. 미설정 시 fallback은 placeholder 그대로라
테넌트가 소리내어 거부한다 — 이 스위트는 조용히 skip하지 않는다.

**의도적으로 좁게 고쳤다.** `app.lagrange.local`은 저장소 약 40곳에 있지만 **실 테넌트에
접속하는 것은 이 파일 하나뿐**이다. 나머지는 오프라인 시뮬레이터라 값이 임의이고, compose
기본값은 production이 덮어쓰는 placeholder이며 `deploy/nginx/auth-route-static-check.sh`가
그 문자열을 정확히 고정하고 있다(=건드리면 방금 CI에 배선한 검사가 깨진다).

**결과: `VERDICT: APPROVED`.** E1~E7 전부 PASS. 이 저장소에서 phase1이 APPROVED를 낸 것은
처음이며, 08-17 실행은 `BLOCKED_EXTERNAL_DATA_RIGHTS`였다. 게이트 테스트 기대값 변경은
원칙 5의 명시적 행위이므로 커밋 메시지에 선언했다.

**부수 확인 — 밤새 "환경 요인"이라 분류한 것이 실제로 환경 요인이었다.** QA DB를 띄우고
`cargo test --workspace`를 재실행하니 **실패 0건**이다. `collectors::research_worker`의 6건은
`DATABASE_URL` 부재가 맞았고(68/68 통과), 다른 원인이 숨어 있지 않았다.

**환경 함정 둘을 새로 치렀다 (§5.1에 반영).**
1. docker 그룹이 `/etc/group`에는 있는데 에이전트 프로세스 트리가 물고 있지 않았다. UI
   세션을 리로드해도 부모인 Paseo 데몬이 낡은 그룹 집합을 유지해 반영되지 않는다.
   `sg docker -c '...'`로 획득하면 데몬 재시작 없이 해결된다.
2. 그런데 **`sg`는 setgid라 glibc가 `LD_LIBRARY_PATH`를 지운다.** E7의 chromium이
   `libasound.so.2` 부재로 죽는데 이 호스트에는 시스템 설치가 없고
   `/home/l1nnx/tools/pwlibs`의 사본을 `LD_LIBRARY_PATH`로 가리켜야 한다. 즉 게이트를
   `sg`로 감싸면 E7이 반드시 실패한다. phase1 게이트는 docker를 부르지 않으므로
   (QA DB가 이미 떠 있기를 요구할 뿐) **`sg` 없이 직접 실행해야 한다.** 이걸 모르면 E7
   실패를 코드 회귀로 오인한다 — 실제로 이번에 한 번 오인했다가 transcript를 읽고 정정했다.

### 0.21 첫 credentialed KIS 수집 — 실데이터가 들어왔고, 결함 5건과 벽 1건을 만났다 (2026-08-23)

§0.15가 미뤄둔 운영 activation (1)~(3)을 실제로 밟았다. **`--execute`가 KIS를 호출해
Raw를 커밋하고 정규화까지 성공했다.** 이 저장소에서 실데이터가 파이프라인을 통과한 것은
처음이다. DB publication 직전에서 멈췄고, 그 원인은 코드가 아니라 미등록 권리다.

**들어온 데이터 (2026-08-19분).**
`raw/provider=kis/market=kr/date=2026-08-19/batch=54421e32-...` 31파일 — calendar 1,
기업행사 7종, ETF11 시세와 reference. 정규화 결과는
`provider=kis-normalized/.../batch=4140c8d1-...`에 `bars/calendar/corporate-actions/reference`.

**§4.2-3 소유자 결정이 실측으로 해소 방향이 잡혔다.** 그 항목은 "KSD 비-bonus 기업행사가
ETF11에 실제로 발생하면 일일 실행이 닫힌다, 다만 발생 여부는 미확인"이었다. 이번 응답의
행 수는 dividend 0, merger-split 0, capital-decrease 0, reverse-split 0,
paidin-subscription 0, **bonus 1, paidin-record 1**이다. 즉 (a) **dividend는 실제로 비어
있었다** — 저장소가 추정한 "ETF는 배당이 아니라 분배금" 쪽이 맞는 방향이고, (b) non-bonus인
`paidin-record`가 1행 있었는데도 **정규화가 성공했다.** whole-market 응답의 타 발행사 행을
ETF11+대상일 필터가 정상적으로 걸러냈다는 뜻이다. 하루치 관측이므로 결정을 철회하지는
않되, "매일 터진다"는 전제는 성립하지 않는다.

**막힌 지점: `data_entitlements` 테이블이 비어 있다.** publication이
`PIPELINE_FAILED`(phase=publication)로 실패한다. §4.1이 "DB entitlement 등록은 별도 운영
provisioning"이라 적어둔 그 단계이며 결함이 아니다. **다만 여기서 멈췄다** —
`provision-entitlement.sh register`는 `lifecycle == "PENDING"` 레코드를 요구하는데
`configs/data-rights/kis.entitlement.json`은 이미 `ACTIVE`다. 통과시키려면 lifecycle을
PENDING으로 바꾼 사본을 만들어야 하는데 그것은 **검증기를 만족시키려 권리 상태를 위조하는
것**이고, `activate`의 activation-date도 소유자가 정할 값이다. 권리 증빙의 출처를 에이전트가
만들지 않는다. **소유자 작업으로 남긴다.**

**고친 결함 5건 — 전부 "작성됐으나 실행된 적 없음".**

| 커밋 | 결함 |
|---|---|
| `afa3e01` | `db_psql`이 컨테이너 안에 없는 `$POSTGRES_DB`를 읽어 `-d`가 비었고 libpq가 사용자명으로 폴백 → `database "migration_owner" does not exist`. 공유 헬퍼라 `register-dataset-version.sh`·`provision-entitlement.sh`도 같이 깨져 있었다 |
| `afa3e01` | snapshot SQL 9줄이 `$"..."`(로케일 번역 문법)이라 `\n`이 리터럴로 남아 psql 구문 오류 |
| `afa3e01` | `db_psql`에 `RANGE_RAW_BATCH_ID` 자리표시자 누락 — compose 전체 파싱이 무관한 Stage5 서비스에서 중단 |
| `3962f9d` | 상한을 `1_000_000`으로 써서 bash `[`가 `integer expected`로 죽고 **모든 실행이 "너무 크다"로 거부**됐다 |
| `e3d1739` | `backfill-production.sh`의 자체 compose 배열에도 같은 자리표시자 누락 |

**그리고 릴리스 배포로는 코드가 반영되지 않는다는 것을 늦게 알았다.**
`deploy-production-release.sh`는 소스를 `/opt/lagrange/releases/<commit>/`에 복사하고
`current`를 옮길 뿐 **이미지를 재빌드하지 않는다.** 컨테이너로 도는 Rust 워커는 2026-08-19
빌드 그대로였고, 그래서 `INVALID_CONFIG`의 원인을 최신 소스에서 찾느라 한참 헤맸다 —
재현 테스트가 통과한 것도 최신 소스로 돌렸기 때문이다. 오늘 고친 5건이 전부 셸 스크립트라
문제가 드러나지 않다가 컨테이너 안 Rust에 도달하자마자 튀어나왔다.
`build-production-images.sh --apply`로 재빌드하니 `INVALID_CONFIG`가 사라졌다. (**정정:** 빌드 목록은 11개지만 `reverse-proxy`는 digest-pin된 업스트림 이미지라 빌드 대상이 아니다 — 실제로 만들어진 것은 **10개**다.)

**정정:** 이 절의 초판은 "이미지에 소스 커밋 라벨이 없다"고 적었으나 **틀렸다.** 조회할 때
엉뚱한 이미지(nginx 베이스)를 지목한 실수였다. `data-pipelines/collectors/Dockerfile:31`이
`LABEL org.opencontainers.image.revision`과 `ENV LAGRANGE_CODE_COMMIT`을 모두 박고 있고,
실제로 `research-worker`·`api-server` 이미지에서 값이 확인된다. 따라서 진단 수단은 처음부터
있었고, 내가 그것을 쓰지 않아 낡은 바이너리를 못 알아본 것이다. 다음 세션은 컨테이너 동작이
소스와 어긋나 보이면 **먼저** 다음을 확인할 것:

    docker image inspect <image> --format '{{index .Config.Labels "org.opencontainers.image.revision"}}'

**두 번째 정정 (§0.23 리뷰):** 위에서 "`db-migrate`만 라벨이 없다"고 적은 것도 **틀렸다.**
라벨을 설정하는 Dockerfile은 세 개뿐이다(`crates/api-server/Dockerfile`,
`crates/job-queue/Dockerfile.backtest-runner`, `data-pipelines/collectors/Dockerfile`). 즉
빌드된 10개 중 **라벨이 있는 것은 4개**(api-server, research-worker, nt-backtest-worker-1/2)
뿐이고 **web·db-migrate·db-role-bootstrap·candidate-runner·recommendation-runner·
paper-scheduler 6개에는 없다.** 위에서 권한 진단 수단이라고 적은 그 명령이 함대의 다수에는
쓸 수 없다. 오늘 16:30 스냅샷 쿼리를 실행할 `db-migrate`도 그중 하나다.

그리고 릴리스를 배포해도 이미지는 자동으로 따라오지 않으므로 **배포 후 이미지 커밋과
릴리스 커밋이 어긋난 상태가 정상적으로 발생한다** — 이를 알려주는 검사는 없다.

**timer는 현재 릴리스로 재설치했다.** 처음 설치분이 옛 커밋(`b0576c8`)을 가리키고 있었고,
`--replace-existing`이 새 유닛을 넣으면서 **옛 유닛을 지우지 않아 둘 다 enabled**였다. 옛
유닛을 제거하고 `lagrange-kis-daily-e3d1739.timer`만 남겨 가동했다(다음 실행 16:30 KST).
entitlement가 등록되기 전까지 그 실행은 publication에서 fail-closed로 멈춘다.

---
### 0.22 내 수정이 main을 두 번 빨갛게 만들었고, 둘 다 어제 배선한 검사가 잡았다 (2026-08-23)

§0.21의 ops 수정 세 건(`afa3e01`, `3962f9d`, `e3d1739`)이 CI를 연속 실패시켰다. 두 원인 모두
**어제(§0.19) CI에 배선한 검사가 잡아낸 것**이다. 배선 첫 주에 실제 회귀를 두 건 잡았으니
그 작업의 값은 증명된 셈이다.

**1. `policy` 실패 — 고정된 SQL 술어가 깨졌다 (`cbb7357`).** `$"..."`를 `$'...'`로 바꾸면서
ANSI-C 인용이 SQL 작은따옴표를 전부 `\'`로 이스케이프하게 만들었고,
`scripts/ops/static-check.sh:613`이 고정 문자열로 찾는 `fetch_mode='credentialed'`가
매칭되지 않았다. 그 검사는 스냅샷이 credentialed 발행분만 세는지 지키는 것이라, 조용히
넓어지는 것을 막는 게 존재 이유다. **이스케이프를 다시 손보는 대신 quoted heredoc으로
바꿔 이 결함 계열 자체를 없앴다** — 개행과 작은따옴표가 모두 리터럴이라 로케일 번역 함정도
이스케이프 함정도 재현할 수 없다.

**2. `web` 실패 — e2e 하나가 CI에서만 깨졌다 (`be0922a`).** §0.19에서 e2e 7개를 전부
배선했는데, 배선 전 로컬 36/36을 확인했음에도 CI에서 `recommendations.spec.ts` 하나가
Playwright strict mode 위반으로 실패했다. `getByRole("status", …)`가 요소 2개에 매칭된다 —
`RecommendationRunForm`이 방금 제출한 run의 status를, `recommendations/page.tsx:109`가
`activeRun`의 status를 각각 렌더하기 때문이다. 둘 다 정상 동작이고, **둘이 동시에 pending인
순간에만** 모호해진다. 로컬은 빨라서 하나만 걸렸고 CI는 느려서 둘 다 걸렸다. 즉 이 테스트는
처음부터 모호했고 **CI에서 돌지 않아 드러나지 않았을 뿐**이다.

선택자를 폼이 속한 region으로 좁혔다. `.first()`로도 해소되지만 그건 제출이 아무 일도 하지
않았을 때 기존 `activeRun` status에 매칭돼 통과할 수 있어 **더 느슨해진다** — 이 단언의
목적이 "제출이 run을 만들었다"이므로 region 범위가 맞다. 로컬 재확인 36/36, CI green.

**기록해 둘 습관 하나.** 두 사고 모두 "로컬에서 통과했으니 됐다"가 틀린 경우였다. §0.19에서
"배선 전에 먼저 실행한다"는 규칙을 세웠는데, 그것만으로는 부족하고 **로컬 통과는 CI 통과의
증거가 아니다**. 특히 타이밍에 의존하는 e2e는 느린 러너에서만 드러나는 모호성을 갖는다.

---
### 0.23 §0.21 정정 — "첫 수집"도 "entitlement 차단"도 사실이 아니었다 (2026-08-23)

§0.20~§0.22를 독립 사실검증에 걸었다. 대부분의 수치·SHA·file:line·가드 동작은 재현됐지만
**§0.21의 서사 부분 두 건이 거짓**이었고, 그중 하나는 소유자에게 잘못된 다음 행동을
지시하고 있었다. 둘 다 직접 재확인했다.

**① "실데이터가 파이프라인을 통과한 것은 처음이다" — 거짓.** 나흘 앞선 2026-08-18에
credentialed 수집이 **DB publication까지 전부 성공**했다. 직접 조회한 `data_batches`:

    KRX|KR|EOD|2026-08-18|credentialed|2026-08-18 16:08:15+00
    KRX|KR|REFERENCE|2026-08-18|credentialed|2026-08-18 16:08:15+00
    KRX|KR|CALENDAR|2026-08-18|credentialed|2026-08-18 16:08:15+00
    KRX|KR|CORPORATE_ACTIONS|2026-08-18|credentialed|2026-08-18 16:08:15+00

Raw manifest의 첫 항목도 `date=2026-08-18`, `mode=credentialed`다. 08-19 종가가 08-18
종가에서 `prdy_vrss`만큼 정확히 이어지는 것도 확인됐다. §0.21의 제목과 "처음" 주장, 그리고
같은 내용을 반복한 BM 노트를 철회한다. **§0.15(:496,:519)의 "첫 credentialed 실행은 아직
안 했다"도 같은 근거로 틀렸다** — 내가 만든 오류가 아니라 물려받아 증폭한 오류다.

**② "막힌 지점은 빈 `data_entitlements`다" — 인과가 틀렸다.** 그 테이블은 지금도 비어
있지만 **08-18 publication이 성공하던 시점에도 똑같이 비어 있었다.** 비어 있다는 사실은
맞고 원인 지목이 틀렸다. 실제 원인을 재실행으로 확인했다:

    {"error_code":"PRICE_CURATION_FAILED","phase":"publication","class":"permanent",
     "message":"price curation failed"}

`WorkerError::Curation(CurateError)` — **Curated 생성 단계**이지 권리 검사가 아니다.
(앞서 3일치를 한 번에 넘겼을 때는 `PIPELINE_FAILED`로 보였는데, 1일치로 좁히니 더 정확한
코드가 드러났다.)

`data_entitlements`가 무의미한 것은 아니다. DB 함수 `public.resolve_price_dataset_entitlement`
(`candidate_sink.rs:211`)와 `crates/auth`의 API 권한 게이트가 읽는다. 즉 **candidate/Curated
승격 경로와 사용자 화면에는 필요하고, 오늘의 EOD publication을 막은 것은 아니다.** §4.2-4는
유지하되 "지금 이것 때문에 막혀 있다"는 표현을 철회한다.

**어느 CurateError인지는 아직 모른다.** 임시 sudo를 이미 회수해 `/var/lib/lagrange/data/curated`를
읽을 수 없다. 추측하지 않고 미확인으로 남긴다.

**③ 그 외 정정.**
- §0.19 "나머지 12개는 operator 실행": `6d54f59`가 static-check 12개를 전부 배선했으므로
  남는 것은 **10개**이고, 그중 3개는 `scripts/ops/static-check.sh`가 직접 실행하므로 실제
  operator 전용은 **7개**다. "22개 중 3개 배선"도 정확히는 2개다(세 번째 CI 스텝
  `validate.sh --self-test`는 그 22개에 속하지 않는다).
- §0.20 "기준 트리 `3ddf1c1`": 게이트 아티팩트는 `2ec0460`(콜백 수정) 커밋 **39초 전**에
  발행됐다. `APPROVED`는 `3ddf1c1` + 미커밋 수정 + 주입된 `LAGRANGE_AUTH0_*`의 결과이며
  **트리 `3ddf1c1`만으로는 재현되지 않는다.** 판정 자체는 진짜다.
- §0.18 제목 "결함 8건" vs 본문 6 MAJOR + CI 1 = 7. 8번째는 특정되지 않는다.
- §0.21의 timer 이름 `e3d1739`는 이후 `cbb7357`로 교체됐다. 더 중요한 것은 **같은 중복
  유닛 문제가 `lagrange-kis-backfill-*` 3세대에 그대로 남아 전부 enabled**라는 점이다.
- §0.18 "236커밋 뒤"는 237이다.

**④ 과잉주장 하나를 특히 철회한다.** §0.21은 08-19 dividend가 0행인 것을 "ETF는 배당이
아니라 분배금" 추정의 근거로 삼았다. 그 응답은 **whole-market 질의**라 "ETF가 배당을 안
준다"와 "그날 아무 발행사도 배당 기준일이 아니었다"를 구분하지 못한다. 결정적 반증이 바로
옆 디렉터리에 있었고 열어보지 않았다 — **08-18 dividend 응답에는 5행이 있다**(덕양에너젠, SK,
SK1우, 포스코인터내셔널, 케이비발해인프라, 전부 `record_date 20260818`, ETF11 코드는 없음).
즉 dividend는 비는 날도 있고 안 비는 날도 있으며, ETF11이 걸러지는 이유는 **필터가 동작하기
때문**이지 응답이 항상 비어서가 아니다. §4.2-3의 소유자 결정은 이 정정으로 오히려 **더**
필요해진다.

**이 절이 남기는 규칙.** 두 밤 동안 내가 STATUS에 쓴 거짓 주장이 이것으로 네 건째다
(§0.17 writer 주장, §0.21 이미지 라벨, §0.21 "처음", §0.21 entitlement 인과). 넷 다 **한
디렉터리 옆이나 한 쿼리 거리에 반증이 있었는데 확인하지 않고 단정한** 경우다. 새 사실을
쓸 때는 반증이 될 수 있는 가장 가까운 곳을 먼저 열어볼 것.

### 0.24 `PRICE_CURATION_FAILED` 규명 — 이 파이프라인은 이틀치를 발행할 수 없다 (2026-08-23)

§0.23이 "어느 CurateError인지는 모른다"로 남긴 것을 재현으로 확정했다. **추측이 아니라
실제 코드를 실제 데이터에 돌려서 얻은 변종이다.**

    NonCanonicalNormalizedBatch {
      reason: "cumulative curation inputs contain conflicting instrument masters" }

실패 지점은 `curation_inputs_from_raw_entries`(`curate.rs:1208`)이며 **`curate_generation`에
도달하기 전**이다. Curated 트리에 version=3이 없는 것과 일치한다.

**재현 방법.** sudo를 회수한 상태라 `/var/lib/lagrange/data`를 직접 못 읽는다. `/data`를
마운트한 컨테이너로 raw 2배치(36파일)와 curated 트리(68파일)를 읽기 가능한 위치로 복사한
뒤, `market-data`에 일회용 통합 테스트를 두어 worker의 누적 큐레이션 블록
(`worker.rs:2626~2740`)을 그대로 재현했다. 배포된 worker 이미지의 revision은 `e3d1739`이고
`git diff e3d1739..85e5774 -- crates/market-data data-pipelines/collectors`가 **비어 있으므로**
큐레이션 코드는 이미지와 워크트리가 동일하다 — 재현이 프로덕션에 대해 유효하다.
(테스트는 하드코딩 경로를 담고 있어 커밋하지 않았다.)

**인과 사슬 — 네 단계 전부 확인했다.**

1. KIS normalized `reference.json`의 instrument에는 `listed_at`이 **없다**(11개 중 0개).
   프로덕션 두 배치 모두, 그리고 저장소 픽스처
   `tests/fixtures/kr-etf/contract/reference-response.json`도 2개 중 0개다.
2. 그래서 `curate.rs:1127`이 `listed_at`을 `calendar_first_session`으로 폴백한다.
3. `calendar_first_session`은 `sessions.min().unwrap_or(entry.date)`(`curate.rs:1073`)인데,
   KIS `chk-holiday`는 요청한 날짜로 정규화되므로 **각 배치의 calendar에는 자기 날짜
   세션 하나뿐**이다(08-18 배치 → `[2026-08-18]`, 08-19 배치 → `[2026-08-19]`, 확인함).
4. 결과적으로 배치마다 `listed_at`이 자기 날짜가 된다. `curation_inputs_from_raw_entries`는
   모든 배치의 instrument master가 **완전히 같을 것**을 요구하므로 fail-closed 된다.

두 Instrument 레코드를 직접 출력해 대조했다. **`listed_at` 한 필드만 다르고 나머지는 전부
같다:**

    A = Instrument { instrument_id: 069500.KRX, name: "KODEX 200", asset_class: Etf,
        ..., listed_at: TradingDate(2026-08-18), ... }
    B = Instrument { instrument_id: 069500.KRX, name: "KODEX 200", asset_class: Etf,
        ..., listed_at: TradingDate(2026-08-19), ... }

**영향 범위 — 이것이 출시를 막는 벽이다.** 날짜가 2개 이상인 누적 큐레이션은 **항상**
실패한다. 즉 이 파이프라인은 **첫날만 발행할 수 있고 둘째 날부터 영구히 실패한다.**
관측된 이력과 정확히 일치한다 — 08-18은 version=2로 발행됐고(`source_batches` 1개),
08-19 이후는 전부 `PRICE_CURATION_FAILED`. `class:"permanent"`라 재시도로는 절대 풀리지
않는다.

**왜 테스트가 못 잡았나 (§0.19와 같은 종류의 공백).** 다중 배치 누적 큐레이션 테스트는
**이미 있다** — `crates/market-data/tests/price_publication_evidence.rs:247`이 2개 배치를
넘겨 성공을 단언한다. 통과하는 이유는 `fixture_entry`(:11)가 **두 배치에 완전히 같은
calendar 바이트**(`kr-etf/2020-01-31/calendar.json`, 세션 여러 개)를 넣기 때문이다. 그래서
`calendar_first_session`이 양쪽 동일 → master 동일 → 검사 통과. 픽스처는 프로덕션의
"`listed_at` 없음"은 재현하지만 **"배치마다 자기 날짜 세션 하나뿐"은 재현하지 않는다.**
정작 `curation_inputs_from_raw_entries`의 doc 주석(`curate.rs:1203`)은 "KIS는 chk-holiday를
요청 날짜로 정규화하므로 단일 배치의 calendar로는 부족하다"고 **이미 적고 있다.** 코드가
아는 사실을 픽스처가 반영하지 않아, 세션은 배치 간 병합하면서 그 세션에서 파생된
`listed_at`은 배치별 동일성을 요구하는 자기모순이 검출되지 않았다.

**아직 하지 않은 것 — 수정.** 원인은 확정이지만 고치는 방법은 설계 판단이 섞인다.
`listed_at`은 `NotListed { instrument, date }` 게이트의 입력이므로, 값을 바꾸면 어떤 바가
거부되는지가 바뀐다(원칙 6: PIT 증거를 지어내지 않는다). 이 절은 **원인 기록까지만**이고
수정은 별도로 판단한다. 같은 영역에서 다섯 번째 조사이고, §0.23이 남긴 규칙대로
"반증이 될 수 있는 가장 가까운 곳을 먼저 연다"를 지켰다 — entitlement 참조 불일치, curated
트리 손상, calendar provenance 불일치, instrument master 원본 불일치, `BatchAlreadyCurated`
다섯 후보를 **각각 데이터나 코드로 제거한 뒤** 재현에 도달했다.

**수정 (`b67ae1b`).** 폴백을 **병합된 세션 집합**에서 유도하도록 바꿨다 — 배치가 아니라
**세대(generation)의 속성**이 된다. `curation_inputs_from_raw`는 `None`을 넘기는 얇은
래퍼가 되어 **단일 배치 동작은 바이트 단위로 그대로**이고, 따라서 이미 발행된
version=1/2의 의미도 움직이지 않는다.

의도적으로 하지 **않은** 선택: instrument별 `min(listed_at)` 병합. 그렇게 하면 한 배치는
진짜 상장일을 주고 다른 배치는 폴백을 주는 불일치를 **조용히 받아들이게** 되는데, 지금은
그것이 fail-closed 된다. 진짜 `listed_at`을 가진 종목은 계속 엄격하게 비교된다.

**이 수정이 PIT 증거를 새로 지어내지 않는 근거.** `listed_at`은 **curated 산출물에 전혀
저장되지 않는다** — `manifest.json` 스키마에도, 어떤 parquet에도 없다(실제 version=2
manifest로 확인). 큐레이션 시점 `NotListed` sanity 게이트의 입력일 뿐이므로, 이 변경은 그
경계를 "한 배치"에서 "지금 큐레이션하는 세대"로 넓힌 것이고 그것이 올바른 스코프다.

**회귀 테스트** `crates/market-data/tests/cumulative_curation_single_session_calendars.rs`는
프로덕션의 **두 조건을 모두** 재현한다(배치당 세션 1개 + `listed_at` 0개). 수정 전 트리에서
`NonCanonicalNormalizedBatch`와 **동일한 reason 문자열로 실패**하는 것을 먼저 확인한 뒤
수정했다. 기존 다중 배치 테스트는 "calendar가 일치할 때"를 지키므로 건드리지 않았다.

**검증.** 실제 08-18/08-19 배치로 하네스를 다시 돌려 `curate_generation`이 **version=3**을
두 source batch로 생성하고 `last_session == anchor.date`(2026-08-19)임을 확인했다. 공통
게이트: fmt/clippy 통과, `cargo test --workspace --all-targets --all-features --no-fail-fast`
**1904건 통과 / 실패 0**(QA DB + `PYTHON=nt/.venv/bin/python` 필요), CI `policy` job의 정적
검사 전부 통과.

**아직 프로덕션 미검증.** 이미지 재빌드와 08-19 재실행이 남았다. version=3이 실제로 생기고
DB publication이 성공하기 전까지 이 벽은 "원인 수정, 운영 미확인"이다.

**부수 발견 — 진단 가능성 결함.** `CurateError`는 변종이 약 30개인데 worker가 전부
`PRICE_CURATION_FAILED` + `"price curation failed"` 한 줄로 접는다
(`research-worker.rs:709`). 변종 이름조차 남지 않아 이번 규명에 컨테이너 복사와 일회용
하네스가 필요했다. 변종 이름과 구조화된 필드(모두 우리가 만든 문자열이며 provider 응답
본문이 아니다)는 노출해도 KIS 안전 경계를 침범하지 않는다. §4.3에 등재한다.


### 0.25 §0.24 수정의 운영 검증 — 큐레이션 벽은 뚫렸고, 그 뒤에 두 개가 더 있었다 (2026-08-23)

소유자가 3시간 한정 sudo를 발급해 §0.24 수정을 운영 호스트에 반영했다. 지난번 발급의 결함
두 개(회수 유닛이 `/run`에 있어 재부팅하면 사라짐, `OnActiveSec`을 `daemon-reload`가 재기준화)를
고쳐 유닛을 `/etc`에 두고 **절대 시각** `OnCalendar`를 썼다.

**세 가지가 서로 어긋나 있었다.** 타이머가 실행하는 릴리스는 `cbb7357`, worker 이미지는
`e3d1739`, main은 `9b4a175`였다. `cbb7357..9b4a175` 사이에 큐레이션뿐 아니라 **운영 스크립트도
바뀌었으므로**(마감 가드 `7f72d39`, `lib/db.sh` `ccea9c2`) 셋 다 갱신했다. 이것이 §0.23이
"릴리스 커밋·이미지 커밋·타이머 대상이 일치하는지 자동 검사가 없다"로 남긴 항목의 실제 비용이다.

**① 큐레이션 수정은 운영에서 동작한다 — 확인.** `/var/lib/lagrange/data/curated/datasets/krx_eod_bars/`에
**`version=3`이 생성됐다.** `source_batches`가 08-18(`655f5f30`)과 08-19(`4140c8d1`) **두 개**이고
`bar_count=22`, artifacts 33개다. 수정 전에는 이 지점에서 영구 실패했다. 이미지 라벨
`org.opencontainers.image.revision`이 `9b4a1750ef...`임을 실행 전에 확인했다(§0.21의 낡은
바이너리 함정을 이번에는 밟지 않았다).

**② 다음 벽 — entitlement. 이번에는 DB가 직접 말했다.** PostgreSQL 로그에:

    ERROR:  price dataset requires one exact active entitlement
    CONTEXT: PL/pgSQL function public.resolve_price_dataset_entitlement(text,date,date) line 26

원장 `candidate_raw_batch_publications`에 08-19 배치가 **내 실행 시각(06:07:08Z)에** 기록됐다:
`state=BLOCKED reason_code=ENTITLEMENT_INACTIVE rights_first_date=2026-08-18
rights_last_date=2026-08-19`. **누적 창이 정확히 계산됐다는 증거이며**, 수정 전에는 큐레이션이
먼저 죽어 이 지점에 도달조차 못 했다. §4.2-4는 이제 추정이 아니라 **DB가 명시적으로 요구하는
차단 항목**이다. (§0.23이 인과를 잘못 지목했던 그 테이블이 맞지만, 이번엔 근거가 다르다 —
그때는 "비어 있다"는 관찰뿐이었고 지금은 함수가 거부하는 로그가 있다.)

**③ 아직 규명 못 한 것.** 그 뒤 08-19에서 `PIPELINE_FAILED`(phase=publication,
batch_id=`4140c8d1`, class=permanent)가 남는다. **어느 변종인지 모른다.** 배제한 것:
`PublicationBundle::from_raw`(두 배치 모두 로컬 통과), `validate_bundle`(두 배치 모두 통과),
`PublicationState::Partial`(`data_batches`·`trading_calendars`·`trading_calendar_versions`
전부 08-19 행 0건), SQL 거부(해당 실행 구간 PostgreSQL 로그에 entitlement 외 에러 없음),
신규 KIS 호출(raw 디렉터리에 오늘 생성된 배치 없음). **추측하지 않고 미확인으로 남긴다.**

**④ 그래서 진단 가능성을 먼저 고쳤다 (`485c937`, §4.3-7).** 코드 역추적이 여기서 막힌 것이
§0.24에 이어 **두 번째**다. `PIPELINE_FAILED`와 `PRICE_CURATION_FAILED`가 각각 서른 개 남짓
변종을 고정 문장 하나로 접는 것이 원인이므로, 변종 이름을 담는 `detail` 필드를 추가했다.
provider 전송 텍스트를 인용할 수 있는 `IngestError`와 sqlx 계열은 payload 없이 이름만,
우리가 만든 문자열인 `SinkError::Conflict/Invariant`는 그대로 노출한다. `PublicationError`는
exhaustive match라 변종이 늘면 컴파일 에러가 난다. KIS 경계는 넓히지 않는다.

**⑤ 부수 확인 — 중복 유닛 결함은 kis-daily에도 있다.** `install-kis-daily.sh --apply`는 새
세대를 설치하면서 **이전 세대를 비활성화하지 않는다.** 설치 직후 `cbb7357`과 `9b4a175`
타이머가 **동시에 16:30 발사 예정**이었고, 직접 `disable --now`로 정리했다. `--replace-existing`은
같은 이름의 기존 유닛 파일에만 관여하므로 커밋 접미사가 바뀌면 도움이 되지 않는다.

**⑥ §0.23의 한 문장을 정정한다.** "`lagrange-kis-backfill-*` 타이머 3세대가 전부 enabled"는
**지금 사실이 아니다** — `systemctl list-unit-files`에서 세 개 모두 `disabled`다. 언제 그렇게
됐는지는 특정할 수 없으므로(내가 이번 세션에 끈 것은 `lagrange-kis-daily-cbb7357.timer`뿐이다)
"현재 disabled"라는 관찰만 기록한다.

**⑦ 운영 지식 하나.** `deploy-production-release.sh --apply`의 `--env-source` 기본값은
저장소 체크아웃 안의 `.env`인데, 스크립트는 그 **부모 디렉터리가 root 소유일 것**을 요구한다.
사용자 소유 체크아웃에서는 항상 거부되며 메시지는 `install-root ancestor must be root-owned`라
install-root 문제처럼 읽힌다(검사 함수가 두 경로에 공유되고 메시지가 하드코딩이다).
root 소유 보호 사본 `/etc/lagrange/compose.env.pending`을 명시해야 한다 — 내용은 sha256으로
동일함을 확인했다.


### 0.26 세 번째 벽 — 같은 원인이 DB 계층에서 한 번 더 (2026-08-23)

§0.25-③이 "어느 변종인지 모른다"로 남긴 것을, 바로 앞 커밋에서 넣은 `detail` 필드가
**재실행 한 번에** 알려줬다. 계측이 즉시 값을 했다.

    "detail": "Sink(stage=Publish, SinkError::Conflict:
               calendar source version differs for KRX kis-chk-holiday-v1:schema-1)"

**검사 지점.** `lock_and_verify_source_versions`(`sink.rs:570`)가 강제하는 것은
**`(exchange, source_version)` 하나에 `content_sha256`이 정확히 하나**라는 불변식이다:

    SELECT EXISTS(SELECT 1 FROM trading_calendar_versions
     WHERE exchange=$1 AND source_version=$2
       AND (source <> $3 OR timezone <> $4 OR content_sha256 <> $5))

**증거.**

| | `calendar.json` sha256 | source_version |
|---|---|---|
| 08-18 (발행 성공) | `96624dabde9e1dd7…` — `trading_calendar_versions`에 저장된 값과 일치 | `kis-chk-holiday-v1:schema-1` |
| 08-19 | `eaf6e6be10f54aca…` **다름** | `kis-chk-holiday-v1:schema-1` **동일** |

**§0.24와 같은 원인 계열이다.** KIS `chk-holiday`는 요청한 날짜로 정규화되므로 매일의
calendar 문서가 다르다. 그런데 `source_version`은 `calendar_id`(`kis-chk-holiday-v1`)와
`schema_version`(1)에서만 나오고 둘 다 상수다. DB는 "source version 하나 = 불변 문서 하나"로
모델링하고 있는데 — 이는 KRX가 발행하는 연간 달력처럼 **버전이 찍힌 문서**를 전제한 설계이며,
벤더가 발행된 달력을 몰래 바꾸는 것을 잡아내는 좋은 불변식이다 — **날짜별로 생성되는 KIS
소스는 이 전제를 원리적으로 만족할 수 없다.** 그래서 둘째 날에 반드시 충돌한다.

**즉 파이프라인은 여전히 이틀치를 발행하지 못한다.** §0.24를 고쳐 Curated 생성(version=3)까지는
갔지만, canonical EOD publication이 DB에서 막힌다.

**두 벽은 독립이다.** 실행 순서상 `recover_price_publications`의 entitlement 거부(§0.25-②)가
먼저 나오고 그 다음 날짜별 publish에서 이 충돌이 난다. 전자는 **candidate/price 승격** 경로를,
후자는 **canonical EOD publication**(`data_batches`)을 막는다. **둘 다 풀려야 둘째 날이 발행된다.**

**고치지 않았다 — 설계 판단이다.** 후보는 최소 셋이고 셋 다 PIT 증거의 의미를 건드린다:
(a) `source_version`을 세션 날짜까지 포함하도록 유도해 날짜마다 다른 버전으로 취급,
(b) KIS 달력을 "버전이 찍힌 문서"가 아닌 별도 모델로 분리,
(c) 불변식을 `(exchange, source_version, session_date)` 단위로 완화.
(c)는 벤더가 같은 날짜의 달력을 바꿔치기하는 것을 못 잡게 되므로 이 불변식이 원래 지키려던
것을 잃는다. (a)는 "source version"이 무엇을 뜻하는지를 재정의하는 것이다. 원칙 1·4·6에
걸리므로 **소유자 결정으로 등재하고 여기서는 원인 기록까지만 한다.**

**이 절이 확인해 주는 것.** §0.24의 부수 발견(진단 가능성)을 먼저 고친 판단이 옳았다.
같은 벽에 두 번 부딪힌 뒤 계측에 30분을 썼고, 그 다음 원인 규명은 **재실행 한 번**으로 끝났다.
앞선 두 번은 각각 컨테이너로 Raw를 복사하고 일회용 하네스를 빌드해야 했다.


### 0.27 entitlement 등록 실행 — 결함 2건을 넘었고, 참조 불일치 1건에서 멈췄다 (2026-08-23)

소유자가 §4.2-4를 **(a)안, 활성화 날짜 2020-01-31**로 확정해 실행했다. 등록·활성화는
성공했다(`data_entitlements` 1행, `status=ACTIVE`, `2020-01-31..9999-12-31`,
`managed_by=00000000-0000-4000-8000-000000000042`). 다만 **경로에서 결함 2건을 만났고 둘 다
고쳤으며, 세 번째 불일치에서 소유자 결정이 한 번 더 필요해졌다.**

**결함 ① 승인된 권리 문서의 sentinel을 검증기가 거부했다 (`86e6577`).**

    entitlement: effective_until is not a real date

`configs/data-rights/kis.entitlement.json`의 `effective_until`은 무기한 sentinel
`9999-12-31`인데, `valid_date`가 `date -u -d`로 라운드트립했다. GNU date는 오프셋이 적용되면
그 날을 표현하지 못한다 — `date -u -d 9999-12-31`은 실패하고, `-u`를 빼면 **양수 오프셋 존에서만**
통과한다(Asia/Seoul 성공, UTC·America/Sao_Paulo 실패, 셋 다 실측). `9999-12-30`과 `5000-06-15`는
멀쩡히 통과하므로 **sentinel이 정확히 경계값**이고, 그것이 승인 레코드가 담고 있는 값이다.
달력을 산술로 검증하도록 바꿨다. `register-dataset-version.sh`에 **동일한 헬퍼와 동일한 결함**이
있어 함께 고쳤다. **레코드를 고치는 선택지는 없다** — 검증기를 만족시키려 승인된 권리 문서를
편집하는 것은 이 저장소가 다른 곳에서 이미 거부하는 실패 양식이다. 틀린 쪽은 검증기였다.
self-test가 못 잡은 이유: 픽스처가 `effective_until: "2026-12-31"`을 써서 **실제 레코드가
쓰는 바로 그 필드에서 프로덕션과 어긋나 있었다.** 이제 같은 sentinel을 쓰고, UTC와 그 양쪽
오프셋 존에서 달력 규칙을 고정한다.

**결함 ② 커밋에 성공하고도 실패를 보고했다 (`4bf67a2`).**

    ENTITLEMENT_APPLY 대신 → BLOCKED_EXTERNAL: database returned no entitlement row
    (그런데 data_entitlements 에는 정확한 행이 이미 커밋돼 있었다)

**동시에 참인 이 두 상태가 운영자 실패 중 최악의 모양이다** — 이미 써진 DB에 재시도를
유도한다. psql은 파일 전체에 대해 결과 행마다 한 줄을 내는데, 각 트랜잭션을 지키는
`SELECT pg_advisory_xact_lock(...)`이 void를 반환해 **빈 줄을 먼저** 찍는다. 파서가 `NR==1`을
읽어 그 빈 줄을 집었다. 원시 출력으로 확인했다:

    $
    2ac51ec7-78d9-4180-91c5-f37f2fb6ed68^IPENDING$

즉 두 헬퍼의 `--apply`는 **한 번도 성공한 적이 없다.** `--check`만 되는 이유는 그 쿼리가
advisory lock 없이 돌기 때문이다. 기대하는 열 개수를 가진 첫 줄을 집도록 공유 헬퍼
`db_row_field`로 바꿨다(두 스크립트 10곳, `register-dataset-version.sh`의 4열 readback 포함).
self-test는 DB를 쓰지 않아 끝단을 못 덮지만 **출력 모양은 고정할 수 있고** 이제 고정한다.

**③ 멈춘 지점 — 참조 불일치. 소유자 결정이 한 번 더 필요하다.** entitlement가 ACTIVE인데도
함수는 여전히 거부한다. `resolve_price_dataset_entitlement`는
`entitlement.contract_reference = p_contract_reference` **정확 일치**로 찾는데:

| | 값 |
|---|---|
| Raw 배치가 citing (`RESEARCH_ENTITLEMENT_REFERENCE`) | `operator-attestation://l1nnx/kis-readonly/2026-08-18` |
| 등록된 DB `contract_reference` (승인 레코드의 `document_reference`) | `repo://docs/decisions/0005-kis-personal-use-entitlement.md` |
| self-test 픽스처 | `operator-attestation://self-test/kis-readonly` |

**근본 원인은 한 필드가 두 역할을 겸하는 것이다.** `document_reference`는 "계약 문서가 어디
있는가"(해시도 그 ADR의 해시다)인데, 스크립트가 그것을 그대로 `contract_reference` —
"Raw 배치가 citing하는 키" — 로 쓴다. 둘은 다른 것이다. self-test 픽스처가
operator-attestation URI를 쓰는 것은 **설계된 형태가 후자**임을 시사한다.

08-18·08-19 Raw는 불변이고 이미 operator-attestation URI를 citing하므로, 설정만 바꾸는 것으로는
그 이틀을 살릴 수 없다. **어느 쪽이 권위인지는 권리 주장에 관한 결정이라 §4.2-6으로 등재하고
여기서 멈춘다** — 승인 레코드에 없는 참조로 권리를 등록하는 것을 에이전트가 지어내지 않는다.


### 0.28 네 번째 벽 — 코드 계약 테스트와 DB 스키마가 서로 모순한다 (2026-08-23)

소유자가 §4.2-6을 **(a)안 — operator-attestation URI로 등록**으로 확정해 실행했다.
`data_entitlements`에 두 번째 행을 만들고 활성화했다(`9e3c78cb-…`, ACTIVE,
`contract_reference = operator-attestation://l1nnx/kis-readonly/2026-08-18`, 문서 해시는
ADR-0005 그대로 유지해 문서 결속을 지켰다). **함수가 이제 해결된다:**

    select public.resolve_price_dataset_entitlement(
      'operator-attestation://l1nnx/kis-readonly/2026-08-18','2026-08-18','2026-08-19');
    -> 9e3c78cb-029b-41d2-89b1-c5641ac63ec1

행이 둘이 되어도 안전한 것을 먼저 확인했다 — `repos/entitlements.rs::load()`는 전체를
읽어 Vec에 담고, `recommendation/runner.rs:790`은 `EXISTS`이며, 함수는 참조로 필터한다.

**entitlement 벽은 뚫렸고 재검증도 통과해 훨씬 안쪽에서 멈췄다.**

    ERROR: insert or update on table "candidate_price_instrument_coverage"
           violates foreign key constraint
           "candidate_price_instrument_coverage_instrument_id_fkey"
    CONTEXT: PL/pgSQL function public.publish_candidate_price_publication(...) line 161

`candidate_price_instrument_coverage.instrument_id` → `instruments(id)` FK인데
**`instruments` 테이블이 0행이다.**

**그리고 그 테이블에는 프로덕션 writer가 없다.** `INSERT INTO instruments`는 저장소 전체에서
**테스트에만** 있다. 유일한 프로덕션 함수 `register_candidate_instruments`
(`candidate_sink.rs:280`)는 **호출처가 하나도 없다** — 테스트와, 아래 부정 단언뿐이다.

**모순이 명시적으로 코드에 박혀 있다.** `worker.rs:2927`의 계약 테스트 이름이
`cumulative_recovery_revalidates_blocked_price_and_does_not_require_candidate_catalog`이고
본문이 단언한다:

    assert!(!function.contains("register_candidate_instruments("));

즉 코드 쪽은 "고정 ETF price dataset은 candidate 카탈로그를 요구하지 않는다"를 **계약으로
고정**하고 있는데, DB 함수는 `v_inserted = 1`일 때 coverage 행을 넣고 그 FK가 `instruments`를
요구한다. **테스트 이름이 프로덕션에서 거짓이다.** 이 경로는 출하된 상태 그대로는 완료될 수
없다 — backfill 경로는 `candidate_sources_enabled`를 명시적으로 금지하므로
(`run_credentialed_backfill_session_dates_stream`), 카탈로그를 채울 유일한 경로와 상호
배타적이다.

**고치지 않았다 — 어느 쪽이 권위인지가 결정이다.** (a) price publication이 coverage를 쓰지
않도록 한다(코드 계약이 맞고 DB 함수가 과하다) (b) 고정 ETF 11종을 `instruments`에 등록하는
프로덕션 경로를 만든다(DB가 맞고 계약 테스트가 틀렸다) (c) FK를 완화한다 — 이는 coverage가
지키려던 참조 무결성을 잃는다. §4.2-7로 등재한다.

**오늘 벽 넷을 통과했고 넷 다 같은 성질이었다** — 단일 배치·단일 날짜를 전제한 설계가 둘째
날에 무너진다(§0.24 listing 폴백, §0.26 calendar source_version), 그리고 한쪽이 참으로
가정한 것을 다른 쪽이 강제한다(§0.27 참조 불일치, 이 절의 FK). 매번 **가장 가까운 반증을
먼저 열었고**, 매번 원인을 확정한 뒤에야 다음으로 갔다.


### 0.29 파이프라인이 처음으로 이틀치를 발행했다 — 그리고 벽 여섯 개는 전부 같은 모양이었다 (2026-08-23)

    data_batches
      2026-08-18 | CALENDAR, CORPORATE_ACTIONS, EOD, REFERENCE | credentialed
      2026-08-19 | CALENDAR, CORPORATE_ACTIONS, EOD, REFERENCE | credentialed   ← 신규

`exit=0`, `{"event":"published","phase":"canonical_publication","target_date":"2026-08-19"}`,
`outcome: backfilled`. 아침에 `PRICE_CURATION_FAILED` 한 줄로 시작한 문제가 닫혔다.

**각 수정이 의도한 자리에서 확인된다.**

| 수정 | 증거 |
|---|---|
| §0.24 큐레이션 폴백 | Curated `version=3` (source batch 2개, bar 22개) |
| §0.26/(나)안 달력 | `trading_calendar_versions`에 **같은 `source_version`으로 두 날짜**가 각자 다른 해시(`96624dab…`/`eaf6e6be…`)로 공존 |
| §4.2-7 instrument 등록 | `instruments` 11행, `candidate_price_instrument_coverage` 11행 |
| `0048` 재사용 바인딩 | `candidate_raw_batch_datasets`에 `reused_existing=false`(anchor)와 `true`(이전 날짜)가 **둘 다** |
| §0.27/§0.28 entitlement | 원장 두 날짜 모두 `PUBLISHED`, `ENTITLEMENT_INACTIVE` 소멸 |

**이 절이 남기는 진짜 교훈 — "둘째 날" 패턴.** 오늘 넘은 벽이 여섯인데 **여섯 다 같은 성질**이었다:
**하루치에는 맞고 이틀치를 표현할 수 없는 설계.** 우연이 아니라 이 시스템이 단일 배치·단일
날짜로 개발되고 그 상태로만 검증돼 온 결과다.

| # | 벽 | 하루치에서 왜 안 보였나 |
|---|---|---|
| 1 | 상장일 폴백이 배치별 (`curate.rs`) | 배치가 하나면 폴백도 하나 |
| 2 | 달력 `source_version`이 상수인데 문서는 날짜별 (`sink.rs`) | 문서가 하나면 충돌 상대가 없다 |
| 3 | `instruments` FK를 요구하면서 등록 경로가 제거됨 (`84e6ce1`) | — 이건 날짜와 무관한 자기모순 |
| 4 | 카탈로그 `listed_at`이 master에서 오면 윈도우 따라 드리프트 | 윈도우가 안 넓어지면 안 움직인다 |
| 5 | 재사용 바인딩 경로에 DB 전제조건 미갱신 (`f815f63`) | 하루치는 originate만 하고 reuse를 안 한다 |
| 6 | entitlement 참조가 두 역할을 겸함 | 발행이 한 번뿐이면 불일치가 드러날 기회가 없다 |

**다음에 이 시스템에서 "왜 어제는 됐는데 오늘 안 되지"를 만나면, 먼저 의심할 것은
"이 값이 배치 하나를 전제하는가"이다.**

**계측이 실제로 값을 했다.** §0.24와 §0.25에서 같은 벽에 두 번 부딪힌 뒤 `detail` 필드에
30분을 썼다. 그 다음 규명 세 건(§0.26 달력, FK, `0048` 바인딩)은 **재실행 한 번씩**으로
끝났다. 앞선 두 건은 각각 컨테이너로 Raw를 복사하고 일회용 하네스를 빌드해야 했다.

**내가 오늘 반복한 실수 둘.**
- **머지되어 닫힌 PR에 계속 푸시했다.** 그러면 CI가 돌지 않는다. PR #3에서 겪고 PR #4에서
  또 했다. 그 사이 커밋 두 개가 검증 없이 브랜치에 앉아 있었다.
- **`research-smoke.yml`이 별도 워크플로이고 `push: [main]`에서만 돈다는 것을 몰랐다.**
  `ci.yml` 8개 job만 보고 "green"이라고 여러 번 보고했고, 실제로는 머지 뒤 main이 빨개졌다
  (`6521db9`). 30분 넘게 지나서야 발견했다. **머지 후에는 `gh run list`로 워크플로 전체를
  확인한다** — `gh pr checks`는 PR에 붙는 것만 보여준다.

**정렬 상태 (2026-08-23 20:40 기준).**

| | |
|---|---|
| main / 이미지 | `6c2d18b` |
| 릴리스 / 타이머 | `66b2a8c` |

일일 경로 스크립트(`kis-daily-production.sh`, `backfill-production.sh`, `lib/`, compose)는
`66b2a8c..6c2d18b` 사이에 **변경이 없으므로** 내일 16:30 실행은 새 이미지로 정상 동작한다.
다만 셋을 일치시키려면 **내일 16:30 이전에** 릴리스·타이머를 `6c2d18b`로 옮겨야 한다
(`install-kis-daily.sh --apply`는 `Persistent=true` 때문에 16:30 이후 설치가 금지된다).

**적용된 마이그레이션.** 47(worker price entitlement attestation)과 48(price generation
reuse binding)이 함께 적용됐다 — 47도 미적용 상태였다.

**남은 것.** 08-20·08-21 미수집(다음 실행이 집어간다). §4.2의 소유자 결정 3건(수수료 필드,
Phase 4 우선순위, 기업행사 6개 클래스)은 그대로다. 기업행사 건은 이제 **실제로 터지는지
확인할 수 있다** — 발행이 되므로 다음 실행에서 드러난다.

**정정 (§0.31):** 바로 위 "다음 실행이 집어간다"는 **그날 저녁에 이미 깨졌다.** 16:30 타이머
실행이 실패해 08-20·08-21은 여전히 미수집이다.


### 0.30 출시 준비도 실측 — 데이터 경로는 열렸고, 그 위층은 아직 한 번도 돈 적이 없다 (2026-08-23)

§0.29 직후 "이제 출시를 앞둔 것이냐"는 물음에 답하기 위해 운영 상태를 **기억이 아니라 실측**했다.
답은 **아니다**. 오늘 연 것은 필요조건이지 출시가 아니다.

**지금 실제로 떠 있는 것은 데이터베이스 하나뿐이다.**

    docker ps → lagrange-station-postgres-1 | Up (healthy)

compose에 정의된 서비스는 14개다(`api-server`, `web`, `reverse-proxy`, `paper-scheduler`,
`recommendation-runner`, `candidate-runner`, `research-worker`, `nt-backtest-worker-1/2`,
`postgres`, `db-migrate`, `db-role-bootstrap`, `research-raw-init`, `research-schema-check`).
**사용자가 닿는 것은 하나도 돌지 않는다.** systemd 유닛도 없다 — `systemctl list-unit-files
'lagrange*'`에 있는 것은 kis-daily, kis-backfill 3세대, production-backup, tailscale-tls뿐이고
api/web/paper/recommendation 유닛은 **존재하지 않는다.** 설치된 적이 없다는 뜻이다.

**데이터와 상태.**

| | |
|---|---|
| EOD 발행일 | `2026-08-18`, `2026-08-19` — **2일** |
| `recommendation_runs` | **0** — 추천이 실데이터로 한 번도 계산된 적 없다 |
| `accounts` | **0** |
| `instruments` | 11 (오늘 최초 등록) |

**오늘 한 일의 정확한 위치.** 어제까지 데이터는 하루치에서 멈춰 있었고, 그래서 위층(추천·
Paper·화면)을 실데이터로 시험할 **수단 자체가 없었다.** 오늘 그 수단이 생겼다. 그것이
전부이며, 작지 않지만 출시는 아니다.

**남은 것, 순서대로.**

1. **운영 서비스 활성화** (§4.3-4, §4 항목 8) — role-scoped DB URL과 curated/raw volume을
   주입해 `api-server`/`web`/`paper-scheduler`/`recommendation-runner`를 띄운다.
   이것 없이는 사용자가 접속할 대상이 없다.
2. **추천 파이프라인 최초 실행** — 코드는 완성이고 테스트도 통과하지만 `recommendation_runs=0`
   이다. **실데이터로 한 번도 돌지 않았다.**
3. **데이터 축적** — 팩터·추천에 의미 있는 이력이 필요하다. 지금 2일이고 백필 승인은 §4.3-5다.
4. **게이트 재실행** — phase1 APPROVED는 08-22 기준이고 그 뒤 오늘 여덟 커밋이 들어갔다.
5. ~~**소유자 결정 5건**~~ **해소 (2026-08-23~24, §0.32·§4.2).**

**§0.29의 패턴이 여기에 주는 예보.** 오늘 무너진 여섯 개는 **전부 "두 번째로 해볼 때"**
드러났다. 위 1·2번은 각각 **"처음 해보는 것"**이다. 같은 밀도로 결함이 나올 것을 전제하고
계획하는 편이 맞다. "이제 거의 다 됐다"는 판단은 오늘 배운 것을 무시하는 것이다.

**권장 다음 순서: ①서비스 활성화 → ②추천 최초 실행.** 둘 다 현재 데이터로 착수 가능하고,
막히는 지점이 곧 다음에 알아야 할 것이다.


### 0.31 독립 출시 준비도 분석 — 타이머 첫 발사가 실패했고, 출시 스위치에 주인이 없다 (2026-08-23)

`3b24957` 기준 read-only 분석이다 — 그 뒤 `origin/main`은 문서 전용 커밋 `1150700`(§0.30)으로
앞서갔고 코드·동작 변경이 없으므로 아래 사실관계는 그대로 유효하다. provider·브라우저·운영 DB
쓰기·systemd·CI를 호출하지 않았고 코드·운영 설정도 변경하지 않았다. 확인 수단은 문서 정독, 운영 호스트의
journal·docker·systemd 조회, 운영 PostgreSQL **read-only SELECT**, 코드 grep이다. 판정은 그대로
`vendor_snapshot=true`, `strict_pit=false`, `ready=false`.

**① 오늘 16:30 일일 수집 타이머 실행이 실패했다 — 이 문서에 없던 사실이다.**

    BLOCKED_EXTERNAL: daily state is missing, stale, malformed, or not appendable;
                      no worker or KIS call was made
    Main process exited, code=exited, status=2/INVALIDARGUMENT

`lagrange-kis-daily-66b2a8c.service`, 08-23 16:30:03~04. 그 직전 `PRODUCTION_CONFIG: PASS`는
났으므로 설정이 아니라 **당일 상태 파일 검증**(`scripts/ops/kis-daily-production.sh:616`)에서
닫혔다. 상태 파일 헤더에는 schema·기간·universe·`code_commit`·`entitlement_reference`·calendar
해시로 만든 run identity가 박히고 불일치하면 stale로 거부한다. **유력 가설은 같은 날 낮의 수동
디버깅 실행들(§0.25~§0.29의 sudo 구간, 그때 릴리스는 `cbb7357`→`9b4a175`)이 당일 파일을 자기
identity로 만들어 두고, 16:30 타이머는 릴리스 `66b2a8c`로 다른 identity를 계산한 것**이며, 이는
§0.29의 "둘째 날" 패턴의 변형 — 같은 날의 **두 번째 실행 주체**를 상태 파일 설계가 표현하지
못한다. 상태 파일이 root 보호라 헤더를 직접 읽지 못했으므로 **원인은 미확정으로 남긴다.**

파급은 실측으로 확인했다. `data_batches`에는 여전히 08-18·08-19만 있고 **08-20·08-21은 없다.**
또한 **타이머 단독으로 발행까지 성공한 실적은 0회**다 — 08-19는 수동 실행 결과이고(§0.25~0.29),
08-18 실행의 트리거는 기록상 불명이며(§0.23이 사후 발견), 첫 타이머 설치는 그 이후다. 상태
파일이 일자별이라 08-24 실행은 새 파일로 자가 회복될 **가능성이 높지만 검증 전에는 가정하지
않는다.** 조치는 (1) 릴리스·타이머를 `6c2d18b`로 정렬하고 구세대 유닛을 직접 `disable --now`
(§0.29-9, §0.25-⑤), (2) sudo로 상태 파일 헤더를 확인해 원인 확정, (3) 08-24 16:30 journal로
캐치업 확인이다.

부수 결함: 이 검증 블록은 python stderr를 `2>/dev/null`로 버리고 네 원인(missing/stale/
malformed/not appendable)을 한 문장으로 접는다 — §0.24-⑥·§0.25-④에서 두 번 비용을 치른
진단 가능성 결함과 **같은 계열**이다. §4.3-11로 등재한다.

**② 정렬·기동 상태 실측 — §0.30을 독립적으로 재확인했고, 세 가지를 덧붙인다.** 서빙 스택이
운영에서 한 번도 기동된 적 없다는 §0.30의 실측에는 독립적으로 같은 결론에 도달했다(실행 중
컨테이너는 `lagrange-station-postgres-1` 하나). 덧붙일 것은 세 개다. ① 이미지
`research-worker`·`api-server`의 `org.opencontainers.image.revision`은 둘 다 `6c2d18b`인데
릴리스·타이머는 `66b2a8c`이므로 **§0.29가 남긴 3자 어긋남이 그대로다.** ② `data_entitlements`
2행으로 §0.27~§0.28 등록분과 일치한다(§0.30 표의 `instruments` 11행과 같은 계열의 확인).
③ 가동 중인 타이머는 kis-daily(`66b2a8c`, 다음 발사 `2026-08-24` 16:30)·백업(일일)·
백업복원검증(주간)·TLS갱신(일일) 4개이고, 구세대 kis-daily 2종과 backfill 3종은 disabled다
— §0.25-⑥의 "현재 disabled" 관찰이 유지된다.

**③ §0.16이 남긴 TODO 전수 조사 구멍을 종결했다.** §0.16이 "검색 도구 부재로 수행하지 못했다"고
적은 그 조사다. **프로덕션 코드의 미완성 마커는 사실상 0건**이다 — `unimplemented!`/`todo!`
0건, 프로덕션 `TODO`/`FIXME` 0건. `unreachable!` 15건은 전부 불가능 분기의 문서화이며 마커가
아니다. 유일한 스텁 2개는 `crates/api-server/src/error.rs:28`의 `TenancyError::NotImplemented`
(정의와 HTTP 501 매핑만 있고 **생성처 0 = 죽은 변형**)와 `nt/live-node` entrypoint의
"non-dry-run live execution is not implemented"(설계된 fail-closed)다.

**④ 요구사항 대비 갭 6건 — 코드로 확인했다.** STATUS가 지금까지 다루지 않은 항목들이다.

| 요구사항 | 우선순위 | 판정 | 근거 |
|---|---|---|---|
| FR-ADM-001 관리자 운영 화면 | **Must** | 부분 | 백엔드 완비(`/admin/jobs`·`retry`·`workers`·`audit-logs`·`datasets approve/block`, `http/admin.rs`). 그러나 `apps/web/app/(authenticated)/admin/page.tsx:11-18`은 **빈 `StatePanel` 한 장**이고 하위 화면·재시도 UI가 없다 |
| FR-RPT-002 이메일/메신저 알림 | Should | 부분 | 구독·전달기록 인프라는 있으나 `notify.rs:89-93`의 `EmailTransport`는 **항상 `Err` 반환 스텁**이고 SMTP/메신저 코드는 저장소 전체에 없다. 트리거도 Paper 정산뿐 — 추천 완료·오류·리스크 차단은 알림을 만들지 않는다 |
| FR-BT-009 취소·진행률·실패사유 | Should | 부분 | 취소는 full-stack 완비. **진행률은 UI가 읽는 `progress_percent`를 쓰는 producer가 crates 전체에 0건**이라 항상 "not reported"다. 실패 사유는 `summary_json`에 있는데 `backtests/page.tsx:89-91`이 고정 문구만 렌더한다 |
| FR-BT-010 두 실행 비교 | Should | 부분 | 요약지표 3개(total_return/cagr/mdd) 델타만이고 equity curve·거래·설정 비교가 없다. UI는 그중 1개만 렌더 |
| FR-SEL-006 파라미터 세트 비교 | Should | **미구현** | 관련 라우트·화면 없음. `selector`의 turnover는 전략 카드 서술 텍스트이지 계산·비교값이 아니다 |
| 미국 ETF (MVP 범위 §4.1) | — | 사실상 이연 | 도메인 타입(USD, ARCA/NYSE/NASDAQ)만 존재. `validation.rs:41-43`이 `SUPPORTED_CURRENCIES=["KRW"]`이고 KIS provider가 비-KRX를 fail-closed 거부한다 |

이들은 게이트를 막지 않으므로 판정에 영향이 없다. 다만 **소유자 단독 운영에서도 ①"장 마감
추천이 왔는지"를 알 수단이 화면 확인뿐이고 ②Must 항목인 관리자 화면이 비어 있다**는 사실은
출시 범위 문서에 명시해야 한다.

**⑤ 출시의 정의를 좁혀야 한다.** 요구사항은 "사용자 5명"(SC-01, Phase 1 종료 기준)이지만
ADR-0005의 승인 범위는 **소유자 1인 단독**이고 Member KR-파생 표면은 승인 밖이며 Live는 별도
프로젝트다. 따라서 현 권리로 가능한 출시는 **소유자 단독 read-only 운영** 하나뿐이다. "5인
개방"은 코드 결함이 아니라 **재배포 권리 결정**이며(요구사항 §11, §14 위험표 1행), 그렇게
읽어야 §2의 "5명 사용" 종료 기준이 미충족인 이유가 정확해진다.

**⑥ 출시 스위치에 주인이 없다 — 이 문서 자체의 공백이다.** §0.15가 정의한 순서의 종점은
`ready=false`를 뒤집고 DatasetManifest·five-pin을 승인하는 것인데, **§4.2의 소유자 결정
목록에 그 항목이 없다.** 플래그 전환의 기준(무개입 연속 발행 며칠? 어떤 증거로?)과 승인
주체·절차가 어디에도 적혀 있지 않다. §4.2-8로 등재한다.

**⑦ 과거 데이터 정책도 미등재였다.** 현재 발행분은 이틀이고 Stage5의 1,608거래일은 Raw로만
있다. SC-02는 "10년 이상 일봉 백테스트"를 요구하는데 Stage6 범위 시작일은 `2020-01-31`(약
6.5년)이다. (a) KIS read-only 재백필(요청 예산 승인 필요), (b) Stage5 vendor snapshot을
`vendor_snapshot` 플래그로 발행, (c) 당분간 일일 증분만 — 어느 쪽이든 SC-02 기준 수정 여부가
따라온다. §4.2-9로 등재한다.

**확인하지 못한 것.** ① 16:30 실패의 정확한 원인(상태 파일 root 보호), ②
`/var/lib/lagrange` 내부 실물(Raw·Curated 트리), ③ 게이트·테스트 재실행 — read-only 원칙과
§5.1의 `/tmp` 쿼터 함정 때문에 의도적으로 생략했고 `6c2d18b`의 CI green 기록으로 갈음한다.
따라서 이 절은 어떤 green·READY·PIT 주장도 하지 않는다.

**전체 분석 문서:** `docs/reviews/2026-08-23-launch-readiness-analysis.md`.

### 0.32 소유자 전용 베타 계약과 실행 계획 확정 (2026-08-24)

§0.31이 등재한 출시 스위치와 과거 데이터 정책을 포함해 §4.2의 남은 결정 5건을
소유자가 확정했다. 출시는 **소유자 1명, 기존 Stage5 공급자 스냅샷,
`vendor_snapshot=true`, `strict_pit=false`, `PRICE_RETURN_ONLY`**로 한정한다. 역사 범위는
`2020-01-31..2026-08-19` 약 6.5년으로 시작하고 10년 SC-02는 이번 베타에서 이연한다.
자동 기업행위는 무상증자만 유지하고 나머지는 fail-closed, phase-0 수수료 golden 변경과
Phase 4도 이연한다. 연속 3개 거래일 무인 성공 전에는 Paper를 열지 않으며, 전역 READY가
이 좁은 범위를 표현하지 못하면 전역 `ready=false`를 유지한다.

실행 계획은 `docs/superpowers/plans/2026-08-23-owner-readonly-beta-launch.md`다. 소유자는
계획 범위의 세부 선택과 승인 게이트를 권장안대로 진행하는 원칙을 승인했고, 2026-08-24
최신 지시로 `paseo-delegate` 워커를 포함한 구현 시작을 명시했다. 소유자만 직접 할 수 있는
확인은 제거할 수 없을 때만 다음 검토 목록에 남긴다. 이 위임도 계좌·주문·Live,
Member KR, 새 역사 수집·소스, 엄격 PIT·총수익률 주장 또는 실패한 증거의 승격을 허용하지
않는다. manifest 생성 경로의 자동 자기승인도 계속 금지하며, 분리된 검증이 계약 전부를
확인한 경우에만 사전 승인된 등록 절차를 진행한다.

위 “non-bonus fail-closed” 결정은 generic daily/Stage4B action mapping에는 그대로
적용된다. 2026-08-24의 historical-v2 결정은 cash-only dividend를 action으로 매핑한
것이 아니라, 가격수익률 계산에서 제외된 관측 evidence로 별도 commitment하는 좁은
후속 결정이며 §4.2-3을 일반적으로 완화하지 않는다.

### 0.33 소유자 베타 구현 진행과 현재 외부 차단 (2026-08-24)

승인된 실행 계획의 선행 구현은 `4a975d3`(일일 상태 실패 분류), `3e77a3f`(역사 입력
인증), `8e276ec`(가격 전용 메모리 후보), `07003be`(release 이미지 identity),
`cd06b09`(읽기 전용 manifest snapshot), `daa47d5`(안전한 pin discovery)까지 진행됐다.
프로덕션 읽기 전용 점검에서는 기존 `66b2a8c` release의 일일 timer 하나가 활성 상태이고
정적 self-test와 현재 HEAD의 이미지 build plan/preflight가 통과했지만, 새 release 설치나
timer 전환은 아직 수행하지 않았다.

운영 Raw에 대한 body-free pin discovery 결과는 Stage5 고정 입력을 식별했지만, 계약이
요구하는 정확한 7파일 KSD action batch를 단일 후보로 증명하지 못해
`reason=action_evidence`로 차단됐다. 이 공백은 임의 hash, 빈 action 추정 또는 새 역사 KIS
호출로 메우지 않는다. 따라서 실제 역사 artifact 생성, 데이터셋 등록, 5-pin, 추천·백테스트
활성화와 3거래일 soak는 아직 시작할 수 없다.

병행 가능한 오프라인 작업으로는 `OWNER_ONLY`, `MATERIALIZED`, `UNREGISTERED`,
`NOT_PUBLISHED` 봉인 artifact의 canonical manifest/NDJSON 투영 코어와 Unix
descriptor-relative reader/writer를 구현했다. 후보 hash는 제외된 Raw request metadata까지
복원하는 artifact-content hash가 아니라 불투명 생산자 계보 pin으로 취급한다. reader와
writer는 symlink·hardlink·교체 race·tamper·크기 상한·atomic no-replace·부분 실패 cleanup을
포함한 테스트를 통과했고, 최초 writer 리뷰의 staging/cleanup 지적을 수정한 뒤 동일 보안
리뷰어의 `ACCEPT`를 받았다. Raw/Curated와 canonical path·Unix filesystem identity가
겹치지 않는 전용 artifact root gate와 제한형 `materialize`/`check` CLI도 구현하고 focused
8개, 전체 collectors binary 86개 테스트와 두 crate의 warning-zero clippy를 통과했다.
`materialize`는 같은 프로세스에서 pinned Raw verifier → opaque candidate → no-replace writer만
호출하며, `check`는 artifact 자기 무결성만 확인하고 Raw를 재인증했다고 주장하지 않는다.
공개 API·root 격리·정적 출력까지 독립 최종 리뷰에서 `ACCEPT`를 받았다. downstream
consumer, 등록, publication은 여전히 없다. 현재 상태는 구현 완료·실데이터 외부 차단이지
데이터 등록 또는 베타 출시 완료가 아니다.

최종 로컬 재검증에서 `cargo test -p market-data`는 단위 141개와 모든 통합 테스트를 포함해
전체 PASS했고, artifact focused 34개·artifact CLI 8개·collectors binary 86개도 PASS했다.
`cargo test -p collectors` 전체 실행에서만 기존 `research_worker` 6개가 QA
`DATABASE_URL` 부재(`NotPresent`)로 실패했다. 이는 §0.6·§0.11에 이미 기록된 동일한
호스트 환경 제한이며 이번 artifact 변경의 회귀로 판정하지 않는다. 실제 QA PostgreSQL이나
운영 DB를 임의로 대체해 green을 만들지 않았다.

### 0.34 소유자 베타 추천 경로 구현 완료, 출시는 아직 차단 (2026-08-24)

`d02d0d9..fd10488`에서 작업 2의 봉인 artifact를 소비하는 **추천 전용 오프라인 코드
경로**를 끝까지 연결했다. 이 범위는 데이터 승인·운영 배포가 아니라, 승인된 입력이 나중에
주어졌을 때만 움직이는 fail-closed 구현이다.

- `299296f`는 일반 추천 원장과 분리된 owner-beta run/item 테이블, 강제 RLS, 불변 필드와
  상태 전이 제약을 추가했다. `a81e951`~`68ed735`는 다섯 승인 pin과 전략 snapshot을 봉인한
  큐 입력, 가격 전용 factor/target 계산, 원자적 결과 발행을 구현했다.
- `4d564c4`·`1912a0e`·`3f6bbfb`는 전용 worker 실행, lease 상실·취소·stale claim 복구,
  commit-pinned release 배포 경계를 추가했다. 기존 recommendation worker나 일반 추천
  테이블이 이 작업을 대신 claim하지 않는다.
- `49b1ff5`와 `969bde4`는 소유자 전용 POST enqueue 및 GET history/detail을 제공한다. GET은
  역사 조회이므로 현재 입력 materialization mode와 독립적이지만, owner role·추천
  entitlement·actor-scoped RLS를 계속 요구한다. 상세 응답은 실행 당시 `as_of` entitlement를
  재검사하고, ETF11 정확 집합·고정 6자리 비중·reason/factor 상한·고정 flag·hash·상태별
  nullability·수명주기 시각을 검증한 뒤에만 반환한다. OpenAPI 72개 operation과 생성
  TypeScript가 동기화됐다.
- `fd10488`은 일반 추천 화면과 분리된 소유자 전용 생성·polling·이력·상세 화면을 추가했다.
  모든 상태 화면에서 `Owner-only`, `Vendor snapshot`, `Non-strict PIT`,
  `Price-return only`를 유지하고, 클라이언트도 정확한 ETF11과 결과 의미를 엄격히 검증한다.
  Member는 product client 생성 전에 차단되며 일반 모드는 기존 endpoint를 유지한다.

독립 API/Web 적대 리뷰는 최초 `NEEDS_REMEDIATION` 뒤 수정된 경계를 각각 `ACCEPT`했다.
최종 로컬 검증은 `cargo test -p api-server` 전체 PASS, owner-beta 단위 17개와 OpenAPI 계약
11개 PASS, API all-target clippy warning-zero, Web 18파일 104개 PASS, TypeScript PASS,
OpenAPI check PASS다. Web lint의 기존 `document.cookie` 경고 2개와 Biome 설정 deprecation은
이번 변경과 무관하게 남아 있다.

후속 출시 게이트에서는 `npm run build --workspace @lagrange/web` 프로덕션 빌드,
`deploy/compose/owner-beta-static-check.sh`, historical artifact self-test,
production image·production ops 정적 검사, 전체 `scripts/ops/static-check.sh`, 격리된 임시
release apply/rollback을 수행하는 `production-ops-self-test.sh`가 모두 PASS했다. 실제 이미지를
빌드·설치하거나 현재 설치 release를 바꾸지는 않았으며, 이 결과는 QA DB/RLS·backup/restore
rehearsal이나 운영 기동 증거를 대신하지 않는다.

추가로 fake-Docker 기반 `build-production-images-self-test.sh`, DB·Docker·KIS·network를 쓰지
않는 operator attestation self-test, disposable PostgreSQL 검증 workflow의 정적 검사도 PASS했다.
상위 `scripts/ops/self-test.sh`는 제품 assertion에 도달하기 전, 이 호스트 `fakeroot`가 fixture의
numeric ownership `10001:10001`을 설정하는 단계에서 `EINVAL`로 중단됐다. 이는 앞서 확인된
실행환경 제한이며 PASS로 처리하지 않았고, 실제 root/CI 환경에서의 전체 self-test 증거는 남아
있다.

합성 API와 로컬 Next 서버만 사용하는 전체 Playwright suite도 시도했다. localhost bind는
샌드박스 밖 재실행으로 통과했지만 Chromium headless shell이 호스트의 `libasound.so.2` 부재로
기동하지 못해 36건 모두 test body 이전 launch 단계에서 중단됐다. 따라서 브라우저 E2E를
PASS했다고 보지 않았다. 당시 suite에는 owner-beta 전용 브라우저 시나리오도 없으므로, 필요한
시스템 라이브러리가 있는 CI/QA에서 기존 suite와 새 owner-beta owner/member·성공/차단 시나리오를
실행하는 증거가 남아 있다.

`857e37f`는 그 누락됐던 owner-beta Web E2E fixture와 3개 시나리오를 추가했다. Owner 성공
화면은 `OWNER_ONLY`·`PRICE_RETURN_ONLY`·vendor snapshot·non-strict PIT와 ETF11 결과를
확인하고, Member는 제품 정보와 payload를 열거하지 못하며, entitlement 차단 시 Owner 화면은
계약 라벨만 유지하고 종목 payload를 숨긴다. 합성 list/detail 응답은 실제 Zod 계약 파싱 PASS,
전체 Playwright discovery는 8파일 39건, Web 단위 18파일 104건·TypeScript·lint·프로덕션
빌드는 PASS했다. 이후 호스트의 격리된 Chromium 라이브러리 경로를 적용하고 합성 API·Next 서버를
직접 수명주기 관리하는 공식 `candidate-web-e2e.sh`로 test body를 실행했다. 첫 실행은 기존 36건과
새 2건이 통과하고 새 성공 시나리오 1건만 접근성 이름 부분 일치로 두 region을 선택해 실패했다.
locator에 `exact: true`를 추가한 뒤 전체 **39/39 PASS**했다. 이로써 로컬 브라우저 계약 증거는
닫혔지만, 합성 API 증거이므로 실제 PostgreSQL/RLS나 운영 API·데이터를 검증한 것은 아니다.

처음에는 이 호스트에 `DATABASE_URL`이 없어 새 DB 통합 테스트와 job-queue
publish/recovery 테스트가 clean skip했고, 전체 suite의 `research_worker` 6건도 명시적인
`required QA DATABASE_URL ... NotPresent`에서 중단됐다. 이후 기존 컨테이너와 분리된
루프백 전용 일회용 PostgreSQL 18.4를 고정 digest로 기동했다. 여기서 owner-beta
publish/recovery 5/5, 가격 전용 API 2/2, 중앙 owner 접근 경계 1/1, `research_worker`
68/68이 실제 실행 PASS했다. 이 증거는 RLS·cancel/claim-loss/recovery 경로를 포함하지만
합성 fixture와 일회용 DB에 대한 QA 증거이며 운영 DB·실데이터 증거는 아니다.

CI 전제도 그대로 재현했다. `uv sync --locked`로 ignored `nt/.venv`를 복구하고,
`PYTHON=nt/.venv/bin/python`, 결정론적 `data/phase0`, 위 QA `DATABASE_URL`을 제공했다.
소켓이 필요한 test는 샌드박스 밖 로컬 격리 환경에서 실행했다. 이 조건에서
`cargo test --workspace --locked --no-fail-fast`가 최종 **exit 0**으로 끝났고,
workspace all-target/all-feature strict Clippy `-D warnings`와 rustfmt도 PASS했다.
같은 생성 데이터와 잠금 기반 환경에서 `uv run --project nt pytest -q`는 357 passed / 2
skipped였다. 경고 6개는 NautilusTrader 내부의 `Timestamp.utcnow` deprecation뿐이며 실패는
없다. backup policy의 완전성·hash·tamper·secret-exclusion·결정론 검사도 6/6 PASS했다.

이 전체 재실행은 기존 계약 테스트가 놓친 새 migration 결함 하나를 실제로 잡았다.
`0050/0051` guard가 tenant RLS를 순회하며 `app.actor_user_id` custom GUC를 설정한 뒤 빈
문자열로 복원했는데, PostgreSQL 연결에는 빈 custom GUC가 남아 구버전 strict RLS의 직접
`::uuid` 변환을 깨뜨렸다. `3f9ba1d`는 이미 `ACCESS EXCLUSIVE`로 잠긴 run table에서만
guard 동안 `NO FORCE RLS`로 전체 행을 검사하고 즉시 `FORCE RLS`를 복원하도록 바꿨다.
tenant GUC를 전혀 쓰지 않는 순서 자체를 정적 계약으로 고정했고 migration 통합 31/31이
통과했다.

독립 PostgreSQL validator는 첫 실실행에서 `deploy/db/Dockerfile`의 필수
`LAGRANGE_CODE_COMMIT` build arg를 Compose override가 전달하지 않는 별도 하네스 결함도
찾았다. `4485d23`은 정확한 nonzero 40-hex HEAD를 db-tool build와 sanitized evidence에
전달하고 self-test로 배선을 고정했다. 재실행은 commit
`4485d23fffcc23caa4cb96cf0804b8d93f6c94e2`에서 **APPROVED**였다. 고정 PostgreSQL digest,
직접 service-role 6개 로그인, 0038→0039→0040→0041과 rerun/rollback guard, DB-gated suite가
skip 없이 통과했다. 검증용 컨테이너·네트워크·임시 볼륨은 모두 제거했다. production Web
build와 browser 39/39는 위와 같이 PASS했지만 새 production image의 실제 build/install과
현재 설치 release 변경은 하지 않았다.

**출시 차단은 남아 있다.** 정확한 v2 artifact와 independent approval record는 이제 로컬에
있지만, 설치된 release `66b2a8c`의 immutable `research-worker`는 이전 empty registry를
embed한다. 새 image/release build·install과 실제 approval-check, registration, READY,
publication, recommendation execution, backtest, service activation, trading, and push are all
still undone. 아래 Phase A 분석의 역사적 stop condition은 registry가 비어 있던 분석 시점의
판단이며, 별도 backtest simulation contract와 구현은 여전히 필요하다.

백테스트 Phase A의 두 read-only `$paseo-delegate` 분석은 계획과 프롬프트까지 확정했지만 아직
실행되지 않았다. 외부 Codex 워커에 저장소 소스가 전달될 수 있어 명시적 소유자 승인이 필요하다는
보안 게이트에서 Paseo 실행이 차단됐고, 생성된 워커는 없다. native subagent로 우회하지 않았다.
소유자가 해당 소스 전달을 승인하면 두 분석만 시작하며, 그 승인은 라이브 데이터·DB 쓰기·배포·
계정/주문 API 권한으로 확대되지 않는다.

---

### 0.35 독립 v2 승인 기록과 release audit (2026-08-25)

독립 검토된 v2 approval record 하나가 로컬에 커밋됐다. 이는 candidate
`sha256:0877d42eab6626de5066c5d38d1c11959b7e2dac005a6c884eff0004c9eab050`, artifact
`sha256:afd0735dc41e56a5c07403480d66de7baf89fc638d715d0e90507032fb42fc67`, Stage5
`sha256:6f1414852fd50ccf35c7604c63af70fedc83020fc71685d8db5c2a5c431cbdc4`, action
`sha256:6692f7e5dc215ddce145e63e647344f8264724497ef0d6f6c441b06dedd4f0bd`를 함께 고정한다.
범위는 `2020-01-31..2026-08-19`, ETF11/1,608 sessions/17,688 bars이며,
`CASH_ONLY_EXCLUDED_FROM_PRICE_RETURN_ONLY_V1` 아래 ignored cash row 1개를 포함한다.
상태는 계속 `OWNER_ONLY`/`MATERIALIZED`/`UNREGISTERED`/`NOT_PUBLISHED`다.

독립 remediation은 다음까지 수용됐다: `owner_only`는 non-dry-run order를 포함한 모든
`/api/v1/admin/live` route를 거부하고 Web은 Live를 숨긴다; wrapper는 exact v2만 수용하고
legacy/tamper/pin mismatch를 거부한다; disposable PostgreSQL은 persistence/RLS happy path와
`0052` lock privilege fix를 입증했다. economics는 trend, decimal half-even/caps,
future/historical validation, inverse-vol evidence, 6/7-way exact apportionment를 바로잡았고
R-4A/R-4B/R-5/R-6C/R-7이 수용됐다.

이는 launch readiness가 아니다. 설치된 immutable `research-worker`는 여전히 old empty
registry를 embed한다. 따라서 새 image/release build·install과 real approval-check가 먼저이며,
registration, service activation, READY, publication, recommendation execution, backtest,
trading, and push는 모두 아직 수행되지 않았다.

### 0.36 owner-beta release audit 병합 완료와 다음 gate (2026-08-25)

독립 검토와 remediation을 끝낸 변경을 두 커밋으로 나눠 `main`에 fast-forward 병합했다.
현재 기준 커밋은 `1b160badff188158c5d1f284377f096fbcdc2f12`다.

- `9465732` (`Harden owner beta release boundary`): owner-only Live 차단/Web 은닉,
  v2 artifact wrapper, target economics, 실제 PostgreSQL persistence/RLS 회귀, worker의
  config row-lock 권한 결함과 reversible migration `0052`를 포함한다.
- `1b160ba` (`Approve reviewed owner beta artifact`): 정확한 v2 approval registry record,
  approval/API tests, release/runbook/status 동기화를 포함한다. registry file SHA-256은
  `4111f51d945a48a7559b22863cc4ed2eae9c760d5ac9288e554aefe5575e3380`이다.

최종 통합 리뷰 R-8은 처음에 wrapper가 형식상 유효한 다른 artifact/dividend/registry
hash를 허용하는 점과 잘못된 `--approval-check` runbook 예시를 발견했다. wrapper를 현재
승인된 candidate/artifact/Stage5/action/registry pin, cash row count `1`, row hash에 완전
고정하고 유효한 대체 hash와 count `2` 거부 회귀를 추가했다. 같은 리뷰어의 재검토 결과는
High/Medium/Low 잔여 지적 없이 `ACCEPT`다.

최종 검증은 registry 반영 뒤 `market-data` 전체 테스트, collector 모든 bin 테스트,
owner-beta publication 테스트, 관련 네 crate의 all-target Clippy `-D warnings`, Web 104개
테스트와 TypeScript/Biome, API 전체 테스트, formatter/diff check를 통과했다. disposable
PostgreSQL 18.4에서 성공 publication, cross-owner/config mismatch 전체 rollback, `0052`
up/down contract도 실제 실행해 통과했고 모든 임시 container/network/volume을 제거했다.
artifact wrapper, production ops static, image-build simulation, release apply/rollback
self-test도 모두 통과했다.

이 문서 커밋 기준 `main`은 `origin/main`보다 51커밋 앞서며 push하지 않았다. 소유자 파일
`docs/kis_openapi_entiredocs_20260818_030007.xlsx`는 계속 untracked로 보존했다. 새 production
image/release build·install, 설치 이미지의 networkless real approval-check, registration,
READY, publication, recommendation execution, backtest, service activation, trading은 아직
수행하지 않았다. 다음 권장 gate는 현재 `main`을 고정한 새 immutable image/release를
만들고, service 시작 전에 image ID/revision과 real approval-check를 검증하는 것이다.

후속 실행에서 이 문서가 포함된 최종 clean HEAD의 image-build plan과 Docker Compose
preflight, immutable release dry-run, artifact operation plan은 모두 통과했다. 신규 manifest와
`/opt/lagrange/releases/<commit>` 대상은 존재하지 않아 덮어쓰기
위험이 없다. 실제 `build-production-images.sh --apply`와 `/etc/lagrange` manifest 작성은
설계대로 root-only이며, 현재 자동 세션의 `sudo`가 대화형 인증을 요구해 실행하지 않았다.
보안 경계를 우회하지 않았고 image build, release switch, container start, DB/provider 접근,
artifact 변경은 없었다. 다음 재개 지점은 운영자가 root 인증을 제공한 세션에서 정확한
commit의 11개 image와 V2 manifest를 빌드하는 단계다.

### 0.37 owner-beta immutable release 설치와 real approval-check 통과 (2026-08-25)

`main`의 최종 release source는 `60ef039a677893bfb474dc0df63c8ca0956025f4`
(`Fix owner beta registry in production builds`)다. `16884ad` image build에서 embedded
v2 registry JSON을 복사하지 않던 세 production Dockerfile이 실제 컴파일에서 드러났고,
`crates/job-queue/Dockerfile`, `crates/job-queue/Dockerfile.backtest-runner`,
`deploy/runtime/Dockerfile.paper-runner`와 production image static check를 고쳤다.

실제 `main` worktree의 clean HEAD를 preflight로 다시 고정한 뒤 11개 serving image를
서비스별 직렬·Rust 2 logical CPU 제한으로 빌드했다. 모든 이미지와 OCI revision 검증이
통과했고 root-owned mode `0600` V2 manifest를 다음 위치에 원자적으로 작성했다.

- manifest: `/etc/lagrange/release-manifests/60ef039a677893bfb474dc0df63c8ca0956025f4.manifest`
- manifest SHA-256: `538c6be5ed2ccfbdf7456c854cb08ef23934dcca1f8bc13acdb10f92fa0c15a6`
- build verdict: `PRODUCTION_IMAGE_BUILD: PASS`

이 manifest로 `/opt/lagrange/releases/60ef039a677893bfb474dc0df63c8ca0956025f4`를
설치하고 `current`를 전환했다. 설치 뒤 `PRODUCTION_RELEASE_CHECK: PASS`를 확인했다.
wrapper의 첫 실행은 env file이 의도적으로 비운 `LAGRANGE_CODE_COMMIT`을 주입하지 않아
`release_commit_invalid`로 fail-closed됐고, 정확한 설치 commit을 프로세스 로컬로 전달해
해소했다. 다음 게이트에서는 historical artifact 전용 leaf가 `10001:982:0750`이어서
요구 계약 `10001:10001:0750`과 다른 것을 발견했다. symlink나 inode/mode를 바꾸지 않고
정확한 leaf 하나의 GID만 `10001`로 교정했다. Raw/Curated와 하위 artifact bytes는
변경하지 않았다.

그 뒤 설치된 current release의 root-only/network-none 경계에서 다음 실검증이 통과했다.

- `HISTORICAL_PRICE_BETA_OPS status=ok mode=preflight image=research-worker-manifest-bound`
- embedded registry SHA-256:
  `4111f51d945a48a7559b22863cc4ed2eae9c760d5ac9288e554aefe5575e3380`
- approval status: `APPROVED`
- envelope: `OWNER_ONLY`, `vendor_snapshot=true`, `strict_pit=false`,
  `PRICE_RETURN_ONLY`, `MATERIALIZED`, `UNREGISTERED`, `NOT_PUBLISHED`
- coverage: ETF11, 1,608 sessions, 17,688 bars

이 단계에서는 image build·immutable release 설치·실제 approval-check까지만 수행했고 새 release
서비스는 아직 시작하지 않았다. 당시 문서가 historical artifact 등록·READY/publication을 다음
gate로 적었던 것은 generic dataset 경계와 혼동한 판단이며 §0.38에서 바로잡았다. historical
artifact는 의도적으로 `UNREGISTERED`/`NOT_PUBLISHED`를 유지하고, 실제 다음 gate는 그 승인
artifact를 소비하는 owner-beta release의 운영 적용과 recovery 검증이었다.

### 0.38 owner-beta release 운영 적용과 publication recovery 검증 (2026-08-26)

§0.37 이후 실제 운영 적용을 막던 두 종류의 runtime 결함을 닫고, 최종 source commit
`ba3bcdfa4112c7eb26b87d42dc0e53c6f7cab862`를 새 immutable release로 설치·기동했다.

- `db7de37`(audit) / `44af2b4d9b31211b509203764f38c3bda9983d22`(main)는 backtest
  artifact directory의 `10001:10001:0750` provisioning과 reverse-proxy의 writable tmpfs
  경계를 바로잡고, KIS recovery가 corporate-action-only Raw batch를 가격 batch로 오인하지
  않도록 했다. 해당 release의 11개 image build, manifest 검증, 설치, artifact approval-check,
  Compose 적용은 모두 통과했다.
- 그 release에서 research-worker 재시작 recovery는 normalized batch
  `e2c1f6f8-691d-56d6-b62b-c2d3b9d26da4`의 기존 `bars.json`과 새 projection이 다르다며
  fail-closed됐다. Raw 파일 hash/size와 DB pin은 일치했고, 원인은 durable `batch.json`의
  초 단위 `retrieved_at`과 최초 DB 발행 시 in-memory microseconds가 달랐던 것이다.
- `f73c97a`(audit) / `ba3bcdfa4112c7eb26b87d42dc0e53c6f7cab862`(main)는 publication
  timestamp를 durable whole-second precision으로 정규화하고, 기존 microsecond DB row와의
  replay도 같은 durable identity로 비교한다. disposable PostgreSQL 18.4에서 정확한 회귀와
  `publication_sink` 20/20, collectors all-target Clippy `-D warnings`, rustfmt가 통과했다.

최종 `ba3bcdfa` release는 서비스별 직렬, CPU 0–1, `nice=12` 제한으로 11개 이미지를
1시간 34분 58초에 빌드했다. build verdict는 `PRODUCTION_IMAGE_BUILD: PASS`이고 manifest는
root-owned mode `0600`으로 다음 위치에 저장됐다.

- manifest: `/etc/lagrange/release-manifests/ba3bcdfa4112c7eb26b87d42dc0e53c6f7cab862.manifest`
- manifest SHA-256: `7d060db88070d53ae455d2485e33066b46b5daedcbbbb62e6c2fdd08bf0e2e43`
- install/check: `PRODUCTION_RELEASE_APPLY: PASS`, `PRODUCTION_RELEASE_CHECK: PASS`
- activation: `COMPOSE_RELEASE: PASS`

설치본의 network-none preflight, embedded registry
`sha256:4111f51d945a48a7559b22863cc4ed2eae9c760d5ac9288e554aefe5575e3380`
approval-check, 실제 candidate/artifact read-only check가 모두 통과했다. historical artifact는
ETF11/1,608 sessions/17,688 bars와 ignored cash dividend 1개를 정확히 재검증했고 상태는 계속
`OWNER_ONLY`, `MATERIALIZED`, `UNREGISTERED`, `NOT_PUBLISHED`다. 이는 의도된 제품 경계이며
등록·READY·일반 publication으로 승격할 후속 작업이 아니다. release scope가 사용하는 generic
`krx_eod_bars` v4는 별도 version
`4d3e16f7-a29a-45c3-97c3-019feb003a83`, manifest
`00f238ab4e66cd7e06f0518a6b2560e06b1f4f668fb3304a9a218b845da8b1c6`로 계속 고정돼 있다.

운영 적용 뒤 API, Web, recommendation/candidate/owner-beta runner, research-worker, 두 backtest
worker, reverse-proxy, PostgreSQL은 모두 healthy다. research-worker는 위 실패 batch를 포함한
기존 normalized batch들을 `phase=recovery`, `class=success`, `event=skipped`로 멱등 복구했고
`POST_BACKFILL_HEALTH: PASS`가 최신 게시 EOD row의 freshness를 확인했다. Paper와 Live/order
profile은 시작하지 않았다. 실제 owner 계정의 추천 생성·결과 확인과 전용 backtest product
smoke는 후속으로 남아 있다. release source와 이 운영 상태를 포함한 `main`은
`https://github.com/sihioov/Lagrange`의 `origin/main`에 push했고, push 직후 local main,
tracking ref, 원격 `refs/heads/main`이 모두
`047d800bb1d0316818fdd4eb6810f4bb60a972b2`로 일치함을 확인했다. 소유자 KIS workbook은
계속 untracked로 보존해 원격에 전송하지 않았다.

### 0.39 외부 Owner 접속용 Funnel 분리 (2026-08-26)

Tailscale이 없는 Owner 기기에서도 추천 전용 베타를 확인할 수 있도록 runtime의 공개 경계를
분리했다. 기존 `https://l1nnx-sh.taild74a33.ts.net/log`는 443의 tailnet-only Serve
handler로 그대로 유지하고, Lagrange만
`https://l1nnx-sh.taild74a33.ts.net:8443/`의 Funnel로 공개했다. Tailscale은 한 포트에서
Serve와 Funnel을 섞지 못하므로 443을 공개해 `/log`까지 노출하는 구성은 사용하지 않았다.

- Funnel 8443 handler는 `/`를 running reverse-proxy의 TLS 8443으로, `/login`을 같은
  reverse-proxy의 `/auth/login`으로 전달한다. Auth0 tenant에는 Owner가 정확한
  `https://l1nnx-sh.taild74a33.ts.net:8443/auth/callback`을 먼저 등록했다.
- root-owned `0600`의 `/etc/lagrange/compose.env.pending`과 설치 release `.env`에서
  `AUTH0_REDIRECT_URI`만 위 주소로 바꾸고 Compose config를 검증했다. 빌드는 하지 않았고,
  API만 같은 immutable image digest
  `sha256:539d39c9d6b8f5e50b6e07ddae58bb8e5179983d40581ffd06a9eca79f446a0b`로 재생성해
  healthy를 확인했다.
- 공개 DNS의 Funnel relay IP를 `curl --resolve`로 직접 지정한 외부 경로 검증에서 `/`는
  `/login`으로 307, `/healthz`는 200, `/login`은 Auth0 authorize로 303이었고 인코딩된
  callback은 정확히 `:8443/auth/callback`이었다. 익명 strategy와 owner-beta API는 401,
  공개 `:8443/log`는 404였다. 같은 relay의 443 TLS 연결은 성립하지 않았고 tailnet 내부
  443 `/log`는 기존처럼 `/log/`로 307을 유지했다.

이 적용은 source/image 변경이 없는 운영 설정이다. Funnel backend는 현재 running
reverse-proxy의 Docker IP `172.24.0.4`에 묶여 있으므로 다음 release가 컨테이너를
재생성하기 전에는 target 재해석/재적용을 release 절차에 넣어야 한다. 실제 Auth0 Owner
로그인, 전략 config 생성, 추천 실행과 결과 확인은 여전히 다음 사용자 acceptance gate다.

### 0.40 기준 전략 카탈로그와 설정 UI 복구 (2026-08-26)

실제 Auth0 Owner 로그인 뒤 전략 화면에서 할 수 있는 작업이 없던 직접 원인은 운영 DB의
`strategies`, `strategy_versions`, `strategy_parameter_schemas`가 모두 0행이었던 것이다.
추가로 API의 `StrategyDto`가 DB에 이미 존재하는 parameter schema를 반환하지 않아, 행만
수동으로 넣어도 Web 설정 폼은 `noSchemaAvailable`에 머무는 두 번째 결함이 있었다. 전략
실행 코드는 계속 immutable binary 안의 baseline package가 권위이며 DB에는 실행 코드를
넣지 않는다.

다음 release source에 이 경계를 결정적으로 복구했다.

- `configs/strategies/baseline-v1.json`은 selector 코드 레지스트리의 고정 5개 전략과
  version `1.0.0`, metadata, factors/lookback, JSON Schema, defaults를 exact projection한다.
  selector 통합테스트가 코드와 manifest의 모든 필드를 비교한다. catalog SHA-256은
  `ea2a4aa41c6a5c81f902cb82bdd140a4fa9f101b73c8b10c314f54e2472fdd6b`다.
- immutable `db-migrate` image가 모든 SQL migration 성공 뒤 이 manifest를 동기화한다.
  누락 행만 삽입하고 기존 값이 하나라도 다르면 덮어쓰지 않고 fail-closed한다. 동일 재실행은
  무변경이며 실제 변경 1회만 `strategy_catalog.installed` audit outbox를 남긴다.
- API는 최신 DB parameter schema를 반환한다. defaults는 같은 ID/version의 embedded
  baseline과 schema가 정확히 일치할 때만 반환하므로 DB metadata가 코드보다 앞서거나
  변조된 경우 기본값을 추측하지 않는다.
- Web은 baseline JSON Schema가 실제 사용하는 제목 없는 필드, numeric enum,
  `exclusiveMinimum`, `pattern`, top-level `$schema`/`additionalProperties`를 처리하고 코드
  기본값으로 설정 폼을 즉시 채운다. 저장 시 서버가 같은 JSON Schema로 다시 검증한다.

일회용 PostgreSQL 18.4에서 최초 설치 `5/5/5`, 두 번째 멱등 재실행, audit 1건, 고의
충돌 거부와 트랜잭션 보존이 통과했다. 실제 DB-backed strategy HTTP 계약, Web 105 tests,
selector 전체 tests, API unit 57 tests, 두 crate all-target Clippy `-D warnings`, OpenAPI
regeneration/typecheck, Web typecheck/lint, migrate static check, fmt/diff check도 통과했다.
이후 source commit `0e03baac2676eb41b2eb1e8225f50617631dc5b6`을 `main`에 병합·push하고,
서비스별 직렬·Rust 2 logical CPU 제한으로 11개 production image를 빌드했다. root-owned
V2 manifest는
`/etc/lagrange/release-manifests/0e03baac2676eb41b2eb1e8225f50617631dc5b6.manifest`에
설치됐고 SHA-256은
`69f674453924093ad81ea2ab9ebff407157b77f2ab18a022fc2440125ee32767`이다.
`PRODUCTION_IMAGE_BUILD`, `PRODUCTION_RELEASE_APPLY`, `PRODUCTION_RELEASE_CHECK`가 모두
PASS했고 `/opt/lagrange/current`를 이 commit으로 전환한 뒤 Compose release apply까지
완료했다.

운영 확인에서 application container들은 모두 위 commit revision으로 healthy였고,
PostgreSQL의 `strategies`/`strategy_versions`/`strategy_parameter_schemas`는 정확히
`5/5/5`였다. 공개 Funnel의 `/healthz`는 200, 익명 strategy API는 401로 인증 경계를
유지했다. release 재생성 뒤 reverse-proxy IP는 기존 `172.24.0.4`와 같았으며 Serve 443의
`/log`와 Funnel 8443의 `/`·`/login` handler도 모두 기존 target을 유지하므로 재설정하지
않았다. 다음 gate는 Owner가 `/strategies`에서 실제 config를 저장하고
`as_of=2026-08-19` 추천을 1회 실행해 결과를 확인하는 사용자 acceptance다. 그 전까지
Paper/Live는 계속 비활성 범위다.

### 0.41 전략 저장 CSRF/RLS 복구와 운영 반영 (2026-08-26)

Owner가 기준 전략 5개를 확인한 뒤 설정 폼에서 `저장`을 눌러도 반영되지 않는 현상을
운영 요청 흐름으로 재현했다. `/api/v1/auth/csrf`는 200을 반환했지만 이어지는 전략 config
POST는 403 `CSRF_DENIED`였다. 원인은 CSRF 회전 handler가 FORCE RLS 대상
`web_sessions`를 actor GUC 없는 application pool로 UPDATE한 것이다. RLS 때문에 실제
갱신은 0행이었지만 handler가 이를 성공으로 취급해, 브라우저에는 DB에 저장되지 않은 CSRF
token을 돌려주고 있었다.

commit `037e686da1426260521b4c795bde47d7b5b0c5cf`에서 CSRF 회전을 actor transaction으로
옮기고 actor UUID를 먼저 검증하며, 정확히 1행이 갱신되고 transaction commit까지 성공한
경우에만 token을 반환하도록 fail-closed했다. 일회용 PostgreSQL 18.4에서 실제 브라우저와
같은 `GET CSRF -> POST strategy config` 흐름이 201을 반환했고, 회전 전 token은 403,
회전 후 token을 사용한 logout은 204, 이후 session은 401임을 확인했다. API unit 57 tests,
관련 DB-backed tests, api-server all-target Clippy `-D warnings`, fmt/diff check가 통과했다.

이 commit은 `main`과 `origin/main`에 반영했다. 35W·14-thread·16GiB 운영 호스트의 자원
경계를 지키기 위해 서비스 단위 직렬 빌드, build process `nice=12`, build cgroup 약 1.8
logical CPU 상한을 사용했다. Compose/Bake 전체 동시 빌드는 여러 Rust builder가 메모리를
동시에 점유하므로 중단했고, 그 뒤 `rustc` 1개 중심의 직렬 빌드로 11개 이미지를 모두
완성했다. root-owned mode-0600 V2 manifest는
`/etc/lagrange/release-manifests/037e686da1426260521b4c795bde47d7b5b0c5cf.manifest`이며
SHA-256은 `4066cddcaa4bd80a3f099e7df79e9b45ccfe8dbbbaed82998fc89029224c64b6`다.
`PRODUCTION_IMAGE_BUILD`, `PRODUCTION_RELEASE_APPLY`, `PRODUCTION_RELEASE_CHECK`,
`COMPOSE_RELEASE`, credentialed `POST_BACKFILL_HEALTH`가 모두 PASS했다.

운영 application container 8개는 모두 exact revision
`037e686da1426260521b4c795bde47d7b5b0c5cf`로 healthy이고 전략 catalog는 계속 `5/5/5`다.
Funnel `/healthz`는 200, 익명 `/api/v1/strategies`는 401로 인증 경계를 유지한다. 코드·
DB-backed 브라우저 동등 흐름과 새 운영 바이너리 배포는 완료됐지만, 실제 Auth0 Owner
session의 최종 저장 재시도는 사용자 acceptance이므로 아직 성공으로 기록하지 않는다.
다음 gate는 Owner가 화면을 새로고침한 뒤 config 저장을 1회 재시도하고, 그 성공을 확인한
후 `as_of=2026-08-19` 추천 실행으로 이동하는 것이다. Paper/Live는 계속 비활성 범위다.

### 0.42 Owner 사용자 수용성 감사와 후속 보정 (2026-08-27)

Owner는 §0.41 release에서 전략 설정 저장을 다시 실행해 성공을 확인했다. 운영 DB의
비식별 집계도 strategy config `1`, active config `1`, owner-beta run `0`을 확인했다.
따라서 전략 저장 gate는 닫혔고, 남은 핵심 사용자 gate는 실제 Auth0 Owner가
`as_of=2026-08-19` 추천을 한 번 생성해 terminal `SUCCEEDED`, persisted history/report,
ETF11 전체와 선택·제외 이유, 선택 비중과 현금 합계 `1.0`, immutable commitment를 확인하는
것이다. 이 사용자 전용 동작은 cookie/token을 추출하거나 Owner를 대리해 실행하지 않았다.

추천 시 `owner-beta price input unavailable`이 발생한 직접 원인은 generic artifact parent
`/var/lib/lagrange/data/artifacts`가 `0750`, UID `995`, GID `982`여서 API UID/GID `10001`이
전용 artifact leaf까지 traverse할 수 없었던 것이다. parent의 GID만 `10001`로 교정했고
owner, mode, device/inode, children, artifact bytes는 보존했다. API UID 10001의 parent/leaf/
control/v2 stat과 provisioning preflight가 통과했고 API와 owner-beta runner는 healthy다.
재발 방지를 위해 provisioner는 generic parent를 service UID와 worker/data GID, mode `0750`로
고정하고 dedicated leaf는 계속 `10001:10001:0750`로 유지한다. world access, recursive
chown/chmod, Raw/Curated 변경은 추가하지 않았다.

설치된 immutable revision은 계속
`037e686da1426260521b4c795bde47d7b5b0c5cf`다. 그 설치본에 process-local exact commit을
전달한 networkless approval-check는 embedded registry
`sha256:4111f51d945a48a7559b22863cc4ed2eae9c760d5ac9288e554aefe5575e3380`,
`APPROVED`, `OWNER_ONLY`, `vendor_snapshot=true`, `strict_pit=false`,
`PRICE_RETURN_ONLY`, `MATERIALIZED`, `UNREGISTERED`, `NOT_PUBLISHED`, ETF11/1,608/17,688을
확인했다. process-local commit이 없거나 다른 source wrapper를 사용한 시도는 artifact를
읽기 전에 fail-closed됐다.

`$paseo-delegate-plan`과 `$paseo-delegate`로 기본 Owner 기능 22개를 분류하고 사용자 가치,
정상·빈·오류·정책 차단 상태를 감사했다. 핵심 결과는 다음과 같다.

- PostgreSQL 18.4의 브라우저 동등 API 테스트는 session, CSRF 회전, active config 저장,
  missing-CSRF 거부, fixture artifact 부재 시 `OWNER_BETA_PRICE_INPUT_UNAVAILABLE`, run/job
  무생성, 같은 idempotency-key 안전 재시도를 1/1 통과했다. 승인 artifact bytes와 production
  approval type을 테스트에서 조작하지 않았으므로 이 증거를 `SUCCEEDED` 발행으로 과장하지
  않는다.
- Web의 owner-beta instrument enum에 남아 있던 구형 7개 symbol을 sole v2 registry와
  `kr-etf-core-v1`의 정확한 ETF11로 교체했다. 같은 registry의 five commitments를 strict
  parse한 응답을 실제 report에 연결해 ETF11 전체, 80% cash + 20% selected, factors/reasons,
  price-return/vendor-snapshot/non-strict-PIT 제한과 commitment 표시를 검증했다.
- Owner-only beta dashboard와 navigation은 공통 product policy를 사용한다. 비활성 Paper,
  Live, 빈 Admin placeholder는 광고하지 않고 direct route의 fail-closed guard는 유지한다.
  normal mode Owner와 Member policy는 그대로다.
- layout과 dashboard의 중복 session 조회는 React `cache`의 request-local memoization으로
  합쳤다. cookie-derived 요청은 계속 dynamic이고 transport는 `no-store`이며 persistent/
  cross-request/user cache를 추가하지 않았다. 설치된 Next 16.3 문서와 React server 구현도
  이 request isolation을 확인한다.
- 후보·스크리너·종목 상세·백테스트는 fixture/contract 기준의 의미 있는 상태와 복구 UI를
  통과했지만 production data와 실제 Owner 실행은 아직 사용자 수용성 증거가 아니다.
  Paper/Live는 의도된 `EXPECTED_BLOCK`이고 주문·계좌 경로는 호출하지 않았다.

focused Web 검증은 4파일/18 tests와 7파일/33 tests를 통과했고, 각 보정의 전용 tests,
typecheck, Biome, shell syntax, rustfmt, `git diff --check`도 통과했다. Chromium Playwright는
host에 `libasound.so.2`가 없어 launch 전에 중단됐으며 시스템 패키지는 설치하지 않았다.
따라서 실제 브라우저 자동화 성공을 주장하지 않는다. 독립 최종 리뷰는 보정 뒤 source
readiness를 `ACCEPT`했고 새 P0/P1/P2/P3 finding은 없었다.

이 절의 source/test 변경은 이 문서가 포함된 commit 기준이며 아직 §0.41의 운영 release에
배포되지 않았다. 실제 추천 `SUCCEEDED`와 production 후보·스크리너·종목·백테스트 가치는
계속 `USER_ACCEPTANCE_PENDING`이다. 세부 테스트 순서와 판정 근거는
`docs/superpowers/plans/2026-08-26-owner-user-acceptance-audit.md`와
`docs/reviews/2026-08-26-owner-user-feature-matrix.md`에 있다.

### 0.43 Owner 수용성 보정 release 운영 배포 (2026-08-27)

§0.42의 독립 리뷰 `ACCEPT` 이후 source commit
`2a53c092a7bd19b0942df474d640ab672e8111fc`를 `main`과 `origin/main`에 일치시킨 뒤,
같은 exact commit으로 운영 이미지 11개를 새로 만들고 immutable release를 설치·전환했다.
35W·14-thread·16GiB 호스트의 자원 경계를 지키기 위해 서비스 단위 직렬 빌드,
Cargo/rustc CPU `0-1` 고정, `nice=12`, Compose parallel `1`을 사용했다. build systemd
unit은 wall clock 약 1시간 15분 동안 CPU 약 10분 49초, peak memory 71.5MiB를 보고하고
exit `0`으로 종료됐다. root-owned mode-0600 V2 manifest는
`/etc/lagrange/release-manifests/2a53c092a7bd19b0942df474d640ab672e8111fc.manifest`이며
SHA-256은 `aa81099474005ffeb3e3f822a2ea15aa40c5d298e825f4b209a70a5911b638eb`다.

`PRODUCTION_IMAGE_BUILD`, `PRODUCTION_RELEASE_APPLY`, `PRODUCTION_RELEASE_CHECK`,
`COMPOSE_RELEASE`가 모두 PASS했다. 최초 Compose 호출은 process-local
`LAGRANGE_CODE_COMMIT`이 없어 변경 전에 fail-closed됐고, exact commit을 명시한 재호출만
적용됐다. owner-only approval gate와 migration/bootstrap/schema check, 전략 catalog sync
`5`가 통과했으며 지속 application container 8개는 모두 exact revision `2a53c092...`로,
Web/API와 reverse proxy를 포함한 운영 container 10개는 모두 healthy다. Paper와 Live/order
profile은 계속 비활성이고 provider/order 호출은 없었다.

credentialed `POST_BACKFILL_HEALTH --scope release --check`는 검사 당시 최신 EOD
`2026-08-27T07:30:00Z`, age `620`초로 PASS했다. networkless approval-check는 registry
`sha256:4111f51d945a48a7559b22863cc4ed2eae9c760d5ac9288e554aefe5575e3380`와 exact
`APPROVED` envelope를 확인했고, descriptor-safe artifact check는 candidate
`sha256:0877d42eab6626de5066c5d38d1c11959b7e2dac005a6c884eff0004c9eab050`, ETF11,
1,608 sessions, 17,688 bars, ignored cash dividend 1행을 확인했다. generic dataset READY와
섞지 않고 `OWNER_ONLY`/`MATERIALIZED`/`UNREGISTERED`/`NOT_PUBLISHED`를 유지한다.

운영 DB의 비식별 집계는 strategy catalog/version `5/5`, user config `1`/active `1`,
owner-beta run `0`, migration max `52`다. Funnel backend는 기존 `172.24.0.4`를 유지했고
공개 `:8443`에서 `/healthz` 200, `/` 307 → `/login`, `/login` 303 → Auth0,
익명 `/api/v1/strategies` 401, `/log` 404를 확인했다. 따라서 §0.42의 "아직 운영 release에
배포되지 않았다"는 역사 문장은 이 절로 대체된다. 남은 gate는 실제 Auth0 Owner가 추천을
한 번 실행해 terminal `SUCCEEDED`와 report/history를 확인하고, 후보·스크리너·종목 상세·
백테스트의 production 사용자 가치를 확인하는 것이다. 이는 계속
`USER_ACCEPTANCE_PENDING`이며 Paper/Live 활성화는 이 배포의 범위가 아니다.

### 0.43.1 실제 Owner 추천 사용자 수용성 실패 (2026-08-27)

실제 Auth0 Owner가 운영 추천을 두 번 실행했고 두 run 모두 `SUCCEEDED`, 실패 run은 0이다.
따라서 enqueue, owner-beta runner, factor/target snapshot, 원자적 publication, history/report
읽기 경로는 production에서 end-to-end로 동작한다. 그러나 Owner가 결과를 직접 사용한 판정은
"무엇을 뜻하는지 이해하기 어렵고 의미 있는 추천으로 보이지 않는다"였으며, 이 판정은 아래
실측과 일치한다. 현재 상태는 기술 gate PASS와 별개로 `USER_ACCEPTANCE_FAILED` /
`REMEDIATION_REQUIRED`다.

첫 시도에서 form은 licensing의 오늘 날짜 `2026-08-27`을 기본값으로 사용했지만 승인된
sealed artifact의 마지막 session은 `2026-08-19`였다. API는 POST를 503으로 막고 run/job을
만들지 않았으며 artifact에는 08-19 ETF11 행이 정확히 11개, 08-27 행은 0개였다. API UID의
artifact traverse/read는 정상이라 권한 결함이 아니라 유효하지 않은 기본 날짜 UX 결함이다.
즉시 우회는 08-19 선택이지만, source 보정은 승인 artifact range에 맞춘 default/max와
사용자용 오류 설명을 제공해야 한다.

`buy_and_hold@1.0.0` 실행은 `069500.KRX` 100%, cash 0%, 나머지 ETF10 제외,
factor 없음이었다. 이는 배선과 재현성 확인용 benchmark일 뿐 종목 선택이나 시장 판단을 주는
추천이 아니다. 이어 `relative_momentum@1.0.0`, `top_n=3`, `lookback_months=12`를
08-19에 실행한 결과는 TIGER 200 `+153.52%`, KODEX 200 `+151.90%`, TIGER
미국나스닥100 `+23.17%`의 12-minus-1 momentum 순위와 각 `33.33%`, cash `0.01%`였다.
factor 값은 `2025-08-29 → 2026-07-31` adjusted close와 기계적으로 일치한다.

그러나 상위 두 ETF가 모두 코스피200을 추종해 portfolio의 약 `66.66%`가 동일 노출이고,
현재 selector에는 동일 benchmark/exposure 중복 제거가 없다. momentum은 과거 가격 수익률일
뿐 기대수익률이나 예측이 아니며, 현재 report에는 이를 구분할 benchmark/backtest 성과,
최대 낙폭, 변동성, 회전율·비용, 현재 보유 대비 변화가 없다. catalog의 5개 기준 전략도
DB lifecycle상 모두 `Draft`다.

표현 계층도 투자자가 아닌 개발자용 감사 화면에 가깝다. ETF 이름보다 instrument ID,
퍼센트보다 raw decimal, 한국어 설명보다 `SELECTED_TOP_N` 같은 내부 reason code, 핵심 결론보다
여러 commitment hash를 앞세운다. 출시 전 최소 remediation은 다음과 같다.

1. 유효한 artifact 기준일을 자동 선택하고 허용 범위를 form에 고정한다.
2. ETF 이름·추종 지수·자산군과 plain-language 선정/제외 이유를 기본 화면에 표시한다.
3. factor를 퍼센트와 실제 계산 기간으로 표시하고 과거 수익률임을 명시한다.
4. 동일 지수/exposure 중복 제거 또는 명시적 concentration 경고를 portfolio 계약에 넣는다.
5. benchmark 대비 CAGR, 최대 낙폭, 변동성, 회전율·비용을 검증된 backtest와 연결한다.
6. commitment hash와 원장 정보는 접힌 "감사 상세"로 이동한다.

이 remediation 전에는 다른 전략을 반복 실행한 사실만으로 사용자 가치 gate를 닫지 않는다.
현재 immutable 운영 revision `2a53c092...`와 healthy 상태, artifact approval, read-only 범위는
그대로이며 이 수용성 확인 중 Paper/Live/order/provider 경로는 호출하지 않았다.

### 0.44 Owner-beta 추천 remediation source-ready closeout (2026-08-28)

두 차례의 기존 production Owner recommendation run은 기술적으로 `SUCCEEDED`에 도달했지만,
사용자 수용성은 실패했다. 보고서의 기준일이 licensing status에서 제시됐고, instrument metadata가
없었으며, factor/reason 표시가 불투명했고, audit hash가 주 보고서를 지배했다. 이 기록은 원래의
운영 수용성 실패가 해소됐다는 뜻이 아니다.

현재 worktree의 source remediation은 독립 검토에서 `ACCEPT`됐다. 승인 artifact에서
supported-as-of를 발견하고 기본값으로 사용하며, 정확한 ETF11 POST/discovery semantics를 적용하고,
`public.instruments`의 name/asset_class는 표시 전용으로 bounded read한다. tracking/exposure 추론은
하지 않고, 14개 bilingual reason code는 정적 매핑으로 표시하며, producer-compatible raw factor
percentages와 접힌 audit details를 사용한다. 생성 OpenAPI contract도 동기화됐다.

Web typecheck, targeted Biome, 다섯 개 focused Owner-beta Web suite, API `openapi:check`와 generator
equality, Rust owner-beta unit tests와 clippy, `git diff --check`가 통과했다. `DATABASE_URL`이 설정되지
않아 DB-backed integration branch는 실행하지 않았고/skipped 상태다.

이 상태는 `SOURCE_READY`뿐이다. 이 변경은 agent가 commit하지 않았고, 배포·활성화·production 재실행도
하지 않았다. 따라서 Owner acceptance는 별도 production deployment와 retest가 끝날 때까지
`USER_ACCEPTANCE_PENDING`이며, 원래 acceptance failure를 operationally closed로 기록하지 않는다.
일반 recommendation, Owner-beta price-only, backtest는 서로 다른 capability로 유지한다. Paper와
Live는 기존처럼 disabled/out of scope다.

Owner-beta backtest Phase B는 `docs/superpowers/plans/2026-08-28-owner-beta-backtest-p0-owner-decision.md`
의 P0 simulation contract fields를 Owner가 명시적으로 승인하기 전까지 deferred/prohibited다. 이
문서의 권고나 source remediation은 그 선택을 대신하지 않는다. 이번 closeout에서는 migration,
production network call, deployment, provider expansion, KIS/OpenDART boundary 변경, order/account,
Paper/Live surface 변경을 수행하거나 승인하지 않았다.

### 0.45 Owner-beta 추천 remediation 운영 배포와 직접 QA (2026-08-28)

source remediation commit `90a793d315cf2565fa46a4ddc7cb026169cd2a80`을 `origin/main`에
fast-forward push하고, 같은 exact revision으로 로컬 serving image 11개를 빌드해 strict V2
manifest를 생성했다. `/opt/lagrange/releases/90a793d315cf2565fa46a4ddc7cb026169cd2a80`을
immutable release로 설치하고 `current`를 전환했다. owner가 승인한 임시 운영 권한은 72시간
뒤 자동 회수되는 systemd timer로 제한했으며, sudoers 전체 구문 검증이 통과했다.

첫 `compose-release` 호출은 process-local `LAGRANGE_CODE_COMMIT`이 빠져 production validator가
서비스 변경 전에 `BLOCKED_EXTERNAL`로 거부했다. exact installed commit을 process-local로
주입해 재실행했고 production config, embedded-registry networkless approval, DB role bootstrap,
migration/strategy catalog `5`, Raw/schema check와 모든 manifest image ID/revision 검증이 통과했다.
API, Web, research/recommendation/candidate/owner-beta/backtest worker 전부 새 revision으로 교체됐고
health `healthy`, restart count `0`을 확인했다. Post-backfill release health는 credentialed EOD
`2026-08-27T07:30:00Z`, age `82,390`초로 PASS했다.

공개 Funnel `:8443` 직접 QA 결과는 `/healthz` 200, `/` 307, 익명 `/api/v1/auth/session` 401,
신규 `/api/v1/recommendations/owner-beta/price-only/supported-as-of` 401(경로 설치 및 인증 보호),
`/api/v1/admin/live` 404다. `/login` 최초 응답은 303이며 승인된
`lagrange-station.jp.auth0.com`으로 이동했다. networkless artifact check는 `APPROVED`, ETF11,
1,608 sessions/17,688 bars와 고정 `OWNER_ONLY`/`PRICE_RETURN_ONLY`/`vendor_snapshot=true`/
`strict_pit=false` envelope를 재확인했다.

운영 PostgreSQL에는 읽기 전용 트랜잭션만 사용했다. Owner-beta run은 2건 모두 `SUCCEEDED`,
최신 `as_of=2026-08-19`, 최신 item 11개이며 `public.instruments`의 ETF11 name/asset_class도
각각 11/11 존재한다. 이번 읽기 전용 QA 범위에서는 새 run, session, strategy config,
dataset/publication이나 주문·계좌 상태 변화를 관찰하지 않았다.

따라서 release와 비인증/운영 경계 QA는 `PASS`다. 그러나 agent는 Auth0 Owner credential,
cookie 또는 session을 추출·가장하지 않았으므로 authenticated supported-as-of 200 응답과 새
보고서의 실제 브라우저 체감은 Owner 로그인 재검증 전까지 `USER_ACCEPTANCE_PENDING`이다.
Paper/Live는 계속 disabled/out of scope이고, backtest Phase B도 §0.44의 P0 승인 전 보류다.

### 0.46 세션 만료 로그인 복구 운영 배포와 직접 QA (2026-08-29)

새로고침 시 만료된 세션이 로그인으로 복구되지 않고 `We could not load this workspace`를
표시하던 결함을 수정했다. API session lookup이 만료 row를 SQL `WHERE`에서 제거해
`SESSION_UNKNOWN`으로 뭉개던 부분은, 취소되지 않은 row를 먼저 찾고 만료 여부를 계산해
`SESSION_EXPIRED`와 실제 unknown을 구분하도록 바꿨다. Web은 두 typed code만 로그인 필요로
분류한다. Server Component의 모든 인증 제품 page와 공통 session loader는 `/login`으로
redirect하고, client mutation/polling/CSRF 경계는 full navigation으로 같은 복구를 수행한다.
DB 장애나 malformed response 같은 내부 오류는 로그인 만료로 오분류하지 않으며, 최후의
authenticated error 화면에도 명시적인 다시 로그인 링크를 제공한다.

source commit `9ad4bc8b505e70e4a43037d477021b04e64bc452`은 `origin/main`에 push됐다.
Web unit 148/148, typecheck, lint(기존 `noDocumentCookie` warning만 존재), production build,
전체 Playwright 44/44와 focused session-recovery 4/4가 통과했다. API는 fmt와 strict clippy,
격리된 임시 PostgreSQL을 사용한 `http_admin` 6/6을 통과했다. 이 브라우저 QA를 위한 호스트
의존성은 2026-08-28 APT 이력상 `libasound2t64` 1회와 자동 의존성 `libasound2-data` 1회만
system-wide 설치됐다. 이전 작업은 패키지를 임시 경로에 추출해 `LD_LIBRARY_PATH`로 쓴
것이어서 중복 system install이 아니다.

같은 exact revision으로 serving image 11개를 빌드해 root-only strict V2 manifest를 생성하고,
`/opt/lagrange/releases/9ad4bc8b505e70e4a43037d477021b04e64bc452`에 immutable release로
설치한 뒤 `current`를 원자적으로 전환했다. production config, owner-beta release gate, DB role
bootstrap/migration, strategy catalog sync 5, Raw/schema check와 manifest image ID/revision 검증이
모두 통과했다. API, Web, research/recommendation/candidate/owner-beta/backtest worker는 exact
revision `9ad4bc8...`, `healthy`, restart count 0이다. Reverse proxy도 healthy/restart 0이며
별도 content-pinned upstream image를 유지한다. Post-backfill release health는 credentialed EOD
`2026-08-28T07:30:00Z`, age `37,101`초로 PASS했다. KIS 경계는 read-only이고 Live/order
profile은 계속 disabled다.

공개 Funnel `:8443` 직접 QA는 `/healthz` 200, `/` 307 → `/login`, `/login` 303 → 승인된
Auth0, 익명 `/api/v1/auth/session` 401, `/api/v1/admin/live` 404를 확인했다. 무효/오래된 세션
cookie를 넣은 `/strategies`도 307 → `/login`으로 복구되어 generic workspace error를 표시하지
않는다. synthetic E2E는 valid 상태에서 페이지를 연 뒤 session을 `SESSION_EXPIRED` 또는
`SESSION_UNKNOWN`으로 전환하고 reload했을 때 `/auth/login` handoff와 기존 오류 문구 부재를
검증하며, `INTERNAL`은 로그인으로 잘못 보내지 않음을 별도로 검증한다. 실제 Auth0 Owner
credential/cookie는 추출하거나 가장하지 않았으므로 실사용 세션의 자연 만료를 24시간 기다리는
장기 관측은 하지 않았다. 배포와 재현 가능한 만료 복구 QA는 `PASS`이고 Paper/Live는 이번
변경 범위 밖이다.

## 1. 목표 — 이 시스템은 무엇인가

> **Lagrange Station은 시장 데이터를 수집·검증하고, 규칙 기반 후보 종목과 목표 비중을 산출하며, 이를 재현 가능한 백테스트·가상투자·제한된 실거래로 연결하는 초대 기반 개인·소규모 퀀트 플랫폼이다.** — 요구사항서 §1.2

소유자와 지인 4~5명이 쓰는 시스템이다. "엔진이 알아서 종목을 골라주는 서비스"가 아니라, **명시된 규칙**(전략)이 팩터를 계산하고 순위를 매기며, NautilusTrader가 그 규칙을 과거 데이터(백테스트) → 가상 시장(Paper) → 실제 시장(Live)에서 동일하게 실행한다.

전 구간을 관통하는 설계 원칙 세 가지가 모든 게이트와 원장의 존재 이유다:

1. **미래정보 참조 금지** — 백테스트가 그 시점에 알 수 없던 정보를 쓰면 허위 성과가 나온다 (§14 위험표 1순위)
2. **재현성** — 같은 입력(데이터 버전·시드·엔진 버전·비용 프로파일)이면 같은 결과
3. **Fail-closed** — 확인할 수 없으면 거부한다. 판단 불가는 허가가 아니다 (§16)

### 단계 로드맵과 종료 기준 (요구사항서 §13)

| 단계 | 내용 | 종료 기준 |
|---|---|---|
| **Phase 0** 기술 검증 | NT 통합, 골든 테스트 | 미래정보 참조 없이 기준 전략이 반복 재현된다 |
| **Phase 1** MVP | 초대 인증, 데이터 파이프라인, 팩터·Selector, 백테스트 | 사용자 5명이 추천 조회와 백테스트를 안정적으로 사용한다 |
| **Phase 2** 가상투자 | Paper 계좌, 마감 후 추천, 다음 거래일 가상 체결 | 최소 한 전략이 백테스트와 Paper에서 동일한 신호 규칙으로 운영된다 |
| **Phase 3** 소유자 실거래 | KIS 어댑터, Risk Gateway, Kill Switch | 장애·타임아웃·재시작 테스트에서 중복 주문과 장부 불일치가 방지된다 |
| **Phase 4** 확장 | 개별주식 동적 유니버스, PIT 재무 팩터, 분봉·틱, LEAN 평가 | (후속 범위) |

---

## 2. 어디까지 왔나

**한 줄 요약: 2026-08-18 출시 후보 기준으로 Phase 1 E2~E7, Phase 2 P1~P7, Phase 3 L1~L11, 양 단계 장애 주입 30개 시나리오와 실제 PITR 복구가 모두 통과했다. 종합 F3는 코드 결함 없이 `BLOCKED_EXTERNAL`이며, 출시를 막는 것은 E1 KIS broker data-rights/실제 entitlement·credential·초기 dataset과 X1/X2 KIS 실계좌/소액 주문 증거다. KIS read-only provider wiring과 Linux 운영 preflight는 저장소에 있지만, 운영 secret·데이터 volume·systemd 설치·실제 endpoint 검증은 아직 수행하지 않았다(§2.12, `docs/runbooks/kis-production-backfill.md`).**

### 2.1 게이트 판정 (2026-08-17 재실행, `61af2bb`, `--include-failure --include-restore` 포함)

| 게이트 | 코드 검사 | 판정 | 막고 있는 것 |
|---|---|---|---|
| Phase 1 | E2~E7 **전부 PASS** | `BLOCKED_EXTERNAL_DATA_RIGHTS` | E1 KIS broker data-rights/entitlement 단독 |
| Phase 2 | P1~P7 **전부 PASS** | `OWNER_ONLY_BLOCKED_EXTERNAL` | E1 및 Phase 1이 외부 권리 때문에 `APPROVED`가 아닌 상태 |
| Phase 3 | L1~L11 15개 **전부 PASS** | `BLOCKED_EXTERNAL_CREDENTIALS` | X1/X2 실제 KIS 계좌 |
| 장애 주입 (failures) | Phase 2 15개 + Phase 3 15개, **30개 전부 PASS** | **`PASS`** | — |
| PITR 복구 (restore) | 실제 백업 생성 → 격리 타깃 복구 → 검증 | **`PASS`** (`verdict: SUCCESS`) | — (복원 완료) |
| **종합 (F3)** | — | **`BLOCKED_EXTERNAL`** | E1/X1/X2 (외부 조달만 남음; E2 Auth0는 해소) |

위 표는 2026-08-17 실행의 역사 증거다. 2026-08-21 소유자 결정으로 KIS
개인 단독 사용 entitlement는 해소됐으며, 추가 계약·5인 사용 권리 확인을 다시
요청하지 않는다. 다음 게이트 재실행에서는 새 ACTIVE KIS metadata로 E1을
재평가한다. X1/X2는 별도 Live 프로젝트의 조건이지 read-only 출시에 필요한 조건이
아니다.

**이 08-17 게이트 범위에서 코드나 로컬 실행 환경 때문에 막힌 항목은 없다.** 실제 `pg_basebackup`, WAL 7개, 목표 LSN `0/5000028`을 사용한 격리 복구에서 목표 시점 80행, 이후 행 0, provenance 3행, secret marker 0건, 파일 해시 불일치 0건을 확인했다. Phase 2 복원 실패 드릴 6개를 포함한 장애 주입은 양 단계 모두 15/15다. 판정 아티팩트는 `.omo/evidence/`의 10:22~10:25 UTC 실행본이며 gitignore 대상이므로 이 호스트에만 존재한다.

### 2.2 테스트 (기준일 최종 실행)

| 스위트 | 결과 |
|---|---|
| Rust 워크스페이스 (08-10 기록) | **1,051개 통과** (Paper runner/valuation 이음매 테스트 11개 추가 포함) |
| Rust 워크스페이스 (08-11 재실행) | **1,192개 통과, 4개 의도적 ignore, 실패 binary 0개** — `--no-fail-fast`, QA PostgreSQL 포함 |
| Python (nt + 골든, 08-09 기준 실행) | **239개 통과**, 1 스킵 — 가격 보정 전 기준선의 역사적 실행 기록이며, 현재 v2 증거의 최신 전체 수치를 뜻하지 않음 |
| Web (vitest + tsc) | **48개 통과**, `openapi:check` 클린, `tsc --noEmit` 클린 — 08-13 Windows 호스트 기록. 08-14 Linux 호스트 재실행 결과는 §2.6 |
| clippy (workspace, all-targets, all-features) | `-D warnings` 클린 (08-11 재실행) |
| rustfmt (workspace) | **PASS** — 08-11 GitHub Actions 도입 시 기존 drift를 pinned rustfmt로 기계 정규화 |
| Multi-universe vertical (08-17) | live PostgreSQL migration contract **25/25**, full workspace fmt/check/strict Clippy/tests, OpenAPI drift, Web lint/typecheck/**69 unit**/build/**Playwright 3**, CI contract **6/6**, Docker functional smoke **PASS** (§2.9) |

### 2.3 최종 판정 아티팩트 (`.omo/evidence/`)

| 아티팩트 | 판정 | 발행일 | 신선도 |
|---|---|---|---|
| F1 계획 준수 | `REQUEST_CHANGES_RESOLVED` (42/42 완료) | 08-08 | ⚠️ 이후 커밋 ~100개(Auth0·추천 파이프라인 포함) — **사람의 재검토가 필요한 문서** |
| F2 코드 품질 | `APPROVE` | 08-08 | ⚠️ 동일 |
| F3 운영 E2E | `BLOCKED_EXTERNAL` | 08-17 | `61af2bb`, Phase 1/2/3 + failures + restore 재검증, 최신 |
| F4 범위 충실도 | `APPROVE` (LEAN·미국·분봉·파생 부재 확인) | 08-08 | ⚠️ F1과 동일 |

F1/F2/F4는 스크립트가 아니라 **사람이 코드를 읽고 내린 판단문**이므로, 갱신하려면 재검토를 해야 한다. 이번 세션의 Paper 실행 경로 구현이 Phase 2 관련 재검토의 실질적 근거가 됐다.

### 2.4 단계별 실질 상태

- **Phase 0** — 완료. 가격 스케일을 바로잡은 v2 증거 기준선을 재승인했다. Phase 0의 6개와 robustness 5전략의 30개 비-provenance 경제 아티팩트는 이전 승인본과 byte-identical하여 전략 경제 결과가 유지됐고, provenance와 identity는 v2 계약으로 갱신됐다.
- **Phase 1** — Raw→PostgreSQL 연구 메타데이터 발행 경로와 KIS read-only provider wiring을 연결했다. 각 수집은 먼저 불변 Raw batch와 append-only manifest로 내구화되고, 검증한 **같은 batch**의 `data_batches` 4행과 캘린더를 한 트랜잭션으로 발행한다. `trading_calendar_versions`는 정정 이력을 append-only로 보존하고 `trading_calendars`는 더 최신 `retrieved_at`만 현재 projection으로 전진시킨다. 복구는 exclusive commit lock 아래 orphan evidence를 재동기화하고 실제 JSONL line으로 먼저 내구화한 뒤 append-order immutable high-water snapshot을 16건씩 재생하며, timeout 뒤 마지막 검증 cursor에서 재개한다. Linux에서는 UID 10001이 `0440` evidence/`batch.json`을 read-only handle로 `fsync`하고, `0640` manifest/lock만 변경한다. 따라서 orphan 뒤에 대기하던 정상 append도 실제 line 순서의 다음 suffix가 되고, snapshot 종료 후 high-water 불변을 재확인하므로 backdated concurrent append도 누락되지 않는다. daemon은 catch-up/매 scheduled cycle 직전에 다시 복구한다. `research-worker`는 16:30 KST 기본 일정과 지각 시작 즉시 catch-up, one-shot/daemon, 구조화 이벤트, batch-date-aware 4일 신선도 healthcheck, synthetic-production 선차단을 제공한다. Compose는 host `<data>/raw`↔container `/data/raw` 직접 Raw 경로, secret 파일, `cap_drop: ALL` 뒤 `CHOWN`/`FOWNER`/`DAC_OVERRIDE`만 복원하는 no-follow recursive UID 10001 Raw 초기화, exact constraint/column/index와 append-only function body까지 검사하는 migration/schema/role drift gate, 최소권한 `research_writer`를 연결했다. Risk Gateway와 worker health는 미래 batch를 제외하고 `min(retrieved_at, KST batch-date 종점)`을 동일하게 사용하므로 새로 발행한 역사 backfill도 stale이다. 단, 이는 synthetic fixture와 KIS wiring 기반 개발/QA 경로의 완료다. **실제 KIS endpoint/credential, broker data-rights/entitlement를 적용한 production feed는 아직 live가 아니다.** 초기 백필·dataset pin과 운영자 provisioning도 남아 있다. 한편 Phase 1의 사용자 기능 축인 **추천 조회는 08-12~13에 고정 11-ETF 파이프라인으로 구현 완료**됐다(제출→계산→발행→최신/이력 화면, §3.10).
- **Phase 2** — **실행 엔진·러너·종가 평가 경로 구현 완료** (`ecef4b2`, `cf8704a`, `8da6548`). `job_queue::paper_execution::execute_session`이 큐잉된 target을 실제로 체결해 `orders`/`fills`/`positions`/`cash_ledger`에 기록하고, `api_server::paper_session::run_and_settle`이 정산·패리티·통지를 수행한다. 새 `api_server::paper_runner::run_cycle`은 worker 역할의 전체 due target을 소유자 Actor로 재진입시켜 실행하고, 활성 PAPER 계좌를 스캔해 `job_queue::paper_valuation::value_account`를 호출한다. 종가 평가는 원장 현금 자기대조·보유 포지션별 curated close·미래 close 차단·cost profile 검증을 거쳐 `daily_equity`를 계좌/날짜별 불변·멱등으로 기록한다. `crates/api-server/src/bin/paper-runner.rs`가 `--once`/`--date`, 환경별 풀, 2초 polling/10초 backoff, Ctrl-C 종료를 제공한다. 실제 QA DB 이음매 테스트로 두 소유자 스캔, 실행·통지 중복 방지, 정확한 equity/cash/positions_value, missing/future/conflicting close, LIVE·교차 테넌트 거부를 검증했고, Python/Web/외부 데이터 권리 차단은 그대로다. 호스트 배포 단위와 운영 credential 주입은 `deploy/systemd/paper-runner.service` 및 `paper-runner.env.example`로 등록했고, `scripts/qa/paper-runner-smoke.ps1`가 해당 유닛 정적 계약·QA DB 테스트·CLI smoke를 묶는다. 08-12~13에 **추천→Paper 연계**가 추가됐다: 16:30 KST 스케줄러가 `auto_apply_recommendations=true`로 opt-in한 활성 바인딩에만 scheduled run의 target을 자동 발행하고(§3.10), 수동 run은 리밸런싱 미리보기 + 명시적 적용 경로(§2.5)로만 pending target이 된다 — 두 lineage는 섞이지 않는다.
- **Phase 3** — 안전 불변식 검증 완료(L1~L11) + 이번 감사로 치명 결함 수정. 게이트 입력 5개 모두 코드 수준에서 실제 원천에 연결됐다(`85f1902`: `strategy_promotion`/`instrument_allowed`, `d7d75c7`: KRX 세션·EOD batch freshness·actor-scoped intent conflict). 원천 행이 없거나 읽을 수 없으면 여전히 `Unknown`으로 닫히며, 운영 캘린더·데이터 수집 메타데이터가 준비되기 전까지 **라이브 주문은 승인되지 않는다** — 의도된 fail-closed 상태.
- **Phase 4** — PIT 재무 팩터의 **골격 완료** (`cda7182`): 이중 시간축(기간 + 공시일), 바 날짜별 as-of 해석, 정정 공시 처리. 실제 재무 데이터가 오면 채우기만 하면 된다. 나머지 항목은 미착수 (§4.4).

---

### 2.5 추천 기반 Paper 리밸런싱 미리보기 (2026-08-13)

추천 결과를 활성 Paper 계좌에 적용하기 전에 주문 후보·예상 수수료·가용 현금·잔여 현금·종목별 판단 사유를 고정소수점으로 계산하는 백엔드 경로를 추가했다. 미리보기는 추천 종가와 정확한 데이터셋/포트폴리오/계좌 상태 해시에 고정되며, 상태가 달라지면 적용을 거부한다. 명시적 적용은 주문이나 체결을 즉시 만들지 않고 `MANUAL_RECOMMENDATION` pending target만 원자적으로 생성한다. 실제 Paper 실행 시에는 다음 거래일 raw open으로 다시 계획하므로 미리보기와 체결 모델을 혼동하지 않는다. 이번 범위는 API·큐·DB·실행 경계까지이며 **UI와 Live 주문은 포함하지 않는다.**

최종 무결성 감사에서는 worker가 계산 전에 on-disk manifest의 canonical hash를 DB pin과 다시 대조하고, snapshot 전·후 목표 포트폴리오 변경을 READY 발행 전에 영구 거부하도록 보강했다. `cash_ledger`/`positions`는 이제 `(account_id, owner_user_id)` 복합 FK로 실제 계정 소유자와 일치해야 하므로 교차 테넌트 행을 계정에 연결해 상태 버전을 우회할 수 없다. 적용 시에는 계산 당시 Seoul 날짜 이후의 첫 attested KRX 거래일이 여전히 같은지도 재검증한다.

### 2.6 Linux 호스트 이관 (2026-08-14)

개발 호스트가 Windows/WSL(31.5GB, 12 logical CPU)에서 native Ubuntu(14GB, 14 logical CPU)로 이관됐다. 관련 커밋은 `a66c46a`(Linux 대응 코드 수정 — `paper.rs`, `state.rs`, `paper-runner.rs`, `nt/isolation.py`, `nt/uv.lock`, 백업 정책 테스트)와 `3cdf785`(web 픽스처 정렬)이며, 720줄짜리 절차서는 `docs/LINUX_MIGRATION_AND_OPERATIONS.md`다.

**이관이 증거에 미친 영향이 이 문서에서 가장 중요한 부분이다.** `.omo/`는 gitignore 대상이라 저장소에 따라오지 않는다. 따라서 §2.1의 게이트 판정, §2.3의 F1~F4 아티팩트는 **현재 호스트에 파일로 존재하지 않는다.** 이는 판정이 낡았다는 뜻을 넘어, 이 머신에서는 아직 어떤 판정도 발행된 적이 없다는 뜻이다. 마찬가지로 `data/`(raw·curated·phase0·catalog)도 이관되지 않았다.

| 항목 | 2026-08-14 Linux 호스트 실측 |
|---|---|
| `scripts/check-pins.sh` | **PASS** — `ALL PINS OK (rustc/python/node/NT)` |
| `scripts/validate-foundation.sh` | **PASS** |
| toolchain | rustc 1.97.1, Python 3.12.13, Node 24.13.1, uv 0.12.1, Docker Server 29.7.2 |
| Web (vitest) | **55개 통과 / 14개 파일**, `tsc --noEmit` 클린, `biome check` 클린 (08-13 기록의 48개에서 증가) |
| Web e2e 하네스 | `synthetic-api.mjs` + `next dev` 조합이 Linux에서 동작함을 확인 (7개 라우트 렌더링). **E7 Playwright는 이 호스트에서 실행 가능하다** |
| Phase 0 데이터 | `scripts/ci/prepare_phase0.py`로 재생성 성공 — 3종목 × 260세션 = **780 bar**, `dataset_version: kr-etf-daily-phase0-v2` |
| QA PostgreSQL | `deploy/qa/qa-db.compose.yml`로 기동 성공 (127.0.0.1:55432, healthy) |
| Rust 워크스페이스 | **1,371개 통과, 실패 0, 의도적 ignore 5**, 151개 test binary — 아래 §2.7 |

**이관이 만든 잔여 작업 3건:**

1. **`scripts/qa/phase1-gate.sh`는 이 호스트에서 실행할 수 없다.** 46행이 `/root/.cargo/bin/cargo`의 존재를 요구하며 거부하는 WSL 전용 가드다. 런북 §8.2가 남긴 선택지는 두 가지다 — GitHub Actions Ubuntu runner의 결과를 증거로 삼거나, 가드를 native Linux용으로 수정·검증하는 것. 결정 전까지 이 스크립트의 환경 오류를 외부 blocker나 코드 합격으로 오해해서는 안 된다. `scripts/qa/research-worker-smoke.sh`도 동일하게 `wsl` 참조를 갖고 있다.
2. **`.cargo/config.toml`의 `jobs`는 옛 머신 기준이었다.** `6`은 31.5GB 기준으로 산정된 값이라 14GB 호스트에서는 peak 12~18GB를 요구한다 — 그 파일의 주석이 예고한 실패 모드 그대로다. 08-14에 `3`으로 낮췄다.
3. **git identity, `data/`, secret, systemd 유닛, Docker 컨테이너가 모두 미설정 상태다.** 런북 §12 체크리스트 기준으로 이관은 "코드와 toolchain은 준비됐고 나머지는 미복원" 단계에 있다. 런북 자체가 지시하듯 이 체크리스트가 끝나기 전에는 Windows 원본을 삭제하지 않는다.

### 2.7 Linux 호스트 최초 워크스페이스 테스트 (2026-08-14)

CI(`.github/workflows/ci.yml` `workspace-tests`)의 순서를 그대로 재현했다 — Phase 0 데이터 생성 → disposable QA DB 기동 → `cargo test --workspace --locked --no-fail-fast`.

| 항목 | 값 |
|---|---|
| 커밋 | `3cdf785` (+ 미커밋 변경: `.cargo/config.toml` jobs 6→3) |
| 호스트 | Ubuntu, 14 logical CPU, 14GB RAM, 4GB swap |
| 실행 시각 | 2026-08-14 (KST 오후) |
| 결과 | **1,371개 통과, 실패 0, 의도적 ignore 5** — 151개 test binary. 단일 실행 수치가 아니라 합산이다: 전체 실행에서 1,357개 통과·14개 실패, 그 14개를 `PYTHON` 지정 후 재실행해 전부 통과(아래 참조) |
| DB | `deploy/qa/qa-db.compose.yml`, `postgres://…@127.0.0.1:55432` (disposable) |

**따라서 `a66c46a`의 Linux 대응 코드 변경은 이 실행으로 처음 검증됐다.** 빌드 중 OOM이나 스래싱은 발생하지 않았다(jobs=3, peak 여유 5~6GB 유지).

첫 실행에서는 14개가 실패했는데, 원인은 하나였고 코드 회귀가 아니었다. 실패는 test binary 3개에 걸쳐 있었다 — `api-server/tests/http_recommendations.rs`(1), `job-queue/tests/recommendation_compute.rs`(12), `job-queue/tests/recommendation_runner.rs`(1). 셋 다 Phase 0 픽스처를 만들기 위해 `scripts/ci/prepare_phase0.py`를 자식 프로세스로 부르며, 인터프리터를 `PYTHON` 환경변수 또는 기본값 `python`에서 찾는다. GitHub Actions에서는 `setup-python`이 `python`에 pyarrow를 함께 제공하지만, **이 호스트의 `python`(`~/.local/bin/python`)에는 pyarrow가 없어서** 생성기가 `ModuleNotFoundError`로 죽었다. pyarrow 25.0.0이 있는 인터프리터를 `PYTHON`으로 지정해 재실행하니 세 바이너리 모두 통과했다(11/11, 16/16, 10/10). 여기에는 `uv`로 5개 배포 전략을 실제 worker로 발행하는 `real_worker_and_uv_publish_all_five_shipped_strategies`도 포함된다.

**Linux 작업자를 위한 운영 메모:** 워크스페이스 테스트 전에 pyarrow 25.0.0을 `python`에 설치하거나, `PYTHON=<pyarrow가 있는 인터프리터>`를 export한다. 이것을 하지 않으면 추천 계산 경로의 테스트 14개가 실패하는데, **실패 메시지가 Python 쪽에 있어 Rust 회귀로 오독하기 쉽다.**

### 2.8 실행 호스트 확정과 Auth0 실 테넌트 검증 (2026-08-17)

**서비스가 실행되는 호스트는 native Ubuntu Linux 하나다.** Windows/WSL은 개발 이력이며 운영 경로가 아니다. 이 확정이 만드는 실질적 결과가 하나 있다 — WSL 전용 스크립트(`scripts/qa/phase1-gate.sh`의 `/root/.cargo/bin/cargo` 가드, `research-worker-smoke.sh`의 `wsl`/`wslpath` 분기)에 대해 §3.3과 §5가 남겨둔 "Windows에서는 `.ps1` 쌍둥이로 우회한다"는 선택지는 **더 이상 대체 경로가 아니다.** 해당 스크립트는 native Linux용으로 이식하거나, GitHub Actions 결과를 증거로 삼는 결정을 해야 한다(§2.6-1, 런북 §8.2).

**`phase1-gate.sh`는 native Linux로 이식됐다(같은 날, 아래 §2.10).** WSL 잔재는 46행 가드 하나가 아니라 넷이었다 — PATH 교체, `CARGO_TARGET_DIR=/root/lagrange-target` 강제, `WSL_DATABASE_URL` 기본값 `:5432`(이 호스트 QA DB는 `:55432`). 이제 phase2/phase3 게이트와 같은 관례(호출자의 cargo, `$root/target`, `LAGRANGE_QA_DB_PORT`)를 쓴다. `research-worker-smoke.sh`의 `wsl`/`wslpath` 분기는 아직 남아 있다.

**Auth0 vendor 스위트가 실 테넌트를 상대로 통과했다.** `lagrange-station.jp.auth0.com` / client `YZ4T7g575IohtS1HsltlFAiU7AlyUUuI` 조합으로 `cargo test -p auth --test vendor_auth0 -- --include-ignored` 실행, commit `41e8005`에서 **5개 전부 통과**(vendor 3개 + 비-vendor 2개, 실패 0). 개별 확인은 JWKS가 RS256 키 2개를 게시하고, `/authorize`가 등록된 콜백으로 302를 반환하며, 설정된 credential이 `403 invalid_grant`(클라이언트 인증 통과 후 의도적 무효 code만 거부)를, 음성 대조군이 `401 access_denied`를 받는 것이다.

`auth0_client_secret` 실파일은 이 Linux 호스트의 `deploy/secrets/`에 배치됐다(mode 0600, 개행 없는 단일 행, symlink 아님 — `ClientSecret::from_file`의 거부 조건 전부 회피). §3.9가 기록한 "secret 파일은 이 호스트에 provisioning되어 있음"은 Windows 호스트 기준 서술이었고, 이번 배치로 Linux에서 처음 충족됐다.

**E2 게이트 증거는 §2.10의 게이트 실행으로 발행됐다.** 스위트 통과와 게이트 판정 발행은 다른 사건이며, 이 저장소에서 체크가 존재한다는 것은 후자를 뜻한다. 게이트 밖에서 증거 파일을 손으로 만들지 않는다는 원칙(5·6)은 그대로다.

게이트 실행 시 잊기 쉬운 전제: `LAGRANGE_AUTH0_DOMAIN`, `LAGRANGE_AUTH0_CLIENT_ID`, `LAGRANGE_AUTH0_CLIENT_SECRET` 세 환경변수를 미리 export해야 한다. 게이트는 부모 환경을 상속하지만 이 값들을 설정해 주는 코드는 저장소 어디에도 없고, 게이트가 secret 파일을 직접 읽지도 않는다 — 자격증명 주입은 운영자의 명시적 행위로 남긴다. secret은 `"$(cat deploy/secrets/auth0_client_secret)"`로 주입하고 인자나 로그에 남기지 않는다.

배포 대상 앱은 JP 테넌트의 `YZ4T7g575IohtS1HsltlFAiU7AlyUUuI` **하나**다. 검증 과정에서 다른 테넌트의 앱(`kwaoPWGvfvRQWlAIwUQd3LtiYr67UlAI`)이 후보로 등장했으나 이 저장소와 무관하며, 그 앱의 secret으로는 pin된 client가 인증되지 않는다.

### 2.9 KOSPI200/KOSDAQ150 후보 연구 vertical (2026-08-17)

개별주식 후보 연구 경로가 KOSPI200 단일 기본값에서 **KOSPI200 + KOSDAQ150 두 universe**로 확장됐다. Migration `0045`가 universe registry와 source snapshot/run/feed/sequence의 universe-scoped identity를 추가하고, 동일 종목이 두 지수에 속해도 두 ranking context를 보존한다. 기존 `0042`~`0044`는 수정하지 않았고 up/down checksum이 기준선과 일치한다. `0045` down은 KOSDAQ row·binding뿐 아니라 registry 생성 이후 발행된 publication-only source 이력도 감지해 데이터 손실 가능성이 있으면 거부한다.

수집은 fundamentals, investor flows, market status, sector classification 공통 4종과 KOSPI200/KOSDAQ150 membership 2종을 하나의 immutable source batch로 seal한다. entitlement·dataset binding·canonical partition·PIT effective/available/cutoff 조건을 검증하며, credential/transport가 없는 production 실행은 READY를 가장하지 않는다. 계산기는 registry 순서대로 universe를 독립 스케줄링하고 universe별 score normalization, run, sequence, feed, Top 5를 발행한다. 한 universe가 source 부족으로 막혀도 다른 universe의 성공 feed는 유지되고 replay는 멱등이다.

API는 universe 생략 시 기존 KOSPI200 동작을 유지하면서 명시적 KOSDAQ150과 screener one/both 조회를 지원한다. signed cursor v2는 전체 immutable run-set과 universe 위치를 고정하고, v1은 universe를 생략한 KOSPI200 호환 요청에서만 수용한다. Web candidate feed, screener, 종목 분석에는 universe 선택과 badge가 추가됐고 양쪽 지수의 동일 종목을 dedupe하지 않는다. OpenAPI JSON/TypeScript 생성물도 함께 갱신됐다.

검증은 migration contract 25/25, source/compute/API live tests, full workspace fmt/check/strict Clippy/tests, Web 69 unit + Playwright 3, CI contract 6/6을 통과했다. Docker smoke는 실제 research-worker와 candidate-runner를 사용해 공통 4 + membership 2 sealing, 두 universe별 Top 5, runner 2회 replay idempotency를 no-SKIP으로 확인했다. 독립 reviewer 최종 판정은 `P0=0`, `P1=0`, `core P2=0`, `P3=1`, `OK`다. 남은 P3는 source-missing readiness 메시지의 universe별 세분화로, correctness/release gate를 막지 않는 observability 항목이다.

이 완료 판정은 synthetic fixture를 사용한 코드·QA vertical과 KIS wiring에 대한 것이다. **실제 KIS production endpoint/credential, broker data-rights/entitlement, 운영 backfill과 dataset pin은 여전히 미완료**이며 실제 feed가 live라는 뜻이 아니다.

### 2.10 phase1 게이트 Linux 이식과 이 호스트 최초 증거 (2026-08-17, `5b3f832`)

게이트를 Linux에서 실행 가능하게 만들자 **이 게이트가 실행되지 않은 테스트에 PASS를 줄 수 있는 경로 3개**가 드러났다. §3.3("검사 도구 자체의 결함")의 연장이며, 게이트가 검사하는 내용을 바꾸는 일이므로 전부 커밋 메시지에 선언했다.

| # | 결함 | 실제로 실행된 테스트 | 수정 |
|---|---|---|---|
| E2 | `run_cargo`가 이미 `--`가 있는 호출에 `-- --nocapture`를 덧붙여 `cargo test … -- --ignored -- --nocapture`가 됐다. libtest가 두 번째 `--`와 `--nocapture`를 이름 필터로 읽어 5개 중 **0개** 실행 후 exit 0 → 게이트는 "real Auth0 tenant suite green" 기록 | 0 / 5 | cargo 인자와 libtest 인자를 분리해 구분자 하나만 삽입 |
| E4 | `cargo test -p auth protocol`은 테스트 **이름** 필터라 아무것도 매치하지 않는다. `invites`도 0개, `stepup`만 5개 중 4개 | 0 / 0 / 4 → **32 / 15 / 5** | `--test <target>` 사용. 세 스위트가 transcript 한 경로를 공유해 서로 덮어쓰던 것도 분리 |
| E7 | 준비 판정이 TCP 프로브뿐이고 자식이 아닌 subshell PID를 기록했다. 이 호스트에서는 mock이 `EADDRINUSE`, next dev가 `Cannot find module`로 죽었는데도 **다른 워크트리가 그 포트를 서빙 중이라 두 포트 모두 응답** → 게이트가 남의 앱을 상대로 Playwright를 돌렸다 | — | `exec`로 자식 PID를 잡고, 포트 전후로 생존 확인, 포트 override 허용, 의존성 부재 시 조기 차단 |

일반화 가드 2개를 함께 넣었다. 검사는 **cargo exit 0 + 최소 1개 테스트 실행**일 때만 PASS다(phase2 게이트가 Todo 35부터 쓰던 계수 방식). 그리고 **QA DB 도달성을 선검사해 안 되면 exit 2**, 판정 없음이다 — E5는 DB-gated인데 `DATABASE_URL`이 없으면 스스로 skip하고 skip은 passed로 집계되며, 반대로 DB가 죽어 있으면 모든 DB 검사가 suite failure가 된다(phase3가 그래서 DENIED를 발행했던 사고, §3.3). 게이트는 DB를 띄우지 않는다 — 공유 인스턴스는 `full-system-gate.sh`가 소유한다.

**이 호스트 최초의 phase1 판정** (2026-08-17T08:32:21Z, disposable QA DB, `LAGRANGE_AUTH0_*` export):

| 검사 | 결과 | 비고 |
|---|---|---|
| E1 written-rights | `BLOCKED_EXTERNAL` | `krx.entitlement.example.json`이 placeholder — E1 조달 대기, 정상 상태 |
| E2 vendor-auth0 | **PASS** (3) | §2.8의 실 테넌트 검증이 게이트 증거가 됐다 |
| E3 auth0-simulator | **PASS** (10) | |
| E4 auth0-invite-mfa | **PASS** (52) | 이전 게이트에서는 4개만 돌았다 |
| E5 phase1-five-user | **PASS** (5) | DB-gated, 실제 실행 확인 |
| E6 restore-policy | **PASS** | |
| E7 playwright-phase1 | `BLOCKED_EXTERNAL` | `apps/web/node_modules` 미설치 — 외부 차단이 아니라 **환경 미비**, 저장소 루트에서 `npm ci`(apps/* 는 npm workspaces라 루트에만 lockfile이 있다) 후 `npx playwright install`로 해소 가능 |
| **VERDICT** | **`BLOCKED_EXTERNAL_DATA_RIGHTS`** | E1 때문이며 이것이 Phase 1의 정상 결과다 |

증거는 `.omo/evidence/task-28-lagrange-station-implementation.json`에 있다. **`.omo/`는 gitignore 대상이므로 이 판정도 이 호스트에만 존재한다** — §2.6이 지적한 성질은 변하지 않았다.

E7은 §2.11에서 닫혔다. 남은 것은 phase2/phase3/종합 게이트 재실행이다(6b는 아직 부분 완료다).

### 2.11 E7 해소 — 게이트의 npm workspaces 가정 오류 2건 (2026-08-17)

web 의존성을 설치하자(`npm ci` 저장소 루트 → `npx playwright install`) E7이 여전히 열리지 않았다. 원인은 환경이 아니라 게이트였다. **`apps/*`는 npm workspaces라 의존성이 전부 루트 `node_modules`로 hoist되고 `apps/web/node_modules`는 아예 생성되지 않는데, 게이트가 그 경로를 두 곳에서 직접 참조하고 있었다.**

| 위치 | 증상 | 수정 |
|---|---|---|
| 사전조건 | `[ -d apps/web/node_modules/@playwright ]`가 거짓 → "dependencies not installed"를 기록하고, **그 해결책으로 방금 실행한 바로 그 `npm ci`를 안내**했다. 검사가 영원히 못 풀린다 | `require.resolve("@playwright/test", {paths:[apps/web]})`로 자식과 같은 방식으로 해석 |
| next 기동 | `node node_modules/next/dist/bin/next`를 상대 경로로 실행 → `MODULE_NOT_FOUND`. 게이트는 이를 "next dev exited immediately; **port may be taken by another worktree**"로 보고해 원인을 포트 충돌로 오인하게 했다 | `require.resolve("next/dist/bin/next", …)`로 해석하고, 해석 실패 시 조기에 의존성 부재로 보고 |

§2.10의 세 결함이 **실행 안 된 것을 PASS**로 만든 반면 이 둘은 반대 방향, 즉 **설치된 것을 미설치로** 보는 오탐이다. 닫히는 쪽이라 위험도는 낮지만 E7을 도달 불가 상태로 고정시킨다는 점에서 결과는 같다.

포트는 override가 실제로 필요했다 — 기본값 38180/33000을 이 호스트의 다른 워크트리가 이미 점유하고 있어 `PHASE1_E7_MOCK_PORT=38191`, `PHASE1_E7_APP_PORT=33011`로 실행했다. §2.10의 이식이 추가한 override와 자식 PID 확인이 없었다면 또다시 남의 서버를 테스트했을 상황이다.

`npx playwright install`이 출력한 호스트 라이브러리 누락 경고(libwebp, libmanette, libenchant 등)는 WebKit/Firefox용이며 `apps/web/playwright.config.ts`는 chromium 단일 project라 무관하다. chromium 실제 기동으로 확인했다.

**재실행 판정** (E1 외 전 항목 PASS):

| 검사 | 결과 |
|---|---|
| E1 written-rights | `BLOCKED_EXTERNAL` — placeholder entitlement, 조달 대기 |
| E2 vendor-auth0 | **PASS** (3) |
| E3 auth0-simulator | **PASS** (10) |
| E4 auth0-invite-mfa | **PASS** (52) |
| E5 phase1-five-user | **PASS** (5) |
| E6 restore-policy | **PASS** |
| E7 playwright-phase1 | **PASS** — chromium 4개 전부 통과(16.1초): 5인 추천 조회, 5인 백테스트, member의 Owner admin 차단, entitlement 차단 시 KR 파생 표면 전면 거부 |
| **VERDICT** | **`BLOCKED_EXTERNAL_DATA_RIGHTS`** — 이제 **E1 단독**이 유일한 차단 사유다 |

이 실행의 트리는 `c362216`, 즉 **multi-universe 후보 연구가 병합된 현재 main**이다(§2.10의 08:32 실행은 병합 이전 트리였다). 따라서 이것이 현재 main 기준의 phase1 증거다.

**이 호스트에서 phase1의 코드·환경 요인이 전부 소진됐다.** 남은 `BLOCKED_EXTERNAL_DATA_RIGHTS`는 KIS broker data-rights/entitlement라는 외부 조달 항목 하나이며, 그것이 없을 때 닫히는 것이 이 게이트의 존재 이유다.

### 2.12 오늘 출시 감사 — 전체 게이트와 Linux 배포 preflight (2026-08-17, `61af2bb`)

`review-work-progress`에서 Linux 운영 배포 경계를 다시 점검하고 `61af2bb`(`fix(release): harden Linux deployment preflight`)를 로컬 커밋했다. 이 커밋은 아직 원격에 push하지 않았다. 변경 범위는 다음과 같다.

- recommendation runner의 production env 예제를 추가하고 DB password file, dataset pin 5종, health state, 로그 설정을 명시했다.
- Paper Rust 바이너리와 shell entrypoint가 같은 경로를 덮어쓰던 런북을 고쳐 바이너리는 `paper-runner-bin`, wrapper는 `/opt/lagrange/bin/paper-runner`로 분리했다.
- Linux runbook의 오래된 WSL·Compose·migration·secret provisioning 설명을 현재 구현과 migration `0045`에 맞췄다.
- Phase 2/3/F3와 Paper/recommendation smoke가 Docker socket 권한 부족을 QA DB 장애로 오진하지 않고 exit 2 환경 오류로 거부하도록 했다.
- recommendation smoke에 `--static-only`를 추가했고 systemd env 예제와 Paper wrapper 설치 경로를 정적 회귀 검사로 잠갔다.

정적 배포·DB·Compose·secret·systemd 검사, CI contract 6/6, release binary 두 개 빌드와 `--help`, GitHub required CI, research-worker smoke를 확인했다. Phase 1은 E2~E7 통과/E1 단독 차단, Phase 2는 P1~P7 통과/외부 차단, Phase 3는 L1~L11 통과/X1~X2 차단, F3는 failures·restore `PASS`를 포함해 `BLOCKED_EXTERNAL`을 발행했다. Playwright Chromium은 호스트에서 `libasound.so.2` 하나가 빠져 있어 Ubuntu `libasound2t64` 패키지를 `/tmp`에 비권한 추출하고 이번 프로세스의 `LD_LIBRARY_PATH`로만 주입해 E7 4개를 실행했다. 시스템 패키지는 변경하지 않았다.

아직 `/etc/lagrange`, `/opt/lagrange`, `/var/lib/lagrange/data`와 production systemd 유닛은 설치되지 않았고, runtime DB/session/CSRF/cursor/TLS/KRX/KIS secret 및 실제 production dataset도 없다. 따라서 오늘 가능한 결과는 **코드·게이트 기준 release candidate + Owner-only 준비**까지다. Member KR-derived surface와 Live trading은 외부 증거가 생길 때까지 계속 비활성화해야 한다.

### 2.13 초대 그룹 계좌·주문·리포트 공유 조회 (2026-08-17, 작업 트리)

초대된 사용자는 서로의 Paper 계좌 목록·계좌 상세·주문·포지션·성과·lineage·parity와 백테스트 실행·지표·요약 리포트를 조회할 수 있다. 응답은 `owner_user_id`와 현재 사용자의 변경 가능 여부인 `can_manage`를 함께 반환하며, Web은 계좌 선택기를 제공하고 공유 리소스에서 바인딩·취소·robustness 실행 같은 소유자 전용 조작을 숨긴다.

DB의 FORCE RLS 소유권 정책은 완화하지 않았다. 공유 GET/조회성 compare만 기존 SELECT 전용 admin role을 사용하고, 생성·바인딩·취소·robustness 등 mutation은 계속 actor-scoped app role을 사용한다. 따라서 타인 계좌/리포트 조회는 200이지만 타인 리소스 변경은 404로 닫힌다. 원본 백테스트 artifact 다운로드, 추천 run, 알림, Paper 리밸런싱 미리보기, Live 경로는 이번 공유 범위에 포함하지 않았다.

검증 결과: API Paper 5/5, Backtest 8/8, Phase 1 5/5, Web unit 71/71, 관련 Playwright 14/14, TypeScript, production build, Biome, rustfmt, strict Clippy, OpenAPI drift/type 생성이 통과했다. 이 변경은 아직 원격 push·배포하지 않았다.

---

## 3. 최근에 고쳐진 것 (2026-08-08 ~ 08-17)

### 3.1 관통하는 패턴 — 결함은 이음매에 산다

이 기간에 찾은 결함 ~10건은 전부 같은 형태였다: **컴포넌트는 정확하고, 그 테스트는 통과하는데, 다음 컴포넌트로 잇는 코드가 없거나 틀렸다.** 신호도 항상 같았다 — **연결 함수를 부르는 테스트가 없다.** (예: 라우트의 실제 진입점 `submit_through_connection`은 테스트 0개, 그 아래 계층은 22개.)

### 3.2 백테스트 경로

| 결함 | 수정 |
|---|---|
| 큐에 넣은 백테스트를 **실행하는 프로세스 자체가 없음** | `943b1b3`, `d000485` — 러너 데몬 |
| 전략 어댑터가 매매하지 않음 | `ff33b5a` |
| 수수료가 한 번도 부과되지 않음 (+ 이를 잡아야 할 원장 검사가 날짜 비교 버그로 영원히 False) | `21a8fd3`, `f308226` — 버전 비용 프로파일 부과, 손계산 수수료(14,914원)를 Rust·Python 양쪽에 고정 |
| **요청한 기간이 통째로 무시됨** — 전 구간이 돌고 요청 기간인 척 보고 | `592f9fb` + `8c411d9` — 2단계였다: 행 필터만으론 부족했고(카탈로그가 세션 이벤트를 전 구간 리플레이), `BacktestRunConfig start/end`로 리플레이 자체를 제한. 물리적으로 자른 데이터셋과의 일치로 검증 |
| `cost_profile_id` 무검증 — 저장소 전체가 어디에도 해석되지 않는 철자를 사용 | `67982ce` — 해석기 단일화, 제출 시 400 |

### 3.3 검사 도구 자체의 결함

| 결함 | 수정 |
|---|---|
| phase3 게이트가 DB 없이 **DENIED**를 발행 (환경 문제를 코드 결함으로 보고) | `57997cb` — 판정 없이 exit 2로 거부 |
| `phase1-gate.sh`(WSL 전용)를 Windows에서 돌리면 조용히 오답 | 〃 — 거부 가드; Windows는 `.ps1` 쌍둥이 |
| 종합 게이트가 하위의 exit 코드를 삼켜 낡은 증거를 신선한 것처럼 읽음 | 〃 — exit 2 전파 |

### 3.4 라이브·페이퍼 감사 (발견 5건, 전부 처리)

| # | 심각도 | 결함 | 수정 |
|---|---|---|---|
| L-1 | **치명** | **리스크 게이트가 실제 주문이 아니라 테스트 픽스처(`snapshot_all_green`)를 심사.** 12개 검사 중 9개 무력화. 한도값도 픽스처 | `cab5c3a` + 회귀 잠금 `3f67e18` — 요청·저장소에서 실제 스냅샷 구성, `risk_limits` 테이블 최초 배선 |
| L-2 | 높음 | `"SELL"`이 아닌 모든 값(오타·공백·빈 문자열)이 조용히 **매수**가 됨 | 〃 — 라우트 400, 타입으로 운반 |
| L-3 | 중간 | 소수 수량을 문서화된 계약과 반대로 조용히 버림 | 〃 — 거부 |
| P-1 | 중간 | 게이트의 계좌 현금이 권위(`cash_ledger`)가 아닌, 아무도 쓰지 않는 저장 컬럼에서 옴 | `c1642a6` — 원장 파생 + **원장 자기 대조**(`balance` vs `SUM(amount)`, 불일치 시 거부) |
| P-2 | 높음 | **실행되지 않은 Paper 세션이 "완료"로 통지됨** — `Executed`는 호출자의 주장일 뿐 검증 없음 | `9e45091` — 원장에 주문이 없으면 `Failed`로 강등 + CRITICAL 통지 |
| 부수 | — | 일일 주문금액 집계가 존재하지 않는 상태명(`'CLAIMED'`)을 제외 → 게이트 미통과 인텐트가 한도를 잠식 | `8242028` |

수정 과정에서 수정 코드 자체의 버그 2건(FORCE RLS 하에서 bare pool 읽기, 존재하지 않는 상태명)을 새로 쓴 이음매 테스트가 잡았다 — **이음매 회귀 테스트를 먼저 쓰는 것이 검증 수단으로 실증됐다.**

### 3.5 Paper 실행 경로 + 게이트 배선 + 증거 복원 (2026-08-10)

| 항목 | 내용 | 커밋 |
|---|---|---|
| **Paper 실행·러너·종가 평가** | `execute_session`/`run_and_settle` 경로에 worker-wide `run_cycle`과 `paper-runner` 바이너리를 연결했다. `value_account`가 `close_valuation_event`와 원장 자기대조를 사용해 불변·멱등 `daily_equity`를 기록한다. 11개 새 이음매 테스트가 정확한 금액, 미래·누락 close, 충돌, LIVE·교차 테넌트 거부, 대상/통지 중복 방지를 검증 | `cf8704a`, `8da6548` |
| **게이트 입력 5개 배선** | `strategy_promotion`/`instrument_allowed`에 이어 `market_session` ← `trading_calendars`, `data_freshness` ← 최신 KRX EOD `data_batches.retrieved_at`, `IntentConflict` ← actor-scoped 미종결 `order_intents`. 누락·오류는 `Unknown`으로 유지 | `85f1902`, `d7d75c7` |
| **P6/P7 증거 복원** | 실제 백업 생성(`scripts/backup/create.sh`) → 격리 타깃 복구(`scripts/backup/restore-and-verify.sh`, `verdict: SUCCESS`) → 장애 주입 15개 시나리오 재검증. 조작 없이 실제 인프라로 재현 | (증거 재실행, 코드 변경 없음) |
| **Paper 표시 현금 대조** | `PaperRepo::equity`가 `cash_ledger`와 as-of 대조(`LATERAL JOIN`)해 `cash_reconciled` 플래그를 반환. 불일치해도 화면은 보여주되(FR-PAPER-003) 사실대로 표시 | `e99385c` |

**US-006 해결:** Phase 0 v1은 논리 Decimal을 미리 스케일링해 10,150 KRW를 `101,500,000.0000`으로 읽었다. 승인된 v2 기준선은 `10150.0000` 논리 Decimal을 저장하고 catalog/simulation 경계에서만 raw scale-4로 변환하며, 불변 `version=2` 파티션을 사용하고 Phase 0 및 robustness provenance를 재생성했다. v1은 역사 기록으로만 남으며 활성 데이터셋으로 사용해서는 안 된다.

### 3.6 빌드 인프라

- 타깃 디렉터리 95GB → **13GB** (`9e79028`): MSVC는 디버그 정보가 켜져 있으면 PDB를 통째로 쓰므로, 의존성만 `debug = 0`. polars 링크 바이너리 하나의 심볼이 790MB → 173MB.
- 단, **카고는 옛 산출물을 지우지 않는다** — 긴 세션 뒤 `cargo clean` 필요.

### 3.7 연구 메타데이터 발행 경로 (2026-08-11)

| 항목 | 내용 | 커밋 |
|---|---|---|
| **Raw→PostgreSQL 원자 발행** | 검증된 동일 source batch의 4개 파일 lineage를 `data_batches`에 기록하고, 캘린더 이력과 현재 projection을 같은 트랜잭션으로 발행한다. 충돌·부분 상태는 영구 오류로 닫힌다 | `bf041f5`~`96f4212` |
| **정정·복구 계약** | 캘린더 version 이력은 append-only이고 최신 retrieval만 projection을 전진시킨다. Recovery는 exclusive commit lock 아래 orphan을 evidence 재동기화 후 실제 JSONL line으로 append·sync하고, 그 durable append order의 high-water snapshot과 immutable batch-ID cursor를 16건씩 재생한다. timeout/failure 뒤 마지막 검증 event 다음부터 재개하며 종료 후 suffix/high-water 불변을 확인해 orphan/정상/backdated append 누락을 막고 complete batch는 exact replay로 검증한다 | `d5fcc38`~현재 |
| **worker·관측성** | `--once --date`, 16:30 KST daemon과 at/after-schedule 즉시 catch-up, startup 및 매 daemon cycle 직전 paged recovery, 10초~600초 retry, stable JSON events/errors, batch-date-aware 345600초 healthcheck, synthetic-production 선차단을 구현했다 | `125eac1`~현재 |
| **Compose·Risk 이음매** | direct host `<data>/raw` 계약, `research_writer` 최소권한, secret 파일, no-follow recursive Raw UID init, exact constraint 정의/column/index/normalized append-only function body까지 닫는 non-root schema gate와 mutation smoke를 연결했다. Risk Gateway와 health는 적용 가능한 최신 `EOD` 및 역사 backfill을 stale로 유지하는 동일 effective instant를 사용하며 `EOD_UNAVAILABLE`은 제외한다 | `30e2679`~현재 |

이 완료 판정은 저장·발행·복구·배포 **이음매**에 대한 것이다. KIS HTTP/token/provider wiring은 저장소에 있으나 production credential/endpoint, broker entitlement-aware evidence, 외부 role/secret/data-volume provisioning과 초기 backfill은 구현·조달·검증되지 않았다. 따라서 실제 KIS feed가 운영 중이라는 뜻이 아니다.

### 3.8 GitHub Actions CI (2026-08-11)

- Pull request와 `main` push는 policy, rustfmt, workspace 전체 strict Clippy, deterministic Phase 0 생성, disposable PostgreSQL, Rust workspace 전체 테스트를 각각 독립 GitHub-hosted runner에서 수행한다.
- `main` push는 별도 runner에서 기존 research-worker Docker/Compose functional smoke를 한 번 더 수행한다. 수동 `workflow_dispatch`는 지원하지만 **`schedule`/nightly 트리거는 없다.**
- 260-session Phase 0 데이터는 tracked generator에서 780개 bar로 runner 내부에 생성되고 테스트 종료와 함께 폐기된다. `data/phase0`, Rust `target/`, 테스트 결과는 artifact나 cache로 업로드하지 않는다.
- 로컬 사전 검증에서 생성 데이터로 기존 clean-checkout `job-queue --test backtest_runner` 누락을 복구했고 12/12 통과했다. QA PostgreSQL을 포함한 `cargo test --workspace --locked --no-fail-fast`는 310.4초에 실패 binary 없이 종료했고, workspace all-target/all-feature Clippy `-D warnings`도 통과했다. GitHub-hosted Linux의 실제 디스크·시간 증거는 첫 push 실행에서 확정한다.

### 3.9 Auth0 confidential client 배선 (2026-08-12, main)

| 항목 | 내용 | 커밋 |
|---|---|---|
| **문제** | `HttpOidcTransport`가 Auth0 Regular Web Application(confidential client)인데 token exchange에 `client_secret`을 보내지 않았다. ADR-0002의 "PKCE가 confidential client 인증을 대체한다"는 서술 자체가 오류였다 — PKCE는 authorization code를 보호할 뿐, 어느 애플리케이션이 code를 상환하는지는 client 인증이 증명한다 | (설계 `a164eb5`) |
| **배선** | 배포 테넌트로 일본 리전 `lagrange-station.jp.auth0.com` 선택. `AUTH0_CLIENT_SECRET_FILE`로 mount된 secret 파일을 로딩(`zeroize`, 누락·빈 파일 fail-closed)하고, PKCE S256을 유지한 채 Client Secret Post로 token exchange를 인증 | `8c22f79`, `2d4aa94` |
| **비노출 경계** | secret은 provider-neutral `TokenRequest`·browser·URL·DB·로그·Debug 출력 어디에도 들어가지 않는다. token endpoint 실패 body redaction, vendor 진단 sanitize, 잔여 secret 경로 봉쇄 | `a7c4a15`, `81c60f9`, `e39438e`, `a03d8fc` |
| **배포 계약** | Compose가 gitignored `deploy/secrets/auth0_client_secret`을 read-only mount, 비밀 아닌 설정(`AUTH0_DOMAIN`/`AUTH0_CLIENT_ID`/`AUTH0_CLIENT_SECRET_FILE`)은 env로. secret 파일 provisioning은 **Windows 호스트 기준 서술이었고, Linux 호스트에는 2026-08-17에 배치됐다**(§2.8) | `afcbb77` |

**남은 것 없음 (2026-08-17 갱신):** vendor 스위트는 실 테넌트 상대 5/5 통과했고 secret은 Linux 호스트에 배치됐으며(§2.8), phase1 게이트가 **E2 = PASS**를 발행했다(§2.10~2.11). 자격증명을 위조해 통과시키는 것은 여전히 금지다.

### 3.10 고정 ETF 추천 파이프라인 (2026-08-12 ~ 08-13, `feat/recommendation-pipeline`)

큐에만 쌓이고 소비자가 없던 추천 표면(설계 문서의 "queue-only shell")을 실제 제품 흐름으로 만들었다. 이 경로는 의도적으로 `kr-etf-core-v1.yaml`의 **고정 11개 한국 ETF**로 한정된다. 별도 후보 연구 경로의 KOSPI200/KOSDAQ150 확장은 §2.9에서 완료됐지만, 임의로 구성 가능한 범용 동적 universe는 후속 범위다. 설계·계획은 `docs/superpowers/{specs,plans}/2026-08-12-recommendation-pipeline*`.

| 항목 | 내용 | 커밋 |
|---|---|---|
| **타입별 큐 claim** | 러너가 자기 job type만 claim(`claim_next_for`) — backtest 러너가 recommendation job을 훔치지 못함 | `f752b24`, `f75c8f4` |
| **DB lineage (0026)** | `recommendation_runs`에 job/dataset lineage와 manifest sha256, items/target 유니크 제약, `auto_apply_recommendations` opt-in, worker는 좁은 `schedule_recommendation_run` 함수만 실행 가능한 최소권한. 롤백 순서·스케줄러 활성화 fencing까지 hardening | `7c4fb29`, `682155f`, `942bdad`, `e09e618` |
| **입력 attestation** | pinned immutable dataset·universe를 계산 전에 attest, curated partition identity 검증, bounded factor window, 고정 유니버스 팩터 계산은 `factor-engine` 재사용 | `46d037a`, `d5020b6`, `a74ea85`, `a67fbff`, `c2797e8` |
| **격리 Python target generator** | 기존 버전드 전략 패키지를 allow-list된 자식 프로세스로 호출(strict JSON 계약) — 전략 의미론을 Rust에 중복 구현하지 않음. 자식 lifecycle/spawn·output 경계·플랫폼 race를 6커밋에 걸쳐 봉쇄 | `cbb47b6`, `810f448`~`51f1b02` |
| **원자 발행** | items + target portfolio + provenance + terminal run 상태를 한 트랜잭션으로. 발행 idempotency 검증, attestation lock, lock 후 replay snapshot 갱신 | `0506d84`, `fd3255b`, `4210b3e`, `836330a`, `01c2a48` |
| **러너** | queued run 실행, enqueue 후 revocation 처리, production lifecycle hardening, `recommendation-runner` 바이너리 | `de26f5b`, `9078f3d`, `6f4198d` |
| **API 제출** | 원자 비동기 제출, durable idempotency replay(단, mismatch는 비권위 — 저장된 응답이 진실을 대체하지 않음), 원자적 job 용량 제한 | `b236c85`, `531f871`, `2bad7c5`, `37f994c` |
| **scheduled→Paper** | 16:30 KST 스케줄 run만, opt-in 바인딩만 자동 발행 — 수동 run과 lineage 분리 | `fd3fc5b` |
| **Web 워크플로** | 첫 실행 제출(latest가 404여도), polling, 최신 성공 결과 contract 렌더링, 실패 이력 보존, active config로 실행 제한 | `e08a30f`, `217b578`, `a8c4e6b`, `fcc812a` |

이 위에 §2.5의 리밸런싱 미리보기(08-13, `58150dd`~`dc4dd0e`)가 얹혔다. 실제 KIS 데이터·broker entitlement 없이는 production 추천이 fail-closed로 차단되는 원칙은 이 경로에도 동일하게 적용된다.

### 3.11 추천 러너 운영 (2026-08-13)

- `recommendation-runner`는 16:30 KST 기본 스케줄과 시작 시 최신 적격 종가 catch-up을 사용한다. 활성 Paper 계좌 바인딩 중 `auto_apply_recommendations=true`인 경우만 자동 요청하며, 수동 요청과 lineage를 섞지 않는다.
- Compose/systemd는 curated 데이터와 고정 11-ETF universe를 읽기 전용으로 마운트하고 worker DB password를 `_FILE`로만 받는다. broker credential은 이 서비스에 주입하지 않는다.
- healthcheck는 non-secret runtime state(재시작 시 초기화), process heartbeat, read-only DB reachability, 마지막 schedule 결과(빈 cycle 포함), queue age, BLOCKED run 수를 보고한다. synthetic 11-ETF QA smoke는 실제 배포/큐 경로 검증용일 뿐 production data가 아니다.
- 실 KIS endpoint/credential, broker data-rights/entitlement 증거, 초기 backfill/dataset pin 및 운영 provisioning은 여전히 외부 blocker다. 이들이 없으면 production recommendation은 fail-closed로 차단되어야 한다.

---

## 4. 앞으로 해야 할 일

### 한눈에 보기 — 완료된 코드 작업과 남은 항목

| # | 항목 | 누가 | 지금 시작 가능? |
|---|---|---|---|
| 1 | Paper 러너 데몬 + `daily_equity` 종가 평가 | **코드 작업** | ✅ **완료** (`8da6548`, `cf8704a`) |
| 2 | 리스크 게이트 입력 5개 배선 | **코드 작업** | ✅ **완료** (`d7d75c7`, 연구 발행 이음매 `30e2679`) |
| 3 | 고정 11-ETF 추천 파이프라인 (제출→계산→발행→화면) | **코드 작업** | ✅ **완료** (§3.10, 브랜치) |
| 4 | 추천→Paper 자동화(scheduled opt-in) + 리밸런싱 미리보기 백엔드 | **코드 작업** | ✅ **완료** (`fd3fc5b`, §2.5) |
| 5 | Auth0 confidential client 배선 | **코드 작업** | ✅ **완료** (§3.9, main) |
| 6 | `feat/recommendation-pipeline` → main 병합 | **코드 작업** | ✅ **완료** (08-13 fast-forward, §2.6) |
| 6b | 전체 게이트 재실행(E7 포함) → Linux 호스트 최초 증거 발행 | **코드/운영** | ✅ **완료** — Phase 1/2/3, failures 30개, 실제 PITR, 종합 F3 재실행(§2.12) |
| 7 | 리밸런싱 미리보기 UI | **코드 작업** | ✅ **완료·리뷰 반영** (`79da609`+`e16b9da`, e2e 고정 `a6a9438`, §0.17~§0.19) |
| 8 | paper-runner·recommendation-runner 배포 서비스 활성화 | **운영자** | ◐ 배포 계약/preflight 완료, 운영 secret·volume·systemd 설치 대기(§2.12) |
| 9 | Auth0 vendor 스위트 실제 실행 → E2 증거 갱신 | **운영자** | ✅ **완료** — 스위트 5/5 통과(§2.8), phase1 게이트가 **E2 PASS**를 발행(§2.10) |
| 10 | phase-0 골든에 수수료 필드 추가 재승인 | **사장님 결정** | ⛔ 동일 |
| 11 | KIS 실제 provider endpoint / 기존 credential 재사용 / KIS 실계좌 | **운영자 provisioning / 별도 Live 범위** | ◐ 개인 단독 사용 entitlement는 08-21 해소. 기존 등록 KIS 키를 보호된 secret 경로에서 재사용하며 새 키를 요구하지 않는다. read-only endpoint 검증은 운영 작업이고 실계좌는 별도 Live 프로젝트다 |
| 12 | KOSPI200/KOSDAQ150 개별주식 후보 연구 vertical | **코드 작업** | ✅ **완료·독립 리뷰 OK** (§2.9, `ac97970`~`8c5ef9d`) |

Paper 엔진·추천 파이프라인·Paper 연계와 multi-universe 후보 연구의 저장소 내부 이음매는 완료됐다. KIS 개인 단독 사용 권리는 해소됐고 provider wiring과 기존 credential도 있다. 남은 것은 보호된 secret 경로·runtime copy 확인, production endpoint 검증, 운영 backfill과 dataset pin이다. **새 KIS 키를 요구하지 않는다. 다음 순서는 운영 호스트 provisioning이며, 실제 승인 범위는 계속 소유자 한 명이다. Member/Live를 활성화하지 않는다.**

### 4.1 소유자만 할 수 있는 것 — 외부 조달

| 항목 | 구체적으로 |
|---|---|
| **E1** KIS data-rights/entitlement | **해소(08-21):** 개인 단독 사용 권리를 소유자가 확정했다. ADR-0005와 해시 고정 `configs/data-rights/kis.entitlement.json`이 ACTIVE이며 `usr_owner`만 포함한다. 다중 사용자 권리를 다시 묻지 않는다. 기존 등록 KIS credential을 재사용하고 새 키를 요구하지 않는다. 실제 endpoint 검증, DB entitlement 등록, Raw volume, 초기 backfill/dataset pin은 별도 운영 provisioning이다 |
| **E2** Auth0 테넌트 | **해소(08-17):** 테넌트 선택·confidential client 배선(08-12, §3.9), Linux 호스트 secret 배치와 실 테넌트 vendor 스위트 5/5 통과(§2.8)에 이어, phase1 게이트가 **E2 = PASS**를 발행했다(§2.10). 이 항목은 더 이상 외부 조달 대기가 아니다 |
| **X1/X2** KIS 실계좌 | 별도 Live 프로젝트의 조건. read-only 개인용 출시에 필요하지 않으며 현재 범위에서 계속 비활성 |

KIS 개인 단독 사용 권리는 더 이상 외부 조달 항목이 아니다. 과거 E1 판정은 역사
증거로 유지하고 새 metadata를 사용해 게이트를 재실행한다. Member 접근과 Live는
권리 추정으로 넓히지 않고 명시적으로 비활성 상태를 유지한다.

### 4.2 소유자 결정 — 9건 모두 해소 (결정 당시 기록 유지)

1. ~~**phase-0 골든에 수수료 필드를 넣을지**~~ **이번 베타에서 이연 (2026-08-23).** 넣는 것은 승인된 기준값을 바꾸는 명시적 재승인 행위라 보류한다.
2. ~~**Phase 4 우선순위**~~ **이번 베타 이후로 이연 (2026-08-23).** §4.4 참조.
3. ~~**기업행사 7개 클래스 중 6개의 canonical 매핑**~~ **무상증자만 자동 처리하고 나머지는 fail-closed 유지 (2026-08-23).** 일일 EOD 경로
   (`crates/market-data/src/normalize.rs:1045`)는 ETF11 종목이면서 이벤트 날짜가 대상일과
   같은 non-bonus 기업행사를 만나면 그날 실행 전체를 닫는다. 매핑된 것은 bonus-issue
   하나뿐이다. **이건 매핑 코드를 안 짜서가 아니다** — 차단 사유가 코드에 적혀 있듯이
   KSD가 canonical action 계약이 요구하는 필드를 주지 않는다(dividend는 record/pay date만
   있고 문서화된 ex-date도 공시 시각도 없다). 매핑하려면 canonical 계약을 확장하고 어떤
   PIT 주장을 할지 정해야 하므로 원칙 1·4에 걸리는 **소유자 결정**이다.
   실제로 터지는지는 미확인 — 저장소 자체 증거(`docs/runbooks/stage6-source-contracts.md:550`)
   는 "ETF는 배당이 아니라 분배금을 지급한다"고 적고 있어 KSD `dividend`가 ETF11에 대해
   빈 응답일 가능성이 있으나, 그 관찰은 KIND 유형 체계에서 나온 것이고 KSD 응답을 확인한
   것이 아니다. §0.15 (3)/(4)의 첫 credentialed 실행에서 read-only GET 한 번이면 결판난다.

4. ~~**KIS entitlement의 DB 등록**~~ **등록·활성화 완료 (2026-08-23, §0.27) — 다만 §4.2-6이 남았다.** (아래는 결정 당시 기록) — `data_entitlements`가
   비어 있다. **오늘의 EOD publication을 막는 것은 이것이 아니다**(§0.23 — 08-18에는 같은 상태로
   성공했고, 실제 실패는 `PRICE_CURATION_FAILED`다). 다만 DB 함수
   `resolve_price_dataset_entitlement`와 `crates/auth`의 API 권한 게이트가 이 테이블을 읽으므로
   **candidate/Curated 승격과 사용자 화면에는 필요하다.** `provision-entitlement.sh register`는 `PENDING` 레코드를
   요구하는데 `configs/data-rights/kis.entitlement.json`은 `ACTIVE`다. **에이전트가 lifecycle을
   PENDING으로 바꾼 사본을 만들어 통과시키지 않았다** — 검증기를 만족시키려 권리 상태를
   위조하는 것이고, `activate --activation-date`도 소유자가 정할 값이기 때문이다. 소유자가
   (a) PENDING 레코드를 작성해 register → activate 2단계를 밟거나, (b) ACTIVE 레코드를 직접
   받아들이도록 흐름을 조정할지 결정해야 한다. 필요한 나머지 입력은 확인해뒀다:
   owner UUID `00000000-0000-4000-8000-000000000042`(users 테이블의 유일한 행),
   문서 `docs/decisions/0005-kis-personal-use-entitlement.md`, `jq` 설치됨.
   메타데이터/문서 파일은 0400/0600을 요구하므로 `/etc/lagrange/`에 보호 사본을 만들어 뒀다.

   **2026-08-23 추가 조사로 결정이 한 필드까지 좁혀졌다 (§0.25-②).** 이제 이것은 추정이
   아니라 **DB가 명시적으로 거부하는 차단 항목**이다 — PostgreSQL 로그에
   `ERROR: price dataset requires one exact active entitlement`
   (`public.resolve_price_dataset_entitlement` line 26). `register`의 jq 검증기를
   실제로 돌려 보니 **통과하지 못하는 조건은 `.lifecycle == "PENDING"` 하나뿐**이고
   provider·covered_datasets(9개)·covered_uses(10개)·covered_users·effective_from·
   effective_until·contract_document 해시는 전부 통과한다. 즉 (a)안은 **`lifecycle`만
   `PENDING`으로 둔 임시 입력 파일 하나**를 만들어 register → activate 2단계를 밟는 것이고,
   이는 권리 상태를 위조하는 것이 아니라 **설계된 lifecycle을 그대로 걷는 것**이다
   (저장소의 `ACTIVE` 레코드는 그 흐름의 최종 상태 문서다).
   `--activation-date`에 넣을 값도 레코드에 이미 있다: `effective_from = 2020-01-31`
   (`effective_until = 9999-12-31`). **소유자가 정할 것은 "(a)로 간다"와 활성화 날짜뿐이며,
   실행은 에이전트가 할 수 있다.**

5. ~~**KIS 달력의 `source_version` 모델**~~ **(나)안으로 해소 (2026-08-23, §0.29)** — 비교를 세션 날짜 범위로 좁혔다. 마이그레이션 불필요 — 테이블 UNIQUE 제약은 `0022`부터 이미 날짜 단위였고 교차 날짜 규칙은 `sink.rs`에만 있었다. 아래는 결정 당시 기록 — DB는
   `(exchange, source_version)` 하나에 `content_sha256`이 하나여야 한다고 강제하는데
   (`sink.rs:570`), KIS `chk-holiday`는 날짜마다 다른 문서를 주면서 `source_version`은
   `kis-chk-holiday-v1:schema-1`로 상수다. **둘째 날 publication이 반드시 충돌한다.**
   불변식 자체는 벤더가 발행된 달력을 몰래 바꾸는 것을 잡는 좋은 장치라 그냥 풀 수 없다.
   후보 (a) `source_version`에 세션 날짜를 포함 (b) KIS 달력을 별도 모델로 분리
   (c) 불변식을 세션 날짜 단위로 완화 — (c)는 원래 지키려던 것을 잃는다. 어느 쪽이든
   "source version"이 무엇을 뜻하는지에 대한 결정이라 원칙 1·4·6에 걸린다.

6. ~~**entitlement `contract_reference`의 권위**~~ **(a)안으로 해소 (2026-08-23, §0.28)** — operator-attestation URI로 등록해 함수가 해결된다. 아래는 결정 당시 기록 —
   `resolve_price_dataset_entitlement`는 Raw가 citing하는 참조와 DB `contract_reference`의
   정확 일치를 요구하는데, 전자는 `operator-attestation://l1nnx/kis-readonly/2026-08-18`,
   후자는 승인 레코드의 `document_reference`인 `repo://docs/decisions/0005-...md`다.
   한 필드가 "계약 문서 위치"와 "Raw가 citing하는 키" 두 역할을 겸하는 것이 원인이다.
   후보 (a) operator-attestation URI로 등록 — self-test 픽스처가 그 형태이고 기존 불변 Raw
   이틀을 살린다 (b) `RESEARCH_ENTITLEMENT_REFERENCE`를 repo:// 로 변경 — 앞으로만 유효하고
   08-18·08-19는 영구 미발행 (c) 두 역할을 별도 필드로 분리. **에이전트가 승인 레코드에 없는
   참조로 권리를 등록하지 않는다.**

7. ~~**`instruments` 카탈로그와 price coverage FK**~~ **(b)안으로 해소 (2026-08-23, §0.29)** — price 복구 경로가 카탈로그를 등록한다. 커버리지 하한은 master가 아니라 승인된 `APPROVED_EFFECTIVE_FROM`을 쓴다. 아래는 결정 당시 기록 —
   `publish_candidate_price_publication`이 `candidate_price_instrument_coverage`에 쓰고 그
   FK가 `instruments(id)`를 요구하는데 그 테이블은 0행이고 **프로덕션 writer가 없다**
   (`register_candidate_instruments`는 호출처 0). 반대로 `worker.rs:2927`의 계약 테스트는
   price 경로가 카탈로그를 요구하지 **않는다**고 단언한다. 코드 계약과 DB 스키마 중
   어느 쪽이 권위인지가 결정이다. 후보 (a) price publication이 coverage를 쓰지 않게
   (b) 고정 ETF 11종 등록 경로 신설 (c) FK 완화 — (c)는 coverage의 참조 무결성을 잃는다.

8. ~~**출시 스위치 — `ready` 전환과 five-pin 승인의 절차**~~ **owner-only vendor-snapshot beta로 해소 (2026-08-23~24, §0.32).**
   §0.15의 순서는 DatasetManifest·five-pin 확정과 계약 flag 전환에서 끝나는데, **그 행위의
   기준·주체·증거 요건이 이 문서 어디에도 없다.** 원칙 5(게이트 증거를 조용히 바꾸지 않는다)에
   따르면 `vendor_snapshot`/`strict_pit`/`ready` 전환은 명시적 승인 행위여야 한다. 정할 것:
   (a) 전환의 선행 조건 — 무개입 연속 발행 며칠을 요구하는지, 어떤 증거를 채택하는지,
   (b) DatasetManifest·five-pin 승인 절차(Stage4B CLI가 출력하는 `manifest_sha256`를 승인
   목록에 커밋하는 그 행위와 동일 계열, §0.17), (c) `strict_pit`은 과거 이력에 대해 영구
   불가이므로(§0.6, §0.14) 어떤 범위에서 무엇을 주장하며 출시하는지.
9. ~~**과거 데이터 정책과 SC-02 기준**~~ **Stage5 비엄격 PIT 가격 전용 6.5년 베타로 해소하고 10년 SC-02는 이연 (2026-08-23, §0.32).** 현재 발행분은 08-18·08-19
   이틀이다. 반면 Stage5의 1,608거래일(2020-01-31~2026-08-19, 매 거래일 정확히 11종목)은
   **Raw와 정규화까지 완료**돼 있고 Curated/DB publication/five-pin 앞에서 멈춰 있다(§0.2).
   즉 (b)안은 새 수집이 아니라 이미 가진 것을 발행하는 선택이다. 요구사항 SC-02는
   "10년 이상 일봉 백테스트"인데 Stage6 범위 시작일은 `2020-01-31`(약 6.5년)이다. 후보
   (a) KIS read-only 재백필 — 요청 예산 승인 필요, (b) Stage5 vendor snapshot을
   `vendor_snapshot=true`로 발행 — PIT 주장 없이 백테스트 입력으로만, (c) 당분간 일일 증분만.
   어느 쪽이든 **SC-02 기준을 유지할지 수정할지가 함께 결정된다.** 원칙 1·4에 걸린다.

### 4.3 코드 작업 — 착수 가능, 권장 순서

1. ~~**`phase1-gate.sh` native Linux 이식.**~~ **완료 (2026-08-17, `5b3f832`, §2.10)** — WSL 가드·PATH·`CARGO_TARGET_DIR`·DB 포트를 정리했고, 이식 과정에서 드러난 거짓 PASS 3건도 함께 닫았다. pyarrow 전제는 이 게이트에는 해당하지 않는다(추천 계산 경로의 문제이며 phase1 검사는 `prepare_phase0.py`를 부르지 않는다).
2. ~~**전체 게이트 재실행.**~~ **완료 (2026-08-17, `61af2bb`, §2.12)** — Phase 1/2/3, 양 단계 failures, 실제 PITR, 종합 F3를 재실행했다. 당시 판정은 외부 권리·실계좌 때문에 `BLOCKED_EXTERNAL`이었다. 권리 판정은 2026-08-21에 해소됐고 실계좌는 read-only 범위 밖이다. F1/F2/F4 판정문은 여전히 사람 재검토가 필요하다.
3. ~~**리밸런싱 미리보기 UI.**~~ **완료 (2026-08-22, `79da609`+`e16b9da`, §0.17~§0.19)** — 생성→폴링→적용 전체와 `INDICATIVE_NEXT_OPEN_REPLAN_REQUIRED` 경고 노출. 리뷰에서 나온 MAJOR 3건(권한 격리, 계좌 전환 리셋, Owner 역할 게이트)을 반영했고 e2e로 seam에 고정했다. Live 주문은 계속 범위 밖이다.
4. **배포 서비스 활성화.** Paper/recommendation/candidate runner에 실제 role-scoped DB URL과 curated/raw volume을 호스트 Secret Manager에서 주입한다. 저장소에는 비밀값을 넣지 않는다.
5. **실제 KIS provider와 운영 원천 활성화.** 새 credential을 발급하지 않고 기존 등록 KIS App Key/App Secret의 보호된 source/runtime secret을 검증한다. 이후 token/endpoint를 확인하고 확정된 entitlement metadata를 운영 DB에 등록한 뒤 `research_writer`, migration, Raw volume을 검증해 KIS calendar/EOD/instrument/corporate-action 원천을 공급한다. 고정 ETF 백필 후 후보 bridge와 KOSPI200/KOSDAQ150 source set은 별도 승인한다. 원천이 없거나 오래되면 게이트는 계속 닫힌다.

6. ~~**누적 큐레이션이 이틀치를 발행하지 못하는 결함.**~~ **코드 수정 완료 (2026-08-23,
   `b67ae1b`, §0.24) — 운영 검증은 남음.** 폴백을 병합 세션 집합에서 유도하도록 바꿨고,
   배치당 단일 세션 calendar를 주는 회귀 테스트를 세웠다. **남은 것: worker 이미지 재빌드 →
   `org.opencontainers.image.revision`이 새 커밋과 일치하는지 확인 → 08-19 재실행 →
   version=3과 DB publication 확인.**
7. ~~**`CurateError` 진단 가능성.**~~ **완료 (2026-08-23, `485c937`, §0.25-④)** —
   `PIPELINE_FAILED`와 `PRICE_CURATION_FAILED` 양쪽에 변종 이름을 담는 `detail` 필드를
   추가했다. 같은 벽에 두 번 부딪힌 뒤에 고쳤다.
8. ~~**08-19 `PIPELINE_FAILED`의 변종 규명.**~~ **완료 (2026-08-23, §0.26)** —
   `Sink(stage=Publish, SinkError::Conflict: calendar source version differs for KRX
   kis-chk-holiday-v1:schema-1)`. 원인은 §4.2-5로 등재했다.

**작지만 기록해 둘 잔여 항목** (아키텍트 검토에서 발견, 차단 아님): `strategy_promotion`(§3.5)이 계좌 단위라 그 계좌에 묶인 주문 전부를 승격된 것으로 본다 — 운영 원천이 채워져 결정적 검사가 되기 전에 재검토할 것. 이전에 기록한 `positions` 소유자 재확인 gap은 0038의 account-owner 복합 FK로 닫혔다. §0.16의 A(Paper 런타임 `CurateStore` 이중 경로)와 C(CI가 Python 스위트를 실행하지 않음)는 **2026-08-22에 종결됐다(§0.17)**.

9. **릴리스·타이머를 `6c2d18b`로 정렬 (2026-08-23 미완, `2026-08-24` 16:30 이전).** 이미지와 main은
   `6c2d18b`이고 릴리스·타이머는 `66b2a8c`다. 일일 경로 스크립트는 동일하므로 동작에는
   문제가 없지만 셋이 어긋난 상태다. `install-kis-daily.sh --apply`는 `Persistent=true`
   때문에 16:30 이후 설치가 금지되고, 설치 스크립트가 **이전 세대 타이머를 끄지 않으므로**
   교체 후 옛 유닛을 직접 `disable --now` 해야 한다(§0.25-⑤).
10. **`fsc-krx-listed` 수집과 실제 상장일 승격 (§0.29).** `instruments.listed_at`은 현재
   플랫폼 커버리지 하한(`2020-01-31`)이지 거래소 상장일이 아니다 — 우리가 수집하는 어떤
   소스도 실제 상장일을 주지 않는다. `register_candidate_instrument`는
   `ON CONFLICT (id) DO NOTHING`이라 **이 경로로는 영원히 못 고친다.** 실제 상장일을 넣으려면
   fsc-krx-listed 수집 + 별도 갱신 마이그레이션이 필요하다.
11. **daily-state 검증의 진단 가능성 (신규, 2026-08-23, §0.31-①).**
   `scripts/ops/kis-daily-production.sh`의 상태 파일 검증이 python stderr를 `2>/dev/null`로
   버리고 네 원인(missing/stale/malformed/not appendable)을 한 문장으로 접는다. 오늘 16:30
   실패의 원인 규명이 여기서 막혔다 — `CurateError`(§0.24-⑥)와 `PIPELINE_FAILED`(§0.25-④)에서
   이미 두 번 값을 증명한 조치와 같다. identity 불일치일 때 **어느 필드가 다른지**까지 내면
   같은 실패를 재조사 없이 읽을 수 있다(값은 모두 우리가 만든 문자열이며 provider 응답이 아니다).
12. **릴리스·이미지·타이머 3자 정렬 자동 검사 (신규).** §0.23이 "일치 검사가 없다"로 남긴
   항목이고 §0.25에서 셋이 어긋난 실제 비용을 치렀으며 **지금도 어긋나 있다**(main·이미지
   `6c2d18b` 대 릴리스·타이머 `66b2a8c`, §0.31-②). 배포 후 어긋남이 정상적으로 발생하는
   구조이므로 검사가 없으면 매번 사람이 기억해야 한다. 함께: 이미지 revision 라벨이 빌드된
   10개 중 4개에만 있다(§0.21 두 번째 정정) — 진단 수단이 함대의 다수에 없다.
13. **요구사항 갭 6건 (신규, §0.31-④).** 출시를 막지는 않으나 소유자 단독 운영에 실제로
   영향이 있는 둘을 먼저 볼 것 — 관리자 화면(Must인데 웹이 빈 화면)과 알림(`EmailTransport`가
   항상 실패하는 스텁이라 장 마감 추천 도착을 화면 확인 외에 알 방법이 없다).
14. ~~**owner-beta 가격 전용 추천 코드 경로.**~~ **완료 (2026-08-24,
    `299296f..fd10488`, §0.34).** 전용 DB/RLS → 봉인 queue 입력 → 계산·원자 발행·복구 →
    owner-only POST/GET API → 엄격한 Web 화면까지 연결했다. 독립 API/Web 재리뷰 `ACCEPT`,
    API 전체 테스트와 Web 104개 테스트를 통과했다. 이후 disposable PostgreSQL에서 RLS·
    persistence happy path와 `0052` lock privilege fix 증거를 얻었지만, 이는 운영 증거나
    실제 activation 증거가 아니다.
15. **owner-beta 백테스트와 운영 출시 증거.** 추천 경로와 같은 승인 5-pin·능력 flag를
    사용하는 전용 백테스트 제출/worker/result/API/UI를 구현하고, QA PostgreSQL에서 RLS·복구
    통합 테스트를 실제 실행한다. 그 뒤 production Web/image build, 정적 운영 게이트,
    backup/restore rehearsal을 수행한다. reviewed v2 approval record와 정확한 KSD action pin은
    이제 로컬에 커밋됐지만, installed image/release가 old empty registry를 embed하고 실제
    approval-check가 끝나지 않았으므로 등록·READY·publication·추천/백테스트 실행은 계속
    차단한다.

### 4.4 Phase 4 잔여

| 항목 | 상태 | 선행 조건 |
|---|---|---|
| PIT 재무 팩터 | **골격 완료** — 채우기만 남음 | 한국 재무 데이터 공급원 + 계약 |
| KOSPI200/KOSDAQ150 후보 universe | **코드·QA vertical 완료** (§2.9), 실제 feed 미활성 | KRX 개별종목 데이터 권리 + 실제 provider/credential |
| 임의 구성 범용 동적 universe | 미착수 | universe registry 운영 정책 + 데이터 권리 |
| 분봉·틱·호가 | 미착수 (`Cadence::parse("intraday")`는 현재 타입 오류로 거부 — 의도) | 시세 권리 + 신규 수집 파이프라인 |
| LEAN 연구 워커 | 평가 대상, **트리거 미충족** | 설계 §1263: 미국 Fundamental·LEAN Universe 확보 시에만. 현재 조건 0/2 |
| 순수 Rust NT 경로 확대 | 미착수 | 없음 — 지금 가능하나 사용자 가시 기능 아님 |

**데이터 권리 없이 앞 셋의 코드를 쓰면 검증 불가능한 코드가 된다** — 착수하지 않은 이유.

---

### 4.5 Owner-managed equity universe V2 WP-6b provider-free runtime remediation (2026-08-31)

WP-6b의 provider-free runtime/ops 검증만 수행했다. installed-release fake fixture는
`/tmp` 아래에 만들어지는데 production verifier가 의도적으로 `/tmp`의 01777 ancestor를
거부해 `release_root_untrusted`로 실패했다. fixture가 fakeroot ownership과 함께 그 private
parent의 trusted metadata를 모델링하고, 개발 umask가 만든 fixture directory를 0755로 맞추도록
고쳤다. production verifier의 release-root trust rule은 변경하지 않았다.

재실행한 V2 runtime static/self-test, production image static/self-test, production ops
static/self-test, 전체 ops static check, `cargo fmt --all -- --check`, `git diff --check`, 그리고
synthetic placeholder `docker compose config --quiet`은 PASS했다. 이 기록에서 Docker image build,
Docker container start, installer, deployment, credential read, provider call은 발생하지 않았다.
fake runtime self-test의 Docker는 local command stub이며 Docker daemon을 호출하지 않는다. V2
rollout profile은 기본 disabled이고, production deployment/activation은 여전히 별도 owner
authorization이 필요하다.

### 4.6 Owner-managed equity universe V2 WP-7 independent review (2026-08-31)

독립 read-only 리뷰에서 `OwnerEquitySourcePins`의 prior-generation optional field 2개가
factor-engine과 API DB test fixture에 전파되지 않아 해당 V2 test target이 `E0063`으로
컴파일되지 않는 medium finding 1건을 발견했다. 두 fixture는 prior generation이 없는 initial
source이므로 `prior_candidate_sha256: None`과
`prior_artifact_manifest_sha256: None`을 명시했고, 전체 initializer를 재검색해 추가 누락이
없음을 확인했다.

수정 후 factor-engine V2 11개, API V2 all-target 14개, OpenAPI contract 13개,
job-queue V2 16개, API cargo check, fmt/diff check가 PASS했다. 독립 재리뷰 최종 판정은
`ACCEPT`이며, high/medium correctness·security finding은 남지 않았다. 앞서 검증한 Web
typecheck/lint/build와 unit 166개, synthetic Playwright 8개, V2 runtime/image/production-ops
static/self-test와 synthetic Compose config도 유효하다. disposable PostgreSQL 기반 전체
migration/RLS/race 실행과 workspace all-target 전체 완료는 각각 로컬 DB 부재와 공유 Cargo
build lock 때문에 미검증으로 남겼다. production image build/start, deployment, credential read,
live KIS/provider call은 수행하지 않았고 V2 rollout은 계속 기본 disabled다.

### 4.7 Owner-managed equity universe V2 pre-release remediation and QA (2026-08-31)

배포 전 통합 리뷰에서 발견된 세 운영 차단점을 닫았다. 첫째, 기존 Owner와 이후 Owner 역할
부여 모두에 기본 `100/261/121` 정책이 자동 생성되도록 migration 0053에 seed와 FORCE-RLS
호환 trigger를 추가했다. 둘째, 16:30 KST 이전에는 현재 날짜를 사용하지 않고 provenance가
있는 최신 KRX 거래일만 선택하는 일일 incremental scheduler를 V2 runner에 연결했다. SQL
security-definer가 READY membership, prior admission, policy, entitlement, release commit과
idempotency를 다시 검증한 뒤에만 job을 만든다. 셋째, Web membership의 initial generation
`0`을 허용하고, disable 수락 직후 구 신호 snapshot을 숨긴 채 새 exact snapshot 또는 typed
unavailable 응답까지 polling하도록 고쳤다. API의 Add/Retry 범위도 현재 세션 종가가 확인되지
않으면 전일까지만 요청한다.

검증은 `cargo check --workspace --all-targets`, V2 job-queue 18개, runner 7개, API V2 15개,
Web unit 166개, typecheck/lint/build, synthetic Playwright 8개를 통과했다. 임시 PostgreSQL 18
컨테이너에서 migration 0053을 실제 적용해 RLS lifecycle, Owner policy trigger, incremental job
생성/중복 억제를 실행했다. 최초 실제 실행에서 schema-qualified `substring ... FROM` 구문의
PostgreSQL syntax error를 발견해 2-argument form으로 수정했고 재실행은 PASS했다. V2 runtime,
production-image, production-ops static/self-test와 전체 ops static check, fmt/diff check도
PASS했다. 이 단계에서는 production image build/start, release install, production DB migration,
credential read, live KIS/provider call은 아직 수행하지 않았다.

## 5. 개발 환경 주의사항 (반복 비용을 치른 것들)

**이 절은 2026-08-14 Linux 이관 이전의 Windows/WSL 환경 기록이다.** 함정 자체는 그 환경에서 실제로 치른 비용이므로 남겨두지만, 현재 Linux 호스트의 절차는 `docs/LINUX_MIGRATION_AND_OPERATIONS.md`를 따른다. Windows 원본은 런북 §12 체크리스트가 끝날 때까지 읽기 전용으로 보존한다.

**서비스가 실행되는 호스트는 native Linux 하나다(§2.8).** 따라서 아래 표에서 "Windows에서는 `.ps1` 쌍둥이를 쓴다"로 적힌 대응은 **역사 기록이지 현재 선택지가 아니다.** WSL 전용 스크립트는 이식 대상이다.

| 함정 | 대응 |
|---|---|
| WSL이 유휴 시 VM을 종료 → Postgres가 테스트 중 내려감 (`PoolTimedOut`) | 긴 스위트 전 `wsl -d Ubuntu -- sh -c 'sleep 3000'` 백그라운드 실행 |
| `command -v docker`는 **엔진이 죽어도 성공** | `docker version --format '{{.Server.Version}}'`으로 확인. phase2/3 게이트는 Docker QA DB(127.0.0.1:55432) 필수 |
| `phase1-gate.sh`는 WSL 전용 | 당시 대응은 Windows의 `phase1-gate.ps1` (이제 .sh가 스스로 거부한다). **현재는 Linux 단일 호스트라 이 우회가 없다 — 이식 필요(§2.8)** |
| 카고가 옛 산출물을 안 지움 — 하루 이터레이션으로 수 GB 누적 | 긴 세션 뒤 `cargo clean`; `CARGO_TARGET_DIR=C:/cargo-target/lagrange`는 셸마다 재설정 |
| 판정 아티팩트는 스냅샷 | 유의미한 변경 후 게이트 재실행 — 파일은 자동으로 낡는다 |
| 게이트를 백그라운드로 돌리면서 그 게이트가 빌드할 크레이트를 동시에 편집 | 편집 중간 상태(예: DTO 필드는 추가했는데 호출부는 아직)를 빌드해 가짜 `DENIED`/컴파일 실패가 남는다. 코드를 만지는 동안엔 게이트를 돌리지 말고, 편집 완료 + `cargo check` 클린 확인 후 돌릴 것. 원인 불명의 실패는 먼저 "지금 트리가 안정 상태였나"부터 의심 |
| PITR 복구 드릴은 `&`로 백그라운드에 넣지 말 것 | `run_in_background: true` 도구 자체가 백그라운드 처리를 하므로 셸 레벨 `&`를 더 얹으면 실제 스크립트가 끝나기 전에 "완료" 알림이 옴(도커 컨테이너만 뜨고 백업은 미완성). 스크립트를 그대로 포그라운드처럼 넘기고 도구의 백그라운드 기능만 쓸 것 |

### 5.1 현재 Linux 호스트의 함정 (위 표와 달리 지금 유효하다)

| 함정 | 대응 |
|---|---|
| **`/tmp` 사용자 쿼터 소진 → 모든 에이전트 셸이 동시에 죽는다** | `/tmp`은 디스크가 아니라 **tmpfs 7.3G**(램의 절반)이고 `usrquota`가 걸려 있다. `df`가 여유를 보여줘도 사용자 쿼터를 넘기면 `EDQUOT`다. 에이전트 툴이 명령 출력을 `/tmp`에 캡처하므로, 쿼터가 차면 `echo`조차 **출력 없이 exit 1**로 죽어 원인 파악이 매우 어렵다. 병렬 Rust 빌드가 주범이다. 긴 작업 전 `du -sh /tmp/* \| sort -rh \| head`로 확인하고, 모든 워커에 `TMPDIR`을 `/data` 아래로 지정할 것 — 다만 cargo/rustc가 일부 경로에서 `/tmp`을 직접 쓰므로 `TMPDIR`만으로는 부족하다 (2026-08-22, §0.18) |
| **`TMPDIR`을 `/data` 아래로 옮기면 PostgreSQL 검증 게이트 2개가 로컬에서만 실패한다** | 바로 위 칸의 `/tmp` 쿼터 대응과 **정면으로 충돌한다.** `deploy/db/integration-validation/validate.sh:101`은 `mktemp -d "${TMPDIR:-/tmp}/..."` 결과가 **리터럴 `/tmp/lagrange-pg-validation-self.*`와 일치하는지 검사**하고, 아니면 `unsafe self-test temp path`로 죽는다. `static-check.sh`는 이것을 호출하므로 같이 실패한다. 메시지가 권한 문제를 가리키는 것처럼 읽히지만 **경로 고정 가드**이며 디렉터리 모드와 무관하다(0777→0700으로 바꿔도 동일하게 실패). 이 두 게이트만 기본 `TMPDIR`로 돌릴 것. CI는 `TMPDIR`을 건드리지 않아 green이다 (2026-08-23, §0.24) |
| **`umask 0002` 때문에 정확한 파일 모드를 요구하는 static-check가 로컬에서만 실패한다** | 이 호스트의 umask는 `0002`라 체크아웃된 스크립트가 `0775`가 된다. `scripts/ops/static-check.sh`와 `deploy/secrets/runtime-static-check.sh`는 정확히 `0755`를 요구하므로 로컬에서 실패한다. **git은 `100755`로 기록하고 CI 러너는 umask 0022라 CI에서는 통과한다.** `( umask 0022; git clone --depth 1 ... )` 후 실행하면 확인된다. 이 실패를 트리의 결함으로 오인하지 말 것 (2026-08-22, §0.19) |
| **docker 그룹이 `/etc/group`엔 있는데 `id`엔 안 보인다** | 계정은 이미 `docker`(gid 983) 멤버다. 그런데 그룹 멤버십은 로그인 시 프로세스에 박히므로, 그보다 먼저 뜬 프로세스의 자손은 갖지 못한다. **UI 세션을 리로드해도 부모인 Paseo 데몬이 낡은 그룹 집합을 유지하면 소용없다** — `/proc/<pid>/status`의 `Groups:`로 조상 체인을 확인하면 어디서 끊기는지 보인다. 데몬을 재시작하는 대신 **`sg docker -c '<명령>'`**으로 획득하면 된다. `sudo`는 비밀번호를 요구해 비대화식으로 못 쓴다 (2026-08-22, §0.20) |
| **`sg`로 감싸면 `LD_LIBRARY_PATH`가 지워진다 → E7이 반드시 실패한다** | `sg`는 setgid 바이너리라 glibc가 보안상 `LD_LIBRARY_PATH`를 제거한다. E7의 chromium은 `libasound.so.2`를 필요로 하는데 이 호스트엔 시스템 설치가 없고 `/home/l1nnx/tools/pwlibs`의 사본을 `LD_LIBRARY_PATH`로 가리켜야만 뜬다. **phase1 게이트는 docker를 호출하지 않는다**(QA DB가 이미 떠 있기를 요구할 뿐)이므로 `sg` 없이 직접 실행할 것. 모르면 E7 실패를 코드 회귀로 오인한다 (2026-08-22, §0.20) |

---

## 6. 이 저장소가 지키는 원칙 (작업자를 위한 요약)

1. **Fail-closed.** 읽을 수 없으면 거부. `Unknown`은 허가가 아니다.
2. **권위는 하나.** 현금은 원장 재생으로만; 세율·수수료는 버전 있는 설정으로만; 파생 수치의 저장 사본은 두 번째 진실이 되므로 대조 없이 믿지 않는다.
3. **검증은 이음매에서.** 컴포넌트 테스트와 게이트 통과는 경로가 동작한다는 증거가 아니다. 실서비스 진입점을 부르는 테스트가 있는지 먼저 확인하라.
4. **없는 값은 없는 채로.** 0 대입·이월·기본값 대체는 하류에서 구분 불가능한 거짓 신호를 만든다.
5. **게이트 증거를 조용히 바꾸지 않는다.** 골든 재승인·게이트 입력 변경은 명시적 행위이며 커밋 메시지에 선언한다.
6. **차단을 위조하지 않는다.** BLOCKED_EXTERNAL은 실패가 아니라 이 시스템이 설계대로 멈춰 있다는 증거다.

### Wave24 review recovered; Wave25 source correction prepared — 2026-10-14

Reviewer a4b5c1b9-3354-400b-be82-b8dec4f87278 reached actual idle with activeTurn null
and pending0 at11:37:17.774UTC; full substantive final recovered11:37:27UTC within
the original60minute bound. Report496lines SHA256
`60970b3a03cd81899e74e2f8ad4fab6713cd1461ac8cf4f5afa4c97179ba5cf7` is preserved.
Coordinator verified all29 pins, committed target bytes and19 baseline references,
81 report links/line bounds, and concrete source/test anchors for R01–R16.

Four P1 groups cover privacy/type/closure and integration-target compile blockers;
twelve P2 groups cover strict-warning exposure, duplicate-field EOF parity, failure
lock-last lifetime, lock identity policy, wrong/masked/nondeterministic assertions,
missing operation/race coverage, stat-size mapping, preflight ordering and fixture
modes. These are validated static findings and written-coverage gaps, not executed
compiler/lint/test diagnostics. P1–P10 and all32 guard rows remain binding.
S2 source acceptance is withheld. All34 existing S2 definitions remain UNEXECUTED.
Old a888cd6 success excludes the new files and remains partial I0c evidence only.

Heartbeat aeaa4fa6 was deleted only after actual idle/pending0/full final recovery.
No running worker was redirected and no frozen source changed. The next package
owns only source.rs and daily_price_only_snapshot.rs; mod.rs and20 readonly references,
eight evidence artifacts and the accepted898-line contract stay frozen. Inventory
source-wave-25-S2-correction-inputs.json:152lines,
SHA256 `e03273e83e23948583fc8026622e7c83c5b255fb2db380cdde2f4f5391f006bf`.
A fresh Luna/max correction context avoids resuming the old implementer's observed
230408/258400-token context. This is no model/effort escalation. The sole configured
Astra/high profile is labeled coordinator; repository specified-implementation routing
selects Luna/max, whose availability was rechecked.

Only source/static verification is authorized locally. Independent correction review
precedes any new exact-candidate hosted CI; inspect existing runs first and dispatch
once. No old run is rerun/cancelled/duplicated. Negative bootstrap/rollback,0060,
provider/copy reconstruction/admission, diagrams before main, runtime/Owner/final C_R2
remain open. Current Mem0 context returned MCP_ERROR; no history recovered or memory
save is claimed, and no stale hook was retried.

### Wave25 actual correction startup and monitor

Fresh direct worker `3591c5d4-6111-4961-9423-c4f6ab1c6f60`,
codex/gpt-6-luna/max, actually started `2026-10-14T11:44:10.164Z`.
Model/effort, workspace wks_10fae7d550ab1704 and coordinator parent,
running/activeTurn and pending0 were verified. Completion/error/permission notification
was registered by create_agent; no permission mode override was supplied.
Its90minute reporting deadline is `2026-10-14T13:14:10.164Z`.

Only source.rs and daily_price_only_snapshot.rs are writable under the committed
`a89aa6b4955814ab9ec3b85b3d1bdd5b006e439e` correction brief and30 input pins.
The former implementer remains idle; no concurrent source writer exists.
Heartbeat `57665dd0` runs every two minutes,max60,expires `2026-10-14T13:44:37.427Z`.
It replaces deleted aeaa4fa6 after complete prior reviewer recovery. Recover exact
INCOMPLETE scope at the reporting bound, and renew/handoff before expiry; same-daemon
heartbeat cannot protect daemon outage. No new CI or operational action was started.

### Wave25 correction recovered; Wave26 review prepared — 2026-10-14

Correction worker3591c5d4 reached actual idle/activeTurn null/pending0 at12:22:07.583UTC;
full substantive final recovered12:22:17UTC within90minutes. The memory-only callback
was followed by recovery of the full78-line source report. Heartbeat57665dd0 was
removed after recovery. Source-only handoff addresses16finding groups; acceptance
remains withheld pending independent review and exact-candidate hosted verification.

Coordinator matched28 unchanged reference/evidence pins,2baseline blobs,94 report
links and the complete two-file delta. The worker source3986/c3233eb4 and test1896/754a32ec
are preserved in its report. After idle, coordinator fixed a new moved-PathBuf use
in the same-lock-inode test by moving a cloned hook_path; final source3987/4577d5f1,
test1896/754a32ec,mod9/700469d6 unchanged. Scoped rustfmt/diff checks passed; no compiler,
Clippy, parser, tests or operational action ran.45written definitions comprise44Linux
and1nonLinux excluded from Linux expectations. The previous34-definition inventory
and all prior CI evidence remain preserved.

The exact bounded review is Wave26 WP-4/I1b-S2-F-R, Sol/high, one new report,
60minutes from actual startup. Source/contract/D4/D5 and all pinned references freeze
before launch. Coordinator C01 and resource/EOF/FD-observer/lint questions are explicit
review inputs, not automatically closed findings. No new CI has been dispatched.
Mem0 context returned MCP_ERROR; no save is claimed and no stale hook was retried.

### Wave26 actual independent correction review startup

Source/handoff commit `7545094404628974c1bd626c84f6c3f704555f5f` is frozen.
Input inventory source-wave-26-S2-review-inputs.json has 186 lines, SHA256
`9bffe79342b2a5a1b61691ff63b6a1b36a992ddb9357d763479ae21272cc83bf`,
and 38 pins: 3 targets, 19 references, 16 evidence artifacts. The committed
correction delta and baseline copies are included. All 45 written definitions
remain UNEXECUTED; 44 are Linux expectations and one non-Linux case is excluded.

Existing independent reviewer `a4b5c1b9-3354-400b-be82-b8dec4f87278` was reconfirmed
actual idle/activeTurn null/pending0 before the complete standalone brief was sent.
The new WP-4/I1b-S2-F-R turn actually started `2026-10-14T12:38:23.234Z`.
Codex/gpt-6.1-sol/high, workspace/parent, running/activeTurn and pending0 matched;
background/notifyOnFinish were explicitly requested. No permission mode changed.
The 60-minute reporting deadline is `2026-10-14T13:38:23.234Z`.

Only docs/reviews/2026-10-14-r2-raw-snapshot-corrections-review.md is writable.
All R01–R16 (including R12a–h), P1–P10, T01–T32, 45 test definitions and coordinator
C01 require concrete independent disposition. No source/compiler/test acceptance
or new CI/push is claimed. Bounded correction may follow only after actual idle,
pending0 and full substantive final recovery; source-review closure precedes one
new exact-candidate hosted CI after existing-run query.

Heartbeat `b6352577` owns only this reviewer and scope, every two minutes/max60,
expiring `2026-10-14T14:39:01.434Z`. It replaces the deleted completed-correction
monitor57665dd0. Recover exact INCOMPLETE coverage at the reporting bound and
renew or hand off before expiry; same-daemon heartbeat cannot protect daemon outage.
The private startup receipt and owned-worker ledger record the actual lifecycle.
Historical successes/failures and all later operational/Owner/0060/diagram gates remain.

### Wave44 single candidate launch — 2026-10-15

S5a candidate `5a83e0d978444201237d404307f3e7ea8e79f037` is pushed and exactly one
[CI38728478625 attempt1](https://github.com/sihioov/Lagrange/actions/runs/38728478625)
was dispatched at11:35:58UTC after remote equality and all-event exact-head query0.
The pre-query unsupported gh flag failed before any receipt/dispatch; the corrected
all-page read query returned0. No retry/duplicate of a dispatched workflow.
Frozen287pins/231candidateblobs and33new written definitions await full hosted result.
Later documentation HEAD does not change the pinned candidate. Source remains frozen;
next protected-prefix preparation may use only new unregistered files. No new worker,
local project execution, provider action or runtime/Owner acceptance.

## Wave45 — first protected historical continuation, candidate and S5a-C01

S5a5a83e0d/run38728478625 is fully recovered before edits:8terminal jobs,7exact
checkouts,287pins/231blobs.31/33new cases pass;2positive timestamp fixtures fail
InvalidTimestamp before their assertions. Production observer remains byte-identical;
C01 adds the exact nine-digit fraction to those2strings only. No parser weakening.
All carried named regressions, strict lint, PG60/32/73/83/12, cleanup and other jobs
pass, while workspace/required fail. Full immutable failure receipt remains preserved.

New history.rs/candidate.rs and21private regressions implement only the first
approved-v3 continuation and its in-memory D4 candidate. The opaque approved base,
fixed calendar/grid, every original price overlap, exact arithmetic, complete source
documents and canonical bytes are bound. Daily admitted parents, persisted frontier,
immutable storage/admission/supply remain later. No synthetic approved handle exists.
Real full-base/factory and snapshot-to-candidate integration are not exercised by
these private fixtures; they remain explicit integration work. The production
approval/normalizer/discovery/SQL/workflow/dependencies and old tests stay unchanged.

Coordinator direct review and scoped standalone2024format only; no independent
review, local project execution, new delegation/provider/production action or
source acceptance. Freeze all21new and carried names/pins, query exact-head runs,
verify remote SHA and dispatch one new candidate. Never rerun/cancel/duplicate.
Ralph continues through R2; runtime/Owner/three trading days/final C_R2 remain open.

### Wave45 single candidate launch — 2026-10-15

Candidate `5f5f4e845de5011f7ee2e7d0a1fe0e27d0d18f18`,
[CI38732527740 attempt1](https://github.com/sihioov/Lagrange/actions/runs/38732527740),
created12:09:30UTC. All-event exact-head queries before/after push returned0, remote
SHA matched, then exactly one workflow_dispatch returned0 and one matching run was
recovered.303pins/243candidateblobs,21new definitions and33carried S5a names are frozen.
Other required groups retain their earlier exact inventories; no aggregate count
is treated as unique evidence. Wave44 failure remains immutable. Source acceptance
awaits full jobs/logs/checkout and named-result recovery. Coordinator direct only;
no local executable verification or delegation. Subsequent documentation commits
do not alter the candidate. Prepare only independent unregistered successor files
while CI runs. Runtime/Owner/three trading days/final C_R2 remain open.

### Wave45 acceptance and Wave46 preparation — 2026-10-15

5f5f4e8/38732527740 attempt1 is fully recovered SUCCESS:8jobs/7checkouts,303pins/
243blobs,21new S5b and33S5a named cases pass; all carried groups and PG32/73/83/12/
60checksums in both lanes/cleanup pass. [Bounded acceptance](reviews/2026-10-15-r2-daily-protected-prefix-acceptance.md)
retains the real approved-factory/full-candidate integration limit and all prior failures.
Wave46 now prepares descriptor-safe candidate storage, independent first candidate
verification and durable admission copy/readback. New unregistered artifact/admission
files were prepared without changing active CI pins. No local project execution,
new delegation, runtime/Owner/final acceptance. Ralph continues.


### 2026-10-15 — Wave46 S5c source prepared

R2-04/09: first candidate storage, independent first-admission comparison, copied
sealed admission and canonical full-price readback are written.27new definitions
are unexecuted:26Linux expected and1nonLinux excluded. Direct coordinator source
review/scoped2024format only; no local project execution or new delegation.
Real approved-factory/distinct-UID end-to-end and fault durability remain open.
See `docs/reviews/2026-10-15-r2-daily-artifact-admission-source.md`. Wave45 success
and earlier failures remain immutable. Freeze one successor candidate for hosted
CI; Ralph continues through daily-parent/frontier/supply and all remaining R2 gates.


### Wave46 single candidate launch — 2026-10-15

Candidate718d99d0f5db63636681b12457e32079b72f8c5c is frozen at313input pins/
250committed blobs.27new definitions:26Linux expected,1nonLinux excluded; carried
S5b21/S5a33 and earlier required groups have refreshed anchors. Before/after push,
all-event exact-head queries returned0 and remote SHA matched. One dispatch only:
run38737242162 attempt1, CI/ci.yml/workflow_dispatch/excited-dolphin, created
2026-10-15T12:46:39Z. Full recovery is pending; no compiler/test acceptance yet.
Never rerun/cancel/duplicate. While running, only unregistered successor files and
mutable coordinator tracking docs may change. All prior evidence remains intact.


### 2026-10-15 — Wave47 S5c-C01 after full failed-run recovery

Wave46 718d99d/run38737242162 attempt1:8terminal jobs/8logs/7checkouts,313pins/
250blobs recovered. S5c26Linux:10pass/16fixture UnsafePath failures before behavior
assertions;1nonLinux excluded. Prior named groups, strictClippy/format/web/Python/
PG32/73/83/12/60checksums/cleanup pass; workspace/required fail. Preserve all evidence.
C01 changes only test fixture parent from checkout to required HOME, keeping33088
production bytes identical and all27names. Exact rejected ancestor/ACL cause was not
printed. No local project execution or new delegation. Freeze one successor and
single hosted verification, not a rerun. Source/runtime/final C_R2 remain unaccepted.
Unregistered continuation/price_extension/frontier preparation is excluded.


### Wave47 C01 single candidate launch — 2026-10-15

Candidate2824dd0c2503ee37ab828bafdf0ddb0750974951, CI38740542364 attempt1,
created13:11:01UTC. Exact-head all-event query0/remotematch preceded one dispatch.
319pins/252blobs/26Linux expected plus1new exclusion are frozen. Full result recovery
pending; no acceptance. Prior failed candidate remains preserved. Only unregistered
successor files and mutable tracking docs change while the run is active.


### 2026-10-15 — Wave48 C02 protected hosted fixture

Wave47 2824dd0/run38740542364 attempt1 is fully recovered FAILURE:8jobs/8logs/
7checkouts,319pins/252blobs. Same16Root::open UnsafePath setup failures,10newpasses;
all prior named groups,Clippy/format/web/Python/policy/PG32/73/83/12/60checksums/cleanup
pass. HOME alone did not meet the fixture precondition; precise ancestor cause unknown.
C02 uses a new run/attempt-specific root0755 ancestor and runner0700 child in isolated
hostedCI, explicit test env, nonrecursive cleanup.33088productionbytes unchanged;
no guards weakened or local privileged/project execution. Scope is onlyartifact
privatefixture and CIworkspace harness.27names retained. Unregistered S5d/e drafts
remain excluded; no source/runtime/Owner/final C_R2 acceptance. See C02 review record.


### Wave48 C02 single candidate launch — 2026-10-15

Candidate69513a8e596ebecdac9736f276b9b2303dba8dc5, CI38744953343 attempt1,
CI/ci.yml/workflow_dispatch/excited-dolphin,created13:42:11UTC. All-event exact-head
queries before/after push returned0 and remote SHA matched; one dispatch only.
325pins/254candidateblobs,27retained names/26Linuxexpected/1newexclusion are frozen.
Full recovery must include explicit protected-fixture setup and nonrecursive cleanup
steps and four mode/UID/GID observations. No source/compiler/runtime acceptance.
Prior two failures remain preserved. Only unregistered successor preparation and
mutable coordinator tracking docs may change while CI runs. Ralph continues.


### Wave48 partial fixture diagnosis — 2026-10-15

The still-running workspace job printed16S5c fixture UnsafePath failures at
artifact.rs:972:69. Its explicit mode observations are root0755,/opt0777,
owned-anchor0755,runner-child0700. Thus /opt violates the unchanged no-group/other-
write ancestry guard; the precise first rejection is not instrumented. This is
partial evidence, not final run recovery. Web/PG/lint/format/policy/Python completed
successfully. Preserve the running candidate and all prior failures. After full
terminal recovery, move only the isolated test hierarchy directly below the observed
root0755, without chmod of any shared ancestor. Prepared unregistered daily-parent,
frontier and pure disabled supplier code can then join one bounded successor scope;
no acceptance or duplicate dispatch is inferred.


### Wave48 complete failure recovery — 2026-10-15

69513a8/38744953343 attempt1 FAILURE fully recovered:8terminaljobs/8logs/7exact
checkouts,325pins/254candidateblobs. S5c26Linux10PASS/16fixtureUnsafePath failures;
all retained named groups pass. Workspace also contains the independent failure
`paper_io::tests::stalled_blocking_work_returns_at_its_deadline` at paper_io.rs:173:26,
awaiting closure-start notification under automatically advancing paused time. This
extra failure is preserved in all-workspace-failures.json; aggregate group success
is not full-workspace success. Fixture /opt0777 violates the production guard.
Clippy/format/web/Python/policy/PG and fixture/DB cleanup pass. PG32/73/83/12 exits0
noSKIP/60checksums bothlanes/NO_OP/directroles/0039/catalog/cleanup all pass; unprinted
nested helper rows/innerexits remainUNKNOWN. No source/runtime acceptance. Receipt
3494lines SHA202d6d9637dae5e5b80db330e7a9f8e1ce52dd4a64b0e019f9f58fd276397408.
Next bounded candidate combines the direct-root fixture correction, exact Paper test
clock-start synchronization and prepared daily parent/frontier/supplier library.
No old run rerun/cancel/duplicate; local project execution/delegation remain forbidden.


## Wave49 — daily parent/frontier/supplier plus bounded fixture corrections

After Wave48 full failure recovery, integrate the previously unregistered S5d/e/f
library and37new regressions with the C03 direct-root hosted fixture and the two
existing Paper clock-test synchronizations. Production Paper bytes and existing
artifact guards remain intact. Shared price loop equivalence was checked after
private field substitutions. [Source scope/limits](reviews/2026-10-15-r2-daily-continuation-frontier-contract.md).
Direct coordinator review only; no independent/compiler/test/runtime acceptance.
Freeze exact new/carried names and source/reference pins, query all-event exact-head
runs, verify remote SHA and dispatch one new candidate. Existing runs remain unchanged.
R2-04/09 and I3–I7/runtime/Owner/three trading days/final C_R2 stay open; Ralph continues.


### Wave49 single candidate launch — 2026-10-15

Candidate `edeaa5db456bc4c62e6eef6e7a561e6a49accff4`,
[CI38750900179 attempt1](https://github.com/sihioov/Lagrange/actions/runs/38750900179),
created14:23:05UTC, CI/ci.yml/workflow_dispatch/excited-dolphin. Exact-head all-event
queries before/after push returned0 and remote SHA matched; exactly one dispatch.
348input pins/261committed candidate blobs and37new definitions are frozen; carried
S5c26Linux and the2affected Paper clock tests are independently named, along with
all prior required groups. Full recovery must inspect every failed workspace row,
three direct-root fixture mode observations, setup and nonrecursive cleanup.
No source/compiler/test acceptance yet. Only independent unregistered I3 preparation
and mutable coordinator tracking docs may change while CI runs. Earlier failure
receipts remain immutable. Runtime/Owner/three trading days/final C_R2 remain open.


## Wave50 — I3 loader/factor/target with S5def-C01

Wave49 edeaa5d/38750900179 attempt1 is fully recovered FAILURE:8terminaljobs/
8logs/7checkouts,348pins/261blobs. E0603 in2frontier test calls points to the private
continuation fixture; Rust workspace tests never started. All required workspace
names NOT_EXECUTED, separate chart6PASS. PG32/73/83/12/60checksums bothlanes/noSKIP/
NO_OP/directroles/0039/catalog/cleanup PASS; web/format/policy/Python PASS. Fixture
root0755/anchor0755/child0700, setup and cleanup PASS. Full private receipt3350lines
SHA4cf38abd73e5abc4b7539974847a06fd36ad589153641200856acd7da2d6dbd0.
After full recovery, only cfg(test) fixture visibility is widened within daily_price_only.
I3 adds opaque sealed input adapter, explicit schema/duplicate-safe loader, daily factor
and target preimages and compute seam. Historical canonical representations/arithmetic
are preserved by9static region comparisons.20new tests are written/unexecuted, with
old factor/input/compute/target/publish and all prior groups retained. Direct coordinator
only, no new worker/local project execution/source acceptance. Freeze a new candidate,
query all-event exact-head runs and dispatch once. I4–I7/runtime/Owner/3days/final C_R2
remain; Ralph continues. Full approved-base end-to-end and independent review remain.


### Wave51 single correction candidate launch — 2026-10-16 KST

Candidate `bd33596f515afe18437dad03bd940219c630d248`,
[CI38760423300 attempt1](https://github.com/sihioov/Lagrange/actions/runs/38760423300),
created2026-10-15T15:27:03Z. CI/ci.yml/workflow_dispatch/excited-dolphin.
All-event exact-head queries returned0 before/after push, remote SHA matched;
exactly one dispatch.423pins/302committedblobs,21I3 definitions (one renamed and
one added),38service-status definitions and all carried groups are frozen.
Four test files/regions only; production bytes/SQL unchanged. Source disposition
is direct coordinator only. Full hosted recovery pending; no acceptance yet.
Unregistered I4 source preparation continues independently. Earlier failures,
operational/Owner/three-trading-day/finalC_R2 gates remain.


### Wave53 I4b single candidate launch — 2026-10-16 KST

Candidate `a72aaa4fef618a7bdb7a292b171fd70d6245d52b`,
[CI38768192668 attempt1](https://github.com/sihioov/Lagrange/actions/runs/38768192668),
created2026-10-15T16:20:40Z, CI/ci.yml/workflow_dispatch/excited-dolphin.
Exact-head all-event queries before/after push returned0 and remote SHA matched.
Dispatch issued once; recovered exactly one matching run. Frozen467pins/314candidate
blobs;12new daily failure/recovery,14carried I4a and8affected unit definitions.
DedicatedPG must report16outer exits0/noSKIP,14schedule+6dailyPublish+6dailyRecovery
+8historicalPublish named rows, plus preserved migration/bootstrap/checksum gates.
Full terminal evidence pending. No source/compiler/test acceptance. Success publication,
full approved-input orchestration and I5-I7/runtime/Owner/3tradingdays/finalC_R2 remain.
No new worker or local project execution. Source/inputs stay frozen during this run.


### Wave57 bounded acceptance and Wave58 supersession scope — 2026-10-16 KST

c4f35bb/CI38784769462 attempt1 SUCCESS recovered at2026-10-15T18:43:36.629885+00:00.
8jobs/logs/7checkouts,548pins/328blobs,2pure+10actualDB runner,3collector
actualDB names and every carried group passed. PG17exit0/noSKIP,14/6/6/8/10,
32/73/83 and60UPSHA384checksums both lanes passed. Web34+121/14,
strictClippy/workspaceformat and Python487/10skip/7warnings passed.
Receipt7484lines/SHA8fae21d9c8ca6d614569019e18ebba4ee47f45d4bd5628ba4ff5ee2a48dbc4e2.
Old masked collector bootstrap root cause remains UNKNOWN; failure preserved.

Wave58 owns six source files after full recovery: new0061supersession UP/DOWN,
owner_beta/publish.rs,owner_beta_daily_runner.rs,integration-validation/validate.sh,
migration-contract/tests/migration_contract.rs. Preserve0060 bytes, every prior
runner definition and historical publication prefix. Typed direct-worker cancellation
requires exact live job/attempt/run/reservation and trustworthy newer eligible date
after control/source locks; keeps permanent reservation and publishes nothing.
Apply at daily preflight/success/failure; manual cancellation remains unchanged.
14new actualDB cases plus10old runner names required: source-fence races, actual
role impersonation denial, real expired lease, cutoff after waits, rollback and
61down/up preservation. Full-release endpoint61; staged0060/no-op remains60.
No local project execution/delegation/production/provider action; coordinator
direct review only. Freeze and exact-candidate CI before acceptance.
I4g/full I4/I5-I7/independent integration review/runtime/Owner/three trading days/
final C_R2 remain. Ralph continues.


### Wave58 source frozen — 2026-10-16 KST

Six-file supersession source review complete; direct coordinator only, no executable
acceptance.567pins/544unchanged prior pins, fourteen new actualDB definitions and
all24daily-runner names frozen.0060/historical prefix/all prior runner definitions
preserved. Source inputs2352lines/SHAbfa0f8fbe37570886652674a62740ddc4362abd4d08fe4ca81631b73e5651358;
inventory3917lines/SHA3854f00aad7c126c10e174539b8a9be153a2b1ed4f9517dbddbe7b1a1866580e.
Scoped standalone2024format/whitespace pass. Full-release61UP checksums in both
lanes and staged0060at60, PG17targets,24runner cases and all previous gates required.
One exact-candidate hosted CI only after all-event query0/remote equality.
No local project/SQL execution, delegation or production activation. Ralph continues.


### Wave58 single candidate CI — 2026-10-16 KST

Candidate 7a5b347ca5e42ddc7ef0d5e1ceedb8dc2182fdf4,
[CI38788565250 attempt1](https://github.com/sihioov/Lagrange/actions/runs/38788565250),
created2026-10-15T18:47:41Z, ci.yml/workflow_dispatch/excited-dolphin.
Prepush all-event exact-head query0 at18:47:08.047566Z; remote equality and
postpush query0 at18:47:40.135978Z preceded exactly one dispatch.
567pins/332candidate blobs,544prior unchanged pins; source inputs2352lines/SHA
bfa0f8fbe37570886652674a62740ddc4362abd4d08fe4ca81631b73e5651358;
inventory3917lines/SHA3854f00aad7c126c10e174539b8a9be153a2b1ed4f9517dbddbe7b1a1866580e.
Fourteen new actual-DB supersession tests and all24daily-runner names frozen.
Full-release61UP checksums in both lanes, staged0060at60, PG17targets and all
previous Rust/Web gates required. No acceptance until complete result recovery.
This later tracking-doc commit does not change the candidate. No rerun/cancel/
duplicate/local project execution/delegation. I4g preparation remains read-only
during this run. Ralph continues through final C_R2.


### Wave58 bounded acceptance and Wave59 navigation scope — 2026-10-16 KST

7a5b347/CI38788565250 attempt1 SUCCESS fully recovered at2026-10-15T19:12:16.938922+00:00.
8jobs/logs/7checkouts,567pins/332blobs,14new actualDB supersession and all24runner
names pass. All prior Rust/chart groups, PG17exit0/noSKIP,14/6/6/8/24,
32/73/83, both61UPchecksums/NO_OP/roles/0039/catalog/cleanup, web34+121/14,
workspaceformat/strictClippy and Python487/10skip/7warnings pass.
Receipt7738lines/SHAe79c08f443a851059d0f0d32c0cd1f96a6b99ae3dcd965833c9807d07dbce589; no local project/SQL execution or delegation.

Wave59 owns ONLY daily_price_only/artifact.rs,frontier.rs,replay.rs after full
recovery. Add explicit bounded stable protected-name capture; recognized staging
is invisible, bounded and never followed/deleted. Metadata is unapproved navigation.
Reopen one exact admission/frontier ancestry pair through every existing full
validator, retaining current cumulative leaf/frontier. Preserve previous functions
and test definitions; add19names (10native filesystem,3frontier decoder,6paired
navigation). No DB/CLI/activation, source acquisition or new approval constructor.
Actual approved-base returned capabilities remain an isolated-runtime evidence gap.
Direct coordinator review, new frozen input/inventory and one exact-candidate CI
required. Runtime context/receipts, producer/admitter wiring, full I4/I5-I7,
independent integration review/UID/ACL/crash/I6 diagrams/G4/operations/Owner/three
trading days/final C_R2 remain open. Ralph continues.


### Wave59 source frozen — 2026-10-16 KST

R2-04/09, WP-4/I4g1: three-file insertions +1064/-0 reviewed directly;19 new
WRITTEN_UNEXECUTED definitions (10 Linux filesystem,9 pure navigation). Protected
bounded name capture and explicitly pinned paired replay preserve existing full
validators, SQL and all prior tests. No latest authority or synthetic approved base.
Scoped standalone rustfmt2024/whitespace pass; four original function regions
and564 unchanged prior pins match. Source report89lines/SHA7a6c820c4cf06e67c83b4349e2d7498a3c1071debf235812bd9ee8de457360c4.
Frozen wave59-I4g1 inputs2421lines/SHA3d2e70d57651133d7e3c0ef005749b41bf77b4ab0bc4b0ba23385641c0b83086,
584pins; inventory4090lines/SHA614f08edbe605d58f2e861735072ac13a893507df25df656a3ebae6006f0cbc9.
Source/compiler/test acceptance pending a single exact-candidate hosted CI after
existing-run and remote/pin/blob checks. No local execution/delegation. Full real
approved-base flow, producer/admitter wiring, I5–I7, runtime/Owner/three trading
days/final C_R2 remain open. Ralph continues.


### Wave59 single candidate CI — 2026-10-16 KST

Candidate35b64febac11eb258c86dc51a35d4d67ba7fe87b, run38792738853 attempt1,
[CI](https://github.com/sihioov/Lagrange/actions/runs/38792738853), created2026-10-15T19:17:54Z.
Before push: all-event exact-head query0 at19:17:29.784565UTC,584pins/334committed
blobs matched; remote was accepted7a5b347. After one push, remote equality and
query0 at19:17:52.583253UTC preceded exactly one workflow_dispatch. Reservation
written before dispatch; initial propagation did not cause another run. Source and
frozen inputs remain immutable while running. Later documentation HEAD does not
change this candidate. No source/compiler/test acceptance yet. Existing successes
and failures preserved. No local execution or delegation; Ralph continues.

### Wave59 accepted; Wave60 admitter readback scope — 2026-10-16 KST

35b64fe/CI38792738853 attempt1 SUCCESS fully recovered at2026-10-15T19:41:06.405048+00:00.
All8jobs/logs/7checkouts,584pins/334blobs and19new navigation names plus every prior
required Rust group match. PG17exit0/noSKIP,14/6/6/8/24,32/73/83, both61UP
checksum sets/NO_OP/roles/0039/catalog/cleanup, workspaceformat/strictClippy,
web34+121/14 and Python487/10skip/7warnings pass.
Receipt7854lines/SHA397ca7e33841ab6fd96680aba1308958898f118b49bd6fdda38a7622a29eebc6; direct coordinator review, not independent integration review.
[Bounded evidence](reviews/2026-10-16-r2-daily-navigation-ci.md).
Actual approved-base paired capability remains untested.

Wave60 R2-04/09 WP-4/I4g2 owns ONLY migrations/0062_owner_beta_daily_admitter_readback
UP/DOWN, job-queue runner/daily_admission.rs, tests/owner_beta_daily_schedule.rs and
deploy/db/integration-validation/validate.sh. Add pending-cycle context, exact
admission metadata and exact receipt readback through direct-admitter authority;
old epoch/foreign identity cannot become current authority. No new table grants.
18new definitions:14actualDB and4pure; dedicated schedule inventory14→28,
full-release61→62 while staged0060 stays60. Existing0060/0061 and all prior tests
remain unchanged. Source/static work only until direct review, new pins/inventory
and one exact-candidate hosted CI. No new worker, local project/SQL execution or
activation. Full producer/admitter wiring, real approved input, I5-I7, runtime/Owner/
three trading days/final C_R2 remain open. R2-04/09 DOING; Ralph continues.

### Wave60 source frozen — 2026-10-16 KST

R2-04/09 WP-4/I4g2: five-file narrow direct-admitter context/input/receipt readback.
0062 additive UP/DOWN; no new table grant or activation. Existing0060/0061 and prior
Rust boundary/test bodies preserved.18WRITTEN_UNEXECUTED definitions=14actualDB+4pure;
dedicated schedule/readback28names, full-release62UP, staged0060 remains60.
Direct coordinator source review (not independent); scopedrustfmt2024/whitespace pass.
Source report96lines/SHA3296f32b126c73590710de211aa950a7a057a47adca752003ec62aa87db56ed5.
Frozen wave60-I4g2 inputs2483lines/SHAfe288aed5018cc0ebf7a26f32dd87d607d3328013c773b4cef87b2e3b568cc36,
603pins; inventory4380lines/SHAf85982d9ca18041ec0b19ce13472df9f6b92843e7ab719c0394590d185421902.
581 unchanged prior pins and original function regions preserved. No source/compiler/
SQL/test acceptance yet. One exact-candidate hosted CI only after existing-run0 and
remote/pin/blob checks. Real transport loss/approved filesystem integration, full
producer/admitter state+CLI, I5-I7/runtime/Owner/three trading days/finalC_R2 remain open.
No local project/SQL execution or delegation. Ralph continues.

### Wave60 single candidate CI — 2026-10-16 KST

Candidate ef6227921be0a45b6947a03b98441d8fc343eff5, run38796372356 attempt1,
https://github.com/sihioov/Lagrange/actions/runs/38796372356, created2026-10-15T19:44:43Z.
Pre-push all-event exact-head query0 at19:44:20.133320UTC;603pins/338candidate blobs
match, remote35b64fe preserved until one push. Post-push remote equality and query0
at19:44:41.733949UTC preceded one dispatch issued19:44:43.477725UTC. Reservation
persisted before dispatch; no rerun/cancel/duplicate. Source and inputs frozen;
later documentation HEAD does not change the tested candidate. Full eight-job/log,
checkout/pin,18new/28dedicatedschedule and all earlier groups must be recovered.
No local project/SQL execution, provider access or delegation. Full I4/I5-I7 and
operational/Owner/three-day/final C_R2 remain open. Ralph continues.


### Wave60 failure recovered; Wave61 bounded C01 — 2026-10-16 KST

ef62279/CI38796372356 attempt1 FAILURE fully recovered at2026-10-15T19:59:10.819424+00:00.
8jobs/logs/7checkouts,603pins/338blobs match. Workspace and dedicated28schedule
tests did not execute because one new privilege test passes a dynamic String to
SQLx0.9 query_scalar (E0277); strictClippy reports the same defect.6chart, web34+
121/14, Python487/10skip/7warnings, PG32/73/83/8historicalpublish, both62UPchecksum
sets/NO_OP/roles/0039/catalog/cleanup pass. Later daily PG groups remain UNKNOWN.
Receipt7146lines/SHAa58c2eb7a1bfdc6be764c8bb353067c96094f7c139f703b24046aa892bb48b0d; no source acceptance.
[Full evidence](reviews/2026-10-16-r2-daily-admitter-readback-ci.md). Preserve candidate/run and all prior evidence.

After full recovery, C01 owns only tests/owner_beta_daily_schedule.rs: replace the
two dynamically formatted privilege queries with their exact static literals.
Production/migrations/harness and18definitions/28PGnames remain unchanged. New
review/pins and one new exact-candidate CI after all-event query0/remotematch.
No local project/SQL execution or delegation. Full I4/I5-I7/runtime/Owner/three
trading days/final C_R2 remain open; Ralph continues.


### Wave61 C01 source frozen — 2026-10-16 KST

Only one privilege test changed +5/-3 to exact static SQL literals; all production
code/migrations/harness unchanged.18readback definitions and28dedicated PG names
retained. Direct review, scopedrustfmt2024 and whitespace pass; no execution claim.
Successor wave61-I4g2-C01 inputs2515lines/SHA8eddb0bb,620pins (602prior unchanged),
inventory4380lines/SHA82087f44. One fresh exact-candidate hosted CI after all-event
query0/remotematch; failed ef62279 preserved. No local project/SQL execution or
workers. Full I4/I5-I7/runtime/Owner/three-day/final C_R2 remain open; Ralph continues.


### Wave61 single corrected-candidate CI — 2026-10-16 KST

Candidate 9d0d4591708cc618b9d050d2e223d5eea8b15b64, run38798878711 attempt1,
https://github.com/sihioov/Lagrange/actions/runs/38798878711, created2026-10-15T20:03:35Z.
Prepush all-event exact-head query0 at20:01:16.761705UTC;620pins/340committed
blobs match. Remote ef62279 preserved until one push. Postpush query0 and remote
match at2026-10-15T20:03:33.671430+00:00 preceded one dispatch at2026-10-15T20:03:35.923138+00:00.
Reservation persisted before dispatch. Source/inputs frozen; later documentation
HEAD is not this candidate.18readback definitions/28dedicatedPG names and all prior
gates require full recovery. No acceptance yet; never rerun/cancel/duplicate.
No local project/SQL execution or delegation. Full I4/I5-I7/runtime/Owner/three-day/
final C_R2 remain open; Ralph continues with unregistered runtime draft only.


### Wave61 recovered; Wave62 complete runtime connection — 2026-10-16 KST

9d0d459/CI38798878711 attempt1 FAILURE fully recovered `2026-10-15T20:29:27.691352+00:00`.
All8jobs/logs/7checkouts,620pins/340blobs; new18readback and28dedicatedschedule
names PASS. Sole failing definition is the existing supersession DOWN/UP test:
actual62migration versions vs hard-coded61. Both workspace and PG reproduce it.
All other required Rust/PG contracts/Web/Python and strictClippy/format pass.
Receipt8092lines/SHAeac40093b025b65ae9e560f86acbef40777a966eb77835e3ed35b89ade29557a; candidate not accepted.
[Recovery report](reviews/2026-10-16-r2-daily-admitter-readback-c01-ci.md). Previous successes/failures remain immutable.

Wave62 R2-04/09 WP-4/I4g3 owns exactly10source/test/harness paths: runner.rs;
runner/daily_local_state.rs,daily_catalog.rs,daily_ingest.rs,daily_admission.rs;
bin/owner-beta-runner.rs and its nested daily.rs; tests/owner_beta_daily_schedule.rs,
owner_beta_daily_runner.rs; deploy/db/integration-validation/validate.sh.
One coherent connection: private persistent full-cycle flock/minute gate/exact
restart hints; bounded unapproved catalog + full sealed replay; producer with no
DB/network; direct-admitter context/independentRaw validation/canonicalevents/
exactreceipt recovery; disabled-default CLI and mixed worker with minute scheduler.
Use only the real approved-v3 factory; no fake approval or data upload. Existing
0060–0062 and historical disabled-mode runner behavior remain preserved. Fix the
existing test to compare all embedded UP versions, retaining the DOWN/UP/data checks.
Plan23new definitions (10Linux-native,9other non-DB,4actualDB); dedicatedschedule28→32.
Direct coordinator review then frozen inputs/inventory and one exact-candidate CI.
No source/compiler/test acceptance yet. No local project/SQL/provider/production
execution or delegation. Full approved input/runtime/UIDACL/crash/installer/I5-I7/
independent review/I6/G4/Owner/3trading days/final C_R2 remain open; Ralph continues.


### Wave62 source frozen — 2026-10-16 KST

R2-04/09 WP-4/I4g3 complete runtime connection:10registered files,23new definitions
(10Linux-native,9other non-DB,4actualDB), all WRITTEN_UNEXECUTED. Producer/admitter
persistent state, exact restart reconciliation, typed source events, CLI and mixed
worker connected; OFF preserves historical path. Existing migration assertion now
compares the entire embedded UP set. All0060–0062/dependencies/workflow unchanged.
Direct source disposition (not independent), scopedrustfmt2024/whitespace pass.
Report85lines/SHA05ec45c4;642pins including614unchanged prior pins, successorinputs
2684lines/SHA c550b853, inventory4626/SHA a7496e3b. Dedicated PG schedule32, runner24,
17targets retain no-SKIP/exit gates. New candidate CI pending exact-head query0 and
remote/pin/blob comparison. No compiler/test/runtime acceptance. I5–I7, actual
approved-v3/Raw three-UID flow, installer/crash/rollback, independent final review,
I6diagrams before main/G4/Owner/3trading days/final C_R2 stay open. Ralph continues.


### Wave62 single candidate CI — 2026-10-16 KST

Candidate eed17d2bf79b287d65ca33e1ca0d1c3eee82995f; run38804040503 attempt1,
https://github.com/sihioov/Lagrange/actions/runs/38804040503, created20:41:53UTC.
All-event exact-head query0 at20:41:30.641533UTC;642pins/346committed blobs match.
One push from9d0d459, then remote match and query0 at20:41:52.500048UTC before
one dispatch20:41:54.245017UTC. Reservation persisted; no rerun/cancel/duplicate.
Full8jobs/logs/7checkout,23newnames and all carried groups plus32schedule/24runner
and17dedicatedPGtargets require recovery. Source and frozeninputs stay immutable.
Later documentation HEAD is not the tested candidate. No acceptance yet. Next
independent preparation is I5 daily API/config/read projection, then I7Web and I6
installed runtime/diagrams. G4/Owner/3tradingdays/finalC_R2 remain open; Ralph continues.

- 2026-10-16 Wave63 I5: 기존 Web strict decoder가 새 API 필드를 거부하는 구체적 호환성 문제를 확인하여 decoder 3개·회귀 테스트 1개를 같은 패키지에 추가(25경로). I7 UI·실제 사용 인수는 여전히 별도.

- 2026-10-16 Wave63 I5 후보 고정: 설정 opt-in/epoch, 일일 상태와 historical/daily 조회 union, strict Web 계약, 실제 HTTP/RLS 검증을 작성했다. 직접 소스 검토·Rust2024 포맷·공백만 PASS이며 컴파일/테스트/운영 인수는 아직 없다. [소스 근거](reviews/2026-10-16-r2-daily-api-source.md).

Wave63 launch: candidate68c6f648765dc9dc28c4818f92a1dbbd8f91c8c4,683pins/371candidate blobs matched.
Before push all-event exact-head count0 at21:32:50.431229UTC; remote baselineeed17d2.
After push remote exact candidate and count0 at21:33:06.431188UTC; exactly one dispatch.
Recovered run38810733003 attempt1/workflow_dispatch/CI/ci.yml/excited-dolphin,
created2026-10-15T21:33:07Z; URL https://github.com/sihioov/Lagrange/actions/runs/38810733003.
No rerun/cancel/duplicate. Inputs/inventory remain frozen; documentation HEAD changes
cannot change the reviewed candidate. Recover every job/log/checkouts and named evidence
before acceptance. New tests/compiler/runtime acceptance remains open.

### Wave63 full failure recovery; Wave64 I5-C01 — 2026-10-16 KST

Candidate68c6f64/run38810733003 attempt1 FAILURE: all8jobs/logs and7checkout,
683pins/371blobs matched; source acceptance false. E0603 private contract path,
misplaced price-input doc comment/blank line and one Web test format error are
concrete corrections. OpenAPI passed; all25newRust and6Web, carried workspace
and following14PGtargets NOT_EXECUTED. PGfirst3targets,32/73/83named cases,
62UPchecksum sets twice/noop/directroles/0039/catalog/cleanup passed separately.
Receipt5393lines/1c133b8b; failure originals remain immutable. Register Wave64
I5-C01 for only repos/owner_beta.rs,runtime.rs and r2-daily-api-contracts.test.ts.
Use existing public re-export, restore intended comment and exact reported layouts.
No visibility/gate/lint suppression/test-assertion weakening, new definitions,
local execution or delegation. One new candidate only after reviewed correction,
successor freeze, exact-head all-event query0 and remote equality. I7/I6,real
approved-base threeUID integration,independent review,G4/Owner/3tradingdays/C_R2 open.
Ralph continues; full failure detail: docs/reviews/2026-10-16-r2-daily-api-ci.md.

Wave64 I5-C01 freeze: three-file exact diff reviewed; existing public export used,
misplaced comment restored, hosted Web formatter layouts matched. All25Rust/6Web
names/assertions preserved, no new definitions. Rust2024/whitespace PASS; compiler,
lint/DB/Web still require hosted evidence. Successor702pins (680prior unchanged),
inputs2862lines/377a0e14,inventory5034/c1d3121f,source report33/cfddf30f.
Prior failure receipt remains immutable. No local project execution/delegation.
Prepare one new exact-candidate CI after all-event run query0 and remote equality.

Wave64 launch: candidate3480afeff1666bef6a940046f94e2d3798a4ea96,
run38812634642 attempt1/workflow_dispatch/CI/ci.yml/excited-dolphin,
https://github.com/sihioov/Lagrange/actions/runs/38812634642, created21:48:28UTC.
Pre-push query0 at21:48:15.003073UTC,702pins/373candidate blobs match; remote68c6f64.
Post-push remote exact and query0 at21:48:26.881343UTC before one dispatch21:48:28.621942.
No rerun/cancel/duplicate. Full result recovery required; sources/inputs immutable.
I7 preparation is read-only until I5 disposition; no source/compiler acceptance yet.

### Wave64 failure recovered; Wave65 I5-C02 — 2026-10-16 KST

3480afe/run38812634642 attempt1 FAILURE fully recovered:8terminaljobs/logs,
7checkout,702pins/373blobs. StrictClippy/workspaceformat/OpenAPI/lint passed.
I5Rust24PASS/1FAIL and allcarriedworkspace groups plus6chart passed; the same
state_no_fallback SQLSTATE22P02 failed dedicatedPG (9/10newdailyHTTP passed).
17PGtargets passed; finalAPI target failed,3laterprice-only names NOT_EXECUTED.
PG32/73/83 cases,62checksumtwosets/noop/roles/0039/catalog/cleanup passed.
Webtypecheck fiveTS4111 accesses; sixWeb/unit/build/E2E NOT_EXECUTED.
Receipt6486/cc4d3ff6; no source acceptance. Preserve allold evidence.

Register Wave65I5-C02: only http_owner_beta_daily.rs and r2-daily-api-contracts.test.ts.
Use existing read-only admin pool for two cross-table write observations; replace
five Record index-signature accesses with brackets. No production pool/RLS change,
assertion removal, newdefinition, lint suppression orworkflow change. One new
exactcandidateCI only after source review/freeze andexistingall-eventquery0/remotematch.
No local execution/delegation. I7drafts remain RAMonly. I7/I6/runtime/Owner/3days/C_R2 open.
Report: docs/reviews/2026-10-16-r2-daily-api-c01-ci.md.

Wave65 I5-C02 source freeze: exact two-test-file correction reviewed. Only two
verification connections and five property access expressions changed; no new
names or weakened assertions. Rust2024/whitespace pass.722pins (700unchanged prior),
inputs2931/b6f3b845,inventory5034/b1961038,source report34/2d4c0f56.
All25Rust/6Web definitions carried; no product source/roles/workflow change.
Fresh candidate CI remains required; no local project execution/delegation.

Wave65 launch: candidate abfca9cdf186e559092209e8c7340ecad02728fb,
CI38815899362 attempt1/workflow_dispatch/ci.yml/excited-dolphin,
https://github.com/sihioov/Lagrange/actions/runs/38815899362, created22:15:53UTC.
Pre-push all-event exact-head query0 at22:15:24.395495UTC,722pins/375committed blobs;
remote3480afe. Post-push remote exact/query0 at22:15:52.145416UTC; one dispatch,
issued22:15:54.192971UTC. No redispatch/rerun/cancel. Sources and inputs frozen;
full8job/log/name recovery required. No I5/source/runtime acceptance yet.
Later documentation HEAD is not the pinned source candidate. I7 preparation remains
read-only/drafts; I7/I6/independent review/runtime/Owner/three trading days/C_R2 open.

### Wave65 recovery; Wave66 I5-C03 — 2026-10-16 KST

abfca9c/run38815899362 attempt1 FAILURE fully recovered:8jobs/logs/7checkout,
722pins/375blobs. Workspace I5Rust25/25 and allcarriedgroups+chart6 PASS;
Web6new/34supervisor/121OFF+14stream PASS,noSKIP/flaky/retry. StrictClippy/format/
Python/policy PASS. All18PGcommands exit0/noSKIP and actualdailyAPI15 names PASS.
PG validator failed because replay [a-z_]+ drops two names containing503;
canonical13/15 guard correctly refused acceptance. Full PG loghash2c6f28ba,
actual row anchors1935/1937; receipt8693/159718d2 and supplement211/24ba4eeb.
PGothernamed groups/62checksums twice/noop/roles/0039/catalog/cleanup PASS;
nestedunprintedhelperrows/exits UNKNOWN. Original failure remains preserved.

Wave66I5-C03 owns only deploy/db/integration-validation/validate.sh, one regexp
allowingdigits after a valid initial character. Preserveexact15/uniqueness/
cardinality/exit0/noSKIP and every test assertion. No product/role/workflow change.
No localprojectexecution/delegation; one freshcandidateCI afterreview/freeze and
exact-headall-eventquery0/remotematch. I7 drafts remain RAMonly. I7/I6/independent
review/real approved-base threeUID/G4/Owner/3tradingdays/C_R2 remainopen; Ralphcontinues.
Report: docs/reviews/2026-10-16-r2-daily-api-c02-ci.md.

Wave66 I5-C03 freeze: exact one-line harness replacement reviewed; all15 required
names and cardinality/uniqueness/exit0/noSKIP unchanged. No new definitions.
742pins (721prior unchanged), inputs3000/9286375b,
inventory5034/ec40abff, source report31/3148ee42.
Whitespace PASS; no local project execution/delegation. Prepare one new exact
candidate after all-event query0 and remote equality. I5 acceptance remains pending.

Wave66 launch: candidate77047494433f08674e2d0127293cefa3c5446acb,
CI38818261699 attempt1/workflow_dispatch/ci.yml/excited-dolphin, created22:36:30UTC.
https://github.com/sihioov/Lagrange/actions/runs/38818261699
Pre-push all-event head query0 at22:36:11.630786UTC;742pins/377committedblobs match,
remoteabfca9c. Post-push remote exact/query0 at22:36:28.893520UTC, one dispatch
issued22:36:30.580244UTC. No rerun/cancel/duplicate. Source/inputs frozen untilfull
recovery. Later docsHEAD is not candidate. I5acceptance/I7/I6/runtime/Owner/3days/C_R2 open.

### Wave66 acceptance; Wave67 I7 Web — 2026-10-16 KST

7704749/CI38818261699 attempt1 SUCCESS; all8jobs/full-log hashes/7checkout,
742pins/377committedblobs match. I5 Rust25,Web6,canonicalPGdailyAPI15 and
18PGtargets exit0/noSKIP nowpass. All carried workspace groups/chart6,
PG32/73/83/publish8/schedule32/dailyPublish6/recovery6/runner24,62checksums twice,
no-op/roles/0039/catalog/cleanup and strictClippy/format/Web supervisor34/
121OFF+14stream/Python/policy passed. Prior failures preserved. Accept bounded
I5 source/executable contract only; no runtime/Owner acceptance.
Report: docs/reviews/2026-10-16-r2-daily-api-c03-ci.md.

Register Wave67I7 with26 exact paths in wave67-I7-ownership.json: strategy
defaultOFF controls, selected daily config, independent expected/support/asof/
published dates, finite status/reasons, retained same-config prior success,
bounded cursor history and explicit manual provenance. POST adds explicitflag
only withOwner capability; PATCH sends onlyflag withCSRF/idempotency and exact
confirmed response. Unknown legacy flag is unreported/disabled. Poll30s/timeout10s,
no overlap/hidden-current/foreign-config late response. Auth/entitlement deny
remains authoritative; historical discovery errors do not erase daily evidence.
Daily fourpins/nestedfivebase and legacyfive remain distinct.
Nine new helper/component/test files and17existing paths; synthetic fixtures,
18newVitest cases and8newbrowser cases. Browser inventory exact121->129OFF,
14stream unchanged; 34supervisor case assertions stay strict. No local project
execution, newworkers, backend orworkflow changes. I6/independent integrated
review/actual approved-base threeUID/G4/Owner/3tradingdays/finalC_R2 remainopen.

Wave67 I7 freeze:26 exact paths,18 new Vitest names/markers and8 newbrowser names.
Original3 Owner cases retained byte-identically;129OFF/14stream expected and34
supervisor names unchanged. Browser inventory-only diff confirmed. Allnewcases
WRITTEN_UNEXECUTED. 795pins (740prior unchanged),
inputs3247/cd06a374, inventory5321/b7837180,
source report83/0fab5b04. Whitespace PASS.
Direct source review only; no localprojectexecution/delegation. Prepare exactly
one new candidate after all-eventquery0/remotematch. I6/integratedreview/runtime/
Owner/threeactualtradingdays/finalC_R2 open.

Wave67 launch: candidate b4457f81d12bcc0782b907dbdea0a43e41718034,
CI38820827515 attempt1, workflow_dispatch/ci.yml/excited-dolphin, created
2026-10-15T23:00:09Z. All795pins/413candidateblobs matched; all-event query0
before push22:59:44.547092UTC and after push23:00:07.486523UTC with remote match.
One dispatch at23:00:09.533733, run identified23:00:17.416839. No retry/cancel/
duplicate. Source/inputs frozen until full eight-job/checkouts/log/named-case
recovery; reporting bound00:30:09UTC. New18Vitest/8browser cases remain unexecuted
until results recovered. Direct coordinator recovery, no worker or same-daemon
outage guarantee. Later docsHEAD does not change the pinned candidate. I6 and
operational/Owner/three-day/finalC_R2 evidence remain open.

### Wave67 full failure recovery; Wave68 I7-C01 — 2026-10-16 KST

b4457f8/CI38820827515attempt1 failedWeb/required; all8terminal/full-log hashes/
7checkouts,795pins/413candidateblobs recovered. Other6jobs succeeded, including
all carriedworkspace namedgroups/chart6, strictClippy/format/Python/policy,
PG18targets exit0/noSKIP, dailyAPI15 and all priorPGgates/62checksums twice.
WebOpenAPIpassed; typecheck/unit/build/browser skipped. New18UI/8browser and
carriedWeb6/supervisor34 NOT_EXECUTED. I7acceptance remainsfalse.
The same Web log hash confirms exactly7errors: six formatting files and one
unused configId effect dependency. The earlier two-file proposal was incomplete;
it was superseded before edits. Full failure report:
docs/reviews/2026-10-16-r2-daily-web-ci.md.

After fullrecovery register Wave68I7-C01 with exact7paths in privateownership.
Apply only diagnostics; preserve labels/expressions/testnames/assertions and
config-keyed remounts. No blanket lint allows, localformatter/tests or worker.
Inventory lines mustrefresh. Newcandidate canrun once onlyafter sourcefreeze/
all-eventquery0/remotematch. I6/G4/Owner/3tradingdays/finalC_R2 remainopen.

Wave68 I7-C01 frozen:7 exactfiles; sixdiagnosticlayouts and1effectdependency.
All18UI names/markers and8browser names preserved; testlinereferences refreshed.
Original3Owner/runner/supervisorbytes identical;129OFF/14stream/34supervisor remain.
815pins/788priorunchanged. Inputs3357/39123788,
inventory5321/6f1e978d, report36/583b8c49.
Directsource/diff/string/name/line/whitespace review only; no local execution.
All executable claims pending newexactcandidateCI after existingrun0/remotematch.
I6/G4/Owner/threeactualtradingdays/finalC_R2 remainopen. Ralphcontinues.

### Wave68 I7-C01 single candidate CI — 2026-10-16 KST

Candidate3e4cdb3fffeb77f1b5445644fc97dd9376af2dff;815pins/415candidateblobs.
All-event exact-headquery0 at23:25:47.278394UTC, remote baseline matched.
After onepush, all-eventquery0/remotematch23:26:06.939491UTC; exactlyone dispatch
23:26:08.678965UTC. CI38823547944 attempt1 identified23:26:16.449715UTC,
workflow_dispatch/ci.yml/excited-dolphin. No rerun/cancel/duplicate.
Seven corrected files and frozen inputs remain immutable until full result recovery.
Expected18UI/8newbrowser, owner11 total,129OFF/14stream,34supervisor,6carriedWeb;
all priorRust/PG targets remain required. Reporting bound00:56:08UTC; no daemon
outage guarantee. Later documentationHEAD is separate from pinned candidate.
No compiler/test acceptance yet. I6/G4/Owner/3tradingdays/finalC_R2 remainopen.

### Wave68 full failure recovery; Wave69 I7-C02 — 2026-10-16 KST

3e4cdb3/CI38823547944 attempt1 fully recovered:8terminal/full logs,7checkouts,
815pins/415candidateblobs. Six execution jobs passed; Web/required failed.
All18UI,6carriedWeb,34supervisor passed;129OFF had127passed/1failed/1timedOut,
14stream passed, no skip/retry/flaky and cleanup/reservation passed.
FAILED fixture omits required error_code; timeout's exact operation remains
UNKNOWN. Two unbounded test waits identified statically, not claimed as cause.
[Full recovery](reviews/2026-10-16-r2-daily-web-c01-ci.md) preserves all evidence.

Wave69 I7-C02 owns only recommendation-fixture.mjs, Owner browser spec and the
candidate-web-e2e runner/supervisor test pair, as listed in private ownership.
Correct fixture code with strict-schema negatives, bounded actual late response
and configuration isolation, allowlisted source-location diagnostics/hostile
tests. All existing definition names and acceptance guards remain required.
No product/backend change, local execution, worker or new CI yet. I6, integrated
review, actual approved-base/threeUID, G4/Owner/3tradingdays/finalC_R2 stay open.

Wave69 I7-C02 frozen:4 exact test/fixture/diagnostic paths. Failed detail now
satisfies the unchanged schema; bounded real response/cancellation handshakes
retain all config/date assertions. Allowlisted failed-attempt source positions
preserve raw-output secrecy and strict runner result/inventory/cleanup checks.
All18UI/8newbrowser/11Owner/34supervisor names retained,129OFF/14stream required.
834pins/811prior unchanged.
Inputs3400/160a445b, inventory5321/a0a3ce62,
report49/2d2ef43e.
Direct source review only; no local project execution or new acceptance.
I6/actual approved-base threeUID/integrated review/G4/Owner/3tradingdays/C_R2 open.

### Wave69 I7-C02 single candidate CI — 2026-10-16 KST

Candidatef9a64db39b4e8c7ad6006d411c3b5acfc05e6234;834pins/417candidateblobs.
All-event exact-headquery0 at23:56:42.770003UTC, remote baseline matched.
After onepush, all-eventquery0/remotematch23:56:59.769512UTC; one dispatch
23:57:01.611558UTC. CI38826611025 attempt1 identified23:57:24.448463UTC,
workflow_dispatch/ci.yml/excited-dolphin. No rerun/cancel/duplicate.
Four corrected files and inputs remain frozen until complete eight-job, seven
checkout, full-log-hash and actual named-result recovery. Reporting bound
2026-10-16T01:27:01UTC; direct coordinator recovery, no new worker. Later docsHEAD
is separate from pinned candidate; no daemon-outage guarantee.
Expected18UI/8newbrowser/11Owner,129OFF/14stream,34supervisor and6carriedWeb;
all existing Rust/PG gates remain required. No new executable acceptance yet.
I6/integrated review/approved-base threeUID/G4/Owner/3tradingdays/C_R2 remainopen.

### Wave69 full failure recovery; Wave70 I7-C03 — 2026-10-16 KST

f9a64db/CI38826611025 attempt1 fully recovered:8terminal/full logs,7checkouts,
834pins/417candidateblobs. Six execution jobs passed; Web/required failed.
All31 required Rust groups/chart6/18DB targets and PG checksum/cleanup gates
passed. All18UI/6carriedWeb/34supervisor passed;129OFF128passed/1timedOut,
14stream passed, no skip/retry/flaky. C02 strict FAILED fixture now passes.
The configuration-switch blocking line remains UNKNOWN. Pinned source review
establishes the prompt-only exact label cannot match wrapping option text.
[Full recovery](reviews/2026-10-16-r2-daily-web-c02-ci.md) retains evidence.

Wave70 I7-C03 owns the Owner browser spec and runner/supervisor-test pair only.
Correct the label locator with exact control/value assertions; seven bounded
steps and fixed failed-step identifiers preserve private output boundaries.
No product/backend change, weakened guards, local execution, new worker or CI.
I6/approved-base threeUID/integrated review/G4/Owner/3tradingdays/C_R2 stay open.

Wave70 I7-C03 frozen:3 exact test/diagnostic paths. Prompt-prefix locator with
exact control/value assertions; seven bounded steps; fixed failure identifiers.
All18UI/8newbrowser/11Owner/34supervisor names retained;129OFF/14stream required.
Other10Owner/first32supervisor bodies and runner execution code unchanged.
853pins/831prior unchanged.
Inputs3465/286c30d9, inventory5321/c4f8e273,
report44/8a68065c.
Direct source review only; no local project execution or new acceptance.
I6/approved-base threeUID/integrated review/G4/Owner/3tradingdays/C_R2 open.

### Wave70 I7-C03 single candidate CI — 2026-10-16 KST

Candidate f1f55ac9cc268f7531bcf08f409e7770767b62d5;853pins/419candidateblobs.
All-event exact-head query0 at2026-10-16T00:21:26.754890+00:00; remote baseline matched.
After onepush, all-eventquery0/remotematch2026-10-16T00:21:43.242606+00:00;
one dispatch2026-10-16T00:21:45.086231+00:00. CI38829047490 attempt1 identified
2026-10-16T00:22:06.590200+00:00, workflow_dispatch/ci.yml/excited-dolphin.
No rerun/cancel/duplicate. Source and frozen inputs immutable until all8terminal
jobs/full-log hashes/7actualcheckouts/named-results recovery. Reporting bound
2026-10-16T01:51:44+00:00; direct coordinator, no new worker; no daemon-outage guarantee.
Later documentation HEAD is separate from candidate. All18UI/8newbrowser/
11Owner/129OFF/14stream/34supervisor and existing Rust/PG gates remain required.
No new executable acceptance. I6/approved-base threeUID/integrated review/
G4/Owner/three actual trading days/finalC_R2 remain open. Ralph continues.

### Wave70 full failure recovery; Wave71 I7-C04 — 2026-10-16 KST

f1f55ac/CI38829047490 fully recovered:8terminal/full logs,7checkouts,853pins/
419candidateblobs. Six execution jobs passed;Web/required failed. All31Rust
groups/chart6/18DBtargets/PG gates passed. Web18UI/6carried/34supervisor passed;
OFF128/129 andstream14/14 passed,no skip/retry/flaky,cleanup/reservation passed.
Only config-switch failed at fixed VERIFY phase384:5; earlier phases completed.
Second config legitimately retains observed_at Oct15 while five config-specific
date fields are null. Whole-panel negative Oct15 assertion contradicts that.
Inner assertion location UNKNOWN; source contradiction independently established.

Wave71I7-C04 owns only Owner browser spec: exact five empty values plus positive
observation-time assertions. Existing OFF/preference/report/late-response/
navigation/bounds remain. No product/fixture/runner changes,local execution,
worker or CI yet. I6/integrated review/G4/Owner/3tradingdays/finalC_R2 open.

Wave71 I7-C04 frozen:1 exact browser spec. Five config-specific date values
must be Not reported; legitimate observation timestamp separately required.
All18UI/8newbrowser/11Owner/34supervisor names retained;129OFF/14stream required.
Other10Owner bodies, fixture/application/runner bytes and all bounds unchanged.
872pins/852prior unchanged.
Inputs3519/3f743383, inventory5321/2401d8eb,
report27/f8bee667.
Direct source review only; no local project execution or new acceptance.
I6/approved-base threeUID/integrated review/G4/Owner/3tradingdays/C_R2 open.

### Wave71 I7-C04 single candidate CI — 2026-10-16 KST

Candidate eb3a9384d298d1dedc10c896fcacac7d5245d3ea;872pins/421candidateblobs.
All-event exact-head query0 at2026-10-16T00:46:53.120247+00:00; remote baseline matched.
After onepush, all-eventquery0/remotematch2026-10-16T00:49:31.856285+00:00;
one dispatch2026-10-16T00:49:33.801694+00:00. CI38831683987attempt1 identified
2026-10-16T00:49:42.101129+00:00,workflow_dispatch/ci.yml/excited-dolphin.
No rerun/cancel/duplicate. Browser source/frozen inputs remain immutable until
all8terminal/full-log hashes/7checkouts/named-results recovery. Reporting bound
2026-10-16T02:19:33+00:00;direct coordinator,no newworker,no daemon-outage guarantee.
Later docsHEAD is separate from candidate. All18UI/8newbrowser/11Owner,
129OFF/14stream/34supervisor and existing Rust/PG gates remain required.
No I7 acceptance yet. I6/approved-base threeUID/integratedreview/G4/Owner/
three actual trading days/finalC_R2 remain open. Ralph continues.

### Wave71 acceptance; Wave72 I6A foundation — 2026-10-16 KST

eb3a938/CI38831683987attempt1 fully recovered:8terminal/full logs,7checkouts,
872pins/421candidateblobs;all30Rust groups/chart6/18DBtargets and PG gates passed.
Web18UI/6carried/34supervisor/129OFF/14stream passed,no skip/retry/flaky and
cleanup/reservation passed. All11Owner and8newdaily cases matched.
Bounded I7 source/synthetic-hosted acceptance only; prior failures preserved.

Wave72 I6A owns11 files: closed Python helper/root filesystem tests, canonical
policy/reader and3 synthetic fixture files,3 Rust parity-test targets and
one added policy CI step. Explicit D5/I6 helper/test/fixture scope extension.
16 isolated real filesystem/UID cases plus3 Rust canonical parity definitions.
No live config values inferred; fixture Owner/commit/entitlement are synthetic.
Existing installer/Compose/build manifest canonical12,source/data/DB/provider,
runtime/diagrams remain untouched. No local executable checks/newworker.
After foundation, I6B controlled integration/diagrams and actual approved-base
threeUID whole-flow/multiday, independent review,G4,Owner,three actual trading
days and finalC_R2 remain open. Ralph continues.

Wave72 I6A frozen:11 owned paths,3 Rust byte/schema parity definitions and16
real filesystem/UID hosted-only cases, allWRITTEN_UNEXECUTED. Canonical policy
e9149ef5; protected config/state and monotonic60/61/62 reader floor.
898pins/868prior unchanged.
Inputs3664/9ec7d40e,inventory5477/5fb89e4e,
report69/465cf96b.
Direct source review/scoped rustfmt2024/whitespace only; no local execution.
I6B connections/diagrams and actual approved-base threeUID integration,independent
review,G4,Owner,three actual trading days/finalC_R2 remain open.

### Wave72 I6A single candidate CI — 2026-10-16 KST

Candidate d462ea85a1347a2accea716e6cde3a00e261de58;898pins/430candidateblobs.
All-event exact-head query0 at2026-10-16T01:18:15.970521+00:00; remote prior candidate matched.
After onepush, all-eventquery0/remotematch2026-10-16T01:18:56.010586+00:00;
one dispatch2026-10-16T01:18:57.748549+00:00. CI38834438912attempt1 identified
2026-10-16T01:19:06.146209+00:00,workflow_dispatch/ci.yml/excited-dolphin.
No rerun/cancel/duplicate. All frozen sources/inputs immutable until8terminal/
full-log hashes/7checkouts/named-results recovery. Reporting bound2026-10-16T02:48:57+00:00.
Direct coordinator,no newworker,no daemon-outage guarantee.
Later docsHEAD is separate from candidate. New3Rust/16realUIDfilesystem
and all prior18UI/129OFF/14stream/34supervisor/Rust/PG gates required.
No I6A executable acceptance yet. I6B Compose/installer/manifest/diagrams,
approved-base whole-flow/independentreview/G4/Owner/three actual trading days/
finalC_R2 remain open. Ralph continues.

### Wave72 foundation acceptance; Wave73 immutable installer binding — 2026-10-16 KST

d462ea8/CI38834438912 attempt1 fully recovered: eight terminal jobs/full log
hashes, seven checkouts,898 pins/430 candidate blobs. All31 Rust groups plus
chart6, new16 real-UID filesystem cases, three parity cases and previous
Web/PG gates passed. Accept only I6A foundation/source and hosted scope.

Wave73 I6B1 owns10 files: mode library/helper, immutable installer, validator,
canonical image manifest library, new12-case integration suite, legacy fixture,
static check, existing policy workflow and daily installation runbook.
Direct coordinator, no workers. Source review precedes one exact-candidate CI.
No local project executable checks. The canonical12 build inventory stays fixed.
A compatible OFF rollback preserves the reader floor/history; changing current
alone does not stop processes or update database control.

I6B2 must connect actual Compose activation, verified graceful process drain,
DB control, coordinated daily backup/restore and evidence-bound diagrams.
Actual approved-base threeUID first/multiday flow, independent integrated review,
G4, real Owner use, three actual trading days and final C_R2 remain open.
Prior successes/failures and unknown nested helper rows are preserved.

Wave73 I6B1 frozen:10 owned paths,12 new real-root installer definitions,
16 unchanged filesystem/UID and3 Rust parity cases, plus legacy ops fixture.
All new definitions WRITTEN_UNEXECUTED; source review is direct coordinator.
924 pins/895 prior unchanged.
Inputs 3757/6f9b4748,
inventory 5582/bd34c1c4,
report 72/dca1e3a9.
Canonical12 image records and all Rust bytes preserved. Static/whitespace only
locally. Actual Compose/DB/drain/backup/diagrams, approved-base whole flow,
independent review,G4,Owner,three actual trading days/final C_R2 remain open.

### Wave73 immutable installation binding: single candidate CI — 2026-10-16 KST

Candidate 89ff855a4b27cfd1240ed368946cb1a8c9a0437a;924 pins/439 candidate blobs.
All-event exact-head query0 at 2026-10-16T01:45:10.515082+00:00; remote prior candidate matched.
After one push, all-event query0/remote match 2026-10-16T01:46:09.701945+00:00;
one dispatch 2026-10-16T01:46:11.340730+00:00. CI38836892120 attempt1 identified
2026-10-16T01:46:23.629463+00:00, workflow_dispatch/ci.yml/excited-dolphin.
No rerun/cancel/duplicate. All frozen sources/inputs remain immutable until
eight terminal jobs/full logs/seven checkouts/named results are recovered.
Reporting bound 2026-10-16T03:16:10+00:00; direct coordinator, no new worker.

Require12 new actual-root installer tests,16 previous filesystem cases,
three Rust parity cases, legacy production-ops fixture and all prior Rust/PG/
Web gates. No I6B1 executable acceptance yet. Later documentation HEAD does not
change the candidate. I6B2 actual Compose/DB/drain/backup/diagrams, approved-base
whole flow, independent review,G4,Owner,three actual trading days/final C_R2
remain open. Ralph continues.

### Wave73 acceptance; Wave74 release DB control — 2026-10-16 KST

89ff855/CI38836892120 attempt1 fully recovered:8 terminal/full logs,
7 checkouts,924 pins/439 candidate blobs; all required gates passed.
Installer12/filesystem16/legacy fixture,31 Rust groups/chart6,18 DB targets/
123 named rows and all prior Web/PG gates passed. Bounded I6B1 acceptance only.

Wave74 I6B2a owns7 files: closed SQL template/renderer,6 root render cases,
11 actual-role DB cases appended to the existing32 schedule cases, exact
43-name no-SKIP harness, policy CI step and runbook. No new grant/role/schema,
Compose start, process drain, provider or production action. Direct coordinator,
no worker; source review then one exact-candidate hosted verification.

DB authority is tested before connecting the runtime switch. I6B2b must still
connect actual Compose/mode/capacity and graceful drain. Consistent daily
backup/restore reconciliation and diagrams, approved-base threeUID whole flow,
independent integrated review,G4,Owner,three trading days/finalC_R2 remain open.

Wave74 I6B2a frozen:7 owned paths;11 real-role DB definitions plus6 root renderer
definitions, all WRITTEN_UNEXECUTED. All32 old schedule definitions/helpers
byte-identical; dedicated no-SKIP lane requires43 exact names. Existing28 root
filesystem/installer cases and all old gates preserved.
945 pins/919 prior unchanged.
Inputs 3859/a1dbdb71, inventory 5810/aaf0d5f7,
report 64/b07cae4b.
Static/whitespace and scoped standalone rustfmt2024 only locally. No DB/runtime
activation or executable acceptance. I6B2b runtime/drain, backup/reconciliation,
diagrams, approved-base whole flow, independent review,G4,Owner,three actual
trading days/final C_R2 remain open.

### Wave74 release database control: single candidate CI — 2026-10-16 KST

Candidate 570e277fed776371d526ef56d11c6a580746210e;945 pins/443 candidate blobs.
All-event exact-head query0 at 2026-10-16T02:14:32.994198+00:00; remote prior candidate matched.
After one push, all-event query0/remote match 2026-10-16T02:15:37.028609+00:00;
one dispatch 2026-10-16T02:15:38.768641+00:00. CI38839505678 attempt1 identified
2026-10-16T02:16:06.623549+00:00, workflow_dispatch/ci.yml/excited-dolphin.
No rerun/cancel/duplicate. All frozen sources/inputs remain immutable until
eight terminal jobs/full logs/seven checkouts/named results are recovered.
Reporting bound 2026-10-16T03:45:38+00:00; direct coordinator, no new worker.

Require11 new actual-role DB cases (43 exact schedule names),6 root renderer
cases,16 previous filesystem/12 installer cases,three Rust parity cases,
legacy production-ops fixture and all prior Rust/PG/Web gates.
No I6B2a executable acceptance yet. Later documentation HEAD does not
change the candidate. I6B2b actual Compose/control transport/drain, consistent backup/diagrams, approved-base
whole flow, independent review,G4,Owner,three actual trading days/final C_R2
remain open. Ralph continues.

### 2026-10-16 — I6B2a accepted; actual runtime boundary implementation

570e277/CI38839505678 attempt1 fully recovered and bounded DB control accepted:8 jobs,7 checkouts,945pins/443blobs,11new DB/6root cases plus all prior gates. Wave75 directly implements inactive overlay and actual Docker policy/drain fixtures; I6B2c release activation wiring and all operational/Owner/C_R2 gates remain open. No worker or local execution.

Wave75 I6B2b frozen:6 owned paths;19 injected-failure and5 actual Docker fixture
definitions, all WRITTEN_UNEXECUTED. All prior definition sources unchanged.
969 pins/943 prior unchanged.
Inputs 3923/130be69f, inventory 6006/c56caafb,
report 69/280aa44e.
Static/source/whitespace only locally. No supported activation CLI yet.
I6B2c release/DB wiring, backup/reconciliation/diagrams, approved-base whole flow,
independent review,G4,Owner,three actual trading days/finalC_R2 remain open.

### Wave75 runtime boundaries: single candidate CI — 2026-10-16 KST

Candidate 606d3f6602c7e0c0ba3e7b28ded73905a311daa1;969 pins/450 candidate blobs.
All-event exact-head query0 at 2026-10-16T02:43:53.800038+00:00; remote prior candidate matched.
After one push, all-event query0/remote match 2026-10-16T02:45:33.882383+00:00;
one dispatch 2026-10-16T02:45:35.584230+00:00. CI38842068730 attempt1 identified
2026-10-16T02:45:49.921463+00:00, workflow_dispatch/ci.yml/excited-dolphin.
No rerun/cancel/duplicate. All frozen sources/inputs remain immutable until
eight terminal jobs/full logs/seven checkouts/named results are recovered.
Reporting bound 2026-10-16T04:15:35+00:00; direct coordinator, no new worker.

Require19 injected-failure and5 actual Docker definitions, all previous34 root
cases/legacy operations fixture,43 actual-role PG schedule cases and all prior
Rust/PG/Web gates. No runtime boundary acceptance yet. Later documentation HEAD
does not change the candidate. I6B2c official wrapper/DB transport, consistent
backup/reconciliation/diagrams, approved-base whole flow, independent review,G4,
Owner,three actual trading days/finalC_R2 remain open. Ralph continues.

### Wave75 accepted; Wave76 I6B2c controlled activation — 2026-10-16 KST

606d3f6/CI38842068730 attempt1 fully recovered: eight successful jobs/full logs,
seven checkouts,969 pins/450 candidate blobs. All19 failure tests and5 actual
Docker fixtures plus previous34 root cases,32 Rust groups/chart6,PG18 targets/
134 named rows and Web gates passed. Bounded runtime-policy/drain acceptance
only; see the daily runtime CI report.

Wave76 owns13 files for the sole official release prepare/enable/disable path,
fixed migration-image psql transport and readonly bootstrap status, protected
context, full-release quiescence guard, failure-order/root tests and disposable
actual Docker PostgreSQL transport tests. Preserve existing canonical12 images,
DB grants/schema and authority checks; bind both old and new installed commits.
Disable must attempt owned process drain even after DB/render failure. New
activation keeps DB disabled until the actual target API and three-process
cohort pass; failure returns to disabled/drained without history reset.

Direct coordinator only; no delegation. Static source/hash/definition checks
locally; new executable claims require one new exact-candidate hosted CI after
source review and all-event existing-run query. Backup/reconciliation/diagrams,
approved-base whole flow, independent integrated review,G4,Owner,three actual
trading days/final C_R2 remain open. Ralph continues.

Wave76 I6B2c frozen:12 changed owned paths; prior228-line daily overlay unchanged.
29 operation/root/failure definitions and8 actual PostgreSQL transport definitions,
all WRITTEN_UNEXECUTED. Prior root58 and all other definition sources preserved.
996 pins/965 prior unchanged.
Inputs 4057/7850d159, inventory 6306/b36c65a8,
report 106/3ea01747.
Direct source/whitespace review only; actual runtime activation remains unaccepted.
Backup/reconciliation/diagrams, approved-base whole flow, independent review,G4,
Owner,three actual trading days/finalC_R2 remain open. Ralph continues.

### Wave76 controlled activation: single candidate CI — 2026-10-16 KST

Candidate 6614dda99cd0613c5199c617ef253b3bb7a48b3c;996 pins/460 candidate blobs.
All-event exact-head query0 at 2026-10-16T03:44:44.060918+00:00; remote prior candidate matched.
After one push, all-event query0/remote match 2026-10-16T03:44:53.071767+00:00;
one dispatch 2026-10-16T03:44:54.912468+00:00. CI38847051561 attempt1 identified
2026-10-16T03:45:11.912794+00:00, workflow_dispatch/ci.yml/excited-dolphin.
No rerun/cancel/duplicate. All frozen sources/inputs remain immutable until
eight terminal jobs/full logs/seven checkouts/named results are recovered.
Reporting bound 2026-10-16T05:14:54+00:00; direct coordinator, no new worker.

Require29 operation/root and8 actual PostgreSQL transport definitions, all prior58 root
cases/legacy operations fixture,43 actual-role PG schedule cases and all prior
Rust/PG/Web gates. No operational activation or full-flow acceptance yet. Later documentation HEAD
does not change the candidate. Consistent
backup/reconciliation/diagrams, approved-base whole flow, independent review,G4,
Owner,three actual trading days/finalC_R2 remain open. Ralph continues.

### Wave76 failure recovered; Wave77 I6B2c-C01 — 2026-10-16 KST

6614dda/CI38847051561 attempt1 fully recovered:8 terminal/full logs,7 checkouts,
996 pins/460 blobs. Workspace32 groups/chart6, strict lint,format,
PG18 targets/134 rows and all prior Web gates passed. Policy and required failed
on obsolete exactly-four owner-beta mode assertion. New29 operations+8 transport
and previous58 root/runtime/Docker cases plus legacy operations were NOT_EXECUTED.
See [activation CI failure](reviews/2026-10-16-r2-daily-activation-ci.md).

Wave77 owns only production-ops-static-check.sh. Preserve all four old guards,
add literal-OFF API/worker daily assertions and controlled-wrapper guard checks.
Runtime/SQL/Compose/workflow/test bytes remain frozen. Direct coordinator; no
delegation/local execution. Source closure then one fresh exact-candidate CI,
never rerun/cancel/duplicate. No I6B2c/runtime acceptance. Backup/reconciliation,
diagrams,approved-base whole flow,independent review,G4,Owner,three actual trading
days/finalC_R2 remain open. Ralph continues.

Wave77 I6B2c-C01 frozen:one changed checker;all runtime/test/workflow bytes unchanged.
All95 root/runtime/transport definitions retained;new29+8 still WRITTEN_UNEXECUTED.
1016 pins/995 prior unchanged.
Inputs 4096/59b3544f,inventory 6306/d2e6630f,
source report 35/b2af11ba.
Direct source/whitespace review only. Fresh exact-candidate CI required.
Backup/reconciliation/diagrams,approved-base whole flow,independent review,G4,
Owner,three actual trading days/finalC_R2 remain open.

### Wave77 daily-mode static contract correction: single candidate CI — 2026-10-16 KST

Candidate 719a2e2820837c96af4b183b87659de6f58740f7;1016 pins/462 candidate blobs.
All-event exact-head query0 at 2026-10-16T04:10:28.255272+00:00; remote prior candidate matched.
After one push, all-event query0/remote match 2026-10-16T04:10:52.486194+00:00;
one dispatch 2026-10-16T04:10:54.380913+00:00. CI38849276458 attempt1 identified
2026-10-16T04:11:00.920705+00:00, workflow_dispatch/ci.yml/excited-dolphin.
No rerun/cancel/duplicate. All frozen sources/inputs remain immutable until
eight terminal jobs/full logs/seven checkouts/named results are recovered.
Reporting bound 2026-10-16T05:40:54+00:00; direct coordinator, no new worker.

Require29 operation/root and8 actual PostgreSQL transport definitions, all prior58 root
cases/legacy operations fixture,43 actual-role PG schedule cases and all prior
Rust/PG/Web gates. No operational activation or full-flow acceptance yet. Later documentation HEAD
does not change the candidate. Consistent
backup/reconciliation/diagrams, approved-base whole flow, independent review,G4,
Owner,three actual trading days/finalC_R2 remain open. Ralph continues.

I6B3 backup/reconciliation draft is registered in an isolated coordinator worktree
from719a2e2 while Wave77 CI38849276458 continues. No additional worker or local
project execution. Frozen primary candidate remains unchanged; draft transfer
requires full Wave77 recovery and disposition. No backup/runtime acceptance.

### R2 elapsed-time audit — 2026-10-16 13:33 KST

Ralph approximately18h17m;36 distinct candidate CI runs,15SUCCESS/21FAILURE,
nonoverlapping CI intervals43,205s. Latest719a2e2/run38849276458 fully recovered
with one existing Owner-equity workspace test failure; all new29+8 pass.
Candidate acceptance withheld. Source corrections/full CI granularity and
repeated bookkeeping caused avoidable delay; completion groups are now fixed
to known failures+backup/reconciliation, whole-flow/diagrams/review, then
G4/Owner/actual3tradingdays. No new implementation/CI/production during audit.
Details: docs/reviews/2026-10-16-r2-ralph-progress-audit.md.


### Wave77 recovery fixture diagnosis — 2026-10-16 KST

Same-job log digest verified; fixed diagnostic is `publish recovered: STALE_CLAIM`.
The crash fixture reused its 25ms expiry queue for successful recovery. Only the
recovery claim/process now use the existing normal 5s test queue; crash/sweep,
orphan/no-admission/one-publication assertions remain, with new-attempt identity
and old-worker rejection after re-claim added. Source/rustfmt/whitespace pass;
changed test UNEXECUTED. Registered exact test-file extension in the I6B3 draft.
No production change or new CI. Batch with coherent backup/reconciliation work;
previous failed run remains failed and all final R2 gates remain open.


### I6B3 backup foundation — 2026-10-16 KST

After full Wave77 recovery and committed fixture correction 3c100be, transferred
eight bounded source/test files from the registered coordinator draft. Complete
file inventory/reference checks, fixed DB audit/original-reservation repair, and
exact prior-cohort resume primitives are written. New55 definitions (34 file,
8 resume,11 SQL,2 transport) remain WRITTEN_UNEXECUTED. Direct source/whitespace
and scoped Rustfmt checks only; no compiler, Python, SQL, Docker or new CI run.
Next: encrypted capture/isolated restore, native same-identity reconciliation,
controller cleanup and official command/installer/CI wiring as one coherent
candidate. All whole-flow/independent-review/G4/Owner/three-day gates stay open.

Wave79 15:54KST 후속: PG 전용19target exit0/noSKIP·62checksum두lane·0060/0039/cleanup 통과. 별도 policy DB준비2곳과 Web OFF129중1개는 실패했고 원인은 미확정이다. Rust 전체 테스트와 required 집계/전체 회수는 진행 중. 기존1030+추가/보정 총1041pin 불변; 새 CI나 소스 수정 없음. 이후 실제 TCP/SQL 준비 확인·안전한 오류코드·backup named-row 누락을 한 보정 범위로 다룬다. 운영/Owner/3거래일은 미시작.

Wave79 전체 회수: 61f9c7f/38861769625 attempt1은 FAILURE.8job/8full-log hash/7checkout/1041pin/481blob 확인. Rust3346+chart6·PG19target·62checksum·lint/format/Python 통과. 새86정의는78PASS/8NOT_EXECUTED; policy DB준비2곳·Web OFF1개 실패의 원인은 UNKNOWN. 64backup·10CI계약·11Owner브라우저는 통과했다. 다음은 준비 확인·안전한 오류코드·backup named-row를 묶은 제한 보정이며 운영/Owner/3거래일 인수는 계속 미완료.


### Wave81 single candidate CI — 2026-10-16 KST

Wave81: 후보70401cf/CI38869717878 attempt1을 exact-head all-event/all-workflow 조회0·원격 SHA 대조 후07:50:07UTC에 한 번 시작했다.1053pin/485blob 일치.07:56UTC까지 백업 실제 격리복원7개·policy·format·strictClippy·Python은 통과했고 Rust전체·PG·Web은 진행 중이다. 전체8job 결과 회수 전 후보 인수는 보류한다. 운영·Owner·3거래일 관측은 미시작이다.
Reporting bound09:20:07UTC; no rerun/cancel/duplicate, new worker, local project
execution or production action. Frozen inputs and candidate remain unchanged.


### First operational transition preparation — 2026-10-16 KST

첫 운영 전환의 남은 의존성을 소스로 대조했다: schema59용 일관된 소유권/ACL 복원 증거, 기존 백업6파일의 명시적 버전 전환, 실제 승인 V3 기반3UID 전체 흐름 fixture가 필요하다. 기존 설치기의 no-clobber와 승인 registry는 유지한다. 아직 실행 준비/권한 요청 완료가 아니며 운영 동작은 없다.
Source assessment: docs/reviews/2026-10-16-r2-first-rollout-readiness.md.
Wave81 frozen candidate/inputs unchanged; no new CI, worker or local project execution.

### Wave81 full recovery and scoped acceptance — 2026-10-16 KST

Wave81 후보70401cf/CI38869717878 attempt1이17:06KST에 전체8job SUCCESS로 종료했다.8개 로그·7checkout·1053pin/485blob과 백업88개·기존 필수 named gates를 대조해 I6B3 범위의 hosted 검증을 인수했다. 운영 적용·Owner 확인·3거래일 관찰은 미시작이다.

All88 definitions and required current/carried groups PASS; 8 full log hashes,
7 actual checkout SHAs,1053 pins/485 blobs matched. The source-bound named-row
supplement corrects one interleaved binary header and adds one complete result;
a separate noncanonical `okok` row and unprinted nested helpers remain UNKNOWN.
Original receipts and all failed runs are preserved. Source/compiler/test
acceptance is limited to the I6B3 package and carried hosted gates, not independent
review, production, Owner or final C_R2. The owned ledger and launch record are
terminal; no new CI, worker or local project/production action occurred.

Next is the coherent first-rollout preparation already defined in
`docs/reviews/2026-10-16-r2-first-rollout-readiness.md`: consistent pre-upgrade
recovery, exact installed-backup transition and approved-base three-UID whole
flow; then diagrams/independent review and the concrete operational packet.
Historical 72-hour host authority remains expired. Three trading days have not
started. Ralph remains active; current run success does not close R2.

### Wave82 first-rollout source checkpoint — 2026-10-16 KST

첫 운영 전환 준비: 기존 백업6파일의 별도 교체·복구 경로와22개 회귀 정의를 작성했다. fresh installer의 덮어쓰기 거부는 그대로다. 소스/문자열 대조만 했고 테스트·운영은 미실행이며, 사전 DB 복구·승인 입력 전체 흐름과 묶어서 검증한다.

Four executable/test/workflow paths: new bounded six-file transition tool,22
actual-root filesystem definitions, hard policy CI step and its existing contract
test assertion. Direct static review only. Fresh installer and backup runner
bytes unchanged. No project import/parser/test, root, systemd, Docker, DB,
provider, worker or new CI operation. Private checkpoint is
`target/r2-daily-beta/wp-4-integration/wave82-first-rollout-source-checkpoint.json`.

Follow `docs/runbooks/r2-first-backup-transition.md`; no execution-ready or
independent-review claim. Pre-upgrade consistent recovery and approved-base
whole flow remain the next source work within this same coherent package.

### Wave82 pre-upgrade recovery source checkpoint — 2026-10-16 KST

Cold PG18 whole-cluster/file archive and isolated clone verification primitives
are written, with18 filesystem/contract and3 native-Docker definitions, all
WRITTEN_UNEXECUTED. Combined with the prior22 transition definitions, Wave82 has43
written cases. Daily format remains distinct; no runtime/source acceptance or
new CI. See `docs/runbooks/r2-preupgrade-recovery.md` and private checkpoint
`target/r2-daily-beta/wp-4-integration/wave82-preupgrade-recovery-source-checkpoint.json`.
Next: bounded maintenance entry point/writer fences/no-clobber publication and
actual approved-base whole flow, then coherent candidate review/verification.
The historical sudo-expiry timestamp is not current root access evidence;
existing read-only/EOD approvals remain in force. No authority expansion.

### Wave82 maintenance command source checkpoint — 2026-10-16 KST

Bounded pre-upgrade audit/capture/verify is written in a separate protected
maintenance payload, preserving the old current release until recovery exists.
The command binds fresh clock/boot/revisions/old migration bytes, existing
release/backup/Raw locks, stopped writer observations, encrypted file capture,
networkless cloned verification and no-replace publication. Ambiguous verifier
creation/cleanup retains an owned intent/copied mount and blocks later calls.

New28 filesystem/OpenSSL/observation-fake definitions and one actual-Docker
lost-response definition bring Wave82 to72 WRITTEN_UNEXECUTED cases. Static
source/text checks only; no source/compiler/runtime acceptance or new CI.
See `docs/runbooks/r2-preupgrade-recovery.md` and private checkpoint
`target/r2-daily-beta/wp-4-integration/wave82-maintenance-source-checkpoint.json`.
Next: actual approved-base whole flow, coherent review and one hosted candidate;
then diagrams/independent review/G3-G4/operations/Owner/three trading days.
Existing read-only/EOD approvals remain; no new operational authority claimed.

2026-10-16, Wave82 C04: whole-flow source tracing found the installed `/data/raw`
leaf was passed to a reader that adds `raw`, selecting `/data/raw/raw`. The
ingest adapter now validates the leaf and passes its parent. Four new direct
filesystem/path definitions are WRITTEN_UNEXECUTED (Wave82 total76); scoped
Rust2024 formatting/whitespace only. Full evidence and remaining whole-flow work
are in [first-rollout readiness](reviews/2026-10-16-r2-first-rollout-readiness.md).
No new CI, worker, local project execution or production action.


### Wave85 full hosted recovery and bounded release preparation — 2026-10-16

Candidate `f215665012d1f4f1b81289dd94606bceb0cb8c46`, CI38901117928 attempt1, completed12:55:45UTC with all8 jobs SUCCESS. All8 full log hashes,7 actual checkout SHAs,1137 pins/506 blobs and100 named first-rollout PASS rows were reconciled. All carried required groups matched; actual native recovery ownership is999:0/0700 in8 source/restored observations. Strict lint/format, PG146 rows/19 targets/62 checksums twice/0060/0039/bootstrap/cleanup, Web129+14 and Python487 passed. Rust has3351 complete workspace PASS rows,6 ignored and6 separate chart PASS rows;2 fragmented non-required outcomes and nested helper independent results remain UNKNOWN. Earlier failures/exclusions remain intact. Accept only the hosted package scope; no new executable correction or CI dispatch is needed from this success.

Prepared303 diagram citation ranges against this candidate in the isolated draft, a clean detached image checkout with2115 tracked files and an inert private interpolation input, and an independent review packet for202 changed non-documentation paths. Neither PNG rendering, reviewer launch nor image/whole-flow execution occurred. Unprivileged host observations at13:01:28UTC still select old releasefce9b90, show no listed build processes and active Docker/containerd units; root/protected paths/container health/kernel OOM remain unqueried. Exact bounded privileged-read and one-reviewer exception decisions were requested; no response is assumed. G3/G4, actual deployment/Owner/three trading days and final C_R2 remain open.


### R2 scope-decision block — 2026-10-16

The same unanswered privileged-read/reviewer-exception decisions persisted across three consecutive goal turns, including the original preparation turn. All independent authorized preparation is complete; no live CI/reviewer is being awaited. The native Ralph goal was set to BLOCKED after this audit. R2-01~09/final C_R2 remain the full objective, not completed or narrowed. Resume only within the explicit response to the prepared host-admission and integrated-review packets. No duplicate CI, new worker, root/Docker action or operational mutation was performed.

## 2026-10-18 Wave101 full hosted acceptance and Wave102 preparation

후보512625a의 CI8작업과 기능smoke가 모두 SUCCESS로 종료했다. 전체9로그/8checkout·1252pin/525blob·필수141개/이미지15결과/wholeflow32개와 실제 게시·반복·정리10개를 대조해 hosted 범위를 인수했다. Wave102는 새2144소스pin/11제어파일로 이미지 유지보수1회와 완전한 복귀 뒤 격리 통합검증1회를 준비했다. 새 호스트 실행은 미승인·미실행이며 기존 익명볼륨은 보존한다. G4·배포·Owner·3거래일·C_R2는 미완료다.

후속33c0cd33을11:10:07.401UTC에 확인하고 인계718e3b6b를 저장한 뒤44965a67 삭제를 확인했다.22:00UTC 전/47번째 tick 전 갱신하며23:10:07.395UTC 만료다. 같은 에이전트의 제한된 후속 추적이며 native Ralph는 blocked이고 daemon 중단을 보호하지 않는다.


## Wave106 authorized host execution — 2026-10-19 01:06 UTC

Wave106 새 Owner 승인79bbfcb7에 따라 b6b2ddb 여덟 번째 이미지 실행을01:06UTC 한 번 시작했다.2152소스/11제어/12핵심pin·새 호스트11상태·READ ONLY 작업 정리·공식 plan/preflight를 통과했고, 독립 복구 실제 active 확인 후 Owner V2가 정상 exit0로 종료됐다. 이미지 빌드/동일 ID 복귀의 전체 성공을 확인한 뒤 승인된 다섯 번째 실제 격리통합을 추가 질문 없이 한 번 실행한다. 현재 빌드 중이며 새 이미지·통합 인수는 아직 아니다. 기존 UNKNOWN/0120 정리 INCOMPLETE와 G4·배포·Owner·3거래일·C_R2 미완료를 보존한다.

[Execution packet](reviews/2026-10-19-r2-b6b2ddb-host-sequence-packet.md). Authorization79bbfcb7; current tracking247ea746.


## Wave107 — closed host attempt and canonical discovery correction (2026-10-19)

b6b2ddb 여덟 번째 이미지12개와 동일 Owner 복귀를 인수했다(closure a285575b). 승인된 다섯 번째 실제 통합은 첫 생산·승인0 이후 두 번째 생산 INPUT_BLOCKED로 실패했다.01:27UTC 전체 회수/9컨테이너·네트워크 정리/운영11상태·current·보존볼륨 불변을 확인했다(closure ec848470). 두 승인은 소진됐으며 자동 재시도 없음. Wave107은 재구성 enum 순서와 저장 wire 순서의 구조 비교 불일치를 기존 canonicalizer 재사용으로 수정하고 회귀4개를 작성했다. 아직 새 hosted 검증 전이며 정확한 런타임 거부 지점·기존 UNKNOWN/0120 INCOMPLETE, G4·배포·Owner·3거래일·C_R2 미완료를 보존한다.

[Full recovery and source correction](reviews/2026-10-19-r2-daily-discovery-canonical-order.md). No new host execution. Tracking dda1a840, renew12:20UTC.


## Wave108 — e639169 hosted accepted; new concrete host sequence (2026-10-19)

후보 e639169의 CI39186174905 attempt1(02:03:23UTC)·기능 smoke39186177169 attempt1(02:20:59UTC)이 성공했고02:21:48UTC 전체9로그/8실제checkout·1437pin/537blob·174필수(새 Rust4 포함)/15이미지결과/44wholeflow 및 실제 게시·반복·10정리0를 회수했다. Wave108은2155소스/11제어/12핵심pin의 아홉 번째 이미지1회, 완전 복귀·독립 복구 성공 후 조건부 여섯 번째 실제 격리통합1회 실행안이다. 기존 Wave106 두 승인은 소진됐고 새 결정 전 미실행이다. 정확한 과거 런타임 거부 지점·미출력 UNKNOWN/0120 정리 INCOMPLETE를 보존한다. 새 이미지·호스트 통합·G4·배포·Owner·3연속 실제거래일·C_R2는 미완료다.

[Full hosted/source evidence](reviews/2026-10-19-r2-daily-discovery-canonical-order.md) · [Concrete packet](reviews/2026-10-19-r2-e639169-host-sequence-packet.md).

hosted f44b66b1 / functional2cd651b9 / requiredCI006273fc; sequence361f94a8 /
finalstatic46b77078.2155 source pins/11 finite inverse controls/12 unchanged critical
pins/1437 frozen hosted inputs match. Admission metadata block/observer diagnostics
unchanged; no local project/control execution, new host reads or independent review.
New images/manifest/host state UNKNOWN until new decision and fresh gates.

현재 추적68a23346을02:32:49.330UTC에 확인하고 인계cfb61e58을 저장했다.13:00UTC 전/47번째 tick 전 갱신,14:32:49UTC 만료. 직전 요약의 결과 경로를 명령원장과 일치시켰다. 같은 이름의 heartbeat 생성이 동일 ID를 반환했는데 이를 이전 ID로 잘못 삭제해 약22초 추적 공백이 발생했고, 다른 이름의 새 ID로 즉시 복구했다. 호스트 동작은 없었으며 앞으로 후속 ID가 다른지 확인한 뒤에만 이전 ID를 삭제한다. native Ralph blocked/no resume API; 같은 에이전트의 제한된 후속 추적이며 중단 보호나 새 worker가 아니다.


## Wave108 authorized execution — 2026-10-19 02:55 UTC

Wave108 새 Owner 승인 cea1e033에 따라 e639169 아홉 번째 이미지 빌드를02:55UTC 한 번 시작했다. 새2155소스/11제어/12핵심pin·호스트11상태·READ ONLY 정산·공식 plan/preflight가 통과했다. 독립 복구 실제 active를 먼저 확인했고 Owner V2는02:55:06UTC 정상 exit0로 종료됐다. 전체12이미지·동일 ID 복귀·독립 복구 성공종료·무프로세스·정산을 인수한 뒤 승인된 여섯 번째 실제 격리통합을 추가 질문 없이 한 번 실행한다. 현재 이미지 빌드 중이며 호스트 통합은 미실행이다. 자동재시도 없음; 기존 UNKNOWN/0120 정리 INCOMPLETE와 G4·배포·Owner·3연속 실제거래일·C_R2 미완료를 보존한다.

추적 efe29fa6, 인계40fcee35를 저장하고 이전68a23346을 삭제했다.13:50UTC 전/47번째 tick 전 갱신;14:55:32UTC 만료. 독립 복구 서비스가 호스트 복귀를 담당하며 heartbeat는 같은 에이전트의 제한된 후속 추적이다.


## Wave108 terminal acceptance / Wave109 G4 source readiness — 2026-10-19 03:17 UTC

Wave108 승인 cea1e033의 두 실행을 모두 성공 종결했다. e639169 아홉 번째 이미지12개·704파일/49게이트·2155소스pin을 인수했고03:12:26UTC 동일 Owner 정상 복귀,03:12:30UTC 독립 복구 실제 성공종료·무프로세스·READONLY 정산을 회수했다. 여섯 번째 실제 격리통합은03:13:15UTC 한 번 시작해03:16:56UTC exit0,03:17:18UTC 전체 회수를 완료했다. 최초/후속 승인·HTTP 게시·재시작·capture/restore·복원 프로세스 게시 유지의6단계가 모두 통과했고 임시21컨테이너/2네트워크를 모두 정리했다. 운영11상태·current·기존 base/보존볼륨은 유지됐다. 합성 세션 결과이며 실제 시장 수신·배포·Owner 로그인·3거래일 관찰은 아니다. 두 승인은 소진됐다. 과거 거부 내부원인 UNKNOWN/0120 정리 INCOMPLETE를 보존한다.

Wave109 G4 도구 소스 준비: 별도 maintenance payload의 base helper 누락과 보존해야 할 역사적 terminal unit의 정확한 inventory 계약을 보완한다. 로컬 프로젝트 실행·새 호스트 조회/동작 없이 소스 검토와 새 hosted 검증을 준비한다. 기존 앱 e639169/이미지/manifest/실행 근거는 불변이다. G4·백업 전환·배포·Owner·3연속 실제거래일·최종 C_R2는 미완료다.

Image closure `0e2892c1984f783080796e8a6408c7413598028e0ce88931d2dc64dc5769926d`; manifest `e18b3aa714106db4a737caa35a8f18c151e5173528db3b118d134e8ac0dfeda2`; wholeflow closure `7f2465e63d919464cf2478d5dd1e0d78fe5496996cdc4fdbaab7cac693885d6a` (63 pins). Tracking `910f3b16`, handoff `76ffabde`, predecessor `d212c6ce` deletion confirmed. No pending question/new host authority.


## Wave109 maintenance-v2 source ready; hosted execution pending

Wave109 G4 도구 소스2파일을 보완했다. 별도 payload12개에 base helper를 포함했고 v2계약에서 종료된 transient 기록과 중지된 writer를 구분하면서 전체 inventory/fragment pin/실행대기열/PID/재귀 cgroup/활성화 연결을 대조한다. 기존28개와 새13개(총41) maintenance 회귀는 작성·직접 검토만 했으며 새 후보 hosted CI 전이다. 앱 e639169의 이미지·실제 격리통합 인수는 그대로 보존한다. 새 호스트 조회·G4실행·배포·Owner·3거래일·C_R2 인수는 아니다.

Full8job CI once for a distinct tool candidate; no functional-smoke or host retry of the accepted e639169 application. Exact private definition inventory retains all174previous required names plus13new maintenance cases.


## Wave109 full CI acceptance / Wave110 bounded inventory decision — 2026-10-19 04:00 UTC

복구 도구3de6420의 CI39195322025 attempt1 8작업이03:53:57UTC 성공했고04:00:50UTC 전체8로그/7실제checkout·1447pin/540blob·187필수/41maintenance(새13)/15이미지결과/44wholeflow를 회수했다. 앱 e639169의12이미지·실제 격리통합6단계 인수는 별도 보존한다. Wave110은 서비스 중단 없는300초 한도의 운영 metadata 조회1회 실행안이다. 이전 failed persistent KIS unit과 실제 PG부모/전체 writer정보를 추정하지 않으며 기록 reset/delete/filter를 하지 않는다. 새 명시 결정 전 호스트 조회·G4 중단/백업·배포는 미실행이다. Owner 사용·연속 실제3거래일·최종 C_R2는 미완료다.

Tool hosted receipt `a2a0e307ff8a52bcc6f7c38d787ff9af145d3c18a0395beb255b7488bc913deb`; required input reconciliation `392f4502bd14585463340ab563c2cef065d136740985de66eee7da92953bf842`. Cargo stdout/stderr의 두 delayed header는 로그 회수 coordinator에서만 보정했으며 이전 parser/error/diagnostic과 실제 로그를 보존했다. 후보·테스트·workflow는 변경/재실행하지 않았다. 기존3nonLinux/6ignored/10Python skips, 잘린 중첩 이름과 미출력 독립 결과 UNKNOWN을 보존한다.

Wave110 prepared survey `881323f47165786c28120b95b261c76ddd0850a1141ac3c21df02c939ad59567`,31pins; final static `21fb7cd081b469095de234c2ab402e33605c830d9ea95102082fa9645c4fa3ea`. [운영 조회 실행안](reviews/2026-10-19-r2-g4-operating-inventory-packet.md)은 새 결정에 한 번만 연결하며 재시도/운영 중단 권한을 포함하지 않는다. Wave108 두 실행 승인 소진과 successorHostExecutionAuthorized=false가 새 결정의 근거다. 과거0120 볼륨정리 INCOMPLETE와 모든 accepted evidence를 유지한다.

추적2a41527f를04:05:19UTC active로 확인하고 인계d40b4751와 owned-workers를 저장한 뒤 이전2ba3df30 삭제를 확인했다.15:00UTC 전/47번째 tick 전 갱신,16:05:19UTC 만료. Native Ralph blocked/no resume API; 같은 에이전트의 제한된 후속 추적이며 worker나 장애 보호가 아니다.


## Wave110 survey terminal / Wave111 path correction — 2026-10-19 04:10 UTC

Wave110 승인에 따른 운영 metadata 조회1회는04:10:17UTC G4_PG_PATH/exit1로 종결됐다. 일반 Docker root를 고정한 조회 코드 조건에서 중단됐으며 실제 경로와 앞선 부분 관측은 미출력 UNKNOWN이다. 서비스·데이터·SQL·provider 동작은 없었고 해당1회 승인은 소진됐다. Wave111은 정확한 기존 PG mount/volume 경로 결합과 필터링된 부분 결과 보존을 보완한300초 읽기 전용 조회안이다. 새 결정 전 추가 호스트 조회는 하지 않는다. e639169 앱·이미지·실제 통합과3de6420 도구 CI 인수는 보존하며 G4·배포·Owner·연속 실제3거래일·C_R2는 미완료다.

First authorization babc9cb1; exact root-command exit1/finite G4_PG_PATH, stderr0; terminal f6899e8d/closure112ad940. Raw logs were never persisted. The first script lost earlier filtered observations on failure, so they remain UNKNOWN rather than reconstructed from parent completion. No automatic retry. Original packet/controls/intent/evidence remain immutable.

The corrected private survey binds the same fixed PG container mount to the exact named local volume Name/Source/Mountpoint, checks a canonical absolute volumes/name/_data suffix without assuming Docker root, preserves nofollow directory reads and retained-volume exclusion, and emits only already-filtered partial metadata plus finite stage labels on failure. No added child command, production source change, local parser/helper/test execution or independent review. Hosted41maintenance cases do not validate this survey. [Concrete packet](reviews/2026-10-19-r2-g4-inventory-path-correction-packet.md); prepared0b00872e/39pins, finalstaticdb031ed8. A new explicit one-shot decision is needed because the previous single execution is consumed. No outage/backup/deploy authority.

추적bd7f2569를04:15:31UTC active로 확인하고 인계d091160b/registry를 저장한 뒤2a41527f 삭제를 확인했다.15:10UTC 전/47번째 tick 전 갱신,16:15:31UTC 만료. Native Ralph blocked/no resume API; 같은 에이전트의 제한된 후속 추적이다.


## Wave111 partial survey terminal / Wave112 metadata completion — 2026-10-19 04:22 UTC

Wave111 승인 조회1회는04:22:01UTC exit1/FileNotFoundError로 종결됐지만56유닛·13컨테이너·실제PG경로·5root metadata·보호파일7개를 회수했다. 다음 고정 시도는release lock이며 정확한 누락 구성요소는UNKNOWN이다. /data1000:1000/0755, PG부모0701/볼륨1777, disabled persistent failed유닛은 현G4도구와 맞지 않아 별도명시설계가 필요하다. 키metadata·자원·writer·최종재대조는 미회수다. Wave112는 부재와 변화도 명시적으로 기록하며 독립 metadata를 끝까지 수집하는300초 읽기전용1회안을50pin으로 준비했다. 새 결정 전 호스트실행없음; 운영파일·서비스·SQL·provider 변경없음. 앱e639169 이미지·실제통합 및도구3de6420 CI 인수는 유지한다. G4·배포·Owner·연속실제3거래일·C_R2는 미완료다.

추적d17c7730을04:33:06UTC active로 확인하고 인계45d9d519/registry 저장 뒤bd7f2569 삭제를 확인했다.15:30UTC 전/47번째 tick 전 갱신,16:33:06UTC 만료. Native Ralph blocked/no resume API; 같은 에이전트의 제한된 후속 추적이다.

종료 a7695e49, 종결 f2efca1e, readiness13fd35c6. 새 prepared4766af8c/50pins, staticb453b55f; 운영설계8024a4ae는 UNIMPLEMENTED이며 권한이 아니다. 반복 조회·실패 unit reset·공유/data 소유권 변경·PG 권한 변경은 실행하지 않았다. [상세 실행안](reviews/2026-10-19-r2-g4-partial-inventory-and-completion.md).


## Wave112 authorization binding failure / Wave113 correction — 2026-10-19 04:44 UTC

Wave112 a3는04:44:27UTC 한 번 실행됐으나 내부 조회기에 남은 Wave111 승인 경로 때문에 첫 운영 관측 전 G4_NEW_AUTHORIZATION_REQUIRED/exit1로 종료됐다. 코디네이터 준비 오류이며 root 프로세스 실행과 승인 소진을 기록했다. 운영 변경은 없고50pin 불변이다. Wave113 a4는 조회기·실행기 각각3리터럴만 보정하고 별도 경로/scope/argv 대조 및59pin 정적 검증을 완료했다. 미실행이며 새 결정이 필요하다. 앱e639169 이미지·실제통합/도구3de6420 CI 인수는 유지한다. 남은 metadata·G4·배포·Owner·연속실제3거래일·C_R2는 미완료다.

실제 실패 원인: wrapper=Wave112/V3, reader=Wave111/V2 receipt를 읽고V3를 요구.50봉인 입력이 같아도 파일 간 정합성이 맞지 않았다. 새 사본은 BASEa4/승인Wave113/scopeV4만 각각3리터럴 변경하며 역변환 및 서로 다른 파일의 바인딩을 대조했다. 동작·guard·대상은 동일하다. 제어 실행·project parser/helper/test/compiler·새 독립 리뷰는 하지 않았다.

종료b065beb9, 종결9e538ad5, 새prepared96d7013f/59pins, static3f6e7c8d, bindingbb73d173. 기존 executionLimit1/automaticRetryAuthorizedfalse 때문에 새 실행 결정 전 중단한다. 이전 a1/a2/a3와 모든 인수된 소스/근거는 보존한다. [상세 실행안](reviews/2026-10-19-r2-g4-authorization-binding-correction.md).

추적d54eea44를04:52:06UTC active로 확인하고 인계e555f380/registry 저장 뒤d17c7730 삭제를 확인했다.15:45UTC 전/47번째 tick 전 갱신,16:52:06UTC 만료. Native Ralph blocked/no resume API; 같은 에이전트의 제한된 후속 추적이다.


## Wave113 terminal recovery / Wave114 compatibility source — 2026-10-19

Wave113 승인 조회 a4는2026-10-19 05:06:05UTC 한 번 실행해12단계와 최종 상태 대조까지 회수했다. 종료는exit2/METADATA_RECOVERED_WITH_GAPS이며 유일한 gap은release lock의 실제 부재다. 잠금 파일을 만들지 않았고56유닛 두 번의 metadata가 같았다. 키metadata·자원·제한된 열린FD/maps 관측도 회수했으나 전역/미래/외부 writer 차단 증명은 아니다. 승인0543fefc는 소진됐고 추가 조회는 하지 않는다. Wave114는 실제 PG ancestry와 disabled persistent failed 유닛, 비대칭 관측된 activation 속성을 보존하는 maintenance-v3 소스를 준비했다. 기존41개와 신규14개(총55개) maintenance 회귀는 작성·직접 검토 단계이며 새 후보 hosted CI 전이다. 인수된 앱e639169/12이미지/실제 통합과 도구3de6420/기존 근거는 불변이다. G4 중단·일관 백업·복구·배포·Owner·3연속 실제거래일·C_R2는 미완료다.

[소스·실행 경계](reviews/2026-10-19-r2-g4-host-compatibility-source.md). 키의 외부 보관 식별명과 외부/수동 writer 유무는 한 번 질문했으며 답변 대기 중이다. 새로운 운영 실행 승인을 요청한 상태가 아니다.

추적729c2a81을05:18:32UTC active로 확인하고 인계63f45651/registry 저장 후d54eea44 삭제를 확인했다.16:30UTC 전/47번째 tick 전 갱신,17:18:32UTC 만료. Native Ralph blocked/no resume API; 동일 에이전트의 제한된 후속 추적이다.


## Wave114 compatibility CI acceptance — 2026-10-19 05:46 UTC

Wave114 복구 도구790f1ea의 CI39204199932 attempt1 8작업이05:45:47UTC 성공했고05:46:39UTC 전체8로그/7실제checkout·1464pin/548blob·201필수 결과를 회수했다. 기존41개+신규14개 maintenance55개와 실제 Docker cold restore4개가 통과했다. 승인된 Wave113 조회는12단계까지 회수했으며 유일한 gap인 release lock 부재를 그대로 보존한다. 운영 중단·백업·배포는 실행하지 않았다. 키의 외부 보관 식별명과 외부/수동 writer 유무는 이미 한 번 질문했고 답변 대기다. 정확한 G4 admission/main/recovery 제어와 실행안을 완성한 뒤 필요한 운영 결정을 받는다. 앱e639169/12이미지/실제 통합 인수는 보존하며 G4·백업 전환·배포·Owner·3연속 실제거래일·C_R2는 미완료다.

[범위와 미완료 조건](reviews/2026-10-19-r2-g4-compatibility-ci-and-operating-gaps.md).

후속 추적e3e092a9를05:48:08UTC 별도 active ID로 확인하고 인계0613d80d/registry 저장 후4786839b 삭제를 확인했다.17:00UTC 전/47번째 tick 전 갱신,17:48:08UTC 만료. Native Ralph blocked/no resume API; 동일 에이전트의 제한된 후속 추적이며 worker나 장애 보호가 아니다.


## R5-04 be7 CI 회수·소규모 소스 보정 — 2026-11-07 KST

be7bbdf의 CI42248025901은 terminal FAILURE다. Format/Python/Clippy/Web job SUCCESS, focused150/operations29 PASS를 회수했다. 전용PG44=42/2는4285와 같으며 current guard는 paper_audit_session23514와 paper_recovery_v2_control42501이다. Root11/1은 현재 WRONG_OS_REJECTION, legacy는 V2/12-vs-V3/13 manifest 불일치, workspace는 Docker preflight BLOCKED로 native31/doc2/RootOS6 NOT_RUN이다. 소유 정리는 실제 receipt와 metadata-only 경계를 구분해 보존했다. Root symlink의 두 기대 errno와 legacy manifest만 소스 보정했고 companion19/합산153/parser 검사를 통과했으나 새 hosted 증명은 남았다. G1 공식 producer caller와 preflight 유한 진단을 비중복 위임했다. A 독립 pinned PG image 선택·genuine RootPG fixture, fullP4/P5B·도표·최종 CI/smoke·실제3일/Owner OPEN, ENABLE=false·production CLOSED 유지. [현재 실행과 증거 경계](reviews/2026-11-06-r5-completion.md).


## R5 preflight source 인수·PG guard 보정 — 2026-11-07 KST

Docker preflight 유한 진단2파일을 actualidle/대기0·source/input/private hash·모드·직접 검토 후 source만 인수했다. Coordinator stdlib40 PASS, worker39 PASS/1sandbox socket EPERM은 구분해 보존한다. 기존8초·단일 probe·BLOCKED gate를 유지했고 실제 be7 Docker 원인은 UNKNOWN이다. 감사 SQL의 beta target NULL recommendation ID 비교와0067 source-kind/FK의 모순을 확인해 같은 Sol/max SQL worker에 bounded audit/recovery fixture 보정을 반환했다. G1 producer caller와 active2·비중복 범위, 실제 PG42/2/Root·genuine P4/P5·최종CI/smoke·Owner OPEN, production CLOSED 유지. [실행 기록](reviews/2026-11-06-r5-completion.md).


## R5 현재 SQL guard 수정 source 인수 — 2026-11-07 KST

Audit는 beta lineage와 원본 Daily run을 연결하도록 수정했고 retained recovery positive는 public SQL 전환/새3session/ENABLE에서 얻은 실제 epoch·binding·consent를 사용한다. Source4/input62/private23·actualidle/대기0·해시/모드와 coordinator SQL34/audit165+3/decoder17·44 identity 보존을 확인해 source만 인수했다. Process-only fixture offset3→5일은 새 post-reset session용이며 host/production clock이나 실제3일 기준 변경이 아니다. 새 Rust/PG NOT_RUN, 기존42/2·Root11/1/workspace NOT_RUN을 보존하고 meaningful 기존CI를 준비한다. G1/G2/fullP4/P5/최종/Owner OPEN, production CLOSED. [실행 기록](reviews/2026-11-06-r5-completion.md).


## R5 수정 후보 CI·G2 착수 — 2026-11-07 KST

694c233의 기존CI42256446202를16:52:48UTC 한 번 실제 생성했다. SQL4와 이전Root/legacy/preflight 보정 포함, G1/G2 제외, required/cache_epoch/R4false 유지. Initialformat SUCCESS이고 새 PG44/Root12/cleanup은 미회수다. G1 Luna/max와 G2 Sol/xhigh가 source2/source6의 비중복 범위로 진행하며 실제startup/대기0/notifier를 확인했다. Actualimage/RootPG·fullP4/P5·최종CI/smoke·실제3일/Owner OPEN, production CLOSED 유지. [실행 기록](reviews/2026-11-06-r5-completion.md).


## R5 694 Root12 인수·설치 소스 입력 보정 — 2026-11-07 KST

정확한694 CI policy의 focused153/QA40·Root12/12(cleanupPASS/descriptorsCLOSED)를 actualidle/대기0·report2/source8/hash/핀/이름 대조로 component 인수했다. 전체 Policy는 Daily8PASS10FAIL/MANIFEST와 legacy SOURCE로 실패다. Canonical docs/contracts 경로의 실제 loader red/green을 확인해 PATHS 두 schema selector와 unit fixture를 보정하고 Daily emitter를 V3/13으로 맞췄다(release17/AST3/real strict parser PASS, 새Root/ELF/runtime NOT_RUN). 실행 중694 PG/workspace와 G1/G2·fullP4/P5/최종/Owner OPEN, production CLOSED 유지. [실행 기록](reviews/2026-11-06-r5-completion.md).


## R5 694 전용 SQL44/44 격리 인수 — 2026-11-07 KST

694c233/CI42256446202의 실제 PG44/44 PASS와 audit/recovery 두 FAIL→PASS·42개 유지, 일반APPROVED/full68 checksum NOOP/31suite0/R440exact 및 소유 컨테이너 제거·PG0/reap·staging 제거를 actualidle/report2/source8/hash/modes/44개 정의·이름 대조로 인수했다. 일반76/43 aggregate와 개별V1/V2 receipt는 현재 출력되지 않아 재사용/발명하지 않는다. Policy설치 실패와4b00 보정의 hosted 재검증·workspace/G1/G2/fullP4/P5/최종CI/smoke·실제3일/Owner는 OPEN, production CLOSED 유지. [실행 기록](reviews/2026-11-06-r5-completion.md).


## R5 694 workspace 격리 인수·설치 보정 CI — 2026-11-07 KST

694c233/CI42256446202의 실제 ordinary31/doctest2/ordered RootOS6 PASS와 matching337d7 pin, 현재 workspace migration76/0/43 및 QA 실제 제거17:29:00UTC를 actualidle/대기0·report2/source14/hash/modes/정의/이름 대조로 인수했다. ELF 수치·독립 reap/fixture absence·조건부 rmdir 한계와 전체 Policy34/54 실패를 보존한다. 첫 결과 회수 뒤4b00 설치 입력 보정을 포함한588c064의 기존CI42263461696을17:38:20UTC 한 번 생성(required/cache/R4false 유지, 새 결과 미인수). G1 초기11 fake PASS 뒤 in-flight compiler 거부를 직접 재현해 같은 owner에게 원래2파일 bounded repair를 반환했고 G2는 계속한다. 미완료G1/G2 제외·fullP4/P5/최종/실제3일/Owner OPEN, production CLOSED. [실행 기록](reviews/2026-11-06-r5-completion.md).


## R5 588c PG/Policy 회수·G1 source 인수와 G2 지적 — 2026-11-07 KST

정확한588c064 CI42263461696의 PG44/44·full68 NO_OP/31suite0/R440 exact·실제 소유 정리 및 Policy153/QA40/Root12를 actualidle/report/source/hash/mode/각 이름 대조로 인수했다. Daily7/11(IMAGE10·alias13≠12)과 legacyIMAGE의 하위 원인/실제 정리는 UNKNOWN으로 보존한다. 기존 alias 기대값13/15 source red/green만 보정했다. G1 source2는18검사·원본8 보존·단일링크 G1→G2 파일API를 확인해 SOURCE ONLY 인수/owner archive, actual13build/producer/ELF/90min fit 미검증이다. G2 source6/57 PASS 뒤 독립검토 P1app id 권한/P2P3추출 cleanup 공백을 직접 확인해 같은 Sol/xhigh owner2파일 보정에 반환했다. Workspace/새G2/fullP4/P5/도표/최종CI·smoke/실제3일/Owner OPEN, production CLOSED. [실행 기록](reviews/2026-11-06-r5-completion.md).

## 2026-11-07 — R5-04 genuine hosted 후보 연결 준비

588c064/CI42263461696 workspace의 실제31/doc2/RootOS6·QA 제거를 회수했다. G2 source6는 같은
Sol의 두 지적 FIXED/noP1P2·해시 보존·66 stdlib 후 SOURCE ONLY 인수했다. Daily/legacy fixture2의
component 순서/실패전파/거절을 보존하고 기존 PG90분 job에 실제 G1→G2를 연결했다. Local208/CI59,
비Root CLI15·AST/bash PASS다. 실제 새 후보 hosted·13images/RootPG/ptrace/COMMIT는 미실행이며,
전체588c Policy 실패·fullP4/P5B·도표·최종CI/smoke·실제3일/Owner OPEN을 보존한다. Production CLOSED,
ENABLE=false다. [세부 검토와 한계](reviews/2026-11-06-r5-completion.md).

2026-11-07 추기: 통합 source13을 `1de924615bf3e8ce96192e82329db55a86929550`에 고정·푸시하고,
로컬/원격 SHA 일치·clean index·동일 SHA 실행 부재·기존 실행 terminal을 확인한 뒤
[CI42272879387](https://github.com/sihioov/Lagrange/actions/runs/42272879387)을 18:40:50UTC 한 번 생성했다.
첫 조회의 API 반영 지연에는 재dispatch하지 않고 run을 회수했다. 모든 required/cache_epoch
wp3-20261013/R4false 유지, 이번 후보부터 실제 G1→G2가 기존 PG job의 필수 경로에 포함된다.
현재 RUNNING이며 새 runtime 결과는 미회수다. 이 추기는 docs-only이며 CI 후보는1de9246을 유지한다.
소유 worker 전원 actualterminal/대기0·결과회수/archive, CI/R5 책임·heartbeat는 계속 OPEN이다.

2026-11-07 R5-04 추기:1de Policy208/CI59+cache7/QA40/Root12/Daily18/18을 source31·private2·실제idle/
정의·핀 대조 후 component 인수했다. Legacy는 rollback PASS 뒤 untyped exit1, 정확한 명령·후반 도달/
cleanup UNKNOWN이다. Fixture finite phase/line/exit witness만 보정(Bash5/문법 PASS, Root 미실행).
PG11도 terminalFAIL로 별도 회수 중이며 SQL/G1/G2 경계를 아직 단정하지 않는다. Workspace 진행·새CI보류,
fullP4/P5B/최종/Owner OPEN·production CLOSED/ENABLE=false 유지. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기:1de PG44/44·general APPROVED·실제 SQL 정리를 source16/input2/private2/정의 대조로
인수했다. Job은 이후 G1 BuildFailure, exact reason/partialbuild/cleanup UNKNOWN이며 G2 NOT_RUN이다.
G1 source2 finite reason/source-position 진단·21회귀와 gate AST 보존·통합211/CI59를 확인했다. Legacy
finite witness와 함께 source checkpoint로 남기며 currentworkspace 피드백 전 중복CI 없음. FullP4/P5B/
최종/Owner OPEN·production CLOSED/ENABLE=false 유지. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기:1de9246/CI42272879387 workspace31·doc2·ordered RootOS6/cleanup PASS를 actualidle/null/대기0·private2/source14 해시/모드/정의/registry/pin 대조로 인수했다. QA 실제 network 제거19:22:22.0215864UTC, jobqueue839/0/29·migration76/0/43이다. 독립 ELF/owner/reap/absence·조건부rmdir·cache persistence는 UNKNOWN이다. 전체CI는 Policy legacy/G1 실패로 종료했고 G1 exact cause/cleanup UNKNOWN·G2 NOT_RUN을 보존한다. 진단6044d5d를 포함한 다음 의미 있는 후보 기존CI를 준비하며 운영/Owner·fullP4/P5B·최종CI/smoke OPEN, production CLOSED/ENABLE=false다. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기: G1/legacy 실패 위치 진단6044를 포함한afefc80b5edae632bbd7d801304627841eeef93d로 [CI42281025291](https://github.com/sihioov/Lagrange/actions/runs/42281025291)을19:35:49UTC 한 번 생성했다. Clean/remoteexact/이전terminal/동일SHA 실행부재를 사전 대조했고 allrequired/cache/R4false/90분·120초·13이미지 요구는 그대로다. 새 실제 결과는 미회수이며 이 후속 문서 변경 때문에 재실행하지 않는다. R5/Owner OPEN·production CLOSED/ENABLE=false 유지.

2026-11-07 R5-04 추기:afef Policy 전체211/CI59+cache7/QA40/Root12/Daily18 component PASS를 source32/private2/preserved3·actualidle·정의/핀 대조로 회수했다. 실제 단일 witness COMPOSE934 exit1이 fixture의 기대12와 V3 writer13 불일치를 가리킨다. Image/build 기대13·simulation runner 존재/roster만 소스 보정했으며 비Root 실제 loader/writer red12→green13·전체13행/누락거부·문법 PASS, fullRoot 수정본 미실행이다. PG/workspace는 현재 실행 중이며 새G1/G2 결과 미회수·전체R5/Owner OPEN·production CLOSED/ENABLE=false를 유지한다. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기:afef PG SQL44/44·general APPROVED·실제 SQL 제거를 source16/input3/private2/실제idle/정의 대조로 인수했다. G1 실제 COMMAND436/caller1468은 compose-config 완료 nonzero이며 numeric child exit/오류 항목은 UNKNOWN이다. Builder/helper/imagebuild는 소스 순서상 NOT_REACHED, G2 NOT_RUN이다. 독립 소스 검사로 필수 RESEARCH_ENTITLEMENT_SHA256 빈값을 재현하고 유효한 권리 해시가 될 수 없는 prebuild-disabled로 fixture만 보정했다(RED/GREEN·21검사·Bash·다른 gate AST 동일 PASS). 실제 수정본 hosted/13이미지/producer/RootPG·workspace·FullP4/P5B/최종/Owner OPEN, production CLOSED/ENABLE=false 유지. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기:afef workspace native31/doc2/RootOS6 actualPASS·cleanupPASS·QA network 실제 제거20:12:13.1101719UTC를 source14/private2/preserved6·실제idle/정의/registry/pin 대조로 인수했다. Currentjobqueue839/0/29·migration76/0/43과 sourceguard/fingerprint PASS, cache download reservation실패·독립 ELF/reap/absence/conditionalrmdir UNKNOWN을 보존한다. Mtime snapshot 반올림 때문에 exact 과거 나노초 일치는 미인수다. 전체CI Policy/PG FAILURE와 G1 build전 실패/G2NOT_RUN을 유지하며3e/f25 소스 보정을 포함한 다음 기존CI를 한 번 준비한다. FullP4/P5B/최종/Owner OPEN·production CLOSED/ENABLE=false. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기:두 bounded 소스 보정을 포함한83886c3b4909bd30fbd502a1316410860cb2267a의 [CI42287988807](https://github.com/sihioov/Lagrange/actions/runs/42287988807)을20:23:47UTC 한 번 생성했다. Clean/remoteexact/이전terminal/동일SHA 실행부재를 대조했고 allrequired/cache_epoch wp3-20261013/R4false·90분·120초reserve·실제13이미지를 보존했다. 새 runtime 미회수이며 이 docs-only 후속으로 중복CI를 만들지 않는다. R5/Owner OPEN·production CLOSED/ENABLE=false 유지.

2026-11-07 R5-04 추기:838 Policy211·CI59+cache7·QA40·Root12/cleanupPASS/descriptorsCLOSED·Daily18와 legacy 최종PASS/finiteERR0을 source32/freeze13/private2/preserved7·actualidle/정의/AST/핀 대조로 component 인수했다. Legacy count13·simulation assertion 및 후반 Compose/backup 경로는 finalPASS/source순서에 따른 assertion coverage이며 숫자13 개별 receipt/독립제거/genuine P5B 권한은 아니다. G1 required-input test도 실제PASS지만 PG builder/all13 image 증거를 대신하지 않는다. PG/workspace는 계속 실행 중, FullP4/P5B/최종/Owner OPEN·production CLOSED/ENABLE=false 유지. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기:838 PG 전체 감사의 SQL44/일반 APPROVED와 G1 Buildx driver 조회 completed nonzero(422/caller1491)를 source20/freeze13/private2/input4·actualidle·44정의/AST/cleanup 대조로 인수했다. Compose 설정 및 create는 소스 순서상 완료됐으나 실제 child 오류·builder 제거는 UNKNOWN이고 helper/build/G2는 미실행이다. 공식 CLI와 충돌하는 inspect --format만 지원되는 ls Name/DriverEndpoint 조회로 보정해 exact 단일행과 잘못된/누락/중복 행 거부·cleanup을 포함한 stdlib22 PASS를 확인했다. 실제 corrected Docker/13images/G2는 미검증이며 Workspace는 실행 중이다. Production CLOSED/ENABLE=false·FullP4/P5B/최종/Owner OPEN 유지. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기:838 Workspace31·doc2·orderedRootOS6(PASS/errorNONE/cleanupPASS)·QA 실제Stopped/Removed/networkRemoved를 source14/freeze13/private2/preserved7·actualidle·정의/registry/337d7 pin·decimalmtime 대조로 인수·archive했다. 현재jobqueue839/0/29·migration76/0/43·guard/fingerprint PASS이며 cache download reservation은 실제FAIL·독립ELF/parent/process 텔레메트리는 UNKNOWN이다. 838의 세 전체 감사가 모두 회수됐고 CI는PG/required FAILURE·G2 NOT_RUN이다. fd5 driver 조회 보정을 포함한 다음 후보의 단일 기존CI를 준비하며 production CLOSED/ENABLE=false·FullP4/P5B/최종/Owner OPEN을 유지한다. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기:838 전체 감사 회수 후 fd5 driver 조회 보정을 포함한 cb89160c22b1aaaafcebefe1efbb4c1f01982f19의 [CI42295199431](https://github.com/sihioov/Lagrange/actions/runs/42295199431)을21:15:22UTC 한 번 생성했다. Clean/원격 일치·동일SHA 실행부재·이전terminal·원장을 대조했다. Gh exit0/API 지연 뒤 정확한 실행ID/headSHA를 재dispatch 없이 회수했고 새 실제 결과는 미회수다. Required/cache_epoch wp3-20261013/R4false·PG90분/120초reserve/직렬G1→G2/all13·production CLOSED/Owner OPEN 유지. Docs-only 후속으로 중복CI를 만들지 않는다.

2026-11-07 R5-04 추기:cb89160 Policy212·CI59+cache7·QA40·Root12(cleanupPASS/descriptorsCLOSED)·Daily18·legacy 최종PASS/finiteERR0을 actualidle/fullreport/source32/freeze13/private2/preserved8·정의AST핀decimalmtime로 component 인수·archive했다. New G1 exact-builder test는 실제 main의 mocked preflight/6개 listing 분기·bootstrap/cleanup assertions이며 실제 Buildx·13image·producerELF·G2 실행 증거가 아니다. Workflow/legacy/productionguards4와 원 메서드 보존을 확인했다. PG/Workspace 전체결과 미회수·FullP4/P5B/최종/Owner OPEN·production CLOSED/ENABLE=false 유지. [상세](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기:cb PG SQL44/일반 APPROVED와 G1 HELPER/helper-request-invalid694/caller1509를 source20/freeze13/private2/preserved5·actualidle·44정의/AST/cleanup로 인수했다. Lowercase NAME_RE가 서버/실제 caller의 uppercase PLAN을 stdin쓰기 전에 반드시 거부하는 source 충돌을 보정했다. 기존 server12 opcode만 별도 closedset 허용/자원명 및 인수·stdin·deadline·cleanup guard 유지, actualrequest stdlib23 PASS다. 실제 corrected helper/13image/G2는 미검증이며 current imagebuild/G2 NOT_RUN/builderhelper제거 UNKNOWN·Workspace 미회수·FullP4/P5B/최종/Owner OPEN·production CLOSED/ENABLE=false 유지. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기:cb89160 Workspace31/doc2/RootOS6 PASS(errorNONE/cleanupPASS)·QA 실제 Stopped/Removed/networkRemoved21:56:04.4767960/.4887619/.5832586UTC를 fullreport166줄/source14/freeze13/private2/preserved8·actualidle·정의/337d7 pin·decimalmtime로 인수·archive했다. Current839/0/29·migration76/0/43·guard/fingerprint PASS, prefix838/다운로드예약실패/독립 ELF·parent/process UNKNOWN이다. cb 세 감사 회수 완료·전체CI PG/required FAILURE, fd35452 helper opcode 보정본 hosted/genuine G1/G2/최종/Owner OPEN. 다음 의미 있는 후보의 기존CI 한 번 준비·production CLOSED/ENABLE=false 유지. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기:cb 세 전체 감사 인수 및 소유27 actualclosed/null/대기0/회수/archive 후 helper opcode 보정 포함 cleanremote5e5ddc4의 기존[CI42302531913](https://github.com/sihioov/Lagrange/actions/runs/42302531913)을22:09:46UTC 한 번 생성했다. 동일SHA 실행부재·이전terminal·critical13 freeze·준비원장을 대조했고 gh exit0 뒤 조회로 정확한 runID/headSHA를 회수했다. 새 실제 결과 미회수·docs-only 재실행 없음·required/cache_epoch wp3-20261013/R4false·PG90분/120초reserve/직렬G1→G2/all13 유지, production CLOSED/ENABLE=false·최종/Owner OPEN이다. [기록](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기:5e5ddc4 Policy213·CI59+cache7·QA40·Root12 ALL_CASES_PASS/cleanupPASS/descriptorsCLOSED·Daily18·legacy 최종PASS/finiteERR0을 full526줄/source32/freeze13/private2/preserved8·actualidle·AST/정의/핀/decimalmtime로 component 인수·archive/actualclosed했다. 새 helper request12 opcodeframe/8거부는 mock assertion이며 실제 Root helper/PLAN/13image/G2 권한이 아니다. PG·Workspace 전체결과/최종/Owner OPEN·production CLOSED/ENABLE=false 유지·docs-only 중복CI 없음. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기:5e PG SQL44/general APPROVED와 G1 saved-image-verification-failed helperERR713/caller1210/server571–572를 full132줄/source21/freeze13/private2/preserved5·actualidle·44정의/vocab/cleanup로 인수·archive했다. Source-only canonical서비스/기존private stderr 현재호출 고정100코드 진단 보정을 builder/test에 추가해24stdlib PASS·원validator/Bashserver/guards 보존을 확인했다. 실제서비스/내부조건/저장완료·builderhelper제거 UNKNOWN/G2 NOT_RUN, Workspace 미회수·보정본 hosted/최종/Owner OPEN·production CLOSED/ENABLE=false 유지. [기록](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기:5e Workspace31/doc2/orderedRootOS6 PASS(errorNONE/cleanupPASS)·QA actualStopped/Removed/networkRemoved22:50:11.0435156/.0591508/.1339548UTC를 full167줄/source14/freeze13/private2/preserved8·actualidle·정의/337d7pin/decimalmtime로 인수·archive했다. Current839/0/29·migration76/0/43·guards PASS, prefixcb/다운로드예약실패/독립ELF·parent/process UNKNOWN이다. 세 전체감사 회수 및 소유27actualclosedpending0 확인·전체CI PG/required FAILURE,9aafc46 진단보정 hosted전·최종/Owner OPEN·production CLOSED/ENABLE=false 유지. [기록](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기:5e 세 전체감사·소유27actualclosedpending0/cleanremote/동일SHA부재/이전전체terminal/freeze13/준비원장 후 기존private stderr 고정코드 진단 보정 포함7f874e9의 [CI42309179293](https://github.com/sihioov/Lagrange/actions/runs/42309179293)을23:03:10UTC 한 번 생성했다. Exit0/API 반영지연은 조회로만 정확한 runID/headSHA를 회수해 재dispatch하지 않았다. 새실행 미회수/원image조건 UNKNOWN·required/cache/R4false·PG90분/120초reserve/G1→G2/all13/production CLOSED/Owner OPEN 유지·docs-only 재실행 없음. [기록](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 추기:7f874e9 Policy214·CI59+cache7·QA40·Root12 실제936 ALL_CASES_PASS/cleanupPASS/descriptorsCLOSED·Daily18·legacy 최종PASS1998/finiteERR0을 full521줄/source32+validatorlib/freeze13/private2/preserved8·actualidle/정의AST핀decimalmtime로 component 인수했다. 고정100코드 진단 새 테스트는 실제request/mockreply/privatefile assertion이며 actualPG/image 권한이 아니다. 원상수/server/main/resource/producer/cleanup/guards와 이전test메서드 보존을 확인하고23:24:07.168UTC archive/actualclosed했다. PG terminalFAILURE는 전용감사 중/원인UNKNOWN, Workspace 진행·전체R5/Owner OPEN·production CLOSED/ENABLE=false·docs-only 재CI 없음. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-07 R5-04 명시적 미완료 인계:7f PG SQL44/general APPROVED와 실제G1 db-role-bootstrap/image-root-not-bound를 full138줄/source21/freeze13/private2/preserved5·actualidle/정의/closedvocab/decimalmtime로 인수했다. Validator4064–4066은 EMPTYroot후보 분기이며 archive형식/selectedIDblobkind/freshsave는 UNKNOWN, 첫서비스 이후producer/최종publication 미도달/G2 NOT_RUN·실제builderhelper제거 UNKNOWN이다. Archive/actualclosed23:30:27.889UTC, owned27 actualclosed/null/대기0/전체보고서 회수23:30:39UTC 확인. Workspace128206096920은23:30UTC 실행 중으로 전체감사 미회수이며 CI/R5 미완료다.23:35UTC 전 다음 코디네이터/사용자에게 [명시적 인계](reviews/2026-11-06-r5-completion.md#2026-11-07--2335utc-이전-명시적-미완료-인계)하며 기존감시를 자동 연장하지 않는다. Production CLOSED/ENABLE=false·FullP4/P5B/최종/Owner OPEN 유지.

2026-11-08 R5-04 재개:사용자 후속지시로 미완료 인계에서 재개했다. 기존CI42309179293은7f exact/전체FAILURE(PG/required), Workspace128206096920 SUCCESS23:35:31UTC로 종결됐다. 새 실제조회 후6d46의 priorPolicy7f 전체회수·private2/preserved8 fresh보존·profilesmodels/actualclosed/notify를 확인하고 해당Workspace 전체감사만 시작했다. Coordinator는 OCI ImageID=config해시 계약과 원root선택 충돌을 RED2→격리GREEN50으로 확인하고 library/selftest2파일에 config-bound OCIindex/ordered diff_ids 보정을 추가했다. Guard제거 mutation4개를 검출했고 문법/static PASS다. 실제7f archive형식은 UNKNOWN·보정본 hosted 미실행·FullP4/P5B/최종/Owner OPEN·production CLOSED/ENABLE=false 유지. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 추기:7f Workspace31/doc2/orderedRootOS6(PASS/errorNONE/cleanupPASS)와 실제QA제거23:33:31.1673921/.1798299/.2390580UTC를 full483줄/source14/freeze13/private2/preserved8·actualidle·정의/337d7pin/277summaryrows/decimalmtime로 인수했다. Current839/0/29·migration76/0/43·guards6202/6225 PASS·독립ELF/parent/process UNKNOWN·cache다운로드예약FAIL/지속성미검증이다. Archiveactualclosed2026-11-07T17:36:53.756Z,7f 세 전체감사 회수 완료·전체CI PGrequiredFAIL 유지. ConfigID source2/원fixture43bytes동일/격리50/mutation4검출/문법static PASS 보정후 다음단일기존CI 준비·보정본runtime/최종/Owner OPEN·production CLOSED/ENABLE=false. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 추기:config-ID→exactmanifest→ordereduncompressed diff_ids 보정을 포함한f39fa314f5874a222d83b17374d9634446843749의 [CI42397299558](https://github.com/sihioov/Lagrange/actions/runs/42397299558)을2026-11-07T17:38:23UTC 한 번 생성했다. 7f 세 전체감사/소유27actualclosedpending0/cleanremote/동일SHA부재/이전allterminal/critical13+추가2freeze/원장을 대조했고 exit0/APIlag는 조회로만 exactrunID/headSHA 회수했다. 새actualPolicy/PG/G1G2/Workspace 미회수·docs-only 재CI 없음·required/cache/R4false/PG90분120초reserve/all13/production CLOSED/Owner OPEN 유지. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 추기:f39 Policy focused214·CI59/cache7·QA40·Root12 actual936 PASS/cleanupPASS/descriptorsCLOSED·Daily18·legacyfinal1998/archiveparser1049/fullimagefixture1069 PASS를 full602줄/source34/freeze15/private2/preserved8·actualidle/정의AST핀/decimalmtime로 component 인수·archiveactualclosed18:03:01.506UTC 했다. 새configID2positive6negative는 sourceorder assertioncoverage이며 numeric50/8 및 actualDocker13/G2 권한은 아니다. PG128477322792 terminalFAILURE는18:04:10.628UTC 지정74af 전체감사 시작/원인 미회수·Workspace진행·R5/최종/Owner OPEN·production CLOSED/ENABLEfalse·docs-only 재CI 없음. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 추기:f39 PG SQL44/generalAPPROVED 및 G1 sharedhelper-failed(6handlers)의 전체149줄/source22/freeze15/private2/preserved5를 actualidle/정의AST/decimalmtime로 인수·archive했다. 실제opcode/서비스/내부조건 UNKNOWN·G2NOT_RUN/실제builderhelper제거UNKNOWN이다. Source2만 고정helper_op/현재plan build_service/build_recipe 진단 보완·RED7→GREEN25stdlib·oldbuilder역복원/24기존검사/상수서버guards보존 PASS이며 현재실패수정 완료가 아니다. Workspace진행/유용한전체결과 전 새CI 없음·production CLOSED/Owner OPEN. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 추기:f39 Workspace31/doc2/orderedRootOS6/cleanupPASS·현재277Cargo요약/QA실제제거를 full499줄/source14/freeze15/private2/preserved8·actualidle/정의핀/decimalmtime로 인수·archiveactualclosed18:30:47.754UTC 했다. 세전체감사모두회수, 전체CI PGrequiredFAIL/G1sharedhelper원인UNKNOWN/G2NOT_RUN 보존·진단51bsource-only25stdlibPASS후 다음기존CI 한 번 준비·production CLOSED/Owner OPEN. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 추기:세f39전체감사회수·소유27actualclosedpending0·cleanremote/동일SHA실행부재/이전31terminal/15소스동결/준비원장 뒤 진단후보edeff91의 기존CI42401784255를18:32:20UTC 한 번 생성했다. 첫조회exacthead/runID회수·재dispatch없음, 새Policy215/SQL44/G1공식13/producerELF/G2/Workspace31doc2Root6 미회수·underlyinghelper원인UNKNOWN·required90분120초all13/production CLOSED/Owner OPEN 유지. 이후속docs-only는같은CI에포함되지않고 재실행하지않는다. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 추기:edeff91 Policy215/CI59cache7QA40/Root12actual937PASScleanupdescriptors/Daily18/legacyfinal1999/archive1050final1070 및 새진단test860PASS를 full597줄/source34/freeze15/private2/preserved8·actualidle/339method정의AST핀/decimalmtime로 component 인수·archiveactualclosed18:53:10.600UTC 했다. Old24method/전체builder-test역복원/고정상수BASHserverguards 보존, 실제Roothelper·공식13·producerELF·PGG2 권한은 아니다. PGSQL·G1step11/Workspace진행·FullP4/P5B/최종/Owner OPEN/production CLOSED 유지·docs-only재CI없음. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 추기:edeff91 PG SQL44uniquePASS/generalAPPROVED와 실제api-server/D1/PRODUCE_BIN helper-failed physical794/caller1297/server530을 full152줄/source22/freeze15/private2/preserved5·actualidle/44정의/AST/decimalmtime로 인수·archiveactualclosed19:05:13.954UTC 했다. rbl_produce_bin2400–2480 여러실패경로가 남아 내부predicate/bin/returnstatus/compile시작은UNKNOWN·G2NOT_RUN/실제builderhelper제거UNKNOWN이다. Workspace진행·현재유용한전체결과 전 새CI없음·추측수리/guard완화없음·production CLOSED/Owner OPEN. [세부](reviews/2026-11-06-r5-completion.md).

## 2026-11-08 — edeff91 Workspace 회수와 R5 미완료 인계

**R5-04 미완료 인계 — 2026-11-08 KST.** 정확한 edeff913019463f6551543e7be8542c7d0227ea9의 CI42401784255는 PG·Workspace·required FAILURE로 종료했다. Policy215·SQL44/general·Workspace 일반31/doctest2는 PASS다. Root OS는 aggregate ROOT_OS_TESTS_FAILED/cleanup PASS이며 앞3개 PASS·나머지3개 실행/실패 여부 UNKNOWN이다. PG는 api-server/D1/PRODUCE_BIN까지 구분됐지만 내부조건/returnstatus/컴파일 시작은 UNKNOWN·G2 NOT_RUN이다. 세 전체 감사를 회수했고 소유27 실제closed/activeTurn없음/대기0를 최종 대조했다. 제한된 감시예산의 종료 전 명시적 미완료 인계이며 R5-04~05는 계속 미완료다.

재개 시 PG rbl_produce_bin2400–2480의 유한 내부phase/returnstatus와 Root runner856–862/main894에서 공개 출력에 빠진 기존 private inner discriminator를 최소 소스 접점으로 구분한다. 정확한 원인이나 Rust 결함을 추측하지 않는다. 기존 guards·필수 hosted 검사·90분/120초reserve/all13/Cargo2Compose1을 보존하고 의미 있는 통합 보정 후 기존 hosted CI를 검증한다. FullP4/P5B·도표·최종 같은 후보CI+smoke·실제pre3post3·Owner OPEN, production CLOSED/ENABLE=false/current-switch·maintenance·recovery CLOSED를 유지한다. [전체 기록](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 재개: 사용자 “이어서 작업 진행해”에 따라 PG producer phase/status와 Root OS inner-error 진단을 서로 다른5파일에서 보강한다. 기존 소유26dc/b43·codex/gpt-6-luna max·기존auto-review와 실제startup/parent/workspace/pending0/notify를 확인했다. 기존private12+8 snapshot 보존, 새stdlib mock/source 검증 전 runtime 개선은 미확정이다. 새boundedmonitor fd949433(max60/2분/08:12:21UTC 만료), 이전삭제감시 불변·production CLOSED/ENABLEfalse/Owner OPEN.

2026-11-08 R5-04 source 인수: **R5-04 DOING — 두 실패의 진단 소스 보강 인수.** PG producer15 유한phase/status·현재요청 private inode reader와 Root 실패 exactschema/sourceELF/orderedprefix/고정오류 projection을 소스5파일에서 통합했다. G1 companion27/Root companion21 및 독립 Bash/mock public 경로 PASS, 실제 원인은 여전히 UNKNOWN이다. 기존 edeff91 CI는 PG/Workspace/required FAILURE다. 소유27 actualclosed/대기0/전체보고서 회수·새후보 기존CI 준비·운영/최종/Owner OPEN·production CLOSED/ENABLE=false. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 dispatch 후속: **R5-04 DOING — 진단 후보42a8df4의 기존 CI 실행 중.** Source5 진단 보강·Root21/G127stdlib/source 인수 후 cleanremote/동일SHA부재/이전32CIterminal/소유27 actualclosedpending0/fullreports/동결17/준비원장을 대조해 CI42456028858을2026-11-08 06:45:19UTC 한 번 생성했다. 첫조회exacthead/runID 회수·API 지연관측/재dispatch 없음, 새 실제결과는 미회수다. 이전 edeff91 전체FAILURE/원인UNKNOWN 보존·운영/FullP4/P5B/최종/Owner OPEN·production CLOSED/ENABLE=false. [실행](https://github.com/sihioov/Lagrange/actions/runs/42456028858). 이 docs-only 기록은42a8df4 실행에 포함되지 않으며 재CI하지 않는다.

2026-11-08 R5-04 Policy42 인수: **R5-04 DOING — 42a8df4 Policy 전체 감사 인수.** Focused220=31/19/27/35/108·CIcache66·QA40·Rootjournal12/cleanup/descriptors·Daily18·legacy2004/archive1055·1075 PASS를 full620줄/344정의/source35/freeze17/private2/보존8/decimalmtime와 직접 대조했다. 새producer27/Rootprojection21은 component이며 실제G1·Workspace Root6/원인 증거는 미회수다. CI42456028858 PG·Workspace 진행 중·production CLOSED/ENABLE=false·운영/최종/Owner OPEN. [상세](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 PG42 인수: **R5-04 DOING — 42a8df4 PG 전체 인수·Workspace 감사 대기.** SQL44/general APPROVED와 실제 api-server/D1/PRODUCE_BIN의 ATTEMPT1을 full157줄/source25/freeze17/private2/보존5·44정의/closedvocab/decimalmtime로 대조했다. 이는 capture 함수의 실패경계이며 자식실행·컴파일시작·내부원인은 UNKNOWN·G2 NOT_RUN이다. 전체CI는 PG/required FAILURE, Workspace와 다른실행job SUCCESS/R4falseSKIP로 종료했다. Workspace 전체결과는 아직 미회수·production CLOSED/ENABLE=false·운영/최종/Owner OPEN. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 Workspace42 인수: **R5-04 DOING — 42a8df4 세 전체 감사 인수·PG capture 진단 보강 중.** Policy220/SQL44general/Workspace31·doc2·RootOS6 PASS를 직접 대조했다. 전체CI는 PG/requiredFAILURE이고 실제 api-server/D1/PRODUCE_BIN ATTEMPT1 내부의 자식실행·반환·원인은 UNKNOWN·G2NOT_RUN이다. 현재 소유26dc만 capture 유한subphase/자식반환 진단3파일 구현 중이며 기존실패판정 유지·production CLOSED/ENABLE=false·운영/최종/Owner OPEN. Workspace 전체503줄/source14/freeze17/private2/보존8와31/doc2/Root6/277Cargo·QA실제제거를 직접 대조해 인수 뒤07:32:15.552UTC actualclosed를 확인했다. 이 문서 후속은42a8df4 CI 밖이며 docs-only 재CI하지 않는다. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 capture 진단 인수: **R5-04 DOING — capture 내부 진단 소스 인수·새 기존CI 준비.** 현재42a8df4의 Policy220/SQL44general/Workspace31·doc2·Root6 PASS와 PG ATTEMPT1 실패경계를 인수했다. Capture 유한12phase/실제정상자식반환·spawnerror 구분을 source3에서 보강해29stdlib/문법/기존27AST·상수·프로토콜·helper5·producerargv 보존 PASS다. 완료상태 모순은 coordinator2파일 RED→GREEN으로 거부한다. 실제원인·새hosted결과 UNKNOWN·G2/운영/최종/Owner OPEN·production CLOSED/ENABLE=false. Workeractualidle07:55:21.867/nullpending0·private2/preserved18/source3 decimalmtime 회수 후 소규모완료status반례를 coordinator가 수정했고 최종검증 뒤 actualclosed07:56:59.777UTC 확인했다. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 제한감시 미완료 인계: **R5-04 미완료 인계 — capture 진단581444a 기존CI 실행 중.** Source3/29stdlib·Bash/원guards 보존을 인수해581444a42efadcf302d9544af85ebfd933e84264로 push하고 기존CI42460899314를07:57:56UTC 한 번 생성했다. 첫빈조회 뒤2차exacthead 회수·재dispatch 없음. 이전42 세전체감사 인수/WorkspaceRoot6PASS·PG ATTEMPT1 내부원인UNKNOWN을 보존한다. 새actual결과 미회수·소유27actualclosed/nullpending0/전체보고서 회수·기한전 명시적미완료인계/감시연장없음·production CLOSED/ENABLE=false·운영/최종/Owner OPEN. [새CI](https://github.com/sihioov/Lagrange/actions/runs/42460899314). 후속docs는581444a CI 밖이며 재CI하지 않는다. [인계](reviews/2026-11-06-r5-completion.md).

2026-11-08 08:00:46UTC 종료 확인: 소유27 actualclosed/대기0/전체보고서 회수와 명시적미완료인계 후 감시fd949433 삭제 ACK success를 회수했다. 원생성/expiry/max60은 연장·reset하지 않았다. 유용한CI42460899314는 취소하지 않았고 새actual결과는 미회수다. R5/Owner 미완료·production CLOSED/ENABLE=false 유지. [인계](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 세번째재개: **R5-04 DOING — 581444a terminal 전체 피드백 회수 재개.** 사용자 “이어서 작업 계속해”에 따라 기존CI42460899314/exact581444a를 FIRST조회했다. 전체는 PG128669771095/required128679061190FAILURE·Workspace/Policy/다른실행SUCCESS/R4falseSKIP로 종료했다. 새실제SQL/producer capture/WorkspaceRoot6 결과는 아직 미회수이며 이전PASS를 전용하지 않는다. 소유74af PG·6d Policy를 Solmedium/기존auto-review로 재사용했고 production CLOSED/ENABLE=false·운영/최종/Owner OPEN이다. 소유27 actualclosed/대기0/전체보고서와 직전private2+보존5/8불변·freshprofilesmodels를 대조한 뒤11:37:51/52UTC startup/parentworkspace/notify를 확인했다. 새monitor dce3f909은13:37:30UTC까지 max60/2분이며 이전감시 갱신이 아니다. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 PG·Policy581 인수: **R5-04 DOING — 581444a PG·Policy 전체 인수·Workspace 회수 준비.** SQL44/general APPROVED와 실제api-server/D1/PRODUCE_BIN/ATTEMPT1/COMPLETE/정상child1을 full164줄/source26/freeze17/private2/보존5로 대조했다. 내부오류·Cargo/compiler시작은UNKNOWN/G2NOTRUN이다. Policy222/CIcache66/QA40/Rootjournal12/Daily18/legacyarchive PASS와346검사·전체1052함수를 보정보고서691줄/소스35/보존8로 확인했다. 새Workspace31/doc2/Root6 전체결과는 미회수·production CLOSED/ENABLE=false·운영/최종/Owner OPEN. 실제idle/nullpending0/전체보고서·SHAbyteslinesmodesdecimalmtime와 마지막assertion 뒤archiveactualclosed를 확인했다. 이문서후속은581CI밖이며재CI하지않는다. [세부](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 Workspace581 인수: **R5-04 DOING — 581444a 세 전체 감사 인수·PG 내부 오류 진단 준비.** SQL44/general·Policy222·Workspace 일반31/doctest2/Root6은 PASS다. Workspace 전체1304줄/source14/freeze17/보존8·Cargo277행·Rust652/Python115 정의를 직접 대조하고 actualclosed12:34:18UTC를 확인했다. 전체CI는 PG/required FAILURE이며 실제 api-server/D1/PRODUCE_BIN/ATTEMPT1/COMPLETE/정상child1 내부 원인은 UNKNOWN·G2 NOT_RUN이다. 기존 private 로그의 현재 호출·hash·허용 오류 코드만 진단하며 production CLOSED/ENABLE=false·운영/최종/Owner OPEN을 유지한다. 2026-11-08 Workspace581 전체 인수: 일반31/doc2/Root6 actual7067 PASS/errorNONE/cleanupPASS와277Cargo수치·nearestcontext, source14/freeze17/private2/preserved8/decimalmtime를 full1304report/23131JSON 및 Rust652 lexical/Python115 AST로 대조했다. 마지막assertion 뒤 actualclosed12:34:18.594UTC·세전체감사회수다. PG COMPLETE정상child1 내부원인UNKNOWN/G2NOTRUN·다음source3 허용코드 진단만 준비·production CLOSED/Owner OPEN. [세부](reviews/2026-11-06-r5-completion.md). 이 docs-only 후속은581CI밖이며 재CI하지 않는다.

2026-11-08 R5-04 현재자식 오류 진단 source3 인수: **R5-04 DOING — 현재 자식 오류 코드 진단 소스 인수·새 CI 준비.** 기존581444a의 SQL44/general·Policy222·Workspace31/doc2/Root6 PASS와 PG ATTEMPT1/COMPLETE/정상child1 실패를 보존한다. 새 source3는 현재 completed log의 FD·메타데이터·size·SHA와 현재 요청을 검증한 뒤 기존130오류/11고정메시지/1현재bin메시지만 투영한다. 35stdlib·Bash2·원29AST·전체capture역복원/원guards·argv 보존을 확인했다. 실제원인·컴파일시작·새hosted결과는 미확정/G2 NOT_RUN·production CLOSED/ENABLE=false·운영/최종/Owner OPEN. 2026-11-08 현재자식 오류 진단 source3 인수(이 변경을 추가한 커밋): receipt-bound현재FD/hash·typed130+고정11+현재bin1=142코드/현재window·COMPLETE정상비0조건을35stdlib/Bash2/원29AST/전체capture역복원·62다른library함수/22상수서버/argv 보존으로 확인했다. Workerfull33report637JSON/source3/preserved35/decimalmtime·실제idle 후 coordinator1파일POSTCHILD 허위성공fixture를 RED→GREEN 실제receipt실패로 보강하고 마지막assertion 뒤 actualclosed13:04:08.437UTC 했다. Actualcause/compile/all13G2 UNKNOWN·새기존CI준비·production CLOSED/Owner OPEN. [상세](reviews/2026-11-06-r5-completion.md).

2026-11-08 R5-04 현재자식 오류 후보 단일CI: **R5-04 DOING — 현재 자식 오류 진단 후보7795f2d의 기존 CI 진행 중.** Source3/35stdlib/Bash2·원29AST/전체capture역복원·보존35를 인수해 cleanremote/동일SHA부재/이전34CI terminal/소유27actualclosed·전체보고서/freeze17/준비원장 뒤 CI42483277040을13:05:28UTC 한 번 생성했다. 첫 조회exactrunID/head 회수·빈조회/API지연관측/재dispatch 없음이다. 새실제결과는 미회수이며 기존581 SQL44/general·Policy222·Workspace31/doc2/Root6 PASS와 PG COMPLETE정상child1/원인UNKNOWN을 보존한다. Production CLOSED/ENABLE=false·운영/최종/Owner OPEN. 2026-11-08 현재자식 오류 후보 단일CI:7795f2d48d08c29ba3a39c2067980599d6755b9c의 source3+docs3 인수/pushclean·소유27closedfullreports·이전34allterminal·동일후보부재·freeze17/준비attempt0→1 뒤 CI42483277040을13:05:28UTC 한 번 생성했다. Gh exit0/첫조회exacthead/runID회수·APIlag관측없음/재dispatch없음·새actual미회수다. Samehardexpiry13:37 연장없음/기한전명시적인계·production CLOSED/Owner OPEN·docs-only재CI없음. [실행](https://github.com/sihioov/Lagrange/actions/runs/42483277040). 후속docs는실행7795f2d밖이며재CI하지않는다.

2026-11-08 R5-04 Policy7795 인수·명시적미완료인계: **R5-04 미완료 인계 — 7795f2d Policy 전체 인수·PG 실패 감사 미회수.** Source3 진단/35stdlib와 새Policy focused228·CIcache66·QA40·Daily18·Rootjournal12/cleanup/descriptors·legacyarchive PASS를 full1905report/35477JSON·352개검사/1068함수/source35/freeze17/private2/보존8로 대조했다. CI42483277040의13:32UTC metadata는 PG128739615854 FAILURE·Workspace128739615761 실행중이며 SQL/새오류코드/실제원인은 미확인이다. 소유27 actualclosed·대기0·전체보고서 회수 뒤13:31:47UTC 감시삭제ACK를 회수했다. Production CLOSED/ENABLE=false·운영/최종/Owner OPEN. 2026-11-08 Policy7795 전체 인수·미완료 인계: full1905report/35477JSON·352actualPASS/1068current-1052old-16new AST/source35/freeze17/private2/보존8·decimalmtime 대조 뒤 actualclosed13:30:12.815UTC 했다. Policy228/CIcache66/QA40/Daily18/Rootjournal12·legacyfinal2012/archive1063·1083PASS다. 소유27freshclosedpending0/전체37참조회수 후 명시적인계·감시dce3f909 삭제ACK13:31:47UTC(원max60/13:37기한연장없음). PG13:32metadataFAILURE 전체감사미회수/새코드원인UNKNOWN·Workspace실행중을인계하며 유용CI는취소하지않는다. R5-04~05·운영/최종/Owner 미완료·production CLOSED. [인계](reviews/2026-11-06-r5-completion.md). 이docs후속은7795CI밖이며재CI하지않는다.


2026-11-08 R5-04 네 번째 재개: **R5-04 DOING — 이미지 빌드 입력의 누락된 크레이트 수정.** 7795f2d 전체 감사에서 SQL44·일반 PG 검증·Policy·Workspace31/doctest2/Root6은 통과했고, G1 api-server/D1은 cargo metadata 경계에서 실패했다. 소스 대조로 실제17개 workspace 중 r5-close-custody가 빌드 입력16개에서 빠지고 market-data 의존 관계도 누락된 것을 찾았다. 해당 입력과 검증을 수정 중이며 실제13개 이미지·G2·운영/복구·Owner 인수는 미완료다. Production CLOSED/ENABLE=false. [상세](reviews/2026-11-06-r5-completion.md). 누락된 r5-close-custody 입력/의존 관계와 닫힌 검증 목록을 수정하고 기존35개를 보존한 회귀 검사를 통과시킨다. 변경을 통합한 정확한 후보로 기존 필수 CI를 한 번 실행해 실제 빌드와 G2 결과를 회수한다. 감시52c4beed의 원만료15:46:33UTC를 연장하지 않으며 기한 전 완료 또는 명시적 미완료 인계를 남긴다.


2026-11-08 R5-04 빌드 입력 수정 인수: 누락된 기존 r5-close-custody 크레이트/market-data 의존과8개 정리 범위, 닫힌17개 목록을 복구했다. 사전실패→전체36개 통과·Bash/diff·원35개 AST/전체 소스 역대조·실제 복사/해시·보존44 불변을 확인했다. 새 후보 전체 hosted CI를 준비하며 실제13개 이미지/G2·운영·복구·Owner는 미완료, production CLOSED/ENABLE=false다. [상세](reviews/2026-11-06-r5-completion.md).


2026-11-08 R5-04 수정 후보 CI: **R5-04 DOING — 누락 크레이트 입력 수정3795cbe의 전체 CI 진행 중.** 기존17개 workspace 중 r5-close-custody가 이미지 빌드 입력에서 빠진 문제를 수정했고,36개 회귀·기존35개 AST/정확한 전이 의존·실제 복사/해시 검사를 통과했다. [CI42489208632](https://github.com/sihioov/Lagrange/actions/runs/42489208632)는14:19:06UTC 한 번 생성됐으며 실제13개 이미지/G2 결과를 기다린다. 기존7795 SQL44·일반PG·Policy·Workspace31/doc2/Root6 PASS와 metadata 경계 실패는 보존한다. Production CLOSED/ENABLE=false·운영/복구·Owner 인수는 미완료다. - 2026-11-08 빌드 입력 수정 후보 단일 CI:3795cbe3da3496cc189edab8b251ac42fa40db80을 commit/pushclean 후 이전35개 실행 terminal·현재 후보 부재·소유27 actualclosed/대기0/전체36참조·원7795 세 전체감사·freeze24·준비 원장 뒤 CI42489208632로14:19:06UTC 한 번 생성했다. 첫 조회는 빈 결과였고 두 번째 조회에서 정확한 head/run을 회수했다. 재dispatch·docs-only 재CI는 없고 새 실제 빌드/G2는 아직 미회수다. [실행](https://github.com/sihioov/Lagrange/actions/runs/42489208632). 이 docs-only 기록은3795cbe 실행 밖이며 재CI하지 않는다.


2026-11-08 R5-04 두 기대값 오류 보정: **R5-04 DOING — 빌드 입력 수정3795cbe 실행 회수·기대값 오류 수정.** 현재 Policy와 Python 전체 로그에서 같은 두 기존 테스트 기대값 오류를 확인했다. 한 파일에서 새 크레이트 목록과 과거 layout 비교만 보정했고 기존16개 검사와7개 변이 거부가 통과했다. 과거 기준 해시는 유지했다. 현재3795cbe의 Workspace는 성공으로 종료됐으나 전체 감사 전이며 실제 이미지/G2가 포함된 PostgreSQL 작업은 실행 중이다. 새 수정은 해당 CI에 포함되지 않는다. Production CLOSED/ENABLE=false·운영/복구·Owner OPEN. Policy/Python 전체 감사 뒤 두 실패를 재현하고 한 파일에서 보정했다. 기존 기준 해시·검증 강도와 다른42함수 AST를 유지했으며 전체16개 검사·7변이 거부가 통과했다. [상세](reviews/2026-11-06-r5-completion.md).


2026-11-09 R5-04 Workspace3795 전체 인수: **R5-04 DOING — 현재3795 Workspace 전체 인수·실제 이미지/G2 결과 대기.** 일반31/doctest2/Root6 PASS와277개 Cargo 요약·QA 실제 제거를 전체 감사로 확인했다. Policy/Python의 같은 두 기대값 오류는 aa0e699에서 기존 기준 해시와 검증 강도를 보존해 수정했다. 해당 수정의16개 모듈 검사·7변이 거부는 통과했으며 현재3795 실행에는 포함되지 않는다. PG 통합 단계는 실행 중으로 개별 이미지/G2 성공은 미확인이다. Production CLOSED/ENABLE=false·운영/복구·Owner OPEN. full1355행/source14/freeze24/보존8·Rust652/Python115·Cargo277을 직접 대조하고15:11:27UTC actualclosed를 확인했다. 실제 이미지/G2와 현재 PG 결과는 별도 미회수다. [상세](reviews/2026-11-06-r5-completion.md).


2026-11-09 R5-04 네 번째 재개 미완료 인계: **R5-04 미완료 인계 — 이미지 빌드 입력 수정 후 현재 PG 결과 미회수.** 누락된 r5-close-custody 입력은3795cbe에 복구했고 Workspace31/doctest2/Root6은 현재 CI에서 PASS다. Policy/Python의 두 기대값 오류는 aa0e699에서 보정했지만 현재 실행에는 포함되지 않는다. PG 통합 단계는15:36UTC metadata에서 실행 중이며 공식13개 이미지/G2 성공은 미확인이다. 소유27 종료·대기0/전체42참조 대조 후15:35UTC 명시적 인계·감시 삭제ACK를 회수했다. Production CLOSED/ENABLE=false·운영/복구·Owner OPEN. 새 명시적 재개 시 기존 CI42489208632/exact3795cbe와 PG128757664725 상태부터 조회한다. 종료됐으면 지정74af 작업자의 모델/상태·직전 전체 보고서/보존입력 확인 후 SQL44·일반 검증·공식13개 원 producer/ELF·G2·cleanup 전체 감사를 회수한다. 그 피드백을 통합하기 전 새 CI는 실행하지 않는다. 52c4beed는15:35:25UTC 삭제ACK 완료·원15:46:33UTC 기한 연장/재설정 없음이며 유용한 PG CI는 취소하지 않았다. [인계](reviews/2026-11-06-r5-completion.md). 이 문서 후속은3795 실행 밖이며 문서 때문에 CI를 재실행하지 않는다.


2026-11-09 R5-04 야간 명시적 재개: **R5-04 DOING — 야간 재개·이미지 빌드 실패 결과 회수.** Owner가 취침 중 계속 진행하도록 명시해 재개했다. 기존3795cbe CI는 PG/required FAILURE로 종료됐고 Workspace31/doctest2/Root6은 전체 PASS다. 이미 보정한 Policy/Python 기대값 두 곳은 실행 후보 밖이다. 현재 PG 전체 로그에서 실제 실패 경계를 회수한 뒤 확인된 소스 수정과 기존 hosted 검증을 이어간다. Production CLOSED/ENABLE=false·운영/복구·Owner OPEN. 지정74af 작업자로 기존 CI42489208632/exact3795cbe의 terminal PG128757664725 전체 감사를 새 private 경로에 회수한다. 새 모델/상태·직전 전체 보고서/private2+보존5·새 입력5를 대조했고 소유27 종료·전체42참조 불변을 확인했다. 전체 유용 피드백과 의미 있는 통합 뒤 정확한 새 후보의 기존 필수 CI를 한 번 실행한다. 새 야간 감시b7f04d22는 최대8시간/240회·2026-11-09 09:09KST 만료이며 원만료 전 완료 또는 명시적으로 인계한다. [기록](reviews/2026-11-06-r5-completion.md).


2026-11-09 R5-04 PG3795 전체 인수: **R5-04 DOING — 이미지 빌드의 원래 오류 보존 처리 수정.** 현재3795 PG 전체 감사에서 SQL44·일반 검증은 통과했고, G1 최종 오류는 finally 정리의 cleanup-failed였다. 원래 빌드 오류와 실패한 정리 callback은 미출력이며17개 멤버 수정의 실제 metadata 통과도 미확인이다. 정리 실패가 앞선 오류를 덮는 처리를 바로잡고 닫힌 정리 증거를 함께 남긴 뒤 기존 hosted 검증을 이어간다. Production CLOSED/ENABLE=false·운영/복구·Owner OPEN. 지정26dc Luna/max가 builder와 companion test 두 파일에서 원래 예외 보존·정리 실패의 닫힌 출력만 수정한다. 현재 PG 전체188행/source47/freeze24/입력5·782AST/SQL44를 직접 대조하고16:25:13UTC actualclosed를 회수했다. 의미 있는 수정 인수 후 aa0 기대값 보정과 함께 정확한 후보로 기존 필수 CI를 한 번 실행한다. 새 야간 감시b7f04d22의09:09KST 원만료와 기존 자원/운영 경계를 유지한다. [기록](reviews/2026-11-06-r5-completion.md).


2026-11-09 R5-04 원래 오류 보존 수정 인수: **R5-04 DOING — 원래 빌드 오류 보존 수정 인수·새 CI 준비.** 정리 실패가 앞선 오류를 가리는 처리를 수정했다. 동일한 원래 예외와 닫힌 cleanup 실패를 함께 보존하며 기존 정리 시도·실패 판정·공개 성공 조건은 유지한다. 사전 실패 재현→39개 검사 통과, 기존36개 AST·core/server/자원/기한 보존을 확인했다. 실제 빌드 원인·공식13개 이미지/G2는 다음 hosted 결과 회수 전 미확인이다. Production CLOSED/ENABLE=false·운영/복구·Owner OPEN. 원래 오류 보존 source2와 이미 보정한 aa0 기대값을 포함한 정확한 후보를 commit/push하고, 현재3795 전체 피드백·모든 이전 CI terminal/소유27 종료·전체 보고서/정확한 후보 부재·source freeze/준비 원장을 대조한 뒤 기존 필수 CI를 한 번 실행한다. 실제 결과는 새 후보에서 회수하며 문서만 바뀐 후속으로 CI를 재실행하지 않는다. 감시b7f04d22의09:09KST 원만료를 유지한다. [기록](reviews/2026-11-06-r5-completion.md).


2026-11-09 R5-04 원래 오류 보존 후보 단일CI: **R5-04 DOING — 원래 오류 보존 후보1044cd0의 필수 CI 진행 중.** 원래 body 예외와 닫힌 cleanup 실패를 함께 보존하는 수정·39개 검사/기존36 AST 보존을 인수했다. 앞선 Policy/Python 기대값 보정도 새 후보에 포함했다. 정확한1044cd0의 CI42502113338을16:52:46UTC 한 번 생성했으며 새 실제 이미지/G2 결과는 아직 미회수다. Production CLOSED/ENABLE=false·운영/복구·Owner OPEN. 기존 CI42502113338/exact1044cd043d789a0ee31095af79272f273c507c87의 metadata를 감시한다. 각 대상 작업이 종료되면 지정6d는 Policy→Workspace,74af는 PG 전체 로그를 격리 환경에서 회수한다. 재사용 전 실제 종료/대기0·직전 전체 보고서/보존입력·모델·알림을 확인한다. 새 유용한 전체 피드백과 의미 있는 통합 전 새 CI는 실행하지 않으며09:09KST 감시 원만료를 유지한다. [실행](https://github.com/sihioov/Lagrange/actions/runs/42502113338). 이 문서 후속은1044 실행 밖이며 문서 때문에 CI를 재실행하지 않는다.


2026-11-09 R5-04 Policy1044 전체 인수: **R5-04 DOING — 새1044 Policy 전체 인수·실제 빌드/G2 대기.** 현재 focused232·CI/cache66·QA40·Daily18 및 명명 결과928개가 모두 PASS다. Policy Root journal12도 PASS/cleanup PASS/descriptors CLOSED를 확인했다. 원래 오류 보존39개 검사와 앞선16개 기대값 검증이 현재 후보에서 통과했다. source82/freeze25·전체 AST/보존8을 대조했으며 실제 G1·Workspace Root6·운영/복구·Owner는 별도 미완료다. Production CLOSED/ENABLE=false. 현재 CI42502113338/exact1044cd0에서 Workspace128796910856·PG128796910786 종료를 기다린다. Workspace가 종료되면 지정6d의 직전 Policy 전체 보고서/private2+보존8·새 입력8·실제 종료/모델/알림을 확인해 전체31/doc2/Root6와 Cargo·QA 정리를 회수한다. PG는 지정74af가 종료 후 전체 SQL/원래 오류·정리 callback/공식13개/G2 증거를 회수한다. 새 유용한 전체 피드백과 의미 있는 통합 전 새 CI는 실행하지 않는다. [기록](reviews/2026-11-06-r5-completion.md). 이 문서 후속은1044 실행 밖이며 문서 때문에 CI를 재실행하지 않는다.


2026-11-09 R5-04 Workspace1044 전체 인수: **R5-04 DOING — 1044 Policy·Workspace 인수, 실제 이미지 빌드/G2 대기.** 현재 Paper 요청·증거·원본 보호/재시도 방지 검사와 doctest2·native Root6이 모두 PASS다. Policy928개 명명 결과도 PASS이며 두 작업의 실제 정리 기록과 소스/보존 입력을 대조했다. 공식13개 이미지·G2가 포함된 PG는 실행 중이다. 운영/복구·Owner 인수는 별도 미완료, Production CLOSED/ENABLE=false. 현재 CI42502113338/exact1044cd0의 PG128796910786 종료를 기다린다. 종료 후 지정74af의 실제 종료/대기0·모델·직전 전체 PG 보고서/private2+보존5·새 입력5·알림을 확인해 전체 SQL/원래 오류·정리 callback/공식13개/G2 결과를 회수한다. Workspace는 일반31/doc2/Root6·Cargo277/QA 제거까지 전체 인수하고17:54:06UTC actualclosed했다. 새 유용한 전체 PG 피드백과 의미 있는 통합 전 새 CI는 실행하지 않는다. [기록](reviews/2026-11-06-r5-completion.md). 이 문서 후속은1044 실행 밖이며 문서 때문에 CI를 재실행하지 않는다.


2026-11-09 R5-04 PG1044 전체 인수: **R5-04 DOING — 원래 helper 기한 오류 확인·정리 경로 보정.** 1044의 SQL44/일반 검증과 Policy·Workspace는 통과했다. 이미지 빌드 primary는 helper-deadline이고 별도 buildx-builder 제거가 command-deadline이다. 원래 오류 보존 수정은 실제 로그에서 확인됐으나 helper 작업·metadata/공식13개 진행은 미확인이다. 미완료 응답 뒤 QUIT 대기로 정리 예산을 쓰는 경로를 보정하며 운영/복구·Owner는 미완료, Production CLOSED/ENABLE=false다. helper 응답을 받지 못한 요청은 미완료 상태로 보존하고 종료 시 QUIT 응답을 다시 기다리지 않도록 builder/test 두 파일을 보정한다. 기존 소유 프로세스 그룹 종료·90분 절대 기한/정리120초·한 서비스 빌드/공식13개·발행 guard를 유지한다. 실제 helper-deadline에 기존 닫힌 요청 문맥만 보존하며 원래 빌드 원인을 추정하지 않는다. 사전 회귀 재현·기존39개 AST/전체 모듈 보존·유의미한 통합 뒤에만 정확한 새 후보의 기존 CI를 한 번 실행한다. [기록](reviews/2026-11-06-r5-completion.md).


2026-11-09 R5-04 helper 미완료 요청 정리 보정: **R5-04 DOING — helper 정리 경로 보정 인수·새 빌드 후보 준비.** 응답 미완료 helper에는 QUIT를 다시 기다리지 않고 기존 소유 process-group 종료를 바로 사용하도록 수정했다. 사전 정리 예산 소모를 재현했고42개 검사/기존39개 AST·전체 역대조를 확인했다. 원래 예외·닫힌 요청 문맥은 보존하며 실제 helper 작업/빌드 원인·공식13개/G2·운영/복구·Owner는 미완료다. Production CLOSED/ENABLE=false. 인수한 builder/test 두 파일과 문서3개를 정확한 후보로 commit/push한다. 현재1044 PG·Policy·Workspace 전체 피드백·이전 모든 실행 terminal/동일 후보 부재·소유27 종료/전체 보고서·source freeze/준비 원장을 대조한 뒤 기존 필수 CI를 한 번 실행한다. 새 hosted 결과에서 실제 helper 작업·빌드 진행과 정리 예산을 확인하며 문서 변경만으로 CI를 재실행하지 않는다. [기록](reviews/2026-11-06-r5-completion.md).


2026-11-09 R5-04 helper 정리 보정 후보 단일 CI: **R5-04 DOING — helper 정리 보정 후보 e49f2d4의 필수 CI 진행 중.** 미완료 응답 뒤 QUIT 대기를 생략하는 source2와42개 검사/기존39개 AST 보존을 인수했다. 정확한 e49f2d4의 CI42513336283을19:06:26UTC 한 번 생성하고 첫 조회에서 실행 ID와 head를 확인했다. 새 실제 helper 작업·빌드 진행/정리·공식13개/G2는 미회수다. Production CLOSED/ENABLE=false·운영/복구·Owner OPEN. 기존 CI42513336283/exacte49f2d4765df39ceff177ce722ab276b9c12e79e를 감시한다. 종료된 Policy→Workspace는 지정6d, PG는 지정74af가 실제 종료/대기0·모델·직전 전체 보고서와 보존 입력·알림을 확인한 뒤 새 private 경로에서 전체 회수한다. 새 유용한 전체 피드백과 의미 있는 통합 전 새 CI는 실행하지 않으며09:09KST 감시 원만료를 유지한다. [실행](https://github.com/sihioov/Lagrange/actions/runs/42513336283). 이 후속 문서는 e49 실행 밖이며 문서 때문에 CI를 재실행하지 않는다.


2026-11-09 R5-04 Policye49 전체 인수: **R5-04 DOING — e49 Policy 인수·실제 이미지 빌드/G2 대기.** helper 정리 보정이 포함된 현재 후보의 회귀 검사와 Root journal 정리가 통과했다. 전체 명명 결과931개·소스82/동결25·보존 입력/AST를 대조하고19:40:41UTC 작업자 실제 종료를 확인했다. Workspace·PG는 실행 중이며 공식13개 이미지/G2·운영/복구·Owner는 미완료다. Production CLOSED/ENABLE=false. 현재 CI42513336283/exacte49f2d4의 Workspace128830910155·PG128830910463 종료를 기다린다. 지정6d는 현재 Policy 전체 보고서/private2+보존8·새 입력8과 실제 종료/모델/알림을 확인한 뒤 Workspace 일반31/doc2/nativeRoot6·Cargo/QA 정리를 회수한다. PG는 지정74af가 전체 SQL/실제 helper 작업·원래 오류와 정리/공식13개/G2를 회수한다. 새 전체 피드백과 의미 있는 소스 통합 전 새 CI는 실행하지 않으며09:09KST 감시 원만료를 유지한다. [기록](reviews/2026-11-06-r5-completion.md). 이 문서 후속은 e49 실행 밖이며 문서 때문에 CI를 재실행하지 않는다.


2026-11-09 R5-04 Workspacee49 전체 인수: **R5-04 DOING — e49 Policy·Workspace 인수, 실제 이미지 빌드/G2 대기.** 현재 Paper 요청·증거·원본 보호/재시도 거부 검사와 doctest2·native Root6이 PASS다. 두 작업의 전체 결과·소스/보존 입력과 Workspace 실제 QA 정리까지 대조했다. 공식13개 이미지·G2가 포함된 PG는 실행 중이다. 운영/복구·Owner는 별도 미완료, Production CLOSED/ENABLE=false. 현재 CI42513336283/exacte49f2d4의 PG128830910463 종료를 기다린다. 종료 후 지정74af의 실제 종료/대기0·모델·직전 전체 PG 보고서/private2+보존5·새 입력5·알림을 확인해 전체 SQL/현재 helper 작업·원래 오류와 정리/공식13개/G2 결과를 회수한다. Workspace는 일반31/doc2/Root6·Cargo277/실제 QA 제거까지 전체 인수하고20:06:06UTC actualclosed했다. 새 전체 PG 피드백과 의미 있는 통합 전 새 CI는 실행하지 않으며09:09KST 감시 원만료를 유지한다. [기록](reviews/2026-11-06-r5-completion.md). 이 문서 후속은 e49 실행 밖이며 문서 때문에 CI를 재실행하지 않는다.


2026-11-09 R5-04 PGe49 전체 인수: **R5-04 DOING — 공식13개 이미지 빌드 인수·G2 실패 경계 보정.** e49의 G1 공식13개 이미지와 원본 producer4/ELF·helper/builder 정리 영수증을 전체 대조했다. SQL44/일반 검증과 Policy·Workspace도 통과했다. 다음 G2가 OWNED_CASE_UNPROVEN으로 실패했으며 내부 원인·사례·정리는 미확인이다. 기존 닫힌 예외 정보를 지우는 처리만 보정하고 실제 원인을 추정하지 않는다. Production CLOSED/ENABLE=false·운영/복구·Owner OPEN. G2 fixture/test 두 파일에서 기존 실패 marker·exit1/NOT_RUN77과 모든 genuine/cleanup/90분·120초 조건을 보존하며 닫힌 실패 코드·유한 종류/사례·소스 위치만 출력한다. 실제 main 회귀를 사전 재현하고 기존35개 AST/전체 역대조·비공개 출력 검증 뒤 의미 있는 통합으로 정확한 새 후보의 기존 CI를 한 번 실행한다. G1 공식13개는 현재 e49 증거이며 최종 같은 후보 CI+smoke·G2/FullP4/P5B·Owner를 대신하지 않는다.09:09KST 감시 원만료를 유지한다. [기록](reviews/2026-11-06-r5-completion.md).


2026-11-09 R5-04 G2 닫힌 오류 보존 인수: **R5-04 DOING — G2 닫힌 오류 보존 보정 인수·새 후보 준비.** e49의 공식13개 G1 이미지/원본4·ELF·정리 PASS를 인수했다. G2의 원래 닫힌 코드·소스 위치·실제 method 사례만 보존하는 source2를 사전 RED→38PASS/기존35 AST·전체 역대조로 확인했다. 실패1/NOT_RUN77·성공/실행/정리/기한 조건은 유지한다. 실제 G2 원인·사례·정리는 새 hosted 결과 전 UNKNOWN이다. Production CLOSED/ENABLE=false·운영/복구·Owner OPEN. 인수한 G2 fixture/test 두 파일과 문서3개를 정확한 후보로 commit/push한다. 현재 e49 PG/Policy/Workspace 전체 피드백·모든 이전 CI terminal/동일 후보 부재·소유27 종료/전체 보고서·source freeze/준비 원장을 대조한 뒤 기존 필수 CI를 한 번 실행한다. 실제 G2 내부 원인·사례·정리를 새 후보에서 회수하며 문서 변경만으로 CI를 재실행하지 않는다.09:09KST 감시 원만료를 유지한다. [기록](reviews/2026-11-06-r5-completion.md).


2026-11-09 R5-04 G2 닫힌 오류 보존 후보 단일 CI: **R5-04 DOING — G2 닫힌 오류 보존 후보5d7bea0의 필수 CI 진행 중.** source2를 RED→38PASS/기존35 AST·전체 역대조로 인수하고 정확한5d7bea0의 CI42524931558을21:23:03UTC 한 번 생성했다. 이전 e49의 공식13개 G1 이미지/원본4·ELF·정리 PASS를 보존한다. 새 후보의 실제 G2 원인·사례·정리는 전체 hosted 결과 회수 전 UNKNOWN이다. Production CLOSED/ENABLE=false·운영/복구·Owner OPEN. 현재 CI42524931558/exact5d7bea0ee9ac04c0697bd644e2deabdeac337b80의 metadata를 감시한다. 종료된 Policy→Workspace는 지정6d, PG는 지정74af가 실제 종료/대기0·모델·직전 전체 보고서와 보존 입력·알림을 확인한 뒤 새 private 경로에서 전체 회수한다. 유용한 전체 피드백과 의미 있는 통합 전 새 CI는 실행하지 않으며 문서 후속은5d7 후보 밖이다.09:09KST 감시 원만료를 유지한다. [실행](https://github.com/sihioov/Lagrange/actions/runs/42524931558). 이 후속 문서는5d7 실행 밖이며 문서 때문에 CI를 재실행하지 않는다.


2026-11-09 R5-04 Policy5d7 전체 인수: **R5-04 DOING — 5d7 Policy 전체 인수·실제 G2 결과 대기.** 현재 focused238·CI/cache66·QA40·Daily18과 전체 명명 결과934개가 PASS다. 소스82/동결25·전체 AST/보존 입력과 Root journal12의 정리·descriptors를 대조하고21:50:04UTC 작업자 실제 종료를 확인했다. Workspace·PG는 실행 중이며 새 후보의 실제 G1/G2·운영/복구·Owner는 별도 미완료다. Production CLOSED/ENABLE=false. 현재 CI42524931558/exact5d7bea0의 Workspace128866329958·PG128866329918 종료를 기다린다. 지정6d는 현재 Policy 전체 보고서/private2+보존8·새 입력8과 실제 종료/모델/알림을 확인한 뒤 Workspace 일반31/doc2/nativeRoot6·Cargo/QA 정리를 회수한다. PG는 지정74af가 전체 SQL/실제 G1/G2 진단·사례·정리를 회수한다. 새 전체 피드백과 의미 있는 소스 통합 전 새 CI는 실행하지 않으며09:09KST 감시 원만료를 유지한다. [기록](reviews/2026-11-06-r5-completion.md). 이 문서 후속은5d7 실행 밖이며 문서 때문에 CI를 재실행하지 않는다.


2026-11-09 R5-04 Workspace5d7 전체 인수: **R5-04 DOING — 5d7 Policy·Workspace 인수, 실제 G1/G2 결과 대기.** 현재 일반31/doc2/nativeRoot6 PASS와 실제 QA 제거·전체Cargo277을 source14/freeze25/652Rust115Python·보존 입력으로 대조했다. Policy934명명 결과도 PASS다. PG의 실제 공식13개 이미지/G2가 실행 중이며 운영/복구·Owner는 별도 미완료다. Production CLOSED/ENABLE=false. 현재 CI42524931558/exact5d7bea0의 PG128866329918 종료를 기다린다. 종료 후 지정74af의 실제 종료/대기0·모델·직전 전체 PG 보고서/private2+보존5·이전5/상위5·새 입력5·알림을 확인해 전체 SQL/현재 G1·G2 닫힌 진단·사례·정리를 회수한다. Workspace는 일반31/doc2/Root6·Cargo277/실제 QA 제거까지 전체 인수하고22:19:55UTC actualclosed했다. 새 유용한 전체 PG 피드백과 의미 있는 통합 전 새 CI는 실행하지 않으며09:09KST 감시 원만료를 유지한다. [기록](reviews/2026-11-06-r5-completion.md). 이 문서 후속은5d7 실행 밖이며 문서 때문에 CI를 재실행하지 않는다.


2026-11-09 R5-04 야간 미완료 인계: **R5-04 미완료 인계 — 야간 전체 결과 회수 완료, G1 D7 응답 기한 원인 미확인.** e49의 공식13개 이미지/원본4·ELF·소유 정리 PASS를 보존한다. 최신5d7 CI42524931558은 PG/required FAILURE이며 host paper-scheduler/D7/PRODUCE_BIN deadline755/caller960이다. SQL44/general·Policy934·Workspace31/doc2/Root6는 전체 인수했다. 현재 G2는 미실행·내부 binary/컴파일 원인·G1 정리는 UNKNOWN이다. 소유27 종료/대기0·전체42참조를 대조했고 운영/복구·Owner는 OPEN, Production CLOSED/ENABLE=false다. G1 D7 producer 응답 대기 분기만 재계획한다. host deadline을 binary 실행/컴파일 실패나 동일한 내부 원인으로 해석하지 않는다. 현재 증거로 고칠 source/input predicate가 확인되지 않았으므로 추측 수정·진단 전용 재검사·문서 전용 CI를 추가하지 않는다. 의미 있는 확인된 보정 뒤 cleanremote/이전 전체terminal/동일 후보 부재/source freeze/준비 원장·충분한 승인 범위 내 감시 시간을 확보해 기존 CI를 한 번 실행하고 전체 결과를 회수한다. 이번00:09UTC/09:09KST 원만료는 연장하지 않고 명시적 미완료 인계 뒤 감시를 종료한다. [전체 결과·재계획·인계](reviews/2026-11-06-r5-completion.md). 최신 CI는5d7 source 후보이며 이 문서 후속을 포함하지 않는다. 문서 변경만으로 CI를 재실행하지 않는다.


2026-11-09 R5-04 야간 감시 실제 종료: 미완료 인계 `e3739a5` commit/pushclean 뒤 전체42참조·비문서 소스97·보존 입력37 및 문서3개를 최종 대조하고08:12:49KST(11-08 23:12:49UTC) `b7f04d22` 삭제 ACK 성공을 회수했다. 삭제 후08:15:08KST 소유27명 actualclosed/대기0·실행 turn 없음과 전체 지문 불변을 재확인했다. 원 생성/원 만료/최대240회와 이전 감시 이력을 보존하며 자동 감시는 종료됐다. 최신5d7 CI의 host D7 응답 deadline·내부 원인 UNKNOWN/G2 NOT_RUN과 이전 e49 공식13개 성공을 구분한다. R5-04/05·FullP4/P5B·최종 같은 후보 CI+smoke·실제 pre3/post3·Owner는 미완료, Production CLOSED/ENABLE=false다. [최종 인계·삭제 확인](reviews/2026-11-06-r5-completion.md). 이 문서 후속은5d7 실행 밖이며 문서 때문에 CI를 재실행하지 않는다.


2026-11-09 R5-04 후속 재개: Owner의 “이어서 작업 진행햐” 지시로 D7 응답 대기 분기 분석을 재개했다. 기존5d7 CI와9개 job은 모두 terminal이며 전체42참조·비문서 소스97·보존 입력37 불변, 소유27 actualclosed/대기0를 다시 확인했다. 기존0399 Astra xhigh의 읽기 전용 소스 분석 뒤 확인된 결함만 보정하고 의미 있는 통합의 기존 hosted CI를 검증한다. 앞선 감시 삭제와 미완료 인계를 보존하며 Production CLOSED/ENABLE=false·운영/복구·Owner OPEN을 유지한다. [기록](reviews/2026-11-06-r5-completion.md).


2026-11-09 R5-04 D7 소스 분석 인수:128행 보고서/8762행 JSON·보존181/소스13/AST11/계보9를 직접 대조하고 실제 종료를 확인했다. 확정 원인/성능 보정은 없으며 다음 정식 빌드의 현재 요청·진행·시간·검증된 원본/정리 보존을 builder/test 두 파일에 한정 구현한다. 기존 공식13개→G2 실제 운영 결과가 인수 기준이고 source/mock/관찰 성공만으로 완료하지 않는다. 모든 예산/guard·Production CLOSED/ENABLE=false·운영/복구·Owner OPEN을 유지한다. [기록](reviews/2026-11-06-r5-completion.md).


2026-11-09 R5-04 현재 시도 진행 보존 인수: source2/worker50개 검사·원본42 AST를 회수하고 coordinator가 실제120초 reserve 포함 기한과 취소 신호 전파 두 접점을 사전 RED3사례→전체52PASS로 보정했다. 원래42+worker8 AST·전체 embedded 모듈 역대조·BASH/protocol/모든 validator/resource/cleanup/발행 경로·소스95/45참조/새8/이전8/문서3 보존과 archive 전 최종 검사를 확인했다. 과거 D7 원인/성능 해결·새 공식13개/G2 실제 결과는 미확인이고 정확한 새 후보의 기존 전체 CI를 한 번 준비한다. Production CLOSED/ENABLE=false·운영/복구·Owner OPEN을 유지한다. [기록](reviews/2026-11-06-r5-completion.md).


2026-11-09 R5-04 현재 시도 보존 후보 단일 CI:52개 검사/원래50 AST·전체 모듈 역대조를 인수한source2+docs3의e25098dae336ea395ec2499553493485992d1a9c로 CI42543979981을01:08:55UTC 한 번 생성했다. 이전39terminal·동일 후보 부재/cleanremote·소유27종료/전체49참조·freeze25/준비 attempt0→1과 첫 exacthead/run 회수를 확인했다. format SUCCESS/R4false SKIP이며 실제 공식13개→G2/현재 진행·원본·정리는 미회수다. 지정6d Policy→Workspace·74af PG 전체 감사를 종료 후 새 private 입력/경로와 알림으로 회수한다. Production CLOSED/ENABLE=false·운영/복구·Owner OPEN. [실행](https://github.com/sihioov/Lagrange/actions/runs/42543979981). 이 후속 문서는 e250 실행 밖이며 문서 때문에 CI를 재실행하지 않는다.


2026-11-09 R5-04 Policye250 전체 인수: **R5-04 DOING — e25098d Policy 전체 감사 인수, PG·Workspace 실행 중.** 명명944개 PASS(focused248·CI59/cache7·QA40·Daily18)와 Root journal12 cleanup PASS/descriptors CLOSED를 소스82/freeze25·전체 AST·보존 입력에 대조했다. 공식13개 이미지/G2 현재 결과는 미회수이며 과거 D7 원인은 UNKNOWN이다. Production CLOSED/ENABLE=false·운영/복구·Owner OPEN. 현재 CI42543979981/exacte25098d의 PG128924893877·Workspace128924893994 실제 종료를 metadata로 확인한다. Policy 전체 인수·actualclosed 뒤 지정6d Workspace, 지정74af PG가 fresh 모델/종료·직전 전체 보고서·보존 입력·새 private 경로/알림을 확인해 전체 회수한다. 현재 bin·진행/시간·원본/정리·공식13개→G2를 대조하며 문서 전용 CI는 실행하지 않는다. 원감시 만료17:00:53KST를 유지한다. [기록](reviews/2026-11-06-r5-completion.md). 이 문서 후속은 e250 실행 밖이며 문서 때문에 CI를 재실행하지 않는다.


2026-11-09 R5-04 Workspacee250 전체 인수: **R5-04 DOING — e25098d Policy·Workspace 전체 인수, PG 실행 중.** Policy944명명 PASS와 Workspace 일반31/doc2/실제Root6 PASS(error NONE/cleanup PASS), Cargo277·실제 QA 제거를 전체 보고서·소스/입력에 대조했다. 섞인 개별 판정1건·정적 이름 연결1287건은 UNKNOWN으로 보존한다. 현재 공식13개 이미지/G2는 미회수, 과거 D7 원인은 UNKNOWN이다. Production CLOSED/ENABLE=false·운영/복구·Owner OPEN. 기존 CI42543979981/exacte25098d의 PG128924893877 실제 종료를 metadata로 확인한다. 지정74af Sol medium이 fresh 모델/actualclosed·대기0/직전 전체 PG 보고서 private2+보존5·체인/새5·소스48/freeze25/현재 문서 바인딩·알림을 확인해 전체 SQL/G1/G2·현재 bin/진행/시간·원본/정리를 회수한다. 새 유용한 전체 피드백·의미 있는 통합 전 새 CI나 문서 전용 재CI는 실행하지 않는다. 원감시 만료17:00:53KST를 유지한다. [기록](reviews/2026-11-06-r5-completion.md). 이 문서 후속은 e250 실행 밖이며 문서 때문에 CI를 재실행하지 않는다.


2026-11-09 R5-04 PGe250 전체 인수: **R5-04 DOING — e25098d 전체 결과 인수, G1 빌드·입력 분기 재계획.** CI42543979981은 PG128924893877/required128949288479 FAILURE다. 현재 G1은 D4 owner-equity-v2-runner/bin1/call69의 HOST 응답 deadline이고 마지막 요청 시작 때41.56초가 남았다. SQL44/general·Policy944·Workspace31/doc2/Root6 PASS를 전체 인수했으며 G2는 미실행이다. 컴파일/내부 원인·부분 이미지/원본·G1 정리는 UNKNOWN, Production CLOSED/ENABLE=false·운영/복구·Owner OPEN. 현재69개 호출·17개 producer의 HOST 시간 기록으로 G1 빌드/입력 재사용 분기만 재계획한다. 기존0399 Astra xhigh의 한정 소스 분석으로 중복 입력·의존성 재사용을 저해하는 확인된 소스 조건과 의미 있는 개선안을 찾는다. HOST 시간을 컴파일/캐시 원인으로 단정하지 않고, 관찰만 늘리는 보강·추측 수정·동일 후보 재실행을 추가하지 않는다. 기존90분/120초reserve/모든13개·원본/strictG2/required를 유지하며 전체 피드백·의미 있는 통합 뒤에만 새 CI를 준비한다. 원감시 만료17:00:53KST를 유지한다. [기록](reviews/2026-11-06-r5-completion.md). 이 문서 후속은 e250 실행 밖이며 문서 때문에 CI를 재실행하지 않는다.

2026-11-09 R5-04 G1 재계획 인수: **R5-04 DOING — G1 재계획 NONE 인수, 독립 P4 FENCED 연결 구현.** e250 CI42543979981 PG/required FAILURE·G2 미실행을 보존한다. 현재 소스로 안전하고 의미 있는 빌드 입력 축소를 확정하지 못했으며 실제 guard/Cargo fingerprint·timing 원본이 없다. SQL44/general·Policy944·Workspace31/doc2/Root6 PASS는 각각 인수했다. Production CLOSED/ENABLE=false·FullP4/P5B·Owner OPEN. 기존 채택 계약 안에서, 정산된 BEGIN 호출의 고정 원본 dispatch와 별도 exact readback COMMITTED·현재 DRAINING/fence를 대조한 뒤에만 FENCED 원본 stage와 epoch-floor를 기록하는 P4 연결을 한정 구현한다. writer 종료·DrainedHandle/OFF/복원 권위를 만들지 않는다. G1 소스 분석·telemetry 전용 CI·동일 후보 맹목 재실행은 추가하지 않는다. 기존90분/120초reserve/13개/strictG2/required와 원감시 만료17:00:53KST를 유지한다. full156/33159JSON·356메타데이터(중복 포함)·69 HOST/17producer·17멤버/8clean·14AST 및 최종 입력 대조 뒤0399 actualclosed03:36:59UTC를 확인했다. [기록](reviews/2026-11-06-r5-completion.md). 문서 후속은 e250 CI 밖이며 문서 때문에 재실행하지 않는다.

2026-11-09 R5-04 P4 FENCED 연결 인수: **R5-04 DOING — BEGIN→FENCED 기능 소스 인수, 새 후보 hosted 검증 준비.** 별도 exact readback의 COMMITTED/현재 DRAINING 확인 뒤에만 원본 결과·FENCED stage·floor를 기록한다. Operations43·G2 합성38 통과, 실제13/G2·전체 drain/P4/P5B·Owner는 미검증이다. e250 PG/required FAILURE와 G1 내부 원본 공백을 보존하며 Production CLOSED/ENABLE=false다. 기능 소스3+문서3를 함께 통합한 새 후보에 대해 cleanremote/기존 전체 terminal/동일후보 부재/전체59참조 회수/sourcefreeze25/준비 원장을 확인한 뒤 기존 필수 CI를 한 번 실행한다. G1 원인·성능 수정으로 주장하지 않으며 G1→실제13→strictG2 경로와90분/120초reserve/Cargo2Compose1/required를 유지한다. 현재 후보의 전체 결과를 회수한 뒤에만 다음 분기를 정한다. 원감시 만료17:00:53KST는 그대로다. 작업자 FULL32행/1행JSON125411bytes·원본3파일 BYTES 보존·176입력+snapshot/private2·current99/oldAST93+44+3를 대조했다. 원본 파일 교체4회귀 RED→43PASS, observer 호환 보정 뒤 G2합성38PASS이며04:39:42UTC actualclosed/대기0다. [기록](reviews/2026-11-06-r5-completion.md).

2026-11-09 P4 FENCED 후보 CI: **R5-04 DOING — P4 FENCED 기능 통합 후보 e2d9892, CI42563316068 실행 중.** Source3 인수와 Operations43/G2 합성38 통과 뒤 기존 CI를 한 번 요청했고 exact SHA를 회수했다. 실제13/G2 결과는 미회수이며 G1 원인·성능 개선을 주장하지 않는다. e250 PG/required 실패와 G1 내부 원본 공백·FullP4/P5B/Owner OPEN, Production CLOSED/ENABLE=false를 보존한다. 현재 CI의 메타데이터만 확인하고, terminal Policy128984296042→Workspace128984295901 전체 로그는 기존6d 작업자, terminal PG128984296058은 기존74af 작업자 격리 문맥에서 회수한다. 각 재사용은 이전 FULL 보고서/보존 입력·현재 source/별도 held docs·fresh models/profiles/actualclosed/대기0를 확인한 뒤 notify로 시작한다. 재dispatch·문서만의 CI 재실행은 하지 않는다. 실제13→strictG2/90분/120초reserve/모든 required와 원감시17:00:53KST는 유지한다. 단일 dispatch/exit0, 첫조회0→두번째 독립 exact1 회수와 빈결과 원인UNKNOWN을 보존한다. [실행](https://github.com/sihioov/Lagrange/actions/runs/42563316068). 문서 후속은 e2d9892 CI 밖이며 문서 때문에 재실행하지 않는다.


2026-11-09 R5-04 e2d Policy 전체 인수·원본 FD 보정(이 변경 커밋): FULL254행/119398행 JSON·source82/freeze25/47파일2269AST/75heredoc261+builder80·명명772/전체 예상956·FULL61/current99/입력과 archive 직전 마지막 지문을 대조했다. 05:15:40UTC 작업자 actualclosed/대기0를 확인했다. Policy771PASS/1FAIL, focused259PASS/1FAIL이며 실패는 test_begin_fence_retains_original_invocation_result_identity의 예상 예외 미발생이다. Root12·QA40·Daily18 SKIPPED, 실제 inode값/재사용 원인은 UNKNOWN이다. 별도 RED로 호출 close가 원본 FD를 닫는 소스 공백을 확인하고 컨텍스트에 원본 FD를 이전해 FENCED·같은 호출 재실행 동안 보유하도록 고쳤다. Operations45/G2 합성38 PASS·기존4개 음성 검사와 공유 helper AST 보존·컨텍스트 close 정리를 확인했다. 이 보정은 실행 중 e2d CI 밖이며 hosted 재검증은 미완료다. Workspace FAILURE 내부 원인·PG 결과는 미회수, Python 새 로그 질문은 대기다. G1 원인/성능 해결과 실제13/G2/fullP4/P5B/Owner 인수를 주장하지 않으며 Production CLOSED/ENABLE=false를 유지한다.

현재 다음 작업: terminal Workspace128984295901의 전체 로그를 기존6d 격리 문맥에서 회수하고, PG128984296058은 실제 terminal 뒤 기존74af가 회수한다. 소스 보정 후보와 실행 중 e2d 후보의 Git bytes·현재 held 소스/문서를 따로 바인딩하며 이전 FULL 보고서·입력·actualclosed/대기0·fresh models/profiles·notify를 확인한다. 새 Python128984295937 로그는 기존 허용 범위 밖이므로 질문의 답변 전 읽지 않는다. 전체 유용한 피드백·의미 있는 통합/cleanremote/동일 후보 부재/기존 전체 terminal/동결·준비 원장 전 새 CI는 없다. 90분/120초reserve/모든13개/strictG2/required와 원감시17:00:53KST를 유지한다. [기록](reviews/2026-11-06-r5-completion.md).


2026-11-09 R5-04 Workspacee2d 전체 실패 인수: CI42563316068/head e2d9892의 일반31·doctest2는 PASS, Cargo277 요약에는 실패가 없다. step22 GIT_IDENTITY_FAILED/exit1은 HEAD 조회 또는 status 호출의 RunnerError/비영 반환 래핑이며 어느 호출·세부 원인인지는 UNKNOWN이다. native compile/ELF/Root 진입 전이므로 native Root6은 NOT_RUN·Root cleanup 미도달이며 QA 소유 컨테이너·네트워크 제거는 확인했다. 전체461행/667210행 JSON·source774/freeze25/Rust652+742파일19748범위/Python134/embedded3·FULL63/current99/문서/입력과 마지막 지문을 대조하고05:48:49.951UTC actualclosed했다. 명명4419PASS/91IGNORED/1split UNKNOWN·정적 namespace517건 한계를 보존한다. 소유27 actualclosed/대기0, PG 실행 중이다. d2f113f FD 보정의 로컬45/합성38은 별도 후보 증거이며 Git 실패의 원인·수정으로 전이하지 않는다. source·guard·timeout/output 변경이나 진단 전용 CI를 추가하지 않고 terminal PG 전체 회수를 계속한다. Python 새 로그 질문은 대기이며 FullP4/P5B/Owner·운영 전환은 미완료, Production CLOSED/ENABLE=false다.

현재 다음 작업: PG128984296058의 실제 terminal 뒤 기존74af 격리 문맥에서 전체 SQL/G1/G2·현재13개/원본/정리 결과를 회수한다. 이전 FULL PG 보고서+원본5/현재 FULL63/target source49·freeze25/새 held 소스·문서 바인딩/actualclosed·대기0/fresh models·profiles/notify를 확인한다. Git 실패는 HEAD 조회 또는 status의 닫힌 래핑 결과뿐이며 구체 원인 증거 전 guard·timeout·output 한도를 바꾸지 않는다. Python128984295937 로그는 한 번 질문한 범위 답변 전 읽지 않는다. 전체 유용한 피드백·의미 있는 통합/기존 terminal/cleanremote/동일 후보 부재/동결·준비 전 새 CI는 없다. 원감시17:00:53KST와 기존 모든 검증 기준을 유지한다. [기록](reviews/2026-11-06-r5-completion.md).


## 2026-11-09 — R5-04 e2d PG·허용 Python 전체 결과 인수

2026-11-09 R5-04 e2d PG·허용 Python 전체 인수: 대상 e2d98924c9044e0ea95018ac067bef0cf16552b9/CI42563316068는 전체 FAILURE다. PG SQL44/general APPROVED·G1 canonical13/원본4 artifact.json+COMPLETE/ELF validator와 G1 소유 정리는 PASS이며 raw 원본을 별도 fetch한 증거는 아니다. G2는 STOP/FIXTURE_BACKEND_DISPOSAL_UNPROVEN(caller1022), observer 세부 검사·앞선 STOP 본문·G2 정리는 UNKNOWN/UNPROVEN이고 뒤9개는 소스 순서상 미도달이다. 새 Python128984295937은 Owner의 명시 허용 후 기존6d 격리 문맥에서 전체 회수했다. 실제1FAIL/1137PASS/10SKIP/15warnings, Policy와 같은 원본 결과 신원 helper1359의 예상 예외 미발생이며 inode 수치/재사용 원인은 UNKNOWN이다. backup-policy/cache-save SKIPPED와 개별 PASS/SKIP 이름 미출력을 보존한다. FULL225/40663 및267/104358, PG source53/100units1224AST/217보존+6GitHistory와 Python source156/4472AST/75embedded/234보존을 직접 대조했고 LAST 뒤 actualclosed PG06:41:13.919/Python06:55:56.912UTC·소유27종료/대기0/FULL67을 확인했다. d2f113f의 원본 FD 수명 보정은 로컬45/합성38만 통과한 별도 후보이며 G2/Git 원인 수정으로 전이하지 않는다. 정상 동결·원격·동일후보 부재·전체 terminal·준비 조건 뒤 한 번의 기존 통합 CI를 준비한다. FullP4/P5B/final samecandidateCI+smoke/실제pre3post3/Owner OPEN·Production CLOSED/ENABLE=false와 원감시17:00:53KST를 유지한다. [기록](reviews/2026-11-06-r5-completion.md).

현재 다음 작업: 원본 FD 보정 d2f113f를 포함한 의미 있는 후보로 기존 CI 한 번을 준비한다. e2d Policy·Workspace·PG·명시 허용 Python의 전체 피드백/FULL67·소스/입력·actualclosed 인수를 마쳤다. 문서 갱신 뒤 sourcefreeze/cleanremote/동일 후보 실행 부재/이전 전체 terminal/준비 원장을 확인한다. G2 disposal의 세부 predicate·앞선 STOP 본문과 Workspace Git 내부 원인은 UNKNOWN이므로 추측 수정·guard/timeout/output 완화·진단 전용 CI는 없다. 원감시17:00:53KST를 연장하지 않으며 완료되지 않으면 기한 전 책임과 남은 검증을 명시 인계한다. [세부](reviews/2026-11-06-r5-completion.md).


2026-11-09 R5-04 후속: 2026-11-09 R5-04 FD 수명 보정 후보 단일 CI: 대상7447bd24c4f6e9430dc4cb990a494cb8f72ed7ee는 이전 e2d 이후 d2f113f 기능 소스2와 결과 기록 문서3을 포함한다. FULL67/전체 유용한 실패 피드백·Operations45/G2 합성38/소유27actualclosed·대기0/이전41CI terminal/동일 후보 부재/cleanremote/동결25·준비 attempt0→1 뒤06:59:49UTC CI42576473036을 한 번 생성했다. gh exit0·첫 조회0건/두 번째 독립 SHA 조회1건을 보존했으며 초기 빈 결과 원인은 UNKNOWN·API 지연으로 단정하지 않는다. 새 실제13/G2·hosted는 미회수이고 G2/Git 내부 원인 수정이나 성능 인수가 아니다. 모든 required/PG90분 absolute·setupSQLcache 포함/120초 reserve·G1→G2/all13/Cargo2Compose1/privatebuilder/strictG2/cache_epoch wp3-20261013/R4false를 보존했다. 이 후속 문서는7447 CI 밖이며 재실행하지 않는다. 원감시17:00:53KST/max240는 연장하지 않고 미완료 시 기한 전 명시 인계한다. [실행](https://github.com/sihioov/Lagrange/actions/runs/42576473036).

현재 다음 작업: CI42576473036/exact7447bd2는 metadata만 관측한다. terminal Policy129025229283→Workspace129025229049는 기존6d, PG129025229272는 기존74af가 FULL 보고서·원본 입력/새 sourcefreeze25·현재 held 문서·fresh models/profiles/actualclosed·대기0·notify 조건 뒤 각각 격리 회수한다. 새 Python129025229393은 이번에 허용된 정확한 e2d Python128984295937과 다른 job이며 현재 로그 허용 범위를 자동 확대하지 않는다. 유용한 실행은 취소하지 않고 재dispatch·문서 전용 CI는 없다. 원감시17:00:53KST 전에 끝나지 않으면 책임과 미회수 결과를 명시 인계하며 연장하지 않는다. [세부](reviews/2026-11-06-r5-completion.md).


## 2026-11-09 — Policy7447 전체 PASS 인수

2026-11-09 R5-04 Policy7447 전체 인수: CI42576473036/head7447bd24c4f6e9430dc4cb990a494cb8f72ed7ee의 명명958개는 source expected와 전단사로 모두 PASS이며 실패·누락·중복·SKIP이 없다. Focused262(Operations45/G1합성52/G2합성38 등)/CI59+cache7/QA40/Daily18 PASS, 실제 Root journal12의 ALL_CASES_PASS/cleanup PASS/descriptors CLOSED를 확인했다. 현재 이전 실패 원본 결과 신원 검사와 새 FD 이전/컨텍스트 close 검사2건도 PASS다. 과거 실제 inode 재사용 원인은 여전히 UNKNOWN이며 genuine BEGIN/COMMIT/G1/G2/Workspace Root6/fullP4/P5B 인수로 전이하지 않는다. FULL273행/194935행 JSON·source100/freeze25/49regular2379AST/82embedded291node/215보존·FULL69/current99/heldd754문서3을 직접 대조하고 LAST assertion 뒤07:37:59.040UTC actualclosed/소유27종료·대기0를 확인했다. 숫자 합계1003은 명명958+별도 익명23+22이며 Root12는 별도 영수증이다. WHOLEFLOW:FAIL은 명명 PASS 음성 테스트의 예상 출력이다. Workspace·PG는 실행 중, 전체CI/최종같은후보smoke·운영/Owner 미완료·Production CLOSED/ENABLE=false다. 원감시17:00:53KST/max240는 연장하지 않으며 미완료는 기한 전 명시 인계한다. [기록](reviews/2026-11-06-r5-completion.md).

현재 다음 작업: 현재 CI42576473036/exact7447의 Workspace129025229049·PG129025229272는 metadata만 관측한다. 실제 terminal 뒤 기존6d Workspace·74af PG의 전체 격리 회수와 sourcefreeze/current held 문서·FULL69·원본 입력/fresh 모델·프로필/actualclosed·대기0/notify가 필요하다. 원감시17:00:53KST 전 전체 감사와 coordinator 인수가 끝날 수 있을 때만 착수하며, 기한을 넘는 미회수 결과·FullP4/P5B/final samecandidateCI+smoke/실제pre3post3/Owner는 책임과 함께 명시 인계한다(가급적16:50KST). 유용한 CI 취소·감시 연장/재설정·재dispatch·문서 전용 CI·guard 완화는 없다. 새 Python129025229393 로그는 별도 허용 없이 읽지 않는다. [세부](reviews/2026-11-06-r5-completion.md).


## 2026-11-09 — R5-04 원감시 범위 미완료 인계

2026-11-09 R5-04 원감시 범위 미완료 인계(이 기록 커밋): Policy7447 전체958/Root12/FD 경계 PASS와 소유27 actualclosed·대기0/FULL69/current99·held문서/remoteexact/sourcefreeze를 재대조했다. Workspace129025229049 SUCCESS는 metadata만 회수했고 전체 로그·Root6/Cargo/정리 세부 감사는 남았다. PG129025229272/CI42576473036은 실행 중이며 새 SQL/G1/G2/원본/ELF/정리·required/같은 후보 smoke/fullP4/P5B/실제pre3post3/Owner는 미회수 또는 미완료다. 이전 Workspace 전체 감사23~25분+coordinator 인수 시간이 원8시간 감시의 남은 시간보다 길어 새 감사를 시작하지 않았다. 명시 미완료 인계와 소유27종료/전체보고서·소스 입력의 마지막 assertion 뒤07:45:43UTC 기존 heartbeat059f898b delete_heartbeat success ACK를 회수했다. 원08:00:53UTC/max240를 연장·재설정·대체하지 않았고 이전b7 삭제/인계는 불변이다. 실행 중인 유용CI는 취소하지 않았고 새worker/CI/모드/권한 확대도 없다. 다음 재개는 같은6d Workspace→74af terminalPG 회수와 현재최종문서/FULL69 재바인딩부터다. Production CLOSED/ENABLE=false·운영복구/Owner OPEN을 보존한다. [인계](../target/r5-completion-20261106/coordinator/resume-20261109-day-final-handoff.json) · [상세](reviews/2026-11-06-r5-completion.md).

다음 명시적 재개: 다음 명시적 재개에서 같은 후보7447의 현재 CI 상태부터 조회한다. 기존6d가 terminal Workspace129025229049 전체 로그를, 기존74af가 PG129025229272 실제 terminal 뒤 전체 SQL/G1/G2·원본/ELF/정리를 격리 회수한다. FULL69·현재 소스99/최종 문서3·동결25/이전 FULL private2+원본 입력/fresh 모델·프로필/actualclosed·대기0/notify를 바인딩한다. 기존 PG 준비 입력의 heldd754/FULL67·문서는 역사값이므로 최종 인계 HEAD/FULL69에 재바인딩해야 한다. 원감시 재개/갱신·새 감시 자동 생성·동일 후보 재dispatch·유용 CI 취소는 없다. 새 Python129025229393 로그는 별도 허용 없이 읽지 않는다. [세부](reviews/2026-11-06-r5-completion.md).

## 2026-11-09 R5-04 목표 재개·7447 전체 결과 인수

2026-11-09 R5-04 목표 재개·7447 전체 인수: 같은 소유6d/74af를 재사용해 Workspace FULL455행/694500행 JSON과 PG FULL233행/38454행 JSON을 회수했다. Workspace 일반31/doc2/현재 Root6 PASS(error NONE·cleanup PASS), Cargo277/명명4419PASS·91IGNORED·split1UNKNOWN과 namespace517·cache warm/독립 정리 한계를 보존했다. PG SQL44/general APPROVED는 PASS이며 G1 D2/recommendation-runner/bin1/call40 HELPER deadline935/caller1218·80진행/40호출을 확인했다. 실제 child/compiler/부분 원본/정리 UNKNOWN·G2 NOT_RUN, 이전 e2d disposal 실패와 별개다. source774/freeze25/Rust19748/Python134와 PG source53/100units1227AST/236보존+9GitHistory·FULL73/current99/held문서를 직접 대조하고 LAST 뒤 Workspace08:51:07.399/PG08:53:19.204UTC actualclosed·소유27종료/대기0를 확인했다. 원감시059 삭제/기한은 불변이고 새 감시는 만들지 않았다. CI 아티팩트 metadata 목록은 비어 있어 별도 producer 원본은 회수하지 못했다. G1 추측/진단 전용 재실행 없이 독립 P4의 실제 writer/backend stop proof와 STOPPED/DrainedHandle 구현을 계속한다. FullP4/P5B/최종 같은 후보 CI+smoke/G4·운영/Owner OPEN·Production CLOSED/ENABLE=false다. [상세](reviews/2026-11-06-r5-completion.md).

## 2026-11-09 R5-04 P4 stop/handle·P5 파일 코덱 소스 인수

2026-11-09 R5-04 P4 stop/handle·P5 파일 코덱 소스 인수(이 변경 커밋): 같은 소유0399 Astra/xhigh와 cbb8 Luna/max의 전체 보고서를 회수했다. P4 Operations69/fixture41/Action7 PASS·Journal29 PASS/기존 ACL skip1, 기존 Operations45와 G2 38 보호 본문·341→448 AST 및 보존184를 직접 대조했다. P5는 고정20클래스/별도 magic·기존4형식 golden을 유지하며 코덱10 PASS다. Coordinator가 Root 기대값/확장 ACL·엄격 정리/bytecode와 일반 pytest 수집 경계를 보정했고, Root6은 별도 self-test에서 기존 필수 Root 단계로 등록했다. 실제 Root6/신규 G2·전체 P4/P5B는 아직 미검증이다. 각 LAST assertion 뒤 actualclosed·소유27종료/대기0/FULL77을 확인했다. 다음은 의미 있는 이 소스 후보의 기존 필수 hosted 검증과 native RECONCILE/OFF/recovery·동일 snapshot 암호화 PG/files 격리 복원 통합이다. 이전7447 G1 내부/정리 UNKNOWN·G2 NOT_RUN과 원감시 삭제는 불변이다. 최종 같은 후보 CI+smoke/도표·G4/실제 pre3/운영과 R5-05 post3·Owner는 OPEN, Production CLOSED/ENABLE=false다. [상세](reviews/2026-11-06-r5-completion.md).

## 2026-11-09 R5-04 native R/OFF·Policy484 인수와 P5 미완료

후보484d62d/CI42599543795의 Policy 명명1001 PASS, journal Root12·codec Root6/pure10을 전체 보고서와 source119/2594AST/82embedded로 인수했다. 전체CI는 PG/required FAILURE이며 원인은 terminal PG 전체 감사 대기다. 현재 새 native RECONCILE/OFF 소스9는 원본 chain·독립 readback·e/f/z를 소비하며 기존61/신규10 테스트를 보존·작성했지만 Rust/Root/PG 실행은 NOT_RUN이다. Root source pin9adfe7d9는 이 소스에 맞춘 통합 변경이며 실행 성공을 뜻하지 않는다.

P5는 두 번째 미완료 체크포인트까지 회수했다. pure41 PASS/AST160, 실제 Root13은 NOT_RUN이며 describe는 source_files 성공을 반환하지 않는다. Raw/Daily/V2 연결의 부분 구현, 실제20클래스 원본 선택, 남은29테이블 의존성과 암호화 격리 복원을 구분한다. 새 pure41/Root13을 기존 필수 단계에 명시 등록했고 실제 실행은 후속 증거가 필요하다. 0399/일반 P5/Policy는 각 direct LAST 뒤11:26:27/11:37:52/11:43:32UTC actualclosed·FULL85/소유27종료·대기0를 확인했다. 현재74af PG·6d Workspace 감사는 후보 Git484만 읽으며 후속 구현 파일을 고정하지 않는다.

다음은 P4 DrainedHandle 아래 native RECONCILE/OFF 실제 소비, P5 고정 계약의 모든 중첩 원본/pin·DB 관계와 같은 snapshot 복원 검증이다. 전체 실패 피드백 전 추측 수정/새 CI는 하지 않는다. 최종 같은 후보 CI+smoke/도표/G4 실제pre3·운영과 별도R5-05 post3·Owner는 OPEN이다. Production CLOSED/ENABLE=false, current-switch/maintenance/recovery CLOSED, provider/account/order/live FORBIDDEN, R2/R3/unrelated backup DEFERRED와 원감시 삭제는 유지한다. [상세](reviews/2026-11-06-r5-completion.md).

## R5-04 — P4 host OFF·P5 calendar·CI484 전체 회수·G3 소스

2026-11-09 P4 commit_off·P5 calendar·CI484 전체 회수/G3 소스 체크포인트(이 변경 커밋): 기존 소유0399의 실제 DrainedHandle 아래 RECONCILE→독립 COMMITTED readback→RECONCILED→OFF_COMMITTED/floor를 인수했다. 전체172명명은171 PASS/기존 ACL skip1이며 recursive AST448→504·원본 테스트 보존·소스6/입력3/보존196을 대조하고 direct LAST 뒤13:16:10.213UTC actualclosed했다. AFTER_READS 중간 보존 관측 누락과 늦은 로컬 시각 표본을 명시했으며 실제 시작12:16:24.544의 원기한은 연장하지 않았다. 실제 native compile/Root/Docker/PG는 이 후보에서 NOT_RUN이다. P5 calendar 원본에서 descriptor를 재계산하는 단위는 pure55 PASS/Root14 NOT_RUN·AST160→181로 인수했고, SQL0060의 latest unfinished poll 완료필드4개 NULL 규칙을 coordinator가 RED5→기존 CI모듈56 PASS/AST183으로 보정했다. 전역 describe 성공은 계속 REFERENCES_CLOSURE_INCOMPLETE이며 poll 역사 원본 연결은 같은 d8c의 별도 제한 범위에서 진행 중이다. CI42599543795/484d62d의 Workspace 일반31/doc2/native Root6·정리 PASS와 PG SQL44/general APPROVED/G1 실제13이미지·원본4/ELF PASS를 전체 회수했다. G2 STOP은 FIXTURE_BACKEND_DISPOSAL_UNPROVEN/caller1135이며 내부 판정과 가려졌을 수 있는 원래 STOP 오류는 UNKNOWN, 나머지9는 미도달이다. 현재 fixture는 primary 오류를 보존하고 실제 backend-alive만 재관측하지만 과거 원인 수정으로 단정하지 않는다. 기존396의 고정Git924 도표2는283 edges/160 aliases/631+5 citations·source220/보존97을 대조하고13:19:00.749UTC actualclosed/FULL95로 회수했다. 실제 PNG/최종 후보 근거 재바인딩은 미실행이다. 최종 같은 후보 CI+smoke/전체 P4/P5B 암호화 격리 복원/ENABLE·RESTORE_OFF·RECOVER/G4 실제pre3·운영/별도R5-05·Owner OPEN, Production CLOSED/ENABLE=false다.

현재 소스 기준은 로컬924bfa7 및 이 변경의 미커밋 P4/P5 보정이다. 과거484의 실제 성공을 현재 native9 실행으로 전이하지 않는다. P5 진행 작업자의 원 soft13:32:02.748216/hard13:47:02.748216UTC는 불변이며 추가 모니터를 만들지 않았다.

## P5 poll 인수와 P4/native 기능 통합 후보 — 2026-11-09

2026-11-09 P5 poll 단위 인수·P4/native 통합 검증 후보(이 변경 커밋): 기존 d8c의 실제 미커밋 기준183→231 recursive AST·전체 보고서231행·소스3/입력/보존206을 대조했다. 기존 CI 모듈 경로에서80 PASS/실패·skip0을 독립 확인했고 Root16은 NOT_RUN이다. 기존56 pure 중 허용된 ADMITTER→ADMISSION 한 상수 보정 외 본문과 기존 Root14 본문을 보존했다. direct LAST 뒤13:33:44.339UTC actualclosed·소유27종료/대기0/FULL97을 확인해 모든 소스 보존 hold를 해제했다. 교체된 batch.json 원본이 없으면 계속 실패한다. 다만 실제 Raw writer는 storage.rs의 persist_noclobber로 교체를 거부하므로 이 음성 사례만으로 정상 수집기 보존 결함을 단정하거나 새 Raw 저장 형식을 만들지 않는다. 전역 describe 성공·나머지 Daily/Curated/Paper 원본 선택과 전체 암호화 격리 복원은 여전히 미완료다. P4 소스6·native9·P5 calendar/poll을 묶어 기존 필수 G1→G2를 실행할 후보를 준비했다. 도표2는 현재 후보 근거로23개 위치와 guarded R/OFF 소비 사실을 재바인딩했고283 edges/160 aliases/635 formal citations의 실제 파일·범위를 대조했다. 기존 Web job에 고정 PlantUML 이미지·network none·768MiB/1CPU·실제 소유 ID 정리 확인 뒤 PNG2/안전 영수증만 업로드하는 로컬 렌더러를 추가했다. 기존 CI 원문 전체와 required/PG90분 등 모든 단계는 보존했다. 렌더러·새 native/Root16/G2 실제 실행은 아직 NOT_RUN이며 현재 PNG는 과거본이다. 이는 기능 통합 중간 후보이며 최종 도표/PNG 같은 변경·최종 같은 후보 CI+smoke/G4 실제pre3·운영/Owner 인수가 아니다. Production CLOSED/ENABLE=false, RESTORE_OFF/RECOVER/ENABLE·current-switch 복구 CLOSED를 유지한다.

## CI7d 실행·실제 PNG 잘림 회수와 renderer 보정 — 2026-11-09

2026-11-09 CI7d 실제 실행·PNG 잘림 확인(후속 변경): 기능 통합7d60851을 원격에 푸시하고 주요 소스112 Git바이트·소유27종료/대기0/FULL97·이전9작업 terminal·동일후보0·준비 원장 뒤 CI42627525021 attempt1을13:40:23UTC 단회 dispatch했다. 현재 Format129195042258/Clippy129195042729/Python129195042509/Policy129195042614는 FAILURE metadata이고 Workspace/PG는 진행 중이다. 같은 후보 Web129195042439는 SUCCESS다. 실제 도표 artifact13679168487 ZIP798443bytes/SHAe2012c77f25cdffdbdee0229805520d175945095b8dbd74c6345937ae35243ba를 회수해 source2 SHA·PNG CRC/IHDR·실제 renderer image/container ID·정리·768MiB/1CPU/network none을 대조했다. 하지만 PNG가 둘 다4096폭이고 시각상 오른쪽이 잘려 있어 완성 도표로 인수하거나 저장 PNG를 교체하지 않았다. 기존 puml의16K 설정을 새 renderer가 누락한 것이며 JVM/env PLANTUML_LIMIT_SIZE=16384와 상한에 걸린 PNG 거부를 추가했다. 기존512MiB heap/768MiB memory/1CPU/240초/모든 필수 CI·PG90분은 유지했고 수정 renderer 실제 실행은 아직 NOT_RUN이다. 재실행은 전체 유용 피드백과 native/Python 기능 보정·새 동결 뒤에만 하며 도표만을 위한 CI는 만들지 않는다. 기존0399 Astra/xhigh는 Format+Clippy 전체 로그와 native9 확인된 결함만 수정하고, 기존396 Sol/high는 고정Git7d의 남은 P5 연결을 읽기 전용으로 대조한다. 기존6d Sol/medium은 Policy 전체만 회수하며 Python 로그는 원장 NOT_AUTHORIZED/이전128984 허용 범위 밖이라 별도 답변 전에는 읽지 않는다. Production CLOSED/ENABLE=false, 전체 R5-04/P5B·최종CI+smoke/미잘림PNG/G4실제pre3·운영/Owner는 미완료다.

PlantUML의 기본4096 제한과 PLANTUML_LIMIT_SIZE 설정은 [공식 FAQ](https://plantuml.com/faq)를 대조했다. 과거 PNG11107×1733/16000×2174와 현재의4096×1773/4096×1603을 구분하며, 수정 후 전체 렌더링·PNG 회수와 최종 같은 후보 인수는 별도다.

## CI7d native 보정·P5 구현 연결 인수 — 2026-11-09

2026-11-09 CI7d native 보정·P5 실행 패키지 인수(후속 변경): Format129195042258/Clippy129195042729 전체 로그에서 실제 포맷129 hunks와 collapsible_if 두 곳을 확인했다. native8개를 보정하고 전체9개/고정Git115/1210 lexical 전후 정의·기존71 테스트/상수·assertion/보존108을 직접 대조했다. opaque literal aggregate의 인코딩은 미확인이지만 각 literal 원문·개별 hash·전후 순서와 각 assertion/body hash는 독립 검증했다. direct LAST 뒤14:11:04.350UTC actualclosed/FULL99이며 Root source pin을 실제 protected.rs31e758dc로 갱신했다. 수정본 Rust/fmt/Clippy/native/Root/PG 실행은 아직 NOT_RUN이다. 도표 native 근거 좌표만 재바인딩했고 guarded 호출·edge/alias 문장과 과거 PNG를 보존했다. 고정Git7d P5 연결 보고서는 source138/private102/AST892 전체 대조·LAST 뒤14:15:39.858UTC actualclosed/FULL101로 인수했다. A 보호된20클래스 원본 선택, B 기존 Rust reader를 재사용한 다섯 참조 gate, C 실제 held exported snapshot·암호화·격리 RESTORE_OFF 소비 경로가 구현 범위이며 새 계약/승인 단계가 아니다. Raw persist_noclobber는 보존하고 조작된 원본 음성 사례만으로 새 저장 형식을 만들지 않는다. 기존 codec 소유cbb8 Luna/max는14:17:35.617UTC A 기존3+신규3/사설2 구현을 시작했고 Policy6d 전체 감사와 쓰기 범위를 분리했다. A source와 진짜 Root/PG/snapshot/암호화 복원·전체 P5 완료를 구분한다. 현재 CI42627525021/7d는 단회 실행 그대로이며 Policy 전체·Workspace/PG는 아직 회수 중이다. 새 Python129195042509 로그는 기존 job별 제한에 따라 명시 답변 대기이고 다른 구현·회수는 계속한다. 실제 잘린 PNG를 도표 완료로 인수하지 않으며16K 수정 renderer의 진짜 실행·최종 같은 후보 CI+smoke/G4 실제pre3·운영·Owner·R5-04 전체는 미완료, Production CLOSED/ENABLE=false다.

## Policy7d 회수·확인된 predicate 보정과 P5 A/B 구현 — 2026-11-09

2026-11-09 Policy7d 전체 인수·확인된 소스 조건 보정: FULL211행/136411행 JSON·고정Git183/regular3588AST/embedded348AST/Rust748 lexical/전체512명명·1172기대·557숫자/1589줄 분류·입력100을 대조하고 LAST 뒤14:23:42.379UTC actualclosed/FULL103으로 회수했다. 명명503 PASS/실패메서드5(ERROR별도4), subtest포함실패이벤트8이며 익명legacy45의 이름은 만들지 않았다. step25는 기존 업로드2개 기대와 실제 도표 포함3개 불일치, step44는 references Root12PASS/4ERROR다. 실제 codec Root6 PASS이며 focused/Journal Root12/QA/Daily는 SKIPPED_NOT_RUN이다. 기존 production Snapshot이 의도한 변조를 종료 시 거부한 것이므로 guard는 완화하지 않았다. Coordinator가 도표의 action/job/name/path/retention/직전5분 renderer를 정확히 allowlist하고 기존 R4 두 아티팩트 정책과 모든 기존 테스트 본문을 보존했다. 새 범위 확대 음성 회귀와 기존 R4 두 메서드를 표준라이브러리 추출 oracle로 실행해 RED→3메서드 PASS를 확인했으며 전체 PyYAML CI모듈/실제 Root는 미실행이다. references Root 네 사례는 완전한 의도적 변조 범위의 바깥 예상 SnapshotError만 명시하고 내부 assertion 전부를 보존했다. 현재 B 작업자가 이 보정된 Root 기준을 소유한다. 같은 CI7d Workspace129195042549가 FAILURE로 끝나 기존6d가14:27:02.525UTC 전체 감사에 착수했다. 기존d8 Astra/xhigh는14:28:36.581UTC B references3/market-data6/newRust2 구현을 시작해 A 선택6과 쓰기 범위를 분리했고, 전체 피드백 회수 동안만 세 작업자를 병행한다. Python129195042509 로그의 새 범위는 명시 답변 대기, PG/required·수정본 hosted/전체 P4/P5B·실제 같은 snapshot 암호화 복원·최종 CI+smoke/미잘림PNG/G4실제pre3·운영·Owner는 미완료다. Production CLOSED/ENABLE=false를 유지한다.

## C 캡처 수명·실제 소유 DB 연결 경계 — 2026-11-09

2026-11-09 C 캡처 수명·DB 연결 소비 경계 대조: 현재 operations/backup/audit/Compose 소스와19개 AST 단위를 대조했다. _HostStopObserver는 attempt와 별도 참조로90초 deadline을 보유하며 DrainedHandle은 자기 observer 외 모든 client backend를 거부한다. 실제 exported snapshot exporter/audit/pg_dump를 그대로 열면 기존 zero-client 검사와 충돌하므로 C는 기존 STOP 기한/검사를 유지하고 settled OFF의 실제 보존 handle에서 별도 유한 archive 수명과 실제 소유 read-client 자원을 연결해야 한다. application_name/role/주장 PID 목록·event UUID만으로 예외나 권한을 만들지 않는다. 기존 FixtureOwner.start_stop_writer의 실제 선택 이미지 psql/container 세대/TCP backend PID·start 상관관계와 선행 컨테이너 custody 기록을 재사용 가능한 코드로 확인했지만 이 app writer fixture 자체가 snapshot 권한은 아니다. 현재 audit는 실제 migration_owner 세션·RR READONLY를 요구하고 legacy dump/capture에는 공통 snapshot 인수가 없으며 restore는 아직 Paper 분기를 받지 않는다. 기존 자격 파일의 FD/name 보존 helper만 코드로 확인했으며 실제 secret/DB/컨테이너를 읽거나 실행하지 않았다. 신규 계약/승인 단계나 production guard 변경 없이 C 구현의 구체적 입력으로 기록했다. A/B 구현과 Workspace 전체 감사는14:42:10UTC 실제3 running/나머지24closed/대기0, 원기한·notifyOnFinish·소유 경계를 유지한다. PG CI는 계속 실행 중이며 새 Python 범위 대기는 해당 로그만 제한한다. Production CLOSED/ENABLE=false, 전체 R5-04/복원·최종 CI+smoke/G4실제pre3·운영·Owner OPEN이다.

PostgreSQL의 동기 snapshot과 pg_dump 소비 수명은 [공식 snapshot 문서](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-SNAPSHOT-SYNCHRONIZATION)와 [pg_dump 문서](https://www.postgresql.org/docs/18/app-pgdump.html)를 대조했다. 이는 C 구현이 완료됐다는 실행 증거가 아니다.

## Workspace7d 전체 회수와 A 미완료 체크포인트 — 2026-11-10 KST

Workspace129195042549의 전체 소스921개·Rust 정의20488개·명명4515건·Cargo275행을 대조했다. 기존 일반31·doctest2는 PASS이고 신규 native10은7 PASS/3 FAIL, Root6·retirement·Clippy는 NOT_RUN이다. 세 실패의 공통 helper는 고정 fixture의 STOPPED event_id=null을 사용했지만 실제 생산자는 FENCED UUID를 유지한다. 테스트 helper와 파생 action hash만 보정하고 운영 validator·고정 원본96개·기존61개 테스트를 보존했다. 표준라이브러리 정적 대조는9개 stage·5개 action·15개 음성 변형을 확인했으며 수정본 Rust는 실행하지 않았다. direct LAST 뒤 Workspace actualclosed14:58:51.699UTC, FULL105다.

A 선택 구현은 소스6·전체 AST·FULL101 보존과 순수15 PASS를 확인했지만 미완료로 회수했다. 실제 _OffCommit에 없는 closed 참조, 잘못된 operations.install_root 참조, 자체 stage 변경으로 초기 디렉터리 identity가 무효화되는 경로, 진입 실패 시 정리 누락을 확인했다. 실제 held owner·event-journal·복사 원본 대응·유한 archive 수명과 전체20클래스 검증도 남는다. 순수 검사 통과를 완성 factory로 인정하지 않았으며 direct LAST 뒤15:17:16.767UTC actualclosed/FULL107로 보존했다. C는 B 회수 뒤 해당 선택 모듈·테스트의 보정과 실제 암호화 복원 소비 경로를 함께 구현한다.

CI42627525021/7d는 전 작업 terminal·required FAILURE다. 기존74af Sol/medium이15:19:10.886UTC PG129195042987 전체 감사에 착수했고 soft15:43:22.494968/hard15:53:22.494968UTC는 연장하지 않는다. B 원기한·물리 소스 제외와 Python129195042509 명시 답변 대기를 유지한다. C는 미배정이며 새 CI는 실행하지 않았다. 전체 P4/P5B·최종 같은 후보 CI+smoke/미잘림PNG/G4 실제pre3·운영·Owner OPEN, Production CLOSED/ENABLE=false다. [상세](reviews/2026-11-06-r5-completion.md).

## A 선택 모듈의 확인된 참조 보정 — 2026-11-10 KST

2026-11-10 KST A 회수 뒤 coordinator가 선택 모듈 한 파일의 두 확인된 API 참조 오류를 보정했다. nonexistent consumer.closed를 실제 _OffCommit 타입으로 바꾸고 기존 DrainedHandle.revalidate→등록된 attempt.check→consumer.check의 원본·수명 검증을 유지했다. 설치 경로 다섯 곳은 실제 _PaperContext.install_root를 사용한다. 정확한 원문 역복원·recursive AST 세 함수 외 보존·순수15 PASS·diff 검사를 대조했으며 Root/PG/실제 factory 실행은 NOT_RUN이다. 디렉터리 봉인·예외 정리·복사 대응·실제 held owner/event chain/archive 수명은 C에 남아 있고 C는 B 전체 회수 전 미배정이다. B·PG 작업의 원기한/notifyOnFinish·운영 CLOSED/ENABLE=false를 유지한다. [독립 대조](../target/r5-completion-20261106/coordinator/p5-selection-small-integration-verification.json).

## PG7d 전체 인수와 G1 입력 대조 — 2026-11-10 KST

PG129195042987의 전체 보고서320행/JSON95324행과 고정 Git 소스140개를 회수했다. Python60+embedded100단위/정의3286개, Rust912개, Bash240개, SQL object82개·Python SQL literal266개, 원 입력116개와 전체4232 LF 범위를 대조했다. 확장 lexical 좌표의 선행 공백·세 Bash 단일행 범위·두 미종결 TOML 줄 수·pending 파생 필드 차이를 명시했다. SQL44 PASS/general APPROVED이며 Cargo 명명304 PASS/43 IGNORED와 숫자324 PASS/0 FAIL/43 IGNORED는 별도 투영으로 보존해 이름이나 실행을 추가 추론하지 않았다. G1은 recommendation-runner/D2/COMPOSE_BUILD/call45의 helper deadline이며 시작 예산43.731596183초·관측 초과269455ns를 재계산했다. 실제 내부 Compose/Buildx/child/compiler 원인·캐시 성능·G1 자원 정리는 UNKNOWN, G2는 NOT_RUN이다. SQL 자원 정리와 일반 qa-db 정리를 G1/전역 정리로 확대하지 않는다. direct LAST 뒤15:47:03.023UTC actualclosed/FULL109로 인수했다. 원본 로그는 기존74af 격리 문맥에서만 읽었다. [전체 보고서](../target/r5-completion-20261106/pg-7d-audit/report.md).

기존74af codex/gpt-6.1-sol medium/auto-review가15:50:46.486UTC 새로운 읽기 전용 G1 입력·guard·캐시 callgraph 대조에 착수했다. 원 soft16:04:59.756890/hard16:14:59.756890UTC와 notifyOnFinish를 실제 startup에서 확인했다. 공통K/target cache와 단일bin 경로는 이미 존재하며, 재사용/무효화의 실제 소스 조건을 찾는 작업이다. 보이지 않은 runtime 원인을 단정하거나 timeout/guard/service/bin을 완화하지 않는다. B 원 hard15:58:09.408795UTC는 불변이며 C는 B 전체 회수·종료 후 실제 인터페이스를 소비한다. 새로운 CI/운영 전환은 실행하지 않았다. Python129195042509의 명시 범위는 대기하고 독립 구현은 계속한다. 전체 P4/P5B·실제 암호화 복원·ENABLE/RECOVER 소비·같은 후보 최종 CI+smoke/G3/G4pre3·운영·Owner OPEN, Production CLOSED/ENABLE=false다.

## P5 참조 미완료 회수와 자원·Daily 구현 재배열 — 2026-11-10 KST

2026-11-10 KST B 전체와 G1 소스 대조 인수/FULL113: B 소스11·Python533/Rust2827 정의·고정Git68·순수106 PASS와 기존80pure/16Root/101Rust 테스트 보존을 대조해 direct LAST 뒤16:00:48.556UTC actualclosed했다. B는 다섯 graph 모두 부분 구현으로 describe/source_files 성공은 닫혀 있으며 Root21/신규Rust12/DB는 NOT_RUN이다. G1은 고정Git31·AST81단위/467정의·Bash107·보존114를 대조하고 direct LAST 뒤16:10:08.544UTC actualclosed했다. 공통K/locked target/직렬bin/원본검증/역방향clean은 이미 존재해 확인된 제품 소스 결함은 NONE이다. namespace 모형은 실제 cold-cache나 timeout 원인 증거가 아니다. 같은 광범위 B/C를 반복하지 않고 P5의 실제 snapshot 자원 소유와 Daily native 역사 처리로 구현을 재배열한다. 별도 계약·승인 단계나 수용 기준 축소가 아니며 남은 다섯 graph·암호화/격리 RESTORE_OFF·ENABLE/RECOVER·같은 후보 CI+smoke/G3/G4pre3/WP7운영·Owner는 미완료다. 새 CI/운영 전환 없이 Production CLOSED/ENABLE=false를 유지한다.

전체 소스/보존 대조는 private coordinator/p5-B-closure-recovery.json 및 g1-7d-source-recovery.json에 보존했다. 다음 두 패키지의 기한은 새 배정 시각에 고정하며 이전 A/B/G1 원기한·삭제된 monitor는 갱신하지 않는다.

## 실제 원본 reader와 RECOVER 소비 경로 소스 회수 — 2026-11-10 KST

2026-11-10 KST source checkpoint 회수/FULL135: Native RECOVER 정산·평가 소비 source11을 독립 기존 Rust119/Python34·native158 보존과 SQL source47→51/launcher29→33으로 확인하고 direct LAST 뒤21:14:23.634UTC actualclosed했다. 신규10Rust/1Python과 진짜 Source/Root/PG는 NOT_RUN이다. Checked Daily/Curated source21/9변경·기존325 보존·신규19 SOURCE_ONLY와 finite204/protected183을 대조해 direct LAST 뒤21:55:40.453UTC actualclosed했다. 실제 complete Raw/FD owner를 빌려 기존 publication/curation·Daily 역사 reader를 호출하지만 Parquet/full KIS reader·UUID/역사 원본과 Paper/R4 caller가 남아 all5 성공은 닫혀 있다. 같은 광범위 scope를 반복하지 않고 정확한 schema.rs/normalize.rs와 기존 bridge9/read56·기존128 테스트 기준으로 분리했다. Native ACK loss fixture는 별도 원기한을 유지한다. Production CLOSED/ENABLE=false, R5-04 전체 OPEN.

Source 구현과 격리/hosted 실행을 구분한다. 현재 HEAD `7d60851856c7a41407f2ebddea0449a38944cedc` 위 미커밋 변경이며 새 후보 CI/이미지/운영 인수는 없다. 기존 CI42627525021/PG129195042987은 SQL44·일반DB 승인 뒤 G1 D2 COMPOSE_BUILD call45 helper deadline으로 실패했고 내부 원인·정리는 UNKNOWN, G2 NOT_RUN이다. 새 진단 전용 CI나 speculative cache/compiler 보정을 추가하지 않았다.

원본 완전성과 checked-close 수명은 그대로다. Daily FULL+selected replay, later conflicting Raw 거부, actual SQL admitted_at의 관측 제약, 고정20클래스/DB9그룹/29참조·jobs/attempts와 all5 DomainClosureIncomplete를 보존했다. generic 데이터셋 UUID는 기존 실제 DB `dataset_versions`와 추천 attester의 다중 필드 join이 원천이며 payload/hash만으로 권한을 만들지 않는다. 같은 exported/restored snapshot에서 caller가 실제 join을 수행하는 후속은 아직 미구현·미검증이다.

Native economic source11에서는 권한 grant/dispatch와 원래 T/run/E·현재 권리/정책을 실제 retained Source 아래 재결합하고 기존 COMMIT_UNKNOWN의 무재시도 처리를 유지했다. Root protected pin `470b4aae6df1ef28107f9482e34804df80492cb97b0518e373cd776c779f9b7d`와 nonDB Root7은 보존했다. 작업자의 START 시 immutable-only 시장 Source 물리 읽기 1건은 범위 일탈로 기록했으며 편집은 없었다. AFTER_READS 역사 관측은 timestamp-only인 한계를 보존했고 coordinator 최종 검사가 그 공백을 재현했다고 주장하지 않았다.

Daily checkpoint의 전체 소스·diff·토큰/정의/문자열/assertion/test 배열과 모든 보존 배열을 독립 대조했다. 전체 명령 시간순 transcript는 보존되지 않았다는 작업자 한계를 남기며, 실제 script/결과와 source 지문만 근거로 사용한다. 도표는 Native 실제 SQL 의존2개와 근거 좌표를 갱신해 기존283 edge를 보존한285개 source 상태다. PNG2 렌더링/전체 최신 인용 대조는 아직 NOT_RUN으로 G3 OPEN이다.

실제 동일 snapshot 캡처·인증 원본/역사 선택·암호화/격리 RESTORE_OFF·완전한 사전 equality와 정확한 사후 delta/RLS·all18 RECOVER/ENABLE·최종 같은 후보 required CI+smoke·G4 실제pre3·WP7/Owner가 남아 있다. R5-05 post3는 별도다. Provider/account/order/live는 금지하며 R2/R3 유예 백업은 이번 범위로 넓히지 않는다.


## RECOVER COMMIT 응답 유실 fixture와 준비 시간 예산 보정 — 2026-11-10 KST

2026-11-10 KST ACK 유실 source fixture/FULL137: 소스1·기존5·신규7 WRITTEN_NOT_RUN과 비소유169를 전체 대조한 뒤 direct LAST/22:17:16.338UTC actualclosed했다. 실제 backend PID에 한 번만 arm하고 서버 COMMIT/ReadyForQuery 성공 프레임을 client에 전달하기 전 차단하도록 작성했으며 실제 CommitUnknown과 독립 경제 효과 readback을 요구한다. 이후 coordinator가 같은 파일의 deadline 재계산을 고쳐 packet 읽기·runtime 준비부터 원래90초/packet 기한에 부과했다. 기존 worker 테스트12개를 보존하고 시간 예산 회귀1개를 추가했으며 모든 신규8개는 SOURCE_ONLY/NOT_RUN이다. 실제 Originals/Root/PG staging·proxy/컴파일은 미검증이고 ENABLE=false를 유지한다.

작업자의 원래 creation21:34:54.189849/soft22:14:54.189849/hard22:39:54.189849UTC는 변경하지 않았다. Source freeze22:11:21.093626/final seal22:12:31.403448UTC와 실제 idle22:12:54.883UTC를 확인했으며, 보고서와 전체 소스/input/diff/토큰/정의/문자열/assertion/test·170개 보존 배열을 대조했다. 등록된 CaseBatch/CaseSpec/Variant/ExpectedGate/Consumer/CaseReport와 일반 !commit_started 거부 조건, production/SQL/Root7/ENV3/client3는 유지했다.

새 fixture는 실제 COMMIT 명령 완료와 transaction-idle 경계를 확인하고 client가 성공을 받기 전에 연결을 닫는다. 원래 실패/lower 결과를 소유한 채 별도 기존 검사 연결에서 grant/session/lineage/target/dispatch/receipt/economic/outbox를 확인하며 원래 소비자를 재전송하지 않는다. framing·예산·소켓 소유 범위는 유한하며 기존 명시적 plaintext loopback fixture만 허용한다. 실제 호환성·network/PG 효과·취소/정리와 Rust API는 아직 NOT_RUN이다.

Coordinator 보정은 monotonic 시작을 packet 읽기 전에 기록하고 packet wall-clock 잔여 시간 변환 전에 보수적인 clock을 잡아 두 기한의 최소를 runtime 생성 전에 고정한다. 원래90초 cap/packet deadline/2초 정리 reserve를 늘리지 않았다. 표준라이브러리의 독립 시간 반례(기존109→고정90초, 기존29→고정22초)와 전체12 테스트 본문/속성·169개 입력 보존·lexical/공백 검사를 확인했다. 이는 Rust 실행 증거가 아니다. 수정 파일 SHA256은 83787bfd9517317bd78b4416e8bec7c17854c43a095d52b499a2cdd58665cb33, 보정 근거는 target/r5-completion-20261106/coordinator/p4-recovery-ack-deadline-coordinator-integration.json에 보존했다.

14개 최신 완료 조건과 앞선14개 원래 요구 객체, ENABLE18 사례를 모두 보존한 감사표를 갱신했다. 실제 G1/G2·P4/P5B·암호화 격리 복원·최종 같은 후보 required CI+smoke·G3/G4/WP7·Owner 인수는 계속 OPEN이다. Source reader9는 기존 별도 기한으로 진행하며 이 문서의 immutable copy만 읽는다. Production CLOSED/current-switchmaintenance/recoveryCLOSED/ENABLE=false, provider/account/order/live 금지와 R2/R3 유예 범위는 그대로다.


## 2026-11-10 KST — FULL141 원본 reader와 실제 caller 연결 공백

2026-11-10 KST FULL141: held Parquet/full KIS/Curated 값 reader 소스9 중6변경을 독립 대조하고 기존128 테스트·보호202개를 보존했다. 신규15 Rust/Root 테스트는 SOURCE_ONLY/NOT_RUN이며 direct LAST 뒤23:02:01.010UTC actualclosed했다. Native caller 분석의 private146·고정 source40·인용48을 대조해23:03:04.507UTC actualclosed했다. 실제 producer에는 exporter·같은 snapshot dump/audit가 있지만 capture가 미완료로 종료되고, native archive consumer에는 offline 비서빙 admission·보호된 archive/snapshot intake가 없다. 이 실제 연결을 다음 구현 대상으로 삼는다. 데이터셋 UUID·역사 원본·Paper/R4 전체 graph·암호화/격리 복원·사전 equality/사후 delta/RLS·최종 같은 후보 CI+smoke/G3/G4pre3/WP7/Owner는 OPEN이다. 인증 원본 위치와 정확한 Python job 범위 질문은 대기하며 재요청하지 않는다. Production CLOSED/ENABLE=false.

지연에는 통합 후보를 늦게 만든 반복적인 부분 구현·보존 점검·재계획의 비효율도 있었다. 다음 단계는 추가 일반 분석이 아니라 이미 확인된 연결의 구현과 기존 hosted 실행이다. 소스 체크포인트 수를 readiness나 운영 완료로 대신하지 않는다.


## 2026-11-10 KST — FULL143 필수 archive Root15 검사 연결

2026-11-10 KST FULL143: 기존 Workspace Root 단계에 native7→archive15 직렬 실행을 연결하고 기존 Policy에 새 harness 단위 검사를 등록했다. source3+new2·보호142개·기존 테스트21 AST와 전체 workflow 역변환을 독립 대조했다. Root/자식 프로세스 없는 mocked 검사42 PASS, Bash syntax/공백 확인 뒤 direct LAST/23:47:58.293UTC actualclosed했다. Coordinator는 기존 native 보고서의 잘못된 six를 seven으로 고치고 helper SHA를 wrapper에 갱신했으며 관련3 mocked 검사도 통과했다. Native가 소유한 Rust source pin은 현재 읽거나 갱신하지 않았다. Native 통합 회수 뒤 최종 protected/archive pin과 wrapper helper SHA를 대조해야 하며 실제 native7/Root15·컴파일·hosted는 NOT_RUN이다. 이는 실제 P5 원본/암호화 격리 복원이나 R5-04 운영 인수를 증명하지 않는다. Production CLOSED/ENABLE=false, 전체14 조건·원래14 요구·ENABLE18 사례 및 G3/G4pre3/WP7/Owner OPEN을 유지한다.


## 2026-11-10 KST — FULL145 미완료와 실제 intake 두 연결

2026-11-10 KST FULL145 미완료 체크포인트: dataset_versions의 실제 연결 내 reader, all-nine-group row visitor, caller-controlled lifetime을 갖는 ArchiveOriginalOwner 등 source3을 대조했다. 기존348 테스트와 보호296/전체299 입력 보존을 확인했으며 신규9 Rust는 WRITTEN_NOT_RUN이다. direct LAST 뒤00:19:03.335UTC actualclosed했다. 실제 producer→native snapshot handoff·비서빙 admission·Paper/R4 전체 domain·암호화 격리 RESTORE_OFF는 여전히 미구현이며 supplied source 부족이나 frozen interface 모순은 입증되지 않았다. 같은 넓은 범위를 다시 분석하는 대신 실제 비서빙 native receiver와 실제 host package/격리 guest 인계의 두 연결로 해당 분기만 분리했다. 수정 범위가 겹치지 않는 기존933/0399 작업자가 00:27:07.242/00:27:08.343UTC에 실제 시작했고 기존 parent23:06:19.653760/soft00:36:19.653760/HARD01:06:19.653760UTC를 연장·재설정 없이 상속했다. 현재 source/pin/runtime readiness는 성립하지 않는다. 모든14 조건·원래14 요구·ENABLE18 사례와 실제 최종 CI/smoke/G3/G4pre3/WP7/Owner는 OPEN이며 Production CLOSED/ENABLE=false를 유지한다.


## 2026-11-10 KST — 보존 R5 source checkpoint main 통합 검증

Owner는 다이어트 PR #11에 이어 미완료 R5 코드도 필수 검증 후 main에 병합하도록 승인했다.
PR #12 첫 후보 c2bce61의 CI42790218034는 Web/Python PASS, format/compile/Policy fixture 실패로
required FAIL이다. 전체 terminal 피드백을 회수해 확인된 결함과 인용·소스 핀만 보정하고 실제
hosted PNG2를 포함했다. 새 후보 required 검증이 남으며 R5-04 기능 완료·운영 전환을 뜻하지 않는다.
Production CLOSED/ENABLE=false. 최신 진행과 인계는 [통합 검증 기록](reviews/2026-11-10-r5-merge-validation.md)을 따른다.

두 번째 후보75b5934/CI42796086385에서도 Web/Python은 PASS다. Policy unittest1358개는 모두 통과했고,
남은 실패는 공통 fixed_limits 가시성·관측기 포맷1구간과 DB 없는 암호화 fixture 경계다. 해당 분기만
보정하며 기존 Paper 검사·운영 guard·필수 hosted 검증을 유지한다. 실제 PNG2는 커밋과 바이트 일치했다.

세 번째 후보4a279f4/CI42799343134는 Policy/format/Web/Python PASS다. 남은 실패는 SQLx의
SQL 수명·GuardError 변환과 market-data Clippy23곳이다. 원래 custody·테스트·기한을 유지한
보정과 실제 source pin/인용 갱신 뒤 다음 후보의 required 검증을 진행한다. R5 기능은 계속 paused다.

네 번째 후보31e6b42/CI42803318218은 Policy/Web/Python PASS다. 이전 scope 보정에서 originals의
후속 참조를 놓친 컴파일 회귀를 바로잡고 실제 Rustfmt6구간을 반영한다. 기존 Native/Clippy 보정의
통과 여부는 이 회귀에 막혀 미확인이다. 다음 후보 required 통과 전 병합하지 않는다.

다섯 번째 후보1ac97ce/CI42805890419은 format/Policy/Web/Python PASS, 실제chart6 PASS와 DB26 label
exit0을 확인했다. 남은 Clippy3곳과 api-server lib test의 PgSslMode 비교를 보정한다. PG도 같은
컴파일 오류에 막혔으며 전체 R5 운영·복원·Owner 인수는 계속 미완료다.


여섯 번째 후보cc504c3/CI42809795030은 format/Clippy/Policy/Web/Python과 일반 DB31 label을
통과했다. 별도 R5 SQL51 중5개가 실패해 0068 역사·복구 predicate와 실제 fixture를 대조한다.
G1/G2는 미실행이며 Workspace 결과는 대기 중이다. 현재 후보의 실제 PNG2는 커밋과 일치한다.

이후 Workspace도 market-data11개 실패로 종료됐다. 나머지274 Cargo 요약은OK다. 원본 ENABLE
바인딩 hash·복구 승인 actor·DB parser의 event_seq 식별키 fixture를 보정했고 역사 custody9건과
action Parquet1건의 확인된 원인을 대조한다. 필수 검증 통과 전에는 병합하지 않는다.

위 source 보정을 준비했다. Parquet batch metadata 제거 계약은 full file schema/version 검사와
분리해 반영하고 missing/legacy file 거부를 추가했다. 실제 fixture1001:1001:700·pin3 일치,
mocked harness42 PASS와 PUML bytes 불변을 확인했다. 다음 hosted 후보의 결과는 아직 미확인이다.

일곱 번째 후보ecd370f/CI42817838684는 format/Clippy/Policy/Python·일반 DB31 label PASS다.
별도SQL47/51 PASS, Web E2E157/158 PASS이며 Workspace는실행중이다. SQL 변수 scope·닫힌풀재사용·
같은역할의취소연결을 보정했다. Web 이전성공결과표시1건은 실제오류본문이없어 원인미확인이다.

이후 Workspace 일반검사4584 PASS/0 FAIL과 이전market-data11건해소를 확인했다. Root는4case PASS
뒤NAMED_TEST_RESULT_INVALID로 종료했고archive15는미실행이다. Root graph원본fixture의0600을
실제0400 guard에맞춰보정하고writable원본거부와기존assertion을유지했다. 다음hosted 검증이필요하다.


여덟 번째 후보 `81e428a` / CI42826746086은 Workspace(Root 포함)·Web·Policy·Clippy·Python을
통과했다. 실제 R5 SQL 보고서도 51 PASS/0 FAIL이며 일반 DB31 label은 모두 exit0/no skip이다.
남은 실패는 서식 1곳과 SQL 다음의 `api-server/D1/PRODUCE_BIN` 이미지 생산이다.
`builder-cargo-build-failed`만 보고됐고 컴파일 내부 원인은 UNKNOWN이다. 기존 private Cargo
기록에서 안전한 진단만 전달하도록 보완하며, 공식13-image G1/G2 완료는 아직 주장하지 않는다.
[전체 피드백과 후속 범위](reviews/2026-11-10-r5-merge-validation.md)를 보존한다.
