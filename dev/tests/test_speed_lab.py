"""속도 실험 도구(scripts/speed_lab.py) 계약.

1. 장비 NAS 는 읽기만 — 돌리고 난 뒤 가짜 NAS 의 파일 · 시각이 그대로다. NAS 함수는 모두 `gate` 를 지나고 범위 밖 장비는 열지 않는다.
2. 공유 폴더에는 시험 폴더 안에만 쓰고 끝나면 남기지 않는다. 장비 NAS 와 같은 공유면 쓰지 않는다. 건너뛰면 아무것도 만들지 않는다.
3. 결과 zip 에 결과와 앱 로그(회전분 포함)가 들어 있다. 실험 하나가 실패해도 zip 은 나온다.
4. '지금 방식' 과 '잘게 나눠' 는 **같은 파일들**을 읽는다(그래야 비교가 된다).
5. 표준 라이브러리만 쓰고, 장비 목록 · 파라미터 파일 목록이 앱과 같다.
"""
from __future__ import annotations

import ast
import datetime as dt
import importlib.util
import json
import os
import sys
import time
import zipfile
from pathlib import Path

import pytest

from aoi_capacity import collect, devices, params, scope

_SRC = Path(__file__).resolve().parents[2] / "scripts" / "speed_lab.py"
_spec = importlib.util.spec_from_file_location("speed_lab", _SRC)
sl = importlib.util.module_from_spec(_spec)
sys.modules["speed_lab"] = sl
_spec.loader.exec_module(sl)

JOB, SETUP = "2D@R2-GA285AAB_0859840PD-0A", "6321"
LOGO = "A" * 40000


def _ts(t):
    return f"{t.day:02d}-{sl.MONTHS[t.month - 1]}-{t.year % 100:02d} {t.strftime('%I:%M:%S %p')}"


def _report(dev: Path, k: int, t: dt.datetime, wafers: int):
    lot = f"LOT{k:03d}"
    rows = "".join(f"<tr><td>{lot}</td><td>W{w:02d}</td><td>0</td><td>45</td><td>100%</td><td>Pass</td></tr>" for w in range(wafers))
    html = (f'<html><body><img src="data:image/png;base64,{LOGO}"/><table><tr><td>Batch Start:</td><td>{_ts(t)}</td></tr>'
            f"<tr><td>Batch End:</td><td>{_ts(t + dt.timedelta(minutes=wafers))}</td></tr><tr><td>Job/Setup:</td><td>{JOB}/{SETUP}</td></tr></table>"
            f"<table><tr><th>Lot</th><th>Wafer ID</th><th>Faults</th><th>Scanned Dice</th><th>Yield</th><th>Pass/Fail</th></tr>{rows}</table></body></html>")
    rep = dev / "Report" / f"{JOB}_{SETUP}_{lot}_{t.year % 100:02d}-{sl.MONTHS[t.month - 1]}-{t.day:02d}_({t.strftime('%H.%M.%S')})_BatchReport.htm"
    rep.parent.mkdir(parents=True, exist_ok=True)
    rep.write_text(html, encoding="utf-8")
    e = (t + dt.timedelta(minutes=wafers)).timestamp()
    os.utime(rep, (e, e))
    for w in range(wafers):
        wd = dev / "Scanresult" / JOB / SETUP / lot / f"W{w:02d}"
        (wd / "Zones").mkdir(parents=True)
        s = t + dt.timedelta(minutes=w)
        (wd / "WaferInfo.ini").write_text(f"[AutoCycleInfo]\nWaferStartTime={_ts(s)}\nWaferEndTime={_ts(s + dt.timedelta(seconds=50))}\n"
                                          f"UseLot={lot}\nUseWaferID=W{w:02d}\n", encoding="utf-8")
        for f in ("ScanLog.ini", "Recipe.ini", "RTP.txt", "Zones/a.ini", "Zones/b.ini"):
            (wd / f).write_text("[a]\nb=1\n", encoding="utf-8")


