# ADR-013: Bound every network call with a timeout

## Status
Accepted

## Context

Phase 3 failover testing (RDS Multi-AZ `reboot-db-instance --force-failover`) found that the app did not recover on its own. With one backend replica, service stayed down until a manual backend restart.

The logs showed why:
- PgBouncer's `SHOW SERVERS` listed one `active` server connection to the old primary whose last request time matched the first failed client request. That query never got an answer.
- No further query reached PgBouncer, and the backend wrote no log lines at all.
- Four idle server connections to the old primary stayed in the pool until something touched them.

Nothing in the stack had a timeout: no driver connect or keepalive settings, no `QUERY_TIMEOUT` or `QUERY_WAIT_TIMEOUT` in PgBouncer. A TCP connection to a host that has vanished waits indefinitely.

## Decision

Set an explicit bound at each hop between the app and RDS.

| Hop | Setting | Value |
|---|---|---|
| App to SQLAlchemy pool | `pool_timeout` | 10 s |
| App (psycopg2) to PgBouncer | `connect_timeout` | 5 s |
| App to PgBouncer, dead idle peer | `keepalives_idle` / `keepalives_interval` / `keepalives_count` | 30 s / 10 s / 3 (about 60 s to detect) |
| App to PgBouncer, unacked writes | `tcp_user_timeout` | 30,000 ms |
| PgBouncer, running query | `QUERY_TIMEOUT` | 30 s |
| PgBouncer, waiting for a server connection | `QUERY_WAIT_TIMEOUT` | 10 s |
| PgBouncer to RDS, connect | `SERVER_CONNECT_TIMEOUT` | 5 s |
| PgBouncer to RDS, dead idle peer | `TCP_KEEPIDLE` / `TCP_KEEPINTVL` / `TCP_KEEPCNT` | 30 s / 10 s / 3 |
| PgBouncer to RDS, unacked writes | `TCP_USER_TIMEOUT` | 30,000 ms |

The driver settings live in `backend/app/database.py`; the PgBouncer settings in `docker-compose.app.yml` and `docker-compose.yml`.

## Consequences

- The worst-case stall for a request stuck on a dead connection is about 30 s. In the two post-fix tests the stuck requests ended after 30.0 to 30.2 s, and the first normal request followed about 31.4 s after the stall began.
- A request stuck on a dead connection now fails with `OperationalError` and returns 500. Mapping it to 503 with `Retry-After` is a follow-up.
- `QUERY_TIMEOUT=30` also cancels legitimately slow queries. This app's queries are short (about 20 ms in the logs), so that is acceptable here.
- A failed click write on the redirect path is swallowed, so one click is lost per stuck redirect.
- The values are hardcoded. Moving them into `config.py` settings is possible if they need tuning.
- The 30 s tail is set by these timeouts, not by the failover. A fresh database path worked about 21 s after the stall began in both runs.

## Alternatives considered

- **PgBouncer timeouts only.** They don't bound the app-to-PgBouncer hop.
- **Driver settings only.** They don't bound the PgBouncer-to-RDS hop.
- **Lower timeouts (for example 10 s).** They would free stuck requests sooner but cancel slower legitimate queries. Not tested.
- **A server-side `statement_timeout` in the RDS parameter group.** Complementary. Not evaluated.
