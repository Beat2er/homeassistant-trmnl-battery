"""TRMNL API client."""
import logging
import requests

from .const import DEFAULT_API_BASE_URL

_LOGGER = logging.getLogger(__name__)

# (minimum RSSI in dBm, percent), same steps as Terminus shows in its own UI.
_TERMINUS_WIFI_STEPS = [
    (-39, 100), (-46, 90), (-51, 80), (-56, 70), (-61, 60),
    (-66, 50), (-70, 40), (-80, 30), (-90, 20),
]


def _terminus_wifi_strength(rssi):
    """Convert RSSI (dBm) to percent the way Terminus does."""
    for min_rssi, percent in _TERMINUS_WIFI_STEPS:
        if rssi >= min_rssi:
            return percent
    return 10


def normalize_device(device: dict) -> dict:
    """Map a Terminus (BYOS) device to the TRMNL cloud field names.

    Cloud devices always have a `friendly_id` and are returned unchanged.
    """
    if "friendly_id" in device:
        return device

    # Terminus stores 0 (not null) for values the device never reported.
    battery_charge = device.get("battery_charge") or None
    rssi = device.get("wifi_signal") or None

    return {
        **device,
        "friendly_id": device["mac_address"],
        "name": device.get("label") or device["mac_address"],
        # None makes the percentage sensor fall back to the voltage estimate.
        "percent_charged": battery_charge,
        "rssi": rssi,
        "wifi_strength": None if rssi is None else _terminus_wifi_strength(rssi),
        "last_ping_at": device.get("synced_at"),
    }


class TrmnlApiClient:
    """TRMNL API client."""

    def __init__(self, api_key: str, api_base_url: str = DEFAULT_API_BASE_URL):
        """Initialize the API client."""
        self.api_key = api_key
        self.api_base_url = api_base_url.rstrip('/')

        # Headers for /api/devices (main API key)
        self.main_headers = {
            "accept": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }

    def get_devices(self):
        """Get TRMNL devices information."""
        devices_endpoint = f"{self.api_base_url}/api/devices"
        try:
            response = requests.get(devices_endpoint, headers=self.main_headers, timeout=10)
            response.raise_for_status()
            devices = response.json().get("data", [])
            if not isinstance(devices, list):
                return devices  # Rejected by the config flow validation.
            return [normalize_device(device) for device in devices]
        except requests.exceptions.RequestException as err:
            _LOGGER.error("Error fetching TRMNL devices from %s: %s", devices_endpoint, err)
            raise
        except ValueError as err: # Catch JSON decoding errors
            _LOGGER.error("Error decoding JSON from TRMNL devices from %s: %s", devices_endpoint, err)
            raise