@pytest.fixture
def field(tmp_path):
    """가짜 NAS(허용 3대 + 범위 밖 AOI-99) + 실제 수집기로 만든 앱 데이터 폴더 + 배포 폴더."""
    nas, data, share = tmp_path / "nas", tmp_path / "data", tmp_path / "share"
    now = dt.datetime.now().replace(microsecond=0)
    for n in ("AOI-1", "AOI-2", "AOI-99"):
        for k in range(20 if n != "AOI-99" else 1):
            _report(nas / n, k, now - dt.timedelta(days=3 + k % 9, minutes=17 * k), 1 + k % 7)
    for a, b in (("Report", "Reports"), ("Scanresult", "ScanResult")):     # 장비마다 폴더 이름이 조금씩 다르다
        (nas / "AOI-2" / a).rename(nas / "AOI-2" / b)
    day = f"{now:%Y-%m-%d}"
    (nas / "K1" / day / "LOTA" / f"{day}-00-01_1").mkdir(parents=True)
    data.mkdir()
    share.mkdir()
    (share / "이미 있는 배포.html").write_text("그대로", encoding="utf-8")
    (data / "devices.csv").write_text("장비명,NAS경로,폴더,사용,메모\n" + "".join(f"{n},{nas},{n},Y,\n" for n in ("AOI-1", "AOI-2", "AOI-99"))
                                      + f"K1,{nas / 'K1'},,Y,\n", encoding="utf-8-sig")
    cfg = dict(collect.DEFAULT_CONFIG, devices_csv=str(data / "devices.csv"), output_dir=str(data), cache_file=str(data / "aoi_cache.json"),
               publish_dir="", publish_full_dir="")
    collect.collect(cfg, backfill=True)
    (data / "prefs.json").write_text(json.dumps({"publish_dir": str(share)}), encoding="utf-8")
    (data / "app.log").write_text(
        "2026-12-22 09:00:00,001 INFO aoi.collect: [수집 상세] 수집 · 수집기 1\n  단계(ms): devices_ms=10 · list_ms=20000 · read_ms=91000 · total_ms=150000\n"
        "2026-12-22 09:00:01,001 INFO aoi.collect: 캐시 저장 세부: 쓰기 20000ms · 다시 읽어 검증 13000ms · 파일 32MB\n", encoding="utf-8")
    (data / "app.log.1").write_text("옛 로그\n", encoding="utf-8")
    (data / "collect.log").write_text("예약 수집\n", encoding="utf-8")
    return nas, data, share


def _tree(root: Path):
    return {str(p.relative_to(root)): (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None) for p in sorted(root.rglob("*"))}


def _run(data, out, *extra):
    out.mkdir(exist_ok=True)
    rc = sl.main(["--data", str(data), "--out", str(out), "--no-pause", "--scale", "0.01", *extra])
    [z] = out.glob("AOI_속도실험_결과_*.zip")
    with zipfile.ZipFile(z) as f:
        return rc, set(f.namelist()), json.loads(f.read("결과.json")), f.read("요약.txt").decode("utf-8-sig")


