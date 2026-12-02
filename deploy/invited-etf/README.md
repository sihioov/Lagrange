# 초대 회원용 합성 ETF 시험 환경

이 구성은 별도 PostgreSQL과 인증 애플리케이션을 사용하는 P1-01의 사용성 시험 환경이다. 모든 가격은 독립 생성한 시험 가격이며 초대된 다섯 명의 이용료는 0원이다. [제품 범위와 인수 기준](../../docs/superpowers/plans/2026-12-02-invited-korean-etf-release.md)

## 환경 준비

별도 시험 호스트에 후보 커밋을 체크아웃하고 `LAGRANGE_CODE_COMMIT`에 그 40자리 SHA를 설정한다. `INVITED_ETF_AUTH0_DOMAIN`, `INVITED_ETF_AUTH0_CLIENT_ID`, `INVITED_ETF_CALLBACK`은 이 환경 전용 Auth0 confidential app과 등록된 HTTPS `/auth/callback` 주소다. 운영자는 시험 도메인의 인증서와 TLS 인입을 준비한다. 기본 로컬 TLS 인입은 `127.0.0.1:8443`이고 포트는 `INVITED_ETF_HTTPS_PORT`로 바꿀 수 있다. 외부 시험 도메인은 이 리스너로 연결한다.

`INVITED_ETF_SECRETS`는 시험 환경 전용 런타임 파일 디렉터리다. DB 역할별 독립 암호와 해당 앱의 OIDC·TLS 파일을 별도 소스에 넣고 기존 `deploy/secrets/provision-runtime-secrets.sh --scope serving-prereqs`의 `LAGRANGE_SECRET_SOURCE_DIR`와 `LAGRANGE_RUNTIME_SECRET_DIR`를 그 소스와 출력 디렉터리로 지정한다. 이 도구에 필요한 시험 전용 난수 파일은 `cursor_secret`, `session_secret`, `csrf_secret`, `backup_encryption_key` 네 개다. [암호 파일 생성 절차](../secrets/README.md#generate-the-four-non-kis-cryptographic-source-files)를 따른다. 준비한 파일의 소유권과 모드는 [기존 절차](../secrets/README.md)를 따른다. 시험 서비스의 마운트 목록은 이 디렉터리의 Compose 파일이 정의한다.

저장소 루트에서 다음 명령으로 배포 구성을 검사한다. 두 번째 명령부터는 격리한 시험 호스트에서 실행한다.

```sh
python3 deploy/invited-etf/check-compose.py
docker compose -f deploy/invited-etf/compose.yml build db-migrate
docker compose -f deploy/invited-etf/compose.yml build api-server
docker compose -f deploy/invited-etf/compose.yml build web
docker compose -f deploy/invited-etf/compose.yml build member-worker
docker compose -f deploy/invited-etf/compose.yml up -d --no-build --wait
```

새 DB의 이름은 `lagrange_invited_synthetic`이다. 표준 마이그레이션이 끝나면 `member-schema`가 회원 스키마를 별도 트랜잭션으로 설치하고 체크섬을 기록한다. 데이터베이스와 작업자는 이 Compose 프로젝트의 내부 네트워크로 통신한다. 운영 서비스와 데이터셋의 주소·원본 마운트·시장 데이터 키는 필요 없다.

## 초대와 철회

1. 새 시험 DB에서 운영자는 `docker compose -f deploy/invited-etf/compose.yml run --rm --no-deps member-schema first-owner`를 한 번 실행한다. 시험 Auth0 앱에서 확인한 Owner subject와 검증된 이메일을 터미널에 입력한다. 발급자는 배포 설정에서 읽고 로그인 가능한 계정이 이미 등록돼 있으면 중단한다. Owner는 시험 도메인에서 로그인한 뒤 기존 `POST /auth/invites`에 `role=member`로 초대를 만든다. 이 엔드포인트는 해당 세션의 CSRF 토큰을 요구한다.
2. 각 회원은 초대에 사용한 이메일로 실제 로그인한다. 이메일 검증과 초대 사용 기록을 확인한 뒤 내부 사용자 UUID를 배정에 사용한다. 이메일, OIDC subject, 세션 쿠키는 사용성 결과에 기록하지 않는다.
3. 시험 환경의 Owner UUID와 회원 UUID로 좌석 번호 1~5 중 하나를 배정한다. 같은 배정은 다시 실행할 수 있다. 이미 사용 중인 좌석을 다른 사람에게 넘기려면 기존 회원을 먼저 철회한다.

```sh
docker compose -f deploy/invited-etf/compose.yml run --rm --no-deps member-schema grant 1 "$trial_member_id" "$trial_owner_id"
docker compose -f deploy/invited-etf/compose.yml run --rm --no-deps member-schema revoke 1 "$trial_member_id" "$trial_owner_id"
```

## 사용 확인

회원은 로그인 직후 합성 추천의 기준일·이유·비중과 기본 기간의 수익률·최대 낙폭을 읽고, 기간만 변경해 같은 가정의 결과를 비교한다. 화면을 열 때와 계산을 완료한 뒤 표시된 날짜, 데이터·전략 버전, 비용 가정을 대조한다. 휴장·입력 지연에는 화면 상태와 마지막 성공 날짜를 각각 확인한다.

시험 시작 시 후보 SHA, 시험일, 발행 기준일·데이터 버전·전략 버전을 한 번 기록한다. 참가자는 각자 초대 계정으로 로그인해 다음 두 과제를 수행한다.

1. 추천 종목 한 개를 골라 자료 기준일, 선정 이유와 목표 비중을 화면에서 찾아 자기 말로 설명한다.
2. 기본 기간의 총수익률과 최대 낙폭을 찾고 시작일 또는 종료일을 직접 바꾼다. 두 기간의 날짜와 지표를 비교한다.

| 참가자 | 추천 이유·비중·기준일 | 기본·변경 기간 성과 비교 | 막힌 단계 및 수정 후 재확인 |
| --- | --- | --- | --- |
| 1 | 미실시 | 미실시 | |
| 2 | 미실시 | 미실시 | |
| 3 | 미실시 | 미실시 | |
| 4 | 미실시 | 미실시 | |
| 5 | 미실시 | 미실시 | |

담당자는 시험 기록 사본에 개인 식별 정보 없이 성공·실패와 관찰한 내용을 적는다. 자동화한 세션 검사는 기술 증거다. 실제 다섯 명의 결과는 [로드맵 P1-01](../../docs/ROADMAP.md#invited-etf-release)에 별도로 기록한다. 실제 시장 데이터의 회원 제공에는 [공급원별 권리 확인](../../docs/reviews/2026-12-03-invited-etf-data-rights.md)과 별도 배포 인수가 필요하다.
