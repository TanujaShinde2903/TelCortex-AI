# TelCortex AI — Frontend System Architecture

## Tech Stack

| Layer | Technology |
|---|---|
| Framework | Next.js 14.2 (App Router), React 18, TypeScript |
| Styling | Tailwind CSS, Radix UI primitives, CVA (class-variance-authority) |
| Charts | Recharts |
| Maps | Leaflet / react-leaflet |
| Tables | @tanstack/react-table |
| Real-time | Socket.IO client |
| Notifications | Sonner (toasts) |
| Icons | lucide-react |

---

## 1. App Shell & Bootstrap

```mermaid
graph TD
    RootLayout["layout.tsx (Root)"]
    Providers["providers.tsx"]
    ThemeCtx["ThemeContext"]
    SocketCtx["SocketContext"]
    DashCtx["DashboardContext"]
    Sidebar["Sidebar.tsx"]
    ErrorBoundary["ErrorBoundary"]
    ChatWidget["ChatWidget (global floating)"]
    ThemedToaster["ThemedToaster"]
    AlertSoundHandler["AlertSoundHandler"]
    Pages["Page Content"]

    RootLayout --> Providers
    Providers --> ThemeCtx
    ThemeCtx --> SocketCtx
    SocketCtx --> DashCtx
    DashCtx --> Sidebar
    Sidebar --> ErrorBoundary
    ErrorBoundary --> Pages
    RootLayout --> ChatWidget
    RootLayout --> ThemedToaster
    RootLayout --> AlertSoundHandler
```

| File | Role |
|---|---|
| `src/app/layout.tsx` | Root HTML, metadata, global CSS, mounts Providers and floating widgets |
| `src/app/providers.tsx` | Nests all context providers and the Sidebar shell |

---

## 2. Routing — All Pages

| Route | Page File | Feature |
|---|---|---|
| `/` | `app/page.tsx` | Main Dashboard |
| `/login` | `app/login/page.tsx` | Authentication |
| `/alerts` | `app/alerts/page.tsx` | Alerts Management |
| `/tickets` | `app/tickets/page.tsx` | Ticket Management |
| `/towers` | `app/towers/page.tsx` | Tower Map |
| `/dispatch` | `app/dispatch/page.tsx` | Field Dispatch |
| `/analytics` | `app/analytics/page.tsx` | Analytics |
| `/noc-scorecard` | `app/noc-scorecard/page.tsx` | NOC Scorecard |
| `/command-center` | `app/command-center/page.tsx` | AI Command Center |
| `/command-center/copilot` | `app/command-center/copilot/page.tsx` | Executive Copilot |
| `/query` | `app/query/page.tsx` | TelCortex Natural Language Query |
| `/sim` | `app/sim/page.tsx` | Simulation |
| `/chatbot` | `app/chatbot/page.tsx` | Chatbot Full Page |
| `/settings` | `app/settings/page.tsx` | Settings |
| `/actions` | `app/actions/page.tsx` | Action Queue |

### Layout nesting

```mermaid
graph TD
    RootLayoutNode["app/layout.tsx"]
    ProvidersNode["app/providers.tsx"]
    CCLayout["app/command-center/layout.tsx\n(adds DemoExecutiveContext)"]
    CopilotLayout["app/command-center/copilot/layout.tsx\n(metadata only)"]
    AllOtherPages["All other pages"]
    CCPage2["command-center/page.tsx"]
    CopilotPage["command-center/copilot/page.tsx"]

    RootLayoutNode --> ProvidersNode
    ProvidersNode --> AllOtherPages
    ProvidersNode --> CCLayout
    CCLayout --> CCPage2
    CCLayout --> CopilotLayout
    CopilotLayout --> CopilotPage
```

---

## 3. State Management

No Redux, Zustand, or Recoil. State is managed entirely via React Contexts, local component state, and custom hooks.

```mermaid
graph LR
    subgraph contexts [React Contexts]
        ThemeCtx2["ThemeContext\n(dark/light, localStorage)"]
        SocketCtx2["SocketContext\n(Socket.IO events:\nagentEvents, alerts,\ntickets, streamState)"]
        DashCtx2["DashboardContext\n(/api/metrics/dashboard,\nrefreshKey, triggerRefresh)"]
        DemoCtx["DemoExecutiveContext\n(exec mode, demo mode,\nscenario id, localStorage)\nscoped to /command-center"]
    end
    subgraph hooks [Custom Hooks]
        useApi["useApi\n(data / loading / error /\nexecute / reset per call)"]
        useSocket["useSocket\n(internal socket\nsubscription helper)"]
        useNotifications["useNotifications\n(sound + browser\nnotification prefs)"]
    end
    subgraph auth [Auth Storage]
        AuthLib["src/lib/auth.ts\n(JWT in localStorage:\nTelCortex_token, TelCortex_user)"]
    end
    SocketCtx2 -->|"batch complete / stream active"| DashCtx2
```

