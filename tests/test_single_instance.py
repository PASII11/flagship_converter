"""Single-instance: пересылка путей в работающий экземпляр."""
import uuid

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from flagship_converter.single_instance import SingleInstanceGuard


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _unique_name() -> str:
    return f"flagship-test-{uuid.uuid4().hex}"


def _pump(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def test_forward_delivers_paths_to_server(app):
    name = _unique_name()
    server = SingleInstanceGuard(name=name)
    assert server.start_server() is True
    received: list[list[str]] = []
    server.files_received.connect(received.append)

    client = SingleInstanceGuard(name=name)
    assert client.try_forward(["a.jpg", "b.mp4"]) is True
    _pump(300)
    assert received == [["a.jpg", "b.mp4"]]


def test_forward_returns_false_without_server(app):
    guard = SingleInstanceGuard(name=_unique_name())
    assert guard.try_forward(["x.jpg"]) is False


def test_forward_fit_preserves_large_integer_and_unicode(app):
    name = _unique_name()
    server = SingleInstanceGuard(name=name)
    client = SingleInstanceGuard(name=name)
    assert server.start_server()
    received = []
    server.fit_received.connect(lambda paths, size: received.append((paths, size)))
    assert client.try_forward(["скан.pdf"], 4_096_000_000)
    _pump(100)
    assert received == [(["скан.pdf"], 4_096_000_000)]


def test_only_first_instance_is_primary(app):
    name = _unique_name()
    first = SingleInstanceGuard(name=name)
    assert first.try_become_primary() is True
    second = SingleInstanceGuard(name=name)
    assert second.try_become_primary() is False
