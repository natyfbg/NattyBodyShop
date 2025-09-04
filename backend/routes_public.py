from flask import Blueprint, jsonify, request, abort
from datetime import datetime
from app import db
from utils_scoring import compute_score_and_placement

public_bp = Blueprint("public", __name__)


def _get_invite_or_404(token: str):
    """Fetch invite by token and ensure it hasn't expired."""
    inv = db.assessment_invites.find_one({"token": token})
    if not inv:
        abort(404, description="Invite not found")
    exp = inv.get("expires_at")
    if exp and exp < datetime.utcnow():
        abort(404, description="Invite expired")
    return inv


@public_bp.get("/assessment/<token>")
def get_assessment(token):
    inv = _get_invite_or_404(token)

    tpl = db.assessment_templates.find_one({"_id": inv["template_id"]})
    if not tpl:
        abort(404, description="Template not found")

    client = db.clients.find_one({"_id": inv["client_id"]}) or {}

    return jsonify(
        {
            "title": tpl.get("name"),
            "description": tpl.get("description"),
            "client_first_name": client.get("first_name", ""),
            "schema": tpl.get("schema", {}),
        }
    ), 200


@public_bp.post("/assessment/<token>/submit")
def submit_assessment(token):
    inv = _get_invite_or_404(token)

    payload = request.get_json(silent=True) or {}
    answers = payload.get("answers") or {}
    media = payload.get("media") or []

    tpl = db.assessment_templates.find_one({"_id": inv["template_id"]})
    if not tpl:
        abort(400, description="Template missing for invite")

    score, placement = compute_score_and_placement(tpl, answers)

    sub_doc = {
        "invite_id": inv["_id"],
        "client_id": inv.get("client_id"),
        "template_id": inv.get("template_id"),
        "raw_answers": answers,
        "score": score,
        "placement": placement,
        "media": media,
        "created_at": datetime.utcnow(),
    }
    db.assessment_submissions.insert_one(sub_doc)
    db.assessment_invites.update_one(
        {"_id": inv["_id"]},
        {"$set": {"is_completed": True, "completed_at": datetime.utcnow()}},
    )

    return jsonify({"ok": True, "score": score, "placement": placement}), 201
