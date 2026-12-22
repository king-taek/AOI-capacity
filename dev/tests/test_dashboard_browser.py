"""결과 HTML 의 클릭 경로를 진짜 Chromium(Playwright)으로 실측한다 — S06(개선 계획 P4, 9/20).

문자열 검사(`test_template_contract.py`)와 Node 하네스(`test_dashboard_js.py`)는 화면이 **그려지는지**를 보지 못한다.
여기서는 작은 fixture 행을 template 에 박아 파일로 열고(바깥 요청 0건 — file:// 만), 실제로 눌러 본다:
가동률(장비 순서) → 장비 팝업(포커스 · inert · Tab 트랩 · ESC 복귀, D05) → Error 단추 → 유형 팝업 → 추이 → TB500 · Kendall(D59) → 사본 저장(내려받은 파일의 열·풀 구조).
데이터는 수집기의 `collect._embed_rows` 로 접어 넣는다 — 제품이 만드는 HTML 과 같은 계약이다.
콘솔 오류·페이지 오류가 하나라도 있으면 실패.

마커 `browser` — CI 의 browser 잡이 `-m browser` 로 따로 돈다. Playwright(파이썬 패키지)나 Chromium 이 없으면 skip.
Chromium 은 기본 설치 → `PLAYWRIGHT_CHROMIUM_EXECUTABLE` → `/opt/pw-browsers/chromium-*/chrome-linux/chrome` 순으로 찾는다.
네트워크·pip 은 쓰지 않는다.
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys
from pathlib import Path

import pytest

import sample_rows
from aoi_capacity import collect

pytestmark = pytest.mark.browser

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "aoi_capacity" / "ui" / "assets" / "template.html"
DAY = "2026-09-18"


def _ts(hhmm: str, day: str = DAY) -> str:
    """'08:00' → '18-Sep-26 08:00:00 AM' (실장비 Report 표기 — 모델의 P() 가 읽는 형식)."""
    y, m, d = day.split("-")
    mon = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][int(m) - 1]
    h, mi = map(int, hhmm.split(":"))
    return f"{int(d)}-{mon}-{y[2:]} {(h % 12 or 12):02d}:{mi:02d}:00 {'AM' if h < 12 else 'PM'}"


def _row(dev, wafer, s=None, e=None, *, lot="LOT-A", status="Pass", job="J1", report=None, bs=None, be=None, day=DAY, mode=""):
    rep = report or f"{job}_6321_{lot}_{int(day[8:])}-Sep-26_(00.00.00)_BatchReport.htm"
    return {"device": dev, "kind": "", "job": job, "setup": "6321", "lot": lot, "wafer_id": wafer, "status": status,
            "wafer_start_time": _ts(s, day) if s else "", "wafer_end_time": _ts(e, day) if e else "",
            "batch_start": _ts(bs, day) if bs else (_ts(s, day) if s else ""), "batch_end": _ts(be, day) if be else (_ts(e, day) if e else ""),
            "report": rep, "ini_match": "EXACT" if s else "NOT_FOUND", "scan_type": "", "recipe": "", "scan_mode": mode, "data_issue": "",
            "faults": "3" if status == "Pass" else ""}


def _fixture_rows():
    rows = []
    # AOI-1: 정상 스캔 두 Lot + Error 하나(원인 ALIGN) + INI 없는 Pass 행(배치 창 추정)
    for i in range(6):
        rows.append(_row("AOI-1", f"W{i}", f"08:{i*5:02d}", f"08:{i*5+4:02d}", lot="LOT-A", job="TB500_RDL2", mode="MULTI"))
    rows.append(_row("AOI-1", "E1", "09:00", "09:03", lot="LOT-B", status="Alignment Error.", job="TB500_RDL2"))
    for i in range(4):
        rows.append(_row("AOI-1", f"X{i}", f"10:{i*6:02d}", f"10:{i*6+5:02d}", lot="LOT-C", job="R_KENDALL_A0_FS"))
    rows.append(_row("AOI-1", "N1", lot="LOT-D", bs="11:00", be="11:30", job="J-OTHER"))
    # AOI-2: Test Lot + 스캔
    for i in range(3):
        rows.append(_row("AOI-2", f"T{i}", f"07:{i*10:02d}", f"07:{i*10+8:02d}", lot="TEST-LOT"))
    for i in range(3):
        rows.append(_row("AOI-2", f"S{i}", f"12:{i*10:02d}", f"12:{i*10+9:02d}", lot="LOT-E"))
    # AOI-10: 홈 목록이 번호순(AOI-2 뒤)인지 보기 위한 한 Lot — 사전순이면 AOI-1 다음에 온다
    for i in range(2):
        rows.append(_row("AOI-10", f"K{i}", f"09:{i*10:02d}", f"09:{i*10+8:02d}", lot="LOT-K", job="TB500_RDL3"))
    # 전날(9/17): AOI-1 에 Error 하나 — Error 탭의 '최근 7일' 이 이틀이 되어 기간 팝업(여러 날)을 검사할 수 있다
    rows.append(_row("AOI-1", "P1", "14:00", "14:03", lot="LOT-P", status="Scan Error.", job="TB500_RDL2", day="2026-09-17"))
    for i in range(3):
        rows.append(_row("AOI-1", f"Q{i}", f"15:{i*5:02d}", f"15:{i*5+3:02d}", lot="LOT-Q", job="TB500_RDL2", day="2026-09-17", mode="SINGLE"))
    return rows


def _meta():
    return {"generated": f"{DAY} 13:00", "generated_iso": f"{DAY}T13:00:00", "mode": "auto",
            "scope": {"restricted": True, "devices": ["AOI-1", "AOI-2", "AOI-3", "AOI-10"]},
            "devices": [{"name": d, "note": f"X:\\{d}", "report_dir": "Report", "status": "ok"} for d in ("AOI-1", "AOI-2", "AOI-3", "AOI-10")]}


def _embedded() -> dict:
    emb = collect._embed_rows(_fixture_rows())          # 제품과 같은 접기(24열 · 문자열 풀)
    emb["meta"] = _meta()
    return emb


def _build_html(tmp_path: Path) -> Path:
    emb = _embedded()
    tpl = TEMPLATE.read_text(encoding="utf-8")
    assert "__DATA__" in tpl
    out = tmp_path / "AOI_capacity.html"
    out.write_text(tpl.replace("__DATA__", json.dumps(emb, ensure_ascii=False).replace("</", "<\\/"), 1), encoding="utf-8")
    return out


def _launch(pw):
    """Chromium 을 찾는다 — 기본 설치 → 환경변수 → /opt/pw-browsers. 다 실패하면 None."""
    candidates = [None, os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE") or None]
    candidates += sorted(glob.glob("/opt/pw-browsers/chromium-*/chrome-linux/chrome"), reverse=True)
    last = None
    for exe in candidates:
        if exe is not None and not Path(exe).is_file():
            continue
        try:
            return pw.chromium.launch(executable_path=exe) if exe else pw.chromium.launch()
        except Exception as e:  # noqa: BLE001 — 설치 상태에 따라 예외 종류가 다르다
            last = e
    pytest.skip(f"Chromium 을 띄우지 못함: {last}")


@pytest.fixture(scope="module")
def page_factory():
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    with sync_playwright() as pw:
        browser = _launch(pw)
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def page(page_factory, tmp_path):
    html = _build_html(tmp_path)
    ctx = page_factory.new_context(viewport={"width": 1280, "height": 800})
    pg = ctx.new_page()
    errors: list = []
    pg.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    pg.on("console", lambda m: errors.append("console: " + m.text) if m.type == "error" else None)
    requests: list = []
    pg.on("request", lambda r: requests.append(r.url) if not r.url.startswith(("file:", "blob:")) else None)   # blob: = 시작 화면 Worker(파일 안 스크립트로 만든 주소)
    pg.goto(html.as_uri())
    pg.wait_for_selector('main[data-key^="view:"]')          # 로더(main) 가 먼저 그려지고 다음 틱에 화면이 온다
    yield pg, errors, requests
    ctx.close()


_BOOT_WATCH = """(() => { window.__boot = {}; new MutationObserver(() => { const b = document.getElementById('aoi-boot');
  if (b && !window.__boot.seen) window.__boot.seen = performance.now();
  if (!b && window.__boot.seen && !window.__boot.gone) window.__boot.gone = performance.now(); }).observe(document, {childList: true, subtree: true}); })()"""


@pytest.mark.parametrize("lot_only", [False, True])
def test_boot_screen_covers_four_seconds_then_reveals_the_real_screen(page_factory, tmp_path, lot_only):
    """시작 화면(D105): 덮개가 곧바로 뜨고, 화면은 그 아래에서 먼저 그려지며, 페이지를 연 때부터 4초가 차기 전에는 걷히지 않는다.
    로딩이 짧으면 4초 무렵 걷힌다. LOT 추적 배포 파일(lot_only)도 같은 장면. 바깥 요청 0건."""
    emb = _embedded()
    if lot_only:
        emb["meta"]["lot_only"] = True
    out = tmp_path / "boot.html"
    tpl = TEMPLATE.read_text(encoding="utf-8")
    if lot_only:                                    # write_html(lot_only) 처럼 웨이퍼 장면을 고른다
        tpl = tpl.replace('<html lang="ko" ', '<html lang="ko" data-boot="lot" ', 1)
    out.write_text(tpl.replace("__DATA__", json.dumps(emb, ensure_ascii=False).replace("</", "<\\/"), 1), encoding="utf-8")
    ctx = page_factory.new_context(viewport={"width": 1280, "height": 800})
    pg = ctx.new_page()
    errors, requests = [], []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.on("request", lambda r: requests.append(r.url) if not r.url.startswith(("file:", "blob:")) else None)
    pg.add_init_script(_BOOT_WATCH)
    pg.goto(out.as_uri())
    pg.wait_for_selector('main[data-key="view:%s"]' % ("lot" if lot_only else "home"))
    assert pg.locator("#aoi-boot .tx .tk").count() >= 7                     # 화면은 이미 그려졌고 덮개(막대 글자 줄 7개)는 아직 있다 — 캔버스 · Worker 없음
    assert pg.evaluate("document.querySelectorAll('#aoi-boot canvas').length") == 0
    assert pg.evaluate("getComputedStyle(document.getElementById('aoi-boot')).pointerEvents") == "none"
    assert pg.locator('script#boot').count() == 1                       # 덮개를 지우는 줄이 스크립트 자신을 지우지 않는다(id 가 다르다)
    pg.wait_for_selector("#aoi-boot", state="detached", timeout=15000)
    t = pg.evaluate("window.__boot")
    assert t.get("seen") is not None and 3990 <= t["gone"] < 6500, t
    assert not errors and not requests
    ctx.close()


def _active(pg):
    return pg.evaluate("(() => { const a = document.activeElement; return a ? [a.tagName, a.getAttribute('data-fk') || a.id || ''] : null; })()")


def test_home_renders_and_makes_no_external_request(page):
    pg, errors, requests = page
    text = pg.inner_text("main")
    assert "AOI-1" in text and "AOI-2" in text and "평균 가동률" in text
    assert "기록 없음 1대" in text                       # AOI-3 은 기록이 없다 — 평균에서 빼고 대수만(D06·D57)
    assert requests == [] and errors == []


def test_device_popup_focus_inert_tab_trap_and_escape_return(page):
    pg, errors, _ = page
    row = pg.locator('button.rowbtn[data-fk="dev:AOI-1"]')
    row.focus()
    pg.keyboard.press("Enter")
    pg.wait_for_selector('.dlg[data-dlg="dev"]')
    assert _active(pg) == ["H2", "dlg-dev-title"]                                   # 열리면 제목으로
    assert pg.evaluate("document.querySelector('#app>.stage').inert") is True       # 아래 화면은 막힌다
    dlg = pg.locator('.dlg[data-dlg="dev"]')
    assert dlg.get_attribute("aria-labelledby") == "dlg-dev-title"
    for _ in range(25):                                                              # Tab 은 팝업 안에서만 돈다
        pg.keyboard.press("Tab")
        assert pg.evaluate("(() => { const d = document.querySelector('.dlg[data-dlg=\"dev\"]'); return d.contains(document.activeElement); })()")
    assert "Wafer 12장 중 1장은 INI(시각 기록)가 없어" in dlg.inner_text()           # D56②·D58 안내(행 12 = Pass 10 + Error 1 + INI 없는 Pass 1)
    pg.locator("button.callout").first.click()
    pg.wait_for_selector(".sel")
    assert "Report 열기" in pg.locator(".sel").inner_text()
    pg.keyboard.press("Escape")
    pg.wait_for_selector('.dlg[data-dlg="dev"]', state="detached")
    assert _active(pg) == ["BUTTON", "dev:AOI-1"]                                   # 닫히면 열었던 행으로
    assert pg.evaluate("document.querySelector('#app>.stage').inert") is False
    assert errors == []


def test_error_popup_type_popup_trend_and_report_tab(page):
    pg, errors, _ = page
    pg.locator('button[data-fk="nav:errors"]').click()
    pg.wait_for_selector('main[data-key="view:errors"]')   # 새 화면은 표시자가 출발한 두 프레임 뒤에 그린다
    pg.wait_for_selector("main")
    assert "Error 대기" in pg.inner_text("main")                                     # D11 지표 이름
    pg.locator("button.rowbtn").filter(has_text="ALIGN_ERROR").first.click()
    pg.wait_for_selector('.dlg[data-dlg="type"]')
    assert "ALIGN_ERROR" in pg.locator('.dlg[data-dlg="type"] h2').inner_text()
    pg.keyboard.press("Escape")
    pg.wait_for_selector('.dlg[data-dlg="type"]', state="detached")
    pg.locator("button.rowbtn").filter(has_text=re.compile(r"AOI-1(?!\d)")).first.click()   # 장비별 → Error 상세 팝업(AOI-10 이 아니라)
    pg.wait_for_selector('.dlg[data-dlg="err"]')
    err = pg.locator('.dlg[data-dlg="err"]').inner_text()
    assert "Error 대기" in err and "ALIGN_ERROR" in err and "Alignment Error." in err
    pg.keyboard.press("Escape")
    pg.wait_for_selector('.dlg[data-dlg="err"]', state="detached")
    assert pg.locator('button[data-fk="nav:trend"]').count() == 0 and pg.locator('button[data-fk="nav:kla"]').count() == 0   # 10/5: 추이 · KLA 탭 없음
    pg.locator('button[data-fk="nav:report"]').click()
    pg.wait_for_selector('main[data-key="view:report"]')   # 새 화면은 표시자가 출발한 두 프레임 뒤에 그린다
    rpt = pg.inner_text("main")
    assert "TB500 · Kendall" in rpt and "개 Job 만 봅니다" in rpt                    # D59
    assert "Defect (장당 중앙)" in rpt and "수집 예정" not in rpt                      # D08 · 11/26 RDL-17 중앙
    assert errors == []


def test_narrow_viewport_has_no_horizontal_page_scroll(page):
    pg, errors, _ = page
    pg.set_viewport_size({"width": 390, "height": 800})
    pg.locator('button[data-fk="nav:report"]').click()
    pg.wait_for_selector('main[data-key="view:report"]')   # 새 화면은 표시자가 출발한 두 프레임 뒤에 그린다
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390
    assert errors == []


def test_home_rows_follow_device_order_and_save_copy_refolds_the_same_columns(page, tmp_path):
    """홈 목록은 devices.sort_key 순(AOI-1 · AOI-2 · AOI-3 · AOI-10 — 사전순이면 AOI-10 이 AOI-2 앞), '사본 저장' 이 내려준 HTML 은
    수집기가 준 열·풀 구조 그대로이고 펼치면 같은 행이다(saveHtml, D16 이전부터의 계약)."""
    pg, errors, requests = page
    order = pg.evaluate("[...document.querySelectorAll('main button.rowbtn[data-fk^=\"dev:\"]')].map(b => b.dataset.fk)")
    assert order == ["dev:AOI-1", "dev:AOI-2", "dev:AOI-3", "dev:AOI-10"]   # 번호순 — 사전순이면 AOI-10 이 AOI-2 앞에 온다
    assert pg.evaluate("document.getElementById('embedded').textContent") == ""   # PH-08: 읽은 원문은 문서에서 비운다 — 사본은 아래처럼 같다
    with pg.expect_download() as dl:
        pg.get_by_role("button", name="사본 저장").click()
    saved = Path(dl.value.path()).read_text(encoding="utf-8")
    emb0 = _embedded()
    emb1 = sample_rows.embedded(saved)
    assert emb1["cols"] == emb0["cols"] and set(emb1["pooled"]) == set(emb0["pooled"])
    rows0, _ = sample_rows.unfold(emb0)
    rows1, meta1 = sample_rows.unfold(emb1)
    assert rows1 == rows0
    assert meta1["mode"] == "saved" and meta1.get("saved_iso") and meta1["generated_iso"] == emb0["meta"]["generated_iso"]
    assert "__DATA__" not in saved and requests == [] and errors == []
    # 시작 화면(D105, PR #14 리뷰): 덮개가 아직 있을 때(연 지 4초 안) 저장해도 사본은 boot 스크립트를 품고 덮개는 품지 않는다 —
    # 예전엔 덮개와 스크립트가 같은 id 라 스크립트가 자기를 지워, 사본을 열면 덮개가 영원히 남을 수 있었다
    assert saved.count('<script id="boot">') == 1 and '<div id="aoi-boot"' not in saved
    copy = tmp_path / "saved_copy.html"
    copy.write_text(saved, encoding="utf-8")
    pg2 = pg.context.new_page()
    pg2.goto(copy.as_uri())
    pg2.wait_for_selector('main[data-key="view:home"]')
    pg2.wait_for_selector("#aoi-boot", state="attached")
    pg2.wait_for_selector("#aoi-boot", state="detached", timeout=15000)
    pg2.close()


def test_render_morphs_in_place_instead_of_rebuilding(page):
    """깜박임의 근원(#app 통째 innerHTML) 제거 — 상태가 바뀌어도 main·패널·바뀌지 않은 행 노드는 같은 객체로 남는다."""
    pg, errors, _ = page
    pg.evaluate("window.__m = document.querySelector('main'); window.__p = document.querySelector('main .panel'); window.__r = document.querySelector('main button.rowbtn[data-key=\"slot:0\"]'); window.__d0 = window.__r.dataset.row")
    pg.locator('button[data-fk="seg:가동률 낮은 순"]').click()
    pg.wait_for_selector('button[data-fk="seg:가동률 낮은 순"].on')
    assert pg.evaluate("document.querySelector('main') === window.__m && document.querySelector('main .panel') === window.__p")
    # 줄은 제자리(9/24): 순위 칸 노드는 그대로, 그 칸에 오는 장비만 바뀐다 — 행이 자리를 옮기거나 떠오르지 않는다
    assert pg.evaluate("document.querySelector('main button.rowbtn[data-key=\"slot:0\"]') === window.__r")
    assert pg.evaluate("window.__r.dataset.row") != pg.evaluate("window.__d0")
    assert pg.evaluate("[...document.querySelectorAll('main button.rowbtn')].every(r => !r.getAnimations().some(a => a.constructor.name !== 'CSSTransition' && a.effect && a.effect.getKeyframes().some(k => k.transform)))")
    pg.locator('button[data-fk="nav:errors"]').click()
    pg.wait_for_selector('main[data-key="view:errors"]')
    assert pg.evaluate("document.querySelector('main[data-key=\"view:errors\"]') !== window.__m")             # 뷰가 바뀌면 main 은 새 노드
    assert errors == []


def test_error_probability_metric_shows_ratio_of_error_attempts(page):
    """Error 탭 '발생 확률'(10/28): Error 난 LOT 시도 ÷ 전체 시도 — 카드 · 목록이 '확률 | n / m' 으로 바뀌고 콘솔 오류 없음."""
    pg, errors, _ = page
    pg.locator('button[data-fk="nav:errors"]').click()
    pg.wait_for_selector('main[data-key="view:errors"]')
    pg.locator('main button[data-fk="seg:발생 확률"]').click()
    pg.wait_for_selector('main button[data-fk="seg:발생 확률"].on')
    import re
    pg.wait_for_timeout(600)                                                          # 글자 넘김(txMix 0.24s)이 끝난 뒤 읽는다
    txt = re.sub(r"\s+", " ", pg.inner_text("main"))
    assert "Error 발생 확률" in txt and "LOT 시도" in txt and "날짜별 발생 확률" in txt, txt
    assert re.search(r"\d+(\.\d)?% \d+ / \d+", txt), txt
    assert not errors


def test_error_tab_period_popup_filters_and_no_total_link(page):
    """Error 탭: 기간 전체를 고른 채 장비를 누르면 그 기간 그대로(여러 날) · 유형 필터 · '전체 기간 합계로' 없음."""
    pg, errors, _ = page
    pg.locator('button[data-fk="nav:errors"]').click()
    pg.wait_for_selector('main[data-key="view:errors"]')
    assert "전체 기간 합계로" not in pg.inner_text("main")
    pg.locator('main button[data-fk="seg:기간 전체 2일"]').click()        # 10/5: 기간은 헤더에서 — Error 탭은 '일자별' · '기간 전체' 둘
    pg.wait_for_selector('main button[data-fk="seg:기간 전체 2일"].on')
    pg.locator('main .row2[data-row="dev:AOI-1"] .rowbtn').click()
    pg.wait_for_selector('.dlg[data-dlg="err"]')
    txt = pg.locator('.dlg[data-dlg="err"]').inner_text()
    assert "· 2일" in txt and "하루씩 보기" in txt and "날짜별" not in txt and "09/17" in txt      # 9/17 + 9/18 두 날 — 여러 날이면 위 날짜별 막대 없이 아래 막대 하나(ERR-13)
    assert "SCAN_ERROR" in txt and "ALIGN_ERROR" in txt                                      # 두 날의 Error 가 함께
    pg.locator('.dlg[data-dlg="err"] button', has_text="하루씩 보기").click()
    pg.wait_for_selector('.dlg[data-dlg="err"] h3', state="attached")
    # 바뀐 글자는 제자리에서 0.24초 동안 넘어간다(9/24) — 다 넘어간 뒤 읽는다
    pg.wait_for_function("document.querySelector('.dlg[data-dlg=\"err\"]').innerText.includes('언제 났나')", timeout=3000)
    pg.keyboard.press("Escape")
    pg.wait_for_selector('.dlg[data-dlg="err"]', state="detached")
    # 유형 필터: 첫 유형의 깔때기 → 카드 라벨·칩, 목록은 그 유형만
    pg.locator('main .row2[data-row^="type:"] .fbtn').first.click()
    pg.wait_for_selector('main .fchip')
    pg.wait_for_function("document.querySelector('main').innerText.includes('Error (필터)')", timeout=3000)   # 글자 넘김(0.24초) 뒤
    assert "Error (필터)" in pg.inner_text("main") and pg.locator('main .row2[data-row^="type:"]').count() == 1
    pg.locator('main .fchip').first.click()
    pg.wait_for_selector('main .fchip', state="detached")
    assert errors == []


def test_error_lists_keep_rows_in_place_and_only_text_changes(page):
    """Error 탭에서 날짜를 바꿔도 유형별·장비별·Job별 줄은 제자리(순위 칸 slot:i 가 같은 노드 · 이동 트윈 없음)이고
    안의 글자만 바뀐다 — 숫자는 세고 글자는 제자리에서 넘어가며(흐림·번쩍임 없음), 끝나면 정확히 새 값(9/23 사용자 요청: 목록이 출렁인다)."""
    pg, errors, _ = page
    pg.locator('button[data-fk="nav:errors"]').click()
    pg.wait_for_selector('main[data-key="view:errors"]')
    first = 'main .errlist .row2[data-key="slot:0"]'
    assert pg.get_attribute(first, "data-row") == "type:ALIGN_ERROR"                     # 9/18 하루
    pg.evaluate(f"window.__t = document.querySelector('{first}')")
    pg.locator('[data-key="chart:errors"] button[title^="09/17"]').click()
    pg.wait_for_selector('main .errlist .row2[data-row="type:SCAN_ERROR"]')
    assert pg.evaluate(f"document.querySelector('{first}') === window.__t")               # 같은 줄 노드, 내용만 교체
    rows = "[...document.querySelectorAll('main .errlist .row2, main .errlist > .rowbtn')]"
    assert pg.evaluate(f"{rows}.every(r => !r.style.transform && !r.hasAttribute('data-leaving'))")
    assert pg.evaluate(f"typeof gsap === 'undefined' || gsap.getTweensOf({rows}).length === 0")  # Flip·등장 트윈 없음
    pg.wait_for_timeout(450)
    nm = "window.__t.querySelector('[data-tx]')"
    assert pg.evaluate(f"{nm}.textContent") == "SCAN_ERROR"                                    # 넘어가기가 끝나면 정확히 새 이름
    assert pg.evaluate(f"{nm}.__tr") == 1 and pg.evaluate(f"{nm}.getAnimations().length") == 0    # 한 번 넘어갔고, CSS 흐림·깜박임 없음
    bad = pg.evaluate("[...document.querySelectorAll('main .errlist [data-txn][data-txf=\"n\"]')].filter(e => e.textContent !== e.dataset.txn + '건').length")
    assert bad == 0                                                                          # 세기가 끝나면 정확히 새 값
    assert errors == []


def test_bar_value_changes_slide_on_transform_not_width_or_height(page):
    """11/26 ANIM-14: 날짜별 막대(.chart .f)와 Error 목록 막대(.hbar · .jbar)의 값이 바뀌면 폭 · 높이는 새 값으로 한 번에 바뀌고 칠만 transform 으로 미끄러진다
    (프레임마다 배치를 다시 계산하지 않는다) — 같은 노드, 줄 때는 같은 색 꼬리(.fl · --fx)가 빈 곳을 채우고, 끝나면 꼬리 · clip(.flc) 이 남지 않는다.
    토스트도 opacity · transform 만 전환."""
    pg, errors, _ = page
    assert pg.evaluate("getComputedStyle(document.getElementById('toast')).transitionProperty") == "opacity, transform"
    pg.locator('button[data-fk="nav:errors"]').click()
    pg.wait_for_selector('main[data-key="view:errors"]')
    pg.wait_for_timeout(700)
    pg.evaluate("""window.__b = [...document.querySelectorAll('main .chart .f')]; window.__an = [];
        const o = Element.prototype.animate; Element.prototype.animate = function (k, t) { const c = this.closest && this.closest('.chart, .errlist');
          if (c) window.__an.push((this.classList.contains('f') ? 'f ' : this.classList.contains('v') ? 'v ' : 'i ') + Object.keys(k[0]).join() + ' ' + t.duration); return o.call(this, k, t); }; 0;""")
    pg.locator('main .seg button', has_text="발생 확률").first.click()                 # 지표를 바꾸면 날짜별 막대 높이가 바뀐다(fixture: 100% → 28.6%)
    pg.wait_for_selector('main .seg button.on:has-text("발생 확률")')
    sized = pg.evaluate("""document.getAnimations().filter(a => a.effect && a.effect.target && a.effect.target.matches('.hbar>i, .jbar>i, .chart .f')
        && /width|height/.test(a.transitionProperty || '')).length""")
    assert sized == 0                                                                  # width · height 전환 없음
    assert pg.evaluate("window.__an") == ["f transform 380", "v transform 380"]        # 막대와 값 글자가 같이(0.38초)
    assert pg.evaluate("document.querySelectorAll('main .chart .f.fl').length") == 1 and pg.evaluate("document.querySelectorAll('main .chart .flc').length") == 1
    assert pg.evaluate("window.__b.every(e => e.isConnected)")                         # 같은 막대 노드에서 이어 움직인다
    # Error 목록 막대(fixture 는 줄이 모두 100% 라 값을 직접 줄여 본다): 0.2초 ease-out(9/23), 줄어드는 만큼 꼬리
    fx = pg.evaluate("""(() => { const i = [...document.querySelectorAll('main .errlist .hbar>i')].find(e => e.offsetWidth > 0); i.style.width = '30%'; flipBars(document.getElementById('app'));
        return [i.classList.contains('fl'), i.style.getPropertyValue('--fx'), i.getAnimations().map(a => a.effect.getTiming().duration + ' ' + a.effect.getTiming().easing)]; })()""")
    assert fx[0] and float(fx[1].replace("px", "")) > 0 and fx[2] == ["200 ease-out"], fx
    pg.wait_for_timeout(600)
    assert pg.evaluate("document.querySelectorAll('main .fl, main .flc').length") == 0
    assert pg.evaluate("[...document.querySelectorAll('main .hbar>i, main .jbar>i, main .chart .f')].every(e => !e.style.getPropertyValue('--fx'))")
    assert errors == []


def test_popups_stack_behind_each_other_and_escape_closes_the_top(page):
    """팝업이 겹치면 아래 팝업은 닫히지 않고 뒤로 물러난다(behind · inert) — ESC 는 맨 위만 닫는다."""
    pg, errors, _ = page
    pg.locator('button.rowbtn[data-fk="dev:AOI-1"]').click()
    pg.wait_for_selector('.dlg[data-dlg="dev"]')
    pg.locator('.dlg[data-dlg="dev"] button[data-fk="dev:err"]').click()   # 11/25: 단추 이름에 그날 건수('Error 3건 ›' · 'Error 없음 ›')
    pg.wait_for_selector('.dlg[data-dlg="err"]')
    st = pg.evaluate("[...document.querySelectorAll('.ov:not([data-leaving])')].map(o => o.dataset.key + ':' + (o.classList.contains('behind') ? 'behind' : 'top') + ':' + o.inert)")
    assert st == ["ov:dev:behind:true", "ov:err:top:false"]
    assert pg.evaluate("getComputedStyle(document.querySelector('.ov.behind .dlg')).transform") != "none"
    pg.keyboard.press("Escape")
    pg.wait_for_selector('.dlg[data-dlg="err"]', state="detached")
    assert pg.evaluate("[...document.querySelectorAll('.ov:not([data-leaving])')].map(o => o.dataset.key + ':' + o.classList.contains('behind'))") == ["ov:dev:false"]
    pg.keyboard.press("Escape")
    pg.wait_for_selector('.dlg[data-dlg="dev"]', state="detached")
    assert errors == []


def test_report_tab_picks_a_job_and_opens_all_batches_of_a_device(page):
    """10/19 개편: Kendall | TB500 전환 · Job 목록 · 장비 막대 · 더블클릭(또는 상세의 단추) = 그 장비의 모든 배치 팝업(ESC 로 닫힘).
    fixture 의 배치는 표본 5개 미만이라 장비 막대는 비고('계산 못 한 장비'), 팝업은 그래도 모든 배치를 보여 준다."""
    pg, errors, _ = page
    pg.locator('button[data-fk="nav:report"]').click()
    pg.wait_for_selector('main[data-key="view:report"]')
    pg.locator('.bar-h .seg button', has_text="Kendall").click()
    pg.wait_for_function("document.querySelector('main h2').textContent.includes('Kendall FS')", timeout=3000)
    pg.locator('.bar-h .seg button', has_text="TB500").click()
    pg.locator('.lotpick', has_text="RDL2-Multi").click()
    pg.wait_for_function("document.querySelector('main h2').textContent.includes('RDL2-Multi')", timeout=3000)
    assert "5개 미만" in pg.inner_text("main")                                      # 표본이 모자라면 이유를 적는다
    pg.evaluate("rptAllOpen('TB500 RDL2-Multi', 'AOI-1')")
    pg.wait_for_selector('.dlg[data-dlg="rptdev"]')
    dlg = pg.locator('.dlg[data-dlg="rptdev"]').inner_text()
    assert "AOI-1" in dlg and "LOT-A" in dlg and "제외" in dlg                     # 모든 배치(제외된 것과 이유 포함)
    pg.keyboard.press("Escape")
    pg.wait_for_selector('.dlg[data-dlg="rptdev"]', state="detached")
    assert errors == []


def test_brand_mark_has_no_tile_and_replays_every_10_seconds(page_factory, tmp_path):
    """브랜드 표식(10/30 현택): 배경 타일 없음 · 10초마다 저절로 다시 그린다(가짜 시계로 20초를 돌려 두 번), 창이 가려지면 건너뛴다.
    11/25(ANIM-06 · 07): 첫 그리기는 시작 화면이 걷힌 뒤(그 전엔 완성 그림), 다시 그리기는 .again(빈 고리 없이), 팝업이 열려 있으면 그 회차는 건너뛴다."""
    html = _build_html(tmp_path)
    ctx = page_factory.new_context(viewport={"width": 1280, "height": 800})
    pg = ctx.new_page()
    errors: list = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.clock.install()
    pg.goto(html.as_uri())
    pg.clock.run_for(1000)
    pg.wait_for_selector('main[data-key^="view:"]')
    assert pg.locator('.brand .mk svg rect').count() == 0                                # 배경 타일 없음
    assert pg.locator('.brand .mk.play').count() == 0                                    # 덮개 뒤에서는 그리지 않는다(완성 그림)
    pg.clock.run_for(6000)
    pg.wait_for_selector("#aoi-boot", state="detached")
    assert pg.locator('.brand .mk.play:not(.again)').count() == 1                        # 걷힌 뒤 첫 그리기
    pg.evaluate("""window.__replays = 0; new MutationObserver(ms => { for (const m of ms) if (!/\\bplay\\b/.test(m.oldValue || '')) window.__replays++; })
                   .observe(document.querySelector('.brand .mk'), {attributes: true, attributeOldValue: true, attributeFilter: ['class']})""")
    pg.clock.run_for(20500)
    assert pg.evaluate("window.__replays") == 2                                          # 10초 · 20초
    assert pg.locator('.brand .mk.play.again').count() == 1                              # 다시 그리기는 .again
    pg.locator('button.rowbtn[data-fk="dev:AOI-1"]').click()
    pg.wait_for_selector('.dlg[data-dlg="dev"]')
    pg.clock.run_for(10000)
    assert pg.evaluate("window.__replays") == 2                                          # 팝업이 열려 있으면 건너뛴다
    pg.keyboard.press("Escape")
    pg.clock.run_for(1000)
    pg.wait_for_selector('.dlg[data-dlg="dev"]', state="detached")
    pg.evaluate("Object.defineProperty(document, 'hidden', {configurable: true, get: () => true})")
    pg.clock.run_for(10000)
    assert pg.evaluate("window.__replays") == 2                                          # 가려진 창에서는 다시 그리지 않는다
    assert errors == []
    ctx.close()


def test_motion_hooks_lottie_countup_sweep_and_recede(page):
    """움직임의 자리: 브랜드 표식(인라인 SVG · CSS, 10/30) · 'Error 없음' 의 Lottie 체크 · GSAP 카운트업(끝 값이 정확) · 막대 sweep(끝나면 clip-path 남지 않음) · 팝업 뒤 무대 물러남."""
    pg, errors, _ = page
    assert pg.locator('.brand .mk svg circle.bm-a').count() == 2                          # 브랜드 표식(겹 링, 10/30)은 인라인 SVG — 고리 둘(그리기는 덮개가 걷힌 뒤, 11/25)
    pg.locator('button[data-fk="day:prev"]').click()                                     # 날짜를 바꾸면 카드 숫자가 이전 값에서 새 값으로
    pg.wait_for_function("document.querySelector('[data-fk=\"day:date\"]').value === '2026-09-17'")   # 10/6 C8: 하루 날짜는 입력 칸
    pg.wait_for_timeout(900)
    v = pg.locator('main .cards [data-count]').first
    assert v.inner_text() == f"{float(v.get_attribute('data-count')):.1f}"              # 카운트업이 끝나면 정확히 새 값
    assert pg.evaluate("[...document.querySelectorAll('[data-bar]')].every(e => !e.style.clipPath)")   # sweep 뒤 clip-path 정리
    pg.locator('button[data-fk="day:next"]').click()
    pg.wait_for_function("document.querySelector('[data-fk=\"day:date\"]').value === '2026-09-18'")
    pg.locator('button.rowbtn[data-fk="dev:AOI-2"]').click()                              # AOI-2 는 Error 가 없다
    pg.wait_for_selector('.dlg[data-dlg="dev"]')
    assert pg.evaluate("document.querySelector('#app>.stage').classList.contains('behind')")   # 팝업이 열리면 무대가 물러난다
    pg.locator('.dlg[data-dlg="dev"] button[data-fk="dev:err"]').click()   # 11/25: 단추 이름에 그날 건수('Error 3건 ›' · 'Error 없음 ›')
    pg.wait_for_selector('.dlg[data-dlg="err"] .lt-empty .lt svg')                       # Lottie 체크
    pg.keyboard.press("Escape")
    pg.keyboard.press("Escape")
    pg.wait_for_selector('.dlg[data-dlg="dev"]', state="detached")
    assert pg.evaluate("!document.querySelector('#app>.stage').classList.contains('behind')")
    assert errors == []


def test_popup_deck_click_behind_brings_it_to_front_and_stackbar_lists_them(page):
    """팝업 위의 팝업: 뒤 카드는 새 카드의 왼쪽 뒤로 물러나고, scrim 의 그 자리를 누르거나 스택 바의 칩을 누르면 그 팝업이 앞으로 온다."""
    pg, errors, _ = page
    pg.locator('button.rowbtn[data-fk="dev:AOI-1"]').click()
    pg.wait_for_selector('.dlg[data-dlg="dev"]')
    pg.locator('.dlg[data-dlg="dev"] button[data-fk="dev:err"]').click()   # 11/25: 단추 이름에 그날 건수('Error 3건 ›' · 'Error 없음 ›')
    pg.wait_for_selector('.dlg[data-dlg="err"]')
    pg.wait_for_timeout(500)
    # 뒤 카드(dev)는 앞 카드보다 왼쪽에 있다
    lx = pg.evaluate("[document.querySelector('.ov.behind .dlg').getBoundingClientRect().left, document.querySelector('.ov:not(.behind) .dlg').getBoundingClientRect().left]")
    assert lx[0] < lx[1] - 40
    assert pg.evaluate("[...document.querySelectorAll('.stackbar .sb')].map(e => e.classList.contains('cur'))") == [False, True]
    # 스택 바의 첫 칩(장비 팝업) → 앞으로
    pg.locator('.stackbar button.sb').first.click()
    pg.wait_for_timeout(500)
    # 팝업의 DOM 순서는 고정이고 겹침은 z-index 로만 바뀐다(9/24 — 요소를 옮기면 CSS 전환이 끊겨 번쩍였다)
    st = pg.evaluate("[...document.querySelectorAll('.ov:not([data-leaving])')].sort((a, b) => +a.style.zIndex - +b.style.zIndex).map(o => o.dataset.key + ':' + (o.classList.contains('behind') ? 'behind' : 'top'))")
    assert st == ["ov:err:behind", "ov:dev:top"]
    assert pg.evaluate("[...document.querySelectorAll('.ov:not([data-leaving])')].map(o => o.dataset.key)") == ["ov:dev", "ov:err"]
    # scrim 을 뒤 카드가 있는 자리에서 누르면 그 카드가 앞으로, 빈 자리를 누르면 맨 위가 닫힌다
    # 뒤 카드가 보이는 띠(뒤 카드의 왼쪽 ~ 앞 카드의 왼쪽) 가운데를 누른다 — 뷰포트 밖으로 밀린 부분은 뺀다
    r = pg.evaluate("(() => { const b = document.querySelector('.ov.behind .dlg').getBoundingClientRect(), t = document.querySelector('.ov:not(.behind) .dlg').getBoundingClientRect(); return [(Math.max(b.left, 0) + t.left) / 2, Math.max(b.top, 0) + 120]; })()")
    assert r[0] > 8
    pg.mouse.click(r[0], r[1])
    pg.wait_for_timeout(500)
    assert pg.evaluate("document.querySelector('.ov:not(.behind):not([data-leaving]) .dlg').dataset.dlg") == "err"
    pg.mouse.click(5, 700)                                   # 빈 scrim
    pg.wait_for_selector('.dlg[data-dlg="err"]', state="detached")
    assert pg.evaluate("[...document.querySelectorAll('.ov:not([data-leaving]) .dlg')].map(d => d.dataset.dlg)") == ["dev"]
    pg.keyboard.press("Escape")
    pg.wait_for_selector('.dlg[data-dlg="dev"]', state="detached")
    assert errors == []


def test_stackbar_stays_top_left_while_the_popup_scrolls_and_lot_panel_fades_in_once(page):
    """스택 바는 팝업 덮개 밖(#app)에 있어 팝업을 스크롤해도 왼쪽 위에 고정된다(.ov 의 perspective 가 fixed 기준 상자가 되던 문제, 9/24).
    선택 Lot 상세 박스는 처음 나타날 때만 제자리 페이드(fadeIn — 아래에서 올라오지 않음), 다른 Lot 으로 바꾸면 같은 박스에서 글자만 바뀐다."""
    pg, errors, _ = page
    pg.set_viewport_size({"width": 1280, "height": 420})
    pg.locator('button.rowbtn[data-fk="dev:AOI-1"]').click()
    pg.wait_for_selector('.dlg[data-dlg="dev"]')
    pg.locator('.dlg[data-dlg="dev"] button[data-fk="dev:err"]').click()   # 11/25: 단추 이름에 그날 건수('Error 3건 ›' · 'Error 없음 ›')
    pg.wait_for_selector('.stackbar .sb')
    assert pg.evaluate("document.querySelector('.stackbar').parentElement.id") == "app"
    top0 = pg.evaluate("document.querySelector('.stackbar').getBoundingClientRect().top")
    scrolled = pg.evaluate("(() => { const o = document.querySelector('.ov:not(.behind):not([data-leaving])'); o.scrollTop = 400; return o.scrollTop; })()")
    assert scrolled > 0
    assert pg.evaluate("document.querySelector('.stackbar').getBoundingClientRect().top") == top0
    pg.keyboard.press("Escape")
    pg.wait_for_selector('.dlg[data-dlg="err"]', state="detached")
    pg.wait_for_timeout(700)
    calls = pg.locator('.dlg[data-dlg="dev"] .callout')
    assert calls.count() >= 2
    calls.nth(0).click()
    pg.wait_for_selector('.dlg[data-dlg="dev"] .sel')
    assert pg.evaluate("document.querySelector('.dlg[data-dlg=\"dev\"] .sel').getAnimations().map(a => a.animationName)") == ["fadeIn"]
    pg.wait_for_timeout(500)
    pg.evaluate("window.__sel = document.querySelector('.dlg[data-dlg=\"dev\"] .sel'); window.__st = window.__sel.getAnimations()[0].startTime")
    calls.nth(1).click()
    pg.wait_for_timeout(60)
    assert pg.evaluate("document.querySelector('.dlg[data-dlg=\"dev\"] .sel') === window.__sel")                     # 같은 박스
    assert pg.evaluate("window.__sel.getAnimations().every(a => a.startTime === window.__st)")                          # 페이드를 다시 돌리지 않는다
    assert errors == []


def test_tab_indicator_survives_in_tab_clicks_and_follows_the_tab(page):
    """탭 표시자(9/24): 같은 탭 안에서 다른 버튼을 눌러도 사라지지 않고(morph 가 인라인 스타일을 지우던 문제), 탭을 옮기면 그 탭에 가서 선다."""
    pg, errors, _ = page
    box = "(() => { const p = [...document.querySelectorAll('.nav .ind b')].map(e => e.getBoundingClientRect()), on = document.querySelector('.nav button.on').getBoundingClientRect(); return [Math.round(p[0].left), Math.round(p[2].right), Math.round(on.left), Math.round(on.right)]; })()"
    b0 = pg.evaluate(box)
    near = lambda b: abs(b[0] - b[2]) <= 1 and abs(b[1] - b[3]) <= 1          # 10/5: 자리를 소수까지 맞추므로 반올림 차 1px 까지
    assert near(b0)
    pg.locator('button[data-fk="seg:가동률 낮은 순"]').click()
    pg.wait_for_selector('button[data-fk="seg:가동률 낮은 순"].on')
    pg.wait_for_timeout(100)
    assert pg.evaluate(box) == b0                                                       # 같은 탭 안 — 그대로
    pg.locator('button[data-fk="nav:report"]').click()
    pg.wait_for_selector('main[data-key="view:report"]')
    pg.wait_for_timeout(900)
    b1 = pg.evaluate(box)
    assert near(b1) and b1 != b0                                                         # 새 탭에 가서 선다
    assert errors == []


def test_heavy_tab_indexes_are_built_in_idle_time_after_load(page):
    """10/19 실측: LOT 추적 · RDL 단일스캔 첫 진입이 색인을 만드느라 0.7초 멈추면 탭 표시자 이동 시간이 그동안 흘러 한 번에 건너뛴다.
    화면이 뜬 뒤 한가할 때(navWarm) 미리 만들어 두면 첫 클릭에는 색인 비용이 없다."""
    pg, errors, _ = page
    # 시작 화면이 걷힌 뒤(AOI_BOOT.later)에 만든다 — 덮개는 4초 + 걷힘 약 0.7초(D105)라 그만큼 여유를 둔다
    pg.wait_for_function("typeof _lotIx !== 'undefined' && _lotIx && typeof _rcp !== 'undefined' && _rcp", timeout=8000)
    assert errors == []


def test_tab_indicator_moves_like_a_body_dragged_by_its_front(page):
    """탭 표시자 물리(9/24 4차): 앞 끝이 먼저 가고 뒤가 딸려 와 움직이는 동안 늘어나며, 앞 끝이 도착한 뒤에는 폭이 늘지 않고 줄어들며 선다.
    (3차는 반대였다 — 움직일 때 좁고 도착해서 넓어졌다.) 미리 계산한 표본(`__s.run.fr`)을 본다 — 시계와 무관하다."""
    pg, errors, _ = page
    pg.locator('button[data-fk="nav:overkill"]').click()                               # 10/30 Overkill 탭(D99)이 끼어 예전 '두 칸 이동' 은 이 탭
    fr = pg.evaluate("(() => { const s = document.querySelector('.nav .ind').__s; return s && s.run ? s.run.fr.map(q => [q.x[0], q.x[q.x.length - 1]]) : null; })()")
    if fr is None:
        pytest.skip("애니메이션이 꺼진 환경(reduced motion / WAAPI 없음)")
    (l0, r0), (tl, tr) = fr[0], fr[-1]
    w0, wt = r0 - l0, tr - tl
    assert tr > r0                                                                          # 오른쪽으로 간다
    k = next(i for i, (l, r) in enumerate(fr) if r >= tr - 1.5)                            # 앞(오른쪽) 끝 도착
    assert k > 1
    assert max(r - l for l, r in fr[:k + 1]) > max(w0, wt) + 8                            # 움직이는 동안 늘어난다
    assert max(r - l for l, r in fr[k:]) <= max(fr[k][1] - fr[k][0], wt) + 0.5            # 도착 뒤 더 넓어지지 않는다
    assert min(r - l for l, r in fr[k:]) >= wt - 4                                          # 눌림은 조금만
    assert max(r for _, r in fr) <= tr + 4                                                  # 앞 끝은 거의 지나치지 않는다
    assert all(l <= l0 + 1.5 for l, _ in fr[:2])                                            # 뒤 끝은 늦게 출발한다(한 프레임 1.5px 안 — 10/19 사슬을 단단히 해 0.5 → 1.5)
    assert errors == []



def test_recipe_groups_apply_at_once_persist_in_browser_and_export(page, tmp_path):
    """D67: 레시피 묶음 편집기 — 묶으면 Error 탭 Job별이 그 이름 하나로 바로 바뀌고, 다시 열어도 이 브라우저에 남으며,
    '내보내기' 는 수집기가 읽는 모양(v · saved · groups[name, jobs])이고 '사본 저장' 도 그 묶음을 담는다. 바깥 요청 0건."""
    pg, errors, requests = page
    pg.locator('[data-fk="rg:open"]').click()
    pg.wait_for_selector('[data-dlg="recipe"]')
    pg.fill('[data-fk="rg:q"]', "_")
    pg.wait_for_timeout(150)
    assert sorted(pg.locator(".rgrow .mono").all_inner_texts()) == ["R_KENDALL_A0_FS", "TB500_RDL2", "TB500_RDL2-Multi", "TB500_RDL3"]
    assert pg.evaluate("document.activeElement.dataset.fk") == "rg:q"           # 입력 중 다시 그려도 포커스는 그 칸
    pg.get_by_role("button", name="목록 전부 선택").click()
    pg.fill('[data-fk="rg:name"]', "MIX RECIPE")
    pg.get_by_role("button", name="새 묶음으로").click()
    assert pg.locator(".rgcard b").all_inner_texts() == ["MIX RECIPE"]
    assert pg.input_value('[data-fk="rg:name"]') == ""                        # 만든 뒤 이름 칸은 비운다(속성값까지)
    with pg.expect_download() as dl:
        pg.get_by_role("button", name="내보내기").click()
    exp = json.loads(Path(dl.value.path()).read_text(encoding="utf-8"))
    assert dl.value.suggested_filename == "recipe_groups.json"
    assert exp["v"] == 1 and exp["saved"] and [g["name"] for g in exp["groups"]] == ["MIX RECIPE"]
    assert sorted(exp["groups"][0]["jobs"]) == ["R_KENDALL_A0_FS", "TB500_RDL2", "TB500_RDL2-Multi", "TB500_RDL3"]
    pg.keyboard.press("Escape")
    pg.locator('button[data-fk="nav:errors"]').click()
    pg.wait_for_selector('main[data-key="view:errors"]')
    assert "MIX RECIPE" in pg.locator('[data-row^="job:"]').all_inner_texts()[0]
    pg.reload()
    pg.wait_for_selector('main[data-key^="view:"]')
    pg.locator('[data-fk="rg:open"]').click()
    pg.wait_for_selector('[data-dlg="recipe"]')
    assert pg.locator(".rgcard b").all_inner_texts() == ["MIX RECIPE"]
    assert "내보내기 필요" in pg.locator('[data-dlg="recipe"] .dh').inner_text()
    with pg.expect_download() as dl2:
        pg.evaluate("saveHtml()")                                   # 헤더 버튼은 팝업 아래(inert) — 같은 함수를 직접
    meta = sample_rows.unfold(sample_rows.embedded(Path(dl2.value.path()).read_text(encoding="utf-8")))[1]
    assert [g["name"] for g in meta["recipe_groups"]["groups"]] == ["MIX RECIPE"]
    pg.get_by_role("button", name="되돌리기").click()
    assert pg.locator(".rgcard").count() == 0
    assert requests == [] and errors == []


def test_recipe_tab_shows_per_device_stats_and_compares_two_periods(page):
    """D70: 레시피 탭 — 레시피(Job 묶음)를 고르면 생산량 · 장당 스캔 · 장비별 표, 아래 전후 비교는 두 기간 × 두 레시피 묶음.
    값은 원천 행에서: AOI-1 의 TB500_RDL2 PASS 는 9/17 3장 + 9/18 6장(Error 행·Test 는 생산량이 아니다)."""
    pg, errors, requests = page
    pg.locator('button[data-fk="nav:recipe"]').click()
    pg.wait_for_selector('main[data-key="view:recipe"]')
    pg.fill('[data-fk="rcp:q"]', "RDL2")
    pg.wait_for_timeout(150)
    assert pg.evaluate("document.activeElement.dataset.fk") == "rcp:q"
    pg.wait_for_timeout(450)                                                    # 바뀐 글자는 0.24초 동안 한 글자씩 넘어간다
    assert [x.split("\n")[0] for x in pg.locator(".rcprow").all_inner_texts()] == ["TB500 RDL2"]   # 10/6: 멀티 · 단일 Job(D76)은 한 레시피 줄로
    row0 = " ".join(pg.locator(".rcprow").first.inner_text().split())                                 # 10/7: 막대 안 % · 밑 줄 방식별 wafer 수 · Lot 수
    assert "67%" in row0 and "33%" in row0 and "멀티 6" in row0 and "단일 3" in row0 and "LOT" in row0
    pg.locator(".rcprow").first.click()
    # 첫 화면(10/5): 장당 스캔 멀티 vs 단일 — 9/18 W 6장 멀티 4분, 9/17 Q 3장 단일 3분 → 단일 1분 빠름(같은 장비 AOI-1)
    tiles = pg.locator(".scanhero .mtile").all_inner_texts()
    assert "4.0" in tiles[0] and "표본 6 / 6 wafer" in tiles[0] and "3.0" in tiles[1] and "표본 3 / 3 wafer" in tiles[1]
    v = tiles[2].replace("\n", " ")                                                   # 10/6: 차이가 아니라 두 대상의 실제 값 + 밑에 어느 쪽이 빠른지
    assert "전체 4.0분/wafer 3.0분/wafer 단일 1.0분/wafer 빠름" in v and "같은 장비 1대 4.0분/wafer 3.0분/wafer 단일 1.0분/wafer 빠름" in v and "Defect 3개/wafer 3개/wafer 차이 없음" in v
    assert "시간당 15.0wafer/h 20.0wafer/h 단일 5.0wafer/h 더 많음" in v              # 10/24: 시간당 = 60 ÷ 중앙 시간, 큰 쪽이 낫다
    basis = pg.locator(".scanhero .mbasis").inner_text()                              # 10/24: 판정 출처(modeSrc) 한 줄 — fixture 는 전부 자기 INI
    assert basis.startswith("판정 출처 INI ") and "모름 0%" in basis
    assert pg.locator(".scanhero .jtog").count() == 2 and pg.locator(".scanhero .jtog[aria-pressed='true']").count() == 2   # 이 레시피로 보는 Job — 통계에 넣을지 고르는 단추
    assert [x.split("\n")[0] for x in pg.locator(".dbrow:not(.head):not(.axis)").all_inner_texts()] == ["AOI-1"]
    assert pg.locator(".dbrow .dd").count() == 2                        # 같은 장비에 멀티 · 단일 두 점
    dc = [" ".join(x.split()) for x in pg.locator(".dbrow[data-row='dev:AOI-1'] .dc").all_inner_texts()]
    assert dc == ["멀티 6 · 단일 3 wafer", "멀티 1 · 단일 1 LOT"] and pg.locator(".dbrow[data-row='dev:AOI-1'] .dc .sw").count() == 4   # 몇 wafer · 몇 LOT — 방식 색 점 + 이름, 0 은 적지 않음(RDL-13 · COPY-09)
    assert pg.locator(".how .how-item").count() == 0 and pg.locator('[data-fk="how:all"]').get_attribute("aria-expanded") == "false"   # 어떻게 셌나는 기본 접힘
    pg.locator('[data-fk="how:all"]').click()
    pg.wait_for_timeout(250)
    how = pg.locator(".how").inner_text()                               # 누르면 펼침 — 실제 숫자로
    assert "9 wafer" in how and "WaferStartTime" in how and "Batch Start" in how
    assert pg.locator(".cmp").count() == 0 and "전후 비교" not in pg.locator("main").inner_text()   # 전후 비교는 없앴다(사용자 10/6)
    # 장당 | LOT당: 같은 레시피를 Lot(Report) 단위로 — fixture 의 Lot 은 20장 미만이라 값이 없다
    pg.locator(".scanhero .seg button", has_text="LOT당").click()
    pg.wait_for_timeout(300)
    t_lot = pg.locator(".scanhero .mtile").first.inner_text()
    assert "LOT당 시간" in t_lot and "제외 1" in t_lot and "장비별 LOT당 시간" in pg.locator('[data-key="rcp:mdev"]').inner_text()   # 값이 없으면 단위 없이 '—', 제외 사유 태그(11/25 RDL-09 · 14)
    assert "LOT 표본 없음" in pg.locator('[data-key="rcp:mdev"]').inner_text()                                     # '값 없음' 대신 이유(RDL-10)
    assert "두 방식 모두 LOT 표본이 없어 비교할 수 없습니다" in pg.locator(".scanhero .mtile.verdict").inner_text()   # 11/25 RDL-09: 값 없는 비교 네 줄 대신 한 줄(하루당 줄은 test_recipe_verdict… 가 본다)
    pg.locator(".scanhero .seg button", has_text="Wafer당").click()
    # Job 단추로 멀티 Job 을 빼면 단일만 남는다
    pg.locator(".scanhero .jtog", has_text="RDL2-Multi").click()
    pg.wait_for_timeout(300)
    t2 = pg.locator(".scanhero .mtile").all_inner_texts()
    assert "이 기간 멀티 기록 없음" in t2[0] and "표본 3 / 3 wafer" in t2[1] and pg.locator(".scanhero .jtog.off").count() == 1   # 빈 방식은 한 줄(11/25 RDL-09)
    pg.locator('[data-fk="rcp:more"]').click()
    pg.wait_for_timeout(200)
    cards = pg.locator("main section.cards > div").all_inner_texts()
    assert cards[0].split("\n")[0] == "생산량" and "3 wafer" in cards[0]           # 상세는 켜 둔 Job 만
    assert requests == [] and errors == []


def test_header_period_limits_every_tab_to_the_chosen_days(page):
    """10/5: 헤더에서 기간을 고르면 모든 탭이 그 날만 그린다 — 프리셋 최근 7일 · 1달 · 전체, 날짜 두 칸. '최근' 은 데이터의 끝날 기준."""
    pg, errors, requests = page
    days = lambda: pg.locator(".rangebar .rdays").inner_text()
    assert days() == "2일" and pg.input_value('[data-fk="range:vf"]') == "2026-09-17"
    pg.locator('[data-fk="range:vf"]').fill("2026-09-18")
    pg.locator('[data-fk="range:vf"]').dispatch_event("change")
    pg.wait_for_timeout(300)
    assert days() == "1일" and pg.input_value('[data-fk="range:vt"]') == "2026-09-18"
    pg.locator('button[data-fk="nav:errors"]').click()
    pg.wait_for_selector('main[data-key="view:errors"]')
    bars = lambda: pg.locator('main [data-key="chart:errors"] .chart').first.locator(":scope > *").count()
    assert bars() == 1
    pg.get_by_role("button", name="전체", exact=True).first.click()
    pg.wait_for_timeout(300)
    assert days() == "2일" and bars() == 2
    assert requests == [] and errors == []


def test_gen5_filter_keeps_only_aoi_17_to_28_and_4f_aoi_03_to_05(page):
    """10/28: 장비 종류 줄의 'Gen5'(Camtek · KLA 옆) — 2층 AOI-17~28 · 4층 4F-AOI-03~05 만 남는다."""
    import re
    pg, errors, _ = page
    pg.locator('button[data-fk="seg:Gen5"]').click()
    pg.wait_for_selector('button[data-fk="seg:Gen5"].on')
    pg.wait_for_timeout(200)
    assert pg.locator('button[data-fk="seg:전체 장비"].on').count() == 0 and pg.locator('button[data-fk="seg:전체 층"].on').count() == 1
    names = [x.split("\n")[0] for x in pg.locator(".homelist .rowbtn").all_inner_texts()]
    ok = lambda n: bool(re.fullmatch(r"AOI-(1[7-9]|2[0-8])|4F-AOI-0[3-5]", n))
    assert all(ok(n) for n in names), names
    assert errors == []


def test_floor_and_maker_filters_are_picked_separately(page):
    """10/5: 층과 장비 종류는 따로 — '2층' 을 고른 채 'Camtek' 을 눌러도 2층이 풀리지 않는다."""
    pg, errors, _ = page
    pg.locator('button[data-fk="seg:2층"]').click()
    pg.locator('button[data-fk="seg:Camtek"]').click()
    pg.wait_for_timeout(200)
    assert pg.locator('button[data-fk="seg:2층"].on').count() == 1 and pg.locator('button[data-fk="seg:Camtek"].on').count() == 1
    names = [x.split("\n")[0] for x in pg.locator(".homelist .rowbtn").all_inner_texts()]
    assert names == ["AOI-1", "AOI-2", "AOI-3", "AOI-10"][:len(names)] and names
    pg.locator('button[data-fk="seg:KLA"]').click()
    pg.wait_for_timeout(200)
    assert pg.locator(".homelist .rowbtn").count() == 0 and pg.locator('button[data-fk="seg:2층"].on').count() == 1
    assert errors == []


def test_recipe_group_of_multi_job_still_shows_single_on_the_same_row(page):
    """10/6(사용자 보고): 레시피 묶음(D67)에 멀티 Job(`TB500_RDL2-Multi`)만 넣어 두면 단일 Job 이 같은 이름으로 한 줄 더 생겼다.
    줄기가 같은 Job 묶음은 한 레시피(이름은 사용자 묶음 이름)."""
    pg, errors, _ = page
    pg.evaluate("""localStorage.setItem('aoi.recipeGroups.v1', JSON.stringify({v:1, saved:'2099-01-01T00:00:00',
        groups:[{name:'RDL2 묶음', jobs:['TB500_RDL2-Multi']}]}))""")
    pg.reload()
    pg.wait_for_selector('main[data-key^="view:"]')
    pg.locator('button[data-fk="nav:recipe"]').click()
    pg.wait_for_selector('main[data-key="view:recipe"]')
    pg.fill('[data-fk="rcp:q"]', "RDL2")
    pg.wait_for_timeout(450)
    rows = [x.split("\n")[0] for x in pg.locator(".rcprow").all_inner_texts()]
    assert rows == ["TB500 RDL2"]                                         # 10/6: 이 탭의 레시피 이름은 표기 이름(묶음 편집기와 무관) — 멀티 · 단일 Job 은 한 줄
    assert pg.locator(".scanhero .jchip").count() == 2                    # 멀티 · 단일 둘 다 이 레시피
    pg.evaluate("localStorage.removeItem('aoi.recipeGroups.v1')")
    assert errors == []


def _open_recipe(pg, q="RDL2"):
    pg.locator('button[data-fk="nav:recipe"]').click()
    pg.wait_for_selector('main[data-key="view:recipe"]')
    pg.fill('[data-fk="rcp:q"]', q)
    pg.wait_for_timeout(450)


def test_recipe_close_point_labels_do_not_overlap(page):
    """10/6 handoff C3: 장비별 점 그래프의 두 숫자는 같은 높이, 가까우면 가운데에서 좌우로 10px 이상 띄운다(점은 그대로) · 칸 밖으로 안 나간다.
    작은 fixture 에는 겹치는 값이 없어 두 숫자를 같은 자리(50%)로 옮긴 뒤 배치 함수를 다시 부른다."""
    pg, errors, _ = page
    for width in (1440, 820, 390):
        pg.set_viewport_size({"width": width, "height": 900})
        _open_recipe(pg)
        r = pg.evaluate("""(() => {const tr = document.querySelector('[data-key="rcp:mdev"] button.dbrow .dtrack');
            const dots = [...tr.querySelectorAll('.dd')].map(d => d.style.left);
            for (const l of tr.querySelectorAll('.dlab')) l.dataset.p = '50';
            layoutPairLabels(document);
            const T = tr.getBoundingClientRect(), [a, b] = [...tr.querySelectorAll('.dlab')].map(l => l.getBoundingClientRect()).sort((x, y) => x.left - y.left);
            return {top: [a.top, b.top], gap: b.left - a.right, inside: a.left >= T.left - 0.5 && b.right <= T.right + 0.5,
                    dots: [...tr.querySelectorAll('.dd')].map(d => d.style.left).join() === dots.join()};})()""")
        assert abs(r["top"][0] - r["top"][1]) < 0.5 and r["gap"] >= 9.5 and r["inside"] and r["dots"], (width, r)
    assert errors == []


def test_recipe_device_row_opens_popup_with_keyboard_and_row_stays_same_node(page):
    """10/7 사용자: 근거 칸 · '상세 팝업' 단추는 없앴다 — 장비 행을 누르면(Enter · Space 도) 곧 그 장비의 상세 팝업. 닫으면 그 행이 켜진 채 같은 노드로 남는다."""
    pg, errors, _ = page
    _open_recipe(pg)
    assert pg.locator('[data-key="rcp:mdev:detail"]').count() == 0 and pg.locator('[data-fk="rcp:devpop"]').count() == 0
    main = pg.locator("main").inner_text()
    assert "근거" not in main and "더블클릭" not in main and "선 길이" not in main
    row = pg.locator('[data-key="rcp:mdev"] button.dbrow[data-row="dev:AOI-1"]')
    pg.evaluate("window.__row = document.querySelector('[data-key=\"rcp:mdev\"] button.dbrow[data-row=\"dev:AOI-1\"]')")
    row.focus()
    pg.keyboard.press("Enter")
    pg.wait_for_selector('.dlg[data-dlg="rcpdev"]')
    assert "AOI-1" in pg.locator("#dlg-rcpdev-title").inner_text()
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(500)
    assert row.get_attribute("aria-pressed") == "true"
    assert pg.evaluate("window.__row === document.querySelector('[data-key=\"rcp:mdev\"] button.dbrow[data-row=\"dev:AOI-1\"]')")
    assert errors == []


def test_recipe_how_summary_and_details_are_accessible(page):
    """10/6 handoff C5: '어떻게 셌나' 여섯 카드 — 닫혀 있어도 핵심 숫자 · 두 시각 필드가 보이고, 카드마다 따로 펼치며(키보드도) 다시 그려도 유지된다."""
    pg, errors, _ = page
    _open_recipe(pg)
    items = pg.locator(".how .how-item")
    assert items.count() == 0                                                          # 10/6: 어떻게 셌나는 기본 접힘 — 누르면 펼침
    pg.locator('[data-fk="how:all"]').click()
    pg.wait_for_timeout(300)
    assert items.count() == 7 and pg.locator(".how .how-item[open]").count() == 0
    how = pg.locator(".how").inner_text()
    assert "PASS 9 wafer" in how and "WaferStartTime → WaferEndTime" in how and "Batch Start → Batch End" in how
    pg.locator('[data-fk="how:time"]').click()
    pg.locator('[data-fk="how:batch"]').focus()
    pg.keyboard.press("Enter")
    pg.wait_for_timeout(250)
    assert pg.locator(".how .how-item[open]").count() == 2
    pg.locator('[data-fk="rcp:more"]').click()                                       # 다른 곳을 눌러 다시 그려도 펼친 카드는 그대로
    pg.wait_for_timeout(250)
    assert pg.locator(".how .how-item[open]").count() == 2
    pg.locator('[data-fk="how:time"]').click()
    pg.wait_for_timeout(150)
    assert pg.locator(".how .how-item[open]").count() == 1
    assert errors == []


def test_recipe_no_match_clearly_identifies_retained_or_empty_detail(page):
    """10/6 handoff C7: 검색 결과 0개면 이전 상세를 그대로 두지 않고 '검색 결과가 없습니다' + 이전 선택 요약 — 버튼은 검색만 지우고 그 상세로, 검색 칸에 포커스."""
    pg, errors, _ = page
    _open_recipe(pg)
    assert pg.locator(".scanhero").count() == 1
    pg.fill('[data-fk="rcp:q"]', "ZZZ-NOPE")
    pg.wait_for_timeout(450)
    empty = pg.locator('[data-key="rcp:empty-detail"]')
    assert pg.locator(".scanhero").count() == 0 and "검색 결과가 없습니다" in empty.inner_text()
    assert "이전 선택" in empty.inner_text() and "TB500 RDL2" in empty.inner_text()
    assert "검색 결과 0개" in pg.locator(".rcpnote").inner_text()
    pg.locator('[data-fk="rcp:clear"]').click()
    pg.wait_for_timeout(450)
    assert pg.input_value('[data-fk="rcp:q"]') == "" and pg.evaluate("document.activeElement.dataset.fk") == "rcp:q"
    assert pg.locator(".scanhero").count() == 1
    assert errors == []


def test_date_controls_keep_day_inside_the_visible_period(page):
    """10/6 handoff C8: 날짜는 두 줄 — 위 '조회 기간', 아래 '하루 날짜'. 하루는 기간 안의 데이터 날짜만, 기간이 하루를 밀어내면 마지막 날로 옮기고 짧게 알린다."""
    pg, errors, _ = page
    day = lambda: pg.input_value('[data-fk="day:date"]')
    assert pg.locator(".date-controls .date-control-row").count() == 2 and day() == "2026-09-18"
    pg.locator('[data-fk="day:date"]').fill("2026-09-17")
    pg.locator('[data-fk="day:date"]').dispatch_event("change")
    pg.wait_for_timeout(250)
    assert day() == "2026-09-17" and "09/17 하루" in pg.locator('main[data-key="view:home"] .scope-badge').inner_text()
    pg.locator('[data-fk="range:vf"]').fill("2026-09-18")
    pg.locator('[data-fk="range:vf"]').dispatch_event("change")
    pg.wait_for_timeout(300)
    assert day() == "2026-09-18" and "하루 날짜 09/17 → 09/18" in pg.locator(".daynote").inner_text()
    assert pg.locator('[data-fk="day:prev"]').is_disabled() and pg.locator('[data-fk="day:next"]').is_disabled()   # 하루짜리 기간
    pg.get_by_role("button", name="전체", exact=True).first.click()
    pg.wait_for_timeout(300)
    assert day() == "2026-09-18" and pg.locator(".daynote").count() == 0             # 안에 있으면 그대로 · 알림 없음
    pg.locator('[data-fk="day:date"]').fill("2026-09-01")                            # 데이터 없는 날 → 되돌리지 않고 가장 가까운 데이터 날짜로(11/25 UTIL-02)
    pg.locator('[data-fk="day:date"]').dispatch_event("change")
    pg.wait_for_timeout(250)
    assert day() == "2026-09-17"
    pg.locator('button[data-fk="day:last"]').click()
    pg.wait_for_timeout(200)
    pg.locator('[data-fk="day:date"]').click()                                       # 키보드로 치는 동안은 적용하지 않고 Enter 에서 한 번(Chrome 은 숫자마다 change)
    pg.keyboard.press("1")
    pg.wait_for_timeout(150)
    assert pg.evaluate("D.days[state.dayI]") == "2026-09-18"
    pg.keyboard.press("Enter")
    pg.wait_for_timeout(250)
    assert day() == "2026-09-17"                                                     # 어느 칸에 '1' 을 쳐도(월 01 · 일 01 · 년 0001) 가장 가까운 데이터 날짜는 09/17
    pg.locator('button[data-fk="nav:recipe"]').click()
    pg.wait_for_selector('main[data-key="view:recipe"]')
    assert pg.locator(".daynav").count() == 0 and pg.locator(".date-controls .date-control-row").count() == 1     # 10/6: 하루가 기준이 아닌 탭은 하루 날짜 줄이 없다
    assert "2일" in pg.locator('main[data-key="view:recipe"] .scope-badge').inner_text()
    assert errors == []


def test_error_day_selection_matches_the_header_date(page):
    """10/6 handoff C8: Error 기간 전체에서 날짜 막대를 고르면 일자별이 되고 헤더의 하루 날짜도 그 날 — 같은 막대를 다시 누르면 기간 전체로."""
    pg, errors, _ = page
    pg.locator('button[data-fk="nav:errors"]').click()
    pg.wait_for_selector('main[data-key="view:errors"]')
    pg.get_by_role("button", name=re.compile("^기간 전체")).first.click()
    pg.wait_for_timeout(250)
    assert "~" in pg.locator('main[data-key="view:errors"] .scope-badge').inner_text()
    pg.locator('main [data-key="chart:errors"] .chart > button').first.click()       # 09/17
    pg.wait_for_timeout(300)
    assert pg.input_value('[data-fk="day:date"]') == "2026-09-17" and pg.locator('main[data-key="view:errors"] .scope-badge').inner_text() == "09/17 하루"
    pg.locator('main [data-key="chart:errors"] .chart > button').first.click()
    pg.wait_for_timeout(300)
    assert "~" in pg.locator('main[data-key="view:errors"] .scope-badge').inner_text()
    assert errors == []


def test_narrow_dashboard_controls_and_labels_stay_visible(page):
    """10/6 handoff C4: 820 · 390px 에서 네 탭과 장비 팝업 모두 쪽 가로 스크롤이 없고, 필터 버튼 · 숫자가 화면 안에 있다(표 안 스크롤은 허용)."""
    pg, errors, _ = page
    js_out = """[...document.querySelectorAll('main button, main .num, header button, header input, .dlg button')].filter(e => {const r = e.getBoundingClientRect();
        return r.width && (r.right > innerWidth + 1 || r.left < -1) && !e.closest('.cmpdev, .nav, [style*="overflow-x"]');}).length"""
    for width in (820, 390):
        pg.set_viewport_size({"width": width, "height": 860})
        for v in ("home", "errors", "report", "recipe"):
            pg.locator(f'button[data-fk="nav:{v}"]').click()
            pg.wait_for_selector(f'main[data-key="view:{v}"]')
            pg.wait_for_timeout(300)
            assert pg.evaluate("document.documentElement.scrollWidth") <= width, (width, v)
            assert pg.evaluate(js_out) == 0, (width, v)
        pg.locator('button[data-fk="nav:home"]').click()
        pg.wait_for_selector('main[data-key="view:home"]')
        pg.locator('button.rowbtn[data-fk="dev:AOI-1"]').click()
        pg.wait_for_selector('.dlg[data-dlg="dev"]')
        pg.wait_for_timeout(500)
        assert pg.evaluate("document.documentElement.scrollWidth") <= width
        assert pg.evaluate("""(() => {const b = document.querySelector('[data-callw]'); if (!b) return true; const B = b.getBoundingClientRect();
            return [...b.querySelectorAll('.callout')].every(c => {const r = c.getBoundingClientRect(); return r.left >= B.left - 1 && r.right <= B.right + 1;});})()""")
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(400)
    assert errors == []


# ── 10/6 'RDL 단일스캔' 개편: Report 1LOT당 · 이상치 · x5 단일 무시 · 장비 상세 팝업 · 하루 날짜 줄 ────────────────────
def _rdl_rows():
    """AOI-5 의 TB500_RDL4(단일 x20): Report A = PASS 22장(+Aborted 한 줄 — 원인 없는 중단은 허용) · 한 장만 150분(이상치) ·
    Report B = Error 가 있어 제외 · Report C = 19장이라 제외 · x5 만 쓴 단일 6장(실수로 돌린 것 — 무시)."""
    rows = []
    def add(wafer, s, e, *, lot, report, bs, be, status="Pass", recipe="x20"):
        r = _row("AOI-5", wafer, s, e, lot=lot, job="TB500_RDL4", report=report, bs=bs, be=be, mode="SINGLE", status=status)
        r["recipe"] = recipe
        rows.append(r)
    for i in range(21):
        add(f"A{i}", f"08:{i*2:02d}" if i < 30 else "09:00", f"08:{i*2+1:02d}", lot="LOT-A", report="RA.htm", bs="08:00", be="14:00")
    add("A21", "11:00", "13:30", lot="LOT-A", report="RA.htm", bs="08:00", be="14:00")                    # 150분 — 평균 ± 3σ 밖
    rows.append(_row("AOI-5", "A22", lot="LOT-A", status="Aborted.", job="TB500_RDL4", report="RA.htm", bs="08:00", be="14:00", mode="SINGLE"))
    for i in range(20):
        add(f"B{i}", f"16:{i*2:02d}", f"16:{i*2+1:02d}", lot="LOT-B", report="RB.htm", bs="16:00", be="17:00")
    add("BE", "17:00", "17:01", lot="LOT-B", report="RB.htm", bs="16:00", be="17:00", status="Alignment Error.")
    for i in range(19):
        add(f"C{i}", f"18:{i*2:02d}", f"18:{i*2+1:02d}", lot="LOT-C", report="RC.htm", bs="18:00", be="19:00")
    for i in range(6):
        add(f"X{i}", f"20:{i*2:02d}", f"20:{i*2+1:02d}", lot="LOT-X", report="RX.htm", bs="20:00", be="21:00", recipe="x5")
    return rows


def _open_rows_page(page_factory, tmp_path, rows, devices):
    emb = collect._embed_rows(rows)
    meta = _meta()
    meta["scope"]["devices"] = list(devices)
    meta["devices"] = [{"name": d, "note": f"X:\\{d}", "report_dir": "Report", "status": "ok"} for d in devices]
    emb["meta"] = meta
    out = tmp_path / "rdl.html"
    out.write_text(TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", json.dumps(emb, ensure_ascii=False).replace("</", "<\\/"), 1), encoding="utf-8")
    ctx = page_factory.new_context(viewport={"width": 1280, "height": 900})
    pg = ctx.new_page()
    errors: list = []
    pg.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    pg.on("console", lambda m: errors.append("console: " + m.text) if m.type == "error" else None)
    pg.goto(out.as_uri())
    pg.wait_for_selector('main[data-key^="view:"]')
    return ctx, pg, errors


@pytest.fixture
def rdl_page(page_factory, tmp_path):
    ctx, pg, errors = _open_rows_page(page_factory, tmp_path, _rdl_rows(), ["AOI-5"])
    yield pg, errors
    ctx.close()


@pytest.fixture
def rdl2_page(page_factory, tmp_path):
    """AOI-5(1분/장) 와 AOI-6(3분/장) — 같은 TB500_RDL4 단일. 장비끼리 비교 · 점 누르기 · 정렬을 본다."""
    rows = _rdl_rows()
    for i in range(22):
        r = _row("AOI-6", f"D{i}", f"09:{i * 3:02d}" if i * 3 < 60 else f"10:{i * 3 - 60:02d}", f"09:{i * 3 + 2:02d}" if i * 3 + 2 < 60 else f"10:{i * 3 - 58:02d}",
                 lot="LOT-D", job="TB500_RDL4", report="RD.htm", bs="09:00", be="12:00", mode="SINGLE")
        r["recipe"] = "x20"
        rows.append(r)
    ctx, pg, errors = _open_rows_page(page_factory, tmp_path, rows, ["AOI-5", "AOI-6"])
    yield pg, errors
    ctx.close()


def test_rdl_tab_lot_stat_outlier_x5_rule_and_wording(rdl_page):
    pg, errors = rdl_page
    assert [t.strip() for t in pg.locator("nav button").all_inner_texts()] == ["가동률", "Error", "Overkill", "TB500 · Kendall", "RDL 단일스캔", "스캔을 어디에 했니?"]
    pg.locator('button[data-fk="nav:recipe"]').click()
    pg.wait_for_selector('main[data-key="view:recipe"]')
    pg.wait_for_timeout(400)
    assert pg.locator("main h1").inner_text().strip() == "RDL 단일스캔"
    assert pg.locator('[data-key="rcp:note"]').inner_text().strip() == "전체 1개"            # '레시피 n개' · '상위 n개' 군더더기 없음
    assert pg.locator('[data-key="rcp:detail"] .scanhero h2').inner_text().strip() == "TB500 RDL4"   # '장당 스캔 — 멀티 vs 단일 ·' 문구 없음
    assert "tfade" in pg.locator('[data-key="rcp:detail"] .scanhero h2').get_attribute("class")
    tiles = pg.locator(".scanhero .mtile").all_inner_texts()
    single = [t for t in tiles if t.startswith("단일")][0]
    assert "(x20)" in single
    assert "LOT당 6시간 49분" in single.replace("\n", " ")                                    # 22장 → 360분 × 25 ÷ 22(20~24장은 25장 기준으로 환산) · Error/19장 Report 는 제외 · 409.1분을 n시간 m분으로(RDL-12)
    assert "이상치 1개 제외" in single and "표본 60 / 61 wafer" in single                         # 한 줄로 짧게
    tip = pg.locator(".scanhero .otag").first.get_attribute("title")                          # 어떤 값이 왜 빠졌는지는 마우스를 올리면
    assert "150.0분" in tip and "3σ" in tip
    assert "Wafer당 스캔 (중앙)" in single and "Wafer당 Defect (중앙)" in single              # 타일 맨 위 큰 숫자 둘 — 시간 | Defect(사용자 10/6)               # 어떤 값이 왜 빠졌는지
    pg.locator('[data-fk="how:all"]').click()
    pg.wait_for_timeout(300)
    how = pg.locator(".how").inner_text()
    assert "x5 · x10 단일 6 wafer 제외" in how and "PASS 4" not in how                           # x5 만 쓴 단일은 통계에서 무시
    assert "제외 LOT 2개" in how and "이상치" in how
    body = pg.locator("main").inner_text().lower()
    assert "fault" not in body and "배치 기준" not in body and "하루 평균" not in body and "날짜별 생산량" not in body
    pg.locator('[data-fk="rcp:more"]').click()
    pg.wait_for_timeout(300)
    assert "하루 평균" not in pg.locator("main").inner_text() and "날짜별 생산량" not in pg.locator("main").inner_text()
    assert errors == []


def test_rdl_device_row_click_opens_detail_popup(rdl_page):
    pg, errors = rdl_page
    pg.locator('button[data-fk="nav:recipe"]').click()
    pg.wait_for_selector('main[data-key="view:recipe"]')
    pg.locator(".dbrow[data-row='dev:AOI-5']").click()
    pg.wait_for_selector('.dlg[data-dlg="rcpdev"]')
    dlg = pg.locator('.dlg[data-dlg="rcpdev"]')
    txt = dlg.inner_text()
    assert "AOI-5" in txt and "TB500 RDL4" in txt and "전체 장비 속 위치" in txt and "이 장비 vs 전체" in txt and "날짜별" not in txt and "이상치 1개 제외" in txt   # 한눈에: KPI · 위치 · 비교
    assert "값의 분포" not in txt and "점선 = 전체 중앙" not in txt and "점을 누르면 그 장비로" not in txt     # 10/7: 분포 막대 · 설명 문구는 없앴다
    # 10/7: 단일만 돈 장비도 멀티 칸을 지우지 않고 '단일스캔만 진행' 으로 — KPI 둘(하나는 비어 있음) · 위치 줄 · 비교 줄도 둘씩
    assert dlg.locator(".kpi").count() == 2 and dlg.locator(".kpi.none").count() == 1 and "단일스캔만 진행" in dlg.locator(".kpi.none").inner_text()
    assert dlg.locator(".strip").count() >= 2 and dlg.locator(".bsrow").count() == 4 and dlg.locator(".rawrow").count() == 0   # 자세히는 접혀 있다
    # 10/7(제안 C2-B): x축은 맨 아래가 아니라 두 줄(멀티 · 단일) 사이, Defect 는 로그 축
    assert dlg.evaluate("e=>[...e.querySelectorAll('.dblock')].every(b=>{const k=[...b.children].map(c=>c.className);return k.indexOf('bax num')===k.indexOf('bsrow')+1&&k.lastIndexOf('bsrow')>k.indexOf('bax num')})")
    assert "로그 축" in dlg.locator(".dblock h4").nth(1).inner_text() and "로그 축" not in dlg.locator(".dblock h4").nth(0).inner_text()
    assert pg.evaluate("document.activeElement && document.activeElement.id") == "dlg-rcpdev-title"
    dlg.locator('[data-fk="pd:lots"]').click()
    pg.wait_for_timeout(300)
    assert dlg.locator(".rawrow").count() == 3 and "LOT-A" in dlg.inner_text()          # 원자료는 Wafer 가 아니라 LOT(Report)별
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(500)
    assert pg.locator('.dlg[data-dlg="rcpdev"]').count() == 0
    assert errors == []


def test_day_row_only_where_a_day_is_the_basis_and_range_is_dimmed_then(rdl_page):
    pg, errors = rdl_page
    assert pg.locator('[data-key="daynav"]').count() == 1 and pg.locator(".rangebar.dim").count() == 1      # 가동률: 하루 기준 → 조회 기간은 회색
    for k in ("report", "recipe"):
        pg.locator(f'button[data-fk="nav:{k}"]').click()
        pg.wait_for_selector(f'main[data-key="view:{k}"]')
        assert pg.locator('[data-key="daynav"]').count() == 0 and pg.locator(".rangebar.dim").count() == 0
    pg.locator('button[data-fk="nav:errors"]').click()
    pg.wait_for_selector('main[data-key="view:errors"]')
    assert pg.locator('[data-key="daynav"]').count() == 1 and pg.locator(".rangebar.dim").count() == 1      # Error 일자별
    pg.locator(".rangebar .seg button").first.click()                    # 기간 버튼을 누르면 하루 기준이 풀린다
    pg.wait_for_timeout(300)
    assert pg.locator('[data-key="daynav"]').count() == 0 and pg.locator(".rangebar.dim").count() == 0
    assert errors == []


# ── 10/6 모든 그래프를 interactive 하게: 즉시 뜨는 툴팁 · 방식 켜기/끄기 · 정렬 · 점 누르기 · 분포 칸 필터 · 교차 강조 ────────────────
def test_graph_tooltips_appear_at_once_and_replace_native_titles(page):
    pg, errors, _ = page
    bar = pg.locator("[data-bar]").first.bounding_box()
    pg.mouse.move(bar["x"] + bar["width"] * 0.1, bar["y"] + bar["height"] / 2)           # 24시간 막대: 마우스 위치(분)의 구간을 말해 준다
    pg.wait_for_timeout(150)
    assert pg.locator(".tip:not([hidden])").count() == 1 and "AOI-" in pg.locator(".tip").inner_text()
    pg.mouse.move(2, 2)
    pg.wait_for_timeout(100)
    assert pg.locator(".tip:not([hidden])").count() == 0
    pg.locator('button[data-fk="nav:recipe"]').click()
    pg.wait_for_selector('main[data-key="view:recipe"]')
    pg.locator(".rcprow", has_text="RDL2").click()
    pg.wait_for_timeout(300)
    dot = pg.locator(".dbrow .dd").first
    dot.scroll_into_view_if_needed()
    pg.wait_for_timeout(500)                                                                # 스크롤 · 등장 연출이 끝난 뒤에 올린다(스크롤은 툴팁을 닫는다)
    dot.hover()
    pg.wait_for_timeout(200)
    tip = pg.locator(".tip:not([hidden])").inner_text()
    assert "AOI-1" in tip and "Wafer당 스캔" in tip and "LOT" in tip                         # 값 · 장 수 · Lot 수가 줄마다
    assert dot.get_attribute("title") is None and dot.get_attribute("data-tip")            # 느린 기본 title 은 tip 으로 옮겨졌다
    assert errors == []


def test_chart_series_toggle_sort_and_metric_buttons(rdl2_page):
    pg, errors = rdl2_page
    pg.locator('button[data-fk="nav:recipe"]').click()
    pg.wait_for_selector('main[data-key="view:recipe"]')
    rows = lambda: [x.split("\n")[0] for x in pg.locator(".dbrow:not(.head):not(.axis)").all_inner_texts()]
    assert rows() == ["AOI-5", "AOI-6"]
    # 10/7(제안 D1-B · B3 심플): 행마다 옅은 전체 중앙선, 행에 올리면 맨 위 띠에 그 장비의 중앙을 짚는다 — 떠나면 지운다
    assert pg.locator(".dbrow .dfl").count() >= 2 and "전체" in pg.locator(".dbrow.head .dflab").first.inner_text()
    pg.locator(".dbrow[data-row='dev:AOI-6']").hover()
    pg.wait_for_timeout(200)
    assert pg.locator(".scanhero .srng .hmk").count() == 1 and "AOI-6 2.0" in pg.locator(".scanhero .srng .hmk").inner_text()   # AOI-6 은 2분/wafer
    pg.mouse.move(2, 2)
    pg.wait_for_timeout(150)
    assert pg.locator(".hmk").count() == 0
    pg.locator(".seg button", has_text="큰 값 순").click()
    pg.wait_for_timeout(300)
    assert rows() == ["AOI-6", "AOI-5"]                                                     # 3분/장 > 1분/장
    pg.locator(".seg button", has_text="작은 값 순").click()
    pg.wait_for_timeout(300)
    assert rows() == ["AOI-5", "AOI-6"]
    assert pg.locator(".dbrow .dd").count() == 2
    pg.locator(".dblegend .kbtn").first.click()                                              # 방식 켜기/끄기 — 그래프만(타일 숫자는 그대로)
    pg.wait_for_timeout(300)
    assert pg.locator(".dblegend .kbtn.off").count() == 1
    pg.locator(".dblegend .kbtn").nth(1).click()                                             # 마지막 하나는 끌 수 없다
    pg.wait_for_timeout(200)
    assert pg.locator(".dblegend .kbtn.off").count() == 1 and "표본" in pg.locator(".scanhero .mtile").nth(1).inner_text()
    pg.locator(".dblegend .kbtn").first.click()
    pg.locator(".seg button", has_text="Defect").first.click()
    pg.wait_for_timeout(300)
    assert "Defect" in pg.locator('[data-key="rcp:mdev"] h2').inner_text()
    assert errors == []


def test_popup_dots_switch_device_bins_filter_lots_and_hover_highlights(rdl2_page):
    pg, errors = rdl2_page
    pg.locator('button[data-fk="nav:recipe"]').click()
    pg.wait_for_selector('main[data-key="view:recipe"]')
    pg.locator(".dbrow[data-row='dev:AOI-6']").click()
    pg.wait_for_selector('.dlg[data-dlg="rcpdev"]')
    dlg = pg.locator('.dlg[data-dlg="rcpdev"]')
    other = dlg.locator(".sd:not(.me)").first
    other.hover()                                                                           # 같은 장비의 점이 함께 켜지고 나머지는 흐려진다
    pg.wait_for_timeout(200)
    assert dlg.evaluate("e => e.classList.contains('xh')") and dlg.locator(".sd.hl").count() >= 1
    assert "AOI-5" in pg.locator(".tip:not([hidden])").inner_text()
    pg.mouse.move(2, 2)
    pg.wait_for_timeout(150)
    dots = dlg.locator(".bsw button.bd")                                                    # 10/7: 분포 막대 대신 '이 장비 vs 전체' — 점 하나 = Lot 하나
    assert dots.count() == 2 and dlg.locator(".bsw .bfb").count() >= 1 and dlg.locator(".rawrow").count() == 0   # 시간 · Defect 각 한 점(LOT-D)
    dots.first.hover()                                                                      # 올리면 같은 Lot 이 두 그래프에서 함께 켜진다
    pg.wait_for_timeout(200)
    assert dlg.evaluate("e => e.classList.contains('lh')") and dlg.locator(".bd.hl").count() == 2 and "LOT-D" in pg.locator(".tip:not([hidden])").inner_text()
    dots.first.click()                                                                      # 점 → 그 Lot 만 목록에
    pg.wait_for_timeout(400)
    assert dlg.locator(".binchip").count() == 1 and dlg.locator(".rawrow").count() == 1 and "LOT-D" in dlg.locator(".binchip").inner_text()
    dlg.locator(".binchip .btn").click()
    pg.wait_for_timeout(300)
    assert dlg.locator(".binchip").count() == 0 and dlg.locator(".rawrow").count() == 1       # AOI-6 은 Lot 하나(LOT-D)
    dlg.locator(".sd:not(.me)").first.click()                                               # 점을 누르면 그 장비의 상세로
    pg.wait_for_timeout(500)
    assert "AOI-5" in pg.locator("#dlg-rcpdev-title").inner_text()
    assert errors == []


def test_param_tab_unpacks_a_job_on_demand_and_marks_differing_cells(page_factory, tmp_path):
    """D89 파라미터 탭: Job 은 gzip 으로 접혀 있다가 고를 때만 펴진다(DecompressionStream — 바깥 요청 없음). 다수와 다른 칸만 노랑, 장비 고유 그룹은 접힘."""
    from aoi_capacity import params
    st = params.empty_store()
    for dev, thr in (("AOI-5", "5"), ("AOI-6", "5"), ("AOI-7", "9")):
        params.put(st, f"dev:{dev}|x.htm", dev=dev, job="TB500_RDL4 - Multi", setup="", t="2026-09-18 08:00", report="x.htm",
                   files=params.snapshot({"Recipe.ini": f"[AutoCycle]\nCleanReferenceEvery=2\nAutoFocusEvery=3\n[General]\nThreshold[um]={thr}\n".encode(),
                                          "OpticPreset.ini": f"[Scan1]\nGain={thr}\n".encode()}))
    emb = collect._embed_rows(_rdl_rows())
    meta = _meta()
    meta["scope"]["devices"] = ["AOI-5"]
    meta["devices"] = [{"name": "AOI-5", "note": "X:\\AOI-5", "report_dir": "Report", "status": "ok"}]
    meta["params"] = params.build_meta(st)
    emb["meta"] = meta
    out = tmp_path / "prm.html"
    out.write_text(TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", json.dumps(emb, ensure_ascii=False).replace("</", "<\\/"), 1), encoding="utf-8")
    ctx = page_factory.new_context(viewport={"width": 1280, "height": 900})
    pg = ctx.new_page()
    errors, requests = [], []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("request", lambda r: requests.append(r.url) if not r.url.startswith(("file:", "data:", "blob:")) else None)
    pg.goto(out.as_uri())
    pg.wait_for_selector('main[data-key^="view:"]')
    pg.keyboard.press("Control+Shift+D")
    pg.locator('button[data-fk="set:btn"]').click()
    pg.get_by_role("menuitem", name="파라미터").click()
    pg.wait_for_selector("table.ptab")
    assert pg.locator(".ptab td.dif").all_inner_texts() == ["9"]                       # Threshold — AOI-7 만 다름
    pg.locator('button[data-fk="prm:only"]').click()                                    # 12/12: 열이 둘 이상이면 '다른 줄만' 이 처음부터 켜짐 → 끄고 모든 줄
    pg.wait_for_selector('.ptab td.pk:has-text("CleanReferenceEvery")')
    body = pg.locator('main[data-key="view:param"]').inner_text()
    assert "Lot" in body and "Wafer" in body and "um" in body                          # CR/AF 는 글자, 단위 칸
    assert pg.locator('tbody.pgb:has-text("광학") tr:not(.pgr)').count() == 0       # 장비 고유 그룹은 접힌 채(11/25: 그룹마다 표 → 한 표 + 그룹 머리 줄)
    assert pg.locator("table.ptab").count() == 1                                       # 한 표라 장비 열이 그룹마다 같은 자리
    xs = pg.evaluate("[...document.querySelectorAll('table.ptab tbody')].filter(b => b.rows.length > 2).map(b => [...b.rows].find(r => r.cells.length > 3).cells[3].getBoundingClientRect().x)")
    assert len(set(round(x) for x in xs)) == 1
    assert "까지 수집한 스캔" in body and pg.locator(".rangebar.dim").count() == 1      # 이 탭은 파일 끝날까지 수집한 스캔 — 조회 기간 줄은 회색
    assert not errors and not requests
    ctx.close()


def _param_demo_page(page_factory, tmp_path):
    """합성 데이터(dev/tools/param_demo.py — 장비 8 · Job 5 · LOT 수백) 로 파라미터 탭만 연다."""
    sys.path.insert(0, str(ROOT / "dev" / "tools"))
    import param_demo
    out = param_demo.write(tmp_path / "prm_demo.html")
    ctx = page_factory.new_context(viewport={"width": 1440, "height": 950})
    pg = ctx.new_page()
    errors, requests = [], []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("request", lambda r: requests.append(r.url) if not r.url.startswith(("file:", "data:", "blob:")) else None)
    pg.goto(out.as_uri())
    pg.wait_for_selector("table.ptab")
    return ctx, pg, errors, requests


def test_param_pick_one_device_folder_then_lots(page_factory, tmp_path):
    """12/16 비교 대상 'LOT별 비교': 장비 → Scanresult 폴더 → Job(많이 돈 순, 처음엔 맨 앞) → LOT 여러 개 → 그 LOT 들만 열로."""
    ctx, pg, errors, requests = _param_demo_page(page_factory, tmp_path)
    assert pg.locator(".ptab th.pdv").count() == 4                                   # 처음: '장비별 비교' — 가장 최근 Job 의 장비별 최신
    assert pg.locator('[data-key="prm:mode"] button').all_inner_texts()[:2] == ["장비별 비교", "LOT별 비교"]
    pg.locator('button[data-fk="seg:LOT별 비교"]').click()
    pg.locator('button[data-fk="prmD:dev:AOI-21"]').click()
    chips = pg.locator('[data-key="prmD:sr"] .chipb').all_inner_texts()
    assert any("Scanresult (지금 폴더)" in c for c in chips) and any("Back up" in c for c in chips)
    assert pg.locator('[data-key="prmD:dj"] .chipb.on').count() == 1 and "모든 Job" not in pg.locator('[data-key="prmD:dj"] .chipb.on').inner_text()
    pg.locator('[data-key="prmD:sr"] .chipb', has_text="Back up").click()
    lots = pg.locator(".lotscroll .pscan")
    assert lots.count() > 2 and pg.locator(".lotscroll .pscan .pbk").count() == lots.count()   # 백업 폴더 것만
    lots.nth(0).click()
    lots.nth(1).click()
    pg.wait_for_selector(".ptab th.pdv >> nth=1")
    heads = pg.locator(".ptab th.pdv").all_inner_texts()
    assert len(heads) == 2 and all("AOI-21" in h and "백업" in h for h in heads)
    assert pg.locator(".ptray .ptc").count() == 2                                    # 고른 열 줄은 모든 비교 대상에 있다
    assert not errors and not requests
    ctx.close()


def test_param_add_any_scan_and_star_sets_the_base(page_factory, tmp_path):
    """12/16 B 더하기: 어느 비교 대상에서든 '+ 스캔 더하기' 로 아무 스캔이나 더하고(지금 열은 그대로), ★ 로 기준 열을 바꾸면 노란 칸이 그 열 대비로."""
    ctx, pg, errors, requests = _param_demo_page(page_factory, tmp_path)
    pg.locator('button[data-fk="seg:직접 고르기"]').click()                       # 직접 고르기는 지금 열을 그대로 가져간다
    assert pg.locator(".ptray .ptc").count() == 4
    pg.locator('button[data-fk="prm:clr"]').click()
    pg.locator('input[data-in="prmFQ"]').fill("BUMP")
    pg.wait_for_timeout(400)                                                        # 검색은 120ms 지연 후 다시 그린다
    pg.locator('button[data-fk="prmF:latest"]').click()                           # 이 Job 장비별 최신 → 5대
    pg.wait_for_selector(".ptab th.pdv >> nth=4")
    assert pg.locator(".ptray .ptc").count() == 5
    aoi14 = pg.locator(".ptab th.pdv").all_inner_texts()
    i14 = next(i for i, t in enumerate(aoi14) if t.lstrip("☆★").startswith("AOI-14"))
    assert "다름" in aoi14[i14]                                                  # AOI-14 만 Threshold 7 · LSL 36
    pg.locator(".ptab th.pdv").nth(i14).locator("button.pstar").click()              # 열 머리 ☆ → AOI-14 를 기준으로
    assert "★" in pg.locator(".ptab th.pdv").nth(i14).inner_text()
    assert pg.locator(".ptab td.pbc").count() > 0 and pg.locator(".ptab td.dif").count() >= 4   # 나머지 장비 열이 노랑
    pg.locator('button[data-fk="seg:장비별 비교"]').click()                       # 다른 대상으로 가면 열을 비우고 그 대상의 기본으로
    pg.wait_for_selector(".pjd")
    n0 = pg.locator(".ptab th.pdv").count()
    pg.locator('button[data-fk="prm:add"]').click()                                # + 스캔 더하기 서랍
    pg.locator('[data-key="prm:find"] .pscan').first.click()
    pg.wait_for_function(f"document.querySelectorAll('.ptab th.pdv').length === {n0 + 1}")
    assert not errors and not requests
    ctx.close()


def test_param_summary_counts_differing_keys_and_focuses_the_table(page_factory, tmp_path):
    """12/16 C 요약: 표 위 '한눈에 보기' — 그룹 × 열 칸에 기준과 다른 키 수, 칸을 누르면 아래 표가 그 그룹 · 그 열만 짚는다."""
    ctx, pg, errors, requests = _param_demo_page(page_factory, tmp_path)
    pg.locator('button[data-fk="seg:직접 고르기"]').click()
    pg.locator('button[data-fk="prm:clr"]').click()
    pg.locator('input[data-in="prmFQ"]').fill("BUMP")
    pg.wait_for_timeout(400)
    pg.locator('button[data-fk="prmF:latest"]').click()
    pg.wait_for_selector(".phmt")
    heads = pg.locator(".phmt thead th .phh").all_inner_texts()
    assert len(heads) == 5
    i14 = next(i for i, t in enumerate(heads) if t.startswith("AOI-14"))
    tot = pg.locator(".phmt tr.phtot td").nth(1 + i14).locator(".phc")
    assert "개" in tot.inner_text()
    cell = pg.locator(".phmt tbody tr:not(.phtot):not(.phdev)").locator("td").filter(has=pg.locator("button.phc:not([disabled])")).first
    cell.locator("button").click()
    pg.wait_for_selector(".pfocus")
    assert pg.locator(".ptab th.phi").count() == 1 and pg.locator("tbody.pgb").count() == 1   # 그 그룹 하나 · 그 열에 표시
    pg.locator('button[data-fk="prm:focusx"]').click()
    pg.wait_for_function("!document.querySelector('.pfocus')")
    assert not errors and not requests
    ctx.close()


def test_param_job_mode_drops_a_device_or_swaps_in_an_older_scan(page_factory, tmp_path):
    """12/12 1회차 검토: 장비별 비교에서도 세부 선택 — 장비 체크를 끄면 열이 빠지고, ▾ 로 그 장비의 옛 스캔으로 바꾼다. 열은 장비 순 그대로."""
    ctx, pg, errors, requests = _param_demo_page(page_factory, tmp_path)
    n0 = pg.locator(".ptab th.pdv").count()
    assert n0 >= 2 and pg.locator(".pjd").count() == n0
    first = pg.locator(".pjd").first
    dev = first.locator("b").first.inner_text()
    first.locator("button.pjdb").click()                                             # 체크 끄기
    pg.wait_for_function(f"document.querySelectorAll('.ptab th.pdv').length === {n0 - 1}")
    first.locator("button.pjdb").click()                                             # 다시 켜기
    pg.wait_for_function(f"document.querySelectorAll('.ptab th.pdv').length === {n0}")
    assert pg.locator(".ptab th.pdv").first.inner_text().lstrip("☆★").startswith(dev)   # 다시 켠 장비도 제자리(장비 순)
    first.locator("button.ptb").click()                                              # ▾ 옛 스캔 목록
    olds = first.locator(".pjxb")
    olds.nth(1).wait_for()
    assert olds.count() >= 2
    old_lot = olds.nth(1).locator(".mono").inner_text()
    olds.nth(1).click()
    pg.wait_for_function("document.querySelector('.pjd').innerText.includes('옛 스캔')")
    assert pg.locator(".ptab th.pdv").count() == n0 and old_lot in pg.locator(".ptab thead").inner_text()
    assert pg.locator(f'.ptab th.pdv:has-text("{dev}")').count() == 1 and "옛 스캔" in pg.locator(".ptab th.pdv").first.inner_text()
    assert not errors and not requests
    ctx.close()


def test_param_lot_mode_lists_lots_scanned_twice_first(page_factory, tmp_path):
    """12/12 1회차 검토: '같은 LOT' 은 두 번 이상 스캔한 LOT 만 먼저 — 고르면 그 LOT 을 돈 장비가 모두 열로."""
    ctx, pg, errors, requests = _param_demo_page(page_factory, tmp_path)
    pg.locator('button[data-fk="seg:같은 LOT"]').click()
    rows = pg.locator('[data-key="prmL:left"] .lotscroll .lotpick')
    n2 = rows.count()
    assert n2 >= 5 and all("2번" in t or "3번" in t for t in rows.all_inner_texts())
    rows.first.click()
    pg.wait_for_selector(".ptab th.pdv >> nth=1")
    lot = rows.first.locator(".mono").inner_text()
    heads = pg.locator(".ptab th.pdv").all_inner_texts()
    assert len(heads) >= 2 and all(lot in h for h in heads) and len({h.split("\n")[0] for h in heads}) >= 2
    pg.locator('button[data-fk="prmL:lotall"]').click()
    pg.wait_for_function(f"document.querySelectorAll('[data-key=\"prmL:left\"] .lotscroll .lotpick').length > {n2}")
    assert not errors and not requests
    ctx.close()


def test_param_history_mode_puts_each_setting_change_in_a_column(page_factory, tmp_path):
    """12/16 '설정 이력': 장비 → Job(설정이 바뀐 Job 먼저) → 바뀐 지점마다 한 열, 기준은 직전 열."""
    ctx, pg, errors, requests = _param_demo_page(page_factory, tmp_path)
    pg.locator('button[data-fk="seg:설정 이력"]').click()
    pg.locator('[data-key="prmD:dev"] .chipb').first.click()
    jobs = pg.locator('[data-key="prmH:left"] .lotscroll .lotpick')
    jobs.first.wait_for()
    jobs.first.click()
    pg.wait_for_selector(".ptab th.pdv")
    assert "첫 열 값" in pg.locator(".ptab thead").inner_text() and "부터" in pg.locator(".ptab th.pdv").first.inner_text()
    assert not errors and not requests
    ctx.close()


def test_settings_picks_tabs_and_saves_a_copy_with_only_those_tabs(page, page_factory, tmp_path):
    """Ctrl+Shift+D ⚙ 설정에서 탭을 골라 저장하면 그 탭만 탭 줄에 있고 첫 고른 탭에서 시작한다(10/28). 데이터는 그대로, 바깥 요청 0건."""
    pg, errors, requests = page
    pg.keyboard.press("Control+Shift+D")
    pg.locator('button[data-fk="set:btn"]').click()
    pg.locator('button[data-fk="pick:home"]').click()   # 처음엔 숨기지 않은 탭이 전부 켜져 있다 — 넷을 끈다
    pg.locator('button[data-fk="pick:recipe"]').click()
    pg.locator('button[data-fk="pick:lot"]').click()
    pg.locator('button[data-fk="pick:overkill"]').click()   # 10/30 Overkill 탭(D99)도 끈다
    with pg.expect_download() as dl:
        pg.locator('button[data-fk="pick:go"]').click()
    path = tmp_path / "picked.html"                                                # 내려받은 임시 파일은 확장자가 없다
    dl.value.save_as(path)
    assert "탭" in dl.value.suggested_filename
    saved = path.read_text(encoding="utf-8")
    _, meta1 = sample_rows.unfold(sample_rows.embedded(saved))
    assert meta1["only_tabs"] == ["errors", "report"]
    ctx = page_factory.new_context(viewport={"width": 1280, "height": 900})
    p2 = ctx.new_page()
    p2.goto(path.as_uri())
    p2.wait_for_selector('main[data-key^="view:"]')
    assert p2.locator("nav.nav button").all_inner_texts() == ["Error", "TB500 · Kendall"]
    assert p2.locator('main[data-key="view:errors"]').count() == 1
    ctx.close()
    assert requests == [] and errors == []


def test_error_job_list_offers_show_all_only_when_more_than_twelve(page):
    """10/28: Error 탭 Job별은 상위 12개 — 12개를 넘을 때만 '전체 n개 보기' 단추가 생긴다(작은 fixture 는 3개라 없음)."""
    pg, errors, _ = page
    pg.locator('button[data-fk="nav:errors"]').click()
    pg.wait_for_selector('main[data-key="view:errors"]')
    assert pg.locator('main button[data-key="jobAll"]').count() == 0
    assert errors == []


def test_overkill_tab_lists_devices_and_lot_row_opens_lot_tracking_with_colored_cells(page_factory, tmp_path):
    """D99: Overkill 탭(Error 다음) — 하루 조회에 오버킬 난 장비만, LOT 줄을 누르면 LOT 추적의 그 Lot 이 열리고 Wafer × 검사 칸이 주황 두 단계로 칠해진다."""
    rows = []
    for i, f in enumerate(["120", "450", "1300", "80", "2,400"]):
        r = _row("AOI-1", f"OKWAF00{i}X", f"08:{i*5:02d}", f"08:{i*5+4:02d}", lot="OVK-RDL4", job="TB500_RDL4 - Multi")
        r["faults"] = f
        r["slot_no"] = str(i + 1)
        rows.append(r)
    mf = _row("AOI-1", "OKWAF009X", "08:30", "08:31", lot="OVK-RDL4", status="Scan 2D - Max Fault Exceeded.", job="TB500_RDL4 - Multi")
    mf["faults"] = "-"
    rows.append(mf)
    for i in range(3):
        r = _row("AOI-2", f"LOWWAF0{i}Y", f"10:{i*5:02d}", f"10:{i*5+4:02d}", lot="LOW-PI3", job="R_TB500_LIVE_PI3")
        r["faults"] = "40"
        rows.append(r)
    emb = collect._embed_rows(rows)
    emb["meta"] = _meta()
    out = tmp_path / "ok.html"
    out.write_text(TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", json.dumps(emb, ensure_ascii=False).replace("</", "<\\/"), 1), encoding="utf-8")
    ctx = page_factory.new_context(viewport={"width": 1280, "height": 900})
    pg = ctx.new_page()
    errors, requests = [], []
    pg.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    pg.on("console", lambda m: errors.append("console: " + m.text) if m.type == "error" else None)
    pg.on("request", lambda r: requests.append(r.url) if not r.url.startswith(("file:", "blob:")) else None)
    try:
        pg.goto(out.as_uri())
        pg.wait_for_selector('main[data-key^="view:"]')
        tabs = pg.eval_on_selector_all("nav.nav button", "bs => bs.map(b => b.getAttribute('data-fk'))")
        assert tabs[:3] == ["nav:home", "nav:errors", "nav:overkill"]
        pg.click('[data-fk="nav:overkill"]')
        pg.wait_for_selector('main[data-key="view:overkill"]')
        assert pg.locator('[data-key="okd:AOI-1"]').count() == 1 and pg.locator('[data-key="okd:AOI-2"]').count() == 0
        assert "Max 1" in pg.inner_text('[data-key="okd:AOI-1"]')
        pg.click('[data-key="okd:AOI-1"] button.okl')
        pg.wait_for_selector('main[data-key="view:lot"]')
        assert "OVK-RDL4" in pg.inner_text("main")
        assert pg.locator(".lotmx .lc.okc").count() == 4          # 450 · 1,300 · 2,400 · 상한 초과
        assert pg.locator(".lotmx .lc.ok1").count() == 1 and pg.locator(".lotmx .lc.ok3").count() == 1
        assert errors == [] and requests == []
    finally:
        ctx.close()


def test_rapid_day_flips_never_leave_old_numbers_in_the_home_rows(page):
    """11/25 UTIL-01: 하루 날짜 ‹ › 를 0.1초 간격으로 누르면 숫자(data-txn) ↔ '—'(data-tx) 로 바뀐 칸에서 옛 트윈이 옛 숫자를 다시 써 넣었다.
    누른 뒤 모든 줄의 가동률 · Error 글자가 모델 값과 같아야 한다."""
    pg, errors, _ = page
    # 결정적 재현: 47 → 80 트윈이 도는 사이 같은 칸이 '—' 로 바뀌면 트윈을 끊어야 한다(고치기 전엔 0.5초 뒤 '80%' 가 다시 써졌다)
    left = pg.evaluate("""(async () => {const box = document.createElement('div'); document.body.appendChild(box);
      box.innerHTML = '<span data-txn="47" data-txf="pct">47%</span>'; const el = box.firstChild;
      txAnim(box); el.setAttribute('data-txn', '80'); el.textContent = '80%'; txAnim(box);
      el.removeAttribute('data-txn'); el.removeAttribute('data-txf'); el.setAttribute('data-tx', ''); el.textContent = '—'; txAnim(box);
      await new Promise(r => setTimeout(r, 500)); const t = el.textContent; box.remove(); return t;})()""")
    assert left == "—"
    for k in ("prev", "next", "prev", "next", "prev"):
        btn = pg.locator(f'button[data-fk="day:{k}"]')
        if btn.is_enabled():
            btn.click()
        pg.wait_for_timeout(90)
    pg.wait_for_timeout(1500)
    bad = pg.evaluate("""(() => {const day = S.dayStr(), out = [];
      for (const r of document.querySelectorAll('.homelist .rowbtn')) {const n = r.dataset.row.slice(4), t = S.at(day, n), u = S.util(t);
        const sp = r.querySelectorAll(':scope>span.num'), ut = sp[0].textContent.trim(), et = sp[1].textContent.trim();
        const eu = u === null ? '—' : Math.round(u) + '%', ee = t && t.e ? t.e + '건' : '—';
        if (ut !== eu || et !== ee) out.push([n, ut, eu, et, ee]);}
      return out;})()""")
    assert bad == [], bad
    assert pg.evaluate("[...document.querySelectorAll('[data-bar]')].every(e => !e.style.clipPath)")   # 연달아 눌러도 sweep 이 남지 않는다(ANIM-10)
    assert errors == []


def _open_quiet(page_factory, html: Path, init: str = ""):
    ctx = page_factory.new_context(viewport={"width": 1280, "height": 800}, accept_downloads=True)
    pg = ctx.new_page()
    errors, requests = [], []
    pg.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    pg.on("console", lambda m: errors.append("console: " + m.text) if m.type == "error" else None)
    pg.on("request", lambda r: requests.append(r.url) if not r.url.startswith(("file:", "blob:")) else None)
    if init:
        pg.add_init_script(init)
    pg.goto(html.as_uri())
    return ctx, pg, errors, requests


def test_compressed_publish_data_opens_and_save_copy_stays_compressed(page_factory, tmp_path):
    """LOTD-04 · PP-06(11/25): 배포판의 gzip+base64 데이터(collect._gzip64)를 브라우저 내장 DecompressionStream 으로 풀어 같은 화면이 뜨고,
    사본 저장은 받은 형식(압축)으로 다시 접어 사본도 다시 열린다. 바깥 요청 0건 · 콘솔 오류 0."""
    emb = _embedded()
    tpl = TEMPLATE.read_text(encoding="utf-8")
    out = tmp_path / "gz.html"
    out.write_text(tpl.replace("__DATA__", collect._gzip64(collect._payload({k: v for k, v in emb.items() if k != "meta"}, emb["meta"])), 1), encoding="utf-8")
    assert sample_rows.embedded(out.read_text(encoding="utf-8")) == json.loads(json.dumps(emb))
    ctx, pg, errors, requests = _open_quiet(page_factory, out)
    pg.wait_for_selector('main[data-key="view:home"]')
    assert pg.evaluate("rows.length") == len(emb["rows"]) and pg.evaluate("embEnc") == "gz"
    assert pg.evaluate("document.getElementById('embedded').textContent") == ""   # PH-08: 압축 글도 읽은 뒤 비운다
    with pg.expect_download() as dl:
        pg.evaluate("saveHtml()")
    saved = Path(dl.value.path()).read_text(encoding="utf-8")
    body = saved[saved.index('id="embedded">') + len('id="embedded">'):]
    assert body.startswith("H4sI")                                                    # 사본도 압축본
    rows0, _ = sample_rows.unfold(emb)
    rows1, meta1 = sample_rows.unfold(sample_rows.embedded(saved))
    assert rows1 == rows0 and meta1["mode"] == "saved"
    copy = tmp_path / "gz_copy.html"
    copy.write_text(saved, encoding="utf-8")
    pg2 = ctx.new_page()
    pg2.on("pageerror", lambda e: errors.append("pageerror2: " + str(e)))
    pg2.goto(copy.as_uri())
    pg2.wait_for_selector('main[data-key="view:home"]')
    assert pg2.evaluate("rows.length") == len(emb["rows"])
    assert errors == [] and requests == []
    ctx.close()


@pytest.mark.parametrize("case", ["broken", "no_stream"])
def test_compressed_data_that_cannot_be_opened_shows_the_error_panel(page_factory, tmp_path, case):
    """압축본을 풀 수 없으면(깨진 데이터 · DecompressionStream 없는 브라우저) '불러오는 중' 에 멈추지 않고 오류 패널에 이유 한 줄."""
    emb = _embedded()
    gz = collect._gzip64(json.dumps(emb, ensure_ascii=False))
    if case == "broken":
        gz = gz[:200] + "!!!!" + gz[204:]
    out = tmp_path / "gz_bad.html"
    out.write_text(TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", gz, 1), encoding="utf-8")
    ctx, pg, _errors, requests = _open_quiet(page_factory, out, "delete window.DecompressionStream;" if case == "no_stream" else "")
    pg.wait_for_selector("#app h2:has-text('결과 파일을 읽지 못했습니다')", timeout=15000)
    msg = pg.locator("#app p.muted").first.inner_text()
    assert "압축된 데이터를 풀 수 없습니다" in msg
    if case == "no_stream":
        assert "Chrome" in msg
    assert requests == []
    ctx.close()


def test_lot_search_list_never_scrolls_sideways(page_factory, tmp_path):
    """11/26 현택: '스캔을 어디에 했니?' 의 LOT 검색 목록에 가로 스크롤이 없어야 한다 —
    긴 LOT 이름 · '다른 LOT 과 겹침' · 'Error n번' 표 · 긴 장비 줄이 한 줄에 몰려도 칸 안에서 줄을 바꾼다."""
    long_lot = "TB500.INT311_VERYLONGLOTNAMEWITHOUTANYBREAKS_DIA_RESCAN_0123456789"
    rows = []
    for i in range(5):
        rows.append(_row("AOI-1", f"LNGWAF0{i}X", f"08:{i*5:02d}", f"08:{i*5+4:02d}", lot=long_lot, report="RL1.htm", bs="08:00", be="09:00"))
    rows.append(_row("AOI-1", "LNGWAF09X", "09:10", "09:11", lot=long_lot, report="RL2.htm", bs="09:05", be="09:30",
                     status="Wafer lost during transfer. Batch Aborted."))
    for i in range(5):
        rows.append(_row("4F-AOI-01", f"LNGWAF0{i}X", f"11:{i*5:02d}", f"11:{i*5+4:02d}", lot=long_lot + "_RE", report="RL3.htm", bs="11:00", be="12:00"))
    for slot in range(3):
        rows.append(_row("AOI-2", f"Slot {slot+1}", f"13:{slot*5:02d}", f"13:{slot*5+4:02d}", lot="NOIDLOT_" + "X" * 40, report="RN.htm", bs="13:00", be="14:00"))
    ctx, pg, errors = _open_rows_page(page_factory, tmp_path, rows, ["AOI-1", "AOI-2", "4F-AOI-01"])
    try:
        pg.click('nav.nav button[data-fk="nav:lot"]')
        pg.wait_for_selector('main[data-key="view:lot"]')
        for q in ["", "TB500", "LNGWAF", "AOI", "LNGWAF00X LNGWAF09X NOPE"]:   # 마지막은 여러 개 찾기
            pg.fill('[data-in="lotQ"]', q)
            pg.wait_for_timeout(500)
            sw, cw = pg.eval_on_selector(".lotlist .lotscroll", "s => [s.scrollWidth, s.clientWidth]")
            assert sw <= cw, (q, sw, cw)
            out = pg.eval_on_selector(".lotlist .lotscroll", "s => { const r = s.getBoundingClientRect(); return [...s.querySelectorAll('*')].filter(e => { const b = e.getBoundingClientRect(); return b.width > 0 && b.right > r.right + 0.5; }).map(e => e.className) }")
            assert out == [], (q, out)
        assert not errors, errors
    finally:
        ctx.close()


# ── 조각으로 담은 파일(12/22, pieces.py)
def _parts_html(tmp_path: Path, rows, name: str, book: bool) -> Path:
    cfg = dict(collect.DEFAULT_CONFIG, output_dir=str(tmp_path), cache_file=str(tmp_path / "c.json"), scope_devices=["*"], write_csv=False, html_days=0)
    prep = collect.html_prep(cfg, rows) if book else None
    p = collect.write_html(cfg, rows, _meta()["devices"], [], 0.0, mode="gui", out_name=name, prep=prep)
    if book:
        assert prep.book is not None
        prep.close()
    return Path(p)


def _many_days():
    """여러 날 · 장비 덩어리가 되풀이되고 날짜가 거꾸로 가는 행 — 조각을 이어 붙일 때 순서를 되돌려야 같은 화면이 된다."""
    rows = []
    for k, day in enumerate(("2026-09-17", "2026-09-18", "2026-09-16", "2026-09-18", "2026-09-17")):
        for r in _fixture_rows():
            q = dict(r, lot=f"{r['lot']}{k}", report=f"{k}_{r['report']}", wafer_id=f"{r['wafer_id']}_{k}")
            for c in ("wafer_start_time", "wafer_end_time", "batch_start", "batch_end"):
                q[c] = str(q[c]).replace("18-Sep-26", f"{day[8:]}-Sep-26")
            rows.append(q)
    return rows


#: 모델은 그 자리에서 다시 만든다 — 화면의 D 에는 노는 시간에 만든 색인이 붙어 있을 수 있다. 수집 시각은 파일마다 다르니 고정한다
_STATE = f"() => JSON.stringify([rows, buildModel(rows, {{...meta, generated: '', generated_iso: '{DAY}T13:00:00', elapsed: 0}}), embCols, embPooled, embRowCount])"


def test_file_made_of_pieces_shows_the_same_rows_model_and_screen(page_factory, tmp_path):
    rows = _many_days()
    got = {}
    for tag, book in (("whole", False), ("parts", True), ("parts2", True)):
        f = _parts_html(tmp_path, rows, tag + ".html", book)
        assert ("AOI-PARTS 1" in f.read_text(encoding="utf-8").split('id="embedded">')[1][:20]) is book
        ctx = page_factory.new_context(viewport={"width": 1280, "height": 800}, reduced_motion="reduce")
        pg = ctx.new_page()
        errors: list = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.on("request", lambda r: errors.append(r.url) if not r.url.startswith(("file:", "blob:")) else None)
        pg.goto(f.as_uri())
        pg.wait_for_selector('main[data-key^="view:"]')
        pg.wait_for_selector("#aoi-boot", state="detached", timeout=15000)     # 숫자가 올라가는 연출이 끝난 뒤의 글자를 비교한다
        state = pg.evaluate(_STATE)
        got[tag] = (state, re.sub(r"\d{4}-\d\d-\d\d \d\d:\d\d|\d+:\d\d", "", pg.inner_text("main")))
        assert not errors and pg.evaluate("document.getElementById('embedded').textContent") == ""
        if tag == "parts":                                    # 사본 저장 → 그 사본도 같은 행 · 같은 화면
            with pg.expect_download() as dl:
                pg.evaluate("saveHtml()")
            copy = tmp_path / "copy.html"
            dl.value.save_as(str(copy))
            pg.goto(copy.as_uri())
            pg.wait_for_selector('main[data-key^="view:"]')
            assert pg.evaluate("() => JSON.stringify(rows)") == json.dumps(json.loads(state)[0], ensure_ascii=False, separators=(",", ":"))
            assert not errors
        ctx.close()
    assert len(json.loads(got["whole"][0])[0]) == len(rows)
    assert got["parts"] == got["whole"] == got["parts2"]


@pytest.mark.parametrize("how", ["cut", "seat", "garbage"])
def test_file_with_damaged_pieces_says_so_instead_of_showing_wrong_numbers(page_factory, tmp_path, how):
    f = _parts_html(tmp_path, _many_days(), "p.html", True)
    s = f.read_text(encoding="utf-8")
    a = s.index('id="embedded">') + len('id="embedded">')
    b = s.index("</script>", a)
    lines = s[a:b].split("\n")
    if how == "cut":
        lines.pop()
    elif how == "seat":
        head = json.loads(lines[1])
        head["parts"][0][0] += 1
        lines[1] = json.dumps(head)
    else:
        lines[-1] = lines[-1][:40] + "!!!!" + lines[-1][44:]
    f.write_text(s[:a] + "\n".join(lines) + s[b:], encoding="utf-8")
    pg = page_factory.new_page()
    pg.goto(f.as_uri())
    pg.wait_for_selector("text=결과 파일을 읽지 못했습니다")
    pg.close()
