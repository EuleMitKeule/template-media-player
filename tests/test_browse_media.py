"""Tests for browsing, searching and playing media."""

from __future__ import annotations

import json
from typing import Any

from homeassistant.components.media_player import (
    BrowseMedia,
    MediaClass,
    MediaPlayerEntityFeature,
    SearchMediaQuery,
)
from homeassistant.const import ATTR_SUPPORTED_FEATURES
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
import pytest
from pytest_homeassistant_custom_component.common import async_capture_events

from custom_components.template_media_player.const import BROWSE_PAYLOAD_PREFIX

from .conftest import SetupPlayers

ENTITY_ID = "media_player.template"

BROWSE_RESULT = {
    "media_class": "directory",
    "media_content_id": "root",
    "media_content_type": "apps",
    "title": "Custom",
    "can_play": False,
    "can_expand": True,
    "children": [
        {
            "media_class": "track",
            "media_content_id": "{{ media_content_id }}",
            "media_content_type": "music",
            "title": "Track",
            "can_play": True,
            "can_expand": False,
            "thumbnail": "https://example.com/track.png",
        }
    ],
}


def _entity(hass: HomeAssistant, entity_id: str = ENTITY_ID) -> Any:
    return hass.data["media_player"].get_entity(entity_id)


def _calls(hass: HomeAssistant, key: str) -> list[tuple[str, tuple[Any, ...]]]:
    return _entity(hass, f"media_player.{key}").calls


def _respond(result: Any) -> list[dict[str, Any]]:
    return [
        {"variables": {"result": result}},
        {"stop": "done", "response_variable": "result"},
    ]


def _browse_id(
    source: str, media_type: str | None = None, media_id: str | None = None
) -> str:
    payload: dict[str, Any] = {"s": source}
    if media_id:
        payload["t"] = media_type
        payload["i"] = media_id
    return BROWSE_PAYLOAD_PREFIX + json.dumps(payload, separators=(",", ":"))


