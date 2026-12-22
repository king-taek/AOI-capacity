"""AOI 속도 실험 — 수집과 '공유 폴더에 올리기' 가 어디서 느린지, 어떤 방법이 얼마나 빠른지 이 PC 에서 직접 잰다.

    speed_lab.py 를 더블클릭하거나   python speed_lab.py
    python speed_lab.py --quick        # 절반 시간으로 짧게
    python speed_lab.py --no-upload    # 공유 폴더에 쓰는 실험은 건너뛰기

끝나면 이 파일 옆에 `AOI_속도실험_결과_날짜_시각.zip` 이 생긴다(결과 + 그동안 쌓인 앱 로그). 그 zip 을 그대로 돌려주면 된다.

★ 장비 NAS 는 **읽기만** 한다. 수집 허용 41대의 폴더 밖은 열지 않는다(`gate`).
★ 쓰기는 ① 이 PC 의 결과 · 임시 폴더 ② (물어보고 y 를 눌렀을 때만) 배포 공유 폴더 안의 시험 폴더 `_aoi_speed_lab` 뿐이다.
  시험 폴더에는 가짜 데이터만 쓰고, 끝나면 이 도구가 만든 것만 지운다. 이미 올라가 있는 배포 파일은 건드리지 않는다.
★ 표준 라이브러리만 쓴다(설치할 것 없음, Python 3.9+). 앱을 import 하지 않아 파일 하나만 있으면 된다.
★ 앱의 캐시 · 설정 · 로그는 읽기만 한다. 실험 중에는 앱에서 수집을 돌리지 않는다(서로 느려져 숫자가 틀어진다).

무엇을 재나
  0 환경       네트워크 왕복 시간 · SMB 설정 · PC
  1 지난 로그  app.log 에서 최근 수집들의 단계별 시간
  2 파일 하나  열기 · 크기 확인 · 읽기 · 닫기 가운데 어디가 느린가, 다른 여는 방법
  3 동시 수    한 NAS 에 4 · 8 · 16 · 32개, 같은 NAS 를 두 이름으로 부르면 연결이 둘이 되어 빨라지나
  4 일 나누기  지금처럼 Report 하나를 한 줄로 읽기 ↔ 파일 단위로 잘게 나눠 읽기
  5 목록       새 Report 찾기: 이름 패턴 나열 ↔ 폴더 수정시각만 확인, KLA 날짜 폴더
  6 PC 안      캐시 · HTML 만들기: 통째로 ↔ 바뀐 것만
  7 올리기     앱 방식 ↔ 복사 명령 ↔ 나눠 쓰기 ↔ 작은 조각
  8 알림       새 Report 가 생기면 NAS 가 알려 주나(6 · 7 이 도는 동안)
"""
from __future__ import annotations

import argparse
import base64
import collections
import csv
import datetime as dt
import gzip
import json
import marshal
import os
import pickle
import platform
import random
import re
import shutil
import socket
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import zipfile
from pathlib import Path

TOOL_VERSION = 1
APP_ID = "AOI_Capacity"
PUBLISH_DEFAULT = "\\\\k5cifsn2\\k5tsvdata$\\Eng'r\\HT Lim\\LOT 추적"
LAB_DIR = "_aoi_speed_lab"            # 배포 공유 폴더 안의 시험 폴더
NT = os.name == "nt"
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

# ── 수집 허용 장비(앱의 scope.py 와 같은 41대) ─────────────────────────
CAMTEK = [f"AOI-{i}" for i in range(1, 29)] + [f"4F-AOI-{i:02d}" for i in range(1, 6)]
KLA = [f"K{i}" for i in range(1, 7)] + ["4F-K1", "4F-K2"]

# ── Wafer 폴더에서 앱이 읽는 파라미터 파일(params.py 와 같은 목록) ────────
TOP_FILES = ("Recipe.ini", "RTP.txt", "GlobalRTP.ini", "DefectsClustering.ini", "AlignRtp.ini", "Params_AlignRTP.ini",
             "OpticPreset.ini", "Recipe2-OpticPreset.ini", "OpticsPreset.ini", "Recipe2-OpticsPreset.ini",
             "Params_SystemInfo.ini", "Params_WaferInfo.ini", "WaferType.ini", "MultiRecipe.ini", "Zones.ini", "Recipe2-Zones.ini")
SUB_DIRS = ("Zones", "Recipe2-Zones", "TrainData")
# ── 장비 폴더 안의 폴더 이름 후보(devices.py 와 같은 목록) ────────────────
REPORT_DIR_NAMES = ("Report", "Reports")
SCAN_DIR_NAMES = ("Scanresult", "ScanResult", "Scanresults")


def dev_key(name) -> str:
    return re.sub(r"[\s_\-]+", "", str(name or "")).lower()


ALLOWED = {dev_key(n): n for n in CAMTEK + KLA}
KLA_KEYS = {dev_key(n) for n in KLA}


