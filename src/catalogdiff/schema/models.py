"""The canonical profile schema.

Every provider profile is mapped into this normalized, unit-aware
representation before anything is compared. This is the project's center
of gravity: comparison is only meaningful between things expressed in the
same coordinate system, and the bug class this tool exists to catch
(bytes vs. tokens) is only visible if every numeric quantity carries its
unit, tokenizer, source, and confidence alongside its value.

Governing rule (see project spec §2): "I cannot confirm these mean the
same thing" must be representable. A numeric limit with no unit metadata
loads as unit=UNKNOWN, confidence=LOW — never guessed into a real unit.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from catalogdiff.schema.errors import SchemaVersionError

CURRENT_SCHEMA_VERSION = "0.1.0"


class Unit(str, Enum):
    TOKENS = "tokens"
    BYTES = "bytes"
    CHARS = "chars"
    UNKNOWN = "unknown"


class Confidence(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class BoundaryBehavior(str, Enum):
    HARD_CUT = "hard_cut"
    GRACEFUL = "graceful"
    ERROR = "error"
    UNKNOWN = "unknown"


class ToolChoiceDefault(str, Enum):
    AUTO = "auto"
    NONE = "none"
    REQUIRED = "required"
    UNKNOWN = "unknown"


class ToolFormat(str, Enum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    CUSTOM = "custom"
    UNKNOWN = "unknown"


class ReasoningMode(str, Enum):
    NONE = "none"
    EXTENDED_THINKING = "extended_thinking"
    CHAIN_OF_THOUGHT = "chain_of_thought"
    UNKNOWN = "unknown"


class StrictModel(BaseModel):
    """Base for canonical schema models: reject unknown fields at this level.

    Provider-specific fields the schema doesn't model yet belong in
    CanonicalProfile.raw_extras, not silently accepted here.
    """

    model_config = ConfigDict(extra="forbid")


class TypedQuantity(StrictModel):
    """A numeric value that always carries its unit and how sure we are of it.

    unit=UNKNOWN + confidence=LOW is a legitimate, expected state — it is
    how "we don't actually know this unit" is represented, and it must
    never be conflated with a value that is simply absent.
    """

    value: float
    unit: Unit
    tokenizer_id: str | None = None
    source: str | None = None
    confidence: Confidence = Confidence.HIGH


class ModelIdentity(StrictModel):
    name: str
    version: str | None = None
    endpoint: str | None = None
    provider: str | None = None
    tokenizer_id: str | None = None
    deployment_hash: str | None = None


class Limits(StrictModel):
    max_input: TypedQuantity | None = None
    max_output: TypedQuantity | None = None
    context_window: TypedQuantity | None = None


class Truncation(StrictModel):
    unit: Unit = Unit.UNKNOWN
    tokenizer_id: str | None = None
    boundary_behavior: BoundaryBehavior = BoundaryBehavior.UNKNOWN


class ToolCalling(StrictModel):
    enabled: bool | None = None
    max_tools: int | None = None
    parallel_tool_calls: bool | None = None
    tool_choice_default: ToolChoiceDefault = ToolChoiceDefault.UNKNOWN
    format: ToolFormat = ToolFormat.UNKNOWN


class Reasoning(StrictModel):
    supported: bool | None = None
    mode: ReasoningMode = ReasoningMode.UNKNOWN
    budget: TypedQuantity | None = None
    exposed: bool | None = None


class SamplingDefaults(StrictModel):
    temperature: float | None = None
    top_p: float | None = None
    top_k: int | None = None
    frequency_penalty: float | None = None
    presence_penalty: float | None = None


class Capabilities(StrictModel):
    streaming: bool | None = None
    json_mode: bool | None = None
    vision: bool | None = None
    function_calling: bool | None = None


class Provenance(StrictModel):
    adapter: str
    source_file_hash: str | None = None
    load_timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CanonicalProfile(StrictModel):
    schema_version: str = CURRENT_SCHEMA_VERSION
    model_identity: ModelIdentity
    limits: Limits = Field(default_factory=Limits)
    truncation: Truncation = Field(default_factory=Truncation)
    tool_calling: ToolCalling = Field(default_factory=ToolCalling)
    reasoning: Reasoning = Field(default_factory=Reasoning)
    sampling_defaults: SamplingDefaults = Field(default_factory=SamplingDefaults)
    capabilities: Capabilities = Field(default_factory=Capabilities)
    provenance: Provenance
    raw_extras: dict = Field(default_factory=dict)


def check_schema_version(found_version: str, *, source: str | None = None) -> None:
    """Fail loudly if a profile's schema version isn't one this build reads.

    An old profile validating against a newer schema by accident could
    silently mask a semantic change (a field being reinterpreted). Refuse
    instead of guessing.
    """
    if found_version != CURRENT_SCHEMA_VERSION:
        raise SchemaVersionError(found_version, CURRENT_SCHEMA_VERSION, source=source)
