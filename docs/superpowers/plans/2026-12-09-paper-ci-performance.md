# Paper CI 대기 시간 단축 작업계획

2026-12-09 작성. 첫 PR에서 `api-server`, `research-worker`, `recommendation-runner`의 빌드 시간을 세분화한다. 두 번째 PR은 측정으로 설명되는 비용 하나를 줄인다. 최종 지표는 GitHub Actions 실행 생성부터 `required` 완료까지의 경과 시간이다.

| 순서 | 착수 조건과 결과 | 주요 변경 파일 |
| --- | --- | --- |
| PR 1 · Rust 빌드 측정 | 최신 `develop`에서 시작한다. 세 바이너리의 컴파일 단위별 시간과 러너 자원 관측을 한 실행에서 읽을 수 있다. | `scripts/ops/lib/release-build-layout.sh`, `scripts/ops/build-paper-fixture-images.sh`, `scripts/ops/test_paper_fixture_images.py`. CI 전달과 검증에는 `.github/workflows/ci.yml`, `scripts/ci/test_ci_contract.py`를 사용한다. |
| PR 2 · 비용 하나 절감 | PR 1의 호스팅 결과를 확인한 뒤 분기한다. 아래 선택표에서 고른 경로만 구현한다. | 캐시 후보는 이미지 빌더와 CI, 코드 후보는 측정된 크레이트의 `Cargo.toml` 또는 소스와 해당 테스트로 범위를 정한다. |
| PR 3 · 선택적 러너 절감 | PR 1·2와 독립이다. Owner가 `main` push의 자동 조기 결과를 수동 실행으로 바꾸기로 결정하면 별도의 `develop` 브랜치에서 진행한다. | `.github/workflows/ci.yml`, `scripts/ci/test_ci_contract.py`, `docs/runbooks/development-verification.md` |

