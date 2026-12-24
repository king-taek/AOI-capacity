"""MainWindow 스모크 — 오프스크린. 수집 전용 창(수집 · 장비 목록 · 설정)의 내비 전환·수집 흐름·결과 파일 안내."""
from __future__ import annotations

import os
import time

import pytest

from conftest import make_cfg  # noqa: F401 - fake_nas 가 필요

pytest.importorskip("PyQt6.QtWidgets")


def _pump(app, secs=0.05):
    end = time.time() + secs
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


@pytest.fixture
def window(styled_qapp, fake_nas, monkeypatch):
    from aoi_capacity import devices
    from aoi_capacity.utils import paths, prefs

    nas, csv_path = fake_nas
    rows = devices.read_devices_csv(csv_path)
    devices.write_devices_csv(paths.devices_csv_path(), rows)
    # 가짜 NAS 장비는 AOI-25 가 아니다 — 창 동작 자체를 보는 테스트라 범위 제한을 푼다.
    # 기본값(AOI-25)에서 범위 밖 장비만 있을 때의 동작은 test_collect_refuses_out_of_scope_devices 가 본다.
    prefs.patch(scope_devices=["*"])
    from aoi_capacity.ui.main_window import MainWindow

    from aoi_capacity.ui import main_window

    # 가짜 NAS 에는 접근 못 하는 장비가 있다 — 수집 완료 안내(모달)가 뜨면 테스트가 멈추니 가로채서 내용만 본다
    warned = []
    monkeypatch.setattr(main_window.sheets, "warn", lambda _w, title, text: warned.append(text))
    w = MainWindow()
    w._warned = warned
    w.show()
    _pump(styled_qapp)
    yield w
    w.close()
    _pump(styled_qapp)


def test_startup_update_check_is_suppressed_in_tests(window, styled_qapp):
    _pump(styled_qapp, 0.6)
    assert window._suppressed_startup_calls == ["_check_for_update_async"]


def test_nav_switches_pages_and_remembers_last_view(window, styled_qapp):
    from aoi_capacity.utils import prefs

    for key, page in (("devices", window.devices_page), ("collect", window.collect_page)):
        window.nav.set_current(key)
        _pump(styled_qapp)
        assert window.stack.currentWidget() is page
        assert prefs.load().last_view == key


def test_no_embedded_dashboard_viewer(window):
    """★ 결과 화면은 앱 안에 없다 — 생성된 HTML 파일을 사용자가 직접 연다."""
    assert not hasattr(window, "dashboard")
    assert set(window._pages) == {"collect", "devices"}
    assert [k for k in window.nav.keys()] == ["collect", "devices"]


def test_collect_flow_writes_html_and_updates_status(window, styled_qapp):
    from aoi_capacity import i18n
    from aoi_capacity.utils import paths

    warned = window._warned
    window.nav.set_current("collect")
    window._start_collect(False, False)
    page = window.collect_page
    # 12/17 진행 6단계 표: 덮개 없이 수집 화면 안에서 — 장비 목록은 수집하는 동안 고칠 수 없다
    assert window.is_collecting() and not window.overlay.isVisible() and page._progress.isVisible()
    assert not window.devices_page.isEnabled()
    t0 = time.time()
    while window.is_collecting() and time.time() - t0 < 20:
        _pump(styled_qapp)
    _pump(styled_qapp, 0.2)
    assert not window.is_collecting()
    assert not window.overlay.isVisible() and window.devices_page.isEnabled()
    assert page._progress.isVisible() and page._progress.states() == ["done"] * 6      # 끝나도 표는 남고 모두 완료
    assert paths.output_html("").exists()
    assert window.nav._status.text().startswith(i18n.KO.NAV_LAST_COLLECT_FMT.split("{")[0])
    assert "수집 완료" in window.collect_page._status.text()
    # 범위 안인데 접근하지 못한 장비는 수집 카드 안 알림에 이름이 나온다 — '확인' 을 눌러야 닫히는 팝업은 없다(10/24)
    page = window.collect_page
    assert not warned and page._outcome.isVisible() and "접근 못 한 장비" in page._oc_body.text() and page._oc_dev.isVisible()
    page._oc_dev.click()
    assert window.nav.current() == "devices"
    window.nav.set_current("collect")
    window._start_collect(False, False)
    assert not page._outcome.isVisible()                          # 다음 수집이 시작되면 지난 알림은 사라진다
    while window.is_collecting() and time.time() - t0 < 40:
        _pump(styled_qapp)
    _pump(styled_qapp, 0.2)
    assert window.collect_page._b_run.isEnabled()
    # 결과 카드가 방금 만든 HTML 경로를 가리키고 '결과 화면 열기' 가 살아난다
    assert window.collect_page._result.text() == str(paths.output_html(""))
    assert window.collect_page._b_open.isEnabled()


def test_collect_refuses_out_of_scope_devices(window, styled_qapp, monkeypatch):
    """★ 수집 범위 밖 장비뿐이면 조용히 훑지 않고 안내하고 멈춘다(기본 범위 = AOI-25)."""
    from aoi_capacity.ui import main_window as mw
    from aoi_capacity.utils import prefs

    prefs.patch(scope_devices=["AOI-25"])
    warned = []
    monkeypatch.setattr(mw.sheets, "warn", lambda *a: warned.append(a))
    window._start_collect(False, False)
    assert warned and not window.is_collecting()


def test_collect_refuses_without_devices(window, styled_qapp, monkeypatch):
    from aoi_capacity.ui import main_window as mw
    from aoi_capacity.utils import paths

    paths.devices_csv_path().write_text("name,root,sub,on,memo\n", encoding="utf-8-sig")
    warned = []
    monkeypatch.setattr(mw.sheets, "warn", lambda *a: warned.append(a))
    window._start_collect(False, False)
    assert warned and not window.is_collecting()


def test_stale_token_signals_are_ignored(window, styled_qapp):
    from aoi_capacity.workers.collector import CollectResult

    window.overlay.show_overlay()
    window._on_collect_done(window._collect_token + 99, CollectResult(rows=1, devices=1))
    assert window.overlay.isVisible()          # 옛 토큰은 화면을 바꾸지 못한다
    window.overlay.hide_overlay()


def test_result_card_before_any_collect(window, styled_qapp):
    from aoi_capacity import i18n
    from aoi_capacity.utils import paths

    if paths.output_html("").exists():
        paths.output_html("").unlink()
    window.collect_page.refresh_result()
    _pump(styled_qapp)
    assert window.collect_page._result.text() == i18n.KO.COLLECT_RESULT_NONE
    assert not window.collect_page._b_open.isEnabled()


def test_ensure_html_creates_openable_file_without_collecting(tmp_path):
    from aoi_capacity.utils import results

    path = results.ensure_html()
    assert path.is_file() and "__DATA__" not in path.read_text(encoding="utf-8")


def test_removed_options_are_not_on_the_settings_page(window):
    """10/30: 주의 장비 기준 · 이력 보관 기간 · NAS 동시 읽기 · 어두운 화면은 설정에서 없앴고, CSV 도 함께 저장 체크는 수집 화면에서 없앴다."""
    from PyQt6.QtWidgets import QCheckBox, QLabel

    page = window.settings_page
    for gone in ("_dark", "_th_util", "_th_err", "_retention", "_workers"):
        assert not hasattr(page, gone), gone
    assert not hasattr(window.collect_page, "_csv")
    texts = {lb.text() for lb in window.findChildren(QLabel)} | {b.text() for b in window.findChildren(QCheckBox)}
    for gone in ("주의 장비 기준", "이력 보관 기간", "NAS 마다 동시에 읽기", "어두운 화면", "CSV 도 함께 저장"):
        assert gone not in texts, gone


