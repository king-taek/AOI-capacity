"""결과 화면 탭 캡처 전후 비교 — PR 마다 '바뀌기 전 | 바뀐 뒤' 를 탭별로 나란히(12/18, 개선점 RC6 ③).

    python dev/tools/screen_capture.py --base origin/main --out screen-capture

- 전: `git show <base>:aoi_capacity/ui/assets/template.html`, 후: 지금 작업 폴더의 template.html.
- 둘 다 같은 표본 행(test_dashboard_browser 의 표본)을 넣어 Chromium(Playwright)으로 열고, 탭마다 화면을 찍는다.
- 탭마다 화면 기준 점검(dev/tests/screen_audit.js) 숫자도 전 → 후로 센다.
- 결과: <out>/compare.html(나란히 보기) · <out>/summary.md(숫자 표, CI 요약에 붙음) · <out>/png/*.png.
CI(browser 잡 1/3, PR 에서 template.html 이 바뀐 때만)가 돌려 'screen-capture' 묶음으로 올린다.
네트워크 · pip 은 쓰지 않는다(Playwright · Chromium 은 CI 가 이미 깐 것).
"""
from __future__ import annotations

import argparse
import html
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_REL = "aoi_capacity/ui/assets/template.html"
TESTS = ROOT / "dev" / "tests"
AUDIT = (TESTS / "screen_audit.js").read_text(encoding="utf-8")
#: 평소 탭 줄의 기본 탭 6개 — 숨은 탭(param)은 넣지 않는다.
TABS = [("home", "가동률"), ("errors", "Error"), ("overkill", "Overkill"), ("report", "TB500 · Kendall"),
        ("recipe", "RDL 단일스캔"), ("lot", "스캔을 어디에 했니?")]
KINDS = {"small": "12px 미만", "unnamed": "이름 없는 단추", "titleOnly": "title 에만"}
MAX_H = 2400   # 아주 긴 탭은 위에서 이만큼만 — 묶음이 너무 커지지 않게


def template_at(ref: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), "show", f"{ref}:{TEMPLATE_REL}"],
                          capture_output=True, text=True, encoding="utf-8", check=True, timeout=60).stdout


def build(tpl: str, out: Path) -> Path:
    """표본 행을 넣은 결과 HTML 한 장 — 브라우저 시험과 같은 접기(collect._embed_rows)."""
    sys.path[:0] = [str(TESTS), str(ROOT)]
    import test_dashboard_browser as t   # noqa: PLC0415 — 표본 행 · 메타를 한 곳에서
    emb = t._embedded()
    out.write_text(tpl.replace("__DATA__", json.dumps(emb, ensure_ascii=False).replace("</", "<\\/"), 1), encoding="utf-8")
    return out


def capture(browser, page_file: Path, png_dir: Path, tag: str) -> dict:
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    pg = ctx.new_page()
    pg.goto(page_file.resolve().as_uri())   # --out 이 상대 경로여도(CI 기본값) file URI 로
    pg.wait_for_selector('main[data-key^="view:"]')
    pg.wait_for_timeout(4500)                      # 시작 화면(약 4초)이 걷힌 뒤
    got = {}
    for key, _ in TABS:
        btn = pg.locator(f'button[data-fk="nav:{key}"]')
        if btn.count() == 0:
            continue
        btn.first.click()
        pg.wait_for_timeout(700)
        h = min(MAX_H, pg.evaluate("document.documentElement.scrollHeight"))
        shot = png_dir / f"{key}_{tag}.png"
        pg.screenshot(path=str(shot), full_page=True, clip={"x": 0, "y": 0, "width": 1280, "height": h})
        got[key] = {"png": f"png/{shot.name}", "audit": pg.evaluate(AUDIT)}
    ctx.close()
    return got


def summary_md(before: dict, after: dict, base: str) -> str:
    rows = ["### 탭 캡처 전후 (" + base + " → 이 PR)", "", "기본 탭 6개만 — 숨은 탭(param)은 보지 않는다.", "",
            "| 탭 | " + " | ".join(KINDS.values()) + " |", "|---|" + "---:|" * len(KINDS)]
    for key, name in TABS:
        if key not in before and key not in after:
            continue
        cells = []
        for k in KINDS:
            b = len(before.get(key, {}).get("audit", {}).get(k, [])) if key in before else "—"
            a = len(after.get(key, {}).get("audit", {}).get(k, [])) if key in after else "—"
            cells.append(f"{b} → {a}" if b != a else f"{a}")
        rows.append(f"| {name} | " + " | ".join(cells) + " |")
    rows += ["", "나란히 보기: 이 실행의 Artifacts 에서 `screen-capture` 를 받아 `compare.html` 을 여세요."]
    return "\n".join(rows) + "\n"


def compare_html(before: dict, after: dict, base: str) -> str:
    e = html.escape
    parts = ["<!doctype html><meta charset=utf-8><title>탭 캡처 전후</title>",
             "<style>body{font:14px/1.5 'Segoe UI','Malgun Gothic',sans-serif;margin:20px;color:#0F151C}"
             "h2{font-size:15px;margin:28px 0 8px}.row{display:grid;grid-template-columns:1fr 1fr;gap:12px}"
             ".row figure{margin:0}.row figcaption{font-size:13px;color:#4B5866;margin-bottom:4px}"
             ".row img{width:100%;border:1px solid #DCE2E9}.n{font-size:13px;color:#4B5866}</style>",
             f"<h1 style='font-size:20px'>탭 캡처 전후 — {e(base)} → 이 PR</h1>"]
    for key, name in TABS:
        if key not in before and key not in after:
            continue
        def fig(side, label):
            if key not in side:
                return f"<figure><figcaption>{label}</figcaption><p class=n>이 탭 없음</p></figure>"
            a = side[key]["audit"]
            n = " · ".join(f"{KINDS[k]} {len(a[k])}" for k in KINDS)
            return f"<figure><figcaption>{label} — {e(n)}</figcaption><img src='{e(side[key]['png'])}' alt='{e(name)} {label}'></figure>"
        parts.append(f"<h2>{e(name)}</h2><div class=row>{fig(before, '바뀌기 전')}{fig(after, '바뀐 뒤')}</div>")
    return "".join(parts)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True, help="바뀌기 전 git 참조(예: origin/main · PR 의 base SHA)")
    ap.add_argument("--out", default="screen-capture")
    a = ap.parse_args(argv)
    out = Path(a.out)
    (out / "png").mkdir(parents=True, exist_ok=True)
    pages = {"before": build(template_at(a.base), out / "before.html"),
             "after": build((ROOT / TEMPLATE_REL).read_text(encoding="utf-8"), out / "after.html")}
    from playwright.sync_api import sync_playwright   # noqa: PLC0415 — dev 의존성(CI 에만)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            res = {tag: capture(browser, f, out / "png", tag) for tag, f in pages.items()}
        finally:
            browser.close()
    short = a.base[:10]
    (out / "summary.md").write_text(summary_md(res["before"], res["after"], short), encoding="utf-8")
    (out / "compare.html").write_text(compare_html(res["before"], res["after"], short), encoding="utf-8")
    (out / "audit.json").write_text(json.dumps({t: {k: v["audit"] for k, v in r.items()} for t, r in res.items()},
                                               ensure_ascii=False, indent=1), encoding="utf-8")
    for p in pages.values():
        p.unlink()                                   # 표본을 넣은 HTML 은 묶음에 넣지 않는다(크고, 그림이면 충분)
    print((out / "summary.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
