"""SettingsPage: двусторонняя связь с AppSettings."""
import pytest
from PySide6.QtCore import QCoreApplication, QSettings
from PySide6.QtWidgets import QApplication

from flagship_converter.ui.pages.settings_page import SettingsPage
from flagship_converter.ui.settings import AppSettings


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def settings():
    QCoreApplication.setOrganizationName("FlagshipTest")
    qs = QSettings("FlagshipTest", "SettingsPageTests")
    qs.clear()
    return AppSettings(qs)


def test_widgets_reflect_settings(app, settings, encoders):
    settings.theme_mode = "dark"
    settings.max_workers = 4
    settings.overwrite = True
    page = SettingsPage(settings, encoders)
    assert page._theme_box.currentData() == "dark"
    assert page._workers_box.currentData() == 4
    assert page._conflict_box.currentData() is True


def test_changing_widgets_updates_settings(app, settings, encoders):
    page = SettingsPage(settings, encoders)
    page._theme_box.setCurrentIndex(page._theme_box.findData("light"))
    assert settings.theme_mode == "light"
    page._workers_box.setCurrentIndex(page._workers_box.findData(2))
    assert settings.max_workers == 2
    page._output_mode_box.setCurrentIndex(
        page._output_mode_box.findData("fixed")
    )
    assert settings.output_mode == "fixed"


def test_pages_stay_in_sync_via_settings_changed(app, settings, encoders):
    page_a = SettingsPage(settings, encoders)
    page_b = SettingsPage(settings, encoders)
    page_a._theme_box.setCurrentIndex(page_a._theme_box.findData("dark"))
    assert page_b._theme_box.currentData() == "dark"


def test_language_box_reflects_and_updates_settings(app, settings, encoders):
    settings.language = "en"
    page = SettingsPage(settings, encoders)
    assert page._language_box.currentData() == "en"
    page._language_box.setCurrentIndex(page._language_box.findData("ru"))
    assert settings.language == "ru"


def test_codec_box_uses_ids(app, settings, encoders):
    page = SettingsPage(settings, encoders)
    assert page._codec_box.currentData() == "h264"
    page._codec_box.setCurrentIndex(page._codec_box.findData("h265"))
    assert settings.default_video_codec == "h265"


def test_accel_box_lists_only_working_and_writes_settings(app, settings, encoders):
    """Комбо ускорения по умолчанию показывает только рабочие пары для кодека."""
    page = SettingsPage(settings, encoders)
    # encoders-фикстура: h264 работает на cpu и amd, но не на nvidia/intel.
    items = [page._accel_box.itemData(i) for i in range(page._accel_box.count())]
    assert items == ["cpu", "amd"]
    page._accel_box.setCurrentIndex(page._accel_box.findData("amd"))
    assert settings.default_video_accel == "amd"


def test_accel_box_follows_codec_choice(app, settings, encoders):
    page = SettingsPage(settings, encoders)
    page._codec_box.setCurrentIndex(page._codec_box.findData("av1"))
    # encoders-фикстура: av1 работает только на cpu.
    items = [page._accel_box.itemData(i) for i in range(page._accel_box.count())]
    assert items == ["cpu"]


def test_retranslate_updates_labels(app, settings, encoders):
    from flagship_converter import i18n

    page = SettingsPage(settings, encoders)
    i18n.set_language("en")
    page.retranslate()
    assert page._title.text() == "Settings"
    assert page._language_label.text() == "Language"
    assert page._codec_box.itemText(0) == "H.264"
    assert page._accel_label.text() == "Default acceleration"


def test_updates_checkbox_reflects_setting(app, settings, encoders):
    settings.check_updates = False
    page = SettingsPage(settings, encoders)
    assert page._updates_box.isChecked() is False


def test_updates_checkbox_writes_setting(app, settings, encoders):
    page = SettingsPage(settings, encoders)
    page._updates_box.setChecked(False)
    assert settings.check_updates is False
    page._updates_box.setChecked(True)
    assert settings.check_updates is True


def test_updates_label_retranslates(app, settings, encoders):
    from flagship_converter import i18n

    page = SettingsPage(settings, encoders)
    i18n.set_language("en")
    page.retranslate()
    assert page._updates_label.text() == "Check for updates"
