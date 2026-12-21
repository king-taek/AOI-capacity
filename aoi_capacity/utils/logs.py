"""로그 설정 한 곳 — GUI(main.py)와 CLI(cli.py)가 같이 쓴다(10/5: 수집 상세 로그를 HTML 대신 로그 파일에 남긴다).

로거 `aoi` 아래 전부(`aoi.collect` 등)가 데이터 폴더의 `logs/app_YYYY-MM-DD.log` 로 간다 — **하루에 파일 하나**(12/21 현택 요청).
기록 시각의 날짜로 파일을 고르므로 자정을 넘겨 켜 둔 창도 다음 기록부터 새 날 파일에 쓴다.
파일 이름을 바꾸는 회전이 없어 GUI · CLI 가 같은 날 파일을 함께 열어도 Windows 에서 막히지 않는다.
`KEEP_DAYS` 일보다 오래된 날 파일은 시작할 때 지운다. 12/21 전의 `app.log` · `app.log.1~5` 는 그대로 두고 읽기만 하다가
마지막으로 고친 날이 같은 기준보다 오래되면 같이 지운다. 두 번 불러도 핸들러가 늘지 않는다."""
from __future__ import annotations

import datetime as dt
import logging
import os
import re
import sys
from pathlib import Path
from typing import List, Optional

from . import paths
from .soft_fail import soft_fail

#: 날짜별 로그를 남겨 두는 날 수 — 오늘을 포함해 이만큼(실패 로그 수집의 최대 기간 90일보다 짧아도 된다: 그 앞은 캐시가 본다).
KEEP_DAYS = 30
#: 12/21 전 회전 로그(데이터 폴더 바로 아래) — 읽기만 하고, 오래되면 지운다.
LEGACY_NAMES = ("app.log",) + tuple(f"app.log.{i}" for i in range(1, 6))
_DAY_FILE = re.compile(r"^app_(\d{4}-\d{2}-\d{2})\.log$")


class DailyFileHandler(logging.FileHandler):
    """기록마다 그 시각의 날짜 파일(`app_YYYY-MM-DD.log`)에 덧붙인다. 날짜가 바뀌면 지금 파일을 닫고 다음 날 파일을 연다."""

    def __init__(self, folder: Path):
        self._folder = Path(folder)
        super().__init__(self._path_for(dt.date.today()), encoding="utf-8", delay=True)

    def _path_for(self, day: dt.date) -> str:
        return os.path.abspath(self._folder / f"app_{day:%Y-%m-%d}.log")

    def emit(self, record: logging.LogRecord) -> None:   # Handler.handle 이 잠근 채 부른다
        path = self._path_for(dt.date.fromtimestamp(record.created))
        if path != self.baseFilename:
            if self.stream is not None:
                self.stream.close()
                self.stream = None                         # FileHandler.emit 이 새 이름으로 다시 연다
            self.baseFilename = path
        super().emit(record)


def day_of(p: Path) -> Optional[dt.date]:
    """`app_YYYY-MM-DD.log` 이면 그 날짜, 아니면 None."""
    m = _DAY_FILE.match(p.name)
    if not m:
        return None
    try:
        return dt.date.fromisoformat(m[1])
    except ValueError:
        return None


def log_files(root: Path, since: Optional[dt.date] = None) -> List[Path]:
    """읽을 로그 파일 — 옛 회전 로그(있으면) 다음에 날짜 파일을 날짜 순으로. `since` 앞 날짜 파일은 뺀다.
    `root` 는 데이터 폴더(그 아래 `logs/`)."""
    out = [root / n for n in reversed(LEGACY_NAMES) if (root / n).is_file()]
    folder = root / "logs"
    if folder.is_dir():
        days = sorted((d, p) for p in folder.iterdir() if (d := day_of(p)) is not None and p.is_file())
        out += [p for d, p in days if since is None or d >= since]
    return out


def prune_old_logs(root: Path, today: Optional[dt.date] = None, keep_days: int = KEEP_DAYS) -> List[Path]:
    """`keep_days` 일보다 오래된 날짜 파일과 옛 회전 로그를 지운다. 지운 파일 목록. 데이터 폴더(로컬)만 본다."""
    today = today or dt.date.today()
    cutoff = today - dt.timedelta(days=keep_days - 1)
    gone: List[Path] = []
    folder = root / "logs"
    old = [p for p in folder.iterdir() if (d := day_of(p)) is not None and d < cutoff] if folder.is_dir() else []
    for n in LEGACY_NAMES:
        p = root / n
        try:
            if p.is_file() and dt.date.fromtimestamp(p.stat().st_mtime) < cutoff:
                old.append(p)
        except OSError as e:
            soft_fail("logs.prune_stat", e, str(p))
    for p in old:
        try:
            p.unlink()
            gone.append(p)
        except OSError as e:                               # 다른 프로그램이 열고 있으면 다음 시작 때 다시 지운다
            soft_fail("logs.prune", e, str(p))
    return gone


def setup_logging(console: bool = True) -> logging.Logger:
    """console=False(CLI) 면 터미널로는 내보내지 않는다 — CLI 는 자기 출력이 따로 있어 같은 줄이 두 번 찍힌다."""
    logger = logging.getLogger("aoi")
    if getattr(logger, "_aoi_configured", False):
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        fh = DailyFileHandler(paths.log_dir())
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    except OSError:
        pass
    if console and (os.environ.get("AOI_DEBUG") == "1" or sys.stderr is not None and sys.stderr.isatty()):
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        logger.addHandler(sh)
    logger._aoi_configured = True  # type: ignore[attr-defined]
    try:
        prune_old_logs(paths.data_root())
    except OSError as e:                                   # 로그 정리 때문에 시작을 막지 않는다
        soft_fail("logs.prune_dir", e)
    return logger
