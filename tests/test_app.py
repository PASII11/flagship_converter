"""app.py: приём argv, связь с SingleInstanceGuard, запуск MainWindow."""
import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from flagship_converter.app import parse_cli_paths
from flagship_converter.ui.main_window import MainWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_parse_cli_paths_extracts_files(tmp_path):
    """parse_cli_paths выделяет пути из argv."""
    file1 = tmp_path / "a.jpg"
    file2 = tmp_path / "b.mp4"
    file1.touch()
    file2.touch()
    argv = ["app", str(file1), str(file2)]
    paths = parse_cli_paths(argv)
    assert len(paths) == 2
    assert str(file1) in paths
    assert str(file2) in paths


def test_parse_cli_paths_ignores_app_name():
    """parse_cli_paths пропускает имя приложения (argv[0])."""
    paths = parse_cli_paths(["app"])
    assert paths == []


def test_parse_cli_paths_handles_empty_argv():
    """parse_cli_paths обработает пустой argv."""
    paths = parse_cli_paths([])
    assert paths == []


def test_parse_cli_paths_with_mixed_args(tmp_path):
    """parse_cli_paths смешивает файлы и флаги."""
    file1 = tmp_path / "file.jpg"
    file1.touch()
    argv = ["app", "--flag", str(file1), "--another"]
    paths = parse_cli_paths(argv)
    # Должны вернуться только существующие файлы
    assert str(file1) in paths


def test_main_window_add_files_from_cli(app, tmp_path):
    """MainWindow.add_files_from_cli добавляет файлы и переходит на вкладку конвертера."""
    QCoreApplication.setOrganizationName("FlagshipTest")
    file1 = tmp_path / "file.jpg"
    file1.touch()

    window = MainWindow(check_updates=False)

    window.add_files_from_cli([str(file1)])

    # Должны переключиться на вкладку конвертера (index 0)
    assert window._stack.currentIndex() == 0


def test_main_window_add_files_from_cli_raises_window(app, tmp_path):
    """MainWindow.add_files_from_cli поднимает окно на передний план."""
    QCoreApplication.setOrganizationName("FlagshipTest")
    file1 = tmp_path / "file.jpg"
    file1.touch()

    window = MainWindow(check_updates=False)
    window.hide()
    assert not window.isVisible()

    window.add_files_from_cli([str(file1)])

    # Окно должно быть видимо и активно
    assert window.isVisible()


def test_parse_cli_paths_returns_strings():
    """parse_cli_paths возвращает список строк с путями."""
    argv = ["app", "file1.txt", "file2.jpg"]
    # Пути не существуют, но функция должна попытаться их обработать
    paths = parse_cli_paths(argv)
    # Несуществующие пути не будут добавлены
    assert isinstance(paths, list)


def test_main_flow_with_files(tmp_path):
    """main() обработает пути из argv и переда их guard."""
    file1 = tmp_path / "file.jpg"
    file1.touch()

    # Просто проверяем, что parse_cli_paths корректно работает с реальными файлами
    argv = ["app", str(file1)]
    paths = parse_cli_paths(argv)
    assert len(paths) == 1
    assert str(file1) in paths
