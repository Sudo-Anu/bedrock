from __future__ import annotations

from app.modules.base import ModuleInput
from app.modules.demo import DemoModule, evidence


class ImageMetadataModule(DemoModule):
    name = "image_metadata"
    supported_input_types = {"image"}
    category = "image"
    description = "Safe image metadata inspection (demo output)."
    cost = "low"

    async def _collect(self, request: ModuleInput):
        name = request.value.strip()
        items = [
            evidence(
                value=name,
                evidence_type="image_file",
                source="image_metadata",
                source_url=None,
                confidence=0.95,
                verification_status="verified",
                metadata={
                    "format": "DEMO",
                    "dimensions": "1280x720",
                    "mode": "RGB",
                    "exif_warning": "Demo metadata may contain GPS or camera details; strip before sharing.",
                },
            )
        ]
        return items, "Demo image metadata inspected."


class PerceptualHashModule(DemoModule):
    name = "perceptual_hash"
    supported_input_types = {"image"}
    category = "image"
    description = "Perceptual hash for duplicate detection (demo output)."
    cost = "low"

    async def _collect(self, request: ModuleInput):
        name = request.value.strip()
        items = [
            evidence(
                value=f"demo-phash-{abs(hash(name)) % 100000:05d}",
                evidence_type="perceptual_hash",
                source="perceptual_hash",
                source_url=None,
                confidence=0.7,
                verification_status="single_source",
                metadata={"algorithm": "demo", "note": "Approximate duplicate signal only."},
            )
        ]
        return items, "Demo perceptual hash computed."
