"""결과 HTML 의 조각 — **바뀐 날 · 바뀐 Job 만 다시 계산한다**(12/22 현택 승인).

수집이 끝날 때마다 가진 데이터 전부(반년 98만 행)를 다시 접고 파라미터 Job 을 모두 다시 만들어, 12/22 아침 수집 929초 중 536초가 여기서 갔다.
이제 하루치 행과 Job 하나를 **조각**으로 만들어 이 PC 의 파일 하나(`<캐시>.pieces`)에 남기고, 다음 수집은 바뀐 조각만 새로 만든다.

★ 조각의 열쇠는 **내용의 지문**이다 — '무엇이 바뀌었는지' 를 따로 적어 두고 믿지 않는다. 하루의 행 하나, Job 의 스냅숏 하나라도 다르면 열쇠가 달라져
저절로 새로 만들고, 계산하는 코드가 바뀌어도(열쇠에 코드 지문) 전부 새로 만든다. 그래서 오래된 조각을 잘못 쓰는 길이 없다.

파일이 깨졌거나(줄마다 지문을 다시 잰다) 못 읽으면 그 조각만 버리고 다시 계산하고, 넘긴 일은 `soft_fail` 로 센다. 파일은 언제 지워도 된다(다음 수집이
전부 다시 만든다). 이력(캐시)은 이 파일에 없다.

HTML 에 담는 모양(`#embedded` 의 글 — 줄로 나눈다):
    AOI-PARTS 1
    {"cols", "pooled", "n": 행 수, "parts": [[첫 자리, 개수, 첫 자리, 개수 …] …], "meta"}      ← 매번 새로 쓴다(행 순서표 포함)
    <조각 1: 하루치 행을 접은 JSON 을 gzip+base64>
    <조각 2> …
화면 모델의 동점 처리가 행 순서를 따르므로(9/23 실측) 순서표로 원래 자리에 되돌린다. 읽는 쪽은 template.html 의 `joinParts`, 파이썬은 `read_embedded`.
"""
from __future__ import annotations

import base64
import datetime as dt
import gzip
import hashlib
import json
import os
import time
from typing import Dict, List, Optional, Tuple

from . import nas_guard
from .utils.soft_fail import soft_fail

SUFFIX = ".pieces"                 # 캐시 파일 옆 — `aoi_cache.json.pieces`
FILE_VERSION = 1
MAGIC = "AOI-PARTS 1"              # HTML 안 데이터의 머리 — template.html 의 EMB_PARTS 와 같다
ROWS, JOB = "r", "j"               # 조각 종류: 하루치 행 · 파라미터 Job
KEEP_DAYS = 3                      # 이만큼 쓰지 않은 조각은 버린다(바뀐 날 · Job 의 옛 조각)
SAVE_EARLY_SEC = 10.0              # 새로 계산한 시간이 이만큼 쌓이면 끝까지 기다리지 않고 저장한다(도중에 닫혀도 잃지 않게)
#: 처음 이 기간 동안 수집마다 조각 몇 개를 예전 계산으로도 만들어 대조한다 — 하나라도 다르면 그 판에서는 예전 계산만 쓴다(`off`).
TRIAL_DAYS = 14
TRIAL_JOB_SEC = 12.0
TRIAL_DAY_SEC = 3.0


class Mismatch(RuntimeError):
    """조각으로 만든 결과가 처음부터 만든 결과와 다르다."""


def digest(*parts: bytes) -> str:
    h = hashlib.blake2b(digest_size=16)
    for p in parts:
        h.update(len(p).to_bytes(8, "little"))
        h.update(p)
    return h.hexdigest()


def _sum(text: bytes) -> str:
    return hashlib.blake2b(text, digest_size=8).hexdigest()


def path_of(cfg: dict) -> str:
    p = str(cfg.get("cache_file") or "")
    return p + SUFFIX if p else ""


