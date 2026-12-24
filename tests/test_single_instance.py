"""One window: a second start hands its file to the PrintView3D already open; restart command."""

import os
import shutil
import subprocess
import sys
import tempfile
import time

import pytest

from printview3d import restart, single_instance as si


@pytest.fixture
def at():
    """An endpoint of its own. (Not in tmp_path: the path of a socket must be short.)"""
    folder = tempfile.mkdtemp(prefix="pv3d", dir="/tmp" if os.name == "posix" else None)
    yield si.endpoint(folder)
    shutil.rmtree(folder, ignore_errors=True)


def test_message_round_trip():
    msg = {"file": "/home/ü/part one\udce9.stl", "proof": "a"}         # also a name that is not UTF-8
    assert si.decode(si.encode(msg)) == msg


@pytest.mark.parametrize("data", [b"", b"not json\n", b'["a"]\n', b"\xff\xfe\n", b"[" * 100_000])
def test_decode_ignores_garbage(data):
    assert si.decode(data) == {}


@pytest.mark.parametrize("path,good", [
    (os.path.abspath("a.stl"), True), ("a.stl", False), ("", False), (os.path.abspath("a") + "\0.stl", False),
    (os.path.abspath("a" * si.MAX_PATH_CHARS), False)])
def test_paths_that_are_accepted(path, good):
    assert si.usable_path(path) is good


def test_the_longest_path_fits_in_a_message():
    assert len(si.encode({"file": "\U0001f600" * si.MAX_PATH_CHARS, "proof": "f" * 64})) <= si.MAX_MESSAGE_BYTES


# ---------------------------------------------------------------- the key and its folder
def test_the_endpoint_stays_the_same_and_has_a_key_of_its_own(tmp_path):
    folder = str(tmp_path / "a")
    first = si.endpoint(folder)
    if first is None:                               # the test folder's path is too long for a socket
        pytest.skip("long temporary folder")
    assert si.endpoint(folder) == first and len(first.key) == si.KEY_BYTES
    assert si.endpoint(str(tmp_path / "b")).key != first.key


def test_a_damaged_key_is_replaced(at):
    folder = os.path.dirname(at.name) if os.name == "posix" else None
    if folder is None:
        pytest.skip("the pipe's name does not say where the key is")
    with open(os.path.join(folder, "key"), "wb") as f:
        f.write(b"short")
    again = si.endpoint(folder)
    assert len(again.key) == si.KEY_BYTES and again.key != at.key


posix = pytest.mark.skipif(os.name != "posix", reason="Unix file rights")


@posix
def test_folder_and_key_are_private(at):
    folder = os.path.dirname(at.name)
    assert os.stat(folder).st_mode & 0o777 == 0o700
    assert os.stat(os.path.join(folder, "key")).st_mode & 0o777 == 0o600


@posix
def test_a_key_that_others_could_read_is_replaced(at):
    folder = os.path.dirname(at.name)
    os.chmod(os.path.join(folder, "key"), 0o644)
    assert si.endpoint(folder).key != at.key


@posix
def test_a_link_is_not_used_as_the_folder(at, tmp_path):
    link = str(tmp_path / "link")
    os.symlink(os.path.dirname(at.name), link)
    assert si.endpoint(link) is None


@posix
def test_a_folder_of_someone_else_is_not_used(at, monkeypatch):
    uid = os.getuid()
    monkeypatch.setattr(os, "getuid", lambda: uid + 1)
    assert si.endpoint(os.path.dirname(at.name)) is None


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="XDG_RUNTIME_DIR is for Linux")
def test_runtime_folder(at, tmp_path, monkeypatch):
    mine = os.path.dirname(at.name)
    monkeypatch.setenv("XDG_RUNTIME_DIR", mine)
    assert si.runtime_folder() == os.path.join(mine, "printview3d")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    os.chmod(mine, 0o755)                                   # others can look in: not used
    assert si.runtime_folder() == str(tmp_path / "printview3d" / "run")
    monkeypatch.delenv("XDG_RUNTIME_DIR")
    assert si.runtime_folder() == str(tmp_path / "printview3d" / "run")


