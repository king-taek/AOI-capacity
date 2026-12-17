"""수집 진행 6단계 표(12/17, 개편안 B 발전판) — 수집 코어가 보내는 단계 글자(`progress(done, total, phase)`)를 6단계 중 하나로.

단계: 0 장비 목록 확인 · 1 새 Report 찾기 · 2 Report 읽기 · 3 캐시 저장 · 4 결과 정리 · 5 화면 만들기.
단계 글자는 ko.py 의 COLLECT_PHASE_* 를 채운 것이라, 각 문구의 고정된 조각(채울 자리 `{…}` 를 뺀 가장 긴 부분)이
들어 있는지로 가린다. 모르는 글자(빈칸 채우기 · 파라미터 등 중간에 끼는 일)는 None — 표는 그대로 둔다.
Qt 를 쓰지 않는다(빠른 테스트에서 바로 확인).
"""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

from .. import i18n

K = i18n.KO


def labels() -> Tuple[str, ...]:
    return (K.PROGRESS_STEP_DEVICES, K.PROGRESS_STEP_FIND, K.PROGRESS_STEP_READ,
            K.PROGRESS_STEP_SAVE, K.PROGRESS_STEP_ROWS, K.PROGRESS_STEP_WRITE)


def _fixed(text: str) -> str:
    """'{device} · 새 Report 찾는 중 ({i}/{n}대)' → ' · 새 Report 찾는 중 (' — 채울 자리를 뺀 가장 긴 조각(앞뒤 공백은 남김)."""
    parts = [p for p in re.split(r"\{[^}]*\}", text) if p.strip()]
    return max(parts, key=len) if parts else ""


def _table() -> List[Tuple[str, int]]:
    rows = [
        (K.COLLECT_PHASE_DEVICES, 0),
        (K.COLLECT_PHASE_LIST_FMT, 1),
        (K.COLLECT_PHASE_PARSE_FMT, 2), (K.COLLECT_PHASE_RETRY_FMT, 2), (K.COLLECT_PHASE_RDL_FMT, 2), (K.COLLECT_PHASE_KLA, 2),
        (K.COLLECT_PHASE_RETENTION, 3), (K.COLLECT_PHASE_SAVE, 3),
        (K.COLLECT_PHASE_ROWS, 4),
        (K.COLLECT_PHASE_WRITE, 5), (K.COLLECT_PHASE_PUBLISH_FMT, 5), (K.HTML_ONLY_REDERIVE, 5),
    ]
    out = []
    for text, idx in rows:
        head = text.partition("\n")[0]
        frag = _fixed(head)
        if frag:
            out.append((frag, idx))
    out.sort(key=lambda r: -len(r[0]))                 # 긴 조각부터 — 짧은 조각이 긴 문구 안에 들어 있어도 헷갈리지 않게
    return out


def step_of(phase: str) -> Optional[int]:
    """단계 글자 → 0~5, 모르면 None. 줄바꿈 뒤(파일 이름)는 보지 않는다."""
    head = (phase or "").partition("\n")[0]
    if not head:
        return None
    if head == K.COLLECT_PHASE_DONE:
        return 5
    for frag, idx in _table():
        if frag in head:
            return idx
    return None


def advance(current: int, phase: str) -> int:
    """앞으로만 간다 — 늦게 온 앞 단계 글자가 표를 되돌리지 않게. 시작 전은 -1."""
    got = step_of(phase)
    return current if got is None else max(current, got)
