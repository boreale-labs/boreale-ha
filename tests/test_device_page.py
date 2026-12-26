"""The console's device page: what a new console gets, and that an upgrade changes nothing of it."""

from __future__ import annotations

from homeassistant.components.repairs import repairs_flow_manager
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.setup import async_setup_component

from custom_components.boreale.const import DOMAIN
from custom_components.boreale.entities import BY_KEY, ENTITIES

from .conftest import CONSOLE_ID, fixture, publish

LEA, TOM = "00112233445566778899AABBCCDDEEFF", "FFEEDDCCBBAA99887766554433221100"
ISSUE = f"account_ids_{CONSOLE_ID}"
RARE = [d for d in ENTITIES if d.rare]
MOVED = [d for d in ENTITIES if d.section]


def _reg(hass: HomeAssistant, key: str, platform: str | None = None) -> er.RegistryEntry:
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(platform or BY_KEY[key].platform, DOMAIN, f"{CONSOLE_ID}_{key}")
    entry = registry.async_get(entity_id) if entity_id else None
    assert entry is not None, key
    return entry


async def test_a_new_console(hass: HomeAssistant, setup_defaults) -> None:
    assert RARE and MOVED
    for d in RARE:
        assert _reg(hass, d.key).disabled_by is er.RegistryEntryDisabler.INTEGRATION, d.key
    # What a parent comes for is on, and outside the quieter sections.
    for key in ("screen_time_remaining", "used_screen_time_log", "now_playing", "play_ends", "add_bonus_time_15"):
        assert _reg(hass, key).disabled_by is None and _reg(hass, key).entity_category is None, key
    for _start in range(2):  # and after a restart
        for d in MOVED:
            assert _reg(hass, d.key).entity_category == EntityCategory(d.section), d.key
        await hass.config_entries.async_reload(setup_defaults.entry_id)
        await hass.async_block_till_done()


async def test_an_upgrade_changes_nothing(hass: HomeAssistant, mqtt_mock, entry, state: dict) -> None:
    """A console registered before: every entity stays on, in its section, under its id."""
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    before = {}
    for d in (*RARE, *MOVED, BY_KEY["screen_time_remaining"], BY_KEY["max_screentime_today"]):
        reg = registry.async_get_or_create(
            str(d.platform),
            DOMAIN,
            f"{CONSOLE_ID}_{d.key}",
            suggested_object_id=f"salon_old_{d.key}",
            config_entry=entry,
            entity_category=EntityCategory(d.category) if d.category else None,
        )
        before[d.key] = (reg.entity_id, None, reg.entity_category)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    publish(hass, "availability", "online", retain=True)
    publish(hass, "state", state, retain=True)
    await hass.async_block_till_done()
    after = {key: (reg.entity_id, reg.disabled_by, reg.entity_category) for key in before if (reg := _reg(hass, key))}
    assert after == before
    assert hass.states.get("sensor.salon_old_screen_time_remaining").name == "Salon Play time left"


async def _play(hass: HomeAssistant, names: dict[str, str] | None) -> None:
    activity = fixture("activity.json")
    activity["per_account"] = [{"uid": LEA, "min": 20}, {"uid": TOM, "min": 10}]
    publish(hass, "activity", activity)
    if names is not None:
        publish(hass, "names", {"schema": 1, "ts": 1, "games": {}, "accounts": names})
    await hass.async_block_till_done()


async def test_ids_have_the_accounts_names(hass: HomeAssistant, setup_defaults) -> None:
    """The play log first, the names just after: the ids wait for them."""
    await _play(hass, {LEA: "Léa", TOM: "Tom"})
    assert _reg(hass, f"account_{LEA}_today", "sensor").entity_id == "sensor.salon_lea_s_play_time_today"
    assert _reg(hass, f"account_{TOM}_week", "sensor").entity_id == "sensor.salon_tom_s_play_time_last_7_days"
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE) is None


async def test_repair_of_the_ids_with_a_code(hass: HomeAssistant, mqtt_mock, entry, state: dict) -> None:
    assert await async_setup_component(hass, "repairs", {})
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    for uid, kind, object_id in (
        (LEA, "today", "salon_00112233_s_play_time_today"),
        (LEA, "week", "salon_week_of_00112233"),  # edited by the user: only the code changes
        (TOM, "today", "salon_tom"),  # already readable
        (TOM, "week", "salon_ffeeddcc_s_play_time_this_week"),
    ):
        registry.async_get_or_create(
            "sensor", DOMAIN, f"{CONSOLE_ID}_account_{uid}_{kind}", suggested_object_id=object_id, config_entry=entry
        )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, ISSUE) is None  # no name yet
    publish(hass, "availability", "online", retain=True)
    publish(hass, "state", state, retain=True)
    await _play(hass, {LEA: "Léa", TOM: "★"})  # a name no id can hold: its code stays

    issue = issues.async_get_issue(DOMAIN, ISSUE)
    assert (
        issue
        and issue.is_fixable
        and issue.translation_placeholders
        == {
            "name": "Salon",
            "ids": "- `sensor.salon_00112233_s_play_time_today` → `sensor.salon_lea_s_play_time_today`\n"
            "- `sensor.salon_week_of_00112233` → `sensor.salon_week_of_lea`",
        }
    )
    assert issue.config_entry_id == entry.entry_id  # it goes with the console
    # Ignored, it stays so when the entry loads again, before the names arrive.
    ir.async_ignore_issue(hass, DOMAIN, ISSUE, True)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await _play(hass, {LEA: "Léa"})
    assert issues.async_get_issue(DOMAIN, ISSUE).dismissed_version

    # Nothing moved until the user says so.
    assert registry.async_get("sensor.salon_00112233_s_play_time_today")
    flows = repairs_flow_manager(hass)
    result = await flows.async_init(DOMAIN, context={"issue_id": ISSUE})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "confirm"
    result = await flows.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert hass.states.get("sensor.salon_lea_s_play_time_today").state == "20"
    assert registry.async_get("sensor.salon_week_of_lea") and registry.async_get("sensor.salon_tom")
    assert registry.async_get("sensor.salon_00112233_s_play_time_today") is None
