import type {
  CommandCenterSnapshot,
  DomainPrediction,
  MetricProvenancePayload,
} from "@/lib/command-center-types";

export interface MetricProvenance extends MetricProvenancePayload {
  id: string;
  label: string;
  section: "detection" | "forecast" | "coordination" | "impact";
  notes?: string;
}

const AGENT_TYPE_DOMAIN: Record<string, string> = {
  fraud_detection: "fraud",
  network_anomaly: "tower_failure",
  revenue_leakage: "revenue_leakage",
  churn_prediction: "churn",
  congestion: "congestion",
};

const FORECAST_DOMAIN_MAP: Record<string, string> = {
  ran_congestion: "congestion",
  latency_qos: "tower_failure",
  subscriber_dissatisfaction: "churn",
  sla_financial: "revenue_leakage",
  escalation_velocity: "fraud",
  churn_acceleration: "churn",
  operations_backlog: "tower_failure",
  qos_trajectory: "tower_failure",
};

const ORCH_AGENT_DOMAIN: Record<string, string> = {
  network_stability: "tower_failure",
  qos_intelligence: "congestion",
  churn_prevention: "churn",
  revenue_assurance: "revenue_leakage",
  fraud_intelligence: "fraud",
  sla_compliance: "revenue_leakage",
  recovery_strategy: "tower_failure",
};

const DOMAIN_LABELS: Record<string, string> = {
  fraud: "Fraud",
  tower_failure: "Tower Failure",
  congestion: "Congestion",
  revenue_leakage: "Revenue Leakage",
  churn: "Churn",
};

function formatModelName(domain: string, version: string): string {
  const label = DOMAIN_LABELS[domain] ?? domain.replace(/_/g, " ");
  const compact = label.replace(/\s+/g, "");
  const ver = version.replace(/^xgboost_/i, "v").replace(/_/g, "_");
  return `${compact}_${ver}`;
}

function formatVersionTag(version: string): string {
  const m = version.match(/v?(\d+)$/i);
  if (m) {
    const n = parseInt(m[1], 10);
    return `${Math.floor(n / 10)}.${n % 10}`;
  }
  return version;
}