async def test_browse_and_search_scripts(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """Browse and search scripts build the media tree."""
    await setup_players(
        {
            "template": {
                "state": "on",
                "service_scripts": {
                    "browse_media": _respond(BROWSE_RESULT),
                    "search_media": _respond({"media": [BROWSE_RESULT["children"][0]]}),
                },
            }
        }
    )
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    features = MediaPlayerEntityFeature(state.attributes[ATTR_SUPPORTED_FEATURES])
    assert MediaPlayerEntityFeature.BROWSE_MEDIA in features
    assert MediaPlayerEntityFeature.SEARCH_MEDIA in features
    assert MediaPlayerEntityFeature.PLAY_MEDIA in features

    result = await _entity(hass).async_browse_media("music", "song")
    assert result.title == "Custom"
    assert result.children is not None
    assert result.children[0].media_content_id == "song"
    assert result.children[0].thumbnail == "https://example.com/track.png"

    search = await _entity(hass).async_search_media(
        SearchMediaQuery(search_query="x", media_content_id="query")
    )
    assert [item.media_content_id for item in search.result] == ["query"]


@pytest.mark.parametrize(
    ("result", "message"),
    [
        ("text", "did not return a dictionary"),
        ({"title": "x"}, "missing required attributes"),
        ({**BROWSE_RESULT, "children": "x"}, "child items must be a list"),
        ({**BROWSE_RESULT, "children": ["x"]}, "child items must be dictionaries"),
    ],
)
async def test_invalid_browse_script_result(
    hass: HomeAssistant, setup_players: SetupPlayers, result: Any, message: str
) -> None:
    """Invalid browse script results raise a readable error."""
    await setup_players(
        {"template": {"service_scripts": {"browse_media": _respond(result)}}}
    )

    with pytest.raises(HomeAssistantError, match=message):
        await _entity(hass).async_browse_media()


@pytest.mark.parametrize(
    ("result", "message"),
    [
        ("text", "did not return a dictionary"),
        ({"media": "x"}, "did not return a list"),
        ({"media": ["x"]}, "invalid structure"),
    ],
)
async def test_invalid_search_script_result(
    hass: HomeAssistant, setup_players: SetupPlayers, result: Any, message: str
) -> None:
    """Invalid search script results raise a readable error."""
    await setup_players(
        {"template": {"service_scripts": {"search_media": _respond(result)}}}
    )

    with pytest.raises(HomeAssistantError, match=message):
        await _entity(hass).async_search_media(SearchMediaQuery(search_query="x"))


async def test_delegate_to_browse_and_search_entities(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """Browse, search and play are passed to the configured entities."""
    await setup_players(
        {
            "template": {
                "browse_media_entity_id": "media_player.browser",
                "search_media_entity_id": "media_player.browser",
            }
        }
    )
    entity = _entity(hass)

    result = await entity.async_browse_media("library", "root")
    assert result.title == "browser library"
    search = await entity.async_search_media(SearchMediaQuery(search_query="x"))
    assert len(search.result) == 3
    await entity.async_play_media("music", "song")

    assert [name for name, _ in _calls(hass, "browser")] == [
        "browse_media",
        "search_media",
        "play_media",
    ]


async def test_delegate_to_base_player(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """Without browse and search entities the base player is used."""
    await setup_players(
        {"template": {"base_media_player_entity_id": "media_player.base"}}
    )
    entity = _entity(hass)

    await entity.async_browse_media()
    await entity.async_search_media(SearchMediaQuery(search_query="x"))

    assert [name for name, _ in _calls(hass, "base")] == [
        "browse_media",
        "search_media",
    ]


async def test_no_browse_or_search_target(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """Without any target browsing and searching fail."""
    await setup_players({"template": {"state": "on"}})

    with pytest.raises(HomeAssistantError, match="No browse media entity"):
        await _entity(hass).async_browse_media()
    with pytest.raises(HomeAssistantError, match="No search media entity"):
        await _entity(hass).async_search_media(SearchMediaQuery(search_query="x"))


async def test_browse_media_sources(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """Browse media sources are shown as folders and play on their entity."""
    await setup_players(
        {
            "template": {
                "name": "Living Room",
                "state": "on",
                "source_scripts": {"Spotify": [{"event": "source_spotify"}]},
                "browse_media_sources": {
                    "Spotify": {
                        "entity_id": "media_player.spotify",
                        "source": "Spotify",
                        "thumbnail": "https://example.com/spotify.png",
                    },
                    "Library": {
                        "entity_id": "media_player.browser",
                        "title": "My Library",
                        "domain": "plex",
                    },
                },
            }
        }
    )
    source_events = async_capture_events(hass, "source_spotify")
    entity = _entity(hass)

    root = await entity.async_browse_media()
    assert root.title == "Living Room"
    assert root.children is not None
    assert [child.title for child in root.children] == ["Spotify", "My Library"]
    assert root.children[0].thumbnail == "https://example.com/spotify.png"
    assert root.children[1].thumbnail == "/api/brands/integration/plex/icon.png"
    assert all(child.media_class == MediaClass.APP for child in root.children)

    folder = await entity.async_browse_media("app", root.children[0].media_content_id)
    assert folder.title == "spotify library"
    assert folder.children is not None
    track = folder.children[0]
    assert track.media_content_id.startswith(BROWSE_PAYLOAD_PREFIX)

    await entity.async_play_media("track", track.media_content_id)
    assert _calls(hass, "spotify")[-1] == (
        "play_media",
        ("track", "spotify:track:1"),
    )
    assert len(source_events) == 1

    with pytest.raises(HomeAssistantError, match="Unknown browse media source"):
        await entity.async_browse_media("app", _browse_id("Missing"))
    with pytest.raises(HomeAssistantError, match="Unknown browse media source"):
        await entity.async_play_media("track", _browse_id("Missing", "x", "y"))


async def test_play_entity_template(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """The play entity of a browse media source can be a template."""
    await setup_players(
        {
            "template": {
                "browse_media_sources": {
                    "Spotify": {
                        "entity_id": "media_player.spotify",
                        "play_entity_id": "{{ 'media_player.base' }}",
                    },
                    "Broken": {
                        "entity_id": "media_player.spotify",
                        "play_entity_id": "media_player.missing",
                    },
                },
            }
        }
    )
    entity = _entity(hass)

    await entity.async_play_media("track", _browse_id("Spotify", "track", "x"))
    assert _calls(hass, "base") == [("play_media", ("track", "x"))]

    with pytest.raises(HomeAssistantError, match="No playable entity"):
        await entity.async_play_media("track", _browse_id("Broken", "track", "x"))


async def test_browse_source_without_entity(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """A browse media source without reachable target raises an error."""
    await setup_players(
        {
            "template": {
                "browse_media_sources": {
                    "Missing": {"entity_id": "media_player.missing"},
                },
            }
        }
    )

    with pytest.raises(HomeAssistantError, match="Could not browse media source"):
        await _entity(hass).async_browse_media("app", _browse_id("Missing"))


async def test_search_results_are_assigned_to_sources(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """Search results are wrapped so that they play on their source."""
    await setup_players(
        {
            "template": {
                "search_media_entity_id": "media_player.browser",
                "browse_media_sources": {
                    "Radio": {"media_source": "radio_browser"},
                    "Spotify": {
                        "entity_id": "media_player.spotify",
                        "domain": "spotify",
                    },
                },
            }
        }
    )

    search = await _entity(hass).async_search_media(SearchMediaQuery(search_query="x"))

    assert [item.media_content_id for item in search.result] == [
        _browse_id("Spotify", "track", "spotify:track:1"),
        _browse_id("Spotify", "track", "library://track/2"),
        _browse_id("Spotify", "track", "other"),
    ]


def _item(media_id: str, media_type: str = "music") -> BrowseMedia:
    return BrowseMedia(
        media_class=MediaClass.TRACK,
        media_content_id=media_id,
        media_content_type=media_type,
        title=media_id,
        can_play=True,
        can_expand=False,
    )


@pytest.mark.parametrize(
    ("sources", "item", "expected"),
    [
        ({"S": {"domain": "spotify"}}, _item("spotify:track:1"), "S"),
        ({"P": {"domain": "plex"}}, _item("plex://server/1"), "P"),
        ({"R": {"media_source": "radio_browser"}}, _item("x", "radio"), "R"),
        (
            {"R": {"media_source": "radio_browser"}, "S": {"domain": "spotify"}},
            _item("media-source://radio_browser/abc"),
            "R",
        ),
        ({"S": {"domain": "spotify"}}, _item("plex://server/1"), None),
        ({"P": {"domain": "plex"}}, _item("spotify:track:1"), None),
        ({"S": {"domain": "spotify"}}, _item("library://track/1"), "S"),
        (
            {"R": {"media_content_id": "radio", "domain": "music_assistant"}},
            _item("x"),
            "R",
        ),
        ({"P": {"domain": "plex"}}, _item("other"), None),
    ],
)
async def test_browse_source_for_item(
    hass: HomeAssistant,
    setup_players: SetupPlayers,
    sources: dict[str, Any],
    item: BrowseMedia,
    expected: str | None,
) -> None:
    """Search results are assigned to the source of their integration."""
    await setup_players(
        {
            "template": {
                "browse_media_sources": {
                    key: {"entity_id": "media_player.browser", **config}
                    for key, config in sources.items()
                },
            }
        }
    )

    assert _entity(hass)._browse_source_for_item(item) == expected


async def test_play_media_script_with_media_source(
    hass: HomeAssistant, setup_players: SetupPlayers
) -> None:
    """The play media script receives the plain media id."""
    await setup_players(
        {
            "template": {
                "service_scripts": {
                    "play_media": [
                        {
                            "event": "played",
                            "event_data": {"media": "{{ media_type }}:{{ media_id }}"},
                        }
                    ]
                },
            }
        }
    )
    events = async_capture_events(hass, "played")

    await _entity(hass).async_play_media("music", "song")
    await hass.async_block_till_done()

    assert events[0].data["media"] == "music:song"
