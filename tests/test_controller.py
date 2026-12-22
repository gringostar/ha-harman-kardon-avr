"""Simulated controller tests without a live Home Assistant instance."""
import asyncio
import importlib
import pathlib
import sys
import types
import unittest
from unittest.mock import AsyncMock, call, patch

def module(name, **attrs):
    result = types.ModuleType(name)
    result.__dict__.update(attrs)
    return result

class HAError(Exception):
    pass

class FakeStore:
    def __init__(self, *args):
        self.async_load = AsyncMock(return_value=None)
        self.async_save = AsyncMock()

package = module("hk_test", __path__=[str(pathlib.Path(__file__).resolve().parents[1] / "custom_components/hk_avr_370")])
stubs = {
    "hk_test": package,
    "homeassistant": module("homeassistant"),
    "homeassistant.const": module("homeassistant.const", CONF_HOST="host", CONF_PORT="port"),
    "homeassistant.exceptions": module("homeassistant.exceptions", HomeAssistantError=HAError),
    "homeassistant.helpers": module("homeassistant.helpers"),
    "homeassistant.helpers.storage": module("homeassistant.helpers.storage", Store=FakeStore),
    "homeassistant.helpers.device_registry": module("homeassistant.helpers.device_registry", DeviceInfo=dict),
    "homeassistant.helpers.dispatcher": module("homeassistant.helpers.dispatcher", async_dispatcher_send=lambda *a: None),
}
with patch.dict(sys.modules, stubs):
    Controller = importlib.import_module("hk_test.controller").Controller
    explorer_state = importlib.import_module("hk_test.explorer_state")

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

    async def test_osd_mode_all_navigation_and_back(self):
        self.c.entry.options.update(homekit_remote=True, left_action="sound-mode-down", right_action="sound-mode-up", info_action="options")
        await self.c.send("source-selection", "TV")
        self.c.client.send.reset_mock()
        await self.c.handle_remote_key("information")
        self.assertTrue(self.c.osd_active)
        for key in ("arrow_up", "arrow_down", "arrow_left", "arrow_right", "select", "back"):
            await self.c.handle_remote_key(key)
        self.assertEqual(self.c.source, "TV")
        self.assertFalse(self.c.osd_active)
        await self.c.handle_remote_key("arrow_up")
        await self.c.handle_remote_key("arrow_down")
        self.assertEqual(self.c.source, "TV")
        expected = [call(c, "", capture_response=False) for c in ("info", "up", "down", "left", "right", "ok", "back")]
        expected += [call("source-selection", "Radio", capture_response=False), call("source-selection", "TV", capture_response=False)]
        self.assertEqual(self.c.client.send.await_args_list, expected)

    async def test_concurrent_info_and_arrow(self):
        self.c.entry.options["homekit_remote"] = True
        await asyncio.gather(self.c.handle_remote_key("information"), self.c.handle_remote_key("arrow_up"))
        self.assertEqual(self.c.client.send.await_args_list, [call("info", "", capture_response=False), call("up", "", capture_response=False)])

    async def test_osd_failure_sync_and_power_off(self):
        self.c.entry.options["homekit_remote"] = True
        self.c.client.send.side_effect = OSError()
        with self.assertRaises(HAError):
            await self.c.handle_remote_key("information")
        self.assertFalse(self.c.osd_active)
        self.c.client.send.reset_mock(side_effect=True)
        await self.c.sync_osd_mode(True)
        self.c.client.send.assert_not_awaited()
        self.assertTrue(self.c.osd_active)
        await self.c.send("power-off")
        self.assertFalse(self.c.osd_active)

    async def test_legacy_mapping_allowed(self):
        self.c.entry.options.update(homekit_remote=True, osd_mode=False, info_action="options")
        await self.c.handle_remote_key("information")
        self.c.client.send.assert_awaited_once_with("options", "", capture_response=False)
        self.assertFalse(self.c.osd_active)

    async def test_source_persistence_and_restore(self):
        await self.c.send("source-selection", "TV")
        await self.c.send("source-selection", "Radio")
        self.c._store.async_save.assert_awaited_with({"source": "Radio", "previous_source": "TV"})
        new = Controller(None, self.c.entry)
        new.client.send = AsyncMock()
        new._store.async_load.return_value = {"source":"Radio", "previous_source":"TV"}
        await new.async_restore()
        self.assertEqual((new.source, new.previous_source), ("Radio", "TV"))
        self.assertFalse(new.osd_active)
        new.client.send.assert_not_awaited()
        await new.last_input()
        self.assertEqual((new.source, new.previous_source), ("TV", "Radio"))

    async def test_restore_invalid_sources(self):
        self.c._store.async_load.return_value = {"source":"Not configured","previous_source":"Radio"}
        await self.c.async_restore()
        self.assertIsNone(self.c.source)
        self.assertIsNone(self.c.previous_source)
        self.c.client.send.assert_not_awaited()

    async def test_info_closes_menu_and_back_can_stay_in_submenu(self):
        self.c.entry.options.update(homekit_remote=True, back_exits_osd=False)
        await self.c.handle_remote_key("information")
        await self.c.handle_remote_key("back")
        self.assertTrue(self.c.osd_active)
        await self.c.handle_remote_key("information")
        self.assertFalse(self.c.osd_active)

    async def test_failed_back_does_not_change_mode(self):
        self.c.entry.options["homekit_remote"] = True
        await self.c.handle_remote_key("information")
        self.c.client.send.side_effect = OSError()
        with self.assertRaises(HAError):
            await self.c.handle_remote_key("back")
        self.assertTrue(self.c.osd_active)

    async def test_cycle_subset_reversible_and_history(self):
        self.c.entry.options.update(homekit_remote=True, cycle_sources="TV, Game")
        await self.c.send("source-selection", "TV")
        await self.c.handle_remote_key("arrow_up")
        self.assertEqual(self.c.source, "Game")
        await self.c.handle_remote_key("arrow_down")
        self.assertEqual(self.c.source, "TV")
        self.assertEqual([x["parameter"] for x in self.c.command_history], ["TV", "Game", "TV"])
        self.assertEqual(self.c.sources, ["TV", "Radio", "Game"])
        for _ in range(20):
            await self.c.handle_remote_key("arrow_up")
        self.assertEqual(len(self.c.command_history), 12)

    async def test_dashboard_back_resets_osd(self):
        await self.c.send("info")
        self.assertTrue(self.c.osd_active)
        await self.c.send("back")
        self.assertFalse(self.c.osd_active)

    async def test_explorer_discovery_and_snapshot_comparison(self):
        async def executor(func, *args):
            return func(*args)
        self.c.hass = types.SimpleNamespace(async_add_executor_job=executor)
        explorer = self.c.explorer
        discovered = {"time":"t0","services":[{"type":"RenderingControl","actions":{"GetVolume":[]}}],"locations":["http://192.0.2.1/root.xml"],"errors":[]}
        first = {"time":"t1","results":{"RenderingControl.GetVolume":{"values":{"CurrentVolume":"0"},"raw_xml":"<response/>"}}}
        second = {"time":"t2","results":{"RenderingControl.GetVolume":{"values":{"CurrentVolume":"40"},"raw_xml":"<response/>"}}}
        with patch.object(explorer_state, "discover", return_value=discovered) as scan, patch.object(explorer_state,"query_status",side_effect=[first,second]):
            await explorer.run()
            self.assertEqual(explorer.summary()["services"][0]["actions"],["GetVolume"])
            explorer.mode="read_status"
            await explorer.run()
            self.assertFalse(explorer.summary()["has_previous_snapshot"])
            self.assertEqual(explorer.summary()["changed_actions"],[])
            await explorer.run()
            self.assertTrue(explorer.summary()["has_previous_snapshot"])
            self.assertEqual(explorer.summary()["changed_actions"],["RenderingControl.GetVolume"])
            self.assertEqual(explorer.diagnostics()["previous_snapshots"]["read_status"]["results"]["RenderingControl.GetVolume"]["raw_xml"],"<response/>")
            scan.assert_called_once()
        self.c.client.send.assert_not_awaited()

    async def test_explorer_heartbeat_preserves_state(self):
        self.c.client.heartbeat = AsyncMock(side_effect=[b"abc",b"abd"])
        self.c.explorer.mode = "heart_alive_main_zone"
        await self.c.explorer.run()
        await self.c.explorer.run()
        self.assertEqual(self.c.explorer.summary()["bytes_received"],3)
        self.assertTrue(self.c.explorer.summary()["response_changed"])
        self.assertEqual(self.c.explorer.diagnostics()["current_snapshots"]["heart_alive_main_zone"]["raw_hex"],"616264")
        self.c.client.heartbeat.assert_awaited_with("Main Zone")
        self.assertIsNone(self.c.source)
        self.assertIsNone(self.c.muted)