def test_collect_range_is_editable_and_saved(window, styled_qapp):
    """새로 넣은 장비를 며칠치부터 읽을지 — 설정에서 바꿀 수 있어야 한다(30대 확대 후 필요)."""
    from aoi_capacity.utils import prefs

    window.settings_page._backfill.setValue(3)
    _pump(styled_qapp)
    assert prefs.load().backfill_days == 3
    assert prefs.to_collect_cfg(prefs.load())["backfill_days"] == 3


def test_html_days_is_editable_and_reaches_the_collect_cfg(window, styled_qapp):
    """결과 HTML 기본 기간(일) — 설정에서 바꾸면 수집 cfg 의 html_days 로 간다(0 = 전부). 분할 설정(split_mb)은 롤백했다(10/5)."""
    from aoi_capacity.utils import prefs

    window.settings_page._html_days.setValue(12)
    _pump(styled_qapp)
    assert prefs.load().html_days == 12 and prefs.to_collect_cfg(prefs.load())["html_days"] == 12
    assert "split_mb" not in prefs.to_collect_cfg(prefs.load())


def test_html_only_card_builds_from_cache_without_collecting(window, styled_qapp, tmp_path):
    """'HTML 만 다시 만들기' 카드 — 가진 데이터가 없으면 버튼이 꺼져 있고, 기간 칸 둘과 실행 버튼이 있다."""
    page = window.collect_page
    for _ in range(50):
        _pump(styled_qapp)
        if page._days_worker is None:
            break
        page._days_worker.wait(200)
    _pump(styled_qapp)
    assert page._d_from.displayFormat() == "yyyy-MM-dd" and page._d_to.calendarPopup()
    assert not page._b_html.isEnabled() and not page._b_all.isEnabled()   # 테스트 데이터 폴더에는 캐시가 없다


def test_mode_cards_pick_one_situation_and_map_to_worker_options(window, styled_qapp):
    """상황 카드: 하나만 고르고, 카드 → 워커 인자(full, backfill, recover) · '최근 며칠' 은 refresh_window_days 로.
    처음 수집(캐시 없음)이면 문제 해결 카드는 잠기고 평소 카드가 '처음 수집' 이 된다. 수집이 끝나면 평소 수집으로 돌아간다."""
    from aoi_capacity import i18n
    from aoi_capacity.utils import prefs

    page = window.collect_page
    page.wait_for_plan()
    _pump(styled_qapp, 0.2)
    assert page.mode() == "normal" and page.options() == (False, False, False)
    assert page._cards["normal"].title() == i18n.KO.MODE_FIRST_TITLE            # 아직 캐시가 없다
    assert not page._cards["backfill"].available()
    assert page._mode_note.text() == i18n.KO.COLLECT_TROUBLE_LOCKED and not page._mode_note.isHidden()   # 11/25: 왜 못 누르는지 머리에 바로 보인다
    assert "rebuild" not in page._cards                                         # 11/25: '전체 다시 만들기' 카드는 없앴다(CLI --rebuild-all 만)
    page._pick("backfill")
    assert page.mode() == "normal"                                              # 잠긴 카드는 고를 수 없다
    window._start_collect(False, False)
    t0 = time.time()
    while window.is_collecting() and time.time() - t0 < 20:
        _pump(styled_qapp)
    page.wait_for_plan()
    _pump(styled_qapp, 0.3)
    assert page._cards["backfill"].available() and page._cards["normal"].title() == i18n.KO.MODE_NORMAL_TITLE
    assert page._mode_note.text() == "" and page._mode_note.isHidden()
    for key, args in (("backfill", (False, True, False)), ("recover", (False, False, True))):
        page._pick(key)
        assert page.options() == args and page._cards[key].property("selected") == "true"
        assert sum(c.property("selected") == "true" for c in page._cards.values()) == 1
        assert i18n.KO.MODE_RUN_FMT.format(title=page._cards[key].title()) == page._b_run.text()
    page._refresh_days.setValue(5)
    page._pick("refresh")
    assert prefs.load().refresh_window_days == 5 and page.options() == (False, False, False)
    page._pick("normal")
    assert prefs.load().refresh_window_days == 0
    # 10/5 '기간 다시 읽기' — 날짜 두 칸(거꾸로 골라도 바로잡음), 고른 동안만 refresh_range
    from PyQt6.QtCore import QDate
    assert page.refresh_range() is None and not page._cards["range"].isHidden()
    page._r_from.setDate(QDate(2026, 9, 20))
    page._r_to.setDate(QDate(2026, 9, 10))
    page._pick("range")
    assert page.refresh_range() == ("2026-09-10", "2026-09-20") and page.options() == (False, False, False)
    assert prefs.load().refresh_window_days == 0
    page._pick("normal")
    assert page.refresh_range() is None
    # 10/24 RDL 영역 INI 패치 카드는 '옛 기간 빈칸 채우기' 로 합쳤다 — 상황 카드에서는 고를 수 없다
    page._pick("rdl")
    assert page.mode() == "normal" and "rdl" not in page._cards
    page._pick("recover")
    page.set_running(True)
    page.set_running(False)
    assert page.mode() == "normal"
    page.wait_for_plan()


def test_number_boxes_ignore_the_mouse_wheel(window):
    """10/11: 스크롤하다 숫자·날짜가 바뀌지 않는다 — 휠은 받지 않고 부모로 넘긴다."""
    from PyQt6.QtWidgets import QAbstractSpinBox

    boxes = window.collect_page.findChildren(QAbstractSpinBox)
    assert len(boxes) >= 8
    for b in boxes:
        assert type(b).wheelEvent is not QAbstractSpinBox.wheelEvent, type(b)


def test_settings_live_inside_the_collect_page(window):
    assert window.settings_page.parent() is not None
    assert window.collect_page.isAncestorOf(window.settings_page)


def test_gap_card_shows_missing_counts_and_fills_them(window, styled_qapp):
    """10/24 옛 기간 빈칸 채우기 — 수집 뒤 빈칸(이 가짜 NAS 는 ScanLog 가 없어 스캔 비율이 빈다)이 있으면 카드가 보이고, 누르면 채운 뒤 결과 파일을 다시 만든다."""
    from aoi_capacity import i18n

    page = window.collect_page
    window._start_collect(False, False)
    t0 = time.time()
    while window.is_collecting() and time.time() - t0 < 20:
        _pump(styled_qapp)
    from conftest import as_old_cache
    from aoi_capacity.utils import prefs
    as_old_cache(prefs.to_collect_cfg(prefs.load()))   # 새로 읽은 Report 는 '해 봄' 표시가 붙어 빈칸이 아니다(11/25) — 옛 캐시처럼
    page.refresh_plan()
    page.wait_for_plan()
    _pump(styled_qapp, 0.3)
    assert not page._gaps.isHidden() and page._b_gaps.isEnabled()
    assert page._gap_rows["sec"].count.text().endswith(i18n.KO.GAPS_MISSING_WAFER_FMT.split("}")[-1])
    page._b_gaps.click()
    assert page.nas_tool_running() and not page._b_run.isEnabled()        # 도는 동안 가동률 수집과 겹치지 않는다
    t0 = time.time()
    while page._gap_worker is not None and time.time() - t0 < 20:
        _pump(styled_qapp)
    page.wait_for_plan()
    _pump(styled_qapp, 0.3)
    assert page._gap_status.text().startswith(i18n.KO.GAPS_DONE_FMT.split("{")[0]), page._gap_status.text()
    assert page._gap_rows["sec"].count.text() == i18n.KO.GAPS_FULL and not page._b_gaps.isEnabled()


