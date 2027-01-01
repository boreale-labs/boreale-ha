"""Constants of the Boréale integration (PlayGuard's module for now).

The wire contract (topics, documents, orders) is PlayGuard's
docs/sync-protocol.md: https://github.com/boreale-labs/PlayGuard
"""

from __future__ import annotations

import re
from typing import Final

DOMAIN: Final = "boreale"
# The integration before Boréale: its entries are taken over once
# (__init__.py, config_flow.py), nothing of it is kept. The take-over goes
# with the release after the one that ships it (workbench's suivi).
LEGACY_DOMAIN: Final = "playguard"
# The imported statistics' source and id prefix ("playguard:<id>_play_time"):
# kept from before Boréale, so their history stays (Home Assistant cannot
# rename an external statistic).
STATISTICS_SOURCE: Final = "playguard"
# In an entry's data until its set-up took over the entry it was imported
# from (the integration before Boréale): that entry's id.
CONF_IMPORTED: Final = "imported_from"

# The documents' schema this integration understands, on every topic. A
# document of a newer one is not read (the last one known stays) and raises a
# repair issue; one without `schema` is schema 1.
SCHEMA: Final = 1

DEFAULT_PREFIX: Final = "playguard"
CONF_CONSOLE_ID: Final = "console_id"
CONF_PREFIX: Final = "topic_prefix"
# Which topic tree the console publishes on. 1: everything under
# <prefix>/<id>/ (PlayGuard before Boréale, default prefix "playguard").
# 2: Boréale's, shared by its homebrews: the device's topics under
# <prefix>/<id>/, PlayGuard's under <prefix>/<id>/playguard/ (default prefix
# "boreale"). An entry on tree 1 listens to both and follows the console to
# tree 2 at its first message there, then listens to tree 2 alone. Tree 1
# goes with the release after PlayGuard's that moves to tree 2.
CONF_TREE: Final = "tree"
BOREALE_PREFIX: Final = "boreale"
# The ids the console had before (a reset or a reinstall gives a new one): what
# they left on the broker, retained, is not another console.
CONF_FORMER_IDS: Final = "former_ids"
MODULE: Final = "playguard"
# The device's topics on tree 2 (and "icon/<APP_ID>"); the rest is the module's.
# Pulka's module (the homebrew relays through the agent): its topics are
# `<prefix>/<id>/pulka/…`, at the device's level, not under PlayGuard's.
PULKA: Final = "pulka"
# Its module's name until the app was renamed: consoles that still run a build
# from before are read the same way, into the same entities. Goes, with what
# reads it, in the first release after Pulka's 1.0.0.
PULKA_FORMER: Final = "playshelf"
PULKA_MODULES: Final = (PULKA, PULKA_FORMER)  # the first one announced is read
DEVICE_TOPICS: Final = frozenset(
    {"availability", "capabilities", "system", "notices", "integration", "icon", *PULKA_MODULES}
)
# Turn the console's own Home Assistant discovery off (the integration's
# entities replace it).
CONF_TAKE_OVER: Final = "take_over_discovery"
# While the console is off the broker (asleep, off, out of reach), what it last
# said keeps showing: its sensors keep their last values, its controls are
# unavailable.
CONF_KEEP_VALUES: Final = "keep_values_asleep"
# A refusal that comes after the order's action returned (the console was
# asleep, or the order waited for PlayGuard) raises a notification.
# The notification that follows each order (orders.py). Its stored name is from when it told refusals only.
CONF_NOTIFY_REFUSED: Final = "notify_refused"
# What PlayGuard last said it does not publish (in the entry's data, kept
# across restarts): those entities are not created.
CONF_UNPUBLISHED: Final = "unpublished"
# The sensors of a function the console has off (reasons.py) that the
# integration disabled by itself and waits to hear about when the function is
# back (a repair offers to enable them), and those it is done with: answered,
# or enabled or disabled by the user (never disabled, nor asked about, again).
CONF_AUTO_DISABLED: Final = "auto_disabled"
CONF_AUTO_HANDLED: Final = "auto_handled"

