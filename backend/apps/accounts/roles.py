"""Who can do what.

Every account has one *account type* (customer, seller or staff). Staff accounts also hold one or more
*staff roles*, and each role grants a set of *capabilities*. API views ask for a capability, never for a
role name, so a role's reach can change here without touching any view.

Public sign-up can only ever create customers (and, from Step 10, pending sellers). Staff roles are
granted only by a Super Admin through the staff-management API, and every change is audited (Step 14).
"""

from django.db import models


class AccountType(models.TextChoices):
    CUSTOMER = "customer", "Customer"
    SELLER = "seller", "Seller"
    STAFF = "staff", "Staff"
    # A seller's own employee (manager, cashier, inventory assistant). Created only by the seller; see apps/stores.
    STORE_STAFF = "store_staff", "Store staff"


class StaffRole(models.TextChoices):
    SUPER_ADMIN = "super_admin", "Super Admin"
    ADMIN_STAFF = "admin_staff", "Admin Staff"
    PRODUCT_MODERATOR = "product_moderator", "Product Moderator"
    FINANCE_ADMIN = "finance_admin", "Finance Administrator"
    ORDER_MANAGER = "order_manager", "Order Manager"
    SUPPORT_AGENT = "support_agent", "Customer Support Agent"
    MARKETING_MANAGER = "marketing_manager", "Marketing Manager"


class Capability:
    DASHBOARD_VIEW = "dashboard.view"
    SELLERS_MANAGE = "sellers.manage"
    PRODUCTS_MODERATE = "products.moderate"
    IMAGES_MODERATE = "images.moderate"
    PRICING_MANAGE = "pricing.manage"
    CATEGORIES_MANAGE = "categories.manage"
    INVENTORY_VIEW = "inventory.view"
    INVENTORY_MANAGE = "inventory.manage"  # restock, adjust and record returns for VEYRA's own stock
    ORDERS_VIEW = "orders.view"
    ORDERS_MANAGE = "orders.manage"
    REFUNDS_PROCESS = "refunds.process"
    PAYMENTS_VERIFY = "payments.verify"  # confirm money received outside an automatic provider (bank transfers)
    DELIVERY_MANAGE = "delivery.manage"  # delivery zones, methods and fees
    FINANCE_VIEW = "finance.view"
    PAYOUTS_MANAGE = "payouts.manage"
    CUSTOMERS_VIEW = "customers.view"
    CUSTOMERS_RESTRICT = "customers.restrict"
    PROMOTIONS_MANAGE = "promotions.manage"
    DEALS_MANAGE = "deals.manage"
    REVIEWS_MODERATE = "reviews.moderate"
    CONTENT_MANAGE = "content.manage"
    SUPPORT_HANDLE = "support.handle"
    REPORTS_VIEW = "reports.view"
    POS_OVERVIEW = "pos.overview"
    STAFF_MANAGE = "staff.manage"
    SETTINGS_MANAGE = "settings.manage"
    AUDIT_VIEW = "audit.view"

    @classmethod
    def all(cls) -> frozenset[str]:
        return frozenset(v for k, v in vars(cls).items() if k.isupper())


C = Capability

ROLE_CAPABILITIES: dict[str, frozenset[str]] = {
    StaffRole.SUPER_ADMIN: Capability.all(),
    StaffRole.ADMIN_STAFF: frozenset({
        C.DASHBOARD_VIEW, C.SELLERS_MANAGE, C.PRODUCTS_MODERATE, C.IMAGES_MODERATE, C.CATEGORIES_MANAGE, C.PRICING_MANAGE,
        C.INVENTORY_VIEW, C.INVENTORY_MANAGE, C.ORDERS_VIEW, C.ORDERS_MANAGE, C.DELIVERY_MANAGE, C.CUSTOMERS_VIEW, C.CUSTOMERS_RESTRICT,
        C.SUPPORT_HANDLE, C.REPORTS_VIEW, C.CONTENT_MANAGE, C.POS_OVERVIEW, C.REVIEWS_MODERATE,
    }),
    # Spec, Part 12: moderators approve listings and photos but never see money.
    StaffRole.PRODUCT_MODERATOR: frozenset({
        C.DASHBOARD_VIEW, C.PRODUCTS_MODERATE, C.IMAGES_MODERATE, C.INVENTORY_VIEW, C.REVIEWS_MODERATE,
    }),
    # Finance: transactions, payouts, pricing and reports; no security settings.
    StaffRole.FINANCE_ADMIN: frozenset({
        C.DASHBOARD_VIEW, C.FINANCE_VIEW, C.PAYOUTS_MANAGE, C.PRICING_MANAGE, C.REFUNDS_PROCESS, C.PAYMENTS_VERIFY,
        C.REPORTS_VIEW, C.ORDERS_VIEW, C.POS_OVERVIEW,
    }),
    StaffRole.ORDER_MANAGER: frozenset({
        C.DASHBOARD_VIEW, C.ORDERS_VIEW, C.ORDERS_MANAGE, C.INVENTORY_VIEW, C.CUSTOMERS_VIEW, C.SUPPORT_HANDLE,
    }),
    # Support: tickets and the customer/order context needed to answer them; no finance.
    StaffRole.SUPPORT_AGENT: frozenset({
        C.DASHBOARD_VIEW, C.SUPPORT_HANDLE, C.CUSTOMERS_VIEW, C.ORDERS_VIEW, C.REVIEWS_MODERATE,
    }),
    # Marketing: campaigns, the $2 Edit and site content; cannot approve payouts.
    StaffRole.MARKETING_MANAGER: frozenset({
        C.DASHBOARD_VIEW, C.PROMOTIONS_MANAGE, C.DEALS_MANAGE, C.CONTENT_MANAGE,
    }),
}


def capabilities_for(roles) -> frozenset[str]:
    caps: set[str] = set()
    for role in roles or ():
        caps |= ROLE_CAPABILITIES.get(role, frozenset())
    return frozenset(caps)
