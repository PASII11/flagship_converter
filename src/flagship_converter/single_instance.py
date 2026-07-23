"""Single-instance через локальный сокет: второй запуск пересылает пути первому."""
from __future__ import annotations

import getpass
import json

from PySide6.QtCore import QEventLoop, QObject, QTimer, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


def _default_name() -> str:
    try:
        user = getpass.getuser()
    except Exception:
        user = "default"
    return f"FlagshipConverter-{user}"


class SingleInstanceGuard(QObject):
    """Держит именованный сервер; клиент пересылает ему пути и выходит."""

    files_received = Signal(list)
    _listening_names: set[str] = set()

    def __init__(self, name: str | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._name = name or _default_name()
        self._server: QLocalServer | None = None
        self._connections: list[QLocalSocket] = []

    def try_forward(self, paths: list[str], timeout_ms: int = 1000) -> bool:
        socket = QLocalSocket()
        socket.connectToServer(self._name)
        if not socket.waitForConnected(timeout_ms):
            return False
        payload = (json.dumps(paths) + "\n").encode("utf-8")
        socket.write(payload)
        socket.flush()
        socket.waitForBytesWritten(timeout_ms)
        # Насос события для обработки данных на сервере перед отключением
        loop = QEventLoop()
        QTimer.singleShot(50, loop.quit)
        loop.exec()
        socket.disconnectFromServer()
        return True

    def start_server(self) -> bool:
        if self._name in SingleInstanceGuard._listening_names:
            return False
        QLocalServer.removeServer(self._name)
        server = QLocalServer(self)
        if not server.listen(self._name):
            return False
        SingleInstanceGuard._listening_names.add(self._name)
        self._server = server
        server.newConnection.connect(self._on_connection)
        return True

    def _on_connection(self) -> None:
        if self._server is None:
            return
        conn = self._server.nextPendingConnection()
        if conn is None:
            return
        self._connections.append(conn)
        conn.readyRead.connect(lambda: self._read(conn))

    def _read(self, conn: QLocalSocket) -> None:
        data = bytes(conn.readAll()).decode("utf-8", errors="replace").strip()
        if not data:
            return
        try:
            paths = json.loads(data)
        except json.JSONDecodeError:
            return
        if isinstance(paths, list):
            self.files_received.emit([str(p) for p in paths])
