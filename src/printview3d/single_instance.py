"""One window: a file opened while PrintView3D is already running goes to that window.

The first PrintView3D started listens on a local socket (a named pipe on Windows, a socket file
on Linux and macOS), one per user. A later start with a file first tries to hand the file to it;
when that works it exits at once, so a double-click shows the file in the window that is already
open. Settings -> Files -> "Open each file in a new window" turns this off.

Starting PrintView3D without a file always opens a new window (to compare two models side by
side). macOS hands files to the running app by itself (FileOpen events), so nothing changes there.

On a computer with several users, another user must not be able to take the place of the open
window: they would see which files are opened, and could make every double-click do nothing. So the
socket is in a folder that only this user can open, together with a secret key. Both sides prove
that they know the key before a file name is sent or accepted; the key itself is never sent. When
anything about this is not in order, no file is handed over and it opens in a window of its own.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import stat
import sys
import time
from dataclasses import dataclass

from .safefile import private_folder, replacing

CONNECT_TIMEOUT_MS = 500
REPLY_TIMEOUT_MS = 3000         # no answer in this time: the open window is stuck, open a new one
ACK = b"ok\n"
KEY_BYTES = 32
MAX_PATH_CHARS = 32767          # the longest path Windows knows; Linux and macOS allow less
# One message. A path is sent as JSON, where one character can take 12 bytes.
MAX_MESSAGE_BYTES = 12 * MAX_PATH_CHARS + 1024
MAX_SOCKET_PATH = 100           # bytes; the system's own limit is 104 (macOS) or 108 (Linux)


# ============================================================================ who may talk to whom
@dataclass(frozen=True)
class Endpoint:
    """Where the open window listens, and the key that both sides must know."""
    name: str
    key: bytes

    def proof(self, side: str, *parts: str) -> str:
        """Shows that this side knows the key. It is only valid for these parts, which include a
        random number of each side, so one that was seen before is of no use."""
        return hmac.new(self.key, json.dumps([side, *parts]).encode("ascii"), hashlib.sha256).hexdigest()

    def proves(self, given: object, side: str, *parts: str) -> bool:
        return (isinstance(given, str) and given.isascii()
                and hmac.compare_digest(given, self.proof(side, *parts)))


def _only_mine(path: str, folder: bool) -> bool:
    """Whether this is a real folder or file (not a link) that no other user can open.
    (On Windows it is in the user's own AppData, which already is closed to others.)"""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if not (stat.S_ISDIR if folder else stat.S_ISREG)(st.st_mode):
        return False
    return os.name != "posix" or (st.st_uid == os.getuid() and not st.st_mode & 0o077)


def runtime_folder() -> str:
    """The folder for the socket and the key."""
    if sys.platform.startswith("linux"):
        base = os.environ.get("XDG_RUNTIME_DIR", "")            # /run/user/1000, made for this
        if os.path.isabs(base) and _only_mine(base, folder=True):
            return os.path.join(base, "printview3d")
    from .freecad import cache_dir                              # beside FreeCAD's cache
    return os.path.join(os.path.dirname(cache_dir()), "run")


def _read_key(path: str) -> bytes | None:
    if not _only_mine(path, folder=False):
        return None
    with open(path, "rb") as f:
        key = f.read(KEY_BYTES + 1)
    return key if len(key) == KEY_BYTES else None


def endpoint(folder: str | None = None) -> Endpoint | None:
    """The endpoint of this user, made at the first start; None when it can't be kept private."""
    folder = folder or runtime_folder()
    key_file = os.path.join(folder, "key")
    try:
        private_folder(folder)
        if not _only_mine(folder, folder=True):
            return None
        if _read_key(key_file) is None:         # none yet, damaged, or others could have read it
            with replacing(key_file, private=True) as f:
                f.write(secrets.token_bytes(KEY_BYTES))
        key = _read_key(key_file)               # read back: two first starts may both have made one
    except OSError:
        return None
    if key is None:
        return None
    if os.name == "posix":
        name = os.path.join(folder, "window")
        if len(os.fsencode(name)) > MAX_SOCKET_PATH:
            return None
    else:                                       # pipes are not in a folder: a name nobody can guess
        name = "PrintView3D-" + hmac.new(key, b"name", hashlib.sha256).hexdigest()[:32]
    return Endpoint(name, key)


# ============================================================================ messages
def encode(message: dict) -> bytes:
    """A message: one line of JSON."""
    return (json.dumps(message) + "\n").encode("ascii")


def decode(line: bytes) -> dict:
    """A message from encode(), or {} if it is not one."""
    try:
        msg = json.loads(line.decode("ascii"))
    except (ValueError, RecursionError):
        return {}
    return msg if isinstance(msg, dict) else {}


def _text(msg: dict, key: str) -> str:
    value = msg.get(key)
    return value if isinstance(value, str) else ""


def usable_path(path: str) -> bool:
    return 0 < len(path) <= MAX_PATH_CHARS and "\0" not in path and os.path.isabs(path)


# ============================================================================ the later start
DELIVERED = "delivered"
NO_WINDOW = "no window"         # nothing listens: no PrintView3D is open
NO_REPLY = "no reply"           # something listens but did not answer "ok" in time
NOT_VERIFIED = "not verified"   # something listens that does not know this user's key


def send_to_running(path: str) -> bool:
    """Hand the file to a PrintView3D that is already running. True if it took it."""
    return hand_over(path) == DELIVERED


def hand_over(path: str, to: Endpoint | None = None) -> str:
    """Like send_to_running(), but says what happened: DELIVERED, NO_WINDOW, NO_REPLY or NOT_VERIFIED."""
    from PySide6.QtNetwork import QLocalSocket

    to = to or endpoint()
    path = os.path.abspath(path)
    if to is None or not usable_path(path):
        return NO_WINDOW
    sock = QLocalSocket()
    sock.connectToServer(to.name)
    if not sock.waitForConnected(CONNECT_TIMEOUT_MS):
        return NO_WINDOW
    try:
        mine = secrets.token_hex(16)
        _send(sock, encode({"hello": mine}))
        line = _read_line(sock)
        if line is None:
            return NO_REPLY
        answer = decode(line)
        theirs = _text(answer, "hello")
        if not theirs or not to.proves(answer.get("proof"), "window", mine, theirs):
            return NOT_VERIFIED
        if sys.platform == "win32":
            # Windows only lets the program the user is working with bring a window to the front;
            # this start is that program, so allow the running one to come forward.
            try:
                import ctypes
                ctypes.windll.user32.AllowSetForegroundWindow(-1)  # type: ignore[attr-defined]  # ASFW_ANY
            except Exception:  # noqa: BLE001
                pass
        _send(sock, encode({"file": path, "proof": to.proof("start", mine, theirs, path)}))
        # Delivered only when the open window answers "ok".
        return DELIVERED if _read_line(sock) == ACK else NO_REPLY
    finally:
        sock.abort()


def _send(sock, data: bytes) -> None:
    sock.write(data)
    sock.flush()
    # On Windows Qt writes to the pipe in the background; wait until the message has really
    # left. Its answer is not used: it can be False when the pipe took the bytes at once.
    sock.waitForBytesWritten(REPLY_TIMEOUT_MS)


def _read_line(sock) -> bytes | None:
    """The next line from the open window, or None if it does not come in time or is too long."""
    line = bytearray()
    deadline = time.monotonic() + REPLY_TIMEOUT_MS / 1000
    while True:
        # Read before waiting: the last answer can arrive together with the hang-up, when
        # waitForReadyRead() already says False.
        line += bytes(sock.readLine(MAX_MESSAGE_BYTES + 1))
        if line.endswith(b"\n"):
            return bytes(line)
        left = int((deadline - time.monotonic()) * 1000)
        if len(line) > MAX_MESSAGE_BYTES or left <= 0:
            return None
        if not sock.waitForReadyRead(left) and not sock.bytesAvailable():
            return None


# ============================================================================ the open window
class FileServer:
    """Listens for files from later starts and calls on_file(path) for each one."""

    def __init__(self, on_file, at: Endpoint | None = None, parent=None):
        from PySide6.QtNetwork import QLocalServer

        self.at = at
        self.on_file = on_file
        self.visitors: set[_Visitor] = set()        # keeps them while they are connected
        self.server = QLocalServer(parent)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)   # only this user can send
        self.server.newConnection.connect(self._accept)

    def listen(self) -> bool:
        """Start listening. False if another PrintView3D already listens, or if it can't be done
        privately (then every file opens in a window of its own)."""
        from PySide6.QtNetwork import QLocalServer

        if self.server.isListening():
            return True
        self.at = self.at or endpoint()
        if self.at is None:
            return False
        # Ask first: with UserAccessOption, Qt on Linux/macOS replaces an existing socket file
        # without complaint, which would take the name from a window that is still open.
        if send_probe(self.at.name):
            return False
        # Nobody answers. On Linux/macOS a socket file may be left behind by a PrintView3D that
        # crashed; remove it. (On Windows a pipe goes away with its program; this does nothing.)
        QLocalServer.removeServer(self.at.name)
        return self.server.listen(self.at.name)

    def close(self):
        self.server.close()

    def _accept(self):
        while self.server.hasPendingConnections():
            visitor = _Visitor(self.server.nextPendingConnection(), self.at, self.on_file)
            self.visitors.add(visitor)
            visitor.sock.disconnected.connect(lambda v=visitor: self._gone(v))
            visitor.start()

    def _gone(self, visitor: _Visitor):
        if visitor in self.visitors:
            self.visitors.discard(visitor)
            visitor.timer.stop()
            visitor.sock.deleteLater()


