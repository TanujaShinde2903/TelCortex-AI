import logging
import random
from datetime import datetime, timedelta

from sqlalchemy import func

from app.extensions import db, socketio
from app.models.field_dispatch import FieldDispatch
from app.models.action import Action

logger = logging.getLogger(__name__)

DISPATCH_ACTION_TYPES = {"schedule_maintenance", "reroute_traffic"}

TECHNICIAN_POOL = [
    {"id": "TECH-001", "name": "Carlos Rivera",   "email": "carlos.rivera@telconnect.in"},
    {"id": "TECH-002", "name": "Priya Sharma",    "email": "priya.sharma@telconnect.in"},
    {"id": "TECH-003", "name": "James Mitchell",  "email": "james.mitchell@telconnect.in"},
    {"id": "TECH-004", "name": "Sarah Chen",      "email": "sarah.chen@telconnect.in"},
    {"id": "TECH-005", "name": "Ahmed Hassan",    "email": "ahmed.hassan@telconnect.in"},
    {"id": "TECH-006", "name": "Maria Santos",    "email": "maria.santos@telconnect.in"},
    {"id": "TECH-007", "name": "David Kim",       "email": "david.kim@telconnect.in"},
    {"id": "TECH-008", "name": "Elena Volkov",    "email": "elena.volkov@telconnect.in"},
]

# Quick lookup by technician ID
_TECH_BY_ID = {t["id"]: t for t in TECHNICIAN_POOL}

ACTION_TO_DISPATCH_TYPE = {
    "schedule_maintenance": "maintenance",
    "reroute_traffic": "emergency_repair",
}

ACTION_TO_PRIORITY = {
    "schedule_maintenance": "P3",
    "reroute_traffic": "P1",
}

# Resolution checklist per dispatch type
_RESOLUTION_STEPS = {
    "maintenance": [
        "Inspect all physical connections and antenna mounts",
        "Run diagnostics on base station hardware",
        "Check and clean cooling systems / filters",
        "Verify power supply and backup batteries",
        "Update firmware if version is outdated",
        "Log all findings in the field service report",
    ],
    "emergency_repair": [
        "Assess the fault immediately on arrival",
        "Isolate faulty components to prevent wider outage",
        "Restore primary traffic path or activate redundant link",
        "Notify NOC team as soon as the link is restored",
        "Replace or temporarily bypass the faulty unit",
        "Run signal quality test and confirm stable KPIs before leaving",
    ],
    "inspection": [
        "Perform visual inspection of tower and equipment",
        "Check signal strength and coverage metrics",
        "Verify all alarms are cleared in the NMS",
        "Document and photograph any physical damage",
        "Submit inspection report within 2 hours of completion",
    ],
}

_PRIORITY_COLOURS = {"P1": "#dc2626", "P2": "#ea580c", "P3": "#ca8a04"}
_SEVERITY_COLOURS = {"critical": "#dc2626", "high": "#ea580c", "medium": "#ca8a04", "low": "#16a34a"}
_AGENT_LABELS = {
    "fraud_detection": "Fraud Detection",
    "network_anomaly": "Network Anomaly",
    "revenue_leakage": "Revenue Leakage",
    "qos_monitor": "QoS Monitor",
    "churn_prediction": "Churn Prediction",
}


