import json
import re
import uuid
import logging
import time
from collections import defaultdict
from datetime import datetime

import httpx
from flask import current_app
from sqlalchemy import func

from app.extensions import db
from app.models.subscriber_profile import SubscriberProfile
from app.models.sim_card import SIMCard
from app.models.network_metric import NetworkMetric
from app.models.alert import Alert
from app.models.ticket import Ticket
from app.models.cdr import CDRRecord

logger = logging.getLogger(__name__)

_sessions: dict[str, list[dict]] = defaultdict(list)
MAX_HISTORY = 10

# Per-session SIM flow: collect MSISDN before answering SIM-specific requests
_session_sim_state: dict[str, dict] = {}

INTENT_PATTERNS = [
    (r"(balance|bill|charge|payment|how much|owe|due)", "check_balance"),
    (r"(usage|data\s*usage|minute|call\s*log|how\s*much.*used)", "check_usage"),
    (r"(problem|issue|not\s*working|slow|drop|bad|complaint|report)", "report_issue"),
    (r"(plan|package|tariff|subscription|upgrade|downgrade|recharge)", "plan_info"),
    (r"(network|signal|coverage|tower|connect|internet\s*down)", "network_status"),
    (r"(agent|human|person|speak|talk|representative|escalat)", "speak_to_agent"),
    # SIM — specific patterns first (order matters)
    (
        r"\b(block|lost|stolen|suspend|disable|hotline)\b.*\b(sim|line|number|phone|msisdn)\b|"
        r"\b(sim|line)\b.*\b(block|lost|stolen|suspend|disable)\b",
        "sim_block",
    ),
    (
        r"\b(order|request|get|buy|want|need|convert\s+to)\b.*\be[\s-]?sim\b|"
        r"\be[\s-]?sim\b.*\b(order|request|activation|activate|get)\b",
        "sim_esim",
    ),
    (
        r"\b(check|status|verify|is)\b.*\b(sim|line|iccid|msisdn)\b|"
        r"\b(sim|line)\b.*\b(status|active|working|okay|ok)\b|"
        r"\bsim\s+status\b",
        "sim_status",
    ),
    (r"\b(sim|esim|iccid|msisdn|activate\s+sim|replace\s+sim|new\s+sim|sim\s+card)\b", "sim_help"),
]

_CUSTOMER_SYSTEM_PROMPT = """You are TelCortex, a friendly and helpful AI customer service assistant for a telecom company.
You help subscribers with their account, usage, billing, network issues, and general questions.

Subscriber profile:
{profile}

SIM / line record (when identified):
{sim_snapshot}

Network status in subscriber's area:
{network}

Active issues for this subscriber:
{issues}

Guidelines:
- Be conversational, empathetic, and concise
- Use the subscriber data above to personalize your responses
- If the subscriber has active alerts or tickets, proactively mention them
- For billing questions, reference their actual usage data
- For network issues, reference actual tower health data
- If you cannot resolve the issue, suggest escalating to a human agent
- NEVER fabricate data — only use what's provided above
- Keep responses under 200 words
- Use markdown formatting for readability
- CRITICAL: For ANY question about SIM status, SIM blocking, eSIM, or SIM card management:
  If the subscriber profile says "Guest user" or no MSISDN is available in the SIM record,
  you MUST ask for their mobile number (MSISDN) before answering. Do NOT answer SIM questions
  without a verified mobile number. Respond with something like:
  "To help with your SIM request, I need your mobile number. Please share your MSISDN (e.g. 9876543210)."

Respond with valid JSON:
{{"message": "your response text (markdown)", "intent": "detected_intent", "suggested_actions": ["action1", "action2"]}}}"""


SIM_INTENTS = frozenset({"sim_block", "sim_esim", "sim_status", "sim_help"})


def _get_sim_state(session_id: str) -> dict:
    return _session_sim_state.setdefault(
        session_id,
        {"step": "idle", "pending_intent": None, "verified_subscriber_id": None, "verified_msisdn": None},
    )


