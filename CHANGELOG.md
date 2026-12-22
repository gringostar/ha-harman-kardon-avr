# Changelog

## 0.3.0
- Added separate API Explorer entities for read-only discovery and queries.
- Lists UPnP services, advertised actions and state variables.
- Standard getter responses and heartbeat variants; raw replies and snapshot comparison.
- Download diagnostics from the integration menu.
- Existing remote control and OSD behavior unchanged.

## 0.2.2
- Back exits assumed OSD mode by default (configurable).
- Optional ordered source cycle subset.
- Diagnostic history of last 12 successfully sent commands.
- No new claim of live receiver feedback.

## 0.2.1
- INFO toggles HDMI OSD and HomeKit navigation mode.
- All four arrows, OK and Back navigate in OSD mode.
- The last two selected sources are restored after restart.
- Added a diagnostic local OSD sync selector and OSD toggle button.
- Existing configuration and entity IDs remain unchanged.
- OSD and source tracking are assumed, not live feedback.

## 0.2.0
- Optional built-in HomeKit key mapping.
- Native mute and API command testing.
