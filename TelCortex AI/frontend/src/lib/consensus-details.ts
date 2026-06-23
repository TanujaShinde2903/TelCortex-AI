import type {
  AgentVote,
  ConsensusDetails,
  MultiAgentOrchestration,
} from "@/lib/command-center-types";

/** Client-side fallback when snapshot predates consensus_details field. */
export function resolveConsensusDetails(
  orch: MultiAgentOrchestration,
): ConsensusDetails | null {
  if (orch.consensus_details) return orch.consensus_details;

  const agents = orch.agents ?? [];
  if (agents.length === 0) return null;

  const agent_votes: AgentVote[] = [...agents]
    .sort((a, b) => b.activity_score - a.activity_score)
    .map((a) => ({
      agent_id: a.id,
      agent_name: a.name,
      vote: a.escalation_active ? "Escalate" : "Monitor",
      escalation_active: a.escalation_active,
      confidence: a.confidence,
      contributing: a.contributing,
      activity_score: a.activity_score,
    }));

  const escalate_count = agent_votes.filter((v) => v.vote === "Escalate").length;
  const monitor_count = agent_votes.length - escalate_count;
  let decision = "Monitor";
  if (escalate_count > monitor_count) decision = "Escalate";
  else if (escalate_count === monitor_count && escalate_count >= agent_votes.length / 2) {
    decision = "Escalate";
  }

  const agents_agreeing = agent_votes.filter((v) => v.vote === decision).length;

  return {
    consensus_pct: Math.round(orch.consensus.agreement_strength * 1000) / 10,
    unified_confidence_pct: Math.round(orch.consensus.unified_decision_confidence * 1000) / 10,
    agents_agreeing,
    agents_total: agent_votes.length,
    decision,
    agent_votes,
    confidence_spread: orch.consensus.confidence_spread,
    escalate_count,
    monitor_count,
  };
}
