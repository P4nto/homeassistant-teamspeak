"""API client for a TeamSpeak 3 Server."""

from __future__ import annotations

import asyncio
import logging
from typing import TypedDict

_LOGGER = logging.getLogger(__package__)

PORT = 10011
TIMEOUT = 10
VIRTUAL_SERVER_ID = 1

_AUTH_ERROR_IDS = {520, 527}
_STREAM_LIMIT = 1024 * 1024
_LINE_END = b"\n\r"

# Official TeamSpeak 3 ServerQuery escape table (https://www.teamspeak.com).
_ESCAPE_MAP = {
    "\\": "\\\\",
    "/": "\\/",
    " ": "\\s",
    "|": "\\p",
    "\a": "\\a",
    "\b": "\\b",
    "\f": "\\f",
    "\n": "\\n",
    "\r": "\\r",
    "\t": "\\t",
    "\v": "\\v",
}
_UNESCAPE_MAP = {escaped[1]: raw for raw, escaped in _ESCAPE_MAP.items()}


class TeamspeakApiClientError(Exception):
    """Base exception for the TeamSpeak API client."""


class TeamspeakApiClientAuthenticationError(TeamspeakApiClientError):
    """Raised when the ServerQuery credentials are rejected."""


class TeamspeakApiClientCommunicationError(TeamspeakApiClientError):
    """Raised when the TeamSpeak server cannot be reached or queried."""


class _ServerQueryError(Exception):
    """Internal ServerQuery error response with numeric id and decoded message."""

    def __init__(self, error_id: int, message: str) -> None:
        super().__init__(f"id={error_id} msg={message}")
        self.error_id = error_id


class TeamspeakServerInfo(TypedDict):
    """Normalized server information."""

    unique_identifier: str | None
    status: str | None
    name: str | None
    platform: str | None
    port: int | None
    version: str | None
    maxclients: int | None
    reservedslots: int | None
    clientsonline: int | None
    active_clients: int
    clientconnections: int | None
    channelsonline: int | None
    created: int | None
    uptime: int | None


class TeamspeakData(TypedDict):
    """Data returned by the TeamSpeak API client."""

    clients: list[dict[str, str]]
    serverinfo: TeamspeakServerInfo
    channels: list[dict[str, str]]


def _as_int(value: str | None) -> int | None:
    """Convert a ServerQuery value to an integer."""
    if value is None:
        return None
    try:
        return int(value)
    except TypeError, ValueError:
        return None


def _escape(value: str) -> str:
    """Escape a value according to the TeamSpeak 3 ServerQuery rules."""
    return "".join(_ESCAPE_MAP.get(char, char) for char in value)


def _unescape(value: str) -> str:
    """Unescape a ServerQuery value in a single pass."""
    result: list[str] = []
    index = 0
    length = len(value)
    while index < length:
        char = value[index]
        if char == "\\" and index + 1 < length:
            following = value[index + 1]
            if following in _UNESCAPE_MAP:
                result.append(_UNESCAPE_MAP[following])
                index += 2
                continue
        result.append(char)
        index += 1
    return "".join(result)


def _parse_properties(line: str) -> dict[str, str]:
    """Parse a space-separated ServerQuery property list into a dict."""
    props: dict[str, str] = {}
    for item in line.split(" "):
        if not item:
            continue
        key, _, value = item.partition("=")
        props[key] = _unescape(value)
    return props


async def _read_line(reader: asyncio.StreamReader) -> str:
    """Read one \\n\\r-terminated line and decode it tolerantly."""
    raw = await reader.readuntil(_LINE_END)
    return raw[: -len(_LINE_END)].decode("utf-8", errors="replace")


async def _execute(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    command: str,
) -> list[dict[str, str]]:
    """Send one command and return its data rows up to the error terminator."""
    writer.write(command.encode("utf-8") + _LINE_END)
    await writer.drain()

    lines: list[str] = []
    while True:
        line = await _read_line(reader)
        if line == "error" or line.startswith("error "):
            props = _parse_properties(line[6:] if line.startswith("error ") else "")
            try:
                error_id = int(props["id"])
            except (KeyError, ValueError) as err:
                raise ValueError("Malformed ServerQuery error response") from err
            if error_id != 0:
                raise _ServerQueryError(error_id, props.get("msg", ""))
            return [
                _parse_properties(item)
                for entry in lines
                for item in entry.split("|")
                if item
            ]
        if line and not line.startswith("notify"):
            lines.append(line)


