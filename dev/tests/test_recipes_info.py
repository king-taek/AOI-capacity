"""멀티 스캔 레시피(10/5) — Report 표의 Recipe 칸은 멀티(x20+x5)여도 `x20` 만 찍힌다(실물 GVB-RDL3 등).
실제로 돈 레시피는 Wafer 폴더에서 읽는다: 멀티면 `RecipesInfo.ini` 의 `[Recipe-n] Name` 전부(→ `x20|x5`),
단일이면 `WaferInfo.ini` 의 `[Recipe] Name`. 덮어써진(STALE) INI 의 것은 쓰지 않고, 정확 경로 하나만 연다."""
from __future__ import annotations

import json
import re

import pytest

from aoi_capacity import collect
from conftest import make_cfg


@pytest.fixture
def rdl_all(monkeypatch):
    """판정 규칙 자체를 보는 테스트 — 가짜 NAS 의 Job(2D@R2-…)도 RDL 로 친다(실제로는 RDL Job 만 RecipesInfo.ini 를 연다, 아래 테스트)."""
    monkeypatch.setattr(collect, "RDL_JOB_RE", re.compile(""))

RECIPES_INFO = """[Recipe-1]
Name=x20
DiePitchX=37247.9
ScanMag=20
[Recipe-2]
Name=x5
DiePitchX=37247.7
ScanMag=5
[Recipes]
Count=2
"""


def _wafer_dir(nas, dev="AOI-9"):
    return nas / "X" / dev / "Scanresult" / "2D@R2-GA285AAB_0859840PD-0A" / "6321" / "KLK-3D" / "K625407-01B0"


def _rows(tmp_path, csv_path):
    rows, _meta, _err = collect.collect(make_cfg(tmp_path, csv_path))
    return [r for r in rows if r["device"] == "9호기" and r["wafer_id"] == "K625407-01B0"]


def test_read_recipes_info_keeps_recipe_order(tmp_path):
    p = tmp_path / "RecipesInfo.ini"
    p.write_text("[Recipes]\nCount=2\n[Recipe-2]\nName=x5\n[Recipe-1]\nName=x20\n", encoding="utf-8")
    assert collect.read_recipes_info(str(p)) == ["x20", "x5"]


def test_single_scan_takes_the_waferinfo_recipe_over_the_report_column(rdl_all, tmp_path, fake_nas):
    nas, csv_path = fake_nas
    ini = _wafer_dir(nas) / "WaferInfo.ini"
    ini.write_text(ini.read_text(encoding="utf-8").replace("Name=Default", "Name=x20"), encoding="utf-8")
    [r] = _rows(tmp_path, csv_path)
    assert r["ini_match"] == "EXACT" and r["recipe"] == "x20" and r["scan_mode"] == "SINGLE"   # Report 요약은 Default


def test_multi_scan_reads_every_recipe_from_recipesinfo(rdl_all, tmp_path, fake_nas):
    nas, csv_path = fake_nas
    (_wafer_dir(nas) / "RecipesInfo.ini").write_text(RECIPES_INFO, encoding="utf-8")
    stats: dict = {}
    rows, _m, _e = collect.collect(make_cfg(tmp_path, csv_path), stats=stats)
    [r] = [x for x in rows if x["device"] == "9호기" and x["wafer_id"] == "K625407-01B0"]
    assert r["recipe"] == "x20|x5" and r["scan_mode"] == "MULTI"
    assert stats["recipes_info_found"] == 1 and stats["log"]["counts"]["recipes_info_found"] == 1


def test_stale_ini_does_not_lend_its_recipe(rdl_all, tmp_path, fake_nas):
    nas, csv_path = fake_nas
    d = _wafer_dir(nas)
    (d / "RecipesInfo.ini").write_text(RECIPES_INFO, encoding="utf-8")
    ini = d / "WaferInfo.ini"
    ini.write_text(ini.read_text(encoding="utf-8").replace("13-Sep-26 05:31:04 PM", "20-Sep-26 05:31:04 PM")
                   .replace("13-Sep-26 05:32:02 PM", "20-Sep-26 05:32:02 PM"), encoding="utf-8")
    [r] = _rows(tmp_path, csv_path)
    assert r["ini_match"] == "STALE" and r["recipe"] == "Default" and r["scan_mode"] == ""       # 다른 시도의 INI — Report 값 그대로


