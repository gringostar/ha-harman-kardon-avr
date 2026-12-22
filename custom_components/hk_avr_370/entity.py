"""Common entity binding."""
from homeassistant.helpers.dispatcher import async_dispatcher_connect

class ControllerEntity:
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, controller, key):
        self.controller = controller
        self._attr_unique_id = f"{controller.entry.entry_id}_{key}"
        self._attr_device_info = controller.device_info

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(
            self.hass, self.controller.signal, self.async_write_ha_state
        ))
