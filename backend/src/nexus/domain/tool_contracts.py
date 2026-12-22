"""Pure typed contracts for the four documented M2 business tools.

This module has no transport, database, clock, or process dependencies. Mapping
parsers accept the documented JSON-like shapes and reject unknown fields.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import NewType
from uuid import UUID

from nexus.domain.seed_data import EVENT_TYPES, STATUSES


class ToolName(StrEnum):
    LIST_PENDING_ORDERS = "list_pending_orders"
    GET_ORDER_DETAILS = "get_order_details"
    GET_OVERDUE_ORDERS = "get_overdue_orders"
    GET_CUSTOMER_ORDERS = "get_customer_orders"


class ToolStatus(StrEnum):
    OK = "ok"
    NOT_FOUND = "not_found"
    AMBIGUOUS_CUSTOMER = "ambiguous_customer"
    ERROR = "error"


class ErrorCode(StrEnum):
    """Public error vocabulary documented in REQUIREMENTS.md section 5.2."""

    INVALID_INPUT = "INVALID_INPUT"
    UNSUPPORTED_QUESTION = "UNSUPPORTED_QUESTION"
    INVALID_TOOL_ARGS = "INVALID_TOOL_ARGS"
    TOOL_POLICY_DENIED = "TOOL_POLICY_DENIED"
    NOT_FOUND = "NOT_FOUND"
    AMBIGUOUS_CUSTOMER = "AMBIGUOUS_CUSTOMER"
    DB_TIMEOUT = "DB_TIMEOUT"
    DB_ERROR = "DB_ERROR"
    MODEL_TIMEOUT = "MODEL_TIMEOUT"
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"
    RATE_LIMITED = "RATE_LIMITED"
    GROUNDING_FAILED = "GROUNDING_FAILED"
    AUDIT_WRITE_FAILED = "AUDIT_WRITE_FAILED"


RETRYABLE_ERROR_CODES = frozenset(
    {
        ErrorCode.DB_TIMEOUT,
        ErrorCode.DB_ERROR,
        ErrorCode.MODEL_TIMEOUT,
        ErrorCode.MODEL_UNAVAILABLE,
        ErrorCode.RATE_LIMITED,
        ErrorCode.AUDIT_WRITE_FAILED,
    }
)


class CustomerSelectorKind(StrEnum):
    CUSTOMER_ID = "customer_id"
    CUSTOMER_EMAIL = "customer_email"
    CUSTOMER_NAME = "customer_name"


OrderStatus = NewType("OrderStatus", str)
ShipmentEventType = NewType("ShipmentEventType", str)

MAX_CUSTOMER_CANDIDATES = 10
CUSTOMER_CANDIDATE_FETCH_LIMIT = MAX_CUSTOMER_CANDIDATES + 1


class ToolContractError(ValueError):
    """A safe contract error; it deliberately does not retain rejected values."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code