def test_recipesinfo_is_only_opened_at_the_exact_wafer_folder(rdl_all, tmp_path, fake_nas, monkeypatch):
    nas, csv_path = fake_nas
    opened = []
    real = collect.read_recipes_info
    monkeypatch.setattr(collect, "read_recipes_info", lambda p: opened.append(p) or real(p))
    _rows(tmp_path, csv_path)
    want = str(_wafer_dir(nas) / "RecipesInfo.ini")
    assert want in opened and len(opened) == len(set(opened)) == 3       # 장비 3대, INI 를 찾은 Wafer 폴더마다 한 번 · 나열 없음
    assert all(p.endswith(want[len(str(nas / "X" / "AOI-9")):]) for p in opened)


def test_multi_ignores_the_waferinfo_name_and_report_only_rows_stay_unknown(rdl_all, tmp_path, fake_nas):
    """멀티면 WaferInfo [Recipe] Name 은 스캔 창의 이름일 뿐(사용자 10/5) — RecipesInfo 의 이름만. INI 가 없는 행은 모름."""
    nas, csv_path = fake_nas
    d = _wafer_dir(nas)
    (d / "RecipesInfo.ini").write_text(RECIPES_INFO, encoding="utf-8")
    ini = d / "WaferInfo.ini"
    ini.write_text(ini.read_text(encoding="utf-8").replace("Name=Default", "Name=x5"), encoding="utf-8")
    rows, _m, _e = collect.collect(make_cfg(tmp_path, csv_path))
    nine = [x for x in rows if x["device"] == "9호기"]
    assert {x["wafer_id"]: (x["recipe"], x["scan_mode"]) for x in nine if not x.get("kind")}["K625407-01B0"] == ("x20|x5", "MULTI")
    assert {x["scan_mode"] for x in nine if x["wafer_id"] == "K625407-99Z9"} == {""}


def test_recipesinfo_sets_scan_mode_only_for_rdl_jobs(tmp_path, fake_nas, monkeypatch):
    """10/5: 멀티/단일 판정(scan_mode · recipe)은 RDL Job 만 — 다른 Job 은 scan_mode 모름(표에 `|` 가 없으면).
    10/11(D86 Q4): 실제 촬영 초 때문에 RecipesInfo.ini 는 모든 EXACT 장에서 연다(정확 경로 하나, 두 번째 레시피 이름을 알려고)."""
    nas, csv_path = fake_nas
    opened = []
    real = collect.read_recipes_info
    monkeypatch.setattr(collect, "read_recipes_info", lambda p: opened.append(p) or real(p))
    rows, _m, _e = collect.collect(make_cfg(tmp_path, csv_path))
    assert all(p.endswith("RecipesInfo.ini") for p in opened) and {r["scan_mode"] for r in rows if not r.get("kind")} == {""}


def _make_rdl(nas, dev="AOI-9", job="TB500_RDL3 - Multi", lot="GVB-RDL3", wafer="W01", multi=True):
    """RDL Report 하나와 그 Wafer 폴더(WaferInfo · 멀티면 RecipesInfo)."""
    from conftest import REPORT_HTML, WAFER_INI
    name = f"{job}_Setup1_{lot}_26-Sep-13_(05.32.23)_BatchReport.htm"
    html = REPORT_HTML.replace("KLK-3D", lot).replace("K625407-01B0", wafer).replace(
        "<tr><td>Recipe:</td><td>Default</td></tr>", f"<tr><td>Recipe:</td><td>x20</td></tr><tr><td>Job/Setup:</td><td>{job}/Setup1</td></tr>")
    (nas / "X" / dev / "Report" / name).write_text(html, encoding="utf-8")
    d = nas / "X" / dev / "Scanresult" / job / "Setup1" / lot / wafer
    d.mkdir(parents=True, exist_ok=True)
    (d / "WaferInfo.ini").write_text(WAFER_INI.replace("KLK-3D", lot).replace("K625407-01B0", wafer).replace("Name=Default", "Name=x20"),
                                    encoding="utf-8")
    if multi:
        (d / "RecipesInfo.ini").write_text(RECIPES_INFO, encoding="utf-8")
    return name, d


