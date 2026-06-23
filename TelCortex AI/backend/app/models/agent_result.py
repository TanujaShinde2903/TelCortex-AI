from datetime import datetime
from app.extensions import db


class AgentResult(db.Model):
    __tablename__ = "agent_results"

    id = db.Column(db.Integer, primary_key=True)
    cdr_id = db.Column(db.Integer, db.ForeignKey("cdr_records.id"), nullable=False, index=True)
    agent_type = db.Column(db.String(30), nullable=False, index=True)
    status = db.Column(db.String(15), default="processing")  # processing, completed, error
    risk_score = db.Column(db.Float, default=0.0)
    confidence = db.Column(db.Float, default=0.0)
    findings = db.Column(db.JSON, default=list)
    recommendations = db.Column(db.JSON, default=list)
    raw_analysis = db.Column(db.Text, nullable=True)
    processing_time_ms = db.Column(db.Integer, default=0)
    batch_id = db.Column(db.String(36), nullable=True, index=True)
    operator_id = db.Column(db.String(50), nullable=False, default="default", index=True)
    # LLM-first architecture audit fields
    engine = db.Column(db.String(30), nullable=True, default="rule_based")
    fallback_reason = db.Column(db.Text, nullable=True)
    llm_latency_ms = db.Column(db.Integer, default=0)
    rule_latency_ms = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "cdr_id": self.cdr_id,
            "agent_type": self.agent_type,
            "status": self.status,
            "risk_score": self.risk_score,
            "confidence": self.confidence,
            "findings": self.findings,
            "recommendations": self.recommendations,
            "processing_time_ms": self.processing_time_ms,
            "batch_id": self.batch_id,
            "engine": self.engine,
            "fallback_reason": self.fallback_reason,
            "llm_latency_ms": self.llm_latency_ms or 0,
            "rule_latency_ms": self.rule_latency_ms or 0,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