def _aware_utc(value: datetime, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be a timezone-aware datetime")
    return value.astimezone(UTC)


def _uuid_value(value: object, field: str) -> UUID:
    if isinstance(value, UUID):
        return value
    if not isinstance(value, str):
        raise ToolContractError(ErrorCode.INVALID_TOOL_ARGS, f"{field} must be a UUID")
    try:
        return UUID(value)
    except (ValueError, AttributeError):
        raise ToolContractError(ErrorCode.INVALID_TOOL_ARGS, f"{field} must be a UUID") from None


def _text_value(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ToolContractError(ErrorCode.INVALID_TOOL_ARGS, f"{field} must be non-empty text")
    # Preserve the original value: matching is exact except for case.
    return value


def _limit_value(value: object, field: str) -> int:
    if type(value) is not int or not 1 <= value <= 50:
        raise ToolContractError(ErrorCode.INVALID_TOOL_ARGS, f"{field} must be from 1 to 50")
    return value


def _mapping(value: object, field: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise ToolContractError(ErrorCode.INVALID_TOOL_ARGS, f"{field} must be an object")
    return value


def _check_fields(
    value: Mapping[str, object], *, allowed: frozenset[str], required: frozenset[str]
) -> None:
    if set(value) - allowed or required - set(value):
        raise ToolContractError(
            ErrorCode.INVALID_TOOL_ARGS, "Tool arguments do not match the schema"
        )


@dataclass(frozen=True, slots=True)
class CustomerSelector:
    """Exactly one documented customer key, represented as a typed value."""

    kind: CustomerSelectorKind
    value: UUID | str

    def __post_init__(self) -> None:
        if not isinstance(self.kind, CustomerSelectorKind):
            raise ValueError("selector kind is unsupported")
        if self.kind is CustomerSelectorKind.CUSTOMER_ID:
            if not isinstance(self.value, UUID):
                raise ValueError("customer_id selector requires a UUID")
        elif not isinstance(self.value, str) or not self.value.strip():
            raise ValueError("customer text selector must be non-empty")

    @classmethod
    def from_mapping(cls, value: object) -> "CustomerSelector":
        mapping = _mapping(value, "customer_selector")
        _check_fields(
            mapping,
            allowed=frozenset(kind.value for kind in CustomerSelectorKind),
            required=frozenset(),
        )
        if len(mapping) != 1:
            raise ToolContractError(
                ErrorCode.INVALID_TOOL_ARGS,
                "customer_selector must contain exactly one selector",
            )
        key, raw = next(iter(mapping.items()))
        kind = CustomerSelectorKind(key)
        if kind is CustomerSelectorKind.CUSTOMER_ID:
            return cls(kind, _uuid_value(raw, key))
        return cls(kind, _text_value(raw, key))


@dataclass(frozen=True, slots=True)
class ListPendingOrdersInput:
    customer_selector: CustomerSelector | None = None
    limit: int = 20

    def __post_init__(self) -> None:
        _limit_value(self.limit, "limit")


@dataclass(frozen=True, slots=True)
class GetOrderDetailsInput:
    order_id: UUID
    event_limit: int = 20

    def __post_init__(self) -> None:
        if not isinstance(self.order_id, UUID):
            raise ValueError("order_id must be a UUID")
        _limit_value(self.event_limit, "event_limit")


@dataclass(frozen=True, slots=True)
class GetOverdueOrdersInput:
    customer_selector: CustomerSelector | None = None
    limit: int = 20

    def __post_init__(self) -> None:
        _limit_value(self.limit, "limit")


@dataclass(frozen=True, slots=True)
class GetCustomerOrdersInput:
    customer_selector: CustomerSelector
    status: OrderStatus | None = None
    limit: int = 20

    def __post_init__(self) -> None:
        if not isinstance(self.customer_selector, CustomerSelector):
            raise ValueError("customer_selector is required")
        if self.status is not None and self.status not in STATUSES:
            raise ValueError("Unsupported order status")
        _limit_value(self.limit, "limit")


ToolArguments = (
    ListPendingOrdersInput | GetOrderDetailsInput | GetOverdueOrdersInput | GetCustomerOrdersInput
)


def parse_tool_arguments(tool: ToolName | str, value: object) -> ToolArguments:
    """Parse one of the four allowlisted tool argument mappings."""
    try:
        tool_name = ToolName(tool)
    except (TypeError, ValueError):
        raise ToolContractError(ErrorCode.TOOL_POLICY_DENIED, "Tool is not allowlisted") from None

    mapping = _mapping(value, "tool arguments")
    if tool_name is ToolName.LIST_PENDING_ORDERS:
        _check_fields(
            mapping,
            allowed=frozenset({"customer_selector", "limit"}),
            required=frozenset(),
        )
        selector = (
            CustomerSelector.from_mapping(mapping["customer_selector"])
            if "customer_selector" in mapping
            else None
        )
        limit = _limit_value(mapping["limit"], "limit") if "limit" in mapping else 20
        return ListPendingOrdersInput(selector, limit)

    if tool_name is ToolName.GET_ORDER_DETAILS:
        _check_fields(
            mapping,
            allowed=frozenset({"order_id", "event_limit"}),
            required=frozenset({"order_id"}),
        )
        order_id = _uuid_value(mapping["order_id"], "order_id")
        event_limit = (
            _limit_value(mapping["event_limit"], "event_limit") if "event_limit" in mapping else 20
        )
        return GetOrderDetailsInput(order_id, event_limit)

    if tool_name is ToolName.GET_OVERDUE_ORDERS:
        _check_fields(
            mapping,
            allowed=frozenset({"customer_selector", "limit"}),
            required=frozenset(),
        )
        selector = (
            CustomerSelector.from_mapping(mapping["customer_selector"])
            if "customer_selector" in mapping
            else None
        )
        limit = _limit_value(mapping["limit"], "limit") if "limit" in mapping else 20
        return GetOverdueOrdersInput(selector, limit)

    _check_fields(
        mapping,
        allowed=frozenset({"customer_selector", "status", "limit"}),
        required=frozenset({"customer_selector"}),
    )
    selector = CustomerSelector.from_mapping(mapping["customer_selector"])
    raw_status = mapping.get("status")
    if raw_status is None and "status" not in mapping:
        status = None
    elif isinstance(raw_status, str) and raw_status in STATUSES:
        status = OrderStatus(raw_status)
    else:
        raise ToolContractError(ErrorCode.INVALID_TOOL_ARGS, "status is unsupported")
    limit = _limit_value(mapping["limit"], "limit") if "limit" in mapping else 20
    return GetCustomerOrdersInput(selector, status, limit)


@dataclass(frozen=True, slots=True)
class CustomerSummary:
    customer_id: UUID
    name: str

    def __post_init__(self) -> None:
        if not isinstance(self.customer_id, UUID):
            raise ValueError("customer_id must be a UUID")
        if not isinstance(self.name, str):
            raise ValueError("name must be text")


@dataclass(frozen=True, slots=True)
class CustomerCandidate:
    customer_id: UUID
    name: str

    def __post_init__(self) -> None:
        if not isinstance(self.customer_id, UUID):
            raise ValueError("customer_id must be a UUID")
        if not isinstance(self.name, str):
            raise ValueError("name must be text")


class CustomerResolutionKind(StrEnum):
    NOT_FOUND = "not_found"
    UNIQUE = "unique"
    AMBIGUOUS = "ambiguous_customer"


@dataclass(frozen=True, slots=True)
class CustomerResolution:
    """Bounded exact-match resolution; candidate ordering is UUID ascending."""

    candidates: tuple[CustomerSummary, ...]
    truncated: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.candidates, tuple):
            raise ValueError("customer resolution candidates must be an immutable tuple")
        if len(self.candidates) > MAX_CUSTOMER_CANDIDATES:
            raise ValueError("customer resolution exceeds the candidate limit")
        if any(not isinstance(item, CustomerSummary) for item in self.candidates):
            raise ValueError("customer resolution requires customer summaries")
        identifiers = tuple(item.customer_id for item in self.candidates)
        if len(set(identifiers)) != len(identifiers):
            raise ValueError("customer resolution identifiers must be unique")
        if identifiers != tuple(sorted(identifiers, key=str)):
            raise ValueError("customer candidates must be ordered by customer ID")
        if type(self.truncated) is not bool:
            raise ValueError("truncated must be boolean")
        if self.truncated and len(self.candidates) != MAX_CUSTOMER_CANDIDATES:
            raise ValueError("truncated resolution must contain the candidate limit")
        if len(self.candidates) < 2 and self.truncated:
            raise ValueError("not-found and unique resolutions cannot be truncated")

    @property
    def kind(self) -> CustomerResolutionKind:
        if not self.candidates:
            return CustomerResolutionKind.NOT_FOUND
        if len(self.candidates) == 1:
            return CustomerResolutionKind.UNIQUE
        return CustomerResolutionKind.AMBIGUOUS

    @property
    def customer(self) -> CustomerSummary | None:
        """Return a customer only for a unique resolution; ambiguity never guesses."""
        return self.candidates[0] if self.kind is CustomerResolutionKind.UNIQUE else None


def customer_resolution_from_candidates(
    candidates: tuple[CustomerSummary, ...],
) -> CustomerResolution:
    """Classify at most 11 adapter matches and discard the eleventh sentinel."""
    if len(candidates) > CUSTOMER_CANDIDATE_FETCH_LIMIT:
        raise ValueError("candidate input exceeds the bounded fetch limit")
    ordered = tuple(sorted(candidates, key=lambda item: str(item.customer_id)))
    if len({item.customer_id for item in ordered}) != len(ordered):
        raise ValueError("customer candidate identifiers must be unique")
    return CustomerResolution(
        ordered[:MAX_CUSTOMER_CANDIDATES],
        truncated=len(ordered) > MAX_CUSTOMER_CANDIDATES,
    )


@dataclass(frozen=True, slots=True)
class OrderSummary:
    """M1.3 order projection; customer email is intentionally absent."""

    id: UUID
    customer_id: UUID
    status: OrderStatus
    created_at: datetime
    expected_delivery_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID) or not isinstance(self.customer_id, UUID):
            raise ValueError("order identifiers must be UUIDs")
        if self.status not in STATUSES:
            raise ValueError("Unsupported order status")
        object.__setattr__(self, "created_at", _aware_utc(self.created_at, "created_at"))
        object.__setattr__(
            self,
            "expected_delivery_at",
            _aware_utc(self.expected_delivery_at, "expected_delivery_at"),
        )


@dataclass(frozen=True, slots=True)
class ShipmentEventSummary:
    id: UUID
    order_id: UUID
    event_type: ShipmentEventType
    occurred_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID) or not isinstance(self.order_id, UUID):
            raise ValueError("shipment event identifiers must be UUIDs")
        if self.event_type not in EVENT_TYPES:
            raise ValueError("Unsupported shipment event type")
        object.__setattr__(self, "occurred_at", _aware_utc(self.occurred_at, "occurred_at"))


