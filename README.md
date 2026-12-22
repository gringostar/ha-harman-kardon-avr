# Harman Kardon AVR for Home Assistant

Unofficial custom integration for local network control of the Harman Kardon AVR 370. No YAML or additional hardware is required. Other models are not yet verified.

**Version 0.3.0 – beta.** Target Home Assistant 2025.1 or newer. Basic control, HomeKit mute and INFO toggling the HDMI OSD have been reported working on an AVR 370. The new combined OSD behavior and source persistence require physical testing.

## Features
- Receiver media player: power, relative volume, source selection, mute request.
- Separate remote-control buttons and input selector.
- Optional built-in Apple HomeKit remote event handling.
- API command diagnostics for testing additional commands.

## Installation via HACS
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

Enable both built-in HomeKit remote and automatic OSD navigation with INFO (the latter defaults to enabled in 0.2.1).

| Remote key | Normal mode | OSD mode |
| --- | --- | --- |
| Up / Down | Next / previous configured source | Up / down |
| Left / Right | Existing configurable actions (disabled by default) | Left / right |
| Back | Previous source by default | Back and exit OSD mode by default |
| OK | Configurable (OK by default) | OK |
| Info | Open the OSD and enter OSD mode | Close the OSD and return to normal |
| Play/Pause | Configurable (toggle mute by default) | Same configurable action |
| Mute, volume, power | Native media-player actions | Same native actions |

INFO always sends the receiver's `info` command with automatic OSD navigation enabled, ignoring the legacy INFO mapping. Disable automatic OSD navigation to use the old customizable INFO action. The receiver has no confirmed OSD-state readback. The mode starts as normal on restart and after sending power-off. Back now exits OSD mode after the command is sent by default. If Back only navigates one level in your submenus, disable the Back exits OSD mode option. If the screen menu is opened or closed externally, or the assumed state diverges, correct the local mode using the diagnostic **OSD mode (manual sync)** selector (`normal` or `osd`). This selector sends no command. A separate **Toggle OSD menu** button sends INFO and updates the assumed mode, as does the INFO API test. Apple controls the layout and icons.

Source selection and the previous source are stored locally after successful TCP sends. The optional Sources for Up/Down configuration field can restrict cycling to a comma-separated ordered subset of existing source names. Leave it empty to cycle all configured sources. The OSD mode diagnostic selector also exposes the latest 12 successfully sent commands (including parameter, last sent source and assumed mode), allowing comparison to the receiver front-panel display. On first installation of 0.2.1, select the current source once using the input selector; the integration cannot know the current source from version 0.2.0. No command is sent during startup. UP followed by DOWN returns to the previous selection when the starting source was known. If an external source change occurs, select the actual input in HA again.

Native mute requests use separate mute-on/off commands. HomeKit may require reloading or resetting the individual accessory after a feature change; avoid resetting the entire bridge. No HomeKit re-pair is normally required for the 0.2.1 update.

## API Explorer (0.3.0)

Two diagnostic entities are available on the AVR device: **API Explorer: investigation** and **Run API Explorer**. They are separate from the existing experimental control-command tester. Do not expose them to HomeKit.

| Investigation | What it does |
| --- | --- |
| `discover` | Finds the configured receiver via SSDP and reads its UPnP device/service XML, including advertised actions and state variables. |
| `read_status` | Requests advertised standard getters: GetVolume, GetVolumeDB, GetMute, GetTransportInfo, GetCurrentTransportActions, GetDeviceCapabilities, and GetCurrentConnectionIDs where present and compatible. |
| `heart_alive` | Experimental heartbeat request on HK Remote TCP, with an empty zone. |
| `heart_alive_main_zone` | Same heartbeat with Main Zone, in case the receiver requires it. |

**Suggested investigation**
1. Turn the AVR on. Choose discover, press Run API Explorer, wait for the running attribute to become false. This may take several seconds if services time out.
2. Select read_status and run. Change the receiver's source or volume using the physical remote and run read_status again. The two latest snapshots and changes are kept separately for each investigation.
3. Run heart_alive twice with different AVR settings. Try heart_alive_main_zone if no response is received.
4. From the integration's three-dot menu select Download diagnostics. The JSON includes the discovery report, recent snapshots, raw response XML/text/hex and comparisons. The selector attributes give a shorter preview. Reports are in memory until restart/reload, so download before restarting.

If discovery finds nothing, ensure the HA host can reach the same local network and the receiver is on. The options dialog allows a UPnP description URL (e.g. the LOCATION announced by SSDP) on the configured receiver's IP; leave it blank for automatic discovery.

No automatic polling, no unknown vendor actions, no UPnP Set/Select actions, no external HTTP endpoints, and no redirect following. Heartbeat is experimental and may return no data. Actual source, volume and OSD state remain unverified; no raw values are used to change normal media-player status. Raw XML/text is capped at 8192 bytes per response; downloaded diagnostics may contain local IP addresses, device names, identifiers and other receiver data. Review before sharing publicly.

## API diagnostics
Choose a command in the diagnostic API test command selector and press Send API test command. Observe the receiver and inspect the last response attribute. A lack of response does not prove that the receiver ignored the command. Surround candidates are experimental, and none are mapped by default. Do not expose the diagnostic entities in HomeKit.

## Limitations
- Source, power, mute and OSD state reflect sent commands only, not receiver feedback. Source history persists; power, mute and OSD mode reset at HA restart. External remote changes are not tracked.
- No absolute-volume slider: current volume is not known.
- Deep standby may disable network control.
- No factory-reset commands are provided.
- No automatic retries of commands.

## Release notes

### 0.3.0
- Manual read-only API Explorer with SSDP/UPnP discovery and standard getter queries.
- Experimental heartbeat variants with raw replies.
- Previous/current snapshots and downloadable diagnostics.
- No automatic status feedback applied until verified on actual hardware.

### 0.2.2
- Back exits assumed OSD navigation by default; configurable for submenu behavior.
- Optional source cycle subset and recent command history for diagnosing source mismatch.
- No confirmed AVR feedback; this does not guarantee physical input switching.

### 0.2.1
- Automatic HomeKit OSD mode via confirmed INFO toggle.
- All four arrows, OK and Back control the OSD in menu mode.
- Normal-mode source cycling and configurable actions retained.
- Persist last and previous source without sending anything on startup.
- Manual OSD mode synchronization and dedicated INFO button.
- Existing domain and entity identifiers retained.

## Development
Original Python implementation based on community protocol documentation:
- https://github.com/KarimGeiger/HKAPI
- https://github.com/dannyvanlierop/NodeJS_API_HarmanKardon_AVR
- https://community.home-assistant.io/t/harmon-kardon-avr/7567

Run `python -m unittest discover -s tests -v` from the repository root.
Tests use simulated connections; they do not prove physical command support or live HA compatibility.
