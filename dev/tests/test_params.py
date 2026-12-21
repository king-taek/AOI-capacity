"""레시피 파라미터(D89, 10/11) — 읽기 · 정규화(측정값 제외) · 보관(내용 해시로 한 번) · HTML 묶음 · 30일 zip 가져오기 · 수집 연결."""
from __future__ import annotations

import collections
import io
import json
import zipfile

from aoi_capacity import collect, params
from conftest import make_cfg
from test_recipes_info import _rows, _wafer_dir

RECIPE = "[AutoCycle]\nAutoFocusEvery=3 ; Wafer\nCleanReferenceEvery=2 ; Lot\n[General]\nLastCam=10\nThreshold[um]=5\n"
ALIGN = "[System Params]\nRotate_Wafer=-0.0023\nAngleTolerance=0.5\n"
MULTI = "[Scan]\nrecipe_1=-1,PI_Bubble,-1,0\nrecipe_2=-1,PI,-1,0\n"


def _snap(**over):
    raw = {"Recipe.ini": RECIPE.encode(), "AlignRtp.ini": ALIGN.encode(), "MultiRecipe.ini": MULTI.encode(),
           "Zones/RDL.ini": b"[General]\nZoneName=RDL\n[Surface]\nMinSize=3\n"}
    raw.update({k: v.encode() for k, v in over.items()})
    return params.snapshot(raw)


def test_measurements_and_camera_position_are_not_kept():
    s = _snap()
    assert "Rotate_Wafer" not in s["AlignRtp.ini"] and "AngleTolerance" in s["AlignRtp.ini"]
    assert "LastCam" not in s["Recipe.ini"]
    # 측정값만 다른 두 Lot 은 같은 스냅숏(보관이 늘지 않는다)
    assert _snap(**{"AlignRtp.ini": ALIGN.replace("-0.0023", "-0.0014")}) == s


def test_store_keeps_each_text_once_and_reports_changes():
    st = params.empty_store()
    assert params._ounion([["a", "b", "d"], ["b", "c", "d"], ["z", "a"], [None]]) == [None, "z", "a", "b", "c", "d"]
    assert params.put(st, "dev:AOI-1|a.htm", dev="AOI-1", job="J", setup="6321", t="2026-10-01 08:00", report="a.htm", files=_snap())
    assert not params.put(st, "dev:AOI-1|a.htm", dev="AOI-1", job="J", setup="6321", t="2026-10-01 08:00", report="a.htm", files=_snap())
    params.put(st, "dev:AOI-2|b.htm", dev="AOI-2", job="J", setup="6321", t="2026-10-01 09:00", report="b.htm", files=_snap())
    assert len(st["blobs"]) == 4 and st["snaps"]["dev:AOI-1|a.htm"]["rn"] == ["PI_Bubble", "PI"]


def _meta(store):
    """Job 이 하나인 묶음을 펴서 (그 Job, pool) — HTML 에는 Job 마다 gzip 으로 접혀 있다."""
    m = params.build_meta(store)
    [J] = m["jobs"]
    body = params.unpack(J)
    assert J["n"] == len(body["d"]) and J["t"]
    return dict(body, j=J["j"]), body["pool"]


