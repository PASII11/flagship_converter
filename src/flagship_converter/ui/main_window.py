"""Главное окно: топ-бар с навигацией и стек страниц."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from flagship_converter.core.engine import ConversionEngine
from flagship_converter.core.fit import FIT_ASK, parse_size_text
from flagship_converter.core.update_checker import RELEASES_PAGE_URL, UpdateChecker
from flagship_converter.i18n import set_language, t
from flagship_converter.ui import theme
from flagship_converter.ui.encoder_registry import EncoderRegistry
from flagship_converter.ui.pages.converter_page import ConverterPage
from flagship_converter.ui.pages.presets_page import PresetsPage
from flagship_converter.ui.pages.settings_page import SettingsPage
from flagship_converter.ui.presets import PresetStore
from flagship_converter.ui.settings import AppSettings
from flagship_converter.ui.widgets.drop_overlay import DropOverlay
from flagship_converter.ui.widgets.size_input import INVALID_SIZE_MESSAGE

_NAV_TITLES = ("Конвертер", "Пресеты", "Настройки")
FIT_BATCH_DELAY_MS = 400
_THEME_CYCLE = {"system": "light", "light": "dark", "dark": "system"}
_THEME_TITLES = {
    "system": "Тема: Системная",
    "light": "Тема: Светлая",
    "dark": "Тема: Тёмная",
}


class MainWindow(QMainWindow):
    def __init__(
        self,
        settings: AppSettings | None = None,
        store: PresetStore | None = None,
        engine: ConversionEngine | None = None,
        encoders: EncoderRegistry | None = None,
        check_updates: bool = True,
    ) -> None:
        super().__init__()
        self.setWindowTitle("Flagship File Converter")
        self.setMinimumSize(1080, 720)
        self.setAcceptDrops(True)

        self._settings = settings or AppSettings()
        self._store = store or PresetStore()
        self._engine = engine or ConversionEngine(max_workers=self._settings.max_workers or None)
        self._encoders = encoders or EncoderRegistry()
        set_language(self._settings.language)
        theme.set_theme_mode(self._settings.theme_mode)

        self._build_ui()
        self._fit_batch: dict[int, list[str]] = {}
        self._fit_batch_timer = QTimer(self)
        self._fit_batch_timer.setSingleShot(True)
        self._fit_batch_timer.setInterval(FIT_BATCH_DELAY_MS)
        self._fit_batch_timer.timeout.connect(self._flush_fit_batch)
        self._asking_fit_size = False
        self._overlay = DropOverlay(self)
        self._settings.changed.connect(self._on_settings_changed)
        self._connect_system_theme_listener()
        self._apply_theme()
        self._encoders.start()

        self._update_checker: UpdateChecker | None = None
        self._update_started = False
        if check_updates:
            self._update_checker = UpdateChecker(self)
            self._update_checker.update_available.connect(self._show_update_button)
            self._maybe_start_update_check()

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        col = QVBoxLayout(root)
        col.setContentsMargins(
            theme.SPACING["xl"], theme.SPACING["lg"],
            theme.SPACING["xl"], theme.SPACING["lg"],
        )
        col.setSpacing(theme.SPACING["lg"])

        top = QWidget()
        top.setFixedHeight(52)
        bar = QHBoxLayout(top)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(theme.SPACING["md"])

        self._brand_mark = QLabel("F")
        self._brand_mark.setFixedSize(24, 24)
        self._brand_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._brand_title = QLabel("Flagship")
        bar.addWidget(self._brand_mark)
        bar.addWidget(self._brand_title)
        bar.addStretch()

        self._nav_buttons: list[QPushButton] = []
        for index, title in enumerate(_NAV_TITLES):
            btn = QPushButton(t(title))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(34)
            btn.clicked.connect(lambda _=False, i=index: self._go(i))
            self._nav_buttons.append(btn)
            bar.addWidget(btn)
        bar.addStretch()

        self._update_tag: str | None = None
        self._update_btn = QPushButton()
        self._update_btn.setFixedHeight(34)
        self._update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._update_btn.clicked.connect(self._open_releases_page)
        self._update_btn.hide()
        bar.addWidget(self._update_btn)

        self._theme_btn = QPushButton()
        self._theme_btn.setFixedHeight(34)
        self._theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._theme_btn.setToolTip(t("Переключить тему"))
        self._theme_btn.clicked.connect(self._cycle_theme)
        bar.addWidget(self._theme_btn)
        col.addWidget(top)

        self._converter = ConverterPage(
            self._engine, self._settings, self._store, self._encoders
        )
        self._presets_page = PresetsPage(self._store, self._encoders)
        self._settings_page = SettingsPage(self._settings, self._encoders)
        self._presets_page.apply_requested.connect(self._apply_preset_and_go)

        self._stack = QStackedWidget()
        self._stack.addWidget(self._converter)
        self._stack.addWidget(self._presets_page)
        self._stack.addWidget(self._settings_page)
        col.addWidget(self._stack, stretch=1)


    def _go(self, index: int) -> None:
        self._stack.setCurrentIndex(index)
        self._style_nav()

    def _cycle_theme(self) -> None:
        self._settings.theme_mode = _THEME_CYCLE.get(
            self._settings.theme_mode, "system"
        )

    def _maybe_start_update_check(self) -> None:
        """Одна проверка за сессию и только при включённой настройке."""
        if self._update_checker is None or self._update_started:
            return
        if not self._settings.check_updates:
            return
        self._update_started = True
        self._update_checker.start()

    def _show_update_button(self, tag: str) -> None:
        self._update_tag = tag
        self._update_btn.setText(
            t("Доступно обновление {version}").format(version=tag)
        )
        self._update_btn.setStyleSheet(theme.primary_button_qss(theme.palette()))
        self._update_btn.show()

    def _open_releases_page(self) -> None:
        QDesktopServices.openUrl(QUrl(RELEASES_PAGE_URL))

    def _apply_preset_and_go(self, preset_id: str) -> None:
        self._converter.apply_preset_by_id(preset_id)
        self._converter._command_bar.set_presets(
            self._store.presets(), preset_id
        )
        self._go(0)

    def _on_settings_changed(self) -> None:
        set_language(self._settings.language)
        theme.set_theme_mode(self._settings.theme_mode)
        self._apply_theme()
        self._retranslate()
        self._engine.set_max_workers(self._settings.max_workers or None)
        if self._settings.check_updates:
            self._maybe_start_update_check()
        else:
            self._update_btn.hide()

    def _connect_system_theme_listener(self) -> None:
        qapp = QApplication.instance()
        if qapp is None:
            return
        signal = getattr(qapp.styleHints(), "colorSchemeChanged", None)
        if signal is not None:
            signal.connect(lambda _s: self._apply_theme_if_system())

    def _apply_theme_if_system(self) -> None:
        if theme.theme_mode() == theme.ThemeMode.SYSTEM:
            self._apply_theme()

    def _apply_theme(self) -> None:
        p = theme.palette()
        qapp = QApplication.instance()
        if qapp is not None:
            qapp.setStyleSheet(theme.app_qss(p))
        self.centralWidget().setStyleSheet(theme.root_qss(p))
        self._brand_mark.setStyleSheet(
            f"color: #FFFFFF; background-color: {p.accent};"
            "border-radius: 6px; font-size: 13px; font-weight: 700;"
        )
        self._brand_title.setStyleSheet(theme.text_style(p.text_primary, 13, 600))
        self._theme_btn.setText(
            t(_THEME_TITLES.get(self._settings.theme_mode, "Тема"))
        )
        self._theme_btn.setStyleSheet(theme.secondary_button_qss(p))
        self._update_btn.setStyleSheet(theme.primary_button_qss(p))
        self._style_nav()
        self._converter.apply_theme(p)
        self._presets_page.apply_theme(p)
        self._settings_page.apply_theme(p)

    def _retranslate(self) -> None:
        for index, btn in enumerate(self._nav_buttons):
            btn.setText(t(_NAV_TITLES[index]))
        self._theme_btn.setToolTip(t("Переключить тему"))
        if self._update_tag is not None:
            self._update_btn.setText(
                t("Доступно обновление {version}").format(version=self._update_tag)
            )
        self._converter.retranslate()
        self._presets_page.retranslate()
        self._settings_page.retranslate()

    def _style_nav(self) -> None:
        p = theme.palette()
        current = self._stack.currentIndex()
        for index, btn in enumerate(self._nav_buttons):
            btn.setStyleSheet(theme.nav_button_qss(index == current, p))

    def add_files_from_cli(self, paths: list[str]) -> None:
        """Файлы из контекстного меню/argv: в очередь и на передний план."""
        if paths and not self._converter.is_converting:
            self._converter.add_files(paths)
            self._go(0)
        self._bring_to_front()

    def fit_files_from_cli(self, paths: list[str], fit_size: int) -> None:
        if not paths:
            return
        self._go(0)
        self._bring_to_front()
        self._fit_batch.setdefault(fit_size, []).extend(paths)
        self._fit_batch_timer.start()

    def _flush_fit_batch(self) -> None:
        if self._asking_fit_size:
            return
        pending, self._fit_batch = self._fit_batch, {}
        for size, paths in pending.items():
            limit = self._ask_fit_size(paths) if size == FIT_ASK else size
            if limit is not None:
                self._converter.start_fit(list(dict.fromkeys(paths)), limit)
        if self._fit_batch:
            self._fit_batch_timer.start()

    def _ask_fit_size(self, paths: list[str]) -> int | None:
        self._asking_fit_size = True
        try:
            while True:
                title = t("Сжать до")
                text, accepted = QInputDialog.getText(
                    self, title, t("Размер, например 10 МБ или 500 КБ")
                )
                if not accepted:
                    self._fit_batch.pop(FIT_ASK, None)
                    return None
                if (limit := parse_size_text(text)) is not None:
                    paths.extend(self._fit_batch.pop(FIT_ASK, []))
                    return limit
                QMessageBox.warning(self, title, t(INVALID_SIZE_MESSAGE))
        finally:
            self._asking_fit_size = False

    def _bring_to_front(self) -> None:
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            text = (
                t("Дождитесь завершения текущей конвертации")
                if self._converter.is_converting
                else t("Отпустите, чтобы добавить файлы")
            )
            self._overlay.show_overlay(text)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event: object) -> None:
        self._overlay.hide_overlay()

    def dropEvent(self, event: QDropEvent) -> None:
        self._overlay.hide_overlay()
        if self._converter.is_converting:
            event.ignore()
            return
        paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]
        if paths:
            self._converter.add_files(paths)
            self._go(0)
        event.acceptProposedAction()

    def resizeEvent(self, event: object) -> None:
        super().resizeEvent(event)
        if self._overlay.isVisible():
            self._overlay.setGeometry(self.rect())
