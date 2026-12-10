# 시험 VM에서 정규 KIS 수집 4거래일 검증

운영 서버가 수집한 ETF 11종의 당일 일봉 11개, 기준 시세 11개, 개장 달력 원본 1개를 시험 VM에서 대조한다. 날짜마다 실제 수집 프로세스가 보고한 두 묶음 ID를 사용한다. KIS 키와 토큰은 운영 서버에 둔다.

## 첫 거래일 전에 한 번 준비

1. 실행 기록 출력을 포함한 고정 커밋의 릴리스가 정규 수집을 담당하는지 확인한다. 서비스에는 시작 작업의 타이머 정보를 제공하는 systemd 252 이상이 필요하다. 기존 릴리스 `6ecd3ff6`을 그대로 관찰할 때는 정규 실행 중의 작업과 종료 후 저널을 각각 대조한다. [기존 설치본 관찰 절차](../reviews/2026-12-10-r2-08-timer.md#기존-설치본에서-다음-거래일을-확인하는-방법) [systemd 실행 환경](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#%24TRIGGER_UNIT)
   기존 설치본은 불변이다. 승인된 릴리스 설치 절차로 전환하고 정규 KIS 타이머가 하나만 활성인지 확인한다. 기존 운영 `a90353ad`는 원본 묶음 ID를 수집 로그에서 생략하므로 해당 버전의 저장 자료만으로 소급 집계할 수 없다.
2. 운영 서비스에 실제로 설정된 ETF11 원본 사용 권리 해시, 캘린더 파일의 SHA-256 및 첫 거래일을 고정한다. 사용 권리 해시는 원본의 entitlement_reference UTF-8 바이트에 대한 SHA-256이다. 동일한 캘린더 세 파일(calendar.json, manifest.json, overrides.json)을 비공개로 VM에 공급한다. 운영 첫날부터 네 번째 거래일까지를 포함해야 한다.
3. 아래 예시는 운영 관리자 셸에서 실행한다. `commit`은 정규 수집 릴리스 전체 SHA, `rights`·`calendar_hash`는 별도로 확인한 `sha256:...`, `calendar_dir`은 서비스의 달력 디렉터리, `first`는 첫 거래일, `data_root`는 운영 데이터 루트다. `root`는 전용 root:root 0700 경로다. 도구는 원본을 직접 읽으며 운영 환경 파일은 VM에 복사하지 않는다.

```bash
set -eu -o pipefail
umask 077
release=/opt/lagrange/releases/"$commit"
root=/var/lib/lagrange/state/kis-vm-observation/"$commit"/"$first"
install -d -m 0700 "$root" "$root/bundles" "$root/pins"
plan=$(python3 "$release/scripts/ops/verify-kis-daily-observations.py" \
  --release-commit "$commit" --entitlement-sha256 "$rights" \
  --calendar-dir "$calendar_dir" --calendar-sha256 "$calendar_hash" --start-session "$first")
dates=$(python3 -c 'import json,sys; print(*json.load(sys.stdin)["scheduled_sessions"], sep="\n")' <<<"$plan")
while IFS= read -r day; do
  next=$(date -u -d "$day + 1 day" +%F)
  systemd-run --unit="lagrange-etf11-observation-${commit:0:7}-$day" \
    --on-calendar="$next 00:10:00 Asia/Seoul" --timer-property=AccuracySec=1min \
    -p UMask=0077 -p PrivateNetwork=yes -p RestrictAddressFamilies=AF_UNIX \
    -p ProtectSystem=strict -p ProtectHome=yes -p "ReadWritePaths=$root" \
    -p "StandardOutput=file:$root/pins/$day" \
    /usr/bin/python3 "$release/scripts/ops/export-kis-daily-observation.py" \
      --release-commit "$commit" --entitlement-sha256 "$rights" \
      --session "$day" --data-root "$data_root" --output "$root/bundles/$day"
done <<<"$dates"
```

각 예약은 해당 거래일의 다음 날 00:10 KST에 **내보내기만** 수행한다. 전날 서비스의 종료 결과는 다음 정규 타이머가 실행되기 전에 확보해야 한다. 호스트 재부팅 시 위 임시 예약은 소멸한다. 남은 예약을 점검하고, 하루가 누락되면 마지막 성공일에 임의로 이어 붙이지 말고 같은 캘린더에서 온전한 연속 구간을 다시 선택한다. 예약 도중 오류가 나면 이미 생성된 정확한 이름의 타이머를 확인한 뒤 누락된 날짜만 예약한다. 내보내기 실패 시 원본 수집을 다시 호출하지 않는다.

## 시험 VM에서 대조

호스트 관리자가 보호된 경로에서 날짜별 묶음을 비공개로 전달한다. VM에서도 묶음은 검사 사용자 소유 0700이어야 한다. 파일 손상·교체를 발견할 수 있도록 기준 해시는 운영 관리자가 관리하는 `pins` 출력에서 별도로 전달한다. 받은 묶음 안에서 계산한 해시를 기준값으로 사용하면 안 된다. 해시 출력은 `KIS_DAILY_OBSERVATION_EXPORTED receipt_sha256=sha256:…` 형식이다.

```bash
python3 scripts/ops/verify-kis-daily-observations.py \
  --release-commit "$commit" --entitlement-sha256 "$rights" \
  --calendar-dir "$calendar_dir" --calendar-sha256 "$calendar_hash" \
  --start-session "$first" \
  --observation "$bundle1" "$pin1" --observation "$bundle2" "$pin2" \
  --observation "$bundle3" "$pin3" --observation "$bundle4" "$pin4"
```

자료가 도착한 날까지 순서대로 인자를 주면 0일은 PENDING, 1~3일은 PARTIAL이다. 네 날짜가 모두 검증되어야 VERIFIED다. 보고에는 원본 본문을 넣지 않는다. 시험 VM에 KIS 접근 권한은 필요하지 않다.

이 결과는 정규 서비스 실행과 해당 원본의 증거다. R5의 별도 Paper 검사는 같은 VM의 실제 프로세스가 예약·입력 등록·작업 실행·RESET 이후 검사를 수행해야 한다. 정규 수집의 실행 ID를 VM 프로세스의 ID로 바꾸거나 이 4일을 Paper 인수로 집계하지 않는다. [비공개 검증 계약](../contracts/owner-beta-paper-operations-v1.md#95-required-verification-matrix-not-executed-by-this-amendment)
