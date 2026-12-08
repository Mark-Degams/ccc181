# CinemaTicketQ API

Base URL: `http://127.0.0.1:5000/api/v1`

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

**Error format:** `{ "status": 404, "title": "Not Found" }`, plus an `errors` object for 422.

## Endpoints

### GET /api/v1/services

List the active services (inactive ones are hidden). No parameters.

**200 OK**

```json
[
  { "active": true, "avg_minutes": 3, "id": 1, "name": "Buy tickets" },
  { "active": true, "avg_minutes": 3, "id": 2, "name": "Claim reserved tickets" },
  { "active": true, "avg_minutes": 5, "id": 3, "name": "Refund or exchange" }
]
```

This endpoint has no error response of its own.

### GET /api/v1/services/{id}

One service.

**Path:** `id` (integer), the service id.

**200 OK**

```json
{ "active": true, "avg_minutes": 3, "id": 1, "name": "Buy tickets" }
```

**404 Not Found** (`GET /api/v1/services/999`)

```json
{ "status": 404, "title": "Not Found" }
```

### GET /api/v1/tickets

List tickets, filtered and paged.

**Query parameters** (all optional)

| Name | Default | Meaning |
| --- | --- | --- |
| `status` | `waiting` | `waiting`, `called`, `served`, `no-show` or `left` |
| `service_id` | all services | Only tickets of this service |
| `limit` | 20 | Page size, 1 to 100 (a larger value is capped at 100) |
| `offset` | 0 | Tickets to skip |

**200 OK** · `GET /api/v1/tickets?status=waiting&service_id=1&limit=1&offset=0`

```json
{
  "items": [
    {
      "called_at": null,
      "created_at": "2026-12-01T21:37:10.644654+00:00",
      "id": 4,
      "in_line": 1,
      "position": 1,
      "service": "Buy tickets",
      "service_id": 1,
      "status": "waiting"
    }
  ],
  "limit": 1,
  "offset": 0,
  "total": 1
}
```

**400 Bad Request** · `GET /api/v1/tickets?status=bogus`

```json
{ "status": 400, "title": "Unknown status 'bogus'." }
```

### GET /api/v1/tickets/{id}

One ticket. `position` and `in_line` are only filled while the status is `waiting`.

**Path:** `id` (integer), the ticket id.

**200 OK**

```json
{
  "called_at": null,
  "created_at": "2026-12-01T21:28:01.789047+00:00",
  "id": 3,
  "in_line": 1,
  "position": 1,
  "service": "Claim reserved tickets",
  "service_id": 2,
  "status": "waiting"
}
```

**404 Not Found** (`GET /api/v1/tickets/999`)

```json
{ "status": 404, "title": "Not Found" }
```

### POST /api/v1/services

Add a service.

**Body**

| Field | Required | Meaning |
| --- | --- | --- |
| `name` | yes | Up to 60 characters, must be unique |
| `avg_minutes` | no | Average minutes per customer |

```json
{ "name": "Group booking", "avg_minutes": 4 }
```

**201 Created** · `Location: /api/v1/services/7`

```json
{ "active": true, "avg_minutes": 4, "id": 7, "name": "Group booking" }
```

**422 Unprocessable** (`{"name": ""}`)

```json
{
  "errors": { "name": "Required, up to 60 characters." },
  "status": 422,
  "title": "Invalid service."
}
```

**409 Conflict** (name already used)

```json
{ "status": 409, "title": "A service with that name already exists." }
```

A body that is not a JSON object returns **400**.

### PATCH /api/v1/services/{id}

Rename a service, change its minutes, or switch it on or off. Send at least one of `name`, `avg_minutes`, `active`. A service with `active: false` disappears from `GET /services`.

**Path:** `id` (integer), the service id.

**Body**

```json
{ "name": "Group bookings", "avg_minutes": 6 }
```

**200 OK**

```json
{ "active": true, "avg_minutes": 6, "id": 7, "name": "Group bookings" }
```

**422 Unprocessable** (`{}`)

```json
{
  "errors": { "body": "Send at least one of name, avg_minutes, active." },
  "status": 422,
  "title": "Invalid service."
}
```

Other errors: **404** (no such service), **409** (name already used), **400** (body is not a JSON object).

### POST /api/v1/tickets

Join the queue.

**Body**

| Field | Required | Meaning |
| --- | --- | --- |
| `name` | yes | Up to 80 characters |
| `email` | no | Contact email |
| `service_id` | yes | Integer, an existing service |
| `party_size` | no | Integer 1 to 10, default 1 |

```json
{ "name": "Docs Test", "email": "docs.test@example.com", "service_id": 1 }
```

**201 Created** · `Location: /api/v1/tickets/5`

```json
{
  "called_at": null,
  "created_at": "2026-12-01T21:54:56.609533+00:00",
  "id": 5,
  "in_line": 2,
  "position": 2,
  "service": "Buy tickets",
  "service_id": 1,
  "status": "waiting"
}
```

**422 Unprocessable** (`{"name": "", "service_id": 999, "party_size": 50}`)

```json
{
  "errors": {
    "name": "Required, up to 80 characters.",
    "party_size": "Integer from 1 to 10.",
    "service_id": "No such service."
  },
  "status": 422,
  "title": "Invalid ticket."
}
```

**400 Bad Request** (body is not JSON)

```json
{ "status": 400, "title": "Body must be a JSON object." }
```

A **409** is also possible if the same new email is registered at the same moment by two requests.

### PATCH /api/v1/tickets/{id}

Change a ticket's status.

**Path:** `id` (integer), the ticket id.

**Allowed changes**

| From | To |
| --- | --- |
| `waiting` | `called`, `served`, `no-show`, `left` |
| `called` | `served`, `no-show`, `left`, `waiting` |
| `served`, `no-show`, `left` | nothing (closed) |

**Body**

```json
{ "status": "served" }
```

**200 OK**

```json
{
  "called_at": "2026-12-01T21:54:56.840646+00:00",
  "created_at": "2026-12-01T21:54:56.609533+00:00",
  "id": 5,
  "in_line": null,
  "position": null,
  "service": "Buy tickets",
  "service_id": 1,
  "status": "served"
}
```

**409 Conflict** (`{"status": "called"}` on a served ticket)

```json
{ "status": 409, "title": "Cannot go from served to called." }
```

**422 Unprocessable** (`{"status": "dancing"}`)

```json
{
  "errors": {
    "status": "Required. Must be one of ['called', 'left', 'no-show', 'served', 'waiting']."
  },
  "status": 422,
  "title": "Invalid change."
}
```

Other errors: **404** (no such ticket), **400** (body is not a JSON object).

### DELETE /api/v1/tickets/{id}

Remove a mistaken ticket.

**Path:** `id` (integer), the ticket id.

**204 No Content** · empty body

**404 Not Found** (`DELETE /api/v1/tickets/999`)

```json
{ "status": 404, "title": "Not Found" }
```

### POST /api/v1/services/{id}/call-next

Call the oldest waiting ticket of a service (safe when two staff press it at once). No body.

**Path:** `id` (integer), the service id.

**200 OK** · `POST /api/v1/services/1/call-next`

```json
{
  "called_at": "2026-12-01T21:54:56.989881+00:00",
  "created_at": "2026-12-01T21:37:10.644654+00:00",
  "id": 4,
  "in_line": null,
  "position": null,
  "service": "Buy tickets",
  "service_id": 1,
  "status": "called"
}
```

**409 Conflict** (nobody waiting)

```json
{ "status": 409, "title": "No one is waiting for this service." }
```

**404 Not Found** (no such service)

```json
{ "status": 404, "title": "Not Found" }
```