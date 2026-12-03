# CloudLabs Workshop Operations Dashboard

A live operations view for a seeded Azure workshop cohort of 120 learner lab environments. The dashboard is built to scan quickly: failures are called out in the table, long-running steps are easy to spot, and session cost and completion are calculated by the backend.

## Run

Requires Python 3.10 or newer. The dashboard works without third-party packages or a build step.

```powershell
python server.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Keep the terminal running while using the dashboard. The table polls every five seconds; use **Refresh now** to fetch immediately.

## Included

- 120 seeded environments across provisioning, ready, in-use, failed, and deprovisioned states.
- Server-side state filtering, search, sorting, completion and spend aggregation.
- Session spend estimate based on each environment's runtime and VM hourly rate.
- A real `POST /api/environments/{id}/reprovision` action for failed labs.
- Small server-side state drift and in-use progress movement.
- Loading, error, empty, and full-cohort table states.
- Keyboard friendly search (`/`) and clear filters (`Escape`).
- On-demand at-risk review. It flags failed labs and in-use learners on a step for at least 20 minutes, then optionally asks the configured model for grounded reasons and instructor actions.

## API

- `GET /api/environments?state=&q=&sort=&order=` returns the filtered rows and unfiltered session summary.
- `POST /api/environments/LAB-017/reprovision` starts reprovisioning a failed environment. The change appears on the next fetch.
- `POST /api/at-risk` generates an at-risk summary. It is called only when the instructor presses **Generate at-risk summary**, not during five-second polling.

## Optional local AI setup

The rule-based review works without Ollama. To enable the local LangChain summary:

1. Install and run Ollama, then download `llama3.2:3b` with `ollama pull llama3.2:3b` if it is not already installed.
2. Install the optional LangChain packages: `python -m pip install -r ai/requirements.txt`.
3. Run `python server.py`, open the dashboard, and click **Generate at-risk summary**.

The local request contains lab IDs and operational fields only; learner email addresses are excluded. If Ollama, the model, or the Python packages are unavailable, the endpoint returns rule-based flags with a notice. See [ai/README.md](ai/README.md) for setup details and model configuration.

## Design and AI-assistant note

Design intent: a compact, sortable operations table puts failures and long-running in-use labs ahead of decorative charts. The optional model summary is on demand so normal polling does not trigger model calls. An AI assistant helped draft the implementation; I rejected the generic four-stat-card-plus-chart dashboard pattern and kept the focus on scanning the 120 learner rows.
