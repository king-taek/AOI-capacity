# KLA 수집 · Report 열기 · 결과 HTML 위치 · 기간 · 상세 로그 · 장비 키 (옛 '레이아웃')

> CLAUDE.md 에서 옮긴 자세한 설명이다(12/16, 원문 그대로 — 지우지 않고 옮김). 규칙의 요지는 CLAUDE.md, 근거 · 예외 · 실측은 여기.
> 규칙을 바꾸면 이 파일과 CLAUDE.md 의 요지를 같이 고친다.

- **KLA 수집(D73, `aoi_capacity/kla.py`)**: devices.csv 에서 이름이 KLA 규칙(`scope.is_kla` — K1~K6 · 4F-K1 · 4F-K2)인 행은 KLA 장비(`kind="kla"`, 폴더 칸은 비움 · 경로 = 드라이브 루트).
  게이트는 Camtek 과 같은 `devices_from_rows`(범위 밖은 접근 0) — KLA 는 Report·Scanresult 대신 **맨 위에 날짜 폴더가 있는지만** 본다(`_is_kla_root`). 기존 devices.csv 에 KLA 행이 하나도 없으면 `ensure_kla_rows` 가 기본 8대를 한 번 덧붙인다.
  `collect()` 는 Camtek 장비만 Report 경로로, KLA 장비는 `kla.collect_kla` 로(같은 `_run` · 같은 동시성 예산 · 스레드는 읽기만): ① 날짜 폴더 나열 ② 날짜 폴더마다 Lot·Wafer 폴더 이름(증분이면 지난번 마지막 날짜 폴더 −2일부터, backfill·refresh·rebuild·처음은 전부)
  ③ 캐시에 없는 Wafer 만 결과 파일 읽기(`FileVersion` 머리, 결과 파일 없으면 다음에 다시). **날짜 폴더만 센다 · Lot 안 Wafer 폴더 이름으로 한 번**(D71). 처음 보는 장비는 `backfill_days` 창(`since`).
  캐시 `cache["kla"][안정 키] = {name, since, seen_to, lots: {Lot: {Wafer 폴더: 기록}}}`(바뀌면 dirty `kla`, `seen_to` 는 장비마다 — CORE-03). 행은 `kla.rows_from_store` 가 `_rows_from_cache` 끝에서 만든다(→ HTML 만 다시 만들기도 같다):
  같은 Lot·같은 ResultTimestamp = 한 실행(`report` = `KLA:<Lot>:<ResultTimestamp>`), 장 시작 = Wafer 폴더 시각, 끝 = 다음 장 시작(간격이 중앙의 3배 넘으면 · 마지막 장은 중앙 간격만큼 · 간격이 없는 1장 실행은 같은 장비 · 같은 SetupID 에서 간격이 있는 실행 중 시작이 가까운 5개의 중앙 간격의 중앙, 없으면 빈 칸 — CORE-15), 배치 = 첫 장 시작 ~ 마지막 장 끝,
  job = SetupID · setup/recipe = StepID · faults = Defect 이미지 개수(결과 파일 IMAGECOUNT 열 합, 11/4 — 열이 없으면 결함 레코드 수, D68) · 옛 기록은 빈칸 채우기의 'KLA 이미지 개수' 로 · scanned_dice = NDIE · 전부 PASS(Error 수집 없음, D68) · `ini_match` EXACT. 화면: 따로 탭 없이 **층(전체 · 2층 · 4층)과 장비 종류(전체 · Camtek · KLA) 두 필터**(`state.floor` · `state.maker`, `S.devList` 가 둘 다 건다 — 10/5) · KLA 는 Report 열기 없음 · 정렬은 Camtek 뒤 K1… 4F-K1….
  **Job 표기(10/25, D96)**: TB500 KLA Job(`ROOT-HVM-4DT-TB500-H-M1-…`)은 화면에서 `klaJobAlias` 로 접두와 끝 `_K#`(장비 표시)를 떼고 원문 낱말 순서로 적는다(`RDL3_K2` → `TB500 RDL3` · `SEQ_TB500_RDL1_(M)_K5` → `SEQ TB500 RDL1 Multi`). 표시 전용 — 통계 묶기 · Rescan · CSV · 캐시는 원문이고 원문은 툴팁. 다른 KLA Job(Talon · Kendall)은 모양을 몰라 원문 그대로.
- **Report 열기**는 장비 팝업의 선택 Lot 에서만(`reportUrl` · `openReport`). 경로는 `meta.devices[].note` + `report_dir` + `report` 로만 만들고 드라이브 문자와 UNC(`\\10.x`) 를 모두 다룬다.
  여는 주체는 사람이 연 그 탭이지 이 화면이 아니다 — 화면은 여전히 바깥으로 요청을 한 건도 보내지 않는다. 수집 상태 칩(`collectChip`: 수집 실패 · 일부 누락)과 바닥글의 '수집 안 함'(범위 밖 장비) 은 `meta` 에서 그린다(바닥글의 수집 범위 목록 · 장비/일수/버전 줄 · 가동률 설명은 D84 에서 지웠다 — 수집기 버전은 수집 시각 칩의 title). **사본 저장**(`saveHtml`)은 수집기가 준 열·풀 구조 그대로 다시 접는다.