def test_loading_overlay_reads_cleanly(window, styled_qapp):
    """10/24 로딩 화면: 제목 = 고른 수집 방법, 총량 모르는 단계엔 장비 개수, 0 인 범례 없음, 문제 장비 이름은 툴팁, 빈 파일 줄은 숨김."""
    from aoi_capacity import i18n
    ov = window.overlay
    ov.show_overlay(window.collect_page.mode_title())
    assert ov._title.text() == window.collect_page.mode_title()
    ov.set_devices(["AOI-1", "AOI-2", "AOI-3"])
    ov.set_progress(0, 0, "장비 확인")
    assert ov._count.text() == i18n.KO.LOADING_DEVICES_FMT.format(done=0, total=3)
    assert i18n.KO.LOADING_LEGEND_ERR not in ov._legend.text()          # 0 이면 적지 않는다
    ov.set_device_state("AOI-2", "error")
    ov.set_device_state("AOI-1", "done")
    assert ov._count.text() == i18n.KO.LOADING_DEVICES_FMT.format(done=2, total=3)
    assert "AOI-2" in ov._legend.toolTip()
    assert not ov._detail.isVisible()
    ov.set_detail("AOI-3 · x_BatchReport.htm")
    assert ov._detail.isVisible()
    ov.set_progress(37, 240, "Report 읽기")
    assert ov._count.text() == "37 / 240" and ov._phase.text() == "Report 읽기"
    ov.set_stopping()
    ov.set_progress(38, 240, "Report 읽기")                             # 멈추는 중엔 단계 글자가 안내를 덮지 않는다
    assert ov._phase.text() == i18n.KO.LOADING_STOPPING_NOTE
    ov.hide_overlay()


def test_update_recheck_runs_every_30_minutes_and_skips_when_busy(window, styled_qapp, monkeypatch):
    """10/24: 켜 둔 동안에도 새 버전을 확인한다 — 수집 · 덮개 · 안내 창 중에는 건너뛴다."""
    from aoi_capacity.ui import main_window as mw

    _pump(styled_qapp, 0.6)
    assert window._update_timer.isActive() and window._update_timer.interval() == mw.UPDATE_RECHECK_MS == 30 * 60 * 1000
    calls = []
    monkeypatch.setattr(mw.MainWindow, "_check_for_update_async", lambda self, **k: calls.append(k))
    monkeypatch.setattr(mw.MainWindow, "is_collecting", lambda self: True)
    window._periodic_update_check()
    assert calls == []
    monkeypatch.setattr(mw.MainWindow, "is_collecting", lambda self: False)
    window._periodic_update_check()
    assert calls == [{"periodic": True}]


def test_periodic_update_check_only_shows_a_badge_and_badge_asks(window, styled_qapp, monkeypatch):
    """실행 중 확인은 창을 띄우지 않고 상단 바 알림만 — 거절한 버전이 30분마다 다시 묻지 않는다. 알림을 누르면 묻는다."""
    from aoi_capacity.ui import main_window as mw

    asked, applied = [], []
    monkeypatch.setattr(mw.sheets, "ask", lambda _w, title, body: asked.append(body) or mw.SB.No)
    monkeypatch.setattr(mw.MainWindow, "_apply_update", lambda self, info: applied.append(info["sha"]))
    monkeypatch.setattr(mw.MainWindow, "_updater", staticmethod(lambda: type("U", (), {"is_git_checkout": staticmethod(lambda: False)})))
    info = {"sha": "a" * 40, "message": "새 기능", "current": True, "repo": "r", "branch": "main"}

    w = mw._UpdateWorker(window._update_token, "check")
    w.periodic = True
    window._update_worker = w
    window._on_update_checked(window._update_token, False, ("update", info))
    assert asked == []
    assert window.nav.update_text() == "새 버전 aaaaaaa 받기"

    window.nav._update.click()           # 알림을 누르면 그때 묻는다
    assert len(asked) == 1 and applied == []
    monkeypatch.setattr(mw.sheets, "ask", lambda _w, title, body: asked.append(body) or mw.SB.Yes)
    window.nav._update.click()
    assert applied == ["a" * 40]

    w2 = mw._UpdateWorker(window._update_token, "check")     # 시작 때 확인은 예전처럼 묻는다
    window._update_worker = w2
    window._on_update_checked(window._update_token, False, ("update", info))
    assert len(asked) == 3


