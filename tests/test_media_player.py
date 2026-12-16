"""Tests for the template media player entity."""

from __future__ import annotations

from typing import Any

from homeassistant.components.media_player import (
    ATTR_INPUT_SOURCE,
    ATTR_MEDIA_TITLE,
    ATTR_MEDIA_VOLUME_LEVEL,
    MediaPlayerEntityFeature,
)
from homeassistant.const import ATTR_ENTITY_ID, ATTR_SUPPORTED_FEATURES
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import async_capture_events

from custom_components.template_media_player.const import DOMAIN

from .conftest import SetupPlayers

ENTITY_ID = "media_player.template"


def _entity(hass: HomeAssistant, entity_id: str = ENTITY_ID) -> Any:
    return hass.data["media_player"].get_entity(entity_id)


def _calls(hass: HomeAssistant, key: str) -> list[tuple[str, tuple[Any, ...]]]:
    return _entity(hass, f"media_player.{key}").calls


def _event_script(name: str, **data: str) -> list[dict[str, Any]]:
    return [{"event": name, "event_data": data}]


async def _call(hass: HomeAssistant, service: str, **data: Any) -> None:
    await hass.services.async_call(
        "media_player",
        service,
        {ATTR_ENTITY_ID: ENTITY_ID, **data},
        blocking=True,
    )
    await hass.async_block_till_done()


