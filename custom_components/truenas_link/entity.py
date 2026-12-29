"""TrueNAS HA shared entity model."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
from logging import getLogger
from time import monotonic
from typing import Any

from homeassistant.const import ATTR_ATTRIBUTION, CONF_HOST, CONF_NAME
from homeassistant.core import ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.service import remove_entity_service_fields
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .api import TrueNASConnectionError, TrueNASRequestError
from .const import (
    ATTRIBUTION,
    DOMAIN,
    JOB_ACTIVE_STATES,
)
from .coordinator import TrueNASConfigEntry, TrueNASCoordinator
from .helper import format_attribute, round_size

_LOGGER = getLogger(__name__)

# Seconds an action waits for its job, and between two looks at it. TrueNAS gives up on
# a service after 120 seconds by default, so this has to be above that.
JOB_TIMEOUT = 150
JOB_LOOK_INTERVAL = 1

# Attributes that change with every write to a pool, and on the entities of all its
# datasets at once. Home Assistant stores an entity again whenever an attribute changes,
# so these are rounded. The free space sensor of the pool has the exact value.
ROUNDED_ATTRIBUTES = ("available", "total")


# ---------------------------
#   system_device_info
# ---------------------------
def system_device_info(coordinator: TrueNASCoordinator) -> DeviceInfo:
    """Return the device info of the TrueNAS "System" device.

    The System device is the parent of every other TrueNAS device. It is
    registered from async_setup_entry, before the platforms, so its device
    id exists when child devices link to it, and by the System entities.
    Both use this function, so they always describe the same device.

    TrueNAS gives null for a product or manufacturer that the hardware does not tell.
    The device then has none, and not one called "None".
    """
    inst = coordinator.config_entry.options[CONF_NAME]
    system_info = coordinator.data["system_info"]
    device_key = (DOMAIN, f"{inst}_{system_info['hostname']}")
    return DeviceInfo(
        connections={device_key},
        identifiers={device_key},
        name="System",
        model=system_info["system_product"],
        manufacturer=system_info["system_manufacturer"],
        sw_version=f"{system_info['version']}",
        configuration_url=f"https://{coordinator.config_entry.data[CONF_HOST]}",
    )


# ---------------------------
#   build_entity_id
# ---------------------------
def build_entity_id(domain: str, inst: str, group: Any, name: Any) -> str:
    """Return "<domain>.<inst>_<group>_<name>" as a valid entity id.

    This is the id scheme the integration has always used, so existing
    entities keep their registry ids. Empty parts are skipped: the system
    update entity has an empty name and used to produce the invalid
    "update.truenas_system_" (Home Assistant registered it as
    "update.truenas_system"). Every part is slugified, which also keeps
    instance names with spaces or other characters valid.
    """
    parts = [slugify(str(part).lower()) for part in (inst, group, name)]
    return f"{domain}.{'_'.join(part for part in parts if part)}"


# ---------------------------
#   invalid_state_error
# ---------------------------
def invalid_state_error(name: Any, state: Any, action: str) -> ServiceValidationError:
    """Return the error for an action that does not apply to the current state."""
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="invalid_state",
        translation_placeholders={
            "name": str(name),
            "state": str(state),
            "action": action,
        },
    )


# ---------------------------
#   invalid_response_error
# ---------------------------
def invalid_response_error(name: Any) -> HomeAssistantError:
    """Return the error for an answer an action cannot use."""
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key="action_invalid_response",
        translation_placeholders={"name": str(name)},
    )


# ---------------------------
#   action_rejected_error
# ---------------------------
def action_rejected_error(method: str, reason: Any) -> HomeAssistantError:
    """Return the error for a method that TrueNAS refused, with its reason."""
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key="action_rejected",
        translation_placeholders={"method": method, "reason": str(reason)},
    )


# ---------------------------
#   action_failed_error
# ---------------------------
def action_failed_error(method: str) -> HomeAssistantError:
    """Return the error for a method that did not work, without a reason."""
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key="action_failed",
        translation_placeholders={"method": method},
    )


# ---------------------------
#   entity_service_handler
# ---------------------------
def entity_service_handler(method: str, target: str) -> Callable[..., Awaitable[None]]:
    """Return the handler of an entity service that runs the entity's `method`.

    Actions are registered once for the whole integration, whatever its entries'
    access levels, so this is what stops one from reaching an entity with read-only
    access. The API key of that entity may well be allowed to do it.

    Home Assistant lets an action target any entity of the integration in its domain,
    and methods share names: without the check of the class, cloudsync_abort on the
    uptime sensor would run its stop method, which shuts TrueNAS down.
    """

    async def handler(entity: TrueNASEntity, call: ServiceCall) -> None:
        """Run the method unless the entry is read-only or the action is not for it."""
        if entity.coordinator.read_only:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="read_only_action",
                translation_placeholders={"entity": entity.entity_id},
            )

        if entity.entity_description.func != target:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="wrong_action_target",
                translation_placeholders={
                    "action": call.service,
                    "entity": entity.entity_id,
                },
            )

        await getattr(entity, method)(**remove_entity_service_fields(call))

    return handler


# ---------------------------
#   async_add_entities
# ---------------------------
async def async_add_entities(
    config_entry: TrueNASConfigEntry,
    add_entities: AddConfigEntryEntitiesCallback,
    dispatcher: Mapping[str, Callable[..., Entity]],
    descriptions: Sequence[Any],
) -> None:
    """Add the platform's entities, now and whenever TrueNAS has new items."""
    coordinator = config_entry.runtime_data
    known: set[tuple[str, Any]] = set()

    @callback
    def async_new_entities() -> list[Entity]:
        """Return an entity for each item not seen before."""
        new: list[Entity] = []
        for description in descriptions:
            data = coordinator.data[description.data_path]
            factory = dispatcher[description.func]
            if not description.data_reference:
                # A value of None is an entity with an unknown state. Without the
                # key, such as when alerts could not be read yet, there is none.
                if (
                    description.data_attribute in data
                    and (description.key, None) not in known
                ):
                    known.add((description.key, None))
                    new.append(factory(coordinator, description))

                continue

            # An item that was removed gets an entity again if it comes back
            known.difference_update(
                {
                    item
                    for item in known
                    if item[0] == description.key
                    and item[1] is not None
                    and item[1] not in data
                }
            )
            for uid in data:
                if (description.key, uid) not in known:
                    known.add((description.key, uid))
                    new.append(factory(coordinator, description, uid))

        return new

    @callback
    def async_add_new_entities() -> None:
        """Add what appeared on TrueNAS since the last update."""
        if (
            coordinator.last_update_success
            and not coordinator.reload_scheduled
            and (new := async_new_entities())
        ):
            add_entities(new)

    add_entities(async_new_entities())
    config_entry.async_on_unload(coordinator.async_add_listener(async_add_new_entities))


