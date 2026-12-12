# AOI Capacity — 작업 규칙

**새 세션은 `진행상황.md` 부터 읽는다.** 거기에 지금 상태·확정된 결정(D01~)·실물로 확인한 사실·남은 일이 있다.
이 파일에는 **규칙**만, `진행상황.md` 에는 **상태**만 적는다(서로 베끼면 따로 낡는다).

Camtek AOI 장비의 BatchReport/WaferInfo.ini 를 읽어 장비별 가동률을 내는 **PyQt6 수집 프로그램**과,
그 결과를 담아 **더블클릭으로 여는 정적 HTML 대시보드** 한 장.
배포는 exe-lite(얇은 런처 exe + python 런타임 + `app/`), 자동 업데이트는 GitHub 커밋 SHA 비교.

## 절대 규칙
1. **NAS 원본은 읽기만 한다.** NAS 경로 아래에는 어떤 파일도 만들거나 바꾸거나 지우지 않는다.
   쓰기(`open(..., "w")`, `os.replace/rename/remove/makedirs`, `shutil.*`)는 `aoi_capacity/collect.py` 의
   `_save_cache` · `write_html` · `_write_csv` 안에만 두고, 각 함수 첫 줄에서 `nas_guard.assert_local` 을 호출한다.
   회귀 가드: `dev/tests/test_nas_guard.py`(정적 AST 검사 + 동적 트립와이어).
   LOT 추적 배포(`aoi_capacity/publish.py`, 10/27)의 쓰기(`_write_text` · `_prune`(데이터 파일 정리는 같은 초 재배포 꼬리 `_n` 도 지운다 — 올린 순서, 꼬리는 숫자로 비교, LOT-17) · `write_shortcut` · `_drop_stale_tmp`(배포 첫머리 `.tmp` 정리))도 같은 규칙 — 첫 줄 `assert_local`, 정적 가드가 publish.py 까지 본다. 대상은 팀 공유 폴더 `publish_dir`(장비 NAS 아래면 거부). 공유 폴더 안 바로가기는 Windows 에서 `.lnk`(PowerShell 로 임시 폴더에 만들어 올림), 아니면 `.url` — 둘 다 아이콘 지정 없음(D106: 공유 경로 아이콘은 탐색기가 안 읽는다). 전체 배포(10/30, D102)는 같은 `publish.py` 의 `FULL` 종류 — 모든 탭 · 최근 `publish_full_days`(90)일, 폴더 `publish_full_dir`, 같은 규칙.
   공유 폴더에 쓰는 `os.replace`(write_html `out_dir` 포함)는 `REPLACE_TRIES`(6) × `REPLACE_WAIT_SEC`(1초) 재시도. LOT 추적 배포판은 그 탭이 쓰는 `LOT_ONLY_COLS`(12열)만 담고(나머지 열은 아예 없다 — 11/25, 예전엔 값만 비움) 기간은 cfg `publish_lot_days`(기본 0 = 전부). 폴더 안 `.lnk` 는 대상 경로까지 비교해 다르면 다시 만든다.
   배포판(LOT · 전체)의 `#embedded` 는 gzip+base64(`collect._gzip64`, `write_html(compress=True)` · `publish.COMPRESS`, 11/25 LOTD-04 · PP-06) — 로더는 `H4sI` 로 시작하면 브라우저 내장 `DecompressionStream` 으로 풀고 로컬 결과 HTML 은 평문 JSON, 사본 저장은 받은 형식을 따른다. 파일 이름 · `latest.js` · 안내 파일 · 바로가기는 그대로(현택 조건 — 이미 배포된 바로가기를 고치지 않는다).
   `publish_after_collect(progress=, should_stop=, prep=)` 는 '공유 폴더에 올리는 중 i/n' 을 알리고, 멈추면 시작 안 한 배포는 건너뛴다. 상태에 `why` · `full_why`(`publish.error_kind`), LOT 추적이 서버에 닿지 못했고 전체 배포가 같은 UNC 호스트면 전체 배포는 바로 건너뛴다(`PUBLISH_SKIPPED_SAME_HOST`). 수집은 한 PC 에서만 하므로 데이터가 짧은 다른 PC 가 배포를 덮어쓰는 경우는 막지 않는다(D114).