@dataclass(frozen=True, slots=True)
class PendingOrdersData:
    orders: tuple[OrderSummary, ...]


@dataclass(frozen=True, slots=True)
class OrderDetailsData:
    order: OrderSummary
    customer: CustomerSummary
    shipment_events: tuple[ShipmentEventSummary, ...]


@dataclass(frozen=True, slots=True)
class OverdueOrder:
    order: OrderSummary
    customer: CustomerSummary
    latest_shipment_event: ShipmentEventSummary | None
    is_overdue: bool
    overdue_seconds: int
    days_overdue: int

    def __post_init__(self) -> None:
        if self.is_overdue is not True:
            raise ValueError("Overdue result must have is_overdue=true")
        if type(self.overdue_seconds) is not int or self.overdue_seconds < 0:
            raise ValueError("overdue_seconds must be a non-negative integer")
        if type(self.days_overdue) is not int or self.days_overdue != self.overdue_seconds // 86400:
            raise ValueError("days_overdue must be complete 24-hour periods")


@dataclass(frozen=True, slots=True)
class OverdueOrderProjection:
    """Repository projection with the related fields needed by the overdue tool."""

    order: OrderSummary
    customer: CustomerSummary
    latest_shipment_event: ShipmentEventSummary | None

    def __post_init__(self) -> None:
        if not isinstance(self.order, OrderSummary):
            raise ValueError("order must be an OrderSummary")
        if not isinstance(self.customer, CustomerSummary):
            raise ValueError("customer must be a CustomerSummary")
        if self.customer.customer_id != self.order.customer_id:
            raise ValueError("customer must belong to the projected order")
        if self.latest_shipment_event is not None:
            if not isinstance(self.latest_shipment_event, ShipmentEventSummary):
                raise ValueError("latest_shipment_event must be a ShipmentEventSummary or None")
            if self.latest_shipment_event.order_id != self.order.id:
                raise ValueError("latest shipment event must belong to the projected order")


