"""
retention_email_service - Personalized retention email campaign pipeline.

Flow:
    1. generate_campaign()  - reads churn score ? maps offer ? LLM email ? saves RetentionCampaign
    2. approve / reject     - manager decision
    3. send_campaign()      - SMTP send via NotificationService
    4. record_feedback()    - outcome fed back for model improvement signals
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from typing import Optional

from app.extensions import db
from app.models.retention_campaign import RetentionCampaign

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------- #
# Offer catalogue - one entry per ML retention_action code                     #
# --------------------------------------------------------------------------- #

_OFFER_CATALOGUE: dict[str, dict] = {
    "offer_discount": {
        "strategy_title": "Exclusive Loyalty Discount",
        "strategy_detail": (
            "Offer a 20% discount on the customer's current monthly plan for 3 months, "
            "with no contract extension required. Highlight savings in rupees."
        ),
        "offer_details": {
            "type": "discount",
            "discount_pct": 20,
            "duration_months": 3,
            "icon": "??",
            "headline": "20% off your plan - 3 months on us",
            "benefits": [
                "20% off current monthly plan",
                "No contract extension required",
                "Savings applied from next billing cycle",
                "Can be combined with existing add-ons",
            ],
        },
    },
    "priority_support": {
        "strategy_title": "Dedicated Priority Support",
        "strategy_detail": (
            "Assign a dedicated account manager and upgrade to 24/7 priority support "
            "queue. Promise sub-1-hour resolution SLA for all issues."
        ),
        "offer_details": {
            "type": "support_upgrade",
            "icon": "??",
            "headline": "Your personal account manager - starting today",
            "benefits": [
                "Dedicated account manager assigned",
                "24/7 priority support hotline",
                "Sub-1-hour issue resolution guarantee",
                "Monthly service review calls",
            ],
        },
    },
    "loyalty_bonus": {
        "strategy_title": "Loyalty Reward Bonus",
        "strategy_detail": (
            "Grant 5 GB free data and 100 free minutes every month for the next 2 months "
            "as a thank-you for their loyalty. No action required from the customer."
        ),
        "offer_details": {
            "type": "loyalty_bonus",
            "icon": "??",
            "headline": "A thank-you gift - just for being with us",
            "benefits": [
                "5 GB free data - added instantly",
                "100 free minutes per month",
                "Valid for 2 months automatically",
                "No activation or coupon needed",
            ],
        },
    },
    "network_improvement": {
        "strategy_title": "Network Quality Guarantee",
        "strategy_detail": (
            "Acknowledge the network issues detected on their account and commit to a "
            "30-day quality improvement programme. Offer ?200 bill credit as goodwill."
        ),
        "offer_details": {
            "type": "network_guarantee",
            "credit_inr": 200,
            "icon": "??",
            "headline": "We've heard you - network improvement + ?200 credit",
            "benefits": [
                "?200 bill credit applied this cycle",
                "Dedicated network quality improvement for your area",
                "Monthly signal quality report sent to you",
                "Escalation path if issues persist",
            ],
        },
    },
    "plan_upgrade": {
        "strategy_title": "Complimentary Plan Upgrade",
        "strategy_detail": (
            "Offer a free upgrade to the next higher plan tier for 6 months at the "
            "customer's current price, letting them experience premium features risk-free."
        ),
        "offer_details": {
            "type": "plan_upgrade",
            "duration_months": 6,
            "icon": "??",
            "headline": "Upgrade - same price, more everything",
            "benefits": [
                "Next-tier plan at your current price",
                "Valid for 6 months with no commitment",
                "2? data, more minutes, roaming included",
                "Downgrade anytime - no penalty",
            ],
        },
    },
    "monitor": {
        "strategy_title": "Personal Retention Check-In",
        "strategy_detail": (
            "Reach out personally to understand the customer's experience and concerns. "
            "Offer a free consultation call with a retention specialist."
        ),
        "offer_details": {
            "type": "personal_outreach",
            "icon": "??",
            "headline": "We'd love to hear from you",
            "benefits": [
                "Free 30-minute consultation with a retention specialist",
                "Personalised plan review",
                "Custom offer based on your feedback",
                "Priority callback - no hold times",
            ],
        },
    },
}

_DEFAULT_OFFER = _OFFER_CATALOGUE["monitor"]

# --------------------------------------------------------------------------- #
# LLM email generation                                                         #
# --------------------------------------------------------------------------- #

_EMAIL_SYSTEM_PROMPT = (
    "You are a senior telecom customer-retention copywriter. "
    "Write warm, concise, personalized retention emails that feel human - "
    "not sales-y. Use the customer's situation to make them feel heard and valued."
)


def _build_email_prompt(subscriber_id: str, risk_tier: str, primary_reason: str,
                         offer: dict, churn_prob: float) -> str:
    benefits_text = "\n".join(f"  ? {b}" for b in offer["offer_details"].get("benefits", []))
    return (
        f"Write a personalized retention email for a telecom customer.\n\n"
        f"CUSTOMER CONTEXT:\n"
        f"  Customer ID   : {subscriber_id}\n"
        f"  Churn risk    : {risk_tier.upper()} ({churn_prob*100:.0f}% probability)\n"
        f"  Primary issue : {primary_reason}\n\n"
        f"OFFER TO PRESENT:\n"
        f"  Title   : {offer['strategy_title']}\n"
        f"  Headline: {offer['offer_details'].get('headline', '')}\n"
        f"  Benefits:\n{benefits_text}\n\n"
        "INSTRUCTIONS:\n"
        "  - Address the customer by their ID in a friendly way\n"
        "  - Acknowledge their specific issue subtly without being clinical\n"
        "  - Present the offer naturally and compellingly\n"
        "  - Keep to 150-200 words in the body\n"
        "  - Tone: warm, genuine, not pushy\n"
        "  - End with a clear single call-to-action\n\n"
        "Return ONLY valid JSON with exactly these keys:\n"
        '{\n'
        '  "subject": "email subject line",\n'
        '  "greeting": "Dear [Customer],",\n'
        '  "body": "email body paragraphs - plain text, no HTML tags",\n'
        '  "cta": "call-to-action button text",\n'
        '  "sign_off": "sign-off line"\n'
        '}'
    )


def _generate_email_via_llm(subscriber_id: str, risk_tier: str, primary_reason: str,
                              offer: dict, churn_prob: float) -> Optional[dict]:
    """Call the configured LLM to generate email content. Returns parsed dict or None."""
    try:
        from flask import current_app
        from app.services.llm.provider_factory import get_llm_provider

        provider = get_llm_provider(dict(current_app.config))
        prompt = _build_email_prompt(subscriber_id, risk_tier, primary_reason, offer, churn_prob)
        raw = provider.generate(_EMAIL_SYSTEM_PROMPT, prompt)

        raw = raw.strip()
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end > start:
            return json.loads(raw[start:end + 1])
    except Exception as exc:
        logger.warning("[RETENTION_EMAIL] LLM email generation failed: %s", exc)
    return None


def _fallback_email(subscriber_id: str, offer: dict) -> dict:
    """Template-based fallback when LLM is unavailable."""
    title = offer["strategy_title"]
    headline = offer["offer_details"].get("headline", title)
    benefits = offer["offer_details"].get("benefits", [])
    benefits_text = "\n".join(f"? {b}" for b in benefits)

    return {
        "subject": f"A special offer just for you, {subscriber_id} - from TelConnect",
        "greeting": f"Dear Valued Customer ({subscriber_id}),",
        "body": (
            f"We truly value your loyalty and want to make sure you're getting the "
            f"best possible experience with us.\n\n"
            f"We have a special offer for you:\n\n"
            f"{headline}\n\n"
            f"{benefits_text}\n\n"
            f"This offer is exclusively for you and expires in 7 days. "
            f"We'd love for you to stay with us and experience the difference."
        ),
        "cta": "Claim Your Offer Now",
        "sign_off": "With appreciation,\nThe TelConnect Retention Team",
    }


def _build_html_email(subscriber_id: str, content: dict, offer: dict) -> str:
    """Render the email content dict into a polished HTML email."""
    icon = offer["offer_details"].get("icon", "??")
    benefits = offer["offer_details"].get("benefits", [])
    benefits_html = "".join(
        f'<li style="margin:6px 0;color:#374151;">{b}</li>'
        for b in benefits
    )
    cta = content.get("cta", "Claim Offer")
    body_html = content.get("body", "").replace("\n\n", "</p><p>").replace("\n", "<br>")

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>{content.get('subject','')}</title></head>
<body style="margin:0;padding:0;background:#f3f4f6;font-family:Arial,Helvetica,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#f3f4f6;padding:32px 16px;">
  <tr><td align="center">
    <table width="600" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:12px;overflow:hidden;box-shadow:0 4px 24px rgba(0,0,0,0.08);">
      <!-- Header -->
      <tr>
        <td style="background:linear-gradient(135deg,#0f172a 0%,#1e293b 100%);padding:32px 40px;text-align:center;">
          <div style="font-size:32px;margin-bottom:8px;">{icon}</div>
          <h1 style="margin:0;color:#ffffff;font-size:22px;font-weight:700;letter-spacing:-0.3px;">
            TelConnect
          </h1>
          <p style="margin:6px 0 0;color:#94a3b8;font-size:13px;">Customer Retention Team</p>
        </td>
      </tr>
      <!-- Body -->
      <tr>
        <td style="padding:36px 40px;">
          <p style="margin:0 0 20px;font-size:16px;color:#111827;font-weight:600;">
            {content.get('greeting','')}
          </p>
          <p style="margin:0 0 20px;font-size:15px;color:#374151;line-height:1.7;">
            {body_html}
          </p>
          <!-- Offer box -->
          <div style="background:#f0fdf4;border:1px solid #bbf7d0;border-radius:8px;padding:20px 24px;margin:24px 0;">
            <h3 style="margin:0 0 12px;font-size:15px;color:#166534;font-weight:700;">
              What&apos;s included for you:
            </h3>
            <ul style="margin:0;padding-left:18px;list-style:none;">
              {benefits_html}
            </ul>
          </div>
          <!-- CTA -->
          <div style="text-align:center;margin:28px 0;">
            <a href="#" style="display:inline-block;background:linear-gradient(135deg,#0ea5e9,#0284c7);color:#ffffff;
               padding:14px 36px;border-radius:8px;text-decoration:none;font-weight:700;font-size:15px;
               letter-spacing:0.2px;box-shadow:0 4px 12px rgba(14,165,233,0.35);">
              {cta}
            </a>
          </div>
          <p style="margin:0;font-size:13px;color:#6b7280;text-align:center;">
            This offer is valid for 7 days and is exclusively available to you.
          </p>
        </td>
      </tr>
      <!-- Sign-off -->
      <tr>
        <td style="padding:0 40px 32px;">
          <p style="margin:0;font-size:14px;color:#374151;line-height:1.6;white-space:pre-line;">
            {content.get('sign_off','')}
          </p>
        </td>
      </tr>
      <!-- Footer -->
      <tr>
        <td style="background:#f8fafc;border-top:1px solid #e2e8f0;padding:20px 40px;text-align:center;">
          <p style="margin:0;font-size:11px;color:#94a3b8;line-height:1.6;">
            This email was sent to {subscriber_id} as part of our customer retention programme.<br>
            TelConnect ? Customer Retention Team ? Powered by TelCortex AI
          </p>
        </td>
      </tr>
    </table>
  </td></tr>
</table>
</body></html>"""