def _format_sim_line(sim: SIMCard | None) -> str:
    if not sim:
        return "No matching SIM record in our system."
    parts = [
        f"- **MSISDN:** {sim.msisdn or 'N/A'}",
        f"- **ICCID:** {sim.iccid}",
        f"- **Type:** {sim.sim_type}",
        f"- **Status:** **{sim.status}**",
    ]
    if sim.subscriber_id:
        parts.append(f"- **Subscriber ID:** {sim.subscriber_id}")
    if sim.blocked_at:
        parts.append(f"- **Blocked at:** {sim.blocked_at.isoformat()} ({sim.blocked_reason or 'no reason stored'})")
    return "\n".join(parts)


def _find_sim_by_phone(raw: str) -> SIMCard | None:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) < 10:
        return None
    tail = digits[-10:]
    candidates: list[str] = []
    t = raw.strip().replace(" ", "")
    if t:
        candidates.append(t)
    candidates.extend([digits, tail, f"+91{tail}", f"91{tail}"])
    seen: set[str] = set()
    for c in candidates:
        if not c or c in seen:
            continue
        seen.add(c)
        row = SIMCard.query.filter_by(msisdn=c).first()
        if row:
            return row
    return (
        SIMCard.query.filter(SIMCard.msisdn.isnot(None))
        .filter(SIMCard.msisdn.endswith(tail))
        .first()
    )


def _extract_phone_candidate(message: str) -> str | None:
    trimmed = (message or "").strip()
    # First: try to extract a phone number from anywhere in the message
    # Handles "check 9876543210", "status for +91 98765 43210", etc.
    phone_match = re.search(r"(\+?91[\s-]?)?[6-9]\d{9}", re.sub(r"\s+", "", trimmed))
    if phone_match:
        return phone_match.group()
    digits = re.sub(r"\D", "", trimmed)
    if len(digits) >= 10:
        return trimmed
    return None


def _sample_demo_msisdns(limit: int = 3) -> list[str]:
    """Return a few real MSISDNs from the DB to help users pick one in demo mode."""
    rows = (
        SIMCard.query
        .filter(SIMCard.msisdn.isnot(None))
        .limit(limit)
        .all()
    )
    return [r.msisdn for r in rows if r.msisdn]


def _intent_label(intent: str | None) -> str:
    return {
        "sim_block": "blocking your SIM",
        "sim_esim": "eSIM",
        "sim_status": "SIM status",
        "sim_help": "SIM help",
    }.get(intent or "", "SIM help")


def _ask_phone_for_intent(intent: str) -> str:
    """Deterministic copy — never rely on the LLM to paraphrase this step."""
    if intent == "sim_status":
        return (
            "To check your **SIM status**, I need your mobile number. "
            "Please type the **MSISDN** (e.g. **9876543210**)."
        )
    if intent == "sim_block":
        return (
            "To **block or suspend** your SIM, I need the **mobile number (MSISDN)** for that line.\n\n"
            "Please type the number (e.g. **9876543210** or **+91 98765 43210**)."
        )
    if intent == "sim_esim":
        return (
            "To help with **eSIM**, I need the **mobile number (MSISDN)** for that line.\n\n"
            "Please type the number (e.g. **9876543210**)."
        )
    return (
        "For **SIM help**, I need the **mobile number (MSISDN)** for that line.\n\n"
        "Please type the number (e.g. **9876543210**)."
    )


def _has_resolvable_sim_line(session_id: str, subscriber_id: str | None, message: str) -> bool:
    """True if we can answer SIM questions from DB without asking for MSISDN again."""
    st = _session_sim_state.get(session_id) or {}
    if st.get("verified_msisdn"):
        return True
    sid = (subscriber_id or "").strip() or (st.get("verified_subscriber_id") or "").strip()
    if sid and SIMCard.query.filter_by(subscriber_id=sid).first():
        return True
    phone = _extract_phone_candidate(message)
    if phone and _find_sim_by_phone(phone):
        return True
    return False


