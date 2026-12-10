from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from .fallback import insufficient_evidence_output
from .resilience import ResilientGateway
from .trace import TraceWriter


def _money(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def _date(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def _intent(message: str) -> str:
    text = message.lower()
    if any(
        word in text
        for word in (
            "late",
            "promised date",
            "after the promised",
            "shipping",
            "package",
            "never received",
        )
    ):
        return "shipment"
    if any(
        word in text
        for word in (
            "twice",
            "double charge",
            "more than one charge",
            "payment",
            "amount taken",
            "charged more",
        )
    ):
        return "payment"
    if "refund" in text and any(
        word in text for word in ("where is", "received my refund", "refund status")
    ):
        return "refund"
    return "order"


async def solve_case(
    case: dict[str, Any], gateway: ResilientGateway, trace: TraceWriter
) -> dict[str, Any]:
    """Investigate one case using scoped evidence and observable specialist handoffs."""
    cid = case["case_id"]
    refs: list[str] = []
    seen: dict[str, dict[str, Any]] = {}

    async def ask(agent: str, tool: str, **arguments: str) -> dict[str, Any]:
        trace.emit(
            case_id=cid,
            event_type="task_assigned",
            actor="coordinator",
            target=agent,
            decision_code="REQUEST_" + tool.upper(),
        )
        evidence = await gateway.call(tool, case_id=cid, **arguments)
        ref = evidence["evidence_ref"]
        if ref not in refs:
            refs.append(ref)
        seen[ref] = evidence
        trace.emit(
            case_id=cid,
            event_type="tool_result_consumed",
            actor=agent,
            tool_name=tool,
            evidence_refs=[ref],
        )
        trace.emit(
            case_id=cid,
            event_type="handoff",
            actor=agent,
            target="coordinator",
            decision_code="EVIDENCE_RECEIVED",
            evidence_refs=[ref],
        )
        return evidence["data"]

    def finish(output: dict[str, Any]) -> dict[str, Any]:
        assessment = output["assessment"]
        financial = output["financial_resolution"]
        observed: dict[str, set[str]] = {
            "order_ids": set(),
            "item_ids": set(),
            "seller_ids": set(),
            "payment_references": set(),
            "shipment_ids": set(),
        }
        fields = {
            "order_id": "order_ids",
            "item_id": "item_ids",
            "seller_id": "seller_ids",
            "payment_reference": "payment_references",
            "shipment_id": "shipment_ids",
        }

        def collect(value: Any) -> None:
            if isinstance(value, dict):
                for key, item in value.items():
                    if key in fields and isinstance(item, str):
                        observed[fields[key]].add(item)
                    collect(item)
            elif isinstance(value, list):
                for item in value:
                    collect(item)

        for evidence in seen.values():
            collect(evidence["data"])
        total = sum(
            (_money(line["amount_brl"]) for line in financial["refund_lines"]), Decimal("0")
        )
        valid = (
            total == _money(financial["recommended_refund_brl"])
            and all(ref in seen for ref in output["evidence_refs"])
            and all(
                set(values) <= observed[field]
                for field, values in output["affected_entities"].items()
            )
            and 0 <= assessment["confidence"] <= 1
            and not (assessment["case_status"] == "no_action" and total != 0)
            and not (
                assessment["case_status"] == "action_required" and not output["resolution_actions"]
            )
            and not (assessment["primary_issue"] == "insufficient_evidence" and total != 0)
            and not (
                assessment["primary_issue"] == "insufficient_evidence"
                and assessment["confidence"] > 0.3
            )
        )
        if not valid:
            output = insufficient_evidence_output(
                cid, reason="VERIFICATION_FAILED", evidence_refs=refs
            )
        trace.emit(
            case_id=cid,
            event_type="verification_completed",
            actor="verifier",
            decision_code="PASS" if valid else "DOWNGRADED",
            evidence_refs=output["evidence_refs"],
        )
        return output

    ids = case.get("referenced_order_ids") or []
    if len(ids) != 1 or not isinstance(ids[0], str):
        return finish(insufficient_evidence_output(cid, reason="ORDER_UNRESOLVED"))
    oid = ids[0]
    order = await ask("order-agent", "get_order", order_id=oid)
    if order.get("found") is False:
        return finish(
            insufficient_evidence_output(cid, reason="ORDER_NOT_FOUND", evidence_refs=refs)
        )

    items_data = await ask("order-agent", "get_order_items", order_id=oid)
    items = items_data.get("items", [])
    intent = _intent(case.get("customer_message", ""))
    status = order.get("order_status", "")
    issue = "insufficient_evidence"
    cause = "INSUFFICIENT_EVIDENCE"
    party = "unknown"
    party_id = None
    amount = Decimal("0")
    entity_id: str | None = oid
    action = "ESCALATE_TO_MANUAL_REVIEW"
    case_status = "needs_investigation"
    confidence = 0.2
    payments: list[dict[str, Any]] = []
    shipment: dict[str, Any] = {}
    conflicts: list[dict[str, Any]] = []
    reason = "REFUND"

    # Existing refunds take precedence when the customer's question concerns a refund.
    if intent == "refund":
        refund_data = await ask("refund-agent", "get_refunds", order_id=oid)
        refunds = refund_data.get("refunds", [])
        if refunds:
            await ask("policy-agent", "get_policy", topic="refund_sla")
            refund = refunds[-1]
            if refund.get("status") == "failed":
                issue, cause, party = "refund_failed", "REFUND_FAILED", "payment_provider"
                amount = _money(refund.get("amount", 0))
                entity_id = refund.get("refund_id")
                reason, action, case_status, confidence = (
                    "REFUND_FAILED",
                    "REISSUE_REFUND",
                    "action_required",
                    0.9,
                )
            elif refund.get("status") == "pending":
                expected, received = (
                    _date(refund.get("expected_by")),
                    _date(case.get("received_at")),
                )
                if expected is not None and received is not None and received <= expected:
                    issue, cause, party = "refund_pending", "REFUND_PENDING", "payment_provider"
                    action, case_status, confidence = "INFORM_REFUND_STATUS", "no_action", 0.85

    if (
        issue == "insufficient_evidence"
        and status in ("canceled", "unavailable")
        and intent != "shipment"
    ):
        payment_data = await ask("payment-agent", "get_payments", order_id=oid)
        payments = [p for p in payment_data.get("payments", []) if p.get("status") == "captured"]
        if payments and (intent != "refund" or not refund_data.get("refunds")):
            await ask("policy-agent", "get_policy", topic="refund")
            amount = sum((_money(p["payment_value"]) for p in payments), Decimal("0"))
            issue = "canceled_order_paid" if status == "canceled" else "unavailable_order_paid"
            cause, party = issue.upper(), "platform"
            reason, action, case_status, confidence = (
                issue.upper(),
                "ISSUE_REFUND",
                "action_required",
                0.9,
            )

    elif issue == "insufficient_evidence" and intent == "payment":
        payment_data = await ask("payment-agent", "get_payments", order_id=oid)
        payments = [p for p in payment_data.get("payments", []) if p.get("status") == "captured"]
        await ask("policy-agent", "get_policy", topic="payments")
        if payments and items:
            captured = sum((_money(p["payment_value"]) for p in payments), Decimal("0"))
            due = sum(
                (_money(i["price"]) + _money(i["freight_value"]) for i in items), Decimal("0")
            )
            unique: set[tuple[str, Decimal]] = set()
            duplicate = Decimal("0")
            for p in payments:
                auth = p.get("authorization_id")
                key = (str(auth), _money(p["payment_value"]))
                if auth and key in unique:
                    duplicate += key[1]
                unique.add(key)
            if duplicate:
                issue, cause, party, amount = (
                    "duplicate_charge",
                    "DUPLICATE_CAPTURE",
                    "payment_provider",
                    duplicate,
                )
                reason, action, case_status, confidence = (
                    "DUPLICATE_CAPTURE",
                    "ISSUE_REFUND",
                    "action_required",
                    0.9,
                )
            elif captured > due:
                issue, cause, party, amount = (
                    "payment_mismatch",
                    "PAYMENT_MISMATCH",
                    "platform",
                    captured - due,
                )
                reason, action, case_status, confidence = (
                    "OVERCHARGE",
                    "ISSUE_REFUND",
                    "action_required",
                    0.9,
                )
            elif len(payments) > 1 and captured == due:
                issue, cause, party = "valid_split_payment", "VALID_SPLIT_PAYMENT", "customer"
                action, case_status, confidence = "EXPLAIN_SPLIT_PAYMENT", "no_action", 0.9

    elif issue == "insufficient_evidence" and intent == "shipment":
        shipment = await ask("shipment-agent", "get_shipment", order_id=oid)
        await ask("policy-agent", "get_policy", topic="late_delivery")
        delivered = _date(shipment.get("delivered_at"))
        order_delivered = _date(order.get("order_delivered_customer_date"))
        estimated = _date(order.get("order_estimated_delivery_date"))
        if delivered and order_delivered and delivered != order_delivered:
            await ask("policy-agent", "get_policy", topic="data_sources")
            conflicts.append(
                {
                    "field": "delivered_at",
                    "sources": ["order", "shipment"],
                    "selected_source": "shipment",
                    "resolution_code": "CARRIER_AUTHORITATIVE",
                }
            )
        if delivered and estimated:
            if delivered.date() <= estimated.date():
                issue, cause, party = "unsupported_claim", "DELIVERY_ON_TIME", "customer"
                action, case_status, confidence = "EXPLAIN_DELIVERY", "no_action", 0.9
            else:
                handoff = _date(shipment.get("handed_to_carrier_at"))
                limits = [_date(i.get("shipping_limit_date")) for i in items]
                if handoff and limits and all(limits):
                    late_seller = handoff > max(limits)
                    issue = "late_delivery_seller" if late_seller else "late_delivery_logistics"
                    cause = issue.upper()
                    party = "seller" if late_seller else "logistics_provider"
                    party_id = (
                        items[0].get("seller_id")
                        if late_seller and len({i.get("seller_id") for i in items}) == 1
                        else shipment.get("carrier_id")
                        if not late_seller
                        else None
                    )
                    amount = sum((_money(i["freight_value"]) for i in items), Decimal("0"))
                    reason, action, case_status, confidence = (
                        "LATE_DELIVERY",
                        "ISSUE_REFUND",
                        "action_required",
                        0.9,
                    )

    output = {
        "schema_version": "day24-l3a-output-v2",
        "case_id": cid,
        "assessment": {
            "primary_issue": issue,
            "case_status": case_status,
            "confidence": confidence,
        },
        "affected_entities": {
            "order_ids": [oid],
            "item_ids": list(dict.fromkeys(i["item_id"] for i in items if i.get("item_id"))),
            "seller_ids": list(dict.fromkeys(i["seller_id"] for i in items if i.get("seller_id"))),
            "payment_references": list(
                dict.fromkeys(
                    p["payment_reference"] for p in payments if p.get("payment_reference")
                )
            ),
            "shipment_ids": [shipment["shipment_id"]] if shipment.get("shipment_id") else [],
        },
        "root_cause_analysis": {
            "ranked_causes": [{"cause_code": cause, "rank": 1}],
            "responsible_parties": [{"party_type": party, "party_id": party_id}],
        },
        "evidence_refs": refs,
        "data_conflicts": conflicts,
        "financial_resolution": {
            "currency": "BRL",
            "recommended_refund_brl": float(amount),
            "refund_lines": [
                {"reason_code": reason, "amount_brl": float(amount), "entity_id": entity_id}
            ]
            if amount > 0
            else [],
        },
        "resolution_actions": [action],
    }
    try:
        return finish(output)
    except (InvalidOperation, ValueError, TypeError):
        return finish(
            insufficient_evidence_output(cid, reason="INVALID_RESULT", evidence_refs=refs)
        )
