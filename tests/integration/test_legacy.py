"""One-time move from the old name (notification_subscription). Remove with legacy.py."""

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.n10n_hub.const import DOMAIN, STORAGE_VERSION
from custom_components.n10n_hub.manager import get_manager
from custom_components.n10n_hub.profiles import seed_profiles

OLD = "notification_subscription"


async def test_takes_over_the_old_integration(hass, hass_storage, tmp_path, caplog):
    hass.config.config_dir = str(tmp_path)
    (tmp_path / "automations.yaml").write_text("- action: notification_subscription.send\n  data: {}\n")
    hass_storage[OLD] = {"version": STORAGE_VERSION, "minor_version": 1, "key": OLD, "data": {
        "profiles": seed_profiles(),
        "categories": {"door": {"id": "door", "name": "Door", "icon": "mdi:door", "overrides": {}}},
    }}
    hass_storage[f"{OLD}.history"] = {"version": 1, "key": f"{OLD}.history", "data": {"items": [{"id": "x", "message": "old"}]}}
    old = MockConfigEntry(domain=OLD, data={})
    old.add_to_hass(hass)
    dev_reg, ent_reg = dr.async_get(hass), er.async_get(hass)
    device = dev_reg.async_get_or_create(config_entry_id=old.entry_id, identifiers={(OLD, "category:door")}, name="Category Door")
    ent_reg.async_get_or_create("event", OLD, "category_door_event", config_entry=old, device_id=device.id,
                                suggested_object_id="category_door_notification")
    ent_reg.async_update_entity("event.category_door_notification", name="Front door")

    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert get_manager(hass).store.categories["door"]["name"] == "Door"
    assert get_manager(hass).store.history[0]["message"] == "old"
    assert not hass.config_entries.async_entries(OLD)
    moved = ent_reg.async_get("event.category_door_notification")
    assert moved.platform == DOMAIN and moved.config_entry_id == entry.entry_id and moved.name == "Front door"
    assert dev_reg.async_get(device.id).identifiers == {(DOMAIN, "category:door")}
    assert hass.states.get("event.category_door_notification")
    categories = next(s.subentry_id for s in entry.subentries.values() if s.unique_id == "categories")
    moved_device = dev_reg.async_get(device.id)
    assert moved_device.config_entry_id == entry.entry_id and moved_device.config_subentry_id == categories
    assert "automations.yaml:1: - action: notification_subscription.send" in caplog.text  # listed for the user


async def test_nothing_to_take_over(hass, caplog):
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert "Still using" not in caplog.text
