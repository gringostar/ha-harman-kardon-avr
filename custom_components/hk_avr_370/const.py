"""Constants for the local remote."""
DOMAIN = "hk_avr_370"
PORT = 10025
CONF_SOURCES = "sources"
DEFAULT_SOURCES = "Cable Sat, Disc, DVR, Radio, TV, USB, Game, Media Server, Home Network, AUX, Source A, Source B, Source C, Source D"

# HomeKit remote event behavior is opt-in to avoid double-triggering older
# user automations. All mappings are live options; no re-pair for these.
CONF_HOMEKIT_REMOTE = "homekit_remote"
CONF_OSD_MODE = "osd_mode"
CONF_BACK_EXITS_OSD = "back_exits_osd"
CONF_CYCLE_SOURCES = "cycle_sources"
CONF_UPNP_URL = "upnp_description_url"
OSD_KEYS = {
    "arrow_up": "up", "arrow_down": "down",
    "arrow_left": "left", "arrow_right": "right",
    "select": "ok", "back": "back",
}
CONF_LEFT = "left_action"
CONF_RIGHT = "right_action"
CONF_BACK = "back_action"
CONF_INFO = "info_action"
CONF_OK = "ok_action"
CONF_PLAY_PAUSE = "play_pause_action"
REMOTE_DEFAULTS = {
    CONF_LEFT: "none", CONF_RIGHT: "none",
    CONF_BACK: "previous_input", CONF_INFO: "info",
    CONF_OK: "ok", CONF_PLAY_PAUSE: "mute-toggle",
}
REMOTE_KEY_OPTIONS = {
    "arrow_left": CONF_LEFT, "arrow_right": CONF_RIGHT, "back": CONF_BACK,
    "information": CONF_INFO, "select": CONF_OK, "play_pause": CONF_PLAY_PAUSE,
}
EVENT_REMOTE_KEY = "homekit_tv_remote_key_pressed"
