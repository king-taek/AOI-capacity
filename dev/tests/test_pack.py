"""한 번에 담기(12/25, `aoi_capacity/pack.py`) — 자주 보내는 자료를 버튼 하나로 zip 하나에.

- 다섯 가지(설정 · 결과 · 로그 · 장비마다 최근 Wafer 한 장 · 적은 LOT)를 고르지 않고 모두 담고, 못 담은 것은 까닭과 함께 `요약.txt` 에 적는다.
- 사진은 이름 · 크기만, 비밀번호 파일은 담지 않는다. 범위 밖 장비는 건드리지 않고 NAS 에는 아무것도 쓰지 않는다.
- 채팅에 올릴 수 있는 크기를 넘으면 `_1` · `_2` 로 나누고, 도중에 멈춰도 거기까지 담은 온전한 zip 을 남긴다.
"""
from __future__ import annotations

import ast
import csv
import datetime as dt
import io
import json
import os
import shutil
import time
import zipfile
from pathlib import Path

import pytest

from aoi_capacity import collect, nas_guard, pack
from conftest import WAFER_INI, make_cfg
from test_kla import make_kla
from test_nas_guard import _call_name, _snapshot
from test_scope_isolation import Tripwire

NOW = dt.datetime(2026, 9, 20, 9, 12)
WAFER = ("Scanresult", "2D@R2-GA285AAB_0859840PD-0A", "6321", "KLK-3D", "K625407-01B0")
OPTIC = "[Camera]\nMagnification=5.0\nFocusPosAboveChuck=123.4\n[Light]\nBrightField=80 ; percent\n"
ZONE = "[General]\nZoneName=BS\n[Surface]\nMaxFaultsPerDie=100\n"


def _fill_wafer(dev: Path) -> Path:
    """가짜 장비의 Wafer 폴더에 실물에 있는 종류의 파일을 더한다 — 글 파일 · 사진 · 큰 측정 파일 · 하위 폴더."""
    w = dev.joinpath(*WAFER)
    (w / "OpticPreset.ini").write_text(OPTIC, encoding="utf-8")
    (w / "RTP.txt").write_text("[BS]\nAlg=Surface\nThreshold=50 ; (gray)\n", encoding="utf-8")
    (w / "ImageProcessing.log").write_text("ok\n", encoding="utf-8")
    (w / "105484.197933.c.806054010.jpeg").write_bytes(b"\xff\xd8" + b"J" * 500)
    (w / "s_Height.dat").write_bytes(b"H" * 700)
    (w / "Zones").mkdir()
    (w / "Zones" / "BS.ini").write_text(ZONE, encoding="utf-8")
    (w / "Zones" / "map.bmp").write_bytes(b"B" * 90)
    return w


@pytest.fixture
def packed(tmp_path, fake_nas):
    """세 대를 한 번 수집한 캐시와 그 설정 — (nas, cfg, 저장 폴더)."""
    nas, csv_path = fake_nas
    devs = {"AOI-8": nas / "M-AOI-8", "AOI-9": nas / "X" / "AOI-9", "AOI-10": nas / "X" / "AOI-10"}
    csv_path.write_text("장비명,NAS경로,폴더,사용,메모\n" + "".join(f"{n},{p},,Y,\n" for n, p in devs.items()), encoding="utf-8-sig")   # 현장처럼 장비 이름 그대로
    for dev in devs.values():
        _fill_wafer(dev)
    cfg = make_cfg(tmp_path, csv_path)
    collect.collect(cfg)
    return nas, cfg, tmp_path / "pack"


def _run(cfg, out, lots="", days=30, now=NOW, **kw):
    kw.setdefault("log", lambda m: None)
    return pack.run(cfg, days, lots, str(out), now=now, **kw)


def _open(res) -> dict:
    """결과 zip 들을 모두 풀어 {이름: 바이트}."""
    got = {}
    for f in res["files"]:
        with zipfile.ZipFile(f) as z:
            assert z.testzip() is None
            for n in z.namelist():
                assert n not in got, n
                got[n] = z.read(n)
    return got