async def test_entity_id_and_static_name(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """The configuration key is the object id, the name stays static."""
    await setup_players({"template": {"name": "Living Room", "state": "on"}})

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == "on"
    assert state.name == "Living Room"
    entry = er.async_get(hass).async_get(ENTITY_ID)
    assert entry is not None
    assert entry.unique_id == "template"
    assert entry.platform == DOMAIN


async def test_templated_name_with_global_template(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """The global template is available in all templates."""
    await setup_players(
        {
            "template": {
                "global_template": "{% set mode = 'paused' %}",
                "name": "{{ 'Player ' ~ mode }}",
                "state": "{{ mode }}",
                "attributes": {"mode": "{{ mode }}"},
            }
        }
    )

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == "paused"
    assert state.name == "Player paused"
    assert state.attributes["mode"] == "paused"


async def test_invalid_state(
    hass: HomeAssistant, setup_players: SetupPlayers, caplog: pytest.LogCaptureFixture
) -> None:
    """An invalid state is logged and results in an unknown state."""
    await setup_players({"template": {"state": "flying"}})

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == "unknown"
    assert "Received invalid state: flying" in caplog.text


async def test_base_player_without_source_list(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """A base player without source list does not break the setup (#10)."""
    await setup_players(
        {
            "template": {
                "base_media_player_entity_id": "media_player.base_without_sources"
            }
        }
    )

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == "off"
    assert not (
        state.attributes[ATTR_SUPPORTED_FEATURES]
        & MediaPlayerEntityFeature.SELECT_SOURCE
    )

    # Selecting a source must not fail either.
    await _entity(hass).async_select_source("A")
    assert _calls(hass, "base_without_sources") == []


async def test_follows_base_player(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """State and media attributes of the base player are taken over."""
    await setup_players(
        {"template": {"base_media_player_entity_id": "media_player.base"}}
    )

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == "off"
    assert state.attributes["source_list"] == ["A", "B"]

    await _call(hass, "turn_on")

    assert _calls(hass, "base") == [("turn_on", ())]
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == "playing"
    assert state.attributes[ATTR_MEDIA_VOLUME_LEVEL] == 0.5
    assert state.attributes[ATTR_MEDIA_TITLE] == "Song"
    assert state.attributes["entity_picture"] == "https://example.com/cover.png"

    await hass.services.async_call(
        "media_player",
        "turn_off",
        {ATTR_ENTITY_ID: "media_player.base"},
        blocking=True,
    )
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == "off"


async def test_template_attributes_override_base_player(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """Template attributes take precedence over the base player."""
    await setup_players(
        {
            "template": {
                "base_media_player_entity_id": "media_player.base",
                "state": "playing",
                "attributes": {
                    "media_title": "{{ 'Override' }}",
                    "source": "{{ 'B' }}",
                },
            }
        }
    )
    await hass.services.async_call(
        "media_player",
        "turn_on",
        {ATTR_ENTITY_ID: "media_player.base"},
        blocking=True,
    )
    await hass.async_block_till_done()

    entity = _entity(hass)
    assert entity.media_title == "Override"
    assert entity.source == "B"
    assert entity.media_artist == "Artist"
    assert entity.volume_level == 0.5
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.attributes[ATTR_MEDIA_TITLE] == "Override"
    assert state.attributes[ATTR_INPUT_SOURCE] == "B"


async def test_media_image_from_base_player(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """The media image is fetched from the base player."""
    await setup_players(
        {"template": {"base_media_player_entity_id": "media_player.base"}}
    )
    entity = _entity(hass)

    assert await entity.async_get_media_image() == (b"image", "image/png")


async def test_delegates_services_to_base_player(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """Services without a script are passed to the base player."""
    await setup_players(
        {
            "template": {
                "state": "playing",
                "base_media_player_entity_id": "media_player.base",
            }
        }
    )
    entity = _entity(hass)

    await entity.async_toggle()
    await entity.async_media_play()
    await entity.async_media_pause()
    await entity.async_media_play_pause()
    await entity.async_media_stop()
    await entity.async_media_next_track()
    await entity.async_media_previous_track()
    await entity.async_media_seek(12)
    await entity.async_volume_up()
    await entity.async_volume_down()
    await entity.async_set_volume_level(0.3)
    await entity.async_mute_volume(True)
    await entity.async_set_shuffle(True)
    await entity.async_set_repeat("all")
    await entity.async_clear_playlist()
    await entity.async_join_players(["media_player.browser"])
    await entity.async_unjoin_player()
    await entity.async_turn_off()
    await entity.async_select_source("B")
    await entity.async_play_media("music", "song")

    assert [name for name, _ in _calls(hass, "base")] == [
        "toggle",
        "media_play",
        "media_pause",
        "media_play_pause",
        "media_stop",
        "media_next_track",
        "media_previous_track",
        "media_seek",
        "volume_up",
        "volume_down",
        "volume_set",
        "volume_mute",
        "shuffle_set",
        "repeat_set",
        "clear_playlist",
        "join",
        "unjoin",
        "turn_off",
        "select_source",
        "play_media",
    ]


SERVICE_SCRIPTS: list[tuple[str, dict[str, Any], dict[str, Any]]] = [
    ("turn_on", {}, {}),
    ("turn_off", {}, {}),
    ("toggle", {}, {}),
    ("media_play", {}, {}),
    ("media_pause", {}, {}),
    ("media_play_pause", {}, {}),
    ("media_stop", {}, {}),
    ("media_next_track", {}, {}),
    ("media_previous_track", {}, {}),
    ("clear_playlist", {}, {}),
    ("unjoin", {}, {}),
    ("volume_up", {}, {}),
    ("volume_down", {}, {}),
    ("media_seek", {"seek_position": 42}, {"value": "{{ position }}"}),
    ("volume_set", {"volume_level": 0.25}, {"value": "{{ volume }}"}),
    ("volume_mute", {"is_volume_muted": True}, {"value": "{{ mute }}"}),
    ("shuffle_set", {"shuffle": True}, {"value": "{{ shuffle }}"}),
    ("repeat_set", {"repeat": "one"}, {"value": "{{ repeat }}"}),
    (
        "join",
        {"group_members": ["media_player.base"]},
        {"value": "{{ group_members }}"},
    ),
    (
        "play_media",
        {"media_content_type": "music", "media_content_id": "song"},
        {"value": "{{ media_type }}/{{ media_id }}"},
    ),
]

EXPECTED_VALUES = {
    "media_seek": 42,
    "volume_set": 0.25,
    "volume_mute": True,
    "shuffle_set": True,
    "repeat_set": "one",
    "join": ["media_player.base"],
    "play_media": "music/song",
}


async def test_service_scripts(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """Every service runs its script with the service data as variables."""
    await setup_players(
        {
            "template": {
                "state": "playing",
                "variables": {"room": "kitchen"},
                "service_scripts": {
                    service: _event_script(
                        "script_ran", service=service, room="{{ room }}", **data
                    )
                    for service, _, data in SERVICE_SCRIPTS
                },
            }
        }
    )
    events: list[Event] = async_capture_events(hass, "script_ran")

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    features = MediaPlayerEntityFeature(state.attributes[ATTR_SUPPORTED_FEATURES])
    for feature in (
        MediaPlayerEntityFeature.TURN_ON,
        MediaPlayerEntityFeature.TURN_OFF,
        MediaPlayerEntityFeature.PLAY,
        MediaPlayerEntityFeature.PAUSE,
        MediaPlayerEntityFeature.STOP,
        MediaPlayerEntityFeature.NEXT_TRACK,
        MediaPlayerEntityFeature.PREVIOUS_TRACK,
        MediaPlayerEntityFeature.SEEK,
        MediaPlayerEntityFeature.VOLUME_SET,
        MediaPlayerEntityFeature.VOLUME_MUTE,
        MediaPlayerEntityFeature.VOLUME_STEP,
        MediaPlayerEntityFeature.SHUFFLE_SET,
        MediaPlayerEntityFeature.REPEAT_SET,
        MediaPlayerEntityFeature.CLEAR_PLAYLIST,
        MediaPlayerEntityFeature.GROUPING,
        MediaPlayerEntityFeature.PLAY_MEDIA,
    ):
        assert feature in features, feature

    for service, service_data, _ in SERVICE_SCRIPTS:
        await _call(hass, service, **service_data)

    ran = {event.data["service"]: event.data for event in events}
    assert set(ran) == {service for service, _, _ in SERVICE_SCRIPTS}
    assert all(data["room"] == "kitchen" for data in ran.values())
    for service, value in EXPECTED_VALUES.items():
        assert ran[service]["value"] == value, service


async def test_source_and_sound_mode_scripts(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """Sources and sound modes run their own scripts."""
    await setup_players(
        {
            "template": {
                "state": "on",
                "source_scripts": {"TV": _event_script("source", source="TV")},
                "sound_mode_scripts": {"Movie": _event_script("sound", mode="Movie")},
            }
        }
    )
    sources = async_capture_events(hass, "source")
    sounds = async_capture_events(hass, "sound")

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.attributes["source_list"] == ["TV"]
    assert state.attributes["sound_mode_list"] == ["Movie"]

    await _call(hass, "select_source", source="TV")
    await _call(hass, "select_sound_mode", sound_mode="Movie")
    entity = _entity(hass)
    await entity.async_select_source("Radio")
    await entity.async_select_sound_mode("Music")

    assert len(sources) == 1
    assert len(sounds) == 1


async def test_sound_modes_of_base_player(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """Sound modes are delegated to the base player."""
    await setup_players(
        {"template": {"base_media_player_entity_id": "media_player.base"}}
    )
    _entity(hass, "media_player.base")._attr_sound_mode_list = ["Stereo"]
    entity = _entity(hass)

    await entity.async_select_sound_mode("Stereo")

    assert _calls(hass, "base") == [("select_sound_mode", ("Stereo",))]


async def test_without_base_player(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """Without scripts and base player, services do nothing."""
    await setup_players({"template": {"state": "on"}})
    entity = _entity(hass)

    await entity.async_turn_off()
    await entity.async_play_media("music", "song")
    assert entity.source_list == []
    assert entity.sound_mode_list == []
    assert entity.volume_step == 0.1
    assert entity.media_title is None


async def test_pictures_of_declared_player(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """The album art of the player in the `player` attribute is used."""
    await setup_players(
        {
            "template": {
                "state": "playing",
                "attributes": {
                    "player": "{{ 'media_player.base' }}",
                    "entity_picture_local": "",
                },
            }
        }
    )
    entity = _entity(hass)
    assert entity.entity_picture is None
    assert entity.media_image_url is None
    assert entity.media_image_hash is None

    await hass.services.async_call(
        "media_player",
        "turn_on",
        {ATTR_ENTITY_ID: "media_player.base"},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert entity.media_image_url == "https://example.com/cover.png"
    assert entity.media_image_remotely_accessible is False
    assert entity.media_image_hash is not None
    assert await entity.async_get_media_image() == (b"image", "image/png")
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    base_state = hass.states.get("media_player.base")
    assert base_state is not None
    # The local picture of the player is preferred.
    assert (
        state.attributes["entity_picture"]
        == base_state.attributes["entity_picture_local"]
    )
    assert "entity_picture_local" not in state.attributes


async def test_picture_of_missing_declared_player(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """A picture attribute is used while the declared player does not exist."""
    await setup_players(
        {
            "template": {
                "state": "playing",
                "attributes": {
                    "player": "media_player.missing",
                    "entity_picture": "/local/cover.png",
                },
            }
        }
    )
    entity = _entity(hass)

    assert entity.entity_picture == "/local/cover.png"
    assert entity.media_image_url == "/local/cover.png"