# ---------------------------------------------------------------- handing over
@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


def _wait(app, cond, seconds=3.0):
    end = time.monotonic() + seconds
    while not cond() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def _send_from_other_process(at: si.Endpoint, path: str) -> "subprocess.Popen":
    """A second PrintView3D start, as a double-click makes it: its own process, which (like
    app.py) has its Qt application before it hands the file over. Without one, Qt on Windows can
    leave the message unsent. If the file is not delivered, it says why on stderr."""
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
    code = ("import sys\n"
            "from PySide6.QtCore import QCoreApplication\n"
            "from printview3d import single_instance as si\n"
            "app = QCoreApplication([])\n"
            "result = si.hand_over(sys.argv[1], si.Endpoint(sys.argv[2], bytes.fromhex(sys.argv[3])))\n"
            "if result != si.DELIVERED:\n"
            "    print('hand-over: ' + result, file=sys.stderr)\n"
            "sys.exit(0 if result == si.DELIVERED else 3)\n")
    env = dict(os.environ, PYTHONPATH=os.path.abspath(src), QT_QPA_PLATFORM="offscreen")
    return subprocess.Popen([sys.executable, "-c", code, path, at.name, at.key.hex()], env=env,
                            stderr=subprocess.PIPE, text=True)


def test_second_start_hands_file_to_first(qapp, at, tmp_path):
    got = []
    server = si.FileServer(got.append, at)
    assert server.listen()
    try:
        path = str(tmp_path / "cube.3mf")
        sender = _send_from_other_process(at, path)
        _wait(qapp, lambda: sender.poll() is not None and got, seconds=20)
        code = sender.wait(5)
        why = sender.stderr.read().strip()
        assert code == 0, f"the second start did not get an ok ({why or 'no reason given'}; " \
                          f"file arrived in the open window: {bool(got)})"
        assert got == [os.path.abspath(path)]
        # Only one window may listen: a second server does not take the name over.
        other = si.FileServer(lambda p: None, at)
        assert not other.listen()
    finally:
        server.close()


def test_no_reply_means_not_delivered(qapp, at, tmp_path):
    """Something listens but never answers (a stuck window): the start opens its own window."""
    from PySide6.QtNetwork import QLocalServer
    mute = QLocalServer()
    assert mute.listen(at.name)
    try:
        sender = _send_from_other_process(at, str(tmp_path / "a.stl"))
        _wait(qapp, lambda: sender.poll() is not None, seconds=20)
        assert sender.wait(5) == 3
        assert "no reply" in sender.stderr.read()
    finally:
        mute.close()


def test_a_false_window_does_not_get_the_file_name(qapp, at, tmp_path):
    """Another program took the place of the open window, but does not know the key."""
    from PySide6.QtNetwork import QLocalServer
    seen = []
    false = QLocalServer()
    assert false.listen(at.name)

    def visit():
        sock = false.nextPendingConnection()

        def read():
            seen.append(bytes(sock.readAll()))
            sock.write(si.encode({"hello": "1", "proof": "0" * 64}) + si.ACK)
            sock.flush()
        sock.readyRead.connect(read)
        if sock.bytesAvailable():
            read()
    false.newConnection.connect(visit)
    try:
        sender = _send_from_other_process(at, str(tmp_path / "secret-plan.stl"))
        _wait(qapp, lambda: sender.poll() is not None, seconds=20)
        assert sender.wait(5) == 3
        assert "not verified" in sender.stderr.read()
        assert seen and b"secret-plan" not in b"".join(seen)
    finally:
        false.close()


