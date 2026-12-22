"""A limit on the clock for one streamed answer (Instagram's edit briefs, 22 Dec 2026). A library's own time-out counts
from the last byte, so a service that keeps saying "still here" is never cut off by it; this is."""
from __future__ import annotations

import socket
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any


@contextmanager
def cut_off_after(response: Any, seconds: float) -> Iterator[threading.Event]:
    """Shut the connection of `response` (httpx, or the Anthropic library's own) once `seconds` have passed, which ends a
    read that is waiting. The event says whether that happened; what the reader then raises is up to the caller."""
    late = threading.Event()

    def cut() -> None:
        late.set()
        try:
            response.extensions["network_stream"].get_extra_info("socket").shutdown(socket.SHUT_RDWR)
        except OSError:
            pass  # it ended by itself at the same moment

    timer = threading.Timer(max(0.0, seconds), cut)
    timer.daemon = True
    timer.start()
    try:
        yield late
    finally:
        timer.cancel()
