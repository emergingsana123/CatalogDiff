from __future__ import annotations

from catalogdiff import pipeline
from catalogdiff.probes.backend import FakeBackend
from catalogdiff.probes.config import ProbeConfig
from catalogdiff.probes.task_suite import select_tasks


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


def test_workflow_a_static_gate_end_to_end(tmp_path):
    a = _write(tmp_path, "a.yaml", A_YAML)
    b = _write(tmp_path, "b.yaml", B_YAML)
    report = pipeline.run_static(a, b)
    assert report.exit_code == 1
    assert report.machine_json["summary"]["critical"] >= 1


def test_workflow_b_probe_pipeline_reproducible_with_same_seed(tmp_path, monkeypatch):
    a = _write(tmp_path, "a.yaml", A_YAML)
    b = _write(tmp_path, "b.yaml", B_YAML)

    tasks = select_tasks(seed=0, n=8, budget_a_tokens=2048, budget_b_tokens=8192)
    requested = {t: 3000 for t in tasks}

    def fake_backend_factory(model):
        return FakeBackend(requested_tokens_per_task=requested)

    monkeypatch.setattr(pipeline, "AnthropicBackend", fake_backend_factory)

    cache_path = tmp_path / "probe_cache.json"
    config = ProbeConfig(min_n=8, seed=0, cache_path=str(cache_path))

    report1 = pipeline.run_with_probes(a, b, probe_config=config)
    report2 = pipeline.run_with_probes(a, b, probe_config=config)

    finding1 = report1.machine_json["causal_findings"][0]
    finding2 = report2.machine_json["causal_findings"][0]

    # The statistical/behavioral finding itself is exactly reproducible...
    def without_cost(finding):
        return {**finding, "detail": {k: v for k, v in finding["detail"].items() if k != "cost_guard_cumulative_usd"}}

    assert without_cost(finding1) == without_cost(finding2)
    assert finding1["confirmed"] is True

    # ...but the run-2 cost must be lower: every sample was a cache hit, so
    # the second run's cost guard never records a real call. This is the
    # whole point of caching — it's what makes a re-run "free."
    assert finding2["detail"]["cost_guard_cumulative_usd"] < finding1["detail"]["cost_guard_cumulative_usd"]
    assert finding2["detail"]["cost_guard_cumulative_usd"] == 0.0
