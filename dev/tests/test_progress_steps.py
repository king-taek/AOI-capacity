"""12/17 수집 진행 6단계 표 — 수집 코어의 단계 글자 → 6단계(ui/progress_steps). Qt 없이 도는 빠른 시험."""
from aoi_capacity import i18n
from aoi_capacity.ui import progress_steps as ps

K = i18n.KO


def test_labels_are_the_six_steps_in_order():
    assert ps.labels() == ("장비 목록 확인", "새 Report 찾기", "Report 읽기", "캐시 저장", "결과 정리", "화면 만들기")


def test_every_collect_phase_maps_to_its_step():
    cases = [
        (K.COLLECT_PHASE_DEVICES, 0),
        (K.COLLECT_PHASE_LIST_FMT.format(device="AOI-7", i=3, n=41), 1),
        (K.COLLECT_PHASE_PARSE_FMT.format(device="AOI-7", name="LOT1_W01.csv"), 2),
        (K.COLLECT_PHASE_RETRY_FMT.format(device="AOI-7", name="LOT1_W01.csv"), 2),
        (K.COLLECT_PHASE_RDL_FMT.format(device="AOI-7"), 2),
        (K.COLLECT_PHASE_KLA, 2),
        (K.COLLECT_PHASE_RETENTION, 3),
        (K.COLLECT_PHASE_SAVE, 3),
        (K.COLLECT_PHASE_ROWS, 4),
        (K.COLLECT_PHASE_WRITE, 5),
        (K.COLLECT_PHASE_PUBLISH_FMT.format(i=1, n=2, what="LOT"), 5),
        (K.COLLECT_PHASE_DONE, 5),
    ]
    for phase, want in cases:
        assert ps.step_of(phase) == want, phase


def test_unknown_or_empty_phase_keeps_the_table_and_it_only_moves_forward():
    assert ps.step_of("") is None and ps.step_of("모르는 단계") is None
    assert ps.advance(-1, "모르는 단계") == -1
    assert ps.advance(2, K.COLLECT_PHASE_DEVICES) == 2          # 늦게 온 앞 단계 글자는 되돌리지 않는다
    assert ps.advance(2, K.COLLECT_PHASE_SAVE) == 3