def test_number_and_date_boxes_have_no_arrows_and_change_only_by_typing(window, styled_qapp):
    """11/25 QT-10(현택): ▲▼ 없음 · 휠/방향키로 안 바뀜 · 날짜는 칸을 누르면 달력."""
    from PyQt6.QtCore import QDate, QPoint, Qt
    from PyQt6.QtGui import QKeyEvent
    from PyQt6.QtWidgets import QAbstractSpinBox
    from PyQt6.QtTest import QTest
    from aoi_capacity.ui.widgets.inputs import NoWheelDateEdit, NoWheelSpinBox

    page = window.collect_page
    spins = page.findChildren(NoWheelSpinBox)
    dates = page.findChildren(NoWheelDateEdit)
    assert spins and dates
    for b in spins + dates:
        assert b.buttonSymbols() == QAbstractSpinBox.ButtonSymbols.NoButtons
    s = spins[0]
    s.setRange(0, 100)
    s.setValue(5)
    s.stepBy(3)
    s.keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Up, Qt.KeyboardModifier.NoModifier))
    assert s.value() == 5
    d = dates[0]
    d.setDate(QDate(2026, 11, 20))
    d.stepBy(1)
    assert d.date() == QDate(2026, 11, 20)
    d.show()
    QTest.mouseClick(d, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    _pump(styled_qapp)
    assert d.calendar_open()
    d._popup._pick(QDate(2026, 11, 18))
    assert d.date() == QDate(2026, 11, 18) and not d.calendar_open()


def test_loading_overlay_shows_device_errors_and_two_line_progress(window, styled_qapp):
    """11/25 QT-05 · QT-07: 접근 못 한 장비는 빨간 한 줄, 'Report 읽는 중 · 장비\\n파일' 은 단계 줄과 파일 줄로 나뉜다, 범례에 건너뜀."""
    from aoi_capacity import i18n
    from aoi_capacity.ui.widgets import loading_overlay

    assert any("skipped" in states for states, _k in loading_overlay.LEGEND)
    ov = window.overlay
    ov.show_overlay("t")
    ov.set_progress(1, 9, i18n.KO.COLLECT_PHASE_PARSE_FMT.format(device="AOI-3", name="x_BatchReport.htm"))
    assert ov._phase.text().endswith("AOI-3") and ov._detail.text() == "x_BatchReport.htm"
    ov.set_device_error("AOI-7")
    ov.set_device_error("AOI-8")
    assert not ov._err.isHidden() and "AOI-7" in ov._err.text() and "AOI-8" in ov._err.toolTip()
    ov.hide_overlay()
    ov.show_overlay("t")
    assert ov._err.isHidden()
    ov.hide_overlay()


def test_device_check_does_not_mark_the_list_unsaved(window, styled_qapp):
    """11/25 QT-02: 연결 확인 결과(상태 칸)는 편집이 아니다 — 저장 단추가 켜지지 않는다."""
    page = window.devices_page
    assert not page.is_dirty()
    page.check_connections()
    end = time.time() + 10
    while not page._b_check.isEnabled() and time.time() < end:
        _pump(styled_qapp, 0.05)
    assert page._b_check.isEnabled() and not page._summary.isHidden()
    assert not page.is_dirty() and not page._b_save.isEnabled()


def test_closing_during_manual_publish_asks_and_waits_for_it(window, styled_qapp, monkeypatch, tmp_path):
    """11/25 리뷰: 설정 '지금 올리기' 로 도는 배포(_pub_worker)도 창을 닫을 때 묻고, '예' 면 올리기가 끝난 뒤 닫는다 —
    예전엔 수집 끝 배포만 물어 shutdown 이 15초 뒤 돌고 있는 스레드를 페이지와 함께 지웠다."""
    import threading

    from aoi_capacity import publish
    from aoi_capacity.ui import main_window
    from aoi_capacity.utils import prefs

    gate = threading.Event()

    def slow_publish(cfg, out_dir, log=None):
        gate.wait(10)
        return {"bytes": 1, "sec": 0.0, "pointer_ok": True}

    monkeypatch.setattr(publish, "publish_lot", slow_publish)
    prefs.patch(publish_dir=str(tmp_path / "share"))
    asked = []
    monkeypatch.setattr(main_window.sheets, "ask", lambda _w, title, text, *a, **k: asked.append(text) or main_window.SB.Yes)
    page = window.collect_page
    page.publish_now("lot")
    _pump(styled_qapp)
    assert page.publishing() is not None
    window.close()
    _pump(styled_qapp)
    assert asked == [main_window.i18n.KO.LOADING_CLOSE_BUSY_BODY_MANUAL]
    assert window.isVisible()                                          # 올리는 중 — 아직 닫히지 않는다
    gate.set()
    end = time.time() + 5
    while window.isVisible() and time.time() < end:
        _pump(styled_qapp)
    assert not window.isVisible()
    assert page.publishing() is None


def test_perf_test_card_runs_off_the_ui_thread_and_blocks_other_jobs(window, styled_qapp, monkeypatch, tmp_path):
    """11/25 속도 시험 카드(PH-01 · PH-03 · LOTD-01): 조사 도구 안에 있고, 도는 동안 수집 · 빈칸 채우기 · 배포 · 한 번에 담기 · HTML 만 다시
    만들기를 막으며(이유는 실행 줄에), 다시 누르면 멈춘다. 끝나면 결과 폴더를 연다. 다른 일이 돌 때는 시작하지 않는다.
    11/26: 끝난 카드에 LOT 시험 결과 한 줄 · 못 받은 파일 · '요약.txt 하나만 보내 주세요'. 실제 워커는 브라우저 여는 함수를 넘긴다."""
    import threading

    from PyQt6.QtCore import QThread, pyqtSignal

    from aoi_capacity import i18n
    from aoi_capacity.ui import main_window
    from aoi_capacity.ui.pages import collect_page as cp

    K = i18n.KO
    errors, opened = [], []
    monkeypatch.setattr(main_window.sheets, "error", lambda _w, title, text: errors.append((title, text)))
    monkeypatch.setattr(cp.QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()))

    class FakeWorker(QThread):
        log = pyqtSignal(str)
        progress = pyqtSignal(int, int, str)
        done = pyqtSignal(object, str)

        def __init__(self, cfg, out_root="", parent=None):
            super().__init__(parent)
            self._stop = threading.Event()
            self.ui_thread = None

        def stop(self):
            self._stop.set()

        def run(self):
            self.ui_thread = threading.current_thread() is threading.main_thread()
            self.progress.emit(1, 9, "phase")
            self._stop.wait(10)
            self.done.emit({"dir": str(tmp_path / "perf" / "x"), "stopped": True, "lot_open": {"now": 10.04},
                            "lot_missing": ["LOT_계산건너뜀.html"]}, "")

    monkeypatch.setattr(cp.perf_worker, "PerfTestWorker", FakeWorker)
    page = window.collect_page
    assert page._b_perf_run.text() == K.PERF_RUN and page._b_perf_run.isEnabled()
    assert page._sec_dev.isAncestorOf(page._b_perf_run)               # 접힌 '조사 도구' 구역 안
    page._b_perf_run.click()
    _pump(styled_qapp, 0.2)
    w = page._perf_worker
    assert w is not None and w.isRunning() and w.ui_thread is False
    assert page._busy_reason() == K.COLLECT_BUSY_PERF and not page._b_run.isEnabled()
    assert not page._b_pack_run.isEnabled() and not page._b_gaps.isEnabled() and not page._b_html.isEnabled()
    assert page._b_perf_run.text() == K.PERF_STOP
    page.publish_now("lot")
    page._on_pack()
    assert page._pub_worker is None and page._pack_worker is None and errors[-1][1] == K.PACK_BUSY      # 배포 · 한 번에 담기는 시작하지 않는다
    page._b_perf_run.click()                                           # 다시 누르면 멈춤
    end = time.time() + 5
    while page._perf_worker is not None and time.time() < end:
        _pump(styled_qapp)
    assert page._perf_worker is None and page._busy_reason() == ""
    assert opened == [str(tmp_path / "perf" / "x")] and page._b_perf_open.isVisibleTo(page)
    status = page._perf_status.text()                                  # 11/26 단추 하나: 브라우저로 연 결과 · 못 받은 파일 · 보낼 것 한 줄
    assert K.PERF_LOT_FMT.format(now="10.0초", skip=K.PERF_LOT_NONE) in status and "LOT_계산건너뜀.html" in status
    assert status.rstrip().endswith(K.PERF_SEND)
    assert page._b_perf_run.text() == K.PERF_RUN
    # 다른 일이 돌 때는 시작하지 않는다
    page._pack_worker = object()
    errors.clear()
    page._on_perf()
    assert page._perf_worker is None and errors and errors[-1][1] == K.PERF_BUSY
    page._pack_worker = None
    from pathlib import Path

    from aoi_capacity import perf_test
    src = Path(cp.perf_worker.__file__).read_text(encoding="utf-8")       # (위에서 워커 클래스를 대역으로 바꿨으니 파일로 본다)
    assert "browser=perf_test.open_in_browser" in src                     # 워커 스레드에서 표준 라이브러리로 연다(Qt 호출 아님)
    assert "QDesktopServices" not in Path(perf_test.__file__).read_text(encoding="utf-8")


def _visible_text(page) -> str:
    return "\n".join(w.text() for w in (page._pack_ok, page._pack_status, page._pack_eta) if w.isVisibleTo(page))


def test_pack_card_runs_blocks_collection_and_says_what_to_do_next(window, styled_qapp, monkeypatch, tmp_path):
    """12/25 한 번에 담기: 누르면 진행(단계 · 막대)과 멈춤 단추가 보이고 수집은 시작되지 않는다. 다 되면 만든 파일 이름 · 크기와
    '채팅에 올려 주세요', 못 담은 장비를 적고 '저장 폴더 열기' 를 앞세운다. 가짜 NAS 를 실제로 담는다."""
    from aoi_capacity import i18n
    from aoi_capacity.ui import main_window
    from aoi_capacity.ui.pages import collect_page as cp

    K = i18n.KO
    page, seen, opened, warned = window.collect_page, [], [], []
    monkeypatch.setattr(cp.QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()) or os.path.isdir(url.toLocalFile()))
    monkeypatch.setattr(main_window.sheets, "warn", lambda _w, title, text: warned.append(text))
    page.wait_for_plan()
    _pump(styled_qapp, 0.2)
    out = tmp_path / "pack"
    page._sec_dev.set_open(True)
    page._pack_out.setText(str(out))
    assert page._sec_dev.isAncestorOf(page._b_pack_run) and page._b_pack_run.text() == K.PACK_RUN
    assert not page._pack_ok.isVisibleTo(page) and not page._pack_bar.isVisibleTo(page) and page._pack_eta.isVisibleTo(page)
    page._b_pack_open.click()                                              # 아직 없는 폴더 — 아무 일도 없는 척하지 않는다
    assert page._pack_status.text() == K.PACK_NO_DIR and page._pack_status.isVisibleTo(page)
    opened.clear()
    page._b_pack_run.click()
    w = page._pack_worker
    w.progress.connect(lambda d, t, text: seen.append((d, t, text)))
    assert page._b_pack_run.text() == K.PACK_STOP and page._b_pack_run.isEnabled() and not page._b_run.isEnabled()
    assert page._pack_bar.isVisibleTo(page) and not page._b_pack_open.isVisibleTo(page) and not page._pack_eta.isVisibleTo(page)
    assert not any(x.isEnabled() for x in (page._pack_days, page._pack_lot, page._pack_out, page._b_pack_browse, page._b_gaps, page._b_perf_run))
    window._start_collect(False, False)
    assert not window.is_collecting() and warned == [K.COLLECT_BUSY_PACK]
    end = time.time() + 30
    while page._pack_worker is not None and time.time() < end:
        _pump(styled_qapp)
    _pump(styled_qapp, 0.1)
    made = [p for p in out.iterdir()]
    assert len(made) == 1 and made[0].suffix == ".zip", made
    text = _visible_text(page)
    assert made[0].name in text and "채팅에 올려 주세요" in text and "MB)" in text
    assert "없음" in text and "요약.txt" in text                          # 가짜 NAS 에서 연결이 안 되는 장비
    assert [d for d, _t, _x in seen] == sorted(d for d, _t, _x in seen) and K.PACK_STEP_ZIP in seen[-1][2]      # 막대는 뒤로 가지 않고 마지막 단계까지
    assert page._b_pack_run.text() == K.PACK_RUN and page._b_pack_run.isEnabled() and page._b_run.isEnabled()
    assert not page._pack_bar.isVisibleTo(page) and page._b_pack_open.property("role") == "default" and not page._pack_eta.isVisibleTo(page)
    page._b_pack_open.click()
    assert opened == [str(out)]
    page._pack_days.setValue(7)                                            # 다음 것을 준비하면 앞 결과는 치운다
    assert not page._pack_ok.isVisibleTo(page) and page._b_pack_open.property("role") == "ghost" and page._pack_eta.isVisibleTo(page)


def test_pack_card_stops_and_shows_errors(window, styled_qapp, monkeypatch, tmp_path):
    """멈춤은 한 번만 받고 거기까지 담은 zip 을 알려 준다. 실패하면 카드와 창에 까닭을 적고, 다른 일이 돌 때는 시작하지 않는다."""
    import threading

    from PyQt6.QtCore import QThread, pyqtSignal

    from aoi_capacity import i18n
    from aoi_capacity.ui import main_window
    from aoi_capacity.ui.pages import collect_page as cp

    K = i18n.KO
    errors, asked, outcome = [], [], []
    monkeypatch.setattr(main_window.sheets, "error", lambda _w, title, text: errors.append((title, text)))

    class FakeWorker(QThread):
        log = pyqtSignal(str)
        progress = pyqtSignal(int, int, str)
        done = pyqtSignal(object, str)

        def __init__(self, cfg, days, lots, out_dir, parent=None):
            super().__init__(parent)
            asked.append((days, lots, out_dir))
            self._stop = threading.Event()

        def stop(self):
            self._stop.set()

        def run(self):
            self.progress.emit(250, 600, "3/6  x")
            self._stop.wait(10)
            self.done.emit(*outcome[0])

    monkeypatch.setattr(cp.pack_worker, "PackWorker", FakeWorker)
    page = window.collect_page
    page.wait_for_plan()
    page._pack_days.setValue(45)
    page._pack_lot.setText("pbf, DDN")
    page._pack_out.setText(str(tmp_path))

    def go():
        page._b_pack_run.click()
        _pump(styled_qapp, 0.1)
        assert page._pack_status.text() == "3/6  x" and page._pack_bar.value() == 250 and page._pack_bar.maximum() == 600
        page._b_pack_run.click()                                           # 도는 중에 다시 누르면 멈춤
        assert page._pack_status.text() == K.PACK_STOPPING and not page._b_pack_run.isEnabled()
        end = time.time() + 5
        while page._pack_worker is not None and time.time() < end:
            _pump(styled_qapp)
        _pump(styled_qapp, 0.1)
        assert page._b_pack_run.isEnabled() and page._b_pack_run.text() == K.PACK_RUN

    outcome[:] = [({"files": [str(tmp_path / "AOI_1_1.zip"), str(tmp_path / "AOI_1_2.zip")], "bytes": 31_400_000, "stopped": True, "missed": [],
                    "no_wafer": ["K3"], "wafers": 0, "lots_missing": ["DDN"]}, "")]
    go()
    assert asked == [(45, "pbf, DDN", str(tmp_path))]
    text = _visible_text(page)
    assert K.PACK_DONE_MANY_FMT.format(n=2, mb="29.9", names="AOI_1_1.zip, AOI_1_2.zip") in text and K.PACK_STOPPED in text
    assert K.PACK_NO_WAFER_FMT.format(names="K3") in text and K.PACK_LOTS_MISSING_FMT.format(names="DDN") in text and not errors
    outcome[:] = [(None, "디스크가 가득 찼습니다")]
    go()
    assert errors == [(K.PACK_TITLE, "디스크가 가득 찼습니다")] and "디스크가 가득 찼습니다" in _visible_text(page)
    assert not page._pack_ok.isVisibleTo(page) and page._b_pack_open.property("role") == "ghost"
    for busy in ("_gap_worker", "_pub_worker", "_perf_worker"):
        errors.clear()
        setattr(page, busy, object())
        page._sync_buttons()
        assert not page._b_pack_run.isEnabled()
        page._on_pack()
        setattr(page, busy, None)
        assert page._pack_worker is None and errors == [(K.PACK_TITLE, K.PACK_BUSY)], busy


