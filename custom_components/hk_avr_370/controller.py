"""Shared state describes commands sent, never live receiver feedback."""
import asyncio
from collections import deque
import logging
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from .const import (DOMAIN, CONF_SOURCES, CONF_HOMEKIT_REMOTE, CONF_OSD_MODE,
                    CONF_BACK_EXITS_OSD, CONF_CYCLE_SOURCES,
                    OSD_KEYS, REMOTE_DEFAULTS, REMOTE_KEY_OPTIONS)
from .protocol import RemoteClient, COMMANDS, EXPERIMENTAL_COMMANDS, TEST_COMMANDS
from .explorer_state import ExplorerState

_LOGGER = logging.getLogger(__name__)

class Controller:
    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.client = RemoteClient(entry.data[CONF_HOST], entry.data[CONF_PORT])
        self.sources = list(dict.fromkeys(s.strip() for s in entry.data[CONF_SOURCES].split(",") if s.strip()))
        self.power = None
        self.source = None
        self.previous_source = None
        self.muted = None
        self.osd_active = False
        self.command_history = deque(maxlen=12)
        self.explorer = ExplorerState(self)
        self._store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.test_command = "mute-on"
        self.last_test = None
        self.last_response = None
        self._lock = asyncio.Lock()
        self.signal = f"{DOMAIN}_{entry.entry_id}_update"
        self.device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer="Harman Kardon", model="AVR 370", name=entry.title,
        )

    @property
    def cycle_sources(self):
        configured = self.entry.options.get(CONF_CYCLE_SOURCES, "")
        if isinstance(configured, str):
            selected = list(dict.fromkeys(x.strip() for x in configured.split(",") if x.strip() in self.sources))
            if selected:
                return selected
        return self.sources

    async def async_restore(self):
        """Restore the last sent source, never send a command on startup."""
        try:
            data = await self._store.async_load()
        except (OSError, HomeAssistantError):
            _LOGGER.warning("Unable to load previous source state", exc_info=True)
            return
        if isinstance(data, dict):
            if data.get("source") in self.sources:
                self.source = data["source"]
                if data.get("previous_source") in self.sources and data["previous_source"] != self.source:
                    self.previous_source = data["previous_source"]

    async def _save_sources(self):
        try:
            await self._store.async_save({
                "source": self.source,
                "previous_source": self.previous_source,
            })
        except (OSError, HomeAssistantError):
            _LOGGER.warning("Unable to save last sent source", exc_info=True)

    async def sync_osd_mode(self, active):
        """Correct the locally assumed mode without sending receiver commands."""
        async with self._lock:
            self.osd_active = active
            self.changed()

    def changed(self):
        async_dispatcher_send(self.hass, self.signal)

    async def send(self, command, parameter=""):
        async with self._lock:
            await self._send(command, parameter)

    async def _send(self, command, parameter="", *, capture_response=False):
        if command not in COMMANDS | EXPERIMENTAL_COMMANDS:
            raise HomeAssistantError("Unsupported command")
        if command == "source-selection" and parameter not in self.sources:
            raise HomeAssistantError("Unknown source. Use a configured input name.")
        try:
            response = await self.client.send(command, parameter, capture_response=capture_response)
        except (OSError, TimeoutError) as err:
            raise HomeAssistantError(
                f"AVR 370 at {self.client.host}:{self.client.port} did not accept the connection. "
                "Check network and power; the receiver may be in deep standby."
            ) from err
        if command == "power-on":
            self.power = True
        elif command == "power-off":
            self.power = False
            self.muted = None
            self.osd_active = False
        elif command == "source-selection":
            if parameter != self.source:
                self.previous_source = self.source
                self.source = parameter
                await self._save_sources()
        elif command == "info":
            self.osd_active = not self.osd_active
        elif command == "back" and self.entry.options.get(CONF_BACK_EXITS_OSD, True):
            self.osd_active = False
        elif command == "mute-on":
            self.muted = True
        elif command == "mute-off":
            self.muted = False
        elif command == "mute-toggle":
            # Never assume a starting mute state.
            self.muted = not self.muted if self.muted is not None else None
        self.command_history.append({
            "command": command, "parameter": parameter,
            "source": self.source, "mode": "osd" if self.osd_active else "normal",
        })
        _LOGGER.debug("AVR sent %s %s; source=%s, OSD=%s", command, parameter, self.source, self.osd_active)
        self.changed()
        return response

    async def cycle_source(self, direction):
        async with self._lock:
            await self._cycle_source(direction)

    async def _cycle_source(self, direction):
        sources = self.cycle_sources
        if not sources:
            return
        if self.source in sources:
            index = (sources.index(self.source) + direction) % len(sources)
        else:
            index = 0 if direction > 0 else len(sources) - 1
        await self._send("source-selection", sources[index])

    async def last_input(self):
        async with self._lock:
            await self._last_input()

    async def _last_input(self):
        if self.previous_source in self.sources:
            await self._send("source-selection", self.previous_source)

    async def handle_remote_key(self, key):
        """Serialize mode selection and commands to handle rapid key presses."""
        async with self._lock:
            if not self.entry.options.get(CONF_HOMEKIT_REMOTE, False):
                return
            if self.entry.options.get(CONF_OSD_MODE, True):
                if key == "information":
                    await self._send("info")
                    return
                if self.osd_active and key in OSD_KEYS:
                    await self._send(OSD_KEYS[key])
                    return
            if key == "arrow_up":
                action = "next_input"
            elif key == "arrow_down":
                action = "previous_in_list"
            elif key in REMOTE_KEY_OPTIONS:
                option = REMOTE_KEY_OPTIONS[key]
                action = self.entry.options.get(option, REMOTE_DEFAULTS[option])
            else:
                return
            if action == "none":
                return
            if action == "next_input":
                await self._cycle_source(1)
            elif action == "previous_in_list":
                await self._cycle_source(-1)
            elif action == "previous_input":
                await self._last_input()
            else:
                await self._send(action)

    async def run_test(self):
        command = self.test_command
        if command not in TEST_COMMANDS:
            raise HomeAssistantError("Choose a listed test command first.")
        async with self._lock:
            self.last_test = command
            self.last_response = "Sending..."
            self.changed()
            try:
                reply = await self._send(command, capture_response=True)
            except HomeAssistantError:
                self.last_response = "Connection failed"
                self.changed()
                raise
            self.last_response = reply.decode("utf-8", errors="replace") if reply else "No response (command not confirmed)"
            self.changed()
            _LOGGER.info("API test %s: %s", command, self.last_response)
