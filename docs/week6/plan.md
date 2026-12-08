# Week 6 plan: CinemaTicketQ queries and API

## 1a. The questions the app asks

| Question | Who asks | Requirement | Kind of query |
| --- | --- | --- | --- |
| Who is waiting, with name, service and party size? | Staff (Wanda) | FR-04, FR-08 | JOIN of three tables |
| What number am I, out of how many in my service's line? | Person waiting (Sandy) | FR-02 | Window function (`ROW_NUMBER`, `COUNT OVER`) |
| How many joined, were served, no-show or left each day? | Staff | FR-12 | Aggregate with `FILTER`, in a CTE |
| Which services had tickets today, including ones with none? | Staff | FR-08 | `LEFT JOIN` with `GROUP BY` |
| Who has waited longer than the average wait? | Staff (Wanda) | FR-04 | Scalar subquery |
| **How many people left before being served, per service, per day?** (Wanda's report, named in my Week 4 reflection) | Staff (Wanda) | FR-12 | `GROUP BY` + `HAVING` + `FILTER` |
| Who is called next, without two cashiers getting the same person? | Staff | FR-05 | Transaction with `FOR UPDATE SKIP LOCKED` |

## 1b. API endpoints

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List active services | 200 | | FR-01, FR-09 |
| `GET /api/v1/services/{id}` | One service | 200 | 404 | FR-09 |
| `POST /api/v1/services` | Add a service (**my own resource**) | 201 | 400, 409, 422 | FR-09 |
| `PATCH /api/v1/services/{id}` | Rename, change minutes, switch on/off | 200 | 400, 404, 409, 422 | FR-09 |
| `GET /api/v1/tickets?status=waiting&service_id=1&limit=20&offset=0` | List tickets, filtered and paged | 200 | 400 | FR-04, FR-08 |
| `POST /api/v1/tickets` | Join the queue | 201 | 400, 409, 422 | FR-01, FR-10 |
| `GET /api/v1/tickets/{id}` | One ticket with its position | 200 | 404 | FR-02 |
| `PATCH /api/v1/tickets/{id}` | Change status (call, serve, no-show, leave) | 200 | 400, 404, 409, 422 | FR-05, FR-06, FR-07 |
| `DELETE /api/v1/tickets/{id}` | Remove a mistaken ticket | 204 | 404 | FR-13 |
| `POST /api/v1/services/{id}/call-next` | Call the oldest waiting ticket of a service | 200 | 404, 409 | FR-05 |