def test_rdl_patch_reads_only_the_wafer_inis_of_rdl_rows_missing_the_mode(tmp_path, fake_nas, monkeypatch):
    """수집 창 'RDL 영역 INI 패치'(10/5): Report 폴더 나열도 Report 읽기도 없이, 판정이 빠진 RDL 행의 Wafer 폴더 INI 두 개만 정확 경로로 읽는다.
    그 뒤 같은 Lot 이름으로 다시 검사해 폴더가 새로 쓰였으면(WaferInfo 시작 시각이 다르면) 판정하지 않는다."""
    from aoi_capacity import nas_guard
    nas, csv_path = fake_nas
    name, d = _make_rdl(nas)
    name2, d2 = _make_rdl(nas, lot="LHP-RDL3", wafer="W02", multi=False)
    cfg = make_cfg(tmp_path, csv_path)
    collect.collect(cfg)
    cache = collect.read_cache_file(cfg["cache_file"])    # 업데이트 전 캐시를 흉내 — 판정을 지운다
    for e in cache["reports"].values():
        e.pop("rdl_checked", None)
        for r in e["rows"]:
            r.pop("scan_mode", None)
    collect._save_cache(cfg, cache)
    assert (collect.plan_run(cfg).rdl_reports, collect.plan_run(cfg).rdl_devices) == (2, 1)
    # W02 의 폴더는 그 뒤 다시 쓰였다(시작 시각이 다르다) — 판정하지 않는다
    ini2 = d2 / "WaferInfo.ini"
    ini2.write_text(ini2.read_text(encoding="utf-8").replace("13-Sep-26 05:31:04 PM", "14-Sep-26 05:31:04 PM"), encoding="utf-8")
    opened, listed = [], []
    real_text, real_bytes = nas_guard.read_text, nas_guard.read_bytes
    monkeypatch.setattr(nas_guard, "read_text", lambda p, *a, **k: opened.append(str(p)) or real_text(p, *a, **k))
    monkeypatch.setattr(nas_guard, "read_bytes", lambda p, *a, **k: opened.append(str(p)) or real_bytes(p, *a, **k))
    monkeypatch.setattr(collect, "_list_all", lambda p, n: listed.append(n) or [])
    stats: dict = {}
    rows, meta, errors = collect.collect(cfg, rdl_patch=True, stats=stats)
    assert not errors and listed == [] and not any(p.lower().endswith((".htm", ".html")) for p in opened)   # 나열 0 · Report 0
    on_nas = sorted({p for p in opened if p.startswith(str(nas))})
    assert on_nas == sorted({str(d / "WaferInfo.ini"), str(d / "RecipesInfo.ini"), str(d2 / "WaferInfo.ini")})   # NAS 에서 연 것은 이 셋뿐
    assert stats["mode"] == "rdl_patch" and (stats["rdl_rows"], stats["rdl_patched"]) == (2, 1)
    assert {m["name"] for m in meta} >= {"8호기", "9호기", "AOI-10"}                  # 보지 않은 장비도 결과에 남는다
    by = {r["wafer_id"]: r for r in rows if r["report"] in (name, name2)}
    assert (by["W01"]["scan_mode"], by["W01"]["recipe"]) == ("MULTI", "x20|x5") and not by["W02"].get("scan_mode")
    assert collect.plan_run(cfg).rdl_reports == 0                                  # 판정 못 한 것도 다시 대상이 되지 않는다


