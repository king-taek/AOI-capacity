"""경로 해석 — 한 질문에 한 함수.

- `_project_root()`   앱 소스 루트(개발: 저장소 루트 / 배포: `app/`).
- `resource_path()`   동봉 리소스(템플릿, 아이콘, 기본 CSV).
- `install_root()`    배포 폴더의 설치 루트(런처 `run_aoi.bat` 이 `AOI_APP_HOME` 로 알려줌). 없으면 None.
- `data_root()`       이 PC 사용자의 데이터 폴더. ★ 절대 `app/` 안이 아니다(업데이트가 `app/` 를 통째로 교체)
                      그리고 절대 NAS 가 아니다.
"""
from __future__ import annotations

import datetime as dt
import os
import shutil
import sys
from pathlib import Path
from typing import Optional

from .. import APP_ID

_MADE_DIRS: set = set()
APP_HOME_ENV = "AOI_APP_HOME"
DATA_HOME_ENV = "AOI_DATA_HOME"
LAUNCHER_BAT = "run_aoi.bat"           # 설치 루트의 런처(exe 런처는 없다 — 회사 보안이 서명 없는 exe 를 지운다)


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _ensure_dir(p: Path) -> Path:
    key = str(p)
    if key not in _MADE_DIRS:
        p.mkdir(parents=True, exist_ok=True)
        _MADE_DIRS.add(key)
    return p


def resource_path(rel: str) -> Path:
    """동봉 리소스. PyInstaller onefile(sys._MEIPASS) → 소스 루트 순."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        cand = Path(base) / rel
        if cand.exists():
            return cand
    return _project_root() / rel


def template_path() -> Path:
    return resource_path("aoi_capacity/ui/assets/template.html")


def default_devices_csv() -> Path:
    return resource_path("aoi_capacity/assets/devices.default.csv")


def logo_path(name: str = "logo.png") -> Path:
    return resource_path(f"aoi_capacity/ui/assets/{name}")


def install_root() -> Optional[Path]:
    """배포 폴더의 설치 루트. 런처 bat 이 준 환경변수가 1순위, 없으면(옛 bat · python 을 직접 띄운 경우)
    `app/` 의 부모에 `run_aoi.bat` 과 python/ 이 있으면 그 폴더."""
    home = os.environ.get(APP_HOME_ENV)
    if home:
        return Path(home)
    root = _project_root().parent
    if (root / LAUNCHER_BAT).is_file() and (root / "python").is_dir():
        return root
    return None


def data_root() -> Path:
    home = os.environ.get(DATA_HOME_ENV)
    if home:
        return _ensure_dir(Path(home))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return _ensure_dir(Path(local) / APP_ID)
    return _ensure_dir(Path.home() / ".aoi_capacity")


def prefs_file() -> Path:
    return data_root() / "prefs.json"


def devices_csv_path() -> Path:
    return data_root() / "devices.csv"


def cache_file() -> Path:
    return data_root() / "aoi_cache.json"


def log_dir() -> Path:
    """날짜별 로그 폴더(12/21) — `logs/app_YYYY-MM-DD.log` 가 하루에 하나."""
    return _ensure_dir(data_root() / "logs")


def log_file(day: Optional[dt.date] = None) -> Path:
    """그날(기본 오늘)의 로그 파일. 이름 규칙은 `utils/logs.py` 와 같다."""
    return log_dir() / f"app_{(day or dt.date.today()):%Y-%m-%d}.log"


def output_dir(configured: str = "") -> Path:
    return Path(configured) if configured else data_root()


def output_html(configured: str = "") -> Path:
    return output_dir(configured) / "AOI_capacity.html"


def ensure_user_files() -> bool:
    """첫 실행: 데이터 폴더에 devices.csv 가 없으면 동봉 예시를 복사한다. 복사했으면 True.
    이미 있으면 KLA 행이 하나도 없을 때만 기본 8대를 덧붙인다(10/5 — KLA 를 같은 수집기로, D73)."""
    dst = devices_csv_path()
    if dst.exists():
        try:
            from .. import devices

            devices.ensure_kla_rows(dst)
            devices.ensure_camtek_rows(dst)
        except Exception as e:  # noqa: BLE001 — 덧붙이기는 편의 기능이라 실패해도 시작을 막지 않는다. 새 장비 줄이 빠질 수 있어 알린다
            from .soft_fail import soft_fail
            soft_fail("paths.devices_csv_append", e)
        return False
    src = default_devices_csv()
    if src.is_file():
        shutil.copyfile(src, dst)
        return True
    return False
