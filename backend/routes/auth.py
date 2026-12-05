import re
from functools import wraps

from flask import Blueprint, abort, request
from flask_jwt_extended import create_access_token, get_jwt, get_jwt_identity, verify_jwt_in_request
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from ..models import User

api = Blueprint("auth", __name__, url_prefix="/api")
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
REVIEW_ROLES = ("FACULTY", "HOD")
ROLES = ("ADMIN", "STUDENT", *REVIEW_ROLES)
ROLE_MISMATCH = "Your account is not registered as this role. Please select the correct role or contact the administrator."


def payload():
    data = request.get_json()
    if not isinstance(data, dict):
        abort(400, "A JSON object is required.")
    return data


def string(data, field, limit, required=True):
    value = data.get(field, "")
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        abort(422, f"Enter a valid {field} (up to {limit} characters).")
    return value.strip()


def authenticated(*roles):
    def decorator(handler):
        @wraps(handler)
        def wrapped(*args, **kwargs):
            verify_jwt_in_request()
            user = db.session.get(User, get_jwt_identity())
            if not user or not user.active or user.role not in ROLES:
                abort(401, "This account is unavailable.")
            if get_jwt().get("role") != user.role:
                abort(401, "Your account access changed. Sign in again.")
            if roles and user.role not in roles:
                abort(403, "Your role cannot perform this action.")
            return handler(user, *args, **kwargs)
        return wrapped
    return decorator


def validate_assignment(role, department, existing=None):
    if role not in ROLES:
        abort(422, "Choose a supported role.")
    if role in REVIEW_ROLES and not department:
        if not existing or existing.role != role or existing.department:
            abort(422, "Enter a department for faculty and HOD accounts.")


def create_user(data, role):
    name = string(data, "name", 100)
    email = string(data, "email", 254).lower()
    password = data.get("password")
    if not EMAIL.fullmatch(email):
        abort(422, "Enter a valid email address.")
    if not isinstance(password, str) or not 10 <= len(password) <= 128:
        abort(422, "Use a password with 10–128 characters.")
    department = string(data, "department", 80, required=False)
    validate_assignment(role, department)
    user = User(name=name, email=email, role=role, password_hash=generate_password_hash(password),
                department=department)
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(409, "An account already uses that email address.")
    return user


@api.post("/auth/register")
def register():
    return {"user": create_user(payload(), "STUDENT").public()}, 201


@api.post("/auth/login")
def login():
    data = payload()
    email = string(data, "email", 254).lower()
    if not EMAIL.fullmatch(email):
        abort(422, "Enter a valid email address.")
    requested_role = data.get("role")
    if requested_role not in ROLES:
        abort(422, "Select an account role.")
    password = data.get("password")
    if not isinstance(password, str) or not 1 <= len(password) <= 128:
        abort(422, "Enter your password.")
    user = db.session.scalar(db.select(User).filter_by(email=email))
    if not user or not user.active or not check_password_hash(user.password_hash, password):
        abort(401, "Email or password is incorrect.")
    if user.role != requested_role:
        abort(403, ROLE_MISMATCH)
    return {"token": create_access_token(identity=user.id, additional_claims={"role": user.role}), "user": user.public()}


@api.get("/auth/me")
@authenticated()
def me(user):
    return {"user": user.public()}


@api.get("/users")
@authenticated("ADMIN")
def users(_):
    return {"items": [user.public() for user in db.session.scalars(db.select(User).order_by(User.name))]}


@api.post("/users")
@authenticated("ADMIN")
def add_user(_):
    data = payload()
    return {"user": create_user(data, data.get("role")).public()}, 201


@api.patch("/users/<user_id>")
@authenticated("ADMIN")
def update_user(actor, user_id):
    target = db.get_or_404(User, user_id)
    data = payload()
    if target.id == actor.id:
        abort(409, "You cannot edit your own access here.")
    role = data.get("role", target.role)
    department = string(data, "department", 80, required=False) if "department" in data else target.department
    validate_assignment(role, department, existing=target)
    if "active" in data:
        if type(data["active"]) is not bool:
            abort(422, "Active must be a boolean.")
        target.active = data["active"]
    target.role = role
    target.department = department
    db.session.commit()
    return {"user": target.public()}
