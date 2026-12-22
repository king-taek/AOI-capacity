"""LOT 추적 배포(10/27) — 수집할 때마다 LOT 추적만 담은 HTML 을 팀 공유 폴더에 조용히 올린다.

폴더 모양::

    <배포 폴더>\\AOI_LOT.html        바로가기가 가리키는 안내 파일(거의 안 바뀜) — latest.js 를 읽고 최신 데이터 파일로 이동한다
    <배포 폴더>\\latest.js           최신 데이터 파일 이름 한 줄(매번 바뀜)
    <배포 폴더>\\data\\lot_<날짜>_<시각>.html   화면 + 데이터 한 장(덮어쓰지 않고 새 이름으로)

열려 있는 파일은 Windows 가 교체를 막는다(공유 폴더 시험 10/26: 열린 동안 5번 모두 실패). 그래서 데이터 파일은 덮어쓰지 않고,
바꾸는 것은 몇 바이트짜리 latest.js 뿐이며(열리자마자 이동하는 안내 파일만 읽는다) 잠겨 있으면 몇 번 다시 시도한다.
오래된 데이터 파일은 `KEEP_FILES` 개만 남기고 지우되, 열려 있어 못 지우면 다음에 다시 시도한다.

**전체 배포(10/30)**: 같은 틀을 한 번 더 — `publish_full_dir` 에 `AOI_ALL.html` · `latest.js` · `data\\all_날짜_시각.html`(모든 탭, 최근 `publish_full_days` 일 · 기본 90일).
LOT 추적 배포와 폴더가 달라야 하고(같은 폴더면 `latest.js` 가 겹친다) 수집이 끝나면 LOT 추적 뒤에 이어서 올린다. 장비 NAS 경로는 Report 열기에 필요해 그대로 담는다(사용자 확정).

★ 배포 폴더가 장비 NAS 아래면 쓰지 않는다(`nas_guard.assert_local`) — 이 모듈의 쓰기 함수는 첫 줄에서 부른다. 가드 `test_lot_publish.py`.
"""
from __future__ import annotations

import datetime as dt
import html
import logging
import os
import re
import subprocess
import tempfile
import time
import urllib.parse
from typing import Callable, Dict, List, NamedTuple, Optional

from . import collect, i18n, nas_guard
from .utils import paths

_LOG = logging.getLogger("aoi.publish")

STUB_NAME = "AOI_LOT.html"
SHORTCUT_NAME = "AOI LOT.url"                      # 폴더 안에 두는 인터넷 바로가기 — 팀원은 이 파일을 더블클릭하거나 바탕화면으로 복사(10/30 사용자 요청 이름. 같은 이름의 옛 파일은 아이콘 캐시가 남을 수 있어 새 이름으로)
LATEST_NAME = "latest.js"
ICON_NAME = "AOI.ico"                              # 예전에 배포 폴더에 올리던 앱 아이콘(D103) — 탐색기가 공유 경로의 바로가기 아이콘을 읽지 않아(11/4 진단) 더 올리지 않고, 남은 우리 파일은 지운다
DATA_DIR = "data"
KEEP_FILES = 3
REPLACE_TRIES = 6
REPLACE_WAIT_SEC = 1.0
COMPRESS = True                                    # 11/25 LOTD-04 · PP-06: 데이터 파일 안의 데이터를 gzip+base64 로(LOT 106 → 16MB) — 팀원이 열 때마다 공유 폴더에서 통째로 읽는 양.
                                                   # 파일 이름 · 위치 · latest.js · 안내 파일 · 바로가기는 그대로(이미 배포된 바로가기가 새 파일을 그대로 연다)
REACH_RETRY_SEC = 3.0                              # 배포 폴더에 닿지 못하면 이만큼 기다렸다 한 번 더(공유 연결이 잠깐 끊긴 경우, 11/4)


