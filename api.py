from flask import Blueprint, current_app, request, url_for
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException

from models import Service, Ticket, User, db
from queries import call_next, queue_position

api = Blueprint("api", __name__, url_prefix="/api/v1")


def problem(status, title, errors=None):
    """Every API error has the same shape: {"title": ..., "status": ..., "errors": {...}}."""
    body = {"title": title, "status": status}
    if errors:
        body["errors"] = errors
    return body, status


@api.errorhandler(HTTPException)
def http_error(e):
    return problem(e.code, e.name)


@api.app_errorhandler(404)
@api.app_errorhandler(405)
def routing_error(e):
    # A wrong URL or method never reaches the blueprint, so catch it app-wide
    # and answer in JSON only for API paths. Other pages keep Flask's HTML page.
    if request.path.startswith(api.url_prefix):
        return problem(e.code, e.name)
    return e


@api.errorhandler(Exception)
def server_error(e):
    db.session.rollback()
    current_app.logger.exception(e)
    return problem(500, "Something went wrong.")


def service_json(s):
    return {"id": s.id, "name": s.name, "avg_minutes": s.avg_minutes, "active": s.active}


def ticket_json(t):
    position, in_line = queue_position(t.id)
    return {
        "id": t.id,
        "status": t.status,
        "service_id": t.service_id,
        "service": t.service.name,
        "position": position,
        "in_line": in_line,
        "created_at": t.created_at.isoformat(),
        "called_at": t.called_at.isoformat() if t.called_at else None,
    }


@api.get("/services")
def list_services():
    stmt = db.select(Service).filter_by(active=True).order_by(Service.name)
    return [service_json(s) for s in db.session.scalars(stmt)]


STATUSES = {"waiting", "called", "served", "no-show", "left"}


@api.get("/tickets")
def list_tickets():
    status = request.args.get("status", "waiting")
    if status not in STATUSES:
        return problem(400, f"Unknown status '{status}'.")
    limit = min(max(request.args.get("limit", 20, type=int), 1), 100)
    offset = max(request.args.get("offset", 0, type=int), 0)
    base = db.select(Ticket).filter_by(status=status)
    service_id = request.args.get("service_id", type=int)
    if service_id:
        base = base.filter_by(service_id=service_id)
    total = db.session.scalar(db.select(func.count()).select_from(base.subquery()))
    items = db.session.scalars(
        base.order_by(Ticket.created_at, Ticket.id).limit(limit).offset(offset)).all()
    return {"items": [ticket_json(t) for t in items],
            "total": total, "limit": limit, "offset": offset}


@api.get("/tickets/<int:ticket_id>")
def get_ticket(ticket_id):
    return ticket_json(db.get_or_404(Ticket, ticket_id))


def int_ok(value):
    """True for a real integer (in Python, True is also an int)."""
    return isinstance(value, int) and not isinstance(value, bool)


def validate_ticket(data):
    errors = {}
    name = data.get("name")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
        errors["name"] = "Required, up to 80 characters."
    email = data.get("email")
    if email not in (None, ""):
        if (not isinstance(email, str) or "@" not in email
                or "." not in email or len(email.strip()) > 120):
            errors["email"] = "Enter a valid email address, or leave it out."
    sid = data.get("service_id")
    if not int_ok(sid):
        errors["service_id"] = "Required integer."
    else:
        s = db.session.get(Service, sid)
        if s is None or not s.active:
            errors["service_id"] = "No such service."
    party = data.get("party_size", 1)
    if not int_ok(party) or not 1 <= party <= 10:
        errors["party_size"] = "Integer from 1 to 10."
    return errors


@api.post("/tickets")
def create_ticket():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")
    errors = validate_ticket(data)
    if errors:
        return problem(422, "Invalid ticket.", errors)

    name = data["name"].strip()
    email = (data.get("email") or "").strip().lower() or None  # empty email is NULL
    user = db.session.scalar(db.select(User).filter_by(email=email)) if email else None
    if user is None:
        user = User(name=name, email=email)
    else:
        user.name = name  # same email, latest name wins (same rule as the join form)
    t = Ticket(user=user, service_id=data["service_id"],
               party_size=data.get("party_size", 1))
    db.session.add(t)
    try:
        db.session.commit()
    except IntegrityError:  # two requests with the same new email at the same moment
        db.session.rollback()
        return problem(409, "Could not save the ticket. Please try again.")
    return ticket_json(t), 201, {"Location": url_for("api.get_ticket", ticket_id=t.id)}


NEXT = {"waiting": {"called", "served", "no-show", "left"},
        "called": {"served", "no-show", "left", "waiting"}}


@api.patch("/tickets/<int:ticket_id>")
def update_ticket(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")
    new = data.get("status")
    if not isinstance(new, str) or new not in STATUSES:
        return problem(422, "Invalid change.",
                       {"status": f"Required. Must be one of {sorted(STATUSES)}."})
    if new not in NEXT.get(t.status, set()):
        return problem(409, f"Cannot go from {t.status} to {new}.")

    if new == "called":
        t.called_at = func.now()
    elif new == "served":
        if t.called_at is None:
            t.called_at = func.now()
        t.served_at = func.now()
    elif new == "waiting":
        t.called_at = None
    t.status = new
    db.session.commit()
    return ticket_json(t)


@api.delete("/tickets/<int:ticket_id>")
def delete_ticket(ticket_id):
    db.session.delete(db.get_or_404(Ticket, ticket_id))
    db.session.commit()
    return "", 204


@api.post("/services/<int:service_id>/call-next")
def api_call_next(service_id):
    db.get_or_404(Service, service_id)
    t = call_next(service_id)
    if t is None:
        return problem(409, "No one is waiting for this service.")
    return ticket_json(t)


def validate_service(data, creating):
    errors = {}
    if creating or "name" in data:
        name = data.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 60:
            errors["name"] = "Required, up to 60 characters."
    if "avg_minutes" in data:
        m = data["avg_minutes"]
        if not int_ok(m) or m <= 0:
            errors["avg_minutes"] = "Integer greater than 0."
    if "active" in data and not isinstance(data["active"], bool):
        errors["active"] = "Must be true or false."
    return errors


@api.post("/services")
def create_service():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")
    errors = validate_service(data, creating=True)
    if errors:
        return problem(422, "Invalid service.", errors)
    s = Service(name=data["name"].strip(), avg_minutes=data.get("avg_minutes", 3))
    db.session.add(s)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return problem(409, "A service with that name already exists.")
    return service_json(s), 201, {"Location": url_for("api.get_service", service_id=s.id)}


@api.get("/services/<int:service_id>")
def get_service(service_id):
    return service_json(db.get_or_404(Service, service_id))


@api.patch("/services/<int:service_id>")
def update_service(service_id):
    s = db.get_or_404(Service, service_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")
    errors = validate_service(data, creating=False)
    if not any(k in data for k in ("name", "avg_minutes", "active")):
        errors["body"] = "Send at least one of name, avg_minutes, active."
    if errors:
        return problem(422, "Invalid service.", errors)
    if "name" in data:
        s.name = data["name"].strip()
    if "avg_minutes" in data:
        s.avg_minutes = data["avg_minutes"]
    if "active" in data:
        s.active = data["active"]
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return problem(409, "A service with that name already exists.")
    return service_json(s)