class TeamspeakApiClient:
    """Asynchronous client for the TeamSpeak 3 ServerQuery interface."""

    def __init__(
        self,
        host: str,
        username: str,
        password: str,
        port: int = PORT,
        virtual_server_id: int = VIRTUAL_SERVER_ID,
    ) -> None:
        """Initialize the API client."""
        self._host = host.strip()
        self._username = username
        self._password = password
        self._port = port
        self._virtual_server_id = virtual_server_id
        self._session: tuple[asyncio.StreamReader, asyncio.StreamWriter] | None = None
        self._lock = asyncio.Lock()

    async def _open_session(
        self,
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        """Open a TCP connection, read the banner and log in."""
        reader, writer = await asyncio.open_connection(
            self._host, self._port, limit=_STREAM_LIMIT
        )
        self._session = (reader, writer)
        await _read_line(reader)
        await _read_line(reader)
        await _execute(
            reader,
            writer,
            "login "
            f"client_login_name={_escape(self._username)} "
            f"client_login_password={_escape(self._password)}",
        )
        return reader, writer

    def _drop_session(self) -> None:
        """Drop and close the current transport synchronously without raising."""
        session = self._session
        self._session = None
        if session is None:
            return
        _, writer = session
        try:
            writer.close()
        except Exception:
            _LOGGER.debug("Error while closing the TeamSpeak transport", exc_info=True)

    async def get_data(self) -> TeamspeakData:
        """Fetch the current server state asynchronously.

        Every network step shares one overall TIMEOUT budget. Any failure or
        cancellation closes and drops the session so a broken or half-selected
        connection is never reused.
        """
        async with self._lock:
            try:
                async with asyncio.timeout(TIMEOUT):
                    reader, writer = self._session or await self._open_session()
                    await _execute(reader, writer, f"use sid={self._virtual_server_id}")
                    serverinfo_rows = await _execute(reader, writer, "serverinfo")
                    clients = await _execute(reader, writer, "clientlist")
                    channels = await _execute(reader, writer, "channellist")
                    serverinfo = serverinfo_rows[0]
            except asyncio.CancelledError:
                self._drop_session()
                raise
            except TimeoutError as err:
                self._drop_session()
                raise TeamspeakApiClientCommunicationError(
                    "Timed out communicating with the TeamSpeak server"
                ) from err
            except _ServerQueryError as err:
                self._drop_session()
                if err.error_id in _AUTH_ERROR_IDS:
                    raise TeamspeakApiClientAuthenticationError(
                        "The TeamSpeak ServerQuery credentials were rejected"
                    ) from err
                raise TeamspeakApiClientCommunicationError(
                    f"TeamSpeak ServerQuery error: {err}"
                ) from err
            except (
                OSError,
                EOFError,
                asyncio.LimitOverrunError,
                IndexError,
                KeyError,
                ValueError,
            ) as err:
                self._drop_session()
                raise TeamspeakApiClientCommunicationError(
                    f"Could not read data from the TeamSpeak server: {err}"
                ) from err
            except Exception as err:
                self._drop_session()
                _LOGGER.debug(
                    "Unexpected error while querying TeamSpeak", exc_info=True
                )
                raise TeamspeakApiClientCommunicationError(
                    "Unexpected error while communicating with the TeamSpeak server"
                ) from err

        version = str(serverinfo.get("virtualserver_version") or "").split(maxsplit=1)
        active_clients = sum(
            1 for client in clients if client.get("client_type") != "1"
        )

        return {
            "clients": list(clients),
            "serverinfo": {
                "unique_identifier": serverinfo.get("virtualserver_unique_identifier"),
                "status": serverinfo.get("virtualserver_status"),
                "name": serverinfo.get("virtualserver_name"),
                "platform": serverinfo.get("virtualserver_platform"),
                "port": _as_int(serverinfo.get("virtualserver_port")),
                "version": version[0] if version else None,
                "maxclients": _as_int(serverinfo.get("virtualserver_maxclients")),
                "reservedslots": _as_int(
                    serverinfo.get("virtualserver_reserved_slots")
                ),
                "clientsonline": _as_int(serverinfo.get("virtualserver_clientsonline")),
                "active_clients": active_clients,
                "clientconnections": _as_int(
                    serverinfo.get("virtualserver_client_connections")
                ),
                "channelsonline": _as_int(
                    serverinfo.get("virtualserver_channelsonline")
                ),
                "created": _as_int(serverinfo.get("virtualserver_created")),
                "uptime": _as_int(serverinfo.get("virtualserver_uptime")),
            },
            "channels": list(channels),
        }

    async def close(self) -> None:
        """Close the ServerQuery session without blocking or raising.

        Intentionally does not acquire the update lock so an in-flight hanging
        poll is never deadlocked and cannot delay session teardown.
        """
        session = self._session
        if session is None:
            return
        _, writer = session
        try:
            writer.write(b"quit\n\r")
            await asyncio.wait_for(writer.drain(), timeout=1)
        except Exception:
            _LOGGER.debug("Error while sending quit to TeamSpeak", exc_info=True)
        self._drop_session()