def _build_sim_intent_reply(intent: str, sim: SIMCard, profile: SubscriberProfile | None) -> str:
    sim_lines = _format_sim_line(sim)
    label = profile.subscriber_id if profile else (sim.subscriber_id or "this line")

    if intent == "sim_status":
        return (
            f"Here's what I found for **{sim.msisdn or sim.iccid}** ({label}):\n\n"
            f"{sim_lines}\n\n"
            "If anything looks wrong (for example an unexpected **blocked** status), use **Escalate** and our team will verify."
        )
    if intent == "sim_block":
        return (
            f"**SIM block request** for **{sim.msisdn or 'this line'}**:\n\n"
            f"{sim_lines}\n\n"
            "**Important:** Permanent blocks and lost-device hotlines are completed after identity verification. "
            "Use **Escalate** if you need this processed urgently by an agent."
        )
    if intent == "sim_esim":
        return (
            f"**eSIM** for **{sim.msisdn or 'this line'}**:\n\n"
            f"{sim_lines}\n\n"
            f"Current SIM type: **{sim.sim_type}**. "
            "If you're moving to eSIM, we'll issue a QR profile after verification. "
            "Use **Escalate** or ask to **speak to an agent** to schedule activation."
        )
    return (
        f"**SIM / line overview** for **{sim.msisdn or sim.iccid}** ({label}):\n\n"
        f"{sim_lines}\n\n"
        "You can ask for **status**, **block**, or **eSIM** for this number in plain language."
    )


def _try_sim_intent_flow(session_id: str, message: str, subscriber_id: str | None) -> dict | None:
    """SIM multi-turn: ask for MSISDN, then answer with DB-backed SIM row. Returns None to use normal LLM/rule path."""
    if not session_id:
        return None
    state = _get_sim_state(session_id)
    effective_sub = (subscriber_id or "").strip() or (state.get("verified_subscriber_id") or "").strip() or None

    low = message.lower().strip()

    # ── Phase 1: We are waiting for a phone number ────────────────────────────
    if state.get("step") == "awaiting_phone":
        if low in ("cancel", "never mind", "nevermind", "stop", "no thanks", "no"):
            state["step"] = "idle"
            state["pending_intent"] = None
            return {
                "message": "Okay — I've cancelled that request. What else can I help you with?",
                "intent": "general_faq",
                "suggested_actions": _get_suggestions("general_faq"),
            }
        raw_phone = _extract_phone_candidate(message)
        if not raw_phone:
            return {
                "message": (
                    "I still need a **valid mobile number** (at least 10 digits) to look up your SIM.\n\n"
                    f"You wanted help with **{_intent_label(state.get('pending_intent'))}** — please reply with the MSISDN, or type **cancel**."
                ),
                "intent": "sim_collect_phone",
                "suggested_actions": ["Cancel"],
            }
        sim = _find_sim_by_phone(raw_phone)
        pending = state.get("pending_intent") or "sim_status"
        if not sim:
            demos = _sample_demo_msisdns(3)
            hint = ""
            if demos:
                hint = "\n\nIn this demo system, some available numbers are: **" + "**, **".join(demos) + "**"
            state["step"] = "awaiting_phone"
            state["pending_intent"] = pending
            return {
                "message": (
                    "I couldn't find a SIM record for **" + raw_phone + "** in our system.\n\n"
                    "Double-check the digits and try again, or use **Escalate** so our team can locate your account."
                    + hint
                ),
                "intent": "sim_not_found",
                "suggested_actions": ["Try another number", "Escalate to agent", "Cancel"],
            }
        state["step"] = "idle"
        state["pending_intent"] = None
        state["verified_msisdn"] = sim.msisdn
        if sim.subscriber_id:
            state["verified_subscriber_id"] = sim.subscriber_id
        prof = (
            SubscriberProfile.query.filter_by(subscriber_id=sim.subscriber_id).first()
            if sim.subscriber_id
            else None
        )
        return {
            "message": _build_sim_intent_reply(pending, sim, prof),
            "intent": pending,
            "suggested_actions": _get_suggestions(pending),
        }

    # ── Phase 2: New SIM intent detected ─────────────────────────────────────
    intent = _detect_intent(message)
    if intent not in SIM_INTENTS:
        return None

    # Check if the user already has a verified MSISDN this session
    verified_msisdn = state.get("verified_msisdn")
    if verified_msisdn and not effective_sub:
        # Re-use previously verified number
        sim = _find_sim_by_phone(verified_msisdn)
        if sim:
            prof = (
                SubscriberProfile.query.filter_by(subscriber_id=sim.subscriber_id).first()
                if sim.subscriber_id else None
            )
            return {
                "message": _build_sim_intent_reply(intent, sim, prof),
                "intent": intent,
                "suggested_actions": _get_suggestions(intent),
            }

    # Try to extract a phone number from this very message (one-shot: "check SIM 9876543210")
    if not effective_sub:
        inline_phone = _extract_phone_candidate(message)
        if inline_phone:
            sim = _find_sim_by_phone(inline_phone)
            if sim:
                state["verified_msisdn"] = sim.msisdn
                if sim.subscriber_id:
                    state["verified_subscriber_id"] = sim.subscriber_id
                prof = (
                    SubscriberProfile.query.filter_by(subscriber_id=sim.subscriber_id).first()
                    if sim.subscriber_id else None
                )
                return {
                    "message": _build_sim_intent_reply(intent, sim, prof),
                    "intent": intent,
                    "suggested_actions": _get_suggestions(intent),
                }

    # No subscriber identified — ask for phone number
    if not effective_sub:
        state["step"] = "awaiting_phone"
        state["pending_intent"] = intent
        return {
            "message": _ask_phone_for_intent(intent),
            "intent": intent,
            "suggested_actions": ["Cancel"],
        }

    return None