| Context | File | Scope |
|---|---|---|
| ThemeContext | `src/contexts/ThemeContext.tsx` | Global |
| SocketContext | `src/contexts/SocketContext.tsx` | Global |
| DashboardContext | `src/contexts/DashboardContext.tsx` | Global |
| DemoExecutiveContext | `src/contexts/DemoExecutiveContext.tsx` | `/command-center` subtree only |

---

## 4. Data Flow Architecture

```mermaid
flowchart TD
    Browser["Browser"]
    NextProxy["Next.js /api/* Proxy\n(next.config.js rewrite)"]
    Backend["Backend API\n(http://127.0.0.1:4444)"]
    SocketIO["Socket.IO Server"]

    Browser -->|"REST /api/*"| NextProxy
    NextProxy -->|"Proxied request + JWT"| Backend
    Backend -->|"JSON response"| NextProxy
    NextProxy -->|"Response"| Browser

    Browser -->|"WebSocket WS_URL"| SocketIO
    SocketIO -->|"agent_event\nbatch_progress\nalert_created\nticket_created\nstream_state"| SocketCtx3["SocketContext"]
    SocketCtx3 -->|"refreshKey bump on batch complete"| DashCtx3["DashboardContext"]
    DashCtx3 -->|"re-fetch /api/metrics/dashboard"| Backend
    SocketCtx3 -->|"live event arrays"| LiveFeeds["LiveActivityFeed\nLiveAutomationFeed\nAlertsFeed\nTicketsFeed"]
    SocketCtx3 -->|"alert sound trigger"| AlertSoundHandler2["AlertSoundHandler"]
```

### Networking layer

| Utility | Location | Responsibility |
|---|---|---|
| `apiFetch` | `src/lib/utils.ts` | JSON fetch to API_URL, attaches Bearer JWT, redirects to `/login` on 401 |
| `getSocket` / `disconnectSocket` | `src/lib/socket.ts` | Socket.IO singleton connection management |
| `saveToken` / `getToken` / `clearAuth` | `src/lib/auth.ts` | localStorage JWT read/write/clear |

---

## 5. Feature Areas & Component Map

### Dashboard (`/`)

```mermaid
graph TD
    DashPage["Dashboard Page (/)"]
    Header["Header.tsx\n(/api/auth/status)"]
    KPIBar["TelecomKPIBar.tsx\n(telecom KPI strip)"]
    AgentStatus["AgentStatusCards.tsx\n(/api/agents/status, /api/agents/accuracy)"]
    MetricsCharts["MetricsCharts.tsx\n(Recharts — /api/metrics/*)"]
    LiveActivity["LiveActivityFeed.tsx\n(socket agentEvents)"]
    LiveAuto["LiveAutomationFeed.tsx\n(/api/actions/recent)"]
    ActionQueue["ActionQueue.tsx\n(/api/actions/* approve/reject)"]
    CDRUpload["CDRUpload.tsx\n(/api/cdr/* upload/demo/stream)"]
    QueryPanel["QueryPanel.tsx\n(/api/query/ NL interface)"]

    DashPage --> Header
    DashPage --> KPIBar
    DashPage --> AgentStatus
    DashPage --> MetricsCharts
    DashPage --> LiveActivity
    DashPage --> LiveAuto
    DashPage --> ActionQueue
    DashPage --> CDRUpload
    DashPage --> QueryPanel
```

### Alerts (`/alerts`)

| Component | Role |
|---|---|
| `AlertsTable.tsx` | Tabular view of alerts, bulk actions |
| `AlertsFeed.tsx` | Card/feed view, alert summary, resolve/feedback |
| `AlertDetail.tsx` | Single alert detail, CDR link, resolve/feedback |
| `AgentFindings.tsx` | Per-agent alert findings |
| `RemediationActions.tsx` | Fetch and take remediation actions by resource type/id |

### Tickets (`/tickets`)

| Component | Role |
|---|---|
| `TicketsTable.tsx` | Tabular tickets with resolve action |
| `TicketsFeed.tsx` | Open tickets feed with aggregate stats |
| `TicketDetail.tsx` | Single ticket detail, resolve/update |

