# AOI Capacity — 작업 규칙

**새 세션은 `진행상황.md` 부터 읽는다**(최근 작업은 `python dev/tools/worklog.py list`). 거기에 지금 상태·확정된 결정(D01~)·실물로 확인한 사실·남은 일이 있다.
이 파일에는 **규칙의 요지와 지도**만, 근거 · 예외 · 실측 이야기는 `docs/rules/` 주제별 파일에, 상태는 `진행상황.md` 에 적는다(서로 베끼면 따로 낡는다).
고치기 전에 아래 **지도**에서 그 일의 파일을 먼저 읽는다 — 요지만 보고 고치면 옛 실수(실장비에서 확인한 함정)를 되풀이한다.

Camtek AOI 장비의 BatchReport/WaferInfo.ini 를 읽어 장비별 가동률을 내는 **PyQt6 수집 프로그램**과,
그 결과를 담아 **더블클릭으로 여는 정적 HTML 대시보드** 한 장.
배포는 bat 런처 폴더 하나(`run_aoi.bat` + python 런타임 · 라이브러리 + `app/`, exe 없음 — coding 저장소와 같은 방식, 12/13), 자동 업데이트는 GitHub 커밋 SHA 비교.

## 지도 — 이 일이면 이 파일 먼저
| 하려는 일 | 먼저 읽을 곳 |
|---|---|
| 절대 규칙의 근거 · 예외 · 실물 사례 | `docs/rules/절대규칙_자세히.md` |
| 저장소 구조 · 코드 받기 · 현장 샘플 · Wafer 로그 · 공유 폴더 시험 · 실패 로그 도구 | `docs/rules/저장소_도구.md` |
| 행 열(`OUT_COLS`) · 작업 표기(RESCAN · TEST …) · 원인 규칙 · HTML 에 박는 JSON · 캐시 행 접기 | `docs/rules/행_데이터.md` |
| 가동률 계산 · 장비-일 값 · Rescan 판정 · Job 병합 · 분모 · 로더 | `docs/rules/화면_모델.md` |
| 화면에 쓰는 말 · 지표 계산 · 단위 표기(요지 한 표) | `docs/rules/용어_사전.md` |
| 시작 화면 · 화면 용어 · 색 · 연출(Flip · GSAP · Lottie) · 가동률/Error/TB500·Kendall 탭 | `docs/rules/화면_시작_용어_연출.md` |
| 레시피 묶음 · RDL 단일스캔 · Overkill · LOT 추적('스캔을 어디에 했니?') · 파라미터 탭 · 헤더 날짜 · 화면 기간 | `docs/rules/화면_탭.md` |
| KLA 수집 · Report 열기 · 결과 HTML 위치 · 기간 · 수집 상세 로그 · 장비 안정 키 | `docs/rules/수집_KLA_결과파일.md` |
| 수집 창(PyQt6) 화면 · 테마 · 사용자 데이터 위치 | `docs/rules/수집창_UI.md` |
| 빌드 · 자동 업데이트 | `docs/rules/빌드_업데이트.md` |
| 수집 모드(증분 · backfill · refresh · rebuild · recover) · Report 목록 · 캐시 저장 | `docs/rules/수집_모드.md` |
| 설정 검사(`normalize_config`) | `docs/rules/설정_검사.md` |
| 테스트 · CI · 보관물 · 샘플 · 브라우저 시험 | `docs/rules/테스트.md` |
| 외부 스킬 · 우선순위 | `docs/rules/외부스킬.md` |
| 화면 디자인 시안 · 옛 결정 근거 | `docs/design/` · `docs/history/` · `archive/` |

## 절대 규칙
요지만 적는다. 각 규칙의 근거 · 예외 · 실물 사례는 `docs/rules/절대규칙_자세히.md` 의 같은 번호.
1. **NAS 원본은 읽기만 한다.** NAS 경로 아래에는 어떤 파일도 만들거나 바꾸거나 지우지 않는다.
   쓰기는 `collect.py` 의 `_save_cache` · `write_html` · `_write_csv` 와 `publish.py` 의 쓰기 함수 안에만 두고, 각 함수 첫 줄에서 `nas_guard.assert_local` 을 부른다.
   배포 대상은 팀 공유 폴더(`publish_dir` · `publish_full_dir`)뿐이고 장비 NAS 아래면 거부한다. 이미 배포된 파일 이름 · 바로가기는 고치지 않는다(현택 조건).
   가드: `dev/tests/test_nas_guard.py`(정적 AST 검사 + 동적 트립와이어).
2. **수집 허용 장비 밖은 건드리지 않는다.** 허용 목록은 `aoi_capacity/scope.py`
   (현재 41대 전부: Camtek `AOI-1`~`AOI-28` + `4F-AOI-01`~`05` + KLA `K1`~`K6` · `4F-K1` · `4F-K2` — 사용자 확정). 목록에 없는 이름은 막는다.
   범위 밖 장비에는 `scandir/stat/isdir/isfile/open` 을 한 번도 부르지 않는다 — 게이트는 `devices.py`(`devices_from_rows` · `discover_devices` · `check_rows`) 한 곳이고 모든 경로가 이것을 쓴다.
   목록을 바꾸면 `prefs.migrate` 도 함께 본다(옛 기본값 그대로인 설정만 옮김). 범위 밖 캐시는 지우지 않고 출력에서만 뺀다. 가드: `dev/tests/test_scope_isolation.py`.
