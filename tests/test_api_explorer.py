"""Offline tests for the safe read-only Explorer."""
import importlib.util
import pathlib
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

path = pathlib.Path(__file__).resolve().parents[1] / "custom_components/hk_avr_370/api_explorer.py"
spec = importlib.util.spec_from_file_location("explorer_test", path)
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)
HOST = "192.0.2.1"
BASE = f"http://{HOST}:8080"
DEVICE = b'''<root xmlns="urn:schemas-upnp-org:device-1-0"><device><friendlyName>Test AVR</friendlyName><serviceList><service><serviceType>urn:schemas-upnp-org:service:RenderingControl:1</serviceType><serviceId>render</serviceId><SCPDURL>/render.xml</SCPDURL><controlURL>/control</controlURL><eventSubURL>/event</eventSubURL></service></serviceList></device></root>'''
SCPD = b'''<scpd xmlns="urn:schemas-upnp-org:service-1-0"><actionList><action><name>GetVolume</name><argumentList><argument><name>InstanceID</name><direction>in</direction></argument><argument><name>Channel</name><direction>in</direction></argument><argument><name>CurrentVolume</name><direction>out</direction></argument></argumentList></action><action><name>SetVolume</name></action><action><name>GetSource</name></action><action><name>GetMute</name><argumentList><argument><name>Unexpected</name><direction>in</direction></argument></argumentList></action></actionList><serviceStateTable><stateVariable sendEvents="yes"><name>LastChange</name><dataType>string</dataType></stateVariable></serviceStateTable></scpd>'''
SOAP = b'''<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><u:GetVolumeResponse xmlns:u="urn:schemas-upnp-org:service:RenderingControl:1"><CurrentVolume>40</CurrentVolume></u:GetVolumeResponse></s:Body></s:Envelope>'''

class ExplorerTests(unittest.TestCase):
    def test_validate_url(self):
        for url in [f"http://{HOST}/a",f"http://{HOST}:8080/b"]:
            self.assertEqual(api.validate_url(url, HOST).hostname, HOST)
        for url in ("http://192.0.2.2/a","http://example.org/a", f"https://{HOST}/a", f"http://a:b@{HOST}/", f"http://{HOST}:0/",f"http://{HOST}/#x"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                api.validate_url(url, HOST)

    def test_doctype_rejected(self):
        with self.assertRaises(ValueError):
            api.parse_xml(b'<!DOCTYPE a [<!ENTITY x "x">]><a>&x;</a>')

    def test_discovery_and_actions(self):
        with patch.object(api,"discover_locations",return_value=[BASE+"/device.xml"]), patch.object(api,"fetch",side_effect=[(200,DEVICE),(200,SCPD)]) as fetch:
            data = api.discover(HOST)
        self.assertEqual(data["devices"][0]["names"],["Test AVR"])
        service = data["services"][0]
        self.assertEqual(service["control_url"], BASE+"/control")
        self.assertEqual(set(service["actions"]),{"SetVolume","GetVolume","GetSource","GetMute"})
        self.assertEqual(service["variables"][0]["name"],"LastChange")
        self.assertEqual(fetch.call_count,2)

    def test_only_advertised_standard_getters(self):
        with patch.object(api,"fetch",side_effect=[(200,DEVICE),(200,SCPD)]):
            discovery = api.discover(HOST, BASE+"/device.xml")
        with patch.object(api,"fetch",return_value=(200,SOAP)) as fetch:
            report = api.query_status(HOST, discovery)
        fetch.assert_called_once()
        url, host, body, headers = fetch.call_args.args
        self.assertEqual(url, BASE+"/control")
        self.assertEqual(host, HOST)
        root = ET.fromstring(body)
        self.assertEqual(root.find(".//InstanceID").text,"0")
        self.assertEqual(root.find(".//Channel").text,"Master")
        self.assertIn("#GetVolume",headers["SOAPAction"])
        self.assertEqual(report["results"]["RenderingControl.GetVolume"]["values"],{"CurrentVolume":"40"})
        self.assertIn("error",report["results"]["RenderingControl.GetMute"])
        self.assertNotIn("RenderingControl.SetVolume",report["results"])
        self.assertNotIn("RenderingControl.GetSource",report["results"])

    def test_fault_and_comparison(self):
        fault=b'<Envelope><Body><Fault><detail><UPnPError><errorCode>701</errorCode><errorDescription>test</errorDescription></UPnPError></detail></Fault></Body></Envelope>'
        with patch.object(api,"fetch",side_effect=[(200,DEVICE),(200,SCPD)]):
            discovery = api.discover(HOST, BASE+"/device.xml")
        with patch.object(api,"fetch",return_value=(500,fault)):
            report = api.query_status(HOST, discovery)
        self.assertEqual(report["results"]["RenderingControl.GetVolume"]["upnp_error"]["errorCode"],"701")
        self.assertEqual(api.compare_status(None,report),{})
        self.assertEqual(api.compare_status(report,report),{})
        new={"results":{"RenderingControl.GetVolume":{"values":{"CurrentVolume":"40"}}}}
        self.assertIn("RenderingControl.GetVolume",api.compare_status(report,new))

    def test_no_discovery_returns_help(self):
        with patch.object(api,"discover_locations",return_value=[]):
            report=api.discover(HOST)
        self.assertEqual(report["services"],[])
        self.assertTrue(report["errors"])

    def test_external_service_url_not_followed(self):
        device=DEVICE.replace(b"/render.xml",b"http://192.0.2.2/render.xml")
        with patch.object(api,"fetch",return_value=(200,device)) as fetch:
            report=api.discover(HOST,BASE+"/device.xml")
        fetch.assert_called_once()
        self.assertIn("description_url_error",report["services"][0])

    def test_redirect_refused(self):
        with patch.object(api.http.client,"HTTPConnection") as factory:
            response=factory.return_value.getresponse.return_value
            response.status=302
            response.read.return_value=b""
            with self.assertRaises(ValueError):
                api.fetch(BASE+"/device.xml",HOST)
            factory.return_value.close.assert_called_once()