### Towers (`/towers`)

| Component | Role |
|---|---|
| `TowerMap.tsx` | Interactive Leaflet map consuming `/api/towers/` |
| `TowerMapFitBounds.tsx` | Auto-fits map viewport to marker bounds |

### Analytics (`/analytics`)

| Component | Role |
|---|---|
| `MetricsCharts.tsx` | Recharts visualizations with `TimeRangeSelector` |
| `SLAReport.tsx` | SLA performance report and trend |
| `SLACountdown.tsx` | Countdown timer to SLA breach |
| `RetentionCard.tsx` | Data retention statistics and cleanup |

### CDR Flow (used across `/`, `/alerts`, `/tickets`)

| Component | Role |
|---|---|
| `CDRUpload.tsx` | Upload, demo trigger, reset, streaming controls |
| `CDRTable.tsx` | CDR record listing from API |
| `CDRDetail.tsx` | Single CDR record with agent analysis results |

### NOC Scorecard (`/noc-scorecard`)

| Component | Role |
|---|---|
| `AgentStatusCards.tsx` | Agent health, status, accuracy metrics |
| `AgentConfig.tsx` | Agent configuration editor, health probes, query probes |

### Command Center (`/command-center`)

```mermaid
graph TD
    CCLayout2["CommandCenterLayout\n(wraps with DemoExecutiveContext)"]
    CCPage3["CommandCenterPage"]
    CCHero["CommandCenterHero\n(headline section)"]
    IncidentIntel["LiveIncidentIntelligence\n(/api/command-center/*)"]
    PredNetwork["PredictiveNetworkPanel\n(predictive insights)"]
    AITimeline["AIOperationsTimeline\n(AI operation history)"]
    AIActions["AIRecommendedActions\n(/api/command-center/execute-recommended)"]
    AgentMatrix["AgentCollaborationMatrix\n(multi-agent visualization)"]
    BizImpact["BusinessImpactSimulation\n(what-if impact UI)"]
    ExecSummary["ExecutiveAISummaryPanel\n(executive summary)"]
    ExecRisk["ExecutiveRiskPanel\n(risk posture)"]
    OrchStrip["OrchestrationStatusStrip\n(orchestration status)"]
    UnifiedBanner["UnifiedDecisionBanner\n(unified decision view)"]
    LifecycleRail["IntelligenceLifecycleRail\n(intelligence lifecycle stages)"]
    DemoBar["CommandCenterDemoBar\n(demo trigger bar)"]
    DemoRunner["DemoScenarioRunner\n(/api/cdr/demo)"]
    DemoNarrator["StepByStepDemoNarrator\n(guided narration)"]

    CCLayout2 --> CCPage3
    CCPage3 --> CCHero
    CCPage3 --> IncidentIntel
    CCPage3 --> PredNetwork
    CCPage3 --> AITimeline
    CCPage3 --> AIActions
    CCPage3 --> AgentMatrix
    CCPage3 --> BizImpact
    CCPage3 --> ExecSummary
    CCPage3 --> ExecRisk
    CCPage3 --> OrchStrip
    CCPage3 --> UnifiedBanner
    CCPage3 --> LifecycleRail
    CCPage3 --> DemoBar
    DemoBar --> DemoRunner
    DemoRunner --> DemoNarrator
```

### Executive Copilot (`/command-center/copilot`)

| File | Role |
|---|---|
| `CopilotStructuredResponse.tsx` | Renders structured AI executive responses |
| `src/lib/copilot-types.ts` | TypeScript types for copilot response shapes |
| `src/lib/command-center-types.ts` | Shared command-center domain types |
| `src/lib/export-operational-summary.ts` | Export helper for operational summary reports |

### TelCortex Query (`/query`)

- `QueryPanel.tsx` — Natural language query interface posting to `/api/query/` and rendering results with markdown

### Chatbot (global floating + `/chatbot` full page)

- `ChatWidget.tsx` — Always-visible floating chat button mounted in root layout; calls `/api/chatbot/message` for replies and `/api/chatbot/escalate` to create tickets

### Dispatch (`/dispatch`)

- Consumes `/api/dispatch/*` endpoints for creating and managing field dispatch assignments

### Actions (`/actions`)

- `ActionQueue.tsx` — Approve or reject AI-proposed remediation actions via `/api/actions/*`

---

## 6. Shared UI Primitives (`src/components/ui/`)