def _tsv(raw: bytes) -> list:
    lines = raw.decode("utf-8-sig").rstrip("\n").split("\n")
    head = lines[0].split("\t")
    return [dict(zip(head, ln.split("\t"))) for ln in lines[1:]]


def test_days_are_clamped():
    assert [pack.clamp_days(v) for v in (0, 7, 500, "x")] == [1, 7, 365, 30]


# ── 한 장에 모두 ────────────────────────────────────────────────────────────
def test_one_zip_holds_all_kinds_and_nas_is_untouched(packed):
    nas, cfg, out = packed
    before = _snapshot(nas)
    res = _run(cfg, out)
    assert [os.path.basename(f) for f in res["files"]] == ["AOI_0920_0912.zip"]
    assert res["bytes"] == os.path.getsize(res["files"][0]) and not res["stopped"]
    got = _open(res)
    assert {n.split("/")[0] for n in got} == {"요약.txt", "1_설정", "2_결과", "3_로그", "4_장비별"}    # LOT 을 안 적으면 5_LOT 은 없다
    assert {"3_로그/장비상태.tsv", "3_로그/실패목록.tsv", "3_로그/devices.csv", "3_로그/수집기_설정.json"} <= set(got)
    for dev in ("AOI-8", "AOI-9", "AOI-10"):
        assert got[f"4_장비별/{dev}/WaferInfo.ini"].decode("utf-8").replace("\r\n", "\n") == WAFER_INI
    assert sorted(p.name for p in out.iterdir()) == ["AOI_0920_0912.zip"]                      # 임시 파일이 남지 않는다
    assert _snapshot(nas) == before


def test_running_twice_in_one_minute_keeps_the_first_file(packed):
    _nas, cfg, out = packed
    a, b = _run(cfg, out), _run(cfg, out)
    assert a["files"] != b["files"] and all(os.path.isfile(f) for f in a["files"] + b["files"])


def test_photos_are_only_listed(packed, monkeypatch):
    nas, cfg, out = packed
    opened = []
    for name in ("read_head", "read_bytes"):
        real = getattr(nas_guard, name)
        monkeypatch.setattr(nas_guard, name, lambda p, *a, _r=real, **k: (opened.append(str(p)), _r(p, *a, **k))[1])
    got = _open(_run(cfg, out))
    assert any(p.endswith("BS.ini") for p in opened)
    assert not [p for p in opened if p.endswith((".jpeg", ".dat", ".bmp"))]
    rows = {(r["장비"], r["파일"]): r for r in _tsv(got["4_장비별/파일_목록.tsv"])}
    assert rows["AOI-9", "105484.197933.c.806054010.jpeg"]["크기"] == "502"
    assert rows["AOI-9", "Zones/map.bmp"]["담은 곳"] == "" and rows["AOI-9", "s_Height.dat"]["크기"] == "700"
    assert rows["AOI-9", "Zones/BS.ini"]["담은 곳"] == "4_장비별/AOI-9/Zones/BS.ini"
    assert not [n for n in got if n.endswith((".jpeg", ".dat", ".bmp"))]


def test_a_huge_text_file_is_cut_and_said_so(packed, monkeypatch):
    nas, cfg, out = packed
    monkeypatch.setattr(pack, "MAX_FILE_BYTES", 40)
    got = _open(_run(cfg, out))
    row = next(r for r in _tsv(got["4_장비별/파일_목록.tsv"]) if (r["장비"], r["파일"]) == ("AOI-9", "WaferInfo.ini"))
    assert len(got[row["담은 곳"]]) == 40 and "앞" in row["비고"]


# ── 1_설정 ──────────────────────────────────────────────────────────────────
def _norm(rel: str, text: str) -> str:
    from aoi_capacity import params
    return params.normalize(rel, text.encode())


def _with_params(cfg, scans) -> None:
    """캐시의 설정 저장소를 (장비, Job, 시각, {파일: 원문}) 목록으로 바꾼다."""
    from aoi_capacity import params
    cache = collect.read_cache_file(cfg["cache_file"])
    store = params.empty_store()
    for i, (dev, job, t, files) in enumerate(scans):
        params.put(store, f"dev:{dev}|r{i}.htm", dev=dev, job=job, setup="S1", t=t, report=f"{job}_S1_LOT{i}_26-Sep-01_(01.02.03)_BatchReport.htm",
                   files={rel: _norm(rel, text) for rel, text in files.items()})
    cache["params"] = store
    collect._save_cache(cfg, cache)


