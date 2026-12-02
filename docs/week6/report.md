# Week 6 report: CinemaTicketQ

## Title details

- **App:** CinemaTicketQ
- **Setting:** Cinema ticket booth at a mall (Robinsons Iligan Movie World)
- **Name:** Rey Mark E. Degamo
- **Student ID:** 2024-0664
- **Section:** CCC181 - CS3B
- **Date:** December 2, 2026
- **Pull request:** https://github.com/Mark-Degams/ccc181/pull/6

## Plan

Full details are in [plan.md](plan.md) and [docs/api.md](../api.md).

The app asks seven questions: who is waiting (a JOIN), what number am I in line (a window function), how many tickets were joined, served, no-show or left per day, which services had tickets today (including ones with none), who has waited longer than average (a subquery), how many people left before being served per service per day (Wanda's report), and who is called next without two cashiers getting the same person (a transaction with a row lock). The API offers 10 endpoints on two resources: `services` (list, get, add, update) and `tickets` (list, join, get, change status, delete), plus `POST /services/{id}/call-next`.

## Queries

All SQL lives in `queries.py`, written with `text()` and named parameters.

### JOIN: staff dashboard (FR-04)

```sql
SELECT t.id,
       u.name       AS person,
       s.name       AS service,
       t.party_size,
       t.status,
       t.created_at,
       t.created_at < now() - (
           SELECT AVG(called_at - created_at)
           FROM tickets
           WHERE called_at IS NOT NULL
       ) AS waiting_long
FROM tickets t
JOIN users u    ON u.id = t.user_id
JOIN services s ON s.id = t.service_id
WHERE t.status IN ('waiting', 'called')
  AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
ORDER BY t.created_at, t.id
```

The dashboard now needs 3 SELECT statements instead of 17, because the people's names come from the JOIN instead of one lazy-loaded query per ticket. The `waiting_long` column is the **subquery** (FR-04): it flags a ticket that has waited longer than the average wait. It shows as the red "Waiting long" badge.

![Staff dashboard](screenshots/dashboard.jpg)

### Window function: "You are number N of M" (FR-02)

```sql
WITH line AS (
    SELECT id,
           ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY created_at, id) AS position,
           COUNT(*)     OVER (PARTITION BY service_id)                         AS in_line
    FROM tickets
    WHERE status = 'waiting'
)
SELECT position, in_line FROM line WHERE id = :ticket_id
```

The CTE numbers the whole line first, so `WHERE id = :ticket_id` picks one ticket's number afterwards. The `id` in `ORDER BY` is a tiebreaker, so positions don't change between page loads.

![My place](screenshots/myplace.jpg)

### Reports page: daily summary (CTE + FILTER) and today by service (LEFT JOIN) (FR-12, FR-08)

```sql
WITH daily AS (
    SELECT (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
           COUNT(*)                                     AS joined,
           COUNT(*) FILTER (WHERE status = 'served')    AS served,
           COUNT(*) FILTER (WHERE status = 'no-show')   AS no_show,
           COUNT(*) FILTER (WHERE status = 'left')      AS left_queue
    FROM tickets
    GROUP BY 1
)
SELECT day, joined, served, no_show, left_queue,
       ROUND(100.0 * served / joined, 1) AS served_pct
FROM daily
ORDER BY day DESC
LIMIT 7
```

```sql
SELECT s.name,
       COUNT(t.id) AS tickets,
       AVG(t.called_at - t.created_at) AS avg_wait
FROM services s
LEFT JOIN tickets t
       ON t.service_id = s.id
      AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
          = (now() AT TIME ZONE 'Asia/Manila')::date
GROUP BY s.name
ORDER BY tickets DESC, s.name
```

The date condition is in `ON`, not `WHERE`, so a service with no tickets today still appears with 0. The `100.0 *` avoids integer division.

![Reports page](screenshots/report.jpg)

### Persona's report: who left before being served (FR-12)

This is Wanda's report from my Week 4 reflection.

```sql
SELECT (t.created_at AT TIME ZONE 'Asia/Manila')::date AS day,
       s.name                                          AS service,
       COUNT(*)                                        AS joined,
       COUNT(*) FILTER (WHERE t.status = 'left')       AS left_queue,
       ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'left') / COUNT(*), 1) AS left_pct
FROM tickets t
JOIN services s ON s.id = t.service_id
WHERE (t.created_at AT TIME ZONE 'Asia/Manila')::date
      >= (now() AT TIME ZONE 'Asia/Manila')::date - 6
GROUP BY 1, s.name
HAVING COUNT(*) FILTER (WHERE t.status = 'left') > 0
ORDER BY day DESC, left_queue DESC, s.name
```

It appears under "Who left before being served" on the Reports page (same screenshot as above). `HAVING` keeps only service-days where someone left.

## Correctness

Expected (worked out by hand) versus actual, on an empty database with five tickets today:

| Query | Expected (by hand) | Actual | Match? |
| --- | --- | --- | --- |
| Daily summary, today | joined 5, served 2, no-show 0, left 1, 40.0% | joined 5, served 2, no-show 0, left 1, 40.0% | Yes |
| Today by service | Buy tickets 3, Claim reserved tickets 2, Refund or exchange 0 | Buy tickets 3, Claim reserved tickets 2, Refund or exchange 0 | Yes |
| Left per service per day (today) | Claim reserved tickets: joined 2, left 1, 50.0% (no row for the others) | Claim reserved tickets: joined 2, left 1, 50.0%; no other rows | Yes |
| Waiting long | Waiting tickets older than the average wait are flagged | Red "Waiting long" badge on those tickets | Yes |

The window function was checked by hand too: after joining three tickets and serving the first, the third ticket's tab changed from "3 of 3" to "2 of 2" within 10 seconds. See [queries.md](queries.md).

## Concurrency

Full terminal output is in [concurrency.md](concurrency.md).

**The race.** Week 4's Call next read the oldest waiting ticket and then updated it in two steps, so two cashiers pressing it together could call the same person.

**Two-terminal test.** With plain `FOR UPDATE`, Terminal 2 waited until Terminal 1 committed. With `FOR UPDATE SKIP LOCKED`, Terminal 2 did not wait: it skipped the locked ticket 5 and returned ticket 6. `call_next()` uses `SKIP LOCKED`, sets the status to `called` and commits, so two staff get two different tickets.

**The race in my own setting.** Two phones joining with the same new email at the same time both find no user and both try to insert one. The `UNIQUE` constraint on `users.email` lets only one insert win. The other gets an `IntegrityError`, the route rolls back and returns a 409, and on retry the user already exists. This race is protected by the constraint only, because there is no row to lock yet.

## Performance

Full plans are in [performance.md](performance.md).

Data: 50 users and 200,000 tickets over 90 days. Query: the waiting line of one service.

| | Plan | Execution time |
| --- | --- | --- |
| Before | `Seq Scan on tickets`, read all rows, removed 193,322 by the filter | 51.879 ms |
| After | `Bitmap Index Scan on ix_tickets_waiting`, read only the 6,685 matching rows | 24.994 ms |

The index is `ix_tickets_waiting (service_id, created_at) WHERE status = 'waiting'`. It is **partial** (only waiting rows) and **composite** (the equality column first, then the sort column). The `Sort` step is still there, because a bitmap scan does not return rows in order. I also added `ix_tickets_user_id` (foreign keys are not indexed automatically) and `ix_tickets_created_at` (daily summary). Indexes cost disk space and slow every `INSERT` and `UPDATE` a little, so I only added them for queries the app runs.

## API

Full documentation with every request and response is in [docs/api.md](../api.md). Base URL: `/api/v1`.

| Method and path | Purpose | Success | Errors |
| --- | --- | --- | --- |
| `GET /services` | List active services | 200 | |
| `GET /services/{id}` | One service | 200 | 404 |
| `POST /services` | Add a service | 201 | 400, 409, 422 |
| `PATCH /services/{id}` | Rename, change minutes, switch on/off | 200 | 400, 404, 409, 422 |
| `GET /tickets?status=waiting&service_id=1&limit=20&offset=0` | List tickets, filtered and paged | 200 | 400 |
| `POST /tickets` | Join the queue | 201 | 400, 409, 422 |
| `GET /tickets/{id}` | One ticket with its position | 200 | 404 |
| `PATCH /tickets/{id}` | Change status (call, serve, no-show, leave) | 200 | 400, 404, 409, 422 |
| `DELETE /tickets/{id}` | Remove a mistaken ticket | 204 | 404 |
| `POST /services/{id}/call-next` | Call the oldest waiting ticket of a service | 200 | 404, 409 |

Every error uses one JSON format: `{ "status": 409, "title": "..." }`, plus an `errors` object for 422.

**Success (`POST /tickets`, 201 Created):**

![Success response](screenshots/api-201.jpg)

**Error (`PATCH /tickets/{id}` on a served ticket, 409 Conflict):**

![Error response](screenshots/api-409.jpg)

## Tests

The Postman collection ([cinematicketq.postman_collection.json](cinematicketq.postman_collection.json)) has 28 requests with a success and a failure case for every endpoint (`GET /services` has no error response, so its second request checks that a switched-off service is hidden). All 52 tests pass in the Collection Runner.

![Collection Runner](screenshots/runner.jpg)

## Reflection

- **Hardest this week:** The Postman part. I did not know where to start, because I had never built a collection with tests, and the brief gave me few steps for it. I did not know where to type the URL, how to share values like `ticket_id` between requests, or where the test scripts go. I solved it by building the first requests step by step, sending each one by hand to see the real response, and then writing the tests for what the API actually returns. After that, running the whole collection in the Runner made sense.
- **One thing I would change in my API before the Flutter app uses it:** I would add the wait estimate (`wait_minutes` and `eta`) to the ticket object. Right now the estimate is calculated in `app.py` for the web page only, and the API returns just the position. The Flutter app would have to work out the estimate itself, and it could differ from the web page. Putting it in the API response means every client shows the same number.

## Declaration

I used Claude (an AI assistant by Anthropic) to help me write `docs/___.md` from my real responses, to build the Postman collection and its tests, and to prepare practice answers and a draft of this report. I read and ran every test, and I checked the results against my own app.