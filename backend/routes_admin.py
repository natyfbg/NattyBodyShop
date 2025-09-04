from flask import Blueprint, jsonify, request, abort
from datetime import datetime, timedelta
from secrets import token_hex
from app import db

# ObjectId coercion (works if you're using PyMongo)
try:
    from bson import ObjectId
except Exception:
    ObjectId = None  # fallback if bson isn't installed

admin_bp = Blueprint("admin", __name__)


def _to_object_id(value, field_name="id"):
    """Coerce a string to ObjectId or 400 if invalid."""
    if ObjectId is None:
        # If bson isn't available, just return the string (for stub/dev).
        return value
    try:
        return ObjectId(value)
    except Exception:
        abort(400, description=f"Invalid {field_name}")


@admin_bp.post("/clients")
def create_client():
    payload = request.get_json(silent=True) or {}
    if not payload.get("email"):
        abort(400, description="email is required")

    payload["created_at"] = datetime.utcnow()
    res = db.clients.insert_one(payload)
    return jsonify({"ok": True, "id": str(res.inserted_id)}), 201


@admin_bp.get("/clients")
def list_clients():
    items = []
    for it in db.clients.find({}, {"password_hash": 0}):
        it["_id"] = str(it["_id"])
        items.append(it)
    return jsonify(items), 200


@admin_bp.post("/invites")
def create_invite():
    payload = request.get_json(silent=True) or {}
    if not payload.get("client_id") or not payload.get("template_id"):
        abort(400, description="client_id and template_id are required")

    client_id = _to_object_id(payload["client_id"], "client_id")
    template_id = _to_object_id(payload["template_id"], "template_id")

    # Ensure referenced docs exist
    if not db.clients.find_one({"_id": client_id}):
        abort(404, description="Client not found")
    if not db.assessment_templates.find_one({"_id": template_id}):
        abort(404, description="Template not found")

    token = f"tkn_{token_hex(16)}"
    doc = {
        "client_id": client_id,
        "template_id": template_id,
        "token": token,
        "sent_via": payload.get("sent_via", "manual"),
        "expires_at": datetime.utcnow() + timedelta(days=14),
        "is_completed": False,
        "created_at": datetime.utcnow(),
    }
    db.assessment_invites.insert_one(doc)

    # Allow frontend URL to be passed; default to local dev
    base_url = payload.get("base_url") or "http://localhost:5173"
    return jsonify({"token": token, "url": f"{base_url}/assessment/{token}"}), 201
