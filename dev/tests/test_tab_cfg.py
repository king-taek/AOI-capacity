"""탭 설정 표(TAB_CFG, 12/18 RC1 ③) — 결과 화면의 모든 탭이 표에 한 줄씩 있고, 탭 코드가 날짜 줄 · 필터 묶음 조건을 따로 들고 있지 않다."""
from __future__ import annotations

import re
from pathlib import Path

TPL = (Path(__file__).resolve().parents[2] / "aoi_capacity" / "ui" / "assets" / "template.html").read_text(encoding="utf-8")


def _views() -> list[str]:
    m = re.search(r"const VIEWS=\[([^\]]*)\]", TPL)
    assert m, "VIEWS 를 못 찾음"
    return re.findall(r'"(\w+)"', m.group(1))


def _cfg_keys() -> list[str]:
    m = re.search(r"const TAB_CFG=\{(.*?)\};", TPL, re.S)
    assert m, "TAB_CFG 를 못 찾음"
    return re.findall(r"(?:^|[,{\s])(\w+):\{", m.group(1))


def test_every_view_has_a_row():
    keys = set(_cfg_keys())
    assert set(_views()) <= keys, sorted(set(_views()) - keys)


def test_conditions_live_only_in_the_table():
    # 날짜 기준 · KLA 끄기 · 파라미터 기간 무관을 탭 이름으로 직접 묻던 옛 식이 돌아오지 않게
    assert 'filterSegs(true)' not in TPL and 'filterSegs()' not in TPL
    assert 'rangeHtml(usesDay||V==="param"' not in TPL
    assert not re.search(r'const dayBasis=V=>V==="home"', TPL)
