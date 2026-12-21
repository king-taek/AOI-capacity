"""날짜별 로그(12/21 현택 요청, `aoi_capacity/utils/logs.py`).

1. 기록은 그 시각의 날짜 파일 `logs/app_YYYY-MM-DD.log` 로 간다 — 자정을 넘기면 다음 기록부터 새 파일(이름 바꾸는 회전 없음).
2. `KEEP_DAYS` 일보다 오래된 날짜 파일과, 그만큼 손대지 않은 옛 `app.log*` 는 지운다. 다른 파일은 건드리지 않는다.
3. 읽을 목록은 옛 파일 → 날짜 파일 순, 기간 앞 날짜 파일은 뺀다.
"""
from __future__ import annotations

import datetime as dt
import logging
import os

from aoi_capacity.utils import logs


def _rec(msg: str, when: dt.datetime) -> logging.LogRecord:
    r = logging.LogRecord("aoi.t", logging.INFO, __file__, 1, msg, None, None)
    r.created = when.timestamp()
    return r


def test_handler_switches_file_when_the_day_changes(tmp_path):
    tmp_path = tmp_path / "d"                                                  # conftest 가 tmp_path 에 데이터 홈을 둔다
    tmp_path.mkdir()
    h = logs.DailyFileHandler(tmp_path)
    h.setFormatter(logging.Formatter("%(message)s"))
    try:
        h.handle(_rec("밤 줄", dt.datetime(2026, 12, 20, 23, 59, 59)))
        h.handle(_rec("자정 뒤 줄", dt.datetime(2026, 12, 21, 0, 0, 1)))
        h.handle(_rec("같은 날 또", dt.datetime(2026, 12, 21, 9, 0, 0)))
    finally:
        h.close()
    assert (tmp_path / "app_2026-12-20.log").read_text(encoding="utf-8") == "밤 줄\n"
    assert (tmp_path / "app_2026-12-21.log").read_text(encoding="utf-8") == "자정 뒤 줄\n같은 날 또\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["app_2026-12-20.log", "app_2026-12-21.log"]


def test_handler_opens_nothing_until_the_first_record(tmp_path):
    tmp_path = tmp_path / "d"
    tmp_path.mkdir()
    h = logs.DailyFileHandler(tmp_path)
    h.close()
    assert list(tmp_path.iterdir()) == []


def test_prune_keeps_recent_days_and_unrelated_files(tmp_path):
    today = dt.date(2026, 12, 21)
    d = tmp_path / "logs"
    d.mkdir()
    keep_first = today - dt.timedelta(days=logs.KEEP_DAYS - 1)
    for day in (today, keep_first, keep_first - dt.timedelta(days=1), dt.date(2026, 1, 1)):
        (d / f"app_{day:%Y-%m-%d}.log").write_text("x", encoding="utf-8")
    (d / "메모.txt").write_text("x", encoding="utf-8")
    (d / "app_2026-13-40.log").write_text("x", encoding="utf-8")             # 날짜가 아니면 건드리지 않는다
    old_legacy, new_legacy = tmp_path / "app.log.3", tmp_path / "app.log"
    old_legacy.write_text("x", encoding="utf-8")
    new_legacy.write_text("x", encoding="utf-8")
    long_ago = dt.datetime(2026, 10, 1).timestamp()
    os.utime(old_legacy, (long_ago, long_ago))
    os.utime(new_legacy, (dt.datetime(2026, 12, 19).timestamp(),) * 2)
    (tmp_path / "prefs.json").write_text("{}", encoding="utf-8")

    gone = logs.prune_old_logs(tmp_path, today=today)

    assert sorted(p.name for p in gone) == sorted([f"app_{keep_first - dt.timedelta(days=1):%Y-%m-%d}.log", "app_2026-01-01.log", "app.log.3"])
    assert sorted(p.name for p in d.iterdir()) == sorted([f"app_{today:%Y-%m-%d}.log", f"app_{keep_first:%Y-%m-%d}.log", "메모.txt", "app_2026-13-40.log"])
    assert new_legacy.exists() and (tmp_path / "prefs.json").exists()


def test_prune_without_logs_folder_is_quiet(tmp_path):
    assert logs.prune_old_logs(tmp_path, today=dt.date(2026, 12, 21)) == []


def test_log_files_order_and_since(tmp_path):
    d = tmp_path / "logs"
    d.mkdir()
    for name in ("app_2026-12-21.log", "app_2026-12-19.log", "app_2026-11-01.log", "기타.log"):
        (d / name).write_text("x", encoding="utf-8")
    (tmp_path / "app.log").write_text("x", encoding="utf-8")
    (tmp_path / "app.log.2").write_text("x", encoding="utf-8")
    got = [p.relative_to(tmp_path).as_posix() for p in logs.log_files(tmp_path, since=dt.date(2026, 12, 1))]
    assert got == ["app.log.2", "app.log", "logs/app_2026-12-19.log", "logs/app_2026-12-21.log"]
    assert len(logs.log_files(tmp_path)) == 5
