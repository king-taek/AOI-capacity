"""dev/tools/graphify_map.py 가드 — 지도 브랜치를 받아 graphify-out/ 에만 쓰고, HEAD 보다 뒤처진 파일을 정확히 알려 준다.

원격은 tmp 의 로컬 저장소다(네트워크 없음). 저장소 자체에는 아무것도 쓰지 않는다.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "dev" / "tools" / "graphify_map.py"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git 없음")


def _load():
    spec = importlib.util.spec_from_file_location("graphify_map", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _git(cwd: Path, *args: str) -> str:
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t", "PATH": __import__("os").environ["PATH"], "HOME": str(cwd)}
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True,
                          text=True, env=env).stdout.strip()


@pytest.fixture
def repos(tmp_path):
    """origin(main 커밋 하나 + 그 커밋을 가리키는 graphify-out 브랜치)과 그 클론."""
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-q", "-b", "main")
    (origin / "a.py").write_text("x = 1\n", encoding="utf-8")
    _git(origin, "add", "-A")
    _git(origin, "commit", "-q", "-m", "a")
    sha = _git(origin, "rev-parse", "HEAD")
    _git(origin, "checkout", "-q", "--orphan", "graphify-out")
    _git(origin, "rm", "-rq", "--cached", ".")
    (origin / "a.py").unlink()
    (origin / "graph.json").write_text(json.dumps({"built_at_commit": sha, "nodes": []}), encoding="utf-8")
    for name in ("GRAPH_REPORT.md", "graph.html", "GRAPH_TREE.html"):
        (origin / name).write_text(name, encoding="utf-8")
    _git(origin, "add", "-A")
    _git(origin, "commit", "-q", "-m", f"코드 지도 갱신 — main {sha}")
    _git(origin, "checkout", "-q", "main")
    work = tmp_path / "work"
    _git(tmp_path, "clone", "-q", str(origin), str(work))
    return work, sha


def test_fetches_the_map_into_graphify_out_only(repos, capsys):
    work, sha = repos
    before = sorted(p.name for p in work.iterdir())
    assert _load().run(root=work) == 0
    after = sorted(p.name for p in work.iterdir())
    assert set(after) - set(before) == {"graphify-out"}, "graphify-out/ 밖에는 아무것도 쓰지 않는다"
    assert json.loads((work / "graphify-out" / "graph.json").read_text())["built_at_commit"] == sha
    assert "지도가 최신입니다" in capsys.readouterr().out


def test_lists_files_the_map_does_not_cover_yet(repos, capsys):
    work, _ = repos
    mod = _load()
    (work / "b.py").write_text("y = 2\n", encoding="utf-8")
    _git(work, "add", "b.py")
    _git(work, "commit", "-q", "-m", "b")
    (work / "a.py").write_text("x = 3\n", encoding="utf-8")       # 커밋 안 한 변경도 지도 밖이다
    (work / "진행.md").write_text("한글 이름\n", encoding="utf-8")   # 한글 이름은 따옴표 없이 그대로
    assert mod.run(root=work) == 0
    out = capsys.readouterr().out
    listed = out.split("변경 3개", 1)[1].split("다음:", 1)[0].split("\n")
    assert {"  a.py", "  b.py", "  진행.md"} <= set(listed)
    assert not any("graphify-out" in line for line in listed)


def test_offline_without_a_map_fails_clearly(repos, capsys):
    work, _ = repos
    assert _load().run(root=work, offline=True) == 1
    assert "지도가 없습니다" in capsys.readouterr().err


def test_unreachable_remote_falls_back_to_the_existing_map(repos, capsys):
    work, _ = repos
    mod = _load()
    assert mod.run(root=work) == 0
    assert mod.run(root=work, remote="nowhere") == 0
    captured = capsys.readouterr()
    assert "지도를 받지 못했습니다" in captured.err and "지도가 최신입니다" in captured.out