class Kind(NamedTuple):
    """배포 종류 하나 — 파일 이름 · 안내 파일이 읽는 전역 이름 · 문구. LOT 추적이 기본, 전체 배포는 `FULL`."""
    stub: str
    shortcut: str
    var: str
    prefix: str
    title: str
    loading: str
    fallback: str
    icon_asset: str = "logo.ico"                     # 이 배포판 바로가기의 아이콘 — `ui/assets/` 아래 파일. 다른 그림으로 바꾸려면 이 파일만 바꾼다(LOT 추적은 logo_lot.ico)
    legacy_shortcuts: tuple = ()                     # 이름을 바꾸기 전 우리가 만든 바로가기 — 새 파일을 쓴 뒤 지운다(남으면 옛 아이콘 없는 파일과 둘이 보인다)

    @property
    def lnk(self) -> str:
        """공유 폴더 안 바로가기 파일 이름(.lnk) — .url 은 복사한 PC 에서 네트워크 아이콘이 비어 보여(11/4 실측) Windows 에서는 .lnk 를 쓴다."""
        return os.path.splitext(self.shortcut)[0] + ".lnk"

    @property
    def data_re(self):
        return re.compile(r"^" + self.prefix + r"_(\d{8})_(\d{4,6})(?:_(\d+))?\.html$")   # 같은 초에 또 올리면 `_2`·`_3`… 꼬리(LOT-17)


LOT = Kind(STUB_NAME, SHORTCUT_NAME, "AOI_LOT_LATEST", "lot", i18n.KO.PUBLISH_STUB_TITLE, i18n.KO.PUBLISH_STUB_LOADING, i18n.KO.PUBLISH_STUB_FALLBACK,
           icon_asset="logo_lot.ico", legacy_shortcuts=("AOI_LOT_shortcut.url",))
FULL = Kind("AOI_ALL.html", "AOI_ALL_shortcut.url", "AOI_ALL_LATEST", "all", i18n.KO.PUBLISH_FULL_STUB_TITLE,
            i18n.KO.PUBLISH_FULL_STUB_LOADING, i18n.KO.PUBLISH_FULL_STUB_FALLBACK)


def stub_text(kind: Kind = LOT) -> str:
    return ('<!doctype html><meta charset="utf-8">'
            f'<title>{html.escape(kind.title)}</title>'
            f'<body style="font:14px system-ui,sans-serif;padding:24px;color:#444">{html.escape(kind.loading)}'
            f'<p id="m" style="display:none">{html.escape(kind.fallback)}</p>'
            f'<script src="{LATEST_NAME}"></script>'
            f'<script>var u=window.{kind.var};if(u){{location.replace(u)}}else{{document.getElementById("m").style.display="block"}}</script>')


def latest_text(data_name: str, kind: Kind = LOT) -> str:
    return f'window.{kind.var}="{DATA_DIR}/{data_name}";\n'


def stub_url(share_dir: str, kind: Kind = LOT) -> str:
    """안내 파일의 file:// 주소 — UNC(`\\\\서버\\공유\\…`)는 `file://서버/공유/…`, 드라이브(`Z:\\…`)는 `file:///Z:/…`. 한글 · 공백은 퍼센트 인코딩."""
    p = str(share_dir).strip().rstrip("\\/").replace("\\", "/")
    q = lambda t: urllib.parse.quote(t, safe="/$:()@!,;=+-_.~")
    if p.startswith("//"):
        return "file:" + "//" + q(p[2:]) + "/" + kind.stub
    return "file:///" + q(p) + "/" + kind.stub


def raw_stub_url(share_dir: str, kind: Kind = LOT) -> str:
    """한글을 퍼센트 인코딩하지 않은 주소(공백만 %20) — .url 은 ANSI 로 읽히고 셸이 %XX 를 UTF-8 바이트 그대로 ANSI 로 해석해 경로가 깨진다(실측 10/27)."""
    p = str(share_dir).strip().rstrip("\\/").replace("\\", "/").replace(" ", "%20")
    if p.startswith("//"):
        return "file://" + p[2:] + "/" + kind.stub
    return "file:///" + p + "/" + kind.stub


def _ansi() -> str:
    return "mbcs" if os.name == "nt" else "cp949"


def shortcut_text(share_dir: str, kind: Kind = LOT, icon: Optional[str] = None) -> str:
    """바로가기(.url) 내용 — 한글 경로는 이 PC 의 ANSI 코드 페이지로 쓸 수 있을 때 그 글자 그대로(`shortcut_bytes`).
    `icon` = .ico 경로(10/30 D103) — 바탕화면 바로가기는 이 PC 의 앱 아이콘, 공유 폴더 안 바로가기는 그 폴더에 함께 올린 `ICON_NAME`."""
    text = f"[InternetShortcut]\r\nURL={raw_stub_url(share_dir, kind)}\r\n"
    if icon:
        text += f"IconFile={icon}\r\nIconIndex=0\r\n"
    return text


