from odoo import fields, models


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    territory_id = fields.Many2one(
        "product.territory", string="Territory", index="btree_not_null", tracking=True, ondelete="restrict",
        default=lambda self: self.env["product.territory"].search([("is_default", "=", True)], limit=1))

    def _prepare_invoice(self):
        values = super()._prepare_invoice()
        values["territory_id"] = self.territory_id.id
        return values