def test_closing_while_packing_never_destroys_a_running_thread(window, monkeypatch):
    """담는 중에 창을 닫으면 멈춤을 보내고 기다린다. 그래도 안 끝나면(느린 NAS · 큰 캐시) 떼어 붙잡아 두어 앱이 죽지 않게 한다."""
    from aoi_capacity.ui.pages import collect_page as cp

    calls = []

    class Stuck:
        def stop(self):
            calls.append("stop")

        def wait(self, ms):
            calls.append(ms)
            return False

        def setParent(self, parent):
            calls.append(parent)

    monkeypatch.setattr(cp, "_ORPHAN_THREADS", [])
    page = window.collect_page
    page._pack_worker = stuck = Stuck()
    page.shutdown(ms=5)
    assert calls == ["stop", 5, None] and cp._ORPHAN_THREADS == [stuck] and page._pack_worker is None


def test_pack_card_shows_minutes_while_the_first_lookup_still_runs(styled_qapp):
    """창을 막 열면 계획 조회가 도는 동안(현장 캐시는 10초 넘게)에도 걸릴 시간이 보인다 — 빈 줄이 아니다."""
    from aoi_capacity import i18n
    from aoi_capacity.ui.pages.collect_page import CollectPage

    page = CollectPage()                                                   # 이벤트를 돌리지 않아 조회 결과는 아직 오지 않았다
    try:
        assert page._lot_index is None and page._pack_eta.text() == i18n.KO.PACK_ETA_FMT.format(n=3)
    finally:
        page.wait_for_plan()
        page.shutdown()


def test_pack_card_shows_wafers_and_minutes_before_pressing(window, styled_qapp):
    """누르기 전에 적은 LOT 의 Wafer 수와 걸릴 시간을 보여 준다 — 수집한 데이터에서 앞글자로 센다(NAS 접근 없음)."""
    import datetime as dt

    from aoi_capacity import i18n, pack

    K = i18n.KO
    page = window.collect_page
    page.wait_for_plan()
    _pump(styled_qapp, 0.2)
    assert page._pack_days.value() == pack.DEFAULT_DAYS and page._lot_index == {}       # 아직 수집한 것이 없다
    window._start_collect(False, False)
    end = time.time() + 20
    while window.is_collecting() and time.time() < end:
        _pump(styled_qapp)
    page.wait_for_plan()
    _pump(styled_qapp, 0.3)
    assert page._lot_index, "계획 조회가 LOT 표도 함께 가져온다"
    near, old = dt.date.today() - dt.timedelta(days=2), dt.date.today() - dt.timedelta(days=20)
    page._lot_index = {"PBF-PI2": {near.isoformat(): 26, old.isoformat(): 25}, "PBF-PI3": {near.isoformat(): 1}, "BIG-1": {near.isoformat(): 700}}
    page._pack_lot.setText("pbf")
    assert page._pack_eta.text() == K.PACK_ETA_LOT_FMT.format(n=6, wafers=52)
    page._pack_days.setValue(7)
    assert page._pack_eta.text() == K.PACK_ETA_LOT_FMT.format(n=5, wafers=27)
    page._pack_lot.setText("PBF, zzz")
    assert page._pack_eta.text() == K.PACK_ETA_LOT_FMT.format(n=5, wafers=27) + " · " + K.PACK_ETA_NONE_FMT.format(names="ZZZ")
    page._pack_lot.setText("zzz")
    assert page._pack_eta.text() == K.PACK_ETA_NONE_FMT.format(names="ZZZ")
    page._pack_lot.setText("big")
    assert page._pack_eta.text() == K.PACK_ETA_CAP_FMT.format(n=23, total=700, wafers=500)
    page._pack_lot.setText("")
    assert page._pack_eta.text() == K.PACK_ETA_FMT.format(n=3)
    page._lot_index = None                                                 # 창을 막 열어 아직 세는 중
    page._pack_lot.setText("pbf")
    assert page._pack_eta.text() == K.PACK_ETA_UNKNOWN_FMT.format(n=3)


def test_pack_card_remembers_days_and_folder(window, styled_qapp, monkeypatch, tmp_path):
    """기간과 저장 위치는 기억한다. 처음에는 바탕화면의 '분석용 자료 수집' 폴더를, 없으면 데이터 폴더 아래를 쓴다."""
    from aoi_capacity import i18n
    from aoi_capacity.ui.pages import collect_page as cp
    from aoi_capacity.utils import paths, prefs

    K, page = i18n.KO, window.collect_page
    desk = tmp_path / "Desktop"
    monkeypatch.setattr(cp.QStandardPaths, "writableLocation", lambda _where: str(desk))
    assert cp._pack_dir("") == str(paths.data_root() / K.PACK_DIR_NAME)
    (desk / K.PACK_DIR_NAME).mkdir(parents=True)
    assert cp._pack_dir("") == str(desk / K.PACK_DIR_NAME)
    (desk / K.PACK_DIR_PARENTS[0] / K.PACK_DIR_NAME).mkdir(parents=True)
    assert cp._pack_dir("") == str(desk / K.PACK_DIR_PARENTS[0] / K.PACK_DIR_NAME)
    assert cp._pack_dir("D:/mine") == "D:/mine"
    page._pack_days.setValue(60)
    assert prefs.load().pack_days == 60
    monkeypatch.setattr(cp.QFileDialog, "getExistingDirectory", lambda *_a: str(tmp_path / "mine"))
    page._b_pack_browse.click()
    assert page._pack_out.text() == str(tmp_path / "mine") and prefs.load().pack_dir == str(tmp_path / "mine")
    page._pack_out.setText("  ")                                          # 비우면 처음 자리로
    page._pack_out.editingFinished.emit()
    assert prefs.load().pack_dir == "" and page._pack_out.text() == cp._pack_dir("")


def test_plan_lookups_run_one_at_a_time_and_dates_wait_for_a_pause(window, styled_qapp, monkeypatch):
    """12/13 L1: 계획 조회는 한 번에 하나 — 도는 중에 또 바뀌면 끝난 뒤 최신 것 한 번만. 날짜 칸은 멈춘 뒤 0.3초에 한 번."""
    import threading
    from PyQt6.QtCore import QDate
    from aoi_capacity import collect, i18n
    from aoi_capacity.ui.pages import collect_page as cp

    page = window.collect_page
    page.wait_for_plan()
    _pump(styled_qapp, 0.2)
    real, gate, live, peak = collect.plan_run, threading.Event(), [0], [0]
    lock = threading.Lock()

    def slow(cfg, **k):
        with lock:
            live[0] += 1
            peak[0] = max(peak[0], live[0])
        gate.wait(5)
        try:
            return real(cfg, **k)
        finally:
            with lock:
                live[0] -= 1

    monkeypatch.setattr(cp.collect, "plan_run", slow)
    for _ in range(5):
        page.refresh_plan()
    assert page._plan_again and page._plan.text() == i18n.KO.COLLECT_PLAN_LOADING
    gate.set()
    page.wait_for_plan()
    _pump(styled_qapp, 0.3)
    assert peak[0] == 1                                     # 겹쳐 돈 적이 없다
    assert page._plan_worker is None and not page._plan_again
    assert page._plan.text() not in ("", i18n.KO.COLLECT_PLAN_LOADING)

    page._mode = "range"                                    # 캐시 없는 가짜 NAS 라 카드는 잠겨 있다 — 날짜 칸 연결만 본다
    page._r_from.setDate(page._r_from.date().addDays(-1))
    assert page._plan_timer.isActive() and page._plan_worker is None    # 바로 읽지 않는다
    _pump(styled_qapp, cp.PLAN_DEBOUNCE_MS / 1000 + 0.15)
    page.wait_for_plan()
    assert page._plan_worker is None
    page._mode = "normal"