def shortcut_bytes(share_dir: str, kind: Kind = LOT, icon: Optional[str] = None) -> bytes:
    """.url 파일 바이트 — ANSI(한글 윈도의 CP949)로 그대로, 인코딩이 안 되는 글자가 있으면 퍼센트 인코딩 판(UTF-8, 아이콘 없이)으로.
    아이콘 경로만 ANSI 로 못 쓰면 아이콘을 빼고 다시 — 선택 사항인 아이콘 때문에 주소가 퍼센트 인코딩 판(한글 경로가 깨짐)으로 가지 않게."""
    for ic in ((icon, None) if icon else (None,)):
        try:
            return shortcut_text(share_dir, kind, ic).encode(_ansi())
        except UnicodeEncodeError:
            continue
        except LookupError:
            break
    return f"[InternetShortcut]\r\nURL={stub_url(share_dir, kind)}\r\n".encode("utf-8")


def app_icon(kind: Kind = LOT) -> Optional[str]:
    """`kind` 의 바로가기 아이콘(.ico)의 절대 경로 — 그 종류 전용 파일(`icon_asset`)이 없으면 앱 아이콘(logo.ico), 둘 다 없으면 None(바로가기는 기본 아이콘)."""
    for name in (kind.icon_asset, "logo.ico"):
        p = paths.logo_path(name)
        if p.is_file():
            return str(p.resolve())
    return None


def _remove_old_icon(share_dir: str, roots: List[str], kind: Kind = LOT) -> bool:
    """예전에 올린 `ICON_NAME` 을 지운다 — 앱 아이콘과 내용이 같은 우리 파일일 때만. 지웠으면 True(열려 있거나 다른 파일이면 그대로)."""
    nas_guard.assert_local(share_dir, roots)
    fp = os.path.join(share_dir, ICON_NAME)
    src = app_icon(kind)
    try:
        if src and os.path.isfile(fp) and open(fp, "rb").read() == open(src, "rb").read():
            os.remove(fp)
            return True
    except OSError:
        pass
    return False


LNK_TIMEOUT_SEC = 30
_LNK_SCRIPT = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:AOI_LNK);"
               "$s.TargetPath=$env:AOI_TGT;$s.IconLocation=$env:AOI_ICO+',0';$s.Save()")


def make_lnk(target: str, icon: Optional[str]) -> Optional[bytes]:
    """`target` 을 여는 일반 바로가기(.lnk) 바이트 — Windows 의 WScript.Shell 로 이 PC 의 임시 폴더에 만들어 읽는다(경로는 환경 변수로 넘겨 한글이 깨지지 않는다).
    Windows 가 아니거나 만들지 못하면 None(호출한 쪽이 .url 로 되돌아간다)."""
    if os.name != "nt":
        return None
    try:
        with tempfile.TemporaryDirectory(prefix="aoi_lnk_") as td:
            out = os.path.join(td, "s.lnk")
            env = dict(os.environ, AOI_LNK=out, AOI_TGT=target, AOI_ICO=icon or "")
            if not icon:
                script = _LNK_SCRIPT.replace("$s.IconLocation=$env:AOI_ICO+',0';", "")
            else:
                script = _LNK_SCRIPT
            subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                           env=env, timeout=LNK_TIMEOUT_SEC, capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            with open(out, "rb") as f:
                return f.read() or None
    except (OSError, subprocess.SubprocessError):
        return None


def lnk_target(share_dir: str, kind: Kind = LOT) -> str:
    return os.path.join(str(share_dir).strip().rstrip("\\/"), kind.stub)


def _lnk_has(data: bytes, text: str) -> bool:
    """.lnk 바이트 안에 `text` 가 UTF-16 또는 ANSI 로 적혀 있는지(대소문자 무시 — 탐색기가 서버 이름을 대문자로 적기도 한다)."""
    low = data.lower()
    for enc in ("utf-16-le", _ansi()):
        try:
            if text.encode(enc).lower() in low:
                return True
        except (UnicodeError, LookupError):
            continue
    return False


