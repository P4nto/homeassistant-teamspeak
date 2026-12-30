"""Tests for the native async TeamSpeak 3 ServerQuery client."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.teamspeak import api
from custom_components.teamspeak.api import (
    TIMEOUT,
    TeamspeakApiClient,
    TeamspeakApiClientAuthenticationError,
    TeamspeakApiClientCommunicationError,
    _as_int,
)

from .const import CLIENTS_RAW, SERVER_DATA, SERVER_INFO_RAW

OPEN_CONNECTION = "custom_components.teamspeak.api.asyncio.open_connection"
GREETING = (
    b"TS3\n\r"
    b'Welcome to the TeamSpeak 3 ServerQuery interface, type "help" for a list '
    b'of commands and "help <command>" for information on a specific command.\n\r'
)


def _line(text: str) -> bytes:
    return text.encode("utf-8") + b"\n\r"


def _wire_props(props: Mapping[str, Any]) -> str:
    """Serialize properties like a ServerQuery server (independent serializer)."""
    parts: list[str] = []
    for key, value in props.items():
        escaped = (
            str(value)
            .replace("\\", "\\\\")
            .replace("/", "\\/")
            .replace(" ", "\\s")
            .replace("|", "\\p")
        )
        parts.append(f"{key}={escaped}")
    return " ".join(parts)


def _ok(data: str | None = None) -> bytes:
    prefix = _line(data) if data is not None else b""
    return prefix + _line("error id=0 msg=ok")


def _default_handler(command: str) -> bytes | None:
    if command.startswith("login ") or command.startswith("use sid="):
        return _ok()
    if command == "serverinfo":
        return _ok(_wire_props(SERVER_INFO_RAW))
    if command == "clientlist":
        return _ok("|".join(_wire_props(client) for client in CLIENTS_RAW))
    if command == "channellist":
        return _ok(_wire_props({"channel_name": "Lobby"}))
    return None


class _FakeWriter:
    """In-memory stand-in for asyncio.StreamWriter."""

    def __init__(
        self,
        reader: asyncio.StreamReader,
        handler: Callable[[str], bytes | None] | None,
        *,
        drain_exc: Exception | None = None,
        close_exc: Exception | None = None,
    ) -> None:
        self._reader = reader
        self._handler = handler
        self.drain_exc = drain_exc
        self._close_exc = close_exc
        self.written: list[bytes] = []
        self.closed = False

    def write(self, data: bytes) -> None:
        self.written.append(data)
        if self._handler is not None:
            response = self._handler(data.decode("utf-8").removesuffix("\n\r"))
            if response:
                self._reader.feed_data(response)

    async def drain(self) -> None:
        if self.drain_exc is not None:
            raise self.drain_exc

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self._reader.feed_eof()
        if self._close_exc is not None:
            raise self._close_exc

    async def wait_closed(self) -> None:
        return None


class _FakeConnection:
    """Scripted ServerQuery connection backed by a real in-memory StreamReader."""

    def __init__(
        self,
        handler: Callable[[str], bytes | None] | None = _default_handler,
        *,
        greeting: bytes | None = GREETING,
        limit: int = 65536,
        drain_exc: Exception | None = None,
        close_exc: Exception | None = None,
    ) -> None:
        self.reader = asyncio.StreamReader(limit=limit)
        if greeting:
            self.reader.feed_data(greeting)
        self.writer = _FakeWriter(
            self.reader,
            handler,
            drain_exc=drain_exc,
            close_exc=close_exc,
        )


def _open_connections(*items: _FakeConnection | Exception):
    side_effect: list[Any] = [
        (item.reader, item.writer) if isinstance(item, _FakeConnection) else item
        for item in items
    ]
    return patch(OPEN_CONNECTION, new=AsyncMock(side_effect=side_effect))


async def test_timeout_default_is_ten_seconds() -> None:
    """The documented 10 second timeout is configured by default."""
    assert TIMEOUT == 10


async def test_get_data_uses_serverquery_wire_protocol() -> None:
    """Test handshake, login, use and queries and normalized data."""
    conn = _FakeConnection()
    with _open_connections(conn) as open_connection:
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        data = await client.get_data()

        open_connection.assert_awaited_once()
        assert open_connection.await_args.args[:2] == ("127.0.0.1", 10011)
        assert conn.writer.written[:5] == [
            b"login client_login_name=serveradmin client_login_password=secret\n\r",
            b"use sid=1\n\r",
            b"serverinfo\n\r",
            b"clientlist\n\r",
            b"channellist\n\r",
        ]
        assert data == SERVER_DATA
        assert data["serverinfo"]["version"] == "3.13.7"
        assert data["serverinfo"]["active_clients"] == 2

        await client.close()
        assert conn.writer.written[-1] == b"quit\n\r"
        assert conn.writer.closed
        assert client._session is None


async def test_get_data_strips_host_and_uses_custom_port() -> None:
    """Host whitespace is stripped and custom port is passed to open_connection."""
    conn = _FakeConnection()
    with _open_connections(conn) as open_connection:
        client = TeamspeakApiClient(" 127.0.0.1 ", "u", "p", port=10012)
        await client.get_data()
        await client.close()

    assert open_connection.await_args.args[:2] == ("127.0.0.1", 10012)


async def test_custom_virtual_server_id_sends_use_sid() -> None:
    """A non-default virtual server id is selected on every poll."""
    conn = _FakeConnection()
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "u", "p", virtual_server_id=3)
        await client.get_data()
        await client.get_data()
        await client.close()

    uses = [line for line in conn.writer.written if line.startswith(b"use ")]
    assert uses == [b"use sid=3\n\r", b"use sid=3\n\r"]


async def test_session_reused_for_sequential_polls() -> None:
    """A healthy session is reused without logging in again."""
    conn = _FakeConnection()
    with _open_connections(conn) as open_connection:
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        await client.get_data()
        await client.get_data()
        await client.close()

    open_connection.assert_awaited_once()
    logins = [line for line in conn.writer.written if line.startswith(b"login ")]
    uses = [line for line in conn.writer.written if line.startswith(b"use ")]
    assert len(logins) == 1
    assert len(uses) == 2


async def test_concurrent_get_data_is_serialized() -> None:
    """Concurrent polls share one session without interleaving commands."""
    conn = _FakeConnection()
    with _open_connections(conn) as open_connection:
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        results = await asyncio.gather(client.get_data(), client.get_data())
        await client.close()

    assert results == [SERVER_DATA, SERVER_DATA]
    open_connection.assert_awaited_once()


async def test_greeting_timeout_drops_session() -> None:
    """A server that never sends the full greeting times out instead of hanging."""
    conn = _FakeConnection(greeting=b"TS3\n\r")
    with (
        patch("custom_components.teamspeak.api.TIMEOUT", 0.05),
        _open_connections(conn),
    ):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        with pytest.raises(TeamspeakApiClientCommunicationError, match="Timed out"):
            await client.get_data()

    assert conn.writer.closed
    assert client._session is None
    assert not any(line.startswith(b"login ") for line in conn.writer.written)


async def test_login_timeout_drops_session_and_hides_password() -> None:
    """A silent login reply times out and never leaks the password."""
    password = "SuperSecret!123"

    def handler(command: str) -> bytes | None:
        if command.startswith("login "):
            return None
        return _default_handler(command)

    conn = _FakeConnection(handler)
    with (
        patch("custom_components.teamspeak.api.TIMEOUT", 0.05),
        _open_connections(conn),
        pytest.raises(TeamspeakApiClientCommunicationError, match="Timed out") as info,
    ):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", password)
        await client.get_data()

    assert password not in str(info.value)
    assert password not in repr(info.value.args)
    assert conn.writer.closed
    assert client._session is None


async def test_serverinfo_timeout_closes_connection() -> None:
    """A server that stops answering after login does not hang get_data()."""

    def handler(command: str) -> bytes | None:
        if command == "serverinfo":
            return None
        return _default_handler(command)

    conn = _FakeConnection(handler)
    with (
        patch("custom_components.teamspeak.api.TIMEOUT", 0.05),
        _open_connections(conn),
    ):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        with pytest.raises(TeamspeakApiClientCommunicationError, match="Timed out"):
            await asyncio.wait_for(client.get_data(), timeout=2)

    assert conn.writer.closed
    assert client._session is None


async def test_reconnects_cleanly_after_timeout() -> None:
    """After a timeout the broken session is dropped and a fresh login happens."""

    def failing_handler(command: str) -> bytes | None:
        if command == "serverinfo":
            return None
        return _default_handler(command)

    broken = _FakeConnection(failing_handler)
    healthy = _FakeConnection()
    with (
        patch("custom_components.teamspeak.api.TIMEOUT", 0.05),
        _open_connections(broken, healthy) as open_connection,
    ):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        with pytest.raises(TeamspeakApiClientCommunicationError):
            await client.get_data()
        assert client._session is None

        data = await client.get_data()
        await client.close()

    assert data == SERVER_DATA
    assert open_connection.await_count == 2
    assert broken.writer.closed
    assert healthy.writer.written[0].startswith(b"login ")
    assert healthy.writer.written[1] == b"use sid=1\n\r"


async def test_open_connection_error_becomes_communication_error() -> None:
    """Connection failures are wrapped and do not leave a session behind."""
    with _open_connections(OSError("Connection refused")):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        with pytest.raises(TeamspeakApiClientCommunicationError):
            await client.get_data()

    assert client._session is None


async def test_eof_during_greeting_becomes_communication_error() -> None:
    """Premature EOF in the banner is a communication error and closes writer."""
    reader = asyncio.StreamReader()
    reader.feed_data(b"TS3\n")
    reader.feed_eof()
    conn = _FakeConnection()
    with patch(OPEN_CONNECTION, new=AsyncMock(return_value=(reader, conn.writer))):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        with pytest.raises(TeamspeakApiClientCommunicationError):
            await client.get_data()

    assert conn.writer.closed
    assert client._session is None


async def test_eof_during_command_becomes_communication_error() -> None:
    """EOF before an error terminator drops the session."""

    def handler(command: str) -> bytes | None:
        if command == "clientlist":
            return None
        return _default_handler(command)

    conn = _FakeConnection(handler)
    original_write = conn.writer.write

    def write_and_eof(data: bytes) -> None:
        original_write(data)
        if data.startswith(b"clientlist"):
            conn.reader.feed_eof()

    with _open_connections(conn), patch.object(conn.writer, "write", write_and_eof):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        with pytest.raises(TeamspeakApiClientCommunicationError):
            await client.get_data()

    assert conn.writer.closed
    assert client._session is None


async def test_line_limit_overrun_becomes_communication_error() -> None:
    """Oversized responses cannot break the session handling."""

    def handler(command: str) -> bytes | None:
        if command == "serverinfo":
            return b"x" * 200
        return _default_handler(command)

    conn = _FakeConnection(handler, limit=64)
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        with pytest.raises(TeamspeakApiClientCommunicationError):
            await client.get_data()

    assert conn.writer.closed
    assert client._session is None


@pytest.mark.parametrize("error_id", [520, 527])
async def test_authentication_error_on_login(error_id: int) -> None:
    """Rejected credentials raise AuthenticationError and close the session."""

    def handler(command: str) -> bytes | None:
        if command.startswith("login "):
            return _line(f"error id={error_id} msg=invalid loginname or password")
        return _default_handler(command)

    conn = _FakeConnection(handler)
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "wrong")
        with pytest.raises(TeamspeakApiClientAuthenticationError):
            await client.get_data()

    assert conn.writer.closed
    assert client._session is None
    assert b"quit\n\r" not in conn.writer.written


async def test_authentication_error_on_use_drops_session() -> None:
    """Auth failures after login also drop the session."""

    def handler(command: str) -> bytes | None:
        if command.startswith("use "):
            return _line("error id=520 msg=not logged in")
        return _default_handler(command)

    conn = _FakeConnection(handler)
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        with pytest.raises(TeamspeakApiClientAuthenticationError):
            await client.get_data()

    assert client._session is None
    assert conn.writer.closed


async def test_non_auth_query_error_unescapes_message() -> None:
    """Non-zero error ids become CommunicationError with unescaped msg."""
    conn = _FakeConnection(
        lambda command: (
            _line(r"error id=1793 msg=invalid\scommand\pname")
            if command == "serverinfo"
            else _default_handler(command)
        )
    )
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        with pytest.raises(TeamspeakApiClientCommunicationError) as info:
            await client.get_data()

    assert "1793" in str(info.value)
    assert "invalid command|name" in str(info.value)
    assert client._session is None
    assert conn.writer.closed
    assert b"quit\n\r" not in conn.writer.written


async def test_error_without_msg_still_reports_id() -> None:
    """A ServerQuery error line without msg still carries the numeric id."""
    conn = _FakeConnection(
        lambda command: (
            _line("error id=1024")
            if command == "serverinfo"
            else _default_handler(command)
        )
    )
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        with pytest.raises(TeamspeakApiClientCommunicationError, match="1024"):
            await client.get_data()


@pytest.mark.parametrize(
    "raw_error",
    ["error", "error msg=ok", "error id=abc msg=bad"],
    ids=["bare", "missing-id", "non-int-id"],
)
async def test_malformed_error_line_becomes_communication_error(
    raw_error: str,
) -> None:
    """Malformed error lines never escape as raw parser exceptions."""
    conn = _FakeConnection(
        lambda command: (
            _line(raw_error) if command == "serverinfo" else _default_handler(command)
        )
    )
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        with pytest.raises(TeamspeakApiClientCommunicationError):
            await client.get_data()

    assert conn.writer.closed
    assert client._session is None


async def test_empty_serverinfo_becomes_communication_error() -> None:
    """An empty serverinfo data line is rejected cleanly."""
    conn = _FakeConnection(
        lambda command: (
            _line("") + _line("error id=0 msg=ok")
            if command == "serverinfo"
            else _default_handler(command)
        )
    )
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        with pytest.raises(TeamspeakApiClientCommunicationError):
            await client.get_data()

    assert client._session is None
    assert conn.writer.closed


async def test_missing_serverinfo_line_becomes_communication_error() -> None:
    """A response with no serverinfo data lines is rejected cleanly."""
    conn = _FakeConnection(
        lambda command: _ok() if command == "serverinfo" else _default_handler(command)
    )
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        with pytest.raises(TeamspeakApiClientCommunicationError):
            await client.get_data()


async def test_notify_and_blank_lines_are_skipped() -> None:
    """Asynchronous notify lines and blank lines are not parsed as properties."""

    def handler(command: str) -> bytes | None:
        if command == "channellist":
            return (
                _line("notifyserver channel=1")
                + b"\n\r"
                + _ok(_wire_props({"channel_name": "Lobby"}))
            )
        return _default_handler(command)

    conn = _FakeConnection(handler)
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        data = await client.get_data()
        await client.close()

    assert data["channels"] == [{"channel_name": "Lobby"}]


async def test_escaped_values_and_pipe_separators() -> None:
    """Values with escaped spaces, pipes, slashes and backslashes parse correctly."""
    info = dict(SERVER_INFO_RAW)
    info["virtualserver_name"] = r"TS3 | Main / DE \ Test"
    clients_wire = (
        _wire_props({"client_nickname": "Alice|Bob", "client_type": "0"})
        + "|"
        + _wire_props({"client_nickname": r"Peter\s", "client_type": "1"})
        + "|"
    )

    def handler(command: str) -> bytes | None:
        if command == "serverinfo":
            return _ok(_wire_props(info) + "  bareflag ")
        if command == "clientlist":
            return _ok(clients_wire)
        return _default_handler(command)

    conn = _FakeConnection(handler)
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        data = await client.get_data()

    assert data["serverinfo"]["name"] == r"TS3 | Main / DE \ Test"
    assert data["clients"] == [
        {"client_nickname": "Alice|Bob", "client_type": "0"},
        {"client_nickname": r"Peter\s", "client_type": "1"},
    ]


async def test_login_escapes_special_characters_and_prevents_injection() -> None:
    """Username/password are escaped so they cannot inject ServerQuery commands."""
    username = r"user name|one"
    password = "p\nass\\word|2"
    conn = _FakeConnection()

    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", username, password)
        await client.get_data()
        await client.close()

    login_bytes = conn.writer.written[0]
    assert login_bytes.count(b"\n\r") == 1
    assert login_bytes == (
        b"login client_login_name=user\\sname\\pone "
        b"client_login_password=p\\nass\\\\word\\p2\n\r"
    )


async def test_non_utf8_bytes_in_values_are_replaced() -> None:
    """Stray non-UTF-8 bytes from clients do not crash the whole poll."""

    def handler(command: str) -> bytes | None:
        if command == "clientlist":
            return b"client_nickname=Bad\xffName client_type=0\n\rerror id=0 msg=ok\n\r"
        return _default_handler(command)

    conn = _FakeConnection(handler)
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        data = await client.get_data()

    assert len(data["clients"]) == 1
    assert "\ufffd" in data["clients"][0]["client_nickname"]


async def test_non_string_and_missing_version_and_client_types() -> None:
    """Version and client counting handle edge cases like before."""
    info = dict(SERVER_INFO_RAW)
    info["virtualserver_version"] = "3137"
    clients = [
        {"client_nickname": "Alice"},
        {"client_nickname": "q", "client_type": "1"},
    ]

    def handler(command: str) -> bytes | None:
        if command == "serverinfo":
            return _ok(_wire_props(info))
        if command == "clientlist":
            return _ok("|".join(_wire_props(c) for c in clients))
        if command == "channellist":
            return _ok()
        return _default_handler(command)

    conn = _FakeConnection(handler)
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "u", "p")
        data = await client.get_data()

    assert data["serverinfo"]["version"] == "3137"
    assert data["serverinfo"]["active_clients"] == 1
    assert data["channels"] == []

    no_version = dict(SERVER_INFO_RAW)
    no_version.pop("virtualserver_version")
    conn2 = _FakeConnection(
        lambda command: (
            _ok(_wire_props(no_version))
            if command == "serverinfo"
            else _default_handler(command)
        )
    )
    with _open_connections(conn2):
        client2 = TeamspeakApiClient("127.0.0.1", "u", "p")
        data2 = await client2.get_data()
    assert data2["serverinfo"]["version"] is None


async def test_unexpected_error_wrapped_and_closes_session(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Unexpected exceptions become CommunicationError and close the writer."""
    conn = _FakeConnection(drain_exc=RuntimeError("unexpected boom"))
    with (
        caplog.at_level(logging.DEBUG),
        _open_connections(conn),
        pytest.raises(TeamspeakApiClientCommunicationError, match="Unexpected error"),
    ):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        await client.get_data()

    assert conn.writer.closed
    assert client._session is None


