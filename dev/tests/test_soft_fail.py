"""막지 않고 넘기되 세고 알리는 장치(12/16, 개선점 RC3) — `aoi_capacity/utils/soft_fail.py`.

1. soft_fail 은 흐름을 막지 않고, 건수를 세고, app.log 에 WARNING 을 남긴다(같은 위치는 몇 줄까지만).
2. 수집 결과 알림에 '막지 않고 넘긴 문제 n건' 이 붙는다(처음엔 숫자만, 자세히는 로그).
3. ★ 새로 `except …: pass` 를 쓰면 이 시험이 실패한다 — 사람이 알아야 할 실패면 `soft_fail(...)`,
   정말 몰라도 되는 곳(임시 파일 정리 등)이면 아래 BASELINE 을 그 파일 한 칸 올리고 이유를 주석에 적는다.
"""
from __future__ import annotations

import ast
import os
import logging
from collections import Counter
from pathlib import Path

from aoi_capacity.utils import soft_fail as sf

ROOT = Path(__file__).resolve().parents[2]

#: 12/16 지금 남아 있는 `except …: pass` 수(파일마다). 줄이는 것은 언제든 좋고, 늘리려면 이 숫자를 같이 고친다.
BASELINE = {
    "aoi_capacity/cli.py": 1,
    "aoi_capacity/collect.py": 6,
    "aoi_capacity/devices.py": 2,
    "aoi_capacity/kla.py": 1,
    "aoi_capacity/nas_guard.py": 1,
    "aoi_capacity/perf_test.py": 2,
    "aoi_capacity/publish.py": 5,
    "aoi_capacity/ui/pages/collect_page.py": 2,
    "aoi_capacity/ui/widgets/loading_overlay.py": 1,
    "aoi_capacity/utils/logs.py": 1,
    "aoi_capacity/utils/shortcut.py": 2,
    "aoi_capacity/utils/soft_fail.py": 1,
    "aoi_capacity/utils/updater.py": 6,
}


def _silent_swallows() -> Counter:
    c: Counter = Counter()
    for p in sorted((ROOT / "aoi_capacity").rglob("*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            if isinstance(n, ast.ExceptHandler) and len(n.body) == 1 and isinstance(n.body[0], ast.Pass):
                c[p.relative_to(ROOT).as_posix()] += 1
    return c


def test_no_new_silent_except_pass():
    now = _silent_swallows()
    grew = {f: (BASELINE.get(f, 0), n) for f, n in now.items() if n > BASELINE.get(f, 0)}
    assert not grew, ("새 `except …: pass` 가 생겼습니다(파일: 기준 → 지금): "
                      f"{grew}\n  사람이 알아야 할 실패면 `soft_fail(\"위치\", e)` 로 바꾸고, 정말 몰라도 되면 BASELINE 을 올리며 이유를 적으세요.")


def test_soft_fail_counts_logs_and_never_raises(caplog):
    sf._reset_for_tests()
    caplog.set_level(logging.WARNING, logger="aoi.soft_fail")
    for i in range(sf.LOG_PER_WHERE + 3):
        sf.soft_fail("x.where", OSError(f"boom{i}"), "detail")
    sf.soft_fail("y.where")                              # 예외 없이도 된다
    assert sf.pending() == {"x.where": sf.LOG_PER_WHERE + 3, "y.where": 1}
    lines = [r for r in caplog.records if r.name == "aoi.soft_fail"]
    assert len(lines) == sf.LOG_PER_WHERE + 1              # 같은 위치는 몇 줄까지만 — 로그가 넘치지 않게
    assert all(r.levelno == logging.WARNING for r in lines)  # WARNING 이라 '한 번에 담기' 의 실패 목록(failures.is_failure_record)에 담긴다
    assert "x.where" in lines[0].getMessage() and "boom0" in lines[0].getMessage()
    assert sf.drain() == {"x.where": sf.LOG_PER_WHERE + 3, "y.where": 1}
    assert sf.drain() == {} and sf.pending() == {}         # 한 번만 알린다


def test_soft_fail_shows_as_one_outcome_item():
    from aoi_capacity import i18n
    from aoi_capacity.workers.collector import WARN_SOFT_FAIL, CollectResult, STATE_COMPLETED_WITH_WARNINGS
    r = CollectResult(rows=1, devices=1, warnings=[{"kind": WARN_SOFT_FAIL, "n": 3, "where": ["params.read_file", "updater.truststore"]}])
    assert r.state == STATE_COMPLETED_WITH_WARNINGS
    items = r.outcome_items
    assert len(items) == 1 and items[0]["head"] == i18n.KO.OUTCOME_SOFT_FAIL_HEAD_FMT.format(n=3)
    assert items[0]["action"] == "log" and "params.read_file" in items[0]["tip"]
    assert any("3건" in line for line in r.warning_lines)


def test_devices_csv_append_failure_is_counted(monkeypatch):
    """K3 의 실물: 장비 목록 덧붙이기가 실패해도 시작은 막지 않지만, 이제 센다."""
    from aoi_capacity import devices
    from aoi_capacity.utils import paths
    sf._reset_for_tests()
    dst = paths.devices_csv_path()
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("name,path\n", encoding="utf-8")

    def boom(_p):
        raise OSError("locked")
    monkeypatch.setattr(devices, "ensure_kla_rows", boom)
    assert paths.ensure_user_files() is False             # 시작은 그대로 이어진다
    assert sf.pending().get("paths.devices_csv_append") == 1


def _boot_root(monkeypatch, tmp_path):
    from aoi_capacity.utils import paths
    from aoi_capacity.utils import updater
    root = tmp_path / "inst"
    app = root / "app"
    app.mkdir(parents=True)
    (app / ".boot_pending").write_text("1", encoding="ascii")
    (root / "app.old" / "x").mkdir(parents=True)
    monkeypatch.setenv(paths.APP_HOME_ENV, str(root))
    monkeypatch.setattr(updater, "_app_root", lambda: app)
    return root, updater


def test_confirm_boot_counts_rename_failure(monkeypatch, tmp_path):
    """옛 폴더(app.old)가 잠겨 이름을 못 바꾸면 그냥 넘기지 않고 센다(PR 32 Codex 검토)."""
    root, updater = _boot_root(monkeypatch, tmp_path)
    monkeypatch.setattr(updater, "_move_aside", lambda p: None)
    updater.confirm_boot()
    assert sf.pending().get("updater.confirm_boot_cleanup") == 1
    assert (root / "app.old").is_dir()


def test_confirm_boot_counts_delete_failure_but_keeps_going(monkeypatch, tmp_path):
    """이름을 바꾼 뒤 지우다 실패해도 멈추지 않고, 실패를 한 번 센다."""
    root, updater = _boot_root(monkeypatch, tmp_path)
    real_unlink = os.unlink
    (root / "app.old" / "x" / "locked.txt").write_text("x", encoding="ascii")
    (root / "app.old" / "free.txt").write_text("x", encoding="ascii")

    def boom(path, *a, **k):
        if str(path).endswith("locked.txt"):
            raise PermissionError("잠김")
        return real_unlink(path, *a, **k)

    monkeypatch.setattr(os, "unlink", boom)
    updater.confirm_boot()
    assert sf.pending().get("updater.confirm_boot_cleanup") == 1
    left = [p.name for p in root.rglob("*.txt")]
    assert left == ["locked.txt"]
