"""파라미터 탭 묶음을 **처음부터** 만드는 예전 계산(12/18 ~ 12/22 의 `params.build_meta` 그대로) — 빠른 계산과 대조하는 기준.

12/22 에 `params.build_meta` 를 '같은 설정은 한 번만 펴기' + '바뀐 Job 만 다시'(`pieces.py`)로 바꿨다. 결과는 글자까지 같아야 한다.
- 처음 2주(`pieces.TRIAL_DAYS`)는 수집 때마다 Job 몇 개를 이 함수로도 만들어 비교한다. 하나라도 다르면 이 계산의 결과를 쓴다(`HtmlPrep.plain`).
- 수집 창 '결과 파일만 다시 만들기' 는 늘 이 계산을 쓴다 — 결과가 이상해 보일 때 돌아갈 길.
- 시험(`test_pieces.py`)이 무작위 자료로 둘을 대조한다.
**고치지 않는다** — 표시 규칙을 바꿀 때는 두 함수를 같이 바꾸거나, 비교가 끝났으면 이 파일을 `dev/tests/` 로 옮긴다."""
from __future__ import annotations

import collections
import re
from typing import Dict, List, Optional, Tuple

from .params import (DEVICE_GROUPS, EVERY_KEYS, GROUPS, _canon, _every, _file_items, _group_of, _ounion, _pack, _struct, job_key,
                     lot_of_report, split_unit)


