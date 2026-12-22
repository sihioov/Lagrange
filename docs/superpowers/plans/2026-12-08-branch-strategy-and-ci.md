# Git 브랜치·SemVer·환경별 배포 도입 계획

2026-12-08 Owner가 채택한 정책에 따라 개발은 `develop`에 통합하고, `release/X.Y.Z`에서 QA와 출시 수정을 진행한다. `main`에는 검증된 release와 운영 hotfix를 병합한다. 운영 배포의 시작점은 정확한 `main` 커밋에 붙인 정식 태그 `vX.Y.Z`다. release 브랜치 이름은 QA 동안 고정되며 커밋은 승인된 PR을 통해 전진한다.

| 작업 | 선행 | 변경 범위 | 완료를 판단할 증거 |
|---|---|---|---|
| P1. 버전·빌드 식별 | 현재 기준선 | 버전 계산기, 테스트, 루트 패키지 버전 참조 | 개발·RC·운영 버전이 예시와 일치하고 모든 산출물에서 원본 SHA를 찾을 수 있다. |
| P2. 브랜치별 빌드·테스트 | 현재 기준선. P1과 병렬 가능 | Actions CI, PR 경로 검사, CI 계약 테스트 | 작업 push, 대상별 PR, 통합 브랜치 push가 약속한 작업을 실행한다. |
| P3. 보호 규칙·기존 PR 전환 | P2의 GitHub 체크 확인 | 저장소 규칙, 작업 지침, 검증 런북 | 허용된 QA 수정 PR을 병합할 수 있고 직접 push, 금지 경로, 미승인 PR은 차단된다. |
| P4. Development·QA 배포 | P1과 P2. 활성화 전에 P3 및 환경 준비 | 환경별 workflow·설치 진입점, 빌드 기록 | 격리된 각 환경에서 테스트한 SHA와 실제 실행 이미지가 일치한다. |
| P5. 정식 태그·운영 승격 | P3과 P4 및 정확한 main SHA의 정식 CI | 태그 검증, 비공개 배포 기록·검증기, 기존 Owner 배포 절차 | 승인된 태그가 QA를 거친 정확한 산출물을 지정하고 설치·복구 기록까지 추적된다. |