def test_full_run_reads_only_and_packs_the_app_logs(field, tmp_path, monkeypatch):
    nas, data, share = field
    before, data_before, share_before = _tree(nas), _tree(data), _tree(share)
    seen = []
    for name in ("open", "scandir", "stat"):
        real = getattr(os, name)
        monkeypatch.setattr(sl.os, name, lambda p, *a, _r=real, **k: (seen.append(str(p)), _r(p, *a, **k))[1])
    rc, names, res, text = _run(data, tmp_path / "out", "--yes-upload")
    monkeypatch.undo()
    assert rc == 0 and res["errors"] == []
    assert {"결과.json", "요약.txt", "진행.txt", "앱로그/app.log", "앱로그/app.log.1", "앱로그/collect.log", "앱로그/prefs.json"} <= names
    assert not any("aoi_cache" in n for n in names)                    # 캐시 내용은 담지 않는다
    assert res["steps"]["4"]["small"]["지금 방식 4줄"]["n"] and res["steps"]["2"]["ini"]["앱 방식"]["n"]
    assert _tree(nas) == before and _tree(data) == data_before and _tree(share) == share_before
    assert res["material"]["reports"] == 40 and res["unreachable"] == []
    assert any("AOI-1" in p for p in seen) and not any("AOI-99" in p for p in seen)
    assert set(res["steps"]) == {"0", "1", "2", "3", "4", "5", "6", "7"} | ({"8"} if os.name == "nt" else set())
    assert res["steps"]["1"]["runs"][-1]["phases"]["read_ms"] == 91000 and "read 91" in text
    assert res["steps"]["7"]["ms"]["앱 방식(지금)"] and res["steps"]["7"]["left_behind"] == []


def test_no_upload_leaves_the_share_alone_and_a_broken_step_still_gives_a_zip(field, tmp_path, monkeypatch):
    _nas, data, share = field

    def boom(lab, ctx):
        raise RuntimeError("고장")

    monkeypatch.setattr(sl, "step_methods", boom)
    monkeypatch.setattr(sl.Upload, "open", lambda self: pytest.fail("건너뛰었는데 시험 폴더를 만들었다"))
    _rc, names, res, _text = _run(data, tmp_path / "out", "--no-upload")
    assert "앱로그/app.log" in names and [e["error"] for e in res["errors"]] == ["RuntimeError: 고장"]
    assert res["steps"]["7"]["refused"] and [p.name for p in share.iterdir()] == ["이미 있는 배포.html"]


def test_upload_refuses_device_nas_in_any_spelling(monkeypatch):
    drives = {"X:": r"\\10.142.80.90\aoi", "S:": r"\\k5cifsn2\k5tsvdata$"}
    monkeypatch.setattr(sl, "wnet_unc", drives.get)
    monkeypatch.setattr(sl, "host_ids", lambda h: {h, "10.1.2.3"} if h in ("k5cifsn2", "10.1.2.3") else {h})
    monkeypatch.setattr(sl.os.path, "isabs", lambda p: True)
    devs = [{"name": "AOI-1", "path": r"X:\AOI-1"}, {"name": "AOI-9", "path": r"\\10.1.2.3\k5tsvdata$\AOI-9"}]
    for bad in (r"X:\AOI-1\배포", r"\\10.142.80.90\aoi\배포", r"S:\배포", r"\\k5cifsn2\k5tsvdata$\배포", ""):
        with pytest.raises(sl.Refused):
            sl.check_publish(bad, devs)
    sl.check_publish(r"\\k5cifsn2\team$\배포", devs)                     # 같은 서버의 다른 공유는 된다(앱과 같다)


def test_gate_blocks_everything_outside_the_allowed_devices(tmp_path, monkeypatch):
    monkeypatch.setattr(sl, "_GATE", ())
    for n in ("AOI-1", "AOI-10"):
        (tmp_path / n).mkdir()
        (tmp_path / n / "a.ini").write_text("x", encoding="utf-8")
    with pytest.raises(sl.OutOfScope):                                  # 아무것도 허용하지 않은 상태
        sl.nas_read_app(str(tmp_path / "AOI-1" / "a.ini"))
    sl.set_gate([str(tmp_path / "AOI-1")])
    assert sl.nas_read_app(str(tmp_path / "AOI-1" / "a.ini"))[0] == b"x"
    for fn in (sl.nas_read_app, sl.nas_read_nostat, sl.nas_read_plain, sl.nas_scandir, sl.nas_mtime):
        with pytest.raises(sl.OutOfScope):                              # AOI-1 이 AOI-10 을 열어 주지 않는다
            fn(str(tmp_path / "AOI-10" / "a.ini"))


