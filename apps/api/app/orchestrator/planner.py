from __future__ import annotations

from app.modules.base import IntelligenceModule
from app.modules.registry import ModuleRegistry


class Planner:
    """Selects only the modules relevant to an input type and execution mode."""

    def plan(
        self,
        registry: ModuleRegistry,
        input_type: str,
        mode: str = "standard",
        requested_modules: list[str] | None = None,
    ) -> list[IntelligenceModule]:
        candidates = registry.for_input_type(input_type)
        if not candidates:
            raise ValueError(f"No modules registered for input type '{input_type}'.")

        requested = [m for m in (requested_modules or []) if m]
        if requested:
            by_name = {m.name: m for m in candidates}
            unknown = [m for m in requested if m not in by_name]
            if unknown:
                raise ValueError(
                    f"Module(s) not available for '{input_type}': {', '.join(unknown)}"
                )
            return [by_name[name] for name in requested]

        # The unified identity engine supersedes the legacy demo username module
        # for automatic username/nickname/name planning. Explicit requests and
        # the email follow-up compatibility path can still select the demo.
        if any(m.name == "identity_discovery" for m in candidates):
            candidates = [
                m for m in candidates if m.name != "public_profile_search"
            ]

        if mode == "quick":
            quick = [m for m in candidates if getattr(m, "cost", "low") == "low"]
            return quick or candidates
        # standard / refresh / custom without selection
        return candidates
