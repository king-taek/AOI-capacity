"""`진행상황.md` · `CLAUDE.md` 회귀 가드 — 세션이 바뀌어도 이어서 일할 수 있게 하는 파일이라 형식이 계약이다.

이 파일의 값어치는 '읽으면 맞다' 는 데 있다. 그래서 형식뿐 아니라 **코드와 어긋나는지**까지 본다 —
수집 범위 대수, 결정 번호(D01…)의 연속성, 작업 기록의 최신 커밋이 실제로 있는 커밋인지.

S18(9/20): 문서의 **숫자**는 코드에서 기계적으로 뽑은 값과 대조한다 — 수집 범위 대수 · 행 열 수 · ROW_SCHEMA_VERSION · PARSER_VERSION ·
MODEL_VERSION · 원인 규칙 수 · 표기명 수. 이 가드의 범위는 여기 적힌 숫자뿐이다(산문 전체를 정규식으로 검증하지 않는다).
어긋나면 문서를 코드에 맞춘다(코드를 문서에 맞추지 않는다).
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

import template_facts
from aoi_capacity import collect, scope

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "진행상황.md"
TEXT = DOC.read_text(encoding="utf-8") if DOC.exists() else ""
#: 규칙의 요지는 CLAUDE.md, 자세한 설명은 docs/rules/*.md(12/16 나눔) — 숫자 대조는 둘을 합쳐 본다.
RULE_FILES = [ROOT / "CLAUDE.md", *sorted((ROOT / "docs" / "rules").glob("*.md"))]
RULES = "\n".join(f.read_text(encoding="utf-8") for f in RULE_FILES)
SECTIONS = ["한 줄 요약", "지금 상태", "확정된 결정", "실물로 확인한 사실",
            "다음 할 일", "확인 대기", "작업 기록"]


def test_lives_at_the_repo_root_so_a_new_session_finds_it():
    assert DOC.is_file(), "진행상황.md 가 저장소 맨 앞에 없습니다"
    assert "진행상황.md" in (ROOT / "CLAUDE.md").read_text(encoding="utf-8"), \
        "CLAUDE.md 가 진행상황.md 를 가리키지 않으면 새 세션이 읽지 않는다"


@pytest.mark.parametrize("name", SECTIONS)
def test_required_section_exists(name):
    assert re.search(rf"^##+ .*{re.escape(name)}", TEXT, re.M), f"'{name}' 절이 없습니다"


def test_last_updated_line_is_present():
    assert re.search(r"마지막 갱신:\s*\d{4}-\d{2}-\d{2}", TEXT), "'마지막 갱신: YYYY-MM-DD' 줄이 없습니다"


def test_decision_numbers_are_unique_and_unbroken():
    """확정된 결정은 번호로 이야기한다 — 빠지거나 겹치면 '사용자가 뭘 정했더라' 를 못 찾는다."""
    nums = [int(n) for n in re.findall(r"^\|\s*D(\d{2,3})\s*\|", TEXT, re.M)]   # 12/17: 세 자리(D100~)도 — 전엔 D99 까지만 봤다
    assert nums, "확정된 결정 표(D01…)가 없습니다"
    assert nums == sorted(nums) and len(set(nums)) == len(nums), f"결정 번호가 겹치거나 뒤섞였다: {nums}"
    assert nums == list(range(1, len(nums) + 1)), f"결정 번호가 비었다: {nums}"
    assert not re.search(r"^\|\s*D\?\s*\|", TEXT, re.M), "번호 없는 결정(D?)은 조각 파일에만 — worklog.py number 가 매겨 옮긴다"


def test_work_log_entries_follow_the_one_line_format():
    body = TEXT.split("## 작업 기록", 1)[1]
    entries = [l for l in body.splitlines() if l.startswith("- ")]
    assert len(entries) >= 5, "작업 기록이 거의 비었습니다"
    # 커밋 해시 하나 이상(`…`·`·` 로 이은 묶음도 됨), 아직 커밋 전이면 `(작업 중)`
    fmt = re.compile(r"- \d{4}-\d{2}-\d{2} (?:`?\(작업 중\)`? |(?:`[0-9a-f]{7,40}`[ ·…]*)+)— .+")
    for line in entries:
        assert fmt.match(line), f"형식이 다릅니다(- 날짜 `커밋` — 무엇을·왜): {line}"


def test_newest_work_log_entry_points_at_a_real_commit():
    """맨 위 항목은 실제로 있는 커밋이어야 한다 — 손으로 적다 틀리면 이력을 못 따라간다."""
    body = TEXT.split("## 작업 기록", 1)[1]
    first = next(l for l in body.splitlines() if l.startswith("- "))
    m = re.search(r"`([0-9a-f]{7,40})`", first)
    if not m:
        return                                        # `(작업 중)` — 아직 커밋 전이면 볼 것이 없다
    sha = m.group(1)
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-t", sha],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        pytest.skip("git 을 쓸 수 없는 환경")
    if out.returncode != 0:
        pytest.skip("얕은 클론이라 옛 커밋이 없을 수 있다")   # 배포본·zip 에서는 확인하지 않는다
    assert out.stdout.strip() == "commit", f"{sha} 는 커밋이 아닙니다"


def test_scope_size_in_the_doc_matches_the_code():
    """★ 문서가 조용히 낡는 걸 막는다 — 수집 범위 대수는 코드가 정답이다."""
    n = len(scope.DEFAULT_SCOPE)
    assert re.search(rf"\b{n}대\b", TEXT), f"수집 범위가 {n}대인데 문서에 '{n}대' 가 없습니다"


def test_rules_are_not_copied_into_the_status_file():
    """규칙은 CLAUDE.md 한 곳에만 — 베껴 두면 따로 낡는다."""
    assert "## 절대 규칙" not in TEXT


def test_rule_file_stays_a_short_map():
    """CLAUDE.md 는 요지 + 지도만(12/16 — 125KB 로 커져 모든 PR 이 같은 줄을 고쳐 충돌했다). 설명은 docs/rules/ 로."""
    size = len((ROOT / "CLAUDE.md").read_bytes())
    assert size <= 20_000, f"CLAUDE.md 가 {size:,}바이트 — 자세한 설명은 docs/rules/ 주제 파일로 옮긴다"


def test_every_rule_file_in_the_map_exists_and_is_listed():
    """지도에 적힌 docs/rules 파일은 실제로 있고, docs/rules 의 파일은 모두 지도에 있다 — 못 찾는 설명은 없는 것과 같다."""
    rules = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    named = set(re.findall(r"`docs/rules/([^`]+\.md)`", rules))
    have = {f.name for f in (ROOT / "docs" / "rules").glob("*.md")}
    assert named, "CLAUDE.md 지도에 docs/rules 파일이 없습니다"
    assert named <= have, f"지도에만 있고 파일이 없다: {sorted(named - have)}"
    assert have <= named, f"지도에 없는 규칙 파일: {sorted(have - named)}"


def test_pre_commit_hook_is_shipped_and_opt_in():
    hook = ROOT / "dev" / "hooks" / "pre-commit"
    assert hook.is_file(), "dev/hooks/pre-commit 이 없습니다"
    body = hook.read_text(encoding="utf-8")
    assert "진행상황.md" in body and "--no-verify" in body      # 막되, 빠져나갈 길은 알려 준다
    assert "core.hooksPath" in body                            # 켜는 법이 파일 안에 있다


def test_hook_reads_the_korean_file_name_correctly():
    """★ git 은 기본으로 한글 경로를 `\\354\\247…` 로 내놓는다 — 그대로 비교하면 후크가 늘 막는다."""
    body = (ROOT / "dev" / "hooks" / "pre-commit").read_text(encoding="utf-8")
    assert "core.quotepath=false" in body


# ── S18: 문서의 숫자 ↔ 코드 ───────────────────────────────────────────────────
def _numbers(text: str, pattern: str) -> list[int]:
    return [int(x) for x in re.findall(pattern, text)]


FACTS = [
    # (이름, 코드 값, CLAUDE.md 에서 그 숫자를 적는 자리의 정규식 — 그룹 1 이 숫자)
    ("수집 범위 대수", lambda: len(scope.DEFAULT_SCOPE), r"현재 (\d+)대 전부"),
    ("행 열 수(OUT_COLS)", lambda: len(collect.OUT_COLS), r"`collect\.OUT_COLS`, \**(\d+)열"),
    ("ROW_SCHEMA_VERSION", lambda: collect.ROW_SCHEMA_VERSION, r"`ROW_SCHEMA_VERSION` (\d+)"),
    ("PARSER_VERSION", lambda: collect.PARSER_VERSION, r"`PARSER_VERSION` (\d+)"),
    ("MODEL_VERSION", template_facts.model_version, r"MODEL_VERSION (\d+)"),
    ("원인 규칙 수(_CAUSE_RULES)", lambda: len(collect._CAUSE_RULES), r"`collect\._CAUSE_RULES`\((\d+)개"),
    ("표기명 수(JOB_ALIAS)", lambda: len(template_facts.job_alias()), r"표기명 (\d+)개"),
]


@pytest.mark.parametrize("name,code_value,pattern", FACTS, ids=[f[0] for f in FACTS])
def test_numbers_in_claude_md_match_the_code(name, code_value, pattern):
    """CLAUDE.md 가 적는 숫자는 코드가 정답이다. 그 숫자를 아직 적지 않은 항목(PARSER_VERSION)은 적히는 순간부터 검사된다."""
    found = _numbers(RULES, pattern)
    if not found:
        pytest.skip(f"CLAUDE.md · docs/rules 에 '{name}' 숫자가 없다(적지 않은 것은 어긋난 것이 아니다)")
    v = code_value()
    assert all(n == v for n in found), f"CLAUDE.md · docs/rules 의 {name} {found} ≠ 코드 {v} — 문서를 코드에 맞춘다"


def test_progress_doc_numbers_match_the_code():
    """진행상황.md 가 표기명·열 수를 적는다면 같은 숫자여야 한다(적지 않으면 그냥 통과)."""
    for name, v, pattern in (("표기명 수", len(template_facts.job_alias()), r"표기명 (\d+)개"),
                             ("행 열 수", len(collect.OUT_COLS), r"OUT_COLS[^\n]{0,20}?(\d+)열")):
        found = _numbers(TEXT, pattern)
        assert all(n == v for n in found), f"진행상황.md 의 {name} {found} ≠ 코드 {v}"


# ── 12/17: 작업 기록 조각 파일(docs/작업기록/) ─────────────────────────────────
FRAG_DIR = ROOT / "docs" / "작업기록"


def _worklog():
    import importlib.util
    spec = importlib.util.spec_from_file_location("worklog", ROOT / "dev" / "tools" / "worklog.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_work_log_fragments_follow_the_format():
    """조각 파일: 이름은 YYYY-MM-DD_이름.md, 줄은 '- 날짜 — 무엇을·왜'(해시 없이), 결정은 번호 없이 D? 또는 매긴 번호."""
    assert (FRAG_DIR / "README.md").is_file()
    wl = _worklog()
    for p in sorted(FRAG_DIR.glob("*.md")):
        if p.name == "README.md":
            continue
        assert wl.FRAG_NAME.match(p.name), f"조각 파일 이름은 YYYY-MM-DD_이름.md: {p.name}"
        lines = [l for l in p.read_text(encoding="utf-8").splitlines() if l.startswith("- ")]
        assert lines, f"{p.name}: '- 날짜 — 무엇을·왜' 줄이 없습니다"
        for line in lines:
            assert re.match(r"- \d{4}-\d{2}-\d{2} — .+", line), f"{p.name}: 형식이 다릅니다(- 날짜 — 무엇을·왜): {line[:80]}"


def test_worklog_numbers_pending_decisions_after_the_last_one(tmp_path):
    """두 브랜치가 각자 D? 로 적어도 합친 뒤 한 번에 이어지는 번호를 받는다 — 같은 번호를 두 번 쓰던 일이 없어진다."""
    wl = _worklog()
    (tmp_path / "docs" / "작업기록").mkdir(parents=True)
    (tmp_path / "진행상황.md").write_text(
        "# x\n\n## 확정된 결정\n\n| # | 주제 | 결정 |\n|---|---|---|\n| D01 | a | b |\n| D124 | c | d |\n\n## 다음\n\n## 작업 기록\n\n"
        "- 2026-12-16 `abc1234` — 옛 기록\n", encoding="utf-8")
    (tmp_path / "docs" / "작업기록" / "2026-12-17_a.md").write_text("- 2026-12-17 — A\n\n## 결정\n| D? | 가 | 현택 |\n", encoding="utf-8")
    (tmp_path / "docs" / "작업기록" / "2026-12-18_b.md").write_text("- 2026-12-18 — B\n\n## 결정\n| D? | 나 | 현택 |\n| D? | 다 | 현택 |\n", encoding="utf-8")
    assert len(wl.number(tmp_path, dry_run=True)) == 3
    assert "D?" in (tmp_path / "docs" / "작업기록" / "2026-12-17_a.md").read_text(encoding="utf-8")   # dry-run 은 쓰지 않는다
    added = wl.number(tmp_path)
    assert [a.split("|")[1].strip() for a in added] == ["D125", "D126", "D127"]
    doc = (tmp_path / "진행상황.md").read_text(encoding="utf-8")
    assert "| D124 | c | d |\n| D125 | 가 | 현택 |\n| D126 | 나 | 현택 |\n| D127 | 다 | 현택 |\n\n## 다음" in doc
    assert "| D125 |" in (tmp_path / "docs" / "작업기록" / "2026-12-17_a.md").read_text(encoding="utf-8")
    assert wl.number(tmp_path) == []                                   # 두 번 돌려도 그대로
    log = wl.merged_log(tmp_path)
    assert [l[:12] for l in log] == ["- 2026-12-18", "- 2026-12-17", "- 2026-12-16"]
