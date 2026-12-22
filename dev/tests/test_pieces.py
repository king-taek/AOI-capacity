"""조각(12/22, `pieces.py`) — 바뀐 날 · 바뀐 Job 만 다시 계산해도 **처음부터 만든 결과와 같다**.

1. 빠른 파라미터 계산(`params.build_meta`)은 예전 계산(`params_plain`)과 무작위 자료에서 글자까지 같다.
2. 수집 HTML · LOT 배포 · 전체 배포(맥락 행 포함) · 기간 · 전부 — 조각으로 만든 것을 풀면 조각 없이 만든 것과 행 · 순서 · meta 가 같다(처음 · 두 번째 · 행이 바뀐 뒤).
3. 바뀐 것은 반드시 다시 만든다: 지난 날의 값 하나 · 행 순서 · 다시 읽은 파라미터 · Lot 이름 · 계산 코드.
4. 파일이 깨지거나 못 쓰면 그만큼 다시 계산하고 센다(`soft_fail`). 대조가 어긋나면 조각을 끄고 예전 계산의 결과를 쓴다.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import random
import re
from pathlib import Path

import pytest

from aoi_capacity import cli, collect, nas_guard, params, params_plain, pieces, publish
from aoi_capacity.utils import soft_fail as sf
from test_html_prep import _cfg, _rows, _store
from test_params import RECIPE, _snap

DEV = [{"name": n, "key": "dev:" + n, "note": ""} for n in ("AOI-1", "AOI-2", "4F-AOI-01")]


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    monkeypatch.setattr(collect, "_version_info", lambda: {"sha": "abc", "branch": "main"})
    sf.drain()
    yield
    sf.drain()


def _emb(path) -> dict:
    s = Path(path).read_text(encoding="utf-8")
    e = pieces.read_embedded(re.search(r'id="embedded">(.*?)</script>', s, re.S).group(1))
    for k in ("generated", "generated_iso", "elapsed"):
        e["meta"].pop(k)
    e["meta"]["timing"].pop("html_ms", None)
    return e


CALLS = {"gui": (dict(html_days=7), dict(mode="gui", timing={"x": 1})),
         "lot": (dict(), dict(mode="publish", lot_only=True, compress=True)),
         "full": (dict(html_days=15, write_csv=False), dict(mode="publish", compress=True)),
         "rng": (dict(), dict(mode="gui", day_from="2026-09-05", day_to="2026-09-08")),
         "all": (dict(html_days=0, write_csv=False), dict(mode="gui", timing={"x": 1}))}


def _run(out: Path, rows, st, prep, only=CALLS) -> dict:
    return {t: collect.write_html(_cfg(out, **CALLS[t][0]), rows, DEV, [], 0.0, out_name=f"{t}.html", prep=prep,
                                  params_store={} if t == "lot" else st, **CALLS[t][1]) for t in only}


def _pieces_run(out: Path, rows, st, only=CALLS):
    prep = collect.html_prep(_cfg(out), rows)
    assert prep.book is not None
    got = _run(out, rows, st, prep, only)
    made = dict(prep.book.made)
    prep.close()
    return got, made


# ── 1. 빠른 계산 = 예전 계산
def _random_store(seed: int) -> tuple:
    rnd = random.Random(seed)
    st, info = params.empty_store(), {}
    keys = ["Threshold[um]", "Size (um)", "AutoFocusEvery", "CleanReferenceEvery", "Mode", "A", "A", "b"]
    vals = ["1", "1.0", "01", "2", "", "None", "x ", "x", "3"]

    def ini(secs, n):
        return "".join(f"[{s}]\n" + "".join(f"{rnd.choice(keys)}={rnd.choice(vals)}{rnd.choice(['', ' ; [um]', ' ; Lot', ' ; note'])}\n"
                                              for _ in range(rnd.randint(0, n))) for s in secs).encode()

    def files():
        z = rnd.sample(["RDL", "rdl2", "Bump", "Edge"], rnd.randint(1, 4))
        raw = {"Recipe.ini": ini(["AutoCycle", "General"], 5), "GlobalRTP.ini": ini(["G"], 3), "WaferType.ini": ini(["W"], 2),
               "RTP.txt": ("".join(f"[{q}]\nAlg=S{rnd.randint(0, 1)}\nP={rnd.choice(vals)}\nQ={rnd.choice(vals)} ; [um]\n" for q in z)).encode(),
               "Zones.ini": ("[ALGName]\n" + "".join(f"z{i}={q}\n" for i, q in enumerate(rnd.sample(z, len(z))))).encode(),
               "MultiRecipe.ini": f"[Scan]\nrecipe_1=-1,{rnd.choice(['P', 'P_x', ''])},-1\nrecipe_2=-1,Q,-1\n".encode(),
               "OpticPreset.ini": ini(["Scan1"], 4), "Recipe2-OpticPreset.ini": ini(["Scan1"], 2), "TrainData/a.ini": ini(["T"], 2)}
        for q in z:
            name = f"[General]\nZoneName={q}\n" if rnd.random() < .8 else ""
            for pre in ("Zones", "Recipe2-Zones"):
                raw[f"{pre}/{q}.ini"] = name.encode() + ini(["Surface", "Height"], 3)
        for k in rnd.sample(sorted(raw), rnd.randint(0, 5)):
            del raw[k]
        return params.snapshot(raw)

    made = []
    for i in range(rnd.randint(8, 30)):
        f = dict(rnd.choice(made)) if made and rnd.random() < .6 else files()
        if made and rnd.random() < .4:                                # 한 파일만 바뀐 변형
            f.update(rnd.sample(sorted(files().items()), 1))
        made.append(f)
        dev, job = f"AOI-{rnd.randint(1, 4)}", rnd.choice(["J1", "j-1", "J2", "K_3"])
        rep = f"{job}_6321_L{i % 7}_1-Sep-26_(10.00.00)_BatchReport.htm"
        params.put(st, f"dev:{dev}|{i}", dev=dev, job=job, setup="6321", t=f"2026-09-{rnd.randint(1, 9):02d} 0{rnd.randint(0, 3)}:00", report=rep, files=f)
        if rnd.random() < .5:
            info[(dev, rep)] = (rnd.choice(["", "LOTX"]), rnd.choice(["", "Scanresult_Back up_260918"]))
    if rnd.random() < .3 and st["blobs"]:
        del st["blobs"][rnd.choice(sorted(st["blobs"]))]                    # 글이 없는 해시
    return st, info


@pytest.mark.parametrize("seed", range(60))
def test_fast_params_equal_the_plain_calculation_on_random_stores(seed):
    st, info = _random_store(seed)
    kw = dict(sort_key=collect.devices_mod.sort_key, report_info=info, max_changes=random.Random(seed).choice([1, 3, 40]))
    want = params_plain.build_meta(st, **kw)
    assert params.build_meta(st, **kw) == want
    memo: dict = {}
    assert params.build_meta(st, job_memo=memo, **kw) == want == params.build_meta(st, job_memo=memo, **kw) and memo


# ── 2. 조각으로 만든 HTML = 조각 없이 만든 HTML
def _same(a: dict, b: dict) -> None:
    for t in a:
        x, y = _emb(a[t]), _emb(b[t])
        assert list(x["cols"]) == list(y["cols"]) and list(x["pooled"]) == list(y["pooled"])
        assert x["rows"] == y["rows"] and x["pool"] == y["pool"], t              # 행 · 순서 · 풀까지
        assert x["meta"] == y["meta"], t


def test_pieces_give_the_same_rows_order_and_meta_cold_warm_and_after_a_change(tmp_path):
    rows, st = collect.render_issue_rows(_rows()), _store()
    whole = _run(tmp_path / "w", rows, st, None)
    first, made = _pieces_run(tmp_path / "p", rows, st)
    _same(first, whole)
    assert Path(first["all"]).read_text(encoding="utf-8").count(pieces.MAGIC + "\n") == 1 and made[pieces.JOB] >= 3
    again, made = _pieces_run(tmp_path / "p", rows, st)
    _same(again, whole)
    assert made == {pieces.ROWS: 0, pieces.JOB: 0}                               # 바뀐 것이 없으면 하나도 다시 계산하지 않는다

    rows2 = copy.deepcopy(rows)
    k = next(i for i, r in enumerate(rows2) if r.get("batch_start", "").startswith("9/3/") and r["wafer_id"])
    rows2[k]["faults"] = "999"                                                    # 지난 날의 값 하나
    new = [dict(r, report="NEW.htm", batch_start="9/21/2026 01:00:00 AM", wafer_start_time="9/21/2026 01:00:00 AM") for r in rows2[:3]]
    rows2 = rows2[:50] + new + rows2[50:]                                         # 새 날의 행이 가운데 끼어 뒤의 자리가 모두 밀린다
    st2 = copy.deepcopy(st)
    params.put(st2, "dev:AOI-1|new", dev="AOI-1", job="J2", setup="", t="2026-09-21 01:00", report="NEW.htm", files=_snap())
    changed, made = _pieces_run(tmp_path / "p", rows2, st2)
    _same(changed, _run(tmp_path / "w2", rows2, st2, None))
    assert made[pieces.ROWS] == 4                                                 # 9/3 · 9/21 두 날 × (모든 열 · LOT 열)
    assert not sf.pending()


def test_a_day_is_remade_when_only_the_order_of_its_rows_changes(tmp_path):
    rows, st = collect.render_issue_rows(_rows()), _store()
    _pieces_run(tmp_path, rows, st, ["all"])
    i, j = [k for k, r in enumerate(rows) if r.get("batch_start", "").startswith("9/4/")][:2]
    rows = list(rows)
    rows[i], rows[j] = rows[j], rows[i]
    got, made = _pieces_run(tmp_path, rows, st, ["all"])
    assert made[pieces.ROWS] == 1
    _same(got, _run(tmp_path / "w", rows, st, None, ["all"]))


# ── 3. 바뀐 것은 다시
def test_a_job_is_remade_when_params_lot_or_code_change(tmp_path, monkeypatch):
    rows, st = collect.render_issue_rows(_rows()), _store()
    n_jobs = len(params.build_meta(st)["jobs"])
    assert _pieces_run(tmp_path, rows, st, ["all"])[1][pieces.JOB] == n_jobs

    params.put(st, "dev:AOI-2|r3.htm", dev="AOI-2", job="J3", setup="", t="2026-09-19 08:00", report="r3.htm",       # 같은 Report 를 다시 읽어 값만 바뀜
               files=_snap(**{"Recipe.ini": RECIPE.replace("Threshold[um]=5", "Threshold[um]=77")}))
    got, made = _pieces_run(tmp_path, rows, st, ["all"])
    assert made[pieces.JOB] == 1
    _same(got, _run(tmp_path / "w", rows, st, None, ["all"]))

    rows = rows + [{**{c: "" for c in collect.OUT_COLS}, "device": "AOI-1", "report": "r2.htm", "lot": "NEWLOT", "wafer_id": "Z", "ini_match": "EXACT",
                    "batch_start": "9/3/2026 08:00:00 AM"}]                                                         # 행의 Lot 이 정해짐
    got, made = _pieces_run(tmp_path, rows, st, ["all"])
    assert made[pieces.JOB] == 1
    _same(got, _run(tmp_path / "w", rows, st, None, ["all"]))

    monkeypatch.setattr(collect, "_code_print", lambda: ("row2", "par2"))                                            # 업데이트로 계산이 바뀜
    made = _pieces_run(tmp_path, rows, st, ["all"])[1]
    assert made[pieces.JOB] == n_jobs and made[pieces.ROWS] == len(collect.HtmlPrep(rows).by_day())


def test_code_print_covers_the_functions_that_make_pieces():
    row, par = collect._code_print()
    assert row and par and row != par and collect._code_print() == (row, par)


# ── 4. 깨짐 · 어긋남
def _broken(path: Path) -> None:
    b = path.read_bytes().split(b"\n")
    b[2] = b[2][:-8] + b"AAAA" + b[2][-4:]
    path.write_bytes(b"\n".join(b))


def test_broken_pieces_are_dropped_counted_and_recalculated(tmp_path):
    rows, st = collect.render_issue_rows(_rows()), _store()
    whole = _run(tmp_path / "w", rows, st, None)
    _pieces_run(tmp_path, rows, st)
    f = Path(pieces.path_of(_cfg(tmp_path)))
    _broken(f)
    got, made = _pieces_run(tmp_path, rows, st)
    _same(got, whole)
    assert sum(made.values()) == 1 and sf.drain() == {"pieces.broken": 1}
    f.write_bytes(b"\x00garbage")
    got, made = _pieces_run(tmp_path, rows, st)
    _same(got, whole)
    assert made[pieces.JOB] >= 3 and "pieces.load" in sf.drain()


def test_when_a_piece_differs_from_the_plain_result_pieces_turn_off_and_the_plain_result_is_used(tmp_path, monkeypatch):
    rows, st = collect.render_issue_rows(_rows()), _store()
    whole = _run(tmp_path / "w", rows, st, None)
    real = params._pack
    monkeypatch.setattr(params, "_pack", lambda o: real(dict(o, nv=99) if "nv" in o else o))     # 빠른 계산에만 잘못을 심는다
    prep = collect.html_prep(_cfg(tmp_path), rows)
    got = _run(tmp_path, rows, st, prep)
    prep.close()
    _same(got, whole)
    assert prep.book is None and prep.plain and "pieces.mismatch" in sf.drain()
    nxt = collect.html_prep(_cfg(tmp_path), rows)                                              # 다음 수집도 예전 계산 — 조용히 느려지지 않게 센다
    assert nxt.book is None and nxt.plain and "pieces.off" in sf.drain()
    monkeypatch.setattr(collect, "_code_print", lambda: ("row2", "par2"))                       # 고친 판이 오면 다시 켜진다
    again = collect.html_prep(_cfg(tmp_path), rows).book
    assert again is not None and again.in_trial() and again.head["since"] == again.today         # 고친 계산은 대조도 처음부터


def test_day_pieces_are_checked_too_and_any_error_falls_back(tmp_path, monkeypatch):
    rows, st = collect.render_issue_rows(_rows()), _store()
    whole = _run(tmp_path / "w", rows, st, None)
    monkeypatch.setattr(pieces, "runs_of", lambda ix: 1 / 0)
    prep = collect.html_prep(_cfg(tmp_path), rows)
    _same(_run(tmp_path, rows, st, prep), whole)
    assert sf.drain() == {"pieces.build": 1}


def test_trial_goes_around_in_turn_and_stops_after_two_weeks(tmp_path, monkeypatch):
    rows, st = collect.render_issue_rows(_rows()), _store()
    monkeypatch.setattr(pieces, "TRIAL_JOB_SEC", 0.0)
    monkeypatch.setattr(pieces, "TRIAL_DAY_SEC", 0.0)
    calls = []
    real = params_plain.build_meta
    monkeypatch.setattr(params_plain, "build_meta", lambda s, **k: calls.append(sorted({x["job"] for x in s["snaps"].values()})) or real(s, **k))
    for _ in range(4):
        _pieces_run(tmp_path, rows, st, ["all"])
    assert calls == [["J1"], ["J2"], ["J3"], ["J1"]]                                            # 수집마다 하나씩, 지난번 다음 것부터
    f = Path(pieces.path_of(_cfg(tmp_path)))
    lines = f.read_bytes().split(b"\n")
    head = json.loads(lines[0])
    assert head["day_at"]
    head["since"] = (dt.date.today() - dt.timedelta(days=pieces.TRIAL_DAYS)).isoformat()
    f.write_bytes(b"\n".join([json.dumps(head).encode()] + lines[1:]))
    _pieces_run(tmp_path, rows, st, ["all"])
    assert len(calls) == 4


def test_old_pieces_are_pruned_and_save_failure_does_not_stop(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    b = pieces.Book(cfg, today=dt.date(2026, 12, 1))
    b.put(pieces.ROWS, "old", "x")
    b.save(last=True)
    b = pieces.Book(cfg, today=dt.date(2026, 12, 4))                                            # 주말을 넘겨도 남아 있다
    assert b.get(pieces.ROWS, "old") == "x"
    b = pieces.Book(cfg, today=dt.date(2026, 12, 9))
    b.put(pieces.ROWS, "new", "y")
    b.save(last=True)
    b = pieces.Book(cfg)
    assert b.items == {(pieces.ROWS, "new"): "y"}
    monkeypatch.setattr(pieces.os, "replace", lambda *a: (_ for _ in ()).throw(PermissionError("locked")))
    b.put(pieces.ROWS, "z", "1")
    assert not b.save() and sf.drain() == {"pieces.save": 1}
    assert [p.name for p in tmp_path.iterdir() if p.is_file()] == ["c.json" + pieces.SUFFIX]                    # 임시 파일을 남기지 않는다


def test_read_embedded_refuses_missing_or_overlapping_rows(tmp_path):
    rows, st = collect.render_issue_rows(_rows()), _store()
    got, _ = _pieces_run(tmp_path, rows, st, ["all"])
    text = re.search(r'id="embedded">(.*?)</script>', Path(got["all"]).read_text(encoding="utf-8"), re.S).group(1)
    lines = text.split("\n")
    with pytest.raises(ValueError):
        pieces.read_embedded("\n".join(lines[:-1]))
    head = json.loads(lines[1])
    head["parts"][0][0] += 1
    with pytest.raises(ValueError):
        pieces.read_embedded("\n".join([lines[0], json.dumps(head)] + lines[2:]))


# ── 수집부터 끝까지
def test_two_collections_in_a_row_use_pieces_and_match_html_made_from_scratch(tmp_path, fake_nas, capsys):
    """CLI 로 두 번 수집 — 둘째는 하나도 다시 계산하지 않고, 결과는 '결과 파일만 다시 만들기'(조각 없이 예전 계산)와 같은 행 · 같은 순서다."""
    nas, csv_path = fake_nas
    out = tmp_path / "out"
    conf = tmp_path / "config.json"
    conf.write_text(json.dumps({"devices_csv": str(csv_path), "cache_file": str(out / "c.json"), "output_dir": str(out), "backfill_days": 3650,
                                "html_days": 0, "scope_devices": ["*"]}), encoding="utf-8")
    html = out / "AOI_capacity.html"
    got = []
    for _ in range(2):
        assert cli.main(["--config", str(conf)]) in (cli.EXIT_OK, cli.EXIT_PARTIAL)
        assert 'id="embedded">' + pieces.MAGIC in html.read_text(encoding="utf-8")
        got.append((_emb(html), re.findall(r"새로 계산: 날짜 (\d+)/(\d+)", capsys.readouterr().out)))
    assert got[0][1][0][0] == got[0][1][0][1] != "0" and got[1][1] == [("0", got[0][1][0][1])]
    assert (out / ("c.json" + pieces.SUFFIX)).is_file() and not nas_guard.is_under(str(out), str(nas))
    assert cli.main(["--config", str(conf), "--html-only"]) in (cli.EXIT_OK, cli.EXIT_PARTIAL)
    assert 'id="embedded">' + pieces.MAGIC not in html.read_text(encoding="utf-8")
    plain = _emb(html)
    capsys.readouterr()
    lines = []
    conf_cfg = cli.load_config(str(conf))
    share = tmp_path / "share"
    for kind, fn in (("lot", publish.publish_lot), ("full", publish.publish_full)):              # 수집 없이 올리기 단추도 같은 조각을 쓴다
        (share / kind).mkdir(parents=True)
        res = fn(conf_cfg, str(share / kind), log=lines.append)
        e = _emb(res["data"])
        dev = [r[e["cols"].index("wafer_id")] for r in e["rows"]]
        want = [r[plain["cols"].index("wafer_id")] for r in plain["rows"]]
        assert [e["pool"][i] for i in dev] == [plain["pool"][i] for i in want], kind
    assert re.findall(r"새로 계산: 날짜 (\d+)/", "\n".join(lines)) == [got[0][1][0][1], "0"]     # LOT 배포판은 처음이라 새로, 전체는 수집 HTML 의 조각 그대로
    for e, _ in got:
        assert (e["rows"], e["pool"], e["meta"].get("params"), e["meta"]["range"]) == \
            (plain["rows"], plain["pool"], plain["meta"].get("params"), plain["meta"]["range"])
    assert not sf.pending()
