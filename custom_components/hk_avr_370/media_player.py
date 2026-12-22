"""Media player with relative volume; no fabricated absolute volume."""
from homeassistant.components.media_player import (
    MediaPlayerEntity, MediaPlayerEntityFeature, MediaPlayerDeviceClass, MediaPlayerState,
)
from homeassistant.exceptions import HomeAssistantError
from .const import DOMAIN, EVENT_REMOTE_KEY
import logging

_LOGGER = logging.getLogger(__name__)
from .entity import ControllerEntity

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([HKMediaPlayer(hass.data[DOMAIN][entry.entry_id])])

class HKMediaPlayer(ControllerEntity, MediaPlayerEntity):
    _attr_name = None
    _attr_device_class = MediaPlayerDeviceClass.RECEIVER
    _attr_assumed_state = True
    _attr_supported_features = (
        MediaPlayerEntityFeature.TURN_ON | MediaPlayerEntityFeature.TURN_OFF
        | MediaPlayerEntityFeature.VOLUME_STEP | MediaPlayerEntityFeature.SELECT_SOURCE
        | MediaPlayerEntityFeature.VOLUME_MUTE
    )

    def __init__(self, controller):
        super().__init__(controller, "receiver")
        self._attr_source_list = controller.sources

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(self.hass.bus.async_listen(EVENT_REMOTE_KEY, self._async_remote_key))

    async def _async_remote_key(self, event):
        if event.data.get("entity_id") != self.entity_id:
            return
        try:
            await self.controller.handle_remote_key(event.data.get("key_name"))
        except HomeAssistantError as err:
            _LOGGER.warning("HomeKit key %s failed: %s", event.data.get("key_name"), err)

    @property
    def is_volume_muted(self):
        return self.controller.muted

    async def async_mute_volume(self, mute):
        await self.controller.send("mute-on" if mute else "mute-off")

    @property
    def state(self):
        if self.controller.power is None:
            return None
        return MediaPlayerState.ON if self.controller.power else MediaPlayerState.OFF

    @property
    def source(self):
        return self.controller.source

    @property
    def extra_state_attributes(self):
        return {
            "feedback": "Last sent command only; not confirmed by receiver",
            "remote_mode": "osd" if self.controller.osd_active else "normal",
            "previous_source": self.controller.previous_source,
        }

    async def async_turn_on(self):
        await self.controller.send("power-on")

    async def async_turn_off(self):
        await self.controller.send("power-off")

    async def async_volume_up(self):
        await self.controller.send("volume-up")

    async def async_volume_down(self):
        await self.controller.send("volume-down")

    async def async_select_source(self, source):
        await self.controller.send("source-selection", source)