3. **결과 화면은 앱 안에 없다.** PyQt6 창은 **수집 전용**(수집 · 장비 목록 · 설정)이고, 화면은 수집이 만든 `AOI_capacity.html` 한 장을 브라우저로 연다.
   QtWebEngine · 로컬 서버 · localhost 를 쓰지 않는다. 그 HTML 은 데이터 · CSS · JS 를 모두 품고 **바깥으로 요청을 한 건도 보내지 않는다**(가드: `test_template_contract.py`).
   브라우저가 NAS 를 직접 읽지 않는다. 자동 주기 수집은 없다(수동 실행만, D50).
   화면은 7탭(가동률 · Error · Overkill · TB500·Kendall · RDL 단일스캔 · '스캔을 어디에 했니?' · 파라미터) + 팝업, 라이트 단일. 모델 · 탭 규칙은 지도의 화면 파일.
4. **Scanresult 를 재귀 검색하지 않는다.** INI 경로는 `{scan}/{job}/{setup}/{lot}/{wafer}/WaferInfo.ini` 로 계산해 존재만 확인한다.
   `job` · `setup` 의 출처는 Report 안의 `Job/Setup` 값(파일명이 아니다). job 이 비면 경로를 만들지 않는다.
   백업 폴더(`Scanresult*`)는 재귀가 아니라 **확인할 루트를 늘리는 것**이고, Job 폴더 이름 후보(4층 하이픈 · 접미)도 정확 경로로만 본다.
5. **시각은 근거가 있을 때만 쓴다.** INI 시각이 그 Report 의 `Batch Start~End` 밖이면 `ini_match="STALE"` 로 두고 시간을 쓰지 않는다(지어내지 않는다).
   **시간 미확인은 0초가 아니다** — 화면은 '—'. 화면 모델은 장비마다 1분 시간축에 한 번만 배정한다(D56 · D58). 수집기는 행의 `wafer_start_time` 을 지어내지 않는다.
6. **런처는 설치 루트의 `run_aoi.bat` 이다(exe 없음 — 회사 보안이 서명 없는 exe 를 지운다).** bat 은 ASCII · CRLF 만, 기다림은 `ping`.
   순서: 되돌림(`app\.boot_pending` + `app.old`) → 교체(`app.new`) → `pythonw app\main.py`. 가드 `test_launcher_bat.py`.
7. **`app.new` 는 완성 · 검증된 트리만.** `app.new.part` 에 만들고 검증 후 rename 한 것이 준비 신호. VERSION 은 스테이징 트리에만 쓴다.
8. **사용자 문구는 `aoi_capacity/i18n/ko.py` 에만.** 위젯 · 업데이터 · 워커 · `cli.py` · `utils/config.py` 에 한국어 리터럴을 두지 않는다(로그 메시지는 예외).
   행의 `data_issue` 자유 문장은 새 행에 쓰지 않는다 — 캐시에는 `issue_codes` 만, 문장은 출력 때 `ko.ISSUE_TEXTS`. 가드 `test_no_hardcoded_korean.py`.
9. **긴 작업은 UI 스레드 밖에서.** 코어 함수는 `progress(done, total, phase)` 콜백을 받는다(총량 모르면 `total<=0`).
   NAS 읽기는 NAS 마다 `read_workers` 개씩 동시에(풀은 하나, 겹치지 않음). ★ 스레드는 **읽기만** — 캐시 · 커서 · 오류 목록은 메인 스레드가 `plan` 순서대로 넣는다.
   가드: `test_collect_incremental.py`(1 · 2 · 8 · 32개로 읽은 결과의 지문 · 커서가 같다).
10. `requirements.txt` 변경은 업데이트가 통째로 실패할 수 있는 지점 — 작업 요약에 반드시 표시하고 `--upgrade` 는 쓰지 않는다. 테스트는 실제 pip 을 절대 실행하지 않는다.
11. **일은 추론 난이도로 모델을 나눠 맡긴다**(사용자 지시 10/10 · 10/11). 단순 · 가벼운 일은 작은 모델, 설계 · 통합 · 검증은 메인, 새 분석 설계만 가장 큰 모델이 맡고, 그 모델은 데이터를 직접 읽지 않고 요약만 본다. 배분 · 비용 규칙은 `docs/rules/절대규칙_자세히.md` 11.
12. **화면 기준 5줄**(12/16, 현택 — 개선점 RC6 추천안). 결과 화면 · 수집 창을 고칠 때 지킨다:
    ① 글자는 **12px 이상**(표 머리 · 범례 포함) ② 단추 · 아이콘에는 **보이는 이름**(아이콘만 · 마우스를 올려야 보이는 `title` 에만 있는 정보 금지)
    ③ 날짜는 **한국식**(`12/16` · `12월 16일`, 영어 월 이름 금지 — 원문 파일명 · Report 값은 그대로) ④ **색만으로 구분하지 않는다**(글자 · 모양을 같이)
    ⑤ 숫자에는 **읽는 기준**(단위 · 목표 · 평균 중 하나)을 붙인다 — 단 전 기간 대비(전주 · 전월 · 전일)는 두지 않는다(사용자 확정).
    지금 화면에 이 기준을 어긴 곳이 남아 있다 — 고치는 김에 줄이고, 새로 늘리지 않는다.
    점검: `test_screen_standard_browser.py`(탭마다 ①② 를 세어 CI 요약에 경고만) · `test_template_tokens.py`(직접 쓴 색 · 새 글자 크기가 늘면 실패 — 색은 `:root` 이름 `var(--…)`) · PR 탭 캡처 전후는 CI `screen-capture` 묶음(`dev/tools/screen_capture.py`).
