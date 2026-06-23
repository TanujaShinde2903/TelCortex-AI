# Tower Congestion Forecasting — Architecture & Implementation Roadmap

## Overview

A production-ready, dual-model ML system for predicting per-tower RAN congestion
in the TelCortex AI platform. Forecasts are served by a Prophet + XGBoost ensemble
with 4-hour horizons, persisted to the database, and surfaced in the AI Command Center.

---

## Architecture

```
network_metrics (DB)
       │
       ▼
┌──────────────────────────────────────────────────────────┐
│                 Feature Engineering                        │
│  app/ml/congestion/features.py                            │
│  • 23-feature vector (time, live, lags, rolling, trends)  │
│  • utilization = 0.6×(users/cap) + 0.4×(tput/max_tput)   │
│  • build_feature_matrix()  → X, y, timestamps (training)  │
│  • extract_live_features() → X, raw_vals (inference)      │
└──────────────┬───────────────────────────────────────────┘
               │
    ┌──────────┴──────────┐
    │                     │
    ▼                     ▼
┌────────────────┐  ┌────────────────────────────────────┐
│  Prophet       │  │  XGBoost Regressor (global)         │
│  (per-tower)   │  │  app/ml/congestion/xgboost_          │
│  prophet_       │  │  forecaster.py                      │
│  forecaster.py │  │  • Temporal 80/20 train/test split  │
│  • daily/weekly│  │  • 23-feature input                 │
│  seasonality   │  │  • Target: util at t+6 steps (1h)  │
│  • 3 regressors│  │  • Regression + congestion-class    │
│  • 4h horizon  │  │    evaluation metrics               │
└──────┬─────────┘  └────────────────┬───────────────────┘
       │                             │
       │        40%          60%     │
       └───────────┬─────────────────┘
                   ▼
         ┌──────────────────┐
         │  Ensemble blend  │
         │  (congestion_    │
         │  service.py)     │
         └────────┬─────────┘
                  │
       ┌──────────┴──────────┐
       ▼                     ▼
  tower_congestion_   congestion_model_
  forecasts (DB)      versions (DB)
       │
       ├─── /api/congestion/*  (Flask blueprint)
       │
       └─── predictive_incident_engine.py
                (congestion_forecast_insights)
                        │
                        ▼
               PredictiveNetworkPanel.tsx
               CongestionForecastPanel.tsx
               TowerCongestionCard.tsx
```

---

## Database Schema

### `tower_congestion_forecasts`

| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | — |
| `tower_id` | VARCHAR(30) | Cell tower identifier |
| `operator_id` | VARCHAR(50) | Multi-tenant key |
| `forecasted_at` | DATETIME | When the forecast was generated |
| `horizon_minutes` | INTEGER | Forecast window length |
| `valid_until` | DATETIME | forecasted_at + horizon |
| `predicted_utilization` | FLOAT | 0–100 % predicted peak util |
| `congestion_probability` | FLOAT | 0–1 congestion probability |
| `confidence_score` | FLOAT | Calibrated model confidence |
| `congestion_tier` | VARCHAR(10) | critical / high / medium / low |
| `current_utilization` | FLOAT | Snapshot at forecast time |
| `current_active_users` | INTEGER | — |
| `current_throughput_mbps` | FLOAT | — |
| `current_latency_ms` | FLOAT | — |
| `current_packet_loss_pct` | FLOAT | — |
| `model_type` | VARCHAR(20) | ensemble / xgboost / prophet / rule_fallback |
| `model_version` | VARCHAR(30) | Version string |
| `feature_snapshot` | JSON | Full 23-feature dict |
| `forecast_series` | JSON | Hourly [{ts, util, cong_prob, lower, upper}] |
| `top_drivers` | JSON | Top-N SHAP feature impacts |

### `congestion_model_versions`

| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | — |
| `model_version` | VARCHAR(30) | e.g. `xgboost_v3`, `prophetTWR001_v1` |
| `model_type` | VARCHAR(20) | xgboost / prophet |
| `scope` | VARCHAR(30) | "global" (XGBoost) or tower_id (Prophet) |
| `operator_id` | VARCHAR(50) | — |
| `trained_at` | DATETIME | — |
| `training_samples` | INTEGER | — |
| `mae` | FLOAT | Mean Absolute Error (%) |
| `rmse` | FLOAT | Root Mean Squared Error |
| `mape` | FLOAT | Mean Absolute Percentage Error |
| `r2` | FLOAT | R² coefficient |
| `congestion_precision` | FLOAT | At 80% threshold |
| `congestion_recall` | FLOAT | — |
| `congestion_f1` | FLOAT | — |
| `congestion_auc` | FLOAT | — |
| `feature_importances` | JSON | XGBoost: feature → normalized importance |

---

## Feature Vector (23 features)

| # | Name | Description |
|---|---|---|
| 0 | `hour_of_day` | 0–23 |
| 1 | `day_of_week` | 0–6 |
| 2 | `is_weekend` | Binary |
| 3 | `is_peak_hour` | Binary (7–9h or 18–21h) |
| 4 | `active_users` | `active_connections` from network_metrics |
| 5 | `throughput_mbps` | `data_throughput_mbps` |
| 6 | `latency_ms` | `avg_latency_ms` |
| 7 | `packet_loss_pct` | `dropped_call_rate × 100` |
| 8 | `utilization_pct` | Derived: 0.6×user_load + 0.4×bw_load |
| 9 | `util_lag_1h` | Utilization 1h ago |
| 10 | `util_lag_2h` | — |
| 11 | `util_lag_3h` | — |
| 12 | `util_lag_6h` | — |
| 13 | `util_lag_12h` | — |
| 14 | `util_rolling_mean_1h` | Mean util over last 1h window |
| 15 | `util_rolling_std_1h` | Std dev over last 1h |
| 16 | `util_rolling_mean_3h` | Mean over last 3h |
| 17 | `util_rolling_std_3h` | Std dev over last 3h |
| 18 | `util_rolling_mean_6h` | Mean over last 6h |
| 19 | `util_trend_3h` | Linear slope of util over last 3h |
| 20 | `latency_trend_3h` | Linear slope of latency over last 3h |
| 21 | `users_trend_1h` | Linear slope of active_users over last 1h |
| 22 | `throughput_trend_1h` | Linear slope of throughput over last 1h |

**Utilization derivation:**
```
util = clamp(
  0.6 × (active_connections / 1000) × 100
+ 0.4 × (data_throughput_mbps / 200) × 100,
  0, 100
)
```

**Congestion probability mapping:**
```
P(congestion) = sigmoid((util − 70) / 12)
# ≈ 0.5 at 70%, 0.88 at 85%, 0.12 at 55%
```

---

## API Reference

### `GET /api/congestion/fleet`
Fleet-level summary from DB (no new inference). Fast read path.

### `GET /api/congestion/towers`
Live forecast for all towers. Triggers model inference. Debounce to ≤1/min.

### `GET /api/congestion/towers/<tower_id>`
Full ensemble forecast for one tower with series + SHAP drivers.
Query params: `horizon_hours` (1–24, default 4)

### `GET /api/congestion/towers/<tower_id>/history`
Past forecast records. Query params: `limit` (default 24, max 168)

### `GET /api/congestion/model/health`
Latest model versions and evaluation metrics.

### `POST /api/congestion/retrain`
Admin-only. Starts background thread. Returns immediately.
Body (optional): `{"operator_id": "..."}`

---

## Dashboard Components

### `CongestionForecastPanel.tsx`
Full command-center panel (`src/components/command-center/`):
- Fleet KPI chips (avg util, avg congestion %, critical/high counts)
- Sortable tower list with tier badges and utilization bars
- Click-to-expand: Recharts AreaChart forecast, live telemetry grid,
  SHAP driver table
- Retrain button → admin POST trigger
- Auto-integrates with AI Command Center page

**Usage:**
```tsx
<CongestionForecastPanel refreshKey={refreshTick} />
```