# --------------------------------------------------------------------------- #
# Public API                                                                   #
# --------------------------------------------------------------------------- #

def generate_campaign(
    subscriber_id: str,
    operator_id: str,
    subscriber_email: Optional[str] = None,
) -> RetentionCampaign:
    """
    Generate a retention campaign for a single subscriber.
    Reads their churn score, picks the right offer, generates a personalised
    email via LLM (with template fallback), and persists the campaign.
    """
    from app.models.churn_ml_models import SubscriberChurnScore
    from app.services.churn_intelligence_service import humanise_feature

    # Skip if a pending/approved campaign already exists for this subscriber
    existing = RetentionCampaign.query.filter_by(
        subscriber_id=subscriber_id,
        operator_id=operator_id,
    ).filter(RetentionCampaign.status.in_(["pending", "approved"])).first()
    if existing:
        logger.info("[RETENTION] campaign already exists for %s - skipping", subscriber_id)
        return existing

    # Fetch churn score
    score = SubscriberChurnScore.query.filter_by(
        subscriber_id=subscriber_id, operator_id=operator_id
    ).first()

    churn_prob = float(score.churn_probability if score else 0.5)
    risk_tier = (score.risk_tier if score else "high") or "high"
    action_code = (score.retention_action if score else "monitor") or "monitor"

    # Primary churn reason from top SHAP driver
    primary_reason = "General service concerns"
    if score and score.shap_top_drivers:
        top = score.shap_top_drivers[0] if score.shap_top_drivers else {}
        primary_reason = humanise_feature(top.get("feature", ""))

    offer = _OFFER_CATALOGUE.get(action_code, _DEFAULT_OFFER)

    # Generate email content
    t0 = time.perf_counter()
    llm_content = _generate_email_via_llm(subscriber_id, risk_tier, primary_reason, offer, churn_prob)
    if llm_content:
        logger.info("[RETENTION] LLM email generated for %s in %.0fms",
                    subscriber_id, (time.perf_counter() - t0) * 1000)
    else:
        llm_content = _fallback_email(subscriber_id, offer)
        logger.info("[RETENTION] fallback email used for %s", subscriber_id)

    email_html = _build_html_email(subscriber_id, llm_content, offer)

    campaign = RetentionCampaign(
        subscriber_id=subscriber_id,
        operator_id=operator_id,
        subscriber_email=subscriber_email,
        churn_probability=churn_prob,
        risk_tier=risk_tier,
        retention_action=action_code,
        primary_reason=primary_reason,
        strategy_title=offer["strategy_title"],
        strategy_detail=offer["strategy_detail"],
        offer_details=offer["offer_details"],
        email_subject=llm_content.get("subject", f"A special offer for you - {subscriber_id}"),
        email_body=email_html,
        status="pending",
    )
    db.session.add(campaign)
    db.session.commit()
    logger.info("[RETENTION] campaign %d created for %s (action=%s)", campaign.id, subscriber_id, action_code)
    return campaign