@dataclass(frozen=True, slots=True)
class OverdueOrdersData:
    orders: tuple[OverdueOrder, ...]


@dataclass(frozen=True, slots=True)
class CustomerOrdersData:
    customer: CustomerSummary
    orders: tuple[OrderSummary, ...]


@dataclass(frozen=True, slots=True)
class AmbiguousCustomerData:
    candidates: tuple[CustomerCandidate, ...]
    truncated: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.candidates, tuple):
            raise ValueError("ambiguous candidates must be an immutable tuple")
        if not 2 <= len(self.candidates) <= MAX_CUSTOMER_CANDIDATES:
            raise ValueError("Ambiguous customer result requires 2 to 10 candidates")
        if any(not isinstance(item, CustomerCandidate) for item in self.candidates):
            raise ValueError("Ambiguous customer result requires candidate summaries")
        ids = tuple(item.customer_id for item in self.candidates)
        if len(set(ids)) != len(ids):
            raise ValueError("Ambiguous customer candidate identifiers must be unique")
        if ids != tuple(sorted(ids, key=str)):
            raise ValueError("Ambiguous customer candidates must be ordered by customer ID")
        if type(self.truncated) is not bool:
            raise ValueError("truncated must be boolean")
        if self.truncated and len(self.candidates) != MAX_CUSTOMER_CANDIDATES:
            raise ValueError("truncated ambiguity must contain 10 candidates")


