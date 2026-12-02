# clawhunt-2066-opp-close-feedback

Opportunity close endpoint of the membership space platform: closing an
opportunity records the outcome, writes the satisfaction scores back, publishes
`opportunity.closed`, refreshes the historical result counters of the candidate
company, creates the `cooperated` relation and writes the closing summary to the
timeline of both companies.

Delivered scope of ticket 2066:

| Item | Location |
| --- | --- |
| `POST /api/opps/{id}/close` | `app/api.py` |
| `POST /api/opps/{id}/reopen` (90 day window) | `app/api.py` |
| Request and response schemas | `app/schemas.py` |
| Close and reopen rules | `app/services/close.py` |
| `opportunity.closed` bus and subscribers | `app/events.py`, `app/services/close.py` |
| CRM timeline port and stub | `app/integrations/crm.py` |
| Schema migration | `migrations/versions/0001_opp_close.py` |
| Test suite | `tests/` (84 cases) |
| Evidence logs | `docs/checks/` |

## 1. Dependencies

* Python 3.11 or newer
* PostgreSQL 16 (the schema uses `uuid`, `timestamptz` and a unique constraint)
* The Python packages in `requirements.txt`: SQLAlchemy 2, psycopg 3, alembic,
  FastAPI, pydantic 2; `requirements-dev.txt` adds pytest and httpx

```
python -m pip install -r requirements-dev.txt
```

No third party analytics or model SDK is used, so no request leaves the
deployment.

## 2. Configuration

Every value is read from the environment. The code holds no fallback for the
database URL, the reopen window or the CRM mode, so a missing variable fails at
startup instead of silently pointing the service somewhere else.

| Variable | Meaning |
| --- | --- |
| `OPPCLOSE_DATABASE_URL` | SQLAlchemy URL of the PostgreSQL 16 database |
| `OPPCLOSE_ADMIN_DATABASE_URL` | maintenance connection used by `scripts/prepare_db.py` to create the database |
| `OPPCLOSE_HOLD_WINDOW_DAYS` | number of days an opportunity on hold can be reopened (the requirement uses 90) |
| `OPPCLOSE_CRM_MODE` | `stub` until S2-CRM publishes its client |
| `OPPCLOSE_CRM_BASE_URL` | base URL of S2-CRM, empty while the stub is in use |
| `OPPCLOSE_TEST_DATABASE_URL` | database the test suite runs against |

Set the variables in your shell or in the process manager of the deployment.
`.env.example` lists them with the documented values.

## 3. Prepare the database

With Docker the database comes up on port 55432 and the schema is created by the
same script:

```
docker compose up -d
set OPPCLOSE_DATABASE_URL=postgresql+psycopg://postgres:postgres@127.0.0.1:55432/clawhunt2066
set OPPCLOSE_ADMIN_DATABASE_URL=postgresql+psycopg://postgres:postgres@127.0.0.1:55432/postgres
python scripts/prepare_db.py
```

Without Docker, point the two variables at an existing PostgreSQL 16 instance and
run the same script; it creates the database when it is missing and then runs the
migration to the head revision.

```
python scripts/prepare_db.py
```

Expected tail of the output:

```
target database: clawhunt2066
alembic upgrade head: exit 0
server: PostgreSQL 16.16
tables on clawhunt2066: 8
  alembic_version: 1 rows
  company: 0 rows
  ...
READY
```

The script creates the database when it is missing and then runs the alembic
migration to the head revision. It drops nothing, so it is safe to repeat.

## 4. Caller identity

Every request names the tenant it acts for. Both headers are mandatory and are
answered with 422 when missing or malformed, so a caller that knows an identifier
from another organisation gets 404 and no row is written for it:

```
X-Org-Id: <uuid>
X-Site-Id: <uuid>
X-Actor: <free text label, optional>
```

## 5. Run the service

```
python -m uvicorn app.main:app --port 8080
```

The OpenAPI document is served at the /docs and /openapi.json paths of that port.
The liveness probe answers on the `/health` path with `{"status": "ok"}`.

Example close request body (the identifier comes from the opportunity table):

```json
{
  "outcome": "deal",
  "deal_cents": 128000,
  "feedback_a": 5,
  "feedback_b": 4,
  "summary": "双方就年度场地与资源对接达成合作"
}
```

## 6. Run the tests

```
python -m pytest -o addopts= -q
```

Expected last line of a green run:

```
84 passed, 1 warning in 101.49s (0:01:41)
```

The suite needs the PostgreSQL 16 database prepared in step 3 and the
`OPPCLOSE_TEST_DATABASE_URL` variable pointing at it. It truncates the business
tables before every case, so use a dedicated database.

## 6. Regenerate the evidence

```
python tools/make_evidence.py --all
```

Expected last line:

```
done: 4 logs regenerated in docs/checks
```

Each step writes one log with the command, the exit code and the real output:

| Log | Content |
| --- | --- |
| `docs/checks/alembic.log` | migration to the head revision |
| `docs/checks/pytest.log` | the full test suite |
| `docs/checks/ac-states.log` | one fixed-field line per acceptance criterion |
| `docs/checks/reverse.log` | the reverse control module on its own |

## 7. Integration points that are still stubs

* **S2-CRM** (`app/integrations/crm.py`): `StubCrmClient` writes the timeline
  entry into the local `company_timeline_entry` table and records the payload
  it would post to `/api/crm/company-timeline-entries`. Replace the class with
  a client that posts the same `TimelineWrite` payload; the close service only
  knows the `CrmTimelinePort` protocol.
* **S3-MATCH-022 historical result counters**
  (`app/services/close.py::update_performance_stat`): the subscriber maintains
  `company_performance_stat`. Swap the body for the call into that ticket when
  it lands; the event contract does not change.
* **S3-MATCH-016 cooperated relation**
  (`app/services/close.py::create_cooperation_relation`): the subscriber writes
  `company_relation` and is idempotent on `deal_id`. When that ticket owns the
  table, keep the same payload and delegate.
* **Identity and tenant context**: the endpoint takes the acting employee from
  the `X-Actor` header and the tenant from the opportunity row. Wire the real
  IAM principal once S2-IAM is available.

## 8. Layout

```
app/
  config.py              environment configuration, no fallbacks
  validation.py          integer cents and 1 to 5 rating helpers
  models.py              SQLAlchemy 2 models with the shared audit columns
  schemas.py             CloseRequest and CloseResponse
  events.py              synchronous publish and subscribe bus
  context.py             session binding for the subscribers
  db.py                  engine and session factory
  api.py                 the two routes
  main.py                application factory
  services/close.py      close and reopen rules, the two subscribers
  integrations/crm.py    CRM timeline port and its stub
migrations/versions/0001_opp_close.py
scripts/prepare_db.py
tools/make_evidence.py, tools/ac_states.py
tests/
docs/checks/
```
