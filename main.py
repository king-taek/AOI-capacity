"""AOI Capacity 진입점.

순서: (교체 직후 첫 실행이면) 표식에 PID → 로깅 → (배포 폴더면) 의존성 확인·설치 → 그 뒤에만 PyQt6 import → 테마 → MainWindow
→ 창이 뜨면 새 버전 확인(`updater.confirm_boot`) · 설치 루트의 bat · 바로가기 정리(coding 저장소와 같은 방식).
PyQt6 import 는 `_run_gui()` 안에 둔다 — 첫 실행 부트스트랩이 끝나기 전에는 패키지가 없을 수 있다.
"""
from __future__ import annotations

import logging
import logging.handlers
import os
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from aoi_capacity import APP_ID, i18n  # noqa: E402
from aoi_capacity.utils import logs, paths, prefs  # noqa: E402


def _setup_logging() -> logging.Logger:
    """app.log — 설정은 `aoi_capacity.utils.logs` 한 곳(CLI 와 같이 쓴다)."""
    return logs.setup_logging()


def _ensure_deps_installed(logger: logging.Logger) -> bool:
    """배포 폴더(설치 루트가 있을 때)만 requirements 를 확인한다. 개발 트리에서는 아무것도 하지 않는다."""
    if paths.install_root() is None:
        return True
    try:
        from aoi_capacity.utils import bootstrap
    except Exception as exc:  # noqa: BLE001 - 손상된 트리
        logger.info("bootstrap unavailable: %s", exc)
        return True

    def say(msg: str) -> None:
        logger.info(msg)
        print(msg, flush=True)

    ok = bootstrap.ensure_deps(log=say)
    if not ok:
        hint = i18n.KO.BOOT_LOG_HINT_FMT.format(path=paths.log_file())
        say(hint)
        how = _pause_or_notify(i18n.KO.BOOT_PRESS_ENTER, i18n.KO.BOOT_DEPS_FAILED + "\n\n" + hint)
        logger.info("deps install failed; user notified via %s", how)
    return ok


def _message_box(text: str, title: str) -> bool:
    """Windows 표준 MessageBoxW(ctypes) — 표준 라이브러리만 쓴다(PyQt6 는 설치에 실패한 그 패키지라 다시 import 하지 않는다).
    Windows 가 아니거나 호출이 안 되면 False."""
    if os.name != "nt":
        return False
    try:
        import ctypes

        windll = getattr(ctypes, "windll", None)
        if windll is None:
            return False
        windll.user32.MessageBoxW(None, str(text), str(title), 0x10 | 0x40000)   # MB_ICONERROR | MB_TOPMOST
        return True
    except Exception:  # noqa: BLE001 - 안내 경로에서 새 예외를 만들지 않는다
        return False


def _pause_or_notify(prompt: str, notice: str) -> str:
    """의존성 설치 실패 안내(C16). 콘솔이 있으면 Enter 를 기다리고, stdin 이 없거나(pythonw 는 `sys.stdin is None` 이라
    `input()` 이 EOFError 가 아니라 RuntimeError 를 낸다) 닫혔으면 Windows MessageBox, 그것도 안 되면 print.
    돌려주는 값은 어떤 길로 안내했는지("input" · "messagebox" · "print") — 로그용."""
    if sys.stdin is not None:
        try:
            input(prompt)
            return "input"
        except (EOFError, RuntimeError, OSError):
            pass
    if _message_box(notice, i18n.KO.APP_TITLE):
        return "messagebox"
    try:
        print(notice, flush=True)
    except Exception:  # noqa: BLE001
        pass
    return "print"


_BAT_SETTLE_SEC = 2.0     # 런처 bat 이 끝나기를 기다리는 시간 — cmd 는 실행 중인 bat 을 한 줄씩 다시 읽어서 그 사이에 바꾸면 안 된다


def _stamp_boot_pending() -> None:
    """``app\\.boot_pending`` 이 있으면(방금 교체된 새 버전의 첫 실행) 내 PID 를 적는다.

    bat 은 이 표식이 남아 있으면 '새 버전이 창까지 못 갔다' 고 보고 되돌린다. 그런데 첫 실행이 아직 로딩 중일 때 사용자가
    또 켜면 멀쩡히 뜨는 중인 새 버전을 되돌리게 된다. 그래서 bat 은 여기 적힌 PID 가 살아 있으면 되돌리지 않는다(`run_aoi.bat`)."""
    marker = _HERE / ".boot_pending"
    try:
        if marker.is_file():
            marker.write_text(str(os.getpid()), encoding="ascii")
    except OSError:
        pass


