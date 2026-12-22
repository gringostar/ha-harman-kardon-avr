"""Simulated controller tests without a live Home Assistant instance."""
import importlib
import pathlib
import sys
import types
import unittest
from unittest.mock import AsyncMock, patch

def module(name, **attrs):
    result = types.ModuleType(name)
    result.__dict__.update(attrs)
    return result

class HAError(Exception):
    pass

package = module("hk_test", __path__=[str(pathlib.Path(__file__).resolve().parents[1] / "custom_components/hk_avr_370")])
stubs = {
    "hk_test": package,
    "homeassistant": module("homeassistant"),
    "homeassistant.const": module("homeassistant.const", CONF_HOST="host", CONF_PORT="port"),
    "homeassistant.exceptions": module("homeassistant.exceptions", HomeAssistantError=HAError),
    "homeassistant.helpers": module("homeassistant.helpers"),
    "homeassistant.helpers.device_registry": module("homeassistant.helpers.device_registry", DeviceInfo=dict),
    "homeassistant.helpers.dispatcher": module("homeassistant.helpers.dispatcher", async_dispatcher_send=lambda *a: None),
}
with patch.dict(sys.modules, stubs):
    Controller = importlib.import_module("hk_test.controller").Controller

class ControllerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        entry = types.SimpleNamespace(data={"host":"192.0.2.1","port":10025,"sources":"TV, Radio, Game"},options={},entry_id="test",title="Test")
        self.c = Controller(None, entry)
        self.c.client.send = AsyncMock(return_value=b"")

    async def test_remote_opt_in_and_next_previous(self):
        await self.c.handle_remote_key("arrow_up")
        self.c.client.send.assert_not_awaited()
        self.c.entry.options["homekit_remote"] = True
        await self.c.handle_remote_key("arrow_up")
        self.assertEqual(self.c.source, "TV")
        await self.c.handle_remote_key("arrow_down")
        self.assertEqual(self.c.source, "Game")
        await self.c.handle_remote_key("back")
        self.assertEqual(self.c.source, "TV")
        await self.c.handle_remote_key("back")
        self.assertEqual(self.c.source, "Game")

    async def test_mute_and_experimental_mapping(self):
        self.c.entry.options["homekit_remote"] = True
        await self.c.handle_remote_key("arrow_left")
        self.c.client.send.assert_not_awaited()
        await self.c.handle_remote_key("play_pause")
        self.c.client.send.assert_awaited_once_with("mute-toggle", "", capture_response=False)
        self.assertIsNone(self.c.muted)
        await self.c.send("mute-on")
        self.assertTrue(self.c.muted)
        await self.c.handle_remote_key("play_pause")
        self.assertFalse(self.c.muted)
        self.c.entry.options["left_action"] = "sound-mode-down"
        await self.c.handle_remote_key("arrow_left")
        self.c.client.send.assert_awaited_with("sound-mode-down", "", capture_response=False)

    async def test_diagnostics_and_failure(self):
        self.c.client.send.return_value = b"example"
        await self.c.run_test()
        self.assertEqual(self.c.last_response, "example")
        self.assertEqual(self.c.last_test, "mute-on")
        self.c.client.send.side_effect = OSError()
        with self.assertRaises(HAError):
            await self.c.send("mute-off")
        self.assertTrue(self.c.muted)
        with self.assertRaises(HAError):
            await self.c.send("factory-reset")