# The alerts on the parents' phones (alerts.py), in one key of the options:
# the phones (device ids), which alerts, how many minutes before play ends the
# first one comes, and what its button gives.
CONF_ALERTS: Final = "alerts"
CONF_PHONES: Final = "phones"
CONF_WHEN: Final = "when"
CONF_BEFORE: Final = "before"
CONF_MINUTES: Final = "minutes"
ALERT_TIME_LEFT: Final = "time_left"
ALERT_TIME_UP: Final = "time_up"
ALERT_BEDTIME: Final = "bedtime"
ALERT_CONSOLE_LOST: Final = "console_lost"  # a console linked to this one is out of reach (group.py)
ALERTS: Final = (ALERT_TIME_LEFT, ALERT_TIME_UP, ALERT_BEDTIME, ALERT_CONSOLE_LOST)

CONSOLE_ID_RE: Final = re.compile(r"^[0-9a-f]{8}$")

DAYS: Final = ("sun", "mon", "tue", "wed", "thu", "fri", "sat")
# 1440 minutes means "no limit" on every topic and order.
NO_LIMIT: Final = 1440

# The restriction level's options. PlayGuard's level "none" is shown as
# "unrestricted", as in its own discovery (where Home Assistant would read
# "None" as unknown); the order still sends "none", which every PlayGuard
# version accepts.
RESTRICTION_OPTIONS: Final = ("unrestricted", "young_child", "child", "teen", "custom")
RESTRICTION_RENAMED: Final = (("none", "unrestricted"),)
# The events PlayGuard sends (sync_engine.c's event_type(), the ones its
# discovery declares).
EVENT_TYPES: Final = (
    "command_applied",
    "command_rejected",
    "command_waiting",
    # What the console does on its own (PlayGuard's sync_watch, from its agent).
    "play_started",
    "play_stopped",
    "time_warning",
    "play_blocked",
    # A child asked for more time from PlayGuard's child view (`time_request.py`).
    "time_requested",
    # Derived here, from the state: the day's extended time went up.
    "time_added",
)

# What Pulka says on `pulka/event` (not retained), through the agent:
# the ones this integration reads. Any other type (a newer Pulka) is skipped.
SHELF_EVENT_TYPES: Final = ("download_finished", "download_failed", "queue_empty")
# The orders for its downloads, below its module (`<order>/set`).
SHELF_PAUSE: Final = "pause_downloads"
SHELF_RESUME: Final = "resume_downloads"

# How long an order's action waits for the console's answer while it is on
# the broker: refused, the action fails, saying why; no answer by then (or
# waiting for PlayGuard), the order stays on the broker and the action returns.
ORDER_TIMEOUT: Final = 10.0
# The pace of orders (an automation that loops would flood the broker and the
# console): the same value again within ORDER_DUPLICATE_WINDOW seconds is dropped
# (not for a one-shot order, which adds up), and a key takes at most ORDER_BURST
# orders per ORDER_WINDOW seconds, the next ones being refused.
ORDER_DUPLICATE_WINDOW: Final = 1.0
ORDER_WINDOW: Final = 10.0
ORDER_BURST: Final = 5
# The orders that carry the time they were sent at (an envelope, `schema` 1):
# a one-shot order retained on the broker while the console was away must not
# be carried out days later, so the agent drops one older than its delay
# (`order_ttl_min`, 30 min by default) as "expired". The settings (limits,
# bedtime, switches), the profile and unlocking stay plain: they are
# retained for as long as they stand. A lock is one-shot, but only LOCK.
ONE_SHOT_ORDERS: Final = frozenset(
    {
        "add_bonus_time",
        "add_bonus_time_15",
        "add_bonus_time_30",
        "add_bonus_time_60",
        "group_add_bonus_time",
        "group_add_bonus_time_15",
        "group_add_bonus_time_30",
        "group_add_bonus_time_60",
        "stop_today",
        "time_request_answer",
        "sync_now",
        "export_report",
    }
)
# The orders that set the days' limits.
LIMIT_ORDERS: Final = (*(f"limit_{day}" for day in DAYS), "limit_uniform", "limits_week")
ORDER_SCHEMA: Final = 1
# A retained one-shot order that no console collects is dropped by the broker
# after this long (MQTT 5 message expiry). A ceiling for a console whose clock
# cannot tell how old an order is; the agent's `order_ttl_min` still decides
# the rest, and a setting or an unlock never expires.
ORDER_EXPIRY_S: Final = 24 * 3600
# How long the household's card says what became of an order for the group confirmed (or not) on a console.
GROUP_OUTCOME_S: Final = 10 * 60
# Why the console refuses an order (sync_apply.c's sync_reason_name()), each
# with its translation (exceptions.reason_<reason>); any other is shown as is.
REFUSAL_REASONS: Final = (
    "unknown_entity",
    "invalid",
    "out_of_range",
    "policy_off",
    "timer_writes_disabled",
    "read_only",
    "not_confirmed",
    "gated",
    "unlock_failed",
    "not_custom",
    "no_such_profile",
    "no_limit_today",
    "console_locked",
    "unsupported",
    "bedtime_off",
    "alarm_needed",
    "pctl_error",
    "busy",
    "expired",
    "clock_unknown",
    "clock_behind",
    "no_group",
    "no_common_limit",
    "requests_off",
    "no_request",
)