def test_rdl_wafer_that_stopped_before_recipesinfo_is_not_called_single(tmp_path, fake_nas):
    """11/25: 멀티 스캔이 첫 레시피에서 멈춘 장(`Scan 2D - Max Fault Exceeded.`)은 RecipesInfo.ini 가 없어 '단일' 로 찍혔다
    (실데이터 7/1~11/25: PASS 가 전부 MULTI 인 RDL Report 안의 SINGLE 75장 — PASS 장은 섞임 0). PASS 가 아니면 판정을 비워 두고 화면이 Report 로 채운다(D78).
    PASS 로 끝난 장은 예전처럼 파일이 없으면 SINGLE. 옛 캐시의 그런 '단일' 은 PARSER_VERSION 재분류가 NAS 없이 지운다."""
    from aoi_capacity import nas_guard  # noqa: F401
    nas, csv_path = fake_nas
    name, d = _make_rdl(nas, multi=False)
    rep = nas / "X" / "AOI-9" / "Report" / name
    rep.write_text(rep.read_text(encoding="utf-8").replace("<td>Pass</td>", "<td>Scan 2D - Max Fault Exceeded.</td>", 1), encoding="utf-8")
    name2, _d2 = _make_rdl(nas, lot="LHP-RDL3", wafer="W02", multi=False)
    rows, _m, _e = collect.collect(make_cfg(tmp_path, csv_path))
    by = {r["wafer_id"]: r for r in rows if r["report"] in (name, name2) and not r.get("kind")}
    assert by["W01"]["ini_match"] == "EXACT" and by["W01"]["outcome"] != "PASS" and by["W01"]["scan_mode"] == "" and by["W01"]["recipe"] == "x20"
    assert by["W02"]["scan_mode"] == "SINGLE"
    assert collect.rdl_mode_from(["x20", "x5"], "UNKNOWN") == "MULTI" and collect.rdl_mode_from(None, "PASS") == "SINGLE"
    old = {"reports": {"k": {"rows": [dict(by["W01"], scan_mode="SINGLE"), dict(by["W02"])]}}}
    assert collect._rederive_rows(old) >= 1
    assert [r["scan_mode"] for r in old["reports"]["k"]["rows"] if not r.get("kind")] == ["", "SINGLE"]


def test_tb500_pi_and_kendall_write_every_recipe_from_recipesinfo(tmp_path, fake_nas, monkeypatch):
    """12/16 D125(결정 14): TB500 PI · Kendall 은 RecipesInfo.ini 의 레시피를 레시피 칸에 전부 적는다(ScanLog 가 없어도). 결과 화면은 이 Job 을 나누지 않는다(D120)."""
    monkeypatch.setattr(collect, "RDL_JOB_RE", re.compile(r"(?!)"))
    monkeypatch.setattr(collect, "ALL_RECIPES_JOB_RE", re.compile(""))
    nas, csv_path = fake_nas
    (_wafer_dir(nas) / "RecipesInfo.ini").write_text(RECIPES_INFO, encoding="utf-8")
    [r] = _rows(tmp_path, csv_path)
    assert r["ini_match"] == "EXACT" and r["recipe"] == "x20|x5"


def test_all_recipes_jobs_are_tb500_pi_and_kendall_only():
    assert collect.is_all_recipes_job("R_TB500_LIVE_PI3") and collect.is_all_recipes_job("R_MSFT_Kendall_0859275PD_BS-CAMTEK")
    assert not collect.is_all_recipes_job("TB500_RDL3 - Multi") and not collect.is_all_recipes_job("R_TB500 LIVE_FS")


def test_other_jobs_keep_the_report_recipe_column(tmp_path, fake_nas, monkeypatch):
    """D125 범위 밖 Job 은 예전처럼 Report 표의 레시피 하나(다른 Job 은 파일 열기를 늘리지 않는다, 10/5)."""
    monkeypatch.setattr(collect, "RDL_JOB_RE", re.compile(r"(?!)"))
    monkeypatch.setattr(collect, "ALL_RECIPES_JOB_RE", re.compile(r"(?!)"))
    nas, csv_path = fake_nas
    (_wafer_dir(nas) / "RecipesInfo.ini").write_text(RECIPES_INFO, encoding="utf-8")
    [r] = _rows(tmp_path, csv_path)
    assert r["recipe"] == "Default"