def test_build_meta_majority_diff_every_label_zone_names_and_history():
    st = params.empty_store()
    for dev, thr, t in (("AOI-1", "5", "10-01"), ("AOI-2", "5", "10-01"), ("AOI-3", "7", "10-01")):
        params.put(st, f"dev:{dev}|x.htm", dev=dev, job="J", setup="", t=f"2026-{t} 08:00", report="x.htm",
                   files=_snap(**{"Recipe.ini": RECIPE.replace("Threshold[um]=5", f"Threshold[um]={thr}")}))
    params.put(st, "dev:AOI-3|y.htm", dev="AOI-3", job="J", setup="", t="2026-10-02 08:00", report="y.htm",
               files=_snap(**{"Recipe.ini": RECIPE.replace("Threshold[um]=5", "Threshold[um]=5")}))
    J, P = _meta(st)
    assert J["d"] == ["AOI-1", "AOI-2", "AOI-3"]
    groups = {P[g[0]]: g for g in J["g"]}
    assert "Zones — PI_Bubble" in groups and groups["Focus · Alignment"][1] == 1 and groups["Recipe 동작"][1] == 0
    items = {P[it[0]]: it for z in groups["Recipe 동작"][2] for it in z[2]}
    assert P[items["AutoFocusEvery"][3]] == "Wafer" and P[items["CleanReferenceEvery"][3]] == "Lot"     # 숫자 대신 글자(Q10)
    thr = items["Threshold"]
    assert P[thr[1]] == "um" and P[thr[3]] == "5"                             # 기준값 = 장비별 최신의 다수(AOI-3 은 y.htm 에서 5 로 돌아옴)
    # v3(12/12): 옛 LOT 도 담는다 — 같은 설정은 한 변형(AOI-1 · AOI-2 · AOI-3 의 y.htm = 0번), AOI-3 의 x.htm 만 7 인 1번 변형
    assert J["nv"] == 2 and [l[2] for l in J["l"]] == [0, 0, 0] and {k: P[v] for k, v in thr[4].items()} == {"1": "7"}
    ix = params.unpack(params.build_meta(st)["ix"])                             # 스캔 목록은 색인에만(시각 · 장비 순)
    assert [(r[0][5:10], ix["pool"][r[1]], r[6]) for r in ix["s"]] == [("10-01", "AOI-1", 0), ("10-01", "AOI-2", 0), ("10-01", "AOI-3", 1), ("10-02", "AOI-3", 0)]
    [ev] = J["h"]
    assert ev[1] == 2 and [[P[c[1]], P[c[2]]] for c in ev[3]] == [["7", "5"]]


def test_device_groups_keep_only_differing_rows():
    st = params.empty_store()
    for dev, gain in (("AOI-1", "1"), ("AOI-2", "2")):
        params.put(st, f"dev:{dev}|x.htm", dev=dev, job="J", setup="", t="2026-10-01 08:00", report="x.htm",
                   files=params.snapshot({"OpticPreset.ini": f"[Scan1]\nGain={gain}\nMode=A\n".encode()}))
    J, P = _meta(st)
    [g] = J["g"]
    assert P[g[0]] == "광학" and [P[it[0]] for z in g[2] for it in z[2]] == ["Gain"]


def _zip(tmp_path):
    lot = "0001_AOI-9_KLK-3D"
    from conftest import REPORT_HTML
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(f"{lot}/report/2D@R2-GA285AAB_0859840PD-0A_6321_KLK-3D_26-Sep-13_(07.00.00)_BatchReport.htm", REPORT_HTML)
        z.writestr(f"{lot}/W1/Recipe.ini", RECIPE)
        z.writestr(f"{lot}/_목록.tsv", "wafer\t상대경로\t크기\t수정시각\tsha1\t저장\nW1\tRecipe.ini\t1\tt\tx\tpart01\nW1\tRTP.txt\t1\tt\tx\t= 0002_AOI-9_OTHER/W2/RTP.txt\n")
        z.writestr("0002_AOI-9_OTHER/W2/RTP.txt", "[Zone1]\nAlg=Surface\nMin_Defect=3 ; (min size)\n")
        z.writestr("0003_AOI-99_X/W3/Recipe.ini", RECIPE)                     # 범위 밖 장비
    (tmp_path / "zips").mkdir()
    (tmp_path / "zips" / "AOI_wafer_logs30_x_part01.zip").write_bytes(buf.getvalue())
    return tmp_path / "zips"


def test_import_zips_resolves_references_and_skips_out_of_scope(tmp_path, fake_nas):
    _nas, csv_path = fake_nas
    cfg = make_cfg(tmp_path, csv_path)
    folder = _zip(tmp_path)
    st = collect.import_param_zips(cfg, str(folder))
    assert st["added"] == 1
    cache = collect.read_cache_file(cfg["cache_file"])
    [s] = cache["params"]["snaps"].values()
    assert s["dev"] == "AOI-9" and s["job"] and set(s["f"]) == {"Recipe.ini", "RTP.txt"}
    assert collect.import_param_zips(cfg, str(folder))["added"] == 0        # 두 번 넣지 않는다


