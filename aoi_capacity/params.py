"""레시피 파라미터(10/11, D89) — Lot 마다 첫 Wafer 폴더의 카메라 레시피 파일을 읽어 두고, 결과 HTML 의 '파라미터' 탭이 장비끼리 비교한다.

읽기(수집 스레드에서, NAS 읽기만):
  INI 를 찾은(EXACT) **첫 Wafer 폴더 안만** 본다 — 맨 위 한 번 나열 + 하위 폴더 `Zones` · `Recipe2-Zones` · `TrainData` 나열(재귀 아님, 규칙 4 —
  Wafer 폴더는 Report 로 계산한 정확 경로다). 결과 · 이미지 · 장비 고정 파일(EquipmentInfo 따위)은 열지 않는다.
보관(메인 스레드, 캐시 `params`):
  파일마다 파싱해 **측정값(Wafer 마다 바뀌는 키)을 뺀** 정규화 글로 바꾸고 그 해시로 한 번만 둔다(`blobs`) — 같은 설정이면 Lot 이 몇 개든 늘지 않는다.
  Report 마다 스냅숏 `{dev, job, setup, t, report, f: {파일: 해시}, rn: [레시피 이름]}`.
HTML(`build_meta`, v3 12/12):
  Job 마다 **모든 스냅숏**(LOT 한 번)과 그 설정 변형을 묶어 그룹 · Zone · 키 순서대로, 값은 기준값 + 다른 변형만, 바뀐 이력(`h`) —
  화면이 장비별 최신 · 한 장비의 LOT 들 · 같은 LOT 의 장비들 · 직접 고른 LOT 들을 골라 비교한다.
"""
from __future__ import annotations

import base64
import functools
import collections
import gzip
import hashlib
import json
import os
import re
from typing import Dict, Iterable, List, Optional, Tuple

from . import nas_guard
from .utils.soft_fail import soft_fail

#: Wafer 폴더 맨 위에서 읽는 파일(대소문자 무시). MultiRecipe · Zones.ini · Recipe2-Zones.ini 는 화면에 그리지 않고 레시피 이름 · Zone 순서에만 쓴다.
TOP_FILES = ("Recipe.ini", "RTP.txt", "GlobalRTP.ini", "DefectsClustering.ini", "AlignRtp.ini", "Params_AlignRTP.ini",
             "OpticPreset.ini", "Recipe2-OpticPreset.ini", "OpticsPreset.ini", "Recipe2-OpticsPreset.ini",
             "Params_SystemInfo.ini", "Params_WaferInfo.ini", "WaferType.ini", "MultiRecipe.ini", "Zones.ini", "Recipe2-Zones.ini")
