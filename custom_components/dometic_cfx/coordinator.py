"""Polling coordinator for the Dometic CFX."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from datetime import datetime, timedelta
import errno
import logging
import socket

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    BACKOFF_SECONDS,
    DOMAIN,
    IO_TIMEOUT_SECONDS,
    SCAN_INTERVAL_SECONDS,
)
from .protocol import (
    RESP_HEADER,
    RESP_LEN,
    CfxState,
    ProtocolError,
    build_set_battery_request,
    build_set_power_request,
    build_set_temp_request,
    build_status_request,
    parse_response,
)

_LOGGER = logging.getLogger(__name__)

IO_ERRORS = (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, ProtocolError)

STATUS_OK = "verbunden"
STATUS_REFUSED = "abgelehnt"
STATUS_UNREACHABLE = "nicht_erreichbar"
STATUS_INVALID = "ungueltige_antwort"
STATUS_UNKNOWN = "unbekannt"
STATUSES = [STATUS_OK, STATUS_REFUSED, STATUS_UNREACHABLE, STATUS_INVALID, STATUS_UNKNOWN]

_STATUS_TEXT = {
    STATUS_REFUSED: "Box lehnt die Verbindung ab (App-Dienst der Box hängt)",
    STATUS_UNREACHABLE: "Box nicht erreichbar (WLAN der Box aus oder Brücke nicht verbunden)",
    STATUS_INVALID: "Box antwortet nicht gültig",
}


def classify_error(err: BaseException) -> str:
    """Map a connection error to a short status."""
    if isinstance(err, ConnectionRefusedError) or (
        isinstance(err, OSError) and err.errno == errno.ECONNREFUSED
    ):
        return STATUS_REFUSED
    if isinstance(err, (ProtocolError, asyncio.IncompleteReadError)):
        return STATUS_INVALID
    return STATUS_UNREACHABLE


async def _read_frame(reader: asyncio.StreamReader) -> bytes:
    """Read one response frame, skipping stray bytes until the header."""
    while True:
        first = await asyncio.wait_for(reader.readexactly(1), IO_TIMEOUT_SECONDS)
        if first[0] == RESP_HEADER:
            break
    rest = await asyncio.wait_for(
        reader.readexactly(RESP_LEN - 1), IO_TIMEOUT_SECONDS
    )
    return first + rest


async def async_exchange(host: str, port: int, frame: bytes) -> CfxState:
    """Open a connection, send one frame, read one status frame, close."""
    reader, writer = await asyncio.wait_for(
        asyncio.open_connection(host, port), IO_TIMEOUT_SECONDS
    )
    try:
        writer.write(frame)
        await writer.drain()
        data = await _read_frame(reader)
    finally:
        writer.close()
        with suppress(Exception):
            await writer.wait_closed()
    return parse_response(data)


def _describe(err: BaseException) -> str:
    """Error text; a bare timeout has an empty message."""
    return str(err) or type(err).__name__


class CfxConnection:
    """One long-lived TCP connection to the cooler, reopened on error."""

    def __init__(self, host: str, port: int) -> None:
        self._host = host
        self._port = port
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None

    @property
    def connected(self) -> bool:
        return self._writer is not None and not self._writer.is_closing()

    async def _open(self) -> None:
        self._reader, self._writer = await asyncio.wait_for(
            asyncio.open_connection(self._host, self._port), IO_TIMEOUT_SECONDS
        )
        sock = self._writer.get_extra_info("socket")
        if sock is not None:
            with suppress(OSError):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        _LOGGER.debug("Connected to CFX at %s:%s", self._host, self._port)

    async def close(self) -> None:
        writer, self._reader, self._writer = self._writer, None, None
        if writer is None:
            return
        writer.close()
        with suppress(Exception):
            await writer.wait_closed()

    async def _drain_stale(self) -> None:
        """Drop bytes the cooler sent outside of an exchange."""
        assert self._reader is not None
        while True:
            try:
                chunk = await asyncio.wait_for(self._reader.read(256), 0.05)
            except asyncio.TimeoutError:
                return
            if not chunk:
                raise asyncio.IncompleteReadError(b"", None)

    async def _exchange_once(self, frame: bytes) -> CfxState:
        if not self.connected:
            await self._open()
        assert self._reader is not None and self._writer is not None
        await self._drain_stale()
        self._writer.write(frame)
        await self._writer.drain()
        return parse_response(await _read_frame(self._reader))

    async def exchange(self, frame: bytes) -> CfxState:
        """Send a frame; a reused connection that fails is retried once fresh."""
        reused = self.connected
        try:
            return await self._exchange_once(frame)
        except IO_ERRORS as err:
            await self.close()
            if not reused:
                raise
            _LOGGER.debug("Reused CFX connection failed (%s), reconnecting", err)
        try:
            return await self._exchange_once(frame)
        except IO_ERRORS:
            await self.close()
            raise


class CfxCoordinator(DataUpdateCoordinator[CfxState]):
    """Polls the cooler over one long-lived connection, backing off on errors."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
        )
        self._conn = CfxConnection(entry.data[CONF_HOST], entry.data[CONF_PORT])
        self._lock = asyncio.Lock()
        self._failures = 0
        self.status: str = STATUS_UNKNOWN
        self.last_error: str | None = None
        self.last_success: datetime | None = None

    async def _exchange(self, frame: bytes) -> CfxState:
        async with self._lock:
            return await self._conn.exchange(frame)

    @property
    def failures(self) -> int:
        return self._failures

    def _mark_ok(self) -> None:
        self.status = STATUS_OK
        self.last_error = None
        self.last_success = dt_util.utcnow()
        self._set_backoff(failed=False)

    def _mark_failed(self, err: BaseException) -> str:
        self.status = classify_error(err)
        self.last_error = f"{_STATUS_TEXT[self.status]}: {_describe(err)}"
        self._set_backoff(failed=True)
        return _STATUS_TEXT[self.status]

    def _set_backoff(self, failed: bool) -> None:
        if failed:
            self._failures += 1
            seconds = BACKOFF_SECONDS[min(self._failures, len(BACKOFF_SECONDS)) - 1]
        else:
            if self._failures:
                _LOGGER.info("CFX reachable again after %s failed polls", self._failures)
            self._failures = 0
            seconds = SCAN_INTERVAL_SECONDS
        self.update_interval = timedelta(seconds=seconds)

    async def _async_update_data(self) -> CfxState:
        try:
            state = await self._exchange(build_status_request())
        except IO_ERRORS as err:
            text = self._mark_failed(err)
            self.hass.loop.call_soon(self.async_update_listeners)
            raise UpdateFailed(
                f"{text}; nächster Versuch in "
                f"{int(self.update_interval.total_seconds())} s ({_describe(err)})"
            ) from err
        self._mark_ok()
        return state

    async def async_close(self) -> None:
        await self._conn.close()

    async def async_shutdown(self) -> None:
        await super().async_shutdown()
        await self._conn.close()

    async def _send(self, frame: bytes) -> None:
        try:
            state = await self._exchange(frame)
        except IO_ERRORS as err:
            text = self._mark_failed(err)
            self.async_update_listeners()
            raise HomeAssistantError(f"Befehl an die Kühlbox fehlgeschlagen: {text}") from err
        self._mark_ok()
        self.async_set_updated_data(state)

    async def async_set_temperature(self, temp_c: float) -> None:
        fahrenheit = self.data.fahrenheit if self.data else False
        await self._send(build_set_temp_request(temp_c, fahrenheit))

    async def async_set_battery_protection(self, level: int) -> None:
        await self._send(build_set_battery_request(level))

    async def async_set_power(self, on: bool) -> None:
        await self._send(build_set_power_request(on))
