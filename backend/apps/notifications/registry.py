"""
Every kind of notification belongs to a category, and preferences are kept per category.

In-app notifications are always recorded: they are the inbox. Email can be switched off only where `optional` is
true; order, payment, refund, account, payout and support emails always go, because people need them to act.
"""

from dataclasses import dataclass

from apps.accounts.roles import Capability as C


@dataclass(frozen=True)
class Category:
    code: str
    label: str
    help: str
    audience: str  # customer, seller or staff
    optional: bool = False
    capability: str = ""  # staff categories: who receives them


CATEGORIES: dict[str, Category] = {c.code: c for c in [
    Category("account", "Your account", "Welcome, email confirmation, password and security emails.", "customer"),
    Category("orders", "Orders and payments", "Order confirmations, payments, cancellations and refunds.", "customer"),
    Category("delivery", "Delivery updates", "When a parcel is dispatched, ready to collect or delivered.", "customer", optional=True),
    Category("support", "Support replies", "Answers to your messages and disputes.", "customer"),
    Category("seller_account", "Your store", "Decisions on your application and your store.", "seller"),
    Category("seller_orders", "New orders", "Paid orders waiting for you to confirm stock.", "seller"),
    Category("seller_products", "Product and photo reviews", "When VEYRA approves or rejects a product, price or photo.", "seller", optional=True),
    Category("seller_stock", "Low stock", "When a size runs low.", "seller", optional=True),
    Category("seller_reviews", "Customer reviews", "When a review of one of your pieces is published.", "seller", optional=True),
    Category("seller_payouts", "Payouts", "Payout requests, approvals and payments.", "seller"),
    Category("staff_sellers", "Seller applications", "New applications to sell on VEYRA.", "staff", optional=True, capability=C.SELLERS_MANAGE),
    Category("staff_products", "Products awaiting review", "Products and prices sent for review.", "staff", optional=True, capability=C.PRODUCTS_MODERATE),
    Category("staff_images", "Photo problems", "Photos waiting for review or that couldn’t be processed.", "staff", optional=True, capability=C.IMAGES_MODERATE),
    Category("staff_payouts", "Payout requests", "Sellers asking to be paid.", "staff", optional=True, capability=C.PAYOUTS_MANAGE),
    Category("staff_support", "Support and disputes", "New tickets, disputes and refund requests.", "staff", optional=True, capability=C.SUPPORT_HANDLE),
    Category("staff_payments", "Payment problems", "Payments that failed or were rejected.", "staff", optional=True, capability=C.PAYMENTS_VERIFY),
    Category("staff_stock", "VEYRA low stock", "VEYRA’s own stock running low.", "staff", optional=True, capability=C.INVENTORY_MANAGE),
    Category("staff_system", "System errors", "Server errors and background jobs that failed.", "staff", optional=True, capability=C.SETTINGS_MANAGE),
    Category("staff_security", "Security alerts", "Repeated failed sign-ins, blocked sign-ins and revealed payout numbers.", "staff", capability=C.AUDIT_VIEW),
]}

#: kind -> category
KINDS: dict[str, str] = {
    "account.welcome": "account", "account.verify_email": "account", "account.password_reset": "account",
    "account.staff_invite": "account", "account.restricted": "account", "account.restored": "account",
    "order.placed": "orders", "order.paid": "orders", "order.cancelled": "orders", "order.expired": "orders",
    "order.refund": "orders", "order.payment_failed": "orders", "order.dispatched": "delivery", "order.ready": "delivery", "order.delivered": "delivery",
    "order.delivery_failed": "delivery",
    "support.reply": "support", "support.update": "support",
    "seller.application": "seller_account", "seller.approved": "seller_account", "seller.rejected": "seller_account",
    "seller.suspended": "seller_account", "seller.reinstated": "seller_account",
    "seller.new_order": "seller_orders",
    "seller.product_approved": "seller_products", "seller.product_rejected": "seller_products",
    "seller.price_approved": "seller_products", "seller.price_rejected": "seller_products",
    "seller.photo_approved": "seller_products", "seller.photo_rejected": "seller_products",
    "seller.deal_approved": "seller_products", "seller.deal_rejected": "seller_products", "seller.deal_removed": "seller_products",
    "seller.low_stock": "seller_stock", "seller.review": "seller_reviews",
    "seller.payout": "seller_payouts",
    "seller.support_reply": "support",
    "staff.seller_application": "staff_sellers", "staff.product_review": "staff_products", "staff.price_review": "staff_products",
    "staff.photo_review": "staff_images", "staff.photo_failed": "staff_images", "staff.payout_request": "staff_payouts",
    "staff.ticket": "staff_support", "staff.dispute": "staff_support", "staff.ticket_reply": "staff_support",
    "staff.payment_failed": "staff_payments", "staff.low_stock": "staff_stock",
    "staff.system_error": "staff_system", "staff.security": "staff_security",
}


def category_of(kind: str) -> Category:
    return CATEGORIES[KINDS[kind]]


def categories_for(user) -> list[Category]:
    """The categories a person can receive, for the preferences screen."""
    from apps.accounts.roles import AccountType

    out = [c for c in CATEGORIES.values() if c.audience == "customer"]
    if user.account_type == AccountType.SELLER:
        out += [c for c in CATEGORIES.values() if c.audience == "seller"]
    caps = user.capabilities
    out += [c for c in CATEGORIES.values() if c.audience == "staff" and c.capability in caps]
    return out