def test_settings_hold_jobs_in_use_with_their_whole_history(packed):
    _nas, cfg, out = packed
    old, new = OPTIC.replace("80 ;", "70 ;"), OPTIC
    _with_params(cfg, [("AOI-9", "JOB A", "2026-03-01 10:00", {"OpticPreset.ini": old, "Zones/BS.ini": ZONE}),
                       ("AOI-9", "JOB_A", "2026-09-10 10:00", {"OpticPreset.ini": new, "Zones/BS.ini": ZONE}),   # 표기만 다른 같은 Job
                       ("AOI-10", "JOB OLD", "2026-03-02 10:00", {"OpticPreset.ini": OPTIC.replace("5.0", "9.9")})])
    got = _open(_run(cfg, out))
    scans = _tsv(got["1_설정/스캔목록.tsv"])
    assert [(s["장비"], s["Job"], s["시각"], s["LOT"]) for s in scans] == [
        ("AOI-9", "JOB A", "2026-03-01 10:00", "LOT0"), ("AOI-9", "JOB_A", "2026-09-10 10:00", "LOT1")]     # 기간 밖 기록까지, 안 쓰는 Job 은 뺀다
    bundle = {b["설정묶음"]: b["내용번호"].split() for b in _tsv(got["1_설정/설정묶음.tsv"])}
    a, b = (bundle[s["설정묶음"]] for s in scans)
    assert len(set(a) & set(b)) == 1 and len(set(a) ^ set(b)) == 2                               # Zone 은 같고 OpticPreset 만 다르다
    text = got["1_설정/내용/OpticPreset.ini.txt"].decode("utf-8")
    assert "BrightField=70 ; percent" in text and "BrightField=80 ; percent" in text and "9.9" not in text
    block = text.split("### ")[1].splitlines()                                                   # 머리 = 번호 · 원래 파일 이름, 아래는 장비 파일과 같은 INI 모양
    assert block[0].split("\t")[0] in a and block[0].split("\t")[1] == "OpticPreset.ini"
    assert block[1:3] == ["[Camera]", "Magnification=5.0"]
    assert "MaxFaultsPerDie=100" in got["1_설정/내용/Zones.txt"].decode("utf-8")


def test_rtp_text_keeps_algorithm_lines():
    from aoi_capacity import params
    norm = params.normalize("RTP.txt", b"[BS]\nAlg=Surface\nThreshold=50 ; (gray)\nAlg=Bump\nSize=3\n[SS]\nAlg=Bump\nSize=4\n")
    assert pack.ini_text(norm).splitlines() == ["[BS]", "Alg=Surface", "Threshold=50 ; gray", "Alg=Bump", "Size=3", "[SS]", "Alg=Bump", "Size=4"]


# ── 2_결과 ──────────────────────────────────────────────────────────────────
def _with_rows(cfg, rows) -> None:
    """캐시의 Report 를 (장비, 배치 시작, LOT, Wafer) 한 줄짜리로 바꾼다."""
    cache = collect.read_cache_file(cfg["cache_file"])
    cache["reports"] = {f"dev:{dev}|r{i}.htm": {"device": dev, "device_key": f"dev:{dev}", "path": f"/x/{dev}/Report/r{i}.htm", "rel": f"r{i}.htm",
                                               "mtime": float(i), "rows": [{**dict.fromkeys(collect.OUT_COLS, ""), "device": dev, "job": "J", "setup": "S",
                                                                            "lot": lot, "wafer_id": w, "batch_start": start, "status": "Pass",
                                                                            "ini_match": "EXACT", "report": f"r{i}.htm"}]}
                       for i, (dev, start, lot, w) in enumerate(rows)}
    collect._save_cache(cfg, cache)