### `TowerCongestionCard.tsx`
Compact per-tower card (`src/components/dashboard/`):
- Tier badge, congestion probability %, utilization bar
- Mini 8-point sparkline of the forecast series
- Expand for telemetry + top-3 SHAP drivers

**Usage:**
```tsx
<TowerCongestionCard towerId="TWR-001" operatorId="op1" compact={false} />
```

---

## Model Files (persisted on disk)

```
backend/congestion_models/
  congestion_xgboost_v1.joblib        ← global XGBoost model
  congestion_xgboost_v1.meta.json     ← metrics + feature importances
  congestion_prophetTWR001_v1.joblib  ← per-tower Prophet
  congestion_prophetTWR001_v1.meta.json
  ...
```

---

## Integration Points

### AI Command Center
`predictive_incident_engine.py` → `congestion_forecast_insights(operator_id)`
Returns up to 5 `PredictiveInsight`-shaped dicts for towers with
`congestion_probability ≥ 0.30`. These are merged into
`build_predictive_escalation_insights()` output and rendered in
`PredictiveNetworkPanel.tsx`.

### Startup Warm-up
`app/__init__.py` calls `load_models_on_startup()` — loads the latest
XGBoost model into the module-level cache to eliminate cold-start latency
on the first forecast request.

---

## Implementation Roadmap

### Phase 1 — Foundation (Completed ✓)
| Task | Status |
|---|---|
| DB schema: `tower_congestion_forecasts`, `congestion_model_versions` | ✓ |
| Feature engineering: 23-feature vector, utilization derivation | ✓ |
| XGBoost global regressor with temporal train/test split | ✓ |
| Prophet per-tower forecaster with 3 regressors | ✓ |
| Model registry (joblib + JSON sidecar, versioned) | ✓ |
| Congestion service: forecast_tower, ensemble, retrain, fleet query | ✓ |
| Flask blueprint: 6 REST endpoints + admin retrain | ✓ |
| `app/__init__.py` integration: blueprint + tables + warm-up | ✓ |
| `predictive_incident_engine.py` integration | ✓ |
| TypeScript contracts (`congestion-types.ts`) | ✓ |
| `CongestionForecastPanel.tsx` (Command Center) | ✓ |
| `TowerCongestionCard.tsx` (Towers page) | ✓ |

### Phase 2 — Enrichment
- Wire `CongestionForecastPanel` into `command-center/page.tsx`
- Wire `TowerCongestionCard` into the Towers page tower grid
- Add `CONGESTION_ALERT_THRESHOLD = 0.75` auto-alert creation
- Add WebSocket push for real-time congestion updates (Socket.IO)
- Scheduled background forecast job (every 10 minutes via APScheduler)
- Add `prophet` to `requirements.txt`

### Phase 3 — Production Hardening
- Cross-validation with `TimeSeriesSplit` (5 folds) for XGBoost
- `RandomizedSearchCV` hyperparameter tuning for XGBoost
- LSTM stub model option for deep sequential patterns
- Model drift monitoring: alert if MAE degrades > 15% vs. baseline
- A/B version evaluation: shadow forecast on current + challenger model
- Export forecast series to CSV for SLA reporting

### Phase 4 — Scalability
- Move per-tower Prophet training to Celery async worker
- Redis cache for fleet summary (TTL = 5 minutes)
- Partition `tower_congestion_forecasts` by `forecasted_at` month
- REST streaming for large fleet forecast responses
- Feature store integration (centralize 23-feature computation)

---

## Requirements

Add to `backend/requirements.txt`:
```
prophet>=1.1.5
shap>=0.44.0
xgboost>=2.0.0  # already present
```

---

## Acceptance Criteria

| Metric | Target |
|---|---|
| XGBoost MAE | < 8% utilization |
| XGBoost R² | > 0.70 |
| Congestion detection F1 | > 0.65 |
| Forecast latency (single tower) | < 200 ms |
| Fleet forecast (20 towers) | < 5 s |
| Retrain time (20 towers, 7d history) | < 120 s |
| UI panel load | < 400 ms (fleet DB read) |