def test_all_recipes_job_without_scanlog_opens_recipesinfo_once_per_report(tmp_path, fake_nas, monkeypatch):
    """12/21: D125 가 ScanLog 없는 장마다 RecipesInfo.ini 를 열어 NAS 왕복이 Wafer 수만큼 늘었다(수집이 느려짐).
    레시피 칸만 쓰는 이 길은 Report 의 첫 장에서 한 번만 열고, 나머지 장도 같은 레시피 전부를 적는다(D78 한 Report = 한 방식)."""
    from conftest import REPORT_NAME, WAFER_INI
    monkeypatch.setattr(collect, "RDL_JOB_RE", re.compile(r"(?!)"))
    monkeypatch.setattr(collect, "ALL_RECIPES_JOB_RE", re.compile(""))
    nas, csv_path = fake_nas
    dev = nas / "X" / "AOI-9"
    rep = dev / "Report" / REPORT_NAME
    html = rep.read_text(encoding="utf-8")
    one = "<tr><td>KLK-3D</td><td>K625407-01B0</td><td>0</td><td>45</td><td>0</td><td>45</td><td>100%</td><td>Pass</td></tr>"
    ids = [f"K625407-0{i}B0" for i in range(1, 4)]
    rep.write_text(html.replace(one, "".join(one.replace("K625407-01B0", w) for w in ids)), encoding="utf-8")
    for w in ids:
        d = _wafer_dir(nas).parent / w
        d.mkdir(parents=True, exist_ok=True)
        (d / "WaferInfo.ini").write_text(WAFER_INI.replace("K625407-01B0", w), encoding="utf-8")
        (d / "RecipesInfo.ini").write_text(RECIPES_INFO, encoding="utf-8")
    opened = []
    real = collect.read_recipes_info
    monkeypatch.setattr(collect, "read_recipes_info", lambda p: opened.append(p) or real(p))
    rows, _m, _e = collect.collect(make_cfg(tmp_path, csv_path))
    got = [r for r in rows if r["device"] == "9호기" and r["wafer_id"] in ids]
    assert [r["ini_match"] for r in got] == ["EXACT"] * 3 and {r["recipe"] for r in got} == {"x20|x5"}
    assert len([p for p in opened if "AOI-9" in p and "Scanresult" in p]) == 1          # Wafer 3장, 여는 것은 Report 에서 한 번


def test_all_recipes_job_retries_recipesinfo_after_a_read_error(tmp_path, fake_nas, monkeypatch):
    """12/21(Codex 리뷰): 첫 장에서 RecipesInfo.ini 를 읽다 실패하면 기억하지 않는다 — 다음 장이 다시 열어 레시피 전부를 적는다."""
    from conftest import REPORT_NAME, WAFER_INI
    monkeypatch.setattr(collect, "RDL_JOB_RE", re.compile(r"(?!)"))
    monkeypatch.setattr(collect, "ALL_RECIPES_JOB_RE", re.compile(""))
    nas, csv_path = fake_nas
    rep = nas / "X" / "AOI-9" / "Report" / REPORT_NAME
    one = "<tr><td>KLK-3D</td><td>K625407-01B0</td><td>0</td><td>45</td><td>0</td><td>45</td><td>100%</td><td>Pass</td></tr>"
    ids = ["K625407-01B0", "K625407-02B0"]
    rep.write_text(rep.read_text(encoding="utf-8").replace(one, "".join(one.replace("K625407-01B0", w) for w in ids)), encoding="utf-8")
    for w in ids:
        d = _wafer_dir(nas).parent / w
        d.mkdir(parents=True, exist_ok=True)
        (d / "WaferInfo.ini").write_text(WAFER_INI.replace("K625407-01B0", w), encoding="utf-8")
        (d / "RecipesInfo.ini").write_text(RECIPES_INFO, encoding="utf-8")
    real = collect.read_recipes_info

    def flaky(p):
        if "AOI-9" in p and ids[0] in p:
            raise PermissionError("잠깐 잠김")
        return real(p)
    monkeypatch.setattr(collect, "read_recipes_info", flaky)
    rows, _m, _e = collect.collect(make_cfg(tmp_path, csv_path))
    got = {r["wafer_id"]: r["recipe"] for r in rows if r["device"] == "9호기" and r["wafer_id"] in ids}
    assert got[ids[1]] == "x20|x5"
