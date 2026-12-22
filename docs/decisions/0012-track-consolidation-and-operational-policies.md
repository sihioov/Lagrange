# ADR-0012. 트랙 정리, 운영 정책 및 CI 릴리스 게이트 조정

2026-12-16 · 세션 2 · Owner 채택 (`#191`)

Owner는 [2026-12-15 순차 세션 작업 목록](../reviews/2026-12-15-sequential-session-worklist.md)의 세션 2 항목 4건에 대해 모든 추천안을 채택했다(Owner 응답 원문: **"전부 추천안대로"**). 이 결정은 겹치는 모의투자 경로와 보류 트랙, 전략·데이터 경계, 자동 백업 재개 기준, CI 릴리스 게이트를 단일 기준으로 고정한다. 기준 커밋은 `develop` `f3ee967ac8a5aa4f8d585b123752f9a2359de9f9`이며, 이 문서를 포함하는 커밋이 결정과 CI 설정 반영 대상이다.

관련 문서: [ADR-0004](0004-stage6-official-source-contracts.md), [ADR-0006](0006-etf11-ten-year-historical-coverage.md), [ADR-0007](0007-individual-stock-production-sources.md), [ADR-0008](0008-owner-managed-equity-universe-v2.md), [ADR-0009](0009-kis-owner-directed-websocket-activation.md), [ADR-0010](0010-owner-beta-paper-v1.md), [ADR-0011](0011-owner-registered-stock-daily.md), [ROADMAP.md](../ROADMAP.md), [AGENTS.md](../../AGENTS.md).

## 1. 주 모의 집행 경로 확정(`VTS-01D`), 내부 Paper(`R5`) 공식 동결 및 CI 게이트 조정

1. **주 모의 집행 경로.** 외부 한투 모의계좌 연동(`VTS-01D`)을 주 모의 집행 경로로 확정한다([VTS 사양](../superpowers/specs/2026-12-04-kis-vts-etf-orders.md)). Lagrange 본체는 읽기 전용 경계를 유지하고, 주문과 잔고 대사는 별도 VTS 서비스가 맡는다.
2. **내부 Paper(`R5`) 공식 동결.** [ADR-0010](0010-owner-beta-paper-v1.md)의 내부 Paper 운용을 공식 동결한다. 운영 상태는 `CLOSED`, `OWNER_BETA_PAPER_MODE=disabled`(`ENABLE=false`)를 유지하고 `R5-04`와 `R5-05`의 운영 전환·관찰 진행을 중단한다(`PAUSED`). 기존 `R5-01`~`R5-03` 구현·검증 이력과 이미 적용된 마이그레이션(`0066`~`0069`, `0071`)은 보존하며, 세션 2에서는 코드와 DB 테이블을 삭제하지 않는다. 실제 코드와 `paper-scheduler` 이미지 격리·제거는 세션 4-1에서 별도 PR로 처리한다. 내부 Paper 동결로 `CONFIGURED_OFF` 백업 경로가 비활성 확정돼 루트 파일시스템(`/`) 여유 부족 위험도 제거된다([야간 백업 기록](../reviews/2026-12-10-r2-nightly-backup-recovery.md)).
3. **CI 릴리스 게이트 조정.** 88~129분 소요되는 `paper-image-integration`을 [.github/workflows/ci.yml](../../.github/workflows/ci.yml)의 `required` 집계와 [scripts/ci/release_delivery.py](../../scripts/ci/release_delivery.py)의 릴리스 CI 검사에서 제외한다. `paper-image-integration`, `paper-lifecycle-fast`, `paper-root-preflight` 세 작업은 모두 수동 `workflow_dispatch`에서 `inputs.paper_image_integration=true`를 명시한 경우에만 실행되도록 전환한다.
4. **검증 경계와 재개 조건.** DB 마이그레이션 `0001`~`0074`(0068/0069 포함)는 `postgres-integration-validation`이, 단위·정책 검증은 `policy`와 `workspace-tests`가 계속 수행한다. 운영 Docker 이미지 13개 전체 빌드와 서명은 `release-delivery.yml`이 릴리스 전달 시 수행한다. PR 단계의 Dockerfile 빌드 검증 공백을 줄이기 위한 활성 서비스 전용 경량 이미지 검사는 세션 4 후속 과제로 추적한다. 내부 Paper를 다시 활성화하려면 Owner의 별도 명시 결정과 `paper-image-integration` 릴리스 게이트 복원이 선행해야 한다.