def _build_chat_context(subscriber_id: str | None, session_id: str) -> dict:
    """Subscriber + network + issues + SIM snapshot for prompts and rule-based replies."""
    state = _session_sim_state.get(session_id) or {}
    sid = (subscriber_id or "").strip() or (state.get("verified_subscriber_id") or "").strip()
    if sid:
        ctx = _get_subscriber_context(sid)
        sim = SIMCard.query.filter_by(subscriber_id=sid).first()
    else:
        ctx = {
            "profile": "Guest user — no subscriber ID provided.",
            "network": "N/A",
            "issues": "None",
        }
        sim = None
    ctx["sim_snapshot"] = _format_sim_line(sim) if sim else "No SIM on file for this subscriber (or guest — provide MSISDN for SIM requests)."
    return ctx


def _get_subscriber_context(subscriber_id: str) -> dict:
    profile = SubscriberProfile.query.filter_by(subscriber_id=subscriber_id).first()
    if not profile:
        return {"profile": "No subscriber profile found.", "network": "N/A", "issues": "None"}

    profile_text = (
        f"ID: {profile.subscriber_id}\n"
        f"Total calls: {profile.total_calls}, SMS: {profile.total_sms}, Data sessions: {profile.total_data_sessions}\n"
        f"Avg call duration: {profile.avg_call_duration:.0f}s, Avg billing: ${profile.avg_billing_amount:.2f}\n"
        f"Call quality: {profile.avg_quality_score:.1f}/5, Signal: {profile.avg_signal_strength:.0f}dBm\n"
        f"Drop rate: {profile.dropped_call_ratio:.1%}, International ratio: {profile.international_call_ratio:.1%}\n"
        f"Risk score: {profile.risk_score_avg:.1f}, Anomaly flags: {profile.anomaly_count}\n"
        f"Last active: {profile.last_seen.strftime('%Y-%m-%d %H:%M') if profile.last_seen else 'N/A'}"
    )

    towers = profile.frequent_towers or []
    network_text = "No tower data available."
    if towers:
        metrics = (
            db.session.query(
                NetworkMetric.cell_tower_id,
                func.avg(NetworkMetric.avg_signal_strength).label("signal"),
                func.avg(NetworkMetric.dropped_call_rate).label("drop_rate"),
                func.avg(NetworkMetric.avg_call_quality).label("quality"),
            )
            .filter(NetworkMetric.cell_tower_id.in_(towers[:3]))
            .group_by(NetworkMetric.cell_tower_id)
            .all()
        )
        if metrics:
            lines = []
            for m in metrics:
                status = "Degraded" if m.signal < -90 else ("Fair" if m.signal < -80 else "Good")
                lines.append(
                    f"Tower {m.cell_tower_id}: signal {m.signal:.0f}dBm, "
                    f"quality {m.quality:.1f}/5, drop rate {m.drop_rate * 100:.1f}% [{status}]"
                )
            network_text = "\n".join(lines)

    active_alerts = (
        Alert.query
        .join(CDRRecord, Alert.cdr_id == CDRRecord.id, isouter=True)
        .filter(Alert.is_resolved == False)  # noqa: E712
        .limit(5)
        .all()
    )
    relevant = [a for a in active_alerts if a.cdr_id]
    issues_text = "No active issues." if not relevant else "\n".join(
        f"- [{a.severity.upper()}] {a.title}" for a in relevant[:3]
    )

    return {"profile": profile_text, "network": network_text, "issues": issues_text}


