"""Payment providers behind one interface, so no provider is wired into checkout or orders directly.

A provider says whether it is configured, starts a payment (returning what to tell the customer), and, if it sends
notifications, turns one into a `Notice`. A notice only *claims* a payment happened: before an order is marked
paid, `confirm()` asks the provider itself. Add a provider by subclassing `Provider` and listing it in `REGISTRY`.
"""

from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings
from rest_framework.exceptions import APIException


class ProviderUnavailable(APIException):
    status_code = 400
    default_code = "payment_method_unavailable"
    default_detail = "That payment method isn’t available. Please choose another."


class BadNotification(APIException):
    status_code = 400
    default_code = "bad_notification"
    default_detail = "The notification could not be authenticated."


@dataclass(frozen=True)
class Notice:
    """What a provider's notification says. `dedupe_key` is unique per event, so a replay is recognised."""

    dedupe_key: str
    payment_reference: str
    claims_paid: bool
    amount: Decimal | None
    provider_reference: str
    payload: dict


@dataclass(frozen=True)
class Confirmation:
    """The provider's own answer to "was this paid?", fetched by VEYRA rather than trusted from a notification."""

    paid: bool
    amount: Decimal | None
    provider_reference: str = ""


class Provider:
    code = ""
    name = ""
    detail = ""
    #: Staff confirm these by hand once the money shows in VEYRA's account.
    manual = False

    def is_configured(self) -> bool:
        return False

    def status_note(self) -> str:
        return ""

    def payment_minutes(self) -> int:
        return getattr(settings, "STOCK_RESERVATION_MINUTES", 30)

    def start(self, payment) -> dict:
        """Begin collecting `payment`; returns instructions for the customer (shown on the confirmation page)."""
        raise ProviderUnavailable()

    def parse_notification(self, request) -> Notice:
        raise BadNotification("This provider does not send notifications.")

    def confirm(self, payment) -> Confirmation:
        raise ProviderUnavailable()


class BankTransfer(Provider):
    """Works today. The customer pays by bank transfer quoting the reference; finance confirms receipt in VEYRA."""

    code = "bank_transfer"
    name = "Bank transfer"
    detail = "Pay from your bank, quoting your order reference. We confirm it within one working day."
    manual = True

    def is_configured(self) -> bool:
        return True

    def payment_minutes(self) -> int:
        return int(getattr(settings, "BANK_TRANSFER_HOURS", 48)) * 60

    def start(self, payment) -> dict:
        details = {k: v for k, v in getattr(settings, "BANK_TRANSFER_DETAILS", {}).items() if v}
        hours = self.payment_minutes() // 60
        if details:
            message = (f"Transfer {payment.currency} {payment.amount} to the account below within {hours} hours, quoting "
                       f"{payment.reference} as the reference. Your pieces are held for you until then.")
        else:
            # Pending configuration: never invent bank details.
            message = (f"We’ll email VEYRA’s bank details to {payment.order.email} within one working day. Quote "
                       f"{payment.reference} when you pay. Your pieces are held for you for {hours} hours.")
        return {"kind": "bank_transfer", "message": message, "reference": payment.reference, "bank": details}


class Paynow(Provider):
    """
    Paynow Zimbabwe (cards, EcoCash, OneMoney): PENDING EXTERNAL CONFIGURATION.

    Needs VEYRA's Paynow integration ID and key, and Paynow's current developer documentation, which was not
    available when this was written. Until it is built and tested in Paynow's test mode it stays switched off and
    checkout does not offer it.
    """

    code = "paynow"
    name = "Card or mobile money (Paynow)"
    detail = "Visa, Mastercard, ZimSwitch, EcoCash or OneMoney"

    def status_note(self) -> str:
        return "Pending external configuration: needs Paynow merchant keys, then building and testing in Paynow's test mode."


REGISTRY: dict[str, Provider] = {p.code: p for p in [BankTransfer(), Paynow()]}


def get(code: str) -> Provider:
    provider = REGISTRY.get(code)
    if provider is None or not provider.is_configured():
        raise ProviderUnavailable()
    return provider


def available() -> list[Provider]:
    return [p for p in REGISTRY.values() if p.is_configured()]