def test_collector_reads_params_once_per_report_and_html_carries_them(tmp_path, fake_nas, monkeypatch):
    nas, csv_path = fake_nas
    (_wafer_dir(nas) / "Recipe.ini").write_text(RECIPE, encoding="utf-8")
    calls = []
    real = params.read_wafer_files
    monkeypatch.setattr(params, "read_wafer_files", lambda p: (calls.append(p), real(p))[1])
    cfg = make_cfg(tmp_path, csv_path)
    stats = {}
    rows, dev_meta, errors = collect.collect(cfg, stats=stats)
    assert calls and all("K625407-01B0" in p for p in calls)
    n = len(calls)
    collect.collect(dict(cfg, refresh_window_days=3650))                      # 다시 읽어도 스냅숏이 있는 Report 는 열지 않는다
    assert len(calls) == n
    path = collect.write_html(cfg, rows, dev_meta, errors, 0.0, timing=stats)
    assert '"params"' in open(path, encoding="utf-8").read()
    monkeypatch.setattr(params, "read_wafer_files", lambda p: (_ for _ in ()).throw(AssertionError("꺼져 있으면 읽지 않는다")))
    collect.collect(dict(make_cfg(tmp_path / "off", csv_path), collect_params=False))


def test_fill_params_reads_only_wafer_folders_of_reports_without_snapshots(tmp_path, fake_nas, monkeypatch):
    """파라미터 빈 구간 채우기(10/11): 스냅숏이 없는 Report 의 Wafer 폴더 안만 읽고, 두 번째 실행은 아무것도 읽지 않는다. 예상 시간 실측도 남는다."""
    from aoi_capacity import nas_guard
    nas, csv_path = fake_nas
    (_wafer_dir(nas) / "Recipe.ini").write_text(RECIPE, encoding="utf-8")
    cfg = make_cfg(tmp_path, csv_path)
    collect.collect(dict(cfg, collect_params=False))                         # 파라미터 없이 수집 — 빈 구간을 만든다
    plan = collect.plan_run(cfg)
    assert plan.params_missing >= 1 and plan.params_have == 0 and plan.span_from and plan.params_devices >= 1
    sec, rough = plan.etas["params"]
    assert rough and sec > 0                                                  # 실측이 없으면 대략
    listed, opened = [], []
    real_scan, real_bytes = nas_guard.scandir, nas_guard.read_bytes
    monkeypatch.setattr(nas_guard, "scandir", lambda p, *a, **k: listed.append(str(p)) or real_scan(p, *a, **k))
    monkeypatch.setattr(nas_guard, "read_bytes", lambda p, *a, **k: opened.append(str(p)) or real_bytes(p, *a, **k))
    st = collect.fill_params(cfg)
    assert st["targets"] == plan.params_missing and st["added"] >= 1 and not st["stopped"]
    assert not any(p.lower().endswith((".htm", ".html")) for p in opened)    # Report 는 다시 읽지 않는다
    deep = [p for p in listed if "scanresult" in p.lower() and p.lower().rstrip("/\\").split("scanresult")[-1].strip("/\\")]
    assert deep and all("K625407-01B0" in p for p in deep)                    # Scanresult 아래에서 연 폴더는 계산한 Wafer 폴더(와 그 하위)뿐 — 재귀 검색 없음
    after = collect.plan_run(cfg)
    assert after.params_missing == 0 and after.params_have >= 1
    opened.clear()
    assert collect.fill_params(cfg)["targets"] == 0 and not [p for p in opened if str(nas) in p]
    cache = collect.read_cache_file(cfg["cache_file"])
    assert cache["eta"]["params_fill"][0][0] == st["targets"]


def test_fill_params_skips_a_wafer_folder_rewritten_by_a_later_scan(tmp_path, fake_nas):
    """CORE-05: 슬롯 · RDL · 스캔 비율 채우기처럼 WaferInfo.ini 의 시각이 행과 다르면(같은 Lot 이름으로 다시 검사해 폴더가 덮어써짐)
    지금 폴더의 레시피를 옛 Report 의 스냅숏으로 넣지 않는다 — 빈 스냅숏(다시 열지 않음) + 사유 수."""
    nas, csv_path = fake_nas
    (_wafer_dir(nas) / "Recipe.ini").write_text(RECIPE, encoding="utf-8")
    cfg = make_cfg(tmp_path, csv_path)
    collect.collect(dict(cfg, collect_params=False))
    ini = _wafer_dir(nas) / "WaferInfo.ini"
    ini.write_text(ini.read_text(encoding="utf-8").replace("WaferStartTime=13-Sep-26 05:31:04 PM", "WaferStartTime=20-Sep-26 08:00:00 AM"),
                   encoding="utf-8")
    st = collect.fill_params(cfg)
    assert st["time_mismatch"] >= 1 and st["targets"] == st["added"] + st["empty"]
    cache = json.loads(open(cfg["cache_file"], encoding="utf-8").read())
    assert not any(s["dev"] == "AOI-9" and s["f"] for s in cache["params"]["snaps"].values())