def test_result_table_is_split_by_month_and_clipped_to_the_period(packed):
    _nas, cfg, out = packed
    cfg["scope_devices"] = ["AOI-8", "AOI-9"]
    _with_rows(cfg, [("AOI-9", "13-Sep-26 05:25:14 PM", "KLK-3D", "W1"), ("AOI-9", "8/30/2026 1:02:03 AM", "KLK-3D", "W2"),
                     ("AOI-9", "13-Jul-26 05:25:14 PM", "KLK-3D", "OLD"), ("AOI-10", "13-Sep-26 05:25:14 PM", "KLK-3D", "OUT")])
    got = _open(_run(cfg, out))
    csvs = {n: list(csv.DictReader(io.StringIO(got[n].decode("utf-8-sig")))) for n in got if n.startswith("2_결과/")}
    assert {n: [r["wafer_id"] for r in rows] for n, rows in csvs.items()} == {"2_결과/2026-08.csv": ["W2"], "2_결과/2026-09.csv": ["W1"]}
    assert list(csvs["2_결과/2026-09.csv"][0]) == collect.OUT_COLS                                # 수집기가 쓰는 결과 CSV 와 같은 열


def test_a_long_month_goes_to_more_than_one_csv(packed, monkeypatch):
    _nas, cfg, out = packed
    monkeypatch.setattr(pack, "CSV_ROWS", 2)
    _with_rows(cfg, [("AOI-9", f"{d}-Sep-26 05:25:14 PM", "KLK-3D", f"W{d}") for d in (1, 2, 3)])
    got = _open(_run(cfg, out))
    n = {k: len(list(csv.DictReader(io.StringIO(v.decode("utf-8-sig"))))) for k, v in got.items() if k.startswith("2_결과/")}
    assert n == {"2_결과/2026-09.csv": 2, "2_결과/2026-09_2.csv": 1}


# ── 4_장비별 ────────────────────────────────────────────────────────────────
def test_latest_wafer_wins_and_a_missing_folder_falls_back(packed):
    nas, cfg, out = packed
    cache = collect.read_cache_file(cfg["cache_file"])
    key, entry = next((k, e) for k, e in cache["reports"].items() if e["device"] == "AOI-9")
    base = next(r for r in entry["rows"] if r["ini_match"] == "EXACT")
    for n, (lot, day) in enumerate((("GONE", "15-Sep-26"), ("NEWER", "14-Sep-26"))):
        row = {**base, "lot": lot, "batch_start": f"{day} 05:25:14 PM", "wafer_start_time": f"{day} 05:26:00 PM"}
        cache["reports"][f"{key}.{n}"] = {**entry, "rows": [row]}
    collect._save_cache(cfg, cache)
    src = (nas / "X" / "AOI-9").joinpath(*WAFER)
    shutil.copytree(src, src.parent.parent / "NEWER" / WAFER[-1])                                 # GONE 폴더는 장비에서 지워졌다
    got = _open(_run(cfg, out))
    row = next(r for r in _tsv(got["4_장비별/목록.tsv"]) if r["장비"] == "AOI-9")
    assert row["LOT"] == "NEWER" and row["스캔 시각"].startswith("2026-09-14")
    assert "GONE" in row["비고"]                                                                   # 더 최근 것을 못 연 까닭을 남긴다


def test_kla_device_gives_its_latest_result_file(tmp_path, fake_nas):
    nas, csv_path = fake_nas
    make_kla(nas / "Z")
    with open(csv_path, "a", encoding="utf-8") as f:
        f.write(f"K1,{nas / 'Z'},,Y,KLA\n")
    cfg = make_cfg(tmp_path, csv_path)
    collect.collect(cfg)
    got = _open(_run(cfg, tmp_path / "pack", now=dt.datetime(2026, 10, 6, 9, 0)))
    assert b'LotID "LOTB@2"' in got["4_장비별/K1/4DT_LOTB@2_W4.001"]                               # 10/5 09:54 에 시작한 마지막 장
    assert not [n for n in got if n.endswith(".jpg")]


