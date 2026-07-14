from __future__ import annotations

from pydantic import BaseModel

REPORT_SCHEMA_VERSION = "0.1.0"

EXIT_OK = 0
EXIT_GATE_FAILED = 1
EXIT_ERROR = 2


class Report(BaseModel):
    human_md: str
    machine_json: dict
    exit_code: int
