# CatalogDiff

CatalogDiff compares two model-catalog profiles of the same target model and answers one question: **would these two profiles make the same model behave differently in production, and if so, where and why?**

The motivating incident: the same model, served through two endpoints, produced 41.7 vs 21.0 tool calls per task — a 2x behavioral gap caused purely by a catalog-metadata mismatch (a truncation limit expressed in bytes on one side, tokens on the other), invisible to schema validation because both configs were individually valid. CatalogDiff catches that class of bug before it ships.

## The guarantee

> A CatalogDiff pass means: across every field in the canonical schema and every probe that was run, no divergence exceeded its configured tolerance, and no field's equivalence was left unverifiable. It does not mean the two profiles are behaviorally identical in dimensions CatalogDiff does not model.

CatalogDiff does not certify two profiles behave identically. It certifies **no detectable divergence in the dimensions it models or probes**. A green check is "nothing found," not "provably equivalent."

## Non-goals

- Not a general config linter or schema validator.
- Not a benchmark-harness replacement.
- Does not tune or fix profiles; it reports.

## Install

```bash
git clone <this repo>
cd CatalogDiff
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,probe]"
```

Not yet published to PyPI — install from source as above. `[probe]` pulls in the `anthropic` SDK, needed only for `--probe`.

## Quickstart

```bash
catalogdiff diff profile_a.yaml profile_b.yaml
```

Static analysis only: zero model calls, deterministic, safe to run in CI with no credentials. Exits non-zero if any finding is `CRITICAL` (the default `--fail-on` threshold).

```bash
catalogdiff diff profile_a.yaml profile_b.yaml --probe
```

Also runs the behavioral probe engine to confirm suspicious/unverifiable diffs with real model calls. Requires `ANTHROPIC_API_KEY` in the environment; fails fast with a clear message if it's absent. Never spends without `--probe` — this is a hard guarantee, not just a default (see `tests/integration/test_cli.py::test_diff_command_without_probe_makes_zero_model_calls`).

## The profile format

CatalogDiff ships one adapter today: a provider-agnostic YAML format for hand-authored or internally-exported catalogs. See [`tests/fixtures/generic_yaml/full_profile.yaml`](tests/fixtures/generic_yaml/full_profile.yaml) for a complete example. Shape:

```yaml
model:
  name: gpt-5.5
  provider: azure
  tokenizer_id: cl100k_base

limits:
  max_output:
    value: 8192
    unit: tokens          # tokens | bytes | chars | omit entirely for unit: unknown

truncation:
  unit: tokens
  boundary_behavior: hard_cut

tool_calling:
  enabled: true
  parallel_tool_calls: true

reasoning:
  supported: true
  budget: { value: 32000, unit: tokens }

sampling_defaults:
  temperature: 1.0

capabilities:
  streaming: true
```

Any numeric limit given as a bare number instead of `{value, unit}` loads with `unit: unknown, confidence: low` — it is never guessed into a real unit. Unmodeled fields are preserved under `raw_extras`, never dropped. Provider-specific adapters (Azure, Bedrock, ...) map into the same `CanonicalProfile` and can be added as new modules under `src/catalogdiff/adapters/` without touching the schema, differ, or policy layers.

## Architecture

```
Provider YAML -> Adapter -> CanonicalProfile (unit-aware, versioned)
                                  |
                             Static Differ -> typed FieldDiffs
                                  |
                          Policy / Severity -> CRITICAL / WARNING / COSMETIC / UNVERIFIABLE
                                  |
                    Cause -> Effect Linker (--probe only)
                                  |
                       Behavioral Probe Engine (--probe only)
                                  |
                              Report -> human markdown, JSON, CI exit code
```

The core insight: **"I cannot confirm these mean the same thing" is a first-class flaggable state that must never collapse to "equal."** Two numerically-equal values with unknown or mismatched units are `SEMANTIC_UNVERIFIABLE`, not `EQUAL` — this is what makes the bytes-vs-tokens bug class visible instead of silently passing.

## Severity

| Severity | Meaning |
|---|---|
| `CRITICAL` | Confirmed or high-confidence divergence in a field known to change behavior. Blocks the default gate. |
| `WARNING` | A real difference, surfaced but not blocking by default. |
| `UNVERIFIABLE` | Equivalence could not be confirmed (missing/mismatched unit metadata). Deliberately not treated as cosmetic. |
| `COSMETIC` | Known-inert difference (deployment hash, version string, within-tolerance drift). |

Tune tolerances, field-specific overrides, and an allowlist of known-acceptable differences via a policy file (see [`src/catalogdiff/policy/default_policy.yaml`](src/catalogdiff/policy/default_policy.yaml)):

```bash
catalogdiff diff a.yaml b.yaml --policy my_policy.yaml
```

`--fail-on {critical,warning,unverifiable,cosmetic}` controls the gate threshold; each level also fails on everything more severe than it.

## Cause -> effect: the `--probe` slice

Static analysis flags *that* two profiles diverge. The probe engine confirms *whether it matters*, by running the same task suite through both profiles' real, live-configured API calls. Three registered probes, each one registry entry away from the differ:

| Config divergence | Probe | What it measures |
|---|---|---|
| `truncation.unit`, `limits.max_output` (`UNIT_MISMATCH` / `SEMANTIC_UNVERIFIABLE`) | `truncation_unit_boundary` | Converts each side's declared limit into a candidate token budget under its own claimed unit, sends the same bounded-length-target task suite through each budget, bootstraps the difference in truncation rate. |
| `tool_calling.enabled`, `tool_choice_default`, `parallel_tool_calls` | `tool_call_rate` | Offers tools to the API call only if the profile's `enabled` says to, with the declared `tool_choice`, runs a tool-amenable task suite, bootstraps the difference in tool-calls-per-task — the metric behind the project's own motivating incident (41.7 vs 21.0). |
| `reasoning.supported`, `reasoning.mode` | `reasoning_invocation` | Requests extended thinking only if the profile's `supported` says to, runs a reasoning-amenable task suite, bootstraps the difference in reasoning-invocation rate. |

A `CausalFinding` is `confirmed: true` only if the gap is both statistically significant and backed by at least `min_n=8` samples per side (calibrated in `src/catalogdiff/probes/power_analysis.py` for the truncation case's rate gap; the same default applies to the other two probes).

Cost and reproducibility guardrails: `--max-calls` / `--max-cost` abort the run before exceeding the ceiling without corrupting partial results, priced against real per-model token rates (`src/catalogdiff/probes/pricing.py`) rather than a stub; every probe result is cached by `(profile_hash, task_hash, seed, run_index)` so a re-run with the same `--seed` is free and produces an identical report (cost included — a cache-hit rerun costs $0).

All three probes were validated two ways: with a `FakeBackend` in the test suite (zero cost, deterministic), and against the real Anthropic API with a capped `--max-calls` (real dollars, real response parsing, real cost accounting verified to the cent against the API's own token usage). The truncation probe's task suite went through one real revision this way — an earlier version asked for maximum-length output, which saturated *both* candidate budgets on a real model and compressed the signal into noise; it now targets a computed word count between the two budgets instead. See `test_task_suite.py::test_no_prompt_asks_for_maximum_length` for the regression guard.

## Benchmark

CatalogDiff measures its own accuracy. `catalogdiff benchmark` runs 15 synthetic cases spanning the mismatch taxonomy (unit mismatches, semantic-unverifiable cases, capability flips, type diffs, present-only fields, and 3 false-positive guards) plus 2 illustrative real-world-shaped pairs, and reports recall per category and the false-positive rate:

```bash
catalogdiff benchmark --min-recall 0.9 --max-fp-rate 0.05
```

As of this build: **100% recall, 0% false-positive rate** across all 17 cases. Every synthetic case's injected mismatch and expected finding is defined in [`src/catalogdiff/benchmark/synthetic_cases.py`](src/catalogdiff/benchmark/synthetic_cases.py) and is human-reviewable. Any miss is automatically categorized by root cause (`schema_gap`, `severity_mislabel`, or `semantic_blind_spot`) so a regression tells you where to look. The two real-world pairs are manually authored from publicly documented model behavior, not scraped from a live vendor API — see the module docstring in [`real_cases.py`](src/catalogdiff/benchmark/real_cases.py) for why, and swap in your own exported catalogs when available.

## CI integration

```yaml
- name: CatalogDiff gate
  run: catalogdiff diff $CANDIDATE $BASELINE --fail-on critical --format json --out diff.json
```

Static-only, deterministic, zero model calls — safe to run on every deploy with no credentials configured.

## Development

```bash
pip install -e ".[dev,probe]"
pytest                 # 84 tests: schema, adapter, differ, policy, linker/probes, report, CLI, benchmark
pytest --cov=catalogdiff --cov-report=term-missing
```

Notable tests: [`test_differ.py::test_bytes_vs_tokens_numerically_equal_is_unit_mismatch_not_equal`](tests/unit/test_differ.py) (the flagship regression), [`test_linker.py::test_end_to_end_cause_effect_slice_confirms_flagship_bug`](tests/unit/test_linker.py) (the cause->effect acceptance test), [`test_benchmark.py::test_benchmark_detects_a_deliberately_broken_detector`](tests/unit/test_benchmark.py) (the benchmark can't always pass).

## What's built vs. what's not

Built: the full static core (schema, generic-YAML adapter, differ, severity/policy layer, reporting, CLI, benchmark) and the full Phase 2/3 cause->effect layer: three live behavioral probes (truncation-unit boundary, tool-call rate, reasoning invocation), all registered in the linker, all validated against both a fake backend and the real Anthropic API with real cost accounting.

Not built (by scope decision, not oversight): provider-specific adapters (Azure, Bedrock) beyond the generic YAML format; structured JSON logging across layer boundaries; provider rate-limit backoff (the cost guard stops the run cleanly, but doesn't retry through a 429). The architecture is decoupled specifically so these can be added without touching what's already here — a new adapter is one module, a new probe is one registry entry.