def test_plan_failure_says_so_instead_of_an_empty_line(window, styled_qapp, monkeypatch):
    """12/13 L1: 계획을 못 읽으면 빈칸이 아니라 '못 읽음' 한 줄."""
    from aoi_capacity import i18n
    from aoi_capacity.ui.pages import collect_page as cp

    page = window.collect_page
    page.wait_for_plan()

    def boom(cfg, **k):
        raise OSError("cache locked")

    monkeypatch.setattr(cp.collect, "plan_run", boom)
    page.refresh_plan()
    page.wait_for_plan()
    _pump(styled_qapp, 0.2)
    assert page._plan.text() == i18n.KO.COLLECT_PLAN_FAILED


def test_stop_during_html_says_it_finishes_the_page_and_the_result_says_so(window, styled_qapp):
    """12/13 L2: 화면 만들기 · 배포 중의 중지는 '화면은 마저 만들고 남은 배포는 건너뜀' — 멈추는 중에도 지금 단계는 흐린 줄, 끝 문구에도 남는다."""
    from aoi_capacity import i18n
    from aoi_capacity.workers.collector import CollectResult

    page = window.collect_page
    pg = page._progress                                        # 12/17: 수집 진행은 덮개 대신 수집 화면 안 6단계 표
    page.progress_start()

    class W:
        phase = "html"
        stopped = False

        def isRunning(self):
            return True

        def stop(self):
            self.stopped = True

    fake = W()
    window._worker = fake
    window._stop_collect()
    assert fake.stopped and pg.phase_text() == i18n.KO.LOADING_STOPPING_NOTE_FINISH
    assert not page._b_stop.isEnabled() and page._b_stop.text() == i18n.KO.LOADING_STOPPING
    page.progress(0, 0, "캐시 저장 중")
    assert pg.phase_text() == i18n.KO.LOADING_STOPPING_NOTE_FINISH and pg._detail.text() == "캐시 저장 중"
    fake.phase = "collect"
    page.progress_start()
    window._stop_collect()
    assert pg.phase_text() == i18n.KO.LOADING_STOPPING_NOTE
    assert not window.overlay.isVisible()                      # 수집은 덮개를 띄우지 않는다
    window._worker = None
    page.progress_finish("stopped")
    assert page._b_stop.text() == i18n.KO.BTN_STOP

    shown = []
    window.collect_page.show_done = lambda text: shown.append(text)
    window._on_collect_done(window._collect_token, CollectResult(rows=1, devices=1, stop_late=True))
    assert shown and shown[0].endswith(i18n.KO.COLLECT_DONE_STOP_LATE)


def test_startup_update_check_does_not_interrupt_a_running_collect(window, styled_qapp, monkeypatch):
    """12/13 L3: 수집 중에 시작 확인이 새 버전을 찾으면 묻지 않고 배지만. 확인이 실패해도 수집 덮개를 닫지 않는다."""
    from aoi_capacity.ui import main_window as mw

    asked = []
    monkeypatch.setattr(mw.sheets, "ask", lambda _w, title, body: asked.append(body) or mw.SB.No)
    monkeypatch.setattr(mw.sheets, "info", lambda *a: None)
    monkeypatch.setattr(mw.MainWindow, "_updater", staticmethod(lambda: type("U", (), {"is_git_checkout": staticmethod(lambda: False)})))
    monkeypatch.setattr(mw.MainWindow, "is_collecting", lambda self: True)
    info = {"sha": "b" * 40, "message": "", "current": True, "repo": "r", "branch": "main"}
    window._update_worker = mw._UpdateWorker(window._update_token, "check")
    window._on_update_checked(window._update_token, False, ("update", info))
    assert asked == [] and window.nav.update_text() == "새 버전 bbbbbbb 받기"

    window.overlay.show_overlay("수집")
    window._on_update_failed(window._update_token, "boom")
    assert window.overlay.isVisible()                      # 확인 실패는 수집 덮개를 건드리지 않는다
    window._update_worker = mw._UpdateWorker(window._update_token, "apply", info=info)
    monkeypatch.setattr(mw.sheets, "error", lambda *a: None)
    window._on_update_failed(window._update_token, "boom")
    assert not window.overlay.isVisible()                  # 적용 실패는 자기 덮개를 닫는다


def test_status_summary_line_shows_last_collect_and_survives_restart(window, styled_qapp):
    """12/16 상태 요약 줄(개편안 B 발전판): 수집이 끝나면 제목 아래에 '마지막 수집 · 읽은 Report · 접근 못 한 장비'.
    접근 못 한 장비 수를 누르면 장비 목록으로 가고, 요약은 설정 파일에 남아 창을 다시 열어도 보인다."""
    from aoi_capacity import i18n
    from aoi_capacity.utils import prefs
    from aoi_capacity.workers.collector import CollectResult

    K = i18n.KO
    window.nav.set_current("collect")
    page = window.collect_page
    res = CollectResult(rows=10, devices=3, reports_read=1234,
                        dev_meta=[{"name": "AOI-1"}, {"name": "AOI-2"}, {"name": "AOI-9", "error": "접근 거부"}])
    window._on_collect_done(window._collect_token, res)
    _pump(styled_qapp)
    assert page._sum_when.text() == K.SUMMARY_LAST_FMT.format(when=K.SUMMARY_JUST_NOW)
    assert page._sum_reports.text() == K.SUMMARY_REPORTS_FMT.format(n="1,234") and page._sum_reports.isVisible()
    assert page._sum_bad.isVisible() and page._sum_bad.text() == K.SUMMARY_UNREACHABLE_FMT.format(n=1)
    assert "AOI-9" in page._sum_bad.toolTip() and not page._sum_ok.isVisible()
    page._sum_bad.click()
    assert window.nav.current() == "devices"
    window.nav.set_current("collect")
    saved = prefs.load().extra["last_collect"]
    assert saved["reports"] == 1234 and saved["unreachable"] == ["AOI-9"]

    text = page._sum_reports.text()
    page._last_summary = None                              # 창을 다시 연 것과 같다 — 기억을 비우고 설정 파일에 남긴 요약을 읽는다
    page._sum_reports.setText("")
    page.update_summary()
    assert page._sum_reports.text() == text and not page._sum_bad.isHidden()

    window._on_collect_done(window._collect_token, CollectResult(rows=10, devices=2, reports_read=5, dev_meta=[{"name": "AOI-1"}, {"name": "AOI-2"}]))
    _pump(styled_qapp)
    assert page._sum_ok.isVisible() and not page._sum_bad.isVisible()


