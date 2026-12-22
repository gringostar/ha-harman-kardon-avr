"""State and orchestration for user-triggered read-only diagnostics."""
import asyncio
import logging
from .api_explorer import discover, query_status, compact_status, compare_status, EXPLORER_MODES, now
from .const import CONF_UPNP_URL

_LOGGER = logging.getLogger(__name__)

class ExplorerState:
    def __init__(self, controller):
        self.controller = controller
        self.mode = "discover"
        self.running = False
        self.last_run = None
        self.error = None
        self.discovery = None
        self._discovery_url = None
        self.current = {}
        self.previous = {}
        self._lock = asyncio.Lock()

    async def run(self):
        if self._lock.locked():
            return
        async with self._lock:
            mode = self.mode
            if mode not in EXPLORER_MODES:
                return
            c = self.controller
            self.running = True
            self.error = None
            self.last_run = mode
            c.changed()
            observed_source = c.source
            try:
                if mode in ("discover", "read_status"):
                    url = c.entry.options.get(CONF_UPNP_URL, "")
                    if mode == "discover" or not self.discovery or not self.discovery.get("services") or self._discovery_url != url:
                        self.discovery = await c.hass.async_add_executor_job(discover, c.client.host, url)
                        self._discovery_url = url
                    if mode == "read_status":
                        result = await c.hass.async_add_executor_job(query_status, c.client.host, self.discovery)
                    else:
                        result = {"time": self.discovery["time"], "service_count": len(self.discovery["services"]), "errors": self.discovery["errors"]}
                else:
                    raw = await c.client.heartbeat("" if mode == "heart_alive" else "Main Zone")
                    result = {"time": now(), "byte_count": len(raw), "raw_text": raw.decode("utf-8", "replace"),
                              "raw_hex": raw.hex(), "note": "Experimental response, not interpreted as device status."}
                result["assumed_source_at_start"] = observed_source
                if mode in self.current:
                    self.previous[mode] = self.current[mode]
                self.current[mode] = result
            except (OSError, ValueError, TimeoutError) as err:
                self.error = str(err) or type(err).__name__
                _LOGGER.warning("API Explorer %s failed: %s", mode, self.error)
            finally:
                self.running = False
                c.changed()

    def summary(self):
        mode = self.last_run
        result = self.current.get(mode, {})
        data = {
            "running": self.running, "last_run": mode, "error": self.error,
            "time": result.get("time"), "assumed_source_at_start": result.get("assumed_source_at_start"),
            "note": "Read-only diagnostics; download integration diagnostics for full reports.",
        }
        if self.discovery:
            data["description_urls"] = self.discovery["locations"]
            data["discovery_errors"] = self.discovery["errors"]
            data["services"] = [{"type": s["type"], "actions": list(s.get("actions", {}))[:35], "error": s.get("error")} for s in self.discovery["services"]]
        if mode == "read_status":
            # Small values only in entity attributes; full raw data in diagnostics download.
            data["values"] = {
                key: {
                    k: ({str(a)[:80]: str(b)[:200] for a, b in list(v.items())[:10]} if isinstance(v, dict) else str(v)[:400])
                    for k, v in entry.items()
                }
                for key, entry in compact_status(result).items()
            }
            data["changed_actions"] = list(compare_status(self.previous.get(mode), result))
            data["has_previous_snapshot"] = mode in self.previous
        elif mode and mode.startswith("heart_alive"):
            data["bytes_received"] = result.get("byte_count")
            data["response_preview"] = result.get("raw_text", "")[:600]
            data["has_previous_snapshot"] = mode in self.previous
            if mode in self.previous:
                data["response_changed"] = self.previous[mode].get("raw_hex") != result.get("raw_hex")
        return data

    def diagnostics(self):
        return {
            "summary": self.summary(),
            "upnp_discovery": self.discovery,
            "current_snapshots": self.current,
            "previous_snapshots": self.previous,
            "status_comparison": compare_status(self.previous.get("read_status"), self.current.get("read_status", {})),
        }
