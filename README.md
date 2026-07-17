# CatalogDiff

Compares two model-catalog profiles of the same target model and answers: **would these two profiles make the same model behave differently in production — where, and why?**

Motivating incident: the same model, served through two endpoints, produced 41.7 vs 21.0 tool calls per task. Root cause: a truncation limit expressed in bytes on one side, tokens on the other — numerically identical, individually schema-valid, invisible to a config linter. CatalogDiff catches that class of bug before it ships.

**Guarantee:** a pass means no field exceeded its tolerance and no field's equivalence was left unverifiable, across everything modeled or probed. It does not mean the profiles are behaviorally identical in dimensions CatalogDiff doesn't cover. Not a schema validator, not a benchmark harness, doesn't fix profiles — it reports.

## CatalogDiff Pipeline

```mermaid
flowchart TD

    A1["profile_a.yaml<br/>Raw Catalog Config"]
    A2["profile_b.yaml<br/>Raw Catalog Config"]

    Adapter["Adapter<br/>Parse raw catalog → Canonical"]
    Canonical["Canonical Profile (A,B)<br/>value • unit • tokenizer_id • confidence"]
    Differ["Static Differ<br/>8 deterministic comparison types<br/>Zero model calls"]
    Policy["Policy / Severity<br/>Critical • Warning • Unverifiable • Cosmetic"]
    Report["Report<br/>Markdown • JSON • CLI Exit Code"]

    Linker["Linker<br/>Finding → Probe"]
    Probe["Probe Engine<br/>API Calls • Cache • Cost Guard"]
    Registry["Registered Probes<br/>• truncation_unit_boundary<br/>• tool_call_rate<br/>• reasoning_invocation"]

    A1 --> Adapter
    A2 --> Adapter
    Adapter --> Canonical
    Canonical --> Differ
    Differ --> Policy
    Policy --> Report

    Differ -. Suspicious finding .-> Linker
    Linker -.-> Probe
    Probe -.-> Registry
    Registry -. Confirmed results .-> Report
```

## Install

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,probe]"
```

`[probe]` pulls in `anthropic`, needed only for `--probe`.

## Quickstart

```bash
catalogdiff diff a.yaml b.yaml               # static only: zero model calls, deterministic
catalogdiff diff a.yaml b.yaml --probe       # + live behavioral confirmation, needs ANTHROPIC_API_KEY
```

Exits non-zero on any `CRITICAL` finding by default (`--fail-on {critical,warning,unverifiable,cosmetic}`).

## Profile format

One adapter today: provider-agnostic YAML. Full example: [`tests/fixtures/generic_yaml/full_profile.yaml`](tests/fixtures/generic_yaml/full_profile.yaml).

```yaml
model: { name: gpt-5.5, provider: azure, tokenizer_id: cl100k_base }
limits: { max_output: { value: 8192, unit: tokens } }   # tokens | bytes | chars | omitted -> unit: unknown
truncation: { unit: tokens, boundary_behavior: hard_cut }
tool_calling: { enabled: true, parallel_tool_calls: true }
reasoning: { supported: true, budget: { value: 32000, unit: tokens } }
```

A bare number instead of `{value, unit}` loads as `unit: unknown, confidence: low` — never guessed. Unmodeled fields land in `raw_extras`, never dropped. New provider adapters map into the same `CanonicalProfile` as separate modules under `src/catalogdiff/adapters/`.

## Architecture

```
YAML -> Adapter -> CanonicalProfile -> Static Differ -> Policy/Severity -> Report
                                              |                              ^
                                    (--probe) Linker -> Probe Engine --------+
```

Core rule: **"can't confirm these mean the same thing" is its own state, never collapses to "equal."** Unknown or mismatched units -> `SEMANTIC_UNVERIFIABLE`, not `EQUAL`.

## Severity

| | |
|---|---|
| `CRITICAL` | Known-behavioral divergence. Blocks the default gate. |
| `WARNING` | Real difference, non-blocking by default. |
| `UNVERIFIABLE` | Equivalence unconfirmable (missing/mismatched units). Not cosmetic. |
| `COSMETIC` | Known-inert (hash, version, within tolerance). |

Tune via policy file: `catalogdiff diff a.yaml b.yaml --policy my_policy.yaml` (see [`default_policy.yaml`](src/catalogdiff/policy/default_policy.yaml) for tolerances/overrides/allowlist).

## `--probe`: cause -> effect

Static flags *that* profiles diverge; probes confirm *whether it matters*, by running one task suite through both profiles' real, config-driven API calls.

| Triggers on | Probe | Measures |
|---|---|---|
| `truncation.unit`, `limits.max_output` | `truncation_unit_boundary` | Converts each side's limit to a token budget under its own unit, bootstraps the truncation-rate gap. |
| `tool_calling.enabled`, `tool_choice_default`, `parallel_tool_calls` | `tool_call_rate` | Offers tools only if `enabled` says to, bootstraps tool-calls-per-task — the incident's own metric. |
| `reasoning.supported`, `reasoning.mode` | `reasoning_invocation` | Requests extended thinking only if `supported` says to, bootstraps invocation rate. |

`confirmed: true` requires statistical significance and `min_n=8`/side. `--max-calls`/`--max-cost` abort cleanly before overrunning, priced against real per-model rates ([`pricing.py`](src/catalogdiff/probes/pricing.py)). Every result is cached by `(profile_hash, task_hash, seed, run_index)` — a same-seed rerun is free. All three probes are validated against `FakeBackend` (test suite) and the live Anthropic API (capped, real cost verified to the cent).

## Benchmark

```bash
catalogdiff benchmark --min-recall 0.9 --max-fp-rate 0.05
```

15 synthetic + 2 real-world-shaped cases, self-scored: **100% recall, 0% false positives.** Misses (if any) are auto-categorized by root cause (`schema_gap` / `severity_mislabel` / `semantic_blind_spot`). Cases: [`synthetic_cases.py`](src/catalogdiff/benchmark/synthetic_cases.py).

## CI

```yaml
- run: catalogdiff diff $CANDIDATE $BASELINE --fail-on critical --format json --out diff.json
```

Static-only, deterministic, zero model calls, no credentials needed.

## Dev

```bash
pytest                 # 84 tests
pytest --cov=catalogdiff --cov-report=term-missing
```

## Scope

Built: full static core + 3 live behavioral probes, all registered in the linker.
Not built: provider-specific adapters (Azure/Bedrock — generic YAML only), structured cross-layer logging, rate-limit backoff on retry.