def _detect_intent(message: str) -> str:
    msg_lower = message.lower()
    for pattern, intent in INTENT_PATTERNS:
        if re.search(pattern, msg_lower):
            return intent
    return "general_faq"


def _llm_chat(session_id: str, message: str, context: dict) -> dict:
    api_key = current_app.config.get("GROQ_API_KEY", "")
    if not api_key:
        return _rule_based_response(message, context)

    system_msg = _CUSTOMER_SYSTEM_PROMPT.format(**context)

    messages = [{"role": "system", "content": system_msg}]
    for entry in _sessions[session_id][-MAX_HISTORY:]:
        messages.append({"role": entry["role"], "content": entry["content"]})
    messages.append({"role": "user", "content": message})

    client = httpx.Client(timeout=30.0)
    try:
        response = client.post(
            current_app.config["GROQ_API_URL"],
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": current_app.config["GROQ_MODEL"],
                "messages": messages,
                "temperature": 0.4,
                "max_tokens": 800,
                "response_format": {"type": "json_object"},
            },
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        result = json.loads(content)
        result.setdefault("message", "I'm here to help! Could you rephrase that?")
        result.setdefault("intent", _detect_intent(message))
        result.setdefault("suggested_actions", [])
        return result
    except Exception as e:
        logger.warning("Chatbot LLM failed, using rule-based: %s", e)
        return _rule_based_response(message, context)
    finally:
        client.close()


def _rule_based_response(message: str, context: dict) -> dict:
    intent = _detect_intent(message)

    responses = {
        "check_balance": (
            "Here's what I can see from your account:\n\n"
            f"{context['profile']}\n\n"
            "For detailed billing, please check your account portal or I can escalate to billing support."
        ),
        "check_usage": (
            "Here's your recent usage summary:\n\n"
            f"{context['profile']}\n\n"
            "Would you like more details about a specific period?"
        ),
        "report_issue": (
            "I'm sorry you're experiencing issues. Let me check your network status:\n\n"
            f"**Network in your area:**\n{context['network']}\n\n"
            f"**Active issues:**\n{context['issues']}\n\n"
            "Would you like me to escalate this to our technical team?"
        ),
        "plan_info": (
            "I can help with plan information! Based on your usage patterns, "
            "I can see your current activity level. For plan changes or upgrades, "
            "I'd recommend speaking with our plans team. Shall I connect you?"
        ),
        "network_status": (
            "Here's the current network status in your area:\n\n"
            f"{context['network']}\n\n"
            "If you're experiencing persistent issues, I can create a support ticket for you."
        ),
        "speak_to_agent": (
            "I'll connect you with a human agent right away. "
            "You can click the **Escalate to Agent** button below, "
            "and a support ticket will be created with your issue details."
        ),
        "sim_status": (
            "**SIM / line status**\n\n"
            f"{context.get('sim_snapshot', 'N/A')}\n\n"
            "To check a specific line, please share the **mobile number (MSISDN)**."
        ),
        "sim_block": (
            "**SIM block / lost line**\n\n"
            f"{context.get('sim_snapshot', 'N/A')}\n\n"
            "To block a specific line, share the **mobile number (MSISDN)** or use **Escalate** for urgent requests."
        ),
        "sim_esim": (
            "**eSIM request**\n\n"
            f"{context.get('sim_snapshot', 'N/A')}\n\n"
            "To process an eSIM for a specific line, share the **mobile number (MSISDN)** or use **Escalate**."
        ),
        "sim_help": (
            "**SIM help**\n\n"
            f"{context.get('sim_snapshot', 'N/A')}\n\n"
            "Share your **mobile number (MSISDN)** and I can check status, block, or order eSIM for that line."
        ),
        "general_faq": (
            "I'm TelCortex, your AI assistant! I can help with:\n\n"
            "- **Balance & Billing** — Check charges and payments\n"
            "- **Usage** — View your call, SMS, and data usage\n"
            "- **Network Issues** — Check coverage and report problems\n"
            "- **Plans** — Get info about available plans\n"
            "- **SIM Management** — Activation, blocking, eSIM\n\n"
            "What would you like help with?"
        ),
    }

    return {
        "message": responses.get(intent, responses["general_faq"]),
        "intent": intent,
        "suggested_actions": _get_suggestions(intent),
    }