- 추이 화면에 **전 기간 대비(전주·전월·전일)는 두지 않는다**(사용자 확정, 가드: `test_no_period_over_period_comparison_anywhere`). 선택한 기간의 값만 보여 준다.
- 결과 HTML 의 위치·생성은 `utils/results.py` 한 곳에서만 묻는다(`html_path` · `ensure_html` · `last_collect_time`).
- **결과 HTML 기간(10/5, 사용자 요청 — 9/23 크기별 분할은 롤백, 분할 없음)**: 이력은 **기한 없이 보관**(`retention_days` 0 = 기한 없음, 기본 · prefs v5 가 옮김).
  수집 뒤 HTML 은 기준일(= min(가진 데이터 끝날, 수집한 날), JS-01)부터 `html_days`(기본 30 = 1달, 0 = 전부, D75 · prefs v7) 일을 원래 이름 한 장으로, 기간을 고르면(`write_html(day_from, day_to)`) `collect.range_name` = `AOI_capacity_<첫날>~<끝날>.html`.
  `rows_for_range` 가 기간 앞뒤 하루치 · 같은 (장비, Report 이름) 행 · 기간 안 Wafer 의 **앞선 시도 전부**를 **맥락**으로 더 넣고(원래 행 순서 유지),
  화면(`buildModelV3`)은 `meta.range.from~to` 밖 날을 그리지 않는다 → **기간 안 각 날의 장비-일 값이 전부 담은 파일과 같다**(가드 `test_html_range.py`). 헤더 칩(`partChip`)이 기간을 보여 준다.
  `meta.data_from/data_to` = 가진 데이터 전체의 첫날·끝날(첫날은 '부분'). **결과 파일만 다시 만들기**(옛 'HTML 만 다시 만들기' — 수집 창 이름은 이것 하나 · 배포 이름 'AOI LOT' · 설정 이름 '처음 수집 기간', COPY-11 · CLI 도움말은 `--html-only` 와 짝이라 '결과 HTML' 그대로. `collect.html_from_cache` · CLI `--html-only --from --to` · 수집 창 카드 — 기간 두 칸 + '전체 기간 HTML 만들기' 버튼, 기간이 데이터 밖이거나 거꾸로면 파일을 만들지 않는다 — CORE-09):
  NAS 를 건드리지 않고 캐시만 읽어(규칙이 바뀌었으면 메모리에서만 재분류, 캐시 파일 불변) HTML 을 만든다 — 장비 경로는 마지막 수집이 캐시에 남긴 `last_devices`(Report 열기용, 바뀔 때만 저장 이유 `device_info`).
  **수집 상세 로그는 app.log 에**(10/5 사용자 요청 — 결과 HTML 에는 넣지 않는다): `collect()` 가 `stats["log"]`(`_collect_log` — 단계별 ms · 장비별 나열 방식·`list_dev_ms`·찾은/읽은/유지 수·읽기 합·오류 · 가장 오래 걸린 Report 30개)를 만들고
  `_write_detail_log` 가 로거 `aoi.collect` 로 여러 줄(`[수집 상세] … 수집기 <sha7> (<branch>)` · 장비마다 한 줄 · 느린 Report · 오류)을 쓴다. 버전은 `collect.version_text`(= updater.current_version, git 이면 HEAD) — GUI 시작 줄(`start … version=`)과 CLI 시작 줄에도 남긴다. 로그 설정은 `utils/logs.setup_logging` 한 곳(GUI `main.py` · CLI 같이, CLI 는 터미널로 다시 찍지 않음). 가드 `test_collect_log.py`.
  **로그는 날짜별 파일**(12/21 현택): 데이터 폴더 `logs/app_YYYY-MM-DD.log` — `DailyFileHandler` 가 기록 시각의 날짜로 파일을 고른다(자정을 넘긴 창도 다음 줄부터 새 파일).
  이름 바꾸는 회전이 없는 까닭: GUI · CLI 가 같은 파일을 열어 둔 채 Windows 에서 rename 하면 막힌다. `KEEP_DAYS`(30)일 지난 날 파일과, 그만큼 손대지 않은 12/21 전 `app.log*` 는 시작할 때 지운다(실패하면 `soft_fail`).
  실패 로그 수집(`failures.read_log_records`)은 `logs.log_files` 로 옛 `app.log*` + 기간 안 날짜 파일을 읽는다. 가드 `test_logs_daily.py`.
- 장비는 `key`(**영속 안정 키** `dev:AOI-25`, C03) · `id`(정규화 경로 — **연결용**, 안정 키를 찾는 열쇠) · `path` · `name`(표시명 `AOI-25` · `4F-AOI-01`) · `aliases`(옛 표시명) · `path_aliases` 로 나눠 다룬다.
  안정 키는 처음 볼 때 표시명에서 한 번 만들어 캐시의 `devices` 대응표(`{key: {name, ids, aliases}}`)에 영속한다 — 표시명·드라이브 문자를 바꿔도 이력이 갈라지지 않는다.
  **Report 캐시 키 = `dev:<장비>|<Report 폴더 아래 상대 경로>`**(절대 경로가 아니다). 같은 장비로 잇는 다른 경로 표기는 **검증·승인된 것만** — OS 가 알려 준 드라이브의 UNC 동치(`devices.UNC_RESOLVER`)와 cfg `device_path_aliases`;
  폴더 이름·표시명이 같다는 이유로는 절대 합치지 않는다(이름 충돌은 새 키 + `identity.conflicts` 기록). Report 를 읽을 때 SHA256 을 함께 두어 같은 키의 내용 변화는 `revision`, 다른 폴더의 같은 파일명은 다른 키다.
  옛 절대 경로 캐시는 `_migrate_identity` 가 한 번 옮긴다(멱등 · 행 삭제 0 · 중복은 `superseded_by` 로 출력에서만 제외, `cache_format` 2, 가드 `test_cache_identity.py`). 홈 정렬은 `devices.sort_key`(= template 의 `cmpDev`) — AOI-1…AOI-25 뒤에 4F-AOI-01….
