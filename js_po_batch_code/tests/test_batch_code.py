from odoo.tests import tagged
from odoo.tests.common import TransactionCase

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
        order.button_confirm()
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
