"""Forbid network use while tables are rebuilt from saved downloads (decision record 0046).

``no_network`` is a guard, not a switch that makes code work offline. While it is on, any
attempt to look up a host name, open a connection or open a remote raster raises
``NetworkForbidden`` with the name of the step that tried. Nothing falls back to an earlier
table or a default value.

What it catches:

- Python sockets (``socket.getaddrinfo``, ``socket.socket.connect``), which is how httpx,
  requests, pystac-client and earthaccess reach a server. Local sockets (``AF_UNIX``) are left
  alone.
- ``rasterio.open`` on a remote path. GDAL reads those with its own network library, which
  does not go through Python's sockets, so the path is checked before GDAL sees it.

``NetworkForbidden`` is not an ``OSError``: HTTP libraries turn those into their own
connection errors, which callers retry or record as "source is down".
"""

from __future__ import annotations

import socket
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

# Path prefixes GDAL reads over the network
REMOTE_PREFIXES = ("/vsicurl", "/vsis3", "/vsigs", "/vsiaz", "/vsiswift", "/vsioss")
REMOTE_SCHEMES = ("http://", "https://", "s3://", "gs://", "ftp://")
_LOCAL_FAMILIES = {getattr(socket, "AF_UNIX", None)} - {None}


class NetworkForbidden(RuntimeError):
    """Something tried to use the network while it was forbidden."""


class Guard:
    """Names the step that is running, so a refused connection can say which it was."""

    def __init__(self, step: str = "(no step named)") -> None:
        self.step = step

    def refuse(self, what: str) -> NetworkForbidden:
        return NetworkForbidden(
            f"step {self.step!r} tried to use the network ({what}); this build reads saved "
            "downloads only"
        )


def is_remote(path: Any) -> bool:
    """Whether a raster path would make GDAL open a connection."""
    text = str(path).lower()
    return text.startswith(REMOTE_SCHEMES) or any(p in text for p in REMOTE_PREFIXES)


def _swap(owner: Any, name: str, new: Any) -> Callable[[], None]:
    """Set ``owner.name`` and return the call that puts it back exactly as it was."""
    own = name in vars(owner)
    old = getattr(owner, name)
    setattr(owner, name, new)

    def undo() -> None:
        if own:
            setattr(owner, name, old)
        else:  # the attribute was inherited; remove the override
            delattr(owner, name)

    return undo


@contextmanager
def no_network(step: str = "(no step named)") -> Iterator[Guard]:
    """Refuse every network use inside the block. Set ``guard.step`` as steps change."""
    guard = Guard(step)
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def connect(self: socket.socket, address: Any) -> Any:
        if self.family in _LOCAL_FAMILIES:
            return real_connect(self, address)
        raise guard.refuse(f"connection to {address!r}")

    def connect_ex(self: socket.socket, address: Any) -> Any:
        if self.family in _LOCAL_FAMILIES:
            return real_connect_ex(self, address)
        raise guard.refuse(f"connection to {address!r}")

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        raise guard.refuse(f"address lookup for {host!r}")

    undo = [
        _swap(socket.socket, "connect", connect),
        _swap(socket.socket, "connect_ex", connect_ex),
        _swap(socket, "getaddrinfo", getaddrinfo),
    ]
    try:
        import rasterio
    except ImportError:  # no raster reader installed, so no remote raster can be opened
        rasterio = None
    if rasterio is not None:
        real_open = rasterio.open

        def open_local(fp: Any, *args: Any, **kwargs: Any) -> Any:
            if is_remote(fp):
                raise guard.refuse(f"remote raster {str(fp)[:80]!r}")
            return real_open(fp, *args, **kwargs)

        undo.append(_swap(rasterio, "open", open_local))
    try:
        yield guard
    finally:
        for put_back in reversed(undo):
            put_back()