function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "�";
  try {
    const d = new Date(iso.endsWith("Z") ? iso : `${iso}Z`);
    return d.toLocaleString(undefined, {
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function fromDomainPrediction(
  id: string,
  label: string,
  value: string,
  section: MetricProvenance["section"],
  pred: DomainPrediction | undefined,
  generatedAt: string,
  notes?: string,
): MetricProvenance {
  const validation = pred?.validation;
  const validated = validation?.validated ?? (pred ? false : null);
  const confidence =
    validation?.confidence ??
    (pred?.confidence != null ? pred.confidence : null);

  return {
    id,
    label,
    section,
    value,
    source: pred?.source ?? "prediction_service",
    model_name: pred
      ? formatModelName(pred.domain ?? "unknown", pred.model_version ?? "N/A")
      : "Unavailable",
    model_version: pred?.model_version
      ? formatVersionTag(pred.model_version)
      : "N/A",
    validated,
    confidence,
    generated_at: pred?.timestamp ?? generatedAt,
    notes,
  };
}

function compositeProvenance(
  id: string,
  label: string,
  value: string,
  section: MetricProvenance["section"],
  snapshot: CommandCenterSnapshot,
  notes?: string,
): MetricProvenance {
  const risk = snapshot.executive_risk;
  const domains = risk.contributing_domains ?? [];
  const allValidated =
    domains.length > 0 ? domains.every((d) => d.validated) : null;

  return {
    id,
    label,
    section,
    value,
    source: risk.source ?? "prediction_service",
    model_name: "WeightedComposite",
    model_version: "ensemble",
    validated: allValidated,
    confidence: risk.confidence ?? null,
    generated_at: risk.timestamp ?? snapshot.generated_at,
    notes,
  };
}

function payloadToProvenance(
  id: string,
  label: string,
  section: MetricProvenance["section"],
  payload: MetricProvenancePayload,
  notes?: string,
): MetricProvenance {
  return {
    id,
    label,
    section,
    value: payload.value,
    source: payload.source,
    model_name: payload.model_name,
    model_version: payload.model_version,
    validated: payload.validated,
    confidence: payload.confidence,
    generated_at: payload.generated_at,
    notes,
  };
}

export function buildProvenanceRegistry(
  snapshot: CommandCenterSnapshot,
): Map<string, MetricProvenance> {
  const registry = new Map<string, MetricProvenance>();
  const set = (m: MetricProvenance) => registry.set(m.id, m);

  const preds = snapshot.domain_predictions ?? {};
  const generatedAt = snapshot.generated_at;
  const risk = snapshot.executive_risk;
  const orch = snapshot.multi_agent_orchestration;

  const getPred = (domain: string) => preds[domain];

  // ?? Detection: executive risk ????????????????????????????????????????
  set(
    compositeProvenance(
      "detection.operational_risk_score",
      "Operational Risk Score",
      `${risk.operational_risk_score}`,
      "detection",
      snapshot,
      "Weighted blend: fraud 30%, tower_failure 25%, congestion 20%, revenue_leakage 15%, churn 10%",
    ),
  );

  set(
    fromDomainPrediction(
      "detection.churn_exposure",
      "Churn Exposure",
      `${risk.estimated_churn_exposure_pct}%`,
      "detection",
      getPred("churn"),
      generatedAt,
      "Derived from churn domain probability � 35% cap",
    ),
  );

  set({
    id: "detection.impacted_subscribers",
    label: "Impacted Subscribers",
    section: "detection",
    value: risk.impacted_subscribers.toLocaleString(),
    source: "Database Aggregation",
    model_name: "SubscriberExposureEstimator",
    model_version: "24h_window",
    validated: null,
    confidence: risk.confidence ?? null,
    generated_at: generatedAt,
    notes: "High-risk subscriber count over rolling 24h window",
  });

  set({
    id: "detection.sla_penalty",
    label: "SLA Penalty Exposure",
    section: "detection",
    value:
      risk.sla_penalty_exposure >= 1000
        ? `${(risk.sla_penalty_exposure / 1000).toFixed(1)}k`
        : String(risk.sla_penalty_exposure),
    source: "SLA Service",
    model_name: "SLAPenaltyCalculator",
    model_version: "cssr_mos_v1",
    validated: null,
    confidence: null,
    generated_at: generatedAt,
    notes: "Enterprise CSSR + consumer MOS credit exposure (INR)",
  });

  if (snapshot.sla_headline?.estimated_penalty_formatted) {
    set({
      id: "detection.sla_penalty_inr",
      label: "SLA Penalty Exposure (INR)",
      section: "detection",
      value: snapshot.sla_headline.estimated_penalty_formatted,
      source: "SLA Service",
      model_name: "SLAPenaltyCalculator",
      model_version: "cssr_mos_v1",
      validated: null,
      confidence: null,
      generated_at: generatedAt,
    });
  }

  set({
    id: "detection.open_tickets",
    label: "Open Incident Tickets",
    section: "detection",
    value: String(risk.open_incident_tickets),
    source: "Database Aggregation",
    model_name: "IncidentQueue",
    model_version: "live",
    validated: null,
    confidence: null,
    generated_at: generatedAt,
  });

  const revRaw = Math.round(
    230 * (risk.estimated_churn_exposure_pct / 100) * risk.impacted_subscribers * 12,
  );
  const revDisplay =
    revRaw >= 10_000_000
      ? `?${(revRaw / 10_000_000).toFixed(2)} Cr`
      : `?${(revRaw / 100_000).toFixed(1)} L`;

  set(
    fromDomainPrediction(
      "detection.revenue_at_risk",
      "Revenue at Risk (INR)",
      revDisplay,
      "detection",
      getPred("churn"),
      generatedAt,
      "Annual ARPU � churn exposure � impacted subscribers",
    ),
  );

  if (snapshot.sla_headline?.overall_compliance != null) {
    set({
      id: "detection.sla_compliance",
      label: "SLA Compliance",
      section: "detection",
      value: `${snapshot.sla_headline.overall_compliance}%`,
      source: "SLA Service",
      model_name: "NetworkKPICompliance",
      model_version: "live",
      validated: null,
      confidence: null,
      generated_at: generatedAt,
    });
  }

  // ?? Detection: incidents ?????????????????????????????????????????????
  for (const item of snapshot.incident_intelligence) {
    const domain = AGENT_TYPE_DOMAIN[item.agent_type];
    const pred = domain ? getPred(domain) : undefined;
    const score =
      item.autonomous_priority_score ?? item.priority_score ?? 0;

    set(
      fromDomainPrediction(
        `detection.incident.${item.id}.priority_score`,
        "Priority Score",
        score.toFixed(0),
        "detection",
        pred,
        item.timestamp ?? generatedAt,
        item.agent_type.replace(/_/g, " "),
      ),
    );

    const conf =
      item.priority_confidence ??
      (pred?.confidence != null ? pred.confidence / 100 : undefined);

    if (conf != null) {
      set(
        fromDomainPrediction(
          `detection.incident.${item.id}.confidence`,
          "Detection Confidence",
          `${Math.round(conf * 100)}%`,
          "detection",
          pred,
          item.timestamp ?? generatedAt,
        ),
      );
    }
  }

  // ?? Forecast ?????????????????????????????????????????????????????????
  for (const insight of snapshot.predictive_insights) {
    const prob =
      insight.probability_pct ?? Math.round(insight.confidence * 100);

    if (insight.provenance) {
      set(
        payloadToProvenance(
          `forecast.${insight.id}.probability`,
          "Forecast Probability",
          "forecast",
          insight.provenance,
          insight.forecast_metadata?.forecast_methodology,
        ),
      );
    } else if (insight.forecast_metadata) {
      const fm = insight.forecast_metadata;
      set({
        id: `forecast.${insight.id}.probability`,
        label: "Forecast Probability",
        section: "forecast",
        value: `${prob}%`,
        source: fm.prediction_source,
        model_name: fm.is_ml ? fm.forecast_methodology : "TelemetryRuleEngine",
        model_version: fm.is_ml ? "ml" : "escalation_v1",
        validated: null,
        confidence: fm.confidence_pct,
        generated_at: generatedAt,
        notes: fm.top_drivers.slice(0, 3).join("; "),
      });
    } else {
      const domain = insight.prediction_type
        ? FORECAST_DOMAIN_MAP[insight.prediction_type]
        : undefined;
      const pred = domain ? getPred(domain) : undefined;

      set(
        fromDomainPrediction(
          `forecast.${insight.id}.probability`,
          "Forecast Probability",
          `${prob}%`,
          "forecast",
          pred,
          generatedAt,
          insight.prediction_type?.replace(/_/g, " "),
        ),
      );
    }
  }

  // ?? Coordination ?????????????????????????????????????????????????????
  if (orch) {
    const { consensus, orchestration_meta, agents } = orch;

    set(
      compositeProvenance(
        "coordination.unified_consensus",
        "Unified Decision Confidence",
        `${Math.round(consensus.unified_decision_confidence * 100)}%`,
        "coordination",
        snapshot,
        "Multi-agent synthesis across domain predictions",
      ),
    );

    set(
      compositeProvenance(
        "coordination.agreement_strength",
        "Agreement Strength",
        `${Math.round(consensus.agreement_strength * 100)}%`,
        "coordination",
        snapshot,
      ),
    );

    set({
      id: "coordination.active_agents",
      label: "Active Agents",
      section: "coordination",
      value: `${orchestration_meta.active_agent_count} / ${orchestration_meta.total_agents}`,
      source: "Multi-Agent Orchestration",
      model_name: "AgentCollaborationMatrix",
      model_version: "v1",
      validated: risk.contributing_domains?.every((d) => d.validated) ?? null,
      confidence: risk.confidence ?? null,
      generated_at: generatedAt,
    });

    set({
      id: "coordination.collaboration_pathways",
      label: "Collaboration Pathways",
      section: "coordination",
      value: String(orchestration_meta.collaboration_pathways),
      source: "Multi-Agent Orchestration",
      model_name: "AgentCollaborationMatrix",
      model_version: "v1",
      validated: null,
      confidence: null,
      generated_at: generatedAt,
    });

    for (const [agentId, conf] of Object.entries(
      consensus.per_agent_confidence,
    )) {
      const domain = ORCH_AGENT_DOMAIN[agentId];
      const pred = domain ? getPred(domain) : undefined;
      set(
        fromDomainPrediction(
          `coordination.agent.${agentId}.confidence`,
          `${agentId.replace(/_/g, " ")} Confidence`,
          `${Math.round(conf * 100)}%`,
          "coordination",
          pred,
          generatedAt,
        ),
      );
    }

    for (const agent of agents) {
      set(
        fromDomainPrediction(
          `coordination.agent.${agent.id}.activity`,
          `${agent.name} Activity Score`,
          agent.activity_score.toFixed(0),
          "coordination",
          getPred(ORCH_AGENT_DOMAIN[agent.id] ?? ""),
          generatedAt,
        ),
      );
    }

    for (const edge of orch.collaboration_edges) {
      const srcDomain = ORCH_AGENT_DOMAIN[edge.source];
      const pred = srcDomain ? getPred(srcDomain) : undefined;
      set(
        fromDomainPrediction(
          `coordination.edge.${edge.source}.${edge.target}`,
          "Collaboration Confidence",
          `${Math.round(edge.collaboration_confidence * 100)}%`,
          "coordination",
          pred,
          generatedAt,
          `${edge.source} ? ${edge.target}: ${edge.relationship}`,
        ),
      );
    }
  }

  // ?? Impact & Recovery ????????????????????????????????????????????????
  const sim = snapshot.business_impact_simulation;

  if (sim.provenance) {
    const base = sim.provenance;
    const meterMap: Array<{ id: string; label: string; value: string }> = [
      {
        id: "impact.subscriber_impact",
        label: "Subscriber Impact",
        value: `${(sim.projected_subscribers_affected / 1000).toFixed(1)}K`,
      },
      {
        id: "impact.churn_delta",
        label: "Churn Risk Delta",
        value: `+${sim.churn_risk_delta_pct}%`,
      },
      {
        id: "impact.sla_penalty_delta",
        label: "SLA Penalty Delta",
        value: `+${sim.sla_penalty_exposure_delta_pct}%`,
      },
      {
        id: "impact.support_escalation",
        label: "Support Escalation Volume",
        value: `+${sim.support_escalation_volume_delta_pct}%`,
      },
      {
        id: "impact.risk_amplification",
        label: "Risk Amplification",
        value: `�${sim.operational_risk_amplification}`,
      },
      {
        id: "impact.model_confidence",
        label: "Model Confidence",
        value: `${Math.round(sim.model_confidence * 100)}%`,
      },
    ];

    for (const m of meterMap) {
      set(
        payloadToProvenance(m.id, m.label, "impact", {
          ...base,
          value: m.value,
        }),
      );
    }
  } else {
    const impactBase = compositeProvenance(
      "impact._base",
      "Business Impact Simulation",
      "",
      "impact",
      snapshot,
      sim.narrative,
    );

    const meters: Array<{ id: string; label: string; value: string }> = [
      {
        id: "impact.subscriber_impact",
        label: "Subscriber Impact",
        value: `${(sim.projected_subscribers_affected / 1000).toFixed(1)}K`,
      },
      {
        id: "impact.churn_delta",
        label: "Churn Risk Delta",
        value: `+${sim.churn_risk_delta_pct}%`,
      },
      {
        id: "impact.sla_penalty_delta",
        label: "SLA Penalty Delta",
        value: `+${sim.sla_penalty_exposure_delta_pct}%`,
      },
      {
        id: "impact.support_escalation",
        label: "Support Escalation Volume",
        value: `+${sim.support_escalation_volume_delta_pct}%`,
      },
      {
        id: "impact.risk_amplification",
        label: "Risk Amplification",
        value: `�${sim.operational_risk_amplification}`,
      },
      {
        id: "impact.model_confidence",
        label: "Model Confidence",
        value: `${Math.round(sim.model_confidence * 100)}%`,
      },
    ];

    for (const m of meters) {
      set({ ...impactBase, id: m.id, label: m.label, value: m.value });
    }
  }

  const simRevRaw = Math.round(
    230 *
      sim.projected_subscribers_affected *
      (sim.churn_risk_delta_pct / 100) *
      12,
  );
  const simRevDisplay =
    simRevRaw >= 10_000_000
      ? `?${(simRevRaw / 10_000_000).toFixed(2)} Cr`
      : `?${(simRevRaw / 100_000).toFixed(1)} L`;

  set(
    fromDomainPrediction(
      "impact.revenue_exposure",
      "Projected Revenue Exposure",
      simRevDisplay,
      "impact",
      getPred("churn"),
      generatedAt,
      `${sim.horizon_hours}h horizon projection`,
    ),
  );

  snapshot.operations_timeline.forEach((ev, i) => {
    const domain =
      ev.phase === "prediction"
        ? "congestion"
        : ev.phase === "detection"
          ? "fraud"
          : "tower_failure";
    set(
      fromDomainPrediction(
        `impact.timeline.${i}`,
        ev.label,
        `${Math.round(ev.confidence * 100)}%`,
        "impact",
        getPred(domain),
        ev.ts,
        ev.detail,
      ),
    );
  });

  // Step card summary stats
  set({
    id: "step.1.incidents",
    label: "Live Incidents",
    section: "detection",
    value: String(snapshot.incident_intelligence.length),
    source: "Alert Correlation Engine",
    model_name: "IncidentIntelligence",
    model_version: "v1",
    validated: null,
    confidence: risk.confidence ?? null,
    generated_at: generatedAt,
  });

  set(
    compositeProvenance(
      "step.1.risk_score",
      "Risk Score",
      String(risk.operational_risk_score),
      "detection",
      snapshot,
    ),
  );

  set({
    id: "step.1.open_tickets",
    label: "Open Tickets",
    section: "detection",
    value: String(risk.open_incident_tickets),
    source: "Database Aggregation",
    model_name: "IncidentQueue",
    model_version: "live",
    validated: null,
    confidence: null,
    generated_at: generatedAt,
  });

  const topForecast =
    snapshot.predictive_insights.length > 0
      ? Math.max(
          ...snapshot.predictive_insights.map(
            (p) => p.probability_pct ?? Math.round(p.confidence * 100),
          ),
        )
      : 0;

  set({
    id: "step.2.forecasts",
    label: "Forecasts",
    section: "forecast",
    value: String(snapshot.predictive_insights.length),
    source: "Predictive Incident Engine",
    model_name: "EscalationForecaster",
    model_version: "v1",
    validated: risk.contributing_domains?.every((d) => d.validated) ?? null,
    confidence: risk.confidence ?? null,
    generated_at: generatedAt,
  });

  if (topForecast > 0) {
    const topInsight = snapshot.predictive_insights.reduce((a, b) =>
      (a.probability_pct ?? 0) >= (b.probability_pct ?? 0) ? a : b,
    );
    const existing = registry.get(`forecast.${topInsight.id}.probability`);
    if (existing) {
      set({ ...existing, id: "step.2.top_probability", label: "Top Probability" });
    }
  }

  if (orch) {
    set(
      compositeProvenance(
        "step.3.consensus",
        "Consensus",
        `${Math.round(orch.consensus.unified_decision_confidence * 100)}%`,
        "coordination",
        snapshot,
      ),
    );

    set({
      id: "step.3.active_agents",
      label: "Active Agents",
      section: "coordination",
      value: String(orch.orchestration_meta.active_agent_count),
      source: "Multi-Agent Orchestration",
      model_name: "AgentCollaborationMatrix",
      model_version: "v1",
      validated: null,
      confidence: risk.confidence ?? null,
      generated_at: generatedAt,
    });
  }

  set(
    fromDomainPrediction(
      "step.4.revenue_at_risk",
      "Revenue at Risk",
      revDisplay,
      "impact",
      getPred("churn"),
      generatedAt,
    ),
  );

  set({
    id: "step.4.timeline_events",
    label: "Timeline Events",
    section: "impact",
    value: String(snapshot.operations_timeline.length),
    source: "Operations Timeline Builder",
    model_name: "AIOperationsTimeline",
    model_version: "v1",
    validated: null,
    confidence: null,
    generated_at: generatedAt,
  });

  return registry;
}

export { formatTimestamp };