def test_estimate_sec_uses_recent_measurements_else_rough_default():
    assert collect.estimate_sec({}, "refresh", 100) == (int(collect.ETA_DEFAULT_FIXED_SEC + 100 * collect.ETA_DEFAULT_PER_UNIT["read"]), True)
    eta = {}
    collect.record_eta({"eta": eta}, "x", 0, 5, 1)                           # 개수 0 은 남기지 않는다
    cache = {}
    for n, w in ((100, 50.0), (100, 40.0), (100, 60.0)):
        collect.record_eta(cache, "incremental", n, w, 10.0)
    sec, rough = collect.estimate_sec(cache["eta"], "refresh", 200)          # 개수당 0.5초(중앙값) × 200 + 고정 10초(수집 계열 실측을 같이 씀)
    assert (sec, rough) == (110, False)
    assert collect.estimate_run_sec(cache["eta"], "incremental") == 60 and collect.estimate_run_sec(cache["eta"], "backfill") is None
    for _ in range(9):
        collect.record_eta(cache, "incremental", 1, 1.0, 1.0)
    assert len(cache["eta"]["incremental"]) == collect.ETA_KEEP


def test_fill_params_stop_keeps_what_was_read_and_resumes(tmp_path, fake_nas, monkeypatch):
    """멈추면 그때까지 읽은 것은 저장되고, 다시 누르면 남은 Report 부터 이어서 한다.
    CORE-11: 덩어리가 아니라 끝난 것부터 바로 반영한다(다른 빈칸 채우기와 같은 틀) — 동시 읽기면 작은 표본은 멈추기 전에 다 끝나므로 한 줄로 읽는다."""
    nas, csv_path = fake_nas
    cfg = make_cfg(tmp_path, csv_path, read_workers=1)
    collect.collect(dict(cfg, collect_params=False))
    total = collect.plan_run(cfg).params_missing
    assert total >= 2
    monkeypatch.setattr(collect, "PARAMS_FILL_CHUNK", 1)
    seen = []

    def stop():
        return len(seen) >= 1                                                  # 첫 덩어리를 읽은 뒤 멈춤
    st = collect.fill_params(cfg, progress=lambda d, t, p: seen.append(d), should_stop=stop)
    assert st["stopped"] == 1 and 1 <= st["added"] + st["empty"] < total
    left = collect.plan_run(cfg).params_missing
    assert 0 < left < total                                                    # 읽은 만큼은 저장됐다
    st2 = collect.fill_params(cfg)
    assert st2["targets"] == left and not st2["stopped"] and collect.plan_run(cfg).params_missing == 0


def test_resumed_runs_are_left_out_of_timing_records(tmp_path, fake_nas, monkeypatch):
    """이어하기로 끝낸 수집은 일부만 읽어 시간이 짧다 — 예상 시간의 근거에서 뺀다. 처음부터 끝까지 돈 실행은 남긴다."""
    import pytest
    from test_collect_incremental import _cache_of, _stop_after_reads
    nas, csv_path = fake_nas
    cfg = make_cfg(tmp_path, csv_path, read_workers=1)
    collect.collect(cfg)
    state, stop = _stop_after_reads(monkeypatch, 1)
    with pytest.raises(collect.CollectCancelled):
        collect.collect(cfg, rebuild_all=True, should_stop=stop)
    collect.collect(cfg, rebuild_all=True)                                    # 이어서 끝냄
    assert "rebuild" not in (_cache_of(cfg).get("eta") or {})
    collect.collect(cfg, rebuild_all=True)                                    # 처음부터 끝까지
    assert _cache_of(cfg)["eta"]["rebuild"][0][0] >= 1


