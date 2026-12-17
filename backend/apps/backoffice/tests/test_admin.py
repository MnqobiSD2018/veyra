"""VEYRA's admin dashboard (Parts 4, 11, 12 and 31) and the administrator journey from Part 21:
login → view dashboard → approve seller → review products → moderate images → approve product → monitor order →
review financial reports → manage payout. Every staff role can only do what it is allowed to, and every sensitive
action is in the audit log."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import DatabaseError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from apps.audit.models import AuditEntry
from apps.audit.services import redact
from apps.backoffice import services
from apps.catalogue.models import Product
from apps.catalogue.tests import factories as f
from apps.imaging.models import ProductPhoto
from apps.imaging.tests.test_imaging import garment, jpeg
from apps.orders.models import SellerOrder
from apps.orders.tests.test_checkout import CheckoutBase, seller, staff
from apps.pos.tests.test_pos import variant
from apps.pricing.models import PriceRequest
from apps.sellers.models import SellerProfile
from apps.sellers.tests.test_dashboard import listing_body
from apps.sellers.tests.test_sellers import DETAILS, pdf
from apps.settlements.models import Payout, Settlement

User = get_user_model()
D = Decimal


def api(user):
    c = APIClient()
    c.force_login(user)
    return c


def actions(user) -> set[str]:
    return set(AuditEntry.objects.filter(actor=user).values_list("action", flat=True))


class AdminJourney(CheckoutBase):
    def setUp(self):
        super().setUp()
        self.boss = staff("boss@example.com", "super_admin")
        self.dresses = f.category("Dresses", group="clothing")

    def test_administrator_journey(self):
        # Login.
        admin = APIClient()
        res = admin.post("/api/v1/auth/login/", {"email": "boss@example.com", "password": "pw"}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertIn("audit.view", res.json()["user"]["capabilities"])
        self.assertTrue(AuditEntry.objects.filter(actor=self.boss, action="auth.login", category="security").exists())

        # A customer applies to sell.
        chipo = User.objects.create_user("chipo@example.com", "pw", first_name="Chipo", email_verified_at=timezone.now())
        me = api(chipo)
        self.assertEqual(me.put("/api/v1/seller-application/", DETAILS, format="json").status_code, 200)
        self.assertEqual(me.post("/api/v1/seller-application/documents/", {"kind": "national_id", "file": pdf()}, format="multipart").status_code, 201)
        self.assertEqual(me.post("/api/v1/seller-application/submit/").status_code, 200)
        profile = SellerProfile.objects.get(user=chipo)

        # View dashboard: real counts, and the queues waiting on staff.
        o = admin.get("/api/v1/manage/overview/").json()
        self.assertEqual((o["people"]["pending_applications"], o["people"]["customers"]), (1, 1))
        self.assertIn("applications", [a["key"] for a in o["attention"]])
        self.assertIn("money", o, "a super admin sees the money")

        # Approve seller, after reading the application and opening the ID document (both audited).
        detail = admin.get(f"/api/v1/manage/sellers/{profile.pk}/").json()
        doc = detail["documents"][0]["id"]
        self.assertEqual(admin.get(f"/api/v1/manage/sellers/{profile.pk}/documents/{doc}/").status_code, 200)
        self.assertEqual(admin.post(f"/api/v1/manage/sellers/{profile.pk}/approve/", {}, format="json").status_code, 200)
        summary = admin.get(f"/api/v1/manage/seller-summary/{profile.pk}/").json()
        self.assertEqual((summary["products"]["total"], summary["online"]["orders"]), (0, 0))

        # The seller lists a product with photos and submits it.
        me = api(User.objects.get(pk=chipo.pk))
        pid = me.post("/api/v1/seller/listings/", listing_body(self.dresses), format="json").json()["id"]
        product = Product.objects.get(pk=pid)
        for colour, seed in zip(product.colours.order_by("position"), (1, 2)):
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(me.post(f"/api/v1/seller/products/{pid}/upload/", {"colour": colour.pk, "file": jpeg(garment(seed=seed))},
                                         format="multipart").status_code, 201)
        self.assertEqual(me.post(f"/api/v1/seller/listings/{pid}/submit/").status_code, 200)

        # Review products: the queue, searchable, with everything needed to judge the listing.
        queue = admin.get("/api/v1/manage/catalogue/products/", {"status": "pending", "q": "Mbare"}).json()["results"]
        self.assertEqual([p["id"] for p in queue], [str(pid)])
        self.assertEqual(queue[0]["store"], "Mbare Threads")
        full = admin.get(f"/api/v1/manage/catalogue/products/{pid}/").json()
        self.assertEqual(([c["name"] for c in full["colours"]], full["colours"][0]["sizes"]), (["Black", "Red"], ["S", "M", "L"]))
        self.assertEqual(full["measurements"][0], {"size": "S", "name": "Bust", "value_cm": "83.8"})
        self.assertEqual(full["missing"], ["Every colour needs at least one photograph."], "no photo is approved yet")

        # Moderate images.
        photos = admin.get("/api/v1/manage/photos/", {"status": "pending_moderation"}).json()["results"]
        self.assertEqual(len(photos), 2)
        first, second = photos
        self.assertEqual(admin.post(f"/api/v1/manage/photos/{first['id']}/approve/").status_code, 200)
        self.assertEqual(admin.post(f"/api/v1/manage/photos/{second['id']}/reject/", {"reason": "blurry", "note": "Out of focus"},
                                    format="json").status_code, 200)
        self.assertEqual(admin.post(f"/api/v1/manage/catalogue/products/{pid}/approve/", {}, format="json").status_code, 400,
                         "a colour without an approved photo can't be approved")
        with self.captureOnCommitCallbacks(execute=True):
            red = product.colours.get(name="Red")
            me.post(f"/api/v1/seller/products/{pid}/upload/", {"colour": red.pk, "file": jpeg(garment(seed=3))}, format="multipart")
        again = ProductPhoto.objects.get(product=product, colour=red, status="pending_moderation")
        self.assertEqual(admin.post(f"/api/v1/manage/photos/{again.pk}/approve/").status_code, 200)

        # Approve product, and its price; it goes on sale. Then feature it on the homepage.
        self.assertEqual(admin.post(f"/api/v1/manage/catalogue/products/{pid}/approve/", {}, format="json").status_code, 200)
        req = PriceRequest.objects.get(product=product)
        res = admin.post(f"/api/v1/manage/pricing/requests/{req.pk}/approve/", {"markup_type": "percent", "markup_value": "30"}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(admin.patch(f"/api/v1/manage/catalogue/products/{pid}/", {"is_featured": True, "name": "Hacked"},
                                     format="json").status_code, 200)
        product.refresh_from_db()
        self.assertEqual((product.status, product.price, product.is_featured, product.name), ("published", D("26.00"), True, "Marula Wrap Dress"))

        # Monitor order: a customer buys two; the order shows in search, the fulfilment monitor and the overview.
        self.add(product, size="M", quantity=2)
        number = self.place(method="collect")["number"]
        self.assertEqual(self.confirm(number, user=self.boss).status_code, 200)
        found = admin.get("/api/v1/manage/orders/", {"q": number}).json()["results"]
        self.assertEqual([r["number"] for r in found], [number])
        mon = admin.get("/api/v1/manage/fulfilment/").json()
        self.assertEqual((mon["counts"]["new"], mon["counts"]["late"]), (1, 0))
        self.assertEqual(admin.get("/api/v1/manage/overview/").json()["orders"]["in_progress"], 1)
        sub = SellerOrder.objects.get(order__number=number).number
        for step, body in [("confirm_stock", {}), ("accept", {}), ("ready", {}), ("deliver", {"received_by": "Tariro Moyo"})]:
            self.assertEqual(me.post(f"/api/v1/seller/orders/{sub}/{step}/", body, format="json").status_code, 200, step)
        mon = admin.get("/api/v1/manage/fulfilment/").json()
        self.assertEqual((mon["counts"]["delivered"], mon["sellers"][0]["store"], mon["sellers"][0]["delivered"]), (1, "Mbare Threads", 1))

        # Review financial reports.
        fin = admin.get("/api/v1/manage/finance-summary/").json()
        self.assertEqual(fin["ready_for_approval"], {"count": 1, "amount": 40.0})
        self.assertEqual((fin["ledger"]["markup_revenue"], fin["ledger"]["owed_to_sellers"]), (12.0, 40.0))
        o = admin.get("/api/v1/manage/overview/").json()
        self.assertEqual((o["orders"]["completed"], o["money"]["merchandise_sales"], o["money"]["veyra_markup_revenue"]), (1, 52.0, 12.0))

        # Manage payout: verify the seller's details, approve the settlement, then create and pay the payout.
        acct = me.post("/api/v1/seller/finance/account/", {"method": "bank_transfer", "account_name": "Chipo Dube", "bank_name": "CBZ",
                                                          "branch": "Avondale", "number": "62011234567"}, format="json").json()
        self.assertEqual(admin.post(f"/api/v1/manage/payout-accounts/{acct['id']}/verify/", {}, format="json").status_code, 200)
        st = Settlement.objects.get(suborder__number=sub, kind="payable")
        res = admin.post(f"/api/v1/manage/settlements/{st.pk}/approve/")
        self.assertEqual(res.status_code, 200, res.content)
        payout = admin.post("/api/v1/manage/payouts/", {"seller": chipo.email}, format="json").json()
        self.assertEqual(payout["status"], "approved", "a payout finance creates is approved by them")
        paid = admin.post(f"/api/v1/manage/payouts/{payout['id']}/pay/", {"amount": "40.00", "method": "bank_transfer",
                                                                         "reference": "CBZ-TRF-1", "paid_on": timezone.localdate().isoformat()},
                          format="json")
        self.assertEqual(paid.status_code, 200, paid.content)
        self.assertEqual(Payout.objects.get().status, "paid")
        self.assertEqual(admin.get("/api/v1/manage/finance-summary/").json()["payouts_paid"], {"count": 1, "amount": 40.0})

        # Every step is in the audit log, with who did it.
        done = actions(self.boss)
        for expected in ["auth.login", "seller.document", "seller.approve", "photo.approve", "photo.reject", "product.approve",
                         "price-request.approve", "product.partial_update", "payment.confirm", "payout-account.verify",
                         "settlement.approve", "payout.create", "payout.pay"]:
            self.assertIn(expected, done)
        log = admin.get("/api/v1/manage/audit/", {"actor": "boss@example.com", "area": "payout"}).json()["results"]
        self.assertEqual([e["action"] for e in log], ["payout.pay", "payout.create"])
        opened = AuditEntry.objects.get(action="seller.document")
        self.assertEqual((opened.category, opened.target_id), ("access", str(profile.pk)))
        feature = AuditEntry.objects.get(action="product.partial_update")
        self.assertEqual(feature.data, {"is_featured": True, "name": "Hacked"}, "what was sent is kept, even the ignored field")


class RoleTests(CheckoutBase):
    """Spec, Part 12: each role reaches its own sections and nothing else."""

    MATRIX = {
        # path: roles allowed (super_admin always)
        "/api/v1/manage/overview/": {"admin_staff", "product_moderator", "finance_admin", "order_manager", "support_agent", "marketing_manager"},
        "/api/v1/manage/finance-summary/": {"finance_admin"},
        "/api/v1/manage/payouts/": {"finance_admin"},
        "/api/v1/manage/catalogue/products/": {"admin_staff", "product_moderator"},
        "/api/v1/manage/photos/": {"admin_staff", "product_moderator"},
        "/api/v1/manage/customers/": {"admin_staff", "order_manager", "support_agent"},
        "/api/v1/manage/support/tickets/": {"admin_staff", "order_manager", "support_agent"},
        "/api/v1/manage/campaigns/": {"marketing_manager"},
        "/api/v1/manage/content/heroes/": {"admin_staff", "marketing_manager"},
        "/api/v1/manage/fulfilment/": {"admin_staff", "finance_admin", "order_manager", "support_agent"},
        "/api/v1/manage/pos-overview/": {"admin_staff", "finance_admin"},
        "/api/v1/manage/inventory-overview/": {"admin_staff", "product_moderator", "order_manager"},
        "/api/v1/manage/staff/": set(),
        "/api/v1/manage/audit/": set(),
        "/api/v1/manage/listing-rules/": set(),
    }

    def test_each_role_reaches_only_its_sections(self):
        roles = ["admin_staff", "product_moderator", "finance_admin", "order_manager", "support_agent", "marketing_manager", "super_admin"]
        for role in roles:
            client = api(staff(f"{role}@example.com", role))
            for path, allowed in self.MATRIX.items():
                want = 200 if role == "super_admin" or role in allowed else 403
                self.assertEqual(client.get(path).status_code, want, (role, path))

    def test_money_is_left_out_for_roles_without_finance(self):
        mod = api(staff("mod@example.com", "product_moderator")).get("/api/v1/manage/overview/").json()
        self.assertNotIn("money", mod)
        self.assertEqual({a["key"] for a in mod["attention"]} & {"payouts", "settlements", "refunds"}, set())
        self.assertIn("money", api(self.finance).get("/api/v1/manage/overview/").json())

    def test_refused_attempts_are_audited_and_non_staff_are_kept_out(self):
        marketer = staff("mk@example.com", "marketing_manager")
        payout_like = api(marketer).post("/api/v1/manage/payouts/", {"seller": "x@example.com"}, format="json")
        self.assertEqual(payout_like.status_code, 403)
        entry = AuditEntry.objects.get(actor=marketer)
        self.assertEqual((entry.category, entry.action), ("security", "payout.denied"))
        customer = User.objects.create_user("c@example.com", "pw")
        self.assertEqual(api(customer).get("/api/v1/manage/overview/").status_code, 403)
        self.assertEqual(api(seller("s@example.com")).get("/api/v1/manage/overview/").status_code, 403)
        self.assertFalse(AuditEntry.objects.filter(actor=customer).exists(), "only staff activity is in the staff log")

    def test_support_can_see_customers_but_not_restrict_them(self):
        agent = api(staff("help@example.com", "support_agent"))
        c = User.objects.create_user("tariro@example.com", "pw")
        self.assertEqual(agent.get(f"/api/v1/manage/customers/{c.pk}/").status_code, 200)
        self.assertEqual(agent.post(f"/api/v1/manage/customers/{c.pk}/restrict/", {"reason": "x"}, format="json").status_code, 403)


class StaffManagementTests(CheckoutBase):
    def setUp(self):
        super().setUp()
        self.boss = staff("boss@example.com", "super_admin")
        self.me = api(self.boss)

    def test_invite_assign_suspend_and_reactivate(self):
        with self.captureOnCommitCallbacks(execute=True):
            res = self.me.post("/api/v1/manage/staff/", {"email": "Rudo@Veyra.example", "first_name": "Rudo", "roles": ["support_agent"]},
                               format="json")
        self.assertEqual(res.status_code, 201, res.content)
        member = User.objects.get(email="rudo@veyra.example")
        self.assertEqual((member.account_type, member.has_usable_password(), res.json()["status"]), ("staff", False, "invited"))
        self.assertIn("reset-password?uid=", mail.outbox[-1].body, "they choose their own password")
        self.assertNotIn("reset-password", member.notifications.get().body, "the link is never stored")
        self.assertEqual(self.me.post("/api/v1/manage/staff/", {"email": "rudo@veyra.example", "first_name": "R", "roles": ["support_agent"]},
                                      format="json").status_code, 400)
        self.assertEqual(self.me.post("/api/v1/manage/staff/", {"email": "n@veyra.example", "first_name": "N", "roles": ["god"]},
                                      format="json").status_code, 400)

        res = self.me.post(f"/api/v1/manage/staff/{member.pk}/roles/", {"roles": ["support_agent", "order_manager"]}, format="json")
        self.assertEqual(res.json()["role_labels"], ["Order Manager", "Customer Support Agent"])
        entry = AuditEntry.objects.get(action="staff.roles")
        self.assertEqual((entry.summary, entry.data["before"], entry.data["after"]),
                         ("Changed the roles of rudo@veyra.example", ["support_agent"], ["order_manager", "support_agent"]))

        member.set_password("pw")
        member.save()
        theirs = api(member)
        self.assertEqual(theirs.get("/api/v1/manage/fulfilment/").status_code, 200)
        self.assertEqual(self.me.post(f"/api/v1/manage/staff/{member.pk}/suspend/", {"reason": "Left the company"}, format="json").status_code, 200)
        self.assertIn(theirs.get("/api/v1/manage/fulfilment/").status_code, (401, 403), "access ends at once")
        login = APIClient().post("/api/v1/auth/login/", {"email": member.email, "password": "pw"}, format="json")
        self.assertEqual(login.status_code, 403)
        self.assertTrue(AuditEntry.objects.filter(action="auth.login_suspended", target_id=str(member.pk)).exists())
        self.assertEqual(self.me.post(f"/api/v1/manage/staff/{member.pk}/reactivate/").json()["status"], "active")

        detail = self.me.get(f"/api/v1/manage/staff/{self.boss.pk}/").json()
        self.assertEqual([a["action"] for a in detail["activity"]][:3], ["staff.reactivate", "staff.suspend", "staff.roles"])

    def test_safeguards_around_privileged_accounts(self):
        self.assertEqual(self.me.post(f"/api/v1/manage/staff/{self.boss.pk}/roles/", {"roles": ["support_agent"]}, format="json").status_code, 403)
        self.assertEqual(self.me.post(f"/api/v1/manage/staff/{self.boss.pk}/suspend/", {"reason": "x"}, format="json").status_code, 403)
        helper = staff("helper@example.com", "admin_staff")
        with self.assertRaises(ValidationError):
            services.suspend(helper, self.boss, "no")  # the only active Super Admin
        with self.assertRaises(ValidationError):
            services.set_roles(helper, self.boss, ["admin_staff"])
        second = staff("second@example.com", "super_admin")
        services.suspend(second, self.boss, "handover")  # fine while another Super Admin remains
        self.assertEqual(api(helper).get("/api/v1/manage/staff/").status_code, 403, "admin staff can't manage staff")
        self.assertFalse(User.objects.filter(account_type="staff", is_superuser=True).exists(), "no API makes Django superusers")

    def test_roles_table(self):
        roles = {r["value"]: r for r in self.me.get("/api/v1/manage/roles/").json()["roles"]}
        self.assertNotIn("finance.view", roles["product_moderator"]["capabilities"])
        self.assertNotIn("payouts.manage", roles["marketing_manager"]["capabilities"])
        self.assertNotIn("settings.manage", roles["finance_admin"]["capabilities"])


class CustomerTests(CheckoutBase):
    def setUp(self):
        super().setUp()
        self.ops_api = api(self.ops)
        self.tariro = User.objects.create_user("tariro@example.com", "pw", first_name="Tariro", last_name="Moyo")

    def test_search_profile_restrict_and_restore(self):
        top = f.product("Linen Top", price="13", supplier="10", sizes=("M",), stock=5)
        shopper = APIClient()
        shopper.force_login(self.tariro)
        self.add(top, api=shopper)
        number = self.checkout(method="collect", api=shopper).json()["order"]["number"]
        self.confirm(number)
        rows = self.ops_api.get("/api/v1/manage/customers/", {"q": "moyo"}).json()["results"]
        self.assertEqual([(r["email"], r["orders"], r["spent"]) for r in rows], [("tariro@example.com", 1, 13.0)])
        self.assertEqual(self.ops_api.get("/api/v1/manage/customers/", {"q": number}).json()["count"], 1, "found by order number")
        APIClient().post("/api/v1/auth/login/", {"email": "tariro@example.com", "password": "wrong"}, format="json")
        profile = self.ops_api.get(f"/api/v1/manage/customers/{self.tariro.pk}/").json()
        self.assertEqual(profile["recent_orders"][0]["number"], number)
        self.assertEqual(profile["security"][0]["action"], "auth.login_failed", "sign-in problems are visible")

        self.assertEqual(self.ops_api.post(f"/api/v1/manage/customers/{self.tariro.pk}/restrict/", {}, format="json").status_code, 400, "a reason")
        res = self.ops_api.post(f"/api/v1/manage/customers/{self.tariro.pk}/restrict/", {"reason": "Chargeback fraud"}, format="json")
        self.assertEqual(res.json()["status"], "restricted")
        self.assertEqual(APIClient().post("/api/v1/auth/login/", {"email": "tariro@example.com", "password": "pw"}, format="json").status_code, 403)
        self.assertEqual(self.tariro.notifications.filter(kind="account.restricted").count(), 1)
        self.assertEqual(self.ops_api.post(f"/api/v1/manage/customers/{self.tariro.pk}/restore/").json()["status"], "active")
        self.assertEqual(AuditEntry.objects.filter(actor=self.ops, area="customer").count(), 2)

    def test_only_customers_are_restricted_here(self):
        s = seller("s@example.com")
        self.assertEqual(self.ops_api.post(f"/api/v1/manage/customers/{s.pk}/restrict/", {"reason": "x"}, format="json").status_code, 404)
        self.assertEqual(self.ops_api.post(f"/api/v1/manage/customers/{self.ops.pk}/restrict/", {"reason": "x"}, format="json").status_code, 404)


class MonitoringTests(CheckoutBase):
    def test_pos_overview_keeps_till_money_apart(self):
        alice = seller("alice@example.com")
        top = f.product("Linen Top", price="13", supplier="10", sizes=("M",), stock=10, seller=alice)
        self.add(top)
        self.confirm(self.place(method="collect")["number"])
        res = api(alice).post("/api/v1/seller/pos/transactions/", {
            "idempotency_key": "6f1c2f9e-7a6b-4a39-9d1e-3c2b1a0f9e8d", "payment_method": "cash", "amount_tendered": "100",
            "lines": [{"variant_id": variant(top).pk, "quantity": 3, "unit_price": "13.00"}]}, format="json")
        self.assertEqual(res.status_code, 201, res.content)
        pos = api(self.finance).get("/api/v1/manage/pos-overview/", {"period": "7d"}).json()
        self.assertEqual((pos["transactions"], pos["units"], pos["turnover"], pos["active_tills"]), (1, 3, 39.0, 1))
        self.assertEqual((pos["by_store"][0]["store"], pos["by_method"][0]["payment_method_name"]), ("Alice", "Cash"))
        self.assertEqual(len(pos["series"]), 7)
        o = api(self.finance).get("/api/v1/manage/overview/").json()
        self.assertEqual(o["money"]["merchandise_sales"], 13.0, "till turnover is never VEYRA's sales")

    def test_inventory_overview_and_suspicious_changes(self):
        alice = seller("alice@example.com")
        top = f.product("Linen Top", price="13", supplier="10", sizes=("M", "L"), stock=20, seller=alice)
        me = api(alice)
        rec = variant(top).inventory_records.get()
        res = me.post(f"/api/v1/seller/store/inventory/{rec.pk}/adjust/", {"quantity_change": -12, "reason": "count_correction",
                                                                           "note": "Recount"}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        inv = api(self.ops).get("/api/v1/manage/inventory-overview/").json()
        self.assertEqual(inv["by_seller"][0]["store"], "Alice")
        self.assertEqual(inv["totals"]["on_hand"], 28)
        self.assertEqual(inv["suspicious"][0]["change"], -12)
        self.assertEqual(api(self.ops).patch(f"/api/v1/manage/inventory/{rec.pk}/", {"reorder_threshold": 1}, format="json").status_code, 403,
                         "staff investigate a seller's stock; they never change it")


class AuditIntegrityTests(CheckoutBase):
    def test_entries_are_append_only(self):
        boss = staff("boss@example.com", "super_admin")
        api(boss).post("/api/v1/manage/listing-rules/", {}, format="json")  # 405: not recorded
        api(boss).put("/api/v1/manage/listing-rules/", {"review_low_risk": ["tags"]}, format="json")
        entry = AuditEntry.objects.get(action="admin-listing-rules.update")
        entry.summary = "Nothing happened"
        with self.assertRaises(DatabaseError), transaction.atomic():
            entry.save()
        with self.assertRaises(DatabaseError), transaction.atomic():
            AuditEntry.objects.filter(pk=entry.pk).delete()
        self.assertEqual(AuditEntry.objects.get(pk=entry.pk).data, {"review_low_risk": ["tags"]})

    def test_price_previews_are_not_recorded_as_changes(self):
        boss = staff("boss@example.com", "super_admin")
        res = api(boss).post("/api/v1/manage/pricing/requests/preview/", {"supplier_price": "20", "markup_type": "percent",
                                                                            "markup_value": "40"}, format="json")
        self.assertEqual(res.status_code, 200, res.content[:300])
        self.assertFalse(AuditEntry.objects.filter(action__endswith=".preview").exists())

    def test_secrets_are_never_written(self):
        self.assertEqual(redact({"password": "hunter2", "new_password": "x", "bank_reference": "CBZ-1", "number": "62011234567",
                                 "nested": {"api_key": "k"}, "reason": "ok"}),
                         {"password": "•••", "new_password": "•••", "bank_reference": "CBZ-1", "number": "•••",
                          "nested": {"api_key": "•••"}, "reason": "ok"})

    def test_failed_sign_ins_and_django_admin_changes_are_recorded(self):
        APIClient().post("/api/v1/auth/login/", {"email": "nobody@example.com", "password": "nope"}, format="json")
        entry = AuditEntry.objects.get(action="auth.login_failed")
        self.assertEqual((entry.category, entry.actor_email, entry.actor_id), ("security", "nobody@example.com", None))
        root = User.objects.create_superuser("root@example.com", "pw", account_type="staff")
        c = APIClient()
        c.force_login(root)
        res = c.post("/django-admin/catalogue/brand/add/", {"name": "Test Brand", "slug": "test-brand"})
        self.assertEqual(res.status_code, 302, res.content[:300])
        entry = AuditEntry.objects.get(action__startswith="admin.", actor=root)
        self.assertEqual((entry.area, entry.data["name"]), ("django-admin", "Test Brand"))
