"""Точка входа приложения."""
from __future__ import annotations

import multiprocessing
import os
import sys
from dataclasses import dataclass

from PySide6.QtWidgets import QApplication, QMessageBox

from flagship_converter.core.fit import FIT_ASK, KB, MAX_LIMIT_BYTES
from flagship_converter.i18n import set_language, t
from flagship_converter.single_instance import SingleInstanceGuard
from flagship_converter.ui.main_window import MainWindow
from flagship_converter.ui.settings import AppSettings
from flagship_converter.version import __version__


@dataclass(frozen=True)
class CliRequest:
    paths: list[str]
    fit_size: int | None = None


def parse_cli(argv: list[str]) -> CliRequest:
    paths = []
    size = None
    for arg in argv[1:]:
        if arg.startswith("--fit-size="):
            value = arg.partition("=")[2]
            if value == "ask":
                size = FIT_ASK
            elif len(value) <= 10 and value.isascii() and value.isdecimal():
                limit = int(value)
                size = limit if KB <= limit <= MAX_LIMIT_BYTES else None
            else:
                size = None
        elif os.path.exists(arg):
            paths.append(os.path.abspath(arg))
    return CliRequest(paths, size)


def parse_cli_paths(argv: list[str]) -> list[str]:
    """Существующие пути из аргументов (файлы и папки), абсолютные."""
    return parse_cli(argv).paths


def main() -> None:
    """Запустить приложение."""
    multiprocessing.freeze_support()

    request = parse_cli(sys.argv)

    app = QApplication(sys.argv)

    app.setStyle("Fusion")

    app.setApplicationName("Flagship File Converter")
    app.setApplicationVersion(__version__)

    guard = SingleInstanceGuard()
    if not guard.try_become_primary():
        if request.fit_size is None:
            guard.try_forward(request.paths)
        elif not guard.try_forward(request.paths, request.fit_size, timeout_ms=3_000):
            set_language(AppSettings().language)
            QMessageBox.warning(
                None, t("Сжать до"),
                t("Не удалось подтвердить получение запроса на сжатие. Проверьте очередь.")
            )
        return

    guard.start_server()

    window = MainWindow()
    window.show()
    guard.files_received.connect(window.add_files_from_cli)
    guard.fit_received.connect(window.fit_files_from_cli)
    if request.paths:
        if request.fit_size is None:
            window.add_files_from_cli(request.paths)
        else:
            window.fit_files_from_cli(request.paths, request.fit_size)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