def generate_bulk_campaigns(operator_id: str, limit: int = 50) -> dict:
    """Generate campaigns for all high-risk subscribers without a pending campaign."""
    from app.models.churn_ml_models import SubscriberChurnScore

    limit = max(1, min(limit, 200))

    # When operator_id is "default" query across all operators;
    # otherwise restrict to the specific operator.
    q = SubscriberChurnScore.query.filter(
        SubscriberChurnScore.risk_tier.in_(["high", "critical"])
    )
    if operator_id and operator_id != "default":
        q = q.filter(SubscriberChurnScore.operator_id == operator_id)

    rows = q.order_by(SubscriberChurnScore.churn_probability.desc()).limit(limit).all()

    created = 0
    skipped = 0
    errors = 0

    for row in rows:
        sid = row.subscriber_id
        op = row.operator_id or "default"
        # Use the actual operator_id from the score row so campaigns are correctly bucketed
        target_op = op if operator_id == "default" else operator_id
        try:
            before_count = RetentionCampaign.query.filter_by(
                subscriber_id=sid, operator_id=target_op
            ).filter(RetentionCampaign.status.in_(["pending", "approved"])).count()
            if before_count == 0:
                generate_campaign(sid, target_op)
                created += 1
            else:
                skipped += 1
        except Exception as exc:
            logger.warning("[RETENTION] bulk generate failed for %s: %s", sid, exc)
            errors += 1

    total_pending = RetentionCampaign.query.filter(
        RetentionCampaign.status == "pending"
    ).count()
    return {
        "attempted": len(rows),
        "created": created,
        "skipped": skipped,
        "errors": errors,
        "total_pending": total_pending,
    }


