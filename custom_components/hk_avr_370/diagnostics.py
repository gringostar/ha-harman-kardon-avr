"""Download the bounded, user-triggered Explorer results from Home Assistant."""
from .const import DOMAIN

async def async_get_config_entry_diagnostics(hass, config_entry):
    controller = hass.data.get(DOMAIN, {}).get(config_entry.entry_id)
    if controller is None:
        return {"error": "Integration is not loaded"}
    return {
        "api_explorer": controller.explorer.diagnostics(),
        "note": "Reports can contain local IP addresses, device names, UUIDs and media metadata. Review before sharing. All values are raw/unconfirmed.",
    }
