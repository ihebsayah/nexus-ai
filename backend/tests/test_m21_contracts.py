"""Offline contract tests for the M2.1 application boundaries."""

import ast
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest

from nexus.application.contracts import (
    AuditDecision,
    AuditEvent,
    AuditEventType,
    DecisionAudit,
    InitialAuditBatch,
    InvocationContext,
    NormalizedArgsHash,
    OutcomeAudit,
    PersistState,
    RequestContext,
)
from nexus.application.readiness import (
    READINESS_CONNECT_TIMEOUT_SECONDS,
    READINESS_DEADLINE_SECONDS,
    READINESS_RESOURCE_URI,
    READINESS_STATEMENT_TIMEOUT_SECONDS,
    HealthResponse,
    ReadinessResourceRequest,
    ReadinessResourceResponse,
    ReadinessStatus,
    ReadyResponse,
)
from nexus.domain.tool_contracts import (
    AmbiguousCustomerData,
    CustomerCandidate,
    CustomerSelector,
    CustomerSelectorKind,
    CustomerSummary,
    EmptyData,
    ErrorCode,
    GetCustomerOrdersInput,
    GetOrderDetailsInput,
    GetOverdueOrdersInput,
    ListPendingOrdersInput,
    OrderStatus,
    OrderSummary,
    PendingOrdersData,
    ShipmentEventSummary,
    ShipmentEventType,
    ToolContractError,
    ToolError,
    ToolMetadata,
    ToolName,
    ToolResult,
    ToolStatus,
    parse_tool_arguments,
)

NOW = datetime(2026, 11, 30, 12, tzinfo=UTC)
CUSTOMER_ID = UUID("00000000-0000-4000-8000-000000000001")
ORDER_ID = UUID("00000000-0000-4000-8000-000000000002")
EVENT_ID = UUID("00000000-0000-4000-8000-000000000003")
REQUEST_ID = UUID("00000000-0000-4000-8000-000000000004")


@pytest.mark.parametrize(
    ("tool", "arguments", "expected"),
    [
        (ToolName.LIST_PENDING_ORDERS, {}, ListPendingOrdersInput),
        (
            ToolName.GET_ORDER_DETAILS,
            {"order_id": str(ORDER_ID), "event_limit": 50},
            GetOrderDetailsInput,
        ),
        (
            ToolName.GET_OVERDUE_ORDERS,
            {"customer_selector": {"customer_name": "Fictional Depot"}, "limit": 1},
            GetOverdueOrdersInput,
        ),
        (
            ToolName.GET_CUSTOMER_ORDERS,
            {"customer_selector": {"customer_id": str(CUSTOMER_ID)}, "status": "pending"},
            GetCustomerOrdersInput,
        ),
    ],
)
def test_all_documented_tools_parse_valid_inputs(
    tool: ToolName,
    arguments: object,
    expected: type[object],
) -> None:
    parsed = parse_tool_arguments(tool, arguments)
    assert isinstance(parsed, expected)


def test_defaults_and_bounded_limits_are_applied() -> None:
    parsed = parse_tool_arguments(ToolName.LIST_PENDING_ORDERS, {})
    assert isinstance(parsed, ListPendingOrdersInput)
    assert parsed.limit == 20
    details = parse_tool_arguments(ToolName.GET_ORDER_DETAILS, {"order_id": ORDER_ID})
    assert isinstance(details, GetOrderDetailsInput)
    assert details.event_limit == 20
    minimum = parse_tool_arguments(ToolName.LIST_PENDING_ORDERS, {"limit": 1})
    maximum = parse_tool_arguments(ToolName.LIST_PENDING_ORDERS, {"limit": 50})
    assert isinstance(minimum, ListPendingOrdersInput)
    assert isinstance(maximum, ListPendingOrdersInput)
    assert minimum.limit == 1
    assert maximum.limit == 50


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("not_a_tool", {}),
        (ToolName.LIST_PENDING_ORDERS, {"unknown": 1}),
        (ToolName.GET_ORDER_DETAILS, {}),
        (ToolName.GET_ORDER_DETAILS, {"order_id": "not-a-uuid"}),
        (ToolName.LIST_PENDING_ORDERS, {"limit": 0}),
        (ToolName.LIST_PENDING_ORDERS, {"limit": 51}),
        (ToolName.LIST_PENDING_ORDERS, {"limit": True}),
        (ToolName.LIST_PENDING_ORDERS, {"customer_selector": {}}),
        (
            ToolName.LIST_PENDING_ORDERS,
            {"customer_selector": {"customer_id": str(CUSTOMER_ID), "customer_name": "X"}},
        ),
        (
            ToolName.GET_CUSTOMER_ORDERS,
            {"customer_selector": {"customer_email": ""}},
        ),
        (
            ToolName.GET_CUSTOMER_ORDERS,
            {"customer_selector": {"customer_id": "bad"}},
        ),
        (
            ToolName.GET_CUSTOMER_ORDERS,
            {"customer_selector": {"customer_name": "A"}, "status": "made_up"},
        ),
    ],
)
def test_invalid_or_unexpected_arguments_are_rejected(
    tool: ToolName | str,
    arguments: object,
) -> None:
    with pytest.raises(ToolContractError):
        parse_tool_arguments(tool, arguments)


