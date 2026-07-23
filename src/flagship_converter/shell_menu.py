"""Генерация реестрового фрагмента для пункта контекстного меню Проводника.

Список расширений берётся из тех же SUPPORTED_INPUT, что и движок, — единый
источник. Фрагмент подключается в installer.iss через #include.
"""
from __future__ import annotations

from flagship_converter.core.converters.audio import SUPPORTED_INPUT as _AUDIO
from flagship_converter.core.converters.document import SUPPORTED_INPUT as _DOC
from flagship_converter.core.converters.image import SUPPORTED_INPUT as _IMAGE
from flagship_converter.core.converters.video import SUPPORTED_INPUT as _VIDEO

MENU_KEY = "FlagshipConvert"
_EXE = r"{app}\FlagshipConverter.exe"


def supported_extensions() -> list[str]:
    """Все поддерживаемые на вход расширения (с точкой), отсортировано."""
    return sorted(_IMAGE | _AUDIO | _VIDEO | _DOC)


def _entry(subkey: str) -> str:
    label = (
        f'Root: HKA; Subkey: "{subkey}"; ValueType: string; '
        f'ValueData: "{{cm:ConvertWithFlagship}}"; Flags: uninsdeletekey'
    )
    icon = (
        f'Root: HKA; Subkey: "{subkey}"; ValueType: string; '
        f'ValueName: "Icon"; ValueData: "{_EXE}"'
    )
    command = (
        f'Root: HKA; Subkey: "{subkey}\\command"; ValueType: string; '
        f'ValueData: """{_EXE}"" ""%1"""'
    )
    return "\n".join([label, icon, command])


def render_registry_iss(extensions: list[str]) -> str:
    """Строки секции [Registry] Inno Setup для файлов и папок."""
    blocks: list[str] = []
    for ext in extensions:
        subkey = f"Software\\Classes\\SystemFileAssociations\\{ext}\\shell\\{MENU_KEY}"
        blocks.append(_entry(subkey))
    blocks.append(_entry(f"Software\\Classes\\Directory\\shell\\{MENU_KEY}"))
    return "\n".join(blocks) + "\n"