def test_out_of_scope_devices_are_never_touched(packed, monkeypatch):
    nas, cfg, out = packed
    cfg["scope_devices"] = ["AOI-9"]
    tw = Tripwire(nas, [nas / "X" / "AOI-9"], [nas / "X" / "AOI-10", nas / "M-AOI-8"])

    def wrap(api, fn):
        return lambda *a, **k: (tw.check(api, a[0]) if a else None, fn(*a, **k))[1]
    for mod, api in ((os, "scandir"), (os, "stat"), (os, "listdir"), (os, "open"), (os.path, "isdir"), (os.path, "isfile"), (os.path, "exists")):
        monkeypatch.setattr(mod, api, wrap(api, getattr(mod, api)))
    got = _open(_run(cfg, out, lots="KLK"))
    assert not tw.hits
    assert {n.split("/")[1] for n in got if n.startswith("4_장비별/") and n.count("/") > 1} == {"AOI-9"}
    assert {r["장비"] for r in _tsv(got["5_LOT/목록.tsv"])} == {"AOI-9"}


# ── 5_LOT ───────────────────────────────────────────────────────────────────
def test_lot_prefix_takes_every_wafer_and_same_files_once(packed):
    _nas, cfg, out = packed
    res = _run(cfg, out, lots=" klk, XYZ ;")
    assert res["wafers"] == 3 and res["lots_missing"] == ["XYZ"]                                   # 세 장비에서 돌린 KLK-3D 한 장씩
    got = _open(res)
    assert {(r["LOT"], r["장비"]) for r in _tsv(got["5_LOT/목록.tsv"])} == {("KLK-3D", "AOI-8"), ("KLK-3D", "AOI-9"), ("KLK-3D", "AOI-10")}
    rows = [r for r in _tsv(got["5_LOT/파일_목록.tsv"]) if r["파일"] == "Zones/BS.ini"]
    assert len(rows) == 3 and len({r["담은 곳"] for r in rows}) == 1                                # 내용이 같은 파일은 한 번만 담고 어디에 있는지 적는다
    assert got[rows[0]["담은 곳"]].decode("utf-8").replace("\r\n", "\n") == ZONE
    assert "XYZ" in got["요약.txt"].decode("utf-8")


def test_lot_outside_the_period_is_not_found(packed):
    _nas, cfg, out = packed
    assert _run(cfg, out, lots="KLK", days=3)["lots_missing"] == ["KLK"]


def test_lot_wafers_have_a_limit_newest_first(packed, monkeypatch):
    _nas, cfg, out = packed
    monkeypatch.setattr(pack, "MAX_LOT_WAFERS", 2)
    res = _run(cfg, out, lots="KLK")
    assert res["wafers"] == 2 and "3" in next(ln for ln in _open(res)["요약.txt"].decode("utf-8").splitlines() if "최근 2장" in ln)


def test_lot_index_counts_the_same_wafers_as_the_zip(packed):
    _nas, cfg, _out = packed
    index = pack.lot_index(cfg)
    assert pack.count_lots(index, pack.split_lots("klk, XYZ"), 30, NOW) == (3, ["XYZ"])
    assert pack.count_lots(index, ["KLK"], 3, NOW) == (0, ["KLK"])
    assert pack.eta_minutes(0) == 3 and pack.eta_minutes(50) == 5


# ── 못 담은 것 · 멈춤 · 나눔 · 저장 ─────────────────────────────────────────
def test_unreachable_device_is_named_with_the_reason(packed):
    nas, cfg, out = packed
    cfg["scope_devices"] = ["AOI-8", "AOI-9", "AOI-10"]
    shutil.move(str(nas / "M-AOI-8"), str(nas / "off"))                                          # 드라이브가 끊긴 것처럼
    res = _run(cfg, out)
    assert res["missed"] == ["AOI-8"]
    summary = _open(res)["요약.txt"].decode("utf-8")
    line = next(ln for ln in summary.splitlines() if ln.strip().startswith("AOI-8"))
    assert len(line.split("AOI-8", 1)[1].strip()) > 5                                             # 이름만이 아니라 까닭이 붙는다