def test_rejected_values_are_not_copied_to_safe_contract_error() -> None:
    private_selector = "person@example.invalid"
    with pytest.raises(ToolContractError) as caught:
        parse_tool_arguments(
            ToolName.GET_CUSTOMER_ORDERS,
            {"customer_selector": {"customer_email": private_selector}, "unexpected": 1},
        )
    assert caught.value.code is ErrorCode.INVALID_TOOL_ARGS
    assert private_selector not in str(caught.value)


def test_customer_selector_preserves_exact_value_and_uuid_type() -> None:
    by_id = CustomerSelector.from_mapping({"customer_id": str(CUSTOMER_ID)})
    by_email = CustomerSelector.from_mapping({"customer_email": "X@Example.invalid"})
    assert by_id == CustomerSelector(CustomerSelectorKind.CUSTOMER_ID, CUSTOMER_ID)
    assert by_email.value == "X@Example.invalid"


def test_result_envelopes_cover_success_empty_ambiguous_and_error_shapes() -> None:
    order = OrderSummary(
        ORDER_ID,
        CUSTOMER_ID,
        OrderStatus("pending"),
        NOW,
        NOW,
    )
    metadata = ToolMetadata(row_count=1, truncated=False, evaluated_at=NOW)
    success = ToolResult(ToolStatus.OK, PendingOrdersData((order,)), None, metadata)
    assert isinstance(success.data, PendingOrdersData)
    assert success.data.orders == (order,)
    assert success.meta.truncated is False

    not_found = ToolResult(
        ToolStatus.NOT_FOUND,
        EmptyData(),
        None,
        ToolMetadata(row_count=0, truncated=False, evaluated_at=NOW),
    )
    assert isinstance(not_found.data, EmptyData)

    ambiguity = ToolResult(
        ToolStatus.AMBIGUOUS_CUSTOMER,
        AmbiguousCustomerData(
            (
                CustomerCandidate(CUSTOMER_ID, "Fictional Depot"),
                CustomerCandidate(UUID("00000000-0000-4000-8000-000000000099"), "Another Depot"),
            )
        ),
        None,
        ToolMetadata(row_count=0, truncated=False, evaluated_at=NOW),
    )
    assert isinstance(ambiguity.data, AmbiguousCustomerData)
    assert len(ambiguity.data.candidates) == 2

    with pytest.raises(ValueError, match="ok result"):
        ToolResult(ToolStatus.OK, EmptyData(), None, metadata)
    with pytest.raises(ValueError, match="not_found"):
        ToolResult(ToolStatus.NOT_FOUND, PendingOrdersData((order,)), None, metadata)


def test_typed_summaries_enforce_uuid_enums_and_utc_aware_timestamps() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        OrderSummary(ORDER_ID, CUSTOMER_ID, OrderStatus("pending"), datetime(2026, 11, 30), NOW)
    with pytest.raises(ValueError, match="Unsupported order status"):
        OrderSummary(ORDER_ID, CUSTOMER_ID, OrderStatus("unknown"), NOW, NOW)

    event = ShipmentEventSummary(
        EVENT_ID,
        ORDER_ID,
        ShipmentEventType("in_transit"),
        datetime(2026, 11, 30, 13, tzinfo=UTC),
    )
    assert event.occurred_at.tzinfo is UTC
    assert CustomerSummary(CUSTOMER_ID, "Fictional Depot").customer_id == CUSTOMER_ID


def test_request_and_invocation_contexts_distinguish_repeated_calls() -> None:
    request = RequestContext(REQUEST_ID)
    first = InvocationContext(REQUEST_ID, UUID("00000000-0000-4000-8000-000000000005"), 1)
    second = InvocationContext(REQUEST_ID, UUID("00000000-0000-4000-8000-000000000006"), 2)
    assert request.request_id == REQUEST_ID
    assert first.request_id == request.request_id
    assert second.request_id == request.request_id
    assert first.invocation_id != second.invocation_id
    assert first.ordinal != second.ordinal
    with pytest.raises(ValueError, match="positive integer"):
        InvocationContext(REQUEST_ID, first.invocation_id, 0)
    with pytest.raises(ValueError, match="UUID"):
        RequestContext("caller-controlled")  # type: ignore[arg-type]


