from flask import request


def get_operator_id() -> str | None:
    """Return operator_id from the query string, or None if absent or 'default'.

    Routes that call this can safely skip the filter when None is returned,
    preserving backward-compatible behaviour (all-operator view).
    """
    oid = request.args.get("operator_id", "").strip()
    return oid if oid and oid != "default" else None
