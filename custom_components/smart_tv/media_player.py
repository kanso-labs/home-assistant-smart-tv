"""The TV as a media player: power, volume and inputs."""

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import TvStateCoordinator
from .entity import SmartTvEntity
from .failures import not_valid
from .runtime import SmartTvConfigEntry

# No limit: with one action at a time, whatever is asked of a TV that is starting
# would wait behind the action that turns it on, instead of being told so. The
# client sends one request at a time in any case.
PARALLEL_UPDATES = 0

# What the user sees, and the TV's own name for it.
INPUTS = {"TV": "TV", "HDMI 1": "HDMI1", "HDMI 2": "HDMI2", "HDMI 3": "HDMI3", "HDMI 4": "HDMI4"}

# The TV's own speakers, as `getTVStates` names them.
TV_SPEAKERS = "internal"


async def async_setup_entry(
    hass: HomeAssistant, entry: SmartTvConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the media player of a TV."""
    async_add_entities([SmartTvMediaPlayer(entry.runtime_data.coordinator)])


class SmartTvMediaPlayer(SmartTvEntity, MediaPlayerEntity):
    """The TV itself, so it has the device's name."""

    _attr_device_class = MediaPlayerDeviceClass.TV
    _attr_name = None

    def __init__(self, coordinator: TvStateCoordinator) -> None:
        """Show the inputs as sources."""
        super().__init__(coordinator, "media_player")
        self._attr_source_list = list(INPUTS)
        # Whether something else sets the volume, such as a receiver.
        self._volume_is_elsewhere = False
        self._look_at_the_output()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Take what the coordinator read."""
        self._look_at_the_output()
        super()._handle_coordinator_update()

    def _look_at_the_output(self) -> None:
        """See whether something else sets the volume, such as a receiver.

        The TV then reports 0 all along, and refuses to set it and to mute. It takes
        the steps (measured on the optical output: V7 and V20 in docs/protocol.md).
        A TV that is off reports nothing, and what it had last still counts.
        """
        state = self.coordinator.data
        if state.read_at is not None:
            self._volume_is_elsewhere = state.volume == 0 and state.sound_output not in (None, TV_SPEAKERS)

    @property
    def state(self) -> MediaPlayerState | None:
        """On or off. The TV does not say whether something plays."""
        if (is_on := self.coordinator.data.is_on) is None:
            return None
        return MediaPlayerState.ON if is_on else MediaPlayerState.OFF

    @property
    def supported_features(self) -> MediaPlayerEntityFeature:
        """What can be asked of the TV with its present sound output."""
        features = (
            MediaPlayerEntityFeature.SELECT_SOURCE
            | MediaPlayerEntityFeature.TURN_OFF
            | MediaPlayerEntityFeature.TURN_ON
            | MediaPlayerEntityFeature.VOLUME_STEP
        )
        if self._volume_is_elsewhere:
            return features
        return features | MediaPlayerEntityFeature.VOLUME_MUTE | MediaPlayerEntityFeature.VOLUME_SET

    @property
    def volume_level(self) -> float | None:
        """The volume, from 0 to 1; None if the TV does not know it."""
        volume = self.coordinator.data.volume
        return None if volume is None or self._volume_is_elsewhere else volume / 100

    @property
    def is_volume_muted(self) -> bool | None:
        """Whether the TV is muted; None if that is not for the TV to say."""
        return None if self._volume_is_elsewhere else self.coordinator.data.muted

    @property
    def source(self) -> str | None:
        """The input chosen last. It stays while an app covers it."""
        reported = self.coordinator.data.input_source
        return next((name for name, source in INPUTS.items() if source == reported), reported)

    async def async_turn_on(self) -> None:
        """Turn the TV on."""
        await self.coordinator.async_turn_on()

    async def async_turn_off(self) -> None:
        """Turn the TV off."""
        await self.coordinator.async_turn_off()

    async def async_set_volume_level(self, volume: float) -> None:
        """Set the volume."""
        await self.coordinator.async_set_volume(round(volume * 100))

    async def async_volume_up(self) -> None:
        """Turn the volume one step up."""
        await self.coordinator.async_step_volume(up=True)

    async def async_volume_down(self) -> None:
        """Turn the volume one step down."""
        await self.coordinator.async_step_volume(up=False)

    async def async_mute_volume(self, mute: bool) -> None:
        """Mute the TV, or unmute it."""
        await self.coordinator.async_set_mute(muted=mute)

    async def async_select_source(self, source: str) -> None:
        """Change to an input. A TV that is off is turned on first."""
        if source not in INPUTS:
            raise not_valid("unknown_source", source=source, sources=", ".join(INPUTS))
        await self.coordinator.async_select_input(INPUTS[source])
