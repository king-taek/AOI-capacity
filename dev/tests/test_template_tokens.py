"""결과 화면 색 · 글자 크기는 공통 이름(:root 변수)으로 — 직접 쓴 값이 늘지 않게 막는다(12/18, 개선점 RC1 ② · U12).

`template.html` 맨 위 `:root{...}` 두 벌(어두운 · 밝은)에 색 이름(--ink · --accent · --err …)이 있다.
그런데 화면 곳곳에 색을 숫자(#5A6673 · rgba(...))로, 글자 크기를 px 로 직접 적어 와서 카드마다 미세하게 달라졌다.

★ 이 시험이 지키는 것(처음엔 '늘지 않게'만 — 한 번에 다 바꾸면 모든 화면이 흔들린다):
1. `:root` 밖에 직접 쓴 색(#hex · rgb() · rgba())의 수가 BASELINE 을 넘지 않는다.
2. 글자 크기 px 값의 **종류**가 SIZES 밖으로 늘지 않는다(새 크기 금지 — 있는 크기나 변수를 쓴다).
새 색이 필요하면 `:root` 두 벌에 이름을 더하고 `var(--이름)` 으로 쓴다. 줄였으면 숫자도 같이 내린다(내리는 건 언제든 좋다).
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "aoi_capacity" / "ui" / "assets" / "template.html"

#: 12/18 지금 수(PR 42 파라미터 비교 합친 뒤). 줄이면 같이 내린다 — 늘리려면 :root 에 이름을 더하고 var() 로 쓴다.
BASELINE = {"hex": 621, "rgb": 69}
#: 12/18 지금 쓰는 글자 크기(px). 여기 없는 크기를 새로 쓰면 실패 — 화면 기준 5줄 ① 12px 이상도 같이 본다.
SIZES = {"10", "10.5", "11", "11.5", "12", "12.5", "13", "13.5", "14", "14.5", "15", "17", "18", "19", "20",
         "21", "22", "24", "26", "28", "32", "34"}

ROOT_BLOCK = re.compile(r":root(\[[^\]]*\])?\{[^}]*\}")
HEX = re.compile(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?(?:[0-9a-fA-F]{2})?\b")
RGB = re.compile(r"\brgba?\(")
FONT_PX = re.compile(r"font-size:\s*([\d.]+)px|font:[^;\"'{}]*?([\d.]+)px")


def _text() -> str:
    return TEMPLATE.read_text(encoding="utf-8")


def counts(text: str) -> dict:
    body = ROOT_BLOCK.sub("", text)
    return {"hex": len(HEX.findall(body)), "rgb": len(RGB.findall(body))}


def font_sizes(text: str) -> set:
    return {a or b for a, b in FONT_PX.findall(text)}


def test_direct_colors_do_not_grow():
    now = counts(_text())
    grew = {k: (BASELINE[k], n) for k, n in now.items() if n > BASELINE[k]}
    assert not grew, (f"template.html 에 직접 쓴 색이 늘었습니다 (기준, 지금): {grew}\n"
                      "  :root 두 벌(어두운 · 밝은)에 색 이름을 더하고 var(--이름) 으로 쓰세요(CLAUDE.md 규칙 12 · RC1).")


def test_no_new_font_sizes():
    new = sorted(font_sizes(_text()) - SIZES, key=float)
    assert not new, (f"template.html 에 새 글자 크기가 생겼습니다: {new}px — 있는 크기(가능하면 12 · 13 · 15 · 20 · 28)를 쓰세요.")


def test_counters_see_what_they_should():
    """세는 식이 맞는지 — :root 안의 색은 빼고, font 줄임말의 px 도 잡는다."""
    sample = ":root{--a:#123456}\n.x{color:#fff;background:rgba(0,0,0,.1)}\n.y{font:600 13px/1.4 var(--sans)}\n.z{font-size:12px}"
    assert counts(sample) == {"hex": 1, "rgb": 1}
    assert font_sizes(sample) == {"13", "12"}
