"""수집 코어 — Camtek AOI BatchReport(.htm) 와 각 Wafer 의 WaferInfo.ini 를 읽어 원천 행을 만들고
증분 캐시에 쌓은 뒤, template.html 에 데이터를 넣어 HTML 한 장을 쓴다. 표준 라이브러리만 쓴다.

설계 규칙(인수인계 문서 + CLAUDE.md)
  * ★ NAS 는 읽기만 한다. 쓰기(`open(...,'w')`, `os.replace`, `os.makedirs`)는 `_save_cache` · `write_html` · `_write_csv`
    세 함수에만 있고, 각 함수가 첫 줄에서 `nas_guard.assert_local` 을 부른다. 회귀 가드: dev/tests/test_nas_guard.py
  * Scanresult 를 재귀 검색하지 않는다. INI 경로는 정확히 계산해 존재만 확인한다:
        {scan_root}/{job}/{setup}/{lot}/{wafer_id}/WaferInfo.ini
    job·setup 은 Report 안의 `Job/Setup` 값에서 온다(파일명이 아니다). 옛 형식은 파일명 규칙으로 폴백.
  * 필요한 INI 키만 읽는다. Report 하나가 깨져도 기록만 남기고 계속 간다.
  * 진행 보고: `progress(done, total, phase)` — 총량을 모르는 단계는 `total<=0`(busy).
    장비별 상태는 `on_device(name, state, detail)` — state ∈ {"listing","parsing","done","error","skipped"}.
  * 취소: `should_stop()` 이 True 면 `CollectCancelled`(10/11: 진행 중인 읽기는 기다리지 않는다). 이미 합친 Report · KLA Wafer 는 캐시에 저장하고(전체 다시 만들기는 `<캐시>.rebuild`), 같은 일을 다시 하면 이어서 한다. HTML 은 만들지 않는다.

수집 기간·모드(D60)
  * 처음(캐시 없음) 또는 `backfill=True`: 수정시각이 최근 `backfill_days` 안인 Report 를 **찾는다** — 이미 캐시에 있고
    수정시각이 같은 파일은 건너뛴다(검색 창만 넓히는 것이지 다시 읽는 것이 아니다).
  * 그 뒤: 장비별로 마지막으로 가져온 Report 수정시각 이후 것 전부(시계 오차 60초 여유). 처음 보는 장비는 backfill 창.
  * `refresh_window_days=N`(cfg 또는 인자): 최근 N일 안의 Report 는 **캐시에 있어도(수정시각이 같아도) 다시 읽는다**.
    창 밖 항목은 손대지 않고, 다시 읽다 실패한 Report 는 이전 행을 그대로 두고 `failed` 에 재시도 표시만 남긴다.
  * `rebuild_all=True`(= `full`, 옛 `--full` 의 별칭): 보관 기간(`retention_days`) 전부를 **새 후보 캐시**에 모으고
    검증(`_validate_rebuild`)을 통과할 때만 원 캐시를 바꾼다. 미접근 장비·지금 장비 목록에 없는 항목·다시 읽다 실패한
    Report 의 이전 이력은 후보로 옮겨 보존한다. 검증 실패면 `RebuildRejected` — 원 캐시는 그대로다(이력 삭제 없음).
  * 캐시는 `retention_days` 동안 보관.

캐시 파일(C15 · C03 · C04)
  * Report 키는 `(장비 안정 키, Report 폴더 아래 상대 경로)` = `dev:AOI-25|<파일명>` 이다(C03) — 절대 경로(드라이브 문자)가 아니라서
    X: → UNC → M: 로 표기가 바뀌어도 같은 Report 는 한 항목이다. 장비 안정 키는 캐시의 `devices` 대응표가 경로 id 로 영속화한다.
    검증·승인된 경로 별칭(`devices.path_aliases`)만 같은 장비로 잇고, 폴더 이름·표시명이 같다는 이유로는 합치지 않는다.
    옛 절대 경로 키는 `_migrate_identity` 가 한 번 옮기고 대응표·충돌 목록을 `identity` 에 남긴다(두 번 돌려도 같다, rows 삭제 0).
  * 저장은 바뀐 이유가 하나라도 있을 때만 한다(C04, `_Dirty`) — 아무것도 안 바뀐 실행은 캐시 파일을 건드리지 않는다(mtime·바이트 그대로).
  * 읽기는 **strict UTF-8** 이다 — 손상되면 조용히 빈 캐시로 덮어쓰지 않는다. 빈 캐시로 시작하되 `_save_cache` 가
    원본을 `<캐시>.bad-<시각>` 으로 옮겨 보존하고, `stats["cache_status"]="corrupt"` 로 알린다.
  * 쓰기는 실행별 고유 임시 파일 → flush+fsync → 다시 읽어 JSON 검증 → `os.replace`. 실패하면 자기 임시 파일만 지우고 원본은 그대로다.

산출물(C06)
  * HTML 이 주 산출물이다. CSV 가 잠겨 있어(Excel) 못 쓰면 수집을 실패로 만들지 않고 `warnings` 에 구조화해 돌려준다.
"""
from __future__ import annotations

import base64
import bisect
import collections
import csv
import datetime as dt
import gzip
import hashlib
import inspect
import json
import logging
import marshal
import ntpath
import operator
import os
import queue
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from . import devices as devices_mod
from . import i18n, nas_guard, scope
from . import kla as kla_mod
from . import params as params_mod
from . import params_plain
from . import pieces as pieces_mod
from . import recipes as recipes_mod
from .utils import config as config_mod
from .utils.soft_fail import soft_fail

_LOG = logging.getLogger("aoi.collect")

#: NAS 읽기는 **기다리는 시간이 대부분**이다(SMB 왕복 지연). Report 하나마다 본문 1회 + Wafer 마다
#: INI 존재 확인·읽기가 붙어 3일치 30대면 왕복이 수만 번이다. 한 줄로 읽으면 그 지연이 전부 더해지므로
#: 여러 개를 동시에 읽는다. 읽기만 하니 순서가 바뀌어도 결과는 같다(합치는 일은 메인 스레드가 한다).
#: 0·1 이면 예전처럼 한 줄로 읽는다. 너무 키우면 NAS 가 되레 느려져 8 로 둔다.
#: ★ 이 수는 **NAS 한 대당**이다(9/23): 장비들이 여러 드라이브(X·M·V·P·Y·I)에 흩어져 있어
#:   작업을 장비 순서로 줄 세우면 스레드가 한 NAS 에 몰리고 나머지는 쉰다(9/18 30일치 실측: 읽기 79분 중 X: 7대 몫이 먼저 통째로).
#:   `_run` 이 NAS(`nas_group`)마다 이 수만큼 번갈아 돌린다 — 전체 스레드는 NAS 수 × 이 값, `MAX_READ_THREADS` 상한.
READ_WORKERS = 8
MAX_READ_THREADS = 64
#: 증분 수집의 Report 목록은 **파일 이름의 날짜로 NAS 가 거르게** 한다(9/23, Windows `FindFirstFileExW` 패턴).
#: Report 이름 끝은 `…_26-Sep-16_(12.38.36)_BatchReport.htm` 이고 그 날짜는 배치 종료일(= 파일이 생긴 날)이다 — 샘플 12,663개 중 12,662개 일치.
#: 폴더 전체(장비당 최대 5,849개)를 매번 받아 오던 목록 단계가 9/18 30일치 실측 5.5분이었다. 이름 규칙 밖 파일(`EXPORT.htm` 같은)과
#: 나중에 다시 쓰인 옛 Report 를 놓치지 않도록 **전체 나열은 처음·backfill·rebuild·recover·refresh 와 장비마다 `full_list_every_hours`(기본 7일)에 한 번** 한다.
FULL_LIST_EVERY_HOURS = 7 * 24   # 기본 7일(10/5 사용자 확정) — cfg `full_list_every_hours`(0 = 매번 전체 나열). 10/5 실측: 전체 나열이 평소 수집 100~199초의 거의 전부, 패턴 나열은 13~28초
#: 평소 수집이 끝날 때 남은 빈칸(슬롯 번호 · 스캔 비율 · RDL 판정 · 파라미터 · KLA 이미지 개수)을 **최근 것부터** 이 초만큼만 채운다(cfg `gap_fill_sec`, 0 = 끔).
#: 근거: 현장 INI 처리량 약 116개/초(9/29 실측, NAS 4대 × 동시 8) → 60초면 Wafer 파일 약 7,000개(슬롯만이면 약 7,000장, 스캔 비율까지면 약 2,500장).
#: 패턴 나열 평소 수집(13~28초, 10/5 실측)이 많아야 1분 남짓 길어지고, 캐시 저장은 수집 끝의 한 번 그대로다(현장 저장 1번 33초 — 따로 저장하지 않는다).
GAP_FILL_SEC = 60
PATTERN_MAX_DAYS = 14          # 커서가 이보다 오래됐으면(며칠 수집을 쉬었으면) 패턴 여러 개보다 전체 나열이 낫다
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
#: 패턴 나열 함수(폴더, 패턴) → 항목 목록. Windows 에서만 있다 — 다른 OS(개발·CI)는 None 이라 예전처럼 전체 나열만 한다(테스트는 가짜로 바꿔 끼운다).
PATTERN_LISTER: Optional[Callable[[str, str], list]] = nas_guard.find_pattern if os.name == "nt" else None
#: 전체 나열 함수(폴더, "*") — Windows 는 `FindFirstFileExW`(LARGE_FETCH)로 한 번에 크게 받는다. `os.scandir` 도 같은 API 지만
#: 큰 버퍼를 쓰지 않아 왕복이 많다(9/29 현장 실측, 장비 8대 × 3회 · 순서 교차: scandir 0.4~8.8초 ↔ 0.1~1.3초, 배수 p50 3.7).
#: 받는 항목·순서는 같고, 실패하면 scandir 로 되돌아간다. 다른 OS 는 None(예전처럼 scandir).
FULL_LISTER: Optional[Callable[[str, str], list]] = nas_guard.find_pattern if os.name == "nt" else None

DEFAULT_CONFIG: Dict[str, object] = {
    "devices_csv": "",
    "nas_roots": [],
    "report_dir": "Report",
    "scan_dir": "Scanresult",
    "backfill_days": 30,
    "retention_days": 0,                          # 이력 보관 기간(일) — 0 = 기한 없이 보관(10/5 사용자 확정)
    "output_dir": "",
    "output_name": "AOI_capacity.html",
    "write_csv": False,
    "cache_file": "",
    "scope_devices": list(scope.DEFAULT_SCOPE),   # ★ 수집 허용 장비. ["*"] 면 제한 없음
    "read_workers": READ_WORKERS,                 # NAS 를 동시에 몇 개씩 읽을지(1 = 한 줄로)
    "gap_fill_sec": GAP_FILL_SEC,                    # 11/25: 수집 끝에 옛 빈칸(슬롯 · 스캔 비율 · RDL 판정 · 파라미터 · KLA 이미지)을 최근 것부터 채우는 최대 초(0 = 끔)
    "full_list_every_hours": FULL_LIST_EVERY_HOURS,   # 전체 나열 주기(시간, 0 = 매번). 사이에는 이름의 날짜 패턴으로만 나열 — 이름 규칙 밖 파일·나중에 다시 쓰인 옛 Report 는 다음 전체 나열 때 잡힌다
    "refresh_window_days": 0,                     # D60: 최근 N일 안의 Report 는 캐시에 있어도 다시 읽는다(0 = 끔). 창 밖 이력은 보존
    "rebuild_all": False,                         # D60: 보관 기간 전부를 새 후보 캐시에 모아 검증 뒤 교체(옛 --full 의 별칭)
    # C03: 사용자가 **명시적으로 승인한** 같은 장비의 다른 경로 표기 묶음 — `{경로: [다른 표기, …]}` 또는 `[[표기, 표기, …], …]`.
    # 드라이브 문자의 UNC 동치는 OS 가 알려 주므로(devices.UNC_RESOLVER) 보통 비워 둔다. 폴더 이름·표시명만으로는 절대 합치지 않는다.
    devices_mod.PATH_ALIASES_CFG: {},
    "html_days": 30,                              # 수집 뒤 결과 HTML 에 담을 최근 일수(0 = 가진 데이터 전부, 기본 1달 — 10/5 사용자). 분할은 없다(9/23 분할 롤백)
    "collect_params": True,                       # D89: Report 마다 INI 를 찾은 첫 Wafer 폴더의 레시피 파라미터 파일을 읽어 둔다(파라미터 탭). 끄면 읽지 않는다
    "publish_full_dir": config_mod.PUBLISH_FULL_DIR_DEFAULT,                  # 10/30: 모든 탭을 담은 전체 배포 폴더(LOT 추적 폴더 옆, 비우면 배포 안 함)
    "publish_full_days": config_mod.PUBLISH_FULL_DAYS_DEFAULT,                # 10/30: 전체 배포에 담을 최근 일수(기본 90, 0 = 가진 데이터 전부)
    "publish_lot_days": config_mod.PUBLISH_LOT_DAYS_DEFAULT,                  # 11/25: LOT 추적 배포에 담을 최근 일수(기본 0 = 가진 데이터 전부 — 파일이 한 달에 약 20MB 씩 커지면 180 같은 한도)
    "publish_dir": config_mod.PUBLISH_DIR_DEFAULT,                            # 10/27: LOT 추적 배포 폴더(팀 공유 — 장비 NAS 아래는 거부). 비우면 배포 안 함, 있으면 수집이 끝날 때마다 조용히 올린다
    "recipe_groups_file": "",                     # D67: 결과 HTML 에 담을 레시피 묶음(화면에서 내보낸 JSON). 비우면 데이터 폴더·다운로드에서 가장 최근 것
}
MAX_READ_RETRY = 3   # 읽기에 실패한 Report 를 몇 번까지 다시 시도하고 커서를 붙잡아 둘지
RETRY_FAILED_ONCE = True   # 11/25: 읽기에 실패한 Report 는 수집 끝에 한 번 더 읽는다(일시 오류가 다음 수집까지 남지 않게)
INI_KEYS = {
    "Recipe": ["Name"],
    "AutoCycleInfo": ["Machine", "Operator", "WaferStartTime", "WaferEndTime", "BatchStartTime", "OCRID",
                      "ActiveStation", "ActiveSlot", "FillID", "CarrierID", "UseLot", "UseWaferID"],
    "BatchInfo": ["GlobalLotId", "OperatorId"],
}
#: ★ 행을 만드는 규칙(`_CAUSE_RULES`·`_OUTCOME_RULES`·`scan_type`·`_is_placeholder`·`_job_setup_by_table_lot`·`rows_for_report`)을
#: 바꾸면 올린다. 캐시는 Report 의 수정시각만 보고 재파싱을 건너뛰므로, 이 번호가 다르면 캐시를 읽을 때
#: `norm_status`·`scan_type` 을 원문(status·lot)에서 **NAS 접근 없이** 다시 계산한다(`_rederive_rows`).
#: INI 경로가 바뀌는 수정(빈 job 되찾기 등)은 Report 를 다시 읽어야 하므로 '누락 복구'(`recover`)가 따로 있다.
PARSER_VERSION = 7   # 12/16 D125(결정 21): 배치 밖으로 걸친 행의 슬롯 번호를 캐시에서 지운다
#: 누락 복구가 다시 읽는 대상 — INI 를 못 찾았거나 읽다 실패한 행이 있는 Report 만.
#: STALE(다른 시도가 덮어쓴 INI)은 다시 읽어도 되돌아오지 않고, NO_WAFER_ID(자리표시)·BATCH_FAILED 는 경로 자체가 없다.
#: MOVED_ONLY(폴더에 `MoveResultFlag` 만 있고 INI 가 없음 = 이동만 되고 아직 스캔 안 함, 실물 AOI-4 `XBL WBG\24`)는 뒤에 스캔되면 INI 가 생긴다.
RECOVERABLE_INI = ("NOT_FOUND", "READ_ERROR", "MOVED_ONLY")
#: 장비별 수집 상태(`dev_meta[].status`) — 화면이 '데이터 없음' 과 '수집 실패' 를 구분해 보여 주는 근거.
DEV_OK, DEV_NO_DATA, DEV_PARTIAL, DEV_UNREACHABLE = "ok", "no_data", "partial", "unreachable"
#: kind = "" (Wafer 한 장) · "batch" (통째로 실패한 배치 한 건 — Wafer 시각이 하나도 없는 시도)
#: `cause`(원인 코드들, 세미콜론) · `outcome`(종료 결과) 은 D43 의 두 축 — `norm_status` 는 호환 필드(원인이 있으면 첫 원인, 없으면 결과).
#: 옛 17열 파일에는 두 열이 없다 — 화면(template)은 언제나 `status` 원문에서 다시 계산하므로 옛 파일도 새 규칙으로 읽힌다.
#: `time_basis`(D37) — INI 의 Wafer 시각이 그 Report 의 Batch 구간에 어떻게 들어가는가(STRICT_IN_BATCH · TOLERANCE_ONLY · BATCH_ONLY · MISSING …).
#: 시간의 주인(같은 INI 시각을 여러 Report 가 참조할 때)은 화면이 원천 행 전체에서 정한다 — 이 열은 사람이 CSV 로 볼 근거다.
#: `slots`(D38) — kind="slot" 합성 행의 영향 Slot 수(서로 다른 LoadPort/Slot 조합). 다른 행은 빈 값.
#: `faults` · `scanned_dice` · `yield`(ROW_SCHEMA_VERSION 5) — Report 표의 Faults · Scanned Dice · Yield 원문 그대로(`100%` 포함). 리포트 화면의 평균 fault 근거.
#: 캐시에 든 옛 행에는 이 세 열이 없다(빈 값으로 나간다) — 채우려면 `--full` 재수집(Report 를 다시 읽어야 한다).
#: `issue_codes`(ROW_SCHEMA_VERSION 6, C12) — `data_issue` 의 구조화 표현: `CODE` 또는 `CODE=인자,인자` 를 세미콜론으로 이은 목록(`ISSUE_*`).
#: 새 행은 캐시에 **코드만** 남기고(`data_issue` 는 빈 값), 사람 문장은 출력 때(`collect()` 의 끝 `render_issue_rows`) ko.py 에서 만든다 —
#: 문구를 바꿔도 NAS 재수집이 필요 없다. 옛 캐시 행은 `data_issue` 원문 그대로 두고 손실 파싱하지 않는다(옛·새 행이 섞여도 된다).
#: `scan_mode`(ROW_SCHEMA_VERSION 7, D74) — 그 Wafer 가 멀티 스캔(`MULTI`)인지 단일(`SINGLE`)인지, 모르면 빈 값. 근거는 Wafer 폴더:
#: `RecipesInfo.ini` 에 레시피가 둘 이상이면 MULTI, INI 를 찾았는데(EXACT) 그 파일이 없으면 SINGLE(같은 Lot 이름으로 다시 단일 검사하면
#: Scanresult 폴더가 통째로 새로 쓰인다 — 사용자 확인 10/5). Report 표·요약만 있는 행은 `x20|x5` 처럼 둘 이상일 때만 MULTI, 아니면 모름.
#: 캐시에 든 옛 행에는 없다(모름) — 채우려면 그 기간을 다시 읽는다(`--refresh-window N` · 전체 다시 만들기).
#: `wafers_scanned` · `avg_scan_time`(ROW_SCHEMA_VERSION 8, 10/11) — Report 요약의 Wafers Scanned · Avg. Scan Time 원문(Report 마다 같은 값, 그 Report 의 모든 행에).
#: Wafers Scanned = 스캔이 끝난 장 수(30일 12,020 Report 중 11,797 이 Pass 행 수와 같고 나머지 223 은 전부 Pass + 1 — 중단됐지만 스캔은 끝난 장).
#: Avg. Scan Time = 첫 레시피 ScanLog Duration 평균(×0.998) — 실제 장 시간보다 30~45% 짧아 **시간 계산에는 쓰지 않는다**(화면에 원문으로만).
#: `cr_every` · `af_every`(같은 버전) — Recipe.ini 의 CleanReferenceEvery · AutoFocusEvery 를 `None`·`Lot`·`Wafer` 로(RDL 단일스캔 탭 Job 만,
#: Report 마다 INI 를 찾은 첫 Wafer 폴더에서 한 번 — `RECIPE_TAB_JOB_RE`). 그 밖의 Job · 옛 캐시 행은 빈 값(다시 읽으면 채워진다).
#: `scan_sec`(ROW_SCHEMA_VERSION 9, 10/11) — 그 Wafer 의 **실제 촬영 초**(정수 문자열): Wafer 폴더 ScanLog.ini 의 `Duration`(첫 레시피만 센다 — 10/10 검증)
#: + 두 번째 레시피 구간(`ExtendedScanMetaData_<레시피 2>.json` 의 시작 ~ 장 끝, 첫 레시피와 겹친 만큼과 마무리 `SCAN_TAIL_SEC` 는 뺌), 장 시간(INI)을 넘지 않게.
#: INI 를 찾은(EXACT) 행만 — STALE · 없음 · ScanLog 없음은 빈 값(지어내지 않는다). 장비 팝업의 '그중 스캔 n%' 근거(D86 Q4 · Q5). 옛 캐시 행은 빈 값.
#: `slot_no`(ROW_SCHEMA_VERSION 10, 10/24) — 그 Wafer 가 꽂혀 있던 **카세트 슬롯 번호**. Camtek 은 WaferInfo.ini `[AutoCycleInfo] ActiveSlot`(이미 여는 파일, 열기 추가 0),
#: KLA 는 결과 파일 머리의 `Slot N;`(없으면 Wafer 폴더 이름 끝 `_6`). AOI 레시피 검증(coding 저장소 `lot_info.read_active_slot` · `kla_info.read_slot_no`)과 같은 출처.
#: INI 를 찾은(EXACT) 행만 — 덮어써진(STALE) INI 의 번호는 다른 시도의 것일 수 있어 쓰지 않는다. 옛 캐시 행은 빈 값(다시 읽으면 채워진다).
ROW_SCHEMA_VERSION = 10
OUT_COLS = ["device", "kind", "job", "setup", "lot", "wafer_id", "status", "norm_status", "cause", "outcome", "scan_type", "recipe", "scan_mode",
            "faults", "scanned_dice", "yield", "wafers_scanned", "avg_scan_time", "cr_every", "af_every", "scan_sec", "slot_no",
            "wafer_start_time", "wafer_end_time", "batch_start", "batch_end", "report", "ini_match", "time_basis", "slots", "data_issue",
            "issue_codes"]
QUALITY_COLS = ("faults", "scanned_dice", "yield")
#: Report 한 장에 하나인 값 — 그 Report 의 모든 행(합성 행 포함)이 같은 값을 갖는다.
REPORT_COLS = ("wafers_scanned", "avg_scan_time", "cr_every", "af_every")
#: 합성 행의 종류 — "batch"(통째로 실패한 시도, D06) · "slot"(일부 성공한 배치의 자리표시 행 Error, Report 당 1건, D38)
SYNTHETIC_KINDS = ("batch", "slot")
#: HTML 에 박아 넣는 JSON 에서 문자열 풀로 접는 열 — 같은 값이 수없이 되풀이되는 열들이다.
#: (90일치 30대면 행이 십수만 개다. 시각 두 열만 값이 거의 다 달라 접지 않는다.)
POOLED_COLS = tuple(c for c in OUT_COLS if c not in ("wafer_start_time", "wafer_end_time"))
#: LOT 추적만 담는 시험 파일의 이름 · 이 PC 의 데이터 폴더 아래 폴더 이름(공유 폴더에는 아직 쓰지 않는다).
LOT_PUBLISH_NAME = "AOI_LOT_tracking.html"
LOT_PUBLISH_DIR = "publish_test"
PUBLISH_FULL_HIDDEN_TABS = ("recipe",)           # 전체 배포판이 탭 줄에서 숨겨 두는 탭(화면 `meta.hidden_tabs`)
#: LOT 추적만 담는 파일(`write_html(lot_only=True)`)이 담는 열 — 나머지 열은 담지 않는다(11/25: 예전엔 값만 비우고 열은 남겨 90일치 행 JSON 의 약 1/3 이 빈 칸이었다 — 화면은 열 이름으로 읽어 없는 열은 빈 값).
#: LOT 추적 화면(`lotIndex` · `lotFamily` · `lotHtml`)이 읽는 열이다(가드 `test_lot_publish.py` 가 템플릿 소스에서 확인).
LOT_ONLY_KEEP_COLS = ("device", "kind", "job", "lot", "wafer_id", "status", "recipe", "slot_no", "wafer_start_time", "batch_start", "report", "faults")
LOT_ONLY_BLANK_COLS = tuple(c for c in OUT_COLS if c not in LOT_ONLY_KEEP_COLS)
LOT_ONLY_COLS = tuple(c for c in OUT_COLS if c in LOT_ONLY_KEEP_COLS)            # 배포판에 담는 순서(OUT_COLS 순)
REPORT_RE = re.compile(r"^(.+?)_(\d{4})_(.+)_(\d{1,2}-[A-Za-z]{3}-\d{2})_\((\d{2}\.\d{2}\.\d{2})\)_BatchReport\.html?$", re.I)
#: 장비마다 다르다 — AOI-8·25 는 `13-Sep-26 01:03:29 PM`, AOI-1 은 `9/16/2026 1:54:03 PM`,
#: INI 의 BatchStartTime 은 `09/10/2026 18:50:08`(24시간제).
DT_FORMATS = ["%d-%b-%y %I:%M:%S %p", "%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %H:%M:%S",
              "%d-%b-%y %H:%M:%S"]
CLOCK_SKEW_SEC = 60
#: INI 시각이 그 Report 의 Batch 구간에서 이만큼 벗어나면 "다른 시도의 INI" 로 본다(시계 오차 여유).
BATCH_WINDOW_MARGIN_SEC = 600

# ── data_issue 의 구조화 코드(C12) ─────────────────────────────────────────────────────────
#: 코드는 안정된 식별자다 — 바꾸면 옛 캐시의 코드를 못 읽는다. 문장은 `i18n/ko.py` 의 `ISSUE_TEXTS[코드]`(위치 인자 {0},{1}).
ISSUE_NO_WAFER_ID_ROW = "NO_WAFER_ID_ROW"                 # LoadPort/Slot 자리표시 행 — INI 경로 없음
ISSUE_JOB_UNKNOWN = "JOB_UNKNOWN"                         # Job 을 몰라 INI 경로를 만들지 않음
ISSUE_SETUP_UNKNOWN = "SETUP_UNKNOWN"                     # Setup 을 몰라 INI 경로를 만들지 않음(CORE-14)
ISSUE_MOVED_ONLY = "MOVED_ONLY"                           # Wafer 폴더에 MoveResultFlag 만 있음
ISSUE_INI_NOT_FOUND = "INI_NOT_FOUND"                     # 예상 경로에 없음(백업 없음)
ISSUE_INI_NOT_FOUND_BACKUPS = "INI_NOT_FOUND_BACKUPS"     # {0}=백업 폴더 수 — 어디에도 없음
ISSUE_INI_READ_ERROR = "INI_READ_ERROR"                   # {0}=예외 문자열
ISSUE_TIME_MISSING_OR_REVERSED = "TIME_MISSING_OR_REVERSED"
ISSUE_INI_STALE = "INI_STALE"                             # 배치 시각 밖의 INI(덮어써짐) — 시간 미사용
ISSUE_LOT_MISMATCH = "LOT_MISMATCH"
ISSUE_WAFER_ID_MISMATCH = "WAFER_ID_MISMATCH"
ISSUE_FOUND_IN_BACKUP = "FOUND_IN_BACKUP"                 # {0}=백업 폴더 이름
ISSUE_JOB_FOLDER_DIFFERS = "JOB_FOLDER_DIFFERS"           # {0}=실제 Job 폴더 이름
ISSUE_BATCH_NO_WAFER = "BATCH_NO_WAFER"                   # {0}=행 수, {1}=오류 행 수 (kind=batch)
ISSUE_SLOT_ERROR = "SLOT_ERROR"                           # {0}=영향 Slot 수 (kind=slot)
ISSUE_MULTI_LOT = "MULTI_LOT"                             # {0}=Lot 수
ISSUE_MULTI_JOB = "MULTI_JOB"                             # {0}=Job 수
ISSUE_CODES = (ISSUE_NO_WAFER_ID_ROW, ISSUE_JOB_UNKNOWN, ISSUE_SETUP_UNKNOWN, ISSUE_MOVED_ONLY, ISSUE_INI_NOT_FOUND, ISSUE_INI_NOT_FOUND_BACKUPS,
               ISSUE_INI_READ_ERROR, ISSUE_TIME_MISSING_OR_REVERSED, ISSUE_INI_STALE, ISSUE_LOT_MISMATCH, ISSUE_WAFER_ID_MISMATCH,
               ISSUE_FOUND_IN_BACKUP, ISSUE_JOB_FOLDER_DIFFERS, ISSUE_BATCH_NO_WAFER, ISSUE_SLOT_ERROR, ISSUE_MULTI_LOT, ISSUE_MULTI_JOB)
_ISSUE_ESC = (("%", "%25"), (";", "%3B"), ("=", "%3D"), (",", "%2C"))


def _issue_enc(v) -> str:
    """인자 안의 구분 문자만 이스케이프한다(경로·한글은 그대로 읽히게) — 되돌리기는 `_issue_dec`."""
    out = str(v)
    for ch, rep in _ISSUE_ESC:
        out = out.replace(ch, rep)
    return out


def _issue_dec(v: str) -> str:
    out = str(v)
    for ch, rep in reversed(_ISSUE_ESC):
        out = out.replace(rep, ch)
    return out


def issue_field(items) -> str:
    """[(코드, *인자)] → `issue_codes` 열 값. 예: `INI_NOT_FOUND_BACKUPS=2;FOUND_IN_BACKUP=Scanresult_Back up_260918`."""
    parts = []
    for it in items:
        code, *params = (it,) if isinstance(it, str) else tuple(it)
        parts.append(str(code) + ("=" + ",".join(_issue_enc(x) for x in params) if params else ""))
    return ";".join(parts)


def parse_issue_codes(field) -> List[Tuple[str, List[str]]]:
    """`issue_codes` 열 값 → [(코드, [인자…])]. 빈 값이면 []. 모르는 코드도 그대로 돌려준다(버리지 않는다)."""
    out: List[Tuple[str, List[str]]] = []
    for part in str(field or "").split(";"):
        if not part.strip():
            continue
        code, _, raw = part.partition("=")
        out.append((code.strip(), [_issue_dec(x) for x in raw.split(",")] if _ else []))
    return out


def issue_text(field) -> str:
    """코드 목록 → 사람이 읽는 문장(ko.py). 아는 코드만 문장으로, 모르는 코드는 원문 항목 그대로."""
    texts = i18n.KO.ISSUE_TEXTS
    out = []
    for code, params in parse_issue_codes(field):
        fmt = texts.get(code)
        if fmt is None:
            out.append(code + ("=" + ",".join(params) if params else ""))
            continue
        try:
            out.append(fmt.format(*params))
        except (IndexError, KeyError):
            out.append(fmt.replace("{0}", "?").replace("{1}", "?"))
    return i18n.KO.ISSUE_JOIN.join(out)


def render_issue_rows(rows: List[dict]) -> List[dict]:
    """출력 직전: `issue_codes` 가 있고 `data_issue` 가 빈 행만 문장을 채운 **사본**으로 바꾼다(캐시 행은 건드리지 않는다).
    옛 행(`data_issue` 원문만 있음)과 새 행(코드만 있음)이 섞여 있어도 각자 그대로다."""
    out = []
    for r in rows:
        codes = r.get("issue_codes") or ""
        if codes and not r.get("data_issue"):
            out.append({**r, "data_issue": issue_text(codes)})
        else:
            out.append(r)
    return out

ProgressFn = Callable[[int, int, str], None]
LogFn = Callable[[str], None]
DeviceFn = Callable[[str, str, str], None]


class CollectCancelled(Exception):
    """사용자가 중지했다. 캐시·출력은 바뀌지 않았다."""


class RebuildRejected(Exception):
    """전체 재구축(`rebuild_all`)의 후보 캐시가 검증에 걸렸다. **원 캐시는 바뀌지 않았다.**"""


class CacheUnreadable(RuntimeError):
    """캐시 파일을 **열 수 없다**(OS 오류 — 백신 · 백업 · 같은 PC 의 다른 수집이 잡고 있음, CORE-02). 손상과 다르다:
    빈 캐시로 시작하면 backfill 창 밖 이력이 화면에서 사라지고 원본이 `.bad-…` 로 밀려나므로 **수집을 멈추고** 원본은 그대로 둔다."""


#: 캐시를 열다 OS 오류가 나면 이만큼 기다렸다가 한 번 더 열어 본다(CORE-02 — 잠깐 잡고 있는 백신 · 백업).
CACHE_READ_RETRY_SEC = 2.0


#: 캐시 파일을 읽은 결과 — `stats["cache_status"]` 로 나간다. "corrupt" 면 원본을 `.bad-<시각>` 으로 보존한다(`_save_cache`).
CACHE_OK, CACHE_MISSING, CACHE_CORRUPT = "ok", "missing", "corrupt"
#: `_load_cache` 가 손상 사실을 `_save_cache` 로 넘기는 비공개 키 — 저장 전에 빠지므로 파일에는 남지 않는다.
_CORRUPT_KEY = "_corrupt_source"


@dataclass
class RunPlan:
    first_run: bool
    known_devices: int
    backfill_days: int
    recover_reports: int = 0   # 누락 복구를 켜면 다시 읽을 Report 수(캐시만 보고 센다)
    mode: str = "incremental"  # incremental · first · backfill · recover · refresh · rebuild
    refresh_days: int = 0      # refresh 창(일). 0 이면 끔
    retention_days: int = 0    # rebuild 가 읽는 범위(일)
    total_reports: int = 0     # 캐시에 든 Report 수
    reread_reports: int = 0    # 캐시에 있는데도 다시 읽을 Report 수(refresh 창 안 · rebuild 면 전부)
    keep_reports: int = 0      # 손대지 않는 캐시 Report 수(refresh 창 밖)
    rdl_reports: int = 0       # 'RDL 영역 INI 패치' 대상 Report 수(멀티/단일 판정이 빠진 RDL Report, 캐시만 보고 센다)
    rdl_devices: int = 0       # 그 Report 가 있는 장비 수 — 패치는 이 장비들만 본다
    params_missing: int = 0    # 파라미터 스냅숏이 빠진 Report 수(10/11 '빈 구간 채우기' 대상, 캐시만 보고 센다)
    params_have: int = 0       # 이미 스냅숏이 있는 Report 수
    params_devices: int = 0
    params_from: str = ""      # 빠진 Report 의 첫 · 끝 날짜
    params_to: str = ""
    span_from: str = ""        # 수집된 기간(캐시의 첫 · 끝 날짜)
    span_to: str = ""
    sec_missing: int = 0       # 스캔 비율(scan_sec)이 빈 장 수 · 그 Report 수 · 장비 수 · 첫/끝 날짜(10/24 '옛 기간 빈칸 채우기', 캐시만 보고 센다)
    sec_reports: int = 0
    sec_devices: int = 0
    sec_from: str = ""
    sec_to: str = ""
    sec_have: int = 0          # 이미 값이 있는 장 수 — 채워진 비율 막대
    slot_missing: int = 0      # 슬롯 번호(slot_no)가 빈 장 수 · 첫/끝 날짜 · 이미 있는 장 수(10/25, 같은 카드의 한 줄)
    slot_from: str = ""
    slot_to: str = ""
    slot_have: int = 0
    kla_missing: int = 0       # KLA Defect 이미지 개수(images)를 아직 모르는 장 수 · 이미 아는 장 수(11/4, 같은 카드의 한 줄)
    kla_have: int = 0
    rdl_have: int = 0          # 판정이 끝난(또는 해 본) RDL Report 수
    etas: Optional[Dict[str, Tuple[Optional[int], bool]]] = None   # 모드 → (예상 초 | None, 대략 여부) — 지난 실측으로(10/11)
    resumable: str = ""        # 중간에 멈춘 같은 일이 있으면 "rebuild" · "refresh"(10/11) — 다시 누르면 이어서 한다
    # 새로 생긴 Report 수는 NAS 를 봐야 알 수 있어 여기 없다(계획 조회는 NAS 에 접근하지 않는다).


# ----------------------------------------------------------------------------- helpers
def parse_dt(s) -> Optional[dt.datetime]:
    s = (s or "").strip()
    for f in DT_FORMATS:
        try:
            return dt.datetime.strptime(s, f)
        except ValueError:
            pass
    return None


