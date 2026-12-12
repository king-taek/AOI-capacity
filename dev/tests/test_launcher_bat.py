"""설치 루트 런처(run_aoi.bat) · 새 버전 확인(confirm_boot · bad_sha) · 바로가기(.lnk) · bat 갱신 — coding 저장소와 같은 배포 방식.

bat 은 Windows 에서만 돌므로 여기서는 글자 계약(ASCII · CRLF · 순서 · 표식 이름)만 보고, 앱 쪽 함수는 임시 폴더로 실제로 돌린다.
"""
from __future__ import annotations

import json
import re
import struct
from pathlib import Path

from aoi_capacity.utils import paths, shortcut, updater

_ROOT = Path(__file__).resolve().parents[2]
_BAT = (_ROOT / "scripts" / "run_aoi.bat").read_bytes()
_TEXT = _BAT.decode("ascii")


def test_launcher_bat_is_ascii_crlf():
    assert all(b < 0x80 for b in _BAT)
    assert b"\n" not in _BAT.replace(b"\r\n", b"")
    dbg = (_ROOT / "scripts" / "run_aoi_debug.bat").read_bytes()
    assert all(b < 0x80 for b in dbg) and b"\n" not in dbg.replace(b"\r\n", b"")
    assert b'call "%~dp0run_aoi.bat" debug' in dbg


def test_launcher_bat_order_rollback_then_swap_then_launch():
    i_roll = _TEXT.index("call :rollback")
    i_swap = _TEXT.index("call :swap")
    i_start = _TEXT.index('start "" "%ROOT%\\python\\pythonw.exe" "%ROOT%\\app\\main.py"')
    assert i_roll < i_swap < i_start
    assert 'set "AOI_APP_HOME=%ROOT%"' in _TEXT and 'set "PYTHONNOUSERSITE=1"' in _TEXT
    assert _TEXT.index('set "AOI_APP_HOME=%ROOT%"') < i_start


def test_launcher_bat_uses_the_names_the_app_uses():
    assert f"app\\{updater._BOOT_PENDING}" in _TEXT                          # 표식
    assert f"%ROOT%\\{updater._BAD_FILE}" in _TEXT                           # 되돌린 버전
    assert 'copy /y "app.bad\\VERSION"' in _TEXT
    assert updater._pending_dir(Path("R")).name == "app.new" and '"app.new" "app"' in _TEXT
    assert '.deps_installed' in _TEXT
    # 기다림은 ping(창 없는 cmd 에서 timeout 은 바로 돌아온다) · 살아 있는 새 버전은 되돌리지 않는다
    code = "\n".join(ln for ln in _TEXT.splitlines() if not ln.lstrip().upper().startswith("REM"))
    assert not re.search(r"^\s*timeout\b", code, re.IGNORECASE | re.MULTILINE) and "ping -n 2 127.0.0.1" in code
    assert 'tasklist /FI "PID eq %BPID%"' in _TEXT


def test_launcher_bat_labels_exist():
    calls = set(re.findall(r"call :(\w+)", _TEXT))
    labels = set(re.findall(r"^:(\w+)", _TEXT, re.MULTILINE))
    assert calls and calls <= labels, calls - labels


def test_confirm_boot_clears_marker_and_old_trees(monkeypatch, tmp_path):
    root = tmp_path / "inst"
    app = root / "app"
    app.mkdir(parents=True)
    (app / ".boot_pending").write_text("123", encoding="ascii")
    (root / "app.old" / "x").mkdir(parents=True)
    (root / "app.bad").mkdir()
    monkeypatch.setenv(paths.APP_HOME_ENV, str(root))
    monkeypatch.setattr(updater, "_app_root", lambda: app)
    updater.confirm_boot()
    assert not (app / ".boot_pending").exists()
    assert sorted(p.name for p in root.iterdir()) == ["app"]


def test_confirm_boot_without_install_root_only_drops_marker(monkeypatch, tmp_path):
    monkeypatch.delenv(paths.APP_HOME_ENV, raising=False)
    (tmp_path / ".boot_pending").write_text("1", encoding="ascii")
    (tmp_path / "app.old").mkdir()
    monkeypatch.setattr(updater, "_app_root", lambda: tmp_path)
    updater.confirm_boot()
    assert not (tmp_path / ".boot_pending").exists() and (tmp_path / "app.old").is_dir()


