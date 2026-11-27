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
from shiboken6 import isValid

from flagship_converter.core.fit import FIT_ASK, KB, MAX_LIMIT_BYTES


def _default_name() -> str:
    try:
        user = getpass.getuser()
    except Exception:
        user = "default"
    return f"FlagshipConverter-{user}"


class SingleInstanceGuard(QObject):
    """Выбор главного экземпляра (shared memory) + сервер приёма путей."""

    files_received = Signal(list)
    fit_received = Signal(list, object)

    def __init__(self, name: str | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._name = name or _default_name()
        self._shm = QSharedMemory(self._name, self)
        self._server: QLocalServer | None = None
        self._connections: dict[QLocalSocket, bytearray] = {}

    def try_become_primary(self) -> bool:
        """True — этот процесс главный (другого экземпляра нет)."""
        if self._shm.create(1):
            return True
        # Ошибка, отличная от «уже существует» (напр. прав доступа), не должна
        # делать приложение незапускаемым — тогда считаем себя главным.
        return self._shm.error() != QSharedMemory.SharedMemoryError.AlreadyExists

    def try_forward(
        self, paths: list[str], fit_size: int | None = None, timeout_ms: int = 1000
    ) -> bool:
        """Отправить пути главному экземпляру. False — сервер не отвечает."""
        deadline = max(1, timeout_ms)
        attempts = 3
        request = paths if fit_size is None else {"paths": paths, "fit_size": fit_size}
        payload = (json.dumps(request, ensure_ascii=False) + "\n").encode("utf-8")
        for _attempt in range(attempts):
            socket = QLocalSocket()
            socket.connectToServer(self._name)
            if socket.waitForConnected(deadline // attempts):
                if socket.write(payload) != len(payload):
                    socket.abort()
                    continue
                socket.flush()
                loop = QEventLoop()

                def on_reply(
                    reply_socket: QLocalSocket = socket, reply_loop: QEventLoop = loop
                ) -> None:
                    if reply_socket.canReadLine():
                        reply_loop.quit()

                socket.readyRead.connect(on_reply)
                socket.disconnected.connect(loop.quit)
                QTimer.singleShot(deadline, loop.quit)
                if not socket.canReadLine() and socket.state() == QLocalSocket.ConnectedState:
                    loop.exec()
                accepted = bytes(socket.readAll()) == b"ok\n"
                if fit_size is None and socket.bytesToWrite() == 0:
                    # Старый главный экземпляр принимает список без подтверждения.
                    accepted = True
                socket.disconnectFromServer()
                if socket.state() != QLocalSocket.LocalSocketState.UnconnectedState:
                    socket.waitForDisconnected(deadline)
                return accepted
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
        while self._server.hasPendingConnections():
            conn = self._server.nextPendingConnection()
            if conn is None:
                break
            self._connections[conn] = bytearray()
            conn.readyRead.connect(lambda socket=conn: self._read(socket))
            conn.disconnected.connect(lambda socket=conn: self._drop(socket))
            self._read(conn)

    def _drop(self, conn: QLocalSocket) -> None:
        self._read(conn)
        self._connections.pop(conn, None)
        if isValid(conn):
            conn.deleteLater()

    def _read(self, conn: QLocalSocket) -> None:
        buffer = self._connections.get(conn)
        if buffer is None or not isValid(conn):
            return
        buffer.extend(bytes(conn.readAll()))
        if len(buffer) > 8_000_000:
            buffer.clear()
            conn.abort()
            return
        while (newline := buffer.find(b"\n")) >= 0:
            line = bytes(buffer[:newline])
            del buffer[:newline + 1]
            if self._dispatch(line):
                conn.write(b"ok\n")
                conn.flush()

    def _dispatch(self, line: bytes) -> bool:
        try:
            request = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            return False
        if isinstance(request, list):
            self.files_received.emit([path for path in request if isinstance(path, str)])
            return True
        elif isinstance(request, dict):
            paths = request.get("paths")
            size = request.get("fit_size")
            if isinstance(paths, list) and type(size) is int and (
                size == FIT_ASK or KB <= size <= MAX_LIMIT_BYTES
            ):
                self.fit_received.emit([path for path in paths if isinstance(path, str)], size)
                return True
        return False