def _confirm_boot_async() -> None:
    """창이 떴다 = 새 버전이 무사히 떴다 → 되돌릴 준비물(``.boot_pending`` · ``app.old``)을 치운다.
    폴더 지우기가 오래 걸릴 수 있어(보안 검사) 백그라운드에서 한다. 실패는 삼킨다."""
    import threading

    def _work() -> None:
        try:
            from aoi_capacity.utils import updater

            updater.confirm_boot()
        except Exception:  # noqa: BLE001
            pass

    threading.Thread(target=_work, name="confirm-boot", daemon=True).start()


def _refresh_launcher_async(started: float) -> None:
    """설치 루트의 bat 을 업데이트로 받은 ``app\\scripts\\`` 사본으로 바꾸고 아이콘 바로가기(.lnk)를 만든다.
    ``pythonw`` 로 떴을 때만(= bat 이 ``start`` 로 띄우고 이미 끝났을 때), 시작 후 `_BAT_SETTLE_SEC` 가 지난 뒤에 한다."""
    import threading
    import time

    if Path(sys.executable).stem.lower() != "pythonw":
        return

    def _work() -> None:
        try:
            from aoi_capacity.utils import shortcut

            time.sleep(max(0.0, started + _BAT_SETTLE_SEC - time.monotonic()))
            app_root = paths._project_root()
            for p in shortcut.refresh_bats(paths.install_root(), app_root):
                logging.getLogger("aoi").info("launcher bat refreshed: %s", p)
            shortcut.ensure_shortcut(paths.install_root(), app_root)
        except Exception:  # noqa: BLE001
            pass

    threading.Thread(target=_work, name="startup-bats", daemon=True).start()


def _apply_env(p: prefs.Prefs) -> None:
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")


def _run_gui(logger: logging.Logger, started: float = 0.0) -> int:
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QFont, QIcon
    from PyQt6.QtWidgets import QApplication

    from aoi_capacity.ui import theme
    from aoi_capacity.ui.main_window import MainWindow, install_excepthook

    QApplication.setApplicationName(APP_ID)
    QApplication.setApplicationDisplayName(i18n.KO.APP_TITLE)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication.instance() or QApplication(sys.argv)
    app.setFont(QFont(theme.FONT_BODY.split(",")[0].strip('"'), 10))
    icon = paths.logo_path("logo.ico")
    if icon.is_file():
        app.setWindowIcon(QIcon(str(icon)))
    theme.apply_to_app(app, prefs.COLOR_MODE_FIXED)
    if paths.ensure_user_files():
        logger.info("copied default devices.csv to %s", paths.devices_csv_path())
    win = MainWindow()
    install_excepthook(win)                                            # 11/25 QT-01: 버튼 처리 중 오류로 창이 통째로 꺼지지 않게
    win.show()
    _confirm_boot_async()
    _refresh_launcher_async(started)
    rc = int(app.exec())
    from aoi_capacity.ui.pages.collect_page import wait_orphan_threads
    if not wait_orphan_threads(10 * 60 * 1000):                        # 창은 닫혔고 '지금 올리기' 가 아직 올리는 중이면 마저 끝낸다
        logger.warning("publish thread still running after 10 min at exit")
    return rc


def main() -> int:
    import time

    started = time.monotonic()
    _stamp_boot_pending()
    logger = _setup_logging()
    try:                                                               # 수집기 버전(10/5) — 못 읽어도 시작은 막지 않는다
        from aoi_capacity import collect as _collect                   # 표준 라이브러리만 쓰는 모듈(PyQt6 없이도 import 된다)
        ver = _collect.version_text() or "unknown"
    except Exception:  # noqa: BLE001
        ver = "unknown"
    logger.info("start %s version=%s python=%s data=%s", APP_ID, ver, sys.version.split()[0], paths.data_root())
    if not _ensure_deps_installed(logger):
        return 2
    _apply_env(prefs.load())
    try:
        return _run_gui(logger, started)
    except Exception:  # noqa: BLE001
        logger.exception("fatal")
        raise


if __name__ == "__main__":
    sys.exit(main())
