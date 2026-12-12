"""코드를 고치기 전에 graphify 코드 지도를 작업 폴더에 가져오고, 지도가 HEAD 보다 뒤처진 파일을 알려 준다.

    python dev/tools/graphify_map.py            # graphify-out 브랜치에서 지도를 받아 graphify-out/ 에 풀기
    python dev/tools/graphify_map.py --offline  # 받지 않고 이미 있는 지도만 점검
    python dev/tools/graphify_map.py --build    # 받지 않고 이 체크아웃으로 다시 만들기(graphify_build.py)

지도는 main 푸시마다 Actions 가 `graphify-out` 브랜치에 올린다(.github/workflows/graphify.yml).
main 에는 지도를 커밋하지 않으므로(.gitignore) 새 체크아웃에는 graphify-out/ 이 없다 — 그래서 이 도구가 필요하다.

- 표준 라이브러리 + git 만 쓴다. 쓰는 것은 `<root>/graphify-out/` 안뿐. NAS 와 무관.
- 질의(`graphify affected/callers/def/query`)에는 dev 전용 `graphifyy` 패키지가 필요하다(런타임 requirements 에 넣지 않는다).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BRANCH = "graphify-out"
FILES = ("graph.json", "GRAPH_REPORT.md", "graph.html", "GRAPH_TREE.html")


def _git(root: Path, *args: str, binary: bool = False):
    out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=120)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.decode("utf-8", "replace").strip() or f"git {args[0]} 실패")
    return out.stdout if binary else out.stdout.decode("utf-8", "replace").strip()


def fetch_map(root: Path, remote: str = "origin") -> Path:
    """`graphify-out` 브랜치(커밋 하나)를 얕게 받아 그 파일들을 `<root>/graphify-out/` 에 쓴다."""
    ref = f"refs/remotes/{remote}/{BRANCH}"
    _git(root, "fetch", "--depth", "1", remote, f"+{BRANCH}:{ref}")
    out = root / "graphify-out"
    out.mkdir(exist_ok=True)
    for name in FILES:
        (out / name).write_bytes(_git(root, "show", f"{ref}:{name}", binary=True))
    return out


def map_commit(root: Path) -> str | None:
    graph = root / "graphify-out" / "graph.json"
    if not graph.is_file():
        return None
    return json.loads(graph.read_text(encoding="utf-8")).get("built_at_commit") or None


def stale_files(root: Path, sha: str) -> list[str] | None:
    """지도 기준 커밋 → HEAD 사이에 바뀐 파일 + 커밋 안 한 변경. 기준 커밋이 없으면(얕은 클론) None."""
    try:
        committed = _git(root, "diff", "-z", "--name-only", sha, "HEAD", binary=True).decode("utf-8").split("\0")
    except RuntimeError:
        return None
    # -z: 한글 이름을 따옴표·8진수로 바꾸지 않고, 맨 앞 공백(' M')도 지키지 않게 strip 하지 않는다
    status = _git(root, "status", "-z", "--porcelain", "--no-renames", binary=True).decode("utf-8").split("\0")
    dirty = [e[3:] for e in status if len(e) > 3 and not e[3:].startswith("graphify-out")]
    return sorted({n for n in committed if n} | set(dirty))


def _write_python_hint(root: Path) -> None:
    """스킬의 대체 경로(`$(cat graphify-out/.graphify_python)`)가 쓸 파이썬 — 이 인터프리터에 graphify 가 있을 때만."""
    if importlib.util.find_spec("graphify") is not None:
        (root / "graphify-out" / ".graphify_python").write_text(sys.executable, encoding="utf-8")


def run(root: Path = ROOT, offline: bool = False, build: bool = False, remote: str = "origin") -> int:
    if build:
        spec = importlib.util.spec_from_file_location("graphify_build", root / "dev" / "tools" / "graphify_build.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        rc = mod.build(root=root, no_viz=True)
        if rc:
            return rc
    elif not offline:
        try:
            fetch_map(root, remote)
        except RuntimeError as e:
            print(f"지도를 받지 못했습니다({e}) — 있는 지도로 점검합니다.", file=sys.stderr)
    sha = map_commit(root)
    if sha is None:
        print("지도가 없습니다: 네트워크가 되면 다시 실행하거나 --build 로 만드세요.", file=sys.stderr)
        return 1
    _write_python_hint(root)
    head = _git(root, "rev-parse", "HEAD")
    stale = [] if build else stale_files(root, sha)
    print(f"지도: {'이 작업 폴더(커밋 안 한 변경 포함)' if build else 'main ' + sha[:7]} 기준 · HEAD {head[:7]}")
    if stale == []:
        print("지도가 최신입니다.")
    elif stale is None:
        print("지도 기준 커밋이 이 클론에 없어 차이를 못 셉니다(얕은 클론) — 의심되면 --build.")
    else:
        print(f"지도에 아직 없는 변경 {len(stale)}개 — 이 파일들은 직접 읽거나 --build(10초 남짓):")
        for name in stale:
            print(f"  {name}")
    if shutil.which("graphify") is None:
        print("질의 명령이 없습니다: pip install graphifyy  (개발 PC 에만 — requirements 에 넣지 않는다)")
    print('다음: graphify affected "함수()" · graphify callers 함수 · graphify tests 함수 · graphify query "단어 몇 개"')
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--offline", action="store_true", help="받지 않고 있는 지도만 점검")
    g.add_argument("--build", action="store_true", help="이 체크아웃으로 지도를 다시 만든다(graphifyy 필요)")
    args = ap.parse_args(argv)
    return run(offline=args.offline, build=args.build)


if __name__ == "__main__":
    sys.exit(main())
