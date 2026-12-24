"""What a console left on the broker under an id it had before: emptied once
the console speaks under its present one."""

from __future__ import annotations

import asyncio
import logging

from homeassistant.components import mqtt
from homeassistant.components.mqtt import ReceiveMessage
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from .const import BOREALE_PREFIX, DEFAULT_PREFIX

_LOGGER = logging.getLogger(__name__)

# The broker hands the retained messages over at once, but at a start Home
# Assistant's client sends its subscriptions a moment later.
LISTEN_TIME = 10.0


async def async_clear_leftovers(hass: HomeAssistant, name: str, prefix: str, former: list[str]) -> None:
    """Empties the retained messages under the ids of `former`, on both trees,
    only for an id the broker says offline and that stays silent: another one is
    a console of its own (an SD card copied over), and is left alone."""
    for console_id in former:
        kept: set[str] = set()
        said: set[str | bytes | bytearray] = set()  # on `availability`
        spoke = False

        @callback
        def _on_message(msg: ReceiveMessage, kept: set[str] = kept, said: set[str | bytes | bytearray] = said) -> None:
            nonlocal spoke
            if not msg.payload:
                return
            if msg.topic.endswith("/availability"):
                said.add(msg.payload)
            spoke = spoke or not msg.retain
            kept.add(msg.topic)

        unsubscribe = []
        try:
            for at in sorted({prefix, BOREALE_PREFIX, DEFAULT_PREFIX}):
                # As bytes: the icons are there too.
                unsubscribe.append(await mqtt.async_subscribe(hass, f"{at}/{console_id}/#", _on_message, 1, None))
            await asyncio.sleep(LISTEN_TIME)
            if kept and (spoke or said != {b"offline"}):
                _LOGGER.info("%s: %s, an id it had before, may still be in use: left as it is", name, console_id)
                continue
            for topic in sorted(kept):
                await mqtt.async_publish(hass, topic, "", qos=1, retain=True)
        except HomeAssistantError as err:
            _LOGGER.warning("%s: what it left under its former id %s could not be emptied: %r", name, console_id, err)
        else:
            if kept:
                _LOGGER.info("%s: %d topics emptied under its former id %s", name, len(kept), console_id)
        finally:
            for remove in unsubscribe:
                remove()
