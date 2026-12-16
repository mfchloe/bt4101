from flask import Blueprint, request

from db import get_conn
from services import analytics

analytics_bp = Blueprint("analytics", __name__, url_prefix="/api/analytics")

BANDS = {"G1", "G2", "G3"}


# GET /api/analytics/overview - every accepted essay with its final marks, for the dashboard
@analytics_bp.route("/overview")
def overview():
    with get_conn() as conn:
        essays = analytics.accepted_essays(conn)
    return analytics.overview(essays)


# POST /api/analytics/ask - answer a question about the class from the marks
@analytics_bp.route("/ask", methods=["POST"])
def ask():
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    if not question:
        return {"error": "Type a question first"}, 400
    band = data.get("band") or ""
    if band and band not in BANDS:
        return {"error": "Band must be G1, G2 or G3"}, 400
    assignment_id = data.get("assignmentId")
    if assignment_id is not None and not isinstance(assignment_id, int):
        return {"error": "assignmentId must be a number"}, 400

    with get_conn() as conn:
        essays = analytics.accepted_essays(conn)
    if band:
        essays = [e for e in essays if e["sbb"] == band]
    try:
        return analytics.ask(question, essays, assignment_id)
    except Exception as e:
        return {"error": f"Could not answer the question: {e}"}, 502
