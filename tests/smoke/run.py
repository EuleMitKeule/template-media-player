"""Start Home Assistant with the integration and check that it works.

pytest-homeassistant-custom-component lags behind Home Assistant releases.
This test runs a real Home Assistant instance of any version instead.

Usage: python tests/smoke/run.py
"""

import asyncio
from pathlib import Path
import shutil
import sys
import tempfile

from homeassistant import bootstrap, runner
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, __version__
from homeassistant.core import Event, HomeAssistant

ROOT = Path(__file__).parent.parent.parent
COMPONENTS = (
    ROOT / "custom_components" / "template_media_player",
    ROOT / "tests" / "testing_config" / "custom_components" / "fake_player",
)


def check(condition: bool, message: str) -> None:
    """Fail the smoke test with a message."""
    if not condition:
        print(f"FAIL: {message}")  # noqa: T201
        sys.exit(1)
    print(f"ok: {message}")  # noqa: T201


async def run_checks(hass: HomeAssistant) -> None:
    """Check the template media players of the configuration."""
    states = {state.entity_id: state for state in hass.states.async_all("media_player")}

    check(
        "media_player.without_sources" in states,
        "player with a base player without sources is set up",
    )
    check(states["media_player.scripted"].state == "playing", "state template renders")
    check(
        states["media_player.scripted"].attributes.get("mode") == "playing",
        "attribute templates use the global template",
    )

    await hass.services.async_call(
        "media_player",
        "turn_on",
        {"entity_id": "media_player.base"},
        blocking=True,
    )
    await hass.async_block_till_done()
    follows = hass.states.get("media_player.follows_base")
    check(
        follows is not None and follows.state == "playing",
        "state of the base player is followed",
    )
    check(
        follows is not None and follows.attributes.get("media_title") == "Song",
        "attributes of the base player are inherited",
    )

    events: list[Event] = []
    for event_type in ("smoke_media_pause", "smoke_source_tv"):
        hass.bus.async_listen(event_type, events.append)
    await hass.services.async_call(
        "media_player",
        "media_pause",
        {"entity_id": "media_player.scripted"},
        blocking=True,
    )
    await hass.services.async_call(
        "media_player",
        "select_source",
        {"entity_id": "media_player.scripted", "source": "TV"},
        blocking=True,
    )
    await hass.async_block_till_done()
    check(len(events) == 2, "service and source scripts run")


def _logged_errors(config_path: Path) -> list[str]:
    return [
        line
        for line in (config_path / "home-assistant.log").read_text().splitlines()
        if "template_media_player" in line and ("ERROR" in line or "Traceback" in line)
    ]


async def run(config_dir: str) -> int:
    """Run Home Assistant and the checks."""
    config_path = Path(config_dir)
    runtime_config = runner.RuntimeConfig(
        config_dir=config_dir, skip_pip=True, log_no_color=True
    )
    hass = await bootstrap.async_setup_hass(runtime_config)
    if hass is None:
        print("FAIL: Home Assistant could not be set up")  # noqa: T201
        return 1
    print(f"Home Assistant {__version__}")  # noqa: T201

    started = asyncio.Event()
    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, lambda _: started.set())
    run_task = asyncio.create_task(hass.async_run())
    await asyncio.wait_for(started.wait(), timeout=120)
    try:
        await run_checks(hass)
    finally:
        await hass.async_stop()
        await run_task

    errors = await asyncio.to_thread(_logged_errors, config_path)
    check(not errors, "no errors of template_media_player are logged")
    return 0


def main() -> int:
    """Prepare a configuration directory and run the smoke test in it."""
    with tempfile.TemporaryDirectory() as config_dir:
        config_path = Path(config_dir)
        shutil.copy(Path(__file__).parent / "configuration.yaml", config_path)
        for component in COMPONENTS:
            shutil.copytree(
                component, config_path / "custom_components" / component.name
            )
        return asyncio.run(run(config_dir))


if __name__ == "__main__":
    sys.exit(main())