#: 멀티 스캔 레시피 수 상한 — 레시피 3 이상(`Recipe3-Zones/` · `Recipe3-OpticPreset.ini` …, 12/11 x10 누락)도 같은 이름 규칙으로 읽는다.
MAX_RECIPES = 6
TOP_FILES += tuple(f"Recipe{n}-{f}.ini" for n in range(3, MAX_RECIPES + 1) for f in ("Zones", "OpticPreset", "OpticsPreset"))
#: 하위 폴더 — 그 안의 *.ini 만(한 단계).
SUB_DIRS = ("Zones", "Recipe2-Zones") + tuple(f"Recipe{n}-Zones" for n in range(3, MAX_RECIPES + 1)) + ("TrainData",)
#: Zone 파일이 들어 있는 하위 폴더 접두(레시피 1 · 2 · 3 …) — 레시피 번호 순.
ZONE_PRES = ("Zones/", "Recipe2-Zones/") + tuple(f"Recipe{n}-Zones/" for n in range(3, MAX_RECIPES + 1))
FOCUS_REL = "FocusMapping/FocusMapping.ini"
#: 그리지 않는 키(어느 파일이든) — 카메라 마지막 위치 · 레시피 이름 칸.
SKIP_KEYS = {"lastcam", "lastcamzoom", "recipe name"}
#: 측정값 — 같은 장비 · 같은 Job 의 이어진 Lot 사이에서 거의 늘 바뀌는 키(30일 로그 2,159쌍으로 확인, 10/11). `상대 경로/섹션/키` 에 맞춘다.
#: 설정이 아니라서 비교하면 모든 장비가 '다름' 이 되고, 보관하면 Lot 마다 새 스냅숏이 생긴다. 레시피 · 장비와 같이 바뀌는 것(TrainData Step · Size,
#: ExtraScanLength, NominalHeight)은 설정으로 남긴다.
MEASURE_RE = re.compile("|".join((
    r"^(Params_AlignRTP|AlignRtp)\.ini/.*/Rotate_Wafer$",
    r"^(Recipe\d+-)?Optics?Preset\.ini/.*/(FocusPosAboveChuck|Zwafer|LightSrc(Ref|Dif|Dif2)_NominalGL|Id)$",
    r"^Params_SystemInfo\.ini/.*/(DistortionPath|GainPath|OffsetPath|LastModifyTime)$",
    r"^Params_WaferInfo\.ini/.*/ScanResultsPath$",
    r"^TrainData/.*/ChuckPos[XY]$",
    r"^(Recipe\d+-)?Zones\.ini/MskPixelCount/",
)), re.I)
#: 그룹(화면 순서) — (이름, 파일 판정, 접힘). Zones 두 그룹의 이름은 레시피 이름으로 바꾼다(`zone_group_name`).
GROUPS: Tuple[Tuple[str, object, bool], ...] = (
    ("Recipe 동작", lambda r: r == "Recipe.ini", False),
    ("검출 (RTP)", lambda r: r == "RTP.txt", False),
    ("Zones", lambda r: r.startswith("Zones/"), False),
    ("Zones (Recipe 2)", lambda r: r.startswith("Recipe2-Zones/"), False),
    ("Zones (Recipe 3)", lambda r: r.startswith("Recipe3-Zones/"), False),
    ("Zones (Recipe 4)", lambda r: r.startswith("Recipe4-Zones/"), False),
    ("Zones (Recipe 5)", lambda r: r.startswith("Recipe5-Zones/"), False),
    ("Zones (Recipe 6)", lambda r: r.startswith("Recipe6-Zones/"), False),
    ("Global RTP", lambda r: r in ("GlobalRTP.ini", "DefectsClustering.ini"), False),
    ("Focus · Alignment", lambda r: r in (FOCUS_REL, "AlignRtp.ini", "Params_AlignRTP.ini"), True),
    ("광학", lambda r: re.fullmatch(r"(Recipe\d+-)?Optics?Preset\.ini", r) is not None, True),
    ("System", lambda r: r in ("Params_SystemInfo.ini", "Params_WaferInfo.ini", "WaferType.ini"), True),
    ("Teaching", lambda r: r.startswith("TrainData/"), True),
)
#: 장비마다 다른 것이 정상인 그룹 — 다른 칸만 HTML 에 담는다(크기).
DEVICE_GROUPS = {"광학", "System", "Teaching"}
#: Recipe.ini 의 Every 값 — 숫자 대신 글자로(사용자 10/11 Q10). collect.EVERY_LABELS 와 같은 표.
EVERY_KEYS = {"cleanreferenceevery", "autofocusevery"}
EVERY_LABELS = {"1": "None", "2": "Lot", "3": "Wafer"}
SEP = "\x1f"
UNIT_RE = r"[A-Za-z%µ°/.²]{1,12}"


# ───────────────────────────────────────────────────────── 읽기(NAS, 스레드)
def read_wafer_files(wdir: str) -> Dict[str, bytes]:
    """Wafer 폴더 하나(정확 경로)에서 파라미터 파일 바이트 — {상대 경로(/): 바이트}. 읽기 전용, 재귀 없음."""
    out: Dict[str, bytes] = {}
    with nas_guard.scandir(wdir) as it:
        top = {e.name.lower(): (e.name, e.is_dir()) for e in it}
    for name in TOP_FILES:
        hit = top.get(name.lower())
        if hit and not hit[1]:
            try:
                out[name] = nas_guard.read_bytes(os.path.join(wdir, hit[0]))
            except OSError as e:                 # 그 파일만 빠진다 — 파라미터 탭이 비어 보일 수 있어 센다
                soft_fail("params.read_file", e, name)
    for sub in SUB_DIRS:
        hit = top.get(sub.lower())
        if not (hit and hit[1]):
            continue
        sd = os.path.join(wdir, hit[0])
        try:
            with nas_guard.scandir(sd) as it:
                names = sorted(e.name for e in it if e.name.lower().endswith(".ini") and e.is_file())
        except OSError as e:
            soft_fail("params.list_subdir", e, sub)
            continue
        for n in names:
            try:
                out[f"{sub}/{n}"] = nas_guard.read_bytes(os.path.join(sd, n))
            except OSError as e:
                soft_fail("params.read_file", e, f"{sub}/{n}")
    hit = top.get("focusmapping")
    if hit and hit[1]:
        try:
            out[FOCUS_REL] = nas_guard.read_bytes(os.path.join(wdir, hit[0], "FocusMapping.ini"))
        except OSError as e:
            soft_fail("params.read_file", e, FOCUS_REL)
    return out


def decode(b: bytes) -> str:
    """레시피 파일은 한글 Windows 에서 쓴 ANSI(cp949) — 잘못된 바이트는 대체 문자로."""
    return b.decode("cp949", "replace").replace("\r\n", "\n").replace("\r", "\n")


