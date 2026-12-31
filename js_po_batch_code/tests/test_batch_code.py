from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import Form, TransactionCase

from ..models.res_partner import short_name_from


@tagged("post_install", "-at_install", "js_po_batch_code")
class TestBatchCode(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env["res.partner"].create({"name": "ZS Ltd"})
        cls.product = cls.env["product.product"].create({"name": "Cot bed", "is_storable": True})

    def _order(self, partner=None, date="2027-01-25 10:00:00"):
        order = self.env["purchase.order"].create({
            "partner_id": (partner or self.vendor).id,
            "date_order": "2026-12-01 10:00:00",
            "order_line": [(0, 0, {"product_id": self.product.id, "product_qty": 1, "price_unit": 5,
                                   "date_planned": date})],
        })
        return order

    def test_short_name_rules(self):
        self.assertEqual(short_name_from("Maitrik Dave"), "MD")
        self.assertEqual(short_name_from("Maitrik"), "MA")
        self.assertEqual(short_name_from("ZS Ltd"), "ZS")
        self.assertEqual(short_name_from("maitrik kumar dave"), "MK")
        self.assertEqual(short_name_from("Ltd"), False)
        self.assertEqual(short_name_from(""), False)

    def test_partner_short_name_is_filled_and_editable(self):
        self.assertEqual(self.vendor.short_name, "ZS")
        self.vendor.short_name = "ZX"
        self.assertEqual(self.vendor.short_name, "ZX")

    def test_code_format(self):
        order = self._order()
        digits = "".join(c for c in order.name if c.isdigit())
        # 25 Jan 2027 is ISO week 04 of 2027
        self.assertEqual(order.batch_code, "%s/ZS/04/27" % digits)

    def test_week_one_belongs_to_next_iso_year(self):
        # 31 Dec 2024 is ISO week 01 of 2025
        order = self._order(date="2024-12-31 10:00:00")
        self.assertTrue(order.batch_code.endswith("/01/25"), order.batch_code)

    def test_week_53(self):
        # 1 Jan 2021 is ISO week 53 of 2020
        order = self._order(date="2021-01-01 10:00:00")
        self.assertTrue(order.batch_code.endswith("/53/20"), order.batch_code)

    def test_follows_changes_until_confirmed(self):
        order = self._order()
        order.partner_id = self.env["res.partner"].create({"name": "Maitrik Dave"})
        self.assertIn("/MD/", order.batch_code)
        order.order_line.date_planned = "2027-03-01 10:00:00"
        self.assertTrue(order.batch_code.endswith("/09/27"), order.batch_code)

    def test_fixed_after_confirmation(self):
        order = self._order()
        code = order.batch_code
        order.with_context(skip_ean_sku_check=True, skip_po_authorization=True).button_confirm()
        order.order_line.date_planned = "2027-06-01 10:00:00"
        order.partner_id.short_name = "QQ"
        self.env.flush_all()
        self.assertEqual(order.batch_code, code)

    def test_child_contact_uses_company_short_name(self):
        child = self.env["res.partner"].create({"name": "Buyer", "parent_id": self.vendor.id, "type": "contact"})
        child.short_name = False
        order = self._order(partner=child)
        self.assertIn("/ZS/", order.batch_code)

    def test_copy_gets_new_code(self):
        order = self._order()
        self.assertNotEqual(order.copy().batch_code, order.batch_code)

    def test_reports_show_code_and_barcode(self):
        order = self._order()
        for report in ("purchase.report_purchaseorder", "purchase.report_purchase_quotation"):
            html = self.env["ir.actions.report"]._render_qweb_html(report, order.ids)[0].decode()
            self.assertIn(order.batch_code, html, report)
            self.assertIn("barcode_type=Code128", html, report)


@tagged("post_install", "-at_install", "js_po_batch_code")
class TestLineCbm(TransactionCase):

    def test_total_cbm_is_unit_cbm_times_quantity_and_ean_is_shown(self):
        product = self.env["product.product"].create({"name": "CBM test", "volume": 0.25, "ean_code": "3014260115531"})
        partner = self.env["res.partner"].create({"name": "CBM Vendor"})
        po = self.env["purchase.order"].create({
            "partner_id": partner.id,
            "order_line": [(0, 0, {"product_id": product.id, "product_qty": 40, "price_unit": 5})],
        })
        line = po.order_line
        self.assertEqual(line.unit_cbm, 0.25)
        self.assertEqual(line.total_cbm, 10.0)
        self.assertEqual(line.ean_code, "3014260115531")
        line.product_qty = 8
        self.assertEqual(line.total_cbm, 2.0)

    def test_order_cbm_and_printed_po_columns(self):
        product = self.env["product.product"].create({"name": "CBM print", "volume": 0.5, "ean_code": "8076809513456"})
        partner = self.env["res.partner"].create({"name": "CBM Vendor 2"})
        po = self.env["purchase.order"].create({
            "partner_id": partner.id,
            "order_line": [(0, 0, {"product_id": product.id, "product_qty": 6, "price_unit": 5}),
                           (0, 0, {"product_id": product.id, "product_qty": 4, "price_unit": 5})],
        })
        self.assertEqual(po.total_cbm, 5.0)
        order_html = self.env["ir.actions.report"]._render_qweb_html("purchase.action_report_purchase_order", po.ids)[0].decode()
        for text in ("EAN Code", "barcode_type=Code128", "Total Price", "Unit CBM", "Total CBM", "8076809513456", "barcode_type=EAN13"):
            self.assertIn(text, order_html)
        self.assertIn("order cbm", order_html.lower())

    def test_kit_components_are_listed_read_only_and_printed(self):
        env = self.env
        kit = env["product.product"].create({"name": "Kit Bed", "volume": 0})
        c1 = env["product.product"].create({"name": "Carton One", "volume": 0.16, "ean_code": "4605664000050", "default_code": "CARTON1"})
        c2 = env["product.product"].create({"name": "Carton Two", "volume": 0.09, "default_code": "CARTON2"})
        env["mrp.bom"].create({"product_tmpl_id": kit.product_tmpl_id.id, "type": "phantom", "product_qty": 1,
                               "bom_line_ids": [(0, 0, {"product_id": c1.id, "product_qty": 1}),
                                                (0, 0, {"product_id": c2.id, "product_qty": 2})]})
        partner = env["res.partner"].create({"name": "Kit Vendor"})
        po = env["purchase.order"].create({
            "partner_id": partner.id,
            "order_line": [(0, 0, {"product_id": kit.id, "product_qty": 10, "price_unit": 100})]})
        line = po.order_line.filtered(lambda l: not l.display_type)
        self.assertEqual(len(line.kit_line_ids), 2)
        by_product = {k.product_id: k for k in line.kit_line_ids}
        self.assertEqual(by_product[c1].qty, 10)
        self.assertEqual(by_product[c2].qty, 20)
        self.assertAlmostEqual(by_product[c1].total_cbm, 1.6)
        self.assertAlmostEqual(by_product[c2].total_cbm, 1.8)
        line.product_qty = 3
        self.assertEqual({k.product_id: k.qty for k in line.kit_line_ids}, {c1: 3, c2: 6})
        html = env["ir.actions.report"]._render_qweb_html("purchase.action_report_purchase_order", po.ids)[0].decode()
        for text in ("Carton One", "CARTON2", "4605664000050"):
            self.assertIn(text, html)

    def test_plain_product_has_no_kit_parts(self):
        product = self.env["product.product"].create({"name": "Plain"})
        partner = self.env["res.partner"].create({"name": "Plain Vendor"})
        po = self.env["purchase.order"].create({"partner_id": partner.id, "order_line": [(0, 0, {"product_id": product.id, "product_qty": 1, "price_unit": 1})]})
        self.assertFalse(po.order_line.kit_line_ids)

    def test_terms_and_port_of_loading_reach_the_receipt(self):
        product = self.env["product.product"].create({"name": "Terms test", "is_storable": True})
        partner = self.env["res.partner"].create({"name": "Terms Vendor"})
        term = self.env["account.payment.term"].create({"name": "30% deposit, balance 10 days after B/L"})
        incoterm = self.env.ref("account.incoterm_FOB")
        po = self.env["purchase.order"].create({
            "partner_id": partner.id, "payment_term_id": term.id, "incoterm_id": incoterm.id,
            "port_of_loading": "Ningbo",
            "order_line": [(0, 0, {"product_id": product.id, "product_qty": 5, "price_unit": 3})]})
        po.with_context(skip_ean_sku_check=True, skip_po_authorization=True).button_confirm()
        picking = po.picking_ids
        self.assertEqual(picking.po_payment_term_id, term)
        self.assertEqual(picking.po_incoterm_id, incoterm)
        self.assertEqual(picking.po_port_of_loading, "Ningbo")

    def test_template_terms_exist(self):
        self.assertEqual(self.env.ref("js_po_batch_code.incoterm_ddu").code, "DDU")
        for code in ("EXW", "FOB", "DDP"):
            self.assertTrue(self.env["account.incoterms"].search([("code", "=", code)]))
        term = self.env.ref("js_po_batch_code.payment_term_deposit_bl10")
        self.assertEqual(len(term.line_ids), 2)
        self.assertEqual(sorted(term.line_ids.mapped("value_amount")), [30.0, 70.0])
        self.assertEqual(self.env.ref("js_po_batch_code.payment_term_bl60").line_ids.nb_days, 60)

    def test_order_cannot_be_confirmed_without_sku_and_ean(self):
        partner = self.env["res.partner"].create({"name": "Check Vendor"})
        product = self.env["product.product"].create({"name": "No codes", "default_code": False})
        po = self.env["purchase.order"].create({
            "partner_id": partner.id, "order_line": [(0, 0, {"product_id": product.id, "product_qty": 1, "price_unit": 1})]})
        with self.assertRaises(UserError) as error:
            po.with_context(skip_po_authorization=True).button_confirm()
        self.assertIn("No codes", error.exception.args[0])
        self.assertIn("SKU, EAN", error.exception.args[0])
        product.default_code = "SKU-1"
        with self.assertRaises(UserError) as error:
            po.with_context(skip_po_authorization=True).button_confirm()
        self.assertNotIn("SKU,", error.exception.args[0])
        product.ean_code = "3014260115531"
        po.with_context(skip_po_authorization=True).button_confirm()
        self.assertEqual(po.state, "purchase")
        # a service has neither and is not checked
        service = self.env["product.product"].create({"name": "Freight", "type": "service"})
        po2 = self.env["purchase.order"].create({
            "partner_id": partner.id, "order_line": [(0, 0, {"product_id": service.id, "product_qty": 1, "price_unit": 1})]})
        po2.with_context(skip_po_authorization=True).button_confirm()
        self.assertEqual(po2.state, "purchase")


    def test_kit_components_appear_as_note_lines_under_the_kit(self):
        env = self.env
        kit = env["product.product"].create({"name": "Note Kit", "default_code": "NK-1"})
        part = env["product.product"].create({"name": "Note Part", "default_code": "NP-1", "ean_code": "8076809513456", "volume": 0.5})
        env["mrp.bom"].create({"product_tmpl_id": kit.product_tmpl_id.id, "type": "phantom", "product_qty": 1,
                               "bom_line_ids": [(0, 0, {"product_id": part.id, "product_qty": 2})]})
        partner = env["res.partner"].create({"name": "Note Vendor"})
        po = env["purchase.order"].create({"partner_id": partner.id, "order_line": [
            (0, 0, {"product_id": kit.id, "product_qty": 3, "price_unit": 10, "sequence": 10})]})
        notes = po.order_line.filtered("kit_parent_id")
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes.display_type, "line_note")
        for text in ("NP-1", "Note Part", "8076809513456", "Qty 6", "Unit CBM 0.50", "Total CBM 3.00"):
            self.assertIn(text, notes.name)
        self.assertEqual(notes.total_cbm, 0)  # the notes add nothing to the order CBM or the price
        self.assertEqual(po.amount_untaxed, 30)
        po.order_line.filtered(lambda l: not l.display_type).product_qty = 5
        notes = po.order_line.filtered("kit_parent_id")
        self.assertEqual(len(notes), 1)
        self.assertIn("Qty 10", notes.name)
        html = env["ir.actions.report"]._render_qweb_html("purchase.action_report_purchase_order", po.ids)[0].decode()
        self.assertEqual(html.count("Note Part"), 1)  # printed once, from the kit table, not twice
        # the notes stay right under their kit line, whatever the other lines are
        other = env["product.product"].create({"name": "Other Product"})
        po.write({"order_line": [(0, 0, {"product_id": other.id, "product_qty": 1, "price_unit": 1, "sequence": 500})]})
        kit_line = po.order_line.filtered(lambda l: l.product_id == kit)
        po.order_line._sync_kit_lines()
        ordered = po.order_line.sorted(lambda l: (l.sequence, l.id))
        self.assertEqual(ordered[1].kit_parent_id, kit_line)
        self.assertEqual(ordered[2].product_id, other)
        po.order_line.filtered(lambda l: not l.display_type).unlink()
        self.assertFalse(po.order_line)

    def test_kit_notes_are_not_copied_to_the_vendor_bill(self):
        env = self.env
        kit = env["product.product"].create({"name": "Bill Kit", "default_code": "BK-1", "is_storable": True})
        part = env["product.product"].create({"name": "Bill Part", "default_code": "BP-1", "volume": 0.1})
        env["mrp.bom"].create({"product_tmpl_id": kit.product_tmpl_id.id, "type": "phantom", "product_qty": 1,
                               "bom_line_ids": [(0, 0, {"product_id": part.id, "product_qty": 1})]})
        partner = env["res.partner"].create({"name": "Bill Vendor"})
        po = env["purchase.order"].create({"partner_id": partner.id, "order_line": [(0, 0, {"product_id": kit.id, "product_qty": 4, "price_unit": 5})]})
        po.with_context(skip_ean_sku_check=True, skip_po_authorization=True).button_confirm()
        for move in po.picking_ids.move_ids:
            move.quantity = move.product_uom_qty
        po.picking_ids.with_context(skip_backorder=True, skip_sms=True).button_validate()
        po.action_create_invoice()
        self.assertEqual(po.invoice_ids.invoice_line_ids.mapped("display_type"), ["product"])

    def test_kit_components_show_before_saving_and_go_with_the_kit(self):
        env = self.env
        kit = env["product.product"].create({"name": "Form Kit", "default_code": "FK-1"})
        part = env["product.product"].create({"name": "Form Part", "default_code": "FP-1", "volume": 0.2})
        env["mrp.bom"].create({"product_tmpl_id": kit.product_tmpl_id.id, "type": "phantom", "product_qty": 1,
                               "bom_line_ids": [(0, 0, {"product_id": part.id, "product_qty": 1})]})
        plain = env["product.product"].create({"name": "Form Plain"})
        partner = env["res.partner"].create({"name": "Form Vendor"})
        with Form(env["purchase.order"]) as form:
            form.partner_id = partner
            with form.order_line.new() as line:
                line.product_id = kit
                line.product_qty = 2
            with form.order_line.new() as line:
                line.product_id = plain
            # still not saved, the component is already on the screen right under the kit
            self.assertEqual(len(form.order_line), 3)
        po = form.record
        self.assertEqual(len(po.order_line), 3)
        ordered = po.order_line.sorted(lambda l: (l.sequence, l.id))
        self.assertEqual(ordered[0].product_id, kit)
        self.assertTrue(ordered[1].is_kit_note)
        self.assertIn("Form Part", ordered[1].name)
        self.assertEqual(ordered[2].product_id, plain)
        with Form(po) as form:
            form.order_line.remove(0)
        self.assertEqual(po.order_line.mapped("product_id"), plain)
        self.assertFalse(po.order_line.filtered("is_kit_note"))

    def test_duplicate_does_not_double_the_kit_components(self):
        env = self.env
        kit = env["product.product"].create({"name": "Dup Kit", "default_code": "DK-1"})
        part = env["product.product"].create({"name": "Dup Part", "default_code": "DP-1", "volume": 0.2})
        env["mrp.bom"].create({"product_tmpl_id": kit.product_tmpl_id.id, "type": "phantom", "product_qty": 1,
                               "bom_line_ids": [(0, 0, {"product_id": part.id, "product_qty": 1})]})
        po = env["purchase.order"].create({
            "partner_id": env["res.partner"].create({"name": "Dup Vendor"}).id,
            "order_line": [(0, 0, {"product_id": kit.id, "product_qty": 2})]})
        self.assertEqual(len(po.order_line), 2)
        copy = po.copy()
        self.assertEqual(len(copy.order_line), 2)
        self.assertEqual(len(copy.order_line.filtered("is_kit_note")), 1)
        self.assertEqual(len(copy.order_line.filtered("kit_line_ids").kit_line_ids), 1)
