"""메인 창 — 좌측 NavBar | QStackedWidget(장비 목록 · 수집 · 설정).

★ 이 프로그램은 **수집 전용**이다. 결과 화면은 앱 안에 없다 — 수집이 만든 HTML 한 장을 사용자가
  더블클릭해서 본다(QtWebEngine·로컬 서버 없음). 수집 페이지의 '결과 화면 열기' 는 편의 버튼일 뿐이다.

- 수집은 `CollectorWorker`(QThread) 로 돌리고 수집 화면 안 진행 6단계 표(12/17 — 예전엔 창 위 `LoadingOverlay`)로 보인다.
  덮개는 업데이트 적용에만 쓴다. 시그널마다 토큰을 비교해
  옛 실행의 늦은 신호는 버린다. 취소·실패 시 이전 결과는 그대로다. 자동 주기 수집은 없다(수동 실행만).
- 업데이트 확인은 `utils.updater` 를 지연 import 한다(M4 에서 추가). 모듈이 없어도 앱은 정상 동작한다.
  시작할 때 한 번(새 버전이면 묻는다) + 켜 둔 동안 `UPDATE_RECHECK_MS` 마다 조용히(10/24) — 실행 중 확인은 창을 띄우지 않고
  상단 바에 '새 버전 받기' 알림만 두며, 수집 · Wafer 로그 모으기 · 다른 안내 창이 떠 있을 때는 건너뛴다.
- 테스트(conftest)는 `_check_for_update_async` 를 클래스 수준에서 막는다.
- 11/25: 처리 안 된 예외는 `install_excepthook` 이 로그에 남기고 안내 시트로 알린다 — 창은 그대로(예전엔 PyQt6 가 abort 해 창이 통째로 사라졌다, QT-01).
  수집 실패는 종류별 쉬운 문장 + 다음 행동 단추, 원문은 '자세히' · app.log(CORE-10 · QT-15). 끝나면 실행 줄에 '✓ 수집 완료 [결과 열기]'(QT-11).
"""
from __future__ import annotations

import logging
import os
import sys
import threading
import time
import traceback
from typing import Dict, Optional

from PyQt6.QtCore import QObject, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QMainWindow, QStackedWidget, QVBoxLayout, QWidget

from .. import devices, i18n
from ..utils import paths, prefs, results
from ..workers.collector import CollectorWorker, CollectResult
from .pages.collect_page import CollectPage, _why_text as why_text
from .pages.devices_page import DevicesPage
from .widgets import sheets
from .widgets.loading_overlay import LoadingOverlay
from .widgets.nav_bar import NavBar
from .widgets.sheets import SB, SheetHost

log = logging.getLogger("aoi.ui")