13. **실패를 조용히 넘기지 않는다**(12/16, RC3). 막지 않고 이어 가야 하는 실패는 `except …: pass` 대신 `utils/soft_fail.soft_fail("위치", e)` — app.log WARNING + 수집 결과 알림 '막지 않고 넘긴 문제 n건'. 가드 `test_soft_fail.py`(새 `except: pass` 는 기준표를 같이 고쳐야 통과).

## 빌드 · 업데이트
`python scripts\build.py`(번호로 고름 — 1 배포 폴더 · 2 검증, 인자 `portable` 도 됨) → `dist/AOI_Capacity/`. build.py · `scripts/internal/` 은 업데이트로도 간다(12/18). `requirements.txt` 는 PyQt6 와 truststore 뿐.
업데이터(`utils/updater.py`, D61)는 CI 게이트(`tests.yml` · 이름 `tests` 성공) → SHA zip → 안전 압축 풀기 → `app.new.part` → 검증 → `app.new`. TLS 는 검증만(무검증 재시도 없음).
워크플로 이름 · 파일명을 바꾸면 `updater.py` 도 같이. 자세히는 `docs/rules/빌드_업데이트.md`.

## 테스트
`QT_QPA_PLATFORM=offscreen python -m pytest -q` (빠른 확인: `-m "not ui and not slow"`). CI 는 `.github/workflows/tests.yml`(이름 `tests`) — `core` · `browser` · `progress-doc`(PR 만).
`test_progress_doc.py` 는 CLAUDE.md · `docs/rules/` 의 숫자(수집 범위 대수 · OUT_COLS 열 수 · ROW_SCHEMA_VERSION · MODEL_VERSION · 원인 규칙 수 · 표기명 수)를 코드와 대조한다 — 숫자를 바꾸면 문서도.
테스트는 실제 pip · 네트워크를 실행하지 않고 저장소 안 파일을 다시 쓰지 않는다. 보관물은 지우지 않고 `archive/` 로 옮긴다(D62). 자세히는 `docs/rules/테스트.md`.

## 커밋
한국어로 "무엇을·왜". PR 은 요청받을 때만. 저장소 산출물에 내부 모델 식별자를 남기지 않는다.

**코드를 고치는 커밋에는 작업 기록을 반드시 함께 넣는다**(세션이 바뀌어도 이어서 일할 수 있게).
12/17 부터 작업 기록은 **PR 마다 조각 파일 하나** — `docs/작업기록/YYYY-MM-DD_<이름>.md`(자세히: 그 폴더 `README.md`):
1. 그 파일에 `- <날짜> — 무엇을·왜` 한 줄(해시는 적지 않는다). 같은 PR 의 커밋은 같은 파일에 줄을 더한다.
2. 새 결정은 그 파일 `## 결정` 아래 `| D? | 주제 (날짜) | 현택: … |` — **번호는 브랜치에서 매기지 않는다**(두 브랜치가 같은 번호를 쓴다).
   main 에 합친 뒤 다음 세션이 `python dev/tools/worklog.py number` 로 매겨 `진행상황.md` '확정된 결정' 표에 붙여 커밋한다.
3. `진행상황.md` 는 달라졌을 때만: `## 지금 상태` 표 · `## 실물로 확인한 사실` · `## 다음 할 일` · `## 확인 대기` · `마지막 갱신`.
   '작업 기록' 맨 위에 줄을 넣지 않는다(모든 PR 이 같은 줄을 고쳐 충돌하던 원인). 모아 보기 `python dev/tools/worklog.py list`.

**규칙의 자세한 설명은 `docs/rules/` 에 쓴다.** 이 파일에는 요지 한두 줄과 지도 한 줄만 더한다 — 날짜 · 결정 번호 · 실측 숫자를 이 파일에 쌓지 않는다(12/16, 125KB 가 되어 모든 PR 이 충돌하던 원인).

가드: `dev/tests/test_progress_doc.py` 가 형식과 **코드와의 어긋남**(수집 범위 대수·결정 번호 연속성 · 조각 파일 형식 등)을 본다.
`git config core.hooksPath dev/hooks` 를 한 번 해 두면 작업 기록 없이 코드를 커밋할 때 커밋이 멈춘다
(정말 필요하면 `git commit --no-verify`).
