import re

from rest_framework import serializers

_ZIM_MOBILE = re.compile(r"^(?:\+?263|0)7[1378]\d{7}$")
_INTERNATIONAL = re.compile(r"^\+[1-9]\d{7,14}$")


def normalise_phone(value: str) -> str:
    """Accept Zimbabwean mobiles (077 123 4567, +263 77 123 4567) or any international number in +country format."""
    raw = re.sub(r"[\s().-]", "", value or "")
    if not raw:
        return ""
    if _ZIM_MOBILE.match(raw):
        return "+263" + raw[-9:]
    if _INTERNATIONAL.match(raw):
        return raw
    raise serializers.ValidationError("Enter a mobile number such as 077 123 4567, or an international number starting with +.")


def normalise_zim_mobile(value: str) -> str:
    """Delivery contacts must be reachable in Zimbabwe."""
    raw = re.sub(r"[\s().-]", "", value or "")
    if not _ZIM_MOBILE.match(raw):
        raise serializers.ValidationError("Enter a Zimbabwean mobile number, such as 077 123 4567.")
    return "+263" + raw[-9:]
