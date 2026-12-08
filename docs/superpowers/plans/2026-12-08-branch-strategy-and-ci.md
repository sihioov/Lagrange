# develop, release, main 브랜치와 CI 도입 계획

작업 브랜치는 `develop`에서 분기한다. 배포할 범위를 정하면 그 시점의 `develop` 커밋에서 `release/<버전>`을 만든다. 이 브랜치에서 출시 후보를 검증하는 동안 다음 기능은 계속 `develop`에 쌓인다. 후보가 준비되면 `release/<버전> → main` PR을 병합하고, `main → develop` PR로 안정화 수정을 돌려보낸다. 실제 운영 버전은 배포 기록의 커밋 SHA로 확인한다.

2026-12-08 실행 시작. 아래 PR 번호는 작업 순서를 뜻한다. 개발 PR 검사 구현과 기존 `main` 실패 진단을 병행한다. GitHub에서 관찰한 결과가 생긴 항목만 완료로 표시한다.

| 순서 | 선행 작업 | 변경 범위 | 완료 증거 |
|---|---|---|---|
| PR 1. 개발 PR 검사 | 현재 `main`에서 분기 | 개발 CI, 변경 경로 분류, CI 계약 테스트 | 같은 `develop` PR에서 잘못된 변경은 실패하고 수정 후 통과한다. |
| PR 2. 출시 후보 검사 | PR 1 병합 후 최신 `main`에서 분기 | 기존 전체 CI의 트리거와 테스트 | 최초 release push, 안정화 PR, `main` 병합에서 각각 올바른 커밋을 검사한다. |
| PR 3. 작업 절차와 전환 | PR 2 병합 및 두 CI의 시험 결과 | 작업 가이드, 검증 런북, GitHub 브랜치 규칙 | 보호 규칙이 실제 병합을 제어하고 기존 PR의 대상과 변경 범위를 보존한다. |

PR 1·2는 같은 CI 계약 테스트를 변경하므로 순서대로 병합한다. 기존 `main` CI 실패의 짧은 재현과 문서 초안은 병행할 수 있다. 전환용 PR은 현행 절차로 `main`에 병합한다.

## 브랜치별 실행 기준

| 이벤트 | 자동 검사와 병합 기준 |
|---|---|
| 작업 브랜치에만 push | 자동 CI 0회. `feat/*`, `fix/*`, `docs/*` 등 같은 원칙을 적용한다. 필요하면 해당 ref에서 빠른 검사 또는 전체 CI를 수동 실행한다. 이미 PR이 열려 있으면 새 커밋에 대한 PR 검사는 실행한다. |
| `develop` 대상 PR | 변경 경로별 빠른 검사와 관련 테스트를 실행한다. 최종 체크 이름을 `develop-required`로 고정한다. 실패, 취소, 선택된 테스트 누락은 병합을 막는다. `develop` 병합 직후 같은 검사를 다시 예약하지 않는다. |
| `release/<버전>` 최초 push | 선택한 `develop` SHA에서 전체 CI를 한 번 자동 실행한다. 첫 원격 브랜치를 만드는 작업은 해당 SHA를 push하는 방식으로 통일한다. |
| `release/<버전>` 대상 PR 및 병합 후 push | PR에서는 수정이 합쳐질 결과를 전체 검사한다. 병합 후에는 실제 release tip을 전체 검사한다. 출시 결정에는 마지막 tip의 성공 기록을 쓴다. |
| `release/<버전> → main` PR | 현재 `main`과 합쳐질 결과에서 기존 `required` 전체가 통과해야 한다. |
| `main` 병합 후 push | 정확한 `main` SHA에서 기존 전체 CI와 별도 Research smoke를 실행한다. 정식 이미지 빌드는 Owner가 같은 SHA의 성공한 CI를 지정해 수동 실행한다. |

기존 전체 CI에는 `required`와 `paper-image-integration`이 있다. 정식 릴리스 검증기는 워크플로 파일, 브랜치, 이벤트, 커밋과 두 작업의 결과를 모두 확인한다. 배포 자격은 기존 `ci.yml`의 `main` push 또는 수동 실행으로만 얻는다. [CI 집계](../../../.github/workflows/ci.yml) · [릴리스 검증기](../../../scripts/ci/release_delivery.py) · [릴리스 절차](../../runbooks/github-release-delivery.md)

## 전환 전 확인

