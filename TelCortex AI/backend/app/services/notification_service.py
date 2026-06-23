import smtplib
import logging
import threading
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime

import httpx
from flask import current_app

logger = logging.getLogger(__name__)

AGENT_LABELS = {
    "fraud_detection": "Fraud Detection",
    "network_anomaly": "Network Anomaly",
    "revenue_leakage": "Revenue Leakage",
    "qos_monitor": "QoS Monitor",
    "churn_prediction": "Churn Prediction",
}

SEVERITY_COLORS = {
    "critical": "#dc2626",
    "high": "#ea580c",
    "medium": "#ca8a04",
    "low": "#16a34a",
}


class NotificationService:

    def _get_config(self, key, default=""):
        try:
            return current_app.config.get(key, default)
        except RuntimeError:
            return default

    def _is_enabled(self) -> bool:
        return str(self._get_config("NOTIFICATION_ENABLED", "false")).lower() in ("true", "1", "yes")

    # ── Email ────────────────────────────────────────────────────────────

    def send_email(self, to: list[str], subject: str, body_html: str):
        host = self._get_config("SMTP_HOST")
        port = int(self._get_config("SMTP_PORT", "587") or "587")
        user = self._get_config("SMTP_USER", "")
        password = self._get_config("SMTP_PASSWORD", "")
        from_addr = self._get_config("SMTP_FROM", "") or user

        if not host:
            logger.debug("Email skipped — SMTP_HOST not configured")
            return False

        if not from_addr:
            logger.debug("Email skipped — neither SMTP_FROM nor SMTP_USER is set")
            return False

        def _send():
            try:
                msg = MIMEMultipart("alternative")
                msg["Subject"] = subject
                msg["From"] = from_addr
                msg["To"] = ", ".join(to)
                msg.attach(MIMEText(body_html, "html"))

                with smtplib.SMTP(host, port, timeout=10) as server:
                    server.ehlo()
                    # Only attempt TLS + login when credentials are provided
                    # (port 25 internal relays typically don't use TLS or auth)
                    if user and password:
                        try:
                            server.starttls()
                            server.ehlo()
                        except smtplib.SMTPException:
                            pass  # relay doesn't support STARTTLS — continue plain
                        server.login(user, password)
                    server.sendmail(from_addr, to, msg.as_string())

                logger.info("Email sent to %s: %s", to, subject)
            except Exception:
                logger.exception("Email send failed to %s", to)

        threading.Thread(target=_send, daemon=True).start()
        return True

    # ── Slack ────────────────────────────────────────────────────────────

    def send_slack(self, webhook_url: str, message: dict):
        if not webhook_url:
            logger.debug("Slack skipped — no webhook URL")
            return False

        def _send():
            try:
                resp = httpx.post(webhook_url, json=message, timeout=10)
                if resp.status_code == 200:
                    logger.info("Slack notification sent")
                else:
                    logger.warning("Slack returned %d: %s", resp.status_code, resp.text[:200])
            except Exception:
                logger.exception("Slack send failed")

        threading.Thread(target=_send, daemon=True).start()
        return True

    # ── Generic Webhook ──────────────────────────────────────────────────

    def send_webhook(self, url: str, payload: dict):
        if not url:
            logger.debug("Webhook skipped — no URL configured")
            return False

        def _send():
            try:
                resp = httpx.post(url, json=payload, timeout=10)
                logger.info("Webhook POST %s → %d", url, resp.status_code)
            except Exception:
                logger.exception("Webhook send failed to %s", url)

        threading.Thread(target=_send, daemon=True).start()
        return True

    # ── Message formatters ───────────────────────────────────────────────

    def _format_email_html(self, alert) -> str:
        agent = AGENT_LABELS.get(alert.agent_type, alert.agent_type)
        color = SEVERITY_COLORS.get(alert.severity, "#6b7280")
        ts = alert.created_at.strftime("%Y-%m-%d %H:%M UTC") if alert.created_at else "N/A"

        return f"""
        <div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto">
          <div style="background:{color};color:#fff;padding:16px 20px;border-radius:8px 8px 0 0">
            <h2 style="margin:0;font-size:18px">
              TelCortex AI Alert — {alert.severity.upper()}
            </h2>
          </div>
          <div style="border:1px solid #e5e7eb;border-top:none;padding:20px;border-radius:0 0 8px 8px">
            <p style="margin:0 0 12px"><strong>Agent:</strong> {agent}</p>
            <p style="margin:0 0 12px"><strong>Title:</strong> {alert.title}</p>
            <p style="margin:0 0 12px"><strong>CDR ID:</strong> {alert.cdr_id or 'N/A'}</p>
            <p style="margin:0 0 12px"><strong>Time:</strong> {ts}</p>
            <div style="background:#f9fafb;padding:12px;border-radius:6px;margin:12px 0">
              <p style="margin:0 0 6px;font-weight:600">Details:</p>
              <pre style="white-space:pre-wrap;font-size:13px;margin:0">{alert.description}</pre>
            </div>
            <p style="color:#9ca3af;font-size:12px;margin:16px 0 0">
              Sent by TelCortex AI Multi-Agent Intelligence System
            </p>
          </div>
        </div>
        """

    def _format_slack_blocks(self, alert) -> dict:
        agent = AGENT_LABELS.get(alert.agent_type, alert.agent_type)
        color = SEVERITY_COLORS.get(alert.severity, "#6b7280")
        desc = (alert.description or "")[:300]

        return {
            "attachments": [{
                "color": color,
                "blocks": [
                    {
                        "type": "header",
                        "text": {"type": "plain_text", "text": f"🚨 {alert.severity.upper()} Alert — {agent}"}
                    },
                    {
                        "type": "section",
                        "fields": [
                            {"type": "mrkdwn", "text": f"*Title:*\n{alert.title[:100]}"},
                            {"type": "mrkdwn", "text": f"*Severity:*\n{alert.severity.upper()}"},
                            {"type": "mrkdwn", "text": f"*Agent:*\n{agent}"},
                            {"type": "mrkdwn", "text": f"*CDR:*\n#{alert.cdr_id or 'N/A'}"},
                        ]
                    },
                    {
                        "type": "section",
                        "text": {"type": "mrkdwn", "text": f"```{desc}```"}
                    },
                ]
            }]
        }

    def _format_webhook_payload(self, alert) -> dict:
        return {
            "source": "TelCortex-ai",
            "event": "alert",
            "timestamp": datetime.utcnow().isoformat(),
            "alert": alert.to_dict(),
            "severity": alert.severity,
            "agent_type": alert.agent_type,
        }

    # ── Orchestrator entry point ─────────────────────────────────────────

    def notify_alert(self, alert):
        if not self._is_enabled():
            return

        severity = alert.severity
        channels_sent = []

        slack_url = self._get_config("SLACK_WEBHOOK_URL")
        webhook_url = self._get_config("CUSTOM_WEBHOOK_URL")
        recipients_raw = self._get_config("ALERT_EMAIL_RECIPIENTS")
        recipients = [e.strip() for e in recipients_raw.split(",") if e.strip()] if recipients_raw else []

        if severity == "critical":
            if recipients:
                self.send_email(
                    recipients,
                    f"[CRITICAL] TelCortex Alert: {alert.title[:80]}",
                    self._format_email_html(alert),
                )
                channels_sent.append("email")

            if slack_url:
                self.send_slack(slack_url, self._format_slack_blocks(alert))
                channels_sent.append("slack")

            if webhook_url:
                self.send_webhook(webhook_url, self._format_webhook_payload(alert))
                channels_sent.append("webhook")

        elif severity == "high":
            if slack_url:
                self.send_slack(slack_url, self._format_slack_blocks(alert))
                channels_sent.append("slack")

            if webhook_url:
                self.send_webhook(webhook_url, self._format_webhook_payload(alert))
                channels_sent.append("webhook")

        elif severity == "medium":
            if webhook_url:
                self.send_webhook(webhook_url, self._format_webhook_payload(alert))
                channels_sent.append("webhook")

        if channels_sent:
            logger.info("Notified [%s] for %s alert %d", ", ".join(channels_sent), severity, alert.id)
        else:
            logger.debug("No notification channels configured for %s alert %d", severity, alert.id)

    # ── Test endpoint helper ─────────────────────────────────────────────

    def send_test(self) -> dict:
        results = {}

        recipients_raw = self._get_config("ALERT_EMAIL_RECIPIENTS")
        recipients = [e.strip() for e in recipients_raw.split(",") if e.strip()] if recipients_raw else []
        if recipients:
            self.send_email(recipients, "[TEST] TelCortex AI Notification Test",
                            "<h2>Test notification from TelCortex AI</h2><p>If you see this, email notifications are working.</p>")
            results["email"] = "sent"
        else:
            results["email"] = "skipped — no recipients configured"

        slack_url = self._get_config("SLACK_WEBHOOK_URL")
        if slack_url:
            self.send_slack(slack_url, {
                "text": "✅ TelCortex AI notification test — Slack is connected!"
            })
            results["slack"] = "sent"
        else:
            results["slack"] = "skipped — no webhook URL"

        webhook_url = self._get_config("CUSTOM_WEBHOOK_URL")
        if webhook_url:
            self.send_webhook(webhook_url, {
                "source": "TelCortex-ai",
                "event": "test",
                "timestamp": datetime.utcnow().isoformat(),
                "message": "Test notification from TelCortex AI",
            })
            results["webhook"] = "sent"
        else:
            results["webhook"] = "skipped — no webhook URL"

        return results


notification_service = NotificationService()