## 2. 보류·미사용 트랙 5개의 거취

코드 의존성 조사 결과를 반영해 5개 트랙을 두 범주로 구분한다.

### 정책 동결(신규 기능 중단, 현재 코드·테스트 유지)

- **일반 백테스트(`nt/`).** 신규 기능 추가를 중단한다. 현재 운영 중인 한투 일일 달력 갱신 스크립트([kis-daily-calendar-refresh.sh](../../scripts/ops/kis-daily-calendar-refresh.sh))가 `nt/uv.lock`의 `exchange_calendars==4.13.2`를 사용하고, `recommendation-runner`와 Rust 테스트가 `nt/`를 호출하므로 당장 삭제하지 않는다. 추후 정리할 때는 해당 의존성을 먼저 분리한다.
- **실시간 WebSocket(`R3`, `D-07`).** [ADR-0009](0009-kis-owner-directed-websocket-activation.md)의 운영 `OWNER_INTRADAY_QUOTES_MODE=off`와 `D-07` 유예 상태를 유지하고 신규 작업을 중단한다. 이미 사용하지 않는 레거시 장중 REST 경로만 세션 4-1에서 제거하고, 활성 개별 종목 워커(`owner-equity-v2-runner`)와 화면(`stock-beta`)에 결합된 WebSocket 코드는 세션 4-2에서 모듈 분리한 뒤 재개 여부를 다시 판단한다.

### 공식 동결 및 세션 4-1 제거 대상 확정

아래 3개 트랙은 현재 활성 기능의 호출자가 0개이므로 공식 동결하고 세션 4-1 제거 대상으로 확정한다. 실제 파일·빌드 레이아웃·다이어그램 삭제는 세션 4-1 PR에서 수행한다.

- **`opendart-client`.** ETF11이 OpenDART에 0건이고(D4), TLS 1.2 static-RSA 비호환으로 라이브 접속이 불가능하다(D10).
- **`data-go-client`.** 금융위 KRX 상장정보 API에서 `069500`이 누락돼 기거절됐고(D14) 라이브 경로도 이미 제거됐다.
- **`nt/live-node`.** `execution_enabled=True`를 무조건 거부하는 드라이런 스텁이며 `/live` API·UI와 연결이 없다. 실거래는 별도 프로젝트(`D-05`) 범위다.

## 3. 전략·데이터 정책

1. **`VTS-01D`와 `R4` 백테스트 체결 방식 괴리.**
   - 1차 실제 한투 모의계좌 체결·잔고 대사는 현행 `VTS-01D` 규칙(추천 기준일 전일 종가 지정가 `ORD_DVSN=00`, 정정·취소 없음, 발행당 1회) 그대로 완료한다.
   - 상승 갭 매수 미체결, 하락 갭 매도 미체결, 장중 제출 시각 차이, 수량 산정 기준가 차이(전일 종가 대비 다음 날 시가) 때문에 **`VTS-01D` 실운용 성과와 `R4` 백테스트 성과는 1:1 직접 비교 불가**로 명시한다.
   - 1차 대사 완료 후 후속 보정 방향은 VTS v2에서 장 시작 시장가 또는 소폭 여유를 둔 지정가 지원 여부를 한투 모의계좌에서 확인해 `R4` 체결 방식 쪽으로 맞추는 것으로 확정한다.
2. **개별 종목(`V2`, `D-08`) 무수정 원주가(`FID_ORG_ADJ_PRC=1`) 사용 한계와 `#189` 대응.**
   - 무수정 원주가 기반 V2 신호와 D-08 추천은 **"기업행동 보정이 없는 참고용 일일 스크리닝·모니터링"**으로만 허용한다([ADR-0007](0007-individual-stock-production-sources.md), [ADR-0008](0008-owner-managed-equity-universe-v2.md), [ADR-0011](0011-owner-registered-stock-daily.md)). 자동 주문과 장기 정밀 백테스트에 사용하지 않는다. 액면분할·증자·대형 배당락 발생 종목은 Owner가 확인해 수동 재수집하거나 제외한다.
   - 세션 1에서 확인된 `#189`(`005380.KRX`·`005930.KRX` 첫 자동 증분 `INCREMENTAL_OVERLAP_CHANGED` 실패)와 기존 `R2-05B`(`005930` 10/06·10/07·10/22 충돌)는 세션 3에서 먼저 root 읽기 전용으로 `005380` 12/11 원본 차이를 확인한다([12/14 대조 기록](../reviews/2026-12-10-r2-retained-eod-recovery.md), [현대차 등록 기록](../reviews/2026-12-13-r2-005380-onboarding.md)). 원인 확인 후 `16:30 KST` 직후 미확정 종가·거래량 수집 시각 또는 확정 재시도 규칙과, 단일 종목 충돌이 전체 READY 종목 공통 기준일(`2026-10-06`)을 묶어두지 않도록 하는 격리 규칙을 정비한다.
