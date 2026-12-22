"""The local HK Remote TCP/XML protocol (no third-party dependencies)."""
import asyncio
import xml.etree.ElementTree as ET

COMMANDS = frozenset({
    "power-on", "power-off", "volume-up", "volume-down", "mute-toggle",
    "source-selection", "up", "down", "left", "right", "ok", "back",
    "home", "options", "play", "pause", "next", "previous",
    "mute-on", "mute-off", "info", "sleep", "delay", "channel-up", "channel-down",
    "tuner-up", "tuner-down",
})

# These names are hypotheses, not confirmed by the manufacturer.
EXPERIMENTAL_COMMANDS = frozenset({
    "surround-mode", "surround-modes", "surround-mode-up", "surround-mode-down",
    "sound-mode", "sound-mode-up", "sound-mode-down", "audio-effects",
})
TEST_COMMANDS = ("mute-on", "mute-off", "info", "delay", "channel-up",
                 "channel-down", "tuner-up", "tuner-down") + tuple(sorted(EXPERIMENTAL_COMMANDS))

def make_request(command: str, parameter: str = "", port: int = 10025, *, _heartbeat_zone=None) -> bytes:
    """Encode the remote protocol; its request target is literally AVR."""
    if command not in COMMANDS | EXPERIMENTAL_COMMANDS and not (command == "heart-alive" and _heartbeat_zone in ("", "Main Zone")):
        raise ValueError(f"Unknown command: {command}")
    root = ET.Element("harman")
    control = ET.SubElement(ET.SubElement(ET.SubElement(root, "avr"), "common"), "control")
    ET.SubElement(control, "name").text = command
    ET.SubElement(control, "zone").text = "Main Zone" if _heartbeat_zone is None else _heartbeat_zone
    ET.SubElement(control, "para").text = parameter
    body = b'<?xml version="1.0" encoding="UTF-8"?>' + ET.tostring(
        root, encoding="utf-8", short_empty_elements=False
    )
    headers = (
        f"POST AVR HTTP/1.1\r\nHost: :{port}\r\n"
        "User-Agent: Harman Kardon AVR Remote Controller /2.0\r\n"
        f"Content-Length: {len(body)}\r\n\r\n"
    ).encode("ascii")
    return headers + body

class RemoteClient:
    """Serialize commands, avoiding retries that could double volume steps."""
    def __init__(self, host: str, port: int):
        self.host = host
        self.port = port
        self._lock = asyncio.Lock()

    async def probe(self) -> None:
        """Check TCP reachability only, without sending a control command."""
        _, writer = await asyncio.wait_for(asyncio.open_connection(self.host, self.port), 4)
        await self._close(writer)

    @staticmethod
    async def _close(writer: asyncio.StreamWriter) -> None:
        writer.close()
        try:
            await asyncio.wait_for(writer.wait_closed(), 1)
        except (OSError, TimeoutError):
            pass

    async def send(self, command: str, parameter: str = "", *, capture_response: bool = False) -> bytes:
        data = make_request(command, parameter, self.port)
        async with self._lock:
            reader, writer = await asyncio.wait_for(asyncio.open_connection(self.host, self.port), 4)
            try:
                writer.write(data)
                await asyncio.wait_for(writer.drain(), 4)
                # Older receivers accept one command per TCP connection.
                await asyncio.sleep(0.35)
                if capture_response:
                    try:
                        return await asyncio.wait_for(reader.read(4096), 0.8)
                    except (TimeoutError, OSError):
                        return b""
                return b""
            finally:
                await self._close(writer)

    async def heartbeat(self, zone="") -> bytes:
        """Experimental heartbeat; no state-changing control command."""
        if zone not in ("", "Main Zone"):
            raise ValueError("Invalid heartbeat zone")
        data = make_request("heart-alive", port=self.port, _heartbeat_zone=zone)
        async with self._lock:
            reader, writer = await asyncio.wait_for(asyncio.open_connection(self.host, self.port), 4)
            try:
                writer.write(data)
                await asyncio.wait_for(writer.drain(), 4)
                result = bytearray()
                try:
                    async with asyncio.timeout(2):
                        while len(result) < 8192:
                            chunk = await reader.read(8192 - len(result))
                            if not chunk:
                                break
                            result.extend(chunk)
                except (TimeoutError, OSError):
                    pass
                return bytes(result)
            finally:
                await self._close(writer)
