"""탭 캡처 전후 도구(dev/tools/screen_capture.py)의 글 부분 — 브라우저 없이 도는 쪽만(12/18, RC6 ③).

캡처 자체는 CI browser 잡(1/3)이 PR 에서 template.html 이 바뀐 때 돌린다.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("screen_capture", ROOT / "dev" / "tools" / "screen_capture.py")
sc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sc)


def _a(small=0, unnamed=0, title=0):
    return {"small": [{}] * small, "unnamed": [{}] * unnamed, "titleOnly": [{}] * title}


def test_summary_shows_before_to_after_only_where_it_changed():
    before = {"home": {"png": "png/home_before.png", "audit": _a(6, 0, 14)}}
    after = {"home": {"png": "png/home_after.png", "audit": _a(2, 0, 14)}, "lot": {"png": "png/lot_after.png", "audit": _a()}}
    md = sc.summary_md(before, after, "abc1234")
    assert "| 가동률 | 6 → 2 | 0 | 14 |" in md
    assert "| 스캔을 어디에 했니? | — → 0 | — → 0 | — → 0 |" in md
    assert "| Error |" not in md                                        # 두 쪽 다 없는 탭은 줄이 없다


def test_compare_page_puts_before_and_after_side_by_side_and_escapes():
    before = {"home": {"png": "png/home_before.png", "audit": _a(1)}}
    after = {"home": {"png": "png/home_after.png", "audit": _a()}}
    page = sc.compare_html(before, after, "<base>")
    assert "&lt;base&gt;" in page and "<base>" not in page
    assert page.index("home_before.png") < page.index("home_after.png")
    assert "12px 미만 1" in page and "12px 미만 0" in page


def test_template_at_reads_the_committed_file():
    assert "__DATA__" in sc.template_at("HEAD")
