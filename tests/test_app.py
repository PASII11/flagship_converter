"""app.py: приём argv, связь с SingleInstanceGuard, запуск MainWindow."""
from flagship_converter.app import CliRequest, parse_cli, parse_cli_paths
from flagship_converter.core.fit import FIT_ASK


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


def test_parse_fit_cli_keeps_path_and_large_limit(tmp_path):
    path = tmp_path / "звук тест.wav"
    path.touch()
    assert parse_cli(["app", "--fit-size=4096000000", str(path)]) == CliRequest(
        [str(path)], 4_096_000_000
    )
    assert parse_cli(["app", "--fit-size=ask", str(path)]).fit_size == FIT_ASK
    assert parse_cli(["app", "--fit-size=-1", str(path)]).fit_size is None

