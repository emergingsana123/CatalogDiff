from __future__ import annotations

import pytest

from catalogdiff.probes.backend import AnthropicBackend
from catalogdiff.probes.config import ProbeConfig
from catalogdiff.probes.errors import CredentialsMissingError


def test_probe_without_credentials_fails_fast_with_clear_message(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(CredentialsMissingError) as exc_info:
        AnthropicBackend(model="claude-haiku-4-5-20251001")
    assert "ANTHROPIC_API_KEY" in str(exc_info.value)


def test_probe_config_has_no_credential_field():
    """Credentials must come from env/secret store only, never from a
    config object that could be logged, cached, or serialized to JSON."""
    fields = ProbeConfig.model_fields.keys()
    credential_markers = ("api_key", "secret", "password", "credential", "auth_token")
    assert not any(marker in f.lower() for f in fields for marker in credential_markers)


def test_anthropic_backend_does_not_expose_key_in_repr(monkeypatch):
    pytest.importorskip("anthropic")
    sentinel = "sk-ant-test-sentinel-do-not-leak-12345"
    monkeypatch.setenv("ANTHROPIC_API_KEY", sentinel)
    backend = AnthropicBackend(model="claude-haiku-4-5-20251001")
    assert sentinel not in repr(backend)
    assert sentinel not in str(backend.__dict__.keys())