def test_jobs_differing_only_in_separators_or_case_merge_but_copy_does_not():
    st = params.empty_store()
    for dev, job, t in (("AOI-1", "TB500_RDL4-Multi", "10-29 03:11"), ("AOI-2", "TB500_RDL4 - Multi", "10-28 22:55"),
                        ("AOI-3", "tb500_rdl4 multi", "10-27 01:00"), ("AOI-4", "TB500_RDL4 - Multi COPY", "10-29 01:00")):
        params.put(st, f"dev:{dev}|x.htm", dev=dev, job=job, setup="", t=f"2026-{t}", report="x.htm", files=_snap())
    m = params.build_meta(st)
    byname = {J["j"]: J for J in m["jobs"]}
    assert set(byname) == {"TB500_RDL4-Multi", "TB500_RDL4 - Multi COPY"}   # 표시 이름 = 가장 최근 스캔의 원문
    assert byname["TB500_RDL4-Multi"]["n"] == 3


def test_small_runs_do_not_inflate_the_per_report_estimate():
    """PC-04: Report 2개짜리 평소 수집(개당 1초처럼 보임)이 쌓여도 큰 실행의 예상이 부풀지 않는다 — 개수로 가중 · 20개 미만은 뺀다."""
    cache: dict = {}
    for n, w in ((360, 32.2), (36, 4.8), (138, 11.1), (2, 1.9), (2, 2.0), (2, 1.9)):
        collect.record_eta(cache, "incremental", n, w, 10.0)
    sec, rough = collect.estimate_sec(cache["eta"], "rebuild", 402)
    per = (4.8 + 11.1) / (36 + 138)                                         # 최근 5개(360개짜리는 밀려남) 중 20개 이상인 둘만
    assert not rough and sec == int(round(10.0 + 402 * per)) and sec < 60     # 예전(중앙값)은 402 × 0.95 ≈ 380초
    small = {}
    collect.record_eta(small, "incremental", 3, 3.0, 1.0)
    assert collect.estimate_sec(small["eta"], "refresh", 10) == (11, False)   # 작은 기록뿐이면 그것으로


def test_third_recipe_zones_are_read_and_get_their_own_group(tmp_path):
    """레시피가 셋(Align|x20|x10)이면 `Recipe3-Zones/` 도 읽고 'Zones — <레시피 3 이름>' 그룹이 생긴다(12/11)."""
    wd = tmp_path / "w"
    (wd / "Recipe3-Zones").mkdir(parents=True)
    (wd / "Zones").mkdir()
    (wd / "Zones" / "A.ini").write_text("[General]\nZoneName=A\n[Surface]\nMinSize=1\n")
    (wd / "Recipe3-Zones" / "Z.ini").write_text("[General]\nZoneName=Z\n[Surface]\nMinSize=9\n")
    (wd / "Recipe3-Zones.ini").write_text("[ALGName]\nz=Z\n")
    (wd / "MultiRecipe.ini").write_text("[Scan]\nrecipe_1=-1,Align,-1,0\nrecipe_2=-1,x20,-1,0\nrecipe_3=-1,x10,-1,0\n")
    raw = params.read_wafer_files(str(wd))
    assert "Recipe3-Zones/Z.ini" in raw and "Recipe3-Zones.ini" in raw
    st = params.empty_store()
    params.put(st, "dev:AOI-1|a.htm", dev="AOI-1", job="J", setup="", t="2026-12-10 08:00", report="a.htm", files=params.snapshot(raw))
    assert st["snaps"]["dev:AOI-1|a.htm"]["rn"] == ["Align", "x20", "x10"]
    J, P = _meta(st)
    assert "Zones — x10" in {P[g[0]] for g in J["g"]}