# The child's request for more time (boreale-link, "Time requests"): the retained document
# `<prefix>/<id>/playguard/time_request` (schema 1), the event `time_requested` whose payload is
# "<id>:<minutes>", and the parent's answer, `time_request_answer/set`: "<id>:<minutes>", 0 to decline.
TOPIC_TIME_REQUEST: Final = "time_request"
ORDER_TIME_REQUEST: Final = "time_request_answer"
EVENT_TIME_REQUESTED: Final = "time_requested"
REQUEST_PENDING: Final = "pending"
REQUEST_STATUSES: Final = (REQUEST_PENDING, "granted", "declined", "expired")
REQUEST_ID_RE: Final = re.compile(r"^[0-9A-Za-z]{1,32}$")

# Each of the console's events, also on Home Assistant's event bus (with the
# console's device), for the logbook.
EVENT_PLAYGUARD: Final = "playguard_event"
# The same for what Pulka does, with the causes of a failed download it names
# and the logbook puts in words (the others are told as Pulka wrote them).
EVENT_PULKA: Final = "pulka_event"
SHELF_CAUSES: Final = (
    "network",
    "server",
    "auth",
    "gone",
    "certificate",
    "no_space",
    "corrupt",
    "server_gone",
    "unsigned",
)

# What the console is doing (the state's activity_today.now, PlayGuard 1.5),
# and "offline" while it is off the broker (asleep, off, out of reach).
# What a sensor shows in place of `unknown` when the state says why it has no
# value (reasons.py).
NOT_APPLICABLE: Final = "not_applicable"
NOT_ACTIVATED: Final = "not_activated"
# The play timer reads as off while parental controls are unlocked for a while: its limits are still set.
PAUSED_UNLOCKED: Final = "paused_unlocked"
EMPTY_OPTIONS: Final = (NOT_APPLICABLE, NOT_ACTIVATED, PAUSED_UNLOCKED)
# A check that ran and could not read what it measures (the clocks): its own state.
FAILED: Final = "failed"
CLOCK_OPTIONS: Final = (NOT_ACTIVATED, FAILED)

ACTIVITY_OPTIONS: Final = ("game", "homebrew", "playguard", "home", "suspended", "offline")

# The name of the app in front when it is Boréale's own applet (the console's
# state gives it no name: it has no title id).
APPLET_NAME: Final = "Boréale"

# Write classes of the entity table (source/sync/sync_entities.c).
WRITE_NONE: Final = "none"
WRITE_FREE: Final = "free"  # an order, refused only in read-only mode or under the "off" policy
WRITE_TIMER: Final = "timer"  # also needs "Orders may change the play timer" on the console

# What an entity shows (PlayGuard's sync.conf publish_* switches, the state's
# link.publishes): the parental controls always, the rest while published.
PUBLISH_CONTROLS: Final = "controls"
PUBLISH_ACTIVITY: Final = "activity"
PUBLISH_GAMES: Final = "games"
PUBLISH_ICONS: Final = "icons"
PUBLISH_CONSOLE: Final = "console"
PUBLISH_NETWORK: Final = "network"
PUBLISH_HARDWARE: Final = "hardware"
PUBLISH_SERIAL: Final = "serial"
# Not a publish option: kept beside those a console turned off, on a Switch 2,
# where what only Atmosphère gives has nothing to show.
SWITCH2: Final = "switch2"

