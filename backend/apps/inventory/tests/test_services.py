import threading
import time
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from apps.catalogue.tests import factories as f
from apps.inventory import services as s
from apps.inventory.models import InventoryMovement, InventoryRecord, MovementType, ReturnCondition, StockReservation

User = get_user_model()


def one_record(stock=10, **kw):
    """A product with a single variant and its stock record."""
    p = f.product(sizes=("M",), stock=stock, **kw)
    return InventoryRecord.objects.get(variant__product=p)


class LedgerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("stock@example.com", "pw")
        self.r = one_record(15)

    def fresh(self):
        self.r.refresh_from_db()
        return self.r

    def lines(self):
        return list(InventoryMovement.objects.filter(record=self.r).order_by("id").values_list(
            "movement_type", "bucket", "quantity_change", "previous_quantity", "new_quantity"))

    def test_initial_then_restock_matches_the_spec_example(self):
        s.restock(self.r, 20, self.user, reference="DN-118", note="Spring delivery")
        self.assertEqual(self.fresh().on_hand, 35)
        self.assertEqual(self.lines(), [("initial", "on_hand", 15, 0, 15), ("restock", "on_hand", 20, 15, 35)])
        m = InventoryMovement.objects.filter(record=self.r).latest("id")
        self.assertEqual((m.user, m.reference, m.reason, m.product_id, m.location_id),
                         (self.user, "DN-118", "Spring delivery", self.r.variant.product_id, self.r.location_id))

    def test_initial_stock_only_once(self):
        with self.assertRaises(s.StockRuleBroken):
            s.set_initial_stock(self.r, 5)

    def test_every_quantity_sums_back_from_the_ledger(self):
        res = s.reserve(self.r, 4, "ORDER-1")
        s.sell_in_store(self.r, 3, "POS-1", self.user)
        s.complete_reservation(res)
        s.adjust(self.r, -2, "damaged", self.user)
        s.record_return(self.r, 1, ReturnCondition.SELLABLE, "pos", self.user, reference="POS-1")
        r = self.fresh()
        for bucket in ["on_hand", "reserved", "damaged", "awaiting_inspection"]:
            total = sum(q for _, b, q, _, _ in self.lines() if b == bucket)
            self.assertEqual(total, getattr(r, bucket), bucket)
        self.assertEqual((r.on_hand, r.reserved, r.damaged, r.available), (15 - 3 - 4 - 2 + 1, 0, 2, 7))

    def test_adjustments_need_a_reason(self):
        with self.assertRaises(s.StockRuleBroken):
            s.adjust(self.r, -1, "", self.user)
        with self.assertRaises(s.StockRuleBroken):
            s.adjust(self.r, -1, "other", self.user, note="  ")
        s.adjust(self.r, -1, "other", self.user, note="Used for a photo shoot")
        self.assertIn("photo shoot", InventoryMovement.objects.latest("id").reason)
        s.adjust(self.r, 3, "count_correction", self.user)
        self.assertEqual(InventoryMovement.objects.latest("id").movement_type, MovementType.CORRECTION)
        self.assertEqual(self.fresh().on_hand, 17)

    def test_damage_moves_stock_aside_rather_than_deleting_it(self):
        s.adjust(self.r, -2, "damaged", self.user)
        r = self.fresh()
        self.assertEqual((r.on_hand, r.damaged, r.available), (13, 2, 13))
        with self.assertRaises(s.StockRuleBroken):
            s.adjust(self.r, 2, "damaged", self.user)

    def test_stock_never_goes_negative(self):
        with self.assertRaises(s.OutOfStock):
            s.adjust(self.r, -16, "lost", self.user)
        with self.assertRaises(s.OutOfStock):
            s.sell_in_store(self.r, 16, "POS-9", self.user)
        with self.assertRaises(s.OutOfStock):
            s.reserve(self.r, 16, "ORDER-9")
        self.assertEqual(self.fresh().on_hand, 15)
        self.assertEqual(len(self.lines()), 1, "failed attempts leave no trace in the ledger")

    def test_pos_cannot_sell_units_held_for_online_orders(self):
        s.reserve(self.r, 14, "ORDER-2")
        with self.assertRaises(s.OutOfStock) as e:
            s.sell_in_store(self.r, 2, "POS-2", self.user)
        self.assertIn("Only 1", str(e.exception.detail))
        with self.assertRaises(s.OutOfStock):
            s.adjust(self.r, -2, "lost", self.user)
        s.sell_in_store(self.r, 1, "POS-3", self.user)
        self.assertEqual(self.fresh().available, 0)

    def test_reservations_complete_release_and_expire_once(self):
        a = s.reserve(self.r, 2, "ORDER-A")
        b = s.reserve(self.r, 3, "ORDER-B", minutes=1)
        s.release_reservation(a)
        with self.assertRaises(s.StockRuleBroken):
            s.complete_reservation(a)
        self.assertEqual(s.release_expired(now=timezone.now() + timedelta(minutes=2)), 1)
        b.refresh_from_db()
        self.assertEqual(b.status, StockReservation.Status.EXPIRED)
        r = self.fresh()
        self.assertEqual((r.on_hand, r.reserved), (15, 0))
        self.assertEqual(s.release_expired(now=timezone.now() + timedelta(days=1)), 0)

    def test_returns_are_classified_before_going_back_on_sale(self):
        s.sell_in_store(self.r, 5, "POS-4", self.user)
        s.record_return(self.r, 1, ReturnCondition.DAMAGED, "online", self.user, reference="ORDER-4")
        s.record_return(self.r, 1, ReturnCondition.UNSUITABLE, "online", self.user)
        waiting = s.record_return(self.r, 3, ReturnCondition.AWAITING_INSPECTION, "pos", self.user, reference="POS-4")
        r = self.fresh()
        self.assertEqual((r.on_hand, r.damaged, r.awaiting_inspection), (10, 2, 3), "nothing returned is on sale yet")
        s.inspect_return(waiting, 2, ReturnCondition.SELLABLE, self.user)
        s.inspect_return(waiting, 1, ReturnCondition.DAMAGED, self.user)
        r = self.fresh()
        self.assertEqual((r.on_hand, r.damaged, r.awaiting_inspection), (12, 3, 0))
        with self.assertRaises(s.StockRuleBroken):
            s.inspect_return(waiting, 1, ReturnCondition.SELLABLE, self.user)

    def test_ledger_cannot_be_changed(self):
        m = InventoryMovement.objects.first()
        with self.assertRaises(ValueError):
            m.save()
        with self.assertRaises(ValueError):
            m.delete()
        for sql in ["UPDATE inventory_inventorymovement SET quantity_change = 1", "DELETE FROM inventory_inventorymovement"]:
            with self.assertRaises(DatabaseError), transaction.atomic(), connection.cursor() as c:
                c.execute(sql)
        self.assertEqual(InventoryMovement.objects.count(), 1)

    def test_database_refuses_reserving_more_than_on_hand(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            InventoryRecord.objects.filter(pk=self.r.pk).update(reserved=99)

    def test_storefront_sees_shared_stock(self):
        url = f"/api/v1/catalogue/products/?ids={self.r.variant.product_id}"
        s.reserve(self.r, 10, "ORDER-5")
        s.sell_in_store(self.r, 3, "POS-5", self.user)
        card = self.client.get(url).json()["results"][0]
        self.assertEqual((card["stock"], card["variants"][0]["stock"], card["stock_status"]), (2, 2, "low-stock"))
        s.sell_in_store(self.r, 2, "POS-6", self.user)
        card = self.client.get(url).json()["results"][0]
        self.assertEqual((card["stock"], card["sold_out_sizes"]), (0, ["M"]))
        self.assertEqual(self.client.get(url.replace("?ids", "?size=M&ids")).json()["count"], 0)


class RaceTests(TransactionTestCase):
    """Scenario C: one unit left, an online buyer and a shop-counter buyer at the same moment."""

    def run_together(self, *jobs):
        results, start = [None] * len(jobs), threading.Barrier(len(jobs))

        def worker(i, job):
            try:
                start.wait()
                results[i] = ("ok", job())
            except s.OutOfStock as e:
                results[i] = ("out", str(e.detail))
            finally:
                connection.close()

        threads = [threading.Thread(target=worker, args=(i, j)) for i, j in enumerate(jobs)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        return results

    def test_online_and_pos_cannot_both_take_the_last_unit(self):
        r = one_record(1)
        cashier = User.objects.create_user("till@example.com", "pw")
        results = self.run_together(lambda: s.reserve(r, 1, "ORDER-77"), lambda: s.sell_in_store(r, 1, "POS-77", cashier))
        self.assertEqual(sorted(x[0] for x in results), ["ok", "out"], results)
        self.assertIn("out of stock", next(x[1] for x in results if x[0] == "out"))
        r.refresh_from_db()
        self.assertEqual(r.available, 0)
        self.assertEqual(r.on_hand - r.reserved, 0)

    def test_the_second_buyer_waits_for_the_first_and_then_sees_nothing_left(self):
        """Deterministic version: the first sale holds its lock while the second one tries."""
        r = one_record(1)
        cashier = User.objects.create_user("till2@example.com", "pw")
        locked, order = threading.Event(), []

        def online():
            with transaction.atomic():
                s.reserve(r, 1, "ORDER-88")
                locked.set()
                time.sleep(0.6)  # still inside the transaction: the row stays locked
                order.append("online committed")
            return "reserved"

        def pos():
            locked.wait(10)
            try:
                return s.sell_in_store(r, 1, "POS-88", cashier)
            finally:
                order.append("pos finished")

        results = self.run_together(online, pos)
        self.assertEqual(results[0], ("ok", "reserved"))
        self.assertEqual(results[1][0], "out")
        self.assertEqual(order, ["online committed", "pos finished"], "the POS waited for the lock")

    def test_many_buyers_three_units(self):
        r = one_record(3)
        cashier = User.objects.create_user("till3@example.com", "pw")
        jobs = [(lambda i=i: s.sell_in_store(r, 1, f"POS-{i}", cashier)) if i % 2 else (lambda i=i: s.reserve(r, 1, f"ORDER-{i}"))
                for i in range(10)]
        results = self.run_together(*jobs)
        self.assertEqual([x[0] for x in results].count("ok"), 3, results)
        r.refresh_from_db()
        self.assertEqual(r.available, 0)
        self.assertEqual(InventoryMovement.objects.filter(record=r).exclude(movement_type="initial").count(), 3)