def _build_dispatch_email_html(dispatch: "FieldDispatch", alert=None, action=None) -> str:
    """Build a polished HTML dispatch briefing email for the technician."""
    steps = _RESOLUTION_STEPS.get(dispatch.dispatch_type, _RESOLUTION_STEPS["inspection"])
    steps_html = "".join(
        f'<li style="margin:6px 0;color:#374151;font-size:14px;">'
        f'<span style="color:#0284c7;font-weight:700;">Step {i+1}.</span> {step}</li>'
        for i, step in enumerate(steps)
    )

    priority = dispatch.priority or "P3"
    p_colour = _PRIORITY_COLOURS.get(priority, "#ca8a04")
    dispatch_type_label = dispatch.dispatch_type.replace("_", " ").title()

    alert_section = ""
    if alert:
        sev_colour = _SEVERITY_COLOURS.get((alert.severity or "medium").lower(), "#ca8a04")
        agent_label = _AGENT_LABELS.get(alert.agent_type, alert.agent_type or "System")
        ts = alert.created_at.strftime("%d %b %Y, %H:%M UTC") if alert.created_at else "N/A"
        alert_section = f"""
        <div style="background:#fef2f2;border-left:4px solid {sev_colour};border-radius:4px;padding:16px 20px;margin:20px 0;">
          <p style="margin:0 0 8px;font-size:12px;font-weight:700;color:{sev_colour};text-transform:uppercase;letter-spacing:0.5px;">
            {alert.severity.upper()} Alert - {agent_label}
          </p>
          <p style="margin:0 0 6px;font-size:15px;font-weight:700;color:#111827;">{alert.title}</p>
          <p style="margin:0 0 10px;font-size:13px;color:#374151;line-height:1.6;">{alert.description}</p>
          <p style="margin:0;font-size:11px;color:#9ca3af;">Alert ID: #{alert.id} &nbsp;|&nbsp; Raised: {ts}</p>
        </div>"""

    eta = dispatch.estimated_arrival.strftime("%d %b %Y at %H:%M UTC") if dispatch.estimated_arrival else "ASAP"
    created = dispatch.created_at.strftime("%d %b %Y, %H:%M UTC") if dispatch.created_at else "N/A"

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>Dispatch Briefing - {dispatch.dispatch_type}</title></head>
<body style="margin:0;padding:0;background:#f3f4f6;font-family:Arial,Helvetica,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#f3f4f6;padding:32px 16px;">
  <tr><td align="center">
    <table width="620" cellpadding="0" cellspacing="0"
           style="background:#ffffff;border-radius:12px;overflow:hidden;box-shadow:0 4px 24px rgba(0,0,0,0.08);">
      <!-- Header -->
      <tr>
        <td style="background:linear-gradient(135deg,#0f172a 0%,#1e3a5f 100%);padding:28px 36px;">
          <table width="100%" cellpadding="0" cellspacing="0">
            <tr>
              <td>
                <p style="margin:0 0 4px;font-size:11px;color:#94a3b8;letter-spacing:1px;text-transform:uppercase;">
                  TelConnect NOC - Field Operations
                </p>
                <h1 style="margin:0;color:#ffffff;font-size:20px;font-weight:700;">
                  Dispatch Briefing
                </h1>
                <p style="margin:6px 0 0;color:#7dd3fc;font-size:13px;">
                  {dispatch_type_label} | Dispatch #{dispatch.id}
                </p>
              </td>
              <td align="right">
                <span style="display:inline-block;background:{p_colour};color:#ffffff;
                  padding:8px 16px;border-radius:20px;font-size:13px;font-weight:700;
                  letter-spacing:0.5px;">{priority}</span>
              </td>
            </tr>
          </table>
        </td>
      </tr>

      <!-- Greeting -->
      <tr>
        <td style="padding:28px 36px 0;">
          <p style="margin:0 0 6px;font-size:16px;color:#111827;font-weight:600;">
            Hello {dispatch.technician_name},
          </p>
          <p style="margin:0;font-size:14px;color:#374151;line-height:1.7;">
            You have been dispatched for a <strong>{dispatch_type_label}</strong> task.
            Please review the details below and proceed to the site immediately.
          </p>
        </td>
      </tr>

      <!-- Dispatch Info -->
      <tr>
        <td style="padding:20px 36px 0;">
          <table width="100%" cellpadding="0" cellspacing="0"
                 style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;overflow:hidden;">
            <tr style="background:#f1f5f9;">
              <td colspan="2" style="padding:10px 16px;font-size:11px;font-weight:700;
                color:#64748b;text-transform:uppercase;letter-spacing:0.5px;">
                Assignment Details
              </td>
            </tr>
            <tr>
              <td style="padding:10px 16px;font-size:13px;color:#6b7280;width:40%;border-top:1px solid #e2e8f0;">Technician ID</td>
              <td style="padding:10px 16px;font-size:13px;color:#111827;font-weight:600;border-top:1px solid #e2e8f0;">{dispatch.technician_id}</td>
            </tr>
            <tr style="background:#f8fafc;">
              <td style="padding:10px 16px;font-size:13px;color:#6b7280;border-top:1px solid #e2e8f0;">Tower / Site</td>
              <td style="padding:10px 16px;font-size:13px;color:#111827;font-weight:600;border-top:1px solid #e2e8f0;">{dispatch.tower_id or "See alert details"}</td>
            </tr>
            <tr>
              <td style="padding:10px 16px;font-size:13px;color:#6b7280;border-top:1px solid #e2e8f0;">Task Type</td>
              <td style="padding:10px 16px;font-size:13px;color:#111827;font-weight:600;border-top:1px solid #e2e8f0;">{dispatch_type_label}</td>
            </tr>
            <tr style="background:#f8fafc;">
              <td style="padding:10px 16px;font-size:13px;color:#6b7280;border-top:1px solid #e2e8f0;">Priority</td>
              <td style="padding:10px 16px;border-top:1px solid #e2e8f0;">
                <span style="background:{p_colour};color:#fff;padding:3px 10px;border-radius:10px;font-size:12px;font-weight:700;">{priority}</span>
              </td>
            </tr>
            <tr>
              <td style="padding:10px 16px;font-size:13px;color:#6b7280;border-top:1px solid #e2e8f0;">Dispatched At</td>
              <td style="padding:10px 16px;font-size:13px;color:#111827;font-weight:600;border-top:1px solid #e2e8f0;">{created}</td>
            </tr>
            <tr style="background:#f8fafc;">
              <td style="padding:10px 16px;font-size:13px;color:#6b7280;border-top:1px solid #e2e8f0;">Expected On-Site By</td>
              <td style="padding:10px 16px;font-size:13px;color:#0284c7;font-weight:700;border-top:1px solid #e2e8f0;">{eta}</td>
            </tr>
          </table>
        </td>
      </tr>

      <!-- Alert section -->
      {"<tr><td style='padding:0 36px;'>" + alert_section + "</td></tr>" if alert_section else ""}

      <!-- Resolution Steps -->
      <tr>
        <td style="padding:20px 36px 0;">
          <p style="margin:0 0 12px;font-size:14px;font-weight:700;color:#111827;">
            Resolution Checklist
          </p>
          <ol style="margin:0;padding-left:20px;list-style:none;">
            {steps_html}
          </ol>
        </td>
      </tr>

      <!-- CTA -->
      <tr>
        <td style="padding:24px 36px;">
          <p style="margin:0 0 8px;font-size:13px;color:#6b7280;">
            Update your dispatch status as you progress so the NOC team can track resolution in real-time.
          </p>
          <p style="margin:0;font-size:13px;color:#374151;font-weight:600;">
            NOC Hotline: +91-1800-TEL-NOC &nbsp;|&nbsp; Dispatch ID: #{dispatch.id}
          </p>
        </td>
      </tr>

      <!-- Footer -->
      <tr>
        <td style="background:#f8fafc;border-top:1px solid #e2e8f0;padding:16px 36px;text-align:center;">
          <p style="margin:0;font-size:11px;color:#94a3b8;line-height:1.6;">
            This dispatch was auto-generated by TelCortex AI - Field Operations Module.<br>
            For support contact noc@telconnect.in
          </p>
        </td>
      </tr>
    </table>
  </td></tr>