3. **ETF11 배당 보정(`PRICE_RETURN_ONLY`)과 전략 교체 시점.**
   - 현재 허용된 무료·읽기전용 출처(KIS KSD 배당 API의 배당락일·공시시각 부재, OpenDART ETF 0건, KRX·SEIBro·`data.go.kr` 호출 금지, KIND 수동 1일 캡처 한정)로는 정확한 배당락일 기반 총수익 보정을 구축할 수 없다. 따라서 ETF11은 **`PRICE_RETURN_ONLY`를 공식 유지**하고, 현금 분배금 미반영으로 분배형 국내주식·채권 ETF가 금·해외합성 ETF 대비 수익률·변동성 비교에서 불리할 수 있는 한계를 유지·명시한다.
   - 5개 기본 전략 교체 및 `skfolio` 도입 여부는 세션 1에서 실제 v3 `exploration`(2018~2021)이 데이터 폴더 권한(`root:lagrange 0750`, UID `10001:10001`)과 호스트 스왑 부족(52 KiB)으로 `BLOCKED`였으므로 **공식 보류**한다. Owner가 권한과 스왑 여유를 확보해 실제 v3 `exploration`(2018~2021)과 단 1회 `evaluation`(2022~2026)을 실행한 뒤 실증 수치로 결정한다.

## 4. 자동 백업(`#104`) 재개 기준

현재 통합 백업 경로(`/srv/backups/lagrange-r4-validation/daily-simulation`)에는 11세트, 31.06 GB(28.92 GiB)가 저장돼 있고 최근 1세트는 약 3.33 GB이며 `/data` 여유는 약 440 GB다([야간 백업 기록](../reviews/2026-12-10-r2-nightly-backup-recovery.md)). 현행 야간 통합 백업 코드([owner-beta-daily-backup.py](../../scripts/ops/lib/owner-beta-daily-backup.py))에는 자동 순환 삭제(`prune`)가 없어 총량 상한 도달 시 즉시 실패하고 이후 자동 실행이 멈춘다.

1. **야간 통합 백업 타이머(`lagrange-production-backup.timer`) 재개 조건.**
   - 총량 상한을 기존 20 GiB에서 **80 GiB(`85,899,345,920` 바이트)**로 상향한다. 안전 바닥 `MIN_FREE_BYTES=30 GiB`는 유지한다.
   - 통합 백업(`LAGRANGE_NIGHTLY_DAILY_SIMULATION_BACKUP_V1`)에 **자동 순환 삭제(최근 14일 보관, 최소 7세트 유지, 총량 80 GiB 상한)**를 추가하는 후속 운영 PR과 자체 테스트를 통과시킨다.
   - 기존 11세트 중 `v0.1.0` 이전 핵심 시점 1~2세트를 별도 경로에 보관하거나 정리하고, 운영 `v0.1.0`(`22f26d45`) 기준 도구 설치·설정 재바인딩·`--preflight`·`--apply`·`--check` 및 입회 1회 백업·격리 복원 2회·서비스 복귀를 통과한 뒤 타이머를 활성화한다([백업 절차](../runbooks/production-release-and-backup.md)).
2. **주간 구버전 검증 타이머(`lagrange-production-backup-verify.timer`) 공식 폐기.**
   - 구버전 주간 검증 타이머는 통합 백업 세트를 검증하지 못하며, 야간 통합 백업이 매 실행마다 격리 복원 2회를 자체 수행한다. 따라서 주간 구버전 타이머는 공식 비활성·폐기 상태로 확정한다.
   - 10월 구버전 백업 14세트(`/srv/backups/lagrange`)는 별도 레거시 보관본으로 기록하고, 물리적 삭제는 운영 서버에서 Owner가 직접 확인한 뒤 수행한다.