구현과 검증은 [이슈 #121](https://github.com/sihioov/Lagrange/issues/121)에서 추적한다. P1은 버전 계산과 테스트, P2는 이벤트 라우팅을 소유한다. 공통 CI 파일에서 두 기능을 연결하는 변경은 P4에서 합친다. 이 계획은 개발 도구 작업으로 관리한다. 제품 로드맵의 완료 기준은 [로드맵](../../ROADMAP.md)을 따른다.

## 현재 상태와 전환 조건

- **2026-12-22 상태 메모 (#233):** 1인 Owner + AI 에이전트 운영에 맞춰 브랜치 전략을 2-tier(`develop` → `main`)로 단순화했다. 일상 작업은 `feature/fix/*` → `develop`(Squash), 릴리스 승격은 `develop` → `main` 직접 PR(Merge commit) 후 `vX.Y.Z` 태그와 `release-delivery.yml` 실행, hotfix는 `main` 반영 후 `main` → `develop`(또는 `hotfix/*` → `develop`) 역동기화(Merge commit)로 처리한다. `release/X.Y.Z`는 선택적 하위 호환 경로로만 유지한다(필수 릴리스 흐름 아님).
- 12월 8일 조회한 기본 브랜치는 `main`이다. 원격 `main`과 `develop`은 `2ed08ce`였고, 제품 버전 태그와 `release/*` 브랜치는 없었다. 루트 패키지 버전은 `0.1.0`이다. 아래 `1.2.0`과 `1.2.1`은 예시다.
- [PR #118](https://github.com/sihioov/Lagrange/pull/118)에서 `develop` 대상 PR의 경로별 검사와 `develop-required`를 도입했다. 별도의 [시험 PR #120](https://github.com/sihioov/Lagrange/pull/120)에서 [문서 검사](https://github.com/sihioov/Lagrange/actions/runs/47986450512)는 40초, Paper 이미지 빌드는 0회였다. 이 시험 PR에서 [Web 타입 오류](https://github.com/sihioov/Lagrange/actions/runs/47986790254)는 집계를 실패시켰고 [수정 후](https://github.com/sihioov/Lagrange/actions/runs/47987185016) 통과했다. 이는 **개발 PR**의 기준 측정이다. 작업 브랜치 push의 빌드·테스트는 P2에서 새로 도입한다.
- 앞선 고정 스냅샷 방식을 담은 [PR #119](https://github.com/sihioov/Lagrange/pull/119)는 초안으로 전환했다. [기존 ruleset 28994615](https://github.com/sihioov/Lagrange/rules/28994615)는 현재 `release/*`의 모든 갱신을 막는다. P3에서 새 PR 보호 규칙을 설치·조회한 뒤 이 제한을 해제한다. 기존 `develop-required`, 전체 `required`, Paper 통합 검사와 production 설치 경로는 재사용한다.
- 조회 시 GitHub 협업자 중 push 권한을 가진 계정은 1개였다. 본인은 자신의 PR을 승인할 수 없다. P3의 필수 독립 승인은 승인 가능한 다른 리뷰어를 확보한 뒤 켠다. 그동안 테스트·구현은 진행할 수 있다. 임시 관리자 예외로 검증을 통과 처리하지 않는다. [GitHub PR 리뷰](https://docs.github.com/en/pull-requests/how-tos/review-pull-requests/reviewing-proposed-changes-in-a-pull-request)
- GitHub에 등록된 환경은 `release-delivery` 한 개이며, 배포 ref는 `main`으로 제한되어 있었다. Development·QA 대상 호스트, 접근 주체, 격리 방법, 복구 경로와 운영 승인 주체는 활성화 전에 확인한다. 기존 운영 절차는 비공개 번들의 서명·이미지·커밋을 검증한 뒤 설치한다. [기존 배포 런북](../../runbooks/github-release-delivery.md)
- 12월 8일 Owner 확인 결과 독립 리뷰어는 없고 Development·QA 배포 대상은 미정이다. P3의 필수 승인 활성화와 기존 release 동결 해제, P4의 자동 배포 및 P5의 운영 승격은 보류한다. 이 조건은 PR 작성과 빌드·테스트에는 영향을 주지 않는다.
- 전환 전 `develop@2ed08ce`와 각 PR의 원래 base에 대해 세 점 diff를 대조했다. [#113](https://github.com/sihioov/Lagrange/pull/113)의 head `b976662`는 두 경우 모두 patch-id `418c745b`, [#95](https://github.com/sihioov/Lagrange/pull/95)의 head `061b72c`는 `9d541b91`이었다. 두 PR의 대상과 기존 리뷰는 유지했다. 실제 전환 시 최신 head, 리뷰와 종속 PR을 다시 확인한다.

## 브랜치와 병합 계약

| 소스 | 시작점 | 허용하는 대상과 용도 |
|---|---|---|
| `feature/{issue-id}-{description}` | `develop` | `develop`에 신규 기능 통합 |
| `fix/{issue-id}-{description}` | `develop` 또는 특정 `release/X.Y.Z` | 처음 선택한 대상에 일반 수정 또는 QA 수정 반영 |
| `release/X.Y.Z` | 범위 확정 시점의 `develop` SHA | QA·버그 수정·배포 안정화만 허용. 완료 후 `main`에 승격하고 `develop`에도 수정 동기화 |
| `hotfix/{issue-id}-{description}` | `main` | 긴급 수정을 `main`에 반영하고 `develop` 및 영향받는 활성 release에 전파 |

신규 작업은 GitHub 이슈 번호를 이름에 넣는다. 예시는 `feature/123-report-filter`, `fix/124-report-timeout`, `hotfix/125-startup-error`다. CI는 PR의 실제 head와 base를 검사한다. Git은 브랜치의 최초 분기점을 영구 기록하지 않으므로 fix의 원래 대상은 이슈나 PR에 기록하고 diff와 함께 확인한다. release에 들어가는 수정의 성격과 어떤 활성 release가 hotfix의 영향을 받는지는 코드 리뷰에서 판단한다.

일반 작업 PR은 squash 또는 rebase 방식을 권장한다. GitHub의 Rebase and merge는 새 SHA를 만들 수 있으므로 배포 기록에는 실제로 병합된 SHA를 남긴다. release와 hotfix 동기화는 merge commit을 허용한다. `develop`이 앞서 최신 base 조건을 만족하지 못할 때는 **대상에서 임시 동기화 브랜치를 만들어** 병합할 소스의 검증된 SHA를 가져온 뒤 대상에 PR을 연다. 예를 들어 `fix/125-sync-hotfix-release-1-2-0`의 대상은 `release/1.2.0`이다. 일부 수정만 적용해야 하는 다른 release에는 실제 병합된 수정 커밋을 `cherry-pick -x`하고 원본 PR을 연결한다. 일반 작업 브랜치는 병합과 종속 PR 처리가 끝나면 삭제한다. release와 hotfix는 필요한 동기화·정식 배포·종속 PR 처리를 마친 뒤 삭제한다. 지속적인 유지보수가 필요한 release는 유지한다. [GitHub 병합 방식](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/about-merge-methods-on-github)

## P1. SemVer와 빌드 출처

- [x] 루트 [package.json](../../../package.json)을 개발 중 목표 버전의 기준으로 사용한다. 공개 API·호환성 계약을 기준으로 비호환 변경은 MAJOR, 호환 기능 추가는 MINOR, 호환 수정은 PATCH를 올린다. 출시 브랜치의 `X.Y.Z`, 선택한 제품 버전, 정식 태그가 서로 일치하는지 검사한다. hotfix의 다음 PATCH는 현재 배포된 태그와 이미 점유한 버전을 확인해 정한다.
- [x] 공통 버전 계산기에 단계, 목표 버전, QA 후보 번호, 체크아웃한 전체 SHA를 전달한다. 개발은 `1.2.0-dev+g1b093af2`, QA는 `1.2.0-rc.1+g2c093af3`, 운영은 태그 `v1.2.0`과 표시값 `1.2.0+g3d093af4`를 사용한다. Git 태그의 `v`는 표기 접두사다. 브랜치에는 해시를 넣지 않는다. 모든 빌드에 전체 소스 SHA와 실행 ID·시도 번호를 별도로 기록한다. 컨테이너는 이미지 ID/digest로 식별하고 `+`가 들어간 SemVer 문자열은 이미지의 version 레이블과 배포 기록에 넣는다.
- [x] QA를 발행할 때 버전별 후보 번호를 한 번 부여해 SHA와 함께 기록한다. 같은 후보의 재시도는 같은 RC 번호를 사용하고 새 후보는 다음 번호를 사용한다. 동시 발행과 같은 버전의 재요청을 테스트한다. 빌드 메타데이터는 SemVer 순위에 영향을 주지 않는다. [SemVer 2.0](https://semver.org/lang/ko/)
- [x] 현재 미병합 `feat/ci-build-version`의 표시 버전 코드는 재사용 여부를 검토한다. 빌드 시점에 구운 RC 문자열과 운영 표시값을 구분해, 라벨을 바꾸기 위해 검증된 이미지를 다시 굽는 일을 피한다.
- [ ] **검증.** 예시 세 개를 왕복 검증하고 `rc.01`, 잘못된 SHA, 브랜치/태그 버전 불일치를 거부한다. 비배포 테스트에서 입력 SHA, 버전 출력과 생성한 시험 manifest를 대조한다. 하나의 후보를 재시도했을 때 새 RC나 제품 태그가 추가된 건수는 0이어야 한다. 공통 CI 실행 요약과 실제 산출물의 대조는 P4에서 한다.

로컬 검증(`ae9ab4a`): 12개 테스트가 커밋된 패키지 버전, 개발·RC·정식 버전, Git 태그와 main 이력, 변경된 브랜치의 재실행, 동시 RC 배정을 확인했다. 기존 `feat/ci-build-version`은 실행 번호·시도 번호를 제품 표시 버전에 쓴다. 새 계산기는 실행 번호를 별도 필드에 보존하고 제품 버전은 SHA에 연결한다.

## P2. 브랜치별 CI와 병합 경로

| 이벤트 | Build 및 Test | 배포 |
|---|---|---|
| `feature/*`, `fix/*` push | 변경 패키지의 빌드와 테스트. 공통·미분류 변경도 Paper 전용 작업 3개를 건너뛴다. 전체 Paper는 수동 실행 가능 | 없음 |
| `hotfix/*` push | 변경 패키지의 빌드와 테스트. 공통·미분류 변경은 전체 CI | 없음 |
| `develop` 대상 PR | 제안된 병합 결과의 변경 범위 검사, `develop-required` | 없음 |
| `develop` push | 병합된 정확한 SHA 빌드·테스트 | Development |
| `release/X.Y.Z` 생성 및 업데이트 push | 정확한 release SHA 전체 빌드·테스트, QA 후보 기록 | QA |
| `release/X.Y.Z` 또는 `main` 대상 PR | 허용된 소스 검증 및 제안된 병합 결과 전체 CI, `required` | 없음 |
| `main` push | 정확한 SHA의 전체 CI와 기존 Research smoke | 없음 |
| 정식 `vX.Y.Z` 태그 | 태그가 가리키는 정확한 SHA의 빌드·테스트, main CI와 QA 증거 대조 | 승인된 Production 승격 |

- [x] [ci.yml](../../../.github/workflows/ci.yml), [develop-ci.yml](../../../.github/workflows/develop-ci.yml), [CI 계약 테스트](../../../scripts/ci/test_ci_contract.py)를 변경한다. 작업 push의 빠른 경로에도 실제 build 및 test 명령을 둔다. 작업 push와 PR은 각각 소스 SHA와 합쳐질 결과를 검증한다. 같은 이벤트·SHA에서 전체 CI가 중복 실행되지 않도록 한다.
- [ ] release 최초 생성은 지정된 `develop` SHA에서 이뤄졌는지 대조한다. 대상별 PR 전용 경로 체크를 필수 집계와 함께 요구한다. push가 생성하는 CI와 이름을 분리하고, 해당 PR의 현재 merge ref에서 실행됐는지 확인한다. 보호 대상에서 안정적인 이름의 집계가 생성되고 잘못된 소스, 선택된 검사의 실패·취소·누락이 병합을 막게 한다. 경로 검사와 검증 대상 코드를 분리한다. PR은 캐시 복원 전용으로 두고 새 push 대상에 기존 캐시 쓰기·배포 권한이 상속되지 않게 한다.
- [ ] 도입 PR을 현행 전체 CI로 `main`에 병합한 뒤, 최신 `develop`에서 `fix/{issue-id}-sync-ci`를 만들어 검증된 `main`을 병합한다. 이 전환 PR을 `develop`에 반영해 새 workflow와 `main` 이력을 함께 가져온다. 두 브랜치에 해당 workflow가 있는지 확인하고 `develop`에서 시험 release를 만든다. 최초 push 검사는 push된 SHA의 workflow를 사용한다.
- 대상 base에 경로 검사 workflow가 처음 들어가는 PR은 설치 상태 `pr-route-installation`으로 표시한다. 이후 PR은 대상에 이미 들어간 정책으로 검사한다. GitHub 보호 규칙에는 `pr-route-main`, `pr-route-develop` 또는 `pr-route-release` 중 해당 대상의 이름을 지정한다. 설치 상태는 필수 경로 검사를 충족할 수 없다.
- [ ] **검증.** 이벤트·소스·대상·삭제·재시도 표에 대한 계약 테스트와 actionlint를 실행한다. GitHub 시험 PR에서 허용된 `fix → release`의 빨강→초록, 작업 push CI가 이미 초록인 `feature → release/main` 거부, `hotfix → main`과 후속 동기화를 확인한다. 작업·PR 이벤트의 환경 배포 건수는 0, push당 의도한 전체 CI는 최대 1회다. 기존 40초 문서 PR과 신규 작업 push의 실행 시간·무거운 작업 수를 따로 기록한다.

로컬 통합 검증(`3a8b6a2`): CI·PR 경로·버전·태그·캐시 관련 테스트 158개와 변경한 Actions workflow 4개의 actionlint가 통과했다. 태그 검증기의 읽기 전용 조회로 `2ed08ce`의 [main CI 실행 47985891263](https://github.com/sihioov/Lagrange/actions/runs/47985891263), 시도 1의 `required`·`paper-image-integration` 성공을 확인했다. 브랜치별 GitHub 실행과 실제 병합 제어는 별도 검증 항목이다.

[도입 PR #122](https://github.com/sihioov/Lagrange/pull/122)의 첫 호스팅 실행은 작업 push와 PR을 각각 수신했고 [첫 설치 검사](https://github.com/sihioov/Lagrange/actions/runs/48014153344)가 성공했다. 호스팅 pytest에서 발견한 모듈 import 오류를 수정했다. 이후 독립 코드 리뷰를 반영한 `5218b39`에서 로컬 `scripts/ci` 전체 pytest 218개 통과, 3개 건너뜀과 workflow 6개 actionlint 통과를 확인했다. 릴리스 분기 검사는 같은 SHA의 develop push가 분기 실행 시각까지 접수됐는지, 그 실행의 `full-ci / required`가 통과했는지 확인한다.

## P3. 보호 규칙과 전환

- [ ] 명명된 GitHub Actions 체크가 실제 이벤트에 나타난 뒤 `main`, `develop`, `release/*`에 PR·독립 리뷰·필수 체크를 적용한다. 직접 push와 force push를 막고 버전 브랜치 최초 생성은 허용한다. 승인 가능한 두 번째 계정과 유효한 리뷰로 병합되는지 먼저 확인한다. 새 release 보호를 조회한 뒤 기존 고정 스냅샷 제한만 해제한다. 정책 전환용 PR은 새 소스 제한을 켜기 전에 병합하고, 이후부터 허용 경로를 적용한다.
- [ ] 정식 태그의 생성 권한은 릴리스 담당자에게 한정한다. 생성 규칙과 기존 태그의 갱신·삭제 금지 규칙을 나눠 발행 권한으로 태그를 덮어쓸 수 없게 한다. 테스트용 저장소에서 먼저 적용해 태그 생성, 재사용, 이동, 삭제를 검증한다. [GitHub ruleset 규칙](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)
- [ ] [작업 지침](../../../AGENTS.md)과 [검증 런북](../../runbooks/development-verification.md)에 반영한다. 열린 PR을 다시 조회해 base 변경 전후 diff·리뷰·상위 브랜치를 비교한다. 기존 [#113](https://github.com/sihioov/Lagrange/pull/113)과 [#95](https://github.com/sihioov/Lagrange/pull/95)의 기존 이름도 전환 대상으로 추적한다. 기존 이름이 차단되는 PR은 기여자와 확인해 같은 변경의 새 이름·대체 PR을 만들고, 기존 리뷰와 종속 관계를 연결한 뒤 이전 PR을 닫는다. 이전 [시험 PR #120](https://github.com/sihioov/Lagrange/pull/120)은 소유한 시험 ref와 함께 정리한다.
- [ ] **검증.** 폐기 가능한 release 브랜치에서 직접 갱신·force push는 거부되고 리뷰받은 QA 수정은 병합되는지 확인한다. 미승인·실패 PR의 병합 가능 건수와 보호 공백은 0이어야 한다. 이전 규칙과 복구 절차를 먼저 보관한다.

## P4. Development와 QA 배포

- [ ] 기존 호스팅 검증 잡과 개발·QA 런타임의 실제 인프라를 구분한다. 환경별 목적지, 접근 주체, 테스트 데이터, 시크릿, 동시 배포 제한과 롤백 대상을 정한 후 GitHub 환경을 사전 생성한다. 일상 자동 배포는 `develop` push가 Development, `release/*` push가 QA를 대상으로 한다. P5의 정식 태그가 최종 이미지의 QA를 요청할 수 있는 별도 검증 경로도 지정한다. PR 검증에는 배포 권한을 주지 않는다.
- [ ] 실제 비배포 빌드의 CI 요약과 산출물에서 P1의 전체 SHA와 버전을 대조한 뒤, 빌드 식별자·이미지 ID/digest·서명된 manifest를 환경 배포 기록에 연결한다. QA 설치와 smoke가 성공한 정확한 산출물을 승격 가능한 후보로 기록한다. 느린 이전 실행이 최신 배포를 덮어쓰지 않도록 하고 재시도 시 같은 배포를 중복 실행하지 않는다.
- [ ] **검증.** 격리 환경에서 기능 PR 병합, release 분기, QA 수정 PR 병합을 수행한다. 각 push의 실행 수, 배포 대상, 실행 중인 digest, smoke, 직전 산출물로의 복구를 확인한다. 같은 SHA 재시도와 역순 완료에서 중복·역행 배포는 0건이어야 한다.

Development push에서 Paper 통합이 성공하면 13개 이미지의 실제 ID·revision을 버전, 전체 SHA와 실행 번호에 연결해 메타데이터 파일과 CI 요약을 남긴다(`3d5f944`). fixture와 SHA 대조를 로컬에서 확인했다. 실제 Development·QA 설치와 digest 승격은 환경 지정 후 검증한다.

## P5. 정식 태그로 Production 승격

- [ ] 보호된 정식 태그를 실제 병합된 `main`의 선정 SHA에 발행한다. `v1.2.1` hotfix도 같은 경로를 따른다. `main` 병합 후 운영 배포까지 시간차가 있으므로 실제 운영 기준은 **성공한 배포 기록의 태그·SHA·digest**다. 긴급 수정 전에 `main`과 운영 태그의 차이를 확인해 미배포 변경이 함께 나가는지 검토한다.
- [ ] 태그의 커밋을 해석해 신뢰된 발행 주체, SemVer 정식 버전, main 이력, 정확한 SHA의 `ci.yml`·`required`·`paper-image-integration` 성공을 대조한다. 태그 시점의 빌드·테스트와 기존 main CI 증거를 함께 기록한다. 정식 버전과 일치하지 않는 태그에는 운영 권한을 주지 않는다.
- [ ] merge commit 때문에 RC와 `main`의 SHA가 달라지면 **정식 태그 파이프라인에서 최종 main SHA의 산출물을 격리된 QA에 설치·검증**한다. 일상 QA 배포와 충돌하지 않는 슬롯 또는 배포 잠금을 사용한다. 운영에는 QA를 통과한 이미지 digest를 그대로 전달한다. 태그 빌드에서 이미지를 새로 만들거나 digest가 달라지면 새 이미지에 대해 서명·설치·smoke를 다시 확인한다. 소스 트리가 같다는 사실만으로 기존 QA 기록을 다른 이미지에 붙이지 않는다.
- [ ] 현재 [수동 빌더](../../../.github/workflows/release-delivery.yml), [CI·영수증 검증기](../../../scripts/ci/release_delivery.py), [호스팅 빌더 신원 검사](../../../scripts/ops/lib/hosted-release-build-policy.py), GitHub 환경은 `main` 전용이다. 태그 이벤트에서 승인과 출처 검증을 거쳐 기존 신뢰 경로로 승격하도록 연결한다. 태그 처리 전에 `main`이 전진해도 태그의 SHA를 고정해 사용하며, 기존 빌더가 그 SHA를 지원하지 않으면 배포를 멈춘다. 게시자, 온라인 반입, 격리 VM의 오프라인 검증에 같은 출처 규칙을 적용한다. 새 태그용 번들과 기존 main 서명의 번들을 각각 게시·반입·오프라인 검증하는 회귀 시험으로 이전 설치와 롤백도 확인한다. 기존 비공개 불변 번들의 ID를 보존한다. 발행·운영 설치는 기존 Owner 통제와 운영 빌드 자원 정책을 따른다. Paper는 CLOSED 및 `ENABLE=false`를 유지한다.
- [ ] **검증.** 격리된 태그 리허설에서 정상 릴리스와 hotfix를 각각 재현한다. 변조/재사용된 태그, 다른 SHA, QA digest 불일치, Paper 검사 누락은 운영 단계 전에 실패해야 한다. 동일 태그 재실행 시 설치 중복은 0건, 동일 산출물 승격 시 운영 이미지 재빌드는 0건이어야 한다. 실제 첫 운영 증거는 Owner가 승인한 정식 배포에서 기록한다.

## 리뷰에서 확인한 범위

임시 Git 저장소에서 release를 분기한 뒤 `develop`에 다음 기능을 추가하고, QA 수정과 운영 hotfix를 별도로 병합했다. QA 수정은 `main`에 도달했고 다음 기능은 `develop`에만 남았다. 영향받은 다른 release에는 hotfix만 전파했다. SemVer 파서로 예시 세 값, `dev < rc.1 < 정식`, 메타데이터가 다른 동일 버전의 동순위, 잘못된 `rc.01` 거부를 확인했다. 새 브랜치 규칙의 실제 병합 제어와 환경별 배포는 P3~P5의 인수 항목이다.
