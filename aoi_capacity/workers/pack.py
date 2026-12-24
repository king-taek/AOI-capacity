"""한 번에 담기 워커(12/25) — `aoi_capacity.pack.run` 을 QThread 에서 부른다(UI 스레드 밖, 규칙 9).

장비 확인은 수집과 같은 게이트(`devices.resolve_devices`)를 지나 범위 밖 장비에는 접근하지 않고, 저장 위치는 `run` 이 시작 전에
`nas_guard.assert_local` 로 확인한다(규칙 1). 멈추면 거기까지 담은 온전한 zip 을 남긴다."""
from __future__ import annotations

import threading

from PyQt6.QtCore import QThread, pyqtSignal

from .. import i18n, nas_guard, pack

K = i18n.KO


class PackWorker(QThread):
    log = pyqtSignal(str)
    progress = pyqtSignal(int, int, str)
    done = pyqtSignal(object, str)      # 결과 dict(files · bytes · stopped · missed · no_wafer · wafers · lots_missing) | None, 오류 문구

    def __init__(self, cfg: dict, days: int, lots: str, out_dir: str, parent=None):
        super().__init__(parent)
        self._args = (cfg, days, lots, out_dir)
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:  # noqa: D401
        try:
            self.done.emit(pack.run(*self._args, log=self.log.emit, progress=self.progress.emit, should_stop=self._stop.is_set), "")
        except nas_guard.NasWriteRefused as ex:
            self.done.emit(None, str(ex))
        except Exception as ex:  # noqa: BLE001
            self.done.emit(None, K.PACK_FAIL_FMT.format(error=f"{type(ex).__name__}: {ex}"))
