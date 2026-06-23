import type { RevenueExposureEstimate } from "@/lib/command-center-types";

export const ARPU_INR_MONTHLY_ESTIMATE = 230;
export const ANNUALIZATION_MONTHS = 12;

export const REVENUE_EXPOSURE_DISCLAIMER =
  "Model projection only. All values are estimates — not actual billing, invoiced, or collected revenue.";

export function formatInrEstimate(raw: number): string {
  if (raw >= 10_000_000) return `?${(raw / 10_000_000).toFixed(2)} Cr`;
  if (raw >= 100_000) return `?${(raw / 100_000).toFixed(1)} L`;
  return `?${raw.toLocaleString("en-IN")}`;
}

export function buildRevenueExposureEstimate(
  affectedSubscribers: number,
  churnExposurePct: number,
  projectionWindowHours: number,
  eventVolumeMultiplier = 1,
  label = "Estimated Revenue Exposure",
): RevenueExposureEstimate {
  const subs = Math.max(0, Math.round(affectedSubscribers * eventVolumeMultiplier));
  const churn = Math.round(churnExposurePct * eventVolumeMultiplier * 10) / 10;
  const raw = Math.round(
    subs * ARPU_INR_MONTHLY_ESTIMATE * (churn / 100) * ANNUALIZATION_MONTHS,
  );

  return {
    label,
    display_inr: formatInrEstimate(raw),
    raw_inr: raw,
    is_estimate: true,
    disclaimer: REVENUE_EXPOSURE_DISCLAIMER,
    inputs: {
      affected_subscribers: subs,
      arpu_inr_monthly_estimate: ARPU_INR_MONTHLY_ESTIMATE,
      churn_exposure_pct: churn,
      projection_window_hours: projectionWindowHours,
      event_volume_multiplier: eventVolumeMultiplier,
      annualization_months: ANNUALIZATION_MONTHS,
    },
    formula_short:
      "Affected Subscribers × ARPU (monthly est.) × Churn Exposure × Annualization",
    formula_expression:
      "subscribers × arpu_inr_monthly_estimate × (churn_exposure_pct / 100) × annualization_months",
  };
}

/** Apply multiplier to a server-provided estimate envelope. */
export function scaleRevenueExposureEstimate(
  base: RevenueExposureEstimate,
  multiplier: number,
): RevenueExposureEstimate {
  return buildRevenueExposureEstimate(
    base.inputs.affected_subscribers / (base.inputs.event_volume_multiplier || 1),
    base.inputs.churn_exposure_pct / (base.inputs.event_volume_multiplier || 1),
    base.inputs.projection_window_hours,
    multiplier,
    base.label,
  );
}
