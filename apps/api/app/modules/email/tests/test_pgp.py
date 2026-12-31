from __future__ import annotations

import asyncio

import httpx

from app.modules.email.resolvers.pgp import PGPModule, parse_pgp_index
from app.modules.email.tests.helpers import run_module

KEY_INDEX = """info:1:2
pub:1234ABCD5678EF90:1:4096:1704067200:0:
fpr:0123456789ABCDEF0123456789ABCDEF01234567:
uid:Analyst Ghost <analyst@example.com>
pub:AAAABBBBCCCCDDDD:1:4096:1704067200:0:
fpr:FEDCBA9876543210FEDCBA9876543210FEDCBA98:
uid:Other Person <other-analyst@example.com>
"""


def test_parse_pgp_index_multiple_entries():
    entries = parse_pgp_index(KEY_INDEX, "https://keys.openpgp.org")
    assert len(entries) == 2
    first = entries[0]
    assert first["uid"] == "Analyst Ghost <analyst@example.com>"
    assert first["key_id"] == "1234ABCD5678EF90"
    assert first["fingerprint"] == "0123456789ABCDEF0123456789ABCDEF01234567"
    assert first["source_url"] == (
        "https://keys.openpgp.org/pks/lookup?op=get&search=0x1234ABCD5678EF90"
    )
    assert first["created_at"].year == 2024


def test_pgp_completed_multiple_matching_records():
    payload = KEY_INDEX + "pub:9999:1:2048:1704067200:0:\nfpr:ABCD:\nuid:Analyst <analyst@example.com>\n"
    result, calls, _ = asyncio.run(
        run_module(
            PGPModule(),
            lambda request: httpx.Response(
                200, text=payload, headers={"content-type": "text/plain"}
            ),
        )
    )
    assert result.status == "completed"
    assert result.module == "pgp"
    assert len(calls) == 1
    assert calls[0].url.path == "/pks/lookup"
    assert calls[0].url.params["op"] == "index"
    assert calls[0].url.params["options"] == "mr"
    assert len(result.evidence) == 2
    assert all(item.evidence_type == "pgp_identity" for item in result.evidence)
    assert all(item.source == "pgp" for item in result.evidence)
    assert result.evidence[0].metadata["key_id"] == "1234ABCD5678EF90"


def test_pgp_no_match_returns_no_results():
    only_other = """info:1:1
pub:AAAABBBBCCCCDDDD:1:4096:1704067200:0:
uid:Other Person <other-analyst@example.com>
"""
    result, _, _ = asyncio.run(
        run_module(
            PGPModule(),
            lambda request: httpx.Response(
                200, text=only_other, headers={"content-type": "text/plain"}
            ),
        )
    )
    assert result.status == "no_results"
    assert result.evidence == []

    result, _, _ = asyncio.run(
        run_module(PGPModule(), lambda request: httpx.Response(404))
    )
    assert result.status == "no_results"


def test_pgp_malformed_response_fails():
    result, _, _ = asyncio.run(
        run_module(
            PGPModule(),
            lambda request: httpx.Response(
                200, text="garbage response", headers={"content-type": "text/plain"}
            ),
        )
    )
    assert result.status == "failed"
    assert result.error_code == "malformed_response"

    result, _, _ = asyncio.run(
        run_module(
            PGPModule(),
            lambda request: httpx.Response(
                200, text="pub:123", headers={"content-type": "text/plain"}
            ),
        )
    )
    assert result.status == "failed"
    assert result.error_code == "malformed_response"


def test_pgp_rate_limit_and_timeout():
    result, calls, _ = asyncio.run(
        run_module(
            PGPModule(),
            lambda request: httpx.Response(429, headers={"Retry-After": "0"}),
            settings_kwargs={"email_max_retries": 1},
        )
    )
    assert result.status == "rate_limited"
    assert len(calls) == 2

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    result, _, _ = asyncio.run(run_module(PGPModule(), timeout_handler))
    assert result.status == "timeout"
