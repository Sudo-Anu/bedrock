from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.config import Settings
from app.modules.base import IntelligenceModule
from app.modules.domain import DMARCModule, DNSModule, MXModule, SPFModule
from app.modules.email import build_email_modules
from app.modules.image import ImageMetadataModule, PerceptualHashModule
from app.modules.phone import NumberMetadataModule
from app.modules.username import IdentityDiscoveryModule, PublicProfileSearchModule

INPUT_TYPES = (
    "email",
    "domain",
    "username",
    "nickname",
    "name",
    "identity",
    "phone",
    "image",
)


@dataclass
class ModuleRegistration:
    module: IntelligenceModule
    enabled: bool = True
    configured: bool = True


class ModuleRegistry:
    def __init__(self) -> None:
        self._modules: dict[str, ModuleRegistration] = {}

    def register(
        self,
        module: IntelligenceModule,
        enabled: bool = True,
        configured: bool | None = None,
    ) -> None:
        if module.name in self._modules:
            raise ValueError(f"Module '{module.name}' is already registered")
        self._modules[module.name] = ModuleRegistration(
            module=module,
            enabled=enabled,
            configured=enabled if configured is None else configured,
        )

    def get(self, name: str) -> IntelligenceModule | None:
        reg = self._modules.get(name)
        if reg and reg.enabled:
            return reg.module
        return None

    def names(self) -> list[str]:
        return [name for name, reg in self._modules.items() if reg.enabled]

    def for_input_type(self, input_type: str) -> list[IntelligenceModule]:
        return [
            reg.module
            for reg in self._modules.values()
            if reg.enabled and input_type in reg.module.supported_input_types
        ]

    def list_metadata(self) -> list[dict[str, Any]]:
        result = []
        for name, reg in self._modules.items():
            mod = reg.module
            if not reg.enabled:
                health = "disabled"
            elif not reg.configured:
                health = "unconfigured"
            else:
                health = "operational"
            result.append(
                {
                    "name": name,
                    "description": mod.description,
                    "category": mod.category,
                    "supported_input_types": sorted(mod.supported_input_types),
                    "cost": getattr(mod, "cost", "low"),
                    "enabled": reg.enabled,
                    "configured": reg.configured,
                    "health": health,
                    "demo": bool(getattr(mod, "demo", False)),
                }
            )
        return result


def build_default_registry(settings: Settings | None = None) -> ModuleRegistry:
    app_settings = settings or Settings.from_env()
    registry = ModuleRegistry()
    for module in build_email_modules():
        is_enabled = getattr(module, "is_enabled", None)
        is_configured = getattr(module, "is_configured", None)
        registry.register(
            module,
            enabled=is_enabled(app_settings) if callable(is_enabled) else app_settings.email_module_enabled,
            configured=is_configured(app_settings) if callable(is_configured) else True,
        )
    identity_module = IdentityDiscoveryModule()
    registry.register(
        identity_module,
        enabled=identity_module.is_enabled(app_settings),
        configured=identity_module.is_configured(app_settings),
    )
    for module in (
        DNSModule(),
        MXModule(),
        SPFModule(),
        DMARCModule(),
        PublicProfileSearchModule(),
        NumberMetadataModule(),
        ImageMetadataModule(),
        PerceptualHashModule(),
    ):
        registry.register(module)
    return registry
