"""Fake media players that record the calls they receive."""

from __future__ import annotations

from typing import Any

from homeassistant.components.media_player import (
    BrowseMedia,
    MediaClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
    RepeatMode,
    SearchMedia,
    SearchMediaQuery,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback


class FakePlayer(MediaPlayerEntity):
    """Media player that records every call."""

    _attr_should_poll = False
    _attr_supported_features = (
        MediaPlayerEntityFeature.TURN_ON
        | MediaPlayerEntityFeature.TURN_OFF
        | MediaPlayerEntityFeature.PLAY_MEDIA
        | MediaPlayerEntityFeature.BROWSE_MEDIA
        | MediaPlayerEntityFeature.SEARCH_MEDIA
    )

    def __init__(self, key: str, source_list: list[str] | None) -> None:
        self._attr_name = key
        self._attr_unique_id = key
        self._attr_source_list = source_list
        self._attr_state = MediaPlayerState.OFF
        self.calls: list[tuple[str, tuple[Any, ...]]] = []

    def _record(self, name: str, *args: Any) -> None:
        self.calls.append((name, args))

    async def async_turn_on(self) -> None:
        self._record("turn_on")
        self._attr_state = MediaPlayerState.PLAYING
        self._attr_volume_level = 0.5
        self._attr_media_title = "Song"
        self._attr_media_artist = "Artist"
        self._attr_media_image_url = "https://example.com/cover.png"
        self._attr_media_image_remotely_accessible = True
        self.async_write_ha_state()

    async def async_turn_off(self) -> None:
        self._record("turn_off")
        self._attr_state = MediaPlayerState.OFF
        self.async_write_ha_state()

    async def async_toggle(self) -> None:
        self._record("toggle")

    async def async_media_play(self) -> None:
        self._record("media_play")

    async def async_media_pause(self) -> None:
        self._record("media_pause")

    async def async_media_play_pause(self) -> None:
        self._record("media_play_pause")

    async def async_media_stop(self) -> None:
        self._record("media_stop")

    async def async_media_next_track(self) -> None:
        self._record("media_next_track")

    async def async_media_previous_track(self) -> None:
        self._record("media_previous_track")

    async def async_media_seek(self, position: float) -> None:
        self._record("media_seek", position)

    async def async_volume_up(self) -> None:
        self._record("volume_up")

    async def async_volume_down(self) -> None:
        self._record("volume_down")

    async def async_set_volume_level(self, volume: float) -> None:
        self._record("volume_set", volume)

    async def async_mute_volume(self, mute: bool) -> None:
        self._record("volume_mute", mute)

    async def async_set_shuffle(self, shuffle: bool) -> None:
        self._record("shuffle_set", shuffle)

    async def async_set_repeat(self, repeat: RepeatMode) -> None:
        self._record("repeat_set", repeat)

    async def async_clear_playlist(self) -> None:
        self._record("clear_playlist")

    async def async_join_players(self, group_members: list[str]) -> None:
        self._record("join", group_members)

    async def async_unjoin_player(self) -> None:
        self._record("unjoin")

    async def async_select_source(self, source: str) -> None:
        self._record("select_source", source)

    async def async_select_sound_mode(self, sound_mode: str) -> None:
        self._record("select_sound_mode", sound_mode)

    async def async_play_media(
        self, media_type: MediaType | str, media_id: str, **kwargs: Any
    ) -> None:
        self._record("play_media", media_type, media_id)

    async def async_get_media_image(self) -> tuple[bytes | None, str | None]:
        return b"image", "image/png"

    async def async_browse_media(
        self,
        media_content_type: MediaType | str | None = None,
        media_content_id: str | None = None,
    ) -> BrowseMedia:
        self._record("browse_media", media_content_type, media_content_id)
        child = BrowseMedia(
            media_class=MediaClass.TRACK,
            media_content_id=f"{self._attr_name}:track:1",
            media_content_type=MediaType.TRACK,
            title="Track",
            can_play=True,
            can_expand=False,
        )
        return BrowseMedia(
            media_class=MediaClass.DIRECTORY,
            media_content_id=media_content_id or "root",
            media_content_type=media_content_type or "library",
            title=f"{self._attr_name} library",
            can_play=False,
            can_expand=True,
            children=[child],
        )

    async def async_search_media(self, query: SearchMediaQuery) -> SearchMedia:
        self._record("search_media", query.search_query)
        return SearchMedia(
            result=[
                BrowseMedia(
                    media_class=MediaClass.TRACK,
                    media_content_id=media_id,
                    media_content_type=MediaType.TRACK,
                    title=media_id,
                    can_play=True,
                    can_expand=False,
                )
                for media_id in ("spotify:track:1", "library://track/2", "other")
            ]
        )


async def async_setup_platform(
    hass: HomeAssistant,
    config: dict[str, Any],
    async_add_entities: AddEntitiesCallback,
    discovery_info: dict[str, Any] | None = None,
) -> None:
    """Set up the fake media players."""
    async_add_entities(
        [
            FakePlayer("base", ["A", "B"]),
            FakePlayer("base_without_sources", None),
            FakePlayer("browser", None),
            FakePlayer("spotify", None),
        ]
    )
