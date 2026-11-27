"""Constants for the Dometic CFX (legacy WiFi) integration."""

DOMAIN = "dometic_cfx"

DEFAULT_HOST = "192.168.1.1"
DEFAULT_PORT = 6378

SCAN_INTERVAL_SECONDS = 60
BACKOFF_SECONDS = (30, 60, 120, 300)
IO_TIMEOUT_SECONDS = 5

MIN_TEMP_C = -22
MAX_TEMP_C = 10
