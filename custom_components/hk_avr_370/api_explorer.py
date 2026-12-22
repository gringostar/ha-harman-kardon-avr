"""Bounded, opt-in, read-only discovery and standard UPnP status queries."""
from datetime import datetime, timezone
import http.client
from ipaddress import ip_address
import re
import socket
import time
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ET

MAX_XML = 256 * 1024
MAX_SERVICES = 12
MAX_LOCATIONS = 3
MAX_RAW = 8192
SSDP_GROUP = ("239.255.255.250", 1900)
SOAP_NS = "http://schemas.xmlsoap.org/soap/envelope/"
EXPLORER_MODES = ["discover", "read_status", "heart_alive", "heart_alive_main_zone"]
READ_ACTIONS = {
    "RenderingControl": {
        "GetVolume": {"InstanceID": "0", "Channel": "Master"},
        "GetVolumeDB": {"InstanceID": "0", "Channel": "Master"},
        "GetMute": {"InstanceID": "0", "Channel": "Master"},
    },
    "AVTransport": {
        "GetTransportInfo": {"InstanceID": "0"},
        "GetCurrentTransportActions": {"InstanceID": "0"},
        "GetDeviceCapabilities": {"InstanceID": "0"},
    },
    "ConnectionManager": {
        "GetCurrentConnectionIDs": {},
    },
}

def now():
    return datetime.now(timezone.utc).isoformat()

def local_name(tag):
    return tag.rsplit("}", 1)[-1]

def child_text(node, name):
    return next((c.text or "" for c in node if local_name(c.tag) == name), "").strip()

def children(node, name):
    return [c for c in node if local_name(c.tag) == name]

def parse_xml(body):
    if len(body) > MAX_XML:
        raise ValueError("XML exceeds size limit")
    cleaned = body.replace(b"\x00", b"").upper()
    if b"<!DOCTYPE" in cleaned or b"<!ENTITY" in cleaned:
        raise ValueError("DTD or entity declarations are not allowed")
    return ET.fromstring(body)

def validate_url(url, host):
    """Only numeric HTTP endpoints on the configured receiver; no redirects."""
    u = urlsplit(url)
    if u.scheme != "http" or not u.hostname or u.username or u.password or u.fragment:
        raise ValueError("Expected HTTP URL without credentials or fragment")
    if ip_address(u.hostname) != ip_address(host):
        raise ValueError("URL is not on the configured receiver")
    if u.port is not None and not 0 < u.port <= 65535:
        raise ValueError("Invalid port")
    return u

def fetch(url, host, body=None, headers=None):
    u = validate_url(url, host)
    path = u.path or "/"
    if u.query:
        path += "?" + u.query
    conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=3)
    try:
        conn.request("POST" if body is not None else "GET", path, body=body, headers=headers or {})
        response = conn.getresponse()
        data = response.read(MAX_XML + 1)
        if len(data) > MAX_XML:
            raise ValueError("HTTP response exceeds size limit")
        if 300 <= response.status < 400:
            raise ValueError("Redirect refused")
        return response.status, data
    finally:
        conn.close()

def discover_locations(host):
    """One bounded IPv4 SSDP search with replies filtered to the receiver."""
    if ip_address(host).version != 4:
        raise ValueError("Automatic SSDP discovery needs IPv4; enter a description URL")
    request = (
        "M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
        'MAN: "ssdp:discover"\r\nMX: 1\r\nST: ssdp:all\r\n\r\n'
    ).encode("ascii")
    locations = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("", 0))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        for target in [(host, 1900), SSDP_GROUP]:
            try:
                sock.sendto(request, target)
            except OSError:
                continue
        deadline = time.monotonic() + 2.5
        while len(locations) < MAX_LOCATIONS:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            sock.settimeout(remaining)
            try:
                raw, sender = sock.recvfrom(8192)
            except socket.timeout:
                break
            if ip_address(sender[0]) != ip_address(host):
                continue
            lines = raw.decode("latin1").splitlines()
            for line in lines[1:]:
                key, sep, value = line.partition(":")
                if sep and key.strip().lower() == "location":
                    url = value.strip()
                    try:
                        validate_url(url, host)
                    except ValueError:
                        continue
                    if url not in locations:
                        locations.append(url)
    return locations

def describe_service(node, base, host):
    result = {"type": child_text(node, "serviceType"), "id": child_text(node, "serviceId")}
    for tag, key in [("SCPDURL", "description_url"), ("controlURL", "control_url"), ("eventSubURL", "event_url")]:
        value = child_text(node, tag)
        if value:
            url = urljoin(base, value)
            try:
                validate_url(url, host)
            except ValueError:
                result[key + "_error"] = "Endpoint not on configured receiver"
            else:
                result[key] = url
    return result

