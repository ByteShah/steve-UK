from odoo import api, models


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.order_id._invalidate_authorization_if_changed()
        return lines

    def write(self, vals):
        res = super().write(vals)
        if {"product_id", "name", "product_qty", "product_uom_id", "price_unit", "tax_ids", "display_type"} & set(vals):
            self.order_id._invalidate_authorization_if_changed()
        return res

    def unlink(self):
        orders = self.order_id
        res = super().unlink()
        orders.exists()._invalidate_authorization_if_changed()
        return res
