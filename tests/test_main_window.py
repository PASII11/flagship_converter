"""MainWindow: навигация, страницы, тема."""
import pytest
from PySide6.QtCore import QCoreApplication, QSettings
from PySide6.QtWidgets import QApplication, QInputDialog

from flagship_converter.core import update_checker as uc
from flagship_converter.core.engine import ConversionEngine
from flagship_converter.core.fit import FIT_ASK
from flagship_converter.ui import theme
from flagship_converter.ui.main_window import MainWindow
from flagship_converter.ui.presets import PresetStore
from flagship_converter.ui.settings import AppSettings


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def window(app, tmp_path, encoders):
    QCoreApplication.setOrganizationName("FlagshipTest")
    qs = QSettings("FlagshipTest", "MainWindowTests")
    qs.clear()
    return MainWindow(
        settings=AppSettings(qs),
        store=PresetStore(tmp_path / "p.json"),
        engine=ConversionEngine(),
        encoders=encoders,
        check_updates=False,
    )


def test_three_pages_and_nav(window):
    assert window._stack.count() == 3
    assert window._stack.currentIndex() == 0
    window._nav_buttons[2].click()
    assert window._stack.currentIndex() == 2
    window._nav_buttons[0].click()
    assert window._stack.currentIndex() == 0


def test_custom_size_cli_asks_once_for_combined_batch(window, monkeypatch):
    calls = []
    prompts = []

    def get_text(*_args):
        prompts.append(True)
        return "500 КБ", True

    monkeypatch.setattr(QInputDialog, "getText", get_text)
    monkeypatch.setattr(window._converter, "start_fit", lambda *args: calls.append(args))
    window.fit_files_from_cli(["a.wav"], FIT_ASK)
    window.fit_files_from_cli(["b.pdf", "a.wav"], FIT_ASK)
    window._fit_batch_timer.stop()
    window._flush_fit_batch()
    assert prompts == [True]
    assert calls == [(["a.wav", "b.pdf"], 500_000)]


def test_no_status_bar(window):
    from PySide6.QtWidgets import QStatusBar

    # statusBar() создаёт бар лениво; findChild вернёт None, если его не создавали
    assert window.findChild(QStatusBar) is None


def test_theme_change_via_settings(window):
    window._settings.theme_mode = "dark"
    assert theme.theme_mode() == theme.ThemeMode.DARK
    window._settings.theme_mode = "light"
    assert theme.theme_mode() == theme.ThemeMode.LIGHT


def test_language_change_retranslates_nav(window):
    window._settings.language = "en"
    assert window._nav_buttons[0].text() == "Converter"
    assert window._nav_buttons[2].text() == "Settings"
    window._settings.language = "ru"
    assert window._nav_buttons[0].text() == "Конвертер"


def test_update_button_hidden_initially(window):
    assert window._update_btn.isHidden()
    assert window._update_checker is None  # check_updates=False — сети нет


def test_update_button_appears_with_version(window):
    window._show_update_button("v9.9.9")
    assert not window._update_btn.isHidden()
    assert "v9.9.9" in window._update_btn.text()


def test_update_button_opens_releases_page(window, monkeypatch):
    from PySide6.QtGui import QDesktopServices

    from flagship_converter.core.update_checker import RELEASES_PAGE_URL

    opened = []
    monkeypatch.setattr(
        QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True
    )
    window._show_update_button("v9.9.9")
    window._update_btn.click()
    assert opened == [RELEASES_PAGE_URL]


def test_add_files_from_cli_switches_tab(window, tmp_path):
    """add_files_from_cli переключается на вкладку конвертера."""
    file1 = tmp_path / "file.jpg"
    file1.touch()

    # Убедимся, что не на вкладке конвертера
    window._go(2)
    assert window._stack.currentIndex() == 2

    window.add_files_from_cli([str(file1)])

    # Должны быть на вкладке конвертера (0)
    assert window._stack.currentIndex() == 0
    assert window._converter._queue.count() == 1


def test_add_files_from_cli_shows_window(window, tmp_path):
    """add_files_from_cli показывает окно."""
    file1 = tmp_path / "file.jpg"
    file1.touch()

    window.hide()
    assert not window.isVisible()

    window.add_files_from_cli([str(file1)])

    assert window.isVisible()


def test_encoder_registry_wired_to_converter_queue(window, encoders):
    assert window._encoders is encoders
    assert window._converter._queue.working_encoders == encoders.working()


def test_add_files_from_cli_empty_list(window):
    """add_files_from_cli с пустым списком всё равно поднимает окно."""
    window.hide()
    assert not window.isVisible()

    window.add_files_from_cli([])

    assert window.isVisible()


def test_update_check_skipped_when_disabled(app, tmp_path, encoders, monkeypatch):
    calls: list[int] = []
    monkeypatch.setattr(uc.UpdateChecker, "start", lambda self: calls.append(1))
    QCoreApplication.setOrganizationName("FlagshipTest")
    qs = QSettings("FlagshipTest", "MainWindowUpdateSkipTests")
    qs.clear()
    settings = AppSettings(qs)
    settings.check_updates = False
    MainWindow(
        settings=settings,
        store=PresetStore(tmp_path / "p.json"),
        engine=ConversionEngine(),
        encoders=encoders,
        check_updates=True,
    )
    assert calls == []


def test_update_check_runs_once_when_enabled(app, tmp_path, encoders, monkeypatch):
    calls: list[int] = []
    monkeypatch.setattr(uc.UpdateChecker, "start", lambda self: calls.append(1))
    QCoreApplication.setOrganizationName("FlagshipTest")
    qs = QSettings("FlagshipTest", "MainWindowUpdateOnceTests")
    qs.clear()
    settings = AppSettings(qs)
    MainWindow(
        settings=settings,
        store=PresetStore(tmp_path / "p.json"),
        engine=ConversionEngine(),
        encoders=encoders,
        check_updates=True,
    )
    assert calls == [1]
    settings.theme_mode = "dark"  # любое другое изменение настроек
    settings.theme_mode = "light"
    assert calls == [1]  # второй проверки не происходит


def test_disabling_setting_hides_shown_update_button(app, tmp_path, encoders, monkeypatch):
    """Выключение настройки прячет уже показанную кнопку «Доступно обновление»."""
    monkeypatch.setattr(uc.UpdateChecker, "start", lambda self: None)
    QCoreApplication.setOrganizationName("FlagshipTest")
    qs = QSettings("FlagshipTest", "MainWindowUpdateHideTests")
    qs.clear()
    settings = AppSettings(qs)
    win = MainWindow(
        settings=settings,
        store=PresetStore(tmp_path / "p.json"),
        engine=ConversionEngine(),
        encoders=encoders,
        check_updates=True,
    )
    win._show_update_button("v9.9.9")
    assert not win._update_btn.isHidden()
    settings.check_updates = False
    assert win._update_btn.isHidden()


def test_enabling_setting_starts_check(app, tmp_path, encoders, monkeypatch):
    calls: list[int] = []
    monkeypatch.setattr(uc.UpdateChecker, "start", lambda self: calls.append(1))
    QCoreApplication.setOrganizationName("FlagshipTest")
    qs = QSettings("FlagshipTest", "MainWindowUpdateEnableTests")
    qs.clear()
    settings = AppSettings(qs)
    settings.check_updates = False
    MainWindow(
        settings=settings,
        store=PresetStore(tmp_path / "p.json"),
        engine=ConversionEngine(),
        encoders=encoders,
        check_updates=True,
    )
    assert calls == []
    settings.check_updates = True
    assert calls == [1]
