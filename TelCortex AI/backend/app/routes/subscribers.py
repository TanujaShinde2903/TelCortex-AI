import logging
from flask import Blueprint, request
from app.extensions import db
from app.models.subscriber_profile import SubscriberProfile
from app.utils.helpers import api_response, paginate_query
from app.utils.tenant import get_operator_id

logger = logging.getLogger(__name__)

subscribers_bp = Blueprint("subscribers", __name__)


@subscribers_bp.route("", methods=["GET"])
def list_profiles():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 50, type=int)
    sort = request.args.get("sort", "risk_score_avg")
    order = request.args.get("order", "desc")
    min_records = request.args.get("min_records", type=int)

    oid = get_operator_id()
    query = SubscriberProfile.query

    if oid:
        query = query.filter_by(operator_id=oid)
    if min_records:
        query = query.filter(SubscriberProfile._total_records >= min_records)

    sort_col = getattr(SubscriberProfile, sort, SubscriberProfile.risk_score_avg)
    query = query.order_by(sort_col.desc() if order == "desc" else sort_col.asc())

    result = paginate_query(query, page, per_page)
    return api_response(data=result)


@subscribers_bp.route("/<phone>", methods=["GET"])
def get_profile(phone):
    oid = get_operator_id()
    q = SubscriberProfile.query.filter_by(subscriber_id=phone)
    if oid:
        q = q.filter_by(operator_id=oid)
    profile = q.first()
    if not profile:
        return api_response(message="Subscriber not found", status=404)
    return api_response(data=profile.to_dict())
