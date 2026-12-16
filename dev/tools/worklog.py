"""작업 기록 조각 파일(`docs/작업기록/*.md`) 모아 보기 · 결정 번호 매기기 — 12/17, 개선점 근본 원인 RC2 ②③.

PR 마다 조각 파일 하나를 새로 만들어 작업 기록을 적는다. 모든 PR 이 `진행상황.md` 맨 위 같은 줄을 고쳐 충돌하던 것을 없앤다.
새 결정은 브랜치에서 번호를 미리 매기지 않고 `D?` 로 적는다(두 브랜치가 같은 번호를 쓰던 것 — D100~D102 다시 매김).
main 에 합친 뒤 다음 세션이 `number` 로 번호를 매겨 `진행상황.md` '확정된 결정' 표 끝에 붙인다.

    python dev/tools/worklog.py list            # 조각 + 진행상황.md 작업 기록을 최신 순으로
    python dev/tools/worklog.py number          # 조각의 D? 에 다음 번호를 매기고 진행상황.md 표에 붙임
    python dev/tools/worklog.py number --dry-run

조각 파일 형식(파일 이름 `YYYY-MM-DD_<짧은 이름>.md`):

    - 2026-12-17 — 무엇을·왜 (한 줄에 하나, 여러 줄 가능)

    ## 결정
    | D? | 주제 (12/17) | 현택: … |

표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parents[2]
DOC = "진행상황.md"
FRAG_DIR = Path("docs") / "작업기록"
FRAG_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}_[^/\\]+\.md$")
ENTRY = re.compile(r"^- (\d{4}-\d{2}-\d{2}) .*— .+")
PENDING_ROW = re.compile(r"^\|\s*D\?\s*\|", re.M)
NUMBERED_ROW = re.compile(r"^\|\s*D(\d{2,3})\s*\|", re.M)
DECISION_HEAD = "## 확정된 결정"


def fragments(root: Path = ROOT) -> List[Path]:
    d = root / FRAG_DIR
    if not d.is_dir():
        return []
    return sorted((p for p in d.glob("*.md") if FRAG_NAME.match(p.name)), key=lambda p: p.name)


def entries(text: str) -> List[str]:
    return [l for l in text.splitlines() if ENTRY.match(l)]


def merged_log(root: Path = ROOT) -> List[str]:
    """조각의 줄 + 진행상황.md 작업 기록을 날짜 최신 순으로(같은 날은 조각 먼저, 파일 이름 역순)."""
    rows: List[Tuple[str, int, str]] = []
    for i, p in enumerate(fragments(root)):
        for line in entries(p.read_text(encoding="utf-8")):
            rows.append((ENTRY.match(line).group(1), 1_000_000 + i, line))
    doc = (root / DOC).read_text(encoding="utf-8")
    body = doc.split("## 작업 기록", 1)[1] if "## 작업 기록" in doc else ""
    old = entries(body)
    for j, line in enumerate(old):
        rows.append((ENTRY.match(line).group(1), len(old) - j, line))
    rows.sort(key=lambda r: (r[0], r[1]), reverse=True)
    return [r[2] for r in rows]


def _decision_table_end(doc: str) -> int:
    """'확정된 결정' 표 마지막 줄 끝(줄바꿈 뒤) 위치."""
    start = doc.index(DECISION_HEAD)
    nxt = doc.find("\n## ", start + len(DECISION_HEAD))
    section = doc[start: nxt if nxt != -1 else len(doc)]
    last = None
    for m in re.finditer(r"^\|.*\|[ \t]*$", section, re.M):
        last = m
    if last is None:
        raise ValueError("'확정된 결정' 표가 없습니다")
    return start + last.end() + 1


def number(root: Path = ROOT, dry_run: bool = False) -> List[str]:
    """조각의 `| D? |` 줄에 다음 번호를 매긴다(조각 파일 이름 순 = 날짜 순). 매긴 줄을 돌려준다."""
    doc_path = root / DOC
    doc = doc_path.read_text(encoding="utf-8")
    taken = [int(n) for n in NUMBERED_ROW.findall(doc)]
    nxt = max(taken, default=0) + 1
    added: List[str] = []
    new_frags = {}
    for p in fragments(root):
        text = p.read_text(encoding="utf-8")
        if not PENDING_ROW.search(text):
            continue
        out = []
        for line in text.splitlines(keepends=True):
            if PENDING_ROW.match(line):
                line = PENDING_ROW.sub(f"| D{nxt} |", line, count=1)
                added.append(line.rstrip("\n"))
                nxt += 1
            out.append(line)
        new_frags[p] = "".join(out)
    if added and not dry_run:
        at = _decision_table_end(doc)
        doc_path.write_text(doc[:at] + "".join(a + "\n" for a in added) + doc[at:], encoding="utf-8")
        for p, text in new_frags.items():
            p.write_text(text, encoding="utf-8")
    return added


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="작업 기록을 최신 순으로")
    n = sub.add_parser("number", help="D? 에 결정 번호 매기기")
    n.add_argument("--dry-run", action="store_true")
    ap.add_argument("--repo", default=str(ROOT))
    a = ap.parse_args(argv)
    root = Path(a.repo)
    if a.cmd == "list":
        for line in merged_log(root):
            print(line)
        return 0
    added = number(root, dry_run=a.dry_run)
    print(("매길 결정: " if a.dry_run else "매긴 결정: ") + str(len(added)))
    for line in added:
        print("  " + line[:120])
    return 0


if __name__ == "__main__":
    sys.exit(main())
