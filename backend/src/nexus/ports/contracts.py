"""Framework- and database-independent M2 adapter protocols."""

from typing import Protocol
from uuid import UUID

from nexus.application.contracts import (
    DecisionAudit,
    InitialAuditBatch,
    InvocationContext,
    OutcomeAudit,
    PersistState,
)
from nexus.application.readiness import ReadinessResourceRequest, ReadinessResourceResponse
from nexus.domain.order_rules import Page, TimedPage
from nexus.domain.seed_data import EventRecord, OrderRecord
from nexus.domain.tool_contracts import (
    CustomerResolution,
    CustomerSelector,
    CustomerSummary,
    OrderStatus,
    OverdueOrderProjection,
    ToolArguments,
    ToolName,
    ToolResult,
)


class BusinessReadPort(Protocol):
    """Read-only view operations; limits are prevalidated to the range 1..50.

    Implementations return at most the requested number of rows and set each
    ``Page.truncated`` flag only when an additional matching row exists. Ordering
    follows the corresponding FR-003..FR-007 contract: pending by created_at/id
    ascending, overdue by expected_delivery_at/id ascending, customer history by
    created_at/id descending, and shipment events by occurred_at/id descending.
    """

    def pending_orders(self, *, customer_id: UUID | None, limit: int) -> Page[OrderRecord]:
        """Return pending orders, optionally scoped to one resolved customer."""
        ...

    def order(self, order_id: UUID) -> OrderRecord | None:
        """Return one order or None when its UUID does not exist."""
        ...

    def customer(self, customer_id: UUID) -> CustomerSummary | None:
        """Return the approved ID/name customer summary, without email."""
        ...

    def shipment_events(self, order_id: UUID, *, limit: int) -> Page[EventRecord]:
        """Return bounded events ordered by occurred_at DESC, id DESC."""
        ...

    def overdue_orders(
        self, *, customer_id: UUID | None, limit: int
    ) -> TimedPage[OverdueOrderProjection]:
        """Return nonterminal orders due before the captured database timestamp.

        Implementations return one bounded related-data projection per order, use
        the latest shipment event by occurred_at DESC, id DESC, sort orders by
        expected_delivery_at ASC, id ASC, and set truncation from an extra eligible
        order, not joined event rows. The page timestamp is also used for eligibility.
        """
        ...

    def resolve_customer(self, selector: CustomerSelector) -> CustomerResolution:
        """Resolve exact matches; adapters inspect at most 11 and return at most 10.

        Name candidates are ordered by customer UUID ascending. ID selectors can
        return only zero or one result. Ambiguous matches are never selected.
        """
        ...

    def customer_orders(
        self, customer_id: UUID, *, status: OrderStatus | None, limit: int
    ) -> Page[OrderRecord]:
        """Return customer orders ordered by created_at DESC, id DESC."""
        ...


class AuditWritePort(Protocol):
    """Persist audit intent using the ADR-defined transaction boundaries."""

    def persist_initial(self, batch: InitialAuditBatch) -> PersistState: ...

    def persist_decision(self, decision: DecisionAudit) -> PersistState: ...

    def persist_outcome(self, outcome: OutcomeAudit) -> PersistState: ...


class ToolExecutionPort(Protocol):
    """Invoke the one managed tool runtime without exposing its transport."""

    def invoke(
        self,
        *,
        invocation: InvocationContext,
        tool_name: ToolName,
        arguments: ToolArguments,
    ) -> ToolResult: ...


class ReadinessPort(Protocol):
    """Read the one fixed private readiness resource; no business tool call."""

    def read_readiness(self, request: ReadinessResourceRequest) -> ReadinessResourceResponse: ...


class ToolPolicyPort(Protocol):
    """Deny-by-default allowlist boundary for tool names."""

    def permits(self, tool_name: ToolName) -> bool: ...