</table>
</body></html>"""


def send_dispatch_email(dispatch: "FieldDispatch") -> bool:
    """
    Send a dispatch briefing email to the assigned technician.
    Returns True if the email was queued, False if SMTP is not configured.
    """
    from datetime import datetime as _dt
    from app.services.notification_service import notification_service
    from app.models.alert import Alert

    email = dispatch.technician_email
    if not email:
        tech = _TECH_BY_ID.get(dispatch.technician_id)
        email = tech["email"] if tech else None

    if not email:
        logger.warning("[DISPATCH_EMAIL] no email for technician %s", dispatch.technician_id)
        return False

    # Load linked alert through action relationship
    alert = None
    action = None
    if dispatch.action_id:
        from app.models.action import Action as _Action
        action = db.session.get(_Action, dispatch.action_id)
        if action and action.alert_id:
            alert = db.session.get(Alert, action.alert_id)

    subject = (
        f"[{dispatch.priority}] Dispatch #{dispatch.id} - "
        f"{dispatch.dispatch_type.replace('_', ' ').title()} at {dispatch.tower_id or 'Site'}"
    )
    body_html = _build_dispatch_email_html(dispatch, alert=alert, action=action)

    sent = notification_service.send_email(
        to=[email],
        subject=subject,
        body_html=body_html,
    )

    if sent:
        dispatch.technician_email = email
        dispatch.email_sent_at = _dt.utcnow()
        db.session.commit()
        logger.info("[DISPATCH_EMAIL] briefing sent to %s for dispatch #%d", email, dispatch.id)
    else:
        logger.info(
            "[DISPATCH_EMAIL] SMTP not configured - email skipped for dispatch #%d "
            "(would send to %s)", dispatch.id, email
        )

    return sent


def auto_dispatch(action: Action) -> FieldDispatch | None:
    if action.action_type not in DISPATCH_ACTION_TYPES:
        return None

    details = action.details or {}
    tower_id = details.get("tower_id")
    if not tower_id and action.alert:
        tower_id = (action.alert.metadata_json or {}).get("tower_id")

    available = [t for t in TECHNICIAN_POOL if not _is_busy(t["id"])]
    if not available:
        available = TECHNICIAN_POOL
    tech = random.choice(available)

    op_dispatch = (
        getattr(action, "operator_id", None)
        or (getattr(action.alert, "operator_id", None) if action.alert else None)
        or "default"
    )

    dispatch = FieldDispatch(
        action_id=action.id,
        technician_name=tech["name"],
        technician_id=tech["id"],
        tower_id=tower_id,
        dispatch_type=ACTION_TO_DISPATCH_TYPE.get(action.action_type, "inspection"),
        status="dispatched",
        priority=ACTION_TO_PRIORITY.get(action.action_type, "P3"),
        estimated_arrival=datetime.utcnow() + timedelta(minutes=random.randint(15, 90)),
        operator_id=op_dispatch,
    )
    db.session.add(dispatch)
    db.session.commit()

    socketio.emit("dispatch_event", {
        "type": "dispatch_created",
        "dispatch": dispatch.to_dict(),
    })

    logger.info(
        "Auto-dispatched %s (%s) to tower %s for action %d",
        tech["name"], dispatch.dispatch_type, tower_id, action.id,
    )
    # Email is intentionally NOT auto-sent here.
    # The NOC manager reviews the dispatch on the Field Dispatch page
    # and clicks "Notify" to send the briefing after confirming.
    return dispatch


def _is_busy(technician_id: str) -> bool:
    active = FieldDispatch.query.filter(
        FieldDispatch.technician_id == technician_id,
        FieldDispatch.status.in_(["dispatched", "en_route", "on_site"]),
    ).count()
    return active > 0


def get_dispatches(status=None, tower_id=None, page=1, per_page=50, operator_id=None):
    query = FieldDispatch.query.order_by(FieldDispatch.created_at.desc())

    if operator_id and operator_id != "default":
        query = query.filter(FieldDispatch.operator_id == operator_id)
    if status:
        query = query.filter(FieldDispatch.status == status)
    if tower_id:
        query = query.filter(FieldDispatch.tower_id == tower_id)

    page = max(1, page)
    per_page = min(100, max(1, per_page))
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)

    return {
        "items": [d.to_dict() for d in pagination.items],
        "total": pagination.total,
        "page": pagination.page,
        "per_page": pagination.per_page,
        "pages": pagination.pages,
        "has_next": pagination.has_next,
        "has_prev": pagination.has_prev,
    }


def update_dispatch_status(dispatch_id: int, new_status: str, notes: str = "") -> tuple:
    dispatch = db.session.get(FieldDispatch, dispatch_id)
    if not dispatch:
        return None, "Dispatch not found"

    valid = {"dispatched", "en_route", "on_site", "completed", "cancelled"}
    if new_status not in valid:
        return None, f"Invalid status. Must be one of: {', '.join(sorted(valid))}"

    dispatch.status = new_status

    if new_status == "on_site" and not dispatch.actual_arrival:
        dispatch.actual_arrival = datetime.utcnow()
    elif new_status == "completed":
        dispatch.completed_at = datetime.utcnow()
        if notes:
            dispatch.completion_notes = notes
    elif new_status == "cancelled":
        if notes:
            dispatch.completion_notes = notes

    db.session.commit()

    socketio.emit("dispatch_event", {
        "type": "dispatch_updated",
        "dispatch": dispatch.to_dict(),
    })

    return dispatch, None


def get_dispatch_summary() -> dict:
    by_status = dict(
        db.session.query(FieldDispatch.status, func.count(FieldDispatch.id))
        .group_by(FieldDispatch.status)
        .all()
    )

    by_type = dict(
        db.session.query(FieldDispatch.dispatch_type, func.count(FieldDispatch.id))
        .group_by(FieldDispatch.dispatch_type)
        .all()
    )

    completed = FieldDispatch.query.filter_by(status="completed").filter(
        FieldDispatch.completed_at.isnot(None),
        FieldDispatch.created_at.isnot(None),
    ).all()

    avg_resolution_minutes = 0
    if completed:
        deltas = [(d.completed_at - d.created_at).total_seconds() / 60 for d in completed]
        avg_resolution_minutes = round(sum(deltas) / len(deltas), 1)

    active = sum(v for k, v in by_status.items() if k in ("dispatched", "en_route", "on_site"))
    total = FieldDispatch.query.count()

    return {
        "total": total,
        "active": active,
        "by_status": by_status,
        "by_type": by_type,
        "avg_resolution_minutes": avg_resolution_minutes,
        "technicians_busy": _count_busy_techs(),
        "technicians_total": len(TECHNICIAN_POOL),
    }


def _count_busy_techs() -> int:
    busy = (
        db.session.query(FieldDispatch.technician_id)
        .filter(FieldDispatch.status.in_(["dispatched", "en_route", "on_site"]))
        .distinct()
        .count()
    )
    return busy


def get_dispatches_for_tower(tower_id: str) -> list[dict]:
    active = FieldDispatch.query.filter(
        FieldDispatch.tower_id == tower_id,
        FieldDispatch.status.in_(["dispatched", "en_route", "on_site"]),
    ).order_by(FieldDispatch.created_at.desc()).all()
    return [d.to_dict() for d in active]
