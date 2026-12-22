# Harman Kardon AVR for Home Assistant

Unofficial custom integration for local network control of the Harman Kardon AVR 370. No YAML or additional hardware is required. Other models are not yet verified.

**Version 0.2.0 – beta.** Target Home Assistant 2025.1 or newer. The basic AVR 370 commands were tested by an owner with version 0.1.0; the new features require physical testing.

## Features
- Receiver media player: power, relative volume, source selection, mute request.
- Separate remote-control buttons and input selector.
- Optional built-in Apple HomeKit remote event handling.
- API command diagnostics for testing additional commands.

## Installation via HACS (once published)
1. Back up Home Assistant.
2. Open HACS, choose the three-dot menu, then Custom repositories.
3. Add `https://github.com/Gringostar/ha-harman-kardon-avr` with category Integration.
4. Download the integration and restart Home Assistant.
5. For a new installation, add Harman Kardon AVR 370 (Local Remote) under Settings > Devices & services. Enter the receiver IP, TCP port (10025), and comma-separated sources.
6. For an existing installation, keep the same integration entry. The domain `hk_avr_370` and existing entity unique IDs remain unchanged.

Manual installation: copy the `custom_components/hk_avr_370` directory to the HA configuration directory under `custom_components`, and restart.

## HomeKit options
Expose the receiver media player as a HomeKit accessory, not all the individual buttons.
Disable previous HomeKit key automations BEFORE enabling the built-in remote handling in the integration's configuration options; otherwise commands can be sent twice.

| Remote key | Default action after enabling |
| --- | --- |
| Up / Down | Next / previous configured source |
| Left / Right | Disabled; configure after testing surround commands |
| Back | Previous source sent in this session |
| Info | Options menu |
| OK | OK |
| Play/Pause | Toggle mute |

Apple controls the layout and icons. Native mute requests use separate mute-on/off commands, which still need verification on a physical AVR 370. Play/Pause uses the previously working mute-toggle command. HomeKit may require reloading or resetting the individual accessory after a feature change; avoid resetting the entire bridge.

## API diagnostics
Choose a command in the diagnostic API test command selector and press Send API test command. Observe the receiver and inspect the last response attribute. A lack of response does not prove that the receiver ignored the command. Surround candidates are experimental, and none are mapped by default. Do not expose the diagnostic entities in HomeKit.

## Limitations
- Source, power, and mute state reflect sent commands only, not receiver feedback. They reset at HA restart. External remote changes are not tracked.
- No absolute-volume slider: current volume is not known.
- Deep standby may disable network control.
- No factory-reset commands are provided.
- No automatic retries of commands.

## Development
Original Python implementation based on community protocol documentation:
- https://github.com/KarimGeiger/HKAPI
- https://github.com/dannyvanlierop/NodeJS_API_HarmanKardon_AVR
- https://community.home-assistant.io/t/harmon-kardon-avr/7567

Run `python -m unittest discover -s tests -v` from the repository root.
Tests use simulated connections; they do not prove physical command support or live HA compatibility.
