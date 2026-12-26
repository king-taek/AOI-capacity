"""build.py / portable_build.py — 순수 판단 로직(검증 목록·bat 형식·app 복사). 네트워크 없음. exe 런처는 없다(coding 저장소와 같은 배포)."""
from __future__ import annotations

import importlib.util as _u
import json
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]


def _load(rel: str, name: str):
    spec = _u.spec_from_file_location(name, str(_ROOT / rel))
    mod = _u.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


build = _load("scripts/build.py", "build")
pb = _load("scripts/internal/portable_build.py", "portable_build")


_BAT_OK = b"@echo off\r\nrem ok\r\n"


def _fake_out(tmp_path: Path) -> Path:
    out = tmp_path / "dist" / "AOI_Capacity"
    (out / "python").mkdir(parents=True)
    (out / "python" / "python.exe").write_bytes(b"x")
    (out / "python" / "pythonw.exe").write_bytes(b"x")
    pb.copy_app_tree(_ROOT, out)
    (out / "app" / "VERSION").write_text(pb.version_stamp("abc", "main"), encoding="utf-8")
    for bat in ("run_aoi.bat", "run_aoi_debug.bat"):
        (out / bat).write_bytes(_BAT_OK)
    sp = pb.site_packages_dir(out)
    sp.mkdir(parents=True)
    for d in ("PyQt6-6.7.0.dist-info", "truststore-0.10.0.dist-info"):
        (sp / d).mkdir()
    (sp / "big.bin").write_bytes(b"\0" * (61 * 1024 * 1024))
    (out / ".deps_installed").write_text("fp", encoding="utf-8")
    return out


def test_output_path_and_actions():
    assert build.output_path().name == "AOI_Capacity"
    assert set(build._ACTIONS) == {"portable", "verify"}              # exe · exe-lite 빌드는 없앴다


def test_preflight_clean_on_repo():
    assert build.preflight_problems(_ROOT) == []


def test_launcher_bats_in_repo_are_ascii_crlf():
    for name in build.LAUNCHER_BATS:
        assert build.bat_problems((_ROOT / "scripts" / name).read_bytes()) == [], name


def test_bat_problems_catch_korean_and_lf():
    assert build.bat_problems("@echo off\r\nrem 한글\r\n".encode("utf-8")) == ["non-ASCII bytes"]
    assert build.bat_problems(b"@echo off\nrem x\n") == ["LF line endings (needs CRLF)"]


def test_preflight_catches_bad_bat(tmp_path):
    for rel in build._REQUIRED_SOURCES:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(_BAT_OK)
    assert build.preflight_problems(tmp_path) == []
    (tmp_path / "scripts" / "run_aoi.bat").write_bytes(b"@echo off\nrem x\n")
    assert any("run_aoi.bat" in s and "CRLF" in s for s in build.preflight_problems(tmp_path))


def test_stale_paths_keep_python_runtime(tmp_path):
    (tmp_path / "python").mkdir()
    (tmp_path / "_internal").mkdir()
    (tmp_path / "app.new.part").mkdir()
    (tmp_path / "AOI_Capacity.exe").write_bytes(b"x")              # 옛 exe 배포의 잔재
    names = {p.name for p in build.stale_paths(tmp_path)}
    assert names == {"_internal", "app.new.part", "AOI_Capacity.exe"}


def test_verify_checks_pass_on_valid_output(tmp_path):
    out = _fake_out(tmp_path)
    assert [l for ok, l in build.verify_checks(out) if not ok] == []


def test_verify_rejects_exe_marker_loss_and_leftovers(tmp_path):
    out = _fake_out(tmp_path)
    (out / "AOI_Capacity.exe").write_bytes(b"x")
    (out / ".deps_installed").unlink()
    (out / "app.old").mkdir()
    (out / "app" / ".boot_pending").write_text("1", encoding="ascii")
    bad = [l for ok, l in build.verify_checks(out) if not ok]
    assert any(".exe" in l for l in bad) and any(".deps_installed" in l for l in bad)
    assert any("app.old" in l for l in bad) and any("boot_pending" in l for l in bad)


def test_verify_rejects_bad_bat_and_missing_template_placeholder(tmp_path):
    out = _fake_out(tmp_path)
    (out / "run_aoi.bat").write_bytes(b"@echo off\n")
    tpl = out / "app" / "aoi_capacity" / "ui" / "assets" / "template.html"
    tpl.write_text(tpl.read_text(encoding="utf-8").replace("__DATA__", "{}"), encoding="utf-8")
    bad = [l for ok, l in build.verify_checks(out) if not ok]
    assert any("run_aoi.bat" in l for l in bad) and any("__DATA__" in l for l in bad)


def test_copy_app_tree_excludes_pycache_and_dev(tmp_path):
    out = tmp_path / "o"
    app = pb.copy_app_tree(_ROOT, out)
    assert (app / "main.py").is_file() and (app / "requirements.txt").is_file()
    assert (app / "aoi_capacity" / "ui" / "assets" / "template.html").is_file()
    assert not list((app / "aoi_capacity").rglob("__pycache__"))
    assert not (app / "dev").exists() and not (app / "docs").exists()
    for name in ("run_aoi.bat", "run_aoi_debug.bat"):              # 앱이 설치 루트의 bat 을 맞출 사본
        assert (app / "scripts" / name).read_bytes() == (_ROOT / "scripts" / name).read_bytes()
    # 12/18: 배포 폴더의 scripts/ 는 자동 업데이트가 담는 목록과 같다 — build.py · internal/ 도 처음부터 있다
    from aoi_capacity.utils import updater
    want = {n for n in updater._UPDATE_KEEP_ONLY["scripts"] if (_ROOT / "scripts" / n).exists()}
    assert {p.name for p in (app / "scripts").iterdir()} == want
    assert (app / "scripts" / "build.py").read_bytes() == (_ROOT / "scripts" / "build.py").read_bytes()
    assert (app / "scripts" / "internal" / "portable_build.py").is_file()
    assert not list((app / "scripts").rglob("__pycache__"))
    assert not (app / "scripts" / "make_release_zip.py").exists()     # 업데이트 목록에 없는 개발 도구는 빠진다


def test_required_dists_and_missing_packages(tmp_path):
    req = "PyQt6>=6.6\nPyQt6-WebEngine>=6.6\ntruststore>=0.8 ; python_version >= \"3.10\"\n"
    assert pb.required_dists(req) == ["pyqt6", "pyqt6_webengine"]
    (tmp_path / "requirements.txt").write_text(req, encoding="utf-8")
    assert pb.missing_packages(tmp_path, tmp_path / "requirements.txt") == ["pyqt6", "pyqt6_webengine"]
    sp = pb.site_packages_dir(tmp_path)
    sp.mkdir(parents=True)
    (sp / "PyQt6-6.7.0.dist-info").mkdir()
    assert pb.missing_packages(tmp_path, tmp_path / "requirements.txt") == ["pyqt6_webengine"]


def test_version_stamp_json():
    d = json.loads(pb.version_stamp("abc", "main"))
    assert d == {"sha": "abc", "branch": "main", "repo": "king-taek/AOI-capacity"}


def test_run_build_without_deps_with_fakes(tmp_path):
    """다운로드·pip 을 가짜로 바꿔 흐름만 확인: 런타임 준비 → pip → app/ → VERSION, 표식 없음."""
    repo = tmp_path / "repo"
    (repo / "aoi_capacity").mkdir(parents=True)
    (repo / "aoi_capacity" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "main.py").write_text("", encoding="utf-8")
    (repo / "requirements.txt").write_text("PyQt6\n", encoding="utf-8")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "run_aoi.bat").write_text("@echo off", encoding="ascii")
    out = repo / "dist" / "AOI_Capacity"
    ppy = pb.portable_python(out)
    calls, logs = [], []

    def fake_fetch(url, dst):
        import tarfile
        src = tmp_path / "py"
        ppy_src = src / "python" / ppy.relative_to(out / "python")
        ppy_src.parent.mkdir(parents=True, exist_ok=True)
        import os as _os; ppy_src.write_bytes(_os.urandom(1_100_000))
        with tarfile.open(dst, "w:gz") as tf:
            tf.add(src / "python", arcname="python")

    rc = pb.run_build(repo, "http://example/py.tgz", run=lambda c, cwd=None: (calls.append(c), 0)[1], log=logs.append,
                      out_dirname="dist/AOI_Capacity", install_deps=False, fetch=fake_fetch)
    assert rc == 0, logs
    assert ppy.exists() and (out / "app" / "main.py").is_file() and (out / "run_aoi.bat").is_file()
    assert not (out / ".deps_installed").exists()
    assert not (out / "python.tar.gz").exists()
    assert len(calls) == 1 and "pip" in calls[0]                 # pip 자체 업그레이드만, 의존성 설치 없음
    ver = json.loads((out / "app" / "VERSION").read_text(encoding="utf-8"))
    assert set(ver) == {"sha", "branch", "repo"}


# ── 12/18 현택: 'portable' 을 직접 치지 않고 번호로 고른다 ──
def _answers(*vals):
    it = iter(vals)
    return lambda _prompt="": next(it)


def test_no_argument_asks_by_number_and_runs_that_action(monkeypatch):
    ran = []
    monkeypatch.setitem(build._ACTIONS, "portable", lambda: ran.append("portable") or 0)
    monkeypatch.setitem(build._ACTIONS, "verify", lambda: ran.append("verify") or 0)
    assert build.main([], input_fn=_answers("1", "")) == 0
    assert build.main([], input_fn=_answers("2", "")) == 0
    assert ran == ["portable", "verify"]


def test_prompt_accepts_name_and_cancels_on_enter_bad_input_or_no_console():
    assert build.prompt_action(_answers("verify"), log=lambda *a: None) == "verify"
    assert build.prompt_action(_answers(""), log=lambda *a: None) is None
    assert build.prompt_action(_answers("9"), log=lambda *a: None) is None

    def eof(_p=""):
        raise EOFError
    assert build.prompt_action(eof, log=lambda *a: None) is None


def test_cancel_runs_nothing_and_argument_still_skips_the_question(monkeypatch):
    ran = []
    monkeypatch.setitem(build._ACTIONS, "portable", lambda: ran.append("portable") or 0)
    assert build.main([], input_fn=_answers("")) == 0 and ran == []

    def no_input(_p=""):
        raise AssertionError("인자를 주면 묻지 않는다")
    assert build.main(["portable"], input_fn=no_input) == 0 and ran == ["portable"]
    assert build.main(["nope"], input_fn=no_input) == 2