def test_v3_keeps_every_scan_with_lot_and_scanresult_folder_and_an_index():
    """12/12 비교 대상 고르기: Job 몸통은 모든 스캔(Lot · 폴더 · 변형)을, 색인 ix 는 전 Job 스캔을 담는다. 같은 파일 묶음은 장비가 달라도 한 변형."""
    st = params.empty_store()
    rec = lambda thr: params.snapshot({"Recipe.ini": f"[General]\nThreshold[um]={thr}\n".encode()})
    scans = [("AOI-1", "J_6321_L1_01-Dec-26_(08.00.00)_BatchReport.htm", "2026-12-01 08:00", "5"),
             ("AOI-1", "J_6321_L2_02-Dec-26_(08.00.00)_BatchReport.htm", "2026-12-02 08:00", "7"),
             ("AOI-2", "J_6321_L1_03-Dec-26_(08.00.00)_BatchReport.htm", "2026-12-03 08:00", "5")]
    for dev, rep, t, thr in scans:
        params.put(st, f"dev:{dev}|{rep}", dev=dev, job="J", setup="6321", t=t, report=rep, files=rec(thr))
    info = {("AOI-1", scans[0][1]): ("L1", "Scanresult_Back up_261130")}
    m = params.build_meta(st, report_info=info)
    assert m["v"] == 3 and m["jobs"][0]["c"] == 3
    J = params.unpack(m["jobs"][0])
    P = J["pool"]
    assert J["nv"] == 2                                                         # 5 · 7 — AOI-1 L1 과 AOI-2 는 같은 변형
    ix = params.unpack(m["ix"])
    IP = ix["pool"]
    s = [(t, IP[dp], IP[lp], IP[sp], v) for t, dp, _ji, _r, lp, sp, v in ix["s"]]
    assert s == [("2026-12-01 08:00", "AOI-1", "L1", "Scanresult_Back up_261130", s[2][4]),
                 ("2026-12-02 08:00", "AOI-1", "L2", "", s[1][4]),                  # 행이 없으면 Lot 은 Report 이름에서, 폴더는 지금
                 ("2026-12-03 08:00", "AOI-2", "L1", "", s[2][4])]
    assert s[0][4] == s[2][4] != s[1][4]
    it = J["g"][0][2][0][2][0]                                                   # Threshold
    val = lambda v: P[it[4][str(v)]] if str(v) in it[4] else P[it[3]]           # 변형 값 = 다른 값(x) 아니면 기준값
    assert [val(r[4]) for r in s] == ["5", "7", "5"]
    assert {r[2] for r in ix["s"]} == {0} and "s" not in J                    # Job 번호 · 몸통에는 스캔 목록이 없다(크기)
    assert J["g"][0][2][0][3] == P.index("Recipe.ini")                          # zone 의 파일 — 다른 파일의 같은 zone 이름을 가른다


def test_lot_fallback_strips_job_and_setup_even_with_four_digit_parts_in_the_job():
    rep = "JOB_0001_CU_x5_6321_AQ1234.1_12-Dec-26_(10.00.00)_BatchReport.htm"
    assert params.lot_of_report(rep, "JOB_0001_CU_x5", "6321") == "AQ1234.1"
    assert params.lot_of_report("TB500 RDL_6321_L9.1_01-Dec-26_(08.00.00)_BatchReport.htm".replace(" ", ""), "TB500 RDL", "6321") == "L9.1"
    assert params.lot_of_report("J_6321_L2_02-Dec-26_(08.00.00)_BatchReport.htm") == "L2"
    assert params.lot_of_report("weird.htm", "J", "6321") == ""
    assert params.lot_of_report("TB500 RDL_6321_0001_L3_01-Dec-26_(08.00.00)_BatchReport.htm", "TB500 RDL", "6321") == "0001_L3"   # 12/16: 원문(공백 그대로) Job 도 뗀다


def test_build_meta_takes_the_lot_from_the_file_name_when_the_row_lot_is_empty():
    """12/16 2회차 검토: 행에 Lot 이 비었으면 파일 이름에서 — 폴더는 행의 것."""
    st = params.empty_store()
    rep = "J_6321_L7_01-Dec-26_(08.00.00)_BatchReport.htm"
    params.put(st, "dev:AOI-1|" + rep, dev="AOI-1", job="J", setup="6321", t="2026-12-01 08:00", report=rep,
               files=params.snapshot({"Recipe.ini": b"[General]\nThreshold=5\n"}))
    m = params.build_meta(st, report_info={("AOI-1", rep): ("", "Scanresult_Back up")})
    ix = params.unpack(m["ix"])
    P = ix["pool"]
    assert [P[ix["s"][0][4]], P[ix["s"][0][5]]] == ["L7", "Scanresult_Back up"]


def test_params_for_range_keeps_scans_in_range_plus_the_one_before_per_job_and_device():
    st = params.empty_store()
    rec = params.snapshot({"Recipe.ini": b"[General]\nThreshold[um]=5\n"})
    for dev, day in (("AOI-1", "11-01"), ("AOI-1", "11-20"), ("AOI-1", "12-05"), ("AOI-2", "11-15"), ("AOI-2", "11-25")):
        params.put(st, f"dev:{dev}|{day}", dev=dev, job="J", setup="", t=f"2026-{day} 08:00", report=f"{day}.htm", files=rec)
    params.put(st, "dev:AOI-3|old", dev="AOI-3", job="OLD", setup="", t="2026-10-01 08:00", report="old.htm", files=rec)
    ix = params.unpack(collect.params_for_range(st, "2026-12-01", "2026-12-12")["ix"])
    assert sorted((ix["pool"][r[1]], ix["pool"][r[3]]) for r in ix["s"]) == [("AOI-1", "11-20.htm"), ("AOI-1", "12-05.htm"), ("AOI-2", "11-25.htm")]


