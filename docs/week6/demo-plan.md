# Week 6 demo plan: CinemaTicketQ (initial presentation, 7 minutes)

| Time | Part | What I will show |
| --- | --- | --- |
| 1 min | **Problem** | Robinsons Iligan Movie World ticket booth, Sandy (person waiting) and Wanda (cashier), the problem of crowded booth lines, and my MVP |
| 2 min | **User flow** | Join the queue on a phone-width screen, see My place ("You are number N of M"), then call and serve as staff on the dashboard |
| 1 min | **Data** | My ERD, one row in psql, and the Reports page |
| 2 min | **API** | Run the Postman collection (52 tests), then send one request that must fail (a 422 or 409) |
| 1 min | **Code** | One query or route, explained in my own words |

## Failure plan

- Before my turn: start Docker Desktop, run `docker compose up -d`, `flask --app app run --debug`, and seed my data.
- Keep screenshots ready in case the network fails: dashboard, My place, Reports page, Collection Runner results.
- Keep Postman open with the collection already imported.

## Practised answers

**Data: Why these tables and keys? What happens on delete?**

- **Why three tables:** each one is one kind of thing. `users` is who is in the queue, `services` is what they queue for, and `tickets` is one visit. Nothing is repeated: a person's name is stored once in `users` and a service's name once in `services`, and `tickets` only points to them with ids (this avoids update problems).
- **`users`:** primary key `id`. `email` is `UNIQUE`, so the same person is never stored twice. It holds the person-level data (name, email) that doesn't change per visit.
- **`services`:** primary key `id`. `name` is `UNIQUE`, so two services can't have the same name. `avg_minutes` is used for the wait estimate. `active` switches a service on or off without deleting its history.
- **`tickets`:** primary key `id`. Foreign keys `user_id` (to `users`) and `service_id` (to `services`). It holds the data of one visit: `status`, `party_size`, `created_at`, `called_at` and `served_at`. `party_size` is here and not in `users` because the group size changes per visit.
- **Relationships:** one user has many tickets, and one service has many tickets. So `tickets` is the link between users and services (a many-to-many relationship) and also carries its own data.
- **Constraints:** `status` can only be one of five values (CHECK), `party_size` is 1 to 10 (CHECK), and `called_at` / `served_at` must be filled when the status needs them (`ck_tickets_called_time`, `ck_tickets_served_time`). So the database itself refuses impossible rows.
- **On delete:** both foreign keys use `ON DELETE RESTRICT`. The database refuses to delete a user or a service that still has tickets, so history and reports never lose data. That's why the Manage services page says "has tickets, so it cannot be deleted. Turn it off instead", and why a service is switched off with `active = false`.
- **Deleting a ticket:** a mistaken ticket can be deleted (`DELETE /tickets/{id}` returns 204). Nothing else depends on a ticket, so it's allowed.

**Queries: Walk me through this join. Where is the index used?**

