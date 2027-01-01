# ADR-014: Run database-touching routes in the threadpool, defer an async migration

## Status
Accepted

## Context

The backend used `async def` routes that called a synchronous SQLAlchemy `Session` (psycopg2) and a synchronous Redis client, served by a single uvicorn process. A blocking call inside an `async def` route runs on the event-loop thread, so one call stuck on a dead connection stalls every route in the process.

This is what the logs showed: after the first query hung, `/metrics` and `/health/ready` stopped logging. The event-loop blocking itself is inferred; no stack dump was captured. The redirect route made it worse, because it writes to the database (click tracking) on every request, even on a cache hit.

## Decision

Change the routes that touch the database to plain `def`: `readiness_check`, `shorten_url`, both `redirect_url` definitions and `get_analytics`. FastAPI runs them in its threadpool, so a stuck call occupies one worker thread instead of freezing the loop.

Routes with no blocking calls stay `async def`: `liveness_check`, `rate_limited_marker`, `/` and `/metrics`. Keep the synchronous SQLAlchemy, psycopg2 and Redis stack.

## Consequences

- During the post-fix failovers `/metrics` answered in 1.5 to 1.9 ms while database requests were stuck, so the process stayed responsive.
- Concurrent blocking calls are bounded by the threadpool's limit (AnyIO's default). A sustained database outage can still exhaust it, which is why the timeouts in ADR-013 matter.
- `/health/live` now means what its docstring says only if nothing blocks the loop. It is still not consumed by anything (the ALB check is nginx-only, ADR-012).
- Behavior under concurrent load is untested.

## Alternatives considered

- **Migrate to async drivers** (SQLAlchemy `AsyncSession`, an async Postgres driver, `redis.asyncio`). A larger rewrite across sessions, dependencies and the Redis client, and a dead connection can still hang a coroutine without timeouts. Not needed to fix this failure, so deferred.
- **Run more uvicorn workers.** Each worker's loop can freeze the same way, and each worker adds memory on a 1 GiB `t3.micro` (Phase 2 found `t3.micro` memory tight).
- **Leave the routes async and rely on timeouts alone.** The timeouts bound the stall, but the loop would still block for up to 30 s per stuck call.
