"""Whether the TV's IP Control answers, which everything but the power state needs."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import TvStateCoordinator
from .entity import SmartTvEntity
from .runtime import SmartTvConfigEntry

# It sends nothing.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: SmartTvConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the IP Control sensor of a TV."""
    async_add_entities([IpControlSensor(entry.runtime_data.coordinator)])


class IpControlSensor(SmartTvEntity, BinarySensorEntity):
    """On while IP Control answers to our token."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "ip_control"

    def __init__(self, coordinator: TvStateCoordinator) -> None:
        """Belong to the TV of a coordinator."""
        super().__init__(coordinator, "ip_control")

    @property
    def available(self) -> bool:
        """Always: a TV that does not answer, or not to us, is what this is there to show."""
        return True

    @property
    def is_on(self) -> bool | None:
        """Whether it answered the last request; None before the first."""
        return self.coordinator.ip_control_answers
