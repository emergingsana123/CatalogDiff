"""Caches (profile_hash, task_hash, seed, run_index) -> ProbeResult on disk.

This is what makes a probe report reproducible and re-runs cheap: the seed
is part of the key so a re-run with the same seed replays the same task
selection and run indices and hits cache instead of the model.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def default_cache_path() -> Path:
    return Path.home() / ".cache" / "catalogdiff" / "probe_cache.json"


def make_cache_key(profile_hash: str, task_hash: str, seed: int, run_index: int, max_tokens: int, model: str) -> str:
    raw = f"{profile_hash}:{task_hash}:{seed}:{run_index}:{max_tokens}:{model}"
    return hashlib.sha256(raw.encode()).hexdigest()


class ProbeCache:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else default_cache_path()
        self._data: dict[str, Any] = {}
        if self.path.exists():
            try:
                self._data = json.loads(self.path.read_text())
            except (json.JSONDecodeError, OSError):
                self._data = {}

    def get(self, key: str) -> dict | None:
        return self._data.get(key)

    def set(self, key: str, value: dict) -> None:
        self._data[key] = value

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._data))


def profile_hash(profile) -> str:
    payload = profile.model_dump_json(exclude={"provenance"})
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def task_hash(task_prompt: str) -> str:
    return hashlib.sha256(task_prompt.encode()).hexdigest()[:16]
