"""파라미터 탭 시연용 HTML 한 장 — **합성 데이터**(실장비 값 아님)로 장비 8대 · Job 5개 · LOT 수백 개를 만든다(12/12).

    python dev/tools/param_demo.py OUT.html          # 파라미터 탭만 보이는 결과 HTML
    python dev/tools/param_demo.py OUT.html --seed 3

- 비교 대상 고르기(장비 → Scanresult 폴더 → LOT · Job → 장비별 · 같은 LOT 의 장비들 · 직접 고르기)와 가독성을
  현장 데이터 없이 보고 검토하려고 만든다. 값 · 이름은 전부 지어낸 것이다(회사 데이터를 쓰지 않는다).
- 쓰는 것은 OUT 한 파일뿐. NAS 와 무관. 표준 라이브러리 + 이 저장소 코드만.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from aoi_capacity import collect, params  # noqa: E402

DEVICES = ["AOI-3", "AOI-5", "AOI-7", "AOI-10", "AOI-12", "AOI-14", "AOI-21", "AOI-25"]
JOBS = {   # Job → (돌리는 장비, 레시피 이름들, Zone 이름들)
    "DEMO_BUMP_A01_3D": (["AOI-3", "AOI-5", "AOI-7", "AOI-14", "AOI-21"], ["Align", "x20"], ["Bump", "Edge", "Mark"]),
    "DEMO_RDL2_x20 - Multi": (["AOI-5", "AOI-10", "AOI-12", "AOI-25"], ["Align", "x20", "x5"], ["RDL", "Pad", "Scribe", "Edge"]),
    "DEMO_PI_BUBBLE_x5": (["AOI-7", "AOI-10", "AOI-21"], ["PI_Bubble"], ["Surface", "Edge"]),
    "DEMO_CU_PILLAR_B7": (["AOI-3", "AOI-12", "AOI-14", "AOI-25"], ["Align", "x10"], ["Pillar", "Pad", "Edge"]),
    "DEMO_WLCSP_C3": (["AOI-5", "AOI-21", "AOI-25"], ["x20"], ["Ball", "Mark"]),
}
BACKUP = "Scanresult_Back up_261125"          # 이 날짜 이전 Scanresult 는 백업 폴더로 옮겨졌다고 친다
END = dt.datetime(2026, 12, 12, 21, 0)


def _recipe(rnd, dev, job, var):
    thr = var.get("thr", 5)
    return (f"[AutoCycle]\nAutoFocusEvery={var.get('af', 3)} ; Wafer\nCleanReferenceEvery={var.get('cr', 2)} ; Lot\n"
            f"OnlyLimitDefectsByQuota={var.get('only', 1)}\nLimitDefectsByClassInScan={var.get('cls', 0)}\n"
            f"[General]\nThreshold[um]={thr}\nDieDefectsQuota={var.get('dq', 2000)}\nWaferDefectsQuota={var.get('wq', 200000)}\n"
            f"ScanSpeed={var.get('speed', 120)}\nUseEdgeExclusion=1\nEdgeExclusion(um)={var.get('ee', 1500)}\n").encode()


def _rtp(zones, var):
    out = []
    for z in zones:
        out.append(f"[{z}]\nAlg=Surface\nMin_Defect={var.get('min_' + z, 3)} ; (min size [um] ~5)\nContrast={var.get('ct_' + z, 18)}\n"
                   f"Sensitivity={var.get('sens', 70)}\nAlg=Height\nLSL_Height={var.get('lsl', 34)} ; [um]\nUSL_Height={var.get('usl', 52)} ; [um]\n"
                   f"Cop_USL={var.get('cop', 8)} ; [um]\nRefPlane=Mean\n")
    return "".join(out).encode()


def _zone(z, var, n):
    return (f"[General]\nZoneName={z}\n[Surface]\nMinSize={var.get('zmin_' + z, 3)}\nMaxSize=400\nMergeDistance={var.get('merge', 10)}\n"
            f"[Height]\nMinHeight={var.get('zh_' + z, 33)}\nMaxHeight=55\nUseCop=1\n[Mask]\nDilate={n % 3}\nErode=1\n").encode()


def _files(rnd, dev, job, var):
    recipes, zones = JOBS[job][1], JOBS[job][2]
    di = DEVICES.index(dev)
    raw = {"Recipe.ini": _recipe(rnd, dev, job, var), "RTP.txt": _rtp(zones, var),
           "GlobalRTP.ini": f"[Global]\nClusterDistance={var.get('clu', 50)}\nMaxClusters=200\nKillerRatio=0.3\n".encode(),
           "MultiRecipe.ini": ("[Scan]\n" + "".join(f"recipe_{i + 1}=-1,{r},-1,0\n" for i, r in enumerate(recipes))).encode(),
           "Zones.ini": ("[ALGName]\n" + "".join(f"z{i}={z}\n" for i, z in enumerate(zones))).encode(),
           "AlignRtp.ini": f"[System Params]\nAngleTolerance={var.get('ang', 0.5)}\nSearchArea=3\nRotate_Wafer=-0.00{rnd.randint(10, 40)}\n".encode(),
           "OpticPreset.ini": f"[Scan1]\nGain={1.0 + di * 0.05:.2f}\nExposure={120 + di * 3}\nLightSrcRef_NominalGL=128\nId=CAM{di:02d}\n".encode(),
           "Params_SystemInfo.ini": f"[System]\nMachineName={dev}\nSWVersion={var.get('sw', '5.9.3')}\nLastModifyTime=x\n".encode(),
           "TrainData/Train.ini": f"[Train]\nStepX={var.get('step', 250)}\nSizeX=180\nChuckPosX=0.{rnd.randint(1, 99)}\n".encode()}
    for i, z in enumerate(zones):
        raw[f"Zones/{z}.ini"] = _zone(z, var, i)
    if len(recipes) > 1:
        raw["Recipe2-Zones.ini"] = ("[ALGName]\n" + "".join(f"z{i}={z}\n" for i, z in enumerate(zones[:2]))).encode()
        for i, z in enumerate(zones[:2]):
            raw[f"Recipe2-Zones/{z}.ini"] = _zone(z, dict(var, **{"zmin_" + z: var.get("r2min", 5)}), i)
    if dev == "AOI-12" and job == "DEMO_RDL2_x20 - Multi":
        raw.pop("Zones/Scribe.ini", None)                                           # 한 장비에만 Zone 이 없다(빠짐 '—')
    return params.snapshot(raw)


def _variant(rnd, dev, job, when):
    """장비 · Job · 시각마다 설정 — 일부러 넣은 차이(검토할 거리)."""
    var = {}
    if dev == "AOI-14":
        var.update(thr=7, lsl=36)                                   # 기준보다 엄격
    if dev == "AOI-21" and dt.datetime(2026, 11, 28) <= when < dt.datetime(2026, 12, 4):
        var.update(min_Bump=5, zmin_Bump=5, sens=65)                # 6일 동안만 바뀌었다가 돌아옴
    if dev == "AOI-7" and when >= dt.datetime(2026, 12, 8):
        var.update(only=0, dq=5000)                                 # 최근에 quota 설정을 바꿈
    if dev == "AOI-25":
        var.update(af=2, speed=100)
    if dev == "AOI-5" and job == "DEMO_RDL2_x20 - Multi" and when < dt.datetime(2026, 11, 20):
        var.update(r2min=4, merge=12)
    if dev in ("AOI-3", "AOI-5"):
        var.update(sw="5.9.4")
    return var


def _scan(rnd, store, rows, dev, job, when, lot):
    report = f"{job.replace(' ', '')}_6321_{lot}_{when:%d-%b-%y}_({when:%H.%M.%S})_BatchReport.htm"
    sr = BACKUP if when < dt.datetime(2026, 11, 25) else ""
    files = _files(rnd, dev, job, _variant(rnd, dev, job, when))
    params.put(store, f"dev:{dev}|{report}", dev=dev, job=job, setup="6321", t=when.strftime("%Y-%m-%d %H:%M"), report=report, files=files)
    for w in range(3):
        ws = when + dt.timedelta(minutes=4 * w)
        rows.append({"device": dev, "kind": "", "job": job, "setup": "6321", "lot": lot, "wafer_id": f"{lot[:6]}-{w + 1:02d}",
                     "status": "Pass", "wafer_start_time": ws.strftime("%m/%d/%Y %H:%M:%S"),
                     "wafer_end_time": (ws + dt.timedelta(minutes=3)).strftime("%m/%d/%Y %H:%M:%S"),
                     "batch_start": when.strftime("%m/%d/%Y %H:%M:%S"), "batch_end": (when + dt.timedelta(minutes=15)).strftime("%m/%d/%Y %H:%M:%S"),
                     "report": report, "ini_match": "EXACT", "scan_type": "", "recipe": "", "scan_mode": "", "data_issue": "",
                     "issue_codes": collect.issue_field([(collect.ISSUE_FOUND_IN_BACKUP, sr)]) if sr else "", "faults": str(rnd.randint(0, 40))})


def build(seed: int = 7):
    rnd = random.Random(seed)
    store, rows = params.empty_store(), []
    done = []
    for job, (devs, _r, _z) in JOBS.items():
        for dev in devs:
            n = rnd.randint(8, 18)
            for i in range(n):
                when = END - dt.timedelta(days=rnd.uniform(0, 30), minutes=rnd.randint(0, 600))
                lot = f"{rnd.choice('ABCDEFGHJKLMNPQRSTUVWXYZ')}{rnd.choice('ABCDEFGHJKLMNPQRSTUVWXYZ')}{rnd.randint(1000, 9999)}.{rnd.randint(1, 9)}"
                if rnd.random() < 0.12:
                    lot = "TEST_" + lot
                _scan(rnd, store, rows, dev, job, when, lot)
                done.append((job, dev, when, lot))
    # 같은 LOT 을 같은 Job 의 다른 장비에서 다시 스캔(재검사) — '같은 LOT 의 장비들' 을 보이려고. 원래 스캔보다 늦고, 그 장비의 최신보다는 이르게
    last = {}
    for job, dev, when, _lot in done:
        last[(job, dev)] = max(last.get((job, dev), when), when)
    rr = random.Random(seed + 1)
    for job, dev, when, lot in rr.sample(done, 14):
        others = [d for d in JOBS[job][0] if d != dev]
        for d in rr.sample(others, min(len(others), rr.choice([1, 1, 2]))):
            t2 = when + dt.timedelta(hours=rr.uniform(1, 30))
            if t2 < last[(job, d)]:
                _scan(rr, store, rows, d, job, t2, lot)
    return store, rows


def write(out: Path, seed: int = 7) -> Path:
    store, rows = build(seed)
    emb = collect._embed_rows(rows)
    gen = END.strftime("%Y-%m-%d %H:%M")
    emb["meta"] = {"generated": gen, "generated_iso": END.isoformat(), "mode": "auto", "only_tabs": ["param"],
                   "scope": {"restricted": True, "devices": DEVICES},
                   "devices": [{"name": d, "note": f"X:\\{d}", "report_dir": "Reports", "status": "ok"} for d in DEVICES],
                   "params": collect.params_for_range(store, "", "", report_info=collect.params_report_info(rows))}
    tpl = (ROOT / "aoi_capacity" / "ui" / "assets" / "template.html").read_text(encoding="utf-8")
    out.write_text(tpl.replace("__DATA__", json.dumps(emb, ensure_ascii=False).replace("</", "<\\/"), 1), encoding="utf-8")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args(argv)
    p = write(Path(a.out), a.seed)
    print(p, p.stat().st_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
