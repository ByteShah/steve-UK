import base64
import hashlib
import io
import json

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.pdf import PdfReader

ANCHOR_URL = "https://signature.box/"


def find_signature_boxes(pdf_content):
    """Where the signature, name and date areas of the printed order are.

    The print wraps each area in a link, and the PDF keeps the exact rectangle of every link.
    Returns {"authorized-box": {...}, "supplier-name": {...}, ...} with page, left, bottom, right, top (points from
    the bottom left of the page) and the page width and height."""
    found = {}
    reader = PdfReader(io.BytesIO(pdf_content))
    for number, page in enumerate(reader.pages, start=1):
        box = page.mediabox
        width, height = float(box.width), float(box.height)
        for annotation in page.get("/Annots") or []:
            annotation = annotation.get_object()
            uri = (annotation.get("/A") or {}).get("/URI") if annotation.get("/A") else None
            if not uri or not str(uri).startswith(ANCHOR_URL):
                continue
            left, bottom, right, top = [float(v) for v in annotation["/Rect"]]
            found[str(uri)[len(ANCHOR_URL):]] = {
                "page": number, "left": min(left, right), "bottom": min(bottom, top),
                "right": max(left, right), "top": max(bottom, top), "width": width, "height": height}
    return found


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    authorizer_id = fields.Many2one(
        "res.users", string="Authorized Signer", copy=False, tracking=True,
        domain=lambda self: [("group_ids", "in", self.env.ref("js_po_signature.group_po_authorizer").ids)],
        default=lambda self: self.env.user if self.env.user.has_group("js_po_signature.group_po_authorizer") else False,
        help="The person who gives the authorized signature before the order is confirmed.")
    authorization_state = fields.Selection(
        [("none", "Not Authorized"), ("pending", "Waiting for Authorized Signature"), ("authorized", "Authorized")],
        default="none", copy=False, tracking=True, readonly=True, string="Authorization")
    authorized_by_id = fields.Many2one("res.partner", string="Authorized By", copy=False, readonly=True)
    authorized_on = fields.Datetime(copy=False, readonly=True)
    authorized_signature = fields.Binary(copy=False, attachment=True, readonly=True)
    authorization_hash = fields.Char(copy=False, readonly=True)
    auth_sign_request_id = fields.Many2one("sign.request", string="Authorization Request", copy=False, readonly=True)

    require_authorization = fields.Boolean(related="company_id.po_require_authorization")
    require_supplier_signature = fields.Boolean(related="company_id.po_require_supplier_signature")
    supplier_signer_id = fields.Many2one(
        "res.partner", string="Supplier Signer", compute="_compute_supplier_signer", store=True, readonly=False,
        help="The contact of the vendor who signs the order. The vendor itself unless you pick another contact.")
    supplier_sign_request_id = fields.Many2one("sign.request", string="Supplier Request", copy=False, readonly=True)
    supplier_sign_state = fields.Selection(
        [("none", "Not Sent"), ("sent", "Waiting for Supplier"), ("signed", "Signed by Supplier"),
         ("canceled", "Cancelled")], compute="_compute_supplier_sign_state", string="Supplier Signature")

    @api.depends("partner_id")
    def _compute_supplier_signer(self):
        for order in self:
            order.supplier_signer_id = order.partner_id

    @api.depends("supplier_sign_request_id.state")
    def _compute_supplier_sign_state(self):
        for order in self:
            state = order.supplier_sign_request_id.state
            order.supplier_sign_state = {"sent": "sent", "signed": "signed", "canceled": "canceled",
                                         "expired": "canceled"}.get(state, "none")

    # ---- what the authorized signature covers -------------------------------------------------

    def _signature_hash(self):
        """A fingerprint of what the authorized person signed: vendor, terms and lines. Changing any of it
        makes the signature void."""
        self.ensure_one()
        lines = []
        for line in self.order_line.filtered(lambda l: not l.is_kit_note):
            lines.append([line.product_id.id, line.name or "", line.product_qty, line.product_uom_id.id,
                          line.price_unit, sorted(line.tax_ids.ids), line.display_type or ""])
        payload = {
            "partner": self.partner_id.id, "currency": self.currency_id.id, "terms": self.payment_term_id.id,
            "incoterm": self.incoterm_id.id, "port": self.port_of_loading or "",
            "lines": sorted(lines, key=lambda l: (l[0], l[1], l[2])),
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    def _invalidate_authorization_if_changed(self):
        """Any change to what was signed voids the authorized and the supplier signature."""
        for order in self.filtered(lambda o: o.state in ("draft", "sent") and o.authorization_hash):
            if order._signature_hash() == order.authorization_hash:
                continue
            had_signature = order.authorization_state == "authorized" or order.supplier_sign_state == "signed"
            open_requests = (order.auth_sign_request_id | order.supplier_sign_request_id).filtered(lambda r: r.state == "sent")
            order.sudo().write({
                "authorization_state": "none", "authorized_by_id": False, "authorized_on": False,
                "authorized_signature": False, "authorization_hash": False, "supplier_sign_request_id": False})
            open_requests.sudo().cancel()
            order.message_post(body=_(
                "The order was changed after %s, so the signatures are void. Sign it again.",
                _("it was signed") if had_signature else _("it was sent for signature")))

    def write(self, vals):
        res = super().write(vals)
        if {"partner_id", "payment_term_id", "incoterm_id", "port_of_loading", "currency_id"} & set(vals):
            self._invalidate_authorization_if_changed()
        return res

    # ---- authorized signature -----------------------------------------------------------------

    def _render_po_pdf(self):
        self.ensure_one()
        report = self.env["ir.actions.report"].sudo().with_context(force_report_rendering=True, po_sign_print=True)
        return report._render_qweb_pdf("purchase.action_report_purchase_order", self.ids)[0]

    def _signature_items(self, pdf_content, stage):
        """The signature, name and date fields of the Sign document, put over the areas of the printed order."""
        boxes = find_signature_boxes(pdf_content)
        wanted = {"box": "signature", "name": "name"}
        items = []
        for kind, item_type in wanted.items():
            area = boxes.get("%s-%s" % (stage, kind))
            if not area:
                raise UserError(_("The printed order has no signature block, so it cannot be signed. "
                                  "Check the purchase order print layout."))
            width, height = area["width"], area["height"]
            items.append({
                "type_id": self.env.ref("sign.sign_item_type_%s" % item_type).id,
                "page": area["page"],
                "posX": round(area["left"] / width, 4),
                "posY": round(1 - area["top"] / height, 4),
                "width": round((area["right"] - area["left"]) / width, 4),
                "height": round((area["top"] - area["bottom"]) / height, 4),
                "required": kind == "box",
            })
        return items

    def _create_signature_template(self, stage, pdf_content):
        """A Sign template made of the printed order, with the signature and name fields over the printed boxes."""
        self.ensure_one()
        role = self.env.ref("js_po_signature.sign_role_po_authorized" if stage == "authorized"
                            else "js_po_signature.sign_role_po_supplier")
        Template = self.env["sign.template"].sudo()
        document_name = "%s - %s.pdf" % (self.name, _("Authorization") if stage == "authorized" else _("Supplier"))
        data = Template.create_from_attachment_data(
            [{"name": document_name, "datas": base64.b64encode(pdf_content)}], active=False)
        template = Template.browse(data["id"])
        items = self._signature_items(pdf_content, stage)
        self.env["sign.item"].sudo().create(
            [dict(vals, document_id=template.document_ids[:1].id, responsible_id=role.id) for vals in items])
        return template

    def _create_sign_request(self, stage, partner, pdf_content):
        self.ensure_one()
        role = self.env.ref("js_po_signature.sign_role_po_authorized" if stage == "authorized"
                            else "js_po_signature.sign_role_po_supplier")
        template = self._create_signature_template(stage, pdf_content)
        own_signing = partner == self.env.user.partner_id
        return self.env["sign.request"].sudo().with_context(no_sign_mail=own_signing).create({
            "template_id": template.id,
            "reference": template.name,
            "subject": _("Signature requested: purchase order %s", self.name),
            "reference_doc": "purchase.order,%d" % self.id,
            "request_item_ids": [Command.create({"partner_id": partner.id, "role_id": role.id, "mail_sent_order": 1})],
        })

    def action_request_authorization(self):
        self.ensure_one()
        if self.state not in ("draft", "sent"):
            raise UserError(_("Only a quotation can be sent for the authorized signature."))
        if not self.order_line.filtered(lambda l: not l.display_type):
            raise UserError(_("Add at least one product before asking for a signature."))
        if not self.env.context.get("skip_ean_sku_check"):
            self._check_sku_and_ean(_("The order cannot be sent for the authorized signature"))
        if not self.authorizer_id:
            raise UserError(_("Choose the authorized signer first."))
        if not self.authorizer_id.partner_id.email:
            raise UserError(_("%s has no email address, so Sign cannot reach them.", self.authorizer_id.name))
        self.auth_sign_request_id.filtered(lambda r: r.state == "sent").sudo().cancel()
        pdf_content = self._render_po_pdf()
        request = self._create_sign_request("authorized", self.authorizer_id.partner_id, pdf_content)
        self.write({"auth_sign_request_id": request.id, "authorization_state": "pending",
                    "authorization_hash": self._signature_hash()})
        self.message_post(body=_("Authorized signature requested from %s.", self.authorizer_id.name))
        if self.authorizer_id == self.env.user:
            return request.go_to_signable_document()
        return {"type": "ir.actions.client", "tag": "display_notification", "params": {
            "title": _("Sent for signature"), "type": "success", "sticky": False,
            "message": _("%s received an email from Sign.", self.authorizer_id.name),
            "next": {"type": "ir.actions.client", "tag": "soft_reload"}}}

    def action_open_authorization_request(self):
        self.ensure_one()
        request = self.auth_sign_request_id
        if request.state == "sent" and request.request_item_ids.partner_id == self.env.user.partner_id:
            return request.go_to_signable_document()
        return request.go_to_document()

    def _on_authorization_signed(self):
        for order in self:
            if order.authorization_state != "pending":
                continue
            item = order.auth_sign_request_id.request_item_ids[:1]
            if order._signature_hash() != order.authorization_hash:
                order.write({"authorization_state": "none"})
                order.message_post(body=_("The order changed while it waited for the signature. "
                                          "Ask for the authorized signature again."))
                continue
            order.write({
                "authorization_state": "authorized", "authorized_by_id": item.partner_id.id,
                "authorized_on": fields.Datetime.now(), "authorized_signature": item.signature,
            })
            order.message_post(body=_("Authorized and signed by %s. The order can be confirmed now.",
                                      item.partner_id.name))

    def _on_authorization_cancelled(self):
        for order in self:
            order.write({"authorization_state": "none", "authorization_hash": False})
            order.message_post(body=_("The authorization request was cancelled."))

    # ---- confirm only after the authorized signature -------------------------------------------

    def button_confirm(self):
        if not self.env.context.get("skip_po_authorization"):
            for order in self.filtered(lambda o: o.state in ("draft", "sent")):
                company = order.company_id
                changed = bool(order.authorization_hash) and order._signature_hash() != order.authorization_hash
                if company.po_require_authorization and (order.authorization_state != "authorized" or changed):
                    raise UserError(_(
                        "The authorized signature is missing for %s.\n"
                        "Use \"Get Authorized Signature\" first. The order can be confirmed after it is signed.", order.name))
                if company.po_require_supplier_signature and (order.supplier_sign_state != "signed" or changed):
                    raise UserError(_(
                        "The supplier has not signed %s yet.\n"
                        "Use \"Send for Supplier Signature\". The order can be confirmed after the supplier has signed.",
                        order.name))
        return super().button_confirm()

    # ---- supplier signature ---------------------------------------------------------------------

    def action_send_supplier_signature(self):
        """Open the standard Sign send window for the supplier, with the printed order, the vendor and the
        message filled in. The request is made when the user clicks Send there."""
        self.ensure_one()
        if self.state not in ("draft", "sent", "purchase", "done"):
            raise UserError(_("A cancelled order cannot be sent for signature."))
        if self.company_id.po_require_authorization and self.authorization_state != "authorized":
            raise UserError(_("Get the authorized signature first. The supplier signs after the authorized person."))
        if not self.env.context.get("skip_ean_sku_check"):
            self._check_sku_and_ean(_("The order cannot be sent for the supplier signature"))
        signer = self.supplier_signer_id
        if not signer or not signer.email:
            raise UserError(_("The supplier signer needs an email address."))
        self.supplier_sign_request_id.filtered(lambda r: r.state == "sent").sudo().cancel()
        if not self.authorization_hash:
            self.authorization_hash = self._signature_hash()
        template = self._create_signature_template("supplier", self._render_po_pdf())
        return template.with_context(
            default_reference_doc="purchase.order,%d" % self.id, default_signer_id=signer.id).open_sign_send_dialog()

    def action_open_supplier_request(self):
        self.ensure_one()
        return self.supplier_sign_request_id.go_to_document()

    def _on_supplier_signed(self):
        for order in self:
            order.message_post(body=_("The supplier %s signed the purchase order.", order.supplier_signer_id.name))

    # ---- cancel and reset --------------------------------------------------------------------

    def _cancel_signature_requests(self):
        requests = (self.auth_sign_request_id | self.supplier_sign_request_id).filtered(lambda r: r.state == "sent")
        requests.sudo().cancel()

    def button_cancel(self):
        res = super().button_cancel()
        self._cancel_signature_requests()
        return res

    def button_draft(self):
        res = super().button_draft()
        self.write({"authorization_state": "none", "authorized_by_id": False, "authorized_on": False,
                    "authorized_signature": False, "authorization_hash": False})
        return res