def list_campaigns(
    operator_id: str,
    status: Optional[str] = None,
    page: int = 1,
    per_page: int = 20,
) -> dict:
    q = RetentionCampaign.query
    if operator_id and operator_id != "default":
        q = q.filter(RetentionCampaign.operator_id == operator_id)
    if status:
        q = q.filter(RetentionCampaign.status == status)
    q = q.order_by(RetentionCampaign.created_at.desc())

    total = q.count()
    items = q.offset((page - 1) * per_page).limit(per_page).all()
    pages = (total + per_page - 1) // per_page if per_page else 1

    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": pages,
        "items": [c.to_dict() for c in items],
    }


def get_campaign(campaign_id: int) -> Optional[RetentionCampaign]:
    return RetentionCampaign.query.get(campaign_id)


def approve_campaign(campaign_id: int, manager_notes: str = "") -> RetentionCampaign:
    camp = RetentionCampaign.query.get_or_404(campaign_id)
    camp.status = "approved"
    camp.manager_notes = manager_notes
    camp.reviewed_at = datetime.utcnow()
    db.session.commit()
    logger.info("[RETENTION] campaign %d approved", campaign_id)
    return camp


def reject_campaign(campaign_id: int, manager_notes: str = "") -> RetentionCampaign:
    camp = RetentionCampaign.query.get_or_404(campaign_id)
    camp.status = "rejected"
    camp.manager_notes = manager_notes
    camp.reviewed_at = datetime.utcnow()
    db.session.commit()
    logger.info("[RETENTION] campaign %d rejected", campaign_id)
    return camp


