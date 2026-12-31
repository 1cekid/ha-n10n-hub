"""One-time move from the integration's old name, Notification Subscription (notification_subscription).

Runs when n10n Hub is set up while the old integration's data or config entry is still there:
copies the stored data, moves devices and entities (so entity IDs, names and areas stay) and
removes the old config entry. What it cannot change itself (actions, events and blueprint paths
in automations and scripts) is listed in a notification. Remove this module in the next release.
"""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store

from .const import DOMAIN, STORAGE_HISTORY_KEY, STORAGE_HISTORY_VERSION, STORAGE_KEY, STORAGE_VERSION
from .devices import subentry_of
from .store import MigratingStore

_LOGGER = logging.getLogger(__name__)

OLD_DOMAIN = "notification_subscription"
# Folders that hold no configuration of the user's.
SKIP_DIRS = {".storage", "custom_components", "deps", "tts", "www", "backups", ".cloud", "node_modules"}


async def async_copy_legacy_storage(hass: HomeAssistant) -> bool:
    """Before the store loads: take over the old integration's data, unless n10n Hub has data already.

    The old files stay as they are (a backup). True if data was copied.
    """
    if await MigratingStore(hass, STORAGE_VERSION, STORAGE_KEY).async_load() is not None:
        return False
    old = await MigratingStore(hass, STORAGE_VERSION, OLD_DOMAIN).async_load()
    if old is None:
        return False
    await MigratingStore(hass, STORAGE_VERSION, STORAGE_KEY).async_save(old)
    history = await Store(hass, STORAGE_HISTORY_VERSION, f"{OLD_DOMAIN}.history").async_load()
    if history is not None:
        await Store(hass, STORAGE_HISTORY_VERSION, STORAGE_HISTORY_KEY).async_save(history)
    _LOGGER.warning("Copied the stored data of %s to %s", OLD_DOMAIN, DOMAIN)
    return True


async def async_move_legacy_entry(hass: HomeAssistant, entry: ConfigEntry, subentry_ids: dict[str, str]) -> bool:
    """Move the old config entry's devices and entities to this entry, then remove the old entry."""
    old_entries = hass.config_entries.async_entries(OLD_DOMAIN)
    if not old_entries:
        return False
    dev_reg, ent_reg = dr.async_get(hass), er.async_get(hass)
    for old in old_entries:
        if old.state is ConfigEntryState.LOADED:  # old folder still installed: unload it first
            await hass.config_entries.async_unload(old.entry_id)
        for device in dr.async_entries_for_config_entry(dev_reg, old.entry_id):
            ours = [ident for domain, ident in device.identifiers if domain == OLD_DOMAIN]
            if not ours:
                continue
            key = subentry_of(ours[0])
            target = subentry_ids[key] if key else None
            for entity in er.async_entries_for_device(ent_reg, device.id, include_disabled_entities=True):
                if entity.config_entry_id == old.entry_id:
                    ent_reg.async_update_entity_platform(
                        entity.entity_id, DOMAIN, new_config_entry_id=entry.entry_id, new_config_subentry_id=target
                    )
            dev_reg.async_update_device(
                device.id,
                new_config_entry_id=entry.entry_id,
                new_config_subentry_id=target,
                new_identifiers={(DOMAIN, ident) for ident in ours},
            )
        for entity in er.async_entries_for_config_entry(ent_reg, old.entry_id):  # entities without a device
            ent_reg.async_update_entity_platform(entity.entity_id, DOMAIN, new_config_entry_id=entry.entry_id)
        await hass.config_entries.async_remove(old.entry_id)
        _LOGGER.warning("Moved the devices and entities of %s to %s and removed its config entry", OLD_DOMAIN, DOMAIN)
    return True


def _find_usages(config_dir: Path) -> list[str]:
    """Lines in the YAML configuration that still use the old name."""
    found = []
    old_blueprints = config_dir / "blueprints" / "script" / OLD_DOMAIN
    for path in sorted(config_dir.rglob("*.yaml")):
        rel = path.relative_to(config_dir)
        if rel.parts[0] in SKIP_DIRS or path.is_relative_to(old_blueprints):
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        found += [f"{rel}:{no}: {line.strip()}" for no, line in enumerate(lines, 1) if OLD_DOMAIN in line]
    return found


async def async_report_usages(hass: HomeAssistant) -> None:
    """Notify about what has to be changed by hand."""
    usages = await hass.async_add_executor_job(_find_usages, Path(hass.config.path()))
    lines = [
        f"{OLD_DOMAIN} is now **{DOMAIN}** (n10n Hub). Stored data, devices and entities were taken over; "
        "entity IDs stay the same.",
        "",
        f"Change by hand: `{OLD_DOMAIN}.send` / `.clear` → `{DOMAIN}.send` / `.clear`, the event "
        f"`{OLD_DOMAIN}_proxy` → `{DOMAIN}_proxy`, blueprint paths `{OLD_DOMAIN}/…` → `{DOMAIN}/…`. "
        f"Afterwards the folder `blueprints/script/{OLD_DOMAIN}` can be deleted.",
        "",
    ]
    if usages:
        lines += ["Found in your configuration:", "", *[f"- `{u}`" for u in usages]]
    else:
        lines.append("Nothing found in your YAML files.")
    persistent_notification.async_create(hass, "\n".join(lines), title="n10n Hub: renamed", notification_id=f"{DOMAIN}_renamed")
    _LOGGER.warning("Still using %s: %s", OLD_DOMAIN, usages or "nothing found")
