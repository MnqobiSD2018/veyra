"""Records every successful staff change made through /api/v1/manage/ and the Django admin, the reads that open private
records (seller documents, original photos), and refused attempts by staff to go beyond their role."""

from django.urls import resolve
from django.urls.exceptions import Resolver404

from apps.accounts.roles import AccountType

from . import services
from .models import Category

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
SENSITIVE_READS = {"document", "original"}
# POST actions that only calculate and change nothing, so they are not changes to record.
READ_ONLY_POSTS = {"preview"}
MAX_BODY = 64 * 1024
TARGET_KEYS = ("pk", "number", "product_id", "object_id", "id")


def _words(s: str) -> str:
    return s.replace("manage-", "").replace("_", " ").replace("-", " ").strip()


class AuditMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        is_api = path.startswith("/api/v1/manage/")
        is_admin = path.startswith("/django-admin/")
        body = {}
        if (is_api or is_admin) and request.method in UNSAFE:
            ctype = request.META.get("CONTENT_TYPE", "")
            length = int(request.META.get("CONTENT_LENGTH") or 0)
            if is_api and "json" in ctype and length <= MAX_BODY:
                body = services.parse_body(request.body, ctype)  # Django keeps the bytes, so the view can still read them
            elif is_api:
                body = services.parse_body(b"", ctype)
        response = self.get_response(request)
        if not (is_api or is_admin):
            return response
        user = getattr(request, "user", None)
        if not (user and user.is_authenticated and user.account_type == AccountType.STAFF):
            return response
        try:
            match = resolve(path)
        except Resolver404:
            return response
        code = response.status_code
        if is_admin:
            # The admin answers a successful save with a redirect and a failed one with the form again.
            if request.method == "POST" and code in (301, 302) and match.url_name not in ("login", "logout", "password_change"):
                body = {k: v for k, v in request.POST.items() if k != "csrfmiddlewaretoken" and not k.startswith("_")}
                target = match.kwargs.get("object_id", "")
                services.record(user, f"admin.{match.url_name}"[:80], f"Django admin: {_words(match.url_name)} {target}".strip(),
                                area="django-admin", target_type=match.url_name.rsplit("_", 1)[0], target_id=target,
                                data=body, request=request, status_code=code)
            return response

        func = match.func
        actions = getattr(func, "actions", None) or {}
        base = (getattr(func, "initkwargs", {}) or {}).get("basename") or match.url_name or "manage"
        verb = actions.get(request.method.lower()) or {"POST": "create", "PUT": "update", "PATCH": "update", "DELETE": "destroy",
                                                       "GET": "view"}[request.method]
        for k in ("action_name", "verb", "step"):
            if match.kwargs.get(k):
                verb = match.kwargs[k]
        area = _words(base).replace(" ", "-") or "manage"
        target = next((str(match.kwargs[k]) for k in TARGET_KEYS if match.kwargs.get(k)), "")
        note = getattr(request, "audit_note", {}) or {}

        if code == 403 and request.method in UNSAFE | {"GET"}:
            services.record(user, f"{area}.denied", f"Refused: {verb.replace('_', ' ')} {_words(base)} {target}".strip(),
                            category=Category.SECURITY, area=area, target_type=area, target_id=target, request=request, status_code=code)
            return response
        if code >= 400:
            return response
        sensitive = request.method == "GET" and verb in SENSITIVE_READS
        if (request.method not in UNSAFE and not sensitive) or verb in READ_ONLY_POSTS:
            return response
        label = services.VERBS.get(verb, verb.replace("_", " ").capitalize())
        summary = note.get("summary") or f"{label} {_words(base)} {target}".strip()
        services.record(user, f"{area}.{verb}", summary, category=Category.ACCESS if sensitive else Category.CHANGE, area=area,
                        target_type=area, target_id=target, data={**body, **note.get("data", {})}, request=request, status_code=code)
        return response