| Component | Description |
|---|---|
| `badge.tsx` | Status/count badge atom |
| `button.tsx` | Button with CVA variant system |
| `card.tsx` | Card layout container |
| `input.tsx` | Styled text input |
| `progress.tsx` | Radix UI progress bar |
| `data-table.tsx` | Full-featured table on @tanstack/react-table |
| `tabs.tsx` | Radix UI tab strip |
| `scroll-area.tsx` | Radix UI scroll area |
| `skeleton.tsx` | Loading placeholder skeleton |
| `slide-over.tsx` | Sliding side-panel for detail views |
| `time-range-selector.tsx` | Shared time range picker for analytics |
| `connection-banner.tsx` | Warning banner on backend/socket disconnection |
| `error-boundary.tsx` | React error boundary wrapping main content area |
| `themed-toaster.tsx` | Sonner toast container aware of dark/light theme |
| `alert-sound-handler.tsx` | Wires socket alert events to browser audio |

---

## 7. Backend API Surface

| Domain | Endpoints consumed |
|---|---|
| Auth | `/api/auth/login`, `/api/auth/status` |
| Metrics | `/api/metrics/dashboard`, `/api/metrics/*` |
| Alerts | `/api/alerts/*` |
| Tickets | `/api/tickets/*` |
| Towers | `/api/towers/` |
| CDR | `/api/cdr/*`, `/api/cdr/demo` |
| Agents | `/api/agents/status`, `/api/agents/accuracy`, `/api/agents/config*` |
| Query | `/api/query/` |
| Actions | `/api/actions/*` |
| Dispatch | `/api/dispatch/*` |
| Command Center | `/api/command-center/*` |
| Chatbot | `/api/chatbot/message`, `/api/chatbot/escalate` |
| Simulation | `/api/sim/*` |
| Admin | `/api/admin/*` |
| Health | `/api/health` |

---

## 8. Navigation — Sidebar Groups

`src/components/layout/Sidebar.tsx` provides responsive navigation across mobile, tablet, and desktop breakpoints. Badge counts on Alerts and Tickets are sourced live from `DashboardContext`.

| Group | Items |
|---|---|
| Core | Dashboard, Alerts (live badge), Tickets (live badge), Towers |
| Operations | Dispatch, Analytics, NOC Scorecard, Actions |
| AI | Command Center, Copilot, TelCortex Query, Simulation, Chatbot |
| System | Settings, User Manual |

---

## 9. Authentication Flow

```mermaid
flowchart LR
    Login["LoginPage\n(/login)"]
    AuthLib2["auth.ts\n(saveToken, getToken, clearAuth)"]
    LocalStorage["localStorage\n(TelCortex_token\nTelCortex_user)"]
    apiFetch2["apiFetch\n(reads token, attaches\nAuthorization: Bearer)"]
    BackendAPI["Backend API"]
    Redirect["Redirect to /login\n(on 401 response)"]

    Login -->|"POST /api/auth/login"| BackendAPI
    BackendAPI -->|"JWT token"| AuthLib2
    AuthLib2 --> LocalStorage
    apiFetch2 -->|"reads JWT"| LocalStorage
    apiFetch2 -->|"all API requests"| BackendAPI
    BackendAPI -->|"401 Unauthorized"| Redirect
    Redirect --> Login
```

---

## 10. Full Source File Inventory (`src/`)

### App (`src/app/`)

```
app/
├── layout.tsx                        # Root layout, global providers, floating widgets
├── providers.tsx                     # Context provider nesting + Sidebar shell
├── globals.css                       # Global Tailwind CSS
├── page.tsx                          # Dashboard (/)
├── login/page.tsx                    # Login (/login)
├── alerts/page.tsx                   # Alerts (/alerts)
├── tickets/page.tsx                  # Tickets (/tickets)
├── towers/page.tsx                   # Tower map (/towers)
├── dispatch/page.tsx                 # Dispatch (/dispatch)
├── analytics/page.tsx                # Analytics (/analytics)
├── noc-scorecard/page.tsx            # NOC Scorecard (/noc-scorecard)
├── actions/page.tsx                  # Action Queue (/actions)
├── query/page.tsx                    # TelCortex Query (/query)
├── sim/page.tsx                      # Simulation (/sim)
├── chatbot/page.tsx                  # Chatbot full page (/chatbot)
├── settings/page.tsx                 # Settings (/settings)
├── command-center/
│   ├── layout.tsx                    # Adds DemoExecutiveContext
│   ├── page.tsx                      # Command Center (/command-center)
│   └── copilot/
│       ├── layout.tsx                # Metadata passthrough
│       └── page.tsx                  # Executive Copilot (/command-center/copilot)
```