- [x] 격리 PostgreSQL 18.4에서 일반 유지보수 로그인과 실제 autovacuum 작업자를 대조했다. 작업자의 PID와 시작 시각을 전후로 확인한 상태에서 `backend_type`이 가려졌고, Paper가 사용하는 백엔드 부재 조건은 거짓이었다. 이 조건은 짧은 검사에서 재현됐지만 과거 STOP 실패 당시의 백엔드는 식별할 수 없다. 원래 검사와 권한을 유지한다. [재현 실행](https://github.com/sihioov/Lagrange/actions/runs/47970011642) · [기존 이슈 #105](https://github.com/sihioov/Lagrange/issues/105)
- [x] 12월 8일 조회한 기본 브랜치는 `main`이고 원격에 `develop`, `release`, `release/*`는 없었다. GitHub는 `main`에 `protected=false`와 적용 규칙 빈 목록을 반환했다. CI에 `required`라는 작업이 있어도 이 상태에서 GitHub가 병합을 차단한다고 볼 수는 없다. [브랜치 상태](https://api.github.com/repos/sihioov/Lagrange/branches/main) · [적용 규칙](https://api.github.com/repos/sihioov/Lagrange/rules/branches/main)
- [x] 조사 기준 `main`은 `ae1ff12`다. 최근 세 번의 push에서 `required`가 연속 실패했다. 최초 실패 작업은 차례로 Web, `workspace-tests`, `paper-image-integration`이다. 같은 기준 커밋의 Research smoke는 통과했다. [Web 실패](https://github.com/sihioov/Lagrange/actions/runs/47797162821) · [Rust 실패](https://github.com/sihioov/Lagrange/actions/runs/47841782100) · [Paper 실패](https://github.com/sihioov/Lagrange/actions/runs/47931415909) · [smoke 성공](https://github.com/sihioov/Lagrange/actions/runs/47931415911)
- [ ] 실행 시작 시 현재 `main`과 해당 SHA의 CI를 다시 조회한다. 실패가 남아 있으면 위 세 실행에서 최초 실패 단계를 확인하고, 가장 최근에 남은 원인을 관련 fixture나 preflight로 짧게 재현한다. 담당 수정 또는 이미 병합된 수정의 성공한 전체 CI를 확보한 뒤 개발 PR의 기본 대상을 바꾼다. 이전의 전체 성공 실행은 검사 구성을 대조하는 기준으로 사용한다. [기존 전체 성공](https://github.com/sihioov/Lagrange/actions/runs/47768290425) · [실패 복구 절차](../../runbooks/development-verification.md#bounded-work-and-recovery)
- [ ] 시간 절감은 도입 후 측정한다. 적용 전 비교 사례는 Markdown 두 파일만 바꾼 PR #112다. 이 PR에서도 Paper 이미지 통합이 한 번 실행됐다. 적용 후 같은 종류의 변경에서 해당 작업의 시작 횟수, 전체 작업 목록, 대기 시간과 실행 시간을 GitHub Actions에서 따로 기록한다. [PR #112](https://github.com/sihioov/Lagrange/pull/112) · [비교할 CI 실행](https://github.com/sihioov/Lagrange/actions/runs/47774242435)

## PR 1. develop 대상 PR에서 필요한 검사를 실행한다

- [x] **파일.** 새 `.github/workflows/develop-ci.yml`, [기존 전체 CI](../../../.github/workflows/ci.yml), [CI 계약 테스트](../../../scripts/ci/test_ci_contract.py)를 변경한다. 경로와 패키지 선택은 [검사 프로필](../../../scripts/qa/check-profiles.json)과 [기존 CLI](../../../scripts/qa/dev-check.py)를 재사용한다. hosted 실행에 필요한 추가 분류와 그 테스트는 `scripts/ci/`에 둔다.
- [x] **입력.** PR 대상이 `develop`이면 항상 체크를 생성한다. 고정된 base·head의 merge base로 변경 파일을 구하고, 실제 테스트는 GitHub가 만든 합병 결과에서 실행한다. 이름 변경 전후 경로와 삭제도 포함한다. PR 대상을 바꾼 경우에도 새 대상의 검사를 실행한다. 워크플로 전체에 `paths-ignore`를 걸면 필수 체크가 대기 상태에 남을 수 있다. [GitHub PR 이벤트](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request) · [GitHub 경로 필터](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onpushpull_requestpull_request_targetpathspaths-ignore)
- [x] **선택.** 첫 버전에서 문서 검사는 `docs/reviews/`의 Markdown과 `docs/ROADMAP.md`에 적용한다. Web의 앱·컴포넌트·테스트는 lint·typecheck·OpenAPI·Vitest, Python 테스트 변경은 컴파일과 pytest를 실행한다. Rust는 다른 패키지의 빌드에 들어가지 않는 `crates/domain/tests/*.rs`에 패키지 포맷·Clippy·테스트를 적용한다. migration은 hosted PostgreSQL 통합을 포함한다. 여러 영역을 건드리면 검사들의 합집합을 실행한다. [기존 경로별 검사표](../../runbooks/development-verification.md#changed-paths-to-checks)
- [x] **전체 검사로 확대.** 공통 lockfile, 워크플로, 분류기 자체, 영향이 불확실한 Rust 의존성, 미분류·판별 불가 변경은 기존 전체 CI로 보낸다. 실제 병합 결과를 확보하지 못하면 체크를 실패시킨다. `docs/contracts/owner-beta-paper-audit-projection-v1.json`은 Rust와 이미지 양쪽의 빌드 입력이므로 전체 검사 사례에 넣는다. 로컬 분류기의 `docs` 또는 빈 목록만으로 hosted 검사를 생략하지 않는다. [이미지 입력](../../../crates/api-server/Dockerfile) · [Rust 컴파일 입력](../../../crates/market-data/src/paper_archive_sources/closure.rs)
- [x] **실행.** 전체 검사는 기존 `ci.yml`을 재사용 가능한 워크플로로 호출하고, `main` 직접 실행의 파일명과 작업 이름은 보존한다. DB 등 기존 통합 job을 따로 호출할 수 없는 경로는 첫 버전에서 전체 검사를 실행한다. 호출자·피호출자의 concurrency 키를 분리한다. `develop-required`는 선택 결과와 실제 작업 결과를 대조해 실패·취소·뜻밖의 skip을 거부한다. 수동 빠른 검사는 비교 기준을 명시하고 수동 전체 검사는 기존 dispatch를 쓴다.
- [x] **단위 검증.** docs, Web, 단일 Rust 패키지, 공통 의존성, DB, 혼합 변경, rename, 삭제, 빈 비교, fork, PR 대상 변경을 표로 테스트한다. 선택된 작업 실패와 누락을 각각 주입해 집계가 실패하는지 확인한다. 신규 workflow에도 기존 action SHA 고정, 읽기 권한, PR 캐시 복원 전용 정책을 검사한다.
- [ ] **GitHub 검증과 비용.** 머지 전 기존 `main` 대상 전체 CI를 통과시킨다. 워크플로가 기본 브랜치에 등록되면 최신 `main`에서 시험용 `develop`을 만들고 격리된 작업 브랜치로 검증한다. 단독 push에서 자동 실행 0회, 수동 실행에서 선택한 검사 1회, 일반 문서 PR에서 Paper 이미지 작업 0회가 기준이다. Web 오류 커밋과 수정 커밋으로 `develop-required` 실패·성공을 관찰한다. 공통 설정 변경에서는 전체 검사가 실제로 실행되어야 한다. 기존 PR의 일괄 전환은 PR 3에서 한다.

## PR 2. release 브랜치에서 후보를 검증한다

- [ ] **선행·파일.** PR 1 병합 후 `.github/workflows/ci.yml`의 `push`와 `pull_request` 대상에 `release/*`를 추가한다. `scripts/ci/test_ci_contract.py`의 기존 `[main]` 단정과 이벤트 행렬을 함께 바꾼다. `scripts/ci/test_release_delivery.py`에는 release 브랜치나 PR 실행 ID로 정식 릴리스 검증을 통과할 수 없는 사례를 추가한다.
- [ ] **실행.** 첫 브랜치 push를 포함해 살아 있는 release tip마다 전체 CI를 한 번 예약한다. 별도 `create` 트리거와 브랜치 삭제 이벤트가 중복 빌드를 만들지 않도록 한다. PR 수정 전 버전의 실행은 취소할 수 있고, 실제 branch push 기록은 해당 SHA로 보존한다. 캐시 저장 조건을 명시해 새 release push까지 쓰기 권한이 따라가지 않게 한다. 기존 신뢰된 `main` 실행·수동 실행의 캐시 계약을 테스트한다.
- [ ] **기존 검사.** `required`의 필수 작업, 선택형 R4 검증, 별도 Research smoke의 `main` push·수동 실행, Paper 개발용 수동 워크플로의 계약을 유지한다. `paper-lifecycle-fast`와 `paper-root-preflight`는 현행 전체 CI에서 실행되지만 `required` 밖에 있다. 경량 `develop` 검사가 이들을 자동으로 호출하지 않는지 확인한다.
- [ ] **단위 검증.** 기존 CI 환경에서 `python -B -m unittest scripts.ci.test_ci_contract scripts.ci.test_release_delivery`를 실행한다. `required`가 필수 작업 skip을 거부하는지, release push·PR·다른 SHA의 성공 기록으로 배포 검증을 통과할 수 없는지 확인한다. [현재 릴리스 검사](../../../scripts/ci/test_release_delivery.py)
- [ ] **GitHub 검증과 비용.** PR 2가 병합되면 `main → develop`으로 새 트리거를 먼저 반영한다. 그 워크플로가 포함된 `develop` SHA에서 시험용 `release/<버전>`을 push한다. 첫 push, 안정화 PR의 merge ref, 병합한 release tip, `main` 대상 PR에서 이벤트·SHA별 전체 실행 1개를 확인한다. 같은 이벤트와 SHA에서 자동 전체 CI가 2개 이상이면 실패다. `main`의 실제 병합 후 push는 별개의 실행이다. 최근 정상 `main` 실행과 필수 작업 목록을 대조하고, 시험용 PR은 실행을 확인한 뒤 닫는다. 실제 병합 후 SHA까지의 확인은 PR 3의 첫 출시 항목에 기록한다. 배포물을 게시할 필요는 없다.

## PR 3. 브랜치 규칙을 적용하고 기존 작업을 전환한다

- [ ] **선행·파일.** PR 1·2의 CI가 GitHub에 등록되고 시험 실행이 관측되어야 한다. [저장소 지침](../../../AGENTS.md), [일상 작업 절차](../../LINUX_MIGRATION_AND_OPERATIONS.md), [검증 런북](../../runbooks/development-verification.md)에 브랜치 생성, PR 대상, 검사, 출시와 역병합 순서를 반영한다. 기본 브랜치는 `main`으로 둔다.
- [ ] **브랜치 규칙.** 적용 직전 현행 설정을 기록한다. GitHub에 실제로 나타난 체크 이름과 제공 앱을 확인한 뒤 `develop`은 `develop-required`, `release/*`와 `main`은 `required`를 필수로 설정한다. 세 대상은 PR을 거쳐 병합한다. 설정 후 일반 작업자 기준으로 실패 체크가 병합을 막고 성공 체크가 병합 조건을 충족하는지 확인한다. 버전 브랜치는 선택한 SHA에서 처음 만들 수 있어야 한다.
- [ ] **열린 PR.** 당시 [#113](https://github.com/sihioov/Lagrange/pull/113)은 `main`, [#95](https://github.com/sihioov/Lagrange/pull/95)는 `docs/etf11-dec04-cutover`를 대상으로 했다. 전환 당일 다시 조회한다. 단독 개발 PR은 `develop`과의 diff를 비교한 뒤 대상을 바꾼다. 다른 브랜치 위에 쌓인 PR은 부모의 미병합 커밋과 리뷰 범위를 확인하고 부모부터 처리한다. 전환 후 각 PR에서 새 대상의 필수 체크가 실제로 생성되어야 한다.
- [ ] **첫 출시.** `release/<버전>`을 만든 뒤에는 출시 차단 수정만 받는다. release tip CI 통과 → `release/<버전> → main` PR 통과 → 병합된 `main` SHA CI 통과를 기록한다. 출시 PR과 `main → develop` PR은 모두 merge commit으로 병합하고 release 수정 커밋의 조상 관계를 확인한다. 다음 릴리스 기능은 `develop`에 남아 있어야 한다. 그 뒤 사용을 마친 버전 브랜치를 정리한다. 운영 배포는 기존 Owner 절차를 따른다.
- [ ] **복구.** 개발 CI 분류가 틀리면 해당 경로를 전체 검사로 돌리는 수정을 먼저 적용한다. 잘못 등록한 체크가 PR을 막으면 이전 GitHub 설정과 실제 체크 이름을 대조해 바로잡는다. 전환을 되돌릴 때는 대상 PR의 diff를 확인하고 기존 `main` 전체 CI 경로로 복귀한다. 실패한 릴리스 후보는 해당 release 브랜치에서 수정한다.
- [ ] **검증과 인수.** 문서의 링크와 명령, GitHub의 실제 브랜치 규칙을 대조한다. `gh pr checks <번호>`와 Actions 실행 기록으로 작업 push 0회, 일반 문서 PR의 Paper 이미지 작업 0회, release와 main 이벤트당 전체 CI 1회를 재확인한다. Owner가 PR 대상·체크 이름·첫 출시의 병합 순서를 검토한다. 기록에는 PR, base·head·검증 SHA, 이벤트, 실행 URL을 남긴다.

## 계획 작성 시 확인한 범위

임시 Git 저장소에서 버전 분기 후 다음 기능과 출시 수정을 별도로 커밋했다. 위 순서로 병합하자 `main`에는 출시 수정만 추가됐고 `develop`에는 그 수정과 다음 기능이 함께 남았다. 기본 브랜치·보호 상태, 열린 PR, 기존 성공·실패 CI는 GitHub에서 읽어 확인했다. 신규 CI의 실행 시간, GitHub의 병합 차단, 첫 release push와 실제 릴리스 한 주기의 결과는 구현 후 위 체크리스트에 기록한다.