def test_one_broken_part_does_not_lose_the_rest(packed, monkeypatch):
    _nas, cfg, out = packed

    def boom(*a, **k):
        raise ValueError("깨진 설정")
    monkeypatch.setattr(pack.params, "job_key", boom)
    got = _open(_run(cfg, out))
    assert "4_장비별/AOI-9/WaferInfo.ini" in got and "깨진 설정" in got["요약.txt"].decode("utf-8")


def test_stop_keeps_a_whole_zip_of_what_was_done(packed):
    _nas, cfg, out = packed
    seen = []

    def progress(done, total, text):
        seen.append(text)
    res = _run(cfg, out, progress=progress, should_stop=lambda: any(t.startswith("3/") for t in seen))
    assert res["stopped"] and [p.name for p in out.iterdir()] == ["AOI_0920_0912.zip"]
    got = _open(res)
    assert "2_결과/2026-09.csv" in got and "멈춤" in got["요약.txt"].decode("utf-8")


def test_stopping_before_the_lot_step_does_not_say_the_lots_are_missing(packed):
    """멈춰서 안 본 것을 '없다' 고 적지 않는다."""
    _nas, cfg, out = packed
    seen = []
    res = _run(cfg, out, lots="KLK, 없는LOT", progress=lambda d, t, s: seen.append(s), should_stop=lambda: any(s.startswith("2/") for s in seen))
    summary = _open(res)["요약.txt"].decode("utf-8")
    assert res["stopped"] and res["lots_missing"] == [] and "기간 안에 폴더를 찾은 Wafer 가 없음" not in summary
    assert "2/6" in summary


def test_summary_names_the_collector_version(packed, monkeypatch):
    _nas, cfg, out = packed
    monkeypatch.setattr(collect, "_version_info", lambda: {"sha": "abcdef1234567890", "branch": "main"})
    assert "\n수집기 abcdef1\n" in _open(_run(cfg, out))["요약.txt"].decode("utf-8")


def test_only_the_zip_writer_writes():
    """★ 규칙 1: 파일을 만들거나 바꾸는 호출은 저장 폴더를 확인하고 시작하는 `_Zip` 안에만 있다."""
    tree = ast.parse(Path(pack.__file__).read_text(encoding="utf-8"))
    writer = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "_Zip")
    inside = set(map(id, ast.walk(writer)))
    writes = {"os.replace", "os.rename", "os.remove", "os.unlink", "os.makedirs", "os.mkdir", "os.utime", "os.chmod", "os.rmdir", "zipfile.ZipFile"}
    calls = [(n, _call_name(n)) for n in ast.walk(tree) if isinstance(n, ast.Call)]
    assert {name for n, name in calls if id(n) in inside} >= {"os.makedirs", "os.replace", "zipfile.ZipFile"}
    for n, name in calls:
        if id(n) in inside:
            continue
        assert name not in writes and not name.startswith("shutil.") and not name.endswith((".write_text", ".write_bytes", ".mkdir", ".unlink")), (name, n.lineno)
        if name == "open":
            assert len(n.args) > 1 and n.args[1].value == "rb", n.lineno
    first = writer.body[1].body[0].value
    assert _call_name(first) == "nas_guard.assert_local"


def test_progress_names_the_step_and_the_device(packed):
    _nas, cfg, out = packed
    seen = []
    _run(cfg, out, lots="KLK", progress=lambda d, t, s: seen.append((d, t, s)))
    assert all(0 <= d <= t for d, t, _s in seen) and [d for d, _t, _s in seen] == sorted(d for d, _t, _s in seen)   # 뒤로 가지 않는다
    text = [s for _d, _t, s in seen]
    assert text[0].startswith("1/6") and text[-1].startswith("6/6")
    assert any("AOI-9" in s and "3대" in s for s in text)
    seen.clear()
    _run(cfg, out, progress=lambda d, t, s: seen.append((d, t, s)))
    assert seen[-1][2].startswith("5/5")                                                          # LOT 을 안 적으면 다섯 단계


