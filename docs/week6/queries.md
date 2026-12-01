# Week 6 queries

SQL lives in `queries.py`, written with `text()` and named parameters (no f-strings).

## Part 2: JOIN, the staff dashboard (FR-04)

`WAITING_LIST` in `queries.py` joins `tickets`, `users` and `services`.

| | SELECT statements for one load of `/staff` |
| --- | --- |
| Before (Week 4, lazy loading) | 17 (1 tickets + 1 services + 1 counts + 14 users) |
| After (one JOIN) | 3 (1 join + 1 services + 1 counts) |

## Part 3: window function (FR-02)
`POSITION`: `ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY created_at, id)`, in a CTE so `WHERE id = :ticket_id` runs after the numbering. Hand test: join 3 times, serve the first, third ticket goes from "3 of 3" to "2 of 2". Result: Cara's tab changed from "3 of 3" to "2 of 2" within 10 seconds.

## Part 4: reports
`DAILY_SUMMARY` (CTE + FILTER), `SERVICES_TODAY` (LEFT JOIN, date in `ON`), the subquery column `waiting_long`, and `LEFT_BY_SERVICE_DAY` (Wanda's FR-12 report, GROUP BY + HAVING).

### Expected versus actual (empty database, five tickets today)

| Query | Expected (by hand) | Actual | Match? |
| --- | --- | --- | --- |
| Daily summary, today | joined 5, served 2, no-show 0, left 1, 40.0% | joined 5, served 2, no-show 0, left 1, 40.0% | Yes |
| Today by service | Buy tickets 3, Claim reserved tickets 2, Refund or exchange 0 | Buy tickets 3, Claim reserved tickets 2, Refund or exchange 0 | Yes |
| Left per service per day (today) | Claim reserved tickets: joined 2, left 1, 50.0% (no row for the others) | Claim reserved tickets: joined 2, left 1, 50.0%; no other rows | Yes |
| Waiting long | Waiting tickets older than the average wait are flagged | Red "Waiting long" badge on those tickets | Yes |