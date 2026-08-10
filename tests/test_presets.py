"""PresetStore: CRUD и JSON-персистентность."""
import json
from pathlib import Path

from flagship_converter.ui.presets import BUILTIN_PRESETS, Preset, PresetStore


def test_no_builtin_presets(tmp_path: Path):
    assert BUILTIN_PRESETS == []
    store = PresetStore(tmp_path / "presets.json")
    assert store.presets() == []


def test_add_persists_and_reloads(tmp_path: Path):
    path = tmp_path / "presets.json"
    store = PresetStore(path)
    preset = Preset(
        id="u1", name="Мой", builtin=False,
        formats={"image": "png", "audio": "wav", "video": "mkv", "doc": "md"},
    )
    store.add(preset)
    assert path.exists()

    store2 = PresetStore(path)
    loaded = store2.get("u1")
    assert loaded is not None
    assert loaded.name == "Мой"
    assert loaded.formats["image"] == "png"


def test_delete_user_preset(tmp_path: Path):
    store = PresetStore(tmp_path / "presets.json")
    store.add(Preset(id="u2", name="X", builtin=False, formats={"image": "jpg"}))
    store.delete("u2")
    assert store.get("u2") is None
    store.delete("missing")
    assert store.presets() == []


def test_duplicate_user_preset(tmp_path: Path):
    store = PresetStore(tmp_path / "presets.json")
    store.add(Preset(id="u3", name="Base", builtin=False, formats={"image": "png"}))
    copy = store.duplicate("u3")
    assert copy.builtin is False
    assert copy.id != "u3"
    assert copy.name == "Base (копия)"
    assert store.get(copy.id) is not None


def test_corrupt_file_degrades_silently(tmp_path: Path):
    path = tmp_path / "presets.json"
    path.write_text("{broken json", encoding="utf-8")
    store = PresetStore(path)
    assert store.presets() == []


def test_legacy_video_codec_text_is_migrated_on_load(tmp_path: Path):
    path = tmp_path / "presets.json"
    path.write_text(
        json.dumps({
            "version": 1,
            "presets": [{
                "id": "u1", "name": "Video", "formats": {"video": "mp4"},
                "image_quality": 85, "audio_bitrate": "192k",
                "video_bitrate": "2.5M", "video_codec": "NVIDIA (NVENC)",
            }],
        }),
        encoding="utf-8",
    )
    store = PresetStore(path)
    loaded = store.get("u1")
    assert loaded is not None
    # Старые значения бэкенда теперь интерпретируются как ускорение
    assert loaded.video_codec == "h264"
    assert loaded.video_accel == "nvidia"


def test_legacy_backend_id_splits_into_codec_and_accel(tmp_path: Path):
    path = tmp_path / "presets.json"
    path.write_text(
        json.dumps({
            "version": 1,
            "presets": [{
                "id": "u2", "name": "Video", "formats": {"video": "mp4"},
                "image_quality": 85, "audio_bitrate": "192k",
                "video_bitrate": "2.5M", "video_codec": "amd",
            }],
        }),
        encoding="utf-8",
    )
    store = PresetStore(path)
    loaded = store.get("u2")
    # Старое значение "amd" (бэкенд) теперь интерпретируется как ускорение
    assert loaded.video_codec == "h264"
    assert loaded.video_accel == "amd"


def test_preset_has_accel_default():
    p = Preset(id="x", name="X", builtin=False)
    assert p.video_codec == "h264"
    assert p.video_accel == "cpu"
