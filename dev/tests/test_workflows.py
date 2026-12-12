"""`.github/workflows/*.yml` 계약 가드 — yaml 이 없는 환경에서도 도는 글자 검사와, yaml 이 있을 때의 구조 검사.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
TESTS_WORKFLOW = WORKFLOWS / "tests.yml"


# ── 워크플로 계약(글자 검사 — yaml 이 없는 환경에서도 돈다) ─────────────────────────

def _workflow_files() -> list[Path]:
    files = sorted(WORKFLOWS.glob("*.yml")) + sorted(WORKFLOWS.glob("*.yaml"))
    assert TESTS_WORKFLOW in files
    return files


def _top_level_permissions(text: str) -> list[str]:
    """열 0 의 `permissions:` 블록 안 줄들(들여쓴 자식만). 없으면 []."""
    lines = text.splitlines()
    out = []
    for i, line in enumerate(lines):
        if line.rstrip() == "permissions:":
            for nxt in lines[i + 1:]:
                if nxt.strip() and not nxt.startswith(" "):
                    break
                if nxt.strip():
                    out.append(nxt.strip())
    return out


def test_no_workflow_pushes_textually():
    """yaml 없이도 도는 계약: 어떤 워크플로도 푸시하지 않는다 — 업데이터가 main SHA 로 배포하므로 봇 커밋은 헛 업데이트가 된다."""
    for wf in _workflow_files():
        text = wf.read_text(encoding="utf-8")
        assert "HEAD:main" not in text and "push origin main" not in text, wf.name
        assert "git push" not in text, f"{wf.name}: 푸시하는 워크플로를 두지 않는다"


def test_tests_workflow_contract_textually():
    """S02: 업데이터가 나중에 이 이름의 성공 실행을 요구한다 — 이름은 정확히 `tests`, 읽기 권한만, main 푸시·PR 에서 전체 스위트."""
    text = TESTS_WORKFLOW.read_text(encoding="utf-8")
    assert re.search(r"^name: tests\s*$", text, re.M), "워크플로 이름은 정확히 tests"
    assert _top_level_permissions(text) == ["contents: read"]
    assert "contents: write" not in text
    assert "pull_request:" in text and re.search(r"branches:\s*\[main\]", text)
    assert "cancel-in-progress: true" in text
    assert "-r requirements.txt -r dev/requirements-dev.txt" in text
    assert "import yaml, PyQt6" in text and "node --version" in text, "사전 점검: 필수 의존성이 없으면 실패"
    assert re.search(r"python -m pytest -q (-n auto --dist loadfile )?--durations=15", text), "전체 스위트(slow 포함) — pytest.ini 의 -q 그대로(병렬은 파일 단위)"
    assert 'QT_QPA_PLATFORM: offscreen' in text
    assert "playwright install-deps chromium" in text and "playwright install chromium" in text and "-m browser" in text
    assert re.search(r'-eq 5', text), "browser 테스트가 아직 없으면 exit 5 를 통과로 처리"
    assert "-m \"not slow\"" not in text and "-m 'not slow'" not in text and "not slow" not in text
    # S14: PR 에서 코드 변경에 진행상황.md 동반 검사 — merge-base 를 구하려면 전체 이력, 규칙은 도구 한 곳
    assert "dev/tools/progress_doc_check.py" in text and "fetch-depth: 0" in text
    assert "github.event.pull_request.base.sha" in text and "github.event.pull_request.head.sha" in text


def test_browser_marker_is_registered():
    ini = (ROOT / "pytest.ini").read_text(encoding="utf-8")
    assert re.search(r"^\s+browser:", ini, re.M)


def test_dev_requirements_declare_yaml_and_playwright_but_runtime_does_not():
    """S10: 워크플로 가드가 조용히 skip 되지 않게 dev 의존성에 선언 — 운영 requirements 에는 섞지 않는다."""
    dev = (ROOT / "dev" / "requirements-dev.txt").read_text(encoding="utf-8").lower()
    run = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    assert re.search(r"^pyyaml", dev, re.M) and re.search(r"^playwright", dev, re.M)
    assert "yaml" not in run and "playwright" not in run


# ── 워크플로 계약(구조 검사 — yaml 이 있을 때; CI 는 사전 점검으로 yaml 을 보장한다) ─────

def _yaml_doc(path: Path) -> dict:
    yaml = pytest.importorskip("yaml")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _on(doc: dict) -> dict:
    return doc.get("on") or doc.get(True)          # PyYAML 은 'on' 을 True 로 읽는다


def test_tests_workflow_structure():
    doc = _yaml_doc(TESTS_WORKFLOW)
    assert doc["name"] == "tests"
    on = _on(doc)
    assert on["push"]["branches"] == ["main"] and "pull_request" in on
    assert doc["permissions"] == {"contents": "read"}
    assert doc["concurrency"]["cancel-in-progress"] is True
    jobs = doc["jobs"]
    assert set(jobs) == {"core", "browser", "progress-doc"}
    pd = jobs["progress-doc"]
    assert pd["if"] == "github.event_name == 'pull_request'" and "permissions" not in pd
    assert any(s.get("with", {}).get("fetch-depth") == 0 for s in pd["steps"] if str(s.get("uses", "")).startswith("actions/checkout@"))
    assert any("progress_doc_check.py" in str(s.get("run", "")) for s in pd["steps"])
    for name in ("core", "browser"):
        assert jobs[name]["runs-on"] == "ubuntu-latest"
        uses = [s.get("uses", "") for s in jobs[name]["steps"]]
        assert any(u.startswith("actions/checkout@") for u in uses)
        assert any(u.startswith("actions/setup-python@") for u in uses)
    core_uses = [s.get("uses", "") for s in jobs["core"]["steps"]]
    assert any(u.startswith("actions/setup-node@") for u in core_uses)
    py = [s for s in jobs["core"]["steps"] if str(s.get("uses", "")).startswith("actions/setup-python@")][0]
    assert str(py["with"]["python-version"]) == "3.11"
    node = [s for s in jobs["core"]["steps"] if str(s.get("uses", "")).startswith("actions/setup-node@")][0]
    assert str(node["with"]["node-version"]) == "22"