# ══════════════════════════════════════════════════════════════════════
#  공통
# ══════════════════════════════════════════════════════════════════════
class Lab:
    """실험 하나의 상태 — 결과 dict, 진행 글, 시간 배율."""

    def __init__(self, scale: float = 1.0):
        self.scale = scale
        self.t0 = time.perf_counter()
        self.lines = []
        self.res = {"tool": "speed_lab", "version": TOOL_VERSION, "started": dt.datetime.now().isoformat(timespec="seconds"),
                    "steps": {}, "errors": [], "notes": []}
        self.summary = []                       # 요약.txt 의 줄

    def say(self, msg: str = "") -> None:
        s = f"[{time.perf_counter() - self.t0:6.1f}초] {msg}" if msg else ""
        self.lines.append(s)
        try:
            print(s, flush=True)
        except Exception:  # noqa: BLE001 — 콘솔이 글자를 못 찍어도 실험은 이어 간다(글은 진행.txt 에 남는다)
            self.res["console_ok"] = False

    def note(self, msg: str) -> None:
        self.res["notes"].append(msg)
        self.say("  · " + msg)

    def sum(self, line: str = "") -> None:
        self.summary.append(line)

    def error(self, where: str, e: BaseException) -> None:
        self.res["errors"].append({"where": where, "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-1500:]})
        self.say(f"  ! {where}: {type(e).__name__}: {e} — 이 부분만 건너뛰고 이어 갑니다")


def pct(vals, q):
    if not vals:
        return None
    v = sorted(vals)
    return round(v[min(len(v) - 1, int(len(v) * q))], 1)


def run_cmd(args, timeout=25):
    """명령 하나 → (종료 코드, 글). 못 돌리면 (None, 이유)."""
    try:
        p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, f"{type(e).__name__}: {e}"
    raw = p.stdout or b""
    for enc in ("utf-8", "cp949"):
        try:
            return p.returncode, raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return p.returncode, raw.decode("utf-8", "replace")


def join_all(threads, limit: float) -> bool:
    """`limit` 초까지 기다린다 → 모두 끝났나. Windows 는 긴 join 동안 Ctrl+C 를 못 받아 잘게 나눠 기다린다."""
    end = time.perf_counter() + limit
    for t in threads:
        while t.is_alive() and time.perf_counter() < end:
            t.join(0.2)
    return not any(t.is_alive() for t in threads)


def run_limited(fn, limit: float):
    """fn 을 데몬 스레드에서 — (끝났나, 값 또는 예외). NAS 가 대답하지 않아도 실험이 멈추지 않게."""
    box = {}

    def go():
        try:
            box["v"] = fn()
        except BaseException as e:  # noqa: BLE001 — 부르는 쪽에 넘긴다
            box["e"] = e

    t = threading.Thread(target=go, daemon=True)
    t.start()
    if not join_all([t], limit):
        return False, TimeoutError(f"{limit:.0f}초 안에 끝나지 않음")
    return ("e" not in box), box.get("e", box.get("v"))


# ── 경로 ───────────────────────────────────────────────────────────────
def norm(p) -> str:
    """비교용 — 구분자를 하나로, 소문자, 끝의 구분자 뗌."""
    s = str(p or "").replace("/", "\\")
    unc = s.startswith("\\\\")
    s = re.sub(r"\\+", "\\\\", s.lstrip("\\") if unc else s).rstrip("\\").lower()
    return "\\\\" + s if unc else s


def wnet_unc(drive: str):
    """`X:` → 연결된 `\\\\서버\\공유`(네트워크 드라이브가 아니면 None)."""
    if not NT:
        return None
    import ctypes

    buf = ctypes.create_unicode_buffer(1024)
    n = ctypes.c_ulong(1024)
    try:
        if ctypes.windll.mpr.WNetGetConnectionW(drive, buf, ctypes.byref(n)) == 0:
            return buf.value
    except (OSError, AttributeError):
        return None
    return None


def to_unc(path: str) -> str:
    m = re.match(r"^([A-Za-z]:)(.*)$", str(path))
    if not m:
        return str(path)
    u = wnet_unc(m.group(1).upper())
    return u.rstrip("\\") + m.group(2) if u else str(path)


def share_of(path: str):
    m = re.match(r"^\\\\([^\\]+)\\([^\\]+)", str(path).replace("/", "\\"))
    return (m.group(1).lower(), m.group(2).lower()) if m else None


def host_ids(host: str) -> set:
    """서버 이름과 그 IP 들 — 이름과 IP 로 적힌 같은 서버를 같게 본다."""
    ids = {host.lower()}
    ok, got = run_limited(lambda: socket.gethostbyname_ex(host), 8)
    if ok:
        name, aliases, ips = got
        for x in [name, *aliases]:
            ids.update({x.lower(), x.lower().split(".")[0]} if not re.fullmatch(r"[\d.]+", x) else {x})
        ids.update(ips)
    return ids


# ── NAS 게이트 ─────────────────────────────────────────────────────────
class OutOfScope(RuntimeError):
    pass


_GATE = ()


def set_gate(roots) -> None:
    """허용 장비 폴더들 — 이 아래 경로만 NAS 함수가 연다."""
    global _GATE
    _GATE = tuple(sorted({norm(r) + "\\" for r in roots if r}))


def gate(path) -> None:
    if not (norm(path) + "\\").startswith(_GATE) or not _GATE:
        raise OutOfScope(f"허용 장비 폴더 밖: {path}")


# ══════════════════════════════════════════════════════════════════════
#  NAS 읽기 함수 — 전부 읽기 전용, 전부 gate 를 지난다
# ══════════════════════════════════════════════════════════════════════
_FLAGS = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOINHERIT", 0)


def nas_read_app(path):
    """앱과 같은 방식(nas_guard._read_all) — 열기 · 크기 확인(fstat) · 읽기 · 닫기. → (바이트, (열기, 크기, 읽기, 닫기 ms))"""
    gate(path)
    t0 = time.perf_counter()
    fd = os.open(path, _FLAGS)
    t1 = t2 = t3 = time.perf_counter()
    try:
        size = os.fstat(fd).st_size
        t2 = time.perf_counter()
        out, total = [], 0
        while True:
            want = max(size - total + 1, 4096)
            b = os.read(fd, want)
            if not b:
                break
            out.append(b)
            total += len(b)
            if len(b) < want and total >= size:
                break
        t3 = time.perf_counter()
    finally:
        os.close(fd)
    t4 = time.perf_counter()
    return b"".join(out), tuple(round((b - a) * 1000, 2) for a, b in ((t0, t1), (t1, t2), (t2, t3), (t3, t4)))


def _read_open_fd(fd, first=65536):
    out = []
    while True:
        b = os.read(fd, first)
        if not b:
            break
        out.append(b)
        if len(b) < first:
            break
    return b"".join(out)


def nas_read_nostat(path):
    """크기를 묻지 않고 바로 64KB 를 청한다 — 왕복이 하나 준다(작은 INI 는 한 번에 다 온다)."""
    gate(path)
    fd = os.open(path, _FLAGS)
    try:
        return _read_open_fd(fd), None
    finally:
        os.close(fd)


class LateCloser:
    """닫기를 다른 스레드에 넘긴다 — 읽는 줄은 닫기의 왕복을 기다리지 않는다."""

    def __init__(self):
        self.q, self.cv, self.end = collections.deque(), threading.Condition(), False
        self.ts = [threading.Thread(target=self._run, daemon=True) for _ in range(4)]
        for t in self.ts:
            t.start()

    def _run(self):
        while True:
            with self.cv:
                while not self.q and not self.end:
                    self.cv.wait()
                if not self.q:
                    return
                fd = self.q.popleft()
            try:
                os.close(fd)
            except OSError:
                continue

    def put(self, fd):
        with self.cv:
            self.q.append(fd)
            self.cv.notify()

    def finish(self):
        with self.cv:
            self.end = True
            self.cv.notify_all()
        for t in self.ts:
            t.join(20)


def nas_read_late(closer):
    def read(path):
        gate(path)
        fd = os.open(path, _FLAGS)
        try:
            return _read_open_fd(fd), None
        finally:
            closer.put(fd)
    return read


def nas_read_plain(path):
    """파이썬 기본 `open().read()`."""
    gate(path)
    with open(path, "rb") as f:
        return f.read(), None


def nas_scandir(path):
    """한 단계 나열 → [(이름, 폴더인가, 수정시각)]"""
    gate(path)
    out = []
    with os.scandir(path) as it:
        for e in it:
            try:
                out.append((e.name, e.is_dir(), e.stat().st_mtime))
            except OSError:
                out.append((e.name, False, 0.0))
    return out


def nas_mtime(path) -> float:
    gate(path)
    return os.stat(path).st_mtime


def nas_pattern(dir_path, pattern):
    """이름 패턴에 맞는 것만 NAS 가 걸러서 → [(이름, 폴더인가, 수정시각)]. 앱의 nas_guard.find_pattern 과 같은 Windows 함수."""
    gate(dir_path)
    if not NT:
        import fnmatch

        rx = re.compile(fnmatch.translate(pattern), re.I)
        return [x for x in nas_scandir(dir_path) if rx.match(x[0])]
    import ctypes
    from ctypes import wintypes as w

    class FT(ctypes.Structure):
        _fields_ = [("lo", w.DWORD), ("hi", w.DWORD)]

    class FD(ctypes.Structure):
        _fields_ = [("attr", w.DWORD), ("c", FT), ("a", FT), ("m", FT), ("sh", w.DWORD), ("sl", w.DWORD), ("r0", w.DWORD),
                    ("r1", w.DWORD), ("name", w.WCHAR * 260), ("alt", w.WCHAR * 14)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.FindFirstFileExW.argtypes = [w.LPCWSTR, ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    k.FindFirstFileExW.restype = w.HANDLE
    k.FindNextFileW.argtypes = [w.HANDLE, ctypes.c_void_p]
    k.FindClose.argtypes = [w.HANDLE]
    d = FD()
    h = k.FindFirstFileExW(os.path.join(str(dir_path), pattern), 1, ctypes.byref(d), 0, None, 2)
    if h is None or h == w.HANDLE(-1).value:
        err = ctypes.get_last_error()
        if err in (2, 18):
            return []
        raise ctypes.WinError(err)
    out = []
    try:
        while True:
            if d.name not in (".", ".."):
                out.append((d.name, bool(d.attr & 0x10), ((d.m.hi << 32) | d.m.lo) / 1e7 - 11644473600.0))
            if not k.FindNextFileW(h, ctypes.byref(d)):
                break
    finally:
        k.FindClose(h)
    return out


class Watcher:
    """Report 폴더들에 '새 파일이 생기면 알려 달라' 를 걸어 둔다(읽기 전용, 그 폴더 한 단계만). NAS 가 이 기능을 주는지 본다."""

    def __init__(self, dirs):
        self.dirs = dirs                         # [(장비, 폴더)]
        self.info = {}                           # 장비 → {"open_ms", "error", "fired": [초]}
        self.stop = threading.Event()
        self.ts = []
        self.t0 = time.perf_counter()

    def start(self):
        for name, d in self.dirs:
            gate(d)
            self.info[name] = {"open_ms": None, "error": "", "fired": []}
            t = threading.Thread(target=self._one, args=(name, d), daemon=True)
            self.ts.append(t)
            t.start()

    def _one(self, name, d):
        import ctypes
        from ctypes import wintypes as w

        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.FindFirstChangeNotificationW.argtypes = [w.LPCWSTR, w.BOOL, w.DWORD]
        k.FindFirstChangeNotificationW.restype = w.HANDLE
        k.FindNextChangeNotification.argtypes = [w.HANDLE]
        k.FindCloseChangeNotification.argtypes = [w.HANDLE]
        k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
        rec = self.info[name]
        t = time.perf_counter()
        h = k.FindFirstChangeNotificationW(str(d), False, 1)          # FILE_NOTIFY_CHANGE_FILE_NAME
        if h is None or h == w.HANDLE(-1).value:
            rec["error"] = str(ctypes.WinError(ctypes.get_last_error()))
            return
        rec["open_ms"] = round((time.perf_counter() - t) * 1000, 1)
        try:
            while not self.stop.is_set():
                r = k.WaitForSingleObject(h, 500)
                if r == 0:
                    rec["fired"].append(round(time.perf_counter() - self.t0, 1))
                    if len(rec["fired"]) >= 200 or not k.FindNextChangeNotification(h):
                        break
                elif r != 0x102:                                        # WAIT_TIMEOUT 이 아니면 핸들이 죽었다
                    rec["error"] = f"WaitForSingleObject {r:#x}"
                    break
        finally:
            k.FindCloseChangeNotification(h)

    def finish(self):
        self.stop.set()
        join_all(self.ts, 10)
        return self.info


# ══════════════════════════════════════════════════════════════════════
#  일꾼 풀 — NAS 마다 n줄, 작업이 새 작업을 낳을 수 있고, 시간이 되면 새 일을 받지 않는다
# ══════════════════════════════════════════════════════════════════════
class Meter:
    """읽은 것 기록 — 스레드마다 따로 적고 끝에 합친다."""

    def __init__(self, deadline=None):
        self.deadline = deadline
        self.loc = threading.local()
        self.all = []
        self.lock = threading.Lock()

    def _mine(self):
        m = getattr(self.loc, "m", None)
        if m is None:
            m = self.loc.m = {"ms": [], "bytes": 0, "missing": 0, "errors": [], "parts": []}
            with self.lock:
                self.all.append(m)
        return m

    def over(self) -> bool:
        return self.deadline is not None and time.perf_counter() >= self.deadline

    def read(self, reader, path):
        """읽고 적는다 → 바이트(없거나 실패면 None)."""
        m = self._mine()
        t = time.perf_counter()
        try:
            data, parts = reader(path)
        except FileNotFoundError:
            m["missing"] += 1
            m["ms"].append((time.perf_counter() - t) * 1000)
            return None
        except OSError as e:
            m["errors"].append(f"{type(e).__name__}: {e}"[:200])
            return None
        m["ms"].append((time.perf_counter() - t) * 1000)
        m["bytes"] += len(data)
        if parts:
            m["parts"].append(parts)
        return data

    def list(self, fn, *a):
        m = self._mine()
        t = time.perf_counter()
        try:
            got = fn(*a)
        except OSError as e:
            m["errors"].append(f"{type(e).__name__}: {e}"[:200])
            return []
        m["ms"].append((time.perf_counter() - t) * 1000)
        return got

    def result(self, sec: float) -> dict:
        with self.lock:
            ms = [x for m in self.all for x in list(m["ms"])]
            byt = sum(m["bytes"] for m in self.all)
            miss = sum(m["missing"] for m in self.all)
            errs = [e for m in self.all for e in list(m["errors"])]
            parts = [p for m in self.all for p in list(m["parts"])]
        out = {"n": len(ms), "sec": round(sec, 2), "per_s": round(len(ms) / max(sec, .01), 1), "mb": round(byt / 1e6, 2),
               "p50_ms": pct(ms, .5), "p90_ms": pct(ms, .9), "max_ms": pct(ms, 1.0), "missing": miss, "errors": len(errs)}
        if errs:
            out["error_samples"] = [f"{c}번 {e}" for e, c in collections.Counter(errs).most_common(3)]
        if parts:
            out["parts_p50_ms"] = dict(zip(("open", "fstat", "read", "close"), (pct([p[i] for p in parts], .5) for i in range(4))))
        return out


def run_pool(jobs_by_group: dict, lanes: int, meter: Meter, hang: float = 60.0) -> float:
    """{NAS: [작업]} 을 NAS 마다 `lanes` 줄로. 작업 = 부르면 새 작업 목록(또는 None)을 돌려주는 함수. → 걸린 초."""
    threads = []
    t0 = time.perf_counter()

    def lane(st):
        while True:
            with st["cv"]:
                while not st["q"] and st["busy"] and not meter.over():
                    st["cv"].wait(0.2)
                if meter.over() or not st["q"]:
                    st["cv"].notify_all()
                    return
                job = st["q"].popleft()
                st["busy"] += 1
            more = None
            try:
                more = job()
            except Exception as e:  # noqa: BLE001 — 한 작업의 실패는 적고 이어 간다
                meter._mine()["errors"].append(f"{type(e).__name__}: {e}"[:200])
            finally:
                with st["cv"]:
                    st["busy"] -= 1
                    if more:
                        st["q"].extend(more)
                    st["cv"].notify_all()

    for g, jobs in jobs_by_group.items():
        st = {"q": collections.deque(jobs), "busy": 0, "cv": threading.Condition()}
        for _ in range(lanes):
            th = threading.Thread(target=lane, args=(st,), daemon=True)
            threads.append(th)
            th.start()
    if not join_all(threads, (meter.deadline or t0 + 600) + hang - t0):
        meter._mine()["errors"].append("시간 안에 끝나지 않은 줄이 있음(NAS 가 대답하지 않음)")
    return time.perf_counter() - t0


# ══════════════════════════════════════════════════════════════════════
#  앱의 데이터 읽기(이 PC, 읽기만)
# ══════════════════════════════════════════════════════════════════════
def data_folder(arg: str = ""):
    for c in (arg, os.environ.get("AOI_DATA_HOME"),
              os.path.join(os.environ.get("LOCALAPPDATA", ""), APP_ID) if os.environ.get("LOCALAPPDATA") else ""):
        if c and os.path.isdir(c):
            return Path(c)
    return None


def read_text_any(p: Path) -> str:
    raw = p.read_bytes()
    for enc in ("utf-8-sig", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def read_devices(csv_path: Path):
    """devices.csv → [{name, key, path, kla}] — 켜져 있고 **허용 41대**이며 폴더가 정확히 적힌 줄만."""
    lines = [x for x in read_text_any(csv_path).splitlines() if x.strip() and not x.lstrip().startswith("#")]
    rows = list(csv.reader(lines))
    if not rows:
        return []
    head = [h.strip().lower() for h in rows[0]]
    has = any(h in head for h in ("nas경로", "root", "path"))

    def ix(names, d):
        return next((head.index(n) for n in names if n in head), d) if has else d

    a, b, c, d = ix(("장비명", "name"), 0), ix(("nas경로", "root", "path"), 1), ix(("폴더", "sub", "folder"), 2), ix(("사용", "on", "use"), 3)
    out = {}
    for r in rows[1:] if has else rows:
        def get(i, r=r):
            return r[i].strip() if i < len(r) else ""
        name, root, sub = get(a), get(b), get(c)
        k = dev_key(name)
        if k not in ALLOWED or not root or sub == "*" or get(d).upper() in ("N", "0", "FALSE"):
            continue
        path = root.rstrip("\\/") + os.sep + sub                  # `X:` 만 적혀 있어도 `X:\\AOI-1` 이 되게
        out.setdefault(k, {"name": ALLOWED[k], "key": k, "path": path, "kla": k in KLA_KEYS})
    return list(out.values())


def group_of(path: str) -> str:
    """같은 NAS 끼리 묶는 이름 — 서버 이름, 모르면 드라이브 문자."""
    s = share_of(to_unc(path))
    if s:
        return s[0]
    m = re.match(r"^([A-Za-z]:)", str(path))
    return m.group(1).upper() if m else "이 PC"


def pick_dir(names, want: str, known) -> str:
    """장비 폴더 안의 실제 폴더 이름 — 장비마다 `Report`/`Reports`, `Scanresult`/`ScanResult` 처럼 다르다. 못 찾으면 설정 이름."""
    low = {n.lower(): n for n in names}
    return next((low[k.lower()] for k in (want, *known) if k.lower() in low), want)


def resolve_dirs(lab, ctx) -> None:
    """Camtek 장비 폴더를 한 번씩 나열해 Report · Scanresult 폴더의 실제 이름을 적어 둔다(재귀 없음)."""
    m, jobs = Meter(time.perf_counter() + 40), collections.defaultdict(list)
    for d in ctx["devs"].values():
        d["report_dir"], d["scan_dir"] = ctx["report_dir"], ctx["scan_dir"]
        if d["kla"]:
            continue

        def one(d=d):
            names = [n for n, isdir, _t in nas_scandir(d["path"]) if isdir]
            d["report_dir"] = pick_dir(names, ctx["report_dir"], REPORT_DIR_NAMES)
            d["scan_dir"] = pick_dir(names, ctx["scan_dir"], SCAN_DIR_NAMES)
            d["seen"] = True
        jobs[d["group"]].append(one)
    if jobs:
        run_pool(jobs, 4, m, hang=30)
    gone = [d["name"] for d in ctx["devs"].values() if not d["kla"] and not d.get("seen")]
    lab.res["unreachable"] = gone
    if gone:
        lab.note(f"열리지 않는 장비 {len(gone)}대는 빼고 잽니다: {', '.join(gone)}")
        for k in [k for k, d in ctx["devs"].items() if d["name"] in gone]:
            del ctx["devs"][k]


def reports_from_cache(cache: dict, devs: dict, min_age_days: float = 2.0, max_age_days: float = 21.0):
    """캐시 → 다시 읽어 볼 Report 목록. INI 를 정확한 자리에서 찾았던 장(EXACT · 특이사항 없음)만 쓴다.
    너무 새것은 방금 읽어 빠르고, 너무 옛것은 백업 폴더로 옮겨 갔을 수 있어 뺀다."""
    fold = cache.get("rows_fold") or {}
    cols, pool = fold.get("cols") or [], fold.get("pool") or []
    ci = {c: i for i, c in enumerate(cols)}
    now, out = time.time(), []

    def cell(r, c):
        if isinstance(r, dict):
            return r.get(c, "")
        i = ci.get(c)
        return pool[r[i]] if i is not None and i < len(r) and r[i] >= 0 else ""

    for e in (cache.get("reports") or {}).values():
        if not isinstance(e, dict) or e.get("superseded_by") or not (
                min_age_days * 86400 <= now - float(e.get("mtime") or 0) <= max_age_days * 86400):
            continue
        d = devs.get(dev_key(e.get("device")))
        if not d or d["kla"]:
            continue
        wafers, rep_name = {}, ""
        for r in e.get("rows") or ():
            if cell(r, "kind") or cell(r, "ini_match") != "EXACT" or cell(r, "issue_codes"):
                continue
            parts = [str(cell(r, c) or "").strip() for c in ("job", "setup", "lot", "wafer_id")]
            if all(parts):
                wafers[os.path.join(d["path"], d["scan_dir"], *parts)] = 1
                rep_name = str(cell(r, "report") or "")
        if wafers and rep_name:
            out.append({"device": d["name"], "group": d["group"], "path": os.path.join(d["path"], d["report_dir"], rep_name),
                        "wafers": list(wafers), "mtime": float(e.get("mtime") or 0)})
    return out


# ══════════════════════════════════════════════════════════════════════
#  실험들
# ══════════════════════════════════════════════════════════════════════
def tcp_ms(host: str, n: int = 6):
    """서버 445번(파일 공유)까지의 연결 시간 = 실제 왕복 시간. ping 이 막혀 있어도 잰다."""
    out = []
    for _ in range(n):
        t = time.perf_counter()
        try:
            with socket.create_connection((host, 445), timeout=4):
                out.append(round((time.perf_counter() - t) * 1000, 1))
        except OSError as e:
            return {"error": f"{type(e).__name__}: {e}", "ms": out}
        time.sleep(0.05)
    return {"p50_ms": pct(out, .5), "max_ms": max(out), "ms": out}


def step_env(lab: Lab, ctx: dict) -> dict:
    r = {"python": sys.version.split()[0], "os": platform.platform(), "cpu": platform.processor(), "cpus": os.cpu_count(),
         "exe_dir_is_portable": Path(sys.executable).parent.name.lower() == "python"}
    t = time.perf_counter()
    x = 0
    for i in range(3_000_000):
        x += i & 7
    r["cpu_loop_ms"] = round((time.perf_counter() - t) * 1000)
    hosts = sorted({d["group"] for d in ctx["devs"].values() if share_of(to_unc(d["path"]))})
    pub = share_of(to_unc(ctx["publish_dir"])) if ctx["publish_dir"] else None
    r["tcp445"] = {h: tcp_ms(h) for h in hosts}
    if pub:
        r["tcp445"][pub[0] + " (배포)"] = tcp_ms(pub[0])
    if NT:
        ps = "Get-NetAdapter | Where-Object Status -eq 'Up' | Select-Object InterfaceDescription,LinkSpeed,PhysicalMediaType | ConvertTo-Json -Compress"
        r["adapters"] = run_cmd(["powershell", "-NoProfile", "-Command", ps])[1].strip()[:2000]
        ps = ("Get-SmbConnection | Select-Object ServerName,ShareName,Dialect,NumOpens,Encrypted,Signed | ConvertTo-Json -Compress; "
              "Get-SmbClientConfiguration | Select-Object * -ExcludeProperty Cim*,PS* | ConvertTo-Json -Compress")
        r["smb"] = run_cmd(["powershell", "-NoProfile", "-Command", ps], 40)[1].strip()[:6000]
        r["smb_registry"] = smb_registry()
    lab.sum("■ 0. 네트워크 왕복 시간(서버 445번 연결) — 작은 파일 하나를 읽을 때 이 시간이 3~4번 듭니다")
    for h, v in r["tcp445"].items():
        lab.sum(f"    {h:28} " + (f"보통 {v['p50_ms']}ms · 최대 {v['max_ms']}ms" if "p50_ms" in v else v["error"]))
    return r


def smb_registry() -> dict:
    try:
        import winreg
    except ImportError:
        return {}
    out = {}
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\LanmanWorkstation\Parameters") as k:
            for i in range(200):
                try:
                    n, v, _ = winreg.EnumValue(k, i)
                except OSError:
                    break
                if isinstance(v, (int, str)):
                    out[n] = v
    except OSError as e:
        out["error"] = str(e)
    return out


LOG_LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)")


def log_files(data: Path):
    """데이터 폴더 맨 위의 로그 전부(app.log · app.log.1 … · collect.log …)."""
    out = [p for p in data.iterdir() if p.is_file() and re.search(r"\.log(\.\d+)?$", p.name, re.I)]
    return sorted(out, key=lambda p: p.name)


def step_logs(lab: Lab, ctx: dict) -> dict:
    """지난 수집들의 단계별 시간 — app.log 의 `[수집 상세]` 와 저장 · 배포 줄에서."""
    if not ctx["data"]:
        raise RuntimeError("앱 데이터 폴더를 찾지 못했습니다")
    files = [p for p in log_files(ctx["data"]) if p.name.lower().startswith("app.log")]
    files.sort(key=lambda p: -int((re.search(r"\.(\d+)$", p.name) or [0, "0"])[1]))        # 옛것부터
    runs, cur, extra = [], None, []
    want = re.compile(r"캐시 저장 세부|HTML 저장:|LOT 추적 배포:|전체 배포:|빈칸 채우기:|단계별 경과:")
    for p in files:
        when = ""
        for line in read_text_any(p).splitlines():
            m = LOG_LINE.match(line)
            when = m.group(1) if m else when
            if "[수집 상세]" in line:
                cur = {"when": when, "head": line.split("[수집 상세]", 1)[1].strip()[:200]}
                runs.append(cur)
            elif cur is not None and line.startswith("  단계(ms):"):
                cur["phases"] = {k: int(float(v)) for k, v in re.findall(r"(\w+)=(-?[\d.]+)", line)}
            elif cur is not None and line.startswith("  수:"):
                cur["counts"] = line[4:].strip()[:400]
            elif cur is not None and line.startswith("  설정:"):
                cur["settings"] = line[5:].strip()[:400]
            if want.search(line):
                extra.append(line[:400])
    r = {"files": [{"name": p.name, "kb": p.stat().st_size // 1024} for p in log_files(ctx["data"])], "runs": runs[-60:], "lines": extra[-200:]}
    lab.sum("■ 1. 최근 수집(app.log) — 단계별 초")
    for x in runs[-12:]:
        ph = {k: v / 1000 for k, v in (x.get("phases") or {}).items()}
        lab.sum(f"    {x['when']}  " + " · ".join(f"{k[:-3] if k.endswith('_ms') else k} {v:.0f}" for k, v in ph.items()))
    for key, name in (("캐시 저장 세부", "캐시 저장"), ("HTML 저장:", "HTML"), ("배포:", "배포"), ("빈칸 채우기:", "빈칸")):
        last = [x for x in extra if key in x][-2:]
        for x in last:
            lab.sum(f"    최근 {name}: {x.split(': ', 1)[-1][:170]}")
    if not runs:
        lab.sum("    '[수집 상세]' 줄이 없습니다 — 로그 원문은 zip 에 들어 있습니다")
    return r


# ── NAS 읽기 실험의 재료 나누기 ────────────────────────────────────────
class Feed:
    """Report 목록에서 **한 번도 안 쓴 것**만 나눠 준다 — 같은 파일을 두 번 읽으면 NAS · PC 가 기억하고 있어 빨라 보인다."""

    def __init__(self, reports, seed):
        self.by, self.inis, self.lock = collections.defaultdict(list), collections.defaultdict(collections.deque), threading.Lock()
        rnd = random.Random(seed)
        for r in reports:
            self.by[r["group"]].append(r)
        for v in self.by.values():
            rnd.shuffle(v)
        self.total = {g: len(v) for g, v in self.by.items()}
        self.keep = 0.0                      # 이만큼은 뒤 실험의 몫으로 남긴다(0.7 = 처음의 70%)

    def groups(self):
        return sorted(self.by, key=lambda g: -len(self.by[g]))

    def reports(self, group, n, lo=1, hi=99):
        """Report n장(Wafer 수가 lo~hi 인 것)."""
        got, keep = [], []
        with self.lock:
            src = self.by[group]
            while src and len(got) < n:
                r = src.pop()
                (got if lo <= len(r["wafers"]) <= hi else keep).append(r)
            src[:0] = keep
        return got

    def ini(self, group):
        """WaferInfo.ini 경로 하나(없으면 None) — 쓴 만큼만 줄어든다."""
        with self.lock:
            q = self.inis[group]
            if not q and len(self.by[group]) > self.keep * self.total.get(group, 0):
                q.extend(os.path.join(w, "WaferInfo.ini") for w in self.by[group].pop()["wafers"])
            return q.popleft() if q else None

    def report_file(self, group):
        """Report 파일 하나(없으면 None) — 그 Report 의 INI 들은 아직 안 읽었으니 `ini` 의 재료로 돌려 놓는다."""
        with self.lock:
            if len(self.by[group]) <= self.keep * self.total.get(group, 0):
                return None
            r = self.by[group].pop()
            self.inis[group].extend(os.path.join(w, "WaferInfo.ini") for w in r["wafers"])
            return r["path"]

    def left(self):
        return {g: len(v) for g, v in self.by.items()}


def arm_order(names, rounds):
    """실험 순서 — 앞으로 한 번, 뒤로 한 번(시간에 따른 네트워크 변화가 한쪽에만 몰리지 않게)."""
    out = []
    for i in range(rounds):
        out += list(names) if i % 2 == 0 else list(reversed(names))
    return out


def rate(v: dict) -> str:
    """요약 줄에 쓰는 '초당 n개 · 하나에 nms' — 못 잰 것은 그렇다고 적는다."""
    if not v["n"]:
        return "재지 못함(읽을 파일이 모자람)"
    return f"초당 {v['per_s']:>6}개 · 하나에 {v['p50_ms']}ms" + (f" · 실패 {v['errors']}" if v["errors"] else "") + (
        f" · 없는 파일 {v['missing']}" if v["missing"] > v["n"] * .1 else "")


def merge_arms(parts):
    """같은 방법의 여러 판 → 평균 속도(읽은 수 합 ÷ 걸린 시간 합)와 판마다의 값."""
    sec, n = sum(p["sec"] for p in parts), sum(p["n"] for p in parts)
    return {"per_s": round(n / max(sec, .01), 1), "n": n, "sec": round(sec, 1),
            "p50_ms": round(statistics.median([p["p50_ms"] for p in parts if p["p50_ms"] is not None] or [0]), 1),
            "errors": sum(p["errors"] for p in parts), "missing": sum(p["missing"] for p in parts), "rounds": parts}


def read_arm(nexts: dict, lanes: int, reader, sec: float) -> dict:
    """{줄 묶음: 다음 경로를 주는 함수} 를 묶음마다 `lanes` 줄로 `sec` 초 동안 읽는다."""
    m = Meter(time.perf_counter() + sec)

    def chain(nxt):
        def job():
            p = nxt()
            if p is None:
                return None
            m.read(reader, p)
            return [job]
        return job
    return m.result(run_pool({g: [chain(nxt) for _ in range(lanes)] for g, nxt in nexts.items()}, lanes, m))


LOGO = re.compile(rb"base64,[A-Za-z0-9+/=\s]{2000,}")


def report_shape(raw: bytes) -> dict:
    """Report 하나의 생김새 — 크기, 로고(base64)가 차지하는 곳, Wafer 표의 위치."""
    return {"bytes": len(raw), "logos": [m.span() for m in LOGO.finditer(raw)], "table_at": raw.lower().find(b"wafer id")}


def nas_read_skip_logo(logo_len: int, stat: dict):
    """Report 를 앞부분만 읽고, 로고 자리를 건너뛰어 나머지를 읽는다. 로고 길이가 다르면 통째로 다시 읽는다."""
    def read(path):
        gate(path)
        fd = os.open(path, _FLAGS)
        try:
            head = os.read(fd, 16384)
            at = head.find(b"base64,")
            if at < 0 or len(head) < 16384 or at + logo_len <= len(head):
                stat["no_logo"] = stat.get("no_logo", 0) + 1
                return head + _read_open_fd(fd), None
            os.lseek(fd, at + logo_len - 64, os.SEEK_SET)
            tail = _read_open_fd(fd)
            if not re.match(rb"[A-Za-z0-9+/=\s]{60,64}[\"')]", tail[:80]):       # 로고 끝이 여기가 아니다
                stat["mismatch"] = stat.get("mismatch", 0) + 1
                os.lseek(fd, 0, os.SEEK_SET)
                return _read_open_fd(fd), None
            stat["skipped"] = stat.get("skipped", 0) + 1
            return head + tail, None
        finally:
            os.close(fd)
    return read


def step_methods(lab: Lab, ctx: dict) -> dict:
    """2: 파일 하나를 여는 방법."""
    feed, sec = ctx["feed"], 6 * lab.scale
    feed.keep = 0.7
    closer = LateCloser()
    arms = {"앱 방식": nas_read_app, "크기 안 묻기": nas_read_nostat, "크기 안 묻기+닫기 미루기": nas_read_late(closer), "파이썬 open": nas_read_plain}
    got = collections.defaultdict(list)
    try:
        for a in arm_order(list(arms), 2):
            x = read_arm({g: (lambda g=g: feed.ini(g)) for g in feed.groups()}, 4, arms[a], sec)
            got[a].append(x)
            lab.say(f"  {a}: {rate(x)}")
    finally:
        closer.finish()
    r = {a: merge_arms(v) for a, v in got.items()}
    lab.sum("■ 2. 작은 파일(WaferInfo.ini) 하나 읽기 — NAS 마다 4개씩")
    for a, v in r.items():
        lab.sum(f"    {a:22} {rate(v)}")
    p = next((x.get("parts_p50_ms") for x in got["앱 방식"] if x.get("parts_p50_ms")), None)
    if p:
        lab.sum(f"    앱 방식 하나의 속: 열기 {p['open']} · 크기 {p['fstat']} · 읽기 {p['read']} · 닫기 {p['close']} ms")
    return {"ini": r, "report": report_methods(lab, feed, sec)}


def report_methods(lab: Lab, feed, sec: float) -> dict:
    """Report(HTML) 하나 — 통째로 ↔ 안에 박힌 로고 그림을 건너뛰고."""
    shapes = []
    for g in feed.groups()[:4]:
        for p in filter(None, (feed.report_file(g), feed.report_file(g))):
            try:
                shapes.append(report_shape(nas_read_app(p)[0]))
            except OSError as e:
                lab.note(f"Report 를 못 읽음({type(e).__name__})")
    r = {"shapes": shapes}
    lens = collections.Counter(b - a for s in shapes for a, b in s["logos"][:1])
    if not lens:
        lab.sum("    " + ("Report 안에 큰 그림이 없어 '로고 건너뛰기' 는 재지 않았습니다" if shapes else "Report 는 재지 못함(읽을 파일이 모자람)"))
        return r
    stat = {}
    arms = {"Report 통째": nas_read_app, "Report 로고 빼고": nas_read_skip_logo(lens.most_common(1)[0][0], stat)}
    got = collections.defaultdict(list)

    for a in arm_order(list(arms), 2):
        x = read_arm({g: (lambda g=g: feed.report_file(g)) for g in feed.groups()}, 4, arms[a], sec)
        got[a].append(x)
        lab.say(f"  {a}: {rate(x)}")
    r.update(arms={a: merge_arms(v) for a, v in got.items()}, skip=stat)
    for a, v in r["arms"].items():
        lab.sum(f"    {a:22} {rate(v)}")
    return r


def second_name(host: str):
    """같은 서버의 다른 이름 후보 — IP 로 붙어 있으면 이름을, 이름으로 붙어 있으면 IP 를."""
    out = []
    if re.fullmatch(r"[\d.]+", host):
        ok, got = run_limited(lambda: socket.gethostbyaddr(host), 8)
        if ok:
            out += [got[0], got[0].split(".")[0]]
    else:
        ok, got = run_limited(lambda: socket.gethostbyname(host), 8)
        if ok:
            out.append(got)
    return [x for x in dict.fromkeys(out) if x and x.lower() != host.lower()]


def step_parallel(lab: Lab, ctx: dict) -> dict:
    """3: 한 NAS 에 몇 개까지 동시에 / 두 이름."""
    feed, sec = ctx["feed"], 7 * lab.scale
    feed.keep = 0.4
    g = feed.groups()[0]
    r, got = {"nas": g}, collections.defaultdict(list)
    for n in arm_order([4, 8, 16, 32], 2):
        x = read_arm({g: lambda: feed.ini(g)}, n, nas_read_app, sec)
        got[n].append(x)
        lab.say(f"  {g} 에 {n}개씩: {rate(x)}")
    r["lanes"] = {str(n): merge_arms(v) for n, v in sorted(got.items())}
    lab.sum(f"■ 3. 한 NAS({g})에 동시에 몇 개 — 지금 앱(수집 창)은 4개")
    for n, v in r["lanes"].items():
        lab.sum(f"    {n:>3}개씩   {rate(v)}")
    # 두 번째 이름 — 서버 이름이 다르면 Windows 가 연결을 하나 더 만들 수 있다. 접근이 거절되면 거기서 끝(여러 번 두드리지 않는다).
    dev = next((d for d in ctx["devs"].values() if d["group"] == g and not d["kla"]), None)
    unc = to_unc(dev["path"]) if dev else ""
    sh = share_of(unc)
    r["alias"] = {"tried": []}
    if not sh:
        r["alias"]["skip"] = "UNC 를 알 수 없음"
        return r
    alias = None
    for name in second_name(sh[0])[:1]:                       # 후보 하나만 — 로그인 실패를 여러 번 만들지 않는다
        root2 = "\\\\" + name + unc[2 + len(sh[0]):]
        _extend_gate([root2])
        ok, v = run_limited(lambda p=root2: nas_mtime(p), 25)
        r["alias"]["tried"].append({"name": name, "ok": ok, "error": "" if ok else str(v)[:200]})
        alias = (name, root2) if ok else None
    if not alias:
        r["alias"]["skip"] = "쓸 수 있는 다른 이름이 없음"
        lab.sum("    두 이름으로 붙기: 쓸 수 있는 다른 이름이 없어 재지 못했습니다")
        return r
    swap = [(norm(d["path"]) + "\\", len(d["path"].rstrip("\\/")), to_unc(d["path"])) for d in ctx["devs"].values() if d["group"] == g]
    got = collections.defaultdict(list)

    def other(p):
        n = norm(p)
        for pre, cut, u in swap:
            s = share_of(u)
            if (n + "\\").startswith(pre) and s:
                return "\\\\" + alias[0] + u.rstrip("\\")[2 + len(s[0]):] + p[cut:]
        return p

    _extend_gate([other(d["path"]) for d in ctx["devs"].values() if d["group"] == g])
    for a in arm_order(["한 이름 32", "두 이름 16+16"], 2):
        nexts = {"a": lambda: feed.ini(g)}
        if a.startswith("두"):
            nexts["b"] = lambda: (lambda p: other(p) if p else None)(feed.ini(g))
        x = read_arm(nexts, 32 // len(nexts), nas_read_app, sec)
        got[a].append(x)
        lab.say(f"  {a}: {rate(x)}")
        if x["errors"] > 5:
            r["alias"]["skip"] = "두 번째 이름에서 실패가 나서 멈춤"
            break
    r["alias"]["arms"] = {a: merge_arms(v) for a, v in got.items()}
    for a, v in r["alias"]["arms"].items():
        lab.sum(f"    {a:12} {rate(v)}")
    return r


def _extend_gate(paths) -> None:
    """이미 허용된 장비 폴더의 **다른 이름**만 더한다."""
    global _GATE
    _GATE = tuple(sorted(set(_GATE) | {norm(p) + "\\" for p in paths}))


def wafer_param_paths(m: Meter, wdir: str):
    """파라미터 파일 목록 — 앱처럼 Wafer 폴더를 한 번, 하위 폴더를 한 번씩 나열해서 고른다."""
    top = {n.lower(): (n, d) for n, d, _t in m.list(nas_scandir, wdir)}
    out = [os.path.join(wdir, top[f.lower()][0]) for f in TOP_FILES if f.lower() in top and not top[f.lower()][1]]
    subs = [os.path.join(wdir, top[s.lower()][0]) for s in SUB_DIRS if s.lower() in top and top[s.lower()][1]]
    return out, subs


def sub_inis(m: Meter, sd: str):
    return [os.path.join(sd, n) for n, d, _t in m.list(nas_scandir, sd) if n.lower().endswith(".ini") and not d]


def job_seq(m: Meter, rep: dict, done: list):
    """지금 앱의 방식 — Report 하나를 한 줄이 처음부터 끝까지 차례로."""
    def go():
        rd = nas_read_app
        m.read(rd, rep["path"])
        for i, w in enumerate(rep["wafers"]):
            if m.over():
                return None
            m.read(rd, os.path.join(w, "WaferInfo.ini"))
            m.read(rd, os.path.join(w, "ScanLog.ini"))
            if i == 0:
                m.read(rd, os.path.join(w, "RecipesInfo.ini"))
                files, subs = wafer_param_paths(m, w)
                for p in files:
                    m.read(rd, p)
                for s in subs:
                    for p in sub_inis(m, s):
                        m.read(rd, p)
        done.append(1)
        return None
    return go


def job_flat(m: Meter, rep: dict, done: list):
    """잘게 나누기 — 같은 파일들을 하나하나 따로 줄에 넣는다. Report 를 읽자마자 그 Wafer 파일들이 한꺼번에 나간다."""
    rd = nas_read_app

    def one(p):
        return lambda: m.read(rd, p) and None

    def params(w):
        def go():
            files, subs = wafer_param_paths(m, w)
            return [one(p) for p in files] + [(lambda s=s: [one(p) for p in sub_inis(m, s)]) for s in subs]
        return go

    def go():
        m.read(rd, rep["path"])
        w0 = rep["wafers"][0]
        done.append(1)
        return ([one(os.path.join(w, f)) for w in rep["wafers"] for f in ("WaferInfo.ini", "ScanLog.ini")]
                + [one(os.path.join(w0, "RecipesInfo.ini")), params(w0)])
    return go


def job_next(m: Meter, feed, g: str, mk, done: list):
    """끝없이 이어지는 일 — Report 하나를 집어 하고, 다음 Report 를 다시 줄 끝에 세운다."""
    def go():
        x = feed.reports(g, 1)
        if not x:
            return None
        return (mk(m, x[0], done)() or []) + [go]
    return go


def step_split(lab: Lab, ctx: dict) -> dict:
    """4: 일 나누기 — 같은 일을 Report 단위로 / 파일 단위로."""
    feed, r = ctx["feed"], {}
    feed.keep = 0.0
    gs = [g for g in feed.groups() if len(feed.by[g]) >= 12]
    if not gs:
        raise RuntimeError("남은 Report 가 모자랍니다")
    # (가) 적은 일: NAS 마다 Report 2장 — '새 Report 가 조금' 인 평소 수집. 끝날 때까지의 시간을 잰다.
    arms = {"지금 방식 4줄": (job_seq, 4), "지금 방식 8줄": (job_seq, 8), "잘게 나눠 16줄": (job_flat, 16), "잘게 나눠 32줄": (job_flat, 32)}
    got = collections.defaultdict(list)
    for a in arm_order([x for x in arms if x != "지금 방식 8줄"], 3 if lab.scale >= 1 else 1):   # Report 2장이면 4줄이나 8줄이나 같다
        mk, lanes = arms[a]
        m, done = Meter(time.perf_counter() + 90), []
        jobs = {g: [mk(m, x, done) for x in feed.reports(g, 2, 6, 25)] for g in gs}
        x = m.result(run_pool(jobs, lanes, m))
        x["reports"], x["cut"] = sum(map(len, jobs.values())), m.over()          # cut = 90초에도 다 못 읽음
        got[a].append(x)
        lab.say(f"  Report {x['reports']}장 · {a}: {x['sec']}초(파일 {x['n']}개)")
    r["small"] = {a: merge_arms(v) for a, v in got.items()}
    # (나) 많은 일: 정해진 시간 동안 — 밀린 날 · 다시 읽기. 초당 몇 개를 읽나.
    sec, got = 12 * lab.scale, collections.defaultdict(list)
    for a in arm_order(list(arms), 2):
        mk, lanes = arms[a]
        m, done = Meter(time.perf_counter() + sec), []
        jobs = {g: [job_next(m, feed, g, mk, done) for _ in range(min(lanes, 8))] for g in gs}    # 잘게 나눌 때는 Report 8장이 늘 진행 중
        x = m.result(run_pool(jobs, lanes, m))
        x["reports"] = len(done)
        got[a].append(x)
        lab.say(f"  많은 일 · {a}: {rate(x)}")
    r["big"] = {a: merge_arms(v) for a, v in got.items()}
    r["groups"], r["left"] = gs, feed.left()
    lab.sum(f"■ 4. 일 나누기 — NAS {len(gs)}대를 동시에")
    lab.sum("    (가) 새 Report 가 적을 때(NAS 마다 2장) 다 읽기까지")
    for a, v in r["small"].items():
        s = [f"{p['sec']}초" + ("에도 못 끝냄" if p["cut"] else "") for p in v["rounds"]]
        lab.sum(f"        {a:14} {' · '.join(s)}   (파일 {v['n']}개, 초당 {v['per_s']}개)")
    lab.sum("    (나) 밀린 일이 많을 때 속도")
    for a, v in r["big"].items():
        lab.sum(f"        {a:14} {rate(v)}")
    return r


def day_pattern(d: dt.date) -> str:
    return f"*_{d.year % 100:02d}-{MONTHS[d.month - 1]}-{d.day:02d}_(*"


def list_today(ctx, days, lanes=4):
    """Camtek Report 폴더들을 이름 패턴으로 나열 → ({장비: {이름: 수정시각}}, {장비: [패턴마다 ms]}, 초)"""
    names, ms, m = {}, {}, Meter(time.perf_counter() + 150)
    jobs = collections.defaultdict(list)
    for d in ctx["devs"].values():
        if d["kla"]:
            continue

        def one(d=d):
            got, each = {}, []
            for day in days:
                t = time.perf_counter()
                for n, isdir, mt in nas_pattern(os.path.join(d["path"], d["report_dir"]), day_pattern(day)):
                    if not isdir and n.lower().endswith((".htm", ".html")):
                        got[n] = mt
                each.append(round((time.perf_counter() - t) * 1000))
            names[d["name"]], ms[d["name"]] = got, each
        jobs[d["group"]].append(one)
    sec = run_pool(jobs, lanes, m)
    errs = [e for x in m.all for e in x["errors"]]
    return names, ms, round(sec, 1), errs


def step_listing(lab: Lab, ctx: dict) -> dict:
    """5: 새 Report 찾기."""
    cam = [d for d in ctx["devs"].values() if not d["kla"]]
    r, mt, m = {}, {}, Meter(time.perf_counter() + 60)
    jobs = collections.defaultdict(list)
    for d in cam:                                            # 먼저 — 나열이 NAS 를 데워 놓기 전에
        def one(d=d):
            t = time.perf_counter()
            v = nas_mtime(os.path.join(d["path"], d["report_dir"]))
            mt[d["name"]] = {"ms": round((time.perf_counter() - t) * 1000, 1), "mtime": v}
        jobs[d["group"]].append(one)
    sec = run_pool(jobs, 4, m)
    r["folder_mtime"] = {"sec": round(sec, 2), "p50_ms": pct([v["ms"] for v in mt.values()], .5), "devices": len(mt),
                         "errors": [e for x in m.all for e in x["errors"]][:5]}
    lab.say(f"  폴더 수정시각만 {len(mt)}대: {sec:.1f}초")
    today = dt.date.today()
    days = [today + dt.timedelta(days=k) for k in (-2, -1, 0, 1)]     # 앱이 어제 수집했다면 묻는 네 날짜
    names, ms, sec, errs = list_today(ctx, days)
    ctx["names_before"], ctx["names_at"] = names, time.time()
    r["pattern"] = {"sec": sec, "devices": len(names), "found": sum(map(len, names.values())), "ms_by_device": ms,
                    "first_p50_ms": pct([v[0] for v in ms.values() if v], .5), "later_p50_ms": pct([x for v in ms.values() for x in v[1:]], .5),
                    "errors": errs[:5]}
    lab.say(f"  이름 패턴으로 나열 {len(names)}대: {sec}초")
    # 폴더 수정시각을 믿어도 되나 — 가장 새 Report 가 생긴 뒤로 폴더 시각이 따라 바뀌었나(2분 여유)
    ok = bad = 0
    gaps = {}
    for n, got in names.items():
        if got and n in mt:
            gap = mt[n]["mtime"] - max(got.values())
            gaps[n] = round(gap)
            ok, bad = ok + (gap >= -120), bad + (gap < -120)
    r["mtime_trust"] = {"ok": ok, "bad": bad, "gap_sec": gaps}
    lab.sum(f"■ 5. 새 Report 찾기(Camtek {len(cam)}대)")
    lab.sum(f"    지금: 이름 패턴 네 날짜 나열   {sec}초 (장비마다 첫 요청 {r['pattern']['first_p50_ms']}ms · 다음 {r['pattern']['later_p50_ms']}ms)")
    lab.sum(f"    폴더 수정시각만 물어보기       {r['folder_mtime']['sec']}초 — 새 Report 와 시각이 맞는 장비 {ok}대 · 안 맞는 장비 {bad}대")
    r["kla"] = kla_listing(lab, ctx)
    return r


def kla_listing(lab: Lab, ctx: dict) -> dict:
    """KLA: 날짜 폴더 → Lot 폴더 → Wafer 폴더. 날짜 폴더 나열이 알려 주는 Lot 폴더 수정시각으로 안 바뀐 Lot 을 건너뛸 수 있나."""
    out, m = {}, Meter(time.perf_counter() + 45 * max(lab.scale, .5))
    jobs = collections.defaultdict(list)
    for d in ctx["devs"].values():
        if not d["kla"]:
            continue

        def one(d=d):
            rec = out[d["name"]] = {"lots": 0, "listed": 0, "skippable": 0, "mismatch": 0, "lot_ms": []}
            t = time.perf_counter()
            dates = sorted(n for n, isdir, _t in nas_scandir(d["path"]) if isdir and re.match(r"^\d{4}-\d\d-\d\d$", n))
            rec["root_ms"], rec["dates"] = round((time.perf_counter() - t) * 1000), len(dates)
            for date in reversed(dates[-2:]):
                t = time.perf_counter()
                lots = [(n, mt) for n, isdir, mt in nas_scandir(os.path.join(d["path"], date)) if isdir]
                rec.setdefault("date_ms", []).append(round((time.perf_counter() - t) * 1000))
                rec["lots"] += len(lots)
                rec["skippable"] += sum(1 for _n, mt in lots if time.time() - mt > 6 * 3600)
                for n, mt in lots:
                    if m.over() or rec["listed"] >= 40:
                        break
                    t = time.perf_counter()
                    ws = [x for x in nas_scandir(os.path.join(d["path"], date, n)) if x[1]]
                    rec["lot_ms"].append(round((time.perf_counter() - t) * 1000))
                    rec["listed"] += 1
                    # Wafer 폴더 이름이 생긴 시각이다(2026-12-22-09-15_3) — Lot 폴더 시각이 그보다 이르면 시각을 믿을 수 없다
                    born = [x[0][:16] for x in ws if re.match(r"^\d{4}(-\d\d){4}_\d+$", x[0])]
                    if born and dt.datetime.strptime(max(born), "%Y-%m-%d-%H-%M").timestamp() > mt + 180:
                        rec["mismatch"] += 1
        jobs[d["group"]].append(one)
    if not jobs:
        return {}
    sec = run_pool(jobs, 4, m)
    for v in out.values():
        v["lot_p50_ms"] = pct(v.pop("lot_ms"), .5)
    tot = {k: sum(v[k] for v in out.values()) for k in ("lots", "listed", "skippable", "mismatch")}
    lab.say(f"  KLA 최근 두 날짜 {len(out)}대: {sec:.1f}초")
    lab.sum(f"    KLA {len(out)}대 최근 두 날짜: Lot 폴더 {tot['lots']}개 가운데 6시간 넘게 안 바뀐 것 {tot['skippable']}개(건너뛸 수 있는 몫) · "
            f"시각이 안 맞는 것 {tot['mismatch']}/{tot['listed']}개 · {sec:.1f}초")
    return {"sec": round(sec, 1), "devices": out, "total": tot, "errors": [e for x in m.all for e in x["errors"]][:5]}


def timed(fn):
    t = time.perf_counter()
    v = fn()
    return round((time.perf_counter() - t) * 1000), v


def write_local(path, data: bytes) -> None:
    """이 PC 임시 폴더에만 — 디스크까지 내려쓴다."""
    if share_of(to_unc(str(path))) or norm(path).startswith(_GATE or ("\0",)):
        raise RuntimeError(f"임시 폴더가 네트워크 위치입니다: {path}")
    with open(path, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def step_local(lab: Lab, ctx: dict) -> dict:
    """6: PC 안에서 하는 일 — 캐시 · HTML 을 통째로 ↔ 바뀐 것만."""
    r, tmp = {}, ctx["tmp"]
    cache = ctx.get("cache")
    lab.sum("■ 6. PC 안에서 하는 일")
    if cache:
        reps = cache.get("reports") or {}
        c = r["cache"] = {"mb": ctx["cache_mb"], "reports": len(reps), "loads_ms": ctx["cache_loads_ms"], "read_ms": ctx["cache_read_ms"]}
        c["dumps_ms"], text = timed(lambda: json.dumps(cache, ensure_ascii=False).encode("utf-8"))
        c["write_ms"], _ = timed(lambda: write_local(tmp / "c.json", text))
        c["check_ms"], _ = timed(lambda: json.loads((tmp / "c.json").read_bytes()))
        del text, _
        c["pickle_ms"], b = timed(lambda: pickle.dumps(cache, 5))
        c["pickle_mb"] = round(len(b) / 1e6, 1)
        c["pickle_loads_ms"], _ = timed(lambda: pickle.loads(b))
        c["marshal_ms"], b = timed(lambda: marshal.dumps(cache))
        c["marshal_loads_ms"], _ = timed(lambda: marshal.loads(b))
        del b, _
        lab.say(f"  캐시 통째 저장: 만들기 {c['dumps_ms']} + 쓰기 {c['write_ms']} + 검증 {c['check_ms']}ms")

        def full():
            db = sqlite3.connect(str(tmp / "c.db"))
            db.execute("create table r(k text primary key, v text)")
            db.executemany("insert into r values(?,?)", ((k, json.dumps(v, ensure_ascii=False)) for k, v in reps.items()))
            db.commit()
            db.close()

        def some():
            pick = list(reps.items())[-200:]
            db = sqlite3.connect(str(tmp / "c.db"))
            db.executemany("insert or replace into r values(?,?)", [(k, json.dumps(v, ensure_ascii=False)) for k, v in pick])
            db.commit()
            db.close()

        c["sqlite_first_ms"], _ = timed(full)
        c["sqlite_200_ms"], _ = timed(some)
        c["sqlite_mb"] = round((tmp / "c.db").stat().st_size / 1e6, 1)
        lab.say(f"  바뀐 Report 200장만 저장(SQLite): {c['sqlite_200_ms']}ms")
        lab.sum(f"    캐시 {c['mb']}MB · 통째 저장(지금) {(c['dumps_ms'] + c['write_ms'] + c['check_ms']) / 1000:.1f}초 ↔ 바뀐 200장만 저장(SQLite) {c['sqlite_200_ms'] / 1000:.2f}초")
        lab.sum(f"    캐시 읽기: JSON {c['loads_ms'] / 1000:.1f}초 ↔ pickle {c['pickle_loads_ms'] / 1000:.1f}초 ↔ marshal {c['marshal_loads_ms'] / 1000:.1f}초")
    html = ctx.get("html")
    if html and html.is_file():
        h = r["html"] = {}
        h["read_ms"], raw = timed(html.read_bytes)
        h["mb"] = round(len(raw) / 1e6, 1)
        for lv in (1, 6):
            h[f"gzip{lv}_ms"], z = timed(lambda lv=lv: gzip.compress(raw, lv))
            h[f"gzip{lv}_mb"] = round(len(z) / 1e6, 1)
            h[f"base64_{lv}_mb"] = round(len(base64.b64encode(z)) / 1e6, 1)
        h["write_ms"], _ = timed(lambda: write_local(tmp / "h.html", raw))
        lab.sum(f"    결과 HTML {h['mb']}MB: 압축 6단계 {h['gzip6_ms'] / 1000:.1f}초 → {h['gzip6_mb']}MB ↔ 1단계 {h['gzip1_ms'] / 1000:.1f}초 → {h['gzip1_mb']}MB · 이 PC 에 쓰기 {h['write_ms'] / 1000:.1f}초")
    blob = os.urandom(20_000_000)
    r["disk_20mb_ms"], _ = timed(lambda: write_local(tmp / "d.bin", blob))
    r["disk_small_200_ms"], _ = timed(lambda: [write_local(tmp / f"s{i}.bin", blob[:2000]) for i in range(200)])
    lab.sum(f"    이 PC 디스크: 20MB 쓰기 {r['disk_20mb_ms']}ms · 작은 파일 200개 {r['disk_small_200_ms']}ms(백신이 파일마다 검사하면 커집니다)")
    return r


# ── 7: 올리기(공유 폴더의 시험 폴더 안에만) ─────────────────────────────
class Refused(RuntimeError):
    """쓰면 안 되는 곳."""


def check_publish(target: str, devs) -> None:
    """장비 NAS 아래거나 장비 NAS 와 같은 공유면 Refused — 앱의 규칙(NAS 는 읽기만)과 같다."""
    if not target or not (os.path.isabs(target) or target.startswith("\\\\")):
        raise Refused(f"배포 폴더 경로가 아닙니다: {target}")
    tu = to_unc(target)
    ts = share_of(tu)
    ids = host_ids(ts[0]) if ts else set()
    seen = {}
    for d in devs:
        du = to_unc(d["path"])
        for a in (target, tu):
            for b in (d["path"], du):
                if (norm(a) + "\\").startswith(norm(b) + "\\"):
                    raise Refused(f"배포 폴더가 장비 폴더({d['name']}) 아래입니다: {target}")
        ds = share_of(du)
        if ts and ds and ds[1] == ts[1]:
            if ds[0] not in seen:
                seen[ds[0]] = bool(ids & host_ids(ds[0]))
            if seen[ds[0]]:
                raise Refused(f"배포 폴더가 장비 NAS({d['name']})와 같은 공유입니다: {tu}")


class Upload:
    """시험 폴더 하나 — 여기서 만든 파일만 쓰고, 여기서 만든 것만 지운다."""

    def __init__(self, target: str, tmp: Path):
        self.dir = os.path.join(target, LAB_DIR)
        self.tmp, self.made, self.n = tmp, set(), 0
        self.created = False

    def open(self):
        if not os.path.isdir(self.dir):
            os.mkdir(self.dir)
            self.created = True

    def path(self, tag: str) -> str:
        self.n += 1
        p = os.path.join(self.dir, f"lab_{os.getpid()}_{self.n}_{tag}")
        self.made.add(p)
        return p

    def drop(self):
        """만든 파일 지우기(임시 이름 포함) → 못 지운 것."""
        left = []
        for p in sorted(self.made):
            try:
                os.remove(p)
            except FileNotFoundError:
                pass
            except OSError as e:
                left.append(f"{p}: {e}")
                continue
            self.made.discard(p)
        return left

    def close(self):
        left = self.drop()
        if self.created and not left:
            try:
                os.rmdir(self.dir)
            except OSError as e:
                left.append(f"{self.dir}: {e}")
        return left


def up_app(u: Upload, src: Path, text: str):
    """앱 방식 — 공유 폴더의 임시 파일에 글로 쓰고 fsync, 이름 바꾸기."""
    dst, tmp = u.path("app.html"), u.path("app.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, dst)


def up_chunks(size):
    def go(u: Upload, src: Path, text: str):
        with open(src, "rb") as s, open(u.path("chunk.bin"), "wb", buffering=0) as f:
            while True:
                b = s.read(size)
                if not b:
                    break
                f.write(b)
    return go


def up_copyex(flags):
    def go(u: Upload, src: Path, text: str):
        dst = u.path("copy.bin")
        if not NT:
            shutil.copyfile(src, dst)
            return
        import ctypes
        from ctypes import wintypes as w

        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CopyFileExW.argtypes = [w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, w.DWORD]
        if not k.CopyFileExW(str(src), dst, None, None, None, flags):
            raise ctypes.WinError(ctypes.get_last_error())
    return go


def up_robocopy(u: Upload, src: Path, text: str):
    dst = os.path.join(u.dir, src.name)
    u.made.add(dst)
    code, out = run_cmd(["robocopy", str(src.parent), u.dir, src.name, "/J", "/R:0", "/W:0", "/NP", "/NJH", "/NJS"], 180)
    if code is None or code >= 8:
        raise RuntimeError(f"robocopy {code}: {out[-200:]}")


def _threads(jobs):
    errs = []

    def wrap(j):
        try:
            j()
        except Exception as e:  # noqa: BLE001 — 모아서 부르는 쪽에 올린다
            errs.append(e)

    ts = [threading.Thread(target=wrap, args=(j,), daemon=True) for j in jobs]
    for t in ts:
        t.start()
    if not join_all(ts, 180):
        raise TimeoutError("180초 안에 끝나지 않음")
    if errs:
        raise errs[0]


def up_ranges(n):
    """파일 하나를 n 토막으로 — 핸들 n개가 자기 자리만 동시에 쓴다."""
    def go(u: Upload, src: Path, text: str):
        dst, size = u.path("range.bin"), src.stat().st_size
        with open(dst, "wb") as f:
            f.truncate(size)
        step = size // n + 1

        def part(i):
            with open(src, "rb") as s, open(dst, "r+b", buffering=0) as f:
                s.seek(i * step)
                f.seek(i * step)
                left = min(step, size - i * step)
                while left > 0:
                    b = s.read(min(1 << 20, left))
                    if not b:
                        break
                    f.write(b)
                    left -= len(b)
        _threads([lambda i=i: part(i) for i in range(n)])
    return go


def up_files(n):
    """같은 양을 파일 n개로 나눠 동시에 — '월별 조각' 을 한꺼번에 올리는 모양."""
    def go(u: Upload, src: Path, text: str):
        data = src.read_bytes()
        step = len(data) // n + 1
        ps = [(u.path(f"part{i}.bin"), data[i * step:(i + 1) * step]) for i in range(n)]

        def one(p, b):
            with open(p, "wb", buffering=0) as f:
                f.write(b)
        _threads([lambda p=p, b=b: one(p, b) for p, b in ps])
    return go


def up_piece(size):
    """작은 조각 하나만 — '오늘 바뀐 것만' 올리는 모양."""
    def go(u: Upload, src: Path, text: str):
        with open(src, "rb") as s:
            b = s.read(size)
        with open(u.path("piece.bin"), "wb", buffering=0) as f:
            f.write(b)
    return go


def step_upload(lab: Lab, ctx: dict) -> dict:
    target = ctx["publish_dir"]
    r = {"target": target, "refused": ""}
    lab.sum("■ 7. 공유 폴더에 올리기")
    if not ctx["upload_ok"]:
        r["refused"] = "사용자가 건너뜀"
        lab.sum("    건너뛰었습니다")
        return r
    check_publish(target, ctx["devs"].values())
    if not os.path.isdir(target):
        raise RuntimeError(f"배포 폴더를 열 수 없습니다: {target}")
    free = shutil.disk_usage(target).free
    r["free_gb"] = round(free / 1e9, 1)
    if free < 500e6:
        raise RuntimeError("공유 폴더에 남은 용량이 500MB 보다 적어 쓰지 않습니다")
    u = Upload(target, ctx["tmp"])
    u.open()
    try:
        def blob(mb):
            text = base64.b64encode(os.urandom(int(mb * 750_000))).decode("ascii")   # 실제 배포판처럼 이미 압축된(더 줄지 않는) 글
            p = ctx["tmp"] / f"upload_{mb}.bin"
            p.write_bytes(text.encode("ascii"))
            return p, text
        src, text = blob(2)
        ms, _ = timed(lambda: up_app(u, src, text))
        u.drop()
        r["probe_2mb_ms"] = ms
        speed = 2 / max(ms / 1000, .01)                                               # MB/s
        mb = max(2, min(20, int(speed * 12 * lab.scale)))                             # 한 번에 12초 안쪽이 되는 크기(최대 20MB)
        src, text = blob(mb)
        r["mb"] = mb
        lab.say(f"  시험 크기 {mb}MB(먼저 2MB 가 {ms / 1000:.1f}초)")
        arms = {"앱 방식(지금)": up_app, "이진 1MB씩": up_chunks(1 << 20), "이진 8MB씩": up_chunks(8 << 20), "Windows 복사": up_copyex(0),
                "Windows 복사(버퍼 없이)": up_copyex(0x1000), "4토막 동시에": up_ranges(4), "파일 4개 동시에": up_files(4),
                "조각 1MB 하나만": up_piece(1_000_000), "조각 0.2MB 하나만": up_piece(200_000)}
        if NT:
            arms["robocopy /J"] = up_robocopy
        got, bad = collections.defaultdict(list), {}
        for a in arm_order(list(arms), 2):
            if a in bad:
                continue
            try:
                ms, _ = timed(lambda: arms[a](u, src, text))
                got[a].append(ms)
                lab.say(f"  {a}: {ms / 1000:.2f}초")
            except Exception as e:  # noqa: BLE001 — 그 방법만 뺀다
                bad[a] = f"{type(e).__name__}: {e}"[:300]
                lab.say(f"  {a}: 안 됨 — {bad[a][:100]}")
            u.drop()
        r["ms"], r["failed"] = dict(got), bad
        for a, v in got.items():
            lab.sum(f"    {a:20} {' · '.join(f'{x / 1000:.2f}초' for x in v)}" + (f"   ({mb}MB)" if "조각" not in a else ""))
        for a, e in bad.items():
            lab.sum(f"    {a:20} 안 됨: {e[:120]}")
    finally:
        r["left_behind"] = u.close()
        if r["left_behind"]:
            lab.note(f"시험 폴더에 못 지운 파일이 있습니다: {u.dir}")
    return r


def watch_result(lab: Lab, ctx: dict, w: Watcher) -> dict:
    """8: 알림이 실제로 온 장비 ↔ 그동안 새 Report 가 생긴 장비."""
    info = w.finish()
    r = {"devices": info, "opened": sum(1 for v in info.values() if v["open_ms"] is not None)}
    before = ctx.get("names_before") or {}
    today = dt.date.today()
    names, _ms, sec, errs = list_today(ctx, [today, today + dt.timedelta(days=1)])
    lo = ctx["watch_at"]
    new = {n: sum(1 for x, mt in got.items() if x not in before.get(n, {}) and mt >= lo) for n, got in names.items()}
    new = {n: c for n, c in new.items() if c}
    fired = {n for n, v in info.items() if v["fired"]}
    r.update(new_reports=new, fired=sorted(fired), both=sorted(fired & set(new)), missed=sorted(set(new) - fired),
             relist_sec=sec, watched_sec=round(time.time() - lo), errors=errs[:5])
    lab.sum(f"■ 8. 새 Report 알림({r['watched_sec']}초 동안, 장비 {len(info)}대 가운데 {r['opened']}대에 걸림)")
    lab.sum(f"    그동안 새 Report 가 생긴 장비 {len(new)}대 — 알림이 온 장비 {len(r['both'])}대 · 안 온 장비 {len(r['missed'])}대"
            + ("  (새 Report 가 없어 판정할 수 없음)" if not new else ""))
    return r


# ══════════════════════════════════════════════════════════════════════
#  준비 · 묶기 · 실행
# ══════════════════════════════════════════════════════════════════════
def prepare(lab: Lab, a) -> dict:
    ctx = {"data": data_folder(a.data), "devs": {}, "cache": None, "feed": None, "prefs": {}, "html": None, "report_dir": "Report",
           "scan_dir": "Scanresult", "publish_dir": "", "tmp": Path(tempfile.mkdtemp(prefix="aoi_speed_"))}
    if not ctx["data"]:
        lab.note("앱 데이터 폴더(%LOCALAPPDATA%\\AOI_Capacity)를 찾지 못했습니다 — 수집하던 PC · 계정에서 실행해 주세요(또는 --data 폴더)")
        return ctx
    lab.say(f"앱 데이터 폴더: {ctx['data']}")
    try:
        ctx["prefs"] = json.loads(read_text_any(ctx["data"] / "prefs.json"))
    except (OSError, ValueError) as e:
        lab.note(f"prefs.json 을 못 읽어 기본값으로 갑니다({type(e).__name__})")
    p = ctx["prefs"] if isinstance(ctx["prefs"], dict) else {}
    ctx["report_dir"], ctx["scan_dir"] = p.get("report_dir") or "Report", p.get("scan_dir") or "Scanresult"
    ctx["publish_dir"] = a.target or str(p.get("publish_dir", PUBLISH_DEFAULT) or "")
    ctx["html"] = Path(p.get("output_dir") or ctx["data"]) / "AOI_capacity.html"
    try:
        for d in read_devices(ctx["data"] / "devices.csv"):
            d["group"] = group_of(d["path"])
            ctx["devs"][d["key"]] = d
    except OSError as e:
        lab.error("devices.csv 읽기", e)
    set_gate([d["path"] for d in ctx["devs"].values()])
    resolve_dirs(lab, ctx)
    lab.say(f"장비 {len(ctx['devs'])}대 · NAS {len({d['group'] for d in ctx['devs'].values()})}곳")
    cf = ctx["data"] / "aoi_cache.json"
    if cf.is_file():
        try:
            ctx["cache_mb"] = round(cf.stat().st_size / 1e6, 1)
            ctx["cache_read_ms"], raw = timed(cf.read_bytes)
            ctx["cache_loads_ms"], ctx["cache"] = timed(lambda: json.loads(raw))
            reps = reports_from_cache(ctx["cache"], ctx["devs"])
            seed = int(time.time())
            ctx["feed"] = Feed(reps, seed) if reps else None
            lab.res["material"] = {"seed": seed, "reports": len(reps), "wafers": sum(len(x["wafers"]) for x in reps),
                                   "by_nas": ctx["feed"].total if ctx["feed"] else {}}
            lab.say(f"캐시 {ctx['cache_mb']}MB — 다시 읽어 볼 Report {len(reps)}장")
        except Exception as e:  # noqa: BLE001 — 캐시가 없어도 나머지 실험은 돈다
            lab.error("캐시 읽기", e)
    return ctx


def ask_upload(lab: Lab, ctx: dict, a) -> bool:
    if a.no_upload or not ctx["publish_dir"]:
        return False
    try:
        check_publish(ctx["publish_dir"], ctx["devs"].values())
    except Refused as e:
        lab.note(f"올리기 실험은 하지 않습니다 — {e}")
        return False
    if a.yes_upload:
        return True
    print()
    print("  '올리기' 실험은 아래 공유 폴더 안에 시험 폴더를 만들어 가짜 파일을 썼다가 지웁니다.")
    print("  이미 올라가 있는 배포 파일은 건드리지 않습니다.")
    print(f"    {os.path.join(ctx['publish_dir'], LAB_DIR)}")
    while True:
        try:
            s = input("  진행할까요? (y = 예 / n = 이 실험만 건너뛰기): ").strip().lower()
        except EOFError:
            return False
        if s in ("y", "yes", "ㅛ", "예", "네"):
            return True
        if s in ("n", "no", "ㅜ", "아니오"):
            return False


def make_zip(lab: Lab, ctx: dict, out_dir: Path) -> Path:
    """결과 + 앱 로그 → zip 하나(이 PC 에)."""
    lab.res["finished"] = dt.datetime.now().isoformat(timespec="seconds")
    lab.res["total_sec"] = round(time.perf_counter() - lab.t0)
    dst = out_dir / f"AOI_속도실험_결과_{dt.datetime.now():%Y%m%d_%H%M%S}.zip"
    logs = []
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        if ctx.get("data"):
            want = log_files(ctx["data"]) + [p for p in (ctx["data"] / "prefs.json", ctx["data"] / "devices.csv") if p.is_file()]
            for p in want:
                try:
                    z.writestr(f"앱로그/{p.name}", p.read_bytes())
                    logs.append(p.name)
                except OSError as e:
                    lab.error(f"로그 담기 {p.name}", e)
            try:                                              # 데이터 자체는 담지 않고 크기 · 시각만
                lab.res["data_files"] = [{"name": p.name, "mb": round(p.stat().st_size / 1e6, 2), "mtime": round(p.stat().st_mtime)}
                                         for p in sorted(ctx["data"].iterdir()) if p.is_file()]
            except OSError as e:
                lab.error("데이터 폴더 크기", e)
        lab.res["logs"] = logs
        z.writestr("결과.json", json.dumps(lab.res, ensure_ascii=False, indent=1, default=str))
        z.writestr("요약.txt", "\ufeff" + "\r\n".join(lab.summary + [""] + [f"오류 {e['where']}: {e['error']}" for e in lab.res["errors"]]))
        z.writestr("진행.txt", "\ufeff" + "\r\n".join(lab.lines))
    return dst


def result_folder(arg: str, devs) -> Path:
    """결과 zip 을 둘 곳 — 이 파일 옆. 네트워크 위치거나 쓸 수 없으면 바탕 화면 · 임시 폴더."""
    for c in (arg, Path(__file__).resolve().parent, Path.home() / "Desktop", Path.home(), tempfile.gettempdir()):
        if not c:
            continue
        c = Path(c)
        if share_of(to_unc(str(c))) or any((norm(c) + "\\").startswith(norm(d["path"]) + "\\") for d in devs):
            continue
        try:
            with tempfile.TemporaryFile(dir=c):
                return c
        except OSError:
            continue
    raise RuntimeError("결과를 저장할 폴더가 없습니다")


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="AOI 속도 실험")
    ap.add_argument("--data", default="", help="앱 데이터 폴더(기본: %%LOCALAPPDATA%%\\AOI_Capacity)")
    ap.add_argument("--out", default="", help="결과 zip 을 둘 폴더(기본: 이 파일 옆)")
    ap.add_argument("--target", default="", help="올리기를 시험할 공유 폴더(기본: 앱에 설정된 배포 폴더)")
    ap.add_argument("--quick", action="store_true", help="절반 시간으로 짧게")
    ap.add_argument("--no-upload", action="store_true", help="공유 폴더에 쓰는 실험 건너뛰기")
    ap.add_argument("--yes-upload", action="store_true", help="올리기 실험을 묻지 않고 진행")
    ap.add_argument("--no-pause", action="store_true", help="끝나고 Enter 를 기다리지 않기")
    ap.add_argument("--scale", type=float, default=1.0, help=argparse.SUPPRESS)
    return ap.parse_args(argv)


def main(argv=None) -> int:
    a = parse_args(argv)
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(errors="replace")
    lab = Lab(0.5 if a.quick else a.scale)
    print("AOI 속도 실험 — 10~15분쯤 걸립니다. 앱에서 수집 중이면 끝난 뒤에 시작하세요.")
    print("장비 NAS 는 읽기만 합니다. 중간에 Ctrl+C 를 누르면 그때까지의 결과로 zip 을 만듭니다.\n")
    ctx = prepare(lab, a)
    out_dir = result_folder(a.out, ctx["devs"].values())
    rc, watcher, dst = 0, None, None
    try:
        ctx["upload_ok"] = ask_upload(lab, ctx, a)

        def step(no, title, fn, need=True, why=""):
            if not need:
                lab.note(f"[{no}] {title} — 건너뜀: {why}")
                return
            lab.say(f"[{no}/8] {title}")
            t = time.perf_counter()
            try:
                lab.res["steps"][str(no)] = {"title": title, **(fn(lab, ctx) or {})}
            except Exception as e:  # noqa: BLE001 — 실험 하나가 실패해도 나머지는 돈다
                lab.error(title, e)
            finally:
                lab.res["steps"].setdefault(str(no), {"title": title})["step_sec"] = round(time.perf_counter() - t, 1)
                lab.sum()

        has, none = bool(ctx["feed"]), "캐시에 다시 읽어 볼 Report 가 없습니다"
        cam = [d for d in ctx["devs"].values() if not d["kla"]]
        step(0, "환경", step_env)
        step(1, "지난 수집 로그", step_logs)
        step(2, "파일 하나 읽기", step_methods, has, none)
        step(3, "동시에 몇 개", step_parallel, has, none)
        step(4, "일 나누기", step_split, has, none)
        step(5, "새 Report 찾기", step_listing, bool(ctx["devs"]), "장비 목록이 없습니다")
        if NT and cam:
            ctx["watch_at"] = time.time()
            watcher = Watcher([(d["name"], os.path.join(d["path"], d["report_dir"])) for d in cam])
            watcher.start()
        step(6, "PC 안에서 하는 일", step_local)
        step(7, "공유 폴더에 올리기", step_upload)
        step(8, "새 Report 알림", lambda lb, c: watch_result(lb, c, watcher), watcher is not None, "Windows 에서만 됩니다")
    except KeyboardInterrupt:
        lab.note("Ctrl+C — 여기까지의 결과로 zip 을 만듭니다")
        rc = 1
    finally:
        if watcher:
            watcher.stop.set()
        dst = make_zip(lab, ctx, out_dir)
        shutil.rmtree(ctx["tmp"], ignore_errors=True)
    print("\n" + "\n".join(lab.summary + [f"! {e['where']}: {e['error']}" for e in lab.res["errors"]]))
    print(f"\n끝났습니다({lab.res['total_sec']}초). 이 파일을 그대로 보내 주세요:\n  {dst}")
    if NT and not a.no_pause:
        try:
            subprocess.Popen(["explorer", f"/select,{dst}"])
        except OSError:
            print("  (폴더를 자동으로 열지 못했습니다 — 위 경로를 열어 주세요)")
    return rc


if __name__ == "__main__":
    code = 2
    try:
        code = main()
    except SystemExit as e:
        code = int(e.code or 0)
    except BaseException:  # noqa: BLE001 — 더블클릭하면 창이 바로 닫혀 이유를 못 본다
        traceback.print_exc()
    if "--no-pause" not in sys.argv and sys.stdin and sys.stdin.isatty():
        try:
            input("\nEnter 를 누르면 닫힙니다…")
        except (EOFError, KeyboardInterrupt):
            pass
    sys.stdout.flush()
    os._exit(code)                      # 대답 없는 NAS 를 기다리는 스레드가 남아 있어도 끝낸다