def edit_campaign(campaign_id: int, email_subject: Optional[str] = None,
                   email_body: Optional[str] = None, manager_notes: Optional[str] = None) -> RetentionCampaign:
    camp = RetentionCampaign.query.get_or_404(campaign_id)
    if email_subject is not None:
        camp.email_subject = email_subject
    if email_body is not None:
        camp.email_body = email_body
    if manager_notes is not None:
        camp.manager_notes = manager_notes
    db.session.commit()
    return camp


def send_campaign(campaign_id: int, recipient_email: Optional[str] = None) -> dict:
    """Send the approved campaign email via SMTP."""
    from app.services.notification_service import notification_service

    camp = RetentionCampaign.query.get_or_404(campaign_id)
    if camp.status not in ("approved", "pending"):
        return {"success": False, "reason": f"Campaign is in '{camp.status}' state - cannot send."}

    to_email = recipient_email or camp.subscriber_email
    if not to_email:
        # Mark sent without actual email (SMTP not configured or no email)
        camp.status = "sent"
        camp.sent_at = datetime.utcnow()
        db.session.commit()
        return {"success": True, "note": "Marked as sent (no recipient email configured)"}

    sent = notification_service.send_email(
        to=[to_email],
        subject=camp.email_subject or "A special offer from TelConnect",
        body_html=camp.email_body or "",
    )

    camp.status = "sent"
    camp.sent_at = datetime.utcnow()
    camp.subscriber_email = to_email
    db.session.commit()

    logger.info("[RETENTION] campaign %d sent to %s (smtp=%s)", campaign_id, to_email, sent)
    return {"success": True, "email": to_email, "smtp_queued": sent}


def record_feedback(campaign_id: int, feedback: str, notes: str = "") -> RetentionCampaign:
    """
    Record the outcome of a sent campaign.
    feedback: offer_accepted | retained | churned | no_response
    """
    camp = RetentionCampaign.query.get_or_404(campaign_id)
    camp.feedback = feedback
    camp.feedback_notes = notes
    camp.feedback_at = datetime.utcnow()
    db.session.commit()
    logger.info("[RETENTION] feedback '%s' recorded for campaign %d", feedback, campaign_id)
    return camp


def get_campaign_stats(operator_id: str) -> dict:
    """Summary stats for the approval dashboard header."""
    from sqlalchemy import func

    base = db.session.query(
        RetentionCampaign.status,
        func.count().label("cnt"),
    )
    if operator_id and operator_id != "default":
        base = base.filter(RetentionCampaign.operator_id == operator_id)

    rows = base.group_by(RetentionCampaign.status).all()
    stats: dict[str, int] = {"pending": 0, "approved": 0, "rejected": 0, "sent": 0, "total": 0}
    for status, cnt in rows:
        if status in stats:
            stats[status] = int(cnt)
        stats["total"] += int(cnt)

    # Feedback breakdown for sent campaigns
    fb_base = db.session.query(
        RetentionCampaign.feedback,
        func.count().label("cnt"),
    ).filter(RetentionCampaign.feedback.isnot(None))
    if operator_id and operator_id != "default":
        fb_base = fb_base.filter(RetentionCampaign.operator_id == operator_id)

    feedback_rows = fb_base.group_by(RetentionCampaign.feedback).all()
    stats["feedback"] = {fb: int(cnt) for fb, cnt in feedback_rows}

    return stats
