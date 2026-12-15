"""Read-only sensors with a separate device per inverter."""

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .profiles import PROFILES

PARALLEL_UPDATES = 0


async def async_setup_entry(hass, entry, async_add_entities):
    profile = PROFILES[entry.data["model"]]
    device = DeviceInfo(
        identifiers={(DOMAIN, entry.unique_id)},
        manufacturer=profile.manufacturer,
        model=profile.model,
        name=entry.title,
    )
    async_add_entities(InverterSensor(entry, device, spec) for spec in profile.sensors)


class InverterSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, entry, device, spec):
        super().__init__(entry.runtime_data)
        self._attr_device_info = device
        self._attr_unique_id = f"{entry.unique_id}_{spec.key}"
        self.entity_description = SensorEntityDescription(
            key=spec.key,
            translation_key=spec.key,
            native_unit_of_measurement=spec.unit,
            device_class=SensorDeviceClass(spec.device_class),
            state_class=SensorStateClass(spec.state_class),
        )

    @property
    def native_value(self):
        return self.coordinator.data[self.entity_description.key]