class _Visitor:
    """One later start: it says hello, gets this window's proof, and sends its file with its own."""

    def __init__(self, sock, at: Endpoint, on_file):
        from PySide6.QtCore import QTimer

        self.sock, self.at, self.on_file = sock, at, on_file
        self.theirs = ""                            # its random number, once it said hello
        self.mine = secrets.token_hex(16)
        self.buf = bytearray()
        self.timer = QTimer()
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hang_up)

    def start(self):
        self.timer.start(2 * REPLY_TIMEOUT_MS)      # who connects and says nothing does not stay
        self.sock.readyRead.connect(self.read)
        if self.sock.bytesAvailable():
            self.read()

    def hang_up(self):
        self.sock.abort()

    def read(self):
        from PySide6.QtCore import QTimer

        self.buf += bytes(self.sock.read(MAX_MESSAGE_BYTES + 1 - len(self.buf)))
        line, newline, rest = bytes(self.buf).partition(b"\n")
        if not newline:
            if len(self.buf) > MAX_MESSAGE_BYTES:
                self.sock.abort()
            return
        self.buf = bytearray(rest)
        msg = decode(line)
        if not self.theirs:
            self.theirs = _text(msg, "hello")
            if not self.theirs:
                self.sock.abort()
                return
            self.sock.write(encode({"hello": self.mine,
                                    "proof": self.at.proof("window", self.theirs, self.mine)}))
            self.sock.flush()
            return
        path = _text(msg, "file")
        if usable_path(path) and self.at.proves(msg.get("proof"), "start", self.theirs, self.mine, path):
            self.sock.write(ACK)                    # answer first, so the other start can exit
            self.sock.flush()
            # Load once this connection is done; on_file may open dialogs.
            QTimer.singleShot(0, lambda: self.on_file(path))
            self.sock.disconnectFromServer()
        else:
            self.sock.abort()


def send_probe(name: str) -> bool:
    """True if something answers on the name (a live PrintView3D)."""
    from PySide6.QtNetwork import QLocalSocket

    sock = QLocalSocket()
    sock.connectToServer(name)
    alive = sock.waitForConnected(CONNECT_TIMEOUT_MS)
    if alive:
        sock.disconnectFromServer()
    return alive
