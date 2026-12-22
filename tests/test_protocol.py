"""Tests executable without Home Assistant."""
import asyncio
import importlib.util
import pathlib
import unittest
from unittest.mock import AsyncMock, Mock, patch
import xml.etree.ElementTree as ET

path = pathlib.Path(__file__).resolve().parents[1] / "custom_components/hk_avr_370/protocol.py"
spec = importlib.util.spec_from_file_location("hk_protocol", path)
protocol = importlib.util.module_from_spec(spec)
spec.loader.exec_module(protocol)

class ProtocolTests(unittest.TestCase):
    def test_wire_format(self):
        for command in protocol.COMMANDS:
            packet = protocol.make_request(command, "TV & æ" if command == "source-selection" else "", 10026)
            header, xml = packet.split(b"\r\n\r\n", 1)
            self.assertTrue(header.startswith(b"POST AVR HTTP/1.1\r\nHost: :10026"))
            self.assertIn(f"Content-Length: {len(xml)}".encode(), header)
            node = ET.fromstring(xml).find("avr/common/control")
            self.assertEqual(node.findtext("name"), command)
            self.assertEqual(node.findtext("zone"), "Main Zone")
            self.assertEqual(node.findtext("para"), "TV & æ" if command == "source-selection" else "")

    def test_unknown_command(self):
        with self.assertRaises(ValueError):
            protocol.make_request("invalid")

class ClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_send_and_close(self):
        writer = Mock()
        writer.drain = AsyncMock()
        writer.wait_closed = AsyncMock()
        with patch.object(asyncio, "open_connection", AsyncMock(return_value=(None, writer))) as connect:
            await protocol.RemoteClient("192.0.2.1", 10025).send("volume-down")
        connect.assert_awaited_once_with("192.0.2.1", 10025)
        writer.write.assert_called_once_with(protocol.make_request("volume-down"))
        writer.drain.assert_awaited_once()
        writer.close.assert_called_once()
        writer.wait_closed.assert_awaited_once()

    async def test_no_retry(self):
        connect = AsyncMock(side_effect=ConnectionRefusedError())
        with patch.object(asyncio, "open_connection", connect):
            with self.assertRaises(ConnectionRefusedError):
                await protocol.RemoteClient("192.0.2.1", 10025).send("volume-up")
        connect.assert_awaited_once()

    async def test_probe_sends_no_command(self):
        writer = Mock()
        writer.wait_closed = AsyncMock()
        with patch.object(asyncio, "open_connection", AsyncMock(return_value=(None, writer))):
            await protocol.RemoteClient("192.0.2.1", 10025).probe()
        writer.write.assert_not_called()
        writer.close.assert_called_once()

class HeartbeatTests(unittest.IsolatedAsyncioTestCase):
    async def test_response_is_collected_until_eof(self):
        reader = Mock()
        reader.read = AsyncMock(side_effect=[b"HTTP/1.1 ", b"200 OK", b""])
        writer = Mock()
        writer.drain = AsyncMock()
        writer.wait_closed = AsyncMock()
        with patch.object(asyncio, "open_connection", AsyncMock(return_value=(reader, writer))):
            response = await protocol.RemoteClient("192.0.2.1",10025).heartbeat()
        self.assertEqual(response, b"HTTP/1.1 200 OK")
        body = writer.write.call_args.args[0].split(b"\r\n\r\n",1)[1]
        node=ET.fromstring(body).find("avr/common/control")
        self.assertEqual(node.findtext("name"),"heart-alive")
        self.assertEqual(node.findtext("zone"),"")
        writer.close.assert_called_once()

    async def test_invalid_zone_rejected(self):
        with self.assertRaises(ValueError):
            await protocol.RemoteClient("192.0.2.1",10025).heartbeat("invalid")

if __name__ == "__main__":
    unittest.main()
