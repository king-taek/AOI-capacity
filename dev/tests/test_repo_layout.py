"""저장소 맨 위에 시험처럼 보이는 도구를 두지 않는다(12/16, 개선점 K5 · RC4 ①).

현장 NAS 측정 도구는 예전에 맨 위 `test.py` 였다 — 이름만 보면 시험 같아서 `scripts/field_measure.py` 로 옮겼다.
시험은 `dev/tests/` 에만, 도구는 `scripts/` 에 둔다.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_no_test_named_tool_at_repo_root():
    stray = sorted(p.name for p in ROOT.glob("*.py") if p.name.startswith("test") or p.name.endswith("_test.py"))
    assert stray == [], f"맨 위에 시험처럼 보이는 파일: {stray} — 시험은 dev/tests/, 도구는 scripts/ 로"


def test_field_measure_tool_still_finds_the_app():
    src = (ROOT / "scripts" / "field_measure.py").read_text(encoding="utf-8")
    # _find_app 이 자기 폴더의 부모(저장소 맨 위)를 찾아본다 — scripts/ 로 옮겨도 그대로 돈다.
    assert "os.path.dirname(here)" in src and "aoi_capacity" in src
