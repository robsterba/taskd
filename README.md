# taskd

A lightweight, self-hosted task management application with REST API and web GUI.

## Screenshots

**Main page (both dark variants)**

<table>
  <tr>
    <td width="50%" align="center">Dark (Blue)</td>
    <td width="50%" align="center">Dark (AMOLED Black)</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/Main_page_night.png" alt="Main page, dark blue theme"></td>
    <td><img src="docs/screenshots/Main_page_amoled.png" alt="Main page, AMOLED black theme"></td>
  </tr>
</table>

**Task detail (light and dark themes)**

<table>
  <tr>
    <td width="50%" align="center">Light theme</td>
    <td width="50%" align="center">Dark theme</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/task_view_light.png" alt="Task detail, light theme"></td>
    <td><img src="docs/screenshots/task_view_dark.png" alt="Task detail, dark theme"></td>
  </tr>
</table>

**Task created by n8n automation** — automated tasks carry a `source` tag and filterable tags

![Task created by n8n automation](docs/screenshots/n8n_integration.png)

**Container updates integration view (light and dark themes)**

<table>
  <tr>
    <td width="50%" align="center">Light theme</td>
    <td width="50%" align="center">Dark theme</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/container_updates_light.png" alt="Container updates view, light theme"></td>
    <td><img src="docs/screenshots/container_updates_dark.png" alt="Container updates view, dark theme"></td>
  </tr>
</table>

**Image update detail** — key/value facts render as a grid, with digests shortened and click-to-copy

![Image update detail](docs/screenshots/container_updates_detail.png)

## Features