def test_both_ways_of_splitting_read_the_same_files(field, monkeypatch):
    nas, _data, _share = field
    sl.set_gate([str(nas / "AOI-1")])
    lot = nas / "AOI-1" / "Scanresult" / JOB / SETUP / "LOT006"
    rep = {"path": str(next((nas / "AOI-1" / "Report").glob("*LOT006*"))), "wafers": sorted(str(p) for p in lot.iterdir())}
    got = {}
    for mk in (sl.job_seq, sl.job_flat):
        paths, m = [], sl.Meter()
        monkeypatch.setattr(m, "read", lambda rd, p, paths=paths: paths.append(p))
        sl.run_pool({"a": [mk(m, rep, [])]}, 4, m)
        got[mk.__name__] = sorted(paths)
    assert got["job_seq"] == got["job_flat"]
    assert len(got["job_seq"]) == 1 + 7 * 2 + 1 + 4                      # Report · Wafer 7장의 INI 둘 · RecipesInfo · 파라미터 4개


def test_skip_logo_keeps_the_table_and_falls_back_when_the_logo_differs(tmp_path, monkeypatch):
    monkeypatch.setattr(sl, "_GATE", ())
    sl.set_gate([str(tmp_path)])
    p, stat = tmp_path / "r.htm", {}
    raw = ('<img src="data:image/png;base64,' + LOGO + '"/><table>' + "<td>W</td>" * 3000 + "</table>").encode()
    p.write_bytes(raw)
    [span] = sl.report_shape(raw)["logos"]
    data, _ = sl.nas_read_skip_logo(span[1] - span[0], stat)(str(p))
    assert data.endswith(raw[span[1]:]) and len(data) < len(raw) - 20000 and stat == {"skipped": 1}
    data, _ = sl.nas_read_skip_logo(span[1] - span[0] - 500, stat)(str(p))    # 로고 길이가 다른 Report → 통째로
    assert data == raw and stat["mismatch"] == 1


def test_feed_never_hands_out_a_file_twice():
    reps = [{"group": "n", "path": f"r{i}", "wafers": [f"r{i}/w{j}" for j in range(3)]} for i in range(10)]
    f = sl.Feed(reps, 1)
    f.keep = 0.5
    got = [p for p in iter(lambda: f.ini("n"), None)]
    assert len(got) == len(set(got)) == 15 and f.left() == {"n": 5}      # 절반은 뒤 실험의 몫으로 남는다
    f.keep = 0.0
    used = {os.path.dirname(os.path.dirname(p)) for p in got}
    assert not used & {r["path"] for r in f.reports("n", 99)}


def test_result_does_not_land_on_the_nas(tmp_path):
    dev = tmp_path / "AOI-1"
    dev.mkdir()
    assert sl.result_folder(str(dev), [{"path": str(dev)}]) != dev


def test_lists_match_the_app_and_only_stdlib_is_used():
    assert set(sl.CAMTEK + sl.KLA) == set(scope.DEFAULT_SCOPE)
    assert set(sl.TOP_FILES) <= set(params.TOP_FILES) and set(sl.SUB_DIRS) <= set(params.SUB_DIRS)
    assert (sl.REPORT_DIR_NAMES, sl.SCAN_DIR_NAMES) == (tuple(devices.REPORT_DIR_NAMES), tuple(devices.SCAN_DIR_NAMES))
    tree = ast.parse(_SRC.read_text(encoding="utf-8"))
    mods = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert mods <= set(sys.stdlib_module_names) | {"winreg"}
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("nas_")]
    assert len(funcs) >= 7
    for f in funcs:                                                     # NAS 를 만지는 함수는 모두 gate 를 지난다
        assert any(isinstance(c, ast.Call) and getattr(c.func, "id", "") == "gate" for c in ast.walk(f)), f.name


def test_pool_stops_at_the_deadline():
    m = sl.Meter(time.perf_counter() + 0.3)

    def again():
        time.sleep(0.01)
        return [again]

    assert 0.25 < sl.run_pool({"a": [again] * 4}, 4, m) < 2
