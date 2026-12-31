import base64
import io

from reportlab.pdfgen import canvas

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from ..models.purchase_order import ANCHOR_URL, find_signature_boxes


def make_pdf():
    """A one page A4 document with the signature areas as links, like the printed order."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(595.28, 841.89))
    for stage, left in (("authorized", 40), ("supplier", 320)):
        pdf.linkURL(ANCHOR_URL + stage + "-box", (left, 160, left + 230, 215))
        pdf.linkURL(ANCHOR_URL + stage + "-name", (left + 34, 130, left + 224, 142))
    pdf.drawString(40, 300, "order")
    pdf.save()
    return buffer.getvalue()


@tagged("post_install", "-at_install")
class TestOrderSignatures(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        group = env.ref("js_po_signature.group_po_authorizer")
        cls.authorizer = env["res.users"].create({
            "name": "Anna Authorized", "login": "anna_auth", "email": "anna@example.com",
            "group_ids": [(6, 0, [env.ref("base.group_user").id, env.ref("purchase.group_purchase_user").id, group.id])]})
        cls.vendor = env["res.partner"].create({"name": "Sign Vendor", "email": "vendor@example.com"})
        cls.product = env["product.product"].create({
            "name": "Sign Product", "default_code": "SP-1", "ean_code": "5012345678900", "is_storable": True})
        cls.order = env["purchase.order"].create({
            "partner_id": cls.vendor.id, "authorizer_id": cls.authorizer.id,
            "order_line": [(0, 0, {"product_id": cls.product.id, "product_qty": 5, "price_unit": 10})]})
        cls.pdf = make_pdf()
        cls.patch_pdf(cls)

    def patch_pdf(self):
        pdf = self.pdf
        self.env.registry["purchase.order"]._render_po_pdf = lambda order: pdf

    def _sign(self, request):
        """What Sign does when the signer is done."""
        item = request.request_item_ids
        item.sudo().write({"state": "completed", "signature": base64.b64encode(b"x" * 20)})
        request.sudo()._sign()

    def test_signature_areas_are_found(self):
        boxes = find_signature_boxes(self.pdf)
        self.assertEqual(set(boxes), {"%s-%s" % (s, k) for s in ("authorized", "supplier") for k in ("box", "name")})
        area = boxes["supplier-box"]
        self.assertEqual(area["page"], 1)
        self.assertAlmostEqual(area["left"], 320, delta=1)
        self.assertAlmostEqual(area["top"], 215, delta=1)

    def test_confirm_needs_the_authorized_signature(self):
        with self.assertRaises(UserError):
            self.order.button_confirm()
        self.order.with_context(skip_po_authorization=True, skip_ean_sku_check=True).button_confirm()
        self.assertEqual(self.order.state, "purchase")

    def _send_to_supplier(self, order):
        """What the buyer does in Sign's send window: the window is filled in and Send is clicked."""
        action = order.action_send_supplier_signature()
        self.assertEqual(action["res_model"], "sign.send.request")
        wizard = self.env["sign.send.request"].with_context(**action["context"]).create({})
        self.assertEqual(wizard.signer_ids.partner_id, order.supplier_signer_id)
        wizard.send_request()
        return order.supplier_sign_request_id

    def test_request_sign_supplier_sign_then_confirm(self):
        order = self.order
        order.action_request_authorization()
        request = order.auth_sign_request_id
        self.assertEqual(order.authorization_state, "pending")
        self.assertEqual(request.request_item_ids.partner_id, self.authorizer.partner_id)
        self.assertEqual(request.reference_doc, order)
        # a signature and a name field, both for the authorized role
        items = request.template_id.sign_item_ids
        self.assertEqual(sorted(items.mapped("type_id.item_type")), ["signature", "text"])
        self.assertEqual(items.responsible_id, self.env.ref("js_po_signature.sign_role_po_authorized"))
        signature = items.filtered(lambda i: i.type_id.item_type == "signature")
        self.assertAlmostEqual(signature.posX, 40 / 595.28, delta=0.002)
        self.assertAlmostEqual(signature.posY, 1 - 215 / 841.89, delta=0.002)
        with self.assertRaises(UserError):
            order.button_confirm()
        # the supplier cannot be asked before the authorized person has signed
        with self.assertRaises(UserError):
            order.action_send_supplier_signature()
        self._sign(request)
        self.assertEqual(order.authorization_state, "authorized")
        self.assertEqual(order.authorized_by_id, self.authorizer.partner_id)
        self.assertTrue(order.authorized_signature)
        # authorized, but the supplier has not signed: Confirm still waits
        with self.assertRaises(UserError):
            order.button_confirm()
        self.assertEqual(order.supplier_sign_state, "none")
        supplier_request = self._send_to_supplier(order)
        self.assertEqual(supplier_request.request_item_ids.partner_id, self.vendor)
        self.assertEqual(supplier_request.template_id.sign_item_ids.responsible_id,
                         self.env.ref("js_po_signature.sign_role_po_supplier"))
        self.assertEqual(order.supplier_sign_state, "sent")
        with self.assertRaises(UserError):
            order.button_confirm()
        self._sign(supplier_request)
        self.assertEqual(order.supplier_sign_state, "signed")
        order.with_context(skip_ean_sku_check=True).button_confirm()
        self.assertEqual(order.state, "purchase")

    def test_changing_the_order_voids_the_supplier_signature_too(self):
        order = self.order
        order.action_request_authorization()
        self._sign(order.auth_sign_request_id)
        supplier_request = self._send_to_supplier(order)
        order.order_line.price_unit = 12
        self.assertEqual(order.authorization_state, "none")
        self.assertFalse(order.supplier_sign_request_id)
        self.assertEqual(supplier_request.state, "canceled")

    def test_supplier_signer_can_be_another_contact(self):
        contact = self.env["res.partner"].create({"name": "Sales Desk", "email": "desk@example.com", "parent_id": self.vendor.id})
        order = self.order
        order.supplier_signer_id = contact
        order.action_request_authorization()
        self._sign(order.auth_sign_request_id)
        self.assertEqual(self._send_to_supplier(order).request_item_ids.partner_id, contact)

    def test_changing_the_order_voids_the_signature(self):
        order = self.order
        order.action_request_authorization()
        self._sign(order.auth_sign_request_id)
        self.assertEqual(order.authorization_state, "authorized")
        order.order_line.price_unit = 11
        self.assertEqual(order.authorization_state, "none")
        self.assertFalse(order.authorized_signature)
        with self.assertRaises(UserError):
            order.button_confirm()

    def test_changing_the_order_cancels_the_pending_request(self):
        order = self.order
        order.action_request_authorization()
        request = order.auth_sign_request_id
        order.order_line.product_qty = 6
        self.assertEqual(order.authorization_state, "none")
        self.assertEqual(request.state, "canceled")

    def test_supplier_request_needs_the_authorized_signature(self):
        with self.assertRaises(UserError):
            self.order.action_send_supplier_signature()

    def test_cancel_closes_the_open_requests(self):
        order = self.order
        order.action_request_authorization()
        request = order.auth_sign_request_id
        order.button_cancel()
        self.assertEqual(request.state, "canceled")

    def test_setting_off_allows_confirm(self):
        self.order.company_id.po_require_authorization = False
        self.order.company_id.po_require_supplier_signature = False
        self.order.with_context(skip_ean_sku_check=True).button_confirm()
        self.assertEqual(self.order.state, "purchase")

    def test_missing_ean_stops_the_signature_request(self):
        product = self.order.order_line.product_id
        product.ean_code = False
        with self.assertRaisesRegex(UserError, "SKU and an EAN"):
            self.order.action_request_authorization()
        product.ean_code = "5012345678900"
        self.order.action_request_authorization()
        self._sign(self.order.auth_sign_request_id)
        product.ean_code = False
        with self.assertRaisesRegex(UserError, "SKU and an EAN"):
            self.order.action_send_supplier_signature()

    def test_authorizer_needs_an_email(self):
        self.authorizer.partner_id.email = False
        with self.assertRaises(UserError):
            self.order.action_request_authorization()
