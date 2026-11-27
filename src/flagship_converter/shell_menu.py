"""Генерация реестрового фрагмента для пункта контекстного меню Проводника.

Список расширений берётся из тех же SUPPORTED_INPUT, что и движок, — единый
источник. Фрагмент подключается в installer.iss через #include.
"""
from __future__ import annotations

from flagship_converter.core.converters.audio import SUPPORTED_INPUT as _AUDIO
from flagship_converter.core.converters.document import SUPPORTED_INPUT as _DOC
from flagship_converter.core.converters.image import SUPPORTED_INPUT as _IMAGE
from flagship_converter.core.converters.video import SUPPORTED_INPUT as _VIDEO
from flagship_converter.core.fit import MB, SIZE_CHOICES_BYTES

MENU_KEY = "FlagshipConvert"
FIT_MENU_KEY = "FlagshipFit"
FIT_MENU_SIZES_MB = tuple(size // MB for size in SIZE_CHOICES_BYTES)
_EXE = r"{app}\FlagshipConverter.exe"


def supported_extensions() -> list[str]:
    """Все поддерживаемые на вход расширения (с точкой), отсортировано."""
    return sorted(_IMAGE | _AUDIO | _VIDEO | _DOC)


def fit_extensions() -> list[str]:
    return [ext for ext in supported_extensions() if ext not in (".md", ".gif")]


def _fit_entries(shell_key: str) -> str:
    root = f"{shell_key}\\{FIT_MENU_KEY}"
    base = f'Root: HKA; Subkey: "{root}"; ValueType: string;'
    lines = [
        f'{base} ValueName: "MUIVerb"; ValueData: "{{cm:FitWithFlagship}}"; Flags: uninsdeletekey',
        f'{base} ValueName: "SubCommands"; ValueData: ""',
        f'{base} ValueName: "Icon"; ValueData: "{_EXE}"',
    ]
    commands = [
        (f"a{size:02}", f"{{cm:FitSizeMB,{size}}}", str(size * MB))
        for size in FIT_MENU_SIZES_MB
    ]
    commands.append(("z_custom", "{cm:FitCustomSize}", "ask"))
    for key, label, size_arg in commands:
        verb = f"{root}\\shell\\{key}"
        lines.append(f'Root: HKA; Subkey: "{verb}"; ValueType: string; '
                     f'ValueName: "MUIVerb"; ValueData: "{label}"')
        lines.append(f'Root: HKA; Subkey: "{verb}\\command"; ValueType: string; '
                     f'ValueData: """{_EXE}"" --fit-size={size_arg} ""%1"""')
    return "\n".join(lines)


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
    size_extensions = set(fit_extensions())
    for ext in extensions:
        subkey = f"Software\\Classes\\SystemFileAssociations\\{ext}\\shell"
        blocks.append(_entry(f"{subkey}\\{MENU_KEY}"))
        if ext in size_extensions:
            blocks.append(_fit_entries(subkey))
    directory = r"Software\Classes\Directory\shell"
    blocks.append(_entry(f"{directory}\\{MENU_KEY}"))
    blocks.append(_fit_entries(directory))
    return "\n".join(blocks) + "\n"
