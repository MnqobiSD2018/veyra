"""One error shape for the whole API, so the React app can handle failures in one place.

    {"error": {"code": "validation_error", "message": "...", "fields": {"email": ["..."]}}}
"""

from rest_framework import exceptions, status
from rest_framework.views import exception_handler


def _first_message(detail):
    if isinstance(detail, list) and detail:
        return _first_message(detail[0])
    if isinstance(detail, dict) and detail:
        return _first_message(next(iter(detail.values())))
    return str(detail)


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None  # Unhandled errors become a plain 500 and are logged by Django.

    data = response.data
    if isinstance(exc, exceptions.ValidationError):
        fields = data if isinstance(data, dict) else {"non_field_errors": data}
        body = {"code": "validation_error", "message": _first_message(data), "fields": fields}
    else:
        detail = data.get("detail", data) if isinstance(data, dict) else data
        code = getattr(exc, "default_code", None) or "error"
        codes = exc.get_codes() if isinstance(exc, exceptions.APIException) else None
        if isinstance(codes, str):
            code = codes
        body = {"code": code, "message": _first_message(detail)}

    if response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
        body["code"] = "throttled"
    response.data = {"error": body}
    return response