def test_status_summary_says_never_before_any_collect(window, styled_qapp):
    from aoi_capacity import i18n
    from aoi_capacity.ui.pages import collect_page as cp
    from aoi_capacity.utils import paths, prefs

    if paths.output_html("").exists():
        paths.output_html("").unlink()
    prefs.patch(extra={})
    page = window.collect_page
    page._last_summary = None
    page.update_summary()
    assert page._sum_when.text() == i18n.KO.SUMMARY_NEVER
    assert page._sum_reports.isHidden() and page._sum_bad.isHidden() and page._sum_ok.isHidden()
    now = 1_000_000.0
    assert cp.ago_text(now - 30, now) == i18n.KO.SUMMARY_JUST_NOW
    assert cp.ago_text(now - 12 * 60, now) == i18n.KO.SUMMARY_MIN_AGO_FMT.format(n=12)
    assert cp.ago_text(now - 3 * 3600, now) == i18n.KO.SUMMARY_HOUR_AGO_FMT.format(n=3)


def test_nav_problem_badge_follows_the_status_summary(window, styled_qapp):
    """12/16 위 바 '장비 목록' 옆 '문제 n대'(개편안 B 발전판): 상태 요약 줄과 같은 수, 누르면 장비 목록, 문제 없으면 숨김."""
    from aoi_capacity import i18n
    from aoi_capacity.workers.collector import CollectResult

    nav = window.nav
    nav.set_current("collect")
    bad = CollectResult(rows=1, devices=3, reports_read=7,
                        dev_meta=[{"name": "AOI-1"}, {"name": "AOI-8", "error": "x"}, {"name": "AOI-9", "error": "y"}])
    window._on_collect_done(window._collect_token, bad)
    _pump(styled_qapp)
    assert nav.problem_text() == i18n.KO.NAV_PROBLEM_FMT.format(n=2) and nav._problem.isVisible()
    assert "AOI-8" in nav._problem.toolTip() and "AOI-9" in nav._problem.toolTip()
    nav._problem.click()
    assert nav.current() == "devices"
    assert nav._problem.isVisible()                        # 장비 목록 탭에서도 그대로 보인다
    nav.set_current("collect")
    window._on_collect_done(window._collect_token, CollectResult(rows=1, devices=1, reports_read=1, dev_meta=[{"name": "AOI-1"}]))
    _pump(styled_qapp)
    assert nav.problem_text() == "" and nav._problem.isHidden()


def test_run_bar_stays_at_the_bottom_outside_the_scroll(window, styled_qapp):
    """12/16 아래 고정 실행 줄(개편안 B 발전판): 계획 · 상태 · 중지 · 지금 수집 이 스크롤 영역 밖 화면 아래에 있어
    아래 구역을 펼치고 내려가도 보인다."""
    window.nav.set_current("collect")
    page = window.collect_page
    _pump(styled_qapp)
    bar = page._runbar
    for w in (page._plan, page._status, page._b_stop, page._b_run, page._b_done_open, page._resume):
        assert bar.isAncestorOf(w)
    assert not page._scroll.widget().isAncestorOf(page._b_run)
    page._scroll.verticalScrollBar().setValue(page._scroll.verticalScrollBar().maximum())
    _pump(styled_qapp)
    assert page._b_run.isVisible() and bar.geometry().bottom() <= page.height()
    assert bar.geometry().top() >= page._scroll.geometry().bottom()


def test_mode_list_shows_five_rows_and_opens_only_the_picked_one(window, styled_qapp):
    """12/17 수집 방법 한 줄 목록: 다섯 방법이 한 목록에 위에서부터 한 줄씩(2×2 격자 · 접기 없음).
    고른 줄만 '무엇을 하나' 와 입력칸이 펼쳐지고, 다른 줄을 고르면 앞 줄은 접힌다."""
    from aoi_capacity.ui.pages import collect_page as cp

    window.nav.set_current("collect")
    page = window.collect_page
    page.wait_for_plan()
    _pump(styled_qapp, 0.2)
    rows = [page._cards[k] for k in cp.MODES]
    assert len({id(r.parentWidget()) for r in rows}) == 1                       # 한 목록 안
    ys = [r.geometry().y() for r in rows]
    assert ys == sorted(ys) and len(set(ys)) == len(ys)                         # 위에서부터 한 줄씩
    assert len({r.geometry().x() for r in rows}) == 1                           # 옆으로 나란히 놓인 칸이 없다
    assert page._cards["normal"].detail_shown()
    assert not any(page._cards[k].detail_shown() for k in cp.MODES if k != "normal")
    assert not page._r_from.isVisibleTo(page)                                   # 고르기 전에는 기간 칸이 안 보인다
    page._cards["range"].set_available(True)
    page._pick("range")
    _pump(styled_qapp)
    assert page._cards["range"].detail_shown() and not page._cards["normal"].detail_shown()
    assert page._r_from.isVisibleTo(page)
    page._pick("normal")


def test_progress_table_follows_phases_and_marks_where_it_stopped(window, styled_qapp):
    """12/17 진행 6단계 표: 단계 글자에 따라 앞으로만 가고, 중지 · 실패면 멈춘 단계에 그 글자. 사람이 수집 방법을 고르면 접힌다."""
    from aoi_capacity import i18n

    K = i18n.KO
    window.nav.set_current("collect")
    page = window.collect_page
    pg = page._progress
    assert pg.isHidden()                                       # 수집 전에는 없다
    page.progress_start()
    _pump(styled_qapp)
    assert pg.isVisible() and pg.states() == ["wait"] * 6
    page.progress(0, 0, K.COLLECT_PHASE_DEVICES)
    page.progress(3, 41, K.COLLECT_PHASE_LIST_FMT.format(device="AOI-7", i=3, n=41))
    assert pg.states() == ["done", "active"] + ["wait"] * 4 and pg._count.text() == K.LOADING_COUNT_FMT.format(done=3, total=41)
    page.progress(12, 240, K.COLLECT_PHASE_PARSE_FMT.format(device="AOI-7", name="LOT1_W01.csv"))
    assert pg.step() == 2 and pg.phase_text().startswith("Report") and "LOT1_W01.csv" in pg._detail.text()
    page.progress(13, 240, K.COLLECT_PHASE_LIST_FMT.format(device="AOI-8", i=4, n=41))   # 늦게 온 앞 단계 글자는 되돌리지 않는다
    page.progress(0, 0, "모르는 단계")
    assert pg.step() == 2
    page.progress_device_error("AOI-9")
    page.progress_device_error("AOI-12")
    assert pg.error_text() == K.LOADING_DEVICE_ERR_MORE_FMT.format(name="AOI-9", n=1)
    page.progress(0, 0, K.COLLECT_PHASE_SAVE)
    page.progress_finish("stopped")
    assert pg.states() == ["done"] * 3 + ["stopped"] + ["wait"] * 2
    assert pg._rows[3][2].text() == K.PROGRESS_STATE_STOPPED
    page.progress_start()
    page.progress(0, 0, K.COLLECT_PHASE_WRITE)
    page.progress_finish("failed")
    assert pg.states() == ["done"] * 5 + ["failed"]
    page.progress_start()                                      # 첫 단계 글자 전(설정 · NAS 검사)에 실패 — 어느 단계도 실패로 칠하지 않는다
    page.progress_finish("failed")
    assert pg.states() == ["wait"] * 6 and pg.phase_text() == K.PROGRESS_NOT_STARTED
    page._cards["normal"].picked.emit("normal")                # 사람이 고르면 지난 표는 접힌다
    assert pg.isHidden()