def test_report_info_takes_lot_and_backup_folder_from_exact_rows():
    rows = [{"device": "AOI-1", "kind": "", "report": "a.htm", "lot": "L1", "ini_match": "EXACT",
             "issue_codes": collect.issue_field([(collect.ISSUE_FOUND_IN_BACKUP, "Scanresult_Back up_261120")])},
            {"device": "AOI-1", "kind": "", "report": "b.htm", "lot": "L2", "ini_match": "EXACT", "issue_codes": ""},
            {"device": "AOI-1", "kind": "idle", "report": "c.htm", "lot": "X", "ini_match": "", "issue_codes": ""}]
    got = collect.params_report_info(rows)
    assert got[("AOI-1", "a.htm")] == ("L1", "Scanresult_Back up_261120")
    assert got[("AOI-1", "b.htm")] == ("L2", "")
    assert ("AOI-1", "c.htm") not in got


def _struct_plain(files):
    """나눠 쓰는 몫 없이 한 줄씩 넣은 `_struct`(12/21 전 방식) — 비교 기준."""
    G = {i: collections.OrderedDict() for i in range(len(params.GROUPS))}
    order = {pre: [z.lower() for z in params.zone_order(files.get("Zones.ini" if pre == "Zones/" else pre.replace("/", ".ini"), ""))]
             for pre in params.ZONE_PRES}
    zone_files = {pre: [] for pre in params.ZONE_PRES}
    for rel in sorted(files):
        part = params._file_part(rel, files[rel])
        if part is None:
            continue
        gi, pre, zn, ops, _own = part
        if pre:
            zone_files[pre].append((gi, zn, ops))
            continue
        for op in ops:
            params._add(G[gi], *op)
    for pre, lst in zone_files.items():
        lst.sort(key=lambda t: order[pre].index(t[1].lower()) if t[1].lower() in order[pre] else 10 ** 6)
        for gi, _zn, ops in lst:
            for op in ops:
                params._add(G[gi], *op)
    return G


def _plain(G):
    return {gi: [(k, z["zone"], [(a, list(d.items())) for a, d in z["algs"].items()]) for k, z in g.items()] for gi, g in G.items()}


def test_struct_shares_file_parts_across_variants_and_copies_only_on_overlap():
    """12/21: 변형끼리 파일 몫을 나눠 써도(수집 끝 화면 만들기를 빠르게) 결과는 한 줄씩 넣은 것과 같고, 나눠 쓰는 몫은 바뀌지 않는다 —
    같은 ZoneName 을 가진 zone 파일 둘(같은 칸에 겹침)은 예전처럼 `#2` 로 이어 붙는다."""
    zone = lambda name, v: f"[General]\nZoneName={name}\n[Surface]\nMinSize={v}\n".encode()
    a = params.snapshot({"Zones.ini": b"[ALGName]\nz0=Bump\nz1=Edge\n", "Zones/Bump.ini": zone("Bump", 3), "Zones/Bump2.ini": zone("Bump", 4),
                         "Zones/Edge.ini": zone("Edge", 5), "Recipe.ini": b"[General]\nThreshold[um]=5\n"})
    b = dict(a, **params.snapshot({"Zones/Edge.ini": zone("Edge", 9)}))
    parts: dict = {}
    before = None
    for files in (a, b, a):
        got = params._struct(files, parts)
        assert _plain(got) == _plain(_struct_plain(files))
        snap = {k: _plain({0: p[4]}) for k, p in parts.items() if p}
        assert before is None or all(snap[k] == before[k] for k in before)              # 나눠 쓰는 몫은 그대로
        before = snap
    bump = next(z for k, z in params._struct(a, parts)[next(i for i, g in enumerate(params.GROUPS) if g[0] == "Zones")].items() if k[1] == "bump")
    assert list(bump["algs"]["Surface"]) == ["MinSize", "MinSize#2"]
