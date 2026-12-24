"""Writing a file so that it is either complete or not there, and nobody can redirect the writing.

The data first goes to a temporary file next to the target, which then takes the target's place.
That file has a name nobody can guess and must not exist yet. With a fixed name such as
"model.stl.part", another program could put a link there first, in a folder that others can write to,
and PrintView3D would then overwrite the file the link points to.
"""

from __future__ import annotations

import os
import secrets
from contextlib import contextmanager
from typing import IO, Iterator

_FLAGS = (os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
          | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOINHERIT", 0))


# Names that mean a device in Windows, in every folder and with any extension ("con.stl").
_DEVICES = {"con", "prn", "aux", "nul", "conin$", "conout$", "clock$",
            *(d + n for d in ("com", "lpt") for n in "0123456789\u00b9\u00b2\u00b3")}      # also ¹ ² ³


def reserved_on_windows(name: str) -> bool:
    """Whether Windows takes a file with this name for a device instead of a file."""
    return name.split(".", 1)[0].split(":", 1)[0].rstrip(" ").lower() in _DEVICES


@contextmanager
def replacing(path: str, private: bool = False) -> Iterator[IO[bytes]]:
    """A new file to write to, which becomes `path` at the end of the "with" block. If anything
    goes wrong it is removed, and `path` stays as it was. private: only this user can read it."""
    # A short name of its own: the target's name may already be as long as the system allows.
    tmp = os.path.join(os.path.dirname(os.path.abspath(path)), f".printview3d-{secrets.token_hex(8)}.part")
    fd = os.open(tmp, _FLAGS, 0o600 if private else 0o666)      # 0o666: then the user's umask decides
    try:
        with os.fdopen(fd, "wb") as f:
            yield f
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def private_folder(path: str) -> str:
    """Create a folder that only this user can open. (On Windows the user's own AppData already is.)"""
    os.makedirs(path, mode=0o700, exist_ok=True)
    if os.name == "posix" and os.stat(path).st_uid == os.getuid():
        os.chmod(path, 0o700)                                   # made by an older version, or by the umask
    return path
