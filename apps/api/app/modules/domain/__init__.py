from __future__ import annotations

from app.modules.base import ModuleInput
from app.modules.demo import DemoModule, evidence


def _domain(request: ModuleInput) -> str:
    value = request.value.strip().lower()
    if "@" in value:
        return value.rsplit("@", 1)[1]
    return value


class DNSModule(DemoModule):
    name = "dns"
    supported_input_types = {"domain", "email"}
    category = "domain"
    description = "DNS A/AAAA lookup (demo output)."
    cost = "low"

    async def _collect(self, request: ModuleInput):
        domain = _domain(request)
        items = [
            evidence(
                value="203.0.113.10",
                evidence_type="ipv4",
                source="dns",
                source_url=f"https://dns.google/resolve?name={domain}&type=A",
                confidence=0.95,
                verification_status="verified",
                metadata={"ttl": 300, "record": "A", "note": "Documentation-range demo address."},
            ),
            evidence(
                value="2001:db8::10",
                evidence_type="ipv6",
                source="dns",
                source_url=f"https://dns.google/resolve?name={domain}&type=AAAA",
                confidence=0.95,
                verification_status="verified",
                metadata={"ttl": 300, "record": "AAAA"},
            ),
        ]
        return items, "Demo A and AAAA records returned."


class MXModule(DemoModule):
    name = "mx"
    supported_input_types = {"domain", "email"}
    category = "domain"
    description = "MX record lookup (demo output)."
    cost = "low"

    async def _collect(self, request: ModuleInput):
        domain = _domain(request)
        items = [
            evidence(
                value=f"mail.{domain}",
                evidence_type="mx_record",
                source="mx",
                source_url=f"https://dns.google/resolve?name={domain}&type=MX",
                confidence=0.93,
                verification_status="verified",
                metadata={"priority": 10, "ttl": 300},
            )
        ]
        return items, "Demo mail exchanger returned."


class SPFModule(DemoModule):
    name = "spf"
    supported_input_types = {"domain", "email"}
    category = "domain"
    description = "SPF record inspection (demo output)."
    cost = "low"

    async def _collect(self, request: ModuleInput):
        domain = _domain(request)
        items = [
            evidence(
                value="v=spf1 include:_spf.example.com ~all",
                evidence_type="spf_record",
                source="spf",
                source_url=f"https://dns.google/resolve?name={domain}&type=TXT",
                confidence=0.88,
                verification_status="verified",
                metadata={"policy": "softfail", "warning": "Demo record uses ~all."},
            )
        ]
        return items, "Demo SPF policy inspected."


class DMARCModule(DemoModule):
    name = "dmarc"
    supported_input_types = {"domain", "email"}
    category = "domain"
    description = "DMARC record inspection (demo output)."
    cost = "low"

    async def _collect(self, request: ModuleInput):
        domain = _domain(request)
        items = [
            evidence(
                value="v=DMARC1; p=quarantine; rua=mailto:dmarc@example.com",
                evidence_type="dmarc_record",
                source="dmarc",
                source_url=f"https://dns.google/resolve?name=_dmarc.{domain}&type=TXT",
                confidence=0.87,
                verification_status="verified",
                metadata={"policy": "quarantine", "warning": "Demo DMARC policy."},
            )
        ]
        return items, "Demo DMARC policy inspected."
