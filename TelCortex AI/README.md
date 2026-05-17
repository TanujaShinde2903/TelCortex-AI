# TelcoOps AI Command Center

A production-grade, multi-agent telecom intelligence platform that processes CDR (Call Detail Records) through four specialized AI agents in real-time.

## Architecture

```
┌─────────────┐     ┌────────────────────────────────────────────┐
│  Next.js 14  │◄──►│  Flask API + SocketIO (Real-time Events)   │
│  Dashboard   │    │                                            │
│  - Recharts  │    │  ┌──────────┐  ┌─────────────────────────┐ │
│  - shadcn/ui │    │  │ CDR      │  │ Orchestrator            │ │
│  - WebSocket │    │  │ Ingestion│─►│  ├─ Fraud Detection      │ │
└─────────────┘     │  └──────────┘  │  ├─ Network Anomaly     │ │
                    │                │  ├─ Revenue Leakage     │ │
                    │  ┌──────────┐  │  └─ QoS Monitor         │ │
                    │  │ Celery   │◄─┤                         │ │
                    │  │ Workers  │  └─────────────────────────┘ │
                    │  └──────────┘                              │
                    │       │          ┌──────────┐              │
                    │       └──────────│PostgreSQL│              │
                    │                  └──────────┘              │
                    │       ┌──────────┐                         │
                    │       │  Redis   │ (Queue + PubSub)        │
                    │       └──────────┘                         │
                    └────────────────────────────────────────────┘
```

## AI Agents

| Agent | Purpose | Analysis |
|-------|---------|----------|
| **Fraud Detection** | SIM box fraud, premium rate abuse, rapid sequential calls | Pattern matching + Groq LLM |
| **Network Anomaly** | Signal degradation, tower failures, congestion | Statistical thresholds + LLM |
| **Revenue Leakage** | Billing discrepancies, zero-rated misuse | Rate validation + LLM |
| **QoS Monitor** | Call quality, SLA compliance, latency | Quality scoring + LLM |

Each agent supports **dual-mode** analysis:
- **Rule-based engine** — sophisticated statistical analysis (always available, no API key needed)
- **Groq LLM** — Llama 3.1 70B via free Groq API (when `GROQ_API_KEY` is set)

## Quick Start

### Prerequisites
- Docker & Docker Compose

### Launch

```bash
docker-compose up --build
```

Access:
- **Dashboard**: http://localhost:4444
- **API**: http://localhost:4444/api/health

### Demo Flow
1. Open the dashboard at http://localhost:4444
2. Click **"Generate Demo"** to create 200 synthetic CDR records
3. Watch the 4 AI agents process records in real-time via WebSocket
4. Explore charts, alerts, and the natural language query panel

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/health` | Health check |
| POST | `/api/cdr/demo` | Generate demo CDR data |
| POST | `/api/cdr/upload` | Upload CDR CSV file |
| GET | `/api/cdr/records` | List CDR records (paginated) |
| GET | `/api/cdr/stats` | CDR statistics |
| GET | `/api/agents/status` | Agent status summary |
| GET | `/api/agents/results` | Agent analysis results |
| GET | `/api/agents/risk-distribution` | Risk score distribution |
| GET | `/api/alerts/summary` | Alert summary |
| POST | `/api/alerts/:id/resolve` | Resolve an alert |
| GET | `/api/metrics/dashboard` | Dashboard KPIs |
| GET | `/api/metrics/network` | Network metrics time series |
| GET | `/api/metrics/towers` | Tower health overview |
| POST | `/api/query/` | Natural language query |

## Natural Language Queries

Example questions:
- "How many CDR records are in the system?"
- "Show me fraud detection results"
- "What are the top risk findings?"
- "Tower health status"
- "Revenue leakage report"
- "Dropped call rate"
- "System overview"

## Tech Stack

- **Backend**: Python 3.11, Flask 3.x, Flask-SocketIO, SQLAlchemy
- **AI Engine**: Groq API (Llama 3.1) with rule-based fallback
- **Queue**: Celery + Redis
- **Database**: PostgreSQL 16
- **Frontend**: Next.js 14, Tailwind CSS, shadcn/ui, Recharts
- **Real-time**: WebSocket via Socket.IO
- **Infra**: Docker Compose

## Optional: Enable Groq LLM

1. Get a free API key at https://console.groq.com
2. Set in `.env`:
   ```
   GROQ_API_KEY=gsk_your_key_here
   ```
3. Restart the services

Without a key, the system uses its built-in rule-based analysis engine.
