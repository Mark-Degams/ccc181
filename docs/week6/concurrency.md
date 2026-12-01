# Week 6, Part 5: Concurrency

## 1. The race

Week 4's Call next read the oldest waiting ticket and then updated it, in two separate steps. If two staff press Call next at the same moment and both read before either writes, both get the same ticket, and the next person is skipped.

## 2. Two-terminal test

Setup: service 1 (Buy tickets) had three waiting tickets: 5, 6 and 7. Tickets 6 and 7 have the same `created_at`, so `id` breaks the tie.

### 2a. `FOR UPDATE`

Terminal 1:

```
cinemaq=# BEGIN;
BEGIN
cinemaq=*# SELECT id FROM tickets WHERE service_id = 1 AND status = 'waiting'
ORDER BY created_at, id LIMIT 1 FOR UPDATE;
 id 
----
  5
(1 row)
```

Terminal 2 ran the same two lines. It **waited** (no result) until Terminal 1 ran `COMMIT;`. Then it continued:

```
cinemaq=# BEGIN;
BEGIN
cinemaq=*# SELECT id FROM tickets WHERE service_id = 1 AND status = 'waiting'
ORDER BY created_at, id LIMIT 1 FOR UPDATE;
 id 
----
  5
(1 row)

cinemaq=*# COMMIT;
COMMIT
```

What happened: the lock made Terminal 2 wait for Terminal 1. Both got ticket 5, one after the other, because Terminal 1 did not change the status. In the app, Call next sets the status to `called` before it commits, so the second request would no longer match ticket 5.

### 2b. `FOR UPDATE SKIP LOCKED`

Terminal 1:

```
cinemaq=# BEGIN;
BEGIN
cinemaq=*# SELECT id FROM tickets WHERE service_id = 1 AND status = 'waiting'
ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED;
 id 
----
  5
(1 row)
```

Terminal 2, while Terminal 1 was still open:

```
cinemaq=# BEGIN;
BEGIN
cinemaq=*# SELECT id FROM tickets WHERE service_id = 1 AND status = 'waiting'
ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED;
 id 
----
  6
(1 row)
```

What happened: Terminal 2 did **not** wait. It skipped the locked ticket 5 and returned ticket 6, the next one in line. Two staff pressing Call next together get two different tickets.

## 3. How the app prevents it

`call_next(service_id)` in `queries.py` runs `SELECT ... ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED` (`with_for_update(skip_locked=True)`), sets `status = 'called'`, and commits. The commit releases the lock.

## 4. The same kind of race in my own setting

In the `join()` route, two phones can join with the same new email at the same moment. Both requests look for a user with that email, both find none, and both try to insert a new user. The `UNIQUE` constraint on `users.email` is what protects this: PostgreSQL accepts the first insert and rejects the second with an `IntegrityError`, so there are never two users with the same email. The route catches the error, rolls back, and shows "Something went wrong saving your ticket. Please try again." (HTTP 409). On the retry the user already exists, so the ticket is created normally. This race is protected by the UNIQUE constraint only, not by a row lock, because there is no row to lock yet when both requests look for the user. Call next, in contrast, is protected by a row lock (`FOR UPDATE SKIP LOCKED`).