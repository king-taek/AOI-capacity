"""`scripts/run_collector.bat` — 수집 창(main.py)을 더블클릭으로 띄우는 bat(12/12, 현택: "py 파일로 실행하는데 bat 로 쓰고 싶어").

Windows 가 없는 CI 에서 돌리므로 **글자 계약**만 본다(실제 실행은 현장 PC 에서 확인).
"""
from __future__ import annotations

from aoi_capacity.utils import paths, updater

_BAT = paths._project_root() / "scripts" / "run_collector.bat"


def _bat() -> str:
    return _BAT.read_bytes().decode("ascii")                                   # ASCII 가 아니면 여기서 실패 — cp949 콘솔에서 깨진다


def test_run_collector_bat_is_ascii_and_crlf():
    raw = _BAT.read_bytes()
    assert all(b < 128 for b in raw), "cp949 콘솔에서 깨진다 — ASCII 만"
    assert raw.count(b"\n") == raw.count(b"\r\n"), "cmd 의 goto/label 은 LF 줄끝에서 어긋날 수 있다 — CRLF"


def test_run_collector_bat_starts_main_py_from_the_checkout_root():
    bat = _bat()
    assert 'cd /d "%~dp0.."' in bat and 'set "MAIN=%CD%\\main.py"' in bat     # bat 위치 기준 — 어디서 더블클릭해도 같다
    assert 'start "" "%PYW%" "%MAIN%"' in bat                                  # 창만 뜨고 콘솔은 남지 않는다


def test_run_collector_bat_launches_the_python_that_passed_the_check():
    # py ↔ pyw(PATH 의 python ↔ pythonw)는 다른 설치일 수 있다 — 확인한 python 의 sys.executable 옆 pythonw.exe 로 띄운다(PR 24 리뷰)
    bat = _bat()
    found = bat.split(":found", 1)[1].split(":debug", 1)[0]
    check = found.index('-c "import PyQt6.QtWidgets"')
    resolve = found.index('call "%PY%" -c "import sys;print(sys.executable)"')
    derive = found.index('set "PYW=%%~dpIpythonw.exe"')
    launch = found.index('start "" "%PYW%" "%MAIN%"')
    assert check < resolve < derive < launch
    assert 'if not exist "%PYW%" goto launch_console' in found               # 옆에 pythonw 가 없으면
    fallback = found.split(":launch_console", 1)[1]
    assert 'start "" "%PY%" "%MAIN%"' in fallback                             # 확인한 그 python 으로(콘솔은 남는다)


def test_run_collector_bat_picks_python_in_order():
    bat = _bat()
    order = ['"%~dp0..\\..\\python\\python.exe"', "\\.venv\\Scripts\\python.exe", "\\venv\\Scripts\\python.exe",
             "where py ", "where python "]
    pos = [bat.index(k) for k in order]
    assert pos == sorted(pos)


def test_run_collector_bat_keeps_errors_visible_and_installs_nothing():
    bat = _bat()
    found = bat.split(":found", 1)[1].split(":debug", 1)[0]
    assert found.index('-c "import PyQt6.QtWidgets"') < found.index('start ""')   # 창을 띄우기 전에 확인
    for label in (":no_pyqt", ":no_python", ":no_main", ":debug"):
        part = bat.split(label + "\r\n", 1)[1].split("\r\n:", 1)[0]
        assert "pause" in part, f"{label} 는 창을 닫기 전에 멈춰야 한다"
    body = bat.lower()
    assert "pip install" in body                                                # 안내 문구로만
    assert not any(line.lstrip().lower().startswith(('"%py%" -m pip', "pip ", "py -m pip"))
                   for line in bat.splitlines()), "스스로 설치하지 않는다 — 명령은 echo 로 보여 주기만"
    assert "\\\\10." not in bat and "X:\\" not in bat


def test_run_collector_bat_ships_with_updates():
    assert "run_collector.bat" in updater._UPDATE_KEEP_ONLY["scripts"]
