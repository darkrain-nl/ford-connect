"""Constants for the Ford Connect integration."""

DOMAIN = "ford_connect"

CONF_VEHICLE = "vehicle"

ISSUES_URL = "https://github.com/darkrain-nl/ford-connect/issues"

OAUTH2_AUTHORIZE = "https://api.vehicle.ford.com/fcon-public/v1/auth/init"
OAUTH2_TOKEN = (
    "https://api.vehicle.ford.com/dah2vb2cprod.onmicrosoft.com/oauth2/v2.0/token"
    "?p=B2C_1A_FCON_AUTHORIZE"
)
OAUTH2_CALLBACK_PATH = "/auth/ford_connect/callback"
