"""Offline tests for bounded resolution, repository failures, and audit counts."""

from datetime import UTC, datetime
from uuid import UUID

import pytest

from nexus.application.contracts import AuditDecision, AuditEvent, AuditEventType, OutcomeAudit
from nexus.application.error_mapping import tool_error_for_repository_failure
from nexus.domain.tool_contracts import (
    MAX_CUSTOMER_CANDIDATES,
    AmbiguousCustomerData,
    CustomerCandidate,
    CustomerOrdersData,
    CustomerResolutionKind,
    CustomerSummary,
    EmptyData,
    ErrorCode,
    OrderDetailsData,
    OrderStatus,
    OrderSummary,
    OverdueOrder,
    OverdueOrdersData,
    PendingOrdersData,
    ShipmentEventSummary,
    ShipmentEventType,
    ToolData,
    ToolError,
    ToolMetadata,
    ToolName,
    ToolResult,
    ToolStatus,
    audit_row_count,
    customer_resolution_from_candidates,
    successful_result_row_count,
)
from nexus.ports.errors import RepositoryError, RepositoryExecutionError, RepositoryTimeoutError

NOW = datetime(2026, 12, 1, tzinfo=UTC)
REQUEST_ID = UUID(int=900)


def _customer(index: int) -> CustomerSummary:
    return CustomerSummary(UUID(int=index), f"Fictional Customer {index}")


def _orders(count: int) -> tuple[OrderSummary, ...]:
    return tuple(
        OrderSummary(
            UUID(int=100 + index),
            UUID(int=1),
            OrderStatus("pending"),
            NOW,
            NOW,
        )
        for index in range(count)
    )


def _event(order_id: UUID, index: int) -> ShipmentEventSummary:
    return ShipmentEventSummary(UUID(int=300 + index), order_id, ShipmentEventType("created"), NOW)


def _result(data: ToolData, count: int, *, truncated: bool = False) -> ToolResult:
    return ToolResult(
        ToolStatus.OK,
        data,
        None,
        ToolMetadata(count, truncated, NOW),
    )


@pytest.mark.parametrize(
    ("match_count", "kind", "returned", "truncated"),
    [
        (0, CustomerResolutionKind.NOT_FOUND, 0, False),
        (1, CustomerResolutionKind.UNIQUE, 1, False),
        (2, CustomerResolutionKind.AMBIGUOUS, 2, False),
        (9, CustomerResolutionKind.AMBIGUOUS, 9, False),
        (10, CustomerResolutionKind.AMBIGUOUS, 10, False),
        (11, CustomerResolutionKind.AMBIGUOUS, 10, True),
    ],
)
def test_customer_resolution_boundaries(
    match_count: int, kind: CustomerResolutionKind, returned: int, truncated: bool
) -> None:
    resolution = customer_resolution_from_candidates(
        tuple(_customer(index) for index in reversed(range(1, match_count + 1)))
    )

    assert resolution.kind is kind
    assert len(resolution.candidates) == returned
    assert resolution.truncated is truncated
    assert tuple(item.customer_id for item in resolution.candidates) == tuple(
        sorted((item.customer_id for item in resolution.candidates), key=str)
    )
    assert resolution.customer is (
        resolution.candidates[0] if kind is CustomerResolutionKind.UNIQUE else None
    )


def test_customer_resolution_discards_eleventh_sentinel_and_rejects_overfetch() -> None:
    candidates = tuple(_customer(index) for index in range(1, 12))
    resolution = customer_resolution_from_candidates(candidates)

    assert len(resolution.candidates) == MAX_CUSTOMER_CANDIDATES
    assert _customer(11) not in resolution.candidates
    with pytest.raises(ValueError, match="fetch limit"):
        customer_resolution_from_candidates((*candidates, _customer(12)))