async def test_cancellation_drops_session() -> None:
    """Cancelling an in-flight poll closes the transport so framing stays clean."""
    conn = _FakeConnection(
        lambda command: None if command == "serverinfo" else _default_handler(command)
    )
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "serveradmin", "secret")
        task = asyncio.create_task(client.get_data())
        await asyncio.sleep(0.02)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert conn.writer.closed
    assert client._session is None


async def test_close_is_idempotent() -> None:
    """close() sends quit once, closes the writer and drops the session."""
    conn = _FakeConnection()
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "u", "p")
        await client.close()  # no session yet: no-op
        await client.get_data()
        await client.close()
        await client.close()

    assert client._session is None
    assert conn.writer.closed
    assert conn.writer.written.count(b"quit\n\r") == 1


async def test_close_swallows_quit_drain_error() -> None:
    """A broken pipe while sending quit does not break close()."""
    conn = _FakeConnection()
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "u", "p")
        await client.get_data()
        conn.writer.drain_exc = OSError("broken pipe")
        await client.close()

    assert client._session is None
    assert conn.writer.closed


async def test_close_swallows_writer_close_error() -> None:
    """A failing transport close does not propagate out of close()."""
    conn = _FakeConnection(close_exc=RuntimeError("already gone"))
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "u", "p")
        await client.get_data()
        await client.close()

    assert client._session is None


