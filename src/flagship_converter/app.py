"""Точка входа приложения."""
from __future__ import annotations

import multiprocessing
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from flagship_converter.single_instance import SingleInstanceGuard
from flagship_converter.ui.main_window import MainWindow
from flagship_converter.version import __version__


def parse_cli_paths(argv: list[str]) -> list[str]:
    """Выделить из argv пути к файлам (пропустить имя приложения и флаги)."""
    paths = []
    for arg in argv[1:]:  # Пропустить argv[0] (имя приложения)
        if arg.startswith("-"):
            # Пропустить флаги
            continue
        try:
            path = Path(arg)
            if path.exists():
                paths.append(str(path))
        except (ValueError, OSError):
            # Пропустить невалидные пути
            continue
    return paths


def main() -> None:
    """Запустить приложение."""
    multiprocessing.freeze_support()

    paths = parse_cli_paths(sys.argv)

    app = QApplication(sys.argv)

    app.setStyle("Fusion")

    app.setApplicationName("Flagship File Converter")
    app.setApplicationVersion(__version__)

    guard = SingleInstanceGuard()
    if not guard.try_become_primary():
        if paths:
            guard.try_forward(paths)
        return

    guard.start_server()

    window = MainWindow()
    window.show()
    if paths:
        window.add_files_from_cli(paths)
    guard.files_received.connect(window.add_files_from_cli)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