def build_meta(store: dict, sort_key=None, *, max_changes: int = 40, job_memo: Optional[dict] = None,
               report_info: Optional[Dict[Tuple[str, str], Tuple[str, str]]] = None) -> dict:
    """`params.build_meta` 와 같은 모양(설명은 그쪽)."""
    blobs = store.get("blobs", {})
    info = report_info or {}
    _memo: Dict[Tuple[str, Optional[str]], dict] = {}

    def items_of(rel: str, h: Optional[str]) -> dict:
        if h is None:
            return {}
        got = _memo.get((rel, h))
        if got is None:
            got = _memo[(rel, h)] = _file_items(rel, blobs.get(h, ""))
        return got

    def lot_sr(s: dict) -> Tuple[str, str]:
        got = info.get((s.get("dev", ""), s.get("report") or ""))
        if got and got[0]:
            return str(got[0]), str(got[1] or "")
        if got:   # 행의 Lot 이 비었으면 파일 이름에서 — 폴더는 행의 것
            return lot_of_report(s.get("report") or "", s.get("job") or "", s.get("setup") or ""), str(got[1] or "")
        return lot_of_report(s.get("report") or "", s.get("job") or "", s.get("setup") or ""), ""

    files_of = lambda f: {rel: blobs.get(h, "") for rel, h in f.items()}
    by_job: Dict[str, Dict[str, list]] = collections.defaultdict(lambda: collections.defaultdict(list))
    job_snaps: Dict[str, list] = collections.defaultdict(list)
    for sk, s in store.get("snaps", {}).items():
        if s.get("job") and s.get("f"):
            jk = job_key(s["job"])
            by_job[jk][s.get("dev", "")].append(s)
            job_snaps[jk].append(sk)
    jobs_out = []
    ix_pool: List[str] = []
    ix_pidx: Dict[str, int] = {}

    def IP(s) -> int:
        s = "" if s is None else str(s)
        i = ix_pidx.get(s)
        if i is None:
            i = ix_pidx[s] = len(ix_pool)
            ix_pool.append(s)
        return i

    ix_rows: list = []
    for jk in sorted(by_job):
        per_dev = by_job[jk]
        devs = sorted(per_dev, key=sort_key or (lambda d: d))
        for d in devs:
            per_dev[d].sort(key=lambda s: (s.get("t") or "", s.get("report") or ""))
        snaps_t = sorted(((s, di) for di, d in enumerate(devs) for s in per_dev[d]),
                         key=lambda x: (x[0].get("t") or "", x[1], x[0].get("report") or ""))
        mkey = (jk, tuple(sorted(job_snaps[jk])), tuple(lot_sr(s) for s, _ in snaps_t), id(blobs), sort_key, max_changes)
        if job_memo is not None and mkey in job_memo:
            entry, rows_ix = job_memo[mkey]
            jobs_out.append(dict(entry))
            ji = len(jobs_out) - 1
            ix_rows.extend([r[0], IP(r[1]), ji, IP(r[2]), IP(r[3]), IP(r[4]), r[5]] for r in rows_ix)
            continue
        pool: List[str] = []
        pidx: Dict[str, int] = {}

        def P(s) -> int:
            s = "" if s is None else str(s)
            i = pidx.get(s)
            if i is None:
                i = pidx[s] = len(pool)
                pool.append(s)
            return i

        latest = {d: per_dev[d][-1] for d in devs}
        # 변형: 파일 묶음(해시)이 같은 스냅숏은 하나 — 장비마다 가장 최근 것을 먼저 번호 매겨 v2 의 장비 순서와 같게 둔다
        vkey = lambda s: tuple(sorted(s.get("f", {}).items()))
        vidx: Dict[tuple, int] = {}
        vfiles: List[dict] = []
        for s in [latest[d] for d in devs] + [s for s, _ in snaps_t]:
            k = vkey(s)
            if k not in vidx:
                vidx[k] = len(vfiles)
                vfiles.append(dict(s.get("f", {})))
        latest_v = [vidx[vkey(latest[d])] for d in devs]
        S = [_struct(files_of(f)) for f in vfiles]
        rn = next((latest[d]["rn"] for d in devs if latest[d].get("rn")), []) or \
            next((s["rn"] for s, _ in reversed(snaps_t) if s.get("rn")), [])
        order_v = list(dict.fromkeys(latest_v + list(range(len(vfiles)))))   # 순서 있는 합집합의 기준: 최신 변형부터
        groups = []
        for gi, (gname, _m, fold) in enumerate(GROUPS):
            if gname == "Zones" and rn:
                gname = f"Zones — {rn[0]}"
            else:
                m = re.fullmatch(r"Zones \(Recipe (\d+)\)", gname)
                if m and len(rn) >= int(m.group(1)):
                    gname = f"Zones — {rn[int(m.group(1)) - 1]}"
            zkeys = _ounion([list(S[v][gi].keys()) for v in order_v])
            zones_out = []
            for zk in zkeys:
                zs = {v: S[v][gi].get(zk) for v in order_v}
                disp = next(z["zone"] for z in zs.values() if z)
                for alg in _ounion([list(z["algs"].keys()) for z in zs.values() if z]):
                    idents = _ounion([list(z["algs"][alg].keys()) for z in zs.values() if z and alg in z["algs"]])
                    items = []
                    for ident in idents:
                        vals, notes, raw = {}, {}, None
                        for v in order_v:
                            z = zs[v]
                            if z and alg in z["algs"] and ident in z["algs"][alg]:
                                k, val, n = z["algs"][alg][ident]
                                raw = raw or k
                                vals[v] = _every(k, val, n)
                                if n:
                                    notes[v] = n
                        # 기준값 = 장비마다 가장 최근 변형의 다수(동률이면 장비 순서상 앞) — 그 Job 의 최신 변형에 키가 없으면 전 변형의 다수
                        basis = [vals[v] for v in latest_v if v in vals] or [vals[v] for v in order_v if v in vals]
                        cnt = collections.Counter(_canon(x) for x in basis)
                        first: Dict[str, int] = {}
                        for i, x in enumerate(basis):
                            first.setdefault(_canon(x), i)
                        best = sorted(cnt, key=lambda c: (-cnt[c], first[c]))[0]
                        major = next(x for x in basis if _canon(x) == best)
                        exc = {str(v): P(x) for v, x in sorted(vals.items()) if _canon(x) != best}
                        missing = [v for v in range(len(vfiles)) if v not in vals]
                        if gname in DEVICE_GROUPS and not exc and not missing:
                            continue
                        note = next((notes[v] for v in sorted(notes) if _canon(vals[v]) == best), None) or next(iter(notes.values()), "")
                        if raw.lower() in EVERY_KEYS:
                            note = ""
                        name, unit = split_unit(raw, note)
                        items.append([P(name), P(unit), P(note), P(major), exc, missing, P(ident)])
                    if items:
                        zones_out.append([P(disp or ""), P(alg or ""), items, P(zk[0])])   # 4번째 = 파일(같은 zone 이름이 다른 파일에 있을 수 있다 — 화면이 파일로도 가른다)
            if zones_out:
                groups.append([P(gname), 1 if fold else 0, zones_out, gi])
        hist = []
        for di, d in enumerate(devs):
            prev = None
            for s in per_dev[d]:
                if prev is not None and prev.get("f") != s.get("f"):
                    fa, fb = prev.get("f", {}), s.get("f", {})
                    ch = []
                    for rel in _ounion([list(fa), list(fb)]):          # 바뀐 파일만 펴서 비교한다(같은 해시는 같은 글)
                        if fa.get(rel) == fb.get(rel) or _group_of(rel) is None:
                            continue
                        a, b = items_of(rel, fa.get(rel)), items_of(rel, fb.get(rel))
                        for key in _ounion([list(a), list(b)]):
                            va, vb = a.get(key, ("", ""))[0], b.get(key, ("", ""))[0]
                            if va != vb and _canon(va) != _canon(vb):
                                ch.append([P((b.get(key) or a.get(key))[1]), P(va), P(vb)])
                    if ch:
                        hist.append([s.get("t") or "", di, P(s.get("report") or ""), ch[:max_changes], max(0, len(ch) - max_changes)])
                prev = s
        hist.sort(key=lambda x: x[0], reverse=True)
        rows_ix = []
        for s, di in snaps_t:
            lot, sr = lot_sr(s)
            rows_ix.append([s.get("t") or "", devs[di], s.get("report") or "", lot, sr, vidx[vkey(s)]])
        body = {"pool": pool, "d": devs, "l": [[latest[d].get("t") or "", P(latest[d].get("report") or ""), latest_v[di]] for di, d in enumerate(devs)],
                "nv": len(vfiles), "g": groups, "h": hist}
        job = max((s for d in devs for s in per_dev[d]), key=lambda s: s.get("t") or "")["job"]   # 표시 이름 = 가장 최근 스캔의 원문
        entry = {"j": job, "n": len(devs), "t": max((latest[d].get("t") or "") for d in devs), "c": len(rows_ix), "z": _pack(body)}
        jobs_out.append(entry)
        ji = len(jobs_out) - 1
        ix_rows.extend([r[0], IP(r[1]), ji, IP(r[2]), IP(r[3]), IP(r[4]), r[5]] for r in rows_ix)
        if job_memo is not None:
            job_memo[mkey] = (entry, rows_ix)
    ix_rows.sort(key=lambda r: (r[0], r[1], r[2]))
    return {"v": 3, "jobs": jobs_out, "ix": _pack({"pool": ix_pool, "s": ix_rows})}