async def test_error_cleanup_survives_failing_close() -> None:
    """An error path still raises the mapped error even if writer.close fails."""
    conn = _FakeConnection(
        close_exc=RuntimeError("close failed"),
        handler=lambda command: (
            _line("error id=1793 msg=nope")
            if command == "serverinfo"
            else _default_handler(command)
        ),
    )
    with _open_connections(conn):
        client = TeamspeakApiClient("127.0.0.1", "u", "p")
        with pytest.raises(TeamspeakApiClientCommunicationError, match="1793"):
            await client.get_data()


async def test_close_while_poll_hangs_does_not_deadlock() -> None:
    """close() does not wait on the poll lock while a poll is hanging."""
    conn = _FakeConnection(
        lambda command: None if command == "serverinfo" else _default_handler(command)
    )
    with (
        patch("custom_components.teamspeak.api.TIMEOUT", 5),
        _open_connections(conn),
    ):
        client = TeamspeakApiClient("127.0.0.1", "u", "p")
        task = asyncio.create_task(client.get_data())
        await asyncio.sleep(0.05)
        assert any(line.startswith(b"serverinfo") for line in conn.writer.written)

        await asyncio.wait_for(client.close(), timeout=1)
        with pytest.raises(TeamspeakApiClientCommunicationError):
            await asyncio.wait_for(task, timeout=1)

    assert conn.writer.closed
    assert client._session is None


