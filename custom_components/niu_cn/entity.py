"""Base entity for the NIU domestic integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


class NiuEntity(CoordinatorEntity):
    """Common device and naming behaviour for NIU entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator) -> None:
        CoordinatorEntity.__init__(self, coordinator)
        sn = coordinator.sn or ""
        suffix = sn[-4:] if sn else "未知"
        name = coordinator.scooter_name or f"小牛电动车 {suffix}"
        model = getattr(coordinator, "sku_name", None) or "国内服电动车"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, sn)} if sn else set(),
            name=name,
            manufacturer="NIU",
            model=model,
            configuration_url="https://account.niu.com",
        )
