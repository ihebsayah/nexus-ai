"""Transport-independent request, invocation, and audit contracts for M2."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from nexus.domain.tool_contracts import ErrorCode, ToolName, ToolResult, ToolStatus, audit_row_count


@dataclass(frozen=True, slots=True)
class InvocationContext:
    request_id: UUID
    invocation_id: UUID
    ordinal: int

    def __post_init__(self) -> None:
        if not isinstance(self.request_id, UUID):
            raise ValueError("request_id must be a UUID")
        if not isinstance(self.invocation_id, UUID):
            raise ValueError("invocation_id must be a UUID")
        if type(self.ordinal) is not int or self.ordinal < 1:
            raise ValueError("ordinal must be a positive integer")


@dataclass(frozen=True, slots=True)
class RequestContext:
    request_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.request_id, UUID):
            raise ValueError("request_id must be a UUID")


class AuditEventType(StrEnum):
    REQUEST = "request"
    TOOL_DECISION = "tool_decision"
    ERROR = "error"


class AuditDecision(StrEnum):
    ALLOWED = "allowed"
    DENIED = "denied"
    COMPLETED = "completed"
    ERROR = "error"


class PersistState(StrEnum):
    CONFIRMED = "confirmed"
    DEFINITE_FAILURE = "definite_failure"
    UNCERTAIN = "uncertain"


@dataclass(frozen=True, slots=True)
class NormalizedArgsHash:
    """Opaque precomputed hash of normalized arguments; raw values are not accepted.

    The project has not selected a hash algorithm or canonical serialization yet.
    The producer must supply the digest, never the arguments or selector text.
    """

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or not self.value:
            raise ValueError("normalized argument hash must be non-empty text")


@dataclass(frozen=True, slots=True)
class AuditEvent:
    """One insert payload; generated identity and raw unknown tool text are absent.

    An unknown-tool policy denial uses ``tool_name=None`` and the documented
    ``TOOL_POLICY_DENIED`` error code, avoiding persistence of arbitrary caller text.
    """

    request_id: UUID
    event_type: AuditEventType
    actor_id: str = "local"
    tool_name: ToolName | None = None
    args_hash: NormalizedArgsHash | None = None
    decision: AuditDecision | None = None
    row_count: int | None = None
    latency_ms: int | None = None
    model: str | None = None
    error_code: ErrorCode | None = None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.request_id, UUID):
            raise ValueError("request_id must be a UUID")
        if not isinstance(self.event_type, AuditEventType):
            raise ValueError("event_type is not allowed")
        if not isinstance(self.actor_id, str) or not self.actor_id:
            raise ValueError("actor_id must be non-empty text")
        if self.tool_name is not None and not isinstance(self.tool_name, ToolName):
            raise ValueError("tool_name is not allowlisted")
        if self.decision is not None and not isinstance(self.decision, AuditDecision):
            raise ValueError("decision is not allowed")
        if self.error_code is not None and not isinstance(self.error_code, ErrorCode):
            raise ValueError("error_code is not documented")
        if self.args_hash is not None and not isinstance(self.args_hash, NormalizedArgsHash):
            raise ValueError("args_hash must be a precomputed normalized hash")
        if self.event_type is AuditEventType.REQUEST:
            if any(
                value is not None
                for value in (
                    self.tool_name,
                    self.args_hash,
                    self.decision,
                    self.row_count,
                    self.latency_ms,
                    self.error_code,
                )
            ):
                raise ValueError("request event cannot carry tool or outcome fields")
        elif self.event_type is AuditEventType.TOOL_DECISION:
            if self.decision is None:
                raise ValueError("tool decision event requires a decision")
            if self.decision is AuditDecision.ERROR:
                raise ValueError("error outcome uses event_type=error")
            if self.tool_name is None and not (
                self.decision is AuditDecision.DENIED
                and self.error_code is ErrorCode.TOOL_POLICY_DENIED
            ):
                raise ValueError("only unknown-tool denial may omit tool_name")
            if self.tool_name is None and self.args_hash is not None:
                raise ValueError("unknown-tool denial cannot carry an argument hash")
            if self.decision is not AuditDecision.COMPLETED and self.row_count is not None:
                raise ValueError("pre-execution decision cannot carry a result row_count")
            if self.decision is AuditDecision.COMPLETED and self.error_code is not None:
                raise ValueError("completed outcome cannot carry an error code")
        else:
            if self.decision is not AuditDecision.ERROR:
                raise ValueError("error event requires decision=error")
            if self.error_code is None:
                raise ValueError("error event requires a documented error code")
            if self.row_count is not None:
                raise ValueError("failed outcome cannot carry a result row_count")
        if self.model is not None:
            raise ValueError("M2 audit events do not include a model")
        if self.row_count is not None and (type(self.row_count) is not int or self.row_count < 0):
            raise ValueError("row_count must be non-negative")
        if self.latency_ms is not None and (
            type(self.latency_ms) is not int or self.latency_ms < 0
        ):
            raise ValueError("latency_ms must be non-negative")
        if self.created_at is not None:
            if not isinstance(self.created_at, datetime):
                raise ValueError("created_at must be a datetime")
            if self.created_at.tzinfo is None or self.created_at.utcoffset() is None:
                raise ValueError("created_at must be timezone-aware")


@dataclass(frozen=True, slots=True)
class InitialAuditBatch:
    """The request and first allow/deny decision committed atomically."""

    request: AuditEvent
    decision: AuditEvent

    def __post_init__(self) -> None:
        if self.request.event_type is not AuditEventType.REQUEST:
            raise ValueError("initial audit batch must start with a request event")
        if self.decision.event_type is not AuditEventType.TOOL_DECISION:
            raise ValueError("initial audit batch requires a tool decision")
        if self.decision.decision not in {AuditDecision.ALLOWED, AuditDecision.DENIED}:
            raise ValueError("initial audit batch decision must allow or deny")
        if self.request.request_id != self.decision.request_id:
            raise ValueError("audit batch events must share request_id")


@dataclass(frozen=True, slots=True)
class DecisionAudit:
    """One per-invocation allow/deny decision in a later sequential phase."""

    event: AuditEvent

    def __post_init__(self) -> None:
        if self.event.event_type is not AuditEventType.TOOL_DECISION:
            raise ValueError("decision event must use event_type=tool_decision")
        if self.event.decision not in {AuditDecision.ALLOWED, AuditDecision.DENIED}:
            raise ValueError("decision event must allow or deny")


@dataclass(frozen=True, slots=True)
class OutcomeAudit:
    """One terminal event in a separate transaction before result release."""

    event: AuditEvent
    result: ToolResult | None = None

    def __post_init__(self) -> None:
        valid_completion = (
            self.event.event_type is AuditEventType.TOOL_DECISION
            and self.event.decision is AuditDecision.COMPLETED
        )
        valid_error = (
            self.event.event_type is AuditEventType.ERROR
            and self.event.decision is AuditDecision.ERROR
        )
        if not (valid_completion or valid_error):
            raise ValueError("outcome must be completed or error")
        if valid_completion:
            if not isinstance(self.result, ToolResult):
                raise ValueError("completed outcome requires its typed tool result")
            if self.result.status not in {ToolStatus.OK, ToolStatus.AMBIGUOUS_CUSTOMER}:
                raise ValueError("completed outcome requires success or customer ambiguity")
            if self.event.row_count != audit_row_count(self.result):
                raise ValueError("completed audit row_count does not match the tool result")
        else:
            if not isinstance(self.result, ToolResult):
                raise ValueError("error outcome requires its typed tool result")
            expected_code = (
                ErrorCode.NOT_FOUND
                if self.result.status is ToolStatus.NOT_FOUND
                else self.result.error.code
                if self.result.status is ToolStatus.ERROR and self.result.error is not None
                else None
            )
            if expected_code is None or self.event.error_code is not expected_code:
                raise ValueError("error outcome code does not match its typed tool result")
            if self.event.row_count is not None:
                raise ValueError("error outcome cannot carry a row_count")