def dur_text(sec: float) -> str:
    """걸린 시간 — '12초' · '3분 20초' · '1시간 5분'(예전 '00:00' 은 시각처럼 읽혔다)."""
    s = int(round(sec))
    K = i18n.KO
    if s < 60:
        return K.DUR_SEC_FMT.format(s=s)
    if s < 3600:
        return K.DUR_MIN_FMT.format(m=s // 60, s=s % 60)
    return K.DUR_HOUR_FMT.format(h=s // 3600, m=s // 60 % 60)

def install_excepthook(win) -> None:
    """버튼 처리(슬롯) 안의 처리 안 된 예외 — 로그에 남기고 안내 시트를 띄운다. 창 · 편집 중인 내용은 그대로 둔다.
    PyQt6 는 sys.excepthook 이 기본값이면 슬롯 예외에서 프로세스를 abort 한다(실측 rc=134). 시트 안에서 또 나면 로그만."""
    state = {"busy": False}

    def hook(etype, value, tb):
        log.error("unhandled exception", exc_info=(etype, value, tb))
        if state["busy"] or issubclass(etype, KeyboardInterrupt):
            return
        state["busy"] = True
        try:
            detail = "".join(traceback.format_exception_only(etype, value)).strip()
            act = sheets.notice(win, i18n.KO.UNHANDLED_TITLE, i18n.KO.UNHANDLED_BODY, kind="error", detail=detail,
                                actions=[("log", i18n.KO.ACT_LOG)])
            if act == "log":
                win.nav.set_current("collect")
                win.collect_page.show_log()
        except Exception:  # noqa: BLE001 - 안내 경로에서 새 예외를 만들지 않는다
            log.exception("excepthook notice failed")
        finally:
            state["busy"] = False

    sys.excepthook = hook


# 살아 있는 워커를 모듈 전역에 잡아둔다 — 창이 먼저 사라져도 QThread 가 GC 로 죽지 않게.
_LIVE_COLLECTORS: Dict[int, CollectorWorker] = {}
STATUS_FLASH_MS = 4000
UPDATE_RECHECK_MS = 30 * 60 * 1000      # 10/24: 켜 둔 동안 새 버전 확인 간격(GitHub 비인증 한도 시간당 60회 — 확인 한 번에 1~2회)


class _UpdateSignals(QObject):
    checked = pyqtSignal(int, bool, object)      # token, manual, (status, info)
    progress = pyqtSignal(int, int, int, str)    # token, done, total, phase
    applied = pyqtSignal(int, object)            # token, result dict
    failed = pyqtSignal(int, str)                # token, message


class _UpdateWorker(QThread):
    """업데이트 확인/적용을 UI 밖에서. `mode` ∈ {"check", "apply"}."""

    def __init__(self, token: int, mode: str, manual: bool = False, info: Optional[dict] = None, parent=None):
        super().__init__(parent)
        self.token, self.mode, self.manual, self.info = token, mode, manual, info or {}
        self.periodic = False            # 켜 둔 동안의 조용한 확인(묻지 않고 상단 바 알림만)
        self.signals = _UpdateSignals()

    def run(self) -> None:  # noqa: D401
        from ..utils import updater  # 지연 import — 없으면 호출부에서 이미 걸렀다

        tok = self.token
        try:
            if self.mode == "check":
                if self.manual:
                    result = updater.manual_check()
                else:
                    info = updater.check_for_update()
                    if not info and updater.last_error():
                        log.info("update check held/failed: %s", updater.last_error())
                    result = ("update", info) if info else ("latest", {})
                self.signals.checked.emit(tok, self.manual, result)
                return
            ok = updater.download_and_apply(
                self.info.get("repo", ""), self.info.get("branch", ""), self.info.get("sha", ""),
                progress=lambda d, t, p: self.signals.progress.emit(tok, int(d), int(t), str(p)))
            if not ok:
                self.signals.failed.emit(tok, updater.last_error())
                return
            self.signals.applied.emit(tok, {"staged": updater.update_pending(), "deps_changed": updater.deps_changed()})
        except Exception as exc:  # noqa: BLE001
            self.signals.failed.emit(tok, f"{type(exc).__name__}: {exc}")


class MainWindow(QMainWindow):
    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle(i18n.KO.APP_TITLE)
        icon = paths.logo_path("logo.ico")
        if icon.is_file():
            self.setWindowIcon(QIcon(str(icon)))
        self._collect_token = 0
        self._worker: Optional[CollectorWorker] = None
        self._update_token = 0
        self._update_worker: Optional[_UpdateWorker] = None
        self._update_info: Optional[dict] = None
        self._close_when_done = False
        self._restore_geometry()

        central = QWidget(self)
        self.setCentralWidget(central)
        # 9/23: 결과 HTML 과 같은 틀 — 위에 상단 바(브랜드 · 내비 · 마지막 수집), 아래에 페이지(가운데 정렬 · 최대 폭)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.nav = NavBar(central)
        self.stack = QStackedWidget(central)
        page_wrap = QWidget(central)
        page_wrap.setProperty("role", "main")
        page_wrap.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        wl = QHBoxLayout(page_wrap)
        wl.setContentsMargins(24, 20, 24, 16)
        self.stack.setMaximumWidth(1180)
        wl.addStretch(1)
        wl.addWidget(self.stack, 100)
        wl.addStretch(1)
        root.addWidget(self.nav)
        root.addWidget(page_wrap, 1)

        self.devices_page = DevicesPage(self.stack)
        self.collect_page = CollectPage(self.stack)
        self.settings_page = self.collect_page.settings_page      # 10/11: 설정은 수집 탭 맨 아래
        self._pages = {"devices": self.devices_page, "collect": self.collect_page}
        for w in self._pages.values():
            self.stack.addWidget(w)

        self._sheets = SheetHost(self)        # sheets.host_for() 가 이 속성 이름을 찾는다
        self.overlay = LoadingOverlay(central)

        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(self._refresh_last_collect)
        self._wire()
        self._refresh_last_collect()
        p = prefs.load()
        broken = prefs.take_load_warning()                  # 깨진 prefs.json 을 옮기고 기본값으로 시작했다(CORE-13) — 상단에 한 번
        if broken:
            QTimer.singleShot(0, lambda: self.flash_status(broken))
        start = p.last_view if p.last_view in self.nav.keys() else "collect"   # 옛 "settings" 는 수집으로
        self.nav.set_current(start)
        self._on_nav(start)
        QTimer.singleShot(400, self._check_for_update_async)
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(UPDATE_RECHECK_MS)
        self._update_timer.timeout.connect(self._periodic_update_check)
        self._update_timer.start()

    # ── 배선 ──
    def _wire(self) -> None:
        self.nav.current_changed.connect(self._on_nav)
        self.collect_page.collect_requested.connect(self._start_collect)
        self.collect_page.stop_requested.connect(self._stop_collect)
        self.collect_page.error.connect(lambda t, b: sheets.error(self, t, b))
        self.collect_page.devices_requested.connect(lambda: self.nav.set_current("devices"))
        self.collect_page.problems_changed.connect(self.nav.set_problems)    # 12/16: 위 바 '문제 n대' = 상태 요약 줄과 같은 수
        self.devices_page.saved.connect(self.collect_page.refresh_plan)
        self.devices_page.error.connect(lambda t, b: sheets.error(self, t, b))
        self.devices_page.message.connect(self.flash_status)
        self.settings_page.update_check_requested.connect(lambda: self._check_for_update_async(manual=True))
        self.nav.update_clicked.connect(self._on_update_badge)

    # ── 내비게이션 ──
    def _on_nav(self, key: str) -> None:
        if self.stack.currentWidget() is self.devices_page and key != "devices":
            self._confirm_devices_dirty()
        if key in self._pages:
            self.stack.setCurrentWidget(self._pages[key])
        prefs.patch(last_view=key)

    def current_page_key(self) -> str:
        return self.nav.current()

    def _confirm_devices_dirty(self) -> None:
        if not self.devices_page.is_dirty():
            return
        if sheets.ask(self, i18n.KO.DEV_UNSAVED_TITLE, i18n.KO.DEV_UNSAVED_BODY) == SB.Yes:
            self.devices_page.save()

    # ── 상태줄(내비 하단) ──
    def _refresh_last_collect(self) -> None:
        ts = results.last_collect_time()
        if ts:
            when = time.strftime("%m-%d %H:%M", time.localtime(ts))
            self.nav.set_status(i18n.KO.NAV_LAST_COLLECT_FMT.format(when=when))
        else:
            self.nav.set_status(i18n.KO.NAV_LAST_COLLECT_NEVER)
        self.collect_page.refresh_result()

    def flash_status(self, text: str) -> None:
        self.nav.set_status(text)
        self._status_timer.start(STATUS_FLASH_MS)

    # ── 수집 ──
    def is_collecting(self) -> bool:
        return self._worker is not None and self._worker.isRunning()

    def _start_collect(self, full: bool = False, backfill: bool = False, recover: bool = False) -> None:
        if self.is_collecting():
            sheets.warn(self, i18n.KO.COLLECT_BUSY_TITLE, i18n.KO.COLLECT_BUSY_BODY)
            return
        if self.collect_page.wafer_logs_running():          # Wafer 로그 모으기와 동시에 NAS 를 읽지 않는다(10/9)
            sheets.warn(self, i18n.KO.WAFER_LOGS_TITLE, i18n.KO.WAFER_LOGS_BUSY)
            return
        busy = self.collect_page._busy_reason()             # 지금 올리기 중 — 같은 배포 폴더에 동시에 쓰지 않는다
        if busy:
            sheets.warn(self, i18n.KO.COLLECT_BUSY_TITLE, busy)
            return
        self._confirm_devices_dirty()
        p = prefs.load()
        cfg = prefs.to_collect_cfg(p)
        bdays = self.collect_page.backfill_days()           # '빠진 날 채우기' 의 시작일 (10/22)
        if bdays:
            cfg["backfill_days"] = bdays
        names = self._device_names(cfg)
        if not names:
            sheets.warn(self, i18n.KO.COLLECT_NO_DEVICES_TITLE, i18n.KO.COLLECT_NO_DEVICES_BODY)
            return
        self._collect_token += 1
        tok = self._collect_token
        w = CollectorWorker(tok, cfg, full=full, backfill=backfill, recover=recover, refresh_range=self.collect_page.refresh_range(),
                            rdl_patch=self.collect_page.mode() == "rdl")
        s = w.signals
        s.progress.connect(self._on_collect_progress)
        s.device.connect(self._on_collect_device)
        s.log.connect(self._on_collect_log)
        s.done.connect(self._on_collect_done)
        s.failed.connect(self._on_collect_failed)
        s.cancelled.connect(self._on_collect_cancelled)
        _LIVE_COLLECTORS[tok] = w
        self._worker = w
        self.collect_page.set_running(True)
        # 12/17 진행 6단계 표: 수집은 덮개 대신 수집 화면 안에서 진행을 보인다(개편안 B 발전판). 덮개가 하던 잠금 중
        # 장비 목록 고치기만 따로 막는다 — 수집 화면의 단추 · 입력은 set_running 이 이미 잠근다. 업데이트는 덮개 그대로.
        self.collect_page.progress_start()
        self._lock_devices(True)
        log.info("collect start token=%s full=%s backfill=%s recover=%s devices=%s", tok, full, backfill, recover, len(names))
        w.start()

    @staticmethod
    def _device_names(cfg: dict) -> list:
        try:
            return [d["name"] for d in devices.resolve_devices(cfg)]
        except Exception as exc:  # noqa: BLE001 - CSV 깨짐 등은 워커가 다시 만나 failed 로 보고한다
            log.warning("resolve_devices failed before collect: %s", exc)
            return []

    def _stop_collect(self) -> None:
        if self.is_collecting() and self._worker is not None:
            late = getattr(self._worker, "phase", "collect") in ("html", "publish")   # 12/13 L2: 이 단계는 화면을 마저 만든다 — 그렇게 말한다
            self.collect_page.progress_stopping(i18n.KO.LOADING_STOPPING_NOTE_FINISH if late else "")
            self._worker.stop()

    def _is_current(self, token: int) -> bool:
        return token == self._collect_token

    def _release_worker(self, token: int) -> None:
        w = _LIVE_COLLECTORS.pop(token, None)
        if w is not None:
            w.wait(3000)
        if self._worker is w:
            self._worker = None

    def _on_collect_progress(self, token: int, done: int, total: int, phase: str) -> None:
        if self._is_current(token):
            self.collect_page.progress(done, total, phase)

    def _on_collect_device(self, token: int, name: str, state: str, detail: str) -> None:
        if not self._is_current(token):
            return
        if state == "error":                              # 11/25 QT-06: 장비 오류는 빨간 한 줄로 — 흐린 '지금 읽는 것' 줄에 섞지 않는다
            self.collect_page.progress_device_error(name)
            if detail:
                log.info("device error %s: %s", name, detail)

    def _on_collect_log(self, token: int, line: str) -> None:
        if self._is_current(token):
            self.collect_page.append_log(line)

    def _lock_devices(self, on: bool) -> None:
        """수집하는 동안 장비 목록을 고치지 못하게(예전엔 덮개가 막았다) — 보기 · 이동은 그대로."""
        self.devices_page.setEnabled(not on)
        self.devices_page.setToolTip(i18n.KO.PROGRESS_DEVICES_LOCKED_TIP if on else "")

    def _finish_collect(self, token: int, how: str = "done") -> None:
        self._release_worker(token)
        self._lock_devices(False)
        self.collect_page.progress_finish(how)
        self.collect_page.set_running(False)

    def _on_collect_done(self, token: int, result: CollectResult) -> None:
        if not self._is_current(token):
            self._release_worker(token)
            return
        self._finish_collect(token)
        unreachable = result.unreachable_devices
        n_dev = max(0, result.devices - len(unreachable))
        toast = i18n.KO.COLLECT_DONE_TOAST_FMT.format(devices=n_dev, elapsed=dur_text(result.elapsed))
        done = i18n.KO.COLLECT_DONE_OK_FMT.format(devices=n_dev, elapsed=dur_text(result.elapsed))
        when = time.strftime("%H:%M")
        if getattr(result, "stop_late", False):          # 12/13 L2: 중지를 눌렀는데 '완료' 만 뜨면 무시된 줄 안다
            toast += i18n.KO.COLLECT_DONE_STOP_LATE
            done += i18n.KO.COLLECT_DONE_STOP_LATE
        if result.published and not any(w.get("kind") == "publish_locked" for w in result.warnings):
            toast += i18n.KO.COLLECT_DONE_TOAST_PUBLISHED                    # 10/30: 올렸다는 것도 한 줄로 — 조용히만 하면 되는지 알 수 없었다
            done += i18n.KO.COLLECT_DONE_TOAST_PUBLISHED
        if result.published_full and not any(w.get("kind") == "publish_full_locked" for w in result.warnings):
            toast += i18n.KO.COLLECT_DONE_TOAST_PUBLISHED_FULL
            done += i18n.KO.COLLECT_DONE_TOAST_PUBLISHED_FULL
        self.collect_page.append_log(toast)
        self.collect_page.record_collect(result.reports_read, unreachable)   # 12/16: 제목 아래 상태 요약 줄 — 창을 다시 열어도 남는다
        self._refresh_last_collect()
        self.collect_page.show_done(done)
        for kind, wk, ok_dir in (("lot", "publish", result.published), ("full", "publish_full", result.published_full)):
            fail = next((x for x in result.warnings if x.get("kind") == wk), None)      # 설정의 배포 줄에 마지막 결과 한 줄(PP-05)
            if fail:
                self.settings_page.set_publish_status(kind, i18n.KO.SET_PUBLISH_FAIL_FMT.format(when=when, why=why_text(fail.get("why", ""))), ok=False)
            elif any(x.get("kind") == wk + "_locked" for x in result.warnings):
                self.settings_page.set_publish_status(kind, i18n.KO.SET_PUBLISH_DONE_LOCKED_FMT.format(when=when))
            elif ok_dir:
                self.settings_page.set_publish_status(kind, i18n.KO.SET_PUBLISH_AUTO_FMT.format(when=when))
        # 10/24: 문제는 '확인' 을 눌러야 닫히는 팝업 대신 수집 카드 안 알림으로 — 다음 수집 때까지 남는다
        # 11/25 QT-16: 문제마다 한 항목(머리 · 설명 · 단추). 오류 원문은 로그에만(워커가 warning_lines 를 로그로 보냈다)
        self.collect_page.show_outcome(i18n.KO.COLLECT_DONE_WITH_ERRORS_TITLE, result.outcome_items)
        if self._close_when_done:
            QTimer.singleShot(0, self.close)

    def _on_collect_failed(self, token: int, message: str) -> None:
        if not self._is_current(token):
            self._release_worker(token)
            return
        w = _LIVE_COLLECTORS.get(token)
        info = dict(getattr(w, "failure", None) or {})
        self._finish_collect(token, "failed")
        log.error("collect failed: %s", message)
        self.collect_page.append_log(message)
        if self._close_when_done:
            QTimer.singleShot(0, self.close)
            return
        self.show_failure(info.get("kind") or "other", message)

    def show_failure(self, kind: str, detail: str) -> None:
        """수집 실패 안내 — 종류별 쉬운 문장 + 해결 단추, 예외 원문은 접힌 '자세히'(CORE-10 · QT-15)."""
        K = i18n.KO
        body = {"html": K.FAIL_HTML_BODY, "config": K.FAIL_CONFIG_BODY, "nas": K.FAIL_NAS_BODY, "rebuild": K.FAIL_REBUILD_BODY,
                "io": K.FAIL_IO_BODY}.get(kind, K.FAIL_OTHER_BODY)
        actions = {"html": [("html", K.ACT_HTML_ONLY)], "config": [("devices", K.ACT_DEVICES)]}.get(kind, []) + [("log", K.ACT_LOG)]
        act = sheets.notice(self, K.COLLECT_FAILED_TITLE, body, kind="error", detail=detail, actions=actions)
        if act == "html":
            self.collect_page.make_default_html()
        elif act == "devices":
            self.nav.set_current("devices")
        elif act == "log":
            self.collect_page.show_log()

    def _on_collect_cancelled(self, token: int) -> None:
        if not self._is_current(token):
            self._release_worker(token)
            return
        self._finish_collect(token, "stopped")
        self.collect_page.set_status(i18n.KO.COLLECT_CANCELLED_TOAST)
        self.collect_page.append_log(i18n.KO.COLLECT_CANCELLED_TOAST)

    # ── 업데이트 ──
    @staticmethod
    def _updater():
        try:
            from ..utils import updater
            return updater
        except Exception as exc:  # noqa: BLE001 - M4 이전 또는 손상된 설치
            log.info("updater unavailable: %s", exc)
            return None

    def _update_busy(self) -> bool:
        """실행 중 확인을 건너뛸 때 — 수집 · Wafer 로그 모으기 · 덮개 · 다른 안내 창 · 업데이트 작업 중."""
        if self.is_collecting() or self.collect_page.wafer_logs_running() or self.overlay.isVisible():
            return True
        if self._sheets.isVisible() or QApplication.activeModalWidget() is not None:
            return True
        return self._update_worker is not None and self._update_worker.isRunning()

    def _periodic_update_check(self) -> None:
        if not self._update_busy():
            self._check_for_update_async(periodic=True)

    def _check_for_update_async(self, manual: bool = False, periodic: bool = False) -> None:
        upd = self._updater()
        if upd is None:
            if manual:
                sheets.info(self, i18n.KO.UPDATE_CHECK_TITLE, i18n.KO.UPDATE_UNKNOWN)
            return
        if self._update_worker is not None and self._update_worker.isRunning():
            return
        self._update_token += 1
        w = _UpdateWorker(self._update_token, "check", manual=manual, parent=self)
        w.periodic = bool(periodic and not manual)
        w.signals.checked.connect(self._on_update_checked)
        w.signals.failed.connect(self._on_update_failed)
        self._update_worker = w
        if manual:
            self.flash_status(i18n.KO.UPDATE_CHECKING)
        w.start()

    def _on_update_checked(self, token: int, manual: bool, result) -> None:
        if token != self._update_token:
            return
        status, info = (result or ("unknown", {}))[:2]
        info = dict(info or {})
        if status == "update":
            sha = str(info.get("sha", ""))[:7]
            msg = info.get("message") or ""
            body = (i18n.KO.UPDATE_AVAILABLE_BODY_FMT.format(sha=sha, message=f" · {msg}" if msg else "")
                    if info.get("current") else i18n.KO.UPDATE_UNKNOWN_CURRENT_FMT.format(sha=sha))
            upd = self._updater()
            if upd is not None and getattr(upd, "is_git_checkout", lambda: False)():
                if manual:
                    sheets.info(self, i18n.KO.UPDATE_AVAILABLE_TITLE, i18n.KO.UPDATE_GIT_HINT)
                return
            self._update_info = info
            # 실행 중 확인은 묻지 않고 알림만 — 거절한 버전이 30분마다 창으로 다시 뜨지 않게
            self.nav.set_update(i18n.KO.UPDATE_NAV_FMT.format(sha=sha))
            if getattr(self._update_worker, "periodic", False) or self.is_collecting():
                return                                     # 12/13 L3: 수집 중엔 묻지 않는다 — 왼쪽 배지로만(눌러서 언제든 받기)
            if sheets.ask(self, i18n.KO.UPDATE_AVAILABLE_TITLE, body) == SB.Yes:
                self._apply_update(info)
        elif status == "held":
            log.info("update held: %s", info.get("reason", ""))
            if manual:
                sheets.info(self, i18n.KO.UPDATE_CHECK_TITLE,
                            i18n.KO.UPDATE_HELD_FMT.format(sha=str(info.get("sha", ""))[:7], reason=info.get("reason", "")))
        elif manual:
            sheets.info(self, i18n.KO.UPDATE_CHECK_TITLE,
                        i18n.KO.UPDATE_LATEST if status == "latest" else i18n.KO.UPDATE_UNKNOWN)

    def _on_update_badge(self) -> None:
        info = dict(self._update_info or {})
        if not info.get("sha"):
            return
        sha = str(info.get("sha", ""))[:7]
        msg = info.get("message") or ""
        body = i18n.KO.UPDATE_AVAILABLE_BODY_FMT.format(sha=sha, message=f" · {msg}" if msg else "")
        if sheets.ask(self, i18n.KO.UPDATE_AVAILABLE_TITLE, body) == SB.Yes:
            self._apply_update(info)

    def _apply_update(self, info: dict) -> None:
        if self.is_collecting():
            sheets.warn(self, i18n.KO.COLLECT_BUSY_TITLE, i18n.KO.UPDATE_BUSY_BODY)
            return
        self._update_token += 1
        self._update_info = info
        w = _UpdateWorker(self._update_token, "apply", info=info, parent=self)
        w.signals.progress.connect(self._on_update_progress)
        w.signals.applied.connect(self._on_update_applied)
        w.signals.failed.connect(self._on_update_failed)
        self._update_worker = w
        self.overlay.show_overlay(i18n.KO.UPDATE_OVERLAY_TITLE, cancelable=False, devices=False)   # 11/25 QT-07: 장비 칸 · 범례 없이
        self.overlay.set_progress(0, 0, i18n.KO.UPDATE_PHASE_DOWNLOAD)
        w.start()

    def _on_update_progress(self, token: int, done: int, total: int, phase: str) -> None:
        if token == self._update_token:
            self.overlay.set_progress(done, total, phase)

    def _on_update_applied(self, token: int, result) -> None:
        if token != self._update_token:
            return
        self.overlay.hide_overlay()
        res = dict(result or {})
        body = i18n.KO.UPDATE_DONE_RESTART_STAGED if res.get("staged") else i18n.KO.UPDATE_DONE_RESTART
        if res.get("deps_changed"):
            body += i18n.KO.UPDATE_DEPS_CHANGED
        sheets.info(self, i18n.KO.UPDATE_CHECK_TITLE, body)
        self.settings_page.refresh_version()
        if res.get("needs_restart", True):
            app = QApplication.instance()
            if app is not None:
                QTimer.singleShot(0, app.quit)

    def _on_update_failed(self, token: int, message: str) -> None:
        if token != self._update_token:
            return
        log.error("update failed: %s", message)
        if self._update_worker is not None and self._update_worker.mode == "apply":
            self.overlay.hide_overlay()                    # 12/13 L3: 덮개는 '적용' 이 띄운 것만 닫는다 — 확인 실패가 수집 덮개를 닫지 않게
            upd = self._updater()
            blocked = bool(upd is not None and getattr(upd, "deps_blocked", lambda: False)())
            head = i18n.KO.UPDATE_NEEDS_NEW_BUNDLE if blocked else i18n.KO.UPDATE_FAILED
            sheets.error(self, i18n.KO.UPDATE_CHECK_TITLE, f"{head}\n\n{message}")
        elif self._update_worker is not None and self._update_worker.manual:
            sheets.info(self, i18n.KO.UPDATE_CHECK_TITLE, f"{i18n.KO.UPDATE_UNKNOWN}\n\n{message}")

    # ── 창 ──
    def _restore_geometry(self) -> None:
        p = prefs.load()
        w = int(p.window_width) if int(p.window_width) >= 900 else 1280
        h = int(p.window_height) if int(p.window_height) >= 600 else 820
        self.resize(w, h)
        self.setMinimumSize(900, 600)
        if p.window_maximized:
            self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)

    def closeEvent(self, ev) -> None:  # noqa: N802
        w = self._worker
        collecting = w is not None and w.isRunning() and getattr(w, "phase", "") == "publish"
        manual = None if collecting else self.collect_page.publishing()  # 설정 '지금 올리기' · 알림 '다시 올리기'(11/25 리뷰)
        if (collecting or manual is not None) and not self._close_when_done:
            # 11/25 PP-01: 배포 중 닫으면 3초 뒤 스레드를 버려 배포가 조용히 끊겼다 — 끝나면 닫을지 묻는다
            body = i18n.KO.LOADING_CLOSE_BUSY_BODY if collecting else i18n.KO.LOADING_CLOSE_BUSY_BODY_MANUAL
            ans = sheets.ask(self, i18n.KO.LOADING_CLOSE_BUSY_TITLE, body, SB.Yes | SB.No | SB.Cancel, SB.Yes)
            if ans == SB.Yes:
                self._close_when_done = True
                if manual is not None:                                 # 수집 끝 경로는 수집 완료 처리가 닫는다
                    manual.finished.connect(lambda: QTimer.singleShot(0, self.close))
                self.flash_status(i18n.KO.LOADING_CLOSE_WAITING)
                ev.ignore()
                return
            if ans != SB.No:
                ev.ignore()
                return
            if manual is not None:
                self.hide()                                            # '바로 닫기' — 창부터 감추고 올리기는 뒤에서(shutdown · main 이 기다림)
        maximized = bool(self.windowState() & Qt.WindowState.WindowMaximized)
        g = self.normalGeometry() if maximized else self.geometry()
        prefs.patch(window_width=int(g.width()), window_height=int(g.height()), window_maximized=maximized)
        self._collect_token += 1
        self._update_token += 1
        self._update_timer.stop()
        self.collect_page.wait_for_plan(3000)
        self.collect_page.shutdown()
        for tok, w in list(_LIVE_COLLECTORS.items()):
            w.stop()
            w.wait(3000)
            _LIVE_COLLECTORS.pop(tok, None)
        self._worker = None
        if self._update_worker is not None and self._update_worker.isRunning():
            self._update_worker.wait(3000)
        super().closeEvent(ev)
