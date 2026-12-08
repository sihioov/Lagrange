# 브랜치 전략 도입 결과와 후속 작업

2026-12-09에 브랜치별 CI와 SemVer 도입을 마무리하고 아래 세 항목을 후속 작업으로 이관했다. 세부 절차와 인수 기준은 [도입 계획](../superpowers/plans/2026-12-08-branch-strategy-and-ci.md)에 있으며 [이슈 #121](https://github.com/sihioov/Lagrange/issues/121)에서 추적한다.

정책은 12월 8일 `main@f00dff5`와 `develop@9f482d0`에 반영됐다. `develop` 전체 CI에서 필수 검사와 Paper 통합 검사가 통과했고 개발 버전 `0.1.0-dev+g9f482d02`에 서비스 이미지 13개의 ID를 기록했다. [main 병합](https://github.com/sihioov/Lagrange/pull/122) · [develop 동기화](https://github.com/sihioov/Lagrange/pull/123) · [개발 빌드 기록](https://github.com/sihioov/Lagrange/actions/runs/48067169730)

| 후속 작업 | 재개 시 확인할 내용 |
| --- | --- |
| 릴리스 분기 검증 (P2) | 전체 CI를 통과한 `develop` 커밋에서 시험용 `release/X.Y.Z`를 생성한다. 분기 검사가 같은 SHA를 찾아내고 릴리스 PR의 허용·거부 경로가 의도대로 동작하는지 확인한다. |
| 보호 규칙 적용 (P3) | 독립 리뷰어를 확보하면 `main`, `develop`, `release/*`에 필수 리뷰·CI를 적용하고 정식 태그 보호를 검증한다. 새 release 보호를 확인한 뒤 기존 동결 규칙을 해제한다. |
| 자동 배포 (P4·P5) | Development·QA 목적지와 복구 경로를 정한 뒤 환경별 배포를 검증한다. 운영 승격은 정식 태그, QA에서 검증한 이미지 digest, 기존 운영 승인 절차를 연결해 별도로 검증한다. |

Paper 빌드 시간 개선은 별도 세션에서 진행한다. 기준 실행은 [main push](https://github.com/sihioov/Lagrange/actions/runs/48041535754), [작업 브랜치 push](https://github.com/sihioov/Lagrange/actions/runs/48041612204), [develop 대상 PR](https://github.com/sihioov/Lagrange/actions/runs/48041652768)이다.

변경 범위를 확인할 수 있고 이 기록과 같은 리뷰 문서의 추가·수정만 포함하면 작업 브랜치 push, `develop` 대상 PR, 병합 후 `develop` push에서 공백과 새 로컬 링크를 검사한다. 이 검사에서는 Paper 이미지를 만들지 않는다. P2의 릴리스 분기점으로는 `develop` push로 실행된 `Develop CI`에서 `full-ci / required`가 통과한 커밋을 고른다. [문서 CI 변경](https://github.com/sihioov/Lagrange/pull/128)
