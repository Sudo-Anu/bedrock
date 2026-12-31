from __future__ import annotations

import re

from app.modules.base import ModuleInput
from app.modules.demo import DemoModule, evidence


class NumberMetadataModule(DemoModule):
    name = "number_metadata"
    supported_input_types = {"phone"}
    category = "phone"
    description = "Phone numbering-plan metadata (demo output)."
    cost = "low"

    async def _collect(self, request: ModuleInput):
        digits = re.sub(r"\D", "", request.value)
        normalized = f"+{digits}" if request.value.strip().startswith("+") else f"+1{digits}"[-16:]
        items = [
            evidence(
                value=normalized,
                evidence_type="phone_number",
                source="number_metadata",
                source_url=None,
                confidence=0.9,
                verification_status="verified",
                metadata={
                    "country": "United States" if normalized.startswith("+1") else "Unknown",
                    "region": "Demo region",
                    "number_type": "mobile or fixed-line (demo)",
                    "note": "Numbering-plan metadata only — not subscriber or live location data.",
                },
            )
        ]
        return items, "Demo numbering-plan metadata parsed."