- **The join:** the staff dashboard query starts from `tickets` and joins `users` (on `u.id = t.user_id`) to get the person's name and `services` (on `s.id = t.service_id`) to get the service name. It keeps only `waiting` and `called` tickets, can filter by one service, and sorts by `created_at, id` so the order is stable.
- **Why a JOIN:** before, the page used lazy loading: one query per ticket for its user. One page load took 17 SELECT statements. With one JOIN it takes 3.
- **INNER JOIN is right here:** every ticket has a user and a service (the foreign keys are required), so no ticket is lost.
- **The subquery:** `waiting_long` compares the ticket's `created_at` with `now()` minus the average wait of already-called tickets, which gives the red "Waiting long" badge.
- **The LEFT JOIN:** the Today by service report uses `LEFT JOIN`, with the date condition in `ON`, so a service with zero tickets still appears with 0. In `WHERE` it would behave like an INNER JOIN and hide those rows.
- **The window function:** `ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY created_at, id)` numbers each service's line separately, and `COUNT(*) OVER (PARTITION BY service_id)` gives the line's size. That's "You are number 3 of 3".
- **The index:** `ix_tickets_waiting` is on `(service_id, created_at)` and only for rows `WHERE status = 'waiting'`. It's used by the query that fetches the waiting line of one service in order: `EXPLAIN ANALYZE` changed from `Seq Scan` (51.879 ms, 193,322 rows removed by the filter) to `Bitmap Index Scan on ix_tickets_waiting` (24.994 ms), on 200,000 tickets.
- **Why partial:** only waiting tickets are ever searched, so the index stays small. **Why composite:** `service_id` is the equality column, so it goes first, then `created_at` for the sort.
- **What it costs:** every index takes disk space and slows each `INSERT` and `UPDATE` a little, so I only added indexes for queries the app runs. I also added `ix_tickets_user_id` (foreign keys aren't indexed automatically) and `ix_tickets_created_at` (for the daily summary).

**Concurrency: What if two users do this at the same moment?**

- **Two staff press Call next together:** `call_next` reads the oldest waiting ticket with `FOR UPDATE SKIP LOCKED`. The first request locks that row. The second doesn't wait: it skips the locked row and takes the next ticket. Nobody gets called twice and nobody is skipped.
- **Why not plain `FOR UPDATE`:** the second request would sit waiting for the first one to commit, and in my terminal test it returned the same ticket.
- **If nobody is waiting:** `call_next` returns nothing and the API answers 409 "No one is waiting for this service."
- **The lock ends at commit:** the function sets `status = 'called'` and commits, which releases the lock.
- **Two phones joining with the same new email:** both look for the user, find none, and both try to insert. The `UNIQUE` constraint on `users.email` makes only one insert succeed. The other gets an `IntegrityError`, the route rolls back and returns 409, and on retry the user exists. Here a constraint is the protection, not a lock, because there is no row to lock yet.
- **The idea behind both:** don't check first and write later in two separate steps. Let the database enforce it in one step (a lock or a constraint).

**API design: Why this status code? Why PATCH and not PUT?**

- **200:** success with a body (reading, updating, call-next). **201:** something was created, and the `Location` header gives its address (`POST /tickets`, `POST /services`). **204:** success with nothing to return (`DELETE`).
- **400:** the request can't be read, for example the body isn't a JSON object. **422:** it can be read but a value is invalid, for example an empty name or `party_size` 50, and the response lists each bad field in `errors`.
- **404:** that id doesn't exist. **409:** the request is valid but conflicts with the current state: a duplicate service name, "Cannot go from served to called", or an empty line on call-next.
- **PATCH vs PUT:** PATCH changes only the fields you send. For a ticket I send only `{ "status": "served" }`. PUT would require sending the whole ticket and replace it, which is wrong here because the client shouldn't touch `created_at` or the user.
- **Call next is a POST action** (`POST /services/{id}/call-next`), because it changes data and gives a different ticket each time (it is not repeatable like GET).
- **One error format** (`{ "status": ..., "title": ... }`) as JSON, never an HTML error page, so apps like Flutter can read every error the same way.
- **Pagination:** `GET /tickets` has `limit` (default 20, capped at 100) and `offset`, so a long list isn't sent all at once. The base path `/api/v1` allows a future version without breaking existing clients.

**Validation: What stops bad data if someone skips my form?**

- **The form isn't the protection:** someone can send a request straight to the server (Postman, `curl`). So the server checks every request itself.
- **Layer 1, the routes/API:** they check each field (name required and up to 80 characters, `party_size` an integer from 1 to 10, the service must exist, status must be one of the allowed values, the body must be a JSON object) and return 422 with an error per field.
- **Layer 2, the database:** CHECK, `UNIQUE`, `NOT NULL` and foreign key constraints refuse bad rows even if the code has a bug.
- **SQL injection:** my queries use named parameters (`:ticket_id`, `:service_id`) and never f-strings, so user input is never part of the SQL text.
- **Show it:** in Postman, request "11 Create ticket - invalid (422)" sends an empty name, a service that doesn't exist and `party_size` 50, and gets back three field errors.

**Process: Show the issue, branch and pull request for this feature.**

- **The issue** (#5) states the task and the requirements. **The branch** `feature/week6-api` keeps the work off `main`, with one commit per part, so the history shows my steps.
- **The pull request** is titled "Week 6: queries, reports and REST API for CinemaTicketQ" and says `Closes #5`, lists the requirement IDs, and shows the Reports screenshot and the Postman Runner results.
- **I reviewed my own diff** before merging: no `.env`, no `.venv/`, no `__pycache__/`, and the migration, `docs/api.md` and the Postman collection are included.
- **After merging** I tagged `week6`, and the report link points to that tag. Requirements I built are marked *Built (Week 6)* in `docs/requirements.md`.