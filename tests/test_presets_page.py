"""PresetsPage: карточки, редактор, сигнал применения."""
import pytest
from PySide6.QtWidgets import QApplication

from flagship_converter.ui.pages.presets_page import PresetsPage
from flagship_converter.ui.presets import PresetStore


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_no_cards_initially(app, tmp_path, encoders):
    page = PresetsPage(PresetStore(tmp_path / "p.json"), encoders)
    assert len(page._cards) == 0


def test_new_preset_via_editor(app, tmp_path, encoders):
    store = PresetStore(tmp_path / "p.json")
    page = PresetsPage(store, encoders)
    page._start_new()
    page._name_edit.setText("Тестовый")
    page._save_editor()
    assert any(p.name == "Тестовый" for p in store.user_presets())
    assert len(page._cards) == 1


def test_editor_saves_only_configured_types(app, tmp_path, encoders):
    store = PresetStore(tmp_path / "p.json")
    page = PresetsPage(store, encoders)
    page._start_new()
    page._name_edit.setText("Только картинки")
    page._fmt_box.setCurrentText("webp")
    page._save_editor()
    preset = store.user_presets()[0]
    assert preset.formats == {"image": "webp"}


def test_editor_persists_custom_size_and_auto(app, tmp_path, encoders):
    path = tmp_path / "p.json"
    store = PresetStore(path)
    page = PresetsPage(store, encoders)
    page._start_new()
    assert page._fmt_box.findData("auto") == -1
    page._size_box.setCurrentIndex(page._size_box.findData(-1))
    page._size_edit.setText("500 КБ")
    page._fmt_box.setCurrentIndex(page._fmt_box.findData("auto"))
    page._save_editor()
    preset = PresetStore(path).user_presets()[0]
    assert preset.target_size_bytes == 500_000
    assert preset.formats == {"image": "auto"}


def test_apply_signal(app, tmp_path, encoders):
    page = PresetsPage(PresetStore(tmp_path / "p.json"), encoders)
    got: list[str] = []
    page.apply_requested.connect(got.append)
    page._on_apply("p1")
    assert got == ["p1"]


def test_codec_and_accel_stored_as_ids(app, tmp_path, encoders):
    store = PresetStore(tmp_path / "p.json")
    page = PresetsPage(store, encoders)
    page._start_new()
    page._name_edit.setText("Видео пресет")
    page._cat_box.setCurrentIndex(page._cat_box.findData("video"))
    page._fmt_box.setCurrentText("mp4")
    page._codec.setCurrentIndex(page._codec.findData("h265"))
    page._accel.setCurrentIndex(page._accel.findData("amd"))
    page._save_editor()
    preset = store.user_presets()[0]
    assert preset.video_codec == "h265"
    assert preset.video_accel == "amd"


def test_accel_combo_filtered_by_codec(app, tmp_path, encoders):
    """Комбо ускорения в редакторе показывает только рабочие пары для кодека."""
    store = PresetStore(tmp_path / "p.json")
    page = PresetsPage(store, encoders)
    page._start_new()
    # encoders-фикстура: av1 работает только на cpu, в отличие от h264/h265.
    page._codec.setCurrentIndex(page._codec.findData("av1"))
    items = [page._accel.itemData(i) for i in range(page._accel.count())]
    assert items == ["cpu"]


def test_editing_legacy_preset_resolves_accel_to_working(app, tmp_path, encoders):
    """Старый пресет с недоступным на этой машине ускорением откатывается на cpu."""
    from flagship_converter.ui.presets import Preset

    store = PresetStore(tmp_path / "p.json")
    store.add(Preset(
        id="legacy", name="Legacy", builtin=False,
        formats={"video": "mp4"}, video_codec="h264", video_accel="nvidia",
    ))
    page = PresetsPage(store, encoders)
    page._start_edit("legacy")
    assert page._accel.currentData() == "cpu"


def test_retranslate_updates_editor_and_cards(app, tmp_path, encoders):
    from flagship_converter import i18n

    store = PresetStore(tmp_path / "p.json")
    page = PresetsPage(store, encoders)
    page._start_new()
    page._name_edit.setText("Демо")
    page._save_editor()
    i18n.set_language("en")
    page.retranslate()
    assert page._title.text() == "Presets"
    assert page._save_btn.text() == "Save"