def test_audit_contract_models_allowed_denied_multi_call_and_terminal_events() -> None:
    request = AuditEvent(REQUEST_ID, AuditEventType.REQUEST)
    allowed = AuditEvent(
        REQUEST_ID,
        AuditEventType.TOOL_DECISION,
        tool_name=ToolName.LIST_PENDING_ORDERS,
        args_hash=NormalizedArgsHash("a" * 64),
        decision=AuditDecision.ALLOWED,
    )
    denied = AuditEvent(
        REQUEST_ID,
        AuditEventType.TOOL_DECISION,
        tool_name=ToolName.GET_ORDER_DETAILS,
        decision=AuditDecision.DENIED,
    )
    InitialAuditBatch(request, allowed)
    unknown_tool_denial = AuditEvent(
        REQUEST_ID,
        AuditEventType.TOOL_DECISION,
        decision=AuditDecision.DENIED,
        error_code=ErrorCode.TOOL_POLICY_DENIED,
    )
    InitialAuditBatch(request, unknown_tool_denial)
    assert unknown_tool_denial.tool_name is None
    assert unknown_tool_denial.error_code is ErrorCode.TOOL_POLICY_DENIED

    second_decision = AuditEvent(
        REQUEST_ID,
        AuditEventType.TOOL_DECISION,
        tool_name=ToolName.LIST_PENDING_ORDERS,
        args_hash=NormalizedArgsHash("b" * 64),
        decision=AuditDecision.ALLOWED,
    )
    DecisionAudit(second_decision)
    DecisionAudit(unknown_tool_denial)
    completed = AuditEvent(
        REQUEST_ID,
        AuditEventType.TOOL_DECISION,
        tool_name=ToolName.LIST_PENDING_ORDERS,
        decision=AuditDecision.COMPLETED,
        row_count=0,
        created_at=NOW,
    )
    completed_result = ToolResult(
        ToolStatus.OK,
        PendingOrdersData(()),
        None,
        ToolMetadata(row_count=0, truncated=False, evaluated_at=NOW),
    )
    errored = AuditEvent(
        REQUEST_ID,
        AuditEventType.ERROR,
        tool_name=ToolName.LIST_PENDING_ORDERS,
        decision=AuditDecision.ERROR,
        error_code=ErrorCode.DB_TIMEOUT,
    )
    failed_result = ToolResult(
        ToolStatus.ERROR,
        EmptyData(),
        ToolError(ErrorCode.DB_TIMEOUT, True),
        ToolMetadata(row_count=0, truncated=False, evaluated_at=NOW),
    )
    OutcomeAudit(completed, completed_result)
    OutcomeAudit(errored, failed_result)
    allowed_success_sequence = (request, allowed, completed)
    denied_sequence = (request, denied)
    unknown_denied_sequence = (request, unknown_tool_denial)
    multi_invocation_sequence = (request, allowed, completed, second_decision, errored)
    assert len(allowed_success_sequence) == 3
    assert len(denied_sequence) == 2
    assert len(unknown_denied_sequence) == 2
    assert all(event.request_id == request.request_id for event in multi_invocation_sequence)
    assert multi_invocation_sequence[1].tool_name == multi_invocation_sequence[3].tool_name
    assert PersistState.CONFIRMED.value == "confirmed"
    assert PersistState.DEFINITE_FAILURE.value == "definite_failure"
    assert PersistState.UNCERTAIN.value == "uncertain"


