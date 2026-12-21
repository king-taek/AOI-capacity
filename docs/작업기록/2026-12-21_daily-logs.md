- 2026-12-21 — **로그를 날짜별 파일로**(현택 12/21 "로그 파일 날짜별로 관리하도록 변경"): `app.log` 하나를 5MB 넘으면 `.1~.5` 로 돌리던 것을 데이터 폴더 `logs/app_YYYY-MM-DD.log`(하루 하나)로 바꿨다. `utils/logs.DailyFileHandler` 가 기록 시각의 날짜로 파일을 골라 자정을 넘겨 켜 둔 창도 다음 줄부터 새 파일에 쓰고, 이름을 바꾸는 회전이 없어 GUI · CLI 가 같은 날 파일을 함께 열어도 Windows 에서 막히지 않는다. 시작할 때 30일(`KEEP_DAYS`) 지난 날 파일과, 그만큼 손대지 않은 옛 `app.log*` 를 지운다(실패는 `soft_fail`). 실패 로그 수집은 옛 `app.log*` + 기간 안 날짜 파일을 같이 읽는다(`logs.log_files`). 설정의 '로그 열기' 는 오늘 파일 대신 `logs` 폴더를 연다. 사용자 문구의 'app.log' 를 '로그 파일(logs 폴더, 날짜별)' 로. `run_collect.bat` 의 `collect.log`(크기 회전)는 그대로. requirements 그대로. 가드 `test_logs_daily.py` · `test_failures.py`.

## 결정

| D? | 로그는 날짜별 파일, 30일 보관 (12/21) | 현택: "로그 파일 날짜별로 관리하도록 변경" — `logs/app_YYYY-MM-DD.log` 하루 하나, 30일 지난 파일은 시작할 때 지움(보관 일수는 제안값) |
