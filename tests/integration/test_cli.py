from __future__ import annotations

import json

from click.testing import CliRunner

from catalogdiff.cli.main import cli


def _write(tmp_path, name, content):
    p = tmp_path / name
    p.write_text(content)
    return p


A_YAML = """
model:
  name: gpt-5.5
  endpoint: azure-east
limits:
  max_output:
    value: 8192
    unit: bytes
truncation:
  unit: bytes
"""

B_YAML = """
model:
  name: gpt-5.5
  endpoint: bedrock-west
limits:
  max_output:
    value: 8192
    unit: tokens
truncation:
  unit: tokens
"""

EQUIVALENT_YAML = """
model:
  name: gpt-5.5
  endpoint: azure-east
limits:
  max_output:
    value: 8192
    unit: bytes
truncation:
  unit: bytes
"""


def test_cli_help():
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "diff" in result.output
    assert "benchmark" in result.output


def test_diff_help():
    result = CliRunner().invoke(cli, ["diff", "--help"])
    assert result.exit_code == 0
    assert "--fail-on" in result.output
    assert "--probe" in result.output


def test_diff_command_exits_nonzero_on_critical(tmp_path):
    a = _write(tmp_path, "a.yaml", A_YAML)
    b = _write(tmp_path, "b.yaml", B_YAML)
    result = CliRunner().invoke(cli, ["diff", str(a), str(b)])
    assert result.exit_code == 1
    assert "CRITICAL" in result.output


def test_diff_command_exits_zero_on_equivalent_profiles(tmp_path):
    a = _write(tmp_path, "a.yaml", A_YAML)
    c = _write(tmp_path, "c.yaml", EQUIVALENT_YAML)
    result = CliRunner().invoke(cli, ["diff", str(a), str(c)])
    assert result.exit_code == 0


def test_diff_command_json_format_is_valid_json(tmp_path):
    a = _write(tmp_path, "a.yaml", A_YAML)
    b = _write(tmp_path, "b.yaml", B_YAML)
    result = CliRunner().invoke(cli, ["diff", str(a), str(b), "--format", "json"])
    parsed = json.loads(result.output)
    assert parsed["exit_code"] == 1


def test_diff_command_writes_to_out_file(tmp_path):
    a = _write(tmp_path, "a.yaml", A_YAML)
    b = _write(tmp_path, "b.yaml", B_YAML)
    out = tmp_path / "report.md"
    result = CliRunner().invoke(cli, ["diff", str(a), str(b), "--out", str(out)])
    assert result.exit_code == 1
    assert out.exists()
    assert "CRITICAL" in out.read_text()


def test_diff_command_without_probe_makes_zero_model_calls(tmp_path, monkeypatch):
    """Spend guard: --probe off must never touch credentials or the network."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    a = _write(tmp_path, "a.yaml", A_YAML)
    b = _write(tmp_path, "b.yaml", B_YAML)
    result = CliRunner().invoke(cli, ["diff", str(a), str(b)])
    # No CredentialsMissingError surfaced means AnthropicBackend was never constructed.
    assert "ANTHROPIC_API_KEY" not in result.output
    assert result.exit_code == 1


def test_diff_command_with_probe_fails_fast_without_credentials(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    # Belt and suspenders: disable .env loading outright. python-dotenv's
    # default search walks up from the *calling source file's location*,
    # not the working directory, so chdir alone does NOT stop it from
    # finding this project's real .env — that gap once let this exact test
    # silently pick up a real key and make a full, uncapped live probe run
    # against the Anthropic API. Never trust cwd isolation for this again.
    monkeypatch.setattr("catalogdiff.probes.dotenv_support.load_dotenv_if_available", lambda: None)
    monkeypatch.chdir(tmp_path)
    a = _write(tmp_path, "a.yaml", A_YAML)
    b = _write(tmp_path, "b.yaml", B_YAML)
    result = CliRunner().invoke(cli, ["diff", str(a), str(b), "--probe"])
    assert result.exit_code == 2
    assert "ANTHROPIC_API_KEY" in result.output


def test_diff_command_missing_file_exits_with_error_code():
    result = CliRunner().invoke(cli, ["diff", "/nonexistent/a.yaml", "/nonexistent/b.yaml"])
    assert result.exit_code != 0


def test_benchmark_command_runs_and_exits_zero_when_thresholds_met():
    result = CliRunner().invoke(cli, ["benchmark", "--min-recall", "0.9", "--max-fp-rate", "0.1"])
    assert result.exit_code == 0
    assert "recall" in result.output.lower()