def test_audit_contract_rejects_unsupported_events_and_naive_timestamps() -> None:
    with pytest.raises(ValueError, match="requires a decision"):
        AuditEvent(REQUEST_ID, AuditEventType.TOOL_DECISION)
    with pytest.raises(ValueError, match="only unknown-tool denial"):
        AuditEvent(
            REQUEST_ID,
            AuditEventType.TOOL_DECISION,
            decision=AuditDecision.DENIED,
        )
    with pytest.raises(ValueError, match="cannot carry an argument hash"):
        AuditEvent(
            REQUEST_ID,
            AuditEventType.TOOL_DECISION,
            decision=AuditDecision.DENIED,
            error_code=ErrorCode.TOOL_POLICY_DENIED,
            args_hash=NormalizedArgsHash("opaque"),
        )
    with pytest.raises(ValueError, match="timezone-aware"):
        AuditEvent(REQUEST_ID, AuditEventType.REQUEST, created_at=datetime(2026, 11, 30))
    with pytest.raises(ValueError, match="error_code is not documented"):
        AuditEvent(
            REQUEST_ID,
            AuditEventType.ERROR,
            decision=AuditDecision.ERROR,
            error_code=ErrorCode.DB_TIMEOUT.value,  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError, match="precomputed normalized hash"):
        AuditEvent(
            REQUEST_ID,
            AuditEventType.TOOL_DECISION,
            tool_name=ToolName.LIST_PENDING_ORDERS,
            decision=AuditDecision.ALLOWED,
            args_hash="raw selector text",  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError, match="outcome"):
        OutcomeAudit(
            AuditEvent(
                REQUEST_ID,
                AuditEventType.TOOL_DECISION,
                tool_name=ToolName.LIST_PENDING_ORDERS,
                decision=AuditDecision.ALLOWED,
            )
        )
    with pytest.raises(ValueError, match="typed tool result"):
        OutcomeAudit(
            AuditEvent(
                REQUEST_ID,
                AuditEventType.TOOL_DECISION,
                tool_name=ToolName.LIST_PENDING_ORDERS,
                decision=AuditDecision.COMPLETED,
                row_count=0,
            )
        )
    with pytest.raises(ValueError, match="decision event must allow or deny"):
        DecisionAudit(
            AuditEvent(
                REQUEST_ID,
                AuditEventType.TOOL_DECISION,
                tool_name=ToolName.LIST_PENDING_ORDERS,
                decision=AuditDecision.COMPLETED,
                row_count=0,
            )
        )
    with pytest.raises(ValueError, match="cannot carry tool or outcome fields"):
        AuditEvent(
            REQUEST_ID,
            AuditEventType.REQUEST,
            row_count=0,
        )
    with pytest.raises(ValueError, match="error event requires a documented error code"):
        AuditEvent(
            REQUEST_ID,
            AuditEventType.ERROR,
            tool_name=ToolName.LIST_PENDING_ORDERS,
            decision=AuditDecision.ERROR,
        )
    with pytest.raises(ValueError, match="share request_id"):
        InitialAuditBatch(
            AuditEvent(REQUEST_ID, AuditEventType.REQUEST),
            AuditEvent(
                UUID("00000000-0000-4000-8000-000000000099"),
                AuditEventType.TOOL_DECISION,
                tool_name=ToolName.LIST_PENDING_ORDERS,
                decision=AuditDecision.ALLOWED,
            ),
        )


def test_error_vocabulary_and_safe_error_shape_are_typed() -> None:
    assert {code.value for code in ErrorCode} == {
        "INVALID_INPUT",
        "UNSUPPORTED_QUESTION",
        "INVALID_TOOL_ARGS",
        "TOOL_POLICY_DENIED",
        "NOT_FOUND",
        "AMBIGUOUS_CUSTOMER",
        "DB_TIMEOUT",
        "DB_ERROR",
        "MODEL_TIMEOUT",
        "MODEL_UNAVAILABLE",
        "RATE_LIMITED",
        "GROUNDING_FAILED",
        "AUDIT_WRITE_FAILED",
    }
    error = ToolError(ErrorCode.DB_TIMEOUT, True)
    assert error.retryable is True
    assert not hasattr(error, "message")
    with pytest.raises(ValueError, match="documented error mapping"):
        ToolError(ErrorCode.INVALID_TOOL_ARGS, True)
    with pytest.raises(ValueError, match="documented error mapping"):
        ToolError(ErrorCode.MODEL_TIMEOUT, False)


def test_readiness_contract_is_fixed_operational_and_bounded() -> None:
    assert READINESS_RESOURCE_URI == "nexus://internal/readiness"
    assert ReadinessResourceRequest() == ReadinessResourceRequest()
    assert ReadinessResourceResponse(ReadinessStatus.READY).status is ReadinessStatus.READY
    assert HealthResponse().status == "ok"
    assert ReadyResponse(ReadinessStatus.NOT_READY).status is ReadinessStatus.NOT_READY
    assert 0 < READINESS_CONNECT_TIMEOUT_SECONDS < READINESS_DEADLINE_SECONDS
    assert 0 < READINESS_STATEMENT_TIMEOUT_SECONDS < READINESS_DEADLINE_SECONDS
    with pytest.raises(TypeError):
        ReadinessResourceRequest(view="arbitrary")  # type: ignore[call-arg]


def test_contract_modules_have_no_runtime_adapter_or_transport_dependencies() -> None:
    backend_root = Path(__file__).parents[1] / "src" / "nexus"
    files = [
        backend_root / "domain" / "tool_contracts.py",
        backend_root / "application" / "contracts.py",
        backend_root / "application" / "readiness.py",
        backend_root / "ports" / "contracts.py",
    ]
    forbidden_roots = {"fastapi", "mcp", "sqlalchemy", "psycopg", "subprocess", "socket"}
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported_roots = {
            alias.name.split(".", maxsplit=1)[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        }
        imported_roots.update(
            node.module.split(".", maxsplit=1)[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        )
        assert not (imported_roots & forbidden_roots), path
