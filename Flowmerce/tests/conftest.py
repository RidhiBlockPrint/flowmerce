"""Root pytest configuration: registers shared fixture modules and keeps every test off the network.

No test may reach the network or a live account (PROJECT_RULES.md, Testing). On 11 Dec 2026 a review
found tests reading the live database on every local run, some from background read pools where no
test saw the call. Error strategy: every real HTTP request (httpx) and every name lookup or
connection for a host other than this computer is refused with NetworkInTestError, naming the
address. A refusal in the test's own thread fails that test. Refusals made before the summary,
including work still queued on thread pools, are also listed at the end of the run and turn the run
red, because a read on a background thread fails where no test sees it. The block is never lifted:
background reads may still be finishing when the process exits.
Undo: restore this file's previous version, which held only the `pytest_plugins` line.
"""

from __future__ import annotations

import os
import socket
import threading
from concurrent.futures import thread as pool_threads
from typing import Any, NoReturn

import httpx
import pytest

pytest_plugins = ["tests.fixtures.seo", "tests.fixtures.supabase"]

THIS_COMPUTER = ("localhost", "127.0.0.1", "::1", "")
_refused: list[str] = []
_refused_lock = threading.Lock()
_real_getaddrinfo = socket.getaddrinfo
_real_connect = socket.socket.connect
_finish_pools = getattr(pool_threads, "_python_exit", None)  # Python's own exit step for pools


class NetworkInTestError(RuntimeError):
    """A test tried to reach the network."""


def pytest_configure(config: pytest.Config) -> None:
    """Block the network for the whole run."""
    httpx.HTTPTransport.handle_request = _refuse_request  # type: ignore[method-assign]
    httpx.AsyncHTTPTransport.handle_async_request = _refuse_async_request  # type: ignore[method-assign]
    socket.getaddrinfo = _local_getaddrinfo
    socket.socket.connect = _local_connect  # type: ignore[method-assign]


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session: pytest.Session) -> None:
    """A run in which any test tried the network is red, even when every test passed. Runs after
    pytest's own late teardown, and before the summary (the terminal report wraps this hook)."""
    _finish_background_reads()
    if _refused:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_terminal_summary(terminalreporter: Any) -> None:
    """List every refused call, including those from background threads that no test saw."""
    if _finish_pools is None:
        terminalreporter.write_line(
            "Network guard: this Python has no concurrent.futures.thread._python_exit, so reads "
            "left on thread pools after the tests are still refused but not listed here.",
            yellow=True,
        )
    if not _refused:
        return
    terminalreporter.section("network calls refused", red=True)
    for target in sorted(set(_refused)):
        terminalreporter.write_line(f"{_refused.count(target)} x {target}")


def _refuse(target: str) -> NoReturn:
    running = os.environ.get("PYTEST_CURRENT_TEST", "none (import, collection or after the tests)")
    with _refused_lock:
        _refused.append(f"{target} [test running: {running}]")
    raise NetworkInTestError(
        f"Tests must not reach the network ({target}). Give the test a fake: a fake transport, "
        "a stand-in for the data function, or the module's fake fixture."
    )


def _refuse_request(self: Any, request: httpx.Request) -> NoReturn:
    _refuse(_described(request))


async def _refuse_async_request(self: Any, request: httpx.Request) -> NoReturn:
    _refuse(_described(request))


def _described(request: httpx.Request) -> str:
    """Method and address without the query string (it may carry keys)."""
    return f"{request.method} {request.url.scheme}://{request.url.host}{request.url.path}"


def _is_this_computer(host: Any) -> bool:
    name = host.decode() if isinstance(host, bytes) else str(host or "")
    return name.lower() in THIS_COMPUTER or name.startswith("127.")


def _local_getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
    if not _is_this_computer(host):
        _refuse(f"name lookup {host}")
    return _real_getaddrinfo(host, *args, **kwargs)


def _local_connect(self: Any, address: Any) -> None:
    """Internet addresses are (host, port, ...) tuples; any other kind stays on this computer."""
    if isinstance(address, tuple) and not _is_this_computer(address[0]):
        _refuse(f"connection to {address[0]}")
    _real_connect(self, address)


def _finish_background_reads() -> None:
    """Finish the work still queued on thread pools now, as Python does anyway when the process
    exits, so a refused call from a read a test left behind is counted before the summary. Without
    that step (a future Python) the summary says so."""
    if _finish_pools is not None:
        _finish_pools()