class Book:
    """조각 모음 — 여는 즉시 파일을 읽고, `save` 가 통째로 다시 쓴다(파일 하나라 남는 찌꺼기가 없다)."""

    def __init__(self, cfg: dict, sig: str = "", today: Optional[dt.date] = None):
        self.path = path_of(cfg)
        self.sig = sig                                     # 조각을 만드는 코드의 지문 — 바뀌면 대조 기간을 새로 시작하고, 꺼 두었으면 다시 켠다
        self.roots = nas_guard.roots_for_cfg(cfg)
        self.today = (today or dt.date.today()).isoformat()
        self.head: Dict[str, object] = {"v": FILE_VERSION, "sig": sig, "since": self.today, "job_at": "", "day_at": "", "off": ""}
        self.items: Dict[Tuple[str, str], str] = {}        # (종류, 열쇠) → 글
        self.used: Dict[Tuple[str, str], str] = {}         # (종류, 열쇠) → 마지막으로 쓴 날
        self.made = {ROWS: 0, JOB: 0}                      # 이번에 새로 만든 수 · 다시 쓴 수(로그용)
        self.kept = {ROWS: 0, JOB: 0}
        self.unsaved_sec = 0.0
        self.changed = False
        self.checked = False                               # 이번 실행에서 대조를 했는가
        self._load()

    def _load(self) -> None:
        if not self.path or not os.path.isfile(self.path):
            return
        try:
            with open(self.path, "rb") as f:
                lines = f.read().split(b"\n")
            head = json.loads(lines[0])
            if not isinstance(head, dict) or head.get("v") != FILE_VERSION:
                return
        except (OSError, ValueError) as e:                 # 못 읽으면 빈 모음으로 — 다시 계산하면 된다
            soft_fail("pieces.load", e)
            return
        if head.get("sig") == self.sig:
            self.head.update(head)
        bad = 0
        for ln in lines[1:]:
            if not ln:
                continue
            f = ln.split(b"\t", 4)
            if len(f) != 5 or _sum(f[4]).encode() != f[3]:
                bad += 1
                continue
            k = (f[0].decode("ascii", "replace"), f[1].decode("ascii", "replace"))
            self.items[k] = f[4].decode("utf-8")
            self.used[k] = f[2].decode("ascii", "replace")
        if bad:
            soft_fail("pieces.broken", None, f"깨진 조각 {bad}개를 버리고 다시 계산")

    # ── 꺼내기 · 넣기
    def get(self, kind: str, key: str) -> Optional[str]:
        text = self.items.get((kind, key))
        if text is not None:
            self.used[(kind, key)] = self.today
            self.kept[kind] += 1
        return text

    def put(self, kind: str, key: str, text: str, sec: float = 0.0) -> str:
        self.items[(kind, key)] = text
        self.used[(kind, key)] = self.today
        self.made[kind] += 1
        self.unsaved_sec += sec
        self.changed = True
        return text

    def drop(self, kind: str, key: str) -> None:
        self.items.pop((kind, key), None)
        self.used.pop((kind, key), None)
        self.changed = True

    # ── 대조 기간
    def in_trial(self) -> bool:
        try:
            since = dt.date.fromisoformat(str(self.head.get("since") or ""))
        except ValueError:
            since = dt.date.fromisoformat(self.today)
            self.head["since"] = self.today
        return (dt.date.fromisoformat(self.today) - since).days < TRIAL_DAYS

    @property
    def off(self) -> str:
        """이 판(코드 지문)에서 조각을 끈 이유 — 안 껐으면 ''."""
        return str(self.head.get("off") or "")

    def turn_off(self, why: str) -> None:
        self.head["off"] = f"{self.today} {why}"[:300]
        self.items.clear()
        self.used.clear()
        self.changed = True
        self.save()

    # ── 저장
    def save(self, last: bool = False) -> bool:
        """바뀐 것이 있으면 파일로. `last`(이 수집의 마지막 저장)면 오래 안 쓴 조각을 버린다. 못 써도 수집은 그대로 간다 — 다음에 다시 계산할 뿐이다."""
        if not self.path or not self.changed:
            return False
        if last:
            limit = (dt.date.fromisoformat(self.today) - dt.timedelta(days=KEEP_DAYS)).isoformat()
            for k in [k for k, d in self.used.items() if d < limit]:
                self.items.pop(k, None)
                self.used.pop(k, None)
        try:
            _write_file(self.path, self.roots, self.head, self.items, self.used)
        except OSError as e:
            soft_fail("pieces.save", e)
            return False
        self.changed = False
        self.unsaved_sec = 0.0
        return True


