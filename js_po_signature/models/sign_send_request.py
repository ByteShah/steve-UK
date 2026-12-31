from odoo import models


class SignSendRequest(models.TransientModel):
    _inherit = "sign.send.request"

    def _get_default_signer(self):
        """For a purchase order, the supplier signer chosen on the order."""
        ref = self.reference_doc or self.env.context.get("default_reference_doc")
        if isinstance(ref, str) and ref.startswith("purchase.order,"):
            order = self.env["purchase.order"].browse(int(ref.split(",")[1]))
            if order.supplier_signer_id:
                return order.supplier_signer_id.id
        elif ref and getattr(ref, "_name", "") == "purchase.order" and ref.supplier_signer_id:
            return ref.supplier_signer_id.id
        return super()._get_default_signer()