번호는 예정된 작업 순서다. 구현 시 GitHub 이슈 번호를 작업 브랜치에 붙인다. 정책 기준은 `develop`의 `2df6cd8`이다. 구현을 시작할 때 기준 브랜치와 워크플로 변경분을 다시 확인한다. [브랜치 절차](../../runbooks/development-verification.md#branches-and-pull-requests) · [기존 개발 효율 계획](2026-10-13-development-efficiency.md)

## 실측 기준선

조사 시점에 성공한 최근 `main` push 5건과 PR 5건 중 재실행을 제외한 7건에서 Paper가 마지막 필수 작업이었다. Paper 작업 중앙값은 **1시간 42분 27초**였다. 다른 필수 작업이 모두 끝난 뒤 Paper만 기다린 시간은 중앙값 **1시간 12분 50초**, 최솟값 **48분 42초**였다. 표본은 PR 3절에 연결한 main push 4건과 다음 PR 실행 3건이다. [PR 실행 1](https://github.com/sihioov/Lagrange/actions/runs/47972944697) · [실행 2](https://github.com/sihioov/Lagrange/actions/runs/47911586773) · [실행 3](https://github.com/sihioov/Lagrange/actions/runs/47799684538)

같은 커밋 `f00dff58`을 빌드한 두 작업은 검증 대상 실행 파일 4개의 SHA-256과 관측 가능한 Cargo 12개 호출의 컴파일·재사용 건수가 일치했다. 두 작업의 Paper 소요 시간은 **2시간 19분 45초**와 **1시간 37분 12초**였다. 그중 세 바이너리의 Cargo 호출 합계는 각각 **79분 51초**와 **55분**이었다. 첫 `api-server` 빌드는 두 번 모두 `Compiling` 539건, `Fresh` 0건이었다. 이 기록에는 크레이트별 시간과 CPU·I/O 대기의 원인이 없다. [main 빌드](https://github.com/sihioov/Lagrange/actions/runs/48041535754/job/147391820616) · [작업 브랜치 빌드](https://github.com/sihioov/Lagrange/actions/runs/48041612204/job/147392191113)

## PR 1 · 세 바이너리의 빌드 시간 측정

- [x] 착수 시 기준 커밋의 성공 실행을 고른다. 실행 ID·시도 번호·이벤트·실제 체크아웃 SHA·러너 이미지와 Paper 시작 대기를 남긴다. 기존 `PRODUCE_BIN`과 Cargo 관측을 재사용한다.
- [x] 기존 `ci.yml` 수동 실행에 기본값이 꺼진 진단 입력 `paper_build_timings`를 추가한다. 전체 Paper 작업에서만 선택값을 읽고, 환경을 초기화하는 `env -i` 경계 너머로 진단 선택만 명시적으로 전달한다. 운영 빌드와 공식 산출물의 검증에는 기존 입력을 사용한다.
- [x] 위 표의 빌드 스크립트에서 D1의 `api-server`, D6의 `research-worker`, D2의 `recommendation-runner`에 해당하는 실제 컴파일 호출을 식별한다. 같은 바이너리의 후속 산출물 조회에는 중복으로 시간을 부여하지 않는다.
- [x] 진단 모드에서 고정된 Rust 도구의 Cargo timings를 수집한다. 빌드 단위 이름·소요 시간·겹쳐 실행한 구간과 기존 `Fresh`·`Compiling` 수를 요약한다. 단위별 시간을 모두 더한 값을 경과 시간으로 쓰지 않는다. [Cargo timings 사용법](https://doc.rust-lang.org/cargo/reference/timings.html)
- [x] 같은 구간의 CPU 사용량, I/O 대기, 메모리 압력을 기록하고 측정 범위가 호스트인지 빌더인지 표시한다. 다운로드 또는 링크 시간을 독립적으로 잴 수 있을 때만 별도 항목으로 쓴다. 나머지는 `unavailable`로 남긴다.
- [x] 측정값은 입력·바이너리·기존 빌드 증거와 분리한다. CI 요약에는 정해진 수의 항목만 출력하고 원본 Cargo 출력·환경변수·사설 경로는 제외한다. 측정 누락은 요약에 표시한다. 원래 빌드 실패·취소·시간 제한과 증거 검증 결과는 그대로 전달한다.
- [x] **로컬 검증.** 기존 `ProducerObservationTests`에 정상, 누락, 중복 호출, 출력 실패 사례를 추가한다. 기존 `PaperGenuineWorkflowTests`로 필수 작업·시간 제한·부분 빌드 경계를 확인한다. CI의 고정 의존성 `PyYAML==6.0.2`가 설치된 Python 환경에서 저장소 루트를 기준으로 실행한다.

  ```bash
  python3 -m unittest scripts.ops.test_paper_fixture_images.ProducerObservationTests scripts.ci.test_ci_contract.PaperGenuineWorkflowTests -v
  ```

- [x] **호스팅 검증.** 같은 후보 SHA에서 `paper-image-integration` 전체 실행 두 건을 비교한다. 동일 이벤트·러너 등급으로 진단을 켠 실행 1건과 끈 실행 1건을 확보한다. 조건이 맞는 기존 실행을 먼저 쓴다. 비교할 실행이 없으면 고정된 후보 브랜치의 `ci.yml`을 `paper_build_timings=false`와 `true`로 각각 수동 실행하고 실제 체크아웃 SHA를 대조한다. 3개 대상 모두에서 컴파일 시간을 해당 호출에 연결하고 `required` 및 아래 공통 증거를 확인한다. 진단을 켜야만 빌드가 성공하거나 결과 해시가 달라지면 PR 2로 진행하지 않는다.
- [x] **측정 비용.** 요약 생성·수집에 쓴 시간과 러너 조건을 함께 기록한다. 수집이 빌드 제한 시간을 소진하거나, 관측 비용이 후보의 절감량을 가릴 때는 진단을 수동 실행에 한정한다. 최적화 성능은 진단을 끈 상태에서 비교한다.

### PR 1 실행 기록

- [PR #132](https://github.com/sihioov/Lagrange/pull/132)의 후보는 `8897ca5d62b411efa7531c80745c69f7d56662a6`이다. Paper fixture와 CI 계약 테스트 182개를 통과했다. [진단을 켠 전체 CI](https://github.com/sihioov/Lagrange/actions/runs/48200490883)가 통과했다.

- 착수 브랜치는 `feature/130-paper-build-timings`, 기준은 `develop`의 `2df6cd8f5a30e86557254bd9a10182061359f06a`다. 이 SHA의 성공한 push 실행(시도 1)은 문서 검사만 선택했다. 해당 SHA의 Paper 대기·실행 시간은 측정할 수 없다. [이슈 #130](https://github.com/sihioov/Lagrange/issues/130) · [기준 실행](https://github.com/sihioov/Lagrange/actions/runs/48121450592)
- 참고용 전체 실행은 `main` push 48041535754, 시도 1이다. 실제 체크아웃은 `f00dff584a9543ca9566ec3e2ed6bbebc616e15e`, 러너는 `ubuntu-24.04` 이미지 `20261129.29.1`이었다. 실행 생성부터 Paper 시작까지 3초, Paper 실행 2시간 19분 45초, 생성부터 `required` 완료까지 2시간 19분 52초였다. [Paper 실행](https://github.com/sihioov/Lagrange/actions/runs/48041535754/job/147391820616) · [required](https://github.com/sihioov/Lagrange/actions/runs/48041535754/job/147472134199)
- 수동 진단 요약은 각 Cargo 호출에서 가장 오래 걸린 단위 5개의 시작·종료·소요 시간과 둘 이상 실행 중이던 총 경과 시간을 표시한다. CPU·I/O 대기·메모리 some PSI는 BuildKit이 실행되는 Linux 호스트 전체 값이다. `collection_ms`는 빌더의 구간 앞뒤 수집, `summary_generation_ms`는 원본을 읽고 요약 행을 만드는 데 걸린 시간이다. Cargo 자체의 계측 비용과 BuildKit 전송 시간은 이 두 값에 포함되지 않는다.

- 진단 디렉터리를 준비할 수 없으면 원래 Cargo 명령을 사용한다. Cargo가 자체 HTML 보고서 생성 중 실패해 0이 아닌 코드를 반환하면 그 실행도 실패로 기록한다. 종료 후 요약 쓰기에 실패하면 기존 빌드 결과를 전달한다. [Cargo 1.97.1 오류 처리](https://github.com/rust-lang/cargo/blob/c980f4866141969fab6254a680546a277789d6f0/src/cargo/core/compiler/job_queue/mod.rs#L876-L885)

- Chromium off lane에서 #132 PR 검사와 #133 브랜치 push가 같은 Daily 추천 새로고침 테스트의 595행에서 실패했다(각 169/170 통과). 같은 #132 후보의 수동 실행과 브랜치 push는 Web 검사를 통과했다. 별도 [이슈 #134](https://github.com/sihioov/Lagrange/issues/134)에 실패 근거를 기록했다. Paper 진단·대조 판정은 각 실행의 실제 결과를 따른다.

- #132 PR의 경량 Paper는 통과했다. 같은 PR의 workspace 검사에서 market-data 실패 주입 테스트가 잠금을 다시 획득할 때 `WouldBlock`을 반환했다. 수동 진단과 후보 브랜치 push의 workspace 검사는 통과했다. [경량 Paper](https://github.com/sihioov/Lagrange/actions/runs/48200492995/job/147951377603) · [이슈 #135](https://github.com/sihioov/Lagrange/issues/135)

- 후보 `8897ca5`의 브랜치 push(48200465016, 시도 1)에서 기본 경로가 통과했다. 실제 체크아웃이 후보 SHA와 일치했고 서비스 이미지 13개, 공식 ELF 해시 4개, 라이프사이클 13건 PASS를 확인했다. 러너는 `ubuntu-24.04` 이미지 `20261129.29.1`, 시작 대기 17초, Paper 1시간 36분 13초, 생성부터 required 완료까지 1시간 36분 36초였다. 수동 진단의 비교 기준은 같은 이벤트로 별도 실행한다. [Paper](https://github.com/sihioov/Lagrange/actions/runs/48200465016/job/147951292754) · [required](https://github.com/sihioov/Lagrange/actions/runs/48200465016/job/147996943213)

두 수동 실행은 같은 후보 `8897ca5`를 체크아웃했다. 모두 `workflow_dispatch`의 첫 시도였고, 러너는 `ubuntu-24.04` 이미지 `20261129.29.1`이었다. 각각 서비스 이미지 13개의 리비전과 이미지 ID, 서로 다른 라이프사이클 사례 13건의 PASS, 공식 실행 파일 4개의 SHA-256 일치를 확인했다.

| 진단 | 생성 → Paper 시작 | Paper 소요 | 생성 → required 완료 | 호스팅 근거 |
| --- | ---: | ---: | ---: | --- |
| 켬 | 4초 | 2시간 1분 4초 | 2시간 1분 15초 | [Paper](https://github.com/sihioov/Lagrange/actions/runs/48200490883/job/147951277439) · [required](https://github.com/sihioov/Lagrange/actions/runs/48200490883/job/148007851789) |
| 끔 | 4초 | 1시간 38분 53초 | 1시간 39분 2초 | [Paper](https://github.com/sihioov/Lagrange/actions/runs/48217287296/job/148008269400) · [required](https://github.com/sihioov/Lagrange/actions/runs/48217287296/job/148050747587) |

| Cargo 호출 | 진단 켬 (초) | 진단 끔 (초) | Fresh / Compiling (두 실행 동일) | 진단에서 가장 오래 걸린 단위 |
| --- | ---: | ---: | ---: | --- |
| D1 `api-server` | 1599.633 | 1384.772 | 0 / 539 | `polars-core` 380.19초 |
| D6 `research-worker` | 1047.689 | 948.389 | 361 / 109 | `polars-core` 378.03초 |
| D2 `recommendation-runner` | 1189.201 | 1019.513 | 449 / 70 | `polars-core` 393.47초 |

세 호출 모두 단위 이름과 실행 구간을 확보했다. 상위 단위의 Cargo target 표기는 `unavailable`이었다. 호스트 CPU 사용률은 50.36~50.38%, I/O 대기는 0.22~0.27%, 메모리 some PSI 누적 대기는 0~41,957µs였다. 빌더의 수집 처리에 호출당 1.13~1.40ms, 요약 생성에 3~5ms가 들었다. Cargo 보고서 작성과 BuildKit 전송 비용, 다운로드와 링크의 독립 시간은 산정할 수 없다. 두 실행의 `required` 경과 시간은 22분 13초 차이가 났다. 표본이 한 쌍이라 이 차이에서 계측 비용과 러너 편차를 분리할 수 없다.

| 공식 실행 파일 | 두 실행의 SHA-256 |
| --- | --- |
| `api-server` | `a4cf5102b014ab9b018a3555c72a3863bae5a2a418b1fc614a445bb9feb01082` |
| `paper-runner` | `64fbf948bc8e04657133c30ab75d9cee2f21865e94a0ae8843871c6d057356d7` |
| `owner-beta-paper-ops-native` | `83c54529d637063a56c4c08568196a61dcbf0169daf12d2325ee821dbfc9ac2d` |
| `owner-beta-simulation-runner` | `f1cd3f407a784c34e9c1512e6189cac08ea3495824dd1fa4a3e5b6be63df14e9` |

- #132 PR 첫 시도는 병합 테스트 커밋 `8d72aeeb`의 [전체 Paper](https://github.com/sihioov/Lagrange/actions/runs/48200492995/job/147951377745)에서 이미지 13개·공식 ELF 4개·라이프사이클 13건 PASS를 확인했다. Web과 workspace 실패로 PR 집계는 실패했고, 시도 2에서 해당 [Web](https://github.com/sihioov/Lagrange/actions/runs/48200492995/job/148017827636)·[workspace](https://github.com/sihioov/Lagrange/actions/runs/48200492995/job/148017826944) 작업이 모두 통과했다. 이 시도의 [required](https://github.com/sihioov/Lagrange/actions/runs/48200492995/job/148033728205)와 [develop-required](https://github.com/sihioov/Lagrange/actions/runs/48200492995/job/148033777371)도 통과했다. #133 브랜치 push의 같은 Web 사례는 재실행에서 [Web](https://github.com/sihioov/Lagrange/actions/runs/48202223014/job/148009051381)과 [branch-push-required](https://github.com/sihioov/Lagrange/actions/runs/48202223014/job/148013793600)가 통과했다.

## PR 2 · 측정 결과로 한 가지 실험 선택

| PR 1에서 확인한 비용 | 첫 실험과 변경 범위 |
| --- | --- |
| 공개 패키지 다운로드 | `api-server`에서 `Cargo.lock` 체크섬이 일치하는 공개 `.crate` 파일을 빌더에 미리 공급한다. 복원·검증·전송까지 잰다. 기존 허용 경로를 벗어나는 저장소가 필요하면 캐시 범위를 먼저 결정한다. |
| 외부 의존성 컴파일 | `api-server` 하나로 컴파일 결과 재사용을 시험한다. Paper 작업 간 컴파일 캐시는 새 허용 범위이므로 Owner가 저장 대상과 신뢰 경계를 채택한 뒤 구현한다. 도구체인·빌더 이미지·플랫폼·프로필·기능·잠금 파일을 키에 반영한다. 처음 실행되는 Cargo 캐시 검사가 가져온 결과를 실제로 사용할 수 있는지도 확인한다. |
| 내부 크레이트 또는 링크 | 가장 오래 걸린 단위 하나를 골라 사용하지 않는 의존성이나 기능, 또는 입증된 링크 비용을 줄인다. 변경한 패키지의 기능 테스트와 공식 빌드 증거를 확인한다. |
| 자료 부족 또는 러너 편차만 관측 | 해당 구간의 관측을 다음 정규 실행에서 보완한다. 개선량을 미리 산정하지 않는다. |

**2026-12-09 실험 선택 · Owner 승인.** 첫 `api-server` 빌드의 외부 의존성 컴파일을 선택했다. 두 실행 모두 Fresh 0건, Compiling 539건이었고, 진단에서 `polars-core` 한 단위가 380.19초 걸렸다. 다른 단위와 겹쳐 실행되므로 이 시간만큼 전체 CI가 단축된다고 추정할 수 없다.

Owner가 승인한 캐시는 전체 Paper 작업의 D1 `api-server`용으로 한정한다. 같은 도구체인·빌더 이미지·플랫폼·프로필·기능·잠금 파일에서 빌드한 공개 레지스트리 의존성의 컴파일 산출물과 재사용에 필요한 메타데이터만 대상으로 한다. 첫 실험의 쓰기는 신뢰된 동일 저장소 수동 실행이 성공한 뒤, 캐시가 비어 있거나 정확히 일치하는 키가 없을 때로 한정한다. PR에는 쓰기 권한을 주지 않는다. 전체 Cargo target 디렉터리, 빌더 상태 기록, 프로젝트 산출물, 최종 ELF, 검증 영수증, 비밀값은 제외한다. Paper는 실행마다 새 비공개 빌더를 만들고 이전 상태를 증명할 수 없으면 release 산출물을 정리한다. 이 검사를 그대로 통과한 뒤 D1에서 외부 산출물을 실제로 재사용하는지 먼저 검증한다. [Paper 빌더](../../../scripts/ops/build-paper-fixture-images.sh) · [빌드 검증](../../../scripts/ops/lib/release-build-layout.sh)

첫 후보는 공개 크레이트 `polars-core`의 컴파일 결과만 재사용한다. [실험 이슈 #136](https://github.com/sihioov/Lagrange/issues/136)

진단을 끄고 동일 후보에서 빈 캐시와 복원된 캐시로 각 1회 실행해 Fresh·Compiling, D1 시간, Paper와 `required` 경과 시간, 산출물 해시를 비교한다.

- [x] **구현 범위.** 고른 행, 예상되는 관측 변화, 변경 파일, 복구 방법을 PR 본문에 적는다. 캐시 후보는 PR 읽기 전용과 신뢰된 성공 실행의 저장 정책을 따른다. 캐시 누락·손상 시 정상적인 빈 캐시 빌드로 복귀한다. 빌드 증거와 공식 테스트는 매번 새로 생성한다. [호스팅 캐시 정책](../../runbooks/development-verification.md#hosted-cache-policy-and-evidence)
  실험 입력은 `paper_d1_cache=true`다. D1 전용 rustc 래퍼는 공개 `polars-core` 0.54.4의 라이브러리와 Rust 메타데이터만 보관한다. 입력·의존성·해시가 일치할 때 컴파일러로 의존성 정보를 다시 생성한 뒤 결과를 사용한다. 생성부터 `required`까지와 후속 저장이 끝날 때까지를 구분해 비교한다. 복구는 수동 입력을 끄는 것으로 충분하다.
- [x] **로컬 검증.** 캐시 후보는 일치·불일치·손상·누락과 PR 쓰기 차단을 테스트한다. 코드 후보는 변경한 Rust 패키지의 집중 검사와 `cargo fmt --all -- --check`를 실행한다. Docker·DB 통합은 기존 호스팅 작업에서 실행한다.
  측정 PR을 포함한 소스에서 워크플로·캐시·분류 테스트 125개와 빌더·Cargo·fixture 테스트 110개를 통과했다. 작은 Cargo 빌드의 기본·빈 캐시·복원 캐시에서 라이브러리, 메타데이터, 의존성 정보, 최종 ELF 바이트가 같았다. 복원 실행은 코드 생성을 생략했고 다음 실행은 Fresh였다. 실제 공개 `polars-core`의 아카이브와 추출 파일은 저장소 잠금 파일의 체크섬을 기준으로 별도 검증했다.
- [ ] **비교 실행.** 캐시 실험은 동일 후보 SHA·입력·러너 등급·캐시 namespace에서 cold와 warm 각 1회로 시작한다. 실제 저장·복원과 대상 컴파일 감소를 확인한다. 코드 변경은 기준판과 변경판의 SHA를 각각 기록하고 같은 입력과 조건으로 비교한다. 시도 번호가 다른 재실행, 빌드 시작 대기, 실패·취소는 따로 기록한다.
  [PR #137](https://github.com/sihioov/Lagrange/pull/137)의 첫 후보는 pytest가 두 테스트 파일을 수집하는 단계에서 실패했다. 0.07초 로컬 수집으로 재현한 뒤 모듈 import를 수정했다. 수정한 테스트는 pytest에서 24개, 관련 unittest에서 19개가 통과했다. 후보 `f3c57c0`에서는 호스팅 테스트가 임시 프로젝트에서 Cargo 1.100.1과 저장소의 rustc 1.97.1을 함께 사용해 캐시를 거부했다. [이 수동 실행](https://github.com/sihioov/Lagrange/actions/runs/48233608315)은 측정에서 제외했다. [단일 테스트](https://github.com/sihioov/Lagrange/actions/runs/48234472458/job/148066045707)에서 혼합 도구는 1.63초 만에 실패했고 고정 도구는 2.09초 만에 통과했다. 테스트가 저장소에서 선택한 도구체인의 Cargo와 rustc를 모두 사용하도록 수정했다. 수정한 테스트 5개는 실제 Python 작업과 같은 Ubuntu 26.04 러너에서 기본 PATH로 13.39초 만에 통과했다. [수정 후 호스팅 검사](https://github.com/sihioov/Lagrange/actions/runs/48234770845/job/148067013541) [첫 실패와 수정](https://github.com/sihioov/Lagrange/pull/137#issuecomment-7541033973)
- [ ] **채택과 복구.** 복원·검증·저장을 포함한 `required` 경과 시간과 Paper 시간, 러너 사용 시간을 각각 기록한다. 후보가 겨냥한 구간과 전체 경과 시간이 함께 줄고 공통 검증이 통과해야 한다. 한 쌍으로는 동작만 확인하고 후속 정규 실행의 중앙값·범위와 표본 수로 효과를 재확인한다. 차이가 실행 편차와 구분되지 않으면 미확정으로 남긴다. 반복해도 순절감이 0초 이하이거나 빌드 증거가 깨지면 후보를 끄고 기존 경로로 복귀한다.

## PR 3 · main push에서 경량 검사 자동 실행 조정

- [x] **결정.** 2026-12-09 Owner가 `main` push에 한해 경량 검사를 수동 실행으로 전환하기로 결정했다. [이슈 #131](https://github.com/sihioov/Lagrange/issues/131)

  전체 Paper와 병렬로 도는 `paper-lifecycle-fast`는 표본 7건에서 전체 Paper보다 중앙값 **65분 21초** 빨리 결과를 냈다. `main` push 4건에 든 경량 검사 시간은 합계 **2시간 44분 08초**였다. [경량 검사 실행 1](https://github.com/sihioov/Lagrange/actions/runs/48041535754/job/147391820507) · [실행 2](https://github.com/sihioov/Lagrange/actions/runs/47985891263/job/147215027101) · [실행 3](https://github.com/sihioov/Lagrange/actions/runs/47768290425/job/146458456287) · [실행 4](https://github.com/sihioov/Lagrange/actions/runs/47699411114/job/146239781747)
- [x] **변경.** [PR #133](https://github.com/sihioov/Lagrange/pull/133)의 `01d76c9`에 구현했다. 경량 작업의 실행 조건에서 `push` 이벤트이면서 정확히 `refs/heads/main`인 경우만 제외한다. 기존 삭제 이벤트 조건을 보존한다. 수동 확인에는 기존 워크플로를 쓴다.
- [x] **PR 검증.** `01d76c9`에서 PyYAML 6.0.2로 CI 계약 86개를 통과했다. 두 PR을 합친 트리에서도 측정·워크플로 검사 31개를 통과했다. [호스팅 PR 실행](https://github.com/sihioov/Lagrange/actions/runs/48202231526)의 [Web 작업](https://github.com/sihioov/Lagrange/actions/runs/48202231526/job/147958963948)과 [Rust workspace 검사](https://github.com/sihioov/Lagrange/actions/runs/48202231526/job/147958963917)가 통과했다. [경량 Paper](https://github.com/sihioov/Lagrange/actions/runs/48202231526/job/147958963959)도 통과했다. PR head는 `01d76c9`, 실제 체크아웃은 PR 병합 테스트 커밋 `ce7ff822`이었다. 라이프사이클 10건은 PASS였고, 경량 이미지 두 개로 실행할 수 없는 3건은 NOT_RUN이었다. 같은 체크아웃의 [전체 Paper](https://github.com/sihioov/Lagrange/actions/runs/48202231526/job/147958964001)는 이미지 13개·ELF 해시 4개·라이프사이클 13건 PASS를 기록했고, [required](https://github.com/sihioov/Lagrange/actions/runs/48202231526/job/148007478004)와 [develop-required](https://github.com/sihioov/Lagrange/actions/runs/48202231526/job/148007512685)가 통과했다. 계약 테스트에서 PR·main push·develop 및 작업 브랜치 push·release 브랜치·태그·수동 실행을 대조했다.
- [ ] **반영 후 검증.** 변경이 `main`에 반영된 첫 정규 push에서 경량 작업 0회, 전체 Paper와 `required` 성공을 기록한다. 그 전에는 main 효과를 미확인으로 둔다.
- [ ] **판정.** 줄어든 자동 작업의 러너 시간에서 대체 수동 실행 시간을 차감한다. 머지 대기 시간은 별도로 관측한다. 조기 신호가 다시 필요하면 경량 작업의 기존 조건으로 복귀한다.

## 공통 완료 증거와 개발 중 사용법

- 전체 검사에서 현재 SHA의 실제 서비스 이미지 13개, 공식 실행 파일 4개의 빌드 증거, 라이프사이클 사례 13개 통과, `required` 성공을 확인한다. 같은 소스·빌드 조건에서 관측 또는 캐시만 바꾼 비교는 실행 파일 4개의 SHA-256도 같아야 한다. 제품 코드가 바뀐 비교는 각 SHA의 증거와 기능 결과를 검증한다. `CARGO_BUILD_JOBS=2`와 서비스별 순차 빌드를 유지한다. [전체 검사 계약](../../runbooks/development-verification.md#r5-paper-sql-integration-fixture)
- 각 결과에 실행 링크, 실제 체크아웃 SHA, 이벤트·시도 번호, 러너 조건, 대기·실행 시간, 관측 누락을 남긴다. 머지 준비는 해당 필수 검사로 판단한다. 릴리스 분기에는 정확한 `develop` push SHA의 전체 검사 증거가 필요하다. [릴리스 분기 절차](../../runbooks/development-verification.md#cut-a-release-from-a-tested-develop-commit)
- Python 라이프사이클 수정은 기존 `paper-lifecycle-dev.yml`에서 먼저 반복 검증할 수 있다. 처음에는 두 이미지를 빌드해 보관한다. 이후 수정이 허용 경로에만 있으면 `image_commit`으로 선행 커밋의 이미지를 지정해 `DEV_PASS`를 확인한다. 이미지 입력이 바뀌거나 보관 기간이 끝나면 이미지를 다시 만든다. 이 흐름은 지금부터 사용할 수 있다. [개발용 워크플로](../../../.github/workflows/paper-lifecycle-dev.yml)