def _write_file(path: str, roots, head: dict, items: Dict[Tuple[str, str], str], used: Dict[Tuple[str, str], str]) -> None:
    nas_guard.assert_local(path, roots)                    # ★ NAS 아래에는 절대 쓰지 않는다
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"                                    # 늘 같은 이름 — 쓰다 꺼져도 다음 저장이 덮어써 찌꺼기가 쌓이지 않는다(섞여 쓰여도 줄 지문이 거른다)
    try:
        with open(tmp, "wb") as f:
            f.write(json.dumps(head, ensure_ascii=True).encode("ascii"))
            for k, text in items.items():
                b = text.encode("utf-8")
                f.write(f"\n{k[0]}\t{k[1]}\t{used[k]}\t{_sum(b)}\t".encode("ascii"))
                f.write(b)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.isfile(tmp):                            # 자기가 만든 임시 파일만 지운다
            try:
                os.remove(tmp)
            except OSError as e:
                soft_fail("pieces.tmp", e)


class JobMemo:
    """`params.build_meta(job_memo=…)` 에 넘기는 파일 기억 — 열쇠에 계산 코드의 지문을 더한다."""

    def __init__(self, book: Book, code: str):
        self.book, self.code = book, code
        self._t = time.perf_counter()

    def get(self, key: str):
        text = self.book.get(JOB, digest(self.code.encode(), key.encode()))
        self._t = time.perf_counter()                      # 다음 저장까지 걸린 시간 = 그 Job 을 새로 만든 시간
        return None if text is None else json.loads(text)

    def __setitem__(self, key: str, val) -> None:
        self.book.put(JOB, digest(self.code.encode(), key.encode()),
                      json.dumps(val, ensure_ascii=True, separators=(",", ":")), time.perf_counter() - self._t)


# ───────────────────────────────────────────────────────── HTML 안 모양
def runs_of(idx: List[int]) -> List[int]:
    """행 자리 목록 → [첫 자리, 개수, 첫 자리, 개수 …](이어진 자리는 한 번에)."""
    out: List[int] = []
    prev = None
    for i in idx:
        if prev is not None and i == prev + 1:
            out[-1] += 1
        else:
            out += (i, 1)
        prev = i
    return out


def unpack_piece(text: str) -> dict:
    return json.loads(gzip.decompress(base64.b64decode(text)).decode("utf-8"))


def piece_rows(emb: dict) -> List[list]:
    """접힌 하루치 → 행마다 값 목록(열 순서 그대로, 풀 번호를 글로)."""
    pool, pooled = emb["pool"], [c in set(emb["pooled"]) for c in emb["cols"]]
    return [[pool[v] if p else v for v, p in zip(row, pooled)] for row in emb["rows"]]


def read_embedded(text: str) -> dict:
    """`#embedded` 의 글(어느 형식이든: 조각 · gzip 한 덩이 · JSON) → 예전 모양 {"cols", "pooled", "pool", "rows", "meta"}. 도구 · 시험용."""
    text = text.strip()
    if text.startswith("H4sI"):
        return unpack_piece(text)
    if not text.startswith(MAGIC):
        return json.loads(text)
    lines = text.split("\n")
    head = json.loads(lines[1])
    if len(lines) != len(head["parts"]) + 2:
        raise ValueError("조각 수가 머리와 다릅니다")
    rows: List[Optional[list]] = [None] * head["n"]
    for runs, ln in zip(head["parts"], lines[2:]):
        vals, o = piece_rows(unpack_piece(ln)), 0
        for s, n in zip(runs[::2], runs[1::2]):
            if s + n > len(rows) or any(r is not None for r in rows[s:s + n]):
                raise ValueError("조각의 행 순서가 맞지 않습니다")
            rows[s:s + n] = vals[o:o + n]
            o += n
        if o != len(vals):
            raise ValueError("조각의 행 수가 순서표와 다릅니다")
    if any(r is None for r in rows):
        raise ValueError("빠진 행이 있습니다")
    pool: List[str] = []
    index: Dict[str, int] = {}
    pooled = [c in set(head["pooled"]) for c in head["cols"]]
    for r in rows:
        for j, p in enumerate(pooled):
            if p:
                i = index.get(r[j])
                if i is None:
                    i = index[r[j]] = len(pool)
                    pool.append(r[j])
                r[j] = i
    return {"cols": head["cols"], "pooled": head["pooled"], "pool": pool, "rows": rows, "meta": head["meta"]}