# ───────────────────────────────────────────────────────── 파싱 · 정규화
def _split_comment(v: str) -> Tuple[str, str]:
    m = re.search(r"\s+;", v)
    if m:
        return v[:m.start()].strip(), v[m.end():].strip()
    return v.strip(), ""


def parse_ini(text: str) -> List[Tuple[str, str, str, str]]:
    """→ [(섹션, 키, 값, 주석)] 파일 순서."""
    out, sec = [], ""
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in ";#":
            continue
        if line.startswith("[") and "]" in line:
            sec = line[1:line.index("]")]
            continue
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        v, n = _split_comment(v)
        out.append((sec, k.strip(), v, n))
    return out


def parse_rtp(text: str) -> List[Tuple[str, str, str, str, str]]:
    """RTP.txt → [(Zone, 알고리즘, 키, 값, 주석)] — `Alg=` 줄이 그 아래 키들의 알고리즘."""
    out, zone, alg = [], "", ""
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in ";#":
            continue
        if line.startswith("[") and "]" in line:
            zone, alg = line[1:line.index("]")], ""
            continue
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v, n = _split_comment(v)
        if k == "Alg":
            alg = v
            continue
        n = re.sub(r"~\d+\s*\)?\s*$", "", n.strip())
        if n.startswith("("):
            n = n[1:].rstrip(")").strip()
        out.append((zone, alg, k, v, n))
    return out


def _keep(rel: str, sec: str, key: str) -> bool:
    if key.lower() in SKIP_KEYS:
        return False
    return not MEASURE_RE.search(f"{rel}/{sec}/{key}")


def normalize(rel: str, data: bytes) -> str:
    """파일 하나 → 정규화 글(줄마다 `섹션␟알고리즘␟키␟값␟주석`, 측정값 · 그리지 않는 키 제외). 같은 설정이면 같은 글."""
    text = decode(data)
    lines = []
    if rel == "RTP.txt":
        for zone, alg, k, v, n in parse_rtp(text):
            if _keep(rel, zone, k):
                lines.append(SEP.join((zone, alg, k, v, n)))
    else:
        for sec, k, v, n in parse_ini(text):
            if _keep(rel, sec, k):
                lines.append(SEP.join((sec, "", k, v, n)))
    return "\n".join(lines)


def recipe_names(multi: str) -> List[str]:
    """정규화한 MultiRecipe.ini → [레시피 1, 레시피 2 …] (`recipe_n=-1,PI_Bubble,…` 의 둘째 칸)."""
    got = {}
    for line in multi.splitlines():
        f = line.split(SEP)
        if len(f) >= 4:
            m = re.fullmatch(r"recipe_(\d+)", f[2], re.I)
            if m:
                parts = f[3].split(",")
                if len(parts) > 1 and parts[1].strip():
                    got[int(m.group(1))] = parts[1].strip()
    return [got[k] for k in sorted(got)]


def zone_order(zones_ini: str) -> List[str]:
    """정규화한 Zones.ini → [ALGName] 의 Zone 이름 순서."""
    return [f[3] for f in (ln.split(SEP) for ln in zones_ini.splitlines()) if len(f) >= 4 and f[0] == "ALGName"]


def snapshot(raw: Dict[str, bytes]) -> Dict[str, str]:
    """{상대 경로: 바이트} → {상대 경로: 정규화 글} (빈 파일은 뺀다)."""
    out = {}
    for rel, b in raw.items():
        norm = normalize(rel, b)
        if norm:
            out[rel] = norm
    return out