def test_customer_resolution_rejects_duplicate_ids_and_invalid_ambiguous_states() -> None:
    duplicate = (_customer(1), _customer(1))
    with pytest.raises(ValueError, match="unique"):
        customer_resolution_from_candidates(duplicate)
    with pytest.raises(ValueError, match="2 to 10"):
        AmbiguousCustomerData((CustomerCandidate(UUID(int=1), "Fictional One"),))
    with pytest.raises(ValueError, match="truncated ambiguity"):
        AmbiguousCustomerData(
            (CustomerCandidate(UUID(int=1), "A"), CustomerCandidate(UUID(int=2), "B")),
            truncated=True,
        )


def test_ambiguous_output_is_bounded_ordered_and_privacy_safe() -> None:
    data = AmbiguousCustomerData(
        tuple(CustomerCandidate(UUID(int=index), f"Fictional {index}") for index in range(1, 11)),
        truncated=True,
    )
    result = ToolResult(
        ToolStatus.AMBIGUOUS_CUSTOMER,
        data,
        None,
        ToolMetadata(0, True, NOW),
    )

    assert isinstance(result.data, AmbiguousCustomerData)
    assert result.data.truncated is True
    assert len(result.data.candidates) == 10
    assert not hasattr(result.data.candidates[0], "email")
    assert audit_row_count(result) is None
    with pytest.raises(ValueError, match="ordered"):
        AmbiguousCustomerData(
            (CustomerCandidate(UUID(int=2), "B"), CustomerCandidate(UUID(int=1), "A"))
        )


def test_customer_id_selector_contract_remains_uuid_typed() -> None:
    from nexus.domain.tool_contracts import CustomerSelector, CustomerSelectorKind

    selector = CustomerSelector.from_mapping({"customer_id": str(UUID(int=1))})
    assert selector.kind is CustomerSelectorKind.CUSTOMER_ID
    assert selector.value == UUID(int=1)


def test_repository_failures_are_framework_independent_and_map_safely() -> None:
    timeout = RepositoryTimeoutError()
    execution = RepositoryExecutionError()

    assert isinstance(timeout, RepositoryError)
    assert isinstance(execution, RepositoryError)
    assert tool_error_for_repository_failure(timeout) == ToolError(ErrorCode.DB_TIMEOUT, True)
    assert tool_error_for_repository_failure(execution) == ToolError(ErrorCode.DB_ERROR, True)
    assert str(timeout) == "Repository operation timed out"
    assert str(execution) == "Repository operation failed"
    assert not hasattr(tool_error_for_repository_failure(execution), "message")
    with pytest.raises(TypeError, match="unsupported"):
        tool_error_for_repository_failure(ValueError("secret SQL and parameters"))


def test_repository_failure_modules_have_no_infrastructure_dependencies() -> None:
    import nexus.application.error_mapping as mapping
    import nexus.ports.errors as errors

    assert not hasattr(errors, "sqlalchemy")
    assert not hasattr(errors, "psycopg")
    assert not hasattr(mapping, "fastapi")


def test_successful_row_count_counts_top_level_records_only() -> None:
    customer = _customer(1)
    one_order = _orders(1)[0]
    several_orders = _orders(7)
    details = OrderDetailsData(
        one_order, customer, tuple(_event(one_order.id, i) for i in range(8))
    )
    overdue = OverdueOrder(
        one_order,
        customer,
        _event(one_order.id, 20),
        True,
        172800,
        2,
    )

    cases = (
        (_result(PendingOrdersData(()), 0), 0),
        (_result(PendingOrdersData(_orders(10)), 10, truncated=True), 10),
        (_result(OrderDetailsData(one_order, customer, ()), 1), 1),
        (_result(details, 1), 1),
        (_result(OverdueOrdersData((overdue,)), 1), 1),
        (_result(CustomerOrdersData(customer, ()), 0), 0),
        (_result(CustomerOrdersData(customer, several_orders), 7), 7),
    )
    for result, expected in cases:
        assert audit_row_count(result) == expected


def test_row_count_rejects_unsupported_success_data() -> None:
    with pytest.raises(TypeError, match="unsupported successful tool result data"):
        successful_result_row_count("unknown result")  # type: ignore[arg-type]