# ---------------------------
#   TrueNASEntity
# ---------------------------
class TrueNASEntity(CoordinatorEntity[TrueNASCoordinator], Entity):
    """Define entity."""

    _attr_has_entity_name = True
    # The domain of the platform, set by each platform's base class
    _platform_domain: str
    # One of the platforms' descriptions, which add the same fields to their own base
    # classes, so a common type would not fit what Home Assistant declares
    entity_description: Any

    async def _async_call(
        self,
        method: str,
        params: Any = {},
        *,
        false_is_failure: bool = False,
        may_disconnect: bool = False,
    ) -> Any:
        """Return the result of an action's call to TrueNAS.

        Raise a translated HomeAssistantError if TrueNAS cannot be reached or
        refuses. false_is_failure is for methods that report a failure by
        returning false. may_disconnect is for methods that stop TrueNAS, which
        can drop the connection before answering: once the request has gone
        out, that counts as success.
        """
        try:
            result = await self.coordinator.api.call(method, params)
        except TrueNASConnectionError as err:
            if may_disconnect and err.request_sent:
                _LOGGER.debug("Connection closed while running %s (%s)", method, err)
                return None

            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="action_unreachable",
                translation_placeholders={"method": method},
            ) from err
        except TrueNASRequestError as err:
            raise action_rejected_error(method, err) from err

        if false_is_failure and result is False:
            raise action_failed_error(method)

        return result

    async def _async_call_job(
        self, method: str, params: Any, *, until_started: bool = False
    ) -> None:
        """Run an action's job on TrueNAS, and raise unless it reports success.

        Other actions return when their job has started. This is for one that an
        automation can count on: it returns when the job is over. until_started is
        for a job that lasts as long as the work it starts, such as a scrub: it
        returns when the job reports progress, and raises if it ends without any.
        """
        job_id = await self._async_call(method, params)
        look = [
            [["id", "=", job_id], ["method", "=", method]],
            {"select": ["state", "result", "error", "progress"]},
        ]
        deadline = monotonic() + JOB_TIMEOUT
        while True:
            jobs = await self._async_call("core.get_jobs", look)
            # No job at all: TrueNAS has started again since
            job = jobs[0] if jobs else {}
            started = bool((job.get("progress") or {}).get("description"))
            if until_started and started and job.get("state") == "RUNNING":
                return

            if job.get("state") not in JOB_ACTIVE_STATES or monotonic() > deadline:
                break

            await asyncio.sleep(JOB_LOOK_INTERVAL)

        if job.get("error"):
            raise action_rejected_error(method, job["error"])

        if job.get("state") != "SUCCESS" or job.get("result") is False:
            raise action_failed_error(method)

        if until_started and not started:
            raise action_failed_error(method)

    def __init__(
        self,
        coordinator: TrueNASCoordinator,
        entity_description: Any,
        uid: Any = None,
    ) -> None:
        """Initialize entity."""
        super().__init__(coordinator)
        self.entity_description = entity_description
        self._inst = coordinator.config_entry.options[CONF_NAME]
        self._uid = uid
        if self._uid:
            self._data: dict[str, Any] = coordinator.data[
                self.entity_description.data_path
            ][self._uid]
        else:
            self._data = coordinator.data[self.entity_description.data_path]

        # From the English names in the descriptions, never the translated name
        # that the entity shows: entity ids must not depend on the language
        self.entity_id = build_entity_id(
            self._platform_domain,
            self._inst,
            self.entity_description.ha_group,
            self._english_name(),
        )
        self._update_name()

    @callback
    def _handle_coordinator_update(self) -> None:
        section = self.coordinator.data[self.entity_description.data_path]
        if not self._uid:
            self._data = section
        elif self._uid in section:
            self._data = section[self._uid]
            self._update_name()

        # Otherwise the item is gone: keep its last values for the entity's name,
        # until its removal. available says that they are out of date.
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        """Return false while the item is gone from TrueNAS, or its data is too old."""
        path = self.entity_description.data_path
        if not super().available or self.coordinator.is_outdated(
            path, self._uid, self.entity_description.data_attribute
        ):
            return False

        if not self._uid:
            return True

        return self._uid in self.coordinator.data[
            path
        ] and not self.coordinator.is_missing(path, self._uid)

    def _english_name(self) -> str:
        """Return the name that entity ids are built from."""
        suffix = self.entity_description.name
        if not self._uid:
            return f"{suffix}"

        item = self._data[self.entity_description.data_name]
        return f"{item} {suffix}" if suffix else f"{item}"

    def _update_name(self) -> None:
        """Set the name of an item's entity, which holds the item's own name.

        Those with a name of their own in the description get it translated, with
        the item as a placeholder. A pool or interface cannot be renamed, so that
        is set once. Other items are named as they are on TrueNAS, which can change.
        """
        if not self._uid:
            return

        item = str(self._data[self.entity_description.data_name])
        if not self.entity_description.name:
            self._attr_name = item
        elif not hasattr(self, "_attr_translation_placeholders"):
            self._attr_translation_placeholders = {"name": item}

    @property
    def unique_id(self) -> str:
        """Return a unique id for this entity."""
        if self._uid:
            return f"{self._inst.lower()}-{self.entity_description.key}-{slugify(str(self._data[self.entity_description.data_reference]).lower())}"
        else:
            return f"{self._inst.lower()}-{self.entity_description.key}"

    @property
    def device_info(self) -> DeviceInfo:
        """Return a description for device registry."""
        if self.entity_description.ha_group == "System":
            return system_device_info(self.coordinator)

        system_info = self.coordinator.data["system_info"]
        info = DeviceInfo(
            connections={(DOMAIN, f"{self._inst}_{self.entity_description.ha_group}")},
            name=self.entity_description.ha_group,
            model=system_info["system_product"],
            manufacturer=system_info["system_manufacturer"],
        )
        # Registered in async_setup_entry before any platform is set up
        if self.coordinator.system_device_id:
            info.via_device_id = self.coordinator.system_device_id

        return info

    @property
    def extra_state_attributes(self) -> Mapping[str, Any]:
        """Return the state attributes."""
        attributes: dict[str, Any] = {ATTR_ATTRIBUTION: ATTRIBUTION}
        for variable in self.entity_description.data_attributes_list:
            if variable in self._data:
                value = self._data[variable]
                if variable in ROUNDED_ATTRIBUTES and value is not None:
                    value = round_size(value)

                attributes[format_attribute(variable)] = value

        return attributes
