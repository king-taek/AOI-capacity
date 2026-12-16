"""상단 바 — 결과 HTML 의 `.hdr` 와 같은 모양(9/23): 브랜드(파란 막대 + 이름) · 내비 탭 · 오른쪽에 마지막 수집 시각.

예전의 왼쪽 사이드바를 대신한다. 공개 API(`keys` · `set_current` · `current` · `set_status` · `current_changed`)는 그대로다."""
from __future__ import annotations

from typing import Iterable, Tuple

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget

from ... import i18n
from ...utils import paths


def _repolish(w: QWidget) -> None:
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


# 수집 전용 프로그램 — 결과 화면(가동률·Error·추이)은 생성된 HTML 파일 쪽에 있다.
NAV_ITEMS: Tuple[Tuple[str, str, str], ...] = (
    ("collect", i18n.KO.NAV_COLLECT, i18n.KO.NAV_COLLECT_SUB),
    ("devices", i18n.KO.NAV_DEVICES, i18n.KO.NAV_DEVICES_SUB),
)


class NavBar(QWidget):
    current_changed = pyqtSignal(str)
    update_clicked = pyqtSignal()        # 10/24: 실행 중 확인으로 찾은 새 버전 알림을 눌렀다

    def __init__(self, parent: QWidget | None = None, items: Iterable[Tuple[str, str, str]] = NAV_ITEMS):
        super().__init__(parent)
        self.setProperty("role", "top")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(58)
        self._items: dict[str, QPushButton] = {}
        self._current = ""
        lay = QHBoxLayout(self)
        lay.setContentsMargins(24, 0, 24, 0)
        lay.setSpacing(16)
        logo = QLabel(self)
        pix = QPixmap(str(paths.logo_path("logo.png")))
        if pix.isNull():                                   # 아이콘 파일이 없으면 예전 파란 막대
            logo.setProperty("role", "logo")
            logo.setFixedSize(9, 18)
        else:                                              # 결과 화면 머리와 같은 브랜드 표식(겹 링, 10/30) — 22px, logo.png 는 44px(2배) 그림
            logo.setFixedSize(22, 22)
            pm = pix if pix.width() == 44 else pix.scaled(44, 44, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            pm.setDevicePixelRatio(2.0)
            logo.setPixmap(pm)
        brand = QLabel(i18n.KO.APP_BRAND, self)
        brand.setProperty("role", "brand")
        lay.addWidget(logo)
        lay.addSpacing(-7)
        lay.addWidget(brand)
        lay.addSpacing(4)
        nav = QHBoxLayout()
        nav.setSpacing(2)
        for key, title, sub in items:
            b = QPushButton(title, self)
            b.setProperty("role", "nav")
            b.setProperty("current", "false")
            b.setToolTip(sub)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, k=key: self.set_current(k))
            nav.addWidget(b)
            self._items[key] = b
            if key == "devices":                           # 12/16 개편안 B 발전판: '장비 목록' 옆 '문제 n대' — 어느 탭에서든 지난 수집의 문제가 보이게
                self._problem = QPushButton("", self)
                self._problem.setProperty("role", "navBadge")
                self._problem.setCursor(Qt.CursorShape.PointingHandCursor)
                self._problem.setFocusPolicy(Qt.FocusPolicy.TabFocus)
                self._problem.clicked.connect(lambda _c=False: self.set_current("devices"))
                self._problem.hide()
                nav.addSpacing(2)
                nav.addWidget(self._problem, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(nav)
        lay.addStretch(1)
        self._update = QPushButton("", self)
        self._update.setProperty("role", "link")
        self._update.setCursor(Qt.CursorShape.PointingHandCursor)
        self._update.setToolTip(i18n.KO.UPDATE_NAV_TIP)
        self._update.clicked.connect(self.update_clicked.emit)
        self._update.hide()
        lay.addWidget(self._update)
        self._status = QLabel("", self)
        self._status.setProperty("role", "stamp")
        self._status.setToolTip(i18n.KO.CREDIT)
        lay.addWidget(self._status)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def keys(self) -> list[str]:
        return list(self._items)

    def set_current(self, key: str) -> None:
        if key not in self._items:
            return
        changed = key != self._current
        self._current = key
        for k, b in self._items.items():
            b.setProperty("current", "true" if k == key else "false")
            _repolish(b)
        if changed:
            self.current_changed.emit(key)

    def current(self) -> str:
        return self._current

    def set_status(self, text: str) -> None:
        self._status.setText(text)

    def set_problems(self, names) -> None:
        """지난 수집에서 접근 못 한 장비 — 있으면 '장비 목록' 옆에 '문제 n대'(누르면 장비 목록), 없으면 숨긴다."""
        names = [str(n) for n in (names or [])]
        b = getattr(self, "_problem", None)
        if b is None:
            return
        b.setText(i18n.KO.NAV_PROBLEM_FMT.format(n=len(names)))
        b.setToolTip(i18n.KO.NAV_PROBLEM_TIP_FMT.format(names=", ".join(names)) if names else "")
        b.setVisible(bool(names))

    def problem_text(self) -> str:
        b = getattr(self, "_problem", None)
        return "" if b is None or b.isHidden() else b.text()

    def set_update(self, text: str) -> None:
        """새 버전 알림 — 빈 글자면 숨긴다. 창을 띄우지 않는 작은 알림이다(누르면 받을지 묻는다)."""
        self._update.setText(text)
        self._update.setVisible(bool(text))

    def update_text(self) -> str:
        return "" if self._update.isHidden() else self._update.text()