@pytest.mark.parametrize("status", [ToolStatus.NOT_FOUND, ToolStatus.ERROR])
def test_non_success_tool_outcomes_have_null_audit_count(status: ToolStatus) -> None:
    if status is ToolStatus.NOT_FOUND:
        result = ToolResult(status, EmptyData(), None, ToolMetadata(0, False, NOW))
    else:
        from nexus.domain.tool_contracts import ToolError

        result = ToolResult(
            status,
            EmptyData(),
            ToolError(ErrorCode.DB_ERROR, True),
            ToolMetadata(0, False, NOW),
        )
    assert audit_row_count(result) is None


def test_completed_ambiguous_outcome_can_store_null_count() -> None:
    ambiguous = ToolResult(
        ToolStatus.AMBIGUOUS_CUSTOMER,
        AmbiguousCustomerData(
            (CustomerCandidate(UUID(int=1), "A"), CustomerCandidate(UUID(int=2), "B"))
        ),
        None,
        ToolMetadata(0, False, NOW),
    )
    event = AuditEvent(
        REQUEST_ID,
        AuditEventType.TOOL_DECISION,
        tool_name=ToolName.GET_CUSTOMER_ORDERS,
        decision=AuditDecision.COMPLETED,
        row_count=None,
    )

    assert OutcomeAudit(event, ambiguous).event.row_count is None
    with pytest.raises(ValueError, match="does not match"):
        OutcomeAudit(
            AuditEvent(
                REQUEST_ID,
                AuditEventType.TOOL_DECISION,
                tool_name=ToolName.GET_CUSTOMER_ORDERS,
                decision=AuditDecision.COMPLETED,
                row_count=1,
            ),
            ambiguous,
        )


def test_not_found_is_a_null_count_error_outcome() -> None:
    not_found = ToolResult(ToolStatus.NOT_FOUND, EmptyData(), None, ToolMetadata(0, False, NOW))
    event = AuditEvent(
        REQUEST_ID,
        AuditEventType.ERROR,
        tool_name=ToolName.GET_ORDER_DETAILS,
        decision=AuditDecision.ERROR,
        error_code=ErrorCode.NOT_FOUND,
    )

    assert OutcomeAudit(event, not_found).event.row_count is None
    with pytest.raises(ValueError, match="error outcome code"):
        OutcomeAudit(
            AuditEvent(
                REQUEST_ID,
                AuditEventType.ERROR,
                tool_name=ToolName.GET_ORDER_DETAILS,
                decision=AuditDecision.ERROR,
                error_code=ErrorCode.DB_ERROR,
            ),
            not_found,
        )


def test_audit_count_is_limited_to_terminal_completion() -> None:
    with pytest.raises(ValueError, match="typed tool result"):
        OutcomeAudit(
            AuditEvent(
                REQUEST_ID,
                AuditEventType.TOOL_DECISION,
                tool_name=ToolName.LIST_PENDING_ORDERS,
                decision=AuditDecision.COMPLETED,
                row_count=None,
            )
        )
    with pytest.raises(ValueError, match="cannot carry an error code"):
        AuditEvent(
            REQUEST_ID,
            AuditEventType.TOOL_DECISION,
            tool_name=ToolName.LIST_PENDING_ORDERS,
            decision=AuditDecision.COMPLETED,
            error_code=ErrorCode.DB_ERROR,
        )
    with pytest.raises(ValueError, match="pre-execution"):
        AuditEvent(
            REQUEST_ID,
            AuditEventType.TOOL_DECISION,
            decision=AuditDecision.DENIED,
            error_code=ErrorCode.TOOL_POLICY_DENIED,
            row_count=0,
        )
    with pytest.raises(ValueError, match="failed outcome"):
        AuditEvent(
            REQUEST_ID,
            AuditEventType.ERROR,
            decision=AuditDecision.ERROR,
            error_code=ErrorCode.DB_TIMEOUT,
            row_count=0,
        )
    with pytest.raises(ValueError, match="row_count must be non-negative"):
        AuditEvent(
            REQUEST_ID,
            AuditEventType.TOOL_DECISION,
            tool_name=ToolName.LIST_PENDING_ORDERS,
            decision=AuditDecision.COMPLETED,
            row_count=-1,
        )