def _lnk_points_to(data: bytes, target: str) -> bool:
    """.lnk 가 `target` 을 가리키는지 — 전체 경로가 그대로 있거나, UNC 면 LinkInfo 처럼 서버 · 공유 이름과 나머지 경로가 따로 있으면 맞다.
    드라이브 문자 경로는 드라이브 뒤 경로만 본다(연결 드라이브는 .lnk 안에 UNC 로 적힌다)."""
    raw = str(target)
    t = raw.replace("/", "\\")
    if _lnk_has(data, raw) or _lnk_has(data, t):
        return True
    if t.startswith("\\\\"):
        parts = t[2:].split("\\")
        return len(parts) >= 3 and _lnk_has(data, "\\\\" + "\\".join(parts[:2])) and _lnk_has(data, "\\".join(parts[2:]))
    if len(t) > 2 and t[1] == ":":
        return _lnk_has(data, t[2:].lstrip("\\"))
    return False


def _lnk_current(data: Optional[bytes], icon: Optional[str], target: Optional[str] = None) -> bool:
    """이미 있는 .lnk 가 지금 아이콘 설정과 맞는지 — 맞으면 다시 만들지 않는다. 아이콘 없음(11/4 브라우저 아이콘)이면 옛 `AOI.ico` 를 가리키는 .lnk 는 다시 만든다.
    `target` 을 주면 그 경로를 가리키는지도 본다(11/25 — 배포 폴더 표기를 바꾸거나 폴더를 옮기면 옛 경로 바로가기가 남았다)."""
    if not data:
        return False
    if target and not _lnk_points_to(data, target):
        return False
    return icon.encode("utf-16-le") in data if icon else ICON_NAME.encode("utf-16-le") not in data


def _ensure_lnk(share_dir: str, kind: Kind, icon: Optional[str], roots: List[str]) -> bool:
    """배포 폴더에 `kind.lnk` 가 있게 한다(없거나 대상 · 아이콘 경로가 다를 때만 만든다). 있으면 True, 못 만들었으면 False."""
    path = os.path.join(share_dir, kind.lnk)
    try:
        cur = open(path, "rb").read() if os.path.isfile(path) else None
    except OSError:
        cur = None
    target = lnk_target(share_dir, kind)
    if _lnk_current(cur, icon, target):
        return True
    t0 = time.perf_counter()
    data = make_lnk(target, icon)
    if not data:
        if os.name == "nt":                              # PP-08: 못 만드는 PC 는 수집마다 PowerShell 을 띄운다 — 얼마나 걸리는지 로그로 먼저 잰다
            _LOG.info("바로가기 .lnk 못 만듦(%.1f초) → .url: %s", time.perf_counter() - t0, path)
        return cur is not None
    _write_text(path, data, roots, tries=2)
    return os.path.isfile(path)


def write_shortcut(dest_dir: str, share_dir: str, cfg: dict, name: str = "", kind: Kind = LOT) -> str:
    """`dest_dir` 에 배포 폴더의 안내 파일을 여는 인터넷 바로가기(.url)를 만든다 — 바탕화면 등 이 PC 의 폴더. 만든 경로."""
    roots = nas_guard.roots_for_cfg(cfg)
    nas_guard.assert_local(dest_dir, roots)
    os.makedirs(dest_dir, exist_ok=True)
    path = os.path.join(dest_dir, name or kind.shortcut)
    if not _write_text(path, shortcut_bytes(share_dir, kind, app_icon(kind)), roots, tries=2):
        raise PermissionError(13, i18n.KO.PUBLISH_SHORTCUT_LOCKED, path)
    return path