def test_big_result_is_split_under_the_chat_limit(packed, monkeypatch):
    _nas, cfg, out = packed
    monkeypatch.setattr(pack, "PART_BYTES", 1500)
    res = _run(cfg, out)
    names = [os.path.basename(f) for f in res["files"]]
    assert len(names) > 1 and names == [f"AOI_0920_0912_{i}.zip" for i in range(1, len(names) + 1)]
    with zipfile.ZipFile(res["files"][0]) as z:
        assert "요약.txt" in z.namelist()                                                         # 요약은 첫 파일에
    assert "4_장비별/AOI-9/WaferInfo.ini" in _open(res)


def test_refuses_a_nas_folder_before_reading_anything(packed, monkeypatch):
    nas, cfg, _out = packed
    monkeypatch.setattr(collect, "_load_cache", lambda *a, **k: pytest.fail("읽기 전에 거부해야 한다"))
    with pytest.raises(nas_guard.NasWriteRefused):
        _run(cfg, nas / "X" / "AOI-9" / "pack")
    assert not (nas / "X" / "AOI-9" / "pack").exists()


def test_a_full_disk_fails_cleanly(packed, monkeypatch):
    _nas, cfg, out = packed

    def full(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(zipfile.ZipFile, "writestr", full)
    with pytest.raises(OSError, match="No space left"):
        _run(cfg, out)
    assert list(out.iterdir()) == []                                                             # 반쪽 zip 을 남기지 않는다


def test_a_file_held_by_antivirus_is_waited_for(packed, monkeypatch):
    """Windows 백신이 막 만든 zip 을 몇 초 잡고 있어도 몇 분 담은 것을 버리지 않는다. 끝내 안 놓으면 반쪽 파일 없이 까닭을 낸다."""
    _nas, cfg, out = packed
    real, held, waited = os.replace, [4], []

    def replace(src, dst):
        if held[0]:
            held[0] -= 1
            raise PermissionError(13, "held", dst)
        real(src, dst)

    monkeypatch.setattr(pack.os, "replace", replace)
    monkeypatch.setattr(pack.time, "sleep", waited.append)
    res = _run(cfg, out)
    assert zipfile.is_zipfile(res["files"][0]) and len(waited) == 4
    held[0] = 10_000
    with pytest.raises(PermissionError):
        _run(cfg, out)
    assert [p.name for p in out.iterdir()] == [os.path.basename(res["files"][0])]


def test_password_files_never_go_in(packed):
    from aoi_capacity.utils import paths
    _nas, cfg, out = packed
    secret = "p4ss-단어-7731"
    Path(cfg["output_dir"]).mkdir(parents=True, exist_ok=True)
    for d in (Path(cfg["output_dir"]), paths.data_root()):
        (d / "kla_drives.txt").write_text(secret, encoding="utf-8")
        (d / "Token.txt").write_text(secret, encoding="utf-8")
    got = _open(_run(cfg, out, lots="KLK"))
    assert not [n for n, b in got.items() if secret.encode() in b or n.lower().endswith(("kla_drives.txt", "token.txt"))]


def test_app_log_and_settings_of_the_collector_are_in(packed):
    from aoi_capacity.utils import paths
    _nas, cfg, out = packed
    paths.log_file().write_text("2026-09-19 10:00:00,000 WARNING aoi.x: 지금 줄\n", encoding="utf-8")
    Path(f"{paths.log_file()}.1").write_text("2026-09-01 10:00:00,000 INFO aoi.x: 옛 줄\n", encoding="utf-8")
    got = _open(_run(cfg, out))
    assert "지금 줄" in got["3_로그/app.log"].decode("utf-8") and "옛 줄" in got["3_로그/app.log.1"].decode("utf-8")
    assert json.loads(got["3_로그/수집기_설정.json"])["report_dir"] == cfg["report_dir"]
    summary = got["요약.txt"].decode("utf-8")
    assert "걸린 시간" in summary and "스캔목록.tsv" in summary                                    # 시간 기록 · 읽는 법


def test_works_without_any_collected_data(tmp_path, fake_nas):
    _nas, csv_path = fake_nas
    res = _run(make_cfg(tmp_path, csv_path), tmp_path / "pack", lots="KLK")
    got = _open(res)
    assert "3_로그/장비상태.tsv" in got and res["lots_missing"] == ["KLK"]
    assert time.time() - os.path.getmtime(res["files"][0]) < 60
