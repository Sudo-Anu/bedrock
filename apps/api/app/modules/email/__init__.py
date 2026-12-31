from __future__ import annotations

from app.modules.base import ModuleInput
from app.modules.demo import DemoModule, evidence


def _split_email(value: str) -> tuple[str, str]:
    if "@" in value:
        local, domain = value.strip().lower().split("@", 1)
        return local, domain
    return value.strip().lower(), "example.com"


class GravatarModule(DemoModule):
    name = "gravatar"
    supported_input_types = {"email"}
    category = "email"
    description = "Public Gravatar profile resolver (demo output)."
    cost = "low"

    async def _collect(self, request: ModuleInput):
        local, _ = _split_email(request.value)
        items = [
            evidence(
                value=local,
                evidence_type="username",
                source="gravatar",
                source_url=f"https://gravatar.com/{local}",
                confidence=0.55,
                verification_status="single_source",
                metadata={"note": "Demo Gravatar association — not a confirmed identity."},
            ),
            evidence(
                value=f"https://www.gravatar.com/avatar/demo-{local}",
                evidence_type="avatar",
                source="gravatar",
                source_url="https://docs.gravatar.com/",
                confidence=0.5,
                verification_status="single_source",
            ),
        ]
        return items, "Demo profile found for email hash."


class GitHubPublicModule(DemoModule):
    name = "github_public"
    supported_input_types = {"email"}
    category = "email"
    description = "Public GitHub commit association resolver (demo output)."
    cost = "medium"

    async def _collect(self, request: ModuleInput):
        local, _ = _split_email(request.value)
        items = [
            evidence(
                value=local,
                evidence_type="username",
                source="github_public",
                source_url=f"https://github.com/{local}",
                confidence=0.8,
                verification_status="single_source",
                metadata={"repository": f"{local}/sample-repo", "note": "Demo commit association."},
            )
        ]
        return items, "Demo public commit association discovered."


class PGPKeyserverModule(DemoModule):
    name = "pgp"
    supported_input_types = {"email"}
    category = "email"
    description = "Public PGP keyserver identity resolver (demo output)."
    cost = "medium"

    async def _collect(self, request: ModuleInput):
        items = [
            evidence(
                value=request.value.strip().lower(),
                evidence_type="email_identity",
                source="pgp",
                source_url="https://keys.openpgp.org/",
                confidence=0.9,
                verification_status="single_source",
                metadata={"key_id": "DEMO0000", "note": "Demo PGP UID record."},
            )
        ]
        return items, "Demo PGP identity record found."


class EmailDomainModule(DemoModule):
    name = "email_domain"
    supported_input_types = {"email"}
    category = "email"
    description = "Email syntax and domain classification (demo output)."
    cost = "low"

    async def _collect(self, request: ModuleInput):
        _, domain = _split_email(request.value)
        provider = domain in {"gmail.com", "outlook.com", "proton.me", "yahoo.com"}
        label = "Public email provider" if provider else "Custom or unknown domain"
        items = [
            evidence(
                value=domain,
                evidence_type="domain",
                source="email_domain",
                source_url=None,
                confidence=0.96,
                verification_status="verified",
                metadata={"classification": label, "syntax_valid": True},
            )
        ]
        return items, f"Domain classified as: {label}."