- **Task Management**: Create, read, update, delete tasks with full CRUD support
- **Tags**: Auto-created, case-insensitive tags with color support
- **Subtasks**: One-level deep subtask nesting
- **Recurring Tasks**: Daily/weekly/monthly/yearly recurrence rules with overdue roll-forward and optional end dates
- **Outcome Plans**: Import an AI-authored plan and track it as daily/weekly/monthly tasks against a defined outcome — small plans or year-long ones (see [Outcome Plans](#outcome-plans))
- **Filtering**: Filter by status, priority, tag, due date, or search text
- **Due-Horizon Chips**: All / Today / This week / Later quick filters with live counts on the main list; overdue and undated tasks count as today's work
- **Sorting**: Sort by created, updated, due date, priority, or name
- **Web GUI**: Responsive React frontend served from the same container
- **Multi-User**: Password accounts with per-user data isolation, an admin role, and per-user API tokens — your family signs in and sees only their own tasks and outcomes (see [Multi-User Support](#multi-user-support))
- **Integration Views**: Tasks created by integrations (e.g. docker-update-checker) get their own read-oriented GUI tab — summary strip, search, and one collapsible card per host — instead of cluttering the main list
- **Deployment Triggers**: Completing a docker-update-checker image row fires the matching Semaphore stack-update job (per stack; host-level for the parent task), with a toast confirming the triggered job. Completions by the integration itself never trigger; failures block the completion.
- **API**: Full REST API with OpenAPI documentation at `/docs`
- **Home Assistant**: Native to-do list integration via [ha-taskd](https://github.com/robsterba/ha-taskd)
- **n8n**: API endpoints purpose-built for workflow automation
- **Webhooks**: Push task events to external URLs with HMAC-SHA256 signatures
- **Authentication**: Password sign-in with session cookies, personal API tokens, and the legacy `TASKD_API_KEY` gate for single-user setups; login throttling on by default
- **Theme Support**: Light theme plus two dark themes (Blue and AMOLED Black) with system preference detection

## GUI Features

### Due-Horizon Chips

The main task list has a chip row under the quick-add: **All · Today · This week · Later**, each with a live count, so what's due today versus later is visible at a glance. Clicking a chip filters the list to that horizon.

- **Today** — overdue tasks, tasks due today, and tasks without a due date (undated work is always actionable, so it never drops off your doing list)
- **This week** — tasks due within the next 7 days
- **Later** — everything due beyond that

Buckets are disjoint and computed in your browser's timezone. Counts respect the active status, tag, and search filters; the selected horizon persists across sessions, and Clear Filters resets it to All.

### Outcome Plans

An outcome is a targeted result you want to reach — "become fluent in Spanish this year", "ship a side project by June" — pursued through a structured plan of recurring habits, milestones, and one-off tasks. The plan itself is authored outside taskd (typically with an AI assistant's help); taskd provides the format, imports the plan, and turns it into trackable tasks.

The flow:

1. Open the **Outcomes** tab and click **Download template** to get the reference plan format (a filled example plan). **Copy AI prompt** puts a ready-to-paste prompt — template and format rules included — on your clipboard; hand it to your chatbot with your goal.
2. The AI produces a plan in exactly that format. Back in taskd, click **Import plan**, paste it (or load the file), and **Preview** shows precisely what will be created — counts, due dates, and any warnings — without saving anything.
3. **Import** creates the outcome and its tasks. Habits, milestones, and tasks all land in your main task list like ordinary tasks (completing them from Home Assistant or n8n works as usual); the Outcomes page rolls up progress per outcome.

How the plan maps onto tasks:

- **habits** become recurring tasks. taskd keeps *one* active occurrence of each and rolls it forward as you complete it — completing an overdue daily occurrence skips the missed days and lands the next one tomorrow, and weekly habits keep their weekday. Habits can be bounded in time (`start`/`end`); a habit without an `end` is bounded by the plan's `target_date`.
- **milestones** become dated one-off tasks (auto-tagged `milestone` plus any tags the plan gives them, e.g. `q1`).
- **tasks** become ordinary one-off tasks.
- Every item carries the plan's tags (so the `spanish` tag filters a whole outcome) and the `outcome` source. Deleting an outcome keeps its tasks, just unlinked.

Plans resolve dates against their `start_date`: absolute (`2027-03-31`) or relative (`{months: 3}`, `{weeks: 6}`, `{days: 7}`), so a plan is reusable whenever you import it. Importing a plan twice is rejected — outcome names are unique.

The Outcomes page shows each outcome as a card with a progress bar (completed vs. total plan items), target date, and status (active / paused / achieved / abandoned). The outcome detail view groups habits by cadence with per-habit completion counts (e.g. `×34`), lists milestones with due dates, and renders the success criteria and resource stack. The plan description — the reference material — is collapsed by default behind a clickable header so the actionable sections sit at the top, and the Tasks section shows only current work: overdue, undated, or due within the next 7 days, with year-out plan items behind a "Show N later tasks" toggle.

### Theme Toggle

The GUI supports a light theme and two dark themes. Click the theme toggle button (sun/moon icon) in the top-right corner to switch between light and your preferred dark theme. Choose the dark variant (Blue or AMOLED Black) in Settings; it applies immediately while in dark mode. Your preference is saved to localStorage and will persist across sessions. On first visit, the app automatically detects your system's color scheme preference.

### Integration Views

Tasks created by integrations such as [docker-update-checker](https://github.com/robsterba/docker-update-checker) appear in their own tab in the GUI instead of the main task list. A tab appears automatically once the integration has created at least one task (integrations are identified by the `source` field they send when creating tasks; `docker-update-checker` is preconfigured). Manage the tabs in Settings: rename them, hide them (their tasks move back into the main list), or add new ones for any other `source`.

Integration views are read-oriented. Instead of the generic filter panel they show a summary strip (pending / done / group counts), a search box, and status and sort controls; the quick-add input is hidden. Tasks with subtasks render as one collapsible card per parent task with the full subtask checklist — every row opens the normal detail view, and its checkbox changes the status. The Container Updates view additionally recognizes docker-update-checker's structure: one host card per `Container updates: <host>` task, one row per `Update <image>` subtask, a per-host pending count, and image digests shown shortened with click-to-copy on the detail page.

## Quick Start

### Using Docker Compose

```bash
# Start the application
docker-compose up -d

# View logs
docker-compose logs -f

# Stop the application
docker-compose down
```

The application will be available at:
- GUI: http://localhost:8000
- API Docs: http://localhost:8000/docs
- Health: http://localhost:8000/api/v1/health

### Using Docker Directly

```bash
# Build the image
docker build -t taskd .

# Run with data volume
docker run -d \
  --name taskd \
  -p 8000:8000 \
  -v taskd_data:/data \
  --restart unless-stopped \
  taskd
```

## API Endpoints

### Tasks
- `GET /api/v1/tasks` - List tasks with filtering
- `POST /api/v1/tasks` - Create a task
- `GET /api/v1/tasks/{id}` - Get a single task
- `PATCH /api/v1/tasks/{id}` - Update a task
- `DELETE /api/v1/tasks/{id}` - Delete a task
- `POST /api/v1/tasks/{id}/complete` - Mark task as complete
- `GET /api/v1/tasks/changed?since=...` - Get changed tasks
- `GET /api/v1/tasks/sources` - List distinct task creation sources

### Tags
- `GET /api/v1/tags` - List all tags
- `PATCH /api/v1/tags/{name}` - Update a tag
- `DELETE /api/v1/tags/{name}` - Delete a tag

### Outcomes
- `GET /api/v1/outcomes` - List outcomes with progress summaries
- `GET /api/v1/outcomes/{id}` - One outcome with its habits, milestones, and tasks
- `PATCH /api/v1/outcomes/{id}` - Update an outcome (name, status, dates, success criteria)
- `DELETE /api/v1/outcomes/{id}` - Delete an outcome (tasks are kept, unlinked)
- `POST /api/v1/outcomes/import?dry_run=true` - Import an outcome plan (YAML or JSON body); with `dry_run=true`, validate and preview without creating anything
- `GET /api/v1/outcomes/template` - The reference plan template (YAML)

### Webhooks
- `GET /api/v1/webhooks` - List registered webhooks (admin)
- `POST /api/v1/webhooks` - Register a webhook (admin)
- `GET /api/v1/webhooks/{id}` - Get a single webhook (admin)
- `PATCH /api/v1/webhooks/{id}` - Update a webhook (admin)
- `DELETE /api/v1/webhooks/{id}` - Delete a webhook (admin)
- `POST /api/v1/webhooks/{id}/test` - Send a test event to the webhook URL (admin)
- `GET /api/v1/webhooks/{id}/deliveries` - List recent deliveries (admin)

### Authentication
- `GET /api/v1/auth/me` - Current identity; `setup_required: true` while no accounts exist
- `POST /api/v1/auth/bootstrap` - Create the first admin account and adopt existing data
- `POST /api/v1/auth/login` - Password login (sets the session cookie)
- `POST /api/v1/auth/logout` - End the session
- `POST /api/v1/auth/change-password` - Change your own password
- `GET /api/v1/auth/users` - List users (admin)
- `POST /api/v1/auth/users` - Create a user (admin)
- `PATCH /api/v1/auth/users/{id}` - Reset password / promote / demote / deactivate (admin)
- `GET /api/v1/auth/tokens` - List your API tokens
- `POST /api/v1/auth/tokens` - Create an API token (raw token returned once)
- `DELETE /api/v1/auth/tokens/{id}` - Revoke a token

### Health
- `GET /api/v1/health` - Health check

## Query Parameters (Tasks List)

- `status`: Filter by status (todo, in_progress, done, archived)
- `priority`: Filter by priority (low, medium, high, urgent)
- `tag`: Filter by tag name (can be repeated for AND logic)
- `source`: Filter by creation source (e.g. `docker-update-checker`)
- `exclude_source`: Exclude a creation source (can be repeated)
- `parent`: Filter by parent ("none" for top-level, or task ID for subtasks)
- `due_before`: Filter tasks due before date (ISO 8601)
- `due_after`: Filter tasks due after date (ISO 8601)
- `search`: Search in name and description
- `sort`: Sort field (created_at, updated_at, due_date, priority, name) - prefix with `-` for descending
- `limit`: Max results (1-500, default 100)
- `offset`: Pagination offset

## Task Fields

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| id | string (UUID) | auto | - | Generated server-side |
| name | string | yes | - | Max 500 characters |
| description | string | no | - | Supports markdown |
| status | enum | yes | todo | todo, in_progress, done, archived |
| priority | enum | no | medium | low, medium, high, urgent |
| due_date | datetime | no | - | ISO 8601 UTC |
| parent_task_id | string (UUID) | no | - | For subtasks |
| outcome_id | string (UUID) | no | - | Outcome this task belongs to (set by plan import) |
| recurrence | object | no | - | `{interval, interval_count, until?}` |
| source | string | auto | api | Creation source |
| tags | array | no | - | List of tag names |
| created_at | datetime | auto | - | UTC timestamp |
| updated_at | datetime | auto | - | UTC timestamp |

## Recurrence Rules

```json
{
  "interval": "daily" | "weekly" | "monthly" | "yearly",
  "interval_count": 1,
  "until": "2027-03-31"
}
```

When a recurring task is marked as done, the next occurrence is automatically created. The next occurrence anchors to the previous due date and rolls forward in whole intervals until it lands on a future day — so completing an overdue daily task skips the missed days instead of chaining them, and a weekly task keeps its weekday. The optional `until` date (set by outcome plan imports for time-bounded habits) ends the chain: once the next occurrence would fall past it, no new one spawns.

## Quick Add Syntax

In the quick add input, you can use:
- `#tag` - Add a tag
- `!priority` - Set priority (!urgent, !high, !medium, !low)

Example: `Buy groceries #shopping !high`

## n8n Integration

taskd is designed to work seamlessly with [n8n](https://n8n.io), the open-source workflow automation tool. The API endpoints are purpose-built for n8n HTTP Request nodes.

### Recommended Conventions

When creating tasks from n8n workflows:
- Always include `"source": "n8n"` (or your workflow name) to identify automated tasks
- Use the `"tags": ["automated", ...]` pattern to make automation tasks filterable in the GUI
- Tag by workflow purpose: `"backup"`, `"monitoring"`, `"alert"`, etc.
- To give an n8n workflow its own GUI tab (out of the main list), add its `source` under Settings, see [Integration Views](#integration-views)
- Authenticate with a personal API token (Settings → API tokens) sent as the `X-API-Key` header; tasks the workflow creates are owned by that token's user

### Example: Creating Tasks

Use an HTTP Request node to POST to `/api/v1/tasks`:

```json
{
  "name": "Backup database",
  "description": "Daily backup of production database",
  "tags": ["automated", "backup", "daily"],
  "source": "n8n",
  "priority": "high",
  "due_date": "2026-09-26T02:00:00Z"
}
```

### Example: Monitoring for Task Completions

Many n8n workflows need to trigger when tasks reach certain states. Use a **Schedule Trigger** (e.g., every 5 minutes) with an HTTP Request node:

**Method:** GET
**URL:** `/api/v1/tasks/changed?since={{ $now.subtract(5, 'minutes') }}`

This returns all tasks updated in the last 5 minutes. Then use an **IF** node to filter for:
- `status === "done"`
- `tags.includes("automated")`
- `source === "n8n"`

### Example: Agentic Workflows

Build workflows that react to task state changes:

1. **Trigger:** Schedule every 1-5 minutes
2. **Action:** GET `/api/v1/tasks/changed?since={{ $now.subtract(5, 'minutes') }}`
3. **Filter:** Tasks with `status === "done"` AND `tags.includes("automated")`
4. **Execute:** Your automation logic (e.g., send notification, trigger shutdown, etc.)

### Example: Daily Digest

Create a workflow that sends a daily summary:

1. **Trigger:** Schedule at 9:00 AM daily
2. **Action:** GET `/api/v1/tasks?due_before={{ $now.endOfDay() }}&status=todo`
3. **Process:** Format the results into a summary
4. **Deliver:** Send via email, Slack, or your preferred channel

### Example: Escalation Workflow

Automatically escalate overdue high-priority tasks:

1. **Trigger:** Schedule every hour
2. **Action:** GET `/api/v1/tasks?status=todo&priority=high&due_before={{ $now }}`
3. **Filter:** Tasks that are overdue
4. **Action:** PATCH each task to add `"escalated"` tag and send alert

## Webhooks

For push-based automation, register a webhook and taskd will POST an event to your URL the moment a task changes — no polling required. Point an n8n **Webhook** trigger node (or any HTTP receiver) at the URL you register:

```bash
curl -X POST http://localhost:8000/api/v1/webhooks \
  -H "Content-Type: application/json" \
  -d '{"url": "https://n8n.example.com/webhook/taskd", "events": ["task.created", "task.completed"]}'
```

The response includes a generated `secret`. Every delivery is signed: the `X-taskd-Signature` header contains the HMAC-SHA256 hex digest of the request body, computed with that secret. Verify on the receiver:

```python
import hmac, hashlib
expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
hmac.compare_digest(expected, request.headers["X-taskd-Signature"])
```

### Events

| Event | Fired when |
|-------|-----------|
| `task.created` | A task is created (one event, including any subtasks in the payload) |
| `task.updated` | A task is patched (any change, including status changes to non-done states) |
| `task.completed` | A task transitions to `done` (via PATCH or the complete endpoint) |
| `task.deleted` | A task is deleted (payload includes the subtasks that were removed with it) |

Payload shape:

```json
{
  "event": "task.created",
  "timestamp": "2026-09-28T14:32:11.123456+00:00",
  "task": { "id": "…", "name": "…", "status": "todo", "tags": ["…"], "subtasks": [ … ] }
}
```

Notes:
- Subtasks created in the same `POST /api/v1/tasks` call are nested in the payload; a subtask added later fires its own `task.created` with `parent_task_id` set.
- Completing a recurring task fires `task.completed` for the completed occurrence, followed by `task.created` for the spawned next occurrence.
- Deliveries are retried up to 3 times (5s timeout each) and the last 50 delivery results per webhook are logged, viewable via `GET /api/v1/webhooks/{id}/deliveries` or the Settings panel in the GUI.
- Webhooks are registered system-wide and fire for all tasks; filter on the receiving side by tags, source, or task fields.

## Home Assistant Integration

[ha-taskd](https://github.com/robsterba/ha-taskd) is a companion Home Assistant integration that exposes your taskd tasks as a native **to-do list entity** (`todo.taskd`). View, create, complete, rename, schedule, and delete tasks directly from HA dashboards (the built-in To-Do List card) and HA Assist voice commands.

Highlights:

- **Full task lifecycle** — create, complete/uncomplete, rename, update description, set due dates, delete
- **Quick-add syntax** — same as the taskd GUI: `#tag` tokens become tags, `!priority` sets priority
- **Recurrence support** — completing a recurring task from HA spawns the next occurrence (handled server-side by taskd)
- **Polling sync** — configurable scan interval (default 60s); changes made in the taskd GUI or via n8n appear in HA automatically
- **`taskd.create_task` service** — for HA scripts and automations
- **Source tagging** — tasks created in HA get `source: homeassistant`, so they can be filtered in the taskd GUI

Install it from HACS (add `robsterba/ha-taskd` as a custom repository of type Integration), restart Home Assistant, then add the **taskd** integration from Settings → Devices & Services and point it at your taskd base URL (e.g. `http://192.168.1.140:8000`).

## Multi-User Support

taskd supports multiple password-protected accounts, each with fully isolated data. It is designed for a household: family members sign in and see only their own tasks, outcomes, and integrations.

**What each user owns privately:**

- Tasks (including subtasks and recurring chains — the next occurrence inherits the owner), quick-add history is per browser
- Outcomes and their plan imports; outcome names are unique per user, so two people can pursue the same-named goal independently
- API tokens, created and revoked from Settings
- Integration-created tasks: an integration acting with a user's token creates *that user's* tasks (docker-update-checker runs with the admin's token, so container-update rows stay in the admin's space)

**Shared across users:**

- **Tags** are one namespace so tag names stay consistent; the tag list shows each user their own task counts. Renaming or deleting a tag affects everyone, so those actions are admin-only
- **Webhooks** are an instance-wide integration surface: admin-only to register and manage, and a webhook only receives events for the admin's own tasks

**Roles:**

- **Admin** — manages user accounts from Settings → Users (create users, reset passwords, promote/demote admins, deactivate accounts), and owns tag/webhook management
- **User** — full control over their own tasks and outcomes, self-service password change, personal API tokens

Deactivating a user keeps their tasks but locks them out immediately: sessions and API tokens stop working on the spot, and reactivation restores access. A deactivated user's history stays intact. The last active admin can never be demoted or deactivated, and an admin cannot lock out their own account.

**Turning it on (the first account):**

A fresh or upgraded install starts in single-user mode exactly as before — no accounts, no sign-in. The header shows an **Enable accounts** button; clicking it creates the first account, which becomes the admin and automatically takes over all existing tasks, outcomes, and webhooks. Sign-in is required from then on. You can ignore the button and keep running in single-user mode indefinitely.

**Adding family members:** Settings → Users → *Add user*. They sign in with the username and password you set; they can change their own password in Settings once signed in.

### Authentication

How a request authenticates, in order:

1. **Session cookie** — the GUI signs in with username/password and receives an HttpOnly, SameSite=Strict cookie (30-day sliding expiry). The browser never exposes the credential to JavaScript.
2. **API token in `X-API-Key`** — personal tokens created in Settings → API tokens, shown once at creation. Use these for Home Assistant, n8n, scripts, or anything acting as a specific user.
3. **`TASKD_API_KEY`** — the legacy single-user key. When accounts exist it maps to the first active admin, so pre-existing integrations keep working across an upgrade unchanged.

Failed password logins are throttled (5 failures per username per 5 minutes lock that username out briefly). Passwords are hashed with PBKDF2-HMAC-SHA256; tokens and sessions are stored only as SHA-256 digests.

While no accounts exist, the old behavior applies: with `TASKD_API_KEY` unset the API is open; with it set, every endpoint except `/health` and `/version` requires the `X-API-Key` header (the GUI's login screen offers an API-key unlock for this mode).

`/health` and `/version` stay unauthenticated so container healthchecks and HA setup validation keep working. `/docs` (OpenAPI) remains unauthenticated on the assumption the server is only reachable on your LAN.

Auth API endpoints (all under `/api/v1/auth`):

- `GET /auth/me` — current identity; `setup_required` is true while no accounts exist
- `POST /auth/bootstrap` — create the first admin account and adopt existing data (only valid before any accounts exist)
- `POST /auth/login` / `POST /auth/logout` — session cookie lifecycle
- `POST /auth/change-password` — self-service password change
- `POST/GET/PATCH /auth/users...` — admin-only user management
- `POST/GET/DELETE /auth/tokens...` — personal API token management

API clients switch to token auth by creating a token in Settings and sending it in the header:

```bash
curl -H "X-API-Key: t_your-personal-token" http://localhost:8000/api/v1/tasks
```

### TLS via Reverse Proxy

taskd serves plain HTTP and does not terminate TLS itself. On a LAN that is fine for cookie-based auth (cookies are marked Secure-less on purpose so they work over `http://`), but if any traffic leaves the machine or you want browser padlock + `Secure` cookies, put taskd behind a TLS-terminating reverse proxy. With [Caddy](https://caddyserver.com/):

```
taskd.example.com {
    reverse_proxy 192.168.1.140:8000
}
```

Caddy fetches and renews certificates automatically. The same pattern works for nginx, Traefik, or HAproxy's built-in TLS mode. There is nothing taskd-side to configure; cookies are SameSite=Strict and HttpOnly either way.

## Configuration

Environment variables:
- `PORT` - HTTP port (default: 8000)
- `DATA_DIR` - Database directory (default: /data)
- `TASKD_API_KEY` - Legacy API key. Before any accounts exist it gates the API as in earlier versions; once accounts exist it acts as a token for the first active admin, so existing integrations keep working. For per-user integrations, prefer personal API tokens created in Settings.
- `SEMAPHORE_URL` - Semaphore base URL (e.g. `http://192.168.1.13:3000`). With `SEMAPHORE_API_TOKEN`, enables deployment triggers: completing a docker-update-checker task from the GUI fires the matching Semaphore job instead of just marking bookkeeping.
- `SEMAPHORE_API_TOKEN` - Semaphore bearer API token.
- `SEMAPHORE_PROJECT` - Semaphore project id (default: 1).
- `SEMAPHORE_HOSTS` - Hosts to trigger deployments for (default: `boxy,moxy,foxy`). Completions on other hosts pass through as plain bookkeeping.

Trigger behavior: an image subtask (`Update <image>`) resolves its stacks from the `Stacks:` line docker-update-checker writes into the description, and fires one `Stack update - <host>:<stack>` template per stack; completing the host parent (`Container updates: <host>`) fires the per-host `Stack update - <host>` template. Requests carrying a `source` header equal to the task's source are exempt (that is docker-update-checker reconciling its own rows). Any trigger failure — Semaphore unreachable, template missing, no stack metadata — returns HTTP 502 and leaves the task uncompleted, so a "done" row always means the job actually fired.

## Versioning

taskd uses a **major.minor** versioning scheme. The version is stored in the `VERSION` file at the project root and is automatically displayed in the GUI header and available via the API.

### Current Version
The current version is displayed in the top-right of the GUI (e.g., `v1.0.0`).

### API Endpoints
- `GET /api/v1/version` - Returns `{"version": "X.Y.Z"}`
- `GET /api/v1/health` - Includes version in the response

### Updating the Version
To update the version (e.g., for a release):

1. Edit the `VERSION` file at the project root
2. Update the version number (e.g., from `1.0.0` to `1.1.0`)
3. Commit the change

The version will automatically be picked up by both the backend and frontend.

### Releases

`VERSION` is the single source of truth. To cut a release:

1. Bump `VERSION` at the project root.
2. Commit and push to `main`.
3. Tag and push the tag: `git tag v1.3.5 && git push origin v1.3.5`.

CI runs the backend test suite on every push, verifies the tag matches
`VERSION`, builds the Docker image, pushes it to
`ghcr.io/robsterba/taskd` (tagged `X.Y.Z` and `latest`), and publishes
a GitHub Release with generated notes.

**Version Format:** `MAJOR.MINOR`
- **MAJOR**: Incremented for breaking changes or significant new features
- **MINOR**: Incremented for backwards-compatible new features or improvements

## Architecture

- **Backend**: FastAPI (Python)
- **Database**: SQLite (file-based, mounted as volume)
- **Frontend**: React 18 with Vite
- **Container**: Multi-stage Docker build
  - Stage 1: Node.js for building React
  - Stage 2: Python slim for runtime
- **Single Container**: All components run in one container on port 8000

## Project Structure

```
taskd/
├── backend/           # FastAPI backend
│   └── app/           # Python application
│       ├── __init__.py
│       ├── main.py    # FastAPI app
│       ├── database.py
│       ├── models.py
│       ├── schemas.py
│       ├── routers/
│       │   ├── __init__.py
│       │   ├── tasks.py
│       │   ├── tags.py
│       │   └── outcomes.py
│       ├── services/
│       │   ├── __init__.py
│       │   ├── task_service.py
│       │   ├── tag_service.py
│       │   └── outcome_service.py
│       └── utils/
│           ├── __init__.py
│           └── recurrence.py
├── frontend/          # React frontend
│   ├── public/        # Static assets
│   │   └── favicon.svg
│   └── src/           # React source
├── docs/
│   └── screenshots/   # README screenshots
├── Dockerfile         # Multi-stage build
├── docker-compose.yml
└── README.md          # This file
```

## Development

### Backend Development

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend Development

```bash
cd frontend
npm install
npm run dev
```

The frontend dev server will proxy API requests to http://localhost:8000.

## Testing

Test the API using curl:

```bash
# Create a task
curl -X POST http://localhost:8000/api/v1/tasks \
  -H "Content-Type: application/json" \
  -d '{"name": "Test task", "tags": ["test"]}'

# List tasks
curl http://localhost:8000/api/v1/tasks

# Get a task
curl http://localhost:8000/api/v1/tasks/<id>

# Update a task
curl -X PATCH http://localhost:8000/api/v1/tasks/<id> \
  -H "Content-Type: application/json" \
  -d '{"status": "done"}'

# Delete a task
curl -X DELETE http://localhost:8000/api/v1/tasks/<id>
```

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