def _visit(app, at, *messages):
    """What an open window answers to these messages, until it hangs up."""
    from PySide6.QtNetwork import QLocalSocket
    sock, answer = QLocalSocket(), bytearray()
    sock.connectToServer(at.name)
    assert sock.waitForConnected(2000)
    for m in messages:
        sock.write(m(bytes(answer)) if callable(m) else m)
        sock.flush()
        before = len(answer)

        def answered():
            answer.extend(bytes(sock.readAll()))
            return len(answer) > before or sock.state() != QLocalSocket.ConnectedState
        _wait(app, answered)
    _wait(app, lambda: sock.state() != QLocalSocket.ConnectedState, seconds=1)
    gone = sock.state() != QLocalSocket.ConnectedState
    sock.abort()
    return bytes(answer), gone


def test_the_open_window_only_takes_files_with_a_proof(qapp, at, tmp_path, monkeypatch):
    # The real limit is 400 KB, which goes through in small pieces: seconds on a slow Mac.
    monkeypatch.setattr(si, "MAX_MESSAGE_BYTES", 4000)
    got = []
    server = si.FileServer(got.append, at)
    assert server.listen()
    path = os.path.abspath(str(tmp_path / "a.stl"))
    hello = si.encode({"hello": "abc"})

    def file(key, sent=path, signed=path):
        def message(answer):
            theirs = si.decode(answer.splitlines()[0])["hello"]
            proof = si.Endpoint(at.name, key).proof("start", "abc", theirs, signed)
            return si.encode({"file": sent, "proof": proof})
        return message
    try:
        assert _visit(qapp, at, si.encode({"file": path})) == (b"", True)         # as older versions do
        assert _visit(qapp, at, b"\xff\n") == (b"", True)
        assert _visit(qapp, at, b"x" * (si.MAX_MESSAGE_BYTES + 10)) == (b"", True)
        for refused in (si.encode({"file": path}), file(b"wrong" * 8), file(at.key, sent=path + "x"),
                        file(at.key, "a.stl", "a.stl")):
            answer, gone = _visit(qapp, at, hello, refused)
            assert gone and si.ACK not in answer
        assert got == []
        answer, _ = _visit(qapp, at, hello, file(at.key))
        assert answer.endswith(si.ACK)
        _wait(qapp, lambda: got)
        assert got == [path]
    finally:
        server.close()


def test_a_visitor_that_says_nothing_does_not_stay(qapp, at, monkeypatch):
    monkeypatch.setattr(si, "REPLY_TIMEOUT_MS", 50)
    server = si.FileServer(lambda p: None, at)
    assert server.listen()
    try:
        assert _visit(qapp, at, b"") == (b"", True)
    finally:
        server.close()


def test_nobody_running(qapp, at, tmp_path):
    assert si.hand_over(str(tmp_path / "a.stl"), at) == si.NO_WINDOW


def test_without_a_private_place_nothing_is_handed_over(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(si, "endpoint", lambda: None)
    assert not si.send_to_running(str(tmp_path / "a.stl"))
    assert not si.FileServer(lambda p: None).listen()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows pipes go away with their program")
def test_stale_socket_file_is_replaced(qapp, at):
    """A PrintView3D that crashed leaves its socket file behind; the next one still listens."""
    open(at.name, "w").close()                      # what a crash leaves: the file, nobody listening
    server = si.FileServer(lambda p: None, at)
    assert server.listen()
    server.close()


def test_restart_command_from_source(tmp_path):
    prog, args = restart.command(str(tmp_path / "m.stl"), frozen=False, environ={})
    assert prog == sys.executable
    assert args == ["-m", "printview3d", os.path.abspath(str(tmp_path / "m.stl")), "--new-window"]


def test_restart_command_installed_without_file():
    prog, args = restart.command(None, frozen=True, environ={})
    assert prog == sys.executable and args == ["--new-window"]


def test_restart_command_appimage():
    prog, args = restart.command(None, frozen=True, environ={"APPIMAGE": "/home/u/PrintView3D.AppImage"})
    assert prog == "/home/u/PrintView3D.AppImage"
