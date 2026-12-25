"""What every entity of a TV has in common."""

from homeassistant.const import CONF_MAC, CONF_MODEL, CONF_MODEL_ID
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_FIRMWARE, DOMAIN
from .coordinator import TvStateCoordinator


class SmartTvEntity(CoordinatorEntity[TvStateCoordinator]):
    """An entity of one TV.

    It stays available while the TV is off or answers nothing: Home Assistant skips
    an action on an unavailable entity, and then nothing could turn the TV on.
    """

    _attr_has_entity_name = True

    def __init__(self, coordinator: TvStateCoordinator, key: str) -> None:
        """Belong to the TV of a coordinator; `key` is unique among its entities."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        device_id = entry.unique_id
        # The config flow creates no entry without one.
        assert device_id is not None
        mac = entry.data.get(CONF_MAC)
        self._attr_unique_id = f"{device_id}_{key}"
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_NETWORK_MAC, mac)} if mac else set(),
            identifiers={(DOMAIN, device_id)},
            manufacturer="Samsung",
            model=entry.data.get(CONF_MODEL),
            model_id=entry.data.get(CONF_MODEL_ID),
            name=entry.title,
            sw_version=entry.data.get(CONF_FIRMWARE),
        )