ToolData = (
    PendingOrdersData
    | OrderDetailsData
    | OverdueOrdersData
    | CustomerOrdersData
    | AmbiguousCustomerData
)
SuccessfulToolData = PendingOrdersData | OrderDetailsData | OverdueOrdersData | CustomerOrdersData


@dataclass(frozen=True, slots=True)
class EmptyData:
    """Explicit JSON object payload used by not_found and error results."""


@dataclass(frozen=True, slots=True)
class ToolError:
    """Safe code-only failure; transport adapters map codes to fixed public text."""

    code: ErrorCode
    retryable: bool

    def __post_init__(self) -> None:
        if not isinstance(self.code, ErrorCode):
            raise ValueError("error code is unsupported")
        if type(self.retryable) is not bool or self.retryable != (
            self.code in RETRYABLE_ERROR_CODES
        ):
            raise ValueError("retryable does not match the documented error mapping")


@dataclass(frozen=True, slots=True)
class ToolMetadata:
    row_count: int
    truncated: bool
    evaluated_at: datetime

    def __post_init__(self) -> None:
        if type(self.row_count) is not int or self.row_count < 0:
            raise ValueError("row_count must be a non-negative integer")
        if type(self.truncated) is not bool:
            raise ValueError("truncated must be boolean")
        object.__setattr__(self, "evaluated_at", _aware_utc(self.evaluated_at, "evaluated_at"))


@dataclass(frozen=True, slots=True)
class ToolResult:
    status: ToolStatus
    data: ToolData | EmptyData
    error: ToolError | None
    meta: ToolMetadata

    def __post_init__(self) -> None:
        if not isinstance(self.status, ToolStatus):
            raise ValueError("status is unsupported")
        if self.status is ToolStatus.OK:
            if (
                not isinstance(
                    self.data,
                    (PendingOrdersData, OrderDetailsData, OverdueOrdersData, CustomerOrdersData),
                )
                or self.error is not None
            ):
                raise ValueError("ok result requires data and no error")
            if self.meta.row_count != successful_result_row_count(self.data):
                raise ValueError("successful row_count must count top-level business results")
        elif self.status is ToolStatus.NOT_FOUND:
            if not isinstance(self.data, EmptyData) or self.error is not None:
                raise ValueError("not_found requires empty object data and no error")
            if self.meta.row_count != 0 or self.meta.truncated:
                raise ValueError("not_found metadata must have zero rows and no truncation")
        elif self.status is ToolStatus.AMBIGUOUS_CUSTOMER:
            if not isinstance(self.data, AmbiguousCustomerData) or self.error is not None:
                raise ValueError("ambiguous result requires candidates and no error")
            if self.meta.row_count != 0 or self.meta.truncated != self.data.truncated:
                raise ValueError(
                    "ambiguous metadata must expose zero results and candidate truncation"
                )
        elif self.status is ToolStatus.ERROR and (
            not isinstance(self.data, EmptyData) or self.error is None
        ):
            raise ValueError("error result requires empty object data and an error")
        elif self.status is ToolStatus.ERROR and (self.meta.row_count != 0 or self.meta.truncated):
            raise ValueError("error metadata must have zero rows and no truncation")


def successful_result_row_count(data: SuccessfulToolData) -> int:
    """Count only top-level returned business results for a successful tool."""
    if isinstance(data, PendingOrdersData | OverdueOrdersData | CustomerOrdersData):
        return len(data.orders)
    if isinstance(data, OrderDetailsData):
        return 1
    raise TypeError("unsupported successful tool result data")


def audit_row_count(result: ToolResult) -> int | None:
    """Return completion count; non-success outcomes intentionally persist SQL NULL."""
    if not isinstance(result, ToolResult):
        raise TypeError("result must be a ToolResult")
    if result.status is not ToolStatus.OK:
        return None
    if isinstance(
        result.data,
        (PendingOrdersData, OrderDetailsData, OverdueOrdersData, CustomerOrdersData),
    ):
        return successful_result_row_count(result.data)
    raise TypeError("successful tool result has unsupported data")
