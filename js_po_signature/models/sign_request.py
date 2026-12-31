from odoo import _, api, models


class SignRequest(models.Model):
    _inherit = "sign.request"

    def _po_of(self, field):
        """The purchase orders that wait for these requests in the given field (authorization or supplier)."""
        return self.env["purchase.order"].sudo().search([(field, "in", self.ids)])

    @api.model_create_multi
    def create(self, vals_list):
        requests = super().create(vals_list)
        supplier_role = self.env.ref("js_po_signature.sign_role_po_supplier")
        for request in requests:
            order = request.reference_doc
            if order and order._name == "purchase.order" and supplier_role in request.request_item_ids.role_id:
                order.sudo().supplier_sign_request_id = request
                order.sudo().message_post(body=_("Sent to the supplier for signature."))
        return requests

    def _sign(self):
        res = super()._sign()
        self._po_of("auth_sign_request_id")._on_authorization_signed()
        self._po_of("supplier_sign_request_id")._on_supplier_signed()
        return res

    def cancel(self):
        res = super().cancel()
        self._po_of("auth_sign_request_id").filtered(lambda o: o.authorization_state == "pending")._on_authorization_cancelled()
        return res