def blob_key(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


# ───────────────────────────────────────────────────────── 캐시 보관(메인 스레드)
def empty_store() -> dict:
    return {"v": 1, "blobs": {}, "snaps": {}}


def put(store: dict, key: str, *, dev: str, job: str, setup: str, t: str, report: str, files: Dict[str, str]) -> bool:
    """스냅숏 하나를 넣는다(같은 키 · 같은 내용이면 그대로) → 바뀌었으면 True."""
    blobs, snaps = store.setdefault("blobs", {}), store.setdefault("snaps", {})
    f = {}
    for rel, text in sorted(files.items()):
        h = blob_key(text)
        blobs.setdefault(h, text)
        f[rel] = h
    rn = recipe_names(files.get("MultiRecipe.ini", ""))
    snap = {"dev": dev, "job": job, "setup": setup, "t": t, "report": report, "f": f, "rn": rn}
    if snaps.get(key) == snap:
        return False
    snaps[key] = snap
    return True


def prune_blobs(store: dict) -> None:
    """어느 스냅숏도 가리키지 않는 글을 지운다."""
    used = {h for s in store.get("snaps", {}).values() for h in s.get("f", {}).values()}
    for h in [h for h in store.get("blobs", {}) if h not in used]:
        del store["blobs"][h]


# ───────────────────────────────────────────────────────── HTML 용 묶음
@functools.lru_cache(maxsize=1 << 16)
def _canon(v: str) -> str:
    try:
        return "n:" + repr(round(float(v), 9))
    except (TypeError, ValueError):
        return "s:" + (v or "").strip()


def split_unit(key: str, note: str) -> Tuple[str, str]:
    """`Threshold[um]` · `Size (um)` → ('Threshold', 'um'); 주석의 `[um]` 도 단위로."""
    unit, name = "", key
    m = re.search(r"[_\s]*[\[(](" + UNIT_RE + r")[\])]$", key)
    if m:
        unit, name = m.group(1), key[:m.start()].rstrip("_ ")
    if not unit and note:
        m = re.search(r"\[(" + UNIT_RE + r")\]", note)
        if m:
            unit = m.group(1)
    return name or key, unit


def _ounion(lists: Iterable[List]) -> List:
    """순서 있는 합집합 — 첫 목록 순서를 지키고 새 항목은 앞 항목 바로 뒤에(앞 항목이 없으면 맨 앞). 연결 목록이라 선형."""
    HEAD, END = object(), object()                     # 항목에 None 이 있을 수 있다(알고리즘 없는 섹션)
    nxt: Dict = {HEAD: END}
    for lst in lists:
        prev = HEAD
        for x in lst:
            if x not in nxt:
                nxt[x], nxt[prev] = nxt[prev], x
            prev = x
    out, cur = [], nxt[HEAD]
    while cur is not END:
        out.append(cur)
        cur = nxt[cur]
    return out


@functools.lru_cache(maxsize=4096)
def _group_of(rel: str) -> Optional[Tuple[int, str, bool]]:
    for i, (name, match, fold) in enumerate(GROUPS):
        if match(rel):
            return i, name, fold
    return None


def _add(g: "collections.OrderedDict", file, zone, alg, k, v, n) -> None:
    """`_struct` 의 한 줄 넣기 — {(파일, zone 소문자): {zone, algs: {alg: {키 식별: (키, 값, 주석)}}}}. 같은 키가 겹치면 #2 · #3."""
    z = g.setdefault((file, (zone or "").lower()), {"zone": zone, "algs": collections.OrderedDict()})
    a = z["algs"].setdefault(alg, collections.OrderedDict())
    ident, i = k, 2
    while ident in a:
        ident, i = f"{k}#{i}", i + 1
    a[ident] = (k, v, n)


def _file_part(rel: str, text: str):
    """파일 하나가 `_struct` 에 보태는 몫 — (그룹 번호, zone 파일이면 그 접두 · 아니면 None, zone 이름, 넣을 줄들, 그 파일만으로 만든 묶음).
    그룹이 없는 파일은 None. 묶음은 여러 변형이 **나눠 쓰므로 고치지 않는다**(`_struct` 가 겹칠 때만 사본을 만든다)."""
    g = _group_of(rel)
    if g is None:
        return None
    gi = g[0]
    rows = [r for r in (ln.split(SEP) for ln in text.splitlines()) if len(r) == 5]
    pre = next((p for p in ZONE_PRES if rel.startswith(p)), None)
    if pre:
        zn = next((r[3] for r in rows if r[0] == "General" and r[2] == "ZoneName"), None) or os.path.splitext(rel[len(pre):])[0]
        ops = [(pre + "*.ini", zn, sec, k, v, n) for sec, _alg, k, v, n in rows if not (sec == "General" and k == "ZoneName")]
    else:
        zn = None
        base = os.path.basename(rel)
        ops = [(base, sec, alg or None, k, v, n) for sec, alg, k, v, n in rows]
    own: collections.OrderedDict = collections.OrderedDict()
    for op in ops:
        _add(own, *op)
    return gi, pre, zn, ops, own


def _struct(files: Dict[str, str], parts: Optional[dict] = None) -> Dict[int, "collections.OrderedDict"]:
    """장비 하나의 스냅숏 → {그룹 번호: {(파일, zone 소문자): {zone, algs: {alg: {키 식별: (키, 값, 주석)}}}}}.

    12/21: 파일마다의 몫(`_file_part`)을 `parts`({(파일, 글): 몫})에 기억해 변형끼리 나눠 쓴다 — v3(12/18)은 Job 의 모든 변형을 펴므로
    같은 파일을 변형 수만큼 다시 펴던 것이 수집 끝 화면 만들기를 느리게 했다. 다른 파일과 같은 (파일, zone) 칸에 겹칠 때만 그 칸을 복사해
    예전과 같은 순서로 한 줄씩 넣는다 — 결과는 예전 `_struct` 와 같다(시험 `test_params.py`)."""
    parts = {} if parts is None else parts
    G: Dict[int, collections.OrderedDict] = {i: collections.OrderedDict() for i in range(len(GROUPS))}
    order = {pre: [z.lower() for z in zone_order(files.get("Zones.ini" if pre == "Zones/" else pre.replace("/", ".ini"), ""))]
             for pre in ZONE_PRES}
    owned = set()                                       # 이 스냅숏이 복사해 고쳐도 되는 칸(나눠 쓰는 몫이 아닌 것)

    def merge(gi: int, ops: list, own: dict) -> None:
        g = G[gi]
        if not any(key in g for key in own):
            g.update(own)                               # 겹치지 않으면 몫을 그대로(나눠 씀) — 가장 흔한 길
            return
        for key, z in list(g.items()):                  # 겹친다 — 이 그룹에서 나눠 쓰던 칸을 사본으로 바꾸고 한 줄씩(예전과 같은 순서)
            if (gi, key) not in owned and key in own:
                g[key] = {"zone": z["zone"], "algs": collections.OrderedDict((a, collections.OrderedDict(d)) for a, d in z["algs"].items())}
                owned.add((gi, key))
        before = set(g)
        for op in ops:
            _add(g, *op)
        owned.update((gi, key) for key in g if key not in before)

    zone_files: Dict[str, list] = {pre: [] for pre in ZONE_PRES}
    for rel in sorted(files):
        text = files[rel]
        pk = (rel, text)
        part = parts.get(pk, False)
        if part is False:
            part = parts[pk] = _file_part(rel, text)
        if part is None:
            continue
        gi, pre, zn, ops, own = part
        if pre:
            zone_files[pre].append((gi, zn, ops, own))
            continue
        merge(gi, ops, own)
    for pre, lst in zone_files.items():
        o = order[pre]
        lst.sort(key=lambda t: o.index(t[1].lower()) if t[1].lower() in o else 10 ** 6)
        for gi, _zn, ops, own in lst:
            merge(gi, ops, own)
    return G


def _file_items(rel: str, text: str) -> Dict[Tuple, Tuple[str, str]]:
    """이력 비교용 — 파일 하나의 {(섹션, 알고리즘, 키 식별): (값, 표시 이름)}. 같은 키가 겹치면 #2 · #3."""
    out: Dict[Tuple, Tuple[str, str]] = {}
    zone_pre = next((p for p in ZONE_PRES if rel.startswith(p)), None)
    rows = [r for r in (ln.split(SEP) for ln in text.splitlines()) if len(r) == 5]
    zn = None
    if zone_pre:
        zn = next((r[3] for r in rows if r[0] == "General" and r[2] == "ZoneName"), None) or os.path.splitext(rel[len(zone_pre):])[0]
    for sec, alg, k, v, _n in rows:
        ident, i = (sec, alg, k), 2
        while ident in out:
            ident, i = (sec, alg, f"{k}#{i}"), i + 1
        out[ident] = (v, " · ".join(x for x in (zn, sec, alg, k) if x))
    return out


def _every(k: str, v: str, n: str) -> str:
    """Clean reference · AutoFocus 의 Every 값은 글자만(Q10)."""
    if k.lower() in EVERY_KEYS:
        return n if n and len(n) <= 20 else EVERY_LABELS.get(v.strip(), v)
    return v


_JOB_SEP_RE = re.compile(r"[\s_\-]+")


@functools.lru_cache(maxsize=8192)                     # 12/21: 스냅숏마다 여러 번 불린다(기간 자르기 · 묶기) — Job 이름은 몇 천 개뿐
def job_key(job: str) -> str:
    """같은 레시피의 표기 차이(공백 · `_` · `-` · 대소문자)만 같게 본다 — COPY · LIVE · 장비 복사본은 값이 다를 수 있어 합치지 않는다."""
    return "".join(t for t in _JOB_SEP_RE.split(str(job).upper()) if t)


def lot_of_report(report: str, job: str = "", setup: str = "") -> str:
    """Report 파일 이름에서 Lot(`{Job}_{Setup}_{Lot}_{날짜}_({시각})_BatchReport.htm`) — 행이 없을 때(zip 가져오기 · 행이 보관 기간으로 지워진 옛 스냅숏)
    쓰는 대체값. Job 이름 안에 `_0001_` 같은 4자리 칸이 있을 수 있어(12/12 검토) 스냅숏의 Job · Setup 을 앞에서 먼저 뗀다."""
    m = re.match(r"^(.+)_(\d{1,2}-[A-Za-z]{3}-\d{2})_\((\d{2}\.\d{2}\.\d{2})\)_BatchReport\.html?$", report or "", re.I)
    if not m:
        return ""
    head = m.group(1)
    if job and setup:
        for j in dict.fromkeys((str(job), str(job).replace(' ', ''))):   # 파일 이름에 Job 이 원문 그대로 · 공백 뺀 채 둘 다 있다(12/12 2회차 검토)
            pre = f"{j}_{setup}_"
            if head.upper().startswith(pre.upper()):
                return head[len(pre):]
    m2 = re.match(r"^(.+?)_(\d{4})_(.+)$", head)
    return m2.group(3) if m2 else ""


def _pack(obj) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(gzip.compress(raw, 6, mtime=0)).decode("ascii")


def build_meta(store: dict, sort_key=None, *, max_changes: int = 40, job_memo: Optional[dict] = None,
               report_info: Optional[Dict[Tuple[str, str], Tuple[str, str]]] = None) -> dict:
    """캐시 `params` → HTML `meta.params` (v3, 12/12 비교 대상 고르기).

    {"v": 3, "jobs": [{"j": Job, "n": 장비 수, "t": 가장 최근 스캔, "c": 스냅숏 수, "z": gzip+base64(JSON)}], "ix": gzip+base64(색인)}
    Job 하나의 JSON(아래)은 **그 Job 만의 pool** 을 갖고 gzip 으로 접어 둔다 — 30일 516 Job 이 펼치면 수십 MB 라서, 화면이 고를 때만 푼다
    (브라우저 내장 DecompressionStream, 바깥 요청 없음).

    v2 는 장비별 가장 최근 스냅숏 하나만 담아 '지금' 만 비교할 수 있었다. v3 은 **그 Job 의 모든 스냅숏**(= LOT 한 번)을 담는다 —
    같은 설정은 하나의 **변형**(파일 묶음이 같은 스냅숏들, 장비가 달라도 같으면 하나)으로 접어 크기를 지킨다.

    {"pool": [문자열], "d": [장비], "l": [[시각, Report, 변형]…(장비마다 가장 최근)], "nv": 변형 수,
     "g": [[그룹 이름, 접힘, [[zone, alg, [[키, 단위, 주석, 기준값, {변형: 값}, [빠진 변형], 식별]…], 파일]…], 그룹 번호]…],
     "h": [[시각, 장비, Report, [[이름, 이전, 지금]…], 더 있음]…]} — 문자열은 전부 pool 번호.
    기준값은 장비마다 가장 최근 변형의 다수값(v2 의 '다수값')이고, 화면은 고른 열끼리 다수 · 기준 열을 다시 센다.
    식별(그룹 번호 · 파일 · zone · alg · 식별)은 Job 이 달라도 같은 키를 한 줄로 맞추는 데 쓴다(장비 → LOT 비교는 Job 이 섞일 수 있다).

    스캔 목록은 Job 몸통에 두지 않고 색인 `ix` 에만 둔다(gzip, 전 Job 공통 pool): {"pool": [...], "s": [[시각, 장비, Job 번호, Report, Lot,
    Scanresult 폴더('' = 지금 폴더), 변형]…(시각 순)]} — 장비 → 폴더 → LOT, LOT 이름 → 장비 고르기를 Job 몸통을 펴지 않고 한다.

    `report_info`: {(장비, Report 이름): (Lot, Scanresult 폴더 이름)} — 수집 행에서 얻는다(`collect.params_report_info`). 없으면 Lot 은 Report
    파일 이름에서(`lot_of_report`), 폴더는 '' (지금 폴더).

    `job_memo`(PH-02): 한 수집 실행 동안 같은 dict 를 넘기면 Job 묶음을 (Job 키, 들어간 스냅숏 키 · Lot · 폴더)로 기억해 다음 호출(수집 HTML → 전체 배포)이
    같은 Job 을 다시 만들지 않는다 — 같은 스냅숏 · 같은 blobs 면 결과가 바이트까지 같다. 같은 store 에만 쓴다."""
    blobs = store.get("blobs", {})
    info = report_info or {}
    # 12/21: 파일을 펴 둔 것(이력 비교 `_file_items` · 변형 묶음 `_struct` 의 파일 몫)은 job_memo 안에 두어 같은 수집 실행의
    # 다음 호출(30일 수집 HTML → 90일 전체 배포)도 나눠 쓴다 — v3 은 두 기간의 스냅숏 묶음이 달라 Job 기억이 맞지 않는다.
    shared = job_memo.setdefault(("_file_memo", id(blobs)), ({}, {})) if job_memo is not None else ({}, {})
    _memo: Dict[Tuple[str, Optional[str]], dict] = shared[0]
    parts: dict = shared[1]

    def items_of(rel: str, h: Optional[str]) -> dict:
        if h is None:
            return {}
        got = _memo.get((rel, h))
        if got is None:
            got = _memo[(rel, h)] = _file_items(rel, blobs.get(h, ""))
        return got

    def lot_sr(s: dict) -> Tuple[str, str]:
        got = info.get((s.get("dev", ""), s.get("report") or ""))
        if got and got[0]:
            return str(got[0]), str(got[1] or "")
        if got:   # 행의 Lot 이 비었으면 파일 이름에서 — 폴더는 행의 것
            return lot_of_report(s.get("report") or "", s.get("job") or "", s.get("setup") or ""), str(got[1] or "")
        return lot_of_report(s.get("report") or "", s.get("job") or "", s.get("setup") or ""), ""

    files_of = lambda f: {rel: blobs.get(h, "") for rel, h in f.items()}
    by_job: Dict[str, Dict[str, list]] = collections.defaultdict(lambda: collections.defaultdict(list))
    job_snaps: Dict[str, list] = collections.defaultdict(list)
    for sk, s in store.get("snaps", {}).items():
        if s.get("job") and s.get("f"):
            jk = job_key(s["job"])
            by_job[jk][s.get("dev", "")].append(s)
            job_snaps[jk].append(sk)
    jobs_out = []
    ix_pool: List[str] = []
    ix_pidx: Dict[str, int] = {}

    def IP(s) -> int:
        s = "" if s is None else str(s)
        i = ix_pidx.get(s)
        if i is None:
            i = ix_pidx[s] = len(ix_pool)
            ix_pool.append(s)
        return i

    ix_rows: list = []
    for jk in sorted(by_job):
        per_dev = by_job[jk]
        devs = sorted(per_dev, key=sort_key or (lambda d: d))
        for d in devs:
            per_dev[d].sort(key=lambda s: (s.get("t") or "", s.get("report") or ""))
        snaps_t = sorted(((s, di) for di, d in enumerate(devs) for s in per_dev[d]),
                         key=lambda x: (x[0].get("t") or "", x[1], x[0].get("report") or ""))
        lots = [lot_sr(s) for s, _ in snaps_t]                # 기억 열쇠와 색인 줄이 같이 쓴다(12/21: 두 번 구하던 것)
        mkey = (jk, tuple(sorted(job_snaps[jk])), tuple(lots), id(blobs), sort_key, max_changes)
        if job_memo is not None and mkey in job_memo:
            entry, rows_ix = job_memo[mkey]
            jobs_out.append(dict(entry))
            ji = len(jobs_out) - 1
            ix_rows.extend([r[0], IP(r[1]), ji, IP(r[2]), IP(r[3]), IP(r[4]), r[5]] for r in rows_ix)
            continue
        pool: List[str] = []
        pidx: Dict[str, int] = {}

        def P(s) -> int:
            s = "" if s is None else str(s)
            i = pidx.get(s)
            if i is None:
                i = pidx[s] = len(pool)
                pool.append(s)
            return i

        latest = {d: per_dev[d][-1] for d in devs}
        # 변형: 파일 묶음(해시)이 같은 스냅숏은 하나 — 장비마다 가장 최근 것을 먼저 번호 매겨 v2 의 장비 순서와 같게 둔다
        vkey = lambda s: tuple(sorted(s.get("f", {}).items()))
        vidx: Dict[tuple, int] = {}
        vfiles: List[dict] = []
        for s in [latest[d] for d in devs] + [s for s, _ in snaps_t]:
            k = vkey(s)
            if k not in vidx:
                vidx[k] = len(vfiles)
                vfiles.append(dict(s.get("f", {})))
        latest_v = [vidx[vkey(latest[d])] for d in devs]
        S = [_struct(files_of(f), parts) for f in vfiles]
        rn = next((latest[d]["rn"] for d in devs if latest[d].get("rn")), []) or \
            next((s["rn"] for s, _ in reversed(snaps_t) if s.get("rn")), [])
        order_v = list(dict.fromkeys(latest_v + list(range(len(vfiles)))))   # 순서 있는 합집합의 기준: 최신 변형부터
        nv = len(vfiles)
        groups = []
        for gi, (gname, _m, fold) in enumerate(GROUPS):
            if gname == "Zones" and rn:
                gname = f"Zones — {rn[0]}"
            else:
                m = re.fullmatch(r"Zones \(Recipe (\d+)\)", gname)
                if m and len(rn) >= int(m.group(1)):
                    gname = f"Zones — {rn[int(m.group(1)) - 1]}"
            zkeys = _ounion([list(S[v][gi].keys()) for v in order_v])
            zones_out = []
            for zk in zkeys:
                zs = {v: S[v][gi].get(zk) for v in order_v}
                disp = next(z["zone"] for z in zs.values() if z)
                for alg in _ounion([list(z["algs"].keys()) for z in zs.values() if z]):
                    idents = _ounion([list(z["algs"][alg].keys()) for z in zs.values() if z and alg in z["algs"]])
                    items = []
                    adicts = [(v, z["algs"][alg]) for v, z in zs.items() if z and alg in z["algs"]]   # 12/21: 이 alg 가 있는 변형만 한 번 골라 둔다
                    for ident in idents:
                        vals, notes, canon, raw = {}, {}, {}, None
                        for v, ad in adicts:
                            got = ad.get(ident)
                            if got is not None:
                                k, val, n = got
                                raw = raw or k
                                x = vals[v] = _every(k, val, n)
                                canon[v] = _canon(x)
                                if n:
                                    notes[v] = n
                        # 기준값 = 장비마다 가장 최근 변형의 다수(동률이면 장비 순서상 앞) — 그 Job 의 최신 변형에 키가 없으면 전 변형의 다수
                        basis = [v for v in latest_v if v in vals] or [v for v in order_v if v in vals]
                        cnt = collections.Counter(canon[v] for v in basis)
                        first: Dict[str, int] = {}
                        for i, v in enumerate(basis):
                            first.setdefault(canon[v], i)
                        best = sorted(cnt, key=lambda c: (-cnt[c], first[c]))[0]
                        major = vals[next(v for v in basis if canon[v] == best)]
                        exc = {str(v): P(vals[v]) for v in sorted(vals) if canon[v] != best}
                        missing = [v for v in range(nv) if v not in vals] if len(vals) < nv else []
                        if gname in DEVICE_GROUPS and not exc and not missing:
                            continue
                        note = next((notes[v] for v in sorted(notes) if canon[v] == best), None) or next(iter(notes.values()), "")
                        if raw.lower() in EVERY_KEYS:
                            note = ""
                        name, unit = split_unit(raw, note)
                        items.append([P(name), P(unit), P(note), P(major), exc, missing, P(ident)])
                    if items:
                        zones_out.append([P(disp or ""), P(alg or ""), items, P(zk[0])])   # 4번째 = 파일(같은 zone 이름이 다른 파일에 있을 수 있다 — 화면이 파일로도 가른다)
            if zones_out:
                groups.append([P(gname), 1 if fold else 0, zones_out, gi])
        hist = []
        for di, d in enumerate(devs):
            prev = None
            for s in per_dev[d]:
                if prev is not None and prev.get("f") != s.get("f"):
                    fa, fb = prev.get("f", {}), s.get("f", {})
                    ch = []
                    for rel in _ounion([list(fa), list(fb)]):          # 바뀐 파일만 펴서 비교한다(같은 해시는 같은 글)
                        if fa.get(rel) == fb.get(rel) or _group_of(rel) is None:
                            continue
                        a, b = items_of(rel, fa.get(rel)), items_of(rel, fb.get(rel))
                        for key in _ounion([list(a), list(b)]):
                            va, vb = a.get(key, ("", ""))[0], b.get(key, ("", ""))[0]
                            if va != vb and _canon(va) != _canon(vb):
                                ch.append([P((b.get(key) or a.get(key))[1]), P(va), P(vb)])
                    if ch:
                        hist.append([s.get("t") or "", di, P(s.get("report") or ""), ch[:max_changes], max(0, len(ch) - max_changes)])
                prev = s
        hist.sort(key=lambda x: x[0], reverse=True)
        rows_ix = []
        for (s, di), (lot, sr) in zip(snaps_t, lots):
            rows_ix.append([s.get("t") or "", devs[di], s.get("report") or "", lot, sr, vidx[vkey(s)]])
        body = {"pool": pool, "d": devs, "l": [[latest[d].get("t") or "", P(latest[d].get("report") or ""), latest_v[di]] for di, d in enumerate(devs)],
                "nv": len(vfiles), "g": groups, "h": hist}
        job = max((s for d in devs for s in per_dev[d]), key=lambda s: s.get("t") or "")["job"]   # 표시 이름 = 가장 최근 스캔의 원문
        entry = {"j": job, "n": len(devs), "t": max((latest[d].get("t") or "") for d in devs), "c": len(rows_ix), "z": _pack(body)}
        jobs_out.append(entry)
        ji = len(jobs_out) - 1
        ix_rows.extend([r[0], IP(r[1]), ji, IP(r[2]), IP(r[3]), IP(r[4]), r[5]] for r in rows_ix)
        if job_memo is not None:
            job_memo[mkey] = (entry, rows_ix)
    ix_rows.sort(key=lambda r: (r[0], r[1], r[2]))
    return {"v": 3, "jobs": jobs_out, "ix": _pack({"pool": ix_pool, "s": ix_rows})}


def unpack(job_entry) -> dict:
    """`build_meta` 의 Job 하나(또는 색인 `ix` 글)를 편다(테스트 · 점검용 — 화면은 JS 가 같은 일을 한다)."""
    z = job_entry["z"] if isinstance(job_entry, dict) else job_entry
    return json.loads(gzip.decompress(base64.b64decode(z)).decode("utf-8"))
