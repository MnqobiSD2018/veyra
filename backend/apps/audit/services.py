"""Writing to the audit log. Staff changes through the API and the Django admin are recorded by AuditMiddleware; this
module is also called directly for sign-in events and for the few reads that open private records."""

import json
import logging

from django.db import transaction

from .models import AuditEntry, Category

log = logging.getLogger("veyra.audit")

SECRET_KEYS = ("password", "token", "secret", "number", "account_no", "card", "csrf", "api_key", "otp")
VERBS = {
    "create": "Created", "update": "Changed", "partial_update": "Changed", "destroy": "Deleted", "approve": "Approved",
    "reject": "Rejected", "suspend": "Suspended", "reinstate": "Reinstated", "publish": "Published", "archive": "Archived",
    "hide": "Hid", "remove": "Removed", "cancel": "Cancelled", "confirm": "Confirmed", "fail": "Marked failed", "pay": "Marked paid",
    "hold": "Held", "release": "Released", "verify": "Verified", "reveal": "Revealed the number of", "reply": "Replied to",
    "resolve": "Resolved", "close": "Closed", "assign": "Assigned", "priority": "Changed the priority of", "restrict": "Restricted",
    "unrestrict": "Lifted the restriction on", "reactivate": "Reactivated", "roles": "Changed the roles of", "invite": "Invited",
    "document": "Opened a document of", "original": "Opened the original of", "reprocess": "Reprocessed", "schedule": "Scheduled",
    "items": "Added a product to", "refund": "Refunded", "refund_payment": "Refunded the payment of", "restock": "Restocked",
    "adjust": "Adjusted", "returns": "Recorded a return for", "inspect": "Inspected", "submit": "Submitted",
    "return_to_draft": "Returned to draft", "supplier_price": "Submitted a supplier price for", "feature": "Featured",
}


def _redact(value, key=""):
    if any(s in key.lower() for s in SECRET_KEYS) and not key.lower().endswith(("reference", "_count")):
        return "•••" if value not in (None, "") else value
    if isinstance(value, dict):
        return {k: _redact(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v, key) for v in value[:50]]
    if isinstance(value, str) and len(value) > 500:
        return value[:500] + "…"
    return value


def redact(data) -> dict:
    return _redact(data) if isinstance(data, dict) else {}


def client(request) -> tuple[str | None, str]:
    if request is None:
        return None, ""
    return request.META.get("REMOTE_ADDR") or None, request.META.get("HTTP_USER_AGENT", "")[:200]


def record(actor, action: str, summary: str, *, category: str = Category.CHANGE, area: str = "", target_type: str = "",
           target_id="", data=None, request=None, status_code=None, actor_email: str = "") -> AuditEntry | None:
    """Add one entry. Never raises: a failure to audit is logged loudly instead of breaking the action it describes."""
    ip, agent = client(getattr(request, "_request", request))
    user = actor if getattr(actor, "is_authenticated", False) else None
    try:
        with transaction.atomic():
            return AuditEntry.objects.create(
                category=category, actor=user, actor_email=(user.email if user else actor_email)[:254],
                actor_roles=list(getattr(user, "staff_roles", []) or []) + (["superuser"] if getattr(user, "is_superuser", False) else []),
                action=action[:80], area=(area or action.split(".")[0])[:40], summary=summary[:300], target_type=target_type[:40],
                target_id=str(target_id or "")[:60], method=getattr(request, "method", "") or "",
                path=(getattr(request, "path", "") or "")[:300], status_code=status_code, data=redact(data or {}), ip=ip, user_agent=agent)
    except Exception:  # noqa: BLE001
        log.exception("could not write audit entry %s", action)
        return None


def note(request, summary: str | None = None, **data) -> None:
    """Called by a view to give the middleware a clearer sentence (and extra facts) for the entry it is about to write."""
    raw = getattr(request, "_request", request)
    current = getattr(raw, "audit_note", {}) or {}
    if summary:
        current["summary"] = summary
    current.setdefault("data", {}).update(data)
    raw.audit_note = current


def parse_body(raw: bytes, content_type: str) -> dict:
    if not raw or "json" not in content_type:
        return {"upload": True} if "multipart" in content_type else {}
    try:
        value = json.loads(raw)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {"items": value}
