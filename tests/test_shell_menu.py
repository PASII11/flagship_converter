"""Генерация реестрового фрагмента контекстного меню Проводника."""
from pathlib import Path

from flagship_converter.core.engine import ConversionEngine
from flagship_converter.shell_menu import (
    fit_extensions,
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


def test_fit_menu_has_fixed_and_custom_limits_for_files_and_directories():
    fragment = render_registry_iss([".wav", ".gif", ".md"])
    assert ".gif" not in fit_extensions() and ".md" not in fit_extensions()
    base = r"Software\Classes\SystemFileAssociations\.wav\shell\FlagshipFit"
    assert f'Subkey: "{base}\\shell\\a10\\command"' in fragment
    assert r"Software\Classes\Directory\shell\FlagshipFit" in fragment
    assert '--fit-size=10000000 ""%1""' in fragment
    assert '--fit-size=ask ""%1""' in fragment
    assert r".md\shell\FlagshipFit" not in fragment


def test_committed_fragment_is_current():
    expected = render_registry_iss(supported_extensions())
    actual = FRAGMENT.read_text(encoding="utf-8")
    assert actual == expected, "Перегенерируйте packaging/registry_extensions.iss"
