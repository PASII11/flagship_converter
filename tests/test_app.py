"""app.py: приём argv, связь с SingleInstanceGuard, запуск MainWindow."""
import pytest
from PySide6.QtWidgets import QApplication

from flagship_converter.app import parse_cli_paths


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