### Contexts (`src/contexts/`)

```
contexts/
├── ThemeContext.tsx                   # Dark/light theme + localStorage persistence
├── SocketContext.tsx                  # Socket.IO events and live state
├── DashboardContext.tsx               # Dashboard metrics, refreshKey
└── DemoExecutiveContext.tsx           # Demo/executive mode (command-center only)
```

### Hooks (`src/hooks/`)

```
hooks/
├── useApi.ts                          # Per-call REST wrapper (data/loading/error/execute)
├── useSocket.ts                       # Internal socket event subscription helper
└── useNotifications.ts               # Sound + browser notification preferences
```

### Lib (`src/lib/`)

```
lib/
├── utils.ts                           # apiFetch, API_URL, WS_URL, cn() helper
├── socket.ts                          # getSocket / disconnectSocket singleton
├── auth.ts                            # JWT localStorage helpers
├── command-center-types.ts            # Command center domain TypeScript types
├── copilot-types.ts                   # Copilot response TypeScript types
└── export-operational-summary.ts      # Operational summary export helper
```

### Components (`src/components/`)

```
components/
├── branding/
│   └── TelcortexLogo.tsx              # Logo used in shell and login
├── chatbot/
│   └── ChatWidget.tsx                 # Global floating chat (message + escalate)
├── copilot/
│   └── CopilotStructuredResponse.tsx  # Structured executive copilot response renderer
├── layout/
│   ├── Sidebar.tsx                    # Primary responsive navigation
│   └── UserManual.tsx                 # In-app user manual / help overlay
├── command-center/                    # 21 components for /command-center
│   ├── AIRecommendedActions.tsx
│   ├── AIOperationsTimeline.tsx
│   ├── AgentCollaborationMatrix.tsx
│   ├── BusinessImpactSimulation.tsx
│   ├── CommandCenterDemoBar.tsx
│   ├── CommandCenterHero.tsx
│   ├── CommandCenterProviders.tsx
│   ├── ConfidenceBar.tsx
│   ├── DemoScenarioRunner.tsx
│   ├── ExecutiveAISummaryPanel.tsx
│   ├── ExecutiveRiskPanel.tsx
│   ├── IntelligenceLifecycleRail.tsx
│   ├── LiveIncidentIntelligence.tsx
│   ├── OrchestrationStatusStrip.tsx
│   ├── PredictiveNetworkPanel.tsx
│   ├── PriorityTierBadge.tsx
│   ├── SeverityBadge.tsx
│   ├── StepByStepDemoNarrator.tsx
│   ├── StorySection.tsx
│   ├── UnifiedDecisionBanner.tsx
│   └── orchestration-labels.ts
├── dashboard/                         # 25 components for dashboard and shared pages
│   ├── ActionQueue.tsx
│   ├── AgentConfig.tsx
│   ├── AgentFindings.tsx
│   ├── AgentStatusCards.tsx
│   ├── AlertDetail.tsx
│   ├── AlertsFeed.tsx
│   ├── AlertsTable.tsx
│   ├── CDRDetail.tsx
│   ├── CDRTable.tsx
│   ├── CDRUpload.tsx
│   ├── Header.tsx
│   ├── LiveActivityFeed.tsx
│   ├── LiveAutomationFeed.tsx
│   ├── MetricsCharts.tsx
│   ├── QueryPanel.tsx
│   ├── RemediationActions.tsx
│   ├── RetentionCard.tsx
│   ├── SLACountdown.tsx
│   ├── SLAReport.tsx
│   ├── TelecomKPIBar.tsx
│   ├── TicketDetail.tsx
│   ├── TicketsFeed.tsx
│   ├── TicketsTable.tsx
│   ├── TowerMap.tsx
│   └── TowerMapFitBounds.tsx
└── ui/                                # 15 shared primitives
    ├── alert-sound-handler.tsx
    ├── badge.tsx
    ├── button.tsx
    ├── card.tsx
    ├── connection-banner.tsx
    ├── data-table.tsx
    ├── error-boundary.tsx
    ├── input.tsx
    ├── progress.tsx
    ├── scroll-area.tsx
    ├── skeleton.tsx
    ├── slide-over.tsx
    ├── tabs.tsx
    ├── themed-toaster.tsx
    └── time-range-selector.tsx
```
