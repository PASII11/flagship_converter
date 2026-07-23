"""Single-instance: выбор главного экземпляра через разделяемую память,
пересылка путей второму запуску через локальный сокет.

QLocalServer.listen() на Windows НЕ даёт межпроцессной эксклюзивности
(два процесса успешно слушают одно имя), поэтому «первичность» определяется
атомарным QSharedMemory.create(): у кого создание удалось — тот главный и
поднимает сервер; остальные пересылают ему пути и выходят. На Windows сегмент
разделяемой памяти освобождается ОС при выходе последнего процесса, поэтому
«зависших» сегментов после краха не остаётся.
"""
from __future__ import annotations

import getpass
import json

from PySide6.QtCore import QEventLoop, QObject, QSharedMemory, QTimer, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


def _default_name() -> str:
    try:
        user = getpass.getuser()
    except Exception:
        user = "default"
    return f"FlagshipConverter-{user}"


class SingleInstanceGuard(QObject):
    """Выбор главного экземпляра (shared memory) + сервер приёма путей."""

    files_received = Signal(list)

    def __init__(self, name: str | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._name = name or _default_name()
        self._shm = QSharedMemory(self._name, self)
        self._server: QLocalServer | None = None
        self._connections: list[QLocalSocket] = []

    def try_become_primary(self) -> bool:
        """True — этот процесс главный (другого экземпляра нет)."""
        if self._shm.create(1):
            return True
        # Ошибка, отличная от «уже существует» (напр. прав доступа), не должна
        # делать приложение незапускаемым — тогда считаем себя главным.
        return self._shm.error() != QSharedMemory.SharedMemoryError.AlreadyExists

    def try_forward(self, paths: list[str], timeout_ms: int = 1000) -> bool:
        """Отправить пути главному экземпляру. False — сервер не отвечает."""
        deadline = max(1, timeout_ms)
        attempts = 3
        for _attempt in range(attempts):
            socket = QLocalSocket()
            socket.connectToServer(self._name)
            if socket.waitForConnected(deadline // attempts):
                payload = (json.dumps(paths) + "\n").encode("utf-8")
                socket.write(payload)
                socket.flush()
                socket.waitForBytesWritten(deadline)
                # Дать шанс дренировать пайп loopback-серверу в том же процессе
                # (в проде у главного экземпляра свой живой event loop).
                loop = QEventLoop()
                QTimer.singleShot(100, loop.quit)
                loop.exec()
                socket.disconnectFromServer()
                if socket.state() != QLocalSocket.LocalSocketState.UnconnectedState:
                    socket.waitForDisconnected(deadline)
                return True
            socket.abort()
            if _attempt < attempts - 1:
                loop = QEventLoop()
                QTimer.singleShot(120, loop.quit)
                loop.exec()
        return False

    def start_server(self) -> bool:
        """Поднять сервер приёма путей. Вызывать только у главного экземпляра."""
        # На случай пайпа, оставшегося после краха предыдущего процесса.
        QLocalServer.removeServer(self._name)
        server = QLocalServer(self)
        if not server.listen(self._name):
            return False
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
        conn.disconnected.connect(lambda: self._drop(conn))

    def _drop(self, conn: QLocalSocket) -> None:
        if conn in self._connections:
            self._connections.remove(conn)
        conn.deleteLater()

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