def test_bad_sha_reads_the_copied_version_file(monkeypatch, tmp_path):
    monkeypatch.setenv(paths.APP_HOME_ENV, str(tmp_path))
    assert updater.bad_sha() == ""
    (tmp_path / "update_bad.txt").write_text(json.dumps({"sha": "a" * 40, "branch": "main"}), encoding="utf-8")
    assert updater.bad_sha() == "a" * 40
    (tmp_path / "update_bad.txt").write_text("broken", encoding="utf-8")
    assert updater.bad_sha() == ""
    monkeypatch.delenv(paths.APP_HOME_ENV)
    assert updater.bad_sha() == ""


def test_check_for_update_skips_the_rolled_back_sha(monkeypatch):
    bad = "b" * 40
    monkeypatch.setattr(updater, "is_git_checkout", lambda: False)
    monkeypatch.setattr(updater, "update_pending", lambda: False)
    monkeypatch.setattr(updater, "ensure_version_file", lambda: None)
    monkeypatch.setattr(updater, "_identity", lambda: ("r/x", "main", "c" * 40))
    monkeypatch.setattr(updater, "_latest_self_healing", lambda repo, br: ({"sha": bad}, br))
    gated = []
    monkeypatch.setattr(updater, "_gate_info", lambda *a: (gated.append(a), ("update", {"sha": bad}))[1])
    monkeypatch.setattr(updater, "bad_sha", lambda: bad)
    assert updater.check_for_update() is None and gated == []
    monkeypatch.setattr(updater, "bad_sha", lambda: "")
    assert updater.check_for_update() == {"sha": bad}


def test_main_stamps_pid_only_when_marker_exists(monkeypatch, tmp_path):
    import main as entry

    monkeypatch.setattr(entry, "_HERE", tmp_path)
    entry._stamp_boot_pending()
    assert not (tmp_path / ".boot_pending").exists()                       # 교체 직후가 아니면 아무것도 만들지 않는다
    (tmp_path / ".boot_pending").write_text("", encoding="ascii")
    entry._stamp_boot_pending()
    assert (tmp_path / ".boot_pending").read_text(encoding="ascii").isdigit()


def test_install_root_detects_bat_layout(monkeypatch, tmp_path):
    monkeypatch.delenv(paths.APP_HOME_ENV, raising=False)
    monkeypatch.setattr(paths, "_project_root", lambda: tmp_path / "app")
    (tmp_path / "app").mkdir()
    (tmp_path / "python").mkdir()
    assert paths.install_root() is None
    (tmp_path / "run_aoi.bat").write_bytes(b"@echo off\r\n")
    assert paths.install_root() == tmp_path


def test_build_lnk_is_a_shell_link_with_id_list_and_icon():
    data = shortcut.build_lnk(Path(r"C:\AOI\run_aoi.bat"), Path(r"C:\AOI"),
                              Path(r"C:\AOI\app\aoi_capacity\ui\assets\logo.ico"), "AOI Capacity")
    size, clsid, flags = struct.unpack_from("<I16sI", data)
    assert size == 0x4C and clsid == shortcut._CLSID
    assert flags & shortcut._HAS_LINK_TARGET_ID_LIST and flags & shortcut._HAS_ICON_LOCATION
    assert "logo.ico".encode("utf-16-le") in data and data.endswith(b"\0\0\0\0")
    assert shortcut._ICON_REL.as_posix() == "app/aoi_capacity/ui/assets/logo.ico"
    assert (_ROOT / "aoi_capacity" / "ui" / "assets" / "logo.ico").is_file()


def test_refresh_bats_copies_new_launcher_into_install_root(tmp_path):
    root = tmp_path / "inst"
    app = root / "app"
    (app / "scripts").mkdir(parents=True)
    (root / "python").mkdir()
    (root / "python" / "pythonw.exe").write_bytes(b"x")
    (app / "scripts" / "run_aoi.bat").write_bytes(b"new\r\n")
    (app / "scripts" / "run_aoi_debug.bat").write_bytes(b"dbg\r\n")
    (root / "run_aoi.bat").write_bytes(b"old\r\n")
    (root / "run_aoi_debug.bat").write_bytes(b"dbg\r\n")
    changed = shortcut.refresh_bats(None, app)
    assert [p.name for p in changed] == ["run_aoi.bat"]
    assert (root / "run_aoi.bat").read_bytes() == b"new\r\n"
    assert shortcut.refresh_bats(None, app) == []                          # 같으면 건드리지 않는다
    assert shortcut.refresh_bats(None, tmp_path / "dev_checkout") == []    # 개발 트리에는 할 일이 없다


def test_update_payload_keeps_the_launcher_bats():
    keep = updater._UPDATE_KEEP_ONLY["scripts"]
    assert {"run_aoi.bat", "run_aoi_debug.bat"} <= keep
    assert not (_ROOT / "scripts" / "exe_launcher.py").exists()
