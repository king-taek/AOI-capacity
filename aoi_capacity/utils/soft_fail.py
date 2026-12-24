"""막지 않고 넘기되, 세고 알리는 공통 장치(12/16, 개선점 RC3).

예전에는 "시작을 막지 않으려고" `except …: pass` 로 넘긴 곳에서 무엇이 실패했는지 아무도 몰랐다
(장비 목록 덧붙이기 · 업데이트 뒤 옛 폴더 정리 · 파라미터 파일 읽기 등). 이제 그런 곳은 ::

    except OSError as e:
        soft_fail("params.read_file", e)

로 바꾼다. 흐름은 그대로 이어지고(예외를 다시 던지지 않는다), 대신
① `app.log` 에 WARNING 한 줄(→ '한 번에 담기' zip 에도 들어간다) ② 아직 알리지 않은 건수를 센다.
수집 워커가 수집 끝에 `drain()` 으로 꺼내 수집 결과 알림에 '막지 않고 넘긴 문제 n건' 을 붙인다(처음엔 숫자만).

`where` 는 코드 위치를 가리키는 ASCII 이름(사용자 문구가 아니다 — 문구는 ko.py, CLAUDE.md 규칙 8).
같은 `where` 가 여러 번 나도 로그는 `LOG_PER_WHERE` 번까지만 남겨 로그가 넘치지 않게 한다.
스레드에서 불러도 된다(잠금). 표준 라이브러리만 쓴다 — 이 함수 자체가 실패해 원래 흐름을 막는 일은 없어야 한다.
"""
from __future__ import annotations

import logging
import threading
from collections import Counter
from typing import Dict, Optional

_log = logging.getLogger("aoi.soft_fail")
_lock = threading.Lock()
_pending: Counter = Counter()      # 아직 알리지 않은 건수(where → n)
_logged: Counter = Counter()       # 지금까지 로그에 남긴 줄 수(where → n)

#: 같은 위치의 실패를 로그에 남기는 최대 줄 수 — 그 뒤로는 세기만 한다(Wafer 마다 나는 실패가 로그를 덮지 않게).
LOG_PER_WHERE = 5


def soft_fail(where: str, err: Optional[BaseException] = None, detail: str = "") -> None:
    """실패를 기록하고 센다. 흐름은 막지 않는다 — 부르는 쪽은 예전처럼 다음 줄로 이어 간다."""
    try:
        key = str(where or "unknown")
        with _lock:
            _pending[key] += 1
            _logged[key] += 1
            nth = _logged[key]
        if nth <= LOG_PER_WHERE:
            what = f"{type(err).__name__}: {err}" if err is not None else ""
            more = f" · {detail}" if detail else ""
            tail = " (이후 같은 위치는 세기만 함)" if nth == LOG_PER_WHERE else ""
            _log.warning("막지 않고 넘김 where=%s · %s%s%s", key, what, more, tail)
    except Exception:  # noqa: BLE001 — 알리는 장치가 원래 흐름을 막으면 안 된다(이 한 곳만 그냥 넘긴다)
        pass


def pending() -> Dict[str, int]:
    """아직 알리지 않은 건수(복사본)."""
    with _lock:
        return dict(_pending)


def drain() -> Dict[str, int]:
    """아직 알리지 않은 건수를 꺼내고 비운다 — 수집 결과 알림이 한 번만 보이게."""
    with _lock:
        out = dict(_pending)
        _pending.clear()
        return out


def _reset_for_tests() -> None:
    with _lock:
        _pending.clear()
        _logged.clear()