def _get_suggestions(intent: str) -> list[str]:
    suggestions_map = {
        "check_balance": ["View detailed billing", "Report billing issue", "Speak to agent"],
        "check_usage": ["Check data usage", "View call history", "Change plan"],
        "report_issue": ["Escalate to agent", "Check network status", "View active tickets"],
        "plan_info": ["Compare plans", "Upgrade plan", "Speak to agent"],
        "network_status": ["Report issue", "Check tower status", "Escalate to agent"],
        "speak_to_agent": ["Create support ticket", "Call customer care"],
        "sim_status": ["Block SIM", "Order eSIM", "Network status"],
        "sim_block": ["Check SIM status", "Escalate to agent", "Speak to agent"],
        "sim_esim": ["Check SIM status", "Escalate to agent", "Speak to agent"],
        "sim_help": ["Check SIM status", "Block SIM", "Order eSIM"],
        "sim_collect_phone": ["Cancel"],
        "sim_not_found": ["Try another number", "Escalate to agent"],
        "general_faq": ["Check balance", "Report an issue", "Network status", "Speak to agent"],
    }
    return suggestions_map.get(intent, suggestions_map["general_faq"])


def send_message(session_id: str, message: str, subscriber_id: str = None) -> dict:
    if not session_id:
        session_id = f"chat-{uuid.uuid4().hex[:12]}"

    _sessions[session_id].append({"role": "user", "content": message, "timestamp": time.time()})

    sim_result = _try_sim_intent_flow(session_id, message, subscriber_id)
    if sim_result:
        result = sim_result
    else:
        intent = _detect_intent(message)
        # Never let the LLM handle SIM intents without a resolvable line — Groq often
        # ignores system-prompt guardrails and returns generic marketing copy.
        if intent in SIM_INTENTS and not _has_resolvable_sim_line(session_id, subscriber_id, message):
            st = _get_sim_state(session_id)
            st["step"] = "awaiting_phone"
            st["pending_intent"] = intent
            result = {
                "message": _ask_phone_for_intent(intent),
                "intent": intent,
                "suggested_actions": ["Cancel"],
            }
        else:
            context = _build_chat_context(subscriber_id, session_id)
            result = _llm_chat(session_id, message, context)

    _sessions[session_id].append({
        "role": "assistant",
        "content": result["message"],
        "timestamp": time.time(),
    })

    if len(_sessions[session_id]) > MAX_HISTORY * 2:
        _sessions[session_id] = _sessions[session_id][-MAX_HISTORY * 2:]

    return {
        "session_id": session_id,
        "message": result["message"],
        "intent": result.get("intent", "general_faq"),
        "suggested_actions": result.get("suggested_actions", []),
        "timestamp": datetime.utcnow().isoformat(),
    }


def get_history(session_id: str) -> list[dict]:
    return [
        {"role": e["role"], "content": e["content"], "timestamp": e.get("timestamp")}
        for e in _sessions.get(session_id, [])
    ]


def escalate_to_agent(session_id: str, subscriber_id: str = None, issue_summary: str = "") -> dict:
    from app.services.ticket_service import auto_create_ticket

    history = _sessions.get(session_id, [])
    conversation = "\n".join(
        f"{'Customer' if e['role'] == 'user' else 'Bot'}: {e['content']}"
        for e in history[-6:]
    )

    description = f"Customer escalation from chatbot.\n\nSummary: {issue_summary or 'No summary provided'}\n\nConversation:\n{conversation}"

    st = _session_sim_state.get(session_id) or {}
    meta = {
        "session_id": session_id,
        "subscriber_id": subscriber_id or st.get("verified_subscriber_id"),
        "verified_msisdn": st.get("verified_msisdn"),
        "source": "chatbot",
    }

    alert = Alert(
        agent_type="customer_chatbot",
        severity="medium",
        title=f"Customer escalation: {issue_summary[:100] or 'Chat support request'}",
        description=description,
        metadata_json=meta,
    )
    db.session.add(alert)
    db.session.commit()

    ticket = auto_create_ticket(alert)

    return {
        "ticket_id": ticket.id,
        "ticket_number": ticket.ticket_number,
        "message": f"Your support ticket **{ticket.ticket_number}** has been created. Our team will contact you shortly.",
    }