2. **수집 허용 장비 밖은 건드리지 않는다.** 허용 목록은 `aoi_capacity/scope.py`
   (현재 41대 전부: Camtek `AOI-1`~`AOI-28`(26~28 은 10/16 2층 추가, `J:\`) + `4F-AOI-01`~`05`(4대 현장 테스트 뒤 넓힘) + KLA `K1`~`K6` · `4F-K1` · `4F-K2`(10/5, D73) — 사용자 확정).
   목록에 없는 이름은 여전히 막는다(`AOI-26` 같은 오타·신규 장비). 장비를 새로 추가하려면 이 목록부터 고친다.
   목록을 바꿀 때는 `prefs.migrate` 도 함께 본다 — 이미 저장된 설정 중 **옛 기본값 그대로인 것만** 새 목록으로 옮긴다.
   범위 밖 장비에는 `scandir/stat/isdir/isfile/open` 을 한 번도 부르지 않는다 — 게이트는 "파일을 만지기 전" 단계인
   `devices.py`(`devices_from_rows` · `discover_devices` · `check_rows`)에 있고 수집 루프·CLI·백필·예약·연결 확인이 모두 같은 함수를 쓴다.
   `폴더 *`(자동 탐색)은 제한 중에 **공유를 나열하지 않고** 허용 목록의 이름만 `root/<이름>` 으로 만들어 존재만 확인한다
   (`devices._discover_under`) — 만지는 경로가 전부 허용 장비라 규칙을 지키면서도 `*` 행이 동작한다.
   (이 길이 없던 동안 실장비에서 4층 5대가 3일 내내 한 번도 수집되지 않았다.) 범위 밖 캐시는 **지우지 않고** 출력에서만 뺀다.
   `폴더 *` 행이 장비 폴더 자체를 가리켜도 이름(폴더 또는 행 이름)이 범위 밖이면 그 Report 폴더도 확인하지 않는다(CORE-01).
   회귀 가드: `dev/tests/test_scope_isolation.py`.
3. **결과 화면은 앱 안에 없다.** PyQt6 창은 **수집 전용**(수집 · 장비 목록 · 설정)이고, 화면은 수집이 만든
   `AOI_capacity.html` 한 장을 사용자가 더블클릭해 브라우저에서 본다. QtWebEngine·로컬 서버·localhost 를 쓰지 않는다.
   그 HTML 은 데이터·CSS·JS 를 모두 품고 **바깥으로 요청을 한 건도 보내지 않는다**(가드: `test_template_contract.py`).
   브라우저가 NAS 를 직접 읽는 경로도 두지 않는다 — 수집은 Python 만 한다. 자동 주기 수집은 없다(수동 실행만, D50).
   화면은 **재설계 구조**(D47, 9/20): 가동률 · Error · Overkill(D99, 10/30) · TB500 · Kendall(D59) · RDL 단일스캔(옛 레시피 D70, D80) · LOT 추적(D88, 화면 이름 '스캔을 어디에 했니?' D107) · 파라미터(D89) 7탭(10/5 — 추이 · KLA 탭 없앰, KLA 는 장비 종류 필터) + 장비/Error/유형·Job · 레시피 묶음 팝업, 라이트 단일. 모델은 아래 '레이아웃' 의 화면 절.
4. **Scanresult 를 재귀 검색하지 않는다.** INI 경로는 `{scan}/{job}/{setup}/{lot}/{wafer}/WaferInfo.ini` 로 계산해 존재만 확인한다.
   `job`·`setup` 의 출처는 **Report 안의 `Job/Setup` 값**이다(파일명이 아니다 — 실장비 516개 중 옛 파일명 규칙에 맞는 건 6개뿐이었다).
   `Job/Setup` 이 없는 옛 형식만 파일명 규칙(`{job}_{4자리}_{lot}_…`)으로 되돌아가고, 그것도 안 맞으면
   **표의 Lot 을 파일명 뒤에서 떼어** job·setup 을 되찾는다(`_job_setup_by_table_lot`).
   실물: AOI-10 은 Setup 이 `SETUP` 이라 4자리 규칙에 걸리지 않아 job 이 비었고, INI 경로가 통째로 어긋나
   9/15 하루에만 8.8시간이 '미가동' 으로 보였다. job 이 비면 경로를 만들지 않는다(빈 칸은 사라져 남의 INI 를 가리킨다). Report 의 Job/Setup 에 Setup 이 없으면 파일 이름 규칙의 4자리 Setup, 그래도 비면 경로를 만들지 않고 NOT_FOUND + `SETUP_UNKNOWN`(CORE-14). Report·Scanresult 폴더 이름은 장비마다 달라(`Reports`)
   `devices.find_subdir` 이 후보 몇 개의 존재만 확인해 고른다.
   **Scanresult 백업 폴더도 같은 정확 경로로 확인한다**(재귀가 아니라 **루트를 늘리는 것**): 현장은 어느 날짜 기준 그 이전 Scanresult 를 통째로
   `Scanresult_Back up_260918` 같은 폴더로 옮긴다(30대 중 16대, 이름 규칙 제각각 → `Scanresult` 로 시작하는 폴더 전부, `devices.scan_dirs_of`).
   폴더 이름의 날짜가 경계(그 이전 것을 담음)라 배치 시작일로 1순위 폴더를 바로 고르고(`collect.ini_roots_for`, 확인 횟수는 예전과 같은 1번),
   거기 없을 때만 나머지를 본다. 어디에도 없는데 Wafer 폴더에 `MoveResultFlag` 만 있으면 `ini_match="MOVED_ONLY"`(이동만 되고 스캔 안 함, 누락 복구 대상).
   Scanresult 폴더 비교는 **Windows 경로 의미**(`devices.dir_key/same_dir` = ntpath normcase+normpath)로 한다 — `ScanResult`·`Scanresult`·`SCANRESULT`·끝 구분자 차이는 한 폴더이고
   `scan_dirs_of` 맨 앞은 나열된 실제 철자다. 지금 쓰는 폴더가 '백업' 으로 한 번 더 잡히면 없는 INI 마다 확인이 두 배가 된다(C05, 가드 `test_devices_csv.py`).
   4층 5대는 백업 폴더가 없다. 검증 도구는 조사 결과 읽을 수 있는 INI 가 24,050 → 53,069 개 — **실장비 재수집(`--rebuild-all`) 전후 비교는 아직 안 했다**.
   **4층은 Job 폴더 이름이 Report 의 Job 값과 다르다**(사용자가 NAS 에서 확인 9/20): Report `2D@RE $7781539A-WUP_0858562PD_0A` ↔ 폴더
   `2D@RE-$7781539A-WUP_0858562PD`(`2D@XX` 뒤 공백→하이픈, 끝 `_0A`/`_0B` 없음). `collect.job_folder_variants` 가 원문 · 하이픈 · 접미 뗌 · 둘 다
   네 후보를 **정확 경로로만** 차례로 본다(원문에서 찾으면 나머지는 열지 않는다). 행의 `job` 은 Report 원문 그대로, 찾은 폴더 이름은 `data_issue` 에만.
   Report 안에서 (루트, Job 후보)마다 첫 헛열기 뒤 Lot 폴더를 isdir 로 한 번 확인 — 없으면 그 후보를 다시 열지 않는다(PC-02).
5. **시각은 근거가 있을 때만 쓴다.** `WaferInfo.ini` 는 다시 검사하면 **같은 경로에 덮어써진다**(실물 확인:
   AOI-25 9/14 `00NSP049XYG7`). 그래서 옛 Report 행에도 나중 시각이 붙는다 — INI 시각이 그 Report 의
   `Batch Start~End` 밖이면 `ini_match="STALE"` 로 두고 **시간을 쓰지 않는다**(지어내지 않는다).
   같은 INI 시각을 **여러 Report** 가 참조하면(앞 시도 Error 뒤 곧 재검사) 그 시각을 Batch 구간에 **엄격히** 담은 Report 가
   하나뿐일 때 그 Report 만 시간을 갖는다(D37, template `build` 2-pass · `time_basis` 열). 나머지 행은 '시간 미확인 · INI 덮어써짐' —
   사건(Error 건수)·원문·자재 이력은 남기고 시간은 0 기여. 하나가 아니면 소유권 보류(시간 1번, 대표 행 결정적). `BATCH_WINDOW_MARGIN_SEC`(600)은 그대로.
   **시간 미확인은 0초가 아니다** — 화면은 '—' 로 적고 Batch 전체 시간을 Error 시간으로 복사하지 않는다.
   검사된 Wafer 가 하나도 없고 정상 통과도 없는 시도는 `kind="batch"` 행 하나로 만들어 `Batch Start~End` 를
   오류 시간으로 쓰고, 그 배치의 나머지 행(LoadPort/Slot 자리표시 포함)은 `BATCH_FAILED` 로 묶어 따로 세지 않는다.
   ★ D56·D58(9/20, D54 개정): 화면 모델은 장비마다 **1분 단위 시간축에 한 번만** 배정한다 — INI 시각 구간(측정)을 먼저 놓고, Report 의 배치 시작~종료에서 남은 빈 분을
   그 Report 의 **INI 없는 Pass·Error 행들이 똑같이 나눠 갖는다**(Pass 행은 이력대로 Scan/Rescan, Error 행은 Error, Skipped·중단 행은 0). 장비-일 50% 문턱도 3분 표식도 없다.
   이것은 화면 규칙이다 — 수집기는 여전히 시각을 지어내지 않고 행의 `wafer_start_time` 은 비워 둔다. 장비 팝업이 'n장은 INI 가 없어 배치 시각으로 추정' 과 시각 확인 비율을 적는다.
   10/11(Report 덮어쓰기): 그 한 줄을 **다른 시도가 덮어씀(STALE) · INI 없음 · 추정 분 · 스캔 안 함(건너뜀 · 중단, 0분) · 스캔 후 중단(Wafers Scanned = Pass + 1, 0분)** 으로 나눠 적고(`iniNote` · 장비-일 `iv`), 선택 Lot 에 '나중 시도'(같은 Job · Lot 원문 · Wafer — 같은 INI 자리를 늦게 쓴 Report)와 Report 요약 두 값을 보인다. **분은 옮기지 않는다** — 덮어써진 장의 시간은 지금 규칙이 가장 정확했다(INI 절반을 가린 시험에서 오차 가운데 5~17%, Avg. Scan Time 은 늘 30% 짧음).
6. **런처 exe 에는 앱 코드가 0줄이다.** `scripts/exe_launcher.py` 는 표준 라이브러리만 import 한다
   (PyInstaller 의 FrozenImporter 가 디스크의 새 코드를 가린다). `hiddenimports=[]`, `pathex=[]`, 앱 패키지는 `excludes`.
7. **`app.new` 는 완성·검증된 트리만.** `app.new.part` 에 만들고 검증 후 rename 한 것이 준비 신호. VERSION 은 스테이징 트리에만 쓴다.
8. **사용자 문구는 `aoi_capacity/i18n/ko.py` 에만.** 위젯·업데이터·워커에 한국어 리터럴을 두지 않는다(로그 메시지는 예외).
   가드 `test_no_hardcoded_korean.py` 는 `cli.py`·`utils/config.py` 도 본다 — CLI 도움말·출력은 ko.py `CLI_*`, 설정 검사 문구는 `CFG_*`(C12·C13).
   행 데이터의 `data_issue` 자유 문장도 새 행에는 쓰지 않는다 — 코드(`issue_codes`)만 캐시에 두고 문장은 출력 때 `ko.ISSUE_TEXTS` 로 만든다(아래 행 계약).
9. **긴 작업은 UI 스레드 밖에서.** 코어 함수는 `progress(done, total, phase)` 콜백을 받고, 총량을 모르면 `total<=0`(busy) 로 보고한다.
   NAS 읽기는 **기다리는 시간이 대부분**이라(SMB 왕복 지연) 장비 나열도 Report 읽기도 **NAS 마다** `read_workers` 개씩
   동시에 한다(`collect._run(group=nas_group)`, 기본 8 · 1 이면 예전처럼 한 줄로 · 전체 `MAX_READ_THREADS` 64 상한). NAS 는 경로 글자로만 가른다 —
   UNC 는 호스트, 드라이브 문자는 연결된 UNC 의 호스트(모르면 문자) — 드라이브 X·M·V·P·Y·I 가 같은 NAS 면 OS 가 알려 준 호스트로 한 묶음이 되어 예전과 같다(서로 다른 NAS 인지는 확인 대기, `net use`) —
   장비 순서로 줄 세우면 스레드가 한 NAS 에 몰렸다(9/18 30일치 실측 읽기 79분). 풀은 하나, 한 작업이 예외면 새 작업을 꺼내지 않고 입력 순서로 가장 앞선 예외를 던진다. ★ 스레드는 **읽기만** 한다 —
   캐시·커서·오류 목록에 넣는 일은 전부 메인 스레드가 `plan` 순서대로 하므로 결과가 순서에 좌우되지 않는다.
   회귀 가드: `test_collect_incremental.py` 가 1·2·8·32개로 읽은 결과의 지문과 커서가 같은지 본다.
   읽기에 실패한 Report 는 수집을 마무리한 뒤 **한 번만** 다시 읽는다(`collect.RETRY_FAILED_ONCE`, D113 — 첫 `_run` 이 끝난 뒤 따로 돌려 풀을 겹치지 않음, stats `retry_reports` · `retry_fixed`; 그래도 실패하면 예전처럼 다음 수집의 재시도 목록).
   Report 폴더 확인 결과는 ①게이트 단계에서 ②폴더 이름 단계로 넘긴다(장비마다 Report isdir 1번, PC-10). 장비 확인(Report/Scanresult 폴더 · 백업 나열 · 연결 확인)도 `devices._pmap` 으로 `read_workers` 개씩 동시에 하되 **범위 게이트를 지난 장비만**, 결과·로그는 입력 순서,
   취소는 새 작업 제출만 멈춘다(SMB 호출을 중간에 끊는다고 주장하지 않는다). 동시성 예산은 하나 — Report 읽기 단계 안에 풀을 겹치지 않는다(C08, 가드 `test_parallel_device_check_stays_in_scope_and_matches_serial`).
10. `requirements.txt` 변경은 업데이트가 통째로 실패할 수 있는 지점 — 작업 요약에 반드시 표시하고 `--upgrade` 는 쓰지 않는다. 테스트는 실제 pip 을 절대 실행하지 않는다.
11. **일은 추론 난이도로 모델을 나눠 맡긴다**(사용자 지시 10/10, 기본은 Opus): 정말 단순한 일(파일 찾기 · 반복 치환 · 표 정리 · 테스트 실행 · 값 조회)은 `Agent(model="haiku")`, 가벼운 일(집계 · 예시 고르기 · 스크립트 정리)은 `sonnet`, 추론이 필요한 일(설계 · 통합 · 규칙 결정 · 결과 검증)은 메인(Opus), 고난도 분석 설계 · 새 분석 방법 · 새 시각처럼 넓은 시야와 날카로운 추론이 필요한 일만 `fable` — **Fable 을 쓸 수 없으면(오류 · 사용 불가) 같은 지시로 `opus` 에 다시 맡긴다**(사용자 지시 10/11). 서로 기다리지 않는 일은 백그라운드로 병렬로 돌린다.
    **Fable 은 데이터를 직접 읽지 않는다**(사용자 지시 10/11 — 목표: Fable 비용을 10/11 의 20% 이하로). 10/11 실측으로 Fable 작업 하나가 $5~11 이었고 그중 55~60% 가 캐시 쓰기였다 — 스크립트 출력 · 원문을 읽을 때마다 대화가 커진 탓(시작만 해도 약 9만 토큰).
    그래서 ① 메인(또는 Haiku)이 자료의 모양(파일 · 열 · 표본 몇 줄 · 이미 아는 숫자)을 1만 토큰 안쪽 요약으로 준비하고 ② Fable 은 그 요약만 보고 **분석 계획**(어떤 파일을 어떻게 읽고 무엇과 무엇을 비교할지 · 스크립트 사양 · 검증 기준 · 예상 함정)을 쓰고
    ③ Sonnet 이 스크립트를 짜 돌리고 Haiku 가 실행 · 정리하며 ④ 결과 표(5천 토큰 안쪽)를 **같은 Fable 에 SendMessage** 로 돌려 해석 · 새 시각을 받고 ⑤ 메인이 검증한다. 여러 질문은 Fable 하나에 묶는다.
    이미 정해진 숫자를 다시 얹는 계산 · 집계 · 비교표 · 검증 재실행은 Fable 이 아니라 Opus 이하가 한다.

## 외부 스킬
`.claude/skills/` 에 설치한 스킬의 출처 · 고정 커밋은 그 폴더 `README.md`. **ponytail 은 lite 또는 off** 로 쓴다(`/ponytail-review` · `/ponytail-audit` 위주) — 위 절대 규칙의 방어 코드(NAS 가드 · 범위 게이트 · STALE)는 줄일 대상이 아니다.
graphify 는 아래 '코드 지도' 절대로 쓴다.
10/18 추가: superpowers(작업 절차) · Addy Osmani 6개 · ECC 발췌(스킬 6 + 에이전트 `silent-failure-hunter` · `python-reviewer`) · 디자인(`ui-ux-pro-max` · `design-dna` · `frontend-design` · Emil Kowalski 4개). 목록은 `.claude/skills/README.md`.
**스킬은 알아서 쓴다**(사용자가 초보라 자동을 원함): 읽기 · 검토 · 디버깅 · 설계 조언 스킬은 묻지 않고 쓰고 쓴 스킬 이름을 답에 한 줄 밝힌다. 여러 파일을 고치거나 지우는 스킬(`deprecation-and-migration` 실행 · `ponytail-audit` 결과 적용 · `using-git-worktrees`)만 먼저 묻는다.
**겹칠 때 우선순위**: 이 CLAUDE.md(절대 규칙 · 화면 모델 · 모델 배분 규칙 11) → 작업 절차(superpowers) → 관점(Addy · ECC · ponytail) → 디자인 스킬(화면 규칙 → `impeccable` → 나머지).
10/20 추가: `motion-reference`(motion-reference.takayustudio.jp 모션 사전 — 라이선스 명시 없음이라 링크만, 코드 복사 금지) — 판단(`design-motion-principles` · Emil) 다음, 구현(`gsap` · `animate-css`) 전에 이름 · 시간 · 이징만 고르는 데 쓴다.
10/29 `deep-interview`(`/deep-interview` 로 직접 부를 때만) 는 OMC 플러그인 도구가 없어 이렇게 읽는다: `state_write`/`state_read` → `.omc/state/deep-interview.json` 을 Write/Read, `oh-my-claudecode:explore` → `Explore` 에이전트, `AskUserQuestion` 이 없으면 평범한 질문 하나, 스펙 `.omc/specs/` 는 커밋하지 않는다(`.gitignore` 의 `.omc/`), 인터뷰 뒤 실행(`omc-plan` 등)은 없고 `writing-plans` 로 이어 가거나 스펙에서 멈춘다.
디자인 · 모션 스킬이 CDN · 웹폰트 · React 를 권해도 결과 HTML 의 '바깥 요청 0건' 규칙이 이긴다. ECC 의 토큰 설정(기본 모델 sonnet · 서브에이전트 haiku)은 가져오지 않았다 — 규칙 11 과 충돌.

## 코드 지도(graphify) — 고치기 전에 먼저
코드를 고치는 일(버그 · 기능 · 리팩터)은 파일을 열기 전에 지도부터 본다(사용자 요청 12/12 — 토큰을 아끼고 길을 잃지 않게). 문서 · 설정만 바꾸는 일은 건너뛴다.
1. `python dev/tools/graphify_map.py` — main 푸시마다 Actions 가 올리는 `graphify-out` 브랜치의 지도를 `graphify-out/` 에 받고, 지도에 아직 없는 변경 파일을 적는다. 목록의 파일은 직접 읽거나 `--build`(이 작업 폴더로 다시 만듦, 10초 남짓). 네트워크가 없으면 `--offline` · `--build`.
2. 고칠 함수에서 영향 범위를 잡는다: `graphify affected "함수()"`(부르는 쪽 2단계) · `graphify callers 함수` · `graphify tests 함수`(돌릴 테스트) · `graphify def 이름` · 모르는 곳은 `graphify query "단어 몇 개" --budget 1500`. 그다음 **나온 파일:줄만** 연다 — 파일 통독 · 저장소 전체 grep 부터 하지 않는다.
3. 지도는 AST 라 동적 호출 · 문자열 키 일부를 놓친다(`callers` 는 rg 로 다시 보고 graph-miss 를 따로 적는다). 결과 화면 JS 는 `_template_inline.js:줄` 로 나온다 — 그 파일은 없고 template.html 의 스크립트이니 함수 이름으로 찾는다. 절대 규칙(NAS 쓰기 · 범위 게이트)은 지도와 별개로 가드 테스트로 확인한다.
4. 답과 PR 본문에 한 줄: `지도: main abc1234 · affected "X()" → 파일 n개` 처럼 무엇을 물어 무엇을 열었는지.
`graphify` 명령은 개발 PC 에만 `pip install graphifyy`(requirements 에 넣지 않는다). 지도는 `--code-only`(docs/ · .claude/ 는 `.graphifyignore`), `graphify_build.py` 가 인라인 JS 까지 넣는다. graphify-out/ 은 main 에 커밋하지 않는다.

## 레이아웃
- `main.py`(진입), `aoi_capacity/`(앱: `collect.py`, `cli.py`, `devices.py`, `scope.py`, `nas_guard.py`, `i18n/`, `utils/`, `workers/`,
  `ui/` — 수집 UI 만: `pages/collect_page.py`·`devices_page.py`·`settings_page.py`), `scripts/`(런처·빌드), `dev/`(테스트), `docs/`.
- **결과 화면 재설계 프로토타입**은 `docs/design/dashboard-redesign/`(Claude Design handoff 9/19: `RULES.md`·`CHANGELOG.md`·`app/*.dc.html`·`aoi-data.json`).
  DC 런타임(`support.js`) 위에서 도는 **별도 화면**이고 제품 `template.html` 과 계산 규칙이 여러 곳에서 다르다(추정·Error 단위·재스캔 정의·Job/Lot 이름) —
  **이식은 9/20 에 끝났다**(D47~D59). 제품 규칙의 정본은 아래 모델 절이고, 원 디자인과의 차이표·살아 있는 파일 목록은 `docs/design/dashboard-redesign/STATUS.md`(S07).
  끝난 PROMPT·patch·시안은 `archive/design/` 으로 옮겼다(D62, `archive/SHA256SUMS` · 가드 `test_archive.py`). 데이터 `aoi-data.json` 은 `scripts/make_aoi_data.js`(디자인 세션 원본 그대로, Node, 표준 라이브러리 없음 — 9/20 원본 입력으로
  바이트 동일 재현 확인)가 수집 결과 HTML 의 embedded JSON 에서 만든다. 규칙의 **원본 정의는 이 JS** 다(RULES.md 와 다른 곳은 `scripts/README.md`).
  오프라인 단일 HTML 은 `python dev/tools/design_bundle.py`(표준 라이브러리, 가드 `test_design_bundle.py`)로 만들며 생성물은 커밋하지 않는다.
  업데이트 payload 는 **허용 목록**(`updater._UPDATE_TOP_ALLOW`: `main.py` · `requirements.txt` · `aoi_capacity` · `scripts`(`_UPDATE_KEEP_ONLY` 로 다시 거름) + 생성한 `VERSION`)뿐이다 — `docs/`·`dev/`·`진행상황.md` 는 들어가지 않는다(S01, 가드 `test_update_payload.py`).
- 수집 창 실행 bat 는 `scripts/run_collector.bat`(12/12) — 코드 폴더에서 `python main.py` 대신 더블클릭. 파이썬은 exe-lite `..\..\python` → `.venv`·`venv` → `py` → `python` 순, 창을 띄우기 전에 `import PyQt6.QtWidgets` 로 확인해 실패면 이유 + pip 안내 + pause(스스로 설치하지 않음), 통과면 `start` + pythonw, `debug` 인자는 콘솔 유지. ASCII · CRLF, 배포본 포함(`_UPDATE_KEEP_ONLY`), 가드 `test_run_collector_bat.py`.
- 코드 받기 도구는 `scripts/update_code.py`(+`update_code.bat`) — 브랜치는 파일 맨 위 `BRANCH` 상수.
  git 폴더면 fetch+ff-only(더티면 중단), zip 폴더면 바뀐 파일만 덮어쓰고 `_backup_…` 을 남긴다(가드: `test_update_code.py`).
- 현장 샘플 수집 도구는 `scripts/collect_sample.py`(+`make_sample.bat`) — 표준 라이브러리만 쓰고 NAS 는 읽기만 하며
  Lot 폴더만 정확 경로로 나열한다(가드: `test_collect_sample.py`). 배포본에도 들어간다(`_UPDATE_KEEP_ONLY`).
  `--all` 은 파일 위쪽 `DEVICE_ROOTS`(전 장비 경로, 사용자가 고치는 값)를 차례로 훑어 **zip 한 장**을 만든다.
  Lot 을 못 읽은 Report 는 **나열하지 않는다** — 그러면 Setup 폴더(= 다른 Lot 전부)를 훑게 된다(실물 AOI-18).
  한 대가 막혀도 계속하고, 맨 위 `요약.json`/`요약.txt` 에 장비별 점검 사실(폴더 이름·Job/Setup 유무·시각 표기·
  읽지 못한 시각 수·Lot 표기·INI 유무)을 남긴다. 이 도구는 사용자가 경로를 직접 지정하는 조사용이라
  `scope.py` 의 수집 범위와는 별개다 — **앱의 수집 경로는 여전히 범위 안 장비만 읽는다**.
- Wafer 폴더 로그 모으기 도구는 `scripts/collect_wafer_logs.py`(+`make_wafer_logs.bat`, 10/9) — collect_sample 과 같은 원칙(표준 라이브러리 단독 · NAS 읽기만 · 저장 위치가 NAS 드라이브면 거부 · 배포본 포함).
  최근 Report 로 Lot 을 갈래별로 고르고, Report 로 계산한 **정확한 Lot 폴더** 아래 Wafer 폴더 **안만** 읽는다(Scanresult 재귀 검색 아님). `.dat`·이미지는 담지 않고 목록에만, Lot 안 같은 내용은 한 번,
  zip 은 `PART_MIN`~`PART_MAX`(25MB~29.9MB)로 나눈다 — 파일 하나의 압축 크기를 `MAX_COMPRESSED` 로 막아야 앞 장이 25MB 아래로 끝나지 않는다(가드 `test_collect_wafer_logs.py`).
  `--wide`(2차 수집, 10/10, `TOOL_API` 3)는 Wafer 폴더 **맨 위 한 번 나열**에서 `WIDE_FILES`(ScanLog · ProductionInfo · ProductInfo · WaferInfo · Recipe.ini · RecipesInfo · ExtendedScanMetaData_* · 보정 · 얼라인 · 결함 이미지 목록)만 읽고 나머지는 Wafer 마다 개수 한 줄,
  **파라미터 표본**(10/10): Lot 마다 첫 · 마지막 Wafer 는 `walk_wafer_params` 로 그 Wafer 폴더 **안에서만** 하위 폴더(`Zones/` · `Recipe2-Zones/` · `TrainData/` …)까지 `PARAM_EXT` 텍스트를 전부 읽는다(`WaferInfo.org` 바이너리 · 이미지 · .dat 는 개수만, lots.json `param_wafers`).
  Report 이름의 날짜는 **YY-Mon-DD**(`name_day` — 10/10 까지 DD-Mon-YY 로 읽어 '최근 며칠' 이 걸리지 않았다, 가드 `test_report_name_date_is_year_month_day`).
  Report 는 장비마다 기간 전체에 고르게(`survey_device(spread)`) 열고 Lot 은 장비를 돌아가며 하나씩 · 장비 안에서는 `spread_order`(양 끝 → 가운데 → 사분점) — 기본 30일 · 300 Lot · 상한 600.
  **`--all`(30일 전체, 10/10, `TOOL_API` 4)**: 기간 안 Report 를 **전부** 열고(둘러볼 때 읽은 Report 는 로고를 떼고 압축해 두어 다시 읽지 않음) 같은 Lot 폴더를 가리키는 Report 는 한 Lot 으로 묶어 Lot · Wafer 를 전부 본다.
  Wafer 마다 `ALL_FILES`(WaferInfo · ScanLog · ProductionInfo · Wafer2Table · RecipesInfo) + ExtendedScanMetaData_* 만 읽어 **Lot 마다 종류별 한 파일**(`_묶음/<파일>.txt`, `### <Wafer>\t<크기>\t<시각>` 줄로 구분)에, MoveResultFlag 는 열지 않고 있는지만,
  Lot 의 첫 Wafer 는 파라미터 표본(`PARAM_SKIP_RE` 결과 파일 제외) — **같은 내용은 모든 Lot 에 걸쳐 한 번**(`gseen`). Lot 은 `LOT_INFLIGHT` 개씩 동시에 읽고(`read_lot_all`, 스레드는 읽기만) 메인 스레드가 순서대로 담는다(`pack_lot_all`). 기본 30일 · 상한 24시간.
  **Job별 최소**(`--per-job-min` 15 · `--look-back` 90): 최근 30일은 전부 담고, 30일 안에 Lot 이 모자란 Job(원문)만 그 Job 의 옛 Lot 으로 15개까지 채운다. **zip 최대 10장**(`MAX_PARTS` · Packer `_Full`), 첫 · 마지막 Wafer 파라미터 표본.
  **암호화**(`encrypt_bytes`/`decrypt_bytes` — SHA-256 키스트림 XOR + HMAC, 표준 라이브러리): `--all` 출력은 `.enc`(`--no-encrypt` 로 끔), 키는 `_enc_secret`(env `AOI_LOG_KEY` → 없으면 `ENC_KEY` 저장소 상수 — 전송·공유 노출을 막는 수준, 강한 비밀 아님). 해독은 `--decode <파일>.enc`(XOR 한 번, 토큰 안 듦 — 샌드박스에서 zip 으로 풂, 머리말 64바이트).
  수집 창 카드('Wafer 로그 30일 전체 수집')와 `workers/wafer_logs.py` 는 10/27 사용자 요청으로 지웠다(조사 끝) — 스크립트는 bat 로만 돌리고 앱 패키지를 import 하지 않는다.
- **공유 폴더 시험 도구**는 `scripts/share_probe.py`(+`share_probe.bat`, 10/23 — LOT 추적 화면을 팀 공유 폴더에 올리기 전 조건 확인) — 표준 라이브러리 단독 · 배포본 포함. 쓰기는 `<공유 폴더>\_aoi_share_probe\` 안과 로컬 결과 폴더뿐, 공유 폴더가 장비 NAS 아래이거나 **같은 공유**(이름 · IP · 드라이브 문자 어느 표기든, devices.csv 기준)면 아무것도 쓰지 않고 멈춘다. 시험 페이지는 가짜 데이터(회사 데이터 아님)로 열기 시간 · gzip 풀기 · 교체 중 열기 · 장비 폴더 링크 · 쓰기 권한을 팀원 PC 에서 재고 바깥 요청 0건. `--clean` 은 표식 파일에 적힌 것만 지운다(가드 `test_share_probe.py`). 수집 창의 '공유 폴더 시험' 카드와 `workers/share_probe.py` 는 10/27 에 지웠다(시험 끝).
- **실패 로그 수집(10/20, `aoi_capacity/failures.py` · `workers/failure_logs.py`)**: 수집 창 '장비' 구역 카드 — 지난 N일(1~90, prefs `fail_log_days`)의 실패를 app.log 여러 판 · 캐시 `failed`/행 · 장비 확인(`devices.resolve_devices` 와 같은 범위 게이트)에서 모아 로컬 zip 한 장
  (요약 · 실패목록.tsv · 장비상태.tsv · app.log 발췌 · 실패 파일 내용, **암호화 없음** — 사용자 10/20). 실패한 파일은 허용 장비의 장비 폴더 아래 **정확한 경로만** 읽기 전용으로 읽고(범위 밖 장비는 목록에서도 뺀다), 저장 위치는 `nas_guard.assert_local`.
  KLA 읽기 실패는 캐시에 남지 않아 `[수집 상세]` 의 `오류 …` 줄이 유일한 기록이다. 가동률 수집 · Wafer 로그 수집과 동시에 돌지 않는다. 가드 `dev/tests/test_failures.py`.
- Lot 이름의 작업 표기는 `collect.scan_type` 이 읽는다: `RE`·`RESCAN` → RESCAN(노랑), `REWORK` → REWORK(보라).
  `TEST` → TEST(회색). 토큰이 통째로 맞을 때만 걸린다(`RETURN`·`REX`·`TESTER` 제외).
  **`SRD`·`DIA`·`3D`·`EDGE`·`BUMP`·`PIDS3/5/7/9`·`RDL2/3/4`·`TPST6`·`TPDV`·`WBG`·`STRIP`·`DUMMY`·`RW` 는
  전부 정상 검사**다(사용자 확정 — `RW` 는 확실하지 않아 정상으로 둔다). RESCAN·REWORK 도 가동률에 포함한다.
  **`TEST` 는 분모(24시간)에는 들어가되 분자(실가동)에서만 뺀다**(사용자 확정 — 양산을 위해 돈 게 아니다).
  오류 건수에도 넣지 않는다. 화면에서 사라지지는 않는다: 타임라인에 분홍 점무늬 띠, 제목에 'Test n건 제외',
  Lot 목록에 '시험 · 제외' 표. 빼는 것과 없었던 것은 다르다.
- 행 데이터 계약(`collect.OUT_COLS`, **32열 · `ROW_SCHEMA_VERSION` 10**): `kind`("" = Wafer 한 장 · "batch" = 통째로 실패한 시도 · "slot" = 일부 성공한
  배치의 자리표시 행 Error 를 Report 당 1건으로 합성한 사건, D38), `batch_end`,
  `job`·`setup`(Report 안의 `Job/Setup`, 없으면 파일명 규칙), `report`(BatchReport 파일 이름 — 화면에서 그 파일을 다시 여는 근거),
  `cause`(원인 코드들, 규칙 순 세미콜론) · `outcome`(종료 결과) · `norm_status`(호환: 원인이 있으면 첫 원인, 없으면 결과) — **원인과 결과는 다른 축**(D43),
  `scan_type`("" · RESCAN · REWORK · TEST — 겹치면 TEST → RESCAN → REWORK 순), `scan_mode`(MULTI · SINGLE · "" — Wafer 폴더 `RecipesInfo.ini` 에 레시피 둘 이상이면 MULTI, INI 만 있으면 SINGLE(**PASS 로 끝난 장만** — 첫 레시피에서 멈춘 장은 빈 값, 화면이 D78 로 채움, `collect.rdl_mode_from`, 11/25), 표·요약만이면 `|` 가 있을 때만 MULTI, D74·D75), `ini_match`(EXACT · NOT_FOUND · MOVED_ONLY · NO_WAFER_ID · READ_ERROR · STALE · BATCH_FAILED · BATCH · BATCH_SLOT),
  `wafers_scanned` · `avg_scan_time`(Report 요약 원문, Report 마다 같은 값 — Wafers Scanned = 스캔이 끝난 장 수 · Avg. Scan Time = 첫 레시피 ScanLog 평균이라 **시간 계산에 쓰지 않는다**, 10/11) · `cr_every` · `af_every`(Recipe.ini 의 CleanReferenceEvery · AutoFocusEvery 를 None · Lot · Wafer 로 — `RECIPE_TAB_JOB_RE`(RDL · TB500 PI2~4) Job 만, Report 마다 INI 를 찾은 첫 Wafer 폴더에서 한 번 — 파라미터 수집이 같은 폴더의 Recipe.ini 를 이미 읽었으면 그 바이트로(다시 열지 않음, PC-08), 10/11),
  `scan_sec`(실제 촬영 초 — EXACT 장마다 Wafer 폴더 ScanLog.ini `Duration`(첫 레시피만) + 멀티면 `ExtendedScanMetaData_<레시피 2>.json` 시작 ~ 장 끝(첫 레시피와 겹친 만큼 · 마무리 `SCAN_TAIL_SEC` 20초 제외), 장 시간 상한 · 근거가 안 맞으면 빈 값, 10/11 — RecipesInfo.ini 는 RDL 이면 모든 EXACT 장, 그 밖은 ScanLog 가 있는 장만 열고 같은 Report 첫 장에 없으면 나머지 장은 열지 않는다(PC-01) · scan_mode 판정은 여전히 RDL 만),
  `slot_no`(카세트 슬롯 번호 — Camtek WaferInfo.ini `ActiveSlot`(이미 여는 파일) · KLA 결과 파일 `Slot N;`(없으면 Wafer 폴더 이름 끝), EXACT 장만, AOI 레시피 검증(coding 저장소)과 같은 출처 — LOT 추적의 'Slot No · Wafer ID' 카세트 지도 · 격자 줄 이름, 10/24),
  `faults` · `scanned_dice` · `yield`(Report 표의 Faults · Scanned Dice · Yield **원문 그대로**, 합성 행은 빈 값 — 옛 캐시 행에는 없어 `--rebuild-all`(또는 `--refresh-window N`) 재수집으로만 채워진다),
  `time_basis`(STRICT_IN_BATCH · TOLERANCE_ONLY · OUTSIDE_BATCH · BATCH_ONLY · MISSING · INVALID · UNKNOWN_BATCH), `slots`(slot 행의 영향 Slot 수),
  `issue_codes`(C12: `CODE` 또는 `CODE=인자,인자` 를 `;` 로 이은 목록, `collect.ISSUE_CODES` 17개 — 인자 안의 `% ; = ,` 만 퍼센트 이스케이프, 경로·한글은 그대로).
  **캐시에는 코드만** 두고 사람 문장(`data_issue`)은 `collect()` 끝의 `render_issue_rows` 가 `ko.ISSUE_TEXTS` 로 채운 사본에만 있다(캐시 행 불변) — 문구를 고쳐도 재수집이 필요 없다.
  옛 캐시 행의 `data_issue` 자유 문장은 파싱하지 않고 그대로 나간다(옛·새 혼재 허용, 가드 `test_issue_codes.py`). `write_html`/`_write_csv` 를 캐시 원본 행으로 직접 부르면 문장이 비어 있다.
  열은 **이름으로** 읽는다(고정 인덱스 금지) — 화면(template)은 `status` 원문에서 첫 원인(`causeOf` = 유형)만 쓰고, 합성 행(batch: 배치 시각을 Wafer 시각으로 가진 Error 1건 · slot: 시각 없는 Error)은
  다른 행과 같은 규칙으로 모델에 들어간다(디자인 데이터도 제품 HTML 에서 그대로 뽑았다). 캐시는 `PARSER_VERSION` 이 다르면 `_rederive_rows` 가 NAS 없이 재분류·재합성한다.
  옛 standalone HTML 파일 자체는 옛 JS 를 실행한다 — 최신 규칙으로 보려면 재생성(재수집 또는 `write_html`).
  분류 규칙은 `collect._CAUSE_RULES`(16개, 구체 원인 → 일반 반송 fallback) + `_OUTCOME_RULES`(PASS · USER_CANCELLED · UNKNOWN · USER_ABORT · SKIPPED · ABORTED)이고
  template 의 `CAUSE_RULES`/`OUTCOME_RULES` 와 **정규식 글자까지 같다**(가드: `test_template_contract.py`). 213문구 전수 표 `dev/samples/status_mapping_2026-09-18.tsv` 는 사람이 검토한 고정 fixture 다(`test_status_mapping.py` 가 Python·JS 를 대조).
  ★ 원인 규칙을 전부 먼저 보고 결과를 정한다 — `Failed to read wafer id … Wafer Skipped.` 는 원인 ID_READ_ERROR + 결과 SKIPPED(예전엔 건너뜀에 묻혔다, 192행).
  반송 실패 문구는 `… Batch Aborted. Skipped.` 로 끝나지만 원인 WAFER_LOST 가 먼저라 안전하다 — 회귀 테스트는 그대로 둔다.
  실패 배치의 대표 행·원인은 `_lead_error_row` 가 결정적으로 고른다(근거 행 많은 원인 → 규칙 순 → 원문 사전순, 원인은 자식 행 합집합) — 부모 `Aborted.` 가 자식 Error 를 가리지 않는다(E04).
- `LoadPort A` · `Slot n` 은 Lot·Wafer 가 아니라 자리표시다(`collect._is_placeholder`). Lot 이 비면
  `os.path.join` 에서 그 칸이 사라져 **다른 Lot 의 INI** 를 가리키므로 경로를 아예 만들지 않는다.
  배치 행의 Lot 도 자리표시를 거른 뒤 고른다 — 못 고르면 빈칸으로 두고 화면이 `(LOT 확인 불가)` 라 적는다.
- HTML 에 박는 JSON 은 `collect._embed_rows` 가 접는다 — `POOLED_COLS`(시각 두 열 빼고 전부)를 문자열 풀의
  번호로 바꾼다. 30대 × 90일이면 행이 십수만 개라 접지 않으면 HTML 이 수십 MB 가 된다. template 의 로더가 편다.
  CSV 는 사람이 읽는 파일이라 접지 않는다. 데이터 JSON 의 `<` 는 모두 `\u003c` 로 바꾼다(JS-05 — `<!--<script` 이중 이스케이프, 둘로 나눈 `_payload_join` · 화면 사본 저장도 같다).
  로더는 `#embedded` 를 읽은 뒤 비우고(PH-08 — 압축본도, 사본 저장은 사본 쪽을 새로 채운다) `unfold` 는 열 이름 생성기로 행 객체를 만든다(PH-07). 탭 본문의 렌더 오류는 그 탭 안에만 보인다(`safeHtml`, JS-03).
  **캐시 파일 안 행도 접혀 있다**(`rows_fold` = {v, cols, pool}, 빠진 열 −1, CORE-07) — 점검 도구 · 테스트는 `collect.read_cache_file` 로 읽는다(옛 펼친 형식도 읽음, `CACHE_FORMAT` 2 그대로).
  수집 끝 세 장(결과 · LOT 배포 · 전체 배포)은 `HtmlPrep`(템플릿 · 날짜 · 접은 행 JSON · 파라미터 Job 묶음)을 나눠 쓴다 — 결과 바이트는 같다(가드 `test_html_prep.py`).
- **결과 화면 모델은 template 의 `buildModel(rows, meta, rules)`** — 프로필이 둘이다(`RULES.profile`). **product(기본, `buildModelV3`, MODEL_VERSION 8 — 3 + D76 멀티/단일 Job 나눔 + D78 판정 채우기 + D87 이름 바뀐 재검사 · 모니터 Job + 10/30 `lots[18]` PASS 장 수 + 11/25 PI 는 Job 을 나누지 않음)** 가 제품 규칙이고,
  **legacy(`buildModelLegacy`)** 는 `docs/design/dashboard-redesign/scripts/make_aoi_data.js` [원본] 이식으로 네 스위치를 끄면 스크립트와 같은 출력(가드 `test_legacy_profile_equals_the_design_script…`) — 디자인 동일성 근거일 뿐 제품 정답이 아니다.
  공통 도우미(`P`·`lotName`·`jobKey`·`matKey`)는 두 프로필이 같이 쓴다. 규칙을 바꾸면 `MODEL_VERSION` 을 올린다. 열 때마다 원천 행에서 다시 계산한다(저장하지 않는다).
  - **product 알고리즘(D56 · 9/20)**: 장비마다 로드 첫날 00:00 기준 1분 축(`kind` Int8Array — `meta.range` 가 있으면 기간 첫날 − 1일 무렵부터(장비마다 이어진 · 겹친 Report 가 고정점, 더 옛 Report 는 Rescan 판단에만) 기간 끝 + 2일까지, JS-06)에 ① INI 시각 구간을 Error > Scan > Rescan > Test 순으로 배타 배정(같은 Report 같은 종류의 3분 이하 틈은 이어 칠함)
    ② 각 Report 의 배치 창에서 아직 빈 분을 그 Report 의 INI 없는 Pass·Error 행들이 **똑같이 나눠 가짐**(Pass → 이력대로 Scan/Rescan, Error → Error — D58 '시각 없는 Error = 배치 창의 빈 시간', Skipped·중단은 0, PASS·원인 없는 Report 는 D52 로 ABORTED)
    ③ **Error 를 담은 Report 가 끝난 뒤** 다음 활동까지(관측 종료·그날 자정 중 이른 것까지, D44)를 '에러 후 대기'(Report 안에서 Error 뒤 스캔이 이어지면 그 사이는 스캔)
    ④ 날짜 경계로 잘라(D04) 장비-일 값을 만든다 — 시간은 걸치는 날마다, Error 건수(Lot 단위)·Wafer 수는 시작일에 한 번. **불변식**: 장비-일마다 r+d+t+x+s ≤ den, seg 는 서로 겹치지 않음(30일치 slow 가드).
  - 장비-일 값 `t`: `r` Scan · `d` Rescan · `t` Test · `x` Error 구간 · `s` 에러 후 대기 (전부 분) · `e` Error 건수(Lot 단위) · `w` 이 날 시작한 행 수 · `seg` [시작,끝,종류] (0 Scan · 1 Error · 2 Test · **3 대기** · 4 Rescan, 배타) ·
    `ct` {유형:[건수,Error+대기 분]} · `lots` [job,lot,a,b,w,e,dup,test,rep,causes,st,ba,bb,faults 합,faults 행 수,덮어씀 장,나중 시도(st 풀),Report 요약(st 풀),PASS 장 수] · `iv` {ov 덮어씀 · nf INI 없음 · km 추정 분 · sk 스캔 안 함 · s1 스캔 후 중단}(있을 때만, 10/11) · `sc` [실제 촬영 분, 그 장들의 INI 분](scan_sec 있는 장만 — 장비 팝업 Scan 카드 밑 '그중 스캔 n%', 가동률 값은 그대로, 10/11) · `cv` 시각 확인 %(이 날 행 기준) · `bseg`/`be` 배치 구간·점유 · `we` 이 날 마지막 대기의 끝 · `ne` 배치 시각을 받은 Pass 행 수 · `den` 분모(분).
  - 종류: 원인 코드(`CAUSE_RULES` 첫 매치)가 있으면 Error, **Lot 원문에 `TEST` 가 있으면 그 Report 의 행은 전부 Test(D64 — 원인 Error 도 Error 로 세지 않음)**,
    같은 자재의 **앞선 시도의 결과가 PASS 였을 때만** Rescan(D63, 장비 무관), 아니면 Scan. 자재 키 = `jobKey(Job)|Lot 토큰(RE·RESCAN·REWORK·SRD·R 제외)|Wafer ID(영숫자)`.
    **D87(10/11)**: Lot 이름을 바꿔 다시 넣은 재검사도 Rescan — 두 번째 키 `matKey2` = `jobKey|검사 단계 낱말(STEP_TOK: DIA·SRD·3D·EDGE·BUMP·CENTER·PCM·SPT·2D)|Wafer ID`(영숫자 6자 이상 · 숫자만이 아닌 ID 만), 앞 시도 PASS · **레시피(`recipe` 열) 같음** · 첫 키가 다를 때 `rel=2`. **Job 이 `No Pattern` 으로 시작하면 Test**(`MONITOR_JOB_RE` — 모니터 웨이퍼로 보이나 현장 확인 전, 확인되면 이 상수만 고친다).
    **Job 병합(`jobKey`)** 은 구분자·공백·대소문자 · `_Copy` · `LIVE` · 장비별 복사본 · `Test_` 접두 · 끝 4자리 날짜 · `AO`→`A0` 를 묶고 R접두어(RE·R2·R3…)와 단계 번호(PI2/PI3, RDL1~4)는 나눈다(D48-④). 통계에서만 묶고 **표기는 원문**, 표기명 21개는 `JOB_ALIAS`.
  - **판정 채우기(D78, 10/6)**: `fillModes` 가 모델 전에 scan_mode 없는 행(INI 덮어써짐 · 없음 · 옛 행)의 방식을 ① 같은 Report 의 다른 장 판정(한 Report = 한 방식, 실데이터 섞임 0) ② 같은 장비 · 같은 Job 원문에서 배치 시작이 가장 가까운 판정된 Report(추정, 실데이터 맞힘 97.5%)로 채운다 — `MODE_FILL` WeakMap, `scanMode` 가 읽고 `modeSrc` 가 출처(own · rep · near). 근거 없으면 미구분. 레시피 탭의 INI 없는 장의 장당 스캔은 그 Report 배치 창 − INI 로 잰 시간을 INI 없는 PASS 장 · 시각 없는 Error 행이 나눈 값(D56 과 같은 규칙, `src` rep) — 타일에 'INI 만' 값도 적는다.
  - **멀티/단일은 다른 Job(D76, 10/5)**: `modeJob` 이 행의 `scan_mode` 로 Job 이름을 나눈다 — 멀티면 `<줄기>-Multi`, 원문에 낱말 Multi 가 있는 Job(RDL `… - Multi`)의 단일은 `<줄기>-Single`, 근거 없으면 `<줄기>-미구분`(멀티로 합치지 않음, 화면 표기는 '-판정 못 함' — COPY-02), 그 밖의 단일은 원문 그대로. 단 **TB500 PI Job(`R_TB500_LIVE_PI2/3/4` 계열 · 복사본 · Enhanced 포함)은 나누지 않는다**(11/25 RDL-02 · `PI_ONE_JOB` — PI 는 모두 멀티로 본다 D81, 레시피 칸 '|' 몇 행이 D78 채우기로 장비 기록 전체를 `-Multi` 로 만들어 PI 비교에서 빠졌다).
    줄기 = 원문에서 낱말 Multi 를 뗀 것(`jobStem`). 표기명은 `jobAlias`(줄기가 같은 JOB_ALIAS + 접미). **자재 키(matKey · Rescan)는 원문 Job** — 멀티로 PASS 한 Wafer 를 단일로 다시 보면 Rescan. 수집기·CSV 의 job 은 원문 그대로(화면 규칙).
    레시피 탭은 고른 Job 과 줄기가 같은 Job 들(-Multi · -Single · -미구분 · 원문)을 함께 놓고 멀티 vs 단일을 비교한다(상세는 고른 Job 만).
  - **Lot 이름은 Report 파일명에서**(`lotName`, D48-⑤): 4자리 설비번호 다음 칸(없으면 날짜 앞 칸), `Setup1_`·`6324_` 접두 제거, 3글자 코드 뒤 꼬리표는 `KEEP`(DIA·2D·3D·EDGE·CENTER·RE·SRD·RESCAN·PCM·DUMMY·SPT)만 남김, 모르는 낱말이 섞이면 원문 그대로.
    product 는 Setup 이 4자리가 아닌 옛 파일명(R2)에서 표의 Lot 이 파일명 줄기의 끝과 같으면 표의 Lot 을 그대로 쓴다(D12, AOI-10 `SETUP_AMD Venice_U-Pad Dummy`).
  - **분모(D57 · D17 개정)**: 지난 날 1440분. **수집한 날(`today` = `meta.generated_iso` 날짜)은 모든 장비의 마지막 기록(관측 종료)** 까지 — 장비마다 다르지 않다. 수집 시각 + 1일보다 늦은 행(장비 시계 오류)은 관측 종료에서 빼고 `futureRows` 로 바닥글에 센다(JS-01). 기록이 없는 장비는 그날 항목이 없어 평균에서 빠진다(0% 로 채우지 않음).
    **가동률 = (r + d) ÷ den**. 평균은 값이 있는 장비만(`S.fleetUtil`, 하나도 없으면 null → '—'). 화면의 '오늘' 은 열람 시계가 아니라 수집 시각이다(D40) — 집계 경로에 `Date.now()`/`new Date()` 가 없다(가드).
  - **D09 로더**: 날짜는 숫자 범위 + 역변환 검사(2월 30일·25시·월 약어 오타 → null, 그 행은 `badRows` 로 세고 버림), `unfold` 는 cols 중복·행 길이·풀 번호 범위를 검사해 예외를 던지고 `loadDemo` 가 오류 패널로 보여 준다(무한 '불러오는 중…' 없음).
  - 화면 쪽 `S.segsOf` 는 모델의 seg 를 그대로 그리고(같은 종류 8분 이하 틈만 시각 병합, 수치 불변) 대기를 다시 계산하지 않는다. 옛 장비-일 추정(`isEst`/`estBar`)은 P4 에서 지웠다(가드 `test_removed_features_stay_removed`).
- **시작 화면(D105, 11/1 — 현택 결정 T2-B '장비 목록'; D104 '데이터 입자' 는 현장에서 끊겨 바꿈)**: `<script id="boot">`(body 맨 앞, `#embedded` 보다 앞 — 스크립트는 boot · embedded · vendor · 화면 넷)가 파일을 읽는 동안부터 덮개 `#aoi-boot`(고정 · `pointer-events:none`, 스크립트와 id 가 달라야 한다 — 같으면 스크립트가 자기를 지워 사본에서 빠진다)를 띄운다.
  **장면**: 가동률 화면의 줄 7개(장비 이름 자리 · 숫자 블록 · 24시간 트랙)가 깔리고 트랙 안의 바쁜 구간이 자라서 'AOI' 를 쓴다(5×7 비트맵 `BAR_G`, 쉬는 시간은 회색 트랙). 값이 오기 전엔 회청색, 로딩이 끝나면 범례 색(Scan · Rescan · Test · Error). 자막 · 가짜 숫자 없음, LOT 배포판도 같은 장면(`data-boot="lot"` 표식은 남아 있지만 읽지 않는다).
  **움직임은 전부 CSS 키프레임 · WAAPI 의 transform · opacity** — 프레임마다 도는 JS 가 0 이라 JSON 해석 · 모델 계산이 메인 스레드를 막아도 끊기지 않는다. Worker · 캔버스 · rAF 루프 · `blur()` 를 두지 않는다(가드 `test_boot_screen_runs_before_the_data_and_moves_on_the_compositor_only`).
  근거: D104 는 Worker 캔버스였는데도 입자 16,000개 × curl noise + Path2D 선 16,000개 stroke + dpr 2 + 걷힘 blur 로 그림 스레드 p95 65~119ms(dpr 1.5 는 12fps)였다 — `dev/tools/boot_bench`(Playwright 계측 · 변형 13종 · 결과 JSON) · 보고서 `docs/proposals/boot_lag_2026-10-31/`.
  **4초 규칙**: 페이지를 연 때부터 4초(`MIN`) 안에는 걷히지 않는다. 로딩이 길어지면(마지막 구간이 자라기 시작하고 0.36초 뒤(약 1.7초)부터 CSS 지연으로 항상 돎 — JS 타이머 없음, 11/4) **점등**(`BARS_IDLE.glow` — 구간이 읽는 순서로 차례로 밝아졌다 돌아온다, 회청색 겹 `.g` 의 opacity 만 · 한 바퀴 ≈ 구간 수 × 120ms, 현택 11/1 "'지금' 선은 구리다 → 점등, 더 잘 보이게 · 최대한 가볍게"). 다른 대기 동작(sway · wave · drift · count)은 `_bars.js` 의 `BARS_IDLE` 에 남아 있고 `bars_b.js` 한 줄로 바꾼다. 로딩이 끝나면(`AOI_BOOT.done`) 제 색으로 crossfade — 4초 전에 끝나면 걷히기 0.9초 전까지 점등을 잇다 색(`colorLeadMs`), 색이 앉고 0.5초 뒤 장면 0.16초 → 바탕은 0.1초 뒤 0.4초로 걷힌다(**opacity 만**). 신호가 없으면 4초 + 2.5초 뒤 그냥 연다, 파일을 끝까지 읽은(load) 뒤 10초 안에 소식이 없으면(잘린 파일) 덮개를 걷고 '결과 파일을 끝까지 읽지 못했습니다' 안내(JS-02), `errorPanel` 은 즉시 걷는다, 사본 저장은 덮개를 빼고 담는다.
  왼쪽 아래 단계 글자 · 진행선은 DOM(글자 교체 WAAPI · 진행선 scaleX) 이고 main 스크립트의 `bootPhase(1~4)` 를 받는 즉시 바뀐다(화면 스크립트는 단계마다 `afterPaint` 로 한 프레임 그린다). 첫 렌더는 등장 연출을 끈다(`_bootQuiet` → `G()` null), `navWarm` 은 `BOOT.warm` — 덮개 뒤에 1초 이상 남으면 그때, 아니면 걷힌 뒤. 움직임 줄이기면 완성 상태로 바로.
  **코드는 `dev/tools/boot_bench/variants/`(`_shell` + `_text` + `_bars` + `bars_b`)가 원본**이고 `install.py` 가 이어서 template 에 심는다 — template 안에서 직접 고치지 않는다. 가드 `test_boot_screen_*`(계약 · 브라우저 — 일반 · LOT 배포판) · 사본 저장 테스트.
- **화면 용어·색의 단일 출처는 template 의 상수** `RUN·DUP·TEST·ERR·STOP·IDLE·FUTURE` 와 범례(D48-⑦): Scan(진한 파랑) · Rescan(연한 파랑) · Test(보라 `#9B7FC8`) · Error(빨강) · 에러 후 대기(연한 빨강 `#E3A69D`) · 대기(회색).
  옛 용어(가동·중복스캔·Rework·중단·미가동·정지)를 화면 JS 에 다시 쓰지 않는다 — 단 **LOT 추적 탭은 사용자 요청(10/25)으로 '재스캔'**(구분 · 카드 · 범례), 다른 화면은 Rescan(가드 `test_screen_terms…`). 원본 상태 문구·Job·Report 파일명은 바꾸지 않는다.
  사용자 문구의 Lot 은 전부 LOT(현택 11/26, COPY-04). 데이터 원문 · Recipe.ini 값(None · Lot · Wafer) · 식별자는 그대로. 탭마다 단위는 하나 — RDL · '스캔을 어디에 했니?' 는 wafer, 가동률 · Overkill · TB500/Kendall 은 장, 숫자와 단위 사이 한 칸(COPY-03).
  **결과 화면 사용자 문구에는 '검사' 를 쓰지 않고 '스캔'**(11/25 D109 — 범례 Scan/Rescan 은 그대로).
- **화면 구조**(`AOI-Dashboard.dc.html` 의 로직을 순수 JS 렌더로 — React·DC 런타임 없음, `render()` 는 HTML 문자열을 만들어 **키 있는 morph**(`morphChildren`, `data-key`)로 바뀐 노드만 손댄다 — innerHTML 통째 교체는 깜박임·스크롤 튐·포커스 상실의 근원이었다(현장 보고 9/20). `data-h` 핸들러 표는 위임 클릭):
  **전환(9/20, impeccable animate 플레이북 — 상태 150~300ms · 레이아웃/오버레이 300~500ms · `cubic-bezier(.16,1,.3,1)`, 나가는 것은 들어오는 것보다 빠르게)**: 뷰가 바뀌면 옛 `<main>` 은 제자리에서 사라지고 새 것이 올라오며 나타난다,
  `data-anim` 컨테이너의 키 있는 자식은 **GSAP Flip**(`Flip.getState` → morph → `Flip.from`, 자리 이동을 transform 으로 되감기)으로 움직이고 새 자식은 `gsap.fromTo` 로 나타나며 빠진 자식은 제자리에서 사라진 뒤 제거된다,
  팝업(`.ov`)은 **animate.css** `fadeIn`/`fadeOut` + 대화상자 GSAP 살짝 떠오름. **라이브러리는 파일 안에 인라인**(`<script id="vendor">`: GSAP 3.15 + Flip 플러그인, GreenSock 표준 무료 라이선스 · `<style>` 안 animate.css 4.1.1 일부, Hippocratic 2.1 — 머리말 원문 유지, 사용자 요청 9/20)
  — HTML 은 바깥 요청 0건이라 CDN 은 쓸 수 없고, 가드 `test_no_network_use_at_all` 은 vendor 블록·라이선스 머리말을 뺀 나머지에서 URL 을 찾고 `test_vendor_block_makes_no_requests_either` 가 vendor 안의 주소를 허용 목록(gsap.com · w3.org 네임스페이스)으로 검사한다.
  **lottie-web(lottie_light 5.13, MIT)** 도 인라인 — 자산은 손으로 쓴 JSON 하나(`LOTTIE.check` 'Error 없음' 의 체크 — 웨이퍼 스캔 표식은 머리 아이콘 D103 · 시작 화면 D104 로 바뀌어 지웠다), `animationData` 만 넘기고 `path` 로 파일을 읽지 않는다(가드가 확인). Lottie 가 그린 SVG 는 `data-static` 컨테이너라 morph 가 자식을 건드리지 않는다.
  **브랜드 표식(D103, 10/30)** 은 Lottie 가 아니라 인라인 SVG(`BRAND_SVG` · `.mk.play` CSS 키프레임) — 겹 링(바깥 전체 · 안쪽 층, 끝에 Error 한 조각) · **배경 타일 없음**(10/30 현택 — viewBox 를 고리에 맞춰 잘랐다), 시작 화면이 걷힌 뒤 한 번 그려지고(그 전엔 완성 그림) 마우스를 올리면 다시, **10초마다 저절로 다시**(`BRAND_REPLAY_MS`, 10/30 현택 — 타이머도 걷힌 뒤부터, 다시 그리기는 `.again`(빈 고리 없이 25% 로 옅어졌다 채움), 창이 가려졌거나 팝업이 열려 있거나 움직임 줄이기면 건너뜀, 가드 `test_brand_mark_has_no_tile_and_replays_every_10_seconds`). 같은 그림이 탭 아이콘(`<link rel="icon">` PNG 데이터) · `ui/assets/logo.ico`(바로가기 · 실행 파일 · 수집 창, 16~256px 크기별 그림) · `logo.png`(수집 창 상단 바)다. 배포(LOT 추적 · 전체) 폴더 안 바로가기에는 아이콘을 넣지 않는다(D106, 11/4 — 탐색기가 공유 경로의 아이콘을 바로가기에 쓰지 않아 빈 모양이었다, 브라우저 아이콘이 나온다 · 예전 `AOI.ico` 는 지운다), 바탕화면 바로가기는 이 PC 의 `logo.ico` 를 가리킨다 — 생성 스크립트는 저장소 밖(프로젝트 파일 `main-icon/scripts/`), 그림을 바꾸면 넷을 같이 바꾼다.
  **3차 연출(9/20 밤)**: 카드 숫자는 값이 바뀔 때만 이전 값에서 카운트업(`cnt()` · `data-count`, GSAP), 24시간 막대는 새로 그려지거나 다른 날이 되면 왼쪽→오른쪽 sweep(`data-bar`, clip-path), 뷰가 처음 들어올 때 막대 그래프는 바닥에서 자라고 히트맵은 차례로 켜진다(`enterView`),
  날짜를 넘기면 라벨이 방향대로 미끄러진다(`slideDay`), 팝업이 열리면 무대(`.stage.behind`)는 밝기만 아주 살짝 낮아진다(움직이지 않는다 — 9/21, 물러남 scale 이 '뒷배경 재생성' 으로 보였다), 토스트·필터 칩·선택 Lot 패널은 animate.css(fadeInUp/Down).
  **4차(9/20 밤)**: 내비 표시자가 켜진 탭 아래로 움직인다(`navInd` — 자리는 `navBox` 가 소수까지 재고 `navWatch`(ResizeObserver · 글꼴 로드)가 탭 크기가 바뀌면 다시 맞춘다(10/5 '오른쪽 잘림'), 9/24 부터 **물리 모델**: 질량 10개를 이웃 스프링(k 4000 · c 115)으로 이은 사슬을 **가는 방향의 앞 끝만** 스프링-감쇠(k 1000 · c 45, 힘 상한 45000 px/s²)로 끌고 모든 질량에 바닥 마찰(−14·v) — 앞 끝이 먼저 가고 뒤가 딸려 와 **움직이는 동안 늘어나고(먼 탭 최대 약 60%, 10/19 에 191px→127px 로 줄임 — 예전 k 1500 · 450 은 3배까지 늘었다) 도착하며 줄어든다**(도착 뒤 폭이 느는 양 ≤ 3.5px). 휴지 길이는 앞 끝이 절반 갈 때까지 옛 폭→새 폭(늦게 바꾸면 도착해서 넓어진다 — 두 질량 모델과 이 모델 첫 시도가 그랬다, 실측). 부피 보존으로 두께 0.92~1.08, 가드 `test_tab_indicator_moves_like_a_body_dragged_by_its_front`. 박스는 `data-static` 세 조각(끝 · 가운데 scaleX · 끝, 둥근 모서리 유지)이고 궤적을 미리 계산해 **WAAPI transform(합성 스레드)** 으로 돌린다(`navGo` — 새 화면을 그리느라 메인 스레드가 막혀도 끊기지 않는다). 탭을 누르면 `navNow` 가 글자색·박스를 먼저 옮기고 새 화면은 두 프레임 뒤(브라우저 테스트는 `main[data-key="view:…"]` 를 기다린다). 연달아 누르면 표본 보간한 질량마다의 위치·속도에서 다시 계산, 창 크기 변경은 즉시 제자리), 카드는 들어올 때 차례로 떠오르고(`enterView` — 뷰·키 바뀐 차트·팝업 어디든), 홈 행의 %·Error 건수도 카운트업, 리포트 행 펼침·Job 이름 묶음은 높이 0 에서 열린다(`data-reveal`),
  장비 팝업 이름표는 다른 장비·날짜가 되면 차례로 내려오고 Error 팝업 타임라인 표식은 차례로 선다(`data-sig`), 로더(`loadDemo`)는 다음 틱에 해석·계산한다 — 그동안의 화면은 아래 '시작 화면'(브라우저 테스트는 `main[data-key^="view:"]` 를 기다린다). 하네스(Node)에는 gsap·lottie 가 없어 `canAnim()` false → morph 만 한다. `prefers-reduced-motion` 이면 이동 없이 opacity 만(Lottie 는 마지막 프레임 정지). 막대 폭·높이의 값 변화는 `flipBars`(ANIM-14): inline 폭 · 높이는 새 값으로 한 번에 바꾸고 칠만 translate(WAAPI)로 옛 끝에서 미끄러진다 — 줄 때는 같은 색 꼬리(`.fl` · `--fx`), 늘 때 차트는 칸 clip(`.flc`), Error 목록 0.2초 ease-out · 나머지 0.38초, 토스트는 opacity · transform 만(가드 `test_bar_value_changes_slide_on_transform_not_width_or_height`). **팝업 덱**(`state.stack`, `pushTop`·`CLOSE`·`bringToFront`): 팝업 위에 팝업을 열면 아래 것은 닫히지 않고 **새 팝업의 왼쪽 뒤로** 물러난다(`behind`, 깊이 `--d` 마다 약 130px 씩 더 왼쪽 — `layoutDeck` 이 폭 차이를 보정해 `--shift` 를 준다 — rotateY·축소·어둡게).
  맨 위 팝업의 scrim 을 **뒤 카드가 보이는 자리에서 누르면 그 카드가 앞으로 온다**(`behindAt` — transform 이 반영된 rect 로 기하 판정, 호버하면 밝아지고 커서가 손가락), 빈 자리를 누르면 맨 위가 닫힌다. 왼쪽 위 **스택 바**(`stackbarHtml`)가 열린 팝업을 순서대로 칩으로 보여 주고 칩을 누르면 그 팝업이 앞으로(키보드로도). 맨 위만 살아 있고(inert) ESC 는 맨 위만 닫는다. 860px 아래에서는 옆으로 밀지 않고 위로만 살짝.
  **5차(9/20 밤, 색·손맛)**: 데이터 색은 dataviz 규칙 — 막대 색(`background-color`)은 `RUN·ERR·HEAT` 에서만 오고 CSS 가 위가 밝고 아래가 살짝 어두운 한 겹(`background-image`)만 얹는다(`.chart .f` · `.hbar i` · `.tline i` · `.gloss`, 24시간 막대는 `S.tail` 이 두 번째 gradient 층으로) — 그래서 막대 색은 inline `background:` 가 아니라 `background-color:` 로 쓴다(shorthand 는 겹을 지운다).
  히트맵 `HEAT` 는 한 색조(RUN) 6단 OKLCH 램프(밝기 단조, `dev` 스크래치 `ramp.js` 로 생성), 추이 막대는 기준 미만만 상태색(ERR) 나머지 RUN(명목 막대에 값 램프 금지), 24시간 막대의 색 구간 사이는 1px 표면 간격(0.6% 이상 구간만, 대기 제외).
  움직임: 탭 전환은 내비 순서 방향(`VIEWS`·`state.viewDir`)으로 가로 미끄러짐(`.stage{overflow-x:clip}` 이 가로 스크롤을 막는다), 히트맵은 격자 물결(`stagger.grid`), `:active` 축소 · 호버 반응 · 앞으로 온 팝업 `.dlg.pop`.
  ★ **틀은 그대로, 내용만 바뀐다**(사용자 요청 9/20 밤·9/21 — "버튼마다 전체 창이 재생성되는 것 같다", "탭 바 전체가 흔들린다", "팝업이 뜨면 뒷배경이 재생성되는 느낌"): 계측(`dev` 스크래치 `pw_probe*.js`·`pw_flip.js`)으로 header·main·패널·키 있는 행은 클릭마다 같은 노드였고,
  진짜 원인은 **`#app` 루트와 `.stage` 에도 Flip 이 걸려** 클릭마다 header·본문·바닥글에 1~4px 의 translate 트윈이 붙던 것(af7f35e 까지)과 화면 전체가 되감는 연출이었다.
  규칙: **Flip 은 목록 컨테이너에서, 키 순서가 바뀌었거나 행이 들고났을 때만, 실제로 3px 이상 움직인 행에만**(`flipAfter` — `before.order` 비교 · rect 비교). 루트·무대는 `data-anim="el"`(들고남만 — 팝업 fadeIn/Out · main 의 방향 등장). 행 안의 내용만 바뀐 렌더(리포트 펼침 · 값 갱신 · 팝업 안 장비 이동)에는 어떤 노드에도 transform 을 주지 않는다. `state.viewDir` 은 렌더 끝에 0 으로.
  **전수 감사(9/21, `pw_audit.js` — 클릭 42가지마다 도는 CSS transition/animation 과 GSAP 트윈을 대상별로 센다)** 로 고친 것: 내비 표시자는 자리가 바뀔 때만 트윈, 이름표(`.callout`)·히트맵 칸에는 transform transition 을 두지 않는다(GSAP 등장 뒤 `clearProps` 가 transition 을 한 번 더 일으켜 두 번 움직였다 — 히트맵 등장은 칸 330개가 아니라 **행 단위** opacity),
  대화상자 등장·퇴장은 CSS 키프레임(`.dlg.in/.out` — `.dlg` 의 덱 transform transition 과 GSAP inline transform 이 겹쳤다), 스택 바 칩 등장 없음.
  **morph 의 형제 맞추기**: 키 없는 형제는 같은 태그를 **몇 칸 앞까지 찾아** 맞춘다 — 조건부 `<p>` 하나가 사라지면 뒤 형제 전부가 재생성되던 것이 팝업 안 이동의 번쩍임이었다. 팝업 안의 `.dlg` 와 `.stackbar` 는 `data-key`(스택 순서가 바뀔 때 stackbar 자리에 dlg 가 맞춰져 대화상자가 통째로 다시 만들어졌다). 계측: 팝업 안 장비 이동·Lot 필터에 새 노드 0.
  그래서 클릭마다 다시 도는 연출은 두지 않는다: 카운트업은 `.cards` 안에서 값이 바뀔 때만(행 숫자는 즉시, 처음 나타날 때 0 부터 세지 않음) — 예외: **Error 탭 세 목록(유형별·장비별·Job별)** 은 줄을 순위 칸(`data-key="slot:i"`, 실제 대상은 `data-row`)에 고정하고 Flip·등장·퇴장 없이 내용만 바꾼다 — 숫자(`data-txn`)는 이전 값에서 0.2초 세고 글자(`data-tx`)도 숫자처럼 왼쪽부터 한 글자씩 넘어간다(`txAnim`·`txMix`, 경계 두 칸만 같은 종류 글자로 결정적 순환 · 같은 글자는 그대로 · 흐림·번쩍임 없음), 막대 폭 0.2초(9/23 사용자 선택, 가드 `test_error_lists_keep_rows_in_place_and_only_text_changes`), 24시간 막대 sweep 은 막대가 **처음 그려질 때만**(다른 날로 바뀌면 아무 연출도 없다 — 흐림도 30개가 한꺼번에면 번쩍임이다; 같은 요소에 GSAP 트윈을 겹치면 `clearProps` 가 건너뛰어져 clip-path 가 남는다, 실측), 이름표·타임라인 표식의 순차 등장(`data-sig`)은 **처음 나타날 때 한 번**(장비·날짜·필터를 바꿔도 다시 떨어지지 않는다), 앞으로 온 팝업의 밝기 번쩍임 없음,
  차트 컨테이너 키는 고정(`chart:errors` · `chart:trend`) — 기간·지표·층·필터가 바뀌어도 같은 막대 노드의 높이·색이 CSS transition 으로 이어지고 통째로 사라졌다 다시 자라지 않는다, 자리 바뀐 행 번쩍임과 날짜 넘김의 목록 밀기는 뺐다. 등장 연출(카드 stagger · 막대 성장 · 격자 물결 · 이름표)은 **뷰나 팝업이 새로 들어올 때 한 번**뿐이다.
  ★ **9/24 — 줄은 제자리, 글자만(전 화면)**: morph 가 이미 있던 글자 노드의 값이 바뀌면 제자리에서 왼쪽부터 한 글자씩 넘긴다(`rollable`·`runRolls`, txMix 0.24s — `data-tx`/`data-txn`/`data-count` 칸과 버튼·탭·칩 이름은 제외). 이름으로 줄을 옮기던 목록(가동률 목록 · Error 팝업 유형별 · 유형/Job 팝업 장비별 · 추이 히트맵 · TB500·Kendall 표)은 전부 순위 칸(`data-key="slot:i"`, 대상은 `data-row`) — Flip·떠오름·퇴장 없음. 가동률 목록은 층·정렬·날짜가 바뀌면(`data-listsig`) 24시간 막대만 다시 그린다(`listBars`). 리포트 펼침은 새로 연 것만(`data-reveal="키"`). 발생 확률 분수는 숫자 둘(`txn` i), `txAnim` 은 단위(`txf`)가 바뀐 칸은 세지 않는다.
  **팝업 덱 9/24**: 어두운 배경은 공유 한 장(`deckscrim`, z 49), 팝업 DOM 순서는 `POPUP_ORDER` 고정·겹침은 z-index(`topDlg`·`behindAt` 은 z 로 고른다), 스택 바는 덮개 밖 `#app` 바로 아래(`.ov` 의 perspective 가 fixed 기준 상자가 되어 스크롤에 딸려 갔다), 뒤 팝업 어둡기는 필터·흐림 대신 `.dlg::after` 덮개(뒤로 0.6s · 이동 0.55s), 앞으로 오는 팝업은 **C안** `liftFront`(그 자리에서 살짝 들리며 밝아진 뒤 0.62s 에 내려앉음 · WAAPI, 도는 동안 `.lifting` 이 CSS 전환을 끈다). **morph 는 곧 지워질 노드(새 목록에 없는 키 · 퇴장 중)를 건너뛰고 끼운다**(`skipDead`) — 살아 있는 노드를 insertBefore 로 옮기면 브라우저가 진행 중인 CSS 전환을 버린다(실측). 등장 애니메이션 클래스는 끝나면 즉시 뗀다(`onEnd`). 선택 Lot 상세 박스는 `data-key="sel"` + 첫 등장만 `fadeIn`.
  **막대 등장은 `scaleY`** 다 — `gsap.from({height:0}, clearProps:"height")` 는 inline `height:%` 까지 지워 등장 뒤 막대가 주저앉는다(5차 실측). 덱 깊이당 130px.
  Error 탭: 유형·Job·**장비**(10/5) 행의 깔때기 버튼(`errFType`·`errFJob`·`errFDev`, 함께 걸림)이 그 유형/Job/장비 만으로 카드·날짜별·유형별·장비별·Job별을 다시 집계한다(칩으로 해제, 유형/Job 팝업의 '이 유형만 통계' 도 같다) · 장비별 행은 **고른 기간 그대로** Error 상세 팝업을 연다(`errDays` — 여러 날이면 24시간 타임라인 대신 날짜별 막대 + Lot 표에 날짜 열, '하루씩 보기' 로 전환) · '전체 기간 합계로' 링크는 없다(막대를 다시 누르면 기간으로). 장비 Error 팝업의 21일 막대는 누르면 **창은 그대로 그 날만** 고르고(`errWinEnd`), 막대 위를 **끌면 창이 하루씩 이동**한다(`data-drag="errwin"`, 끈 뒤 클릭은 무시, 창이 데이터 전체면 끌기 없음). 여러 날 모드는 위 '날짜별' 막대가 없고 아래 막대(길이 max(21, 기간))가 기간 전체를 담으며 안내 문구는 없다(D115).
  필터는 머리 아래 따라오는 한 줄(`.errfbar`, '모두 해제') · 필터 합계는 `L[9]` 에 분이 있는 Lot 전부(자정 넘은 분 포함 — 필터 없을 때와 같은 값, ERR-01) · Job별 'Lot n개 중' 은 모든 지표에서 전체 시도(`jobAtt`) · 장비별 상위 12대 + 전체 보기 · 유형/Job 팝업은 탭 지표(`state.metric`)를 따른다 · 하루 전체가 아닌 날(수집한 날 · 보관 첫날)은 빗금 + '하루 평균' 에서 제외. 탭 표시자는 멈춰 있을 때 둥근 상자 하나(`.ind .s`), 움직일 때만 세 조각(`.ind.run`).
  TB500 · Kendall 탭(D93, 10/19 개편 — `reportHtml`): 예전 8열 표는 '어디가 문제인지' 가 안 보여 **Job 을 고르면 그 Job 의 장비 편차만 한 장으로** 보인다. 헤더 Kendall | TB500 전환(`rptGrp`) · 왼쪽 Job 목록(PI · RDL · 기타, 검색 `rptQ`, Error 건수) ·
  맨 위 안내는 할 일 먼저(COPY-13 — 회귀 설명은 '계산 방법 ▾' `state.rptHow`), 오른쪽 맨 위 한 문장('가장 느린 장비 X — 시간(중앙보다 +n%) · 가장 빠른 장비 …', 최빈 장수 25 면 '25장 기준' 글자 하나, RDL-16) → 카드 5(장비 중앙 — 25장 환산, 장비 막대 · 범례와 같은 값, Job 전체 회귀는 그 아래 작은 줄(RDL-01) · 장비 간 차이 · Error · Error 대기 · Defect 장당 중앙) → **장비 막대**(25장 환산 시간, 중앙선, 중앙보다 20% 넘게 느리면 `ERR` · 빠르면 `RUN` · 비슷하면 중립 회색 `RPT_MID` — `RPT_SLOW`, 정렬 단추 `rptSort`, 기준 25장 | 이 Job 최빈 장수 `rptStd`).
  장비 줄을 **누르면** 그 장비의 배치 점 · 회귀선 SVG(Job 전체 선과 겹침) + 준비/장당/환산/Error 수치(`rptDev`), **더블클릭하거나 상세의 단추를 누르면** 그 장비의 **모든 배치**(제외된 것과 이유 포함, 필터 · 정렬)를 날짜 순으로 보이는 팝업(`rptdev`, `rptAllOpen`·`rptDevPopupHtml`, 덱에 여섯째 팝업 — 빨강 = 장당 시간이 이 장비 같은 무리(DIA 끼리 · 그 밖끼리) 표본 중앙보다 20% 넘게 긺, 무리 3개 미만은 판단 안 함).
  계산 규칙은 D49 그대로(배치시간 = 준비 + 장당 × 장수 1차 회귀, 표본 5개 미만 · 기울기 ≤ 0 · 제외 = 원인 Error · 5장 미만 · 배치 시각 없음 · 시험(Test) Lot 배치(`rptEx` 'test' — 행 전부 Test, D117)). 환산을 25장으로 통일한 것이 달라진 점 — Job 마다 최빈 장수가 달라(8장·25장) 숫자끼리 비교가 안 됐다. 장비 5개 미만 표본은 막대에 없고 '계산 못 한 장비' 한 줄로 이유를 적는다(이름마다 모든 배치 팝업 단추).
  `dblclick` 위임 핸들러는 `data-dh`(클릭의 `data-h` 와 같은 `H` 표).
  **표본(D101, 10/30)**: 표본은 `rptEx`(원인 Error · **PASS 5장 미만** · 배치 시각 없음) 다음 `rptOutliers` — 같은 Job · **같은 장비**의 배치로 장당 시간(배치 시간 ÷ PASS 장 수)이 그 장비 중앙의 0.5배 **미만**이면 뺀다(`odd` — 느린 쪽은 남긴다: 전수조사에서 Kendall BS 느린 쪽 16개가 전부 AOI-1 의 실제 느림이었다). 장비를 가로질러 중앙을 재면 빠른 장비가 통째로 사라진다(10/30 실데이터 8/16~10/30: Kendall BS 비DIA 중앙 AOI-1 10.5 · AOI-15 3.9분 → AOI-15 정상 배치 34개 중 31개가 빠졌고, 장비별로 재면 전체 82 → 33개). Kendall BS 는 DIA 단계(Lot 이름에 DIA, 장당 ~2분)와 그 밖(~3.9분)이 한 Job 이라 **DIA Lot 끼리 · 그 밖끼리** 따로 재고(DIA 는 `HWH_DIA` · `DIA_1023S` 처럼 밑줄 이웃도 읽는다), 한 무리(장비 · DIA 여부)가 5개 미만이면 판단 안 함. 회귀의 장수 x 도 PASS 장 수. 건너뜀만 있던 배치(10/14 C7Y-DIA 6행 모두 Skipped)가 행 수로 표본에 들던 것과 08/23 7DH-3D RE(5장 9분, 장당 1.7분)가 계기. **자정 걸친 배치(10/30 전수조사)**: 모델의 lots 는 하루 단위라 두 날에 걸친 Report 가 둘로 나뉘어(30일치 샘플에서 Report 의 6.5%, 같은 Report 가 표본에 두 번 든 것 86개) `rptMerge` 가 같은 장비 · 같은 Report 의 조각을 한 배치로 합친다(장수 · Error · 유형별 분은 더하고, 시작 = 첫 조각 · 끝 = 마지막 조각, 팝업 시각은 '+1일'). 가드 `test_report_tab_…` 셋.
  **수집 창 시작일**(`D.partialDays` — `meta.retention_days` 로 계산, 보관 기간의 첫날은 수집 창이 도중에 시작해 하루 전체가 아니다): 헤더에 '부분' 표, 홈 카드 안내, 추이의 평균·주/월 묶음에서 제외(막대는 회색으로 남긴다).
  가동률(카드 2 — 평균 가동률 · Error · 층 필터 · 정렬 · 24시간 막대 목록) → **장비 팝업**(통계 7(4+3) · 막대 · Lot 이름표 지시선 · 선택 Lot 원문 · **Report 열기**) ↔ **Error 상세 팝업**(언제 났나 · 유형별 · 최근 21일 · Lot 별, 유형/Job 팝업에서 오면 필터 칩, D51) ·
  Error(**KLA 제외**, 10/6 — 층 필터만 · 장비 종류 필터 없음 · `S.devList(true)`; 기간 · 층 · 지표 → 날짜별 → 유형별·장비별·Job별 → 유형/Job 팝업) · **TB500 · Kendall**(D59, 옛 이름 '리포트' — 표기명 21개 Job 만 보는 탭이라 이름을 바꿨고
  '표기명 n개 Job 만(이 기간 Lot 의 p%)' 안내 한 줄을 둔다. D49: 배치시간 = Report 배치 시작~종료 회귀, 표본 5개 미만 생략, 제외 = 원인 Error 있는 Report · 5장 미만 · 배치 시각 없음 · Test Lot. Defect = `faults` 가 숫자인 장의 **장당 중앙**(큰 숫자 · 작은 글씨 '평균 n · m장', 카드 'Defect (장당 중앙)' — Kendall BS 는 704장 중 509장이 0 이라 중앙 0), 장별 값은 화면 색인 `rptFaults`(장비 · Report · 기준 날 = lots 의 그 줄과 같은 장, RDL-17, 모델 값 · MODEL_VERSION 불변), D08).
  '살펴볼 장비' 개념은 없다(11/25 D108 — 카드 · 이름 앞 점 · 빨간 %/건수 문턱 · `PROPS` 없음). **기록 없음은 별도 대수**(`S.noRec`, D06·D57).
  장비 팝업 ‹ › = `S.order`(가동률 목록과 같은 필터 · 정렬, 낮은 순에서 기록 없음은 맨 뒤) · 제목 옆 ‹ 날짜 › · 날짜 칸은 입력 중 적용하지 않음(Enter/blur 에 한 번, `DATE_IN` · `applyDate`) · 툴팁 `tipHold`(렌더 직후 mousemove 전 mouseover 보류) · 겹친 팝업 `.dlg.in2` · `.stage.behind` 에 필터 없음(덮개만) · 24시간 막대 `.nobar`(기록 없음) · `.fut`(아직 오지 않은 시간).
  Lot 선택 키는 `lotKey`(Job·Lot·시작·배치시작·**Report**, D16 — 같은 Lot 이 하루에 Report 두 장이면 갈린다). 팝업은 ESC 로 닫힌다(Error 팝업 → 장비 팝업 → 유형/Job 팝업 순).
  접근성(D05): `render()` 는 그리기 전 포커스(`data-fk`)·창/팝업 스크롤을 적어 두고 되돌린다, 팝업이 열리면 아래는 `inert`, Tab 은 맨 위 팝업 안에서만(`trapTab`), 열리면 제목(`aria-labelledby`)으로·닫히면 열었던 버튼으로 포커스.
  Lot 이 40개를 넘는 날은 이름표를 Error·Test·선택 Lot 만 그린다(막대 클릭 영역은 전부, D10). 화면 어디에도 열람 시계는 없다 — 수집 시각 정보가 없으면 모든 날 분모 24시간(D11).
- **레시피 묶음(D67)**: 헤더 '레시피 묶음' 팝업(`recipePopupHtml`)에서 Job 원문을 묶는다. 모델의 Job 묶음은 `groupJobs`(사용자 묶음 → 그 이름, 나머지 `jobKey`), 표시 이름은 `jobNm` 한 곳(묶음 이름 → `JOB_ALIAS` → 원문).
  **통계·표시에만** — `matKey`(Rescan)에는 넣지 않는다. 고치면 `rgApply` 로 그 자리에서 다시 묶고 localStorage `aoi.recipeGroups.v1` 에 보관(HTML 에 담긴 것과 `saved` 가 늦은 쪽), '내보내기' 는 `recipe_groups.json`.
  수집기는 `aoi_capacity/recipes.py`(읽기만 — cfg `recipe_groups_file`, 비우면 데이터 폴더·다운로드에서 `saved` 가 가장 늦은 것)로 찾아 `write_html` 이 `meta.recipe_groups` 로 넣는다. '사본 저장' 도 담는다.
- **RDL 단일스캔 탭(옛 '레시피' 탭, D70 · D75 · D80~D82 — 10/6 개편, `rcpHtml`)**: 탭 이름은 'RDL 단일스캔'(새 '레시피' 탭은 나중에 다시 만든다 — 지금은 없다). 이 탭의 레시피는 **TB500 RDL(`TB500_RDL1~4 - Multi` 계열 — COPY · `_Final` · JJ 등 변형은 한 줄, **Swelling 은 뺀다**) 과 TB500 PI(`R_TB500_LIVE_PI2/3/4` — Enhanced 는 같은 PI 줄 안의 비교 대상, 복사본 · `AOI-nn Copy` 는 한 줄, `PI4-x5` 제외)** 뿐이다 —
  `rcpKind`(행의 Job 원문) · `rcpCanon`(표기 이름 = 목록의 한 줄, `famIndex`). **목록 순서는 고정**: RDL4 · 3 · 2 · 1, PI4 · 3 · 2(`RCP_ORDER`). 레시피 묶음 편집기(D67)와는 무관. **KLA 장비의 행은 넣지 않는다**(`rcpIndex` 가 거른다). 값은 모델이 아니라 원천 행에서 `rcpIndex`(D·jobGroups 가 바뀔 때만 다시)로 모은다.
  **보는 단위 = 장당 | LOT당(D82, `state.rcpUnit`, `rcpU()`)**: 헤더 오른쪽 단추 하나로 이 탭의 모든 통계 · 그래프 · 팝업을 한꺼번에 바꾼다. 장당 = Wafer 한 장(INI 스캔 시간 · 장당 Defect), LOT당 = Report 한 장(= Lot 한 번)의 Batch Start→End 시간 · Defect 합. 두 단위는 따로 계산한 값이다(`s`·`f` ↔ `b`·`lf`).
  첫 화면 = 레시피 목록(멀티/단일 비율 막대 — PI 는 Enhanced 비율) + **멀티 vs 단일 타일 둘 + 비교 타일**(`scanMode` — 행의 `scan_mode`, 모름은 단일로 치지 않고 따로 셈; **PI 는 멀티 vs 단일 대신 기존(코드 M) vs Enhanced(코드 S)** — Job 이름에 Enhanced 가 있으면 Enhanced, **PI 는 모두 멀티스캔으로 본다**(사용자 10/6: 실수로 단일을 돌렸어도 편차 · 이상치로 흡수; `scan_mode` 는 PI 에서 비어 있고 레시피 칸의 `|` 는 PI 행의 1~8% 뿐이라 믿지 않는다 — 정확히 가리려면 수집기가 PI 도 RecipesInfo.ini 를 읽어야 한다, 필요하면 그때).
  **타일**: 맨 위 큰 숫자 둘(시간 | Defect 중앙) + 한 줄씩만('표본 n / 전체 m · 이상치 n개 제외 ⓘ' — 범위와 가장 먼 값은 `title` 로, 다른 단위의 값은 한 줄 참고). **비교 타일(D82)**은 차이가 아니라 **두 대상의 실제 값**(전체 장 · 같은 장비 · Defect)을 나란히 두고 그 밑에 작게 어느 쪽이 빠른지/적은지(`.vtab`) — 같은 장비 = 두 방식을 다 돌린 장비끼리 중앙의 가중 평균(`pairedOf`, 장 단위 3장 · Lot 단위 2개 이상).
  **Job 칩은 켜기/끄기 단추**(D82, `.jtog` · `state.rcpOff[Job 원문]`) — 끈 Job 은 그 레시피의 통계 · 팝업에서 빠진다(`famGs`). **장비별 그래프**(`button.dbrow`)는 지표 단추(시간 | Defect) · 행마다 장 수 · Lot 수(멀티·단일 순) · '어떻게 셌나'(`.how`)는 **기본 접힘**(`state.rcpHowAll`, 안의 카드는 따로 `rcpHowOpen`). 상세 보기는 Job 하나씩(`state.rcpJob`). 전후 비교는 없앴다(D82).
  **용어(D80)**: '배치 기준' → **'Report 기준'**, 'Fault' → **'Defect'**(화면 · 식별자 — 수집기 열 이름 `faults` 는 호환 때문에 그대로, Report 표의 원래 열 이름 Faults 도). **Report 기준 = LOT당**: (Batch End − Batch Start), **Error 없는 Report(원인 없이 Aborted 만 있는 것은 포함) · PASS 20장 이상 · 한 레시피만 돈 Report** 만(`rcpIndex` 의 `repWhy`: err · mixed · time · few),
  20~24장이면 ×25÷장수 로 25장 기준 환산, 25장 이상은 그대로(`LOT_MIN` · `LOT_STD`). LOT당 Defect = 그 Report PASS 장들의 Defect 합(같은 환산, 값이 빠진 장이 있으면 그 Lot 은 Defect 에서만 뺀다 — `per.d`). **단일은 x20 만** — x5 · x10 만 쓴 단일 스캔은 실수로 돌린 것이라 통계에서 뺀다(`singleOk` · `ign`). 날짜별 생산량 · 하루 평균은 없다.
  **이상치(D80 → D84)**: **시간(장당 스캔 · LOT당 시간)만** **평균 ± 3σ(표본 표준편차) 밖을 한 번** 뺀다(`trimOut`) — **레이어(이 레시피 · 켜 둔 Job · 기간) 전체에서 방식(M/S/U)마다 한 번** 재고(`rcpAgg` → `byLayer`), 장비 행 · 팝업은 그 판정을 그대로 따른다(장비 표본은 작아서 다시 재지 않는다). **Defect 는 빼지 않는다**(`noCut` — 튀는 Defect 도 필요한 데이터, 사용자 10/7). **표본 5개 미만이면 빼지 않으며**, 뺀 값과 이유는 타일의 'ⓘ' 에 마우스를 올리면(`outTip`) · 팝업의 LOT별 표에 적는다.
  **제외된 레시피(D84 → D85)**: `rcpExclWhy`(Swelling · `RCP_USER_EXCL` 사용자 제외 — RDL4 `JJ_BU` · `JJ - SZ - Approved Job` · RDL3 `Multi_ORG` · PI `-x5`)는 탭에서 빼고 **그 레시피의 Job 칩 줄 끝 작은 칩 '제외 n ▾'**(`rcpExclChip` · `exFam`, 올리거나 누르면 펼침 — Job 원문 · 이유 · PASS wafer 수)로 남긴다. 단위 글자는 '장' 대신 **wafer**(`분/wafer` · `개/wafer`), 이름은 **'Wafer당'**(단위 단추 · 제목 · 타일 — D85; TB500 · Kendall 탭의 회귀 '장당' 은 그대로).
  **표기(11/25)**: LOT당 시간 'n시간 m분' · Defect 는 10 이상이면 정수 + 쉼표(10 미만은 소수 한 자리) · 축 `niceAxis` · 빈 방식은 한 줄(칸은 지우지 않음, D84) · 장비 행 선택 표시는 팝업을 연 장비만 · 멀티/단일 값이 없는 장비는 '판정 못 함' 회색 점(값에 섞지 않음) 또는 이유 · 타일 '제외 n ⓘ' · 머리 '전체' 이름표가 겹치면 합침(`layoutPairLabels` 가 `.dtrack.hd` 도 본다).
  **목록(D85)**: 줄마다 이름 · wafer 수, 두꺼운 비율 막대(`listBar` — 칸 안 %, 칸마다 툴팁), 밑 줄에 방식별 wafer 수 · 오른쪽 Lot 수. **장비별 그래프**는 보이는 방식마다 옅은 '전체 중앙' 세로선(`.dfl`, 숫자는 머리 줄 `.dflab` 에만), 행에 올리면 맨 위 10~90% 띠에 그 장비의 중앙을 붉은 눈금 + 이름 · 값으로 짚는다(`.hmk` — 노드만 더하고 지움, `data-hm/hs`). 장비별 행 수량은 방식 색 점 + 이름 + 수, 0 은 생략, 단위는 끝에 한 번 · 열 196/160px(COPY-09). 비교 타일에서 값이 없는 줄은 '—' 로 두고 이유는 제목 밑 한 줄(`vmiss`)에, 판정 못 함 % 와 '옛 기간 빈칸 채우기' 안내를 붙인다(COPY-10). 이 탭의 숫자 단위는 모두 wafer(COPY-03).
  **장비 상세 팝업(D80 → D82 → D84, `rcpDevPopupHtml`)**: '장비별' 행을 **누르면**(Enter · Space 도 — 근거 칸 · '상세 팝업' 단추 · 더블클릭은 D84 에서 없앴다) → 팀장이 한눈에 보도록 ① KPI(방식마다 큰 숫자 둘 + 전체 장비 중앙 대비 ▲▼ — 한 방식만 돈 장비도 다른 칸을 지우지 않고 '멀티스캔만 진행') ② **전체 장비 속 위치**(장비마다 점 하나 · 이 장비 강조 · 전체 중앙 세로선 · 빠른/적은 순 n위, 없는 방식은 '…만') ③ **이 장비 vs 전체**(`cmpBlock` — 같은 축에 전체 장비 25~75% 회색 띠 · 전체 중앙, 이 장비 25~75% 상자 · 중앙 숫자, 점 = Lot 하나(장당이면 그 Lot wafer 들의 중앙), 시간 이상치는 붉은 고리, 축 밖은 ▸ · **x축은 두 줄(멀티 · 단일) 사이 · Defect 는 로그 축**(D85, 축 끝 = 가장 큰 값이 들어가는 10 의 거듭제곱) · 툴팁은 핵심만(Lot · 날짜 · 값)) ④ **자세히(접힘)**: **LOT별 목록**(Report 한 장 = 한 줄). 단위 단추는 팝업에도 있고 같은 값이다.
  **그래프는 모두 interactive(D83, 10/6)**: ① **즉시 뜨는 툴팁**(`init` 의 `TIP_SEL` 엔진 — 막대 · 타임라인 · 점 · 분포 칸 · `[data-tip]`; 기본 `title` 은 첫 호버 때 `data-tip` 으로 옮기고 빈 요소엔 `aria-label` 을 남긴다, 키보드 포커스도 같다, 24시간 막대는 마우스 위치(분)의 구간을 `barText` 로 말한다) ② **방식 켜기/끄기**(`kbtn` · `state.rcpHide` — 그래프에서만 숨기고 타일 숫자는 그대로, 마지막 하나는 못 끈다) ③ 장비별 그래프 **정렬**(`rcpDevSort`) · 지표 ④ 팝업의 **점을 누르면 그 장비로**(`.sd`) · 올리면 같은 장비가 모든 그래프에서 함께 켜지고 나머지는 흐려진다(클래스만 토글, 다시 그리지 않음) ⑤ **'이 장비 vs 전체' 의 점에 올리면 같은 Lot 이 두 그래프와 LOT별 목록에서 함께 켜지고(`data-lk` · `.lh/.hl`), 누르면 그 Lot 만 목록에**(`state.rcpBin = {rk}` · 필터 칩).
  제목은 레시피를 바꾸면 글자가 넘어가지 않고 **페이드**(`h2.tfade[data-nr]`). 목록 안내는 짧게: 검색 안 하면 '전체 n개', 하면 '검색 결과 n개'(40개를 넘을 때만 ' · 40개 표시').
  LOT별 목록에 **Clean ref · AF 열**(Recipe.ini 의 CleanReferenceEvery · AutoFocusEvery — Wafer 는 붉은 굵은 글씨)과 그 위 요약 한 줄(Lot 수, `crCell` · `crSummary`, 10/11 사용자: 이 설정은 이 탭에서만 확인).
  하위 레시피 칸(`recipe` 열 — `x20`·`x5`·`x20|x5`) 수집 순서(D74 — **RDL Job 만**, `collect.is_rdl_job`; 다른 Job 은 RecipesInfo.ini 를 열지 않고 Report 값 그대로 · scan_mode 는 표에 `|` 가 있을 때만): Wafer 폴더 `RecipesInfo.ini` 의 `[Recipe-n] Name` 전부(멀티 스캔에만 있는 파일, `|` 로 이음) → `WaferInfo.ini` `[Recipe] Name`(단일) → Report 표 Recipe 칸 → 요약 Recipe. 표 칸은 멀티여도 `x20` 만 찍혀 믿지 않는다(실물 10/5). 덮어써진(STALE) INI 의 것은 쓰지 않는다. 날짜는 Wafer 시작일, 파일의 기간(`D.days`) 안만.
  입력 칸은 `data-in` + `INPUT_KEYS`(같은 이름의 state). 좁은 화면은 신경 쓰지 않는다(사용자 10/6 — PC 전용).
- **Overkill 탭(D99, 10/30 — `okHtml` · `okIndex` · `okGoLot`)**: Wafer 한 장의 Defect(`faults`) **400개 이상 = 오버킬 · 1,000개 이상 = 심한 오버킬**, 개수만 본다. `Scan 2D - Max Fault Exceeded.`(장당 fault 상한 초과)는 **이 탭에서만** 심한 오버킬 + 분모 + '상한 초과' 표 — Error 탭 · 원인 규칙(`CAUSE_RULES`)은 그대로(UNKNOWN). 분모 = Defect 값 있는 PASS 장 + Max Fault 행, Error · 건너뜀 · Test(Lot TEST · `MONITOR_JOB_RE`) · 빈 값은 '제외 n장'. 재스캔도 검사마다 센다. 색인은 원천 행에서(모델 값 불변). 기준 단추 400↑ | 1,000↑(`state.okTier`, 순위 = 고른 단계 비율, 막대는 두 단계를 쌓음) · 조회 하루(헤더 하루 날짜 — 오버킬 난 장비만) | 기간(Job별 | 장비별) | 개별(`data-in="okQ"`) · 장비 종류 기본 Camtek · 층 필터. LOT 줄은 LOT 추적의 그 Lot 으로(`okGoLot` — dev · Report 로 시도를 찾음), LOT 추적 Slot map & 스캔 기록 칸은 주황 두 단계(`OK_OV` 400↑ · `OK_SEV` 1,000↑/상한 초과 'Max'). 막대는 심한 칸 먼저(1,000↑ 기준이면 400~999 칸 없음) · 하루 보기는 장비마다 LOT 3개 + 'LOT n개 더' · 기간 상세 머리 sticky · LOT 추적이 묶지 못하는 LOT 은 '열 수 없음' · LOT 으로 가면 `state.lotFrom`(강조 · 눌렀던 이름 · '← Overkill 로'). 분모 줄의 '제외 n장' 은 **분모와 같은 범위**(하루/기간 · 층 · 장비 종류)에서 실제로 뺀 장만, 이유별 수는 툴팁(ERR-04). 막대 끝은 25장 미만 줄을 빼고 고른 단계 비율로 재고 넘는 작은 줄은 잘라 ▸(ERR-06 — Error 탭 발생 확률 · 유형/Job 팝업 장비별은 시도 5회 미만).
- **LOT 추적 탭(D88 → D92, 10/19 — 화면 이름 '스캔을 어디에 했니?' D107 · `lotHtml` · `lotIndex` · `lotFamily`)**: Lot 이름은 사람이 적어 틀리고 세 글자 코드는 몇 달 뒤 다른 Wafer 에 다시 쓰인다 — 기계가 OCR 로 읽은 **Wafer ID**(`lotIdOk`: 영숫자 6자 이상 · 숫자만 아님 · `SLOT\d*` 아님)로 묶는다.
  **Lot = 같은 Wafer ID 를 가진 Report(시도)를 이어 붙인 덩어리, 합친 Wafer 가 25장(`LOT_MAX`, 한 Lot 은 25장 이하 — 사용자 확정)을 넘으면 합치지 않는다.** 그 Lot 의 마지막 스캔에서 7일(`LOT_NEAR_DAYS`) 넘게 지난 시도는 작은 쪽 Wafer 의 절반 이상이 겹칠 때만 잇는다(LOTB-05, 7일은 확인 대기).
  판독 차이 짝은 서로의 유일한 후보이고 정확히 겹친 장이 짝보다 많을 때만 잇는다 — 대표 ID = 횟수 → Camtek 판독 → 앞 스캔, 별칭은 대표끼리만(고리 없음). 시도 시각 = 배치 시작. ID 를 못 읽은 PASS · Error 행은 'ID 없음 n', 묶지 못한 Report 는 검색에만.
  이름 · 코드는 별칭일 뿐 묶는 근거가 아니고(확인 필요 상자 · localStorage 없음), 합치지 못한 쌍은 고른 Lot 스캔 순서에 흐린 '다른 LOT' 줄 · 목록 '다른 LOT 과 겹침 n번' 으로 보인다.
  KLA 이름은 `Lot이름@공정코드`(`lotParse`) — 이름과 공정 코드를 나눠 보인다. **목록 이름은 `lotLabel` — `KLA 이름 (Camtek 3글자 코드)`(12/3 현택 · 한쪽만 알면 그쪽만, 철자 오타는 합치고 번호 우열이 불분명하면 코드만, 목록에 스캔 n번 · 다른 이름 n · @코드 없음), 검색은 낱말 사이를 가로지르지 않는다(`lotHit`).** 왼쪽 검색(`data-in="lotQ"` — 안내 'LOT ID, S/M, Wafer ID 입력', 기호 무시 · 장비 이름이면 그 장비 Lot 을 최근 먼저 · Wafer 검색은 기호 뺀 4글자 이상(12/3) · 입력이 120ms 쉴 때 한 번 그림, 비우면 최근 Lot 30개 · 빈 화면 예시 `TB500.INT311`) + 전체/Camtek/KLA 필터 → 고른 Lot 의 모든 Report(헤더 기간과 무관)를 시간 순 한 줄씩:
  머리(이름 · wafer 수 · '다른 이름 n ▾' `state.lotAl`) · 카드 4(스캔 · 재스캔 · Error · 배치 시간 — Wafer 는 서로 다른 장으로, Test 스캔의 Error 는 세지 않음, Defect 는 값 있을 때만) · 스캔 순서(스캔 번호 = 격자 열 번호, # 없음 — # 는 슬롯 · 장비 · Lot 원문 · Job · 레시피 · PASS/wafer · Error 원인/Defect 는 값 있을 때만 열 · 배치 시간 · 구분 · Report 열기, **안쪽 스크롤 없음**) ·
  **Slot No · Wafer ID**(10/24 — 기준 스캔 하나의 카세트 지도 #1~#25, 기본은 슬롯을 아는 Wafer 가 가장 많은 스캔 · 칩으로 바꿈 `state.lotSlotAtt`, 슬롯은 스캔마다 다르다) · **Slot map & 스캔 기록**(11/25 이름 D110 — 칸에 Defect 개수, 1000 이상은 1.2k, 상한 초과는 'Max', 값이 없으면 빈 칸 · 늘 Wafer 마다 한 줄 — '같은 이력 묶기' 는 10/24 사용자 요청으로 없앰, 줄 이름 앞 기준 스캔의 #슬롯 · 슬롯 순서, 열 위 장비 띠 · 맨 위 '공정' 줄(표의 RDL·PI 묶음 색, 숫자 없음) · 모든 열(자르지 않음) · 줄 이름 고정 · 처음 열면 오른쪽 끝 · 칸에는 `data-lt` 만 두고 설명은 올릴 때 `_lotTip` 이 만든다). 다른 LOT 으로 묶인 열은 흐리지 않고 그 위 회색 '다른' 띠(`.lxb`, 툴팁에 그 LOT 이름 · wafer 수 — LOTC-01). 스캔 순서 표는 Error 있는 LOT 에서 Job · 원인을 한 칸 두 줄(`.ljc`), 줄 높이 고정 38px · Error 없으면 30px(LOTC-16).
  Wafer ID 를 누르면 그 Wafer 의 이력이 누른 줄 아래(`state.lotWid`) — Wafer 한 장을 고르면 결과 · 슬롯 칸 · 'LOT 전체 보기', 목록은 'Wafer n개 중 12개 표시'. 오른쪽은 같은 결과면 다시 쓴다(키 = `lot*` state(lotQ · lotMk 제외) + `lotFrom`).
  **구분은 Wafer 별 이력**: 재시도(같은 Job·단계·레시피의 앞 시도가 PASS 아님) · 재스캔(모델 Rescan 규칙 그대로 — matKey 바로 앞 시도가 PASS, 아니면 matKey2 + 같은 레시피, 이름 바뀜 구분 · Wafer 자리는 대표 ID) · 같은 Job 다른 단계 · Test(모델과 같은 판정) 만 글자로 적고 **첫 검사 · 다른 Job 은 적지 않는다**(10/25 사용자) — Report 는 우세한 구분 + '외 n장'. 원천 행에서 계산하고 모델 값은 건드리지 않는다. **왼쪽 검색 목록은 가로 스크롤이 생기지 않는다** — 긴 LOT 이름 · 표 · 장비 줄은 칸 안에서 줄 바꿈(flex-wrap · overflow-wrap, 목록 overflow-x hidden, 현택 11/26, 가드 `test_lot_search_list_never_scrolls_sideways`).
  배포판(`lot_only`)은 탭 줄이 없고 수집 시각 칩은 짧게('MM/DD HH:MM 수집'). 수집 창 문구의 배포 이름은 'AOI LOT'(바로가기 이름) — '스캔을 어디에 했니?' 는 결과 화면 안에서만.
  **레시피 칸 · Slot 기준(11/25)**: `lotRcpOf` — INI 를 못 찾은 RDL 장은 표의 첫 레시피(`x20`)만 남아 같은 스캔이 `x20 · x20|x5` 로 보였다 → 같은 Report 에서 가장 많은 멀티 값의 첫 레시피와 같으면 그 멀티 값으로 읽는다(표시 · 재시도/재스캔 판정만, 행 · 모델 값은 그대로). `lotSlotsOk` — 한 스캔 안에서 같은 슬롯에 다른 Wafer 가 있으면(옛 장비 ActiveSlot 고정) Slot 지도 기준 후보에서 뺀다.
- **파라미터 탭(D89, 10/11 — 수집 `aoi_capacity/params.py` · 가져오기 `params_import.py` · 화면 `paramHtml`)**: Report(= Lot 한 번)마다 INI 를 찾은 **첫 Wafer 폴더 안만** 읽는다(맨 위 한 번 나열 + `Zones` · `Recipe2-Zones` · `TrainData` 한 단계 · `FocusMapping/FocusMapping.ini`, 규칙 4 — 정확 경로 아래, 재귀 아님).
  스레드는 읽기만(`rows_for_report(params_out=)`), 메인 스레드가 캐시 `params` 에 넣는다: 파일마다 파싱해 **측정값(`MEASURE_RE` — Rotate_Wafer · FocusPosAboveChuck · Zwafer · NominalGL · 광학 Id · 보정 파일 날짜 경로 · ScanResultsPath · ChuckPos · MskPixelCount, 이어진 Lot 2,159쌍으로 확인)과 LastCam 을 뺀** 정규화 글을 해시로 한 번(`blobs`), Report 마다 스냅숏(`snaps[Report 키]` — 파일이 없어도 빈 스냅숏으로 남겨 다시 열지 않는다, rebuild · refresh 에도 이미 있는 Report 는 다시 읽지 않는다). cfg `collect_params`(기본 true) 로 끈다. dirty 이유 `params`. [수집 상세] 장비 줄에 `params_ms` · `params_files`(PC-09).
  HTML: `write_html` 이 `params_for_range` → `params.build_meta`(`job_memo=` — 수집 끝 세 장이 Job 묶음을 나눠 씀)로 `meta.params`(기간 끝날까지의 스냅숏, 기간 안에 돈 Job 만) — Job 마다 장비별 가장 최근 스냅숏을 그룹 · Zone · 키 순서대로(순서 있는 합집합), 다수값 + 다른 장비 값만 · 빠진 장비 · 동률 표시, 장비 고유 그룹(광학 · System · Teaching)은 다른 줄만, 바뀐 이력(같은 장비의 이어진 스냅숏 차이, 40개까지). 문자열은 `pool` 번호.
  그룹(`params.GROUPS`, 화면 순서): Recipe 동작 · 검출 (RTP) · **Zones — <레시피 1 이름>** · **Zones — <레시피 2 이름>**(MultiRecipe.ini) · Global RTP · 접힘: Focus · Alignment · 광학 · System · Teaching. Scan 순서(MultiRecipe)는 그리지 않는다. Clean reference · AutoFocus 는 숫자 대신 글자(None · Lot · Wafer). 단위는 키의 `[um]` · `(um)` 또는 주석에서.
  화면: 왼쪽 Job 검색(`data-in="prmQ"`, 최근 스캔 순) → 장비 열(가장 최근 스캔 날짜) · 다수값 열 · **다수와 다른 칸만 노랑** · 빠짐 '—' · '다른 칸 있는 줄만' · 그룹 접기(`state.prmOpen`) · 바뀐 이력(접힘). 한 그룹 800줄까지. 한 표 + 그룹 머리 줄(`tbody.pgb`) · '파일 끝날 기준 최신 · 조회 기간과 무관' — 헤더 조회 기간 줄이 이 탭에서 회색(`rangeHtml(dim, free)`) · 빈 화면은 '옛 기간 빈칸 채우기' 안내.
  **30일 로그 zip 으로 이력 한 번 채우기**(사용자 Q9): 수집 창 카드 '파라미터 이력 채우기' → 폴더 고르기 → `collect.import_param_zips`(이 PC 의 `*.zip` · `*.zip.enc` 만 — NAS 접근 0, `_목록.tsv` 의 `= 참조` 를 zip 장 사이에서 풀고, Lot 폴더의 BatchReport 로 Job · 시각 · Report 키, 범위 밖 장비 제외, 이미 있는 Report 는 건너뜀). 수집과 동시에 돌지 않는다.
  **빈 구간 채우기**(10/11, `collect.fill_params`): zip 밖의 빈 Report(캐시에 있고 스냅숏이 없는 것)를 NAS 의 첫 Wafer 폴더 안만 읽어 채운다 — 10/24 부터 수집 창의 '옛 기간 빈칸 채우기' 카드(`collect.fill_gaps`)가 함께 부른다. WaferStartTime 이 행과 다르면 빈 스냅숏(CORE-05), 끝난 것부터 바로 반영(CORE-11).
  **예상 시간**(10/11): 캐시 `eta`(모드마다 최근 5번 [개수, 읽기 초, 고정 초])로 `estimate_sec`/`estimate_run_sec` 이 센다 — 개수당 = 일한 초 합 ÷ 개수 합(20개 미만 기록 제외, 일한 초 = Report 읽기 단계). 실측이 없으면 기본값(배지는 '약 n분' · 평소 수집만 '보통', 실측/기본값은 툴팁 — QT-08), 수집 카드 배지와 수집 중 '남은 약 n분'에 쓴다.
- **헤더 날짜 두 줄(D79 C8 · D80)**: `dateControlsHtml` — 위 '조회 기간'(`rangeHtml`), 아래 '하루 날짜'(입력 칸 `data-in="day"` · ‹ › 최신, 기간 안 데이터 날짜만 · 기간이 하루를 밀어내면 `state.dayNote` 짧은 알림). **하루 날짜 줄은 하루가 기준인 화면에서만**(`dayBasis` — 가동률 · Error 일자별; 나머지 탭은 줄 자체가 없다), 하루가 기준일 땐 조회 기간 줄이 **회색**(`.rangebar.dim` + '이 탭은 하루 날짜 기준', 눌러도 되고 Error 에서 누르면 하루 기준이 풀려 기간 모드). 탭 제목 옆 `scopeBadge`(가동률 · Error 일자별 = 하루, 나머지 = 기간). Error 날짜 막대를 고르면 헤더 하루도 그 날. 사본 저장 · 레시피 묶음은 `.hacts`. ≤820px 헤더는 sticky 아님. 작은 창(D79 C4): 홈 · Error 목록 열 너비는 CSS(`.homelist .rowbtn` · `.errlist .rowbtn[data-cols]`, 인라인 grid 없음), 장비 팝업 Lot 이름표는 실제 폭(`calloutW`·`calloutFit`).
- **화면 기간(10/5)**: 헤더 `rangeHtml` — 프리셋 **최근 7일 · 1달 · 전체**(가진 데이터의 끝날 기준, 열람 시계 아님) + 날짜 두 칸(change 때 `setRange`). 모델은 가진 날 전부로 한 번(`D.allDays`), 보이는 날 `D.days` 만 좁힌다 —
  모든 탭이 그 기간만 그리고 날마다의 값은 그대로. 탭마다 있던 7일·21일 버튼은 없앴다(Error 탭은 '일자별' · '기간 전체' 둘). 레시피 묶음·레시피 색인·전후 비교는 `D.allDays` 를 쓴다(비교 기간은 보이는 기간 밖도 가능).
  입력 칸은 렌더가 쓴 `value` 속성을 따른다(입력 중인 날짜 칸만 예외).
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
  `_write_detail_log` 가 로거 `aoi.collect` 로 여러 줄(`[수집 상세] … 수집기 <sha7> (<branch>)` · 장비마다 한 줄 · 느린 Report · 오류)을 쓴다. 버전은 `collect.version_text`(= updater.current_version, git 이면 HEAD) — GUI 시작 줄(`start … version=`)과 CLI 시작 줄에도 남긴다. app.log 설정은 `utils/logs.setup_logging` 한 곳(GUI `main.py` · CLI 같이, 5MB × 5 회전, CLI 는 터미널로 다시 찍지 않음). 가드 `test_collect_log.py`.
- 장비는 `key`(**영속 안정 키** `dev:AOI-25`, C03) · `id`(정규화 경로 — **연결용**, 안정 키를 찾는 열쇠) · `path` · `name`(표시명 `AOI-25` · `4F-AOI-01`) · `aliases`(옛 표시명) · `path_aliases` 로 나눠 다룬다.
  안정 키는 처음 볼 때 표시명에서 한 번 만들어 캐시의 `devices` 대응표(`{key: {name, ids, aliases}}`)에 영속한다 — 표시명·드라이브 문자를 바꿔도 이력이 갈라지지 않는다.
  **Report 캐시 키 = `dev:<장비>|<Report 폴더 아래 상대 경로>`**(절대 경로가 아니다). 같은 장비로 잇는 다른 경로 표기는 **검증·승인된 것만** — OS 가 알려 준 드라이브의 UNC 동치(`devices.UNC_RESOLVER`)와 cfg `device_path_aliases`;
  폴더 이름·표시명이 같다는 이유로는 절대 합치지 않는다(이름 충돌은 새 키 + `identity.conflicts` 기록). Report 를 읽을 때 SHA256 을 함께 두어 같은 키의 내용 변화는 `revision`, 다른 폴더의 같은 파일명은 다른 키다.
  옛 절대 경로 캐시는 `_migrate_identity` 가 한 번 옮긴다(멱등 · 행 삭제 0 · 중복은 `superseded_by` 로 출력에서만 제외, `cache_format` 2, 가드 `test_cache_identity.py`). 홈 정렬은 `devices.sort_key`(= template 의 `cmpDev`) — AOI-1…AOI-25 뒤에 4F-AOI-01….
- **수집 창 UI(9/23 개편, 사용자 요청 — "HTML 테마에 맞게", "어떤 상황에 어떤 옵션을 눌러야 하는지 직관적으로")**: 결과 HTML 과 같은 틀 — 상단 바(`widgets/nav_bar.NavBar`: 브랜드 · 내비 탭 · 마지막 수집, 옛 왼쪽 사이드바 대체)와
  가운데 정렬 페이지, 라이트 단일(10/30 어두운 화면 옵션을 없앴다 — 옛 `color_mode` 값은 prefs 가 버린다, `prefs.COLOR_MODE_FIXED`), 글꼴은 HTML 의 `--sans`/`--mono`. 수집 페이지는 체크박스 대신 **상황 카드**(`collect_page.ModeCard`):
  **10/24 다시 짬(사용자: "정보 · 글자가 너무 많고 가독성이 부족하다")** — 위에서 아래로 쓰는 빈도 순, 설명 문단은 한 줄 + 긴 설명은 툴팁(ⓘ · 카드에 마우스):
  ① 수집 카드: 평소 수집(캐시가 없으면 '처음 수집' — 이때 나머지 카드는 잠김) + 접힌 '다른 수집 방법'(빠진 날 채우기 = backfill · 최근 며칠 다시 읽기 = refresh(카드 안 일수, prefs `refresh_pick_days`) ·
  시간 미확인 복구 = recover · **기간 다시 읽기**(range, 10/5 — `collect(refresh_range=(시작, 끝))`: 그 기간에 수정된 Report · 시작한 KLA Wafer 만 캐시에 있어도 다시 읽고 기간 밖은 그대로) — '전체 다시 만들기' 카드는 없앴다(11/25 D111, CLI `--rebuild-all` 은 그대로 · 멈춘 rebuild 도 CLI 로 이어서)) + 실행 줄(계획 한 줄 · 실행 버튼 이름은 고른 카드, 끝나면 '✓ 수집 완료 · n대 · 시간 [결과 열기] [다시 수집]' 뒤 평소 수집으로).
  ② **옛 기간 빈칸 채우기**(`collect.fill_gaps` · 빈칸이 있을 때만 보임): 수집기가 나중에 모으기 시작한 값이 옛 Report 에 빈 곳을 한 번에 — 슬롯 번호(10/25, `_fill_slot_into` — 행이 가리키는 Wafer 폴더의 `WaferInfo.ini` 한 장만 읽어 `ActiveSlot`, INI 의 `WaferStartTime` 이 행과 다르면 쓰지 않음 · 해 본 Report 는 `slot_checked`, KLA 는 대상 아님) · RDL 멀티/단일 판정(`_patch_rdl_modes`, 옛 'RDL 영역 INI 패치' 카드를 합침 — WaferInfo 시작 시각이 행과 다르면 판정 안 함 · `rdl_checked`) ·
  스캔 비율(`_fill_scan_sec_into` — 빈 `scan_sec` 장마다 ScanLog · RecipesInfo(+ 둘째 레시피 ExtendedScanMetaData)만, ScanLog 시작이 그 장의 INI 시각 밖이면 쓰지 않음 · 해 본 Report 는 `sec_checked`) · 파라미터(`_fill_params_into`).
  넷 다 행이 가리키는 Wafer 폴더(`_rdl_wafer_dir` — issue_codes 의 백업 폴더 · Job 폴더 이름으로 되짚음) **안만** 정확 경로로, Report 나열 · 읽기 없음 · 범위 게이트(`resolve_devices`) 지난 Camtek 만. 끝난 것부터 바로 반영하고 평소 수집과 같은 간격(60초 · 저장 시간 10배)으로 중간 저장 · 다섯 단계 뒤 한 번(`_FillSaver`, PC-05), 멈추면 이어서, 끝나면 `html_from_cache`. 카드 줄마다 비어 있는 수 · 채워진 비율 막대 · 예상 시간(`plan_run().sec_*` · `etas["sec"]`).
  **평소 수집 끝 자동 채우기(11/25, 현택 '왜 자동이 아니냐')**: `collect.fill_gaps_budget_into` 가 캐시 저장 바로 앞에서 남은 빈칸을 **최근 Wafer 부터** cfg `gap_fill_sec`(기본 `GAP_FILL_SEC` 60초, 0 = 끔)만 채우고 멈춘다 — 다음 수집이 이어 간다, 저장은 수집 끝의 한 번뿐, 중지는 수집 중지와 같다, rebuild · RDL 패치 때는 돌지 않는다. 새로 읽은 Report 에는 '해 봄' 표시(`FRESH_CHECKED`)를 붙여 채울 수 없는 빈칸(ActiveSlot 없는 옛 장비 등)을 다시 열지 않는다. 카드는 '한꺼번에 채우기' 로 남는다.
  ③ 접힌 구역: 결과 파일만 다시 만들기 · 조사 도구(실패 로그 · **속도 시험**(11/25 — `aoi_capacity/perf_test.py` · `workers/perf_test.py`: 캐시만 읽어 HTML 세 장을 따로/`HtmlPrep` 로 만들어 단계 시간 · sha256 비교, LOT 시험 파일 두 장(`meta.selftest` 자가 점검 띠 · 하나는 `meta.lot_skip_model` 로 모델 건너뜀 `liteModel`), 결과는 `%LOCALAPPDATA%\AOI_Capacity\perf_test\<시각>\` — 쓰기 함수 첫 줄 `assert_local`, 제품 파일엔 표식 없음) — **단추 하나로 끝까지**(11/26 LOTD-01 · PH-01 · PH-03): (가)/(나) 뒤 LOT 시험 파일 두 장을 워커 스레드에서 표준 `os.startfile`/`webbrowser` 로 차례로 열고(`open_in_browser`), 시험 파일(`meta.selftest_token` · `selftest_name`)이 자가 점검 뒤 blob 으로 내려받은 `aoi_perf_<토큰>_<이름>.json` 을 다운로드 폴더(`recipes.download_dirs` — `%USERPROFILE%\Downloads` · 홈 `Downloads` · Windows 가 알려 준 폴더, 레지스트리 읽기만, 레시피 묶음 찾기도 같이)에서 파일마다 3분(`LOT_WAIT_SEC`)까지 기다려 시험 폴더로 옮겨(`_move`, 첫 줄 `assert_local`) 요약에 적는다(가드 `test_perf_test.py` · `test_perf_selftest_browser.py`, 토큰 · 표식 없으면 다운로드 0, 바깥 요청 아님). 못 받으면 '노란 띠 숫자를 보내 주세요' 한 줄 — 공유 폴더 시험 · Wafer 로그 30일 · 파라미터 zip 카드는 10/27, LOT 발행 시험 카드는 11/25 D111 에 지움) · 설정(카드 하나에 '이름 | 값' 줄 — `SettingsPage.add_row`; 배포 폴더 줄(LOT 추적 · 전체)마다 [지금 올리기] [바탕화면에 바로가기] [폴더 열기] + 결과 한 줄) · 로그. 결과 열기 · 폴더는 제목 오른쪽. 장비 목록은 드문 버튼 다섯을 '더보기' 메뉴로.
  `collect(rdl_patch=True)` 자체는 그대로 있다(수집 창은 빈칸 카드로 부른다). 입력 칸(`widgets/inputs.py`, D112): 숫자 칸은 ▲▼ 없이 자판으로만(휠 · 방향키 · PageUp/Down 무시), 날짜 칸도 화살표 없이 누르면(F4 · Alt+↓) 달력.
  주 단추는 하나, 단추 켜짐은 `_sync_buttons` 한 곳, 포커스 테두리는 키보드 포커스에만, 꺼진 컨트롤은 툴팁에 이유.
  **10/24 오후(사용자: "로딩 화면 등 어색한 곳 모두")**: 수집이 끝난 뒤의 문제(접근 못 한 장비 · 일부 Report 실패 · CSV 못 씀)는 '확인' 을 눌러야 닫히는 팝업이 아니라 수집 카드 안 알림(`collect_page.show_outcome` — '장비 목록 확인' · '로그 보기' 단추, 다음 수집 시작 때 사라짐)이다. 수집 실패 · 업데이트 같은 다른 팝업(`sheets`)은 그대로, warn · error 는 위 색 띠.
  알림 카드는 문제마다 굵은 줄 + 설명 + 다음 행동. 실패 알림은 종류별 짧은 문장(`collector.failure_kind`: config · nas · html · rebuild · io · other) + '자세히'(원문 오류) + 다음 행동 단추(`sheets.notice`). 처리 못 한 UI 예외는 `main_window.install_excepthook` 이 로그에 남기고 알림으로 보인다(창을 닫지 않는다). 깨진 prefs.json 은 `prefs.json.bad-<시각>` 으로 보존하고 상단에 한 번 알린다(CORE-13).
  로딩 화면(`LoadingOverlay`): 제목 = 고른 수집 방법(`collect_page.mode_title`), 단계 'Report 읽는 중 · 장비\n파일'(두 줄) · '캐시 저장 중' · '결과 정리 중', 단계 줄 오른쪽에 작은 개수(총량을 모르면 `장비 n / m`) · 남은 시간, 읽는 파일 줄은 없으면 숨김, 범례는 0 인 항목을 적지 않고 문제 장비 이름은 툴팁, 장비 칸에 올리면 이름 · 상태. 걸린 시간은 `main_window.dur_text`('12초' · '3분 20초').
- 시각 테마의 단일 출처는 `aoi_capacity/ui/assets/template.html` 의 `:root` 토큰 두 블록(dark · light). `ui/theme.py` 는 그 값을 그대로 쓴다(가드: `test_theme.py`).
  결과 화면은 라이트 단일(D48-⑥, `<html data-theme="light">`)이고 dark 블록은 수집 창의 다크 모드 값이다. CSS 주석에 `:root{` 를 적지 않는다(파서가 첫 블록으로 오인한다 — 실측).
- 사용자 데이터는 `%LOCALAPPDATA%\AOI_Capacity`(`utils/paths.data_root()`), 절대 `app/` 안이 아니다(업데이트가 `app/` 를 통째로 교체).

## 빌드·업데이트
- `python scripts\build.py exe-lite` → `dist/AOI_Capacity_Lite/` (런처 exe + `python/` + `app/`, `.deps_installed` **없음**), `make_release_zip.py --lite` 가 검증 통과 시에만 zip 을 만든다.
- `requirements.txt` 는 PyQt6 와 truststore 뿐이다(QtWebEngine 제거 — 결과 화면이 브라우저로 옮겨갔다).
- `utils/updater.py`(D61, P1 9/20): 기본 브랜치 SHA 비교 → **CI 게이트** `_ci_gate`(그 SHA 에 워크플로 파일 `tests.yml`·이름 `tests` 가 `completed/success` 인 run 이 있어야 함 — 없음·진행 중·실패·조회 불가는 전부 **보류(`held`)** 로 이유를 말하고 현재 버전 유지) →
  `archive/<40자 SHA>.zip`(브랜치 HEAD zip 이 아니다) → `_check_zip_entries`·`_safe_extract`(루트 폴더 하나 · 절대/`..`/드라이브/심링크/대소문자 충돌 거부 · 파일 수·용량 상한, 쓰기 전에 검사) →
  `app.new.part` 스테이징(허용 목록만) → `_verify_staged`(필수 파일, template `__DATA__`, style.qss 렌더, 예상 밖 최상위 항목 거부) → `app.new` rename. `_UPDATE_KEEP_ONLY` 의 이름은 실재해야 한다(`test_update_payload.py`).
  **TLS 는 검증만 한다** — 인증서 검증 실패는 확인·적용 모두 `TlsVerifyError` 로 중단(무검증 재시도 없음, C01). 런처의 교체(`_promote_in_place`)는 파일마다 저널(prepared → old_moved → new_moved)을 남기고
  어느 단계에서 실패하든 그 항목과 앞 항목을 되돌린다(N02, 되돌리기까지 실패하면 `RollbackError` 가 파일 이름과 백업 이름을 적는다). pip 은 `PIP_TIMEOUT_SEC`(600) 상한·취소 콜백(C10).
  워크플로 이름이 바뀌면 `REQUIRED_WORKFLOW_FILE`/`REQUIRED_WORKFLOW_NAME` 도 같이 바꾼다.
- `updater.DEFAULT_BRANCH` 는 오프라인 폴백 — GitHub 기본 브랜치가 바뀌면 함께 갱신한다.

## 수집 모드(D60, P1 9/20)
`collect.collect(cfg, full, backfill, *, recover, refresh_window_days, rebuild_all)` 하나를 GUI·CLI·예약이 같이 쓴다.
증분(기본) · `--backfill`(검색 창만 `backfill_days` 로 넓힘, **캐시된 파일은 건너뜀**) · `--refresh-window N`(최근 N일은 캐시에 있어도 다시 읽음, 창 밖 이력 보존, 실패한 파일은 이전 행 유지 + 다음 수집에서 재시도) ·
`--rebuild-all`(보관 기간 전부 — 0 = 기한 없음이면 Report 전부 — 를 **후보 캐시**로 새로 읽고 검증 뒤 교체 — 실패하면 기존 캐시 그대로, `RebuildRejected`) · `--full` 은 `--rebuild-all` 의 별칭(**이력 삭제 없음**) · `--recover`(시간 미확인 Report 다시 읽기).
**Report 목록(9/23)**: 커서가 있는 장비의 증분 수집은 폴더 전체 대신 Report 이름의 날짜(`…_26-Sep-16_(12.38.36)_BatchReport.htm`, 배치 종료일 = 파일이 생긴 날)로
`*_YY-Mon-DD_(*` 패턴을 커서 전날~내일만큼 만들어 **NAS 가 거르게** 한다(`report_name_patterns` · `PATTERN_LISTER` = `nas_guard.find_pattern`, Windows `FindFirstFileExW` · 다른 OS 는 None).
고르는 규칙은 전체 나열과 같다(부분집합만 받는다). 처음 보는 장비 · backfill · recover · rebuild · 패턴 14일 초과(refresh · 기간 다시 읽기는 14일 안이면 패턴 나열, PC-06) · 패턴 실패 · 마지막 전체 나열(캐시 `full_listed`)이 `full_list_every_hours`(cfg, 기본 **7일** — 10/5 사용자 확정, 0 = 매번) 넘음이면 **전체 나열** —
이름 규칙 밖 파일(`EXPORT.htm`)·나중에 다시 쓰인 옛 Report 는 그때 잡힌다(가드 `test_collect_listing.py`, 목록 단계 9/18 실측 5.5분).
10/5 실측(Wi-Fi+VPN, 30대): 전체 나열이 평소 수집 100~199초의 거의 전부(NAS 가 폴더를 처음 읽는 비용 — 방식과 무관), 패턴 나열만이면 13~28초. 그래서 20시간 → 7일.
**전체 나열·파일 읽기(9/30)**: 전체 나열은 `FULL_LISTER`(Windows `find_pattern(폴더, "*")` = FindFirstFileExW LARGE_FETCH, 실패하면 scandir)로 — 같은 항목·순서를 적은 왕복으로 받는다(9/29 현장 p50 3.7배).
`nas_guard.read_bytes/read_text` 는 `os.open`(읽기 전용 `_READ_FLAGS`) + fstat 크기 + `os.read` 대개 한 번 — `open().read()` 의 EOF 확인 읽기(SMB 왕복 하나)가 없다(INI 167 → 118ms).
결과는 예전과 바이트·문자열까지 같다(보편 줄바꿈 포함). 가드 `test_nas_read.py`. 측정 도구는 저장소 맨 위 `test.py`(읽기 전용, 결과는 로컬 JSON — 메뉴 4 는 앱의 collect 그대로 최근 N일 실제 수집).
GUI 체크 '최근 N일 다시 읽기(이력 보존)' 은 `refresh_window_days`(N 은 '처음 수집 기간' 스핀 값). 캐시 저장은 고유 tmp → fsync → strict 재읽기 검증 → `os.replace`, 손상(디코딩 · JSON) 캐시는 덮어쓰지 않고 `aoi_cache.json.bad-<시각>` 으로 보존(C15, 검증은 행 수 · 모양 · 풀 번호 범위까지) — 열 수 없음(OS 오류)은 손상이 아니라 2초 뒤 한 번 더 열고(`_read_cache_text`) 그래도 안 되면 `CacheUnreadable` 로 멈춘다(원본 그대로, CORE-02).
커서는 지금 시각 + `CLOCK_SKEW_SEC`(60초)을 넘지 않는다 — 수정시각이 미래인 Report 는 로그 한 줄(CORE-04).
CSV 를 못 쓰는 OS 오류(Excel 잠금)는 실패가 아니라 **부분 성공**(`warnings`, CLI exit 3, 워커 `completed_with_warnings`) — HTML 이 주 산출물이다(C06). 회귀 가드: `test_collect_incremental.py` · `test_collector_worker.py`.
캐시는 **바뀐 이유(`_Dirty`: created · corrupt · format · parser · cursor · identity · device_mapping · reports · reports_updated · failed · retention · rebuild · listing)가 있을 때만 저장**한다 — 아무것도 안 바뀐 실행은 파일을 건드리지 않는다(mtime·바이트 동일), rows 0 이어도 커서·재시도·보관 정리는 저장(C04, `stats["cache_dirty"]`·`cache_saved`).
`write_html` 은 `__DATA__` 가 정확히 하나임을 확인하고 앞부분·데이터·뒷부분을 같은 임시 파일에 차례로 쓴다(C07, 30일치 최고점 181 → 107MB). 크기·메모리 측정은 `python dev/tools/measure_cache.py <샘플> --out <임시>`.
`python -m aoi_capacity.cli --update` 는 갱신되면 같은 인자(`--update` 제외)로 **자식 프로세스**를 띄워 기다리고 그 종료 코드를 돌려준다(exec 아님 — 스케줄러가 '완료' 를 잘못 보지 않게, C14). `--config` 를 직접 줬는데 파일이 없거나 JSON 이 깨졌으면 종료 코드 1(줄 · 칸 안내), config.json · prefs.json 은 BOM 허용(CORE-12).
`scripts/run_collect.bat` 은 `PYTHONNOUSERSITE=1`, ERRORLEVEL 보존, `collect.log` 5MB 초과 시 `.1~.4` 회전. 의존성 설치 실패 안내는 `main._pause_or_notify` — stdin 없음/EOF/RuntimeError(pythonw)면 MessageBoxW(ctypes) 또는 print, PyQt6 재import 없음(C16).

## 설정 검사(C13 · D14, P3 9/20)
`utils/config.normalize_config` 하나를 prefs(GUI)·cli(config.json)가 같이 쓴다. 성능·기간 값(`read_workers` 1~32 · `backfill_days`/`retention_days` 1~3650 · `refresh_window_days` 0~3650,
bool 은 문자열을 엄격 판정 — `bool("false")` 없음)은 **경고 + 기본값/클램프**, `scope_devices`·경로·폴더 이름(구분자·`..`·NUL)은 `ConfigError` 로 **실행 차단** — `collect.collect` 첫머리와 장비 게이트 4곳이 파일 접근 전에 부른다(fail closed).
`retention_days` 가 `backfill_days` 보다 짧으면 backfill 값으로 늘린다. `prefs_version` 이 잘못돼도 장비 목록을 기본 30대로 되돌리지 않는다. 문구는 ko.py `CFG_*`. 가드 `test_config_normalize.py` · `test_config_example.py`(예시 공개 키 = `DEFAULT_CONFIG`).
옛 `attention_util/attention_err` 는 `config.RETIRED_KEYS` 로 경고 없이 버린다(11/25 D108 — `meta.dashboard_settings` · 화면 `PROPS` 도 없앴다).

## 테스트
`QT_QPA_PLATFORM=offscreen python -m pytest -q` (빠른 확인: `-m "not ui and not slow"`, `slow` = 30일치 샘플 전수). PyQt6 가 없는 환경에서는 ui 테스트가 skip 된다.
CI 는 `.github/workflows/tests.yml`(이름 `tests`, main 푸시·PR) — `core` 잡이 전체 스위트(Linux · Qt offscreen · Node 22), `browser` 잡이 `-m browser`(Playwright Chromium), `progress-doc` 잡(PR 만)이 merge-base→HEAD 에 코드 변경이 있으면 `진행상황.md` 동반을 요구한다(`dev/tools/progress_doc_check.py`, S14).
이 워크플로의 성공이 업데이터의 배포 조건(D61)이므로 이름·파일명을 바꾸면 `updater.py` 도 같이 바꾼다. `test_progress_doc.py` 는 CLAUDE.md 의 숫자(수집 범위 대수 · OUT_COLS 열 수 · ROW_SCHEMA_VERSION · MODEL_VERSION · 원인 규칙 수 · 표기명 수)를 코드와 대조한다(S18) — 숫자를 바꾸면 이 파일도.
보관물은 `archive/`(D62: `git mv` + 큰 것은 gzip + `archive/SHA256SUMS`, 가드 `test_archive.py`) — 지우지 않고 옮긴다. 옛 샘플 두 장은 `dev/samples/` 에서 gzip(원본 sha 는 `test_sample_rows.py` 가 확인).
dev 의존성은 `dev/requirements-dev.txt`(pyyaml · playwright — 런타임 `requirements.txt` 에는 넣지 않는다). 테스트는 저장소 안 파일을 다시 쓰지 않는다(S04 — `design_bundle.py` 는 출력 경로를 인자로 받고 `graphify_build.py` · `graphify_map.py` 는 무시된 `graphify-out/` 에만 쓰며, 가드가 전후 지문을 비교한다).
보관 샘플에서 행을 꺼낼 때는 `dev/tests/sample_rows.py`(이름 기반 열 복원·풀 검증), 집계 수치를 잴 때는 `python dev/tools/measure.py <샘플> [--design-rules]`(새 모델의 장비-일 합과 일별 평균 가동률),
단계별 전후는 `dev/samples/ledger_2026-09-18.md` 에 적는다 — 예상치에 맞추어 규칙·테스트를 고치지 않는다.
테스트는 실제 pip·네트워크를 절대 실행하지 않는다(`test_updater.py` 의 autouse 가드). 유일한 예외는 `test_dashboard_js.py` —
`dev/tests/js_harness.js` 가 template 의 스크립트를 **로컬 Node(vm, DOM 대역)** 에서 실행해 `buildModel` 을 검사한다(네트워크·파일 쓰기 없음, Node 가 없으면 skip):
slow 두 개가 30일치로 디자인 스크립트와의 동일성(legacy 프로필)과 product 불변식을, 나머지가 D48~D64 규칙을 작은 fixture 로 본다(하네스 모드: classify · rows+meta+rules · embedded · globals · screen). `test_status_mapping.py` 는 하네스의 classify 모드로 Python·JS 분류를 대조한다.
문자열 검사(`test_template_contract.py`)만으로 화면 로직을 '완료' 라고 하지 않는다. 화면은 Chromium(Playwright)으로 클릭 경로를 실측한다 — `dev/tests/test_dashboard_browser.py`(마커 `browser`, S06: 작은 fixture 를 template 에 박아 file:// 로 열고
가동률 → 장비 팝업(포커스·inert·Tab·ESC) → Error·유형 팝업 → 추이 → TB500 · Kendall 을 누른다, 바깥 요청 0건·콘솔 오류 0 확인; Playwright 나 Chromium 이 없으면 skip, `/opt/pw-browsers` 도 찾는다). 30일치 전수는 스크래치 스크립트로 따로 본다.

## 커밋
한국어로 "무엇을·왜". PR 은 요청받을 때만. 저장소 산출물에 내부 모델 식별자를 남기지 않는다.

**코드를 고치는 커밋에는 `진행상황.md` 를 반드시 함께 넣는다**(세션이 바뀌어도 이어서 일할 수 있게).
커밋 직전에 그 파일에서 고칠 것:
1. `## 작업 기록` **맨 위**에 한 줄 — `- <날짜> <커밋> — 무엇을·왜`. 지금 만드는 커밋의 해시는 아직
   없으니 `(작업 중)` 으로 적고, **다음 커밋 때 그 자리를 채우면서** 자기 항목을 새로 올린다
   (`--amend` 로 채우면 해시가 또 바뀌어 헛돈다).
2. 달라진 것만 골라: `## 지금 상태` 표 · `## 확정된 결정`(사용자가 새로 정해 준 것) ·
   `## 실물로 확인한 사실`(근거가 생긴 것) · `## 다음 할 일` · `## 확인 대기`.
3. 맨 위 `마지막 갱신` 날짜.

가드: `dev/tests/test_progress_doc.py` 가 형식과 **코드와의 어긋남**(수집 범위 대수·결정 번호 연속성 등)을 본다.
`git config core.hooksPath dev/hooks` 를 한 번 해 두면 `진행상황.md` 없이 코드를 커밋할 때 커밋이 멈춘다
(정말 필요하면 `git commit --no-verify`).
