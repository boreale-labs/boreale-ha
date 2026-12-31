"""What the console's documents are made of, for the parts read inside them.

A document comes from the broker, where anything can write. A value that is not of the kind expected there reads
as absent (unknown), whoever reads it: it neither fails an entity nor keeps the others from their news."""

from __future__ import annotations

from collections.abc import Callable
import logging
from typing import Any, Final

_LOGGER = logging.getLogger(__name__)

_ABSENT: Final = object()


def _text(value: Any) -> bool:
    return isinstance(value, str)


def _list(value: Any) -> bool:
    return isinstance(value, list)


def _flag(value: Any) -> bool:
    return isinstance(value, bool)


def _dates(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(day, str) for day in value)


def _within(low: int, high: int) -> Callable[[Any], bool]:
    return lambda value: isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high


_POSIX = _within(0, 253_370_764_800)  # up to the year 9999
_COUNT = _within(-(10**9), 10**9)

# A dict: an object, its known keys of these shapes ("*": all of them). A list of one: a list, its items of that
# shape, the others dropped. A function: whether the value is right. What is not named here is left as it came.
_PLAY_LOG: Final = {
    "local_date": _text,
    "per_app": [{"app_id": _text, "s": _COUNT, "min": _COUNT}],
    "per_account": [{"uid": _text}],
}
SHAPES: Final[dict[str, Any]] = {
    "state": {
        "ts": _POSIX,
        "console": {"name": _text},
        "controls": {},
        "timer": {"limits": {}, "bedtime": {}, "remaining_min": _COUNT},
        "activity_today": {"now_playing": {"app_id": _text, "name": _text}},
        "link": {"publishes": {}},
    },
    "time_request": {
        "id": _text,
        "ts": _POSIX,
        "expires_ts": _POSIX,
        "minutes": _COUNT,
        "status": _text,
        "granted_min": _COUNT,
    },
    "system": {"versions": {}, "boot_ts": _POSIX},
    "games": {"games": {"*": {"last_played": _POSIX}}},
    "activity": _PLAY_LOG,
    "names": {"games": {"*": _text}, "accounts": {"*": _text}},
    "week": {
        "days": _dates,  # by position: all or nothing
        "games": [{"app_id": _text, "min": _list}],
        "accounts": [{"uid": _text, "min": _list}],
        "homebrew_min": _list,
    },
    "capabilities": {"modules": {}},
    "notices": {"homebrews": [{}]},
    "pulka": {"downloads": {"current": _text, "paused": _COUNT}, "storage": {}},
    "people": {
        "group": _text,
        "rev": _COUNT,
        "by": _text,
        "people": [{"id": _text, "name": _text, "accounts": [{"console": _text, "uid": _text}]}],
    },
    "group": {"name": _text, "model": _text, "time": {"rev": _COUNT}},
    "common": {
        "group": _text,
        "active": _flag,
        "status": _text,
        "conflict": _flag,
        "applied": _flag,
        **dict.fromkeys(("quota_min", "offline_cap_min", "reserved_min", "extra_min", "limit_min"), _COUNT),
        **dict.fromkeys(("own_min", "others_min", "played_min", "left_min"), _COUNT),
        "members": [
            {
                "id": _text,
                "online": _flag,
                "how": _text,
                "used_min": _COUNT,
                "buffer_min": _COUNT,
                "counted_min": _COUNT,
            }
        ],
    },
    "bridge": {"bridge": {"name": _text, "version": _text}, "checks": _list, "sources": _list},
}


def _shaped(value: Any, shape: Any, path: str, wrong: list[str]) -> Any:
    if value is None:
        return None
    if callable(shape):
        good = shape(value)
    else:
        good = isinstance(value, type(shape))
    if not good:
        wrong.append(path)
        return _ABSENT
    if isinstance(shape, list):
        items = [_shaped(item, shape[0], f"{path}[]", wrong) for item in value]
        return [item for item in items if item is not _ABSENT]
    if isinstance(shape, dict) and shape:
        out = {}
        for key, item in value.items():
            wanted = shape.get(key, shape.get("*"))
            kept = item if wanted is None else _shaped(item, wanted, f"{path}.{key}", wrong)
            if kept is not _ABSENT:
                out[key] = kept
        return out
    return value


def shaped(kind: str, doc: dict[str, Any]) -> dict[str, Any]:
    """`doc` without the values that are not of the kind they should be."""
    wrong: list[str] = []
    out: dict[str, Any] = _shaped(doc, SHAPES[kind], kind, wrong)
    if wrong:
        _LOGGER.debug("%d value(s) of an unexpected kind, read as absent: %s", len(wrong), ", ".join(wrong[:10]))
    return out
