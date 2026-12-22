"""UI-only setup."""
from ipaddress import ip_address
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT
from .const import DOMAIN, PORT, CONF_SOURCES, DEFAULT_SOURCES
from .protocol import RemoteClient

class HKAVRConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        values = {CONF_HOST: "", CONF_NAME: "Harman Kardon AVR 370", CONF_PORT: PORT, CONF_SOURCES: DEFAULT_SOURCES}
        if user_input is not None:
            values.update(user_input)
            try:
                host = str(ip_address(values[CONF_HOST].strip()))
            except ValueError:
                errors[CONF_HOST] = "invalid_ip"
            else:
                sources = list(dict.fromkeys(s.strip() for s in values[CONF_SOURCES].split(",") if s.strip()))
                if not sources:
                    errors[CONF_SOURCES] = "invalid_sources"
                elif not values[CONF_NAME].strip():
                    errors[CONF_NAME] = "invalid_name"
                else:
                    await self.async_set_unique_id(f"{host}:{values[CONF_PORT]}")
                    self._abort_if_unique_id_configured()
                    try:
                        await RemoteClient(host, values[CONF_PORT]).probe()
                    except (OSError, TimeoutError):
                        errors["base"] = "cannot_connect"
                    else:
                        return self.async_create_entry(
                            title=values[CONF_NAME].strip(),
                            data={CONF_HOST: host, CONF_PORT: values[CONF_PORT], CONF_SOURCES: ", ".join(sources)},
                        )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(CONF_HOST, default=values[CONF_HOST]): str,
                vol.Required(CONF_NAME, default=values[CONF_NAME]): str,
                vol.Required(CONF_PORT, default=values[CONF_PORT]): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
                vol.Required(CONF_SOURCES, default=values[CONF_SOURCES]): str,
            }),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return HKOptionsFlow()

from .const import CONF_HOMEKIT_REMOTE, CONF_OSD_MODE, REMOTE_DEFAULTS
from .protocol import EXPERIMENTAL_COMMANDS

# Dropdown values are stable protocol names, not claims of support.
KEY_ACTIONS = [
    "none", "previous_input", "next_input", "previous_in_list",
    "left", "right", "up", "down", "back", "home", "options", "info", "ok",
    "mute-toggle", "mute-on", "mute-off",
] + sorted(EXPERIMENTAL_COMMANDS)

class HKOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        options = self.config_entry.options
        fields = {
            vol.Required(CONF_HOMEKIT_REMOTE, default=options.get(CONF_HOMEKIT_REMOTE, False)): bool,
            vol.Required(CONF_OSD_MODE, default=options.get(CONF_OSD_MODE, True)): bool,
        }
        for key, default in REMOTE_DEFAULTS.items():
            fields[vol.Required(key, default=options.get(key, default))] = vol.In(KEY_ACTIONS)
        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields))
