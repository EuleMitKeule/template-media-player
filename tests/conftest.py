"""Fixtures for Template Media Player tests."""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
import pytest

ROOT = Path(__file__).parent.parent
CUSTOM_COMPONENT_PATHS = (
    str(ROOT / "custom_components"),
    str(Path(__file__).parent / "testing_config" / "custom_components"),
)

type SetupPlayers = Callable[[dict[str, Any]], Coroutine[Any, Any, None]]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(
    enable_custom_integrations: None,
) -> None:
    """Enable the integration under test and the fake media players."""
    import custom_components

    # pytest-homeassistant-custom-component ships its own custom_components
    # package, which hides the one of this repository.
    for path in CUSTOM_COMPONENT_PATHS:
        if path not in custom_components.__path__:
            custom_components.__path__.append(path)


@pytest.fixture
def setup_players(hass: HomeAssistant) -> SetupPlayers:
    """Return a function setting up fake players and template media players."""

    async def _setup(media_players: dict[str, Any]) -> None:
        assert await async_setup_component(
            hass,
            "media_player",
            {
                "media_player": [
                    {"platform": "fake_player"},
                    {
                        "platform": "template_media_player",
                        "media_players": media_players,
                    },
                ]
            },
        )
        await hass.async_block_till_done()

    return _setup
