from __future__ import annotations

from app.modules.base import ModuleInput
from app.modules.demo import DemoModule, evidence
from app.modules.username.module import IdentityDiscoveryModule


class PublicProfileSearchModule(DemoModule):
    name = "public_profile_search"
    supported_input_types = {"username"}
    category = "username"
    description = "Selected public profile search (demo output)."
    cost = "medium"

    async def _collect(self, request: ModuleInput):
        username = request.value.strip()
        derived = bool(request.options.get("derived_from_email"))
        origin = (
            {"derived_from_email": True, "origin": "email_username_association"}
            if derived
            else {}
        )
        items = [
            evidence(
                value=f"https://github.com/{username}",
                evidence_type="public_profile",
                source="public_profile_search",
                source_url=f"https://github.com/{username}",
                confidence=0.4 if derived else 0.7,
                verification_status="inferred" if derived else "single_source",
                metadata={
                    "platform": "GitHub",
                    "match": "exact",
                    "display_name": username,
                    **origin,
                },
            ),
            evidence(
                value=f"https://example.com/people/{username}",
                evidence_type="public_profile",
                source="public_profile_search",
                source_url=f"https://example.com/people/{username}",
                confidence=0.2 if derived else 0.35,
                verification_status="inferred" if derived else "unverified",
                metadata={
                    "platform": "Example",
                    "match": "possible",
                    "note": "Demo possible match.",
                    **origin,
                },
            ),
        ]
        return items, "Demo public profile candidates returned."


__all__ = ["IdentityDiscoveryModule", "PublicProfileSearchModule"]
