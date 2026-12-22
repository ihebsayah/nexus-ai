"""Transport-independent contracts for the fixed, non-mutating M2 probes."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

READINESS_RESOURCE_URI = "nexus://internal/readiness"
READINESS_CONNECT_TIMEOUT_SECONDS = 1.0
READINESS_STATEMENT_TIMEOUT_SECONDS = 1.5
READINESS_DEADLINE_SECONDS = 3.0


class ReadinessStatus(StrEnum):
    READY = "ready"
    NOT_READY = "not_ready"


@dataclass(frozen=True, slots=True)
class ReadinessResourceRequest:
    """The resource has no caller-supplied arguments."""


@dataclass(frozen=True, slots=True)
class ReadinessResourceResponse:
    status: ReadinessStatus

    def __post_init__(self) -> None:
        if not isinstance(self.status, ReadinessStatus):
            raise ValueError("readiness status is unsupported")


@dataclass(frozen=True, slots=True)
class HealthResponse:
    status: Literal["ok"] = "ok"


@dataclass(frozen=True, slots=True)
class ReadyResponse:
    status: ReadinessStatus

    def __post_init__(self) -> None:
        if not isinstance(self.status, ReadinessStatus):
            raise ValueError("readiness status is unsupported")


@dataclass(frozen=True, slots=True)
class ReadinessProbeResult:
    """Internal aggregate only; details must not appear in the public response."""

    status: ReadinessStatus


class TransportFailureKind(StrEnum):
    """Internal classification; public MCP transport error mapping stays open."""

    STARTUP = "startup"
    TIMEOUT = "timeout"
    CLOSED = "closed"
    PROTOCOL = "protocol"


@dataclass(frozen=True, slots=True)
class TransportFailure:
    kind: TransportFailureKind
