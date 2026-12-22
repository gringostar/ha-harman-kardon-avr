"""Stateless buttons remain usable independently of the media player's state."""
from homeassistant.components.button import ButtonEntity
from .const import DOMAIN
from .entity import ControllerEntity

BUTTONS = (
    ("power-on", "mdi:power-on", True),
    ("power-off", "mdi:power-off", True),
    ("volume-up", "mdi:volume-plus", True),
    ("volume-down", "mdi:volume-minus", True),
    ("mute-toggle", "mdi:volume-mute", True),
    ("up", "mdi:chevron-up", True),
    ("down", "mdi:chevron-down", True),
    ("left", "mdi:chevron-left", True),
    ("right", "mdi:chevron-right", True),
    ("ok", "mdi:check", True),
    ("back", "mdi:arrow-left", True),
    ("home", "mdi:home", True),
    ("options", "mdi:cog", True),
    ("info", "mdi:information-outline", True),
    ("play", "mdi:play", False),
    ("pause", "mdi:pause", False),
    ("next", "mdi:skip-next", False),
    ("previous", "mdi:skip-previous", False),
)

async def async_setup_entry(hass, entry, async_add_entities):
    controller = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([HKButton(controller, *definition) for definition in BUTTONS] + [HKTestButton(controller), HKExplorerButton(controller)])

class HKButton(ControllerEntity, ButtonEntity):
    def __init__(self, controller, command, icon, enabled):
        super().__init__(controller, command)
        self.command = command
        self._attr_translation_key = command.replace("-", "_")
        self._attr_icon = icon
        self._attr_entity_registry_enabled_default = enabled

    async def async_press(self):
        await self.controller.send(self.command)

# Diagnostic entities are excluded by default by HomeKit Bridge's default filter.
from homeassistant.const import EntityCategory

class HKTestButton(ControllerEntity, ButtonEntity):
    _attr_translation_key = "api_test_send"
    _attr_icon = "mdi:flask-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, controller):
        super().__init__(controller, "api_test_send")

    async def async_press(self):
        await self.controller.run_test()

class HKExplorerButton(ControllerEntity, ButtonEntity):
    _attr_translation_key = "api_explorer_run"
    _attr_icon = "mdi:magnify-scan"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, controller):
        super().__init__(controller, "api_explorer_run")

    async def async_press(self):
        await self.controller.explorer.run()
