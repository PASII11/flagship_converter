"""Генерация реестрового фрагмента контекстного меню Проводника."""
from pathlib import Path

from flagship_converter.core.engine import ConversionEngine
from flagship_converter.shell_menu import (
    render_registry_iss,
    supported_extensions,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
FRAGMENT = REPO_ROOT / "packaging" / "registry_extensions.iss"


def test_supported_extensions_match_engine():
    engine_exts = ConversionEngine().supported_input_extensions()
    assert set(supported_extensions()) == engine_exts


def test_supported_extensions_sorted_unique():
    exts = supported_extensions()
    assert exts == sorted(set(exts))


def test_render_includes_file_association_and_command():
    text = render_registry_iss([".jpg", ".mp4"])
    assert (
        r'Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\FlagshipConvert"'
        in text
    )
    assert (
        r'Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\FlagshipConvert\command"'
        in text
    )
    assert '"%1"' in text
    assert "{cm:ConvertWithFlagship}" in text
    assert "uninsdeletekey" in text


def test_render_includes_directory_entry():
    text = render_registry_iss([".jpg"])
    assert r'Subkey: "Software\Classes\Directory\shell\FlagshipConvert"' in text


def test_committed_fragment_is_current():
    expected = render_registry_iss(supported_extensions())
    actual = FRAGMENT.read_text(encoding="utf-8")
    assert actual == expected, "Перегенерируйте packaging/registry_extensions.iss"
