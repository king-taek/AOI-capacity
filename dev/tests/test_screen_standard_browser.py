"""화면 기준 5줄(CLAUDE.md 규칙 12) 자동 점검 — 탭마다 12px 미만 글자 · 이름 없는 단추 · title 에만 있는 정보를 센다(12/18, 개선점 RC6 ②).

★ 처음엔 **경고만** 한다(실패하지 않음): 지금 화면에 이미 걸리는 곳이 있어 바로 막으면 모든 PR 이 멈춘다.
   CI 요약(GitHub Actions 의 Summary)에 탭별 표가 붙고, 테스트 경고(UserWarning)로도 남는다.
   숫자가 0 이 된 항목은 STRICT 에 넣어 그때부터 실패로 바꾼다(되돌아가지 않게).
점검 식은 `screen_audit.js` 한 곳 — 탭 캡처 도구(`dev/tools/screen_capture.py`)도 같은 식을 쓴다.

범위는 평소 탭 줄의 기본 탭 6개 — 숨은 탭(param, ⚙ 설정에서 꺼내 쓰는 탭)은 보지 않는다.

마커 `browser` — Playwright · Chromium 이 없으면 skip(test_dashboard_browser 와 같은 준비를 빌려 쓴다).
"""
from __future__ import annotations

import json
import os
import warnings
from pathlib import Path

import pytest

from test_dashboard_browser import page, page_factory  # noqa: F401 — 같은 표본 · 같은 Chromium 준비(fixture)

pytestmark = pytest.mark.browser

AUDIT = (Path(__file__).with_name("screen_audit.js")).read_text(encoding="utf-8")
TABS = ["home", "errors", "overkill", "report", "recipe", "lot"]
KINDS = {"small": "12px 미만 글자", "unnamed": "이름 없는 단추", "titleOnly": "title 에만 있는 정보"}
#: 0 이 되어 실패로 바꾼 항목 — (탭, 종류). 12/18 글자 5단계(U12)로 모든 탭 12px 미만 0.
STRICT: set = {(t, "small") for t in TABS}


def audit_tabs(pg) -> dict:
    """보이는 탭을 차례로 눌러 점검 결과를 모은다 — 탭이 없으면(숨김 · 없앤 탭) 건너뛴다."""
    out = {}
    for tab in TABS:
        btn = pg.locator(f'button[data-fk="nav:{tab}"]')
        if btn.count() == 0:
            continue
        btn.first.click()
        pg.wait_for_timeout(500)
        out[tab] = pg.evaluate(AUDIT)
    return out


def summary_md(res: dict) -> str:
    lines = ["### 화면 기준 자동 점검 (경고만)", "", "| 탭 | " + " | ".join(KINDS.values()) + " |", "|---|" + "---:|" * len(KINDS)]
    for tab, r in res.items():
        lines.append(f"| {tab} | " + " | ".join(str(len(r[k])) for k in KINDS) + " |")
    first = [(tab, k, x) for tab, r in res.items() for k in KINDS for x in r[k][:3]]
    if first:
        lines += ["", "<details><summary>예시(탭 · 종류마다 3개까지)</summary>", ""]
        lines += [f"- {tab} · {KINDS[k]}: `{x.get('where', '')}` {x.get('text') or x.get('title') or ''} {('(' + str(x['px']) + 'px)') if 'px' in x else ''}" for tab, k, x in first]
        lines += ["", "</details>"]
    return "\n".join(lines) + "\n"


def test_screen_standard_audit_warns_per_tab(page):
    pg, errors, _ = page
    res = audit_tabs(pg)
    assert res and "home" in res, "가동률 탭을 점검하지 못했습니다"
    for tab, r in res.items():
        assert set(r) == set(KINDS), f"{tab}: 점검 결과 모양이 다릅니다 {sorted(r)}"
    assert errors == [], errors                     # 점검 자체가 화면을 깨면 안 된다
    md = summary_md(res)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(md)
    if os.environ.get("AOI_SCREEN_AUDIT_OUT"):
        Path(os.environ["AOI_SCREEN_AUDIT_OUT"]).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    total = {k: sum(len(r[k]) for r in res.values()) for k in KINDS}
    if any(total.values()):
        warnings.warn("화면 기준 점검: " + ", ".join(f"{KINDS[k]} {n}곳" for k, n in total.items()), UserWarning)
    broken = sorted((tab, k) for tab, k in STRICT if res.get(tab, {}).get(k))
    assert not broken, f"0 으로 고정한 항목이 다시 생겼습니다: {broken}"


def test_audit_catches_the_three_kinds(page_factory, tmp_path):
    """점검 식이 세 가지를 실제로 잡는지 — 작은 표본 화면으로."""
    html = tmp_path / "a.html"
    html.write_text("<!doctype html><meta charset=utf-8><body style='font:14px sans-serif'>"
                    "<p style='font-size:10px'>작은 글</p><p>보통 글</p>"
                    "<button></button><button aria-label='닫기'></button><button>열기</button>"
                    "<span title='숨은 설명'>짧은 글</span><span title='같은 글'>같은 글</span></body>", encoding="utf-8")
    ctx = page_factory.new_context()
    pg = ctx.new_page()
    pg.goto(html.as_uri())
    r = pg.evaluate(AUDIT)
    ctx.close()
    assert [x["text"] for x in r["small"]] == ["작은 글"]
    assert len(r["unnamed"]) == 1
    assert [x["title"] for x in r["titleOnly"]] == ["숨은 설명"]
