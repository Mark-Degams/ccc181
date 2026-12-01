# Week 6 queries

## Part 2: JOIN, the staff dashboard (FR-04)

`WAITING_LIST` in `queries.py` joins `tickets`, `users` and `services`.

| | SELECT statements for one load of `/staff` |
| --- | --- |
| Before (Week 4, lazy loading) | 17 (1 tickets + 1 services + 1 counts + 14 users) |
| After (one JOIN) | 3 (1 join + 1 services + 1 counts) |

Row-count check: `SELECT count(*) FROM tickets WHERE status IN ('waiting','called');` = 14, rows on the dashboard = 14.