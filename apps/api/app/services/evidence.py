from __future__ import annotations

from app.modules.base import Evidence


def evidence_to_dict(item: Evidence) -> dict:
    return item.model_dump(mode="json")