# The device is the console as Nintendo names it (PlayGuard's discovery):
# hardware.model -> (model, model number).
MANUFACTURER: Final = "Nintendo"
MODEL: Final = "Nintendo Switch"
MODEL_NAMES: Final = {
    "erista": ("Nintendo Switch", "HAC-001"),
    "mariko": ("Nintendo Switch", "HAC-001(-01)"),
    "lite": ("Nintendo Switch Lite", "HDH-001"),
    "oled": ("Nintendo Switch \u2013 OLED Model", "HEG-001"),
    SWITCH2: ("Nintendo Switch 2", "BEE-001"),
}

# A Switch 2's kaiHEN, by versions.kaihen_fork, as PlayGuard names it beside
# the release; an unknown one is not named. "ouncebrew" is the original.
KAIHEN_FORK_NAMES: Final = {"sean": "Sean", "okaihen": "okaihen", "ouncebrew": "ouncebrew"}

# States that may still say the console's own discovery is on after it was
# asked off (one published before the order was handled): more mean the
# same entities twice, and a repair issue.
NATIVE_STATES_MAX: Final = 2

# Finished days are imported as long-term statistics a moment after the last
# one arrives (the broker hands the retained ones over in a burst).
STATISTICS_DELAY: Final = 5.0

# Entities an earlier version had, removed by the migration to 1.3 (the
# lock Parental controls does all three): (platform, key).
RETIRED: Final = (("binary_sensor", "temp_unlocked"), ("switch", "unlocked"), ("button", "lock_now"))

# Where the integration tells the console which version runs (retained, at
# every set-up; cleared when the entry is removed): PlayGuard warns of a
# newer release of the integration.
# In an entity's registry options (under DOMAIN): it was hidden by the integration, not by the user
# (Pulka's entities while it is closed, the common time's while the console has no group).
HIDDEN_HERE: Final = "hidden_while_closed"
TOPIC_INTEGRATION: Final = "integration"
# The play time a group of linked consoles shares, as this console's agent works it out (retained, PlayGuard's
# module: `<prefix>/<id>/playguard/common`, schema 1).
TOPIC_COMMON: Final = "common"
# The console's card for the consoles it may be linked to (`<prefix>/<id>/playguard/group`, schema 1).
TOPIC_GROUP: Final = "group"
# Which accounts of the linked consoles are the same person (`<prefix>/<id>/playguard/people`, schema 1).
TOPIC_PEOPLE: Final = "people"


def tree_prefix(prefix: str) -> str:
    """Where a console on tree 1 under `prefix` publishes once on tree 2: the
    old default moves to Boréale's, a prefix of one's own stays."""
    return BOREALE_PREFIX if prefix == DEFAULT_PREFIX else prefix


def tree_topic(prefix: str, console_id: str, tree: int, sub: str) -> str:
    """A console's topic: `sub` ("state", "icon/+", "limit_mon/set") on its tree."""
    if tree >= 2 and sub.split("/", 1)[0] not in DEVICE_TOPICS:
        return f"{prefix}/{console_id}/{MODULE}/{sub}"
    return f"{prefix}/{console_id}/{sub}"


# A Lantern bridge (lantern-bridge) is the other kind of entry: it publishes its
# state on the broker under `<prefix>/<bridge id>`, and is told apart by its own id.
CONF_KIND: Final = "kind"
KIND_BRIDGE: Final = "bridge"
CONF_BRIDGE_ID: Final = "bridge_id"
CONF_BRIDGE_PREFIX: Final = "bridge_prefix"
# In the options, only when somebody sets it: {CONF_URL, CONF_TOKEN} of the bridge's own API, for its maintenance.
CONF_BRIDGE_API: Final = "api"
DEFAULT_BRIDGE_PREFIX: Final = "lantern-bridge"
