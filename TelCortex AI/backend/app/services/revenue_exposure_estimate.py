"""

Revenue exposure estimate envelope  shared formula for Command Center simulations.



All figures are model projections, not actual billing data.

"""

from __future__ import annotations



from typing import Any



ARPU_INR_MONTHLY_ESTIMATE = 230

ANNUALIZATION_MONTHS = 12



DISCLAIMER = (

    "Model projection only. All values are estimates  not actual billing, "

    "invoiced, or collected revenue."

)





def _format_inr(raw: float) -> str:

    if raw >= 10_000_000:

        return f"?{(raw / 10_000_000):.2f} Cr"

    if raw >= 100_000:

        return f"?{(raw / 100_000):.1f} L"

    return f"?{raw:,.0f}"





def build_revenue_exposure_estimate(

    affected_subscribers: int,

    churn_exposure_pct: float,

    projection_window_hours: float,

    *,

    event_volume_multiplier: float = 1.0,

    label: str = "Estimated Revenue Exposure",

    include_annualization: bool = True,

) -> dict[str, Any]:

    """

    Compute annualized revenue-at-risk estimate from simulation inputs.



    Formula (annualized):

        subscribers × ARPU (monthly est.) × (churn_exposure_pct / 100) × 12 months

    """

    subs = max(0, int(round(affected_subscribers * event_volume_multiplier)))

    churn = round(max(0.0, churn_exposure_pct * event_volume_multiplier), 2)

    months = ANNUALIZATION_MONTHS if include_annualization else 1



    raw = round(subs * ARPU_INR_MONTHLY_ESTIMATE * (churn / 100.0) * months)



    if include_annualization:

        formula_short = (

            "Affected Subscribers × ARPU (monthly est.) × Churn Exposure × Annualization"

        )

        formula_expression = (

            "subscribers × arpu_inr_monthly_estimate × (churn_exposure_pct / 100) "

            "× annualization_months"

        )

    else:

        formula_short = "Affected Subscribers × ARPU (monthly est.) × Churn Exposure"

        formula_expression = (

            "subscribers × arpu_inr_monthly_estimate × (churn_exposure_pct / 100)"

        )



    return {

        "label":                      label,

        "display_inr":                _format_inr(raw),

        "raw_inr":                    raw,

        "is_estimate":                True,

        "disclaimer":                 DISCLAIMER,

        "inputs": {

            "affected_subscribers":           subs,

            "arpu_inr_monthly_estimate":      ARPU_INR_MONTHLY_ESTIMATE,

            "churn_exposure_pct":             churn,

            "projection_window_hours":        round(float(projection_window_hours), 1),

            "event_volume_multiplier":        round(float(event_volume_multiplier), 2),

            "annualization_months":           months,

        },

        "formula_short":              formula_short,

        "formula_expression":         formula_expression,

    }