def _write_text(path: str, text, roots: List[str], *, tries: int = REPLACE_TRIES, newline: str = "") -> bool:
    """임시 파일에 쓰고 이름 바꿔 교체 — 잠겨 있으면 `tries` 번까지 기다려 다시. 성공 여부."""
    nas_guard.assert_local(path, roots)
    tmp = f"{path}.{os.getpid()}-{time.time_ns()}.tmp"
    try:
        with (open(tmp, "wb") if isinstance(text, bytes) else open(tmp, "w", encoding="utf-8", newline=newline)) as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        for i in range(max(1, tries)):
            try:
                os.replace(tmp, path)
                return True
            except PermissionError:
                if i + 1 < tries:
                    time.sleep(REPLACE_WAIT_SEC)
        return False
    finally:
        if os.path.isfile(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _remove_legacy_shortcuts(share_dir: str, kind: Kind, roots: List[str], extra: tuple = ()) -> int:
    """이름을 바꾸기 전에 우리가 만든 바로가기를 지운다 — 새 바로가기가 있을 때만, 내용이 우리 바로가기(안내 파일 주소)일 때만. 지운 개수."""
    nas_guard.assert_local(share_dir, roots)
    gone = 0
    for name in tuple(kind.legacy_shortcuts) + tuple(extra):
        fp = os.path.join(share_dir, name)
        try:
            if os.path.isfile(fp) and kind.stub.encode() in open(fp, "rb").read():
                os.remove(fp)
                gone += 1
        except OSError:
            pass                                         # 열려 있으면 다음에
    return gone


def _prune(data_dir: str, keep: int, roots: List[str], protect=(), kind: Kind = LOT) -> int:
    """오래된 데이터 파일 정리 — 최신 `keep` 개만 남긴다(`protect` = 이번에 쓴 것과 latest.js 가 지금 가리키는 이름은 지우지 않는다). 지운 개수. 못 지운 것(열려 있음)은 다음에."""
    nas_guard.assert_local(data_dir, roots)
    try:
        rx = kind.data_re
        found = [(m, n) for n in os.listdir(data_dir) for m in (rx.match(n),) if m]
        # 오래된 순: 날짜 · 시각 글자(`1030` < `103045` — 앞이 같으면 짧은 쪽이 먼저 올린 것) · 꼬리 번호(숫자로 — `_10` 이 `_9` 앞에 서지 않게)
        names = [n for m, n in sorted(found, key=lambda t: (t[0].group(1), t[0].group(2), int(t[0].group(3) or 0)))]
    except OSError:
        return 0
    gone = 0
    for n in names[:-keep] if keep > 0 else names:
        if n in protect:
            continue
        try:
            os.remove(os.path.join(data_dir, n))
            gone += 1
        except OSError:
            pass
    return gone


STALE_TMP_SEC = 3600


def _drop_stale_tmp(data_dir: str, roots: List[str]) -> int:
    """쓰다 끊겨 남은 임시 파일(1시간 넘음)을 지운다 — 배포 첫머리에서(PP-11: 예전엔 배포가 끝까지 가야만 돌아 실패가 이어지면 큰 찌꺼기가 쌓였다). 지운 개수."""
    nas_guard.assert_local(data_dir, roots)
    try:
        names = [n for n in os.listdir(data_dir) if n.endswith(".tmp")]
    except OSError:
        return 0
    gone, now = 0, time.time()
    for n in names:
        fp = os.path.join(data_dir, n)
        try:
            if now - os.path.getmtime(fp) > STALE_TMP_SEC:
                os.remove(fp)
                gone += 1
        except OSError:
            pass                                         # 열려 있으면 다음에
    return gone


def _pointed_name(share_dir: str, kind: Kind = LOT) -> str:
    """latest.js 가 지금 가리키는 데이터 파일 이름(못 읽으면 빈 값)."""
    try:
        with open(os.path.join(share_dir, LATEST_NAME), encoding="utf-8") as f:
            m = re.search(r"data/(" + kind.prefix + r"_[0-9_]+\.html)", f.read())
        return m.group(1) if m else ""
    except OSError:
        return ""


def _publish(kind: Kind, cfg: dict, share_dir: str, *, rows: Optional[list] = None, dev_meta: Optional[list] = None,
             params_store: Optional[dict] = None, log: Optional[Callable[[str], None]] = None,
             now: Optional[dt.datetime] = None, prep=None) -> Dict[str, object]:
    """`kind` 의 배포판을 만들어 `share_dir` 에 올린다(LOT 추적 · 전체 공통). → `publish_lot` 의 결과와 같은 모양."""
    share_dir = str(share_dir or "").strip()
    if not share_dir:
        raise ValueError(i18n.KO.PUBLISH_NO_DIR)
    if not os.path.isabs(share_dir):
        raise ValueError(i18n.KO.PUBLISH_NOT_ABS_FMT.format(path=share_dir))     # 상대 경로는 엉뚱한 곳에 폴더를 만든다
    roots = nas_guard.roots_for_cfg(cfg)
    nas_guard.assert_local(share_dir, roots)          # ★ 장비 NAS 아래면 여기서 멈춘다
    t0 = time.perf_counter()
    stamp = (now or dt.datetime.now()).strftime("%Y%m%d_%H%M")
    data_dir = os.path.join(share_dir, DATA_DIR)
    reach = lambda: os.path.isdir(share_dir) or os.path.isdir(os.path.dirname(share_dir.rstrip('\\/')))
    if not reach():                                     # 무거운 HTML 을 만들기 전에 — 닿지 못하면 한 번 더 보고 실패(새 하위 폴더는 만들 수 있다)
        time.sleep(REACH_RETRY_SEC)
        if not reach():
            raise FileNotFoundError(2, i18n.KO.PUBLISH_DIR_MISSING, share_dir)
    _drop_stale_tmp(data_dir, roots)
    name = f"{kind.prefix}_{stamp}.html"
    n = 0
    while os.path.exists(os.path.join(data_dir, name)):      # 같은 분에 또 올리면 덮어쓰지 않고 번호를 붙인다
        n += 1
        name = f"{kind.prefix}_{stamp}{(now or dt.datetime.now()).strftime('%S')}{'' if n == 1 else '_' + str(n)}.html"
    if kind is FULL:
        full_cfg = dict(cfg, html_days=int(cfg.get("publish_full_days") or 0), write_csv=False)   # 모든 탭 · 최근 N일(0 = 전부) · CSV 는 쓰지 않는다
        if rows is not None:
            path = collect.write_html(full_cfg, rows, dev_meta or [], [], time.time(), mode="publish", log=log,
                                      out_dir=data_dir, out_name=name, params_store=params_store, prep=prep, compress=COMPRESS)
        else:
            path = collect.html_from_cache(full_cfg, log=log, out_dir=data_dir, out_name=name, compress=COMPRESS, use_pieces=True)
    elif rows is not None:
        path = collect.write_html(cfg, rows, dev_meta or [], [], time.time(), mode="publish", log=log, lot_only=True,
                                  out_dir=data_dir, out_name=name, params_store={}, prep=prep, compress=COMPRESS)
    else:
        path = collect.html_from_cache(cfg, log=log, lot_only=True, out_dir=data_dir, out_name=name, compress=COMPRESS, use_pieces=True)
    stub = os.path.join(share_dir, kind.stub)
    ok = _write_text(os.path.join(share_dir, LATEST_NAME), latest_text(name, kind), roots)
    try:
        cur = open(stub, encoding="utf-8").read() if os.path.isfile(stub) else None
    except OSError:
        cur = None
    if cur != stub_text(kind):
        ok = _write_text(stub, stub_text(kind), roots) and ok
    icon_dst = None                                            # 11/4 진단: 탐색기가 공유 경로의 아이콘을 바로가기에 쓰지 않아 빈 모양 → 아이콘 지정 없음(브라우저 아이콘, 사용자 선택)
    if _ensure_lnk(share_dir, kind, icon_dst, roots):          # 일반 바로가기(.lnk). 있으면 우리 .url 은 지운다
        _remove_legacy_shortcuts(share_dir, kind, roots, extra=(kind.shortcut,))
    else:
        short = os.path.join(share_dir, kind.shortcut)
        try:
            cur_s = open(short, "rb").read() if os.path.isfile(short) else None
        except OSError:
            cur_s = None
        want_s = shortcut_bytes(share_dir, kind, icon_dst)
        if cur_s != want_s:
            _write_text(short, want_s, roots, tries=2)       # 못 써도 배포는 성공 — 바로가기는 이미 있거나 다음에
        if os.path.isfile(short):
            _remove_legacy_shortcuts(share_dir, kind, roots)
    _remove_old_icon(share_dir, roots, kind)
    size = os.path.getsize(path)
    pruned = _prune(data_dir, KEEP_FILES, roots, protect={name, _pointed_name(share_dir, kind)}, kind=kind)
    res = {"dir": share_dir, "data": path, "bytes": size, "sec": round(time.perf_counter() - t0, 1),
           "pointer_ok": ok, "pruned": pruned}
    if log:
        label = "전체 배포" if kind is FULL else "LOT 추적 배포"
        log(f"{label}: {path} ({res['bytes'] >> 20}MB · {res['sec']}초 · 안내 {'갱신' if ok else '못 바꿈(열려 있음)'} · 정리 {pruned}개)")
    return res


def publish_lot(cfg: dict, share_dir: str, *, rows: Optional[list] = None, dev_meta: Optional[list] = None,
                log: Optional[Callable[[str], None]] = None, now: Optional[dt.datetime] = None) -> Dict[str, object]:
    """LOT 추적 배포판을 만들어 `share_dir` 에 올린다. NAS(장비)는 읽지 않는다 — `rows` · `dev_meta` 를 주면(방금 수집한 것) 그것으로,
    안 주면 가진 데이터(캐시)로 만든다.

    → {"dir", "data", "bytes", "sec", "pointer_ok", "pruned"}. 안내 파일 · latest.js 는 잠겨 있어 못 바꿨으면 pointer_ok False
    (데이터 파일은 이미 올라가 있다 — 다음 수집에서 다시 가리킨다)."""
    return _publish(LOT, cfg, share_dir, rows=rows, dev_meta=dev_meta, log=log, now=now)


def publish_full(cfg: dict, share_dir: str, *, rows: Optional[list] = None, dev_meta: Optional[list] = None,
                 params_store: Optional[dict] = None, log: Optional[Callable[[str], None]] = None,
                 now: Optional[dt.datetime] = None) -> Dict[str, object]:
    """전체 배포판(모든 탭 · 최근 cfg `publish_full_days` 일, 0 = 가진 데이터 전부)을 `share_dir` 에 올린다. 결과 모양은 `publish_lot` 과 같다.
    `params_store` = 방금 수집한 파라미터 묶음(파라미터 탭) — 캐시로 만들 때는 캐시의 것."""
    return _publish(FULL, cfg, share_dir, rows=rows, dev_meta=dev_meta, params_store=params_store, log=log, now=now)


#: 배포 실패 이유의 종류(11/25 PP-04) — 화면은 이 열쇠로 짧은 문장을 고르고, 예외 원문은 로그에만 둔다
WHY_UNREACHABLE, WHY_DENIED, WHY_LOCKED, WHY_CONFIG, WHY_OTHER = "unreachable", "denied", "locked", "config", "other"
_SHARING_WINERRORS = (32, 33)        # ERROR_SHARING_VIOLATION · ERROR_LOCK_VIOLATION


def error_kind(exc: BaseException) -> str:
    """배포 예외 → 이유 종류. 닿지 못함(FileNotFoundError · 네트워크 이름 없음) · 권한 없음 · 파일 잠김 · 설정(경로 칸) · 그 밖."""
    if isinstance(exc, (ValueError, nas_guard.NasWriteRefused)):
        return WHY_CONFIG
    if getattr(exc, "winerror", None) in _SHARING_WINERRORS:
        return WHY_LOCKED
    if isinstance(exc, PermissionError):
        return WHY_DENIED
    if isinstance(exc, (FileNotFoundError, NotADirectoryError)) or getattr(exc, "winerror", None) in (53, 64, 67, 1222):
        return WHY_UNREACHABLE
    return WHY_OTHER


def _unc_host(path: str) -> str:
    p = str(path or "").strip().replace("/", "\\")
    return p[2:].split("\\", 1)[0].casefold() if p.startswith("\\\\") else ""


def _run_one(kind: Kind, cfg: dict, share_dir: str, rows: list, dev_meta: list, params_store: Optional[dict],
             log: Optional[Callable[[str], None]], status: Optional[dict], prefix: str, prep=None) -> Optional[Dict[str, object]]:
    label = "전체 배포" if kind is FULL else "LOT 추적 배포"
    try:
        res = _publish(kind, cfg, share_dir, rows=rows, dev_meta=dev_meta, params_store=params_store, log=log, prep=prep)
    except Exception as exc:  # noqa: BLE001 - 배포는 부가 산출물이다(CSV 와 같은 취급)
        if log:
            log(f"{label} 실패(수집은 정상): {type(exc).__name__}: {exc}")
        if status is not None:
            status.update({prefix + "error": f"{type(exc).__name__}: {exc}", prefix + "dir": share_dir,
                           prefix + "why": error_kind(exc)})
        return None
    if status is not None:
        status[prefix + "dir"] = share_dir
        status[prefix + ("ok" if res.get("pointer_ok") else "locked")] = True
    return res


def _enabled(share_dir: str) -> bool:
    return bool(share_dir) and not (os.name != "nt" and share_dir.startswith("\\\\"))     # 꺼짐 · Windows 가 아니면 UNC 에 닿을 수 없다(개발 환경·CI)


def _same_folder(a: str, b: str) -> bool:
    key = lambda p: os.path.normcase(os.path.normpath(str(p).strip().rstrip("\\/")))
    if key(a) == key(b):
        return True
    try:
        return os.path.samefile(a, b)           # 심볼릭 링크 · 다른 이름의 같은 공유는 파일 시스템 정체로 본다(둘 다 이미 있을 때만)
    except OSError:
        return False


def publish_after_collect(cfg: dict, rows: list, dev_meta: list, log: Optional[Callable[[str], None]] = None,
                          status: Optional[dict] = None, params_store: Optional[dict] = None,
                          progress: Optional[Callable[[int, int, str], None]] = None,
                          should_stop: Optional[Callable[[], bool]] = None, prep=None) -> Optional[Dict[str, object]]:
    """수집이 끝난 뒤 조용히 배포 — cfg `publish_dir`(LOT 추적) · `publish_full_dir`(전체)가 비어 있으면 그 배포는 안 한다. 실패해도 수집은 성공으로 두고 로그에 한 줄만 남긴다.
    LOT 추적을 먼저 올리고 전체가 이어진다(둘은 서로 영향이 없다). 돌려주는 값은 LOT 추적 결과(꺼짐 · 실패면 None).

    `status` 를 주면 결과를 거기에 적는다(10/30, 수집 창이 끝에 보여 주려고): 끝까지 올렸으면 `ok`(+`dir`), 안내 파일이 잠겨 못 바꿨으면 `locked`,
    실패하면 `error`(+`dir` · `why` = `error_kind`). 전체 배포는 같은 이름에 `full_` 을 붙인다(`full_ok` · `full_locked` · `full_error` · `full_dir` · `full_why`). 안 했으면(꺼짐) 비어 있다.

    11/25: `progress(0, 0, '공유 폴더에 올리는 중 1/2 · …')` 로 단계를 알리고(예전엔 '완료 100%' 인 채 몇십 초 멈춘 듯 보였다, PP-01 · CORE-06),
    `should_stop()` 이 참이면 아직 시작 안 한 배포는 건너뛴다(시작한 배포는 끝까지). LOT 추적이 공유 서버에 닿지 못했고 전체 배포 폴더가
    같은 UNC 서버면 전체 배포는 같은 이유로 바로 건너뛴다 — 닿지 않는 서버를 두 번 기다리지 않게(PP-03)."""
    share_dir = str(cfg.get("publish_dir") or "").strip()
    full_dir = str(cfg.get("publish_full_dir") or "").strip()
    stop = should_stop or (lambda: False)
    todo = [k for k, on in (("lot", _enabled(share_dir)), ("full", _enabled(full_dir))) if on]
    say = (lambda i, what: progress(0, 0, i18n.KO.COLLECT_PHASE_PUBLISH_FMT.format(i=i, n=len(todo), what=what))) if progress else (lambda i, what: None)
    res = None
    if "lot" in todo and not stop():
        say(1, i18n.KO.PUBLISH_WHAT_LOT)
        res = _run_one(LOT, cfg, share_dir, rows, dev_meta, None, log, status, "", prep)
    lot_st = status if status is not None else {}
    if _enabled(full_dir) and share_dir and _same_folder(share_dir, full_dir):     # 같은 폴더면 latest.js 가 겹쳐 서로 덮는다
        if log:
            log(i18n.KO.PUBLISH_FULL_SAME_DIR)
        if status is not None:
            status.update(full_error=i18n.KO.PUBLISH_FULL_SAME_DIR, full_dir=full_dir, full_why=WHY_CONFIG)
    elif _enabled(full_dir) and not stop():
        if (lot_st.get("why") == WHY_UNREACHABLE and _unc_host(share_dir) and _unc_host(share_dir) == _unc_host(full_dir)):
            if log:
                log(i18n.KO.PUBLISH_SKIPPED_SAME_HOST)
            if status is not None:
                status.update(full_error=i18n.KO.PUBLISH_SKIPPED_SAME_HOST, full_dir=full_dir, full_why=WHY_UNREACHABLE)
        else:
            say(len(todo), i18n.KO.PUBLISH_WHAT_FULL)
            _run_one(FULL, cfg, full_dir, rows, dev_meta, params_store, log, status, "full_", prep)
    return res
