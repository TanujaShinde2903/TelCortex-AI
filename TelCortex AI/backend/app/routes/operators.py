from flask import Blueprint
from app.models.operator import Operator
from app.utils.helpers import api_response

operators_bp = Blueprint("operators", __name__)


@operators_bp.route("/", methods=["GET"])
def list_operators():
    """Return all registered operators."""
    operators = Operator.query.order_by(Operator.name).all()
    return api_response(data=[op.to_dict() for op in operators])


@operators_bp.route("/<operator_id>", methods=["GET"])
def get_operator(operator_id: str):
    """Return a single operator by id."""
    from app.extensions import db
    op = db.session.get(Operator, operator_id)
    if not op:
        return api_response(message="Operator not found", status=404)
    return api_response(data=op.to_dict())