def test_escape_and_unescape_roundtrip() -> None:
    """Official TS3 escape sequences roundtrip, including literal escape strings."""
    assert api._escape("Hello World") == r"Hello\sWorld"
    assert api._escape(r"\s") == r"\\s"
    assert api._unescape(r"\\s") == r"\s"
    assert api._escape("a|b/c\\d") == r"a\pb\/c\\d"
    assert api._unescape(r"a\pb\/c\\d") == "a|b/c\\d"
    assert api._unescape("trailing\\") == "trailing\\"
    assert api._unescape(r"unknown\qx") == r"unknown\qx"

    samples = [
        "",
        "plain",
        r"\s",
        r"\p",
        r"\n",
        "trailing\\",
        "  lead and trail  ",
        "a|b/c\\d",
        "a\a\b\f\n\r\t\v end",
        "pass=word",
        "äöü€",
        r"\s literal \p escape \/ slash",
    ]
    for sample in samples:
        assert api._unescape(api._escape(sample)) == sample


def test_parse_properties_handles_flags_and_empty_tokens() -> None:
    """Property parser handles values containing '=' and bare flags."""
    assert api._parse_properties("a=1 b flagonly x=k=v") == {
        "a": "1",
        "b": "",
        "flagonly": "",
        "x": "k=v",
    }


def test_as_int_handles_none_and_invalid_values() -> None:
    """Malformed ServerQuery numbers become None."""
    assert _as_int(None) is None
    assert _as_int("42") == 42
    assert _as_int("not-a-number") is None
