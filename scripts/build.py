"""build.py — 배포 폴더 빌드 스크립트 (Windows + 인터넷 환경에서 실행). coding 저장소의 `portable` 빌드와 같은 방식.

    python scripts\\build.py           # 번호로 고른다: 1) 배포 폴더 만들기  2) 산출물 검증만
    python scripts\\build.py portable  # 번호 묻지 않고 바로(자동화 · 테스트용)

핵심: **exe 가 없다.** 회사 보안이 서명 없는 exe 를 지워서, 설치 루트의 ``run_aoi.bat`` 이 런처다(업데이트 교체 ·
되돌리기 · 실행). 아이콘은 앱이 첫 실행 때 그 옆에 만드는 바로가기(``AOI Capacity.lnk``)가 가진다. 라이브러리는 번들에
미리 넣고 ``.deps_installed`` 표식을 남긴다(사용자 PC 에서 pip 을 돌리지 않는다).
순수 판단 로직(명령 구성·검증 목록)은 부수효과 없이 분리해 헤드리스 테스트가 가능하다.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable, List, Optional, Tuple

for _stream in (sys.stdout, sys.stderr):     # cp949 콘솔/로그 리다이렉트에서 한글로 죽지 않게
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass

REPO_ROOT = Path(__file__).resolve().parent.parent
INTERNAL = REPO_ROOT / "scripts" / "internal"
OUT_DIRNAME = "dist/AOI_Capacity"
LAUNCHER_BATS = ("run_aoi.bat", "run_aoi_debug.bat")
# 옛 exe 배포의 잔재도 지운다 — 남아 있으면 사용자가 그 exe 를 눌러 옛 런처로 켠다.
_STALE_ON_REBUILD = ("_internal", "app.new", "app.new.part", "app.old", "app.bad", "AOI_Capacity.exe")
_REQUIRED_SOURCES = ("main.py", "requirements.txt", "scripts/run_aoi.bat", "scripts/run_aoi_debug.bat",
                     "scripts/internal/portable_build.py", "aoi_capacity/ui/assets/template.html",
                     "aoi_capacity/ui/assets/logo.ico", "aoi_capacity/ui/style.qss",
                     "aoi_capacity/assets/devices.default.csv")


def _py_standalone_url() -> str:
    """자체 포함 CPython 주소 — 앱의 bootstrap 이 단일 출처."""
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from aoi_capacity.utils.bootstrap import PY_STANDALONE_URL
    return PY_STANDALONE_URL


# ── 순수 로직 ──
def output_path(repo_root: Path = REPO_ROOT) -> Path:
    return repo_root / OUT_DIRNAME


def stale_paths(out: Path) -> List[Path]:
    """다시 빌드하기 전에 지울 것(존재하는 것만). python\\ 은 남긴다 — 다시 받으면 오래 걸린다."""
    return [out / name for name in _STALE_ON_REBUILD if (out / name).exists()]


def bat_problems(text: bytes) -> List[str]:
    """런처 bat 의 형식 — ASCII 만(cp949 콘솔에서 한글이 깨진다) · CRLF 줄바꿈(LF 만이면 cmd 가 레이블을 못 찾는다)."""
    problems = []
    if any(b > 0x7F for b in text):
        problems.append("non-ASCII bytes")
    if b"\n" in text.replace(b"\r\n", b""):
        problems.append("LF line endings (needs CRLF)")
    return problems


def preflight_problems(repo_root: Path) -> List[str]:
    """무거운 단계 전에 잡을 수 있는 문제 목록. 비어 있으면 정상."""
    problems = [f"missing: {rel}" for rel in _REQUIRED_SOURCES if not (repo_root / rel).exists()]
    for name in LAUNCHER_BATS:
        bat = repo_root / "scripts" / name
        if bat.is_file():
            problems += [f"scripts/{name}: {p}" for p in bat_problems(bat.read_bytes())]
    return problems


def _dir_size_mb(d: Path) -> float:
    if not d.is_dir():
        return 0.0
    return sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) / (1024 * 1024)


def _load_portable_impl():
    spec = importlib.util.spec_from_file_location("portable_build", str(INTERNAL / "portable_build.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def verify_checks(out: Path) -> List[Tuple[bool, str]]:
    """산출물 검사 목록 [(통과, 라벨)]."""
    app = out / "app"
    pkg = app / "aoi_capacity"
    checks: List[Tuple[bool, str]] = []
    checks.append((not list(out.glob("*.exe")), "no .exe in the install folder (company security deletes unsigned exe)"))
    checks.append((not (out / "_internal").exists(), "_internal/ absent (nothing is frozen)"))
    checks.append(((out / "python" / "python.exe").is_file(), "python/python.exe (bundled runtime)"))
    checks.append(((out / "python" / "pythonw.exe").is_file(), "python/pythonw.exe (launched by run_aoi.bat)"))
    for name in LAUNCHER_BATS:
        bat = out / name
        bad = bat_problems(bat.read_bytes()) if bat.is_file() else ["missing"]
        checks.append((not bad, f"{name}" + (f" ({', '.join(bad)})" if bad else "")))
    for rel in ("main.py", "requirements.txt"):
        checks.append(((app / rel).is_file(), f"app/{rel}"))
    for rel in ("ui/main_window.py", "ui/assets/template.html", "ui/assets/logo.ico", "ui/style.qss",
                "assets/devices.default.csv", "utils/bootstrap.py", "utils/updater.py", "utils/shortcut.py"):
        checks.append(((pkg / rel).is_file(), f"app/aoi_capacity/{rel}"))
    for name in LAUNCHER_BATS:                   # 앱이 설치 루트의 bat 을 새것으로 바꿀 때 쓰는 사본
        checks.append(((app / "scripts" / name).is_file(), f"app/scripts/{name}"))
    for rel in ("build.py", "internal/portable_build.py"):   # 12/18 — 배포 폴더 안에서도 다시 빌드할 수 있게
        checks.append(((app / "scripts" / rel).is_file(), f"app/scripts/{rel}"))
    py_count = len(list(pkg.rglob("*.py"))) if pkg.is_dir() else 0
    checks.append((py_count >= 20, f"app/aoi_capacity python modules: {py_count} (>= 20)"))
    tpl = pkg / "ui" / "assets" / "template.html"
    checks.append((tpl.is_file() and "__DATA__" in tpl.read_text(encoding="utf-8", errors="replace"),
                   "template.html keeps the __DATA__ placeholder"))
    ver_ok = False
    vf = app / "VERSION"
    if vf.is_file():
        try:
            data = json.loads(vf.read_text(encoding="utf-8"))
            ver_ok = isinstance(data, dict) and "sha" in data and "branch" in data
        except Exception:  # noqa: BLE001
            ver_ok = False
    checks.append((ver_ok, "app/VERSION (JSON with sha and branch)"))
    checks.append((not (app / ".git").exists(), "app/.git absent"))
    checks.append((not any((out / d).exists() for d in ("app.new", "app.new.part", "app.old", "app.bad")),
                   "no app.new / app.old / app.bad leftovers"))
    checks.append((not (app / ".boot_pending").exists(), "no app/.boot_pending"))
    checks.append((not any((app / d).exists() for d in ("dev", "docs", ".pytest_cache")), "no dev/docs inside app/"))
    checks.append((not list(pkg.rglob("__pycache__")) if pkg.is_dir() else True, "no __pycache__ inside app/"))
    impl = _load_portable_impl()
    checks.append(((out / ".deps_installed").is_file(), ".deps_installed present (dependency fingerprint)"))
    missing = impl.missing_packages(out, app / "requirements.txt")
    checks.append((not missing, "all required packages in bundle site-packages"
                   + (f" (missing: {', '.join(missing[:5])})" if missing else "")))
    sp_mb = _dir_size_mb(impl.site_packages_dir(out))
    checks.append((sp_mb > 60, f"site-packages {sp_mb:.0f} MB (> 60 MB expected with PyQt6)"))
    return checks


def import_probe_cmd(out: Path) -> List[str]:
    app = out / "app"
    src = ("import sys; sys.path.insert(0, r'%s');"
           "import PyQt6.QtWidgets;"
           "from aoi_capacity.utils import updater, paths, bootstrap, shortcut;"
           "assert updater.DEFAULT_BRANCH" % str(app))
    return [str(out / "python" / "python.exe"), "-s", "-c", src]


# ── 부수효과 ──
def _default_run(cmd: List[str], cwd: Optional[Path] = None) -> int:
    print(">> " + " ".join(str(c) for c in cmd), flush=True)
    return subprocess.call([str(c) for c in cmd], cwd=str(cwd) if cwd else None)


def clean_stale_output(out: Path, log: Callable = print) -> int:
    for p in stale_paths(out):
        log(f"[clean] removing {p}")
        try:
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()
        except OSError as exc:
            log(f"[FAILED] cannot remove {p}: {exc}")
            return 1
    return 0


def preflight(repo_root: Path, log: Callable = print) -> int:
    problems = preflight_problems(repo_root)
    for p in problems:
        log(f"[preflight] {p}")
    if os.name != "nt":
        log("[preflight] NOTE: the bundled runtime is the Windows CPython; build on Windows.")
    return 1 if problems else 0


def build_portable(run: Callable = _default_run, log: Callable = print) -> int:
    out = output_path(REPO_ROOT)
    if preflight(REPO_ROOT, log) != 0 or clean_stale_output(out, log) != 0:
        return 1
    impl = _load_portable_impl()
    rc = impl.run_build(REPO_ROOT, _py_standalone_url(), run=run, log=log, out_dirname=OUT_DIRNAME, install_deps=True)
    if rc != 0:
        return rc
    log("[done] " + str(out))
    vrc = verify(REPO_ROOT, log, run=run)
    if vrc == 0:
        log("[next] python scripts\\make_release_zip.py")
    return vrc


def verify(repo_root: Path = REPO_ROOT, log: Callable = print, run: Optional[Callable] = None) -> int:
    out = output_path(repo_root)
    log(f"[verify] {out}")
    checks = verify_checks(out)
    if run is not None and (out / "python" / "python.exe").is_file():
        checks.append((run(import_probe_cmd(out)) == 0, "bundled python imports the app"))
    passed = 0
    for good, label in checks:
        log(("  [OK] " if good else "  [!!] ") + label)
        passed += 1 if good else 0
    ok = passed == len(checks)
    log(f"[verify] {passed}/{len(checks)} passed" + ("" if ok else " — fix the [!!] items above"))
    return 0 if ok else 1


_ACTIONS = {
    "portable": lambda run=_default_run, log=print: build_portable(run, log),
    "verify": lambda run=_default_run, log=print: verify(REPO_ROOT, log, run=run),
}


_MENU = [("portable", "배포 폴더 만들기 (python 런타임 + 라이브러리 + app + run_aoi.bat, dist\\AOI_Capacity)"),
         ("verify", "만든 배포 폴더 검증만")]


def prompt_action(input_fn: Callable = input, log: Callable = print) -> Optional[str]:
    """인자 없이 실행하면 번호로 고르게 한다(현택 12/18 — 'portable' 을 직접 치지 않게, coding 저장소와 같은 방식).
    입력을 받을 수 없거나 Enter 만 누르면 None(취소)."""
    log("무엇을 할까요? 번호를 입력하세요 (취소: Enter)")
    for i, (_name, desc) in enumerate(_MENU, start=1):
        log(f"  {i}) {desc}")
    try:
        sel = str(input_fn(f"선택 [1-{len(_MENU)}]: ")).strip()
    except (EOFError, OSError, RuntimeError):
        return None
    if not sel:
        return None
    if sel.isdigit() and 1 <= int(sel) <= len(_MENU):
        return _MENU[int(sel) - 1][0]
    if sel in _ACTIONS:                      # 이름을 직접 쳐도 받는다
        return sel
    log("잘못된 선택: " + sel)
    return None


def _pause(input_fn: Callable = input) -> None:
    """더블클릭으로 연 창이 결과를 보기 전에 닫히지 않게."""
    try:
        input_fn("Enter 를 누르면 닫힙니다.")
    except (EOFError, OSError, RuntimeError):
        pass


def main(argv: Optional[List[str]] = None, input_fn: Callable = input) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    os.chdir(REPO_ROOT)
    if argv and argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    asked = not argv
    if asked:
        name = prompt_action(input_fn)
        if name is None:
            print("취소했습니다.")
            return 0
        argv = [name]
    if argv[0] not in _ACTIONS:
        print("알 수 없는 작업: " + argv[0])
        print(__doc__)
        return 2
    rc = int(_ACTIONS[argv[0]]())
    if asked:
        _pause(input_fn)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
