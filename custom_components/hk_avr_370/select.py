"""Input selector, reflecting only the last sent source."""
from homeassistant.components.select import SelectEntity
from .const import DOMAIN
from .entity import ControllerEntity

async def async_setup_entry(hass, entry, async_add_entities):
    controller = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([HKSource(controller), HKTestSelector(controller), HKOSDMode(controller)])

class HKSource(ControllerEntity, SelectEntity):
    _attr_translation_key = "source"
    _attr_icon = "mdi:video-input-hdmi"
    _attr_assumed_state = True

    def __init__(self, controller):
        super().__init__(controller, "source")
        self._attr_options = controller.sources

    @property
    def current_option(self):
        return self.controller.source

    async def async_select_option(self, option):
        await self.controller.send("source-selection", option)

from homeassistant.const import EntityCategory
from .protocol import TEST_COMMANDS

class HKTestSelector(ControllerEntity, SelectEntity):
    _attr_translation_key = "api_test_command"
    _attr_icon = "mdi:flask-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_options = list(TEST_COMMANDS)

    def __init__(self, controller):
        super().__init__(controller, "api_test_command")

    @property
    def current_option(self):
        return self.controller.test_command

    @property
    def extra_state_attributes(self):
        return {
            "last_test": self.controller.last_test,
            "last_response": self.controller.last_response,
            "warning": "Experimental commands are unverified. No response is not proof of success."
        }

    async def async_select_option(self, option):
        self.controller.test_command = option
        self.controller.changed()


class HKOSDMode(ControllerEntity, SelectEntity):
    """Manual correction of the assumed OSD state (no receiver command)."""
    _attr_translation_key = "remote_mode"
    _attr_icon = "mdi:remote-tv"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_options = ["normal", "osd"]
    _attr_assumed_state = True

    def __init__(self, controller):
        super().__init__(controller, "remote_mode")

    @property
    def current_option(self):
        return "osd" if self.controller.osd_active else "normal"

    async def async_select_option(self, option):
        await self.controller.sync_osd_mode(option == "osd")