#: ★ 원인(cause)과 종료 결과(outcome)는 다른 축이다(사용자 확정 D43).
#:   `Failed to read wafer id … Wafer Skipped.` 는 원인 ID_READ_ERROR + 결과 SKIPPED 다 — 예전에는 `skip` 규칙이 먼저 걸려
#:   ID 인식 실패가 '건너뜀'(정상)에 묻혔다(30일치 실데이터 192행/89 Report). 그래서 **원인 규칙을 전부 먼저** 보고,
#:   남은 것에서 결과를 정한다. `norm_status`(호환 필드)는 '원인이 있으면 첫 원인, 없으면 결과' 다.
#: 순서가 곧 의미다 — 구체적 원인이 앞, 일반 반송(HANDLING_ERROR)이 맨 뒤(fallback). 반송 실패 문구는 `… Batch Aborted. Skipped.` 로
#: 끝나므로 원인/결과 분리로 구조적으로 안전하지만 회귀 테스트는 그대로 둔다. 근거: 30대 30일치 실데이터 상태 문구 213종 전수
#: (`dev/samples/status_mapping_2026-09-18.tsv` 가 문구 → 원인 → 결과 표, 사람이 검토한 고정 fixture).
#: 정규식 문자열은 template.html 의 CAUSE_RULES/OUTCOME_RULES 와 **글자까지 같다**(가드: test_template_contract).
_CAUSE_RULES = [
    # 'Failed to move wafer from LoadPort A to End-Effector Error: Robot: The wafer could not be detected on Hand1 …. Batch Aborted. Skipped.'
    # 'Wafer lost while moving wafer …' · 'Wafer Handling Failure (LoadPort A to End-Effector).' · 'Failed on MoveToStation'
    ("WAFER_LOST", r"wafer\s+lost|failed\s+to\s+sense\s+wafer|failed\s+to\s+move\s+wafer|could\s+not\s+be\s+detected\s+on\s+hand"
                   r"|wafer\s+handling\s+failure|failed\s+on\s+movetostation"),
    ("HW_ERROR", r"hardware\s+failure"),                                   # 'Camera Hardware Failure. … Batch Aborted.'
    ("ID_READ_ERROR", r"failed\s+to\s+read\s+wafer\s+id"),               # '… on PAL' · '… Reading error = ***. Wafer Skipped.'
    # 'Wafer ID Mask length(11) differs from actual Wafer ID length(10). …' · 'Wafer ID Read does not match slot number. …'
    ("ID_FORMAT_ERROR", r"wafer\s+id\s+mask\s+length|wafer\s+id\s+read\s+does\s+not\s+match"),
    ("SCAN_ERROR", r"scan\s*(?:2d|3d)?\s*error"),                          # 'Scan 2D Error.' · 'Scan Error: …'
    ("ALIGN_ERROR", r"alignment\s+error|alignment\s+failed|prealigner\s+fail"),   # 'Alignment Error.' · 'Manual Alignment Failed.' · 'Prealigner failure'
    ("PREALIGNER_RESPONSE_ERROR", r"prealigner:\s*expected\s+status\s+field\s+was\s+not\s+found"),
    ("AUTO_FOCUS_ERROR", r"auto\s+focus\s+error"),
    ("FOCUS_MAPPING_ERROR", r"focus\s+mapping\s+error"),                  # 'Focus Mapping Error. Batch Aborted.' (35행 — 단순 중단이 아니다)
    ("MOTION_ERROR", r"motor->get_position|motion\s+failed\s+to\s+get_continuousscanstatus|acsmotor::get_position"),
    ("CLEAN_REF_ERROR", r"clean\s+reference\s+error"),
    ("NOTHING_TO_SCAN", r"nothing\s+to\s+scan"),
    # 'FAR Model inside recipe is invalid, …' · 'Scan 2D: Illegal Lot Name.' · 'Wafer Map Import failed.' · 'Scanning Multi recipe error.'
    ("RECIPE_ERROR", r"far\s*model|illegal\s+lot\s+name|wafer\s+map\s+import\s+failed|multi\s*recipe\s+error"),
    ("CONTROL_TIMEOUT", r"abort\s+timed-?out"),                            # 'Abort timed-out'
    ("GRAY_LEVEL_LIMIT", r"gray\s+level\s+average\s+exceeds"),
    # 일반 반송·로봇 동작 실패 — 구체 원인이 없을 때의 fallback (맨 뒤)
    ("HANDLING_ERROR", r"robot\s+operation\s+failed|movetabletostoredposandlock|wafer\s+move\s+failure"),
]
#: 종료 결과 — 정확 문구(취소·미확인)를 먼저, 사용자 중단이 일반 중단보다 먼저, 'Aborted. Skipped.' 같은 복합은 마지막 결과인 SKIPPED.
_OUTCOME_RULES = [
    ("PASS", r"^pass$"),
    ("USER_CANCELLED", r"^cancelled$"),
    ("UNKNOWN", r"^-?$"),                                                 # '-' 또는 빈 문구 = 결과 미확인(자리표시)
    ("USER_ABORT", r"wafer\s+aborted\s+by\s+user"),
    ("SKIPPED", r"skip"),
    ("ABORTED", r"abort"),
]
_CAUSE_RX = [(c, re.compile(p, re.I)) for c, p in _CAUSE_RULES]
_OUTCOME_RX = [(c, re.compile(p, re.I)) for c, p in _OUTCOME_RULES]
#: 원인 코드가 있으면 설비 Error(사용자 확정 D43). 결과만 있는 것(중단·건너뜀·취소·미확인)은 여기서 판단하지 않는다.
CAUSE_CODES = tuple(c for c, _ in _CAUSE_RULES)


def norm_causes(s) -> List[str]:
    """상태 문구에 명시된 실패 유형들(규칙 순서, 중복 없음). 물리적 근본 원인의 확정이 아니다."""
    t = (s or "").strip()
    return [c for c, rx in _CAUSE_RX if rx.search(t)] if t else []


def norm_outcome(s) -> str:
    """종료 결과 — PASS · USER_CANCELLED · UNKNOWN · USER_ABORT · SKIPPED · ABORTED · FAILED(원인만 있고 결과 문구 없음).
    문구가 있는데 원인도 결과도 못 읽으면 UNKNOWN(미지원 문구 — `is_unmapped_status`)."""
    t = (s or "").strip()
    for code, rx in _OUTCOME_RX:
        if rx.search(t):
            return code
    return "FAILED" if norm_causes(t) else "UNKNOWN"


def is_unmapped_status(s) -> bool:
    """읽을 수는 있는데 어느 규칙에도 안 걸리는 문구 — 품질 목록에 남긴다(지우지 않는다)."""
    t = (s or "").strip()
    return bool(t) and t != "-" and not norm_causes(t) and not any(rx.search(t) for _, rx in _OUTCOME_RX)


def cause_field(causes: List[str]) -> str:
    """행에 담는 직렬화 — 규칙 순서로 세미콜론 연결(메모리 모델은 배열)."""
    return ";".join(causes)


def parse_causes(field) -> List[str]:
    return [c for c in str(field or "").split(";") if c]


#: Lot 이름 끝에 붙는 작업 표기 — 실물 근거(AOI-1 Report 2011개 · AOI-8 4784개 · 30대 전수 55,717개):
#:   다시 검사 `MDH-RE` · `XXC 2D 3D RE` · `KFP 3D RESCAN`     재작업 `FVC REWORK` · `KDG-Rework-0831`
#:   시험 가동 `TEST` · `GVG-RDL3 TEST` · `GFX-TEST`  → 가동률에서 **뺀다**(사용자 확정)
#: 3D · 2D · DIA · SRD · EDGE · BUMP TOP · PIDS3/5/7/9 · RDL2/3/4 등은 **검사 종류**라 정상으로 본다(사용자 확정).
#: `RW` 도 정상으로 둔다(사용자 확정 — 재작업인지 확실하지 않다).
_LOT_MARKS = {"TEST": "TEST", "RE": "RESCAN", "RESCAN": "RESCAN", "REWORK": "REWORK"}
#: 가동률(분자·분모) 계산에서 빼는 표기. 화면에는 '제외' 로 남겨 사라지지 않게 한다.
EXCLUDED_SCAN_TYPES = ("TEST",)


#: 토큰 구분자 — 글자(유니코드)·숫자가 아닌 것 전부(사용자 확정 D39: "사이에 뭐가 있든"). `_` 도 구분자다.
#: 30일치 Lot 7,708종에 쓰인 구분자: '-' ' ' '_' '#' '+' ',' "'" '%' '.' '~'. template 의 `lotTokens` 와 같은 규칙.
_TOKEN_SPLIT = re.compile(r"[\W_]+")


def lot_tokens(lot) -> List[str]:
    return [x for x in _TOKEN_SPLIT.split(str(lot or "")) if x]


def scan_type(lot) -> str:
    """Lot 이름에서 작업 표기를 읽는다. 토큰이 통째로 맞을 때만 — `RETURN`·`REX`·`TESTER`·`RW` 는 걸리지 않는다.

    겹치면 **TEST → RESCAN → REWORK** 순. 시험 가동은 가동률에서 빼는 쪽이 세므로 먼저 본다."""
    found = {_LOT_MARKS[t] for t in (x.upper() for x in lot_tokens(lot)) if t in _LOT_MARKS}
    for mark in ("TEST", "RESCAN"):
        if mark in found:
            return mark
    return "REWORK" if found else ""


#: 자재 동일성(중복·Rescan 판정)은 화면 모델(template `matKey` = jobKey|Lot 토큰|Wafer ID, D63)만 계산한다 — 수집기 쪽 `material_key`·`norm_lot` 은
#: 호출부가 없어 지웠다(C11, 9/20). 조사표 `dev/samples/material_merge_2026-09-18.tsv` 의 열 이름만 그 이름을 남긴다.


def norm_status(s) -> str:
    """호환 필드 — 원인이 있으면 첫 원인, 없으면 결과. 빈 문구는 빈 값."""
    t = (s or "").strip()
    if not t:
        return ""
    causes = norm_causes(t)
    return causes[0] if causes else norm_outcome(t)


