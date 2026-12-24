"""한 번에 담기(12/25 현택 확정) — 채팅에 자주 올리는 자료를 버튼 하나로 zip 하나에.

자료를 부탁할 때마다 다른 도구를 돌리던 것을 없앤다. 고르지 않고 늘 모두 담는다:
  1_설정    기간 안에 쓴 Job 의 장비 설정과 그동안 바뀐 기록(캐시 `params`)
  2_결과    기간 안 결과 행 전부(달마다 CSV, 수집기가 쓰는 것과 같은 열)
  3_로그    app.log 여러 판 · 장비 상태 · 실패 목록(`failures`) · 장비 목록 · 수집기 설정
  4_장비별  장비마다 가장 최근 Wafer 폴더 하나 — 글 파일은 내용까지, 사진 · 측정 파일은 이름과 크기만
  5_LOT     적은 LOT(앞글자)의 Wafer 폴더 전부 — 내용이 같은 파일은 한 번만
못 담은 것은 까닭과 함께 `요약.txt` 에 적고 나머지는 계속 담는다. 멈춰도 거기까지 담은 온전한 zip 을 남긴다.

★ NAS 는 읽기만 하고, 범위 게이트(`devices.resolve_devices`)를 지난 장비의 **정확한 Wafer 폴더와 그 바로 아래 한 단계**만 나열한다(규칙 2 · 4).
쓰기는 `_Zip` 한 곳(로컬 폴더, 시작 전에 `nas_guard.assert_local`). 비밀번호 파일(kla_drives.txt · Token.txt)은 담지 않는다.
zip 안 글(요약 · 표 머리)은 이 모듈에 둔다(파일 내용 — `failures.py` 와 같은 취급). 화면 문구는 `i18n/ko.py`."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import logging
import os
import re
import time
import zipfile
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from . import collect, devices, failures, i18n, nas_guard, params, scope
from .utils import config as config_mod
from .utils import paths
from .utils.soft_fail import soft_fail

K = i18n.KO
_LOG = logging.getLogger("aoi.pack")

DEFAULT_DAYS, MIN_DAYS, MAX_DAYS = 30, 1, 365
#: 이만큼 차면 다음 파일로 넘어간다. 한 조각이 압축 뒤 5MB 를 넘지 않게 나누므로(아래 상한들) 파일 하나가 채팅 한도 25MB 를 넘지 않는다.
PART_BYTES = 18 * 1024 * 1024
MAX_FILE_BYTES = 2 * 1024 * 1024      # Wafer 폴더의 글 파일 하나에서 담는 앞부분
MAX_FILES = 300                       # Wafer 폴더 하나에서 여는 글 파일 수
MAX_LOT_WAFERS = 500
CSV_ROWS = 100_000                    # 표 한 조각의 줄 수
TEXT_CHARS = 12_000_000               # 설정 내용 한 조각의 글자 수
TRIES = 3                             # 장비마다 최근 Report 몇 개까지 폴더를 찾아보나
TEXT_EXT = (".ini", ".txt", ".log", ".org", ".json", ".csv", ".xml")

_BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_FILE_HEAD = ["크기", "수정 시각", "담은 곳", "비고"]


def clamp_days(v) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return DEFAULT_DAYS
    return max(MIN_DAYS, min(MAX_DAYS, n))


def split_lots(text: str) -> List[str]:
    """적은 LOT 이름들(쉼표 · 세미콜론 · 줄바꿈) → 대문자, 겹치는 것은 한 번."""
    return list(dict.fromkeys(t.strip().upper() for t in re.split(r"[,;\n]", str(text or "")) if t.strip()))


def _cutoff(days: int, now: dt.datetime) -> str:
    return (now - dt.timedelta(days=days)).date().isoformat()


# ── 화면의 'Wafer n장 포함' ─────────────────────────────────────────────────
def lot_index(cfg: dict) -> Dict[str, Dict[str, int]]:
    """{LOT: {날짜: Wafer 폴더 수}} — 창이 이미 읽어 둔 캐시 요약에서(파일을 또 읽지 않는다). 범위 안 장비만."""
    out: Dict[str, Dict[str, int]] = {}
    for name, lots in collect._cache_summary(str(cfg.get("cache_file") or "")).get("lots", {}).items():
        if not scope.is_allowed(cfg, name):
            continue
        for lot, by_day in lots.items():
            mine = out.setdefault(lot, {})
            for day, n in by_day.items():
                mine[day] = mine.get(day, 0) + n
    return out


def count_lots(index: Dict[str, Dict[str, int]], names: List[str], days: int, now: Optional[dt.datetime] = None) -> Tuple[int, List[str]]:
    """적은 이름으로 시작하는 LOT 의 기간 안 Wafer 수와, 하나도 없는 이름."""
    lo = _cutoff(clamp_days(days), now or dt.datetime.now())
    hit = {lot: sum(n for day, n in by_day.items() if day >= lo) for lot, by_day in index.items() if lot.startswith(tuple(names))} if names else {}
    return sum(hit.values()), [t for t in names if not any(n for lot, n in hit.items() if lot.startswith(t))]


def eta_minutes(wafers: int) -> int:
    """걸릴 시간(분) — 기본 3분에 LOT Wafer 25장마다 1분."""
    return 3 + -(-min(wafers, MAX_LOT_WAFERS) // 25)


# ── 쓰기(이 모듈의 유일한 쓰기) ─────────────────────────────────────────────
class _Zip:
    """로컬 폴더에 `….zip.part` 로 쓰고 다 끝나면 이름을 바꾼다. `PART_BYTES` 를 넘으면 다음 조각부터 새 파일에(첫 파일은 요약을 넣으려고 끝까지 연다)."""

    def __init__(self, cfg: dict, out_dir: str, base: str) -> None:
        nas_guard.assert_local(out_dir, nas_guard.roots_for_cfg(cfg))
        os.makedirs(out_dir, exist_ok=True)
        taken = os.listdir(out_dir)
        self.stem = next(s for s in (base, *(f"{base}-{i}" for i in range(2, 10_000)))
                         if not any(re.fullmatch(re.escape(s) + r"(_\d+)?\.zip(\.part)?", n) for n in taken))     # 앞서 만든 파일을 덮어쓰지 않는다
        self.dir, self.failed = out_dir, False
        self.names: set = set()
        self.parts: List[Tuple[str, zipfile.ZipFile]] = []
        self._next_part()

    def _next_part(self) -> None:
        tmp = os.path.join(self.dir, f"{self.stem}_{len(self.parts) + 1}.zip.part")
        self.parts.append((tmp, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED)))
        self.size = 0

    def add(self, name: str, data, part: int = -1) -> str:
        """조각 하나 → zip 안 이름(대소문자만 다른 같은 이름이면 `~2`). 글이면 UTF-8, 표(.csv · .tsv)는 엑셀이 알아보게 BOM."""
        if isinstance(data, str):
            data = data.encode("utf-8-sig" if name.endswith((".csv", ".tsv")) else "utf-8")
        stem, ext = os.path.splitext(name)
        name = next(n for n in (name, *(f"{stem}~{i}{ext}" for i in range(2, 100_000))) if n.lower() not in self.names)
        self.names.add(name.lower())
        try:
            if part < 0 and self.size >= PART_BYTES:
                if len(self.parts) > 1:
                    self.parts[-1][1].close()
                self._next_part()
            z = self.parts[part][1]
            z.writestr(name, data)
            self.size += z.getinfo(name).compress_size + 200
        except OSError:
            self.failed = True                          # 저장 폴더 문제(디스크 가득 · 권한)는 한 단계의 실패로 넘기지 않는다
            raise
        return name

    def table(self, name: str, head: List[str], rows: Iterable[list]) -> None:
        """표 — `CSV_ROWS` 줄마다 `_2` · `_3` 으로."""
        rows, (stem, ext) = list(rows), os.path.splitext(name)
        for i in range(0, max(1, len(rows)), CSV_ROWS):
            self.add(name if not i else f"{stem}_{i // CSV_ROWS + 1}{ext}", failures._tsv([head, *rows[i:i + CSV_ROWS]]))

    def close(self) -> List[str]:
        out = []
        for _tmp, z in self.parts:
            z.close()
        for i, (tmp, _z) in enumerate(self.parts, 1):
            dst = os.path.join(self.dir, f"{self.stem}{f'_{i}' if len(self.parts) > 1 else ''}.zip")
            for n in range(1, collect.REPLACE_TRIES + 1):
                try:
                    os.replace(tmp, dst)
                    break
                except PermissionError:                 # 백신이 막 만든 파일을 잡고 있을 때(Windows) — 놓을 때까지 몇 번 기다린다
                    if n == collect.REPLACE_TRIES:
                        raise
                    time.sleep(collect.REPLACE_WAIT_SEC)
            out.append(dst)
        return out

    def abort(self) -> None:
        for tmp, z in self.parts:
            try:
                z.close()
            except OSError as e:
                soft_fail("pack.abort_close", e)
            try:
                if os.path.isfile(tmp):
                    os.remove(tmp)
            except OSError as e:
                soft_fail("pack.abort_remove", e)


# ── 실행 하나 ───────────────────────────────────────────────────────────────
@dataclass
class _Wafer:
    dev: str
    lot: str
    wafer: str
    job: str
    setup: str
    t: dt.datetime
    report: str
    path: str
    only: str = ""                     # KLA 결과 파일 이름(확장자가 글 파일 목록에 없다)


class _Pack:
    """한 번 누른 일 — 단계들이 같이 쓰는 것."""

    def __init__(self, cfg, days, lots, now, log, progress, should_stop, zf, labels) -> None:
        self.cfg, self.days, self.lots, self.now, self.log = cfg, days, lots, now, log
        self.stop, self.zip, self.labels = should_stop, zf, labels
        self._progress, self._done, self.step = progress, 0, 0
        self.cutoff = _cutoff(days, now)
        self.cache: dict = {}
        self.probe: dict = {"ok": [], "missed": {}, "paths": {}}
        self.notes: List[str] = []                     # 요약의 '담은 것' · '못 담은 것' 줄
        self.trouble: List[str] = []
        self.wafers, self.lots_missing, self.no_wafer = 0, [], []

    def show(self, done: int = 0, total: int = 1, detail: str = "") -> None:
        """진행 막대는 단계마다 같은 폭."""
        if self._progress:
            self._done = max(self._done, (self.step - 1) * 100 + (100 * done // total if total else 0))
            fmt = K.PACK_STEP_DETAIL_FMT if detail else K.PACK_STEP_FMT
            self._progress(self._done, len(self.labels) * 100, fmt.format(i=self.step, n=len(self.labels), label=self.labels[self.step - 1], detail=detail))

    def tell(self, done: int = 0, total: int = 1, detail: str = "") -> None:
        self.show(done, total, detail)
        collect._check(self.stop)

    def allowed(self, name: str) -> bool:
        return scope.is_allowed(self.cfg, name)


# ── 1_설정 ──────────────────────────────────────────────────────────────────
def ini_text(norm: str) -> str:
    """캐시의 정규화 글(`섹션␟알고리즘␟키␟값␟주석`) → 장비 파일과 같은 INI 모양."""
    out, sec, alg = [], None, ""
    for line in norm.split("\n"):
        s, a, k, v, n = (line.split(params.SEP) + [""] * 5)[:5]
        if s != sec:
            out.append(f"[{s}]")
            sec, alg = s, ""
        if a != alg:
            out.append(f"Alg={a}")
            alg = a
        out.append(f"{k}={v}" + (f" ; {n}" if n else ""))
    return "\n".join(out)


def _settings(pk: _Pack) -> str:
    """기간 안에 쓴 Job 의 스냅숏 **전부**(기간 밖 기록까지 — 언제 바뀌었는지 보려고). 내용은 (파일, 글)마다 한 번, 스캔에는 번호만."""
    store = pk.cache.get("params") or {}
    blobs, reports = store.get("blobs") or {}, pk.cache.get("reports") or {}
    snaps = [(params.job_key(s.get("job", "")), str(s.get("dev", "")), str(s.get("t", "")), key, s)
             for key, s in (store.get("snaps") or {}).items() if pk.allowed(str(s.get("dev", "")))]
    used = {jk for jk, _d, t, _k, _s in snaps if t[:10] >= pk.cutoff}
    snaps = sorted((x for x in snaps if x[0] in used), key=lambda x: x[:4])
    number: Dict[Tuple[str, str], int] = {}
    bundles: Dict[tuple, int] = {}
    texts: Dict[str, List[str]] = {}
    scans = []
    for _jk, dev, t, key, s in snaps:
        ids = []
        for rel, h in sorted((s.get("f") or {}).items()):
            n = number.get((rel, h))
            if n is None:
                n = number[rel, h] = len(number) + 1
                texts.setdefault(rel.split("/")[0], []).append(f"### {n}\t{rel}\n{ini_text(blobs.get(h, ''))}\n")
            ids.append(n)
        rows = (reports.get(key) or {}).get("rows") or [{}]
        lot = str(rows[0].get("lot") or "") or params.lot_of_report(s.get("report", ""), s.get("job", ""), s.get("setup", ""))
        scans.append([t.replace("T", " "), dev, s.get("job", ""), s.get("setup", ""), lot, s.get("report", ""),
                      ", ".join(s.get("rn") or ()), bundles.setdefault(tuple(ids), len(bundles) + 1)])
    pk.tell(1, 3)
    pk.zip.table("1_설정/스캔목록.tsv", ["시각", "장비", "Job", "Setup", "LOT", "Report", "레시피", "설정묶음"], scans)
    pk.zip.table("1_설정/설정묶음.tsv", ["설정묶음", "내용번호"], [[n, " ".join(map(str, ids))] for ids, n in bundles.items()])
    for i, (top, blocks) in enumerate(sorted(texts.items())):
        pk.tell(len(texts) + i, 3 * len(texts))
        buf, size, nth = [], 0, 1
        for b in blocks:
            if buf and size + len(b) > TEXT_CHARS:
                pk.zip.add(f"1_설정/내용/{_safe(top)}{f'_{nth}' if nth > 1 else ''}.txt", "".join(buf))
                buf, size, nth = [], 0, nth + 1
            buf.append(b)
            size += len(b)
        pk.zip.add(f"1_설정/내용/{_safe(top)}{f'_{nth}' if nth > 1 else ''}.txt", "".join(buf))
    return f"Job {len(used)}가지 · 스캔 {len(scans):,}번 · 서로 다른 설정 파일 {len(number):,}개"


# ── 2_결과 ──────────────────────────────────────────────────────────────────
def _results(pk: _Pack) -> str:
    rows, _hidden = collect._rows_from_cache(pk.cache, collect._DeviceIndex([]), pk.cfg)
    memo: Dict[str, str] = {}
    months: Dict[str, List[dict]] = {}
    for r in rows:
        day = collect._row_day(r, memo)
        if not day or day >= pk.cutoff:
            months.setdefault(day[:7] or "날짜모름", []).append(r)
    total, done = sum(map(len, months.values())), 0
    for month, mine in sorted(months.items()):
        for i in range(0, len(mine), CSV_ROWS):
            pk.tell(done, total)
            chunk = mine[i:i + CSV_ROWS]
            buf = io.StringIO()
            w = csv.DictWriter(buf, fieldnames=collect.OUT_COLS, extrasaction="ignore")
            w.writeheader()
            w.writerows(collect.render_issue_rows(chunk))
            pk.zip.add(f"2_결과/{month}{f'_{i // CSV_ROWS + 1}' if i else ''}.csv", buf.getvalue())
            done += len(chunk)
    return f"{total:,}줄"


# ── Wafer 폴더 읽기(스레드, 읽기만) ─────────────────────────────────────────
def _safe(name: str) -> str:
    return _BAD_NAME.sub("_", str(name)).strip(" .") or "x"


def _read_wafer(w: _Wafer) -> list:
    """정확한 Wafer 폴더와 바로 아래 한 단계를 나열하고 글 파일만 연다 → [(상대 이름, 크기, 수정 시각, 내용 | None, 비고)]."""
    found, subs = [], []

    def listing(path: str, prefix: str) -> None:
        with nas_guard.scandir(path) as it:
            for e in sorted(it, key=lambda e: e.name):
                if e.is_dir():
                    if not prefix:
                        subs.append(e)
                    continue
                st = e.stat()
                found.append((prefix + e.name, e.path, st.st_size, f"{dt.datetime.fromtimestamp(st.st_mtime):%Y-%m-%d %H:%M:%S}"))

    listing(w.path, "")
    for e in subs:
        try:
            listing(e.path, e.name + "/")
        except OSError as ex:
            found.append((e.name + "/", "", "", f"못 엶: {type(ex).__name__}: {ex}"))
    out, opened = [], 0
    for rel, path, size, when in found:
        data, note = None, ""
        if not path:
            when, note = "", when
        elif rel == w.only or rel.lower().endswith(TEXT_EXT):
            opened += 1
            if opened > MAX_FILES:
                note = f"글 파일은 {MAX_FILES}개까지만 담음"
            else:
                try:
                    data = nas_guard.read_head(path, MAX_FILE_BYTES)
                    if len(data) > MAX_FILE_BYTES:
                        data, note = data[:MAX_FILE_BYTES], f"앞 {MAX_FILE_BYTES:,}바이트만 담음"
                except OSError as ex:
                    note = f"못 읽음: {type(ex).__name__}: {ex}"
        out.append((rel, size, when, data, note))
    return out


def _exact(entry: dict) -> List[dict]:
    """폴더를 찾은 행 — 밀려난 옛 판 · 합성 행은 뺀다."""
    return [] if entry.get("superseded_by") else [r for r in entry.get("rows") or () if r.get("ini_match") == "EXACT" and not r.get("kind")]


def _when(r: dict) -> dt.datetime:
    return collect.parse_dt(r.get("wafer_start_time") or r.get("batch_start")) or dt.datetime.min


def _camtek_wafer(d: dict, r: dict, cfg: dict) -> Optional[_Wafer]:
    root = os.path.join(str(d["path"]), str(d.get("scan_dir") or cfg["scan_dir"]))
    path = collect._rdl_wafer_dir(r, root, collect._backup_roots(d, root))
    return _Wafer(str(d["name"]), str(r.get("lot") or ""), str(r.get("wafer_id") or ""), str(r.get("job") or ""), str(r.get("setup") or ""),
                  _when(r), str(r.get("report") or ""), path) if path else None


def _kla_wafers(d: dict, cache: dict) -> List[_Wafer]:
    out = []
    for lot, ws in (((cache.get("kla") or {}).get(str(d["key"])) or {}).get("lots") or {}).items():
        for wafer, rec in ws.items():
            if rec.get("t") and rec.get("file"):
                out.append(_Wafer(str(d["name"]), str(rec.get("lot") or lot), wafer, str(rec.get("setup") or ""), str(rec.get("step") or ""),
                                  dt.datetime.fromisoformat(rec["t"]), "", os.path.join(str(d["path"]), str(rec.get("dd") or wafer[:10]), lot, wafer), str(rec["file"])))
    return out


# ── 4_장비별 ────────────────────────────────────────────────────────────────
def _latest(pk: _Pack) -> Dict[str, List[_Wafer]]:
    """장비마다 최근 Report 몇 개의 첫 Wafer(새것부터) — 첫 폴더가 장비에서 지워졌으면 다음 것을 본다."""
    by_key = {str(d["key"]): d for d in pk.probe["ok"]}
    got: Dict[str, List[Tuple[dt.datetime, dict]]] = {}
    for key, e in (pk.cache.get("reports") or {}).items():
        dk = key.split("|", 1)[0]
        rows = _exact(e) if dk in by_key else ()
        if rows:
            got.setdefault(dk, []).append((_when(rows[0]), rows[0]))
    out = {}
    for key, d in by_key.items():
        if d.get("kind") == "kla":
            out[key] = sorted(_kla_wafers(d, pk.cache), key=lambda w: w.t, reverse=True)[:TRIES]
        else:
            best = sorted(got.get(key, ()), key=lambda x: x[0], reverse=True)[:TRIES]
            out[key] = [w for w in (_camtek_wafer(d, r, pk.cfg) for _t, r in best) if w]
    return out


def _first_readable(ws: List[_Wafer]) -> Tuple[Optional[_Wafer], list, List[str]]:
    why = []
    for w in ws:
        try:
            return w, _read_wafer(w), why
        except Exception as ex:  # noqa: BLE001 — 한 대가 이상해도 나머지 장비는 담는다(까닭은 목록에 남는다)
            why.append(f"더 최근 {w.lot} {w.wafer}({w.t:%m/%d %H:%M})은 못 엶: {type(ex).__name__}")
    return None, [], why


def _file_rows(pk: _Pack, files: list, folder: str, seen: Optional[Dict[str, str]] = None) -> List[list]:
    """읽은 파일들을 zip 에 넣고 목록 줄로. `seen` 을 주면 내용이 같은 파일은 앞서 담은 것을 가리킨다."""
    out = []
    for rel, size, when, data, note in files:
        where = ""
        if data is not None:
            h = hashlib.sha1(data).hexdigest()
            where = seen.get(h, "") if seen is not None else ""
            if not where:
                where = pk.zip.add(f"{folder}/{'/'.join(map(_safe, rel.split('/')))}", data)
                if seen is not None:
                    seen[h] = where
        out.append([rel, size, when, where, note])
    return out


_WAFER_HEAD = ["장비", "LOT", "Wafer", "Job", "Setup", "스캔 시각", "Report", "폴더", "비고"]


def _wafer_row(w: _Wafer, note: str = "") -> list:
    return [w.dev, w.lot, w.wafer, w.job, w.setup, f"{w.t:%Y-%m-%d %H:%M:%S}" if w.t > dt.datetime.min else "", w.report, w.path, note]


def _devices(pk: _Pack) -> str:
    pk.tell(0, 1, K.PACK_PROBE)
    pk.probe = failures.probe_devices(pk.cfg, pk.log, pk.stop)
    collect._check(pk.stop)
    collect._assign_device_keys(pk.cache, pk.probe["ok"], pk.cfg, collect._Dirty())          # 메모리에서만 — 캐시 파일은 고치지 않는다
    latest = _latest(pk)
    devs = [d for d in pk.probe["ok"] if latest[str(d["key"])]]
    rows = [[n, *[""] * 7, why] for n, why in pk.probe["missed"].items()]
    for d in pk.probe["ok"]:
        if not latest[str(d["key"])]:
            pk.no_wafer.append(str(d["name"]))
            rows.append([d["name"], *[""] * 7, "캐시에 폴더를 찾은 Wafer 가 없음"])
    files: List[list] = []
    got_one: List[str] = []
    done: List[int] = []

    def take(i: int, got) -> None:
        w, found, why = got
        name = str(devs[i]["name"])
        done.append(i)
        if w is None:
            pk.no_wafer.append(name)
            rows.append([name, *[""] * 7, " / ".join(why)])
        else:
            got_one.append(name)
            rows.append(_wafer_row(w, " / ".join(why)))
            files.extend([name, *r] for r in _file_rows(pk, found, f"4_장비별/{_safe(name)}"))
        pk.tell(len(done), len(devs), K.PACK_DEVICE_FMT.format(name=name, i=len(done), n=len(devs)))

    try:
        collect._run(pk.cfg, [latest[str(d["key"])] for d in devs], _first_readable, pk.stop, group=lambda ws: collect.nas_group(ws[0].path), on_result=take)
    finally:
        pk.zip.table("4_장비별/목록.tsv", _WAFER_HEAD, sorted(rows, key=lambda r: devices.sort_key(str(r[0]))))
        pk.zip.table("4_장비별/파일_목록.tsv", ["장비", "파일", *_FILE_HEAD], sorted(files, key=lambda r: devices.sort_key(str(r[0]))))
    return f"장비 {len(got_one)}대"


# ── 5_LOT ───────────────────────────────────────────────────────────────────
def _lot_wafers(pk: _Pack) -> List[_Wafer]:
    """기간 안, 적은 이름으로 시작하는 LOT 의 Wafer 폴더(같은 폴더는 한 번 — 가장 최근 스캔), 새것부터."""
    names = tuple(pk.lots)
    by_key = {str(d["key"]): d for d in pk.probe["ok"]}
    memo: Dict[str, str] = {}
    found: Dict[str, _Wafer] = {}
    for key, e in (pk.cache.get("reports") or {}).items():
        d = by_key.get(key.split("|", 1)[0])
        if d is None or d.get("kind") == "kla":
            continue
        for r in _exact(e):
            if str(r.get("lot") or "").upper().startswith(names) and collect._row_day(r, memo) >= pk.cutoff:
                w = _camtek_wafer(d, r, pk.cfg)
                if w and (w.path not in found or found[w.path].t < w.t):
                    found[w.path] = w
    for d in by_key.values():
        if d.get("kind") == "kla":
            found.update((w.path, w) for w in _kla_wafers(d, pk.cache)
                         if w.lot.upper().startswith(names) and w.t.date().isoformat() >= pk.cutoff)
    return sorted(found.values(), key=lambda w: w.t, reverse=True)


def _read_or_why(w: _Wafer):
    try:
        return _read_wafer(w), ""
    except Exception as ex:  # noqa: BLE001 — 한 장이 이상해도 나머지는 담는다(까닭은 목록에 남는다)
        return [], f"못 엶: {type(ex).__name__}: {ex}"


def _lots(pk: _Pack) -> str:
    pk.tell()
    ws = _lot_wafers(pk)
    pk.lots_missing = [t for t in pk.lots if not any(w.lot.upper().startswith(t) for w in ws)]
    if len(ws) > MAX_LOT_WAFERS:
        pk.trouble.append(f"적은 LOT 의 Wafer 는 모두 {len(ws):,}장이라 최근 {MAX_LOT_WAFERS:,}장만 담음")
        ws = ws[:MAX_LOT_WAFERS]
    rows, files, seen = [], [], {}

    def take(i: int, got) -> None:
        w, (found, why) = ws[i], got
        rows.append((i, _wafer_row(w, why)))
        pk.wafers += 0 if why else 1
        files.extend((i, [w.lot, w.dev, w.wafer, *r]) for r in _file_rows(pk, found, "/".join(("5_LOT", *map(_safe, (w.lot, w.dev, w.wafer)))), seen))
        pk.tell(len(rows), len(ws), K.PACK_WAFER_FMT.format(lot=w.lot, i=len(rows), n=len(ws)))

    try:
        collect._run(pk.cfg, ws, _read_or_why, pk.stop, group=lambda w: collect.nas_group(w.path), on_result=take)
    finally:
        pk.zip.table("5_LOT/목록.tsv", _WAFER_HEAD, [r for _i, r in sorted(rows, key=lambda x: x[0])])
        pk.zip.table("5_LOT/파일_목록.tsv", ["LOT", "장비", "Wafer", "파일", *_FILE_HEAD], [r for _i, r in sorted(files, key=lambda x: x[0])])
    bad = len(ws) - pk.wafers
    return f"Wafer {pk.wafers:,}장 · 서로 다른 글 파일 {len(seen):,}개" + (f" · 폴더를 못 연 Wafer {bad:,}장(목록.tsv 비고)" if bad else "")


# ── 3_로그 ──────────────────────────────────────────────────────────────────
def _logs(pk: _Pack) -> str:
    pk.tell()
    g = failures.gather(pk.cfg, pk.days, log=pk.log, should_stop=pk.stop, now=pk.now, cache=pk.cache, probe=pk.probe)
    for name, data in failures.zip_members(pk.cfg, g):
        pk.zip.add(f"3_로그/{name}", data)
    pk.tell(1, 2)
    for p in failures._log_paths(paths.log_file()):
        try:
            if dt.datetime.fromtimestamp(p.stat().st_mtime).date().isoformat() >= pk.cutoff:
                pk.zip.add(f"3_로그/{p.name}", p.read_bytes())
        except OSError as e:
            if pk.zip.failed:
                raise
            pk.trouble.append(f"{p.name}: 못 읽음: {type(e).__name__}")
    pk.zip.add("3_로그/수집기_설정.json", json.dumps(pk.cfg, ensure_ascii=False, indent=1, default=str))
    csv_path = str(pk.cfg.get("devices_csv") or "")
    if csv_path and os.path.isfile(csv_path):
        with open(csv_path, "rb") as f:
            pk.zip.add("3_로그/devices.csv", f.read())
    return f"실패 항목 {len(g['items']):,}개"


# ── 요약 ────────────────────────────────────────────────────────────────────
_GUIDE = """\
읽는 법
  1_설정/스캔목록.tsv     기간 안에 쓴 Job 의 스캔 기록 전부(기간 밖 기록까지). '설정묶음' 번호가 같으면 설정이 똑같다.
  1_설정/설정묶음.tsv     묶음 번호 → 들어 있는 설정 파일의 '내용번호' 들.
  1_설정/내용/*.txt       '### 내용번호 <탭> 파일 이름' 아래가 그 파일 내용. 스캔마다 저절로 바뀌는 측정값은 빠져 있다.
  2_결과/YYYY-MM.csv      기간 안 결과 행 전부. 한 줄이 Wafer 한 장. 달은 배치 시작일 기준.
  3_로그/                 app.log 원본 · 실패목록.tsv(files/ 에 실패한 파일 내용) · 장비상태.tsv(경로 · 서버 주소 · 마지막 데이터) · devices.csv · 수집기_설정.json
  4_장비별/목록.tsv       장비마다 가장 최근 Wafer 폴더 하나. 파일_목록.tsv 에 그 폴더의 모든 파일(사진은 이름과 크기만, '담은 곳' 이 빈칸).
  5_LOT/                  적은 LOT 의 Wafer 폴더. 내용이 같은 파일은 한 번만 담고 파일_목록.tsv 의 '담은 곳' 이 그 자리를 가리킨다.
"""


def _summary(pk: _Pack, spent: List[Tuple[str, float]], stopped_at: int) -> str:
    off = [n for n, why in pk.probe["missed"].items() if why == devices.MISSED_NO_ROW]
    lines = [f"한 번에 담기 · {pk.now:%Y-%m-%d %H:%M}",
             f"지난 {pk.days}일({pk.cutoff} ~ {pk.now:%Y-%m-%d})" + (f" · LOT {', '.join(pk.lots)}" if pk.lots else ""),
             f"수집기 {str(collect._version_info().get('sha') or '')[:7]}".rstrip(), ""]
    if stopped_at:
        lines += [f"멈춤을 눌러 {stopped_at}/{len(pk.labels)} 단계({pk.labels[stopped_at - 1]})에서 끝냄. 그 뒤 단계는 담지 않음.", ""]
    lines += ["담은 것", *(f"  {n}" for n in pk.notes), ""]
    trouble = [*pk.trouble, *(f"LOT {t}: 기간 안에 폴더를 찾은 Wafer 가 없음" for t in pk.lots_missing)]
    lines += ["못 담은 것", *(f"  {n}  {why}" for n, why in pk.probe["missed"].items() if n not in off), *(f"  {t}" for t in trouble)]
    if pk.no_wafer:
        lines.append(f"  최근 Wafer 폴더를 못 찾은 장비: {', '.join(sorted(pk.no_wafer, key=devices.sort_key))}(4_장비별/목록.tsv 비고)")
    if off:
        lines.append(f"  장비 목록에서 꺼져 있거나 없는 장비: {', '.join(off)}")
    if lines[-1] == "못 담은 것":
        lines.append("  없음")
    lines += ["", _GUIDE, "걸린 시간", *(f"  {label}  {sec:.1f}초" for label, sec in spent)]
    return "\n".join(lines) + "\n"


# ── 시작 ────────────────────────────────────────────────────────────────────
def run(cfg: dict, days: int, lots_text: str, out_dir: str, *, log: Callable[[str], None], progress: Optional[Callable[[int, int, str], None]] = None,
        should_stop: Optional[Callable[[], bool]] = None, now: Optional[dt.datetime] = None) -> dict:
    """zip 을 만들고 결과를 돌려준다 → {files, bytes, stopped, missed, no_wafer, wafers, lots_missing}. 저장 폴더가 NAS 아래면 아무것도 읽기 전에 거부한다."""
    cfg = config_mod.check_or_raise(cfg)
    now, days, lots = now or dt.datetime.now(), clamp_days(days), split_lots(lots_text)
    steps = [(K.PACK_STEP_SETTINGS, "1_설정", _settings), (K.PACK_STEP_RESULTS, "2_결과", _results), (K.PACK_STEP_DEVICES, "4_장비별", _devices),
             *([(K.PACK_STEP_LOTS, "5_LOT", _lots)] if lots else ()), (K.PACK_STEP_LOGS, "3_로그", _logs)]
    zf = _Zip(cfg, out_dir, f"AOI_{now:%m%d_%H%M}")
    pk = _Pack(cfg, days, lots, now, log, progress, should_stop, zf, [*(label for label, _folder, _fn in steps), K.PACK_STEP_ZIP])
    spent: List[Tuple[str, float]] = []
    stopped_at = 0
    try:
        for i, (label, folder, fn) in enumerate(steps, 1):
            pk.step, t0 = i, time.perf_counter()
            try:
                pk.tell()
                if i == 1:
                    pk.cache = _open_cache(pk)
                pk.notes.append(f"{folder}  {fn(pk)}")
            except collect.CollectCancelled:
                stopped_at = i
            except Exception as e:  # noqa: BLE001 — 한 가지가 깨져도 나머지는 담는다. 저장 폴더에 못 쓰는 것만 멈춘다
                if zf.failed:
                    raise
                soft_fail(f"pack.{fn.__name__.strip('_')}", e)
                pk.trouble.append(f"{folder}: {type(e).__name__}: {e}")
            spent.append((label, time.perf_counter() - t0))
            if stopped_at:
                break
        pk.step = len(pk.labels)
        pk.show()
        zf.add("요약.txt", _summary(pk, spent, stopped_at), part=0)
        files = zf.close()
    except BaseException:
        zf.abort()
        raise
    missed = [n for n, why in pk.probe["missed"].items() if why != devices.MISSED_NO_ROW]
    res = {"files": files, "bytes": sum(os.path.getsize(f) for f in files), "stopped": bool(stopped_at), "missed": missed, "no_wafer": pk.no_wafer,
           "wafers": pk.wafers, "lots_missing": pk.lots_missing}
    _LOG.info("한 번에 담기 — 지난 %d일 · LOT %s · 파일 %d개 %.1fMB · %s", days, ",".join(lots) or "없음", len(files), res["bytes"] / 1e6,
              " · ".join(f"{label} {sec:.1f}초" for label, sec in spent))
    return res


def _open_cache(pk: _Pack) -> dict:
    """캐시를 읽는다. 못 열거나 깨졌으면 빈 캐시로 — 로그와 장비 상태만이라도 담는다."""
    try:
        cache = collect._load_cache(pk.cfg, rederive=False, dirty=collect._Dirty())
    except collect.CacheUnreadable as e:
        soft_fail("pack.cache", e)
        cache = {"_status": f"못 엶 — {e}"}
    if cache.get("_status") != collect.CACHE_OK:
        pk.trouble.append(f"수집한 데이터(캐시)가 비어 있음: {cache.get('_status')}")
    return cache
