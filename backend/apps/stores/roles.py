"""What each person in a seller's store may do.

The seller who owns the store is its Owner. They can add Managers, Cashiers and Inventory Assistants, who sign in
with their own accounts (account type "store_staff") and only ever reach that one store. Views ask for a store
capability, never a role name, like VEYRA's own staff roles in apps/accounts/roles.py.
"""

from django.db import models


class StoreRole(models.TextChoices):
    OWNER = "owner", "Store owner"
    MANAGER = "manager", "Store manager"
    CASHIER = "cashier", "Cashier"
    INVENTORY_ASSISTANT = "inventory_assistant", "Inventory assistant"


class StoreCapability:
    POS_SELL = "pos.sell"
    POS_HISTORY_ALL = "pos.history_all"  # without it, people see only the sales they recorded
    POS_REVERSE = "pos.reverse"
    POS_REPORTS = "pos.reports"
    INVENTORY_VIEW = "inventory.view"
    INVENTORY_MANAGE = "inventory.manage"
    STAFF_MANAGE = "staff.manage"
    ORDERS_FULFIL = "orders.fulfil"  # the store's online orders: confirm stock, accept, dispatch, report problems
    PRODUCTS_MANAGE = "products.manage"  # the store's listings and their photos
    DEALS_SUBMIT = "deals.submit"  # offer pieces to the $2 Edit, which changes what the store earns (owner only)
    FINANCE_VIEW = "finance.view"  # what VEYRA owes the store, settlements, payouts and payout details (owner only)
    STORE_SETTINGS = "store.settings"  # the store's public description and contact details (owner only)


S = StoreCapability

STORE_ROLE_CAPABILITIES: dict[str, frozenset[str]] = {
    StoreRole.OWNER: frozenset(v for k, v in vars(StoreCapability).items() if k.isupper()),
    StoreRole.MANAGER: frozenset({S.POS_SELL, S.POS_HISTORY_ALL, S.POS_REVERSE, S.POS_REPORTS, S.INVENTORY_VIEW,
                                  S.INVENTORY_MANAGE, S.STAFF_MANAGE, S.ORDERS_FULFIL, S.PRODUCTS_MANAGE}),
    StoreRole.CASHIER: frozenset({S.POS_SELL}),
    StoreRole.INVENTORY_ASSISTANT: frozenset({S.INVENTORY_VIEW, S.INVENTORY_MANAGE}),
}

#: Who may add or change whom. Managers look after cashiers and inventory assistants, not other managers.
MANAGEABLE_BY: dict[str, frozenset[str]] = {
    StoreRole.OWNER: frozenset({StoreRole.MANAGER, StoreRole.CASHIER, StoreRole.INVENTORY_ASSISTANT}),
    StoreRole.MANAGER: frozenset({StoreRole.CASHIER, StoreRole.INVENTORY_ASSISTANT}),
}