class TableParser(HTMLParser):
    """모든 <table> 을 행 단위 셀 텍스트 목록으로 모은다(중첩 표는 펼침)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables: List[List[List[str]]] = []
        self._t = None
        self._r = None
        self._c = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._t = []
        elif tag == "tr" and self._t is not None:
            self._r = []
        elif tag in ("td", "th") and self._r is not None:
            self._c = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._c is not None and self._r is not None:
            self._r.append(re.sub(r"\s+", " ", "".join(self._c)).strip())
            self._c = None
        elif tag == "tr" and self._r is not None and self._t is not None:
            self._t.append(self._r)
            self._r = None
        elif tag == "table" and self._t is not None:
            self.tables.append(self._t)
            self._t = None

    def handle_data(self, data):
        if self._c is not None:
            self._c.append(data)


def parse_report(name: str, text: str) -> dict:
    """Report 한 장을 (job, setup, lot, wafer 행, 요약)으로 푼다.

    ★ Scanresult 경로의 출처는 **Report 안의 `Job/Setup`** 이다(파일명이 아니다).
      파일명은 `{Job}_{Setup}_{Lot}_{날짜}_({시각})_BatchReport.htm` 인데 Job 과 Lot 에 `_`·` `·`-` 가
      섞여 있어 파일명만으로는 경계를 못 가른다(실장비 516개 중 옛 규칙에 맞는 건 6개뿐이었다).
      `Job/Setup` 이 없는 옛 형식 Report 만 파일명 규칙으로 되돌아간다."""
    m = REPORT_RE.match(name)
    rep = {"name": name, "equipment": m.group(1) if m else "", "process_code": m.group(2) if m else "",
           "report_lot": m.group(3) if m else "", "summary": {}, "wafers": []}
    p = TableParser()
    p.feed(text)
    for tb in p.tables:
        if not tb:
            continue
        head = [h.lower() for h in tb[0]]
        iw = next((i for i, h in enumerate(head) if re.fullmatch(r"wafer\s*id", h)), -1)
        il = next((i for i, h in enumerate(head) if h == "lot"), -1)
        if iw >= 0 and il >= 0:
            def idx(k):
                return next((i for i, h in enumerate(head) if h.startswith(k)), -1)

            ix = {"status": idx("pass"), "recipe": idx("recipe"),
                  "faults": idx("fault"), "scanned_dice": idx("scanned"), "yield": idx("yield")}
            for row in tb[1:]:
                if len(row) <= iw:
                    continue

                def g(i, row=row):
                    return row[i] if 0 <= i < len(row) else ""

                rep["wafers"].append({"lot": row[il], "wafer_id": row[iw],
                                      "status": g(ix["status"]), "recipe": g(ix["recipe"]),
                                      "faults": g(ix["faults"]).strip(), "scanned_dice": g(ix["scanned_dice"]).strip(),
                                      "yield": g(ix["yield"]).strip()})
        else:
            for row in tb:
                for i in range(0, len(row) - 1, 2):
                    k = re.sub(r"[:\s]+$", "", row[i])
                    if k and k not in rep["summary"]:
                        rep["summary"][k] = row[i + 1]
    job, setup = split_job_setup(rep["summary"].get("Job/Setup", ""))
    if job:
        # CORE-14: `Job/Setup` 에 Setup 이 없으면('/' 없음 · 'Job/') 파일 이름 규칙의 Setup(4자리)을 그대로 둔다 — 빈 Setup 으로 덮으면
        # 경로에서 그 칸이 사라져 Lot 자리를 Setup 폴더로 본다. 그래도 비면 rows_for_report 가 경로를 만들지 않는다(SETUP_UNKNOWN).
        rep["equipment"] = job
        if setup:
            rep["process_code"] = setup
    elif not rep["equipment"]:
        # Job/Setup 도 없고 파일명 규칙(4자리 Setup)에도 안 맞는 옛 형식 — 표의 Lot 으로 되찾는다.
        rep["equipment"], rep["process_code"] = _job_setup_by_table_lot(name, rep["wafers"])
    rep["job"], rep["setup"] = rep["equipment"], rep["process_code"]
    if rep["report_lot"] and setup:
        # 파일명의 Job 안에 `…_0614` 같은 4자리가 있으면 REPORT_RE 가 거기서 잘라 Lot 앞에 Setup 이 붙는다
        # (`R_TB500_LIVE_PI3 AOI-22 Copy_0614_Setup1_GVB-PIDS3_…` → `Setup1_GVB-PIDS3`). Job/Setup 이
        # 정답이므로 그 접두사만 떼어 낸다.
        rep["report_lot"] = re.sub(rf"^{re.escape(setup)}[\s_]+", "", rep["report_lot"], flags=re.I)
    if not rep["report_lot"]:                        # 자리표시(`LoadPort A`)는 Lot 이 아니다
        rep["report_lot"] = next((w["lot"] for w in rep["wafers"] if not _is_placeholder(w)), "")
    return rep


#: 파일명 뒤쪽의 `_{날짜}_({시각})_BatchReport.htm` — 앞부분(head)만 떼어 내려고 쓴다.
REPORT_TAIL_RE = re.compile(
    r"^(?P<head>.+)_(\d{1,2}-[A-Za-z]{3}-\d{2})_\((\d{2}\.\d{2}\.\d{2})\)_BatchReport\.html?$", re.I)


def _job_setup_by_table_lot(name: str, wafers: List[dict]) -> Tuple[str, str]:
    """`Job/Setup` 도 없고 `REPORT_RE`(4자리 Setup) 에도 안 맞는 파일명에서 job·setup 을 되찾는다.

    파일명은 `{job}_{setup}_{lot}_{날짜}_({시각})_BatchReport.htm` 인데 job 과 lot 에 `_` 가 섞여 있어
    파일명만으로는 경계를 못 가른다. 그런데 **Lot 은 Report 표 안에 적혀 있다** — 뒤에서 그만큼 떼어 내면
    남는 것의 마지막 칸이 setup, 그 앞이 전부 job 이다.
    실물 근거: AOI-10 `R_TB500 TOP D-DIE_0860312PD_SETUP_UDL_26-Sep-14_(01.02.37)_BatchReport.htm`
    — setup 이 `SETUP` 이라 4자리 규칙에 걸리지 않아 job 이 비었고, INI 경로가 통째로 어긋나
    9/15 하루에만 8.8시간이 '미가동' 으로 보였다(실장비 3일치에서 180행).
    """
    m = REPORT_TAIL_RE.match(str(name or ""))
    if not m:
        return "", ""
    lot = next((str(w.get("lot") or "") for w in wafers if not _is_placeholder(w)), "")
    head = m.group("head")
    if not lot or not head.endswith("_" + lot):
        return "", ""
    job, _, setup = head[:-(len(lot) + 1)].rpartition("_")
    return (job.strip(), setup.strip()) if job and setup else ("", "")


#: 4층 장비의 Job 폴더 이름은 Report 의 Job 값과 다르다(사용자가 NAS 에서 확인, 9/20): Report `2D@RE $7781539A-WUP_0858562PD_0A` ↔
#: 폴더 `2D@RE-$7781539A-WUP_0858562PD` — `2D@XX` 뒤 공백이 하이픈이고 끝의 `_0A`/`_0B` 판 번호가 없다. 30일치 4층 NOT_FOUND 2,964행 중
#: 2,789행이 `_0X` 로 끝나는 Job 이었다. 2층(AOI-9 등)은 `-0A` 가 폴더에도 있어 그대로 맞는다.
_JOB_PREFIX_SPACE_RE = re.compile(r"^(2D@[A-Z0-9]+)\s+")
_JOB_REV_SUFFIX_RE = re.compile(r"[_-]0[A-Z]$")


def job_folder_variants(job: str) -> List[str]:
    """Report 의 Job 값으로 만들 **정확 경로 후보** — 원문, `2D@XX ` → `2D@XX-`, 끝의 `_0A`/`-0A` 뗀 것, 둘 다. 중복 없이 순서대로.
    재귀·나열이 아니라 후보 이름 몇 개의 존재만 확인한다(규칙 4). 원문에서 찾으면 나머지는 열지 않는다."""
    job = str(job or "")
    out: List[str] = []
    for v in (job, _JOB_PREFIX_SPACE_RE.sub(r"\1-", job), _JOB_REV_SUFFIX_RE.sub("", job),
              _JOB_REV_SUFFIX_RE.sub("", _JOB_PREFIX_SPACE_RE.sub(r"\1-", job))):
        if v and v not in out:
            out.append(v)
    return out


def split_job_setup(value: str) -> Tuple[str, str]:
    """`TB500_RDL2 - Multi/Setup1` → (`TB500_RDL2 - Multi`, `Setup1`). 마지막 `/` 로만 가른다."""
    v = str(value or "").strip()
    if "/" not in v:
        return (v, "") if v else ("", "")
    job, _, setup = v.rpartition("/")
    return job.strip(), setup.strip()


def read_ini(path) -> dict:
    out: Dict[str, Dict[str, str]] = {}
    sec = ""
    for line in nas_guard.read_text(path).splitlines():
        line = line.strip()
        if not line or line[0] in ";#":
            continue
        if line[0] == "[" and line.endswith("]"):
            sec = line[1:-1]
            out.setdefault(sec, {})
            continue
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        if sec in INI_KEYS and k in INI_KEYS[sec]:
            out[sec][k] = v.strip()
    return out


#: 멀티/단일 판정(RecipesInfo.ini)을 하는 Job — 지금은 RDL 만(10/5 사용자). 다른 Job 의 scan_mode 는 Report 표에 `|` 가 있을 때만 MULTI, 아니면 모름.
RDL_JOB_RE = re.compile(r"RDL", re.I)


def is_rdl_job(job) -> bool:
    return bool(RDL_JOB_RE.search(str(job or "")))


#: RDL 단일스캔 탭이 보는 Job(RDL 계열 + TB500 PI2/3/4) — Clean reference · AutoFocus 설정(Recipe.ini)을 읽는 범위(10/11 사용자: 이 탭에서만 확인).
RECIPE_TAB_JOB_RE = re.compile(r"RDL|TB500[ _-]*LIVE[ _-]*PI\s*[234]", re.I)
#: Recipe.ini [AutoCycle] 의 Every 값 — 주석(`CleanReferenceEvery=2 ; Lot`)이 있으면 그것을, 없으면 이 표(30일 로그에서 1·2·3 = None·Lot·Wafer).
EVERY_LABELS = {"1": "None", "2": "Lot", "3": "Wafer"}


def is_recipe_tab_job(job) -> bool:
    return bool(RECIPE_TAB_JOB_RE.search(str(job or "")))


#: 12/16 D125(결정 14): 레시피 칸에 RecipesInfo.ini 의 레시피를 **전부** 적는 Job(RDL 밖) — TB500 PI · Kendall.
#: Report 표에는 첫 레시피 하나만 찍힌다. RDL 처럼 WaferInfo 이름으로 단일을 판정하지는 않는다(멀티일 때만 레시피 칸을 채운다 —
#: 그 행은 아래 규칙대로 scan_mode MULTI) · 결과 화면은 이 Job 들을 멀티/단일로 나누지 않는다(D120).
ALL_RECIPES_JOB_RE = re.compile(r"TB500[ _-]*LIVE[ _-]*PI|KENDALL", re.I)


def is_all_recipes_job(job) -> bool:
    return bool(ALL_RECIPES_JOB_RE.search(str(job or ""))) and not is_rdl_job(job)


def read_recipe_settings(path) -> dict:
    """Wafer 폴더의 `Recipe.ini` → {"cr_every": "Lot", "af_every": "Wafer"} (읽기 전용 · 이 두 키만)."""
    return parse_recipe_settings(nas_guard.read_text(path))


def parse_recipe_settings(text: str) -> dict:
    """`Recipe.ini` 글 → `read_recipe_settings` 와 같은 값 — 파라미터 수집이 이미 읽은 바이트로도 쓴다(PC-08)."""
    want = {"CleanReferenceEvery": "cr_every", "AutoFocusEvery": "af_every"}
    out: Dict[str, str] = {}
    for line in text.splitlines():
        if "=" not in line or line.lstrip()[:1] in ";#[":
            continue
        k, v = line.split("=", 1)
        col = want.get(k.strip())
        if not col or col in out:
            continue
        val, _, note = v.partition(";")
        val, note = val.strip(), note.strip()
        out[col] = note if note and len(note) <= 20 else EVERY_LABELS.get(val, val)
    return out


def rdl_mode_from(names, outcome) -> str:
    """RDL 장의 멀티/단일(D74) — Wafer 폴더 `RecipesInfo.ini` 의 레시피 이름(`names`, 없으면 None)과 그 장의 결과(`outcome`)로.
    레시피가 둘 이상이면 MULTI. 파일이 없거나 하나면 SINGLE 인데, **PASS 로 끝난 장만** 그렇게 본다(11/25): 멀티 스캔이 첫 레시피에서 멈춘 장
    (`Scan 2D - Max Fault Exceeded.` · 중단)은 RecipesInfo.ini 를 남기지 않아 단일로 잘못 찍혔다 — 실데이터 7/1~11/25 RDL EXACT 중 PASS 가 아닌
    SINGLE 장 75장이 PASS 가 전부 MULTI 인 Report 안에 있었다(PASS 장은 그런 섞임 0). 근거가 없으니 빈 값으로 두고 화면이 같은 Report 로 채운다(D78)."""
    if names and len(names) > 1:
        return "MULTI"
    return "SINGLE" if outcome == "PASS" else ""


def _rdl_unjudged(r: dict) -> bool:
    """멀티/단일 판정이 빠진 RDL 장 — INI 를 찾은(EXACT) PASS 장만(PASS 가 아닌 장은 판정 근거가 없어 화면이 Report 로 채운다, `rdl_mode_from`)."""
    return (r.get("ini_match") == "EXACT" and not r.get("scan_mode") and r.get("outcome", "PASS") == "PASS"
            and is_rdl_job(r.get("job")))


def _needs_rdl_patch(entry: dict) -> bool:
    """'RDL 영역 INI 패치' 대상 — RDL Job 인데 INI 를 찾은(EXACT) PASS 행에 멀티/단일 판정이 없는 Report(업데이트 전에 읽은 것). 밀려난 옛 판은 아니다."""
    if entry.get("superseded_by") or entry.get("rdl_checked"):
        return False                                  # 이미 패치를 해 봤는데 INI 가 바뀌어 판정 못 한 Report 는 다시 대상이 아니다(다시 읽으면 플래그가 사라진다)
    return any(_rdl_unjudged(r) for r in entry.get("rows") or ())


def _rdl_wafer_dir(r: dict, scan_root: str, backups) -> Optional[str]:
    """캐시 행이 처음 INI 를 찾은 Wafer 폴더 — 행에 남은 코드로 되짚는다(백업 폴더 · 다른 Job 폴더 이름). 못 되짚으면 None."""
    codes = dict((c, args) for c, args in parse_issue_codes(r.get("issue_codes")))
    root = scan_root
    if ISSUE_FOUND_IN_BACKUP in codes:
        name = (codes[ISSUE_FOUND_IN_BACKUP] or [""])[0]
        root = next((p for p, _cut in backups or () if os.path.basename(p.rstrip(chr(92) + "/")) == name), None)
        if root is None:
            return None
    job = (codes.get(ISSUE_JOB_FOLDER_DIFFERS) or [r.get("job") or ""])[0]
    parts = [job, r.get("setup") or "", r.get("lot") or "", r.get("wafer_id") or ""]
    if not all(str(p).strip() for p in parts):
        return None                                   # 빈 칸은 경로에서 사라져 남의 폴더를 가리킨다(규칙 4)
    return os.path.join(root, *parts)


def _patch_rdl_modes(cfg, cache, devs, should_stop, log, progress, stats, dirty, tick=None) -> None:
    """'RDL 영역 INI 패치'(10/5) — 판정이 빠진 RDL 행(`_needs_rdl_patch`)마다 처음 읽은 그 Wafer 폴더의 WaferInfo.ini 와 RecipesInfo.ini 만 연다.
    Report 폴더 나열 · Report 읽기 · 다른 장비 · KLA 는 없다. WaferInfo 의 시작 시각이 행과 다르면(그 뒤 같은 Lot 이름으로 다시 검사해
    폴더가 새로 쓰였다) 판정하지 않는다 — 다른 검사의 레시피를 붙이지 않는다. 스레드는 읽기만, 행 고치기는 메인 스레드가 입력 순서로."""
    by_key = {str(d["key"]): d for d in devs if d.get("kind") != "kla"}
    tasks = []
    for key, e in cache["reports"].items():
        if not _needs_rdl_patch(e):
            continue
        d = by_key.get(key.split("|", 1)[0])
        if d is None:
            continue                                  # 이번 장비 목록·범위 밖 — 손대지 않는다
        scan_root = os.path.join(d["path"], str(d.get("scan_dir") or cfg["scan_dir"]))
        backups = _backup_roots(d, scan_root)
        for r in e.get("rows") or ():
            if _rdl_unjudged(r):
                w = _rdl_wafer_dir(r, scan_root, backups)
                if w:
                    tasks.append((e, r, w, d["name"]))
    devs_hit = sorted({t[3] for t in tasks})
    _say_unless_empty(log, len(tasks), f"RDL 영역 INI 패치: RDL 행 {len(tasks)}장 · 장비 {len(devs_hit)}대({', '.join(devs_hit) or '없음'}) — Report 는 다시 읽지 않습니다")
    memo, done, total = _IniMemo(), _Counter(), len(tasks)

    def one(t):
        _check(should_stop)
        _e, r, w, name = t
        kind, got = memo.get(os.path.join(w, "WaferInfo.ini"))
        out = None
        if kind == "ok" and (got.get("AutoCycleInfo", {}).get("WaferStartTime", "") == r.get("wafer_start_time")):
            rk, names = memo.recipes(os.path.join(w, "RecipesInfo.ini"))
            if rk == "ok" and names:
                out = ("|".join(names), rdl_mode_from(names, r.get("outcome", "PASS")))
            elif rk == "missing":
                out = (got.get("Recipe", {}).get("Name", "") or r.get("recipe", ""), rdl_mode_from(None, r.get("outcome", "PASS")))
        progress(done.bump(), total, i18n.KO.COLLECT_PHASE_RDL_FMT.format(device=name))
        return out
    n_ok = 0

    def patch(i, out) -> None:                       # 메인 스레드가 끝나는 대로 고친다 — 중지해도 확인한 것은 저장되고 다음엔 건너뛴다(10/11)
        nonlocal n_ok
        e, r, _w, _n = tasks[i]
        e["rdl_checked"] = True
        dirty.add(DIRTY_UPDATED)
        if out:
            r["recipe"], r["scan_mode"] = out
            n_ok += 1
    _run(cfg, tasks, one, should_stop, group=lambda t: nas_group(t[2]), on_result=patch, tick=tick)
    if tasks:
        dirty.add(DIRTY_UPDATED)
    stats.update({"rdl_rows": len(tasks), "rdl_patched": n_ok, "rdl_devices": len(devs_hit)})
    _say_unless_empty(log, len(tasks), f"RDL 영역 INI 패치: {n_ok}/{len(tasks)}장 판정 — 나머지는 폴더가 그 뒤 다시 쓰였거나 INI 를 읽지 못했습니다")


# ----------------------------------------------------------------------------- 예상 시간(10/11) · 파라미터 빈 구간
#: 이 PC 에서 아직 한 번도 안 돌린 작업의 대략값(초) — 실측이 쌓이면 쓰이지 않는다. 화면은 '대략' 이라고 적는다.
ETA_DEFAULT_FIXED_SEC = 60.0          # 장비 확인 + 목록
ETA_DEFAULT_PER_UNIT = {"read": 1.0, "rdl_patch": 0.3, "params_fill": 2.0, "sec_fill": 0.02, "slot_fill": 0.03, "kla_fill": 0.05}
PARAMS_FILL_CHUNK = 500              # 파라미터 빈 구간 채우기는 이만큼 읽을 때마다 캐시를 저장한다
ETA_KEEP = 5                          # 모드마다 최근 몇 번의 실측을 남길지
ETA_MIN_UNITS = 20                    # 개수당 시간은 이만큼 이상 처리한 실측으로만 잰다(PC-04: Report 2개짜리 평소 수집이 '개당 1초' 로 부풀렸다) — 그런 기록이 없을 때만 작은 것도 쓴다


def record_eta(cache: dict, mode: str, units: int, work_sec: float, fixed_sec: float) -> None:
    """이번 실행의 실측 [처리 개수, 읽기에 쓴 초, 고정(장비 확인 · 목록) 초] 를 캐시에 남긴다 — 다음 예상 시간의 근거. 개수가 0 이면 남기지 않는다."""
    if units <= 0 or work_sec <= 0:
        return
    hist = cache.setdefault("eta", {}).setdefault(mode, [])
    hist.append([int(units), round(float(work_sec), 1), round(float(fixed_sec), 1)])
    del hist[:-ETA_KEEP]


def _median(xs) -> float:
    xs = sorted(xs)
    n = len(xs)
    return 0.0 if not n else xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def estimate_sec(eta: dict, mode: str, units: int, kind: str = "read") -> Tuple[int, bool]:
    """예상 걸리는 시간 → (초, 대략 여부). 고정 시간 + 개수 × 개수당 시간(최근 실측의 일한 초 합 ÷ 개수 합 — 개수로 가중, PC-04).
    `kind` 가 read 인 모드(수집 계열)는 서로의 실측을 같이 쓴다 — Report 하나를 읽는 비용이 비슷하기 때문. 실측이 없으면 기본값이고 대략=True."""
    eta = eta if isinstance(eta, dict) else {}
    pool = ([x for k, v in eta.items() if k not in ("rdl_patch", "params_fill", "sec_fill", "slot_fill", "kla_fill") for x in v] if kind == "read" else list(eta.get(mode, [])))
    pool = [h for h in pool if isinstance(h, list) and len(h) == 3 and h[0] > 0]
    own = [h for h in eta.get(mode, []) if isinstance(h, list) and len(h) == 3]
    big = [h for h in pool if h[0] >= ETA_MIN_UNITS] or pool
    per = sum(h[1] for h in big) / sum(h[0] for h in big) if big else ETA_DEFAULT_PER_UNIT[kind]
    fixed = _median([h[2] for h in (own or pool)]) if (own or pool) else (0.0 if kind != "read" else ETA_DEFAULT_FIXED_SEC)
    return int(round(fixed + max(0, units) * per)), not pool


def estimate_run_sec(eta: dict, mode: str) -> Optional[int]:
    """개수를 미리 알 수 없는 수집(평소 · 빠진 날 · 기간)은 같은 모드의 지난 실행 전체 시간의 중앙값. 기록이 없으면 None."""
    hist = [h for h in (eta or {}).get(mode, []) if isinstance(h, list) and len(h) == 3]
    return int(round(_median([h[1] + h[2] for h in hist]))) if hist else None


def _params_targets(cache: dict) -> List[Tuple[str, dict]]:
    """파라미터 스냅숏이 없는 Report 중 INI 를 찾은(EXACT) Wafer 가 있는 것 — 읽을 곳을 되짚을 수 있는 것만. 캐시만 본다."""
    have = (cache.get("params") or {}).get("snaps") or {}
    return [(k, e) for k, e in (cache.get("reports") or {}).items()
            if k not in have and not e.get("superseded_by") and any(r.get("ini_match") == "EXACT" and not r.get("kind") for r in e.get("rows") or ())]


def _first_day(e: dict) -> str:
    ts = [parse_dt(r.get("batch_start") or r.get("wafer_start_time")) for r in e.get("rows") or ()]
    ts = [t for t in ts if t]
    return min(ts).strftime("%Y-%m-%d") if ts else ""


def fill_params(cfg: dict, log: Optional[LogFn] = None, progress: Optional[ProgressFn] = None,
                should_stop: Optional[Callable[[], bool]] = None) -> Dict[str, int]:
    """'파라미터 빈 구간 채우기'(10/11) — 캐시에 Report 는 있는데 파라미터 스냅숏이 없는 것마다, 처음 INI 를 찾은 Wafer 폴더 **안**만 정확 경로로 읽는다.
    Report 폴더 나열 · Report 읽기 · 재귀 검색 · 범위 밖 장비 · KLA 는 없다. 폴더가 사라졌으면 빈 스냅숏으로 남겨 다시 열지 않는다.
    스레드는 읽기만, 캐시에 넣는 일은 메인 스레드가 입력 순서로. 중간에 멈춰도 그때까지 읽은 것은 저장한다."""
    cache, devs, fixed = _fill_setup(cfg, log, should_stop)
    return _fill_params_into(cfg, cache, devs, fixed, log, progress or (lambda d, t, p: None), should_stop)


def _fill_setup(cfg: dict, log: Optional[LogFn], should_stop) -> Tuple[dict, List[dict], float]:
    """빈칸 채우기들의 공통 준비 — 설정 검사(fail closed) · 캐시 · 범위 게이트를 지난 장비 · 안정 키. → (캐시, 장비, 준비에 걸린 초)."""
    cfg = config_mod.check_or_raise(cfg)
    nas_guard.check_cfg(cfg)
    t0 = time.perf_counter()
    dirty = _Dirty()
    cache = _load_cache(cfg, log=log, dirty=dirty)
    devs = devices_mod.resolve_devices(cfg, log, should_stop=should_stop)
    _assign_device_keys(cache, devs, cfg, dirty, log)         # 장비마다 안정 키(d["key"]) — 캐시 대응표로 영속, 수집과 같다
    if dirty:
        _save_cache(cfg, cache)
    return cache, devs, time.perf_counter() - t0


def _cam_by_key(devs: List[dict]) -> Dict[str, dict]:
    return {str(d["key"]): d for d in devs if d.get("kind") != "kla"}


class _FillSaver:
    """빈칸 채우기의 캐시 저장 규칙(PC-05) — 평소 수집의 중간 저장과 같다: 바뀐 것이 있고 마지막 저장 뒤 `CHECKPOINT_MIN_SEC`(60초)
    또는 마지막 저장에 걸린 시간의 10배가 지났을 때만 중간에 저장한다(현장 캐시 저장 1번 33초 — 2,000장마다 저장하면 읽기보다 저장이 길었다).
    `defer`(fill_gaps 가 다섯 단계를 이어 돌 때)면 단계가 끝나도 저장하지 않고 fill_gaps 가 마지막에 한 번 — 멈추거나 오류면 바로 저장한다."""

    def __init__(self, cfg: dict, cache: dict, defer: bool = False):
        self.cfg, self.cache, self.defer = cfg, cache, defer
        self.pending = False
        self.at = time.monotonic()
        self.every = CHECKPOINT_MIN_SEC

    def mark(self) -> None:
        self.pending = True

    def save(self) -> None:
        t = time.monotonic()
        _save_cache(self.cfg, self.cache)
        took = time.monotonic() - t
        self.pending = False
        self.at = time.monotonic()
        self.every = max(CHECKPOINT_MIN_SEC, took * 10)

    def maybe(self) -> None:
        """읽는 도중(메인 스레드) — 간격이 지났을 때만."""
        if self.pending and time.monotonic() - self.at >= self.every:
            self.save()

    def end(self, stopped: bool = False) -> None:
        """단계 끝 — 미루는 중이 아니거나 멈췄으면 바로 저장."""
        if self.pending and (stopped or not self.defer):
            self.save()


def _fill_params_into(cfg: dict, cache: dict, devs: List[dict], fixed: float, log, progress, should_stop,
                      saver: Optional[_FillSaver] = None) -> Dict[str, int]:
    saver = saver or _FillSaver(cfg, cache)
    store = cache.setdefault("params", params_mod.empty_store())
    by_key = _cam_by_key(devs)
    tasks, no_dev = [], 0
    for key, e in _params_targets(cache):
        d = by_key.get(key.split("|", 1)[0])
        if d is None:
            no_dev += 1                                  # 이번 장비 목록 · 수집 범위 밖 — 손대지 않는다
            continue
        scan_root = os.path.join(d["path"], str(d.get("scan_dir") or cfg["scan_dir"]))
        backups = _backup_roots(d, scan_root)
        for r in e.get("rows") or ():
            if r.get("ini_match") == "EXACT" and not r.get("kind"):
                w = _rdl_wafer_dir(r, scan_root, backups)
                if w:
                    tasks.append((key, e, r, w, d["name"]))
                    break
    days = sorted(x for x in (_first_day(t[1]) for t in tasks) if x)
    _say_unless_empty(log, len(tasks), f"파라미터 빈 구간 채우기: 대상 Report {len(tasks)}개 · 장비 {len({t[4] for t in tasks})}대"
              + (f" · {days[0]} ~ {days[-1]}" if days else "") + " — Report 는 다시 읽지 않습니다")
    memo, done, total = _IniMemo(), _Counter(), len(tasks)

    def one(t):
        _check(should_stop)
        _key, _e, r, w, name = t
        # CORE-05: 슬롯 · RDL · 스캔 비율 채우기처럼 폴더가 그 뒤 다시 쓰였는지(WaferStartTime) 먼저 본다 — 다른 검사의 레시피를 옛 Report 에 붙이지 않는다
        kind, got = memo.get(os.path.join(w, "WaferInfo.ini"))
        if kind == "ok" and got.get("AutoCycleInfo", {}).get("WaferStartTime", "") != r.get("wafer_start_time"):
            files, err = {}, "time_mismatch"
        else:
            try:
                files = params_mod.snapshot(params_mod.read_wafer_files(w))
                err = ""
            except OSError as ex:
                files, err = {}, f"{type(ex).__name__}: {ex}"
        progress(done.bump(), total, i18n.KO.PARAMS_FILL_PHASE_FMT.format(device=name))
        return files, err

    st = {"targets": total, "added": 0, "empty": 0, "time_mismatch": 0, "no_device": no_dev, "stopped": 0}
    t1, n_done = time.perf_counter(), 0

    def apply(i, res) -> None:                       # 메인 스레드가 끝나는 대로(CORE-11) — 도중에 멈춰도 끝낸 것은 남는다(덩어리째 버리지 않는다)
        nonlocal n_done
        key, _e, r, _w, name = tasks[i]
        files, err = res
        bst = parse_dt(r.get("batch_start", ""))
        if params_mod.put(store, key, dev=name, job=r.get("job", ""), setup=r.get("setup", ""),
                          t=bst.strftime("%Y-%m-%d %H:%M") if bst else "", report=str(r.get("report") or ""), files=files):
            saver.mark()
        st["added" if files else "empty"] += 1
        if err == "time_mismatch":
            st["time_mismatch"] += 1
        n_done += 1

    try:
        _run(cfg, tasks, one, should_stop, group=lambda t: nas_group(t[3]), on_result=apply, tick=saver.maybe)   # 저장은 평소 수집과 같은 간격(PC-05)
    except CollectCancelled:
        st["stopped"] = 1
    if total and n_done >= total:
        record_eta(cache, "params_fill", n_done, time.perf_counter() - t1, fixed)
        saver.mark()
    saver.end(bool(st["stopped"]))
    _say_unless_empty(log, int(st.get("targets", 0)), "파라미터 빈 구간 채우기: " + " · ".join(f"{k}={v}" for k, v in st.items()))
    return st


# ----------------------------------------------------------------------------- 스캔 비율 빈칸(10/24)


def _needs_sec(r: dict) -> bool:
    return r.get("ini_match") == "EXACT" and not r.get("kind") and not str(r.get("scan_sec") or "").strip()


def _sec_targets(cache: dict) -> List[Tuple[str, dict]]:
    """스캔 비율(`scan_sec`)이 빈 Report — INI 를 찾은 장(EXACT)인데 값이 없고, 아직 채우기를 해 보지 않은 것(`sec_checked`). KLA 는 Report 가 없어 들지 않는다."""
    return [(k, e) for k, e in (cache.get("reports") or {}).items()
            if not e.get("superseded_by") and not e.get("sec_checked") and any(_needs_sec(r) for r in e.get("rows") or ())]


def _fill_scan_sec_into(cfg: dict, cache: dict, devs: List[dict], fixed: float, log, progress, should_stop,
                        saver: Optional[_FillSaver] = None) -> Dict[str, int]:
    """'옛 기간 빈칸 채우기' 의 스캔 비율 — 값이 빈 장마다 처음 INI 를 찾은 Wafer 폴더(행의 코드로 되짚음)에서 ScanLog.ini · RecipesInfo.ini
    (멀티면 둘째 레시피 ExtendedScanMetaData 하나)만 정확 경로로 연다. Report 나열 · 읽기 없음, 범위 밖 장비 · KLA 접근 0.
    ScanLog 의 시작이 그 장의 INI 시각 안에 있을 때만 값을 쓴다(`scan_seconds`) — 나중 검사로 폴더가 다시 쓰였으면 빈 채로 둔다(지어내지 않는다).
    해 본 Report 에는 `sec_checked` 를 남겨 다시 열지 않는다(Report 를 다시 읽으면 새 행이라 표시도 사라진다)."""
    by_key = _cam_by_key(devs)
    tasks, rep_left, no_dev, marked = [], {}, 0, False
    for key, e in _sec_targets(cache):
        d = by_key.get(key.split("|", 1)[0])
        if d is None:
            no_dev += 1
            continue
        scan_root = os.path.join(d["path"], str(d.get("scan_dir") or cfg["scan_dir"]))
        backups = _backup_roots(d, scan_root)
        mine = [(e, r, w, d["name"]) for r in e.get("rows") or () if _needs_sec(r)
                for w in [_rdl_wafer_dir(r, scan_root, backups)] if w]
        if mine:
            tasks.extend(mine)
            rep_left[id(e)] = len(mine)
        else:
            e["sec_checked"] = marked = True            # 되짚을 폴더가 없다 — 다음에도 마찬가지
    _say_unless_empty(log, len(tasks), f"스캔 비율 채우기: 대상 {len(tasks)}장 · Report {len(rep_left)}개 · 장비 {len({t[3] for t in tasks})}대 — Report 는 다시 읽지 않습니다")
    memo, done, total = _IniMemo(), _Counter(), len(tasks)

    def one(t):
        _check(should_stop)
        _e, r, w, name = t
        st_, en_ = parse_dt(r.get("wafer_start_time")), parse_dt(r.get("wafer_end_time"))
        lk, lv = memo.sub("scanlog", read_scan_log, os.path.join(w, "ScanLog.ini"))
        out = None
        if lk == "ok":
            rk, names = memo.recipes(os.path.join(w, "RecipesInfo.ini"))
            second = None
            if rk == "ok" and names and len(names) > 1:
                ek, ev = memo.sub("extmeta", read_ext_meta, os.path.join(w, f"ExtendedScanMetaData_{names[1]}.json"))
                second = ev if ek == "ok" else None
            out = scan_seconds(st_, en_, lv, second)
        progress(done.bump(), total, i18n.KO.GAPS_PHASE_SEC_FMT.format(device=name))
        return out

    st = {"targets": total, "filled": 0, "empty": 0, "no_device": no_dev, "stopped": 0}
    t1, n_done = time.perf_counter(), 0
    saver = saver or _FillSaver(cfg, cache)
    if marked:
        saver.mark()                                         # 되짚을 폴더가 없어 표시만 남긴 Report

    def apply(i, sec) -> None:                       # 메인 스레드가 끝나는 대로 — 도중에 멈춰도 끝낸 장은 남는다(덩어리째 버리지 않는다)
        nonlocal n_done
        e, r, _w, _n = tasks[i]
        if sec is not None:
            r["scan_sec"] = str(sec)
            st["filled"] += 1
        else:
            st["empty"] += 1
        rep_left[id(e)] -= 1
        if rep_left[id(e)] <= 0:
            e["sec_checked"] = True
        n_done += 1
        saver.mark()
    try:
        _run(cfg, tasks, one, should_stop, group=lambda t: nas_group(t[2]), on_result=apply, tick=saver.maybe)
    except CollectCancelled:
        st["stopped"] = 1
    if total and n_done >= total:
        record_eta(cache, "sec_fill", n_done, time.perf_counter() - t1, fixed)
    saver.end(bool(st["stopped"]))
    _say_unless_empty(log, total, "스캔 비율 채우기: " + " · ".join(f"{k}={v}" for k, v in st.items()))
    return st


# ----------------------------------------------------------------------------- 슬롯 번호 빈칸(10/25)
def _needs_slot(r: dict) -> bool:
    return r.get("ini_match") == "EXACT" and not r.get("kind") and not str(r.get("slot_no") or "").strip()


def _slot_targets(cache: dict) -> List[Tuple[str, dict]]:
    """슬롯 번호(`slot_no`)가 빈 Report — INI 를 찾은 장(EXACT)인데 값이 없고, 아직 채우기를 해 보지 않은 것(`slot_checked`). KLA 는 Report 가 없어 들지 않는다."""
    return [(k, e) for k, e in (cache.get("reports") or {}).items()
            if not e.get("superseded_by") and not e.get("slot_checked") and any(_needs_slot(r) for r in e.get("rows") or ())]



#: 12/16 D125(결정 21) — 슬롯 번호를 믿고 쓸 수 있는 INI 인가. 현택: "OCR기계가 한두글자 잘못읽을수도 있어" →
#: UseWaferID · UseLot 이 Report 와 **두 글자 넘게** 다를 때만 다른 Wafer 로 본다(대문자 · 영숫자만 비교, 6자 미만 짧은 ID 는 글자 그대로 같아야).
#: 시간 근거는 배치 안에 여유 없이 담긴 것(STRICT_IN_BATCH)이나 배치 시각이 없어 판단하지 않는 것(UNKNOWN_BATCH)만 —
#: 같은 INI 를 Report 여럿이 가리킬 때(9/18 샘플 413개 · 829행) ±여유로만 걸친 Report 에는 붙이지 않는다(D37 과 같은 기준).
SLOT_ID_TYPO_MAX = 2
SLOT_TIME_BASES = ("STRICT_IN_BATCH", "UNKNOWN_BATCH")


def _id_norm(v) -> str:
    return re.sub(r"[^0-9A-Z]", "", str(v or "").upper())


def _edit_distance(a: str, b: str, cap: int) -> int:
    """레벤슈타인 거리(cap+1 에서 멈춘다)."""
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        if min(cur) > cap:
            return cap + 1
        prev = cur
    return prev[-1]


def ids_close(ini_id, report_id) -> bool:
    """INI 쪽 ID 가 비었거나 Report 쪽과 같은 Wafer 로 볼 만큼 가까운가(OCR 한두 글자 오독 허용)."""
    a, b = _id_norm(ini_id), _id_norm(report_id)
    if not a or not b or a == b:
        return True
    if min(len(a), len(b)) < 6:
        return False
    return _edit_distance(a, b, SLOT_ID_TYPO_MAX) <= SLOT_ID_TYPO_MAX


def slot_usable(auto_cycle: dict, wafer_id, lot, basis) -> bool:
    """WaferInfo.ini `[AutoCycleInfo]` 의 ActiveSlot 을 이 행에 써도 되는가(D125 결정 21 ①②)."""
    return (basis in SLOT_TIME_BASES and ids_close(auto_cycle.get("UseWaferID"), wafer_id)
            and ids_close(auto_cycle.get("UseLot"), lot))


def _fill_slot_into(cfg: dict, cache: dict, devs: List[dict], fixed: float, log, progress, should_stop,
                    saver: Optional[_FillSaver] = None) -> Dict[str, int]:
    """'옛 기간 빈칸 채우기' 의 슬롯 번호 — 값이 빈 장마다 처음 INI 를 찾은 Wafer 폴더(행의 코드로 되짚음)의 `WaferInfo.ini` 한 장만 정확 경로로 읽어
    `[AutoCycleInfo] ActiveSlot` 을 쓴다. 그 INI 의 WaferStartTime 이 행의 시각과 다르면(폴더가 그 뒤 다시 쓰였다) 쓰지 않는다 — 다른 검사의 슬롯을 붙이지 않는다.
    Report 나열 · 읽기 없음, 범위 밖 장비 · KLA 접근 0. 해 본 Report 에는 `slot_checked` 를 남겨 다시 열지 않는다."""
    by_key = _cam_by_key(devs)
    tasks, rep_left, no_dev, marked = [], {}, 0, False
    for key, e in _slot_targets(cache):
        d = by_key.get(key.split("|", 1)[0])
        if d is None:
            no_dev += 1
            continue
        scan_root = os.path.join(d["path"], str(d.get("scan_dir") or cfg["scan_dir"]))
        backups = _backup_roots(d, scan_root)
        mine = [(e, r, w, d["name"]) for r in e.get("rows") or () if _needs_slot(r)
                for w in [_rdl_wafer_dir(r, scan_root, backups)] if w]
        if mine:
            tasks.extend(mine)
            rep_left[id(e)] = len(mine)
        else:
            e["slot_checked"] = marked = True
    _say_unless_empty(log, len(tasks), f"슬롯 번호 채우기: 대상 {len(tasks)}장 · Report {len(rep_left)}개 · 장비 {len({t[3] for t in tasks})}대 — Report 는 다시 읽지 않습니다")
    memo, done, total = _IniMemo(), _Counter(), len(tasks)

    def one(t):
        _check(should_stop)
        _e, r, w, name = t
        kind, got = memo.get(os.path.join(w, "WaferInfo.ini"))
        out, why = None, "ini_unreadable"                 # 비어 있는 사유 — 로그에 적는다(10/30: '0장' 이 고장처럼 보였다)
        if kind == "ok":
            a = got.get("AutoCycleInfo", {})
            slot = str(a.get("ActiveSlot", "")).strip()
            if not slot.isdigit():
                why = "no_active_slot"
            elif a.get("WaferStartTime", "") != r.get("wafer_start_time"):
                why = "time_mismatch"
            elif not slot_usable(a, r.get("wafer_id"), r.get("lot"), r.get("time_basis")):
                why = "id_or_batch"                       # D125(결정 21): 다른 Wafer 의 INI 거나 배치 밖으로 걸친 Report
            else:
                out, why = str(int(slot)), ""
        progress(done.bump(), total, i18n.KO.GAPS_PHASE_SLOT_FMT.format(device=name))
        return out, why

    st = {"targets": total, "filled": 0, "empty": 0, "no_device": no_dev, "stopped": 0}
    t1, n_done = time.perf_counter(), 0
    saver = saver or _FillSaver(cfg, cache)
    if marked:
        saver.mark()

    why_by: Dict[str, Dict[str, int]] = {}

    def apply(i, res) -> None:
        nonlocal n_done
        e, r, _w, _n = tasks[i]
        slot, why = res
        if slot is not None:
            r["slot_no"] = slot
            st["filled"] += 1
        else:
            st["empty"] += 1
            by = why_by.setdefault(why, {})
            by[_n] = by.get(_n, 0) + 1
        rep_left[id(e)] -= 1
        if rep_left[id(e)] <= 0:
            e["slot_checked"] = True
        n_done += 1
        saver.mark()
    try:
        _run(cfg, tasks, one, should_stop, group=lambda t: nas_group(t[2]), on_result=apply, tick=saver.maybe)
    except CollectCancelled:
        st["stopped"] = 1
    if total and n_done >= total:
        record_eta(cache, "slot_fill", n_done, time.perf_counter() - t1, fixed)
    saver.end(bool(st["stopped"]))
    _say_unless_empty(log, total, "슬롯 번호 채우기: " + " · ".join(f"{k}={v}" for k, v in st.items()))
    for why, label in (("no_active_slot", "INI 에 ActiveSlot 없음"), ("time_mismatch", "INI 시각이 행과 달라 쓰지 않음(폴더가 다시 쓰임)"),
                       ("id_or_batch", "INI 의 Wafer ID · Lot 이 Report 와 두 글자 넘게 다르거나 배치 밖으로 걸침"),
                       ("ini_unreadable", "INI 를 읽지 못함")):
        by = why_by.get(why)
        if by:
            top = sorted(by.items(), key=lambda kv: -kv[1])[:6]
            _say(log, f"  빈 사유 — {label}: {sum(by.values())}장 · 장비 {len(by)}대({', '.join(f'{n} {c}' for n, c in top)}{' …' if len(by) > 6 else ''})")
    return st


# ----------------------------------------------------------------------------- KLA Defect 이미지 개수 빈칸(11/4)
def _kla_img_targets(cache: dict) -> List[Tuple[str, str, str, dict]]:
    """`images`(Defect 이미지 개수) 키가 아직 없는 KLA 기록 — 11/4 전에 읽은 것. 해 본 것은 `images` 가 None 이어도 키가 있어 다시 열지 않는다."""
    out = []
    for k, e in (cache.get("kla") or {}).items():
        for lot, ws in (e.get("lots") or {}).items():
            for w, r in ws.items():
                if "images" not in r and r.get("file"):
                    out.append((k, lot, w, r))
    return out


def _fill_kla_images_into(cfg: dict, cache: dict, devs: List[dict], fixed: float, log, progress, should_stop,
                          saver: Optional[_FillSaver] = None) -> Dict[str, int]:
    """'옛 기간 빈칸 채우기' 의 KLA Defect 이미지 개수 — 기록이 가리키는 **결과 파일 한 장씩만** 정확 경로로 다시 읽어 IMAGECOUNT 합을 넣는다.
    날짜 폴더 · Lot 나열 없음, 범위 게이트를 지난 KLA 장비만. 못 읽으면(파일이 사라짐 등) 키를 넣지 않아 다음에 다시 시도한다."""
    by_key = {str(d["key"]): d for d in devs if d.get("kind") == "kla"}
    tasks = [(k, lot, w, r, by_key[k]) for k, lot, w, r in _kla_img_targets(cache) if k in by_key]
    total = len(tasks)
    _say_unless_empty(log, total, f"KLA Defect 이미지 개수 채우기: 대상 {total}장 — 결과 파일만 다시 읽습니다")

    def one(t):
        _check(should_stop)
        _k, lot, w, r, d = t
        path = os.path.join(str(d["path"]), str(r.get("dd") or ""), lot, w, str(r["file"]))
        try:
            rec = kla_mod.parse_result(nas_guard.read_bytes(path)[:kla_mod.MAX_READ].decode("utf-8", errors="replace"))
        except OSError as ex:
            return None, f"{type(ex).__name__}"
        return rec, ""

    st = {"targets": total, "filled": 0, "no_column": 0, "unreadable": 0, "stopped": 0}
    done, n_done, t1 = _Counter(), 0, time.perf_counter()
    saver = saver or _FillSaver(cfg, cache)

    def apply(i, res) -> None:
        nonlocal n_done
        _k, _lot, _w, r, _d = tasks[i]
        rec, why = res
        if rec is None:
            st["unreadable"] += 1
        else:
            r["images"] = rec.get("images")                 # IMAGECOUNT 열이 없으면 None — 키는 남겨 다시 열지 않는다(화면은 레코드 수)
            st["filled" if rec.get("images") is not None else "no_column"] += 1
        n_done += 1
        saver.mark()

    def wrapped(t):
        out = one(t)
        progress(done.bump(), total, i18n.KO.GAPS_PHASE_KLA_FMT.format(device=t[4]["name"]))
        return out
    try:
        _run(cfg, tasks, wrapped, should_stop, group=lambda t: nas_group(str(t[4]["path"])), on_result=apply, tick=saver.maybe)
    except CollectCancelled:
        st["stopped"] = 1
    if total and n_done >= total:
        record_eta(cache, "kla_fill", n_done, time.perf_counter() - t1, fixed)
    saver.end(bool(st["stopped"]))
    _say_unless_empty(log, total, "KLA Defect 이미지 개수 채우기: " + " · ".join(f"{k}={v}" for k, v in st.items()))
    return st


def fill_gaps(cfg: dict, log: Optional[LogFn] = None, progress: Optional[ProgressFn] = None,
              should_stop: Optional[Callable[[], bool]] = None) -> Dict[str, object]:
    """'옛 기간 빈칸 채우기'(10/24) — 수집기가 나중에 모으기 시작한 값이 옛 Report 에 비어 있는 곳을 한 번에 채운다:
    ① RDL 멀티/단일 판정(`_patch_rdl_modes`) ② 슬롯 번호(`_fill_slot_into`, 10/25) ③ KLA Defect 이미지 개수(`_fill_kla_images_into`, 11/4) ④ 스캔 비율(`_fill_scan_sec_into`) ⑤ 파라미터(`_fill_params_into`).
    모두 캐시 행이 가리키는 Wafer 폴더 **안**만 정확 경로로 읽는다(규칙 4 · Report 나열 · 읽기 없음 · 범위 밖 장비 0). 중지하면 그때까지 읽은 것을 저장하고
    다시 누르면 남은 것부터 한다. 결과 HTML 은 부르는 쪽이 `html_from_cache` 로 만든다."""
    progress = progress or (lambda d, t, p: None)
    cache, devs, fixed = _fill_setup(cfg, log, should_stop)
    out: Dict[str, object] = {"stopped": 0}
    stats: Dict[str, int] = {}
    dirty = _Dirty()
    saver = _FillSaver(cfg, cache, defer=True)         # PC-05: 다섯 단계를 마친 뒤 한 번 저장(중간은 평소 수집과 같은 간격, 멈추거나 오류면 바로)
    try:
        try:
            _patch_rdl_modes(cfg, cache, devs, should_stop, log, progress, stats, dirty, tick=lambda: (saver.mark() if dirty else None, saver.maybe()))
        except CollectCancelled:
            out["stopped"] = 1
        if dirty:
            saver.mark()
        out["rdl"] = {"targets": int(stats.get("rdl_rows", 0)), "filled": int(stats.get("rdl_patched", 0))}
        steps = [("slot", _fill_slot_into), ("kla", _fill_kla_images_into), ("sec", _fill_scan_sec_into)]
        if bool(cfg.get("collect_params", True)):
            steps.append(("params", _fill_params_into))
        for name, fn in ([] if out["stopped"] else steps):
            out[name] = fn(cfg, cache, devs, fixed, log, progress, should_stop, saver)
            if out[name].get("stopped"):
                out["stopped"] = 1
                break
    finally:
        saver.end(stopped=True)                        # 남은 것을 저장 — 끝까지 갔든 멈췄든 오류든
    return out




# ----------------------------------------------------------------------------- 평소 수집 끝의 빈칸 채우기(11/25)
#: 새로 읽은 Report 는 이 값들을 이미 읽어 보았다 — 빈칸 채우기가 다시 열지 않게 표시한다(못 채운 것은 Wafer 폴더에 정말 없는 값: 옛 장비의 ActiveSlot 등).
FRESH_CHECKED = ("slot_checked", "sec_checked", "rdl_checked")


def _row_time(r: dict) -> float:
    t = parse_dt(r.get("wafer_start_time") or r.get("batch_start"))
    return t.timestamp() if t else 0.0


def fill_gaps_budget_into(cfg: dict, cache: dict, devs: List[dict], budget_sec: float, log, progress, should_stop,
                          dirty: Optional["_Dirty"] = None) -> Dict[str, int]:
    """'옛 기간 빈칸 채우기' 를 **평소 수집 끝에 조금씩**(11/25 현택: "평소 수집 때 왜 자동으로 안 되나") — 메모리의 캐시에 바로 넣고 저장은 부르는 쪽(수집 끝의 한 번).
    읽는 곳은 `fill_gaps` 와 같다: 캐시 행이 가리키는 Wafer 폴더 **안**의 정확 경로(WaferInfo · ScanLog · RecipesInfo · 둘째 레시피 메타 · 파라미터 파일)와
    KLA 기록이 가리키는 결과 파일 한 장(규칙 4 — Report 나열 · 읽기 · 재귀 없음). 범위 게이트를 지난 장비(`devs`)만, 같은 시각 확인(폴더가 그 뒤 다시 쓰였으면 쓰지 않음).
    순서는 **최근 Wafer 부터**(화면에서 자주 보는 기간이 먼저 찬다), 시간이 다 되면 그 자리에서 멈추고 다음 수집이 이어 간다(해 본 Report 만 `*_checked`).
    사용자가 중지하면 `CollectCancelled` 를 그대로 던진다(수집의 중지와 같다 — 넣은 값은 수집의 중지 저장이 담는다).
    스레드는 읽기만, 행 고치기는 메인 스레드가 끝나는 대로. → 통계 {targets, done, slot, sec, rdl, params, kla, left, timed_out}."""
    st = {"targets": 0, "done": 0, "slot": 0, "sec": 0, "rdl": 0, "params": 0, "kla": 0, "left": 0, "timed_out": 0}
    budget = float(budget_sec or 0)
    if budget <= 0:
        return st
    dirty = dirty if dirty is not None else _Dirty()
    cam = _cam_by_key(devs)
    kla_by = {str(d["key"]): d for d in devs if d.get("kind") == "kla"}
    want_params = bool(cfg.get("collect_params", True))
    have_params = (cache.get("params") or {}).get("snaps") or {}
    tasks: list = []                     # (시각, 종류, …) — 종류 w: Wafer 폴더 하나(필요한 값 묶음) · p: 파라미터(Report 마다) · k: KLA 결과 파일
    left: Dict[Tuple[int, str], int] = {}  # (Report, 표시) → 아직 안 끝난 장 수 — 0 이 되면 그 Report 에 표시
    for key, e in (cache.get("reports") or {}).items():
        if e.get("superseded_by"):
            continue
        rows = [r for r in e.get("rows") or () if r.get("ini_match") == "EXACT" and not r.get("kind")]
        need_slot = not e.get("slot_checked") and any(_needs_slot(r) for r in rows)
        need_sec = not e.get("sec_checked") and any(_needs_sec(r) for r in rows)
        need_rdl = _needs_rdl_patch(e)
        need_p = want_params and key not in have_params and bool(rows)
        if not (need_slot or need_sec or need_rdl or need_p):
            continue
        d = cam.get(key.split("|", 1)[0])
        if d is None:
            continue                                     # 이번 장비 목록 · 수집 범위 밖 — 손대지 않는다
        scan_root = os.path.join(d["path"], str(d.get("scan_dir") or cfg["scan_dir"]))
        backups = _backup_roots(d, scan_root)
        counts = {"slot_checked": 0, "sec_checked": 0, "rdl_checked": 0}
        p_done = False
        for r in rows:
            w = _rdl_wafer_dir(r, scan_root, backups)
            if not w:
                continue
            needs = tuple(k for k, on in (("slot", need_slot and _needs_slot(r)), ("sec", need_sec and _needs_sec(r)),
                                          ("rdl", need_rdl and _rdl_unjudged(r))) if on)
            if needs:
                tasks.append((_row_time(r), "w", e, r, w, needs, d["name"]))
                for n in needs:
                    counts[n + "_checked"] += 1
            if need_p and not p_done:
                tasks.append((_row_time(r), "p", e, r, w, key, d["name"]))
                p_done = True
        for flag, on in (("slot_checked", need_slot), ("sec_checked", need_sec), ("rdl_checked", need_rdl)):
            if on and not counts[flag]:
                e[flag] = True                           # 되짚을 폴더가 없다 — 다음에도 마찬가지(fill_gaps 와 같다)
                dirty.add(DIRTY_UPDATED)
            elif counts[flag]:
                left[(id(e), flag)] = counts[flag]
    for k, lot, w, r in _kla_img_targets(cache):
        d = kla_by.get(k)
        if d is not None:
            try:
                tk = dt.datetime.fromisoformat(str(r.get("t") or "")).timestamp()
            except ValueError:
                tk = 0.0
            tasks.append((tk, "k", k, lot, w, r, d))
    if not tasks:
        return st
    tasks.sort(key=lambda t: -t[0])                    # 최근 것부터(같은 NAS 안에서는 이 순서로 꺼낸다 — `_run`)
    st["targets"] = len(tasks)
    deadline = time.monotonic() + budget
    _say(log, f"빈칸 채우기(최대 {int(budget)}초): 남은 일 {len(tasks):,}개 — 최근 것부터 채웁니다")
    memo, done = _IniMemo(), _Counter()
    phase = i18n.KO.GAPS_AUTO_PHASE_FMT.format(sec=int(budget))

    def path_of(t) -> str:
        return str(t[6]["path"]) if t[1] == "k" else t[4]

    def one(t):
        _check(should_stop)
        kind = t[1]
        out: dict = {}
        if kind == "w":
            _tt, _k, _e, r, w, needs, _n = t
            if "slot" in needs or "rdl" in needs:
                ok, got = memo.get(os.path.join(w, "WaferInfo.ini"))
                same = ok == "ok" and got.get("AutoCycleInfo", {}).get("WaferStartTime", "") == r.get("wafer_start_time")
                if "slot" in needs and same:
                    slot = str(got.get("AutoCycleInfo", {}).get("ActiveSlot", "")).strip()
                    if slot.isdigit() and slot_usable(got.get("AutoCycleInfo", {}), r.get("wafer_id"), r.get("lot"), r.get("time_basis")):
                        out["slot"] = str(int(slot))
                if "rdl" in needs and same:
                    rk, names = memo.recipes(os.path.join(w, "RecipesInfo.ini"))
                    if rk == "ok" and names:
                        out["rdl"] = ("|".join(names), rdl_mode_from(names, r.get("outcome", "PASS")))
                    elif rk == "missing":
                        out["rdl"] = (got.get("Recipe", {}).get("Name", "") or r.get("recipe", ""), rdl_mode_from(None, r.get("outcome", "PASS")))
            if "sec" in needs:
                lk, lv = memo.sub("scanlog", read_scan_log, os.path.join(w, "ScanLog.ini"))
                if lk == "ok":
                    rk, names = memo.recipes(os.path.join(w, "RecipesInfo.ini"))
                    second = None
                    if rk == "ok" and names and len(names) > 1:
                        ek, ev = memo.sub("extmeta", read_ext_meta, os.path.join(w, f"ExtendedScanMetaData_{names[1]}.json"))
                        second = ev if ek == "ok" else None
                    out["sec"] = scan_seconds(parse_dt(r.get("wafer_start_time")), parse_dt(r.get("wafer_end_time")), lv, second)
        elif kind == "p":
            _tt, _k, _e, r, w, _key, _n = t
            ok, got = memo.get(os.path.join(w, "WaferInfo.ini"))
            if ok == "ok" and got.get("AutoCycleInfo", {}).get("WaferStartTime", "") == r.get("wafer_start_time"):
                try:
                    out["files"] = params_mod.snapshot(params_mod.read_wafer_files(w))
                except OSError:
                    out["files"] = {}
            else:
                out["files"] = {}                        # 폴더가 그 뒤 다시 쓰였다(또는 없다) — 빈 스냅숏으로 남겨 다시 열지 않는다(CORE-05 와 같은 규칙)
        else:
            _tt, _k, _kk, lot, w, r, d = t
            try:
                out["rec"] = kla_mod.parse_result(nas_guard.read_bytes(os.path.join(str(d["path"]), str(r.get("dd") or ""), lot, w, str(r["file"])))
                                                  [:kla_mod.MAX_READ].decode("utf-8", errors="replace"))
            except OSError:
                out["rec"] = None                        # 못 읽으면 키를 넣지 않아 다음에 다시
        progress(done.bump(), len(tasks), phase)
        return out

    def apply(i, out) -> None:
        t = tasks[i]
        kind = t[1]
        st["done"] += 1
        if kind == "w":
            _tt, _k, e, r, _w, needs, _n = t
            if out.get("slot"):
                r["slot_no"] = out["slot"]
                st["slot"] += 1
            if out.get("sec") is not None:
                r["scan_sec"] = str(out["sec"])
                st["sec"] += 1
            if out.get("rdl"):
                r["recipe"], r["scan_mode"] = out["rdl"]
                st["rdl"] += 1
            for n in needs:
                k2 = (id(e), n + "_checked")
                left[k2] -= 1
                if left[k2] <= 0:
                    e[n + "_checked"] = True
            dirty.add(DIRTY_UPDATED)
        elif kind == "p":
            _tt, _k, _e, r, _w, key, name = t
            bst = parse_dt(r.get("batch_start", ""))
            if params_mod.put(cache.setdefault("params", params_mod.empty_store()), key, dev=name, job=r.get("job", ""), setup=r.get("setup", ""),
                              t=bst.strftime("%Y-%m-%d %H:%M") if bst else "", report=str(r.get("report") or ""), files=out.get("files") or {}):
                dirty.add(DIRTY_PARAMS)
            st["params"] += 1 if out.get("files") else 0
        else:
            rec, r = out.get("rec"), t[5]
            if rec is not None:
                r["images"] = rec.get("images")
                st["kla"] += 1 if rec.get("images") is not None else 0
                dirty.add(DIRTY_KLA)

    def stop_now() -> bool:
        return bool(should_stop and should_stop()) or time.monotonic() >= deadline
    try:
        _run(cfg, tasks, one, stop_now, group=lambda t: nas_group(path_of(t)), on_result=apply)
    except CollectCancelled:
        if should_stop and should_stop():
            raise                                        # 사용자가 멈췄다 — 수집의 중지와 같이(넣은 값은 수집의 중지 저장이 담는다)
        st["timed_out"] = 1
    st["left"] = st["targets"] - st["done"]
    _say(log, f"빈칸 채우기: {st['done']:,}/{st['targets']:,}개 — 슬롯 번호 {st['slot']:,}장 · 스캔 비율 {st['sec']:,}장 · RDL 판정 {st['rdl']:,}장"
              f" · 파라미터 {st['params']:,}개 · KLA 이미지 개수 {st['kla']:,}장"
              + (f" · 시간이 다 되어 {st['left']:,}개는 다음 수집에서 이어서" if st["left"] else ""))
    return st


def read_recipes_info(path) -> List[str]:
    """Wafer 폴더의 `RecipesInfo.ini`(10/5 사용자 확인) → `[Recipe-1]`·`[Recipe-2]`… 의 `Name` 을 번호 순으로.
    **멀티 스캔**에서만 생긴다(`Name=x20` · `Name=x5` · `[Recipes] Count=2`). 단일 스캔은 이 파일이 없고 WaferInfo.ini 의 `[Recipe] Name` 만 있다."""
    names: Dict[int, str] = {}
    sec = None
    for line in nas_guard.read_text(path).splitlines():
        line = line.strip()
        if not line or line[0] in ";#":
            continue
        if line[0] == "[" and line.endswith("]"):
            m = re.fullmatch(r"recipe-(\d+)", line[1:-1].strip(), re.I)
            sec = int(m.group(1)) if m else None
            continue
        if sec is not None and "=" in line:
            k, v = line.split("=", 1)
            if k.strip().lower() == "name" and v.strip():
                names[sec] = v.strip()
    return [names[k] for k in sorted(names)]


#: 두 번째 레시피 구간 끝의 마무리(결과 저장 · 언로드 준비) — 30일 로그에서 장 끝 바로 앞 약 20초는 촬영이 아니었다(10/10 분석).
SCAN_TAIL_SEC = 20
_MDY_RE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})\s+(\d{1,2}):(\d{1,2}):(\d{1,2})\s*([AaPp][Mm])?")


def parse_mdy(text) -> Optional[dt.datetime]:
    """ScanLog `StartScan`(`10/10/2026 0:53:58 AM` — 0시에도 AM 이 붙는다) · ExtendedScanMetaData `DateTime`(`M/d/yyyy h:m:s tt`) → datetime."""
    m = _MDY_RE.search(str(text or ""))
    if not m:
        return None
    mo, d, y, h, mi, sec, ap = m.groups()
    h = int(h)
    if ap:
        h = h % 12 + (12 if ap.upper() == "PM" else 0)
    try:
        return dt.datetime(int(y), int(mo), int(d), h, int(mi), int(sec))
    except ValueError:
        return None


def read_scan_log(path) -> dict:
    """Wafer 폴더의 `ScanLog.ini` → {"dur": 초(float), "start": datetime 또는 None} — `[General]` 의 Duration(ms) · StartScan 만(읽기 전용)."""
    sec, out = None, {}
    for line in nas_guard.read_text(path).splitlines():
        line = line.strip()
        if line[:1] == "[" and line.endswith("]"):
            if sec == "general":
                break
            sec = line[1:-1].strip().lower()
            continue
        if sec == "general" and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip().lower()] = v.strip()
    try:
        dur = float(out.get("duration", "")) / 1000.0
    except ValueError:
        dur = None
    return {"dur": dur, "start": parse_mdy(out.get("startscan"))}


def read_ext_meta(path) -> Optional[dt.datetime]:
    """`ExtendedScanMetaData_<레시피>.json` → 그 레시피 스캔 시작(`RecipeSignatureObj.CreationDateTime.DateTime`)."""
    import json as _json
    try:
        obj = _json.loads(nas_guard.read_text(path))
        return parse_mdy(obj["RecipeSignatureObj"]["CreationDateTime"]["DateTime"])
    except (ValueError, KeyError, TypeError):
        return None


def scan_seconds(st, en, log: Optional[dict], second: Optional[dt.datetime]) -> Optional[int]:
    """실제 촬영 초 = Duration + 두 번째 레시피 구간(첫 레시피와 겹친 만큼 · 마무리 SCAN_TAIL_SEC 제외), 장 시간 상한.
    근거가 맞지 않으면(ScanLog 시작이 장 밖 · Duration 없음) None — 지어내지 않는다."""
    if not (log and st and en and en > st) or log.get("dur") is None or log["dur"] < 0:
        return None
    s0, dur = log.get("start"), log["dur"]
    if s0 is None or not (st - dt.timedelta(seconds=60) <= s0 <= en):
        return None
    total = dur
    if second is not None and st <= second <= en:
        a = max(second, s0 + dt.timedelta(seconds=dur))
        total += max(0.0, (en - a).total_seconds() - SCAN_TAIL_SEC)
    return int(round(min(total, (en - st).total_seconds())))


class _IniMemo:
    """수집 한 번 안에서 같은 WaferInfo.ini 를 **한 번만** 연다.

    같은 Wafer 가 여러 Report 에 나오면(재검사) INI 경로가 같다 — 실장비 3일치에서 후보 13,920건 중 1,090건이
    같은 경로의 반복이었다. 결과(읽은 필드 / 없음 / 읽기 오류)를 경로별로 기억하고, 같은 경로를 동시에
    요청한 스레드는 먼저 연 쪽을 기다린다. 실행마다 새로 만든다 — INI 는 다음 검사에서 덮어써지므로
    실행을 넘어 기억하면 안 된다. 읽기 전용이다."""

    MISSING = (FileNotFoundError, NotADirectoryError, IsADirectoryError)

    def __init__(self, reader=None) -> None:
        self._reader = reader or read_ini
        self._lock = threading.Lock()
        self._done: Dict[str, tuple] = {}
        self._busy: Dict[str, threading.Event] = {}
        self._flags: Dict[str, bool] = {}
        self.asked = 0
        self._recipes: Optional["_IniMemo"] = None
        self._settings: Optional["_IniMemo"] = None

    def get(self, path: str, reader=None) -> tuple:
        """→ ("ok", 필드 dict) · ("missing", None) · ("error", 예외). `reader` 는 이 경로를 처음 채울 때만 기본 읽기 대신 쓴다(이미 읽은 바이트 — PC-08)."""
        with self._lock:
            self.asked += 1
            hit = self._done.get(path)
            if hit is not None:
                return hit
            ev = self._busy.get(path)
            owner = ev is None
            if owner:
                ev = self._busy[path] = threading.Event()
        if not owner:
            ev.wait()
            with self._lock:
                return self._done[path]
        try:
            res = ("ok", (reader or self._reader)(path))
        except self.MISSING:
            res = ("missing", None)
        except Exception as e:  # noqa: BLE001
            res = ("error", e)
        with self._lock:
            self._done[path] = res
            self._busy.pop(path, None)
        ev.set()
        return res

    def recipes(self, path: str) -> tuple:
        """`RecipesInfo.ini` 를 같은 방식(경로별 한 번 · 읽기 전용)으로 — 통계는 WaferInfo 와 따로 센다."""
        with self._lock:
            if self._recipes is None:
                self._recipes = _IniMemo(read_recipes_info)
            m = self._recipes
        return m.get(path)

    def settings(self, path: str, data: Optional[bytes] = None) -> tuple:
        """`Recipe.ini` 의 Clean reference · AutoFocus 설정을 같은 방식(경로별 한 번 · 읽기 전용)으로.
        `data` = 파라미터 수집이 같은 폴더에서 방금 읽은 Recipe.ini 바이트 — 있으면 파일을 다시 열지 않고 그것을 파싱한다(PC-08)."""
        with self._lock:
            if self._settings is None:
                self._settings = _IniMemo(read_recipe_settings)
            m = self._settings
        if data is None:
            return m.get(path)
        return m.get(path, reader=lambda _p: parse_recipe_settings(nas_guard.decode_text(data)))

    def sub(self, name: str, reader, path: str) -> tuple:
        """다른 파일(ScanLog.ini · ExtendedScanMetaData_*.json)도 같은 방식으로 — 이름마다 따로 기억하고 통계도 따로."""
        with self._lock:
            subs = self.__dict__.setdefault("_subs", {})
            m = subs.get(name)
            if m is None:
                m = subs[name] = _IniMemo(reader)
        return m.get(path)

    def exists(self, path: str) -> bool:
        """파일 존재만(`MoveResultFlag`) — 같은 경로는 한 번만 stat 한다. 읽기 전용."""
        with self._lock:
            hit = self._flags.get(path)
        if hit is None:
            hit = os.path.isfile(path)
            with self._lock:
                self._flags[path] = hit
        return hit

    def stats(self) -> Dict[str, int]:
        with self._lock:
            kinds = [k for k, _ in self._done.values()]
            out = {"ini_asked": self.asked, "ini_unique": len(self._done),
                   "ini_missing": kinds.count("missing"), "ini_read_error": kinds.count("error")}
            m = self._recipes
        if m is not None:
            with m._lock:
                rk = [k for k, _ in m._done.values()]
            out.update({"recipes_info_unique": len(rk), "recipes_info_found": rk.count("ok")})
        with self._lock:
            ms = self._settings
        if ms is not None:
            with ms._lock:
                sk = [k for k, _ in ms._done.values()]
            out.update({"recipe_ini_unique": len(sk), "recipe_ini_found": sk.count("ok")})
        with self._lock:
            subs = dict(self.__dict__.get("_subs", {}))
        for name, sm in subs.items():
            with sm._lock:
                ks = [k for k, _ in sm._done.values()]
            out.update({f"{name}_unique": len(ks), f"{name}_found": ks.count("ok")})
        return out


def _is_placeholder(w: dict) -> bool:
    """INI 경로를 만들 수 없는 자리표시 행 — `LoadPort A` / `Slot 3`, Wafer ID 나 Lot 이 빈 행.

    ★ Lot 이 비면 `os.path.join` 에서 그 칸이 통째로 사라져 **Setup 폴더의 엉뚱한 INI** 를 가리킨다.
      (실물: AOI-18 은 Report 1,397개 중 절반 이상이 파일명 규칙 밖이라 Lot 을 못 읽는 경우가 있다.)"""
    lot, wid = str(w.get("lot") or ""), str(w.get("wafer_id") or "")
    return bool(_LOADPORT_RE.match(lot) or _SLOT_RE.match(wid) or not wid.strip() or not lot.strip())


_LOADPORT_RE = re.compile(r"^loadport", re.I)
_SLOT_RE = re.compile(r"^slot\s*\d+", re.I)


ScanRoots = List[Tuple[str, Optional[dt.date]]]   # (백업 폴더 경로, 경계 날짜 또는 None) — 우선순위 순


def ini_roots_for(batch_start: Optional[dt.datetime], scan_root: str, backups: Optional[ScanRoots]) -> List[str]:
    """이 배치의 INI 가 있을 폴더부터 — 현장은 어느 날짜 기준 **그 이전** Scanresult 를 통째로 백업 폴더로 옮기므로,
    배치 시작일이 경계보다 이른 첫 백업이 1순위다(확인 횟수는 지금과 같은 1번). 거기 없을 때만 나머지를 순서대로 본다.
    경계를 모르는 백업(`Scanresult - 5.9.3`)은 맨 뒤. 백업이 없으면 예전 그대로 `[scan_root]`."""
    backups = list(backups or [])
    if not backups:
        return [scan_root]
    first = scan_root
    if batch_start is not None:
        for root, cut in sorted((b for b in backups if b[1]), key=lambda b: (b[1], b[0])):
            if batch_start.date() < cut:
                first = root
                break
    rest = [scan_root] + [root for root, _ in backups]
    return [first] + [r for r in rest if r != first]


def rows_for_report(dev_name: str, rep: dict, scan_root: str, memo: Optional[_IniMemo] = None,
                    backups: Optional[ScanRoots] = None, params_out: Optional[dict] = None) -> List[dict]:
    """Report 한 장 → Wafer 행들(+ 통째로 실패한 배치면 배치 행 하나).

    `backups` 가 있으면 INI 를 `ini_roots_for` 순서로 찾는다(정확 경로만, 재귀 없음). 백업에서 찾은 행은 `data_issue` 에 폴더 이름을 남긴다.
    어느 폴더에도 INI 가 없는데 1순위 폴더의 Wafer 자리에 `MoveResultFlag` 만 있으면 `MOVED_ONLY`(이동만 되고 스캔 안 함) — NOT_FOUND 와 섞지 않는다.

    ★ WaferInfo.ini 는 재검사 때 **같은 경로에 덮어써진다**(실물 확인: AOI-25 9/14 00NSP049XYG7).
      그래서 옛 시도의 Report 행에도 '나중 시도의 시각' 이 붙는다. 이를 그대로 쓰면 같은 시간이
      여러 번 계산된다. → INI 시각이 이 Report 의 `Batch Start~End` 밖이면 **이 시도의 것이 아니므로
      시간을 쓰지 않는다**(`ini_match="STALE"`). 값을 지어내지 않고, 시각을 모른다고 표시한다."""
    rows = []
    memo = memo if memo is not None else _IniMemo()
    s = rep["summary"]
    b_start, b_end = parse_dt(s.get("Batch Start", "")), parse_dt(s.get("Batch End", ""))
    rfields = {"wafers_scanned": s.get("Wafers Scanned", ""), "avg_scan_time": s.get("Avg. Scan Time", ""), "cr_every": "", "af_every": ""}
    want_settings = is_recipe_tab_job(rep.get("job", ""))
    lot_seen: Dict[str, bool] = {}                  # 이 Report 안에서 확인한 Lot 폴더 → 있음(PC-02)
    rdl = is_rdl_job(rep.get("job", ""))
    all_rcp = is_all_recipes_job(rep.get("job", ""))  # D125: TB500 PI · Kendall — 레시피 칸에 전부
    single_report = False                              # PC-01: RDL 이 아닌 Job 은 첫 EXACT 장에 RecipesInfo.ini 가 없으면 같은 Report 의 나머지 장도 단일(D78 한 Report = 한 방식) — 열지 않는다
    for w in rep["wafers"]:
        causes = norm_causes(w["status"])
        r = {"device": dev_name, "kind": "", "job": rep.get("job", ""), "setup": rep.get("setup", ""),
             "report": rep.get("name", ""), "lot": w["lot"], "wafer_id": w["wafer_id"], "status": w["status"],
             "norm_status": norm_status(w["status"]), "cause": cause_field(causes), "outcome": norm_outcome(w["status"]),
             "scan_type": scan_type(w["lot"]),
             "recipe": w["recipe"] or s.get("Recipe", ""), "scan_mode": "", "scan_sec": "", "slot_no": "",
             "faults": w.get("faults", ""), "scanned_dice": w.get("scanned_dice", ""), "yield": w.get("yield", ""),
             **rfields,
             "wafer_start_time": "", "wafer_end_time": "", "batch_start": s.get("Batch Start", ""),
             "batch_end": s.get("Batch End", ""), "ini_match": "", "time_basis": "MISSING", "slots": "", "data_issue": "",
             "issue_codes": ""}
        if _is_placeholder(w):
            r["ini_match"], r["issue_codes"] = "NO_WAFER_ID", issue_field([ISSUE_NO_WAFER_ID_ROW])
        elif not job_folder_variants(rep["equipment"]):
            # Job 을 끝내 못 읽은 옛 형식 — 빈 칸은 경로에서 사라져 남의 INI 를 가리키므로 경로를 만들지 않는다(규칙 4). 행은 남긴다.
            r["ini_match"], r["issue_codes"] = "NOT_FOUND", issue_field([ISSUE_JOB_UNKNOWN])
        elif not str(rep.get("process_code") or "").strip():
            # CORE-14: Setup 도 끝내 모르면 같은 이유로 경로를 만들지 않는다({Scanresult}/{Job}/{Lot}/… 는 남의 폴더다, 규칙 4).
            r["ini_match"], r["issue_codes"] = "NOT_FOUND", issue_field([ISSUE_SETUP_UNKNOWN])
        else:
            jobs_try = job_folder_variants(rep["equipment"])
            rels = [os.path.join(j, rep["process_code"], w["lot"], w["wafer_id"]) for j in jobs_try]
            roots = ini_roots_for(b_start, scan_root, backups)
            # 존재 확인(stat) 없이 바로 연다 — SMB 왕복이 행마다 2번에서 1번으로 준다. 없으면 open 이 알려 준다.
            # 루트(지금 폴더 · 백업) 바깥 순서, Job 폴더 이름 후보 안쪽 순서 — 원문 이름에서 찾으면 나머지는 열지 않는다.
            # PC-02: (루트, Job 후보)마다 처음 헛열기가 나면 그 Lot 폴더가 있는지 한 번 보고(정확 경로 isdir), 없으면 이 Report 의
            # 나머지 장은 그 후보를 열지 않는다(MoveResultFlag 도) — 찾는 순서 · 결과는 그대로, 헛여는 왕복만 준다.
            kind, got, found_in, found_job, rel_found = "missing", None, roots[0], jobs_try[0], rels[0]
            for root in roots:
                for j, rel in zip(jobs_try, rels):
                    lot_dir = os.path.join(root, j, rep["process_code"], w["lot"])
                    if lot_seen.get(lot_dir) is False:
                        continue
                    kind, got = memo.get(os.path.join(root, rel, "WaferInfo.ini"))
                    if kind != "missing":
                        found_in, found_job, rel_found = root, j, rel
                        break
                    if lot_dir not in lot_seen:
                        lot_seen[lot_dir] = os.path.isdir(lot_dir)
                if kind != "missing":
                    break
            if kind == "missing":
                if any(memo.exists(os.path.join(roots[0], rel, "MoveResultFlag")) for j, rel in zip(jobs_try, rels)
                       if lot_seen.get(os.path.join(roots[0], j, rep["process_code"], w["lot"])) is not False):
                    r["ini_match"], r["issue_codes"] = "MOVED_ONLY", issue_field([ISSUE_MOVED_ONLY])
                else:
                    r["ini_match"], r["issue_codes"] = "NOT_FOUND", issue_field([ISSUE_INI_NOT_FOUND] if len(roots) == 1
                                                                                else [(ISSUE_INI_NOT_FOUND_BACKUPS, len(roots) - 1)])
            elif kind == "error":
                r["ini_match"], r["issue_codes"] = "READ_ERROR", issue_field([(ISSUE_INI_READ_ERROR, f"{type(got).__name__}: {got}")])
            else:
                try:
                    a = got.get("AutoCycleInfo", {})
                    r["ini_match"] = "EXACT"
                    r["wafer_start_time"], r["wafer_end_time"] = a.get("WaferStartTime", ""), a.get("WaferEndTime", "")
                    iss: list = []
                    st, en = parse_dt(r["wafer_start_time"]), parse_dt(r["wafer_end_time"])
                    r["time_basis"] = time_basis(st, en, b_start, b_end)
                    if not (st and en and en >= st):
                        iss.append(ISSUE_TIME_MISSING_OR_REVERSED)
                    elif r["time_basis"] == "OUTSIDE_BATCH":
                        r["ini_match"] = "STALE"       # 덮어써진 INI — 이 시도가 아니라 다른 시도의 시각
                        r["wafer_start_time"] = r["wafer_end_time"] = ""
                        iss.append(ISSUE_INI_STALE)
                    if a.get("UseLot") and a["UseLot"] != w["lot"]:
                        iss.append(ISSUE_LOT_MISMATCH)
                    if a.get("UseWaferID") and a["UseWaferID"] != w["wafer_id"]:
                        iss.append(ISSUE_WAFER_ID_MISMATCH)
                    if found_in != scan_root:
                        iss.append((ISSUE_FOUND_IN_BACKUP, os.path.basename(found_in.rstrip(chr(92) + '/'))))
                    if found_job != rep["equipment"]:
                        iss.append((ISSUE_JOB_FOLDER_DIFFERS, found_job))
                    names = None
                    if (r["ini_match"] == "EXACT" and str(a.get("ActiveSlot", "")).strip().isdigit()
                            and slot_usable(a, w["wafer_id"], w["lot"], r["time_basis"])):   # D125(결정 21) ①②
                        r["slot_no"] = str(int(a["ActiveSlot"]))      # 카세트 슬롯 번호 — STALE 이면 다른 시도의 값일 수 있어 쓰지 않는다
                    if r["ini_match"] == "EXACT":
                        # 10/11(D86 Q4): 실제 촬영 초 — 모든 Job 의 EXACT 장. ScanLog.ini 하나 + (멀티면) 두 번째 레시피의 ExtendedScanMetaData 하나, 정확 경로만.
                        # PC-01: RecipesInfo.ini(멀티 스캔에만 있다)는 RDL 이면 늘(멀티/단일 판정), 아니면 ScanLog 가 있어 촬영 초를 잴 수 있는 장만 —
                        # 그리고 같은 Report 의 첫 장에 없었으면 나머지 장은 열지 않는다(대부분인 단일 스캔 장의 '없음' 왕복을 덜어 준다).
                        wdir = os.path.join(found_in, rel_found)
                        lk, lv = memo.sub("scanlog", read_scan_log, os.path.join(wdir, "ScanLog.ini"))
                        if rdl or ((lk == "ok" or all_rcp) and not single_report):
                            rk, names = memo.recipes(os.path.join(wdir, "RecipesInfo.ini"))
                            names = names if rk == "ok" else None
                            single_report = single_report or (rk == "missing" and not rdl)
                        second = None
                        if lk == "ok" and names and len(names) > 1:
                            ek, ev = memo.sub("extmeta", read_ext_meta, os.path.join(wdir, f"ExtendedScanMetaData_{names[1]}.json"))
                            second = ev if ek == "ok" else None
                        sec_ = scan_seconds(st, en, lv if lk == "ok" else None, second)
                        if sec_ is not None:
                            r["scan_sec"] = str(sec_)
                        if all_rcp and names and len(names) > 1:
                            r["recipe"] = "|".join(names)      # D125: 멀티 스캔이면 실제로 돈 레시피 전부
                    if r["ini_match"] == "EXACT" and rdl:
                        # 10/5: RecipesInfo.ini 는 RDL Job 만 본다(사용자 — 멀티/단일을 바꿔 돌리는 건 RDL 뿐, 다른 Job 은 파일 열기를 늘리지 않는다).
                        # 10/5: 멀티 스캔(x20+x5)은 Report 표의 Recipe 칸에 `x20` 만 찍힌다(실물 GVB·GVC·LGA·LHP 확인).
                        # 실제로 돈 레시피는 Wafer 폴더에 있다 — 멀티면 RecipesInfo.ini(이름 전부), 단일이면 WaferInfo.ini [Recipe] Name.
                        # 덮어써진 INI(STALE)는 다른 시도의 것이라 쓰지 않는다. 정확 경로 하나만 연다(규칙 4).
                        one = got.get("Recipe", {}).get("Name", "")
                        # 멀티면 WaferInfo 의 [Recipe] Name 은 스캔 진행 창에 떠 있던 이름일 뿐이다(사용자 10/5) — 쓰지 않는다.
                        if names:
                            r["recipe"] = "|".join(names)
                        elif one:
                            r["recipe"] = one
                        r["scan_mode"] = rdl_mode_from(names, r["outcome"])
                    recipe_raw = None                  # PC-08: 파라미터 수집이 이 폴더에서 읽은 Recipe.ini 바이트 — 설정이 다시 열지 않게
                    if r["ini_match"] == "EXACT" and params_out is not None and "files" not in params_out:
                        # D89: Report(= Lot 한 번)마다 INI 를 찾은 첫 Wafer 폴더의 레시피 파라미터 — 그 폴더 안만(맨 위 + 하위 폴더 한 단계).
                        t_p = time.perf_counter()
                        try:
                            raw_p = params_mod.read_wafer_files(os.path.join(found_in, rel_found))
                            recipe_raw = raw_p.get("Recipe.ini")
                            params_out["files"] = params_mod.snapshot(raw_p)
                            params_out["n"] = len(raw_p)                 # PC-09: 파라미터 몫을 [수집 상세] 에 — 읽은 파일 수 · 걸린 ms
                        except OSError as e:
                            params_out["files"], params_out["error"] = {}, f"{type(e).__name__}: {e}"
                        params_out["ms"] = int((time.perf_counter() - t_p) * 1000)
                    if r["ini_match"] == "EXACT" and want_settings:
                        # 10/11: Clean reference · AutoFocus 설정은 Report 마다 한 번 — INI 를 찾은 첫 Wafer 폴더의 Recipe.ini(정확 경로 하나).
                        want_settings = False
                        sk, sv = memo.settings(os.path.join(found_in, rel_found, "Recipe.ini"), recipe_raw)
                        if sk == "ok":
                            rfields["cr_every"], rfields["af_every"] = sv.get("cr_every", ""), sv.get("af_every", "")
                    r["issue_codes"] = issue_field(iss)
                except Exception as e:  # noqa: BLE001
                    r["ini_match"], r["issue_codes"] = "READ_ERROR", issue_field([(ISSUE_INI_READ_ERROR, f"{type(e).__name__}: {e}")])
        if not r["scan_mode"] and "|" in r["recipe"]:
            r["scan_mode"] = "MULTI"                   # INI 근거가 없어도 표에 레시피가 둘 이상 찍혔으면 멀티
        rows.append(r)
    for r in rows:                                    # Report 한 장의 값 — 설정은 첫 Wafer 에서 읽었으므로 앞 행에도 채운다
        r.update(rfields)
    return synthesize_rows(rows)


def time_basis(st, en, b_start, b_end) -> str:
    """시간 근거(D37) — template 의 `timeBasis` 와 같은 규칙.
    STRICT_IN_BATCH(여유 없이 안) · TOLERANCE_ONLY(±여유로만) · OUTSIDE_BATCH · MISSING · INVALID(역전) · UNKNOWN_BATCH(배치 시각 없음 — 판단하지 않고 그대로 쓴다)."""
    if not (st and en):
        return "MISSING"
    if en < st:
        return "INVALID"
    if not (b_start and b_end):
        return "UNKNOWN_BATCH"
    if b_start <= st and en <= b_end:
        return "STRICT_IN_BATCH"
    margin = dt.timedelta(seconds=BATCH_WINDOW_MARGIN_SEC)
    if (b_start - margin) <= st and en <= (b_end + margin):
        return "TOLERANCE_ONLY"
    return "OUTSIDE_BATCH"


def _is_error_row(r: dict) -> bool:
    """명시적 실패 행 — 원인 코드가 있거나, 결과가 중단(ABORTED·USER_ABORT)·FAILED 인 행. 건너뜀·PASS·취소·미확인은 아니다."""
    return bool(norm_causes(r.get("status"))) or norm_outcome(r.get("status")) in ("ABORTED", "USER_ABORT", "FAILED")


def _lead_error_row(errs: List[dict]) -> Tuple[dict, List[str]]:
    """대표 행과 원인 합집합 — **결정적으로** 고른다(입력 순서를 뒤집어도 같은 대표).

    대표 원인 = 서로 다른 근거 행이 가장 많은 원인, 같으면 규칙 순서(구체적 원인 우선). 원인 없는 행만 있으면 첫 행.
    대표 행 = 그 원인을 가진 행 중 자리표시가 아닌 것 우선, 그 다음 상태 원문 사전순 — 원문은 그대로 보존한다.
    ★ 첫 행을 그냥 쓰면 하위 행의 원인이 대표에 가려진다(E04: ABORTED 부모 아래 명시적 Error 13 Report)."""
    union: List[str] = []
    count: Dict[str, int] = {}
    for r in errs:
        for c in norm_causes(r.get("status")):
            if c not in union:
                union.append(c)
            count[c] = count.get(c, 0) + 1
    order = {c: i for i, c in enumerate(CAUSE_CODES)}
    union.sort(key=lambda c: order[c])
    if union:
        top = max(union, key=lambda c: (count[c], -order[c]))
        cand = [r for r in errs if top in norm_causes(r.get("status"))]
    else:
        cand = list(errs)
    real = [r for r in cand if r.get("ini_match") != "NO_WAFER_ID"]
    lead = min(real or cand, key=lambda r: str(r.get("status") or ""))
    return lead, union


def failed_batch_row(dev_name: str, rep: dict, rows: List[dict]) -> Optional[dict]:
    """통째로 실패한 시도를 **배치 한 건**으로 만든다.

    실물(AOI-25 9/14)에서 확인한 모습: 배치가 중단되면 Wafer 를 한 장도 스캔하지 못해 Scanresult 에
    흔적이 전혀 남지 않고, Report 에는 `LoadPort A / Slot n` 자리표시 행이 20~25줄 생긴다.
    그래서 ① 시간을 아는 유일한 근거는 Report 의 `Batch Start~End` 이고,
    ② 오류는 'Slot 행 24건' 이 아니라 '배치 중단 1건' 으로 세는 게 맞다(사용자 확정).
    정상적으로 일부라도 스캔한 배치는 만들지 않는다. 대표 행·원인 합집합은 `_lead_error_row` 가 결정적으로 고른다.
    `rep` 는 옛 호출 호환용(값은 행에서 읽는다) — 캐시 재구축(`synthesize_rows`)도 같은 규칙을 쓴다.
    ★ 호환 API: 저장소 안에는 호출부가 없다(C11, 9/20). 새 코드는 `synthesize_rows`/`_batch_from_rows` 를 쓴다."""
    return _batch_from_rows([r for r in rows if r.get("kind", "") == ""])


def _first(rows: List[dict], key: str) -> str:
    return next((str(r.get(key) or "") for r in rows if r.get(key)), "")


def _batch_from_rows(rows: List[dict]) -> Optional[dict]:
    if not rows:
        return None
    b_start, b_end = _first(rows, "batch_start"), _first(rows, "batch_end")
    st, en = parse_dt(b_start), parse_dt(b_end)
    if not (st and en and en >= st):
        return None
    if any(r.get("wafer_start_time") and r.get("wafer_end_time") for r in rows):
        return None                                   # 한 장이라도 이 배치 안에서 검사됐으면 실패가 아니다
    if any(norm_outcome(r.get("status")) == "PASS" for r in rows):
        return None                                   # 정상 통과한 Wafer 가 있으면 실패한 배치가 아니다
                                                      # (INI 가 지워져 시간만 없는 배치를 오류로 만들지 않는다)
    errs = [r for r in rows if _is_error_row(r)]
    if not errs:
        return None
    lead, union = _lead_error_row(errs)
    # ★ Lot 은 **덮어쓰기 전에** 고른다 — 아래 루프가 ini_match 를 전부 BATCH_FAILED 로 바꾸면
    #   'NO_WAFER_ID 가 아닌 행' 조건이 늘 참이 되어 `LoadPort A` 가 Lot 으로 올라온다(실물 30대 중 8건).
    lot = next((r["lot"] for r in rows if r.get("ini_match") not in ("NO_WAFER_ID", "BATCH_FAILED") and r.get("lot")
                and not _is_placeholder(r)), "")
    for r in rows:                                    # 이 배치의 행들은 배치 한 건으로 묶어 센다(사용자 확정)
        r["ini_match"] = "BATCH_FAILED"
    return {"device": _first(rows, "device"), "kind": "batch", "job": _first(rows, "job"), "setup": _first(rows, "setup"),
            "report": _first(rows, "report"), "lot": lot, "wafer_id": "",
            "status": lead["status"], "norm_status": norm_status(lead["status"]), "cause": cause_field(union),
            "outcome": norm_outcome(lead["status"]), "scan_type": scan_type(lot),
            "recipe": lead.get("recipe", ""), "faults": "", "scanned_dice": "", "yield": "", "wafer_start_time": b_start,
            "wafer_end_time": b_end, "batch_start": b_start,
            "batch_end": b_end, "ini_match": "BATCH", "time_basis": "BATCH_ONLY", "slots": "",
            "data_issue": "", "issue_codes": issue_field([(ISSUE_BATCH_NO_WAFER, len(rows), len(errs))]),
            **{c: _first(rows, c) for c in REPORT_COLS}}


def slot_error_row(rows: List[dict]) -> Optional[dict]:
    """일부만 성공한 배치의 **자리표시(LoadPort/Slot) 행 Error** 를 Report 당 한 건으로 만든다(사용자 확정 D38).

    통째로 실패한 배치가 아니어도 자리표시 행에 명시적 원인(ID 읽기 실패·반송 실패·정렬 오류 …)이 남는다 — 30일치에서 125 Report,
    예전에는 화면에서 아예 빠지거나(62) '건너뜀' 에 묻혔다(65). 행마다 세지 않고 Report 당 1건 + 영향 Slot 수(서로 다른 Lot/Wafer 자리표시 조합).
    정확 발생 시각은 없다 — 시간 미확인(0 기여), 시간 범위는 Batch Start~End(범위 추정). Batch 전체 시간을 Error 시간으로 복사하지 않는다.
    배치 행(kind=batch)이 있는 Report 에는 만들지 않는다(이중 계산 없음)."""
    src = [r for r in rows if r.get("kind", "") == ""]
    if any(r.get("kind") == "batch" for r in rows) or not src:
        return None
    ph = [r for r in src if r.get("ini_match") == "NO_WAFER_ID" and norm_causes(r.get("status"))]
    if not ph:
        return None
    lead, union = _lead_error_row(ph)
    slots = {(str(r.get("lot") or ""), str(r.get("wafer_id") or "")) for r in ph}
    lots = {str(r.get("lot") or "") for r in src if r.get("ini_match") != "NO_WAFER_ID" and r.get("lot") and not _is_placeholder(r)}
    jobs = {str(r.get("job") or "") for r in src}
    lot = next(iter(lots)) if len(lots) == 1 else ""
    codes: list = [(ISSUE_SLOT_ERROR, len(slots))]
    if len(lots) > 1:
        codes.append((ISSUE_MULTI_LOT, len(lots)))
    if len(jobs) > 1:
        codes.append((ISSUE_MULTI_JOB, len(jobs)))
    b_start, b_end = _first(src, "batch_start"), _first(src, "batch_end")
    return {"device": _first(src, "device"), "kind": "slot", "job": _first(src, "job") if len(jobs) == 1 else "", "setup": _first(src, "setup"),
            "report": _first(src, "report"), "lot": lot, "wafer_id": "",
            "status": lead["status"], "norm_status": norm_status(lead["status"]), "cause": cause_field(union),
            "outcome": norm_outcome(lead["status"]), "scan_type": scan_type(lot), "recipe": lead.get("recipe", ""),
            "faults": "", "scanned_dice": "", "yield": "",
            "wafer_start_time": "", "wafer_end_time": "", "batch_start": b_start, "batch_end": b_end,
            "ini_match": "BATCH_SLOT", "time_basis": "MISSING", "slots": str(len(slots)),
            "data_issue": "", "issue_codes": issue_field(codes),
            **{c: _first(src, c) for c in REPORT_COLS}}


def synthesize_rows(rows: List[dict]) -> List[dict]:
    """Report 한 장의 행에서 합성 행(batch · slot)을 **결정적으로 다시 만든다** — 새 수집·캐시 재분류·옛 payload 가 같은 규칙.

    slot 행은 지우고 다시 만든다(두 번 돌려도 수·내용이 같다). batch 행은 이미 있으면 그대로 두고 원인만 다시 합친다
    (자식 행의 ini_match 가 BATCH_FAILED 로 바뀌어 있어 되돌릴 원천이 없다), 없으면 지금 규칙으로 만든다."""
    src = [r for r in rows if r.get("kind", "") == ""]
    batch = next((r for r in rows if r.get("kind") == "batch"), None)
    if batch is None:
        batch = _batch_from_rows(src)
    else:
        errs = [x for x in src if _is_error_row(x)]
        batch["cause"] = cause_field(_lead_error_row(errs)[1] if errs else norm_causes(batch.get("status", "")))
    out = list(src)
    if batch:
        out.append(batch)
    slot = slot_error_row(out)
    if slot:
        out.append(slot)
    return out


# ----------------------------------------------------------------------------- cache
#: 캐시 파일 형식 번호 — 2 = Report 키가 `(안정 키|상대 경로)` 이고 `devices` 대응표가 있다(C03). 1(번호 없음) = 절대 경로 키.
CACHE_FORMAT = 2
#: 저장 이유(C04). `_Dirty` 에 쌓이고 `stats["cache_dirty"]` 로 나간다 — 비어 있으면 `_save_cache` 를 부르지 않는다.
DIRTY_CREATED, DIRTY_CORRUPT, DIRTY_FORMAT, DIRTY_PARSER = "created", "corrupt", "format", "parser"
DIRTY_CURSOR, DIRTY_IDENTITY, DIRTY_MAPPING = "cursor", "identity", "device_mapping"
DIRTY_REPORTS, DIRTY_UPDATED, DIRTY_FAILED, DIRTY_RETENTION, DIRTY_REBUILD = "reports", "reports_updated", "failed", "retention", "rebuild"
DIRTY_DEVICE_INFO = "device_info"
DIRTY_KLA = "kla"                                            # D73: KLA 기록(cache["kla"])이 바뀜
DIRTY_RESUME = "resume"                                      # 10/11: 중간에 멈춘 다시 읽기 · 재구축을 이어가기 위한 표시(cache["resume"])
RESUME_MAX_AGE_SEC = 86400.0                                 # 멈춘 지 이만큼 지나면 이어하지 않고 새로 시작한다(그사이 NAS 가 바뀌었을 수 있다)
RESUME_SUFFIX = ".rebuild"                                   # 전체 다시 만들기 중간 저장 파일 = <캐시 파일>.rebuild
CHECKPOINT_MIN_SEC = 60.0                                    # 읽는 동안 이 간격(저장이 느리면 저장 시간의 10배)마다 캐시를 저장해 둔다
DIRTY_PARAMS = "params"                                      # D89: 레시피 파라미터 스냅숏(cache["params"])이 바뀜
UNLIMITED_DAYS = 36500                                       # retention_days 0(기한 없음)일 때 rebuild 가 읽는 창
DIRTY_LISTING = "listing"      # 장비의 마지막 전체 나열 시각(`full_listed`) — 패턴 나열을 쓸 수 있는 PC(Windows)에서만 적는다
#: identity 기록의 충돌 목록 상한 — 요약이지 원장(ledger)이 아니다. 건수는 `n_conflicts` 에 전부 남는다.
_MAX_CONFLICTS = 200


class _Dirty:
    """캐시를 저장해야 하는 이유들(C04). 아무 이유도 없으면 순수 no-op — 저장을 생략해 파일의 mtime·바이트가 그대로다.

    rows 가 0건 늘어도 커서·재시도 상태·보관 정리·규칙/형식 이관·장비 대응표가 바뀌면 이유가 남아 저장한다."""

    def __init__(self) -> None:
        self.reasons: Dict[str, int] = {}

    def add(self, reason: str, n: int = 1) -> None:
        if n:
            self.reasons[reason] = self.reasons.get(reason, 0) + int(n)

    def __bool__(self) -> bool:
        return bool(self.reasons)

    def summary(self) -> str:
        return " · ".join(f"{k} {v}" for k, v in sorted(self.reasons.items())) or "없음"


def _empty_cache() -> dict:
    return {"reports": {}, "last_mtime": {}, "failed": {}, "devices": {}}


def _resume_sig(cfg: dict, rebuild: bool, refresh_days: int, rng) -> str:
    """이어하기가 같은 일인지 가르는 표식 — 다시 읽기 · 재구축만 쓴다(그 밖의 모드는 캐시에 읽은 것이 남는 것으로 이어진다)."""
    if rebuild:
        return f"rebuild|{cfg.get('retention_days')}"
    if rng is not None:
        return f"range|{rng[0]}|{rng[1]}"
    if refresh_days > 0:
        return f"refresh|{refresh_days}"
    return ""


def _load_resume(cfg: dict, sig: str) -> Optional[dict]:
    """멈춘 '전체 다시 만들기' 의 후보 캐시(`<캐시>.rebuild`)를 읽는다 — 같은 일(표식 · 파서 · 형식)일 때만, 아니면 None."""
    path = str(cfg["cache_file"]) + RESUME_SUFFIX
    try:
        data = read_cache_file(path)
    except (OSError, ValueError):
        return None
    rs = data.get("resume") if isinstance(data, dict) else None
    if not isinstance(rs, dict) or rs.get("sig") != sig or time.time() - float(rs.get("started") or 0) >= RESUME_MAX_AGE_SEC:
        return None
    if data.get("parser_version") != PARSER_VERSION or data.get("cache_format") != CACHE_FORMAT:
        return None
    if not all(isinstance(data.get(k), dict) for k in ("reports", "last_mtime", "failed")):
        return None
    data.setdefault("devices", {})
    return data


def cache_status(cache: dict) -> str:
    """`_load_cache` 가 돌려준 캐시가 어떤 상태였나 — ok · missing · corrupt."""
    return str(cache.get("_status") or CACHE_OK)


def _load_cache(cfg: dict, full: bool = False, log: Optional[LogFn] = None, rederive: bool = True,
                dirty: Optional[_Dirty] = None, on_rederive: Optional[Callable[[], None]] = None) -> dict:
    """캐시 JSON 을 읽는다. `rederive=True`(수집 경로)면 규칙 번호가 다를 때 행을 지금 규칙으로 다시 계산한다 —
    15만 행이면 몇 초가 걸리므로 **UI 스레드에서 부르는 계획 조회(`plan_run`)는 이것을 끄고** 수집 워커에서만 켠다.

    ★ C15: **strict UTF-8** 로 읽는다(NAS Report 용 관대한 디코딩과 다르다 — 손상 바이트가 U+FFFD 로 바뀌어 Lot·Job 문자열이
    조용히 오염되면 안 된다). 디코딩·JSON 이 깨졌으면 빈 캐시로 시작하되 `_status="corrupt"` 와 원본 경로를 남긴다 —
    `_save_cache` 가 그 원본을 `.bad-<시각>` 으로 옮겨 **보존한 뒤** 새 파일을 쓴다(조용한 덮어쓰기 없음).
    `full=True` 는 파일을 아예 읽지 않는다(전체 재구축은 `collect` 가 원 캐시를 따로 읽는다).
    `dirty` 를 주면 저장이 필요한 이유(없던 파일 · 손상 · 형식 보정 · 규칙 재계산)를 적는다(C04)."""
    dirty = dirty if dirty is not None else _Dirty()
    cache = _empty_cache()
    path = cfg.get("cache_file") or ""
    if full or not path or not os.path.isfile(path):
        cache["_status"] = CACHE_MISSING
        dirty.add(DIRTY_CREATED)
        return cache
    try:
        loaded = read_cache_file(path)
        if not isinstance(loaded, dict) or not isinstance(loaded.get("reports", {}), dict):
            raise ValueError("캐시 JSON 의 최상위가 객체가 아닙니다")
        cache.update(loaded)
        for k in ("reports", "last_mtime", "failed", "devices"):
            if not isinstance(cache.get(k), dict):
                cache[k] = {}
                dirty.add(DIRTY_FORMAT)
        cache.pop(_CORRUPT_KEY, None)
        cache["_status"] = CACHE_OK
    except OSError as e:                                         # 열 수 없음은 손상이 아니다(CORE-02) — 멈추고 원본은 그대로
        _LOG.warning("캐시 파일을 열 수 없음(수집 중단, 원본 그대로): %s — %s: %s", path, type(e).__name__, e)
        raise CacheUnreadable(i18n.KO.CACHE_UNREADABLE_FMT.format(path=path, error=f"{type(e).__name__}: {e}")) from e
    except (UnicodeDecodeError, ValueError) as e:      # json.JSONDecodeError 는 ValueError
        cache = _empty_cache()
        cache["_status"] = CACHE_CORRUPT
        cache[_CORRUPT_KEY] = {"path": path, "error": f"{type(e).__name__}: {e}"}
        dirty.add(DIRTY_CORRUPT)
        _say(log, f"★ 캐시 파일을 읽을 수 없습니다({type(e).__name__}: {e}) — 빈 캐시로 시작하되 "
                  f"원본은 '{os.path.basename(path)}.bad-<시각>' 으로 보존합니다(덮어쓰지 않음)")
    if rederive and cache.get("parser_version") != PARSER_VERSION:
        if on_rederive is not None:
            on_rederive()                                        # PH-05: 오래 걸리는 이유를 화면 단계 글자로
        n = _rederive_rows(cache)
        dirty.add(DIRTY_PARSER)                                  # 번호만 달라도 저장한다 — 다음 실행이 또 재계산하지 않게
        if n:
            _say(log, f"분류 규칙이 바뀌어 캐시 행 {n}개의 상태·검사 종류를 다시 계산했습니다(NAS 는 읽지 않음)")
    return cache


def _read_cache_text(path: str) -> str:
    """캐시 본문(strict UTF-8). OS 오류면 `CACHE_READ_RETRY_SEC` 뒤 한 번 더 — 그래도 안 되면 OSError 를 그대로 올린다.
    디코딩 오류(UnicodeDecodeError = ValueError)는 다시 열지 않는다(손상은 기다려도 그대로다)."""
    try:
        return nas_guard.read_text(path, errors="strict")
    except UnicodeDecodeError:
        raise
    except OSError:
        time.sleep(CACHE_READ_RETRY_SEC)
        return nas_guard.read_text(path, errors="strict")


def _rederive_rows(cache: dict) -> int:
    """캐시에 든 행의 `norm_status`·`cause`·`outcome`·`scan_type`·`time_basis` 를 지금 규칙으로 다시 계산하고 합성 행(batch·slot)을
    같은 규칙으로 다시 만든다(`synthesize_rows`). 원문(status·lot·시각)만 쓰므로 NAS 접근이 없다. 두 번 돌려도 결과가 같다.

    돌려주는 값은 값이 바뀐 행 수(합성 행 수 변화 포함). 캐시의 `parser_version` 을 지금 번호로 맞춘다."""
    changed = 0
    for entry in cache.get("reports", {}).values():
        rows = entry.get("rows") or []
        for r in rows:
            if r.get("kind") in SYNTHETIC_KINDS:
                continue
            new = {"norm_status": norm_status(r.get("status", "")), "cause": cause_field(norm_causes(r.get("status", ""))),
                   "outcome": norm_outcome(r.get("status", "")), "scan_type": scan_type(r.get("lot", "")),
                   "time_basis": time_basis(parse_dt(r.get("wafer_start_time")), parse_dt(r.get("wafer_end_time")),
                                            parse_dt(r.get("batch_start")), parse_dt(r.get("batch_end")))}
            if any(r.get(k) != v for k, v in new.items()):
                r.update(new)
                changed += 1
            if (r.get("scan_mode") == "SINGLE" and new["outcome"] != "PASS" and "|" not in str(r.get("recipe") or "")
                    and is_rdl_job(r.get("job"))):
                r["scan_mode"] = ""                      # 11/25(`rdl_mode_from`): PASS 가 아닌 RDL 장의 '단일' 은 근거가 아니었다 — 화면이 Report 로 채운다
                changed += 1
            if r.get("slot_no") and r.get("ini_match") == "EXACT" and new["time_basis"] not in SLOT_TIME_BASES:
                r["slot_no"] = ""                        # 12/16 D125(결정 21 ②): 같은 INI 를 가리킨 다른 Report 의 슬롯일 수 있다
                changed += 1
            r.setdefault("slots", "")
            for c in QUALITY_COLS:
                r.setdefault(c, "")
        before = json.dumps([r for r in rows if r.get("kind") in SYNTHETIC_KINDS], sort_keys=True, ensure_ascii=False)
        rebuilt = synthesize_rows(rows)
        after = json.dumps([r for r in rebuilt if r.get("kind") in SYNTHETIC_KINDS], sort_keys=True, ensure_ascii=False)
        if before != after:
            changed += 1
        entry["rows"] = rebuilt
    cache["parser_version"] = PARSER_VERSION
    return changed


def _needs_recovery(entry: dict) -> bool:
    """누락 복구 대상인가 — INI 를 못 찾았거나 읽다 실패한 행이 하나라도 있는 Report. 밀려난 옛 판(superseded)은 대상이 아니다."""
    if entry.get("superseded_by"):
        return False
    return any(r.get("ini_match") in RECOVERABLE_INI for r in entry.get("rows") or ())


def _migrate_cursors(cache: dict, devs: List[dict], log: Optional[LogFn] = None, dirty: Optional[_Dirty] = None) -> None:
    """옛 캐시의 '표시명' 커서를 '경로' 커서로 옮긴다(표시명이 바뀌어도 이력이 갈라지지 않게). 안정 키로는 `_assign_device_keys` 가 옮긴다.

    옮길 짝을 못 찾은 키는 건드리지 않는다 — 사용자 데이터는 지우지 않는다."""
    last = cache["last_mtime"]
    for d in devs:
        did = str(d["id"])
        if did in last or (d.get("key") and d["key"] in last):
            continue
        for alias in [d.get("name"), *(d.get("aliases") or [])]:
            key = str(alias or "")
            if key and key in last and not key.startswith(devices_mod.KEY_PREFIX):
                last[did] = last.pop(key)
                if dirty is not None:
                    dirty.add(DIRTY_CURSOR)
                _say(log, f"캐시 커서 이관: '{key}' → {d.get('name')} (경로 키)")
                break


# ── 안정 키 · Report 키(C03) ──────────────────────────────────────────────────
def _rel_key(rel: str) -> str:
    """Report 키의 상대 경로 부분 — 구분자는 `/`, 대소문자는 접는다(SMB 는 대소문자를 구분하지 않는다). 원문 경로는 항목의 `path` 에 남는다."""
    return str(rel or "").replace("\\", "/").strip("/").casefold()


def report_key(dev_key: str, rel: str) -> str:
    """Report 캐시 키 = `<장비 안정 키>|<Report 폴더 아래 상대 경로>`. 드라이브 문자·UNC·Report 폴더 이름(`Report`/`Reports`)과 무관하다."""
    return f"{dev_key}|{_rel_key(rel)}"


def _strip_long_prefix(p: str) -> str:
    if p.startswith("\\\\?\\"):
        p = p[4:]
        if p.upper().startswith("UNC\\"):
            p = "\\\\" + p[4:]
    return p


def _rel_under_device(path: str, dev_root: str) -> str:
    """옛 절대 경로 키를 상대 경로로 — 장비 경로 아래면 첫 조각(Report 폴더)을 뗀 나머지, 아니면 파일 이름만.
    문자열로만 판정한다(OS 무관 — Windows 에서 만든 캐시를 어디서 읽어도 같은 답)."""
    p = _strip_long_prefix(str(path or "")).replace("\\", "/")
    r = _strip_long_prefix(str(dev_root or "")).replace("\\", "/").rstrip("/")
    if r and p.casefold().startswith(r.casefold() + "/"):
        parts = [x for x in p[len(r) + 1:].split("/") if x]
        return _rel_key("/".join(parts[1:] if len(parts) > 1 else parts))
    return _rel_key(p.rsplit("/", 1)[-1])


def _is_stable_key(k: str) -> bool:
    return str(k).startswith(devices_mod.KEY_PREFIX)


def _fresh_key(name: str, fallback: str, taken) -> str:
    """표시명에서 만든 키가 이미 다른 장비의 것이면 `~2`, `~3` … 을 붙인다 — 이름이 같다고 합치지 않는다(C03)."""
    base = devices_mod.derive_key(name, fallback)
    key, n = base, 1
    while key in taken:
        n += 1
        key = f"{base}~{n}"
    return key


def _note_conflict(cache: dict, item: dict) -> None:
    """identity 기록에 충돌 한 건을 남긴다(같은 내용이 이미 있으면 그대로 — 두 번 돌려도 같다)."""
    rec = cache.setdefault("identity", {"format": CACHE_FORMAT, "migrated": {}, "conflicts": [], "n_conflicts": 0})
    rec.setdefault("conflicts", [])
    if item in rec["conflicts"]:
        return
    if len(rec["conflicts"]) < _MAX_CONFLICTS:
        rec["conflicts"].append(item)
    rec["n_conflicts"] = int(rec.get("n_conflicts") or 0) + 1


def _assign_device_keys(cache: dict, devs: List[dict], cfg: dict, dirty: _Dirty, log: Optional[LogFn] = None) -> None:
    """이번 실행의 장비마다 안정 키(`d["key"]`)를 붙인다 — 캐시의 `devices` 대응표 `{key: {name, ids, aliases}}` 를 경로 id 로 찾는다.

    찾는 열쇠는 경로 id 와 **검증·승인된** 경로 별칭(`devices.path_aliases`: OS 가 알려 준 UNC 동치 · cfg 의 승인 묶음)뿐이다.
    없으면 표시명에서 새 키를 만들어 대응표에 넣는다(같은 이름의 키가 이미 다른 경로의 것이면 `~2` — 이름만으로 합치지 않고 충돌로 기록).
    옛 형식 커서(경로 id 키)는 여기서 안정 키로 옮긴다. 대응표는 순수 데이터라 파일시스템을 보지 않는다."""
    devmap = cache.get("devices")
    if not isinstance(devmap, dict):
        devmap = cache["devices"] = {}
        dirty.add(DIRTY_FORMAT)
    by_id: Dict[str, str] = {}
    for k, m in devmap.items():
        for i in m.get("ids") or ():
            by_id.setdefault(str(i), k)
    last = cache["last_mtime"]
    for d in devs:
        did = str(d["id"])
        aliases = [a for a in devices_mod.path_aliases(str(d["path"]), cfg) if a != did]
        d["path_aliases"] = aliases
        ids = [did, *aliases]
        hits: List[str] = []
        for i in ids:
            k = by_id.get(i)
            if k and k not in hits:
                hits.append(k)
        if hits:
            key = hits[0]
            if len(hits) > 1:                       # 승인된 별칭이 서로 다른 키에 걸려 있다 — 합치지 않고 첫 키를 쓰며 기록만 남긴다
                _note_conflict(cache, {"kind": "alias_spans_keys", "name": str(d["name"]), "keys": hits})
                _say(log, f"[{d['name']}] 경로 별칭이 서로 다른 안정 키 {hits} 에 걸려 있어 '{key}' 를 씁니다(합치지 않음)")
        else:
            base = devices_mod.derive_key(str(d["name"]), scope.path_tail(d["path"]))
            key = _fresh_key(str(d["name"]), scope.path_tail(d["path"]), devmap)
            if key != base:
                _note_conflict(cache, {"kind": "name_clash", "name": str(d["name"]), "key": key, "existing": base,
                                       "existing_ids": list(devmap.get(base, {}).get("ids") or [])})
                _say(log, f"[{d['name']}] 같은 이름의 안정 키 '{base}' 가 다른 경로의 것이라 '{key}' 를 새로 만듭니다(이름만으로 합치지 않음)")
            devmap[key] = {"name": str(d["name"]), "ids": [], "aliases": []}
            dirty.add(DIRTY_IDENTITY)
        m = devmap[key]
        m.setdefault("ids", [])
        m.setdefault("aliases", [])
        for i in ids:
            if i not in m["ids"]:
                m["ids"].append(i)
                by_id.setdefault(i, key)
                dirty.add(DIRTY_MAPPING)
        if m.get("name") != str(d["name"]):
            if m.get("name") and m["name"] not in m["aliases"]:
                m["aliases"].append(m["name"])
            m["name"] = str(d["name"])
            dirty.add(DIRTY_MAPPING)
        d["key"] = key
        for i in ids:                               # 옛 커서(경로 id) → 안정 키
            if i in last:
                cur = float(last.pop(i))
                last[key] = max(cur, float(last.get(key, 0)))
                dirty.add(DIRTY_CURSOR)


class _DeviceIndex:
    """이번 실행의 장비 목록을 한 번만 색인한다(C09) — 캐시 항목마다 장비 목록을 선형으로 돌며 경로를 정규화하지 않는다.

    찾는 순서: 안정 키 정확 일치 → 경로 id 정확 일치 → (둘 다 없는 옛 항목만) 경로 포함 폴백."""

    def __init__(self, devs: List[dict]) -> None:
        self.devs = list(devs)
        self.by_key: Dict[str, dict] = {str(d["key"]): d for d in devs if d.get("key")}
        self.by_id: Dict[str, dict] = {str(d["id"]): d for d in devs}

    def find(self, entry: dict, path: str = "") -> Optional[dict]:
        k = entry.get("device_key")
        if k and str(k) in self.by_key:
            return self.by_key[str(k)]
        did = entry.get("device_id")
        if did and str(did) in self.by_id:
            return self.by_id[str(did)]
        if k or did:
            return None                             # 정확한 id 가 있는데 지금 목록에 없다 — 범위 밖·이름이 바뀐 장비
        p = path or str(entry.get("path") or "")
        if not p:
            return None
        for d in self.devs:                         # 옛 항목(id 없음)만 여기 온다
            if nas_guard.is_under(p, str(d["path"])):
                return d
        return None


def _cache_device(entry: dict, index: _DeviceIndex, path: str = "") -> Optional[dict]:
    """캐시에 있는 Report 하나가 지금 수집 대상 장비 중 어디에 속하는지. 파일시스템을 보지 않는다."""
    return index.find(entry, path)


def _entry_sort_stamp(entry: dict) -> tuple:
    """같은 키로 모인 옛 항목 중 '현재 판' 을 고르는 결정적 기준 — 수정시각이 늦은 것, 같으면 행 JSON 이 큰 것."""
    return (float(entry.get("mtime") or 0), json.dumps(entry.get("rows") or [], sort_keys=True, ensure_ascii=False))


def _migrate_identity(cache: dict, index: _DeviceIndex, dirty: _Dirty, log: Optional[LogFn] = None) -> Dict[str, int]:
    """옛 절대 경로 키(`X:\\AOI-1\\Report\\a.htm`)를 새 키(`dev:AOI-1|a.htm`)로 옮긴다(C03). 두 번 돌려도 같다(옮길 것이 없으면 아무것도 안 한다).

    * 장비는 `_DeviceIndex` 로 찾고(정확 id → 옛 항목은 경로 포함), 지금 목록에 없는 장비는 항목의 `device_id`·`device` 로 대응표에 새 키를 만든다.
    * 같은 새 키에 옛 항목이 둘 이상 모이면(X: 와 UNC 로 같은 파일이 두 번 들어간 C03 의 증상) **지우지 않는다** — 수정시각이 늦은 것을 현재 판으로 두고
      나머지는 `<키>#<n>` 에 `superseded_by` 를 붙여 보존한다(출력에서만 빠진다). 내용까지 같으면 `identical`, 다르면 `revision` 으로 기록.
    * 커서·실패 목록도 같은 규칙으로 옮기고, 짝을 못 찾은 커서는 그대로 둔다(`cursors_unmapped`).
    결과는 `cache["identity"]` 에 남고 돌려주는 값은 건수 요약."""
    reports, failed, last, devmap = cache["reports"], cache["failed"], cache["last_mtime"], cache["devices"]
    legacy = [k for k, e in reports.items() if not e.get("device_key")]
    legacy_failed = [k for k, f in failed.items() if not f.get("device_key")]
    legacy_cursors = [k for k in last if not _is_stable_key(k)]
    by_id: Dict[str, str] = {}
    for k, m in devmap.items():
        for i in m.get("ids") or ():
            by_id.setdefault(str(i), k)
    # 옮길 수 있는 것이 하나도 없으면 손대지 않는다 — 짝 없는 옛 커서만 남은 캐시는 몇 번을 돌려도 그대로다(멱등)
    if not legacy and not legacy_failed and not any(by_id.get(str(k)) for k in legacy_cursors):
        return {}
    counts = {"reports": 0, "failed": 0, "cursors": 0, "cursors_unmapped": 0, "no_id": 0, "superseded": 0}

    def key_for(entry: dict, old_path: str) -> Tuple[str, str]:
        dev = index.find(entry, old_path)
        if dev is not None:
            return str(dev["key"]), _rel_under_device(old_path, str(dev["path"]))
        did, name = str(entry.get("device_id") or ""), str(entry.get("device") or "")
        if did:
            dk = by_id.get(did)
            if not dk:
                dk = _fresh_key(name, scope.path_tail(did), devmap)
                devmap[dk] = {"name": name, "ids": [did], "aliases": []}
                by_id[did] = dk
                dirty.add(DIRTY_IDENTITY)
            return dk, _rel_under_device(old_path, did)
        counts["no_id"] += 1                        # 아주 옛 항목(장비 id 없음) — 이름으로 새 키(이름만으로 남과 합치지 않는다)
        dk = by_id.get(f"name:{name}")
        if not dk:
            dk = _fresh_key(name, "", devmap)
            devmap[dk] = {"name": name, "ids": [], "aliases": []}
            by_id[f"name:{name}"] = dk
            dirty.add(DIRTY_IDENTITY)
        return dk, _rel_under_device(old_path, "")

    if legacy:
        rebuilt: Dict[str, dict] = {}
        groups: Dict[str, List[Tuple[str, dict]]] = {}
        for k, e in reports.items():
            if e.get("device_key"):
                rebuilt[k] = e
                continue
            dk, rel = key_for(e, k)
            e = dict(e)
            e.update({"device_key": dk, "rel": rel, "path": k})
            groups.setdefault(report_key(dk, rel), []).append((k, e))
            counts["reports"] += 1
        for nk, items in groups.items():
            items.sort(key=lambda kv: _entry_sort_stamp(kv[1]), reverse=True)
            if nk in rebuilt:                       # 새 형식 항목이 이미 있다 — 그것이 현재 판
                losers, cur = items, rebuilt[nk]
            else:
                rebuilt[nk] = items[0][1]
                losers, cur = items[1:], items[0][1]
            n = 0
            for lp, le in losers:
                n += 1
                sk = f"{nk}#{n}"
                while sk in rebuilt:
                    n += 1
                    sk = f"{nk}#{n}"
                identical = le.get("mtime") == cur.get("mtime") and le.get("rows") == cur.get("rows")
                le["superseded_by"] = nk
                rebuilt[sk] = le
                counts["superseded"] += 1
                _note_conflict(cache, {"kind": "identical" if identical else "revision", "key": nk,
                                       "kept": str(cur.get("path") or ""), "superseded": lp})
        cache["reports"] = rebuilt
        dirty.add(DIRTY_IDENTITY, len(legacy))
    if legacy_failed:
        new_failed: Dict[str, dict] = {}
        for k, f in failed.items():
            if f.get("device_key"):
                new_failed[k] = f
                continue
            dk, rel = key_for(f, k)
            f = dict(f)
            f.update({"device_key": dk, "path": k})
            nk = report_key(dk, rel)
            if nk in new_failed:
                _note_conflict(cache, {"kind": "failed_duplicate", "key": nk, "kept": str(new_failed[nk].get("path") or ""), "dropped_state": k})
                if int(f.get("tries", 0)) > int(new_failed[nk].get("tries", 0)):
                    new_failed[nk] = f
                continue
            new_failed[nk] = f
            counts["failed"] += 1
        cache["failed"] = new_failed
        dirty.add(DIRTY_FAILED, len(legacy_failed))
    for k in legacy_cursors:
        dk = by_id.get(str(k))
        if not dk:
            counts["cursors_unmapped"] += 1        # 짝을 못 찾은 커서는 그대로 둔다 — 그 장비가 돌아오면 `_assign_device_keys` 가 옮긴다
            continue
        cur = float(last.pop(k))
        last[dk] = max(cur, float(last.get(dk, 0)))
        counts["cursors"] += 1
        dirty.add(DIRTY_CURSOR)
    rec = cache.setdefault("identity", {"format": CACHE_FORMAT, "migrated": {}, "conflicts": [], "n_conflicts": 0})
    rec["format"] = CACHE_FORMAT
    mig = rec.setdefault("migrated", {})
    for k, v in counts.items():
        if k == "cursors_unmapped":
            if v:
                mig[k] = v                          # 상태 수(지금 남아 있는 것) — 더하지 않는다
            else:
                mig.pop(k, None)
        elif v:
            mig[k] = int(mig.get(k) or 0) + v      # 사건 수 — 이관이 또 일어나면(옛 캐시 복원) 더한다
    _say(log, f"캐시 키 이관: Report {counts['reports']}개 · 실패 목록 {counts['failed']}개 · 커서 {counts['cursors']}개"
              + (f" · 밀려난 옛 판 {counts['superseded']}개(보존)" if counts["superseded"] else "")
              + (f" · 짝 없는 커서 {counts['cursors_unmapped']}개(그대로 둠)" if counts["cursors_unmapped"] else ""))
    return counts


def _rows_from_cache(cache: dict, index: _DeviceIndex, cfg: dict, stats: Optional[dict] = None) -> Tuple[List[dict], int]:
    """출력용 행 — 범위 밖 장비의 캐시는 **지우지 않고 빼기만** 한다. 밀려난 옛 판(`superseded_by`)도 출력에서만 뺀다.

    표시명이 바뀐 장비의 옛 행은 현재 표시명으로 바꿔 내보낸다(같은 장비가 둘로 갈라지지 않게)."""
    rows, hidden, superseded = [], 0, 0
    unrestricted = scope.unrestricted(cfg)
    devmap = cache.get("devices") or {}
    for key, entry in cache["reports"].items():
        if entry.get("superseded_by"):
            superseded += len(entry.get("rows") or ())
            continue
        path = str(entry.get("path") or (key if not _is_stable_key(key) else ""))
        dev = index.find(entry, path)
        mapped = devmap.get(str(entry.get("device_key") or ""), {}) if dev is None else {}
        if dev is None and not unrestricted:
            name = str(mapped.get("name") or entry.get("device") or "")
            folder = scope.path_tail(entry.get("device_id") or os.path.dirname(os.path.dirname(path)))
            if not scope.is_allowed(cfg, name, folder):
                hidden += len(entry.get("rows") or ())
                continue
        name = str(dev["name"]) if dev else str(mapped.get("name") or entry.get("device") or "")
        for r in entry.get("rows") or ():
            rows.append({**r, "device": name} if name and r.get("device") != name else r)
    if stats is not None:
        stats["cache_superseded_rows"] = superseded
    rows.extend(kla_mod.rows_from_store(cache.get("kla") or {}, cfg, scan_type))   # D73: KLA 행 — 같은 행 계약, 범위 밖은 빼기만
    return rows, hidden


ROWS_FOLD_KEY = "rows_fold"      # CORE-07: 캐시 파일 안 행을 결과 HTML 처럼 접어 둔 표(열 이름 한 번 + 같은 값은 풀 번호)
_ABSENT = -1                      # 접은 행에서 그 열이 없던 칸(옛 행은 열이 모자랄 수 있다 — 빈 값과 구별해 그대로 되살린다)


def _fold_rows(reports: Dict[str, dict]) -> Tuple[Dict[str, dict], dict]:
    """캐시의 Report 들 → (행을 번호 목록으로 바꾼 사본, 접은 표 {"v", "cols", "pool"}). 원본은 건드리지 않는다.
    열은 `OUT_COLS` 순서 + 그 밖의 열(옛 행)을 처음 본 순서로, 값은 같은 것끼리 풀 번호 하나 — 문자열이 아닌 값도 그대로 풀에 둔다."""
    cols: List[str] = list(OUT_COLS)
    cidx = {c: i for i, c in enumerate(cols)}
    pool: list = []
    pidx: Dict[object, int] = {}
    out: Dict[str, dict] = {}
    for k, e in reports.items():
        rows = e.get("rows")
        if not isinstance(rows, list) or not rows:
            out[k] = e
            continue
        folded = []
        for r in rows:
            row = [_ABSENT] * len(cols)
            for c, v in r.items():
                ci = cidx.get(c)
                if ci is None:
                    ci = cidx[c] = len(cols)
                    cols.append(c)
                    row.append(_ABSENT)
                key = v if type(v) is str else ("\0", json.dumps(v, ensure_ascii=False, sort_keys=True))
                i = pidx.get(key)
                if i is None:
                    i = pidx[key] = len(pool)
                    pool.append(v)
                row[ci] = i
            folded.append(row)
        out[k] = dict(e, rows=folded)
    return out, {"v": 1, "cols": cols, "pool": pool}


def _unfold_rows(cache: dict) -> None:
    """`_fold_rows` 를 되돌린다(제자리) — 접은 표가 없거나 행이 이미 dict(옛 형식 · 섞임)여도 된다. 표가 맞지 않으면 ValueError(= 손상).
    PH-06: 옛 형식 행의 같은 글자는 한 객체로 합친다 — 접은 형식은 풀이 이미 그렇다(90일 캐시 메모리 910 → 476MB)."""
    fold = cache.pop(ROWS_FOLD_KEY, None)
    cols: list = []
    pool: list = []
    if fold is not None:
        if not isinstance(fold, dict) or not isinstance(fold.get("cols"), list) or not isinstance(fold.get("pool"), list):
            raise ValueError("캐시 JSON 의 접은 행 표가 깨졌습니다")
        cols, pool = fold["cols"], fold["pool"]
    n_cols = len(cols)
    get = pool.__getitem__
    memo: Dict[str, str] = {}
    for e in (cache.get("reports") or {}).values():
        rows = e.get("rows") if isinstance(e, dict) else None
        if not isinstance(rows, list):
            continue
        for j, r in enumerate(rows):
            if isinstance(r, dict):
                for c, v in r.items():
                    if type(v) is str:
                        r[c] = memo.setdefault(v, v)
                continue
            if not isinstance(r, list) or len(r) > n_cols:
                raise ValueError("캐시 JSON 의 접은 행 모양이 표와 다릅니다")
            if _ABSENT in r:
                rows[j] = {c: get(i) for c, i in zip(cols, r) if i != _ABSENT}
            else:
                rows[j] = dict(zip(cols, map(get, r)))      # 번호가 풀 밖이면 IndexError → read_cache_file 이 손상으로 바꾼다


def read_cache_file(path: str) -> dict:
    """캐시 파일을 strict UTF-8 로 읽어 행까지 편 dict(옛 형식 · 접은 형식 모두) — 규칙 재분류 · 보정은 하지 않는다(`_load_cache` 가 한다).
    점검 도구 · 테스트도 이것으로 읽는다(파일 안 행은 접혀 있다, CORE-07). 깨졌으면 ValueError · UnicodeDecodeError · OSError."""
    loaded = json.loads(_read_cache_text(path))          # OS 오류면 한 번 더(CORE-02)
    if isinstance(loaded, dict):
        try:
            _unfold_rows(loaded)
        except (IndexError, TypeError) as ex:
            raise ValueError(f"캐시 JSON 의 접은 행이 표와 맞지 않습니다({type(ex).__name__})") from ex
    return loaded


def _unique_tmp(path: str) -> str:
    """실행별 고유 임시 이름 — 동시에 도는 GUI/CLI 가 서로의 임시 파일을 밟거나 지우지 않게."""
    return f"{path}.{os.getpid()}-{threading.get_ident()}-{time.time_ns()}.tmp"


def _validate_cache_file(tmp: str, cache: dict) -> None:
    """방금 쓴 임시 파일을 strict 로 다시 읽어 구조가 맞는지 본다 — 반쯤 쓴 파일이 정상 캐시로 승격되지 않게."""
    check = json.loads(nas_guard.read_text(tmp, errors="strict"))
    if not isinstance(check, dict):
        raise ValueError("캐시 JSON 최상위가 객체가 아닙니다")
    fold = check.get(ROWS_FOLD_KEY)
    if not isinstance(fold, dict) or not isinstance(fold.get("cols"), list) or not isinstance(fold.get("pool"), list):
        raise ValueError("캐시 JSON 의 접은 행 표가 없습니다")
    n_cols, n_pool = len(fold["cols"]), len(fold["pool"])
    n_rows = 0
    for e in (check.get("reports") or {}).values():          # 행 수 · 모양 · 풀 번호 범위 — 펴지 않고 본다
        for r in (e.get("rows") or ()) if isinstance(e, dict) else ():
            if not isinstance(r, list) or len(r) > n_cols or (r and (max(r) >= n_pool or min(r) < _ABSENT)):
                raise ValueError("캐시 JSON 의 접은 행이 표와 맞지 않습니다")
            n_rows += 1
    want = sum(len(e.get("rows") or ()) for e in cache["reports"].values() if isinstance(e, dict))
    if n_rows != want:
        raise ValueError(f"캐시 JSON 의 행 수가 다릅니다({n_rows} ≠ {want})")
    for k in ("reports", "last_mtime", "failed", "devices"):
        if not isinstance(check.get(k), dict):
            raise ValueError(f"캐시 JSON 에 '{k}' 객체가 없습니다")
    if check.get("parser_version") != PARSER_VERSION:
        raise ValueError("캐시 JSON 의 parser_version 이 다릅니다")
    if len(check["reports"]) != len(cache["reports"]):
        raise ValueError(f"캐시 JSON 의 Report 수가 다릅니다({len(check['reports'])} ≠ {len(cache['reports'])})")


def _save_cache(cfg: dict, cache: dict, *, resume_file: bool = False, drop_resume: bool = False) -> dict:
    """캐시를 **트랜잭션**으로 쓴다(C15): 고유 임시 파일 → flush+fsync → 다시 읽어 검증 → `os.replace`.
    어느 단계가 실패해도 원본은 그대로고 자기 임시 파일만 지운다.

    `resume_file=True`(10/11, 전체 다시 만들기 중간 저장): 후보 캐시를 `<캐시>.rebuild` 에 쓴다 — 원본 캐시는 건드리지 않고, 손상 원본 보존도 하지 않는다.
    `drop_resume=True`: 쓰기를 마친 뒤 그 이어하기 파일을 지운다(재구축이 끝나 후보가 캐시가 되었다).

    `_load_cache` 가 손상을 표시해 두었으면(`_CORRUPT_KEY`) 교체 **직전에** 원본을 `<캐시>.bad-<시각>` 으로 옮겨 보존한다 —
    쓰기는 이 함수 안에서만 허용되므로 보존도 여기서 한다. 돌려주는 값: {"path", "preserved"(보존한 경로 또는 "")}."""
    nas_guard.check_cfg(cfg)  # ★ NAS 아래에는 절대 쓰지 않는다
    main_path = str(cfg["cache_file"])
    path = main_path + RESUME_SUFFIX if resume_file else main_path
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if resume_file:
        cache = dict(cache)                              # 이어하기 파일은 사본으로 — 본 실행의 상태(손상 표시 등)를 건드리지 않는다
    cache["parser_version"] = PARSER_VERSION
    cache["cache_format"] = CACHE_FORMAT
    cache.setdefault("devices", {})
    corrupt = None if resume_file else cache.pop(_CORRUPT_KEY, None)
    cache.pop("_status", None)
    cache.pop(_CORRUPT_KEY, None)
    tmp = _unique_tmp(path)
    preserved = ""
    t_w = time.perf_counter()
    try:
        reports, fold = _fold_rows(cache["reports"])          # CORE-07: 행은 접어서(열 이름 한 번 + 같은 값은 풀 번호) — 파일 · 저장 시간 · 읽은 뒤 메모리가 준다
        text = json.dumps(dict(cache, reports=reports, **{ROWS_FOLD_KEY: fold}), ensure_ascii=False)   # 접으면 작아 한 번에(json.dump 로 흘려 쓰면 5배 느리다)
        del reports, fold
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            del text
            f.flush()
            os.fsync(f.fileno())
        t_v = time.perf_counter()
        _validate_cache_file(tmp, cache)
        t_e = time.perf_counter()
        if corrupt and os.path.isfile(path):
            preserved = f"{path}.bad-{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 1000000:06d}"
            os.replace(path, preserved)                 # 손상 원본 보존(지우지 않는다)
        os.replace(tmp, path)
        if drop_resume and not resume_file and os.path.isfile(main_path + RESUME_SUFFIX):
            try:
                os.remove(main_path + RESUME_SUFFIX)
            except OSError:
                pass
    finally:
        if os.path.isfile(tmp):                     # 자기가 만든 임시 파일만 지운다(원본에는 손대지 않는다)
            try:
                os.remove(tmp)
            except OSError:
                pass
    return {"path": path, "preserved": preserved, "write_ms": int((t_v - t_w) * 1000), "check_ms": int((t_e - t_v) * 1000),
            "bytes": os.path.getsize(path)}


#: 캐시 파일 요약의 메모 — (경로) → (mtime_ns, size, 요약). 계획 조회는 체크박스를 누를 때마다 불리는데
#: 83MB 캐시를 매번 파싱하면 2초, 규칙 번호까지 다르면 7초씩 화면이 멈췄다(실측). 파일이 바뀌면(수집 뒤) 자동으로 다시 읽는다.
_PLAN_MEMO: Dict[str, tuple] = {}


def _cache_summary(path: str) -> dict:
    """계획 조회에 필요한 것만 — Report 수 · 장비 커서 수 · 누락 복구 대상 수 · Report 수정시각 목록(refresh 창 계산용).
    행은 재분류하지 않는다(수집 워커가 한다)."""
    empty = {"n_reports": 0, "known_devices": 0, "n_recover": 0, "n_rdl": 0, "rdl_devices": 0, "mtimes": [], "resume_sig": "", "eta": {},
             "n_slot": 0, "n_kla": 0, "kla_have": 0, "slot_have": 0, "slot_from": "", "slot_to": "", "n_sec": 0, "sec_reports": 0, "sec_devices": 0, "sec_from": "", "sec_to": "", "sec_have": 0, "rdl_have": 0,
             "n_params": 0, "n_params_have": 0, "params_devices": 0, "params_from": "", "params_to": "", "span_from": "", "span_to": ""}
    if not path or not os.path.isfile(path):
        return empty
    try:
        st = os.stat(path)
        key = (st.st_mtime_ns, st.st_size)
    except OSError:
        return empty
    hit = _PLAN_MEMO.get(path)
    if hit and hit[0] == key:
        return hit[1]
    cache = _load_cache({"cache_file": path}, rederive=False)
    ptargets = _params_targets(cache)
    stargets = _sec_targets(cache)
    sdays = sorted(x for x in (_first_day(e) for _k, e in stargets) if x)
    ltargets = _slot_targets(cache)
    ldays = sorted(x for x in (_first_day(e) for _k, e in ltargets) if x)
    live = [e for e in cache.get("reports", {}).values() if not e.get("superseded_by")]
    pdays = sorted(x for x in (_first_day(e) for _k, e in ptargets) if x)
    alld = sorted(x for x in (_first_day(e) for e in cache.get("reports", {}).values() if not e.get("superseded_by")) if x)
    summary = {"n_reports": len(cache.get("reports", {})), "eta": cache.get("eta") if isinstance(cache.get("eta"), dict) else {},
               "n_slot": sum(1 for _k, e in ltargets for r in e.get("rows") or () if _needs_slot(r)),
               "n_kla": len(_kla_img_targets(cache)),
               "kla_have": sum(1 for e in (cache.get("kla") or {}).values() for ws in (e.get("lots") or {}).values() for r in ws.values() if "images" in r),
               "slot_have": sum(1 for e in live for r in e.get("rows") or () if r.get("ini_match") == "EXACT" and not r.get("kind") and str(r.get("slot_no") or "").strip()),
               "slot_from": ldays[0] if ldays else "", "slot_to": ldays[-1] if ldays else "",
               "n_sec": sum(1 for _k, e in stargets for r in e.get("rows") or () if _needs_sec(r)), "sec_reports": len(stargets),
               "sec_devices": len({k.split("|", 1)[0] for k, _e in stargets}),
               "sec_from": sdays[0] if sdays else "", "sec_to": sdays[-1] if sdays else "",
               "sec_have": sum(1 for e in live for r in e.get("rows") or () if r.get("ini_match") == "EXACT" and not r.get("kind") and str(r.get("scan_sec") or "").strip()),
               "rdl_have": sum(1 for e in live if not _needs_rdl_patch(e) and any(r.get("ini_match") == "EXACT" and is_rdl_job(r.get("job")) for r in e.get("rows") or ())),
               "n_params": len(ptargets), "n_params_have": len((cache.get("params") or {}).get("snaps") or {}),
               "params_devices": len({k.split("|", 1)[0] for k, _e in ptargets}),
               "params_from": pdays[0] if pdays else "", "params_to": pdays[-1] if pdays else "",
               "span_from": alld[0] if alld else "", "span_to": alld[-1] if alld else "", "known_devices": len(cache.get("last_mtime", {})),
               "n_recover": sum(1 for e in cache.get("reports", {}).values() if _needs_recovery(e)),
               "n_rdl": sum(1 for e in cache.get("reports", {}).values() if _needs_rdl_patch(e)),
               "rdl_devices": len({k.split("|", 1)[0] for k, e in cache.get("reports", {}).items() if _needs_rdl_patch(e)}),
               "mtimes": [float(e.get("mtime") or 0) for e in cache.get("reports", {}).values()],
               "resume_sig": str((cache.get("resume") or {}).get("sig") or "") if (time.time() - float((cache.get("resume") or {}).get("started") or 0)) < RESUME_MAX_AGE_SEC else ""}
    _PLAN_MEMO[path] = (key, summary)
    return summary


def parse_range(r) -> Optional[Tuple[dt.date, dt.date]]:
    """('YYYY-MM-DD', 'YYYY-MM-DD') → (시작일, 끝날) — 순서가 거꾸로면 바로잡는다. 틀린 형식은 ValueError(조용히 넘기지 않는다)."""
    a, b = (dt.date.fromisoformat(str(x).strip()) for x in r)
    return (a, b) if a <= b else (b, a)


def _mode_args(cfg: dict, full: bool, refresh_window_days, rebuild_all) -> Tuple[int, bool]:
    """인자가 None 이면 cfg 값을 쓴다. `full` 은 `rebuild_all` 의 별칭(D60). 돌려주는 값: (refresh 창 일수, rebuild 여부)."""
    try:
        days = int(cfg.get("refresh_window_days") or 0) if refresh_window_days is None else int(refresh_window_days)
    except (TypeError, ValueError):
        days = 0
    rebuild = bool(cfg.get("rebuild_all")) if rebuild_all is None else bool(rebuild_all)
    return max(0, days), bool(rebuild or full)


def _plan_etas(s: dict, n_reports: int, reread: int, n_recover: int, n_rdl: int, n_params: int) -> Dict[str, Tuple[Optional[int], bool]]:
    """모드마다 예상 시간(초, 대략 여부). 개수를 아는 모드는 개수 × 개수당 시간, 모르는 모드(평소 · 빠진 날 · 기간)는 지난 실행의 전체 시간(없으면 None)."""
    eta = s.get("eta") or {}
    out: Dict[str, Tuple[Optional[int], bool]] = {}
    for m in ("incremental", "backfill", "range"):
        out[m] = (estimate_run_sec(eta, m), False)
    out["refresh"] = estimate_sec(eta, "refresh", reread)
    out["recover"] = estimate_sec(eta, "recover", n_recover)
    out["rebuild"] = estimate_sec(eta, "rebuild", n_reports)
    out["rdl"] = estimate_sec(eta, "rdl_patch", n_rdl, kind="rdl_patch")
    out["params"] = estimate_sec(eta, "params_fill", n_params, kind="params_fill")
    out["sec"] = estimate_sec(eta, "sec_fill", int(s.get("n_sec", 0)), kind="sec_fill")
    out["slot"] = estimate_sec(eta, "slot_fill", int(s.get("n_slot", 0)), kind="slot_fill")
    out["kla"] = estimate_sec(eta, "kla_fill", int(s.get("n_kla", 0)), kind="kla_fill")
    return out


def plan_run(cfg: dict, full: bool = False, backfill: bool = False, recover: bool = False, *,
             refresh_window_days=None, rebuild_all=None) -> RunPlan:
    """UI 안내용 — 캐시만 보고 이번 실행이 어떤 성격인지 알려준다(NAS 접근 없음). 행을 다시 계산하지 않고 결과를 메모한다.

    `reread_reports`/`keep_reports` 는 캐시에 있는 Report 중 다시 읽을 것/그대로 둘 것의 수다. 새로 생긴 Report 는 NAS 를
    봐야 알 수 있으니 세지 않는다. rebuild 는 캐시 파일을 읽지 않는다(어차피 전부 다시 읽는다)."""
    cfg, _problems = config_mod.normalize_config(cfg)   # 형·범위만 맞춘다(C13) — 안내용이라 막지는 않는다
    refresh_days, rebuild = _mode_args(cfg, full, refresh_window_days, rebuild_all)
    s = _cache_summary("" if rebuild else str(cfg.get("cache_file") or ""))
    n = s["n_reports"]
    first = rebuild or backfill or not n
    reread = 0
    if refresh_days > 0 and n:
        since = time.time() - refresh_days * 86400
        reread = sum(1 for m in s["mtimes"] if m >= since)
    mode = ("rebuild" if rebuild else "first" if not n else "refresh" if refresh_days > 0
            else "backfill" if backfill else "recover" if recover else "incremental")
    resumable = ""
    if rebuild:
        rp = str(cfg.get("cache_file") or "") + RESUME_SUFFIX
        try:
            if os.path.isfile(rp) and time.time() - os.stat(rp).st_mtime < RESUME_MAX_AGE_SEC:
                resumable = "rebuild"
        except OSError:
            pass
    elif refresh_days > 0 and s.get("resume_sig") == f"refresh|{refresh_days}":
        resumable = "refresh"
    return RunPlan(resumable=resumable, first_run=first, known_devices=s["known_devices"], backfill_days=int(cfg["backfill_days"]),
                   recover_reports=s["n_recover"] if recover and not rebuild else 0,
                   mode=mode, refresh_days=refresh_days, retention_days=int(cfg.get("retention_days") or 0),
                   total_reports=n, reread_reports=reread, keep_reports=max(0, n - reread) if not rebuild else 0,
                   rdl_reports=s.get("n_rdl", 0), rdl_devices=s.get("rdl_devices", 0),
                   params_missing=s["n_params"], params_have=s["n_params_have"], params_devices=s["params_devices"],
                   params_from=s["params_from"], params_to=s["params_to"], span_from=s["span_from"], span_to=s["span_to"],
                   sec_missing=s.get("n_sec", 0), sec_reports=s.get("sec_reports", 0), sec_devices=s.get("sec_devices", 0),
                   sec_from=s.get("sec_from", ""), sec_to=s.get("sec_to", ""), sec_have=s.get("sec_have", 0),
                   slot_missing=s.get("n_slot", 0), slot_from=s.get("slot_from", ""), slot_to=s.get("slot_to", ""), slot_have=s.get("slot_have", 0), kla_missing=s.get("n_kla", 0), kla_have=s.get("kla_have", 0), rdl_have=s.get("rdl_have", 0),
                   etas=_plan_etas(s, n, reread, s["n_recover"], s.get("n_rdl", 0), s["n_params"]))


# ----------------------------------------------------------------------------- collect
def _say(log: Optional[LogFn], msg: str) -> None:
    _LOG.info(msg)
    if log:
        log(msg)


def _say_unless_empty(log: Optional[LogFn], n: int, msg: str) -> None:
    """대상이 0인 단계의 줄은 화면 로그에 내지 않는다(app.log 에는 남김, 10/30 — 매번 같은 '대상 0' 줄 정리)."""
    if n:
        _say(log, msg)
    else:
        _LOG.info(msg)


def _check(should_stop: Optional[Callable[[], bool]]) -> None:
    if should_stop and should_stop():
        raise CollectCancelled()


def _workers(cfg: dict, n_tasks: int) -> int:
    """동시에 몇 개를 읽을지. 설정이 1 이하면 한 줄로 읽는다(예전 동작)."""
    try:
        want = int(cfg.get("read_workers", READ_WORKERS) or 1)
    except (TypeError, ValueError):
        want = READ_WORKERS
    return max(1, min(want, max(1, n_tasks)))


def nas_group(path) -> str:
    """같은 NAS 를 가리키는 경로끼리 같은 값 — 동시 읽기를 NAS 마다 나눠 배정하는 열쇠(`_run`).

    UNC(`\\\\host\\share\\…`)는 호스트, 네트워크 드라이브(`X:`)는 연결된 UNC 의 호스트(OS 가 알려 줄 때), 모르면 드라이브 문자.
    드라이브·UNC 가 없는 경로(개발 PC 의 로컬 폴더)는 모두 한 묶음("")이다. 경로 문자열만 보고 NAS 에는 접근하지 않는다."""
    p = str(path or "")
    drive = ntpath.splitdrive(p)[0]
    if not drive:
        return ""
    if drive.startswith("\\\\"):
        return drive[2:].split("\\")[0].lower()
    return _drive_host(drive.upper())


_DRIVE_HOSTS: Dict[str, str] = {}


def _drive_host(drive: str) -> str:
    hit = _DRIVE_HOSTS.get(drive)
    if hit is None:
        unc = nas_guard._unc_for_drive(drive + "\\")
        hit = _DRIVE_HOSTS[drive] = unc[2:].split("\\")[0].lower() if unc and unc.startswith("\\\\") else drive
    return hit


def _run(cfg: dict, tasks, fn, should_stop, group: Optional[Callable[[object], str]] = None,
         on_result: Optional[Callable[[int, object], None]] = None, tick: Optional[Callable[[], None]] = None) -> list:
    """작업들을 동시에(또는 한 줄로) 돌리고 **입력 순서 그대로** 결과를 돌려준다.

    `group` 을 주면 작업을 NAS 별로 나눠(`nas_group`) **NAS 마다 `read_workers` 개씩** 번갈아 돌린다 — 한 NAS 에 스레드가 몰려
    다른 NAS 가 노는 일이 없다(9/23). 전체 스레드 = NAS 수 × read_workers(`MAX_READ_THREADS` 상한), 풀은 하나다.
    같은 NAS 안에서는 입력 순서대로 꺼낸다.

    ★ 여기서 하는 일은 NAS **읽기**뿐이다. 캐시·행을 합치는 일은 부르는 쪽(메인 스레드)이 한다 —
      스레드가 공유 dict 를 고치지 않으니 순서가 바뀌어도 결과가 달라지지 않는다.
      작업 하나가 예외(취소 포함)를 내면 새 작업을 꺼내지 않고, 입력 순서로 가장 앞선 예외를 다시 던진다.

    10/11 — 중단과 이어하기: `on_result(i, 결과)` 를 주면 결과가 **끝나는 대로 메인 스레드에서** 불리고(그러면 반환 목록은 비어 있다),
    `tick()` 은 틈틈이 불린다(중간 저장). 중지(`should_stop`)가 보이면 **진행 중인 읽기를 기다리지 않고** 이미 끝난 결과만
    `on_result` 로 넘긴 뒤 곧바로 `CollectCancelled` 를 던진다 — 중단이 느린 NAS 호출 하나에 붙잡히지 않는다."""
    tasks = list(tasks)
    if not tasks:
        return []
    n = _workers(cfg, len(tasks))
    results: list = [None] * len(tasks)
    if n == 1:
        for i, t in enumerate(tasks):
            _check(should_stop)
            r = fn(t)
            if on_result is not None:
                on_result(i, r)
            else:
                results[i] = r
            if tick is not None:
                tick()
        return results
    queues: "collections.OrderedDict[str, collections.deque]" = collections.OrderedDict()
    for i, t in enumerate(tasks):
        queues.setdefault(group(t) if group else "", collections.deque()).append(i)
    per = max(1, min(n, MAX_READ_THREADS // len(queues)))
    lanes = [(q, min(per, len(q))) for q in queues.values()]
    out: "queue.Queue" = queue.Queue()
    lock, stop = threading.Lock(), threading.Event()

    def lane(q):
        while not stop.is_set():
            with lock:
                if not q:
                    return
                i = q.popleft()
            try:
                r = fn(tasks[i])
            except BaseException as e:  # noqa: BLE001 — 취소·예외는 모아서 메인 스레드가 다시 던진다
                out.put((i, None, e))
                stop.set()
                return
            out.put((i, r, None))

    failed: List[Tuple[int, BaseException]] = []

    def take(item) -> None:
        i, r, exc = item
        if exc is not None:
            failed.append((i, exc))
        elif on_result is not None:
            on_result(i, r)
        else:
            results[i] = r

    pool = ThreadPoolExecutor(max_workers=sum(k for _, k in lanes), thread_name_prefix="aoi-read")
    futs = [pool.submit(lane, q) for q, k in lanes for _ in range(k)]
    taken = 0
    try:
        while taken < len(tasks):                          # 결과를 다 받았으면 바로 끝낸다(PC-07 — 빈 큐 0.25초를 기다리지 않는다)
            try:
                item = out.get(timeout=0.25)
            except queue.Empty:
                if tick is not None:
                    tick()
                if should_stop and should_stop():
                    raise CollectCancelled()
                if all(f.done() for f in futs) and out.empty():
                    break
                continue
            take(item)
            taken += 1
            if tick is not None:
                tick()
            if should_stop and should_stop():
                raise CollectCancelled()
    except BaseException:
        stop.set()
        pool.shutdown(wait=False, cancel_futures=True)     # 진행 중인 읽기는 기다리지 않는다(읽기만 하는 스레드라 버려도 안전하다)
        while True:                                        # 이미 끝난 결과는 잃지 않는다
            try:
                item = out.get_nowait()
            except queue.Empty:
                break
            try:
                take(item)
            except Exception:  # noqa: BLE001
                break
        raise
    pool.shutdown(wait=True)
    if failed:
        raise min(failed, key=lambda x: x[0])[1]
    _check(should_stop)                      # 취소는 각 작업 안에서도 보지만, 끝나고 한 번 더 본다
    return results


def report_name_patterns(since: float, now: float) -> Optional[List[str]]:
    """`since`(커서) 이후에 생겼을 수 있는 Report 의 이름 패턴 — 커서 날짜 하루 전부터 오늘 하루 뒤까지(설비 시계 차이 여유).
    며칠이 `PATTERN_MAX_DAYS` 를 넘으면 None(전체 나열이 낫다). 월 약어는 로캘과 무관하게 영어 고정."""
    d0 = dt.date.fromtimestamp(since) - dt.timedelta(days=1)
    d1 = dt.date.fromtimestamp(now) + dt.timedelta(days=1)
    days = (d1 - d0).days + 1
    if days > PATTERN_MAX_DAYS or days < 1:
        return None
    return [f"*_{d.year % 100:02d}-{_MONTHS[d.month - 1]}-{d.day:02d}_(*" for d in (d0 + dt.timedelta(days=k) for k in range(days))]


def _list_all(rep_dir: str, name: str) -> list:
    """Report 폴더 전체 나열 — `FULL_LISTER`(Windows 대량 조회)가 있으면 그것, 실패하면 scandir(폴더가 없으면 거기서 OSError)."""
    if FULL_LISTER is not None:
        try:
            return list(FULL_LISTER(rep_dir, "*"))
        except Exception as ex:  # noqa: BLE001 — 대량 조회만 안 되는 경우(ctypes · 드문 SMB) — scandir 로 다시
            _LOG.warning("[%s] 대량 조회 나열 실패(%s) — scandir 로 다시 나열합니다", name, ex)
    return list(nas_guard.scandir(rep_dir))


def _list_new_reports(devs, cache, cfg, backfill, log, progress, on_device, should_stop, recover=False,
                      refresh_days: int = 0, window_days=None, refresh_since_ts=None, refresh_until_ts=None,
                      resume_after: Optional[float] = None):
    """1차 패스: 장비마다 Report 폴더를 한 번 나열(scandir+stat 만)해 읽을 파일을 고른다. NAS 읽기 전용.

    장비 30대를 한 줄로 나열하면 SMB 왕복 지연이 30번 더해진다 — 동시에 나열한다(`read_workers`).

    고르는 규칙(캐시에 **같은 수정시각**으로 들어 있는 파일은 원래 건너뛴다 — backfill 은 검색 창만 넓힌다):
      * `refresh_days>0`: 최근 그 일수 안의 파일은 캐시에 있어도 다시 읽는다(D60, `dm["refreshed"]`).
        `refresh_since_ts`·`refresh_until_ts`(10/5 '기간 다시 읽기')를 주면 수정시각이 [since, until) 인 파일만 — 기간 밖은 그대로 둔다.
      * `recover`: INI 를 못 찾았던 Report 만 다시 읽는다(`dm["recovered"]`).
      * 지난번 다시 읽다 실패해 이전 행을 그대로 둔 Report(`failed` 에 재시도가 남은 것)는 다시 읽는다(`dm["retried"]`).
    `window_days` 는 backfill 창 길이(기본 `backfill_days`; rebuild 는 `retention_days`).
    `resume_after`(10/11): 멈춘 다시 읽기를 이어가는 중이면 그 시작 시각 — 그 뒤에 이미 다시 읽은 Report(`seen` ≥ 이 값)는 건너뛴다.

    돌려주는 `known` 은 '이미 캐시에 잘 들어 있는 파일들의 수정시각' — 커서를 어디까지 밀어도 되는지
    계산할 때 쓴다(읽기에 실패한 파일을 커서가 넘어가 버리지 않게).

    ★ 나열 방식(9/23): 커서가 있는 장비의 **증분 수집**이면 폴더 전체 대신 이름의 날짜 패턴(`report_name_patterns`)으로
    NAS 가 거른 파일만 받는다(`PATTERN_LISTER`, Windows). 고르는 규칙은 위와 똑같다 — 받은 목록이 전체의 부분집합일 뿐이다.
    처음 보는 장비 · backfill · rebuild · recover · 마지막 전체 나열이 `full_list_every_hours` 보다 오래됨 · 패턴이 너무 많음(refresh · 기간이 14일 넘게 거슬러 감)
    · 패턴 나열 실패는 전부 예전처럼 **전체 나열**. `dm["listing"]` 에 어느 쪽이었는지("full" · "pattern") 남긴다."""
    reports, last, failed = cache["reports"], cache["last_mtime"], cache.get("failed") or {}
    full_listed = cache.get("full_listed") if isinstance(cache.get("full_listed"), dict) else {}
    now = time.time()
    backfill_since = now - float(cfg["backfill_days"] if window_days is None else window_days) * 86400
    refresh_since = (now - float(refresh_days) * 86400) if refresh_days and refresh_days > 0 else None
    if refresh_since_ts is not None:
        refresh_since = float(refresh_since_ts)
    # 다시 읽다 실패해 이전 행을 그대로 둔 Report 는 보통 커서보다 오래됐다 — 장비별로 그 파일까지는 훑어야 재시도가 실제로 일어난다.
    # (커서는 뒤로 가지 않는다. 나열만 조금 더 하고, 고르는 건 위의 규칙대로라 다른 파일은 그대로 known 이다.)
    pending_since: Dict[str, float] = {}
    for f in failed.values():
        dk_f = str(f.get("device_key") or f.get("device_id") or "")
        if dk_f and int(f.get("tries", 0)) < MAX_READ_RETRY:
            m_f = float(f.get("mtime") or 0)
            pending_since[dk_f] = min(pending_since.get(dk_f, m_f), m_f)
    full_every = float(cfg.get("full_list_every_hours", FULL_LIST_EVERY_HOURS)) * 3600.0
    done = _Counter()

    def one(d):
        _check(should_stop)
        t_list = time.perf_counter()
        on_device(d["name"], "listing", "")
        dk = str(d["key"])                         # ★ 커서·Report 키는 안정 키(C03) — 경로 id 가 아니다
        dm = {"name": d["name"], "id": str(d["id"]), "key": dk, "note": d["path"], "reports": 0, "found": 0, "error": "",
              "report_dir": str(d.get("report_dir") or cfg["report_dir"]), "recovered": 0, "read_errors": 0,
              "refreshed": 0, "retried": 0, "kept": 0}
        rep_dir = os.path.join(d["path"], str(d.get("report_dir") or cfg["report_dir"]))
        try:
            # 누락 복구는 커서와 무관하게 backfill 창 전체를 다시 훑되, 다시 읽는 건 복구 대상뿐이다(아래)
            since = backfill_since if (backfill or recover or dk not in last) else float(last[dk]) - CLOCK_SKEW_SEC
            if refresh_since is not None:
                since = min(since, refresh_since)          # refresh 창은 커서보다 앞서도 훑는다
            if dk in pending_since:
                since = min(since, pending_since[dk] - 1)  # 재시도할 Report 까지는 훑는다
            files = None
            lister = PATTERN_LISTER
            # PC-06: '최근 며칠 · 기간 다시 읽기' 도 평소 수집과 같은 조건이면 이름 날짜 패턴으로(기간 첫날 하루 전 ~ 내일, PATTERN_MAX_DAYS 안만).
            # 고르는 규칙(수정시각)은 그대로 — 이름 날짜 밖에 다시 쓰인 옛 Report 는 7일마다의 전체 나열이 잡는다(평소 수집과 같다)
            incremental = not (backfill or recover or dk not in last)
            if lister is not None and incremental and now - float(full_listed.get(dk) or 0) < full_every:
                pats = report_name_patterns(since, now)
                if pats:
                    try:
                        seen, files = set(), []
                        for pat in pats:
                            for e in lister(rep_dir, pat):
                                if e.name not in seen:
                                    seen.add(e.name)
                                    files.append(e)
                        dm["listing"], dm["pattern_days"] = "pattern", len(pats)
                    except Exception as ex:  # noqa: BLE001 — 패턴 나열만 안 되는 경우(드문 SMB 구현 · ctypes) — 전체 나열로 되돌아간다
                        _LOG.warning("[%s] 이름 패턴 나열 실패(%s) — 전체 나열로 되돌아갑니다", d["name"], ex)
                        files = None
            if files is None:
                files = _list_all(rep_dir, d["name"])
                dm["listing"] = "full"
            files = [e for e in files if e.is_file() and e.name.lower().endswith((".htm", ".html"))]
            files.sort(key=lambda e: e.stat().st_mtime, reverse=True)
            pick, known = [], []
            for e in files:
                m = e.stat().st_mtime
                if m < since:
                    continue
                key = report_key(dk, e.name)               # Report 폴더 바로 아래 파일이라 상대 경로 = 파일 이름
                cached = reports.get(key)
                if cached and abs(float(cached.get("mtime", 0)) - m) < 1:
                    pending = failed.get(key) or {}
                    if (refresh_since is not None and m >= refresh_since and (refresh_until_ts is None or m < float(refresh_until_ts))
                            and not (resume_after and float(cached.get("seen") or 0) >= resume_after)):
                        dm["refreshed"] += 1
                        pick.append((e, key))
                    elif recover and _needs_recovery(cached):
                        dm["recovered"] += 1
                        pick.append((e, key))
                    elif pending and int(pending.get("tries", 0)) < MAX_READ_RETRY:
                        dm["retried"] += 1                 # 지난번 다시 읽다 실패 — 이전 행은 그대로, 이번에 재시도
                        pick.append((e, key))
                    else:
                        known.append(m)
                        dm["kept"] += 1
                else:
                    pick.append((e, key))
            dm["found"], dm["reports"] = len(files), len(pick)
            dm["future"] = sum(1 for e in files if e.stat().st_mtime > now + CLOCK_SKEW_SEC)   # 시계가 틀린 설비(CORE-04) — 로그 한 줄
            dm["list_dev_ms"] = int((time.perf_counter() - t_list) * 1000)   # 숨긴 수집 로그(10/5) — 장비마다 나열에 걸린 시간
            out = (d, dm, pick, known)
        except OSError as ex:
            dm["error"] = f"{type(ex).__name__}: {ex}"
            on_device(d["name"], "error", dm["error"])
            out = (d, dm, [], [])
        i = done.bump()
        progress(i, len(devs), i18n.KO.COLLECT_PHASE_LIST_FMT.format(device=d["name"], i=i, n=len(devs)))
        return out

    plan = _run(cfg, devs, one, should_stop, group=lambda d: nas_group(d["path"]))
    tot_found = tot_pick = n_pick_dev = 0
    for d, dm, pick, _known in plan:              # 로그는 장비 순서대로 한 번에(스레드에서 섞이지 않게)
        if dm.get("future"):
            _say(log, f"[{d['name']}] 수정시각이 미래인 Report {dm['future']}개 — 설비 · NAS 시계를 확인하세요(커서는 지금 시각까지만 옮깁니다)")
        if dm["error"]:
            _say(log, f"[{d['name']}] {dm['error']}")
        elif pick:
            extra = [f"다시 읽기 {dm['refreshed']}개" if dm.get("refreshed") else "",
                     f"누락 복구 {dm['recovered']}개" if dm.get("recovered") else "",
                     f"재시도 {dm['retried']}개" if dm.get("retried") else ""]
            extra = [x for x in extra if x]
            rec = f" ({' · '.join(extra)} 포함)" if extra else ""
            how = f"최근 {dm['pattern_days']}일 이름으로 거른 " if dm.get("listing") == "pattern" else ""
            _LOG.info(f"[{d['name']}] {how}Report {dm['found']}개 중 읽을 파일 {len(pick)}개{rec} · 그대로 두는 캐시 {dm['kept']}개")   # 장비별은 app.log 에만(10/30)
            tot_pick += len(pick)
            n_pick_dev += 1
        tot_found += int(dm.get("found") or 0)
    if tot_pick:                                   # 화면 로그에는 한 줄로 묶어서
        _say(log, f"읽을 Report {tot_pick}개(후보 {tot_found}개 중) · 장비 {n_pick_dev}대")
    return plan


class _Counter:
    """스레드 여러 개가 같이 세는 진행 카운터."""

    def __init__(self) -> None:
        self._n, self._lock = 0, threading.Lock()

    def bump(self, k: int = 1) -> int:
        with self._lock:
            self._n += k
            return self._n


def _decode_report(raw: bytes) -> str:
    """Report 본문 — NAS 용 관대한 디코딩(손상 바이트는 U+FFFD)과 텍스트 모드와 같은 줄바꿈 정규화. 지문(SHA256)은 원본 바이트로 낸다."""
    return raw.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")


def _advance_cursor(last: dict, did: str, ok_mtimes, blocked_mtimes, now: Optional[float] = None) -> bool:
    """커서는 **성공적으로 캐시에 들어간 파일까지만** 전진한다. 값이 실제로 바뀌었을 때만 True(저장 이유, C04).

    읽기에 실패해 아직 재시도가 남은 파일이 있으면 그 파일보다 앞에서 멈춘다 →
    다음 증분 수집에서 그 Report 를 다시 만난다(영구 누락 방지).
    ★ 커서는 **지금 시각 + `CLOCK_SKEW_SEC`** 을 넘지 않는다(CORE-04) — 설비·NAS 시계가 틀려 수정시각이 미래인 Report 하나로
    커서가 미래로 뛰면 그 뒤 생긴 정상 Report 를 전부 '커서보다 이전' 으로 건너뛴다. 이미 미래에 가 있는 옛 커서도 지금으로 되돌린다
    (나열만 조금 더 할 뿐 — 이미 캐시에 있는 Report 는 수정시각이 같아 다시 읽지 않는다)."""
    cap = (time.time() if now is None else float(now)) + CLOCK_SKEW_SEC
    cur = float(last.get(did, 0))
    limit = min(blocked_mtimes) if blocked_mtimes else None
    usable = [m for m in ok_mtimes if limit is None or m < limit]
    new = min(max(cur, max(usable)) if usable else cur, cap)
    if did in last and float(last[did]) == new:
        return False
    if new or did in last:
        last[did] = new
        return True
    return False


def _backup_roots(d: dict, scan_root: str) -> ScanRoots:
    """장비 dict 의 `scan_dirs`(devices.with_dirs 가 붙임) → (경로, 경계 날짜) 목록. 맨 앞(지금 폴더)은 뺀다."""
    out: ScanRoots = []
    for x in list(d.get("scan_dirs") or [])[1:]:
        path = os.path.join(str(d["path"]), str(x.get("name") or ""))
        if not x.get("name") or devices_mod.same_dir(path, scan_root):   # Windows 의미로 같은 폴더면 백업이 아니다(C05)
            continue
        try:
            cut = dt.date.fromisoformat(str(x.get("cutoff"))) if x.get("cutoff") else None
        except ValueError:
            cut = None
        out.append((path, cut))
    return out


def collect(cfg: dict, full: bool = False, backfill: bool = False, *, recover: bool = False,
            refresh_window_days=None, rebuild_all=None, refresh_range=None, rdl_patch: bool = False,
            progress: Optional[ProgressFn] = None, log: Optional[LogFn] = None,
            should_stop: Optional[Callable[[], bool]] = None,
            on_device: Optional[DeviceFn] = None, stats: Optional[dict] = None) -> Tuple[List[dict], List[dict], List[dict]]:
    """수집 한 번(`_collect`). **중지(`CollectCancelled`)해도 읽은 것은 잃지 않는다**(10/11) — 이미 캐시에 합친 Report · KLA Wafer 를 저장하고
    (전체 다시 만들기는 후보 캐시를 `<캐시>.rebuild` 에) 같은 일을 다시 하면 거기서 이어간다. 저장한 Report 수는 `stats["cancel_saved"]`.
    결과 HTML 은 만들지 않으므로 이전 화면은 그대로 남는다."""
    stats = stats if stats is not None else {}
    ctx: dict = {}
    try:
        return _collect(cfg, full, backfill, recover=recover, refresh_window_days=refresh_window_days, rebuild_all=rebuild_all,
                        refresh_range=refresh_range, rdl_patch=rdl_patch, progress=progress, log=log, should_stop=should_stop,
                        on_device=on_device, stats=stats, ctx=ctx)
    except (CollectCancelled, KeyboardInterrupt):
        flush = ctx.get("flush")
        if flush is not None:
            try:
                stats["cancel_saved"] = flush()
            except Exception as ex:  # noqa: BLE001 — 저장이 안 돼도 중지는 중지다(다음에 처음부터 읽을 뿐)
                _LOG.warning("중지 중 캐시 저장 실패: %s", ex)
                _say(log, f"중지하며 읽은 것을 저장하지 못했습니다 — {ex}")
        raise


def _collect(cfg: dict, full: bool, backfill: bool, *, recover: bool, refresh_window_days, rebuild_all, refresh_range, rdl_patch: bool,
             progress: Optional[ProgressFn], log: Optional[LogFn], should_stop: Optional[Callable[[], bool]],
             on_device: Optional[DeviceFn], stats: dict, ctx: dict) -> Tuple[List[dict], List[dict], List[dict]]:
    """NAS 를 읽어 (rows, dev_meta, errors) 를 돌려주고 캐시를 갱신한다. HTML 은 `write_html` 이 따로 쓴다.

    `stats` 에 dict 를 주면 단계별 경과(ms)·읽은 수·INI 왕복 수를 채워 준다(`write_html` 이 `meta.timing` 으로 박는다).
    현장에서 "어디서 시간이 가는지" 를 재는 유일한 근거다 — 값은 결과에 영향을 주지 않는다.
    `stats["cache_status"]`(ok · missing · corrupt) 와 `stats["cache_preserved"]`(손상 원본을 옮긴 경로) 도 여기로 나간다.

    모드(D60 — 인자가 None 이면 cfg 의 `refresh_window_days` · `rebuild_all` 을 쓴다):
      * `recover`: INI 를 못 찾았던 Report(`RECOVERABLE_INI`)만 수정시각과 상관없이 다시 읽는다 — 파서를 고친 뒤 옛 캐시를 되살리는 길.
      * `refresh_window_days=N`: 최근 N일 안의 Report 는 캐시에 있어도 다시 읽는다. 창 밖 이력은 손대지 않고, 다시 읽다 실패하면
        그 Report 의 이전 행을 그대로 두고 `failed` 에 재시도만 남긴다.
      * `refresh_range=("YYYY-MM-DD", "YYYY-MM-DD")`(10/5, 수집 창 '기간 다시 읽기'): 그 기간에 끝난 Report(수정시각 = 배치 종료 무렵)와
        그 기간에 시작한 KLA Wafer 만 캐시에 있어도 다시 읽는다. 기간 밖 이력은 손대지 않는다(refresh 와 같은 규칙, 끝이 있는 창).
      * `rdl_patch`(10/5 수집 창 'RDL 영역 INI 패치'): 캐시에 멀티/단일 판정이 빠진 RDL Report 가 있는 장비만 보고, 그 Report 만 다시 읽는다
        (Report · WaferInfo · RecipesInfo). KLA 와 RDL 없는 장비는 건드리지 않는다. 다른 Report 는 그대로.
      * `rebuild_all`(= `full`): 보관 기간 전부를 새 후보 캐시에 모아 `_validate_rebuild` 를 통과할 때만 교체한다.
        미접근 장비·지금 목록에 없는 장비·다시 읽다 실패한 Report 의 이전 이력은 후보로 옮긴다. 실패면 `RebuildRejected`(원 캐시 그대로)."""
    progress = progress or (lambda d, t, p: None)
    on_device = on_device or (lambda n, s, d: None)
    clock = time.perf_counter
    t0 = clock()
    started_at = dt.datetime.now().isoformat(timespec="seconds")
    cfg = config_mod.check_or_raise(cfg)   # ★ C13: 형·범위를 맞추고, 범위·경로 설정이 잘못됐으면 ConfigError — NAS 접근 0
    nas_guard.check_cfg(cfg)  # 출력·캐시가 NAS 아래면 시작조차 하지 않는다
    refresh_days, rebuild = _mode_args(cfg, full, refresh_window_days, rebuild_all)
    rng = parse_range(refresh_range) if (refresh_range and not rebuild) else None
    if rng is not None:                                   # 기간 다시 읽기 — 나열 창은 시작일부터 오늘까지, 다시 읽는 건 기간 안만
        refresh_days = max(1, (dt.date.today() - rng[0]).days + 1)
    rng_ts = (dt.datetime.combine(rng[0], dt.time()).timestamp(),
              dt.datetime.combine(rng[1] + dt.timedelta(days=1), dt.time()).timestamp()) if rng else (None, None)
    progress(0, 0, i18n.KO.COLLECT_PHASE_DEVICES)
    old_cache: Optional[dict] = None
    dirty = _Dirty()                                          # C04: 저장 이유 — 비어 있으면 캐시 파일을 건드리지 않는다
    sig = _resume_sig(cfg, rebuild, refresh_days, rng)
    resume_after: Optional[float] = None
    resumed_n = 0
    if rebuild:
        old_cache = _load_cache(cfg, log=log, dirty=dirty)   # 원 캐시는 검증 뒤 교체할 때까지 그대로 둔다
        cache = _load_resume(cfg, sig) or _empty_cache()      # 멈춘 재구축이 있으면 그 후보에서 이어간다(10/11)
        resumed_n = len(cache["reports"])
        if resumed_n:
            _say(log, f"이어하기: 멈춘 '전체 다시 만들기' 의 후보 캐시(Report {resumed_n}개)에서 이어서 읽습니다")
        cache["_status"] = old_cache.get("_status")
        if old_cache.get(_CORRUPT_KEY):
            cache[_CORRUPT_KEY] = old_cache[_CORRUPT_KEY]      # 손상 원본 보존은 _save_cache 가 한다
        dirty.add(DIRTY_REBUILD)
    else:
        cache = _load_cache(cfg, log=log, dirty=dirty)
    if sig:                                                    # 다시 읽기 · 재구축: 같은 일을 다시 하면 이미 한 것은 건너뛴다
        rs = cache.get("resume") if isinstance(cache.get("resume"), dict) else {}
        if rs.get("sig") == sig and rs.get("started") and time.time() - float(rs["started"]) < RESUME_MAX_AGE_SEC:
            resume_after = float(rs["started"])
            if not rebuild:
                _say(log, "이어하기: 멈춘 같은 다시 읽기에서 이미 다시 읽은 Report 는 건너뜁니다")
        else:
            cache["resume"] = {"sig": sig, "started": time.time()}
            dirty.add(DIRTY_RESUME)

    def save_partial() -> bool:
        """지금까지 합친 것을 저장한다 — 재구축은 후보를 `.rebuild` 에, 그 밖에는 캐시에. 저장했으면 True."""
        if not (cache["reports"] or cache.get("kla")):
            return False                                       # 읽은 것이 없으면 저장할 것도 없다(빈 캐시를 만들지 않는다)
        if rebuild:
            _save_cache(cfg, cache, resume_file=True)
            return True
        if dirty:
            sv = _save_cache(cfg, cache)
            if sv.get("preserved"):
                stats["cache_preserved"] = sv["preserved"]
            return True
        return False

    ctx["flush"] = lambda: (save_partial(), len(cache["reports"]))[1]
    ckpt = {"at": time.monotonic(), "every": CHECKPOINT_MIN_SEC}

    def checkpoint() -> None:
        """읽는 동안 가끔 캐시를 저장해 둔다 — 중지해도 잃는 것이 마지막 저장 뒤 몇십 초 분량뿐이게(10/11)."""
        if time.monotonic() - ckpt["at"] < ckpt["every"]:
            return
        t_s = time.monotonic()
        try:
            if ctx.get("advance"):
                ctx["advance"]()
            save_partial()
        except Exception as ex:  # noqa: BLE001 — 중간 저장이 안 돼도 수집은 계속한다(끝에서 다시 저장한다)
            _LOG.warning("중간 저장 실패: %s", ex)
        took = time.monotonic() - t_s
        ckpt["at"] = time.monotonic()
        ckpt["every"] = max(CHECKPOINT_MIN_SEC, took * 10)          # 캐시가 커서 저장이 오래 걸리면 그만큼 드물게(읽기 시간의 10% 이하)

    stats["cache_status"] = cache_status(cache)
    backfill = backfill or rebuild or not cache["reports"]
    seen_log: List[str] = []

    def log_seen(msg: str) -> None:                           # 건너뛴 이유(`[건너뜀] …`)를 모아 두었다가 화면의 '수집 못 한 장비' 로 쓴다
        seen_log.append(msg)
        _say(log, msg)

    devs = devices_mod.resolve_devices(cfg, log_seen, should_stop=should_stop)   # 장비 확인도 read_workers 개씩(C08) — 같은 예산, 중첩 풀 없음
    _check(should_stop)
    base = old_cache if old_cache is not None else cache
    _migrate_cursors(base, devs, log, dirty)
    _assign_device_keys(base, devs, cfg, dirty, log)          # C03: 장비마다 안정 키(d["key"]) — 캐시 대응표로 영속
    index = _DeviceIndex(devs)                                # C09: 실행 단위로 한 번만 색인
    _migrate_identity(base, index, dirty, log)                # 옛 절대 경로 키 → (안정 키|상대 경로), 한 번만
    if old_cache is not None:
        cache["eta"] = json.loads(json.dumps(old_cache.get("eta") or {}))       # 예상 시간의 근거(10/11)도 이어 간다
        cache["devices"] = json.loads(json.dumps(old_cache.get("devices") or {}))
        if old_cache.get("identity"):
            cache["identity"] = json.loads(json.dumps(old_cache["identity"]))
    stats["devices_ms"] = int((clock() - t0) * 1000)
    t1 = clock()
    window_days = (float(cfg["retention_days"]) or float(UNLIMITED_DAYS)) if rebuild else None   # 0 = 기한 없음 → 전부
    if rebuild:
        _say(log, f"전체 다시 만들기: 보관 기간 {cfg['retention_days']}일 안의 Report 를 전부 새 후보 캐시에 모읍니다"
                  f"(검증을 통과할 때만 기존 캐시 {len(old_cache['reports'])}개 항목을 바꿉니다)")
    elif backfill:
        _say(log, f"초기 수집: 최근 {cfg['backfill_days']}일 안의 Report 를 전부 읽습니다")
    if rng is not None:
        _say(log, f"기간 다시 읽기: {rng[0]} ~ {rng[1]} 에 끝난 Report 는 캐시에 있어도 다시 읽습니다(기간 밖 이력은 그대로)")
    elif refresh_days > 0 and not rebuild:
        _say(log, f"다시 읽기: 최근 {refresh_days}일 안의 Report 는 캐시에 있어도 다시 읽습니다(창 밖 이력은 그대로)")
    if recover and not rebuild:
        _say(log, f"누락 복구: 최근 {cfg['backfill_days']}일 안에서 INI 를 못 찾았던 Report 만 다시 읽습니다")
    kla_devs = [d for d in devs if d.get("kind") == "kla"]      # D73: KLA 는 Report 가 없다 — 아래에서 kla.collect_kla 로
    cam_devs = [d for d in devs if d.get("kind") != "kla"]
    rdl_patch = bool(rdl_patch) and not rebuild
    if rdl_patch:
        # 10/5 'RDL 영역 INI 패치': Report 폴더 나열도 Report 읽기도 없이, 캐시에 있는 RDL 행의 Wafer 폴더 INI 만 정확 경로로 읽는다.
        cam_devs, kla_devs = [], []
        _patch_rdl_modes(cfg, cache, devs, should_stop, log, progress, stats, dirty, tick=checkpoint)
    plan = _list_new_reports(cam_devs, cache, cfg, backfill, log, progress, on_device, should_stop, recover=recover,
                             refresh_days=0 if rebuild else refresh_days, window_days=window_days,
                             refresh_since_ts=rng_ts[0], refresh_until_ts=rng_ts[1], resume_after=resume_after)
    stats["list_ms"] = int((clock() - t1) * 1000)
    stats["list_pattern"] = sum(1 for _d, dm, _p, _k in plan if dm.get("listing") == "pattern")
    if PATTERN_LISTER is not None:                            # 패턴 나열을 쓰는 PC 에서만 — 다음 전체 나열 시각을 정하는 근거
        fl = cache.get("full_listed")
        if not isinstance(fl, dict):
            fl = cache["full_listed"] = {}
        stamp = time.time()
        for d, dm, _p, _k in plan:
            if not dm["error"] and dm.get("listing") == "full":
                fl[str(d["key"])] = stamp
                dirty.add(DIRTY_LISTING)
    t2 = clock()

    reports, last, failed = cache["reports"], cache["last_mtime"], cache["failed"]
    total = sum(len(pick) for _, _, pick, _ in plan)
    n_new, errors, dev_meta = 0, [], []
    progress(0, total, i18n.KO.COLLECT_PHASE_DEVICES)

    # ── 2차 패스: Report 를 읽어 행으로 바꾼다. NAS 왕복 지연이 대부분이라 **여러 개를 동시에 읽는다**.
    #    Report 하나가 한 작업이라 장비마다 양이 달라도 알아서 고르게 나뉜다.
    #    스레드는 **읽기만** 하고(공유 dict 를 고치지 않는다), 캐시에 넣는 일은 아래 메인 스레드가 순서대로 한다.
    done, left, left_lock, bad_in = _Counter(), {}, threading.Lock(), {}
    memo = _IniMemo()                         # 같은 WaferInfo.ini 는 이번 실행에서 한 번만 연다
    jobs = []
    for d, dm, pick, _known in plan:
        if dm["error"] or not pick:
            continue
        left[str(d["key"])] = len(pick)
        on_device(d["name"], "parsing", "")
        scan_root = os.path.join(d["path"], str(d.get("scan_dir") or cfg["scan_dir"]))
        backups = _backup_roots(d, scan_root)
        jobs.extend((d, dm, e, key, scan_root, backups) for e, key in pick)

    # D89: 레시피 파라미터 — 스냅숏이 이미 있는 Report 는 다시 읽지 않는다(rebuild · refresh 에도). 스레드는 이 집합을 읽기만 한다.
    pstore = cache.setdefault("params", params_mod.empty_store())
    if old_cache is not None and not pstore.get("snaps") and (old_cache.get("params") or {}).get("snaps"):
        pstore.update(json.loads(json.dumps(old_cache["params"])))     # rebuild 후보 캐시에도 파라미터 이력은 그대로
    want_params = bool(cfg.get("collect_params", True)) and not rdl_patch
    have_params = frozenset(pstore.get("snaps", {}))

    def read_raw(job):
        d, _dm, e, _key, scan_root, backups = job
        _check(should_stop)
        t_job = clock()
        mtime = e.stat().st_mtime
        sha = ""
        try:
            raw = nas_guard.read_bytes(e.path)                 # 한 번 읽은 바이트로 지문(SHA256)까지 — 중복 판정용 추가 읽기는 없다(C03)
            sha = hashlib.sha256(raw).hexdigest()
            rep = parse_report(e.name, _decode_report(raw))
            del raw
            pout = {} if want_params and _key not in have_params else None
            out = (job, mtime, rows_for_report(d["name"], rep, scan_root, memo, backups, pout), None, clock() - t_job, sha, pout)
        except CollectCancelled:
            raise
        except Exception as ex:  # noqa: BLE001
            out = (job, mtime, None, f"{type(ex).__name__}: {ex}", clock() - t_job, sha, None)
        return out

    def read_one(job):
        d, e = job[0], job[2]
        out = read_raw(job)
        progress(done.bump(), total, i18n.KO.COLLECT_PHASE_PARSE_FMT.format(device=d["name"], name=e.name))
        with left_lock:                       # 여러 스레드가 같이 줄이므로 잠그고 센다
            dk = str(d["key"])
            n = left.get(dk)
            n = left[dk] = (n - 1) if n is not None else None
            if out[3] is not None:
                bad_in[dk] = bad_in.get(dk, 0) + 1
            failed_any = bad_in.get(dk, 0) > 0
        if n == 0:                            # 이 장비 몫을 다 읽었다 — 실패가 섞였으면 초록이 아니라 '일부 실패'
            on_device(d["name"], "partial" if failed_any else "done", "")
        return out

    slow: List[Tuple[int, str, str]] = []
    by_dev: Dict[str, dict] = {str(d["key"]): {"ok": list(known), "blocked": []}
                               for d, dm, _pick, known in plan if not dm["error"]}
    pending_m = {str(d["key"]): len(pick) for d, dm, pick, _known in plan if not dm["error"]}     # 메인 스레드가 아직 합치지 못한 Report 수
    plan_by = {str(d["key"]): (d, dm) for d, dm, _pick, _known in plan}
    ins_reports: List[Tuple[int, str]] = []                   # 입력 순서로 되돌리기 위한 기록 — 합치는 순서는 끝나는 대로라 달라진다
    ins_failed: List[Tuple[int, str]] = []
    err_at: List[Tuple[int, dict]] = []

    def merge(idx, res) -> None:
        nonlocal n_new
        (d, _dm, e, key, _scan, _bk), mtime, rows_of, err, sec, sha, pout = res
        dk, did = str(d["key"]), str(d["id"])
        pending_m[dk] = pending_m.get(dk, 1) - 1
        _dm["read_sum_ms"] = _dm.get("read_sum_ms", 0) + int(sec * 1000)   # 병렬로 겹치는 시간의 **합**(경과시간 아님)
        _dm["read_n"] = _dm.get("read_n", 0) + 1
        slow.append((int(sec * 1000), d["name"], e.name))                # 숨긴 수집 로그 — 가장 오래 걸린 Report
        if err is None:
            prev = reports.get(key)
            revision = 1
            if prev is not None:                                     # 같은 키를 다시 읽었다 — 내용이 달라졌으면 수정본(revision), 같으면 그대로 1
                same = (prev.get("sha256") == sha) if prev.get("sha256") else abs(float(prev.get("mtime") or 0) - mtime) < 1
                revision = int(prev.get("revision") or 1) + (0 if same else 1)
                dirty.add(DIRTY_UPDATED)
            else:
                dirty.add(DIRTY_REPORTS)
                ins_reports.append((idx, key))
            reports[key] = {"mtime": mtime, "device": d["name"], "device_id": did, "device_key": dk,
                            "rel": _rel_key(e.name), "path": e.path, "sha256": sha, "revision": revision,
                            "rows": rows_of, "seen": time.time(), "parser_version": PARSER_VERSION,
                            **{f: True for f in FRESH_CHECKED}}           # 11/25: 이번에 읽으며 슬롯 · 스캔 비율 · RDL 판정을 이미 해 봤다 — 빈칸 채우기가 다시 열지 않게
            if failed.pop(key, None) is not None:
                dirty.add(DIRTY_FAILED)
            by_dev[dk]["ok"].append(mtime)
            n_new += 1
            if pout is not None and "files" in pout:            # 파일이 없어도 빈 스냅숏으로 남겨 다시 열지 않는다
                _dm["params_ms"] = _dm.get("params_ms", 0) + int(pout.get("ms") or 0)     # PC-09: Report 읽기 합 중 파라미터 몫
                _dm["params_files"] = _dm.get("params_files", 0) + int(pout.get("n") or 0)
                first = next((r for r in rows_of if not r.get("kind")), rows_of[0] if rows_of else {})
                bst = parse_dt(first.get("batch_start", ""))
                if params_mod.put(pstore, key, dev=d["name"], job=first.get("job", ""), setup=first.get("setup", ""),
                                  t=bst.strftime("%Y-%m-%d %H:%M") if bst else "", report=e.name, files=pout["files"]):
                    dirty.add(DIRTY_PARAMS)
                    stats["params_snaps"] = stats.get("params_snaps", 0) + 1
            return
        tries = int(failed.get(key, {}).get("tries", 0)) + 1
        prev = reports.get(key)                                      # 다시 읽기(refresh·recover·재시도)였다면 이전 행이 있다
        if prev is None and old_cache is not None and key in old_cache["reports"]:
            prev = reports[key] = old_cache["reports"][key]          # rebuild: 실패한 Report 는 이전 이력을 후보로 옮긴다
            ins_reports.append((idx, key))
        if key not in failed:
            ins_failed.append((idx, key))
        failed[key] = {"mtime": mtime, "tries": tries, "device_id": did, "device_key": dk, "path": e.path, "error": err,
                       "kept_rows": len(prev.get("rows") or ()) if prev else 0}
        dirty.add(DIRTY_FAILED)
        err_at.append((idx, {"device": d["name"], "path": e.path, "tries": tries, "error": err,
                             "kept_rows": failed[key]["kept_rows"]}))
        _dm["read_errors"] += 1
        if prev is not None:
            _say(log, f"[{d['name']}] {e.name}: 다시 읽기 실패 — 이전 행 {failed[key]['kept_rows']}개를 그대로 두고 다음에 재시도합니다")
        # 재시도가 남아 있으면 커서를 이 파일 앞에서 멈춰 다음 수집에 다시 읽는다
        by_dev[dk]["blocked" if tries < MAX_READ_RETRY else "ok"].append(mtime)
        if tries >= MAX_READ_RETRY:
            _say(log, f"[{d['name']}] {e.name}: {tries}번 실패해 더는 붙잡지 않습니다(오류 목록에는 남습니다)")

    def advance_finished() -> None:
        # 커서는 이 장비의 파싱이 **다 합쳐진** 뒤에만 전진 — 중간에 멈추면 다음에 같은 파일을 다시 본다(이미 합친 것은 캐시에 있어 건너뛴다)
        for dk, cur in by_dev.items():
            if pending_m.get(dk, 0) <= 0 and _advance_cursor(last, dk, cur["ok"], cur["blocked"]):
                dirty.add(DIRTY_CURSOR)

    def flush_read() -> int:
        advance_finished()
        save_partial()
        return len(reports)

    ctx["flush"] = flush_read
    ctx["advance"] = advance_finished
    # 11/25(사용자: "수집 마무리하고나서 한번만 더 재시도"): 읽다 실패한 Report 는 바로 합치지 않고 모아 두었다가 첫 패스가 끝난 뒤
    # 한 번 더 읽는다 — 잠깐 끊긴 SMB 같은 일시 오류가 다음 수집까지 '일부 실패' 로 남지 않게. 두 번째도 실패하면 그 결과(오류)를 합친다.
    # 모아 둔 동안 그 장비는 합칠 것이 남아 있어(pending_m) 커서가 이 파일을 지나가지 않는다 — 도중에 멈추면 다음 수집에서 다시 읽는다.
    held: List[Tuple[int, tuple]] = []

    def merge_first(idx, res) -> None:
        if res[3] is not None and RETRY_FAILED_ONCE:
            held.append((idx, res))
            return
        merge(idx, res)

    _run(cfg, jobs, read_one, should_stop, group=lambda j: nas_group(j[0]["path"]), on_result=merge_first, tick=checkpoint)
    if held:
        held.sort(key=lambda x: x[0])
        _say(log, f"읽지 못한 Report {len(held)}개를 한 번 더 읽습니다")
        again = _Counter()

        def read_again(item):
            job = item[1][0]
            out = read_raw(job)
            progress(again.bump(), len(held), i18n.KO.COLLECT_PHASE_RETRY_FMT.format(device=job[0]["name"], name=job[2].name))
            return out

        fixed = [0]

        def merge_again(i, res) -> None:
            fixed[0] += res[3] is None
            merge(held[i][0], res)

        _run(cfg, held, read_again, should_stop, group=lambda h: nas_group(h[1][0][0]["path"]), on_result=merge_again, tick=checkpoint)
        stats["retry_reports"], stats["retry_fixed"] = len(held), fixed[0]
        _say(log, f"한 번 더 읽기: {len(held)}개 중 {fixed[0]}개를 읽었습니다")
    # 끝나는 대로 합쳤으므로 dict 순서를 입력 순서로 되돌린다 — 읽는 스레드 수와 상관없이 결과가 같다(예전 규칙)
    for _i, k in sorted(ins_reports):
        reports[k] = reports.pop(k)
    for _i, k in sorted(ins_failed):
        failed[k] = failed.pop(k)
    errors.extend(e for _i, e in sorted(err_at, key=lambda x: x[0]))
    for d, dm, _pick, _known in plan:
        if dm["error"]:
            dev_meta.append(dm)
            continue
        on_device(d["name"], "partial" if dm["read_errors"] else "done", "")
        dev_meta.append(dm)
    advance_finished()
    _check(should_stop)
    stats["read_ms"] = int((clock() - t2) * 1000)
    if old_cache is not None and "kla" not in cache:          # rebuild 후보 캐시에도 KLA 이력은 그대로 옮긴다(아래에서 창 안만 다시 읽는다)
        cache["kla"] = json.loads(json.dumps(old_cache.get("kla") or {}))
    if kla_devs:
        for d in kla_devs:
            on_device(d["name"], "listing", "")
        ctx["flush"] = lambda: (dirty.add(DIRTY_KLA), flush_read())[1]        # 중지해도 읽은 KLA Wafer 는 저장한다
        k_meta, k_err, k_changed, k_stats = kla_mod.collect_kla(
            cfg, kla_devs, cache,
            run=lambda items, fn, path_of, on_result=None, tick=None: _run(
                cfg, items, fn, should_stop, group=lambda x: nas_group(path_of(x)), on_result=on_result, tick=tick),
            resume_after=resume_after, on_change=lambda: dirty.add(DIRTY_KLA), tick=checkpoint,
            now=dt.datetime.now(), backfill=backfill, refresh_days=0 if rebuild else refresh_days, rebuild=rebuild,
            log=lambda m: _say(log, m), progress=progress, phase=i18n.KO.COLLECT_PHASE_KLA,
            refresh_from=dt.datetime.combine(rng[0], dt.time()) if rng else None,
            refresh_until=dt.datetime.combine(rng[1] + dt.timedelta(days=1), dt.time()) if rng else None)
        if k_changed:
            dirty.add(DIRTY_KLA)
        for dm in k_meta:
            on_device(dm["name"], "error" if dm["error"] else "partial" if dm["read_errors"] else "done", dm["error"])
        dev_meta.extend(k_meta)
        errors.extend(k_err)
        stats.update(k_stats)
        _check(should_stop)
    if rdl_patch:                                             # 패치가 보지 않은 장비도 결과에는 그대로 — 경로(Report 열기)·상태가 빠지지 않게
        seen_keys = {str(dm.get("key")) for dm in dev_meta}
        for d in devs:
            if str(d["key"]) not in seen_keys:
                dev_meta.append({"name": d["name"], "id": str(d["id"]), "key": str(d["key"]), "note": d["path"],
                                 "report_dir": "" if d.get("kind") == "kla" else str(d.get("report_dir") or cfg["report_dir"]),
                                 "kind": d.get("kind", ""), "reports": 0, "found": 0, "error": "", "read_errors": 0,
                                 "recovered": 0, "refreshed": 0, "retried": 0, "kept": 0, "listing": "skipped"})
    t3 = clock()

    progress(0, 0, i18n.KO.COLLECT_PHASE_RETENTION)             # 총량 없는 단계 — 100% 로 멈춘 듯 보이지 않게(11/25 PC-12)
    # 0 = 기한 없이 보관(10/5) — 아무것도 지우지 않는다
    cutoff = (dt.datetime.now() - dt.timedelta(days=float(cfg["retention_days"]))) if cfg["retention_days"] else dt.datetime.min

    def newest_of(entry):
        ts = [parse_dt(r.get("wafer_end_time") or r.get("batch_start")) for r in entry["rows"]]
        ts = [t for t in ts if t]
        return max(ts) if ts else dt.datetime.fromtimestamp(entry.get("seen", 0))

    for k in [k for k, v in reports.items() if newest_of(v) < cutoff]:
        del reports[k]
        dirty.add(DIRTY_RETENTION)
    for k in [k for k, v in failed.items() if dt.datetime.fromtimestamp(float(v.get("mtime", 0))) < cutoff]:
        del failed[k]
        dirty.add(DIRTY_RETENTION)
    if old_cache is not None:
        carried = _carry_over(old_cache, cache, index, plan, cutoff)
        reasons = _validate_rebuild(old_cache, cache, plan, n_new + resumed_n)   # 이어하기: 앞서 읽어 둔 후보도 읽은 것으로 센다
        if reasons:
            raise RebuildRejected("전체 다시 만들기 후보를 버리고 기존 캐시를 그대로 둡니다 — " + " / ".join(reasons))
        _say(log, f"전체 다시 만들기: 새로 읽은 Report {n_new}개 · 이전 이력 이관 {carried['reports']}개"
                  f"(미접근 장비 {carried['unreachable']}대 · 목록 밖 {carried['foreign']}개) · 읽기 실패 {len(errors)}건(이전 행 유지)")
    # 장비의 경로·Report 폴더를 캐시에 남긴다 — 'HTML 만 다시 만들기'(NAS 없이)가 Report 열기 경로를 그대로 쓰게. 바뀔 때만 저장 이유가 된다
    devinfo = [{k: dm.get(k, "") for k in ("name", "key", "note", "report_dir")} for dm in dev_meta if not dm.get("error")]
    if devinfo and devinfo != cache.get("last_devices"):
        cache["last_devices"] = devinfo
        dirty.add(DIRTY_DEVICE_INFO)
    _units = int(stats.get("rdl_rows", 0)) if rdl_patch else n_new
    _total = clock() - t0
    _work = _total - (stats.get("devices_ms", 0) + stats.get("list_ms", 0)) / 1000.0
    if not rdl_patch and stats.get("read_ms"):   # PC-04: 개수당 시간은 Report 읽기 단계만 — KLA · 보관 정리 · 저장 준비는 고정 몫으로(전체 = 일한 초 + 고정 초는 그대로)
        _work = min(_work, stats["read_ms"] / 1000.0)
    if dirty and _units > 0 and not resume_after and not resumed_n:   # 예상 시간의 근거(10/11) — 이미 저장할 이유가 있는 실행에만, 이어하기로 끝낸 실행(일부만 읽음)은 빼고 남긴다
        record_eta(cache, "rebuild" if rebuild else "rdl_patch" if rdl_patch else "range" if rng else "refresh" if refresh_days > 0 else "recover" if recover
                   else "backfill" if backfill else "incremental", _units, _work, _total - _work)
    if not rebuild and not rdl_patch:                          # 11/25: 남은 옛 빈칸을 최근 것부터 정해진 초만큼 — 저장은 아래의 한 번
        stats["gaps"] = fill_gaps_budget_into(cfg, cache, devs, float(cfg.get("gap_fill_sec", GAP_FILL_SEC) or 0), log, progress, should_stop, dirty)
    if cache.pop("resume", None) is not None:                    # 끝까지 갔다 — 이어하기 표시는 거둔다
        dirty.add(DIRTY_RESUME)
    stats["cache_dirty"] = dict(sorted(dirty.reasons.items()))
    if dirty:
        progress(0, 0, i18n.KO.COLLECT_PHASE_SAVE)              # 현장 30초 넘게 걸리는 단계 — 단계 글자로 알린다(11/25 PC-12)
        saved = _save_cache(cfg, cache, drop_resume=rebuild)
        stats["cache_saved"] = True
        stats["cache_write_ms"], stats["cache_check_ms"], stats["cache_bytes"] = saved.get("write_ms", 0), saved.get("check_ms", 0), saved.get("bytes", 0)
        _say(log, f"캐시 저장 세부: 쓰기 {stats['cache_write_ms']}ms · 다시 읽어 검증 {stats['cache_check_ms']}ms · 파일 {stats['cache_bytes'] >> 20}MB")
        if saved.get("preserved"):
            stats["cache_preserved"] = saved["preserved"]
            _say(log, f"★ 손상된 캐시 원본을 보존했습니다: {saved['preserved']}")
    else:
        stats["cache_saved"] = False                            # C04: 순수 no-op — 파일의 mtime·바이트를 그대로 둔다
        _say(log, "캐시에 바뀐 것이 없어 저장을 생략합니다")
    if (cache.get("params") or {}).get("snaps"):
        stats["params_store"] = cache["params"]                 # D89: write_html(timing=stats) 이 파라미터 탭 묶음을 만든다(메타 timing 에는 넣지 않는다)
    progress(0, 0, i18n.KO.COLLECT_PHASE_ROWS)
    rows, hidden = _rows_from_cache(cache, index, cfg, stats)
    dev_meta.extend(_missed_meta(cfg, devs, seen_log))
    _mark_device_status(dev_meta, rows)
    dev_meta.extend(_out_of_scope_meta(cfg, devs))
    stats["cache_ms"] = int((clock() - t3) * 1000)
    stats.update(memo.stats())
    stats.update({"reports_found": sum(int(dm.get("found") or 0) for dm in dev_meta),
                  "reports_read": n_new, "reports_failed": len(errors), "devices": len(devs),
                  "reports_refreshed": sum(int(dm.get("refreshed") or 0) for dm in dev_meta),
                  "reports_kept": sum(int(dm.get("kept") or 0) for dm in dev_meta),
                  "mode": "rebuild" if rebuild else "rdl_patch" if rdl_patch else "range" if rng else "refresh" if refresh_days > 0 else "recover" if recover
                          else "backfill" if backfill else "incremental",
                  "read_workers": _workers(cfg, max(1, len(jobs))), "nas_groups": len({nas_group(d["path"]) for d in devs}),
                  "total_ms": int((clock() - t0) * 1000)})
    _say(log, f"새로 읽은 Report {n_new}개 · 캐시 Report {len(reports)}개 · Wafer 행 {len(rows)} · 오류 {len(errors)}건"
              f" · 캐시 저장 {'함(' + dirty.summary() + ')' if stats['cache_saved'] else '생략'}")
    if errors:                                                # 어느 장비 · 어느 파일 · 무슨 오류인지 — 숫자만으로는 원인을 알 수 없었다(10/30)
        kinds: Dict[str, int] = {}
        for e_ in errors:
            k_ = str(e_.get("error") or "").split(":", 1)[0].strip() or "알 수 없음"
            kinds[k_] = kinds.get(k_, 0) + 1
        _say(log, "  오류 종류: " + " · ".join(f"{k} {v}건" for k, v in sorted(kinds.items(), key=lambda kv: -kv[1])))
        for e_ in errors[:20]:
            _say(log, f"  오류 [{e_.get('device')}] {os.path.basename(str(e_.get('path') or ''))} — {e_.get('error')} ({e_.get('tries')}번째 시도){(' — ' + e_['hint']) if e_.get('hint') else ''}")
        if len(errors) > 20:
            _say(log, f"  … 외 {len(errors) - 20}건(app.log 의 [수집 상세] 참고)")
    _say(log, "단계별 경과: 장비 확인 {devices_ms}ms · 목록 {list_ms}ms · 읽기 {read_ms}ms"
              "(Report {reports_read}개 · INI 요청 {ini_asked}건 → 실제 {ini_unique}건, 없음 {ini_missing}) · 캐시 {cache_ms}ms"
              " · NAS {nas_groups}대 × 동시 {read_workers}개 · 이름 패턴 나열 {list_pattern}대".format(**stats))
    if hidden:
        _say(log, f"수집 범위({scope.describe(cfg)}) 밖 장비의 캐시 {hidden}행은 화면에서 제외했습니다(캐시는 그대로 둡니다)")
    stats["log"] = _collect_log(stats, dev_meta, slow, errors, started_at)
    _write_detail_log(stats["log"])                       # 10/5: 상세 로그는 app.log 에(결과 HTML 에는 넣지 않는다)
    return render_issue_rows(rows), dev_meta, errors     # 출력용 행 — issue_codes 의 사람 문장은 여기서(캐시에는 코드만, C12)


def _collect_log(stats: dict, dev_meta: List[dict], slow: List[Tuple[int, str, str]], errors: List[dict], started_at: str) -> dict:
    """수집 상세 로그(10/5 사용자 요청 — '어느 장비 · 어느 단계 · 몇 개 · 몇 초'). `_write_detail_log` 가 app.log 에 쓴다
    (처음엔 결과 HTML 에 숨겨 넣었으나 사용자 요청으로 app.log 로 옮김). 값은 결과에 영향을 주지 않는다 — 시간이 어디서 가는지 보려는 근거일 뿐이다."""
    phases = {k: stats.get(k) for k in ("devices_ms", "list_ms", "read_ms", "cache_ms", "total_ms") if k in stats}
    devs = []
    for dm in dev_meta:
        if dm.get("scope") == "out":
            continue
        devs.append({k: dm.get(k) for k in ("name", "listing", "pattern_days", "list_dev_ms", "found", "reports", "kept", "refreshed",
                                             "recovered", "retried", "read_n", "read_sum_ms", "params_ms", "params_files", "read_errors", "rows", "status", "error")
                     if dm.get(k) not in (None, "")})
    slow = sorted(slow, reverse=True)
    ver = _version_info()
    return {"kind": "collect", "version": version_text(ver), "started": started_at, "finished": dt.datetime.now().isoformat(timespec="seconds"),
            "mode": stats.get("mode"), "phases_ms": phases,
            "settings": {k: stats.get(k) for k in ("read_workers", "nas_groups", "list_pattern") if k in stats},
            "counts": {k: stats.get(k) for k in ("devices", "reports_found", "reports_read", "reports_failed", "reports_refreshed",
                                                  "reports_kept", "ini_asked", "ini_unique", "ini_missing", "recipes_info_unique", "recipes_info_found", "cache_saved",
                                                  "cache_status") if k in stats},
            "cache_dirty": stats.get("cache_dirty"),
            "devices": devs,
            "slowest_reports": [{"ms": ms, "device": n, "report": f} for ms, n, f in slow[:30]],
            "errors": [{k: e.get(k) for k in ("device", "path", "tries", "error")} for e in errors[:50]]}


def _write_detail_log(d: dict) -> None:
    """수집 상세 로그를 app.log(로거 `aoi.collect`)에 사람이 읽는 줄로 남긴다 — 장비마다 한 줄, 느린 Report, 오류까지."""
    kv = lambda o: " · ".join(f"{k}={v}" for k, v in (o or {}).items() if v not in (None, ""))
    lines = [f"[수집 상세] {d.get('kind')} · 수집기 {d.get('version') or '버전 모름'} · 모드 {d.get('mode')} · {d.get('started')} ~ {d.get('finished')}",
             f"  단계(ms): {kv(d.get('phases_ms'))}",
             f"  설정: {kv(d.get('settings'))}",
             f"  수: {kv(d.get('counts'))}",
             f"  캐시 저장 이유: {kv(d.get('cache_dirty')) or '없음'}"]
    for dv in d.get("devices") or ():
        lines.append("  장비 " + kv(dv))
    for s in d.get("slowest_reports") or ():
        lines.append(f"  느린 Report {s['ms']}ms · {s['device']} · {s['report']}")
    for e in d.get("errors") or ():
        lines.append("  오류 " + kv(e))
    _LOG.info("\n".join(lines))


def _carry_over(old: dict, cand: dict, index: _DeviceIndex, plan, cutoff: dt.datetime) -> Dict[str, int]:
    """전체 재구축(rebuild): 이번에 **보지 못한** 이력을 원 캐시에서 후보 캐시로 옮긴다 — 지우는 재구축이 아니다.

    옮기는 것: (1) 나열에 실패한(접근 못 한) 장비와 **파일이 하나도 안 보인 장비**(빈 폴더로 보이는 SMB 오류를 정상과 구분할 수 없다)의
    항목·커서 전부, (2) 지금 장비 목록에 없는 장비(범위 밖·이름 바뀜)의 항목·커서.
    옮기지 않는 것: 나열에 성공해 파일이 보인 장비의 항목 — NAS 에 지금 있는 파일은 이미 새로 읽었고(실패분은 읽기 루프가 옮겼다),
    NAS 에서 사라진 파일의 이력은 후보에 넣지 않는다(재구축은 '지금 NAS 에 있는 것' 을 기준으로 다시 세우는 길이다.
    이력을 남기며 다시 읽으려면 `refresh_window_days` 를 쓴다). 보관 기간 밖 항목은 어차피 지운다."""
    listed_ok = {str(d["key"]) for d, dm, _p, _k in plan if not dm["error"] and dm.get("found")}
    unreachable = {str(d["key"]) for d, dm, _p, _k in plan if dm["error"] or not dm.get("found")}
    out = {"reports": 0, "unreachable": 0, "foreign": 0}
    for key, entry in old["reports"].items():
        if key in cand["reports"]:
            continue
        dev = _cache_device(entry, index, str(entry.get("path") or ""))
        dk = str(dev["key"]) if dev else str(entry.get("device_key") or "")
        if dk in listed_ok:
            continue
        if entry.get("rows") and _entry_newest(entry) < cutoff:
            continue
        cand["reports"][key] = entry
        out["reports"] += 1
        out["unreachable" if dk in unreachable else "foreign"] += 1
    out["unreachable"] = len({str(entry.get("device_key")) for entry in cand["reports"].values()
                              if str(entry.get("device_key")) in unreachable})
    for dk, cur in old["last_mtime"].items():
        if str(dk) not in listed_ok and str(dk) not in cand["last_mtime"]:
            cand["last_mtime"][str(dk)] = cur
    for key, f in (old.get("failed") or {}).items():
        if key not in cand["failed"] and str(f.get("device_key") or f.get("device_id")) not in listed_ok:
            cand["failed"][key] = f
    return out


def _entry_newest(entry: dict) -> dt.datetime:
    ts = [parse_dt(r.get("wafer_end_time") or r.get("batch_start")) for r in entry.get("rows") or ()]
    ts = [t for t in ts if t]
    return max(ts) if ts else dt.datetime.fromtimestamp(float(entry.get("seen", 0) or 0))


def _validate_rebuild(old: dict, cand: dict, plan, n_new: int) -> List[str]:
    """후보 캐시를 원 캐시 자리에 놓아도 되는가. 이유 목록이 비어 있으면 통과.

    거부하는 경우(이력 소실을 막는 최소 조건): 장비를 하나도 나열하지 못했는데 원 캐시에는 이력이 있다 /
    Report 를 찾았는데 하나도 읽지 못했다(NAS·파서가 통째로 깨진 상황) / 원 캐시에 있던 장비가 후보에서 통째로 사라졌다."""
    reasons: List[str] = []
    listed_ok = [d for d, dm, _p, _k in plan if not dm["error"]]
    found = sum(len(pick) for _d, _dm, pick, _k in plan)
    if old["reports"] and not listed_ok:
        reasons.append("장비를 하나도 나열하지 못했습니다")
    if found and not n_new:
        reasons.append(f"Report {found}개를 찾았지만 하나도 읽지 못했습니다")
    def dev_of(e):
        return str(e.get("device_key") or e.get("device_id") or "")

    old_ids = {dev_of(e) for e in old["reports"].values() if dev_of(e)}
    new_ids = {dev_of(e) for e in cand["reports"].values() if dev_of(e)}
    lost = sorted(old_ids - new_ids)
    if lost:
        names = {str(d["key"]): str(d["name"]) for d in listed_ok}
        # 나열에 성공했고 파일이 하나도 없던 장비(NAS 에서 정리됨)는 소실이 아니라 현실이다 — 찾은 파일이 있는데 항목이 없는 경우만 거부
        found_by = {str(d["key"]): len(pick) for d, _dm, pick, _k in plan}
        lost = [i for i in lost if found_by.get(i, 0)]
        if lost:
            reasons.append("이력이 통째로 사라진 장비: " + ", ".join(names.get(i, i) for i in lost))
    return reasons


def _mark_device_status(dev_meta: List[dict], rows: List[dict]) -> None:
    """장비마다 '접근 못 함 / 일부 Report 실패 / 데이터 없음 / 정상' 을 적는다 — 화면과 완료 안내가 구분해 보여 준다.

    '읽기가 끝났다' 와 '성공했다' 는 다르다: Report 가 전부 깨진 장비를 초록으로 칠하면 안 된다."""
    n_rows: Dict[str, int] = {}
    for r in rows:
        n_rows[str(r.get("device"))] = n_rows.get(str(r.get("device")), 0) + 1
    for dm in dev_meta:
        dm["rows"] = n_rows.get(str(dm["name"]), 0)
        dm["status"] = (DEV_UNREACHABLE if dm.get("error") else DEV_PARTIAL if dm.get("read_errors")
                        else DEV_NO_DATA if not dm["rows"] else DEV_OK)


def _missed_meta(cfg: dict, devs: List[dict], seen_log: List[str]) -> List[dict]:
    """수집 범위 안인데 이번에 접근하지 못해 건너뛴 장비 — 화면이 '수집 실패' 로 알린다(예전엔 로그 한 줄뿐이라 조용히 빠졌다).
    이미 한 장비 확인의 결과만 쓰고 NAS 에는 접근하지 않는다."""
    out = []
    for name, why in devices_mod.missed_in_scope(cfg, devs, seen_log).items():
        out.append({"name": name, "note": "", "reports": 0, "found": 0, "error": why, "read_errors": 0, "recovered": 0,
                    "refreshed": 0, "retried": 0, "kept": 0, "listing": "skipped", "missed": True})
    return out


def _out_of_scope_meta(cfg: dict, devs: List[dict]) -> List[dict]:
    """화면에 '수집 안 함' 으로 보여 줄 장비들. devices.csv 텍스트만 읽고 NAS 에는 접근하지 않는다."""
    if scope.unrestricted(cfg):
        return []
    path = cfg.get("devices_csv") or ""
    if not path or not os.path.isfile(path):
        return []
    try:
        rows_csv = devices_mod.read_devices_csv(path)
    except Exception:  # noqa: BLE001 - 목록 표시는 부가 기능이라 실패해도 수집 결과를 막지 않는다
        return []
    live = {str(d["name"]) for d in devs}
    return [{"name": s["name"], "note": s.get("note", ""), "scope": "out",
             "reports": 0, "found": 0, "error": ""}
            for s in devices_mod.skipped_by_scope(rows_csv, cfg) if s["name"] and s["name"] not in live]


# ----------------------------------------------------------------------------- output
def version_text(ver: Optional[dict] = None) -> str:
    """로그용 수집기 버전 — `9be6d0d (main)`. 모르면 빈 값(10/5: 로그에 수집기 버전도 남긴다)."""
    ver = _version_info() if ver is None else ver
    sha = str(ver.get("sha") or "")[:7]
    return f"{sha} ({ver.get('branch')})" if sha and ver.get("branch") else sha


def _version_info() -> dict:
    try:
        from .utils import updater  # 지연 import: 업데이터가 없어도 수집은 돌아야 한다

        return updater.current_version() or {}
    except Exception:  # noqa: BLE001
        return {}


def _embed_rows(rows: List[dict], cols: Sequence[str] = OUT_COLS) -> dict:
    """HTML 에 박을 형태로 접는다 — `POOLED_COLS` 는 문자열 풀의 번호로 바꾼다.

    장비 30대 × 보관 90일이면 행이 십수만 개다. 장비명·Job·Setup·Report 이름·상태 문구는 행마다
    같은 값이 되풀이되므로 그대로 두면 HTML 이 수십 MB 가 된다. 풀로 접으면 그 반복이 사라진다.
    (CSV 는 사람이 읽는 파일이라 접지 않는다 — `_write_csv` 는 원래 문자열을 그대로 쓴다.)
    `cols` 를 주면 그 열만 담는다(LOT 추적 배포판 — 행을 복사하지 않고 접을 때 고른다)."""
    pool: List[str] = []
    index: Dict[str, int] = {}
    spec = [(c, c in POOLED_COLS) for c in cols]
    out = []
    for r in rows:
        g = r.get
        row = []
        for c, pooled in spec:
            v = g(c, "")
            if pooled:
                v = "" if v is None else (v if type(v) is str else str(v))
                i = index.get(v)
                if i is None:
                    i = index[v] = len(pool)
                    pool.append(v)
                row.append(i)
            else:
                row.append(str(v or ""))
        out.append(row)
    return {"cols": list(cols), "pooled": [c for c in cols if c in POOLED_COLS],
            "pool": pool, "rows": out}


#: `write_html(..., warnings=[])` 에 쌓이는 부가 산출물 경고의 종류 — CSV 가 잠겨 있어(Excel) 못 쓴 경우.
WARN_CSV = "csv"
MB = 1024 * 1024


def _payload(emb: dict, meta: dict) -> str:
    """접힌 행 + meta → HTML 에 박을 JSON 문자열. `<` → `\\u003c` 는 JSON 으로는 같은 문자열이면서 HTML 파서가 `</script>` 도,
    `<!--<script` 의 '이중 이스케이프' 상태(데이터 뒤 화면 스크립트까지 삼켜 파일이 열리지 않는다 — JS-05)도 보지 못하게 한다."""
    return _payload_join(_emb_json(emb), meta)


def _emb_json(emb: dict) -> str:
    """접힌 행(meta 없이)의 JSON — 수집 끝 HTML 여러 장이 같은 행이면 한 번만 만든다(`HtmlPrep`)."""
    return json.dumps(emb, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def _payload_join(emb_json: str, meta: dict) -> str:
    """`json.dumps({**emb, "meta": meta})` 와 바이트까지 같다 — 키 순서(cols · pooled · pool · rows · meta)와 구분자가 같고,
    `<` 이스케이프(JS-05)는 글자 하나 단위라 두 조각으로 나눠도 같다."""
    m = json.dumps(meta, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return f'{emb_json[:-1]},"meta":{m}}}' if len(emb_json) > 2 else f'{{"meta":{m}}}'


GZIP_LEVEL = 6


def _gzip64(payload: str) -> str:
    """배포판(LOTD-04 · PP-06)의 `#embedded` 내용 — JSON 을 gzip(6) 으로 접어 base64 글자로(실데이터 LOT 106 → 16MB). 화면 로더는
    'H4sI'(gzip 머리의 base64)로 시작하면 브라우저 내장 DecompressionStream 으로 편다. base64 에는 `<` 가 없어 스크립트 태그 안전도 그대로.
    mtime=0 — 같은 데이터면 같은 바이트."""
    return base64.b64encode(gzip.compress(payload.encode("utf-8"), compresslevel=GZIP_LEVEL, mtime=0)).decode("ascii")


def _wafer_key(r: dict) -> str:
    """같은 자재일 수 있는 행을 묶는 열쇠 — Wafer ID 의 영숫자만 대문자로. 화면의 자재 키(`matKey` = Job 묶음|Report 파일명의 Lot|Wafer)는
    이 값을 그대로 포함하므로 이 열쇠로 모은 행은 **항상 상위집합**이다(Lot 은 파일명에서 오므로 행의 Lot 으로 좁히면 놓친다 — 30일치 실측).
    합성 행 · LoadPort/Slot 자리표시는 자재가 아니다(전부 한 열쇠로 묶여 버린다)."""
    if r.get("kind") or _is_placeholder(r):
        return ""
    return _NON_ALNUM_RE.sub("", str(r.get("wafer_id") or "").upper())


_NON_ALNUM_RE = re.compile(r"[^A-Z0-9]")


def _row_day(r: dict, memo: Dict[str, str]) -> str:
    raw = str(r.get("batch_start") or r.get("wafer_start_time") or "")
    if raw not in memo:
        d = parse_dt(raw)
        memo[raw] = d.date().isoformat() if d else ""
    return memo[raw]


def rows_for_range(rows: List[dict], day_from: str = "", day_to: str = "", *,
                   days: Optional[List[str]] = None) -> Tuple[List[dict], str, str]:
    """결과 HTML 을 기간으로 만들 때(10/5) 넣을 행 → (행, 실제 첫날, 실제 끝날). 빈 값은 '처음부터' · '끝까지'.

    날짜는 행의 배치 시작일(없으면 Wafer 시작일) — 한 Report 의 행은 함께 들어간다. 기간 안 행에 더해 **맥락**을 넣는다:
    기간 앞뒤 하루치(자정을 넘는 배치 · 에러 후 대기), 같은 (장비, Report 이름) 행, 기간 안 Wafer 의 **앞선 시도 전부**
    (Rescan 은 같은 자재의 앞선 시도가 PASS 였는지로 정한다 — D63, 기간 제한 없음). 화면은 `meta.range.from~to` 밖의 날을
    그리지 않으므로 맥락 행은 계산에만 쓰인다 → 각 날의 장비-일 값이 전부 담은 파일과 같다(가드 `test_html_range.py`).
    원래 행 순서를 지킨다 — 화면 모델의 동점 처리가 입력 순서를 따른다(9/23 실측). 날짜를 모르는 행은 끝을 정하지 않았을 때만 넣는다."""
    picked, lo, hi = _range_pick(rows, day_from, day_to, days)
    return (list(rows) if picked is None else [rows[i] for i in picked]), lo, hi


def _row_days(rows: List[dict]) -> List[str]:
    """행마다 날짜(`_row_day`) — 한 번만 계산해 기간 자르기 · 가진 날짜가 같이 쓴다(PH-03)."""
    memo: Dict[str, str] = {}
    return [_row_day(r, memo) for r in rows]


def _range_pick(rows: List[dict], day_from: str, day_to: str,
                days: Optional[List[str]] = None) -> Tuple[Optional[List[int]], str, str]:
    """`rows_for_range` 의 본체 → (고른 행 번호(원래 순서) — None 이면 전부, 첫날, 끝날). `days` = `_row_days(rows)`(없으면 여기서)."""
    rd = _row_days(rows) if days is None else days
    known = sorted({d for d in rd if d})
    if not known:
        return None, "", ""
    lo = max(day_from or known[0], known[0])
    hi = min(day_to or known[-1], known[-1])
    if not day_from and not day_to:
        return None, known[0], known[-1]
    if lo > hi:
        return [], lo, hi
    d0 = (dt.date.fromisoformat(lo) - dt.timedelta(days=1)).isoformat()
    d1 = (dt.date.fromisoformat(hi) + dt.timedelta(days=1)).isoformat()
    open_end = not day_to
    inn = [(d0 <= d <= d1) if d else open_end for d in rd]
    if all(inn):
        return None, lo, hi                         # 기간이 데이터 전부를 덮는다 — 맥락 찾기 없이 그대로(순서 같음)
    reps = set()
    keys = set()
    for r, i in zip(rows, inn):
        if i:
            reps.add((r.get("device"), r.get("report")))
            k = _wafer_key(r)
            if k:
                keys.add(k)
    picked = []
    for n, (r, d, i) in enumerate(zip(rows, rd, inn)):
        if i or (r.get("device"), r.get("report")) in reps or (d and d < d0 and _wafer_key(r) in keys):
            picked.append(n)
    return picked, lo, hi


_ALL_COLS = operator.itemgetter(*OUT_COLS)


class HtmlPrep:
    """수집이 끝난 뒤 같은 행으로 HTML 을 여러 장(수집 HTML · LOT 배포 · 전체 배포) 만들 때 한 번만 하는 준비(PH-01 · PP-07):
    템플릿 읽기 · 행마다 날짜 · 가진 날짜 · 같은 행 묶음의 접기와 JSON · 파라미터 Job 묶음(PH-02). **결과 바이트는 준비 없이 만든 것과 같다**
    (가드 `test_html_prep.py`). 같은 `rows` 리스트(같은 객체)에만 쓴다 — 다른 리스트로 부르면 `write_html` 이 무시한다.

    `book`(12/22, `html_prep` 이 넣는다)이 있으면 지난 수집이 남긴 날짜 조각 · Job 조각을 이어 붙인다(`_parts_data`) — 담기는 행 · meta 는 같고 모양만 다르다.
    `plain` 이면 파라미터를 예전 계산(`params_plain`)으로 만든다."""

    def __init__(self, rows: List[dict], *, book: Optional["pieces_mod.Book"] = None, plain: bool = False):
        self.rows = rows
        self.book = book
        self.plain = plain
        self.days = _row_days(rows)
        self.known = sorted({d for d in self.days if d})
        self.tpl: Optional[str] = None
        self.emb: Dict[tuple, str] = {}             # (lot_only, 고른 행) → 접힌 행 JSON(meta 없이)
        self.params: Dict[tuple, dict] = {}         # params.build_meta 의 Job 묶음 기억
        self._rinfo: Optional[dict] = None          # 파라미터 비교의 Report → (Lot, Scanresult 폴더) — 전체 행에서 한 번
        self._by_day: Optional[Dict[str, List[int]]] = None
        self._prints: Dict[str, str] = {}           # 날짜 → 그날 행 내용의 지문

    def report_info(self) -> dict:
        if self._rinfo is None:
            self._rinfo = params_report_info(self.rows)
        return self._rinfo

    def by_day(self) -> Dict[str, List[int]]:
        """날짜(모르면 '') → 행 번호(원래 순서)."""
        if self._by_day is None:
            self._by_day = {}
            for i, d in enumerate(self.days):
                self._by_day.setdefault(d, []).append(i)
        return self._by_day

    def day_print(self, day: str) -> str:
        """그날 행 전부(모든 열 · 순서)의 지문 — 값이 하나라도 다르면 다르다. marshal 2판은 같은 값이면 늘 같은 바이트(참조 표시가 없다)."""
        got = self._prints.get(day)
        if got is None:
            rows = [self.rows[i] for i in self.by_day()[day]]
            try:
                vals = list(map(_ALL_COLS, rows))
            except KeyError:                        # 옛 행은 열이 모자랄 수 있다 — 접을 때와 같이 빈 값으로
                vals = [tuple([g(c, "") for c in OUT_COLS]) for g in (r.get for r in rows)]
            got = self._prints[day] = pieces_mod.digest(marshal.dumps(vals, 2))
        return got

    def close(self) -> None:
        """이 수집의 HTML 을 다 만들었다 — 조각을 남긴다."""
        if self.book is not None:
            self.book.save(last=True)

    def template(self) -> str:
        if self.tpl is None:
            from .utils import paths
            self.tpl = nas_guard.read_text(paths.template_path())
        return self.tpl


def _code_print() -> Tuple[str, str]:
    """조각을 만드는 코드의 지문(행, 파라미터) — 코드가 바뀌면 조각을 전부 다시 만든다. 판 번호를 손으로 올리는 일을 잊을 수 없게 소스 글로 잰다."""
    row = "".join(inspect.getsource(f) for f in (_embed_rows, _emb_json, _gzip64)) + repr((POOLED_COLS, GZIP_LEVEL))
    par = nas_guard.read_text(params_mod.__file__)
    return pieces_mod.digest(row.encode("utf-8")), pieces_mod.digest(par.encode("utf-8"))


def html_prep(cfg: dict, rows: List[dict], log: Optional[LogFn] = None) -> HtmlPrep:
    """수집 끝 HTML 들의 준비 — 지난 수집이 남긴 조각을 열어 바뀐 날 · 바뀐 Job 만 다시 계산하게 한다(12/22). 조각을 못 쓰면(파일 오류 · 대조에서
    달랐던 판) 예전처럼 전부 계산한다."""
    try:
        book = pieces_mod.Book(cfg, pieces_mod.digest(*(c.encode() for c in _code_print())))
    except Exception as e:  # noqa: BLE001 - 빠르게 하는 장치가 수집을 막지 않는다
        soft_fail("pieces.open", e)
        return HtmlPrep(rows)
    if not book.path:
        return HtmlPrep(rows)
    if book.off:                                    # 조용히 느려지지 않게 수집마다 센다
        soft_fail("pieces.off", None, book.off)
        _say(log, f"결과 HTML: 조각 계산을 꺼 둠 — 처음부터 계산합니다({book.off})")
        return HtmlPrep(rows, plain=True)
    return HtmlPrep(rows, book=book)


def _parts_data(prep: HtmlPrep, picked: Optional[List[int]], lot_only: bool, meta: dict,
                snaps: Optional[dict], store: dict, trial: bool, st: dict, t_html: float) -> Tuple[List[str], int, str]:
    """`#embedded` 에 넣을 글(조각 모양, `pieces.MAGIC`)을 여러 토막으로 → (토막들, 담은 행 수, 로그 한마디). `meta["params"]` 도 여기서 채운다.

    담는 행은 `picked`(None = 전부)에서 LOT 배포판이면 합성 행을 뺀 것 — 예전 모양과 같은 행 · 같은 순서다. 그날 행이 **전부** 들어가는 날은 하루 조각을
    쓰고(수집 HTML 과 전체 배포가 같은 조각을 나눠 쓴다), 일부만 들어가는 날(기간 밖 맥락 행 — `_range_pick`)의 행은 모아서 한 조각으로 그때그때 만든다."""
    book, rows = prep.book, prep.rows
    row_code, par_code = _code_print()
    made0, kept0 = dict(book.made), dict(book.kept)
    if snaps is not None:
        t = time.perf_counter()
        memo = pieces_mod.JobMemo(book, par_code)
        meta["params"] = params_mod.build_meta({"blobs": store.get("blobs", {}), "snaps": snaps}, sort_key=devices_mod.sort_key, job_memo=memo,
                                               report_info=prep.report_info())
        st["params"] = time.perf_counter() - t
    t = time.perf_counter()
    cols = LOT_ONLY_COLS if lot_only else OUT_COLS
    by_day = prep.by_day()
    if lot_only:
        by_day = {d: [i for i in ix if not rows[i].get("kind")] for d, ix in by_day.items()}
    place = None                                    # 행 번호 → 담은 뒤의 자리(그대로면 None)
    chosen = by_day
    if picked is not None:
        chosen = {}
        for i in picked:
            chosen.setdefault(prep.days[i], []).append(i)
        if lot_only:
            chosen = {d: [i for i in ix if not rows[i].get("kind")] for d, ix in chosen.items()}
    if picked is not None or lot_only:
        place = {i: k for k, i in enumerate(sorted(i for ix in chosen.values() for i in ix))}
    code = pieces_mod.digest(row_code.encode(), "\t".join(cols).encode(), b"lot" if lot_only else b"")
    fold = lambda ix: _gzip64(_emb_json(_embed_rows([rows[i] for i in ix], cols)))
    parts, texts, rest, whole = [], [], [], {}
    total = 0
    for d in sorted(chosen):
        ix = chosen[d]
        if not ix:
            continue
        total += len(ix)
        if len(ix) != len(by_day[d]):
            rest += ix
            continue
        key = pieces_mod.digest(code.encode(), prep.day_print(d).encode())
        text = book.get(pieces_mod.ROWS, key)
        if text is None:
            t1 = time.perf_counter()
            text = fold(ix)
            book.put(pieces_mod.ROWS, key, text, time.perf_counter() - t1)
        parts.append(ix)
        texts.append(text)
        whole[d] = text
    if rest:
        rest.sort()
        parts.append(rest)
        texts.append(fold(rest))
    seats = parts if place is None else [[place[i] for i in ix] for ix in parts]
    if trial:
        _trial_check(prep, whole, chosen, cols, snaps, store, par_code)
    head = {"cols": list(cols), "pooled": [c for c in cols if c in POOLED_COLS], "n": total,
            "parts": [pieces_mod.runs_of(ix) for ix in seats], "meta": meta}
    if meta["timing"]:
        meta["timing"]["html_ms"] = int((time.perf_counter() - t_html) * 1000)
    out = [pieces_mod.MAGIC, "\n", _emb_json(head)]
    for x in texts:
        out += ("\n", x)
    st["json"] = time.perf_counter() - t
    new = lambda k: book.made[k] - made0[k]
    say = " · 새로 계산: " + " · ".join(f"{name} {new(k)}/{new(k) + book.kept[k] - kept0[k]}" for k, name in
                                       ((pieces_mod.ROWS, "날짜"), (pieces_mod.JOB, "Job")) if new(k) + book.kept[k] - kept0[k])
    return out, total, say


def _trial_check(prep: HtmlPrep, whole: Dict[str, str], chosen: Dict[str, List[int]], cols: Sequence[str], snaps: Optional[dict], store: dict,
                 par_code: str) -> None:
    """처음 `pieces.TRIAL_DAYS` 일 동안 수집마다 한 번 — 조각 몇 개를 예전 계산으로도 만들어 대조한다. 다르면 `pieces.Mismatch`(부르는 쪽이 조각을 끄고
    예전 계산으로 만든다). 전부를 매번 대조하면 빨라지는 것이 없으므로 정해진 시간만큼씩 지난번 다음 것부터 이어서 본다(`head` 의 job_at · day_at)."""
    book = prep.book
    book.checked = True
    n_day = n_job = 0
    t0 = time.perf_counter()

    def after(keys: List[str], last: str) -> List[str]:
        k = bisect.bisect_right(keys, last)
        return keys[k:] + keys[:k]

    t = time.perf_counter()
    for d in after(sorted(whole), str(book.head.get("day_at") or "")):
        if n_day and time.perf_counter() - t > pieces_mod.TRIAL_DAY_SEC:
            break
        want = pieces_mod.piece_rows(_embed_rows([prep.rows[i] for i in chosen[d]], cols))
        if pieces_mod.piece_rows(pieces_mod.unpack_piece(whole[d])) != want:
            raise pieces_mod.Mismatch(f"날짜 조각 {d}")
        book.head["day_at"], n_day = d, n_day + 1
    if snaps:
        t = time.perf_counter()
        by_job: Dict[str, dict] = {}
        for k, s in snaps.items():
            if s.get("job") and s.get("f"):
                by_job.setdefault(params_mod.job_key(s["job"]), {})[k] = s
        blobs, info = store.get("blobs", {}), prep.report_info()
        for jk in after(sorted(by_job), str(book.head.get("job_at") or "")):
            if n_job and time.perf_counter() - t > pieces_mod.TRIAL_JOB_SEC:
                break
            one = {"blobs": blobs, "snaps": by_job[jk]}
            kept = dict(book.kept)
            fast = params_mod.build_meta(one, sort_key=devices_mod.sort_key, job_memo=pieces_mod.JobMemo(book, par_code), report_info=info)
            book.kept = kept                         # 대조하느라 꺼낸 것은 로그 숫자에 넣지 않는다
            if fast != params_plain.build_meta(one, sort_key=devices_mod.sort_key, report_info=info):
                raise pieces_mod.Mismatch(f"파라미터 Job {jk}")
            book.head["job_at"], n_job = jk, n_job + 1
    book.changed = True                              # 어디까지 봤는지 남긴다
    logging.getLogger("aoi.pieces").info("조각 대조: 날짜 %d · Job %d 모두 같음 · %.1f초(%s 부터 %d일 동안)", n_day, n_job,
                                         time.perf_counter() - t0, book.head.get("since"), pieces_mod.TRIAL_DAYS)


REPLACE_TRIES = 6          # 공유 폴더(out_dir)에 쓸 때 교체를 몇 번 시도할지 — 백신 · 동기화 프로그램이 잠깐 잡은 파일(publish._write_text 와 같은 수)
REPLACE_WAIT_SEC = 1.0


def range_name(output_name: str, day_from: str, day_to: str) -> str:
    """기간을 고른 HTML 의 파일 이름 — `AOI_capacity_2026-08-01~2026-09-30.html`. 수집 뒤 기본 HTML(최근 html_days 일)은 원래 이름."""
    stem, ext = os.path.splitext(output_name)
    return f"{stem}_{day_from}~{day_to}{ext or '.html'}"


def params_report_info(rows: Iterable[dict]) -> Dict[Tuple[str, str], Tuple[str, str]]:
    """파라미터 비교(12/12)가 쓰는 Report 마다의 (Lot, Scanresult 폴더) — {(장비, Report 이름): (Lot, 폴더)}.
    파라미터는 INI 를 찾은(EXACT) 첫 Wafer 폴더에서 읽으므로 그 행의 Lot · 폴더를 쓴다. 폴더는 백업에서 찾았으면 그 이름
    (`FOUND_IN_BACKUP`), 아니면 '' (지금 Scanresult). EXACT 행이 없으면 첫 Lot 이 있는 행의 Lot(폴더 '')."""
    out: Dict[Tuple[str, str], Tuple[str, str]] = {}
    exact = set()
    for r in rows:
        if r.get("kind"):
            continue
        k = (str(r.get("device") or ""), str(r.get("report") or ""))
        if not k[1] or k in exact:
            continue
        lot = str(r.get("lot") or "")
        if r.get("ini_match") == "EXACT":
            codes = dict((c, a) for c, a in parse_issue_codes(r.get("issue_codes")))
            out[k] = (lot, (codes.get(ISSUE_FOUND_IN_BACKUP) or [""])[0])
            exact.add(k)
        elif k not in out and lot:
            out[k] = (lot, "")
    return out


def params_for_range(store: dict, r_from: str = "", r_to: str = "", *, memo: Optional[dict] = None,
                     report_info: Optional[dict] = None) -> dict:
    """파라미터 탭 묶음(D89) — 기간 끝날까지의 스냅숏으로(그날 기준 '가장 최근' 값), Job 은 기간 안에 한 번이라도 돈 것만(HTML 크기).
    12/12: 스냅숏은 기간 안의 것 전부(장비 → LOT 비교) + (Job, 장비)마다 기간 직전 1개(기간 안에 안 돈 장비의 '지금' 값) —
    캐시는 보관 기간과 무관하게 쌓이므로 기간 밖 옛 스냅숏까지 담으면 HTML 이 달마다 커진다(12/12 검토: 90일 저장소 → 30일 HTML 6.6MB → 4.5MB).
    `report_info`(`params_report_info`)가 Lot · Scanresult 폴더를 붙인다."""
    return params_mod.build_meta({"blobs": store.get("blobs", {}), "snaps": params_snaps(store, r_from, r_to)}, sort_key=devices_mod.sort_key,
                                 job_memo=memo, report_info=report_info)


def params_snaps(store: dict, r_from: str = "", r_to: str = "") -> dict:
    """`params_for_range` 가 담는 스냅숏."""
    snaps = {k: s for k, s in store.get("snaps", {}).items() if not r_to or (s.get("t") or "")[:10] <= r_to}
    if r_from:
        live = {params_mod.job_key(s.get("job") or "") for s in snaps.values() if (s.get("t") or "")[:10] >= r_from}
        before: Dict[Tuple[str, str], Tuple[str, str, str]] = {}
        keep = {}
        for k, s in snaps.items():
            jk = params_mod.job_key(s.get("job") or "")
            if jk not in live:
                continue
            if (s.get("t") or "")[:10] >= r_from:
                keep[k] = s
            else:
                o = before.get((jk, s.get("dev", "")))
                cand = (s.get("t") or "", s.get("report") or "", k)
                if o is None or cand > o:
                    before[(jk, s.get("dev", ""))] = cand
        for _t, _r, k in before.values():
            keep[k] = snaps[k]
        snaps = keep
    return snaps


def _whole_data(prep: HtmlPrep, rows: List[dict], ekey: tuple, meta: dict, compress: bool, st: dict, t_html: float) -> Tuple[List[str], Optional[float]]:
    """`#embedded` 에 넣을 글(예전 모양 — JSON 한 덩이, `compress` 면 gzip+base64) → ([글], 압축에 걸린 초 | None)."""
    emb_json = prep.emb.get(ekey)
    st["fold"] = st["json"] = 0.0
    if emb_json is None:                           # 접힌 dict 는 곧 문자열이 된다 — 큰 참조를 들지 않는다(C07)
        t_st = time.perf_counter()
        emb = _embed_rows(rows, LOT_ONLY_COLS if ekey[0] else OUT_COLS)
        st["fold"] = time.perf_counter() - t_st
        t_st = time.perf_counter()
        emb_json = prep.emb[ekey] = _emb_json(emb)
        del emb
        st["json"] = time.perf_counter() - t_st
    if meta["timing"]:
        meta["timing"]["html_ms"] = int((time.perf_counter() - t_html) * 1000)   # 템플릿 읽기 + 접기까지(쓰기 전)
    t_st = time.perf_counter()
    data = _payload_join(emb_json, meta)
    st["json"] += time.perf_counter() - t_st
    if not compress:
        return [data], None
    t_zip = time.perf_counter()
    return [_gzip64(data)], time.perf_counter() - t_zip


def write_html(cfg: dict, rows: List[dict], dev_meta: List[dict], errors: List[dict], started: float, *,
               mode: str = "auto", log: Optional[LogFn] = None, progress: Optional[ProgressFn] = None,
               timing: Optional[dict] = None, warnings: Optional[List[dict]] = None,
               day_from: str = "", day_to: str = "", params_store: Optional[dict] = None,
               lot_only: bool = False, out_dir: str = "", out_name: str = "", prep: Optional["HtmlPrep"] = None,
               compress: bool = False, stages: Optional[dict] = None, meta_extra: Optional[dict] = None) -> str:
    """template.html 에 데이터를 넣어 출력 폴더에 HTML 한 장을 쓴다(분할 없음).

    `compress`(11/25 LOTD-04 · PP-06): 데이터를 gzip+base64 로 접어 담는다(`_gzip64`) — 공유 폴더 배포판(publish.py)만 켠다.
    로컬 결과 HTML 은 그대로 JSON(내 PC 에선 읽기가 빨라 이득이 없다). 화면 로더는 두 형식을 다 읽는다.

    `prep`(`HtmlPrep(rows)`, 같은 `rows` 객체로 만든 것)을 주면 수집 끝에 여러 장을 만들 때 같은 준비를 되풀이하지 않는다 — 결과 바이트는 같다.

    `lot_only`(10/27, 공유 발행 시험): LOT 추적 탭만 보이는 한 장 — 기간을 안 주면 가진 데이터 전부, 파라미터 · 레시피 묶음 · LOT 추적이 안 쓰는 열은 담지 않고
    CSV 도 쓰지 않는다. `out_dir`·`out_name` 을 주면 그 로컬 폴더·이름으로 쓴다(NAS 아래면 거부).

    `params_store`(캐시 `params`, D89)를 주거나 `timing["params_store"]`(collect 가 넣는다)가 있으면 파라미터 탭 묶음(`meta.params`)도 담는다.

    `day_from`·`day_to`(YYYY-MM-DD) 를 주면 그 기간만 담아 `range_name` 이름으로, 안 주면 cfg `html_days` 의 최근 N일을 원래 이름으로. 고유 임시 파일에 쓴 뒤 교체(원자적), 실패하면 자기 임시 파일만 지운다.

    HTML 이 **주 산출물**이고 CSV 는 부가 산출물이다(C06). CSV 를 못 쓰는 OS 오류(Excel 이 열어 둔 파일에 `os.replace` →
    PermissionError 등)는 수집을 실패로 만들지 않는다 — `warnings` 리스트를 주면 `{"kind": WARN_CSV, "path", "error", "html"}` 를
    넣어 주고 HTML 경로를 정상 반환한다(리스트를 안 주면 로그만 남긴다). 프로그래밍 오류(OSError 가 아닌 것)는 그대로 올린다.
    HTML 쓰기 실패는 여전히 예외다.

    수집 창 '속도 시험'(11/25 PH-01 · PH-03 · LOTD-01)만 쓰는 두 인자 — 안 주면 아무 일도 없다: `stages`(dict)에 단계별 초
    (prep 준비 · range 기간 자르기 · params · fold 접기 · json · write 쓰기 · csv)를 적고, `meta_extra` 를 meta 에 더한다(시험 표식)."""
    nas_guard.check_cfg(cfg)  # ★ NAS 아래에는 절대 쓰지 않는다
    if progress:
        progress(0, 0, i18n.KO.COLLECT_PHASE_WRITE)

    t_html = time.perf_counter()
    st = stages if stages is not None else {}
    if prep is None or prep.rows is not rows:
        prep = HtmlPrep(rows)
    tpl = prep.template()
    st["prep"] = time.perf_counter() - t_html
    if tpl.count("__DATA__") != 1:                 # C07: 자리는 정확히 한 곳 — 치환한 큰 사본을 만들지 않고 앞·데이터·뒤를 차례로 쓴다
        raise RuntimeError(f"template.html 에 __DATA__ 자리가 {tpl.count('__DATA__')}곳입니다(정확히 1곳이어야 합니다)")
    cut = tpl.index("__DATA__")
    prefix, suffix = tpl[:cut], tpl[cut + len("__DATA__"):]
    ver = _version_info()
    now = dt.datetime.now()
    meta = {"generated": now.strftime("%Y-%m-%d %H:%M"), "generated_iso": now.isoformat(timespec="seconds"),
            "mode": mode, "devices": dev_meta, "reportErrors": errors,
            "scope": {"restricted": not scope.unrestricted(cfg), "devices": scope.scope_list(cfg)},
            "elapsed": int((time.time() - started) * 1000), "retention_days": cfg["retention_days"],
            "timing": {k: v for k, v in timing.items() if k not in ("log", "params_store")} if timing else {},   # 상세 로그는 app.log 에(HTML 에 넣지 않는다)
            "sha": ver.get("sha", ""), "branch": ver.get("branch", ""), "repo": ver.get("repo", ""),
            "version": (str(ver.get("sha", ""))[:7]) if ver.get("sha") else ""}   # 11/25: '살펴볼 장비' 개념을 없애 dashboard_settings 도 넣지 않는다
    rg, _rg_path = recipes_mod.load(cfg, log)
    if lot_only:
        rg = None
        meta["lot_only"] = True                    # 화면: 탭 줄에 LOT 추적만
        prefix = prefix.replace('<html lang="ko" ', '<html lang="ko" data-boot="lot" ', 1).replace("<title>AOI 가동 현황</title>", "<title>스캔을 어디에 했니?</title>", 1)   # 11/4: 배포판 제목   # 시작 화면 표식(D104 웨이퍼 장면 — D105 부터 같은 글자 장면이라 안 읽지만 표식은 유지)
        # 팀 공유에 올라가는 파일 — 장비 NAS 경로 · 범위 목록 · 시간 · 브랜치는 이 화면이 쓰지 않으니 담지 않는다
        meta["devices"] = [{k: dm[k] for k in ("name", "key", "status", "read_errors") if k in dm} for dm in dev_meta]
        meta["scope"] = {}
        meta["timing"] = {}
        meta["branch"] = meta["repo"] = ""
    if mode == "publish" and not lot_only:
        meta["hidden_tabs"] = list(PUBLISH_FULL_HIDDEN_TABS)     # 전체 배포(10/30 사용자): RDL 단일스캔은 평소 숨기고 개발자 모드(Ctrl+Shift+D)에서 꺼내 쓴다
    if rg is not None:
        meta["recipe_groups"] = rg                 # D67: 화면의 레시피 묶음 — 통계·표시에만, Rescan 판정에는 쓰지 않는다
    # 기간(10/5): 고른 기간이 있으면 그 기간, 없으면 cfg html_days(최근 N일, 0 = 전부). 분할은 없다 — 9/23 분할은 사용자 요청으로 롤백
    all_rows = rows
    known_days = prep.known
    explicit = bool(day_from or day_to)
    keep_days = int(cfg.get("publish_lot_days") or 0) if lot_only else int(cfg.get("html_days") or 0)   # LOT 추적 배포판은 따로(11/25, 기본 0 = 전부)
    if not explicit and keep_days > 0:
        # 가진 데이터의 끝날부터 거꾸로 — 단, 수집한 날보다 늦지 않게(JS-01: 시계가 틀린 미래 날짜 행 하나가 기간을 통째로 미래로 밀었다)
        anchor = min(dt.date.fromisoformat(known_days[-1]), now.date()) if known_days else now.date()
        day_from = (anchor - dt.timedelta(days=keep_days - 1)).isoformat()
    t_st = time.perf_counter()
    picked, r_from, r_to = _range_pick(all_rows, day_from or "", day_to or "", prep.days)
    rows = all_rows if picked is None else [all_rows[i] for i in picked]
    st["range"] = time.perf_counter() - t_st
    if r_from:
        meta["range"] = {"from": r_from, "to": r_to, "explicit": explicit}
    if known_days:
        meta["data_from"], meta["data_to"] = known_days[0], known_days[-1]   # 가진 데이터 전체의 첫날 — 첫날은 수집 창이 도중에 시작해 '부분'
    pst = params_store if params_store is not None else (timing or {}).get("params_store")
    t_st = time.perf_counter()
    snaps = params_snaps(pst, r_from, r_to) if pst and pst.get("snaps") and not lot_only else None
    if meta_extra:
        meta.update(meta_extra)
    if lot_only:
        rows = [r for r in rows if not r.get("kind")]   # 합성 행(kind)은 LOT 추적이 건너뛴다 — 행 dict 는 복사하지 않고 쓰는 열만 접는다(LOT_ONLY_COLS)
    chunks: Optional[List[str]] = None
    note = ""
    if prep.book is not None:                      # 12/22: 바뀐 날 · 바뀐 Job 만 다시 계산해 이어 붙인다. 무엇이든 어긋나면 아래 예전 길로
        book = prep.book
        try:
            chunks, n_rows, note = _parts_data(prep, picked, lot_only, meta, snaps, pst or {},
                                               book.in_trial() and not book.checked and not lot_only, st, t_html)
            if n_rows != len(rows):                # 있을 수 없는 일이지만, 행이 빠진 파일을 내보내지 않는다
                raise pieces_mod.Mismatch(f"행 수 {n_rows} != {len(rows)}")
        except pieces_mod.Mismatch as e:
            soft_fail("pieces.mismatch", e)
            _say(log, f"결과 HTML: 조각으로 만든 값이 처음부터 만든 값과 달라 조각을 끄고 처음부터 계산합니다 — {e}")
            book.turn_off(str(e))
            prep.book, prep.plain = None, True
        except Exception as e:  # noqa: BLE001 - 빠르게 하는 장치가 결과를 막지 않는다
            soft_fail("pieces.build", e)
            prep.book = None
        else:
            if book.unsaved_sec > pieces_mod.SAVE_EARLY_SEC:
                book.save()
    if chunks is None and snaps is not None:
        meta["params"] = (params_plain.build_meta if prep.plain else params_mod.build_meta)(
            {"blobs": pst.get("blobs", {}), "snaps": snaps}, sort_key=devices_mod.sort_key, job_memo=prep.params, report_info=prep.report_info())
    st["params"] = time.perf_counter() - t_st if chunks is None else st.get("params", 0.0)
    zip_s = None
    if chunks is None:
        chunks, zip_s = _whole_data(prep, rows, (lot_only, None if picked is None else tuple(picked)), meta, compress, st, t_html)
    out_root = out_dir or cfg["output_dir"]
    if out_dir:
        nas_guard.assert_local(out_dir, nas_guard.roots_for_cfg(cfg))     # ★ 따로 준 폴더도 NAS 아래면 거부
    os.makedirs(out_root, exist_ok=True)
    name = out_name or (range_name(cfg["output_name"], r_from, r_to) if explicit and r_from else cfg["output_name"])
    target = os.path.join(out_root, name)
    tmp = _unique_tmp(target)
    build_s = time.perf_counter() - t_html                    # 템플릿 읽기 · 기간 자르기 · 접기 · JSON 만들기(쓰기 전)
    t_write = time.perf_counter()
    try:
        with open(tmp, "w", encoding="utf-8", errors="strict") as f:
            f.write(prefix)
            f.writelines(chunks)
            f.write(suffix)
            f.flush()
            os.fsync(f.fileno())
        size = os.path.getsize(tmp)                 # 72MB 문자열을 크기 재려고 한 번 더 인코딩하지 않는다(PH-01)
        tries = REPLACE_TRIES if out_dir else 1      # PP-11: 공유 폴더(out_dir)는 백신 · 동기화가 잠깐 잡아도 몇 번 기다려 다시
        for i in range(tries):
            try:
                os.replace(tmp, target)
                break
            except PermissionError:
                if i + 1 >= tries:
                    raise
                time.sleep(REPLACE_WAIT_SEC)
    finally:
        if os.path.isfile(tmp):                     # 자기가 만든 임시 파일만 지운다(원본에는 손대지 않는다)
            try:
                os.remove(tmp)
            except OSError:
                pass
    del chunks
    st["write"] = time.perf_counter() - t_write
    _say(log, f"HTML 저장: {target} ({size // 1024} KB · 기간 {r_from or '-'} ~ {r_to or '-'} · 행 {len(rows)}/{len(all_rows)}"
              f" · 만들기 {build_s:.1f}초{'' if zip_s is None else f'(압축 {zip_s:.1f}초)'} · 쓰기 {time.perf_counter() - t_write:.1f}초{note})")
    if cfg.get("write_csv") and not lot_only:
        csv_path = os.path.splitext(target)[0] + ".csv"
        t_st = time.perf_counter()
        try:
            _write_csv(cfg, csv_path, rows, log)
            st["csv"] = time.perf_counter() - t_st
        except OSError as ex:                     # NasWriteRefused 는 RuntimeError 라 여기 걸리지 않는다(그대로 올라간다)
            warn = {"kind": WARN_CSV, "path": csv_path, "error": f"{type(ex).__name__}: {ex}", "html": target}
            _say(log, f"CSV 저장 실패(HTML 은 정상 저장됨): {csv_path} — {warn['error']}. "
                      f"Excel 등에서 열려 있으면 닫고 다시 수집하세요")
            if warnings is not None:
                warnings.append(warn)
    if progress:
        progress(1, 1, i18n.KO.COLLECT_PHASE_DONE)
    return target


def cached_days(cfg: dict) -> Tuple[str, str, int]:
    """캐시(로컬)에 있는 데이터의 (첫날, 끝날, 행 수) — 'HTML 만 다시 만들기' 의 기간 기본값. NAS 는 건드리지 않는다."""
    cfg = config_mod.check_or_raise(cfg)
    cache = _load_cache(cfg, rederive=False)
    memo: Dict[str, str] = {}
    days, n = set(), 0
    for entry in cache["reports"].values():
        if entry.get("superseded_by"):
            continue
        for r in entry.get("rows") or ():
            n += 1
            d = _row_day(r, memo)
            if d:
                days.add(d)
    return (min(days), max(days), n) if days else ("", "", n)


def _check_range(rows: List[dict], day_from: str, day_to: str) -> None:
    """'HTML 만 다시 만들기' 의 기간 확인(CORE-09) — 시작이 끝보다 늦거나 고른 기간에 행이 하나도 없으면 ValueError(사람 문장).
    예전엔 행 0개 HTML 을 `…_2026-09-13~2025-01-31.html` 처럼 거꾸로 된 이름으로 만들어 수집이 망가진 것처럼 보였다. 기간을 안 주면 보지 않는다."""
    if not (day_from or day_to):
        return
    if day_from and day_to and day_from > day_to:
        raise ValueError(i18n.KO.HTML_RANGE_REVERSED_FMT.format(day_from=day_from, day_to=day_to))
    memo: Dict[str, str] = {}
    days = sorted({d for d in (_row_day(r, memo) for r in rows) if d})
    if days and any((not day_from or d >= day_from) and (not day_to or d <= day_to) for d in days):
        return
    raise ValueError(i18n.KO.HTML_RANGE_EMPTY_FMT.format(day_from=day_from or "…", day_to=day_to or "…",
                                                          first=days[0] if days else "—", last=days[-1] if days else "—"))


def html_from_cache(cfg: dict, day_from: str = "", day_to: str = "", *, log: Optional[LogFn] = None,
                    progress: Optional[ProgressFn] = None, warnings: Optional[List[dict]] = None,
                    lot_only: bool = False, out_dir: str = "", out_name: str = "", compress: bool = False, use_pieces: bool = False) -> str:
    """**수집 없이** 가진 데이터(캐시)만으로 결과 HTML 을 다시 만든다(10/5 사용자 요청 — 기능이 늘 때마다 재수집하지 않게).

    NAS 는 한 번도 건드리지 않는다: 캐시 파일을 읽고(분류 규칙이 바뀌었으면 메모리에서만 재분류 — 캐시 파일은 그대로),
    장비 경로·Report 폴더는 마지막 수집이 남긴 `last_devices` 를 쓴다(Report 열기용). 기간을 주면 그 기간 파일, 안 주면 html_days.

    '결과 파일만 다시 만들기' 는 조각(`pieces.py`, 12/22)을 쓰지 않고 예전 계산으로 처음부터 만든다 — 결과가 이상해 보일 때 돌아갈 길.
    `use_pieces` 는 수집 없이 공유 폴더에 올릴 때(publish.py) — 수집 끝 배포와 같은 조각을 쓴다."""
    started = time.time()
    cfg = config_mod.check_or_raise(cfg)
    nas_guard.check_cfg(cfg)
    if progress:
        progress(0, 0, i18n.KO.COLLECT_PHASE_WRITE)
    cache = _load_cache(cfg, log=log, dirty=_Dirty(),   # 이유가 쌓여도 저장하지 않는다(저장은 수집만 — 현장 저장 33초라 여기서 저장해도 득이 없다)
                        on_rederive=(lambda: progress(0, 0, i18n.KO.HTML_ONLY_REDERIVE)) if progress else None)
    if not cache["reports"]:
        raise RuntimeError(i18n.KO.HTML_ONLY_NO_CACHE)
    rows, hidden = _rows_from_cache(cache, _DeviceIndex([]), cfg)
    _check_range(rows, day_from, day_to)                   # 가진 데이터 밖 · 거꾸로 된 기간은 빈 파일 대신 오류(CORE-09)
    dev_meta = [dict(d) for d in (cache.get("last_devices") or [])]
    names = {str(d.get("name")) for d in dev_meta}
    for n in sorted({str(r.get("device")) for r in rows} - names):
        dev_meta.append({"name": n, "note": "", "report_dir": cfg["report_dir"]})   # 옛 캐시 — 장비 경로를 모르면 Report 열기만 빠진다
    for dm in dev_meta:
        dm.setdefault("reports", 0)
        dm.setdefault("found", 0)
        dm.setdefault("error", "")
    _mark_device_status(dev_meta, rows)
    _say(log, f"가진 데이터로 HTML 만들기: 캐시 행 {len(rows)}개(범위 밖 {hidden}개 제외) · 기간 {day_from or '처음'} ~ {day_to or '끝'}")
    rows = render_issue_rows(rows)
    prep = html_prep(cfg, rows, log) if use_pieces else HtmlPrep(rows, plain=True)
    path = write_html(cfg, rows, dev_meta, [], started, mode="html_only", log=log, progress=progress, prep=prep,
                      warnings=warnings, day_from=day_from, day_to=day_to, params_store=cache.get("params"),
                      lot_only=lot_only, out_dir=out_dir, out_name=out_name, compress=compress)
    prep.close()
    return path


def import_param_zips(cfg: dict, folder: str, log: Optional[LogFn] = None, progress: Optional[ProgressFn] = None) -> Dict[str, int]:
    """30일 Wafer 로그 zip 으로 파라미터 이력을 한 번 채운다(D89, 사용자 Q9) — 이 PC 의 zip 만 읽고 NAS 는 건드리지 않는다.
    캐시를 읽어 `params` 에 스냅숏을 더하고, 더한 것이 있으면 캐시를 저장한다(`_save_cache`). 이미 있는 Report 는 건너뛴다."""
    cfg = config_mod.check_or_raise(cfg)
    nas_guard.check_cfg(cfg)
    from . import params_import
    cache = _load_cache(cfg, log=log, dirty=_Dirty())
    store = cache.setdefault("params", params_mod.empty_store())
    by_name = {str(v.get("name")): k for k, v in (cache.get("devices") or {}).items() if isinstance(v, dict)}
    st = params_import.import_zips(folder, store, dev_key_of=lambda n: by_name.get(n) or devices_mod.derive_key(n), report_key=report_key,
                                   parse_report=parse_report, parse_dt=parse_dt, cfg=cfg, log=lambda m: _say(log, m),
                                   progress=progress or (lambda d, t, p: None))
    if st["added"]:
        _save_cache(cfg, cache)
    _say(log, "파라미터 가져오기: " + " · ".join(f"{k}={v}" for k, v in st.items()))
    return st


def _write_csv(cfg: dict, path: str, rows: List[dict], log: Optional[LogFn] = None) -> None:
    """CSV 는 사람이 읽는 부가 산출물 — 고유 임시 파일에 쓰고 교체하며, 실패하면(Excel 잠금) 자기 임시 파일만 지우고 OSError 를 올린다."""
    nas_guard.check_cfg(cfg)  # ★ NAS 아래에는 절대 쓰지 않는다
    nas_guard.assert_local(path, nas_guard.roots_for_cfg(cfg))
    tmp = _unique_tmp(path)
    try:
        with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=OUT_COLS)
            w.writeheader()
            w.writerows(rows)
        os.replace(tmp, path)
    finally:
        if os.path.isfile(tmp):                     # 자기가 만든 임시 파일만 지운다(원본에는 손대지 않는다)
            try:
                os.remove(tmp)
            except OSError:
                pass
    _say(log, f"CSV 저장: {path}")
