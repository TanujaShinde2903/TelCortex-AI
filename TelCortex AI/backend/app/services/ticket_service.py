import logging
from datetime import datetime
from sqlalchemy import func
from app.extensions import db
from app.models.ticket import Ticket
from app.models.alert import Alert

logger = logging.getLogger(__name__)

AGENT_TEAM_MAP = {
    "fraud_detection": "fraud_team",
    "network_anomaly": "network_ops",
    "revenue_leakage": "revenue_assurance",
    "qos_monitor": "qos_team",
    "churn_prediction": "revenue_assurance",
    "customer_chatbot": "customer_care",
    "correlation_engine": "network_ops",
    "timeseries_analyzer": "network_ops",
}

SEVERITY_PRIORITY_MAP = {
    "critical": "P1",
    "high": "P2",
    "medium": "P3",
}


def _next_ticket_number() -> str:
    max_id = db.session.query(func.max(Ticket.id)).scalar() or 0
    return f"TKT-{max_id + 1:06d}"


def auto_create_ticket(alert: Alert) -> Ticket:
    team = AGENT_TEAM_MAP.get(alert.agent_type, "network_ops")
    priority = SEVERITY_PRIORITY_MAP.get(alert.severity, "P4")

    ticket = Ticket(
        alert_id=alert.id,
        ticket_number=_next_ticket_number(),
        title=alert.title[:200],
        description=alert.description or alert.title,
        assigned_team=team,
        priority=priority,
        status="open",
        operator_id=getattr(alert, "operator_id", None) or "default",
    )

    db.session.add(ticket)
    db.session.commit()

    logger.info("Auto-created ticket %s (P%s) for alert %d [%s]",
                ticket.ticket_number, priority, alert.id, alert.agent_type)
    return ticket


def auto_create_tickets_bulk(alerts: list[Alert]) -> list[Ticket]:
    """Create tickets for many alerts with a single commit.

    Avoids the per-alert commit + ``MAX(id)`` query pattern that becomes
    a serious bottleneck during large batch ingestion.
    """
    if not alerts:
        return []

    base_id = db.session.query(func.max(Ticket.id)).scalar() or 0
    tickets: list[Ticket] = []
    for offset, alert in enumerate(alerts, start=1):
        team = AGENT_TEAM_MAP.get(alert.agent_type, "network_ops")
        priority = SEVERITY_PRIORITY_MAP.get(alert.severity, "P4")
        tickets.append(Ticket(
            alert_id=alert.id,
            ticket_number=f"TKT-{base_id + offset:06d}",
            title=(alert.title or "")[:200],
            description=alert.description or alert.title or "",
            assigned_team=team,
            priority=priority,
            status="open",
            operator_id=getattr(alert, "operator_id", None) or "default",
        ))

    db.session.add_all(tickets)
    db.session.commit()
    logger.info("Auto-created %d tickets in bulk", len(tickets))
    return tickets


def resolve_ticket(ticket_id: int, notes: str = "", username: str = "operator") -> Ticket | None:
    from app.services.remediation_service import resolve_alert

    ticket = db.session.get(Ticket, ticket_id)
    if not ticket:
        return None

    ticket.status = "resolved"
    ticket.resolution_notes = notes
    ticket.resolved_at = datetime.utcnow()

    if ticket.alert:
        resolve_alert(
            ticket.alert,
            action_type="ticket_closed",
            username=username,
            auto=False,
            note=notes or f"Resolved via ticket close by {username}",
        )

    db.session.commit()
    return ticket


def get_tickets(page=1, per_page=50, status=None, team=None, priority=None, operator_id=None):
    query = Ticket.query.order_by(Ticket.created_at.desc())

    if operator_id and operator_id != "default":
        query = query.filter(Ticket.operator_id == operator_id)
    if status:
        query = query.filter(Ticket.status == status)
    if team:
        query = query.filter(Ticket.assigned_team == team)
    if priority:
        query = query.filter(Ticket.priority == priority)

    page = max(1, page)
    per_page = min(100, max(1, per_page))
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)

    return {
        "items": [t.to_dict() for t in pagination.items],
        "total": pagination.total,
        "page": pagination.page,
        "per_page": pagination.per_page,
        "pages": pagination.pages,
        "has_next": pagination.has_next,
        "has_prev": pagination.has_prev,
    }
