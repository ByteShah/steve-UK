from datetime import datetime

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.addons.stock.tests.common import TestStockCommon

from ..models.fill_logic import NO_ROOM, NO_SPLIT, NO_VOLUME, PARTIAL, WHOLE, plan_fill


@tagged("post_install", "-at_install")
class TestContainer(TestStockCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env["res.partner"].create({"name": "Test Vendor"})
        cls.warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.env.company.id)], limit=1)
        cls.prod = {
            "A": cls._product("Prod A", 0.5),
            "B": cls._product("Prod B", 1.5),
            "C": cls._product("Prod C", 0.2),
        }

    def setUp(self):
        super().setUp()
        self.orders = self.env["purchase.order"]  # the orders of this test; a real database has other open lines
        # a real database may already have open containers with free space: the tests start from none
        self.env["plan.container"].search([("state", "=", "open")]).write({"state": "full"})
        self.env.company.container_auto_plan = False  # these tests plan by hand

    @classmethod
    def _product(cls, name, volume, **vals):
        return cls.env["product.product"].create({
            "name": name, "type": "consu", "is_storable": True, "volume": volume, **vals})

    def _order(self, lines, date=None):
        """lines: [(product, qty)]"""
        order = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "picking_type_id": self.warehouse.in_type_id.id,
            "date_order": date or datetime(2000, 1, 1),
            "order_line": [(0, 0, {"product_id": p.id, "product_qty": q, "price_unit": 10.0}) for p, q in lines],
        })
        order.with_context(skip_ean_sku_check=True, skip_po_authorization=True).button_confirm()
        self.orders |= order
        return order

    def _container(self, capacity=10.0):
        return self.env["plan.container"].create({"capacity": capacity})

    def _fill(self, container, adjust=None):
        wizard = self.env["plan.container.fill"].create({"container_id": container.id})
        if adjust:
            adjust(wizard)
        wizard.line_ids.filtered(lambda l: l.order_id not in self.orders).qty = 0
        wizard.action_confirm()
        return wizard

    def _mine(self, wizard):
        return wizard.line_ids.filtered(lambda l: l.order_id in self.orders)

    def _example_orders(self):
        po1 = self._order([(self.prod["A"], 8), (self.prod["B"], 10)], date=datetime(2000, 1, 1))
        po2 = self._order([(self.prod["C"], 5)], date=datetime(2000, 1, 2))
        return po1, po2

    def _loaded(self, container):
        return {l.product_id.name: l.qty for l in container.line_ids}

    # ---- the fill logic ------------------------------------------------------------------

    def _spec(self, key, unplanned, unit_volume, split="unit", pack=1.0):
        return {"key": key, "unplanned": unplanned, "unit_volume": unit_volume,
                "split_type": split, "pack_size": pack, "rounding": 0.01}

    def test_logic_user_example(self):
        result = plan_fill(10, [self._spec("A", 8, 0.5), self._spec("B", 10, 1.5), self._spec("C", 5, 0.2)])
        self.assertEqual(result["A"], (8, WHOLE))
        self.assertEqual(result["B"], (4, PARTIAL))
        self.assertEqual(result["C"], (0.0, NO_ROOM))

    def test_logic_decimal_product(self):
        result = plan_fill(6, [self._spec("F", 1000, 0.02, split="decimal")])
        self.assertEqual(result["F"], (300.0, PARTIAL))

    def test_logic_decimal_rounds_down(self):
        result = plan_fill(1, [self._spec("F", 100, 0.03, split="decimal")])
        self.assertEqual(result["F"][0], 33.33)

    def test_logic_pack_multiple(self):
        result = plan_fill(7, [self._spec("P", 48, 0.5, split="pack", pack=12)])
        self.assertEqual(result["P"], (12, PARTIAL))  # one pack = 6, the next pack would need 12

    def test_logic_do_not_split_skips_and_later_line_fills_the_gap(self):
        result = plan_fill(3, [self._spec("M", 1, 4.0, split="none"), self._spec("S", 20, 0.1)])
        self.assertEqual(result["M"], (0.0, NO_SPLIT))
        self.assertEqual(result["S"], (20, WHOLE))

    def test_logic_gap_left_by_a_partial_line_goes_to_a_later_line(self):
        # 5 free: 3 units of 1.5 = 4.5, the gap 0.5 takes 2 units of 0.2
        result = plan_fill(5, [self._spec("B", 10, 1.5), self._spec("C", 5, 0.2)])
        self.assertEqual(result["B"], (3, PARTIAL))
        self.assertEqual(result["C"], (2, PARTIAL))

    def test_logic_no_volume(self):
        result = plan_fill(10, [self._spec("X", 5, 0.0), self._spec("A", 2, 0.5)])
        self.assertEqual(result["X"], (0.0, NO_VOLUME))
        self.assertEqual(result["A"], (2, WHOLE))

    # ---- filling a container -------------------------------------------------------------

    def test_user_example_fills_two_containers(self):
        po1, po2 = self._example_orders()
        c1 = self._container(10)
        self._fill(c1)
        self.assertEqual(self._loaded(c1), {"Prod A": 8, "Prod B": 4})
        self.assertAlmostEqual(c1.used_volume, 10.0)
        self.assertEqual(c1.state, "full")
        line_b = po1.order_line.filtered(lambda l: l.product_id == self.prod["B"])
        self.assertEqual(line_b.container_qty, 4)
        self.assertEqual(line_b.container_unplanned_qty, 6)
        self.assertEqual(line_b.container_status, "partial")
        c2 = self._container(10)
        self._fill(c2)
        self.assertEqual(self._loaded(c2), {"Prod B": 6, "Prod C": 5})
        self.assertAlmostEqual(c2.used_volume, 10.0)
        self.assertEqual(line_b.container_status, "full")
        self.assertEqual(len(po1.container_line_ids), 3)

    def test_oldest_order_first(self):
        newer = self._order([(self.prod["A"], 8)], date=datetime(2000, 3, 1))
        older = self._order([(self.prod["A"], 8)], date=datetime(2000, 1, 1))
        container = self._container(4)
        self._fill(container)
        self.assertEqual(container.line_ids.order_id, older)
        self.assertEqual(newer.order_line.container_qty, 0)

    def test_wizard_quantity_can_be_changed_by_hand(self):
        self._example_orders()
        container = self._container(10)

        def adjust(wizard):
            line_c = self._mine(wizard).filtered(lambda l: l.product_id == self.prod["C"])
            line_c.qty = 5
            line_b = self._mine(wizard).filtered(lambda l: l.product_id == self.prod["B"])
            line_b.qty = 3  # 4.5 + 4 + 1 = 9.5
        self._fill(container, adjust)
        self.assertEqual(self._loaded(container), {"Prod A": 8, "Prod B": 3, "Prod C": 5})
        self.assertEqual(container.state, "open")
        self.assertAlmostEqual(container.free_volume, 0.5)

    def test_fill_again_adds_to_the_same_line(self):
        self._order([(self.prod["A"], 20)])
        container = self._container(10)
        self._fill(container, lambda w: setattr(self._mine(w), "qty", 4))
        self._fill(container, lambda w: setattr(self._mine(w), "qty", 6))
        self.assertEqual(len(container.line_ids), 1)
        self.assertEqual(container.line_ids.qty, 10)

    def test_over_capacity_is_blocked(self):
        self._order([(self.prod["A"], 40)])
        container = self._container(10)
        with self.assertRaises(ValidationError):
            self._fill(container, lambda w: setattr(self._mine(w), "qty", 30))

    def test_manager_can_allow_over_fill(self):
        self._order([(self.prod["A"], 40)])
        container = self._container(10)
        container.allow_overfill = True
        self._fill(container, lambda w: setattr(self._mine(w), "qty", 30))
        self.assertAlmostEqual(container.used_volume, 15.0)

    def test_cannot_load_more_than_ordered(self):
        self._order([(self.prod["A"], 8)])
        container = self._container(100)
        with self.assertRaises(UserError):
            self._fill(container, lambda w: setattr(self._mine(w), "qty", 9))

    def test_product_without_volume_is_not_proposed(self):
        nov = self._product("No Volume", 0.0)
        self._order([(nov, 5)])
        container = self._container(10)
        wizard = self.env["plan.container.fill"].create({"container_id": container.id})
        self.assertFalse(self._mine(wizard))
        self.assertGreaterEqual(wizard.no_volume_count, 1)
        # even a line added by hand is refused
        line = self.env["plan.container.fill.line"].create({
            "wizard_id": wizard.id, "purchase_line_id": self.orders.order_line.id, "qty": 5})
        with self.assertRaises(UserError):
            wizard.action_confirm()

    def test_not_confirmed_order_is_not_offered(self):
        draft = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "order_line": [(0, 0, {"product_id": self.prod["A"].id, "product_qty": 5, "price_unit": 1.0})]})
        wizard = self.env["plan.container.fill"].create({"container_id": self._container(10).id})
        self.assertNotIn(draft.order_line, wizard.line_ids.purchase_line_id)

    def test_pack_product_in_the_wizard(self):
        carton = self._product("Carton", 0.5, container_split="pack", container_pack_size=12)
        self._order([(carton, 48)])
        container = self._container(7)
        self._fill(container)
        self.assertEqual(container.line_ids.qty, 12)

    def test_lines_locked_when_not_open(self):
        self._order([(self.prod["A"], 4)])
        container = self._container(100)
        self._fill(container)
        container.action_mark_full()
        with self.assertRaises(UserError):
            container.line_ids.qty = 1
        container.action_reopen()
        container.line_ids.qty = 1
        self.assertEqual(container.line_ids.qty, 1)

    def test_packing_list_report(self):
        self._order([(self.prod["A"], 4)])
        container = self._container(100)
        self._fill(container)
        html = self.env["ir.actions.report"]._render_qweb_html(
            "js_container_plan.report_container_document", container.ids)[0].decode()
        self.assertIn(container.name, html)
        self.assertIn("Prod A", html)

    # ---- automatic planning: no container has to be created by hand ---------------------------

    def _names(self, container):
        return {l.product_id.name: l.qty for l in container.line_ids}

    def test_default_capacity_comes_from_settings(self):
        self.env.company.container_capacity = 12
        self.assertEqual(self.env["plan.container"].create({}).capacity, 12)
        settings = self.env["res.config.settings"].create({"container_capacity": 25})
        settings.execute()
        self.assertEqual(self.env.company.container_capacity, 25)
        self.assertEqual(self.env["plan.container"].create({}).capacity, 25)

    def test_plan_creates_the_containers_by_itself(self):
        self.env.company.container_capacity = 10
        po1, po2 = self._example_orders()
        before = self.env["plan.container"].search([])
        result = self.env["plan.container"]._plan_lines((po1 | po2).order_line)
        created = self.env["plan.container"].search([]) - before
        self.assertEqual(result["created"], created)
        self.assertEqual(len(created), 2)
        first, second = created.sorted("id")
        self.assertEqual(self._names(first), {"Prod A": 8, "Prod B": 4})
        self.assertEqual(self._names(second), {"Prod B": 6, "Prod C": 5})
        self.assertEqual((first.state, second.state), ("full", "full"))
        self.assertEqual((po1.container_status, po2.container_status), ("full", "full"))
        self.assertEqual(po1.container_names, "%s, %s" % (first.name, second.name))
        self.assertEqual(po2.container_names, second.name)
        self.assertEqual(first.order_names, po1.name)
        self.assertEqual(second.order_names, "%s, %s" % (po1.name, po2.name))

    def test_container_size_defaults_from_settings_and_must_be_positive(self):
        self.env.company.container_capacity = 10
        po = self._order([(self.prod["A"], 8)])
        self.assertEqual(po.container_max_cbm, 10)
        with self.assertRaises(ValidationError):
            po.container_max_cbm = 0

    def test_create_containers_uses_the_max_cbm_of_the_order_and_does_not_duplicate(self):
        self.env.company.container_capacity = 100
        po = self._order([(self.prod["A"], 8), (self.prod["B"], 10)])  # 19 CBM
        po.container_max_cbm = 10
        po.action_create_containers()
        containers = po.container_line_ids.container_id
        self.assertEqual(len(containers), 2)
        self.assertEqual(set(containers.mapped("capacity")), {10.0})
        self.assertEqual(po.container_print_max_cbm, 20.0)
        before = self.env["plan.container"].search_count([])
        po.action_create_containers()
        self.assertEqual(self.env["plan.container"].search_count([]), before)

    def test_create_containers_keeps_other_orders_open_containers_alone(self):
        self.env.company.container_capacity = 10
        open_container = self._container(10.0)
        po = self._order([(self.prod["C"], 5)])  # 1 CBM would fit the open container
        po.action_create_containers()
        self.assertFalse(open_container.line_ids)
        self.assertEqual(len(po.container_line_ids.container_id), 1)

    def test_create_containers_needs_a_confirmed_order(self):
        po = self.env["purchase.order"].create({"partner_id": self.vendor.id})
        with self.assertRaises(UserError):
            po.action_create_containers()

    def test_add_to_container_button_uses_free_space_first(self):
        self.env.company.container_capacity = 10
        po1, po2 = self._example_orders()
        action = po1.action_plan_containers()
        self.assertEqual(action["tag"], "display_notification")
        containers = self.env["plan.container"].search([("line_ids.order_id", "=", po1.id)], order="id")
        self.assertEqual(len(containers), 2)
        self.assertEqual(containers[1].state, "open")
        self.assertAlmostEqual(containers[1].free_volume, 1.0)
        count = self.env["plan.container"].search_count([])
        po2.action_plan_containers()  # the 5 pillows (1 m3) go in the free space of the second container
        self.assertEqual(self.env["plan.container"].search_count([]), count)
        self.assertEqual(self._names(containers[1]), {"Prod B": 6, "Prod C": 5})
        self.assertEqual(containers[1].state, "full")

    def test_packing_status_of_an_order(self):
        po1, po2 = self._example_orders()
        self.assertEqual((po1.container_status, po2.container_status), ("none", "none"))
        draft = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "order_line": [(0, 0, {"product_id": self.prod["A"].id, "product_qty": 1, "price_unit": 1.0})]})
        self.assertFalse(draft.container_status)
        container = self._container(10)
        self._fill(container)
        self.assertEqual(po1.container_status, "partial")
        self.assertEqual(po2.container_status, "none")

    def test_line_too_big_for_an_empty_container_does_not_loop(self):
        self.env.company.container_capacity = 10
        big = self._product("Big", 12.0)
        po = self._order([(big, 2)])
        count = self.env["plan.container"].search_count([])
        result = self.env["plan.container"]._plan_lines(po.order_line)
        self.assertEqual(result["stuck"], po.order_line)
        self.assertFalse(result["created"])
        self.assertEqual(self.env["plan.container"].search_count([]), count)  # no empty container is left behind
        action = po.action_plan_containers()
        self.assertEqual(action["params"]["type"], "warning")
        self.assertIn("Too big", action["params"]["message"])

    def test_no_split_line_bigger_than_the_capacity_is_reported(self):
        self.env.company.container_capacity = 10
        machine = self._product("Machine", 11.0, container_split="none")
        po = self._order([(machine, 1)])
        result = self.env["plan.container"]._plan_lines(po.order_line)
        self.assertEqual(result["stuck"], po.order_line)

    def test_product_without_volume_is_reported_and_skipped(self):
        self.env.company.container_capacity = 10
        nov = self._product("No Volume", 0.0)
        po = self._order([(nov, 3), (self.prod["A"], 4)])
        result = self.env["plan.container"]._plan_lines(po.order_line)
        self.assertEqual(result["no_volume"].product_id, nov)
        self.assertEqual(po.order_line.filtered(lambda l: l.product_id == self.prod["A"]).container_qty, 4)
        self.assertIn("No Volume", self.env["plan.container"]._plan_message(result))

    def test_containers_are_made_on_confirm_and_on_save_in_the_size_of_the_order(self):
        self.env.company.container_auto_plan = True
        self.env.company.container_capacity = 100
        po = self.env["purchase.order"].create({
            "partner_id": self.vendor.id, "picking_type_id": self.warehouse.in_type_id.id,
            "container_max_cbm": 10,
            "order_line": [(0, 0, {"product_id": self.prod["B"].id, "product_qty": 10, "price_unit": 1})]})  # 15 CBM
        self.assertFalse(po.container_ids)  # a quotation has no containers
        po.with_context(skip_ean_sku_check=True, skip_po_authorization=True).button_confirm()
        self.assertEqual(len(po.container_ids), 2)
        self.assertEqual(set(po.container_ids.mapped("capacity")), {10.0})
        self.assertEqual(po.container_status, "full")
        # saving with more quantity fills the order's own containers first, then makes new ones
        # (1.5 CBM a unit: 6 units fit a 10 CBM container, 20 units need 4)
        po.order_line.product_qty = 20
        self.assertEqual(len(po.container_ids), 4)
        self.assertEqual(po.container_status, "full")
        before = self.env["plan.container"].search_count([])
        po.write({"partner_ref": "again"})
        po.container_max_cbm = 10
        self.assertEqual(self.env["plan.container"].search_count([]), before)

    def test_plan_on_confirm_when_the_setting_is_on(self):
        self.env.company.container_capacity = 10
        self.env.company.container_auto_plan = True
        po = self._order([(self.prod["A"], 8)])
        self.assertEqual(po.container_status, "full")
        self.assertTrue(po.container_names)
        self.env.company.container_auto_plan = False
        po2 = self._order([(self.prod["A"], 8)])
        self.assertEqual(po2.container_status, "none")

    def test_plan_all_orders(self):
        self.env.company.container_capacity = 10
        po1, po2 = self._example_orders()
        action = self.env["plan.container"].action_plan_all()
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual((po1 | po2).mapped("container_status"), ["full", "full"])

    def test_capacity_cannot_go_below_what_is_loaded(self):
        self._order([(self.prod["A"], 8)])
        container = self._container(10)
        self._fill(container)
        with self.assertRaises(ValidationError):
            container.capacity = 3
        container.capacity = 4
        self.assertEqual(container.capacity, 4)

    def test_add_to_container_opens_the_container(self):
        self.env.company.container_capacity = 10
        po1, po2 = self._example_orders()
        action = po1.action_plan_containers()  # lines in two containers: a list
        nxt = action["params"]["next"]
        self.assertEqual(nxt["view_mode"], "list,form")
        self.assertEqual(len(nxt["domain"][0][2]), 2)
        action = po2.action_plan_containers()  # the pillows: one container
        nxt = action["params"]["next"]
        self.assertEqual(nxt["res_model"], "plan.container")
        self.assertEqual(nxt["view_mode"], "form")
        self.assertTrue(nxt["res_id"])

    def test_order_shows_its_containers(self):
        self.env.company.container_capacity = 10
        po1, po2 = self._example_orders()
        po1.action_plan_containers()
        self.assertEqual(po1.container_count, 2)
        self.assertEqual(len(po1.container_ids), 2)
        self.assertEqual(po1.action_view_containers()["view_mode"], "list,form")
        po2.action_plan_containers()
        self.assertEqual(po2.container_count, 1)
        self.assertEqual(po2.action_view_containers()["view_mode"], "form")

    # ---- cancel, reduce, receive, company ----------------------------------------------------

    def test_cancelled_order_frees_its_container(self):
        self.env.company.container_capacity = 10
        po1, po2 = self._example_orders()
        po1.action_plan_containers()
        po2.action_plan_containers()
        full = po1.container_ids.filtered(lambda c: c.state == "full")
        if po1.locked:
            po1.button_unlock()
        po1.button_cancel()
        self.assertFalse(po1.container_line_ids)
        self.assertEqual(po1.container_status, False)
        self.assertTrue(all(c.state == "open" for c in full if c.free_volume > 0))
        # the freed space is used by the next order
        po3 = self._order([(self.prod["A"], 4)])
        po3.action_plan_containers()
        self.assertEqual(po3.container_status, "full")

    def test_reducing_an_order_takes_back_the_extra(self):
        self.env.company.container_capacity = 100
        po = self._order([(self.prod["A"], 8)])
        po.action_plan_containers()
        container = po.container_ids
        po.order_line.product_qty = 5
        self.assertEqual(sum(po.container_line_ids.mapped("qty")), 5)
        self.assertEqual(container.used_volume, 2.5)
        po.order_line.product_qty = 6  # more is not loaded by itself
        self.assertEqual(sum(po.container_line_ids.mapped("qty")), 5)
        self.assertEqual(po.container_status, "partial")

    def test_received_quantity_goes_to_the_oldest_container_first(self):
        self.env.company.container_capacity = 10
        po1, po2 = self._example_orders()
        po1.action_plan_containers()
        line_b = po1.order_line.filtered(lambda l: l.product_id == self.prod["B"])
        first, second = line_b.container_line_ids.sorted(lambda l: l.container_id.id)
        self.assertEqual((first.qty, second.qty), (4, 6))
        self.assertEqual(first.received_qty, 0)
        picking = po1.picking_ids
        for move in picking.move_ids:
            move.quantity = 4 if move.product_id == self.prod["B"] else move.product_uom_qty
        picking.with_context(skip_backorder=True, skip_sms=True).button_validate()
        self.assertEqual(first.received_qty, 4)
        self.assertEqual(second.received_qty, 0)
        self.assertEqual(first.container_id.receipt_state, "full")
        self.assertEqual(second.container_id.receipt_state, "none")
        self.assertEqual(second.container_id.received_percent, 0)

    def test_containers_follow_the_company_rule(self):
        rules = self.env["ir.rule"].search([("model_id.model", "in", ("plan.container", "plan.container.line"))])
        self.assertEqual(len(rules), 2)

    def test_find_orders_by_container(self):
        self.env.company.container_capacity = 10
        po1, po2 = self._example_orders()
        po1.action_plan_containers()
        name = po1.container_ids[0].name
        found = self.env["purchase.order"].search([("container_line_ids.container_id.name", "ilike", name)])
        self.assertIn(po1, found)
        self.assertNotIn(po2, found)

    def test_plan_all_only_reads_lines_with_room_left(self):
        self.env.company.container_capacity = 10
        po1, po2 = self._example_orders()
        po1.action_plan_containers()
        todo = self.env["purchase.order.line"].search([("container_unplanned_qty", ">", 0), ("order_id", "in", (po1 | po2).ids)])
        self.assertEqual(todo, po2.order_line)

    def test_container_shows_terms_of_its_orders(self):
        self.env.company.container_capacity = 100
        po = self._order([(self.prod["A"], 4)])
        po.port_of_loading = "Ningbo"
        po.incoterm_id = self.env.ref("account.incoterm_FOB")
        po.action_plan_containers()
        container = po.container_ids
        self.assertEqual(container.port_of_loading, "Ningbo")
        self.assertEqual(container.incoterm_names, "FOB")
        self.assertEqual(container.line_ids.port_of_loading, "Ningbo")