def parse_scpd(data):
    root = parse_xml(data)
    actions = {}
    for action in root.iter():
        if local_name(action.tag) != "action":
            continue
        name = child_text(action, "name")
        if not name or len(actions) >= 150:
            continue
        args = []
        for arg in action.iter():
            if local_name(arg.tag) == "argument":
                args.append({key: child_text(arg, key) for key in ("name", "direction", "relatedStateVariable")})
        actions[name] = args[:30]
    variables = []
    for node in root.iter():
        if local_name(node.tag) == "stateVariable":
            variables.append({"name": child_text(node, "name"), "data_type": child_text(node, "dataType"), "send_events": node.attrib.get("sendEvents")})
    return actions, variables[:150]

def discover(host, description_url=""):
    report = {"time": now(), "locations": [], "devices": [], "services": [], "errors": []}
    try:
        report["locations"] = [description_url] if description_url else discover_locations(host)
    except (OSError, ValueError) as err:
        report["errors"].append(str(err))
    if not report["locations"]:
        report["errors"].append("No SSDP description URL received. Check receiver power/network or enter its UPnP description URL in options.")
    seen = set()
    for location in report["locations"][:MAX_LOCATIONS]:
        try:
            status, body = fetch(location, host)
            if status != 200:
                raise ValueError(f"Device description HTTP {status}")
            root = parse_xml(body)
            base = child_text(root, "URLBase") or location
            validate_url(base, host)
            report["devices"].append({
                "location": location, "raw_xml": body[:MAX_RAW].decode("utf-8", "replace"),
                "names": [child_text(n, "friendlyName") for n in root.iter() if local_name(n.tag) == "device"],
            })
            for node in root.iter():
                if local_name(node.tag) != "service" or len(report["services"]) >= MAX_SERVICES:
                    continue
                service = describe_service(node, base, host)
                key = (service.get("type"), service.get("control_url"), service.get("description_url"))
                if key in seen:
                    continue
                seen.add(key)
                report["services"].append(service)
                try:
                    status, raw = fetch(service["description_url"], host)
                    if status != 200:
                        raise ValueError(f"Service description HTTP {status}")
                    service["actions"], service["variables"] = parse_scpd(raw)
                    service["raw_xml"] = raw[:MAX_RAW].decode("utf-8", "replace")
                except (KeyError, OSError, ValueError, ET.ParseError, http.client.HTTPException) as err:
                    service["error"] = str(err)
        except (OSError, ValueError, ET.ParseError, http.client.HTTPException) as err:
            report["errors"].append(f"{location}: {err}")
    return report

def query_status(host, discovery):
    """Only standard, advertised getter actions with matching input schema."""
    results = {}
    for service in discovery.get("services", []):
        match = re.fullmatch(r"urn:schemas-upnp-org:service:([A-Za-z]+):[1-9][0-9]*", service.get("type", ""))
        if not match or "control_url" not in service:
            continue
        kind = match.group(1)
        for action, args in READ_ACTIONS.get(kind, {}).items():
            if action not in service.get("actions", {}):
                continue
            key = f"{kind}.{action}"
            if key in results:
                continue
            declared = {a["name"] for a in service["actions"][action] if a["direction"].lower() == "in"}
            if declared != set(args):
                results[key] = {"error": "Unsupported input argument schema", "advertised_inputs": sorted(declared)}
                continue
            try:
                envelope = ET.Element(f"{{{SOAP_NS}}}Envelope")
                envelope.set(f"{{{SOAP_NS}}}encodingStyle", "http://schemas.xmlsoap.org/soap/encoding/")
                body = ET.SubElement(envelope, f"{{{SOAP_NS}}}Body")
                request = ET.SubElement(body, f"{{{service['type']}}}{action}")
                for name, value in args.items():
                    ET.SubElement(request, name).text = value
                payload = ET.tostring(envelope, encoding="utf-8", xml_declaration=True)
                http_status, response = fetch(service["control_url"], host, payload, {
                    "Content-Type": 'text/xml; charset="utf-8"',
                    "SOAPAction": f'"{service["type"]}#{action}"',
                })
                result = {"http_status": http_status, "raw_xml": response[:MAX_RAW].decode("utf-8", "replace")}
                try:
                    root = parse_xml(response)
                    node = next((n for n in root.iter() if local_name(n.tag) == action + "Response"), None)
                    if node is not None:
                        result["values"] = {local_name(c.tag): c.text or "" for c in node}
                    fault = next((n for n in root.iter() if local_name(n.tag) == "UPnPError"), None)
                    if fault is not None:
                        result["upnp_error"] = {local_name(c.tag): c.text or "" for c in fault}
                except (ValueError, ET.ParseError) as err:
                    result["parse_error"] = str(err)
                results[key] = result
            except (OSError, ValueError, http.client.HTTPException) as err:
                results[key] = {"error": str(err)}
    return {"time": now(), "results": results, "note": "Raw device values are unverified, not applied as AVR state."}

def compact_status(report):
    return {key: {k: v for k, v in data.items() if k != "raw_xml"} for key, data in report.get("results", {}).items()}

def compare_status(previous, current):
    if previous is None:
        return {}
    old, new = compact_status(previous), compact_status(current)
    return {k: {"before": old.get(k), "after": new.get(k)} for k in sorted(old.keys() | new.keys()) if old.get(k) != new.get(k)}
