from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged
from odoo.addons.stock.tests.common import TestStockCommon


@tagged("post_install", "-at_install")
class TestTransient(TestStockCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env["res.partner"].create({"name": "Test Vendor"})
        cls.product = cls.env["product.product"].create({
            "name": "Test Product 1", "is_storable": True, "type": "consu",
            "seller_ids": [(0, 0, {"partner_id": cls.vendor.id, "price": 10.0})],
        })
        cls.warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.env.company.id)], limit=1)
        # On Hand 10
        cls.env["stock.quant"]._update_available_quantity(cls.product, cls.warehouse.lot_stock_id, 10.0)

    # helpers
    def _order(self, qty=10.0, product=None, uom=None):
        product = product or self.product
        order = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "picking_type_id": self.warehouse.in_type_id.id,
            "order_line": [(0, 0, {
                "product_id": product.id, "product_qty": qty, "price_unit": 10.0,
                **({"product_uom_id": uom.id} if uom else {}),
            })],
        })
        order.with_context(skip_ean_sku_check=True, skip_po_authorization=True).button_confirm()
        return order, order.picking_ids

    def _ship(self, picking, qty, **values):
        action = picking.action_mark_shipped()
        wizard = self.env[action["res_model"]].browse(action["res_id"])
        wizard.line_ids.shipped_now = qty
        wizard.write(values)
        wizard.action_confirm()

    def _receive(self, picking, qty=None):
        if qty is not None:
            picking.move_ids.quantity = qty
        picking.with_context(skip_backorder=True, skip_sms=True).button_validate()
        return self.env["stock.picking"].search([("backorder_id", "=", picking.id)])

    def _numbers(self, product=None):
        self.env.invalidate_all()
        product = (product or self.product).with_context(warehouse_id=self.warehouse.id)
        return (product.qty_available, product.awaiting_shipment_qty, product.transient_qty)

    # tests
    def test_four_steps_of_the_example(self):
        _order, picking = self._order(10)
        self.assertEqual(self._numbers(), (10, 10, 0))
        self._ship(picking, 5)
        self.assertEqual(self._numbers(), (10, 5, 5))
        backorder = self._receive(picking, 5)
        self.assertEqual(self._numbers(), (15, 5, 0))
        self.assertEqual(backorder.shipping_state, "not_shipped")
        self._ship(backorder, 5)
        self.assertEqual(self._numbers(), (15, 0, 5))

    def test_awaiting_shipment_is_forecast_minus_on_hand_minus_transient(self):
        _order, picking = self._order(10)
        self._ship(picking, 5)
        self.env.invalidate_all()
        product = self.product.with_context(warehouse_id=self.warehouse.id)
        self.assertEqual(product.awaiting_shipment_qty, product.virtual_available - product.qty_available - product.transient_qty)

    def test_backorder_keeps_only_the_shipped_quantity_still_on_the_road(self):
        _order, picking = self._order(10)
        self._ship(picking, 8)
        backorder = self._receive(picking, 5)  # 5 of the 8 shipped arrive
        self.assertEqual(backorder.move_ids.shipped_qty, 3)
        self.assertEqual(self._numbers(), (15, 2, 3))
        self.assertEqual(backorder.shipping_state, "partial")

    def test_receiving_more_than_shipped_never_makes_transient_negative(self):
        _order, picking = self._order(10)
        self._ship(picking, 2)
        backorder = self._receive(picking, 6)
        self.assertEqual(backorder.move_ids.shipped_qty, 0)
        self.assertEqual(self._numbers(), (16, 4, 0))

    def test_receiving_without_shipped_mark_is_allowed(self):
        _order, picking = self._order(10)
        self._receive(picking, 10)
        self.assertEqual(self._numbers(), (20, 0, 0))

    def test_cancel_removes_transient(self):
        _order, picking = self._order(10)
        self._ship(picking, 5)
        picking.action_cancel()
        self.assertEqual(self._numbers(), (10, 0, 0))

    def test_shipping_status_follows_the_lines(self):
        _order, picking = self._order(10)
        self.assertEqual(picking.shipping_state, "not_shipped")
        self._ship(picking, 4)
        self.assertEqual(picking.shipping_state, "partial")
        self._ship(picking, 6)
        self.assertEqual(picking.shipping_state, "shipped")
        self.assertEqual(picking.move_ids.shipped_qty, 10)

    def test_cannot_ship_more_than_ordered(self):
        _order, picking = self._order(10)
        with self.assertRaises(ValidationError):
            self._ship(picking, 11)

    def test_expected_arrival_and_tracking_are_kept(self):
        _order, picking = self._order(10)
        self._ship(picking, 5, expected_arrival="2027-01-14", tracking_ref="MSKU-1")
        self.assertEqual(str(picking.move_ids.expected_arrival), "2027-01-14")
        self.assertEqual(picking.move_ids.tracking_ref, "MSKU-1")

    def test_undo_clears_and_needs_a_manager(self):
        _order, picking = self._order(10)
        self._ship(picking, 5, tracking_ref="X")
        user = self.env["res.users"].create({
            "name": "Stock user", "login": "stock_user_t", "group_ids": [(6, 0, [self.env.ref("stock.group_stock_user").id])],
        })
        with self.assertRaises(AccessError):
            picking.with_user(user).action_undo_shipped()
        picking.action_undo_shipped()
        self.assertEqual(self._numbers(), (10, 10, 0))
        self.assertEqual(picking.shipping_state, "not_shipped")

    def test_stock_user_can_mark_as_shipped(self):
        _order, picking = self._order(10)
        user = self.env["res.users"].create({
            "name": "Stock user 2", "login": "stock_user_t2", "group_ids": [(6, 0, [self.env.ref("stock.group_stock_user").id])],
        })
        self._ship(picking.with_user(user), 3)
        self.assertEqual(self._numbers(), (10, 7, 3))

    def test_other_warehouse_does_not_see_it(self):
        _order, picking = self._order(10)
        self._ship(picking, 5)
        other = self.env["stock.warehouse"].create({"name": "Second W", "code": "SW2"})
        self.env.invalidate_all()
        product = self.product.with_context(warehouse_id=other.id)
        self.assertEqual((product.awaiting_shipment_qty, product.transient_qty), (0, 0))

    def test_unit_of_measure_is_converted_to_the_product_unit(self):
        dozen = self.env.ref("uom.product_uom_dozen")
        _order, picking = self._order(1, uom=dozen)  # 1 dozen = 12 units
        self.assertEqual(picking.move_ids.product_uom_qty, 12)  # the receipt works in units
        self._ship(picking, 6)  # half a dozen
        self.assertEqual(self._numbers(), (10, 6, 6))

    def test_customer_delivery_does_not_change_the_two_numbers(self):
        _order, picking = self._order(10)
        self._ship(picking, 5)
        delivery = self.env["stock.picking"].create({
            "picking_type_id": self.warehouse.out_type_id.id,
            "location_id": self.warehouse.lot_stock_id.id,
            "location_dest_id": self.env.ref("stock.stock_location_customers").id,
            "move_ids": [(0, 0, {
                "product_id": self.product.id, "product_uom_qty": 4, "product_uom": self.product.uom_id.id,
                "location_id": self.warehouse.lot_stock_id.id,
                "location_dest_id": self.env.ref("stock.stock_location_customers").id,
            })],
        })
        delivery.action_confirm()
        self.assertEqual(self._numbers(), (10, 5, 5))

    def test_template_sums_the_variants_and_po_line_shows_in_transit(self):
        order, picking = self._order(10)
        self._ship(picking, 5)
        self.env.invalidate_all()
        template = self.product.product_tmpl_id.with_context(warehouse_id=self.warehouse.id)
        self.assertEqual((template.awaiting_shipment_qty, template.transient_qty), (5, 5))
        self.assertEqual(order.order_line.transient_qty, 5)

    def test_in_transit_report_lists_only_shipped_open_lines(self):
        _order, picking = self._order(10)
        domain = self.env.ref("js_stock_transient.stock_move_in_transit_action").domain
        moves = self.env["stock.move"].search(eval(domain))
        self.assertNotIn(picking.move_ids, moves)
        self._ship(picking, 5)
        moves = self.env["stock.move"].search(eval(domain))
        self.assertIn(picking.move_ids, moves)

    # receipt quantity follows the shipped quantity
    def test_receipt_quantity_is_zero_until_shipped(self):
        _order, picking = self._order(10)
        self.assertEqual(picking.move_ids.quantity, 0)
        self.assertEqual(picking.move_ids.product_uom_qty, 10)

    def test_receipt_quantity_follows_shipped_quantity(self):
        _order, picking = self._order(10)
        self._ship(picking, 5)
        self.assertEqual(picking.move_ids.quantity, 5)
        self._ship(picking, 2)
        self.assertEqual(picking.move_ids.quantity, 7)

    def test_validate_receives_shipped_and_makes_backorder_without_question(self):
        _order, picking = self._order(10)
        self._ship(picking, 5)
        self.assertEqual(picking._check_backorder(), self.env["stock.picking"])
        backorder = self._receive(picking)
        self.assertEqual(picking.state, "done")
        self.assertEqual(self._numbers(), (15, 5, 0))
        self.assertEqual(backorder.move_ids.product_uom_qty, 5)
        self.assertEqual(backorder.move_ids.quantity, 0)

    def test_backorder_quantity_follows_its_shipped_mark(self):
        _order, picking = self._order(10)
        self._ship(picking, 8)
        backorder = self._receive(picking, 5)
        self.assertEqual(backorder.move_ids.quantity, 3)

    def test_asks_for_backorder_when_less_than_shipped_arrives(self):
        _order, picking = self._order(10)
        self._ship(picking, 5)
        picking.move_ids.quantity = 3
        picking.move_ids.picked = True
        self.assertEqual(picking._check_backorder(), picking)

    def test_undo_shipped_resets_receipt_quantity(self):
        _order, picking = self._order(10)
        self._ship(picking, 5)
        self.env.user.group_ids |= self.env.ref("stock.group_stock_manager")
        picking.action_undo_shipped()
        self.assertEqual(picking.move_ids.quantity, 0)

    def test_full_shipment_receives_the_whole_order(self):
        _order, picking = self._order(10)
        self._ship(picking, 10)
        self.assertEqual(picking.move_ids.quantity, 10)
        self._receive(picking)
        self.assertEqual(self._numbers(), (20, 0, 0))
