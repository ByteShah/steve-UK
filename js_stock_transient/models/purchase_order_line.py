from odoo import api, fields, models


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    transient_qty = fields.Float(
        "In Transit", compute="_compute_transient_qty", digits="Product Unit",
        help="Shipped by the vendor and not received yet.")

    @api.depends("move_ids.shipped_qty", "move_ids.state", "move_ids.product_uom", "product_uom_id")
    def _compute_transient_qty(self):
        for line in self:
            moves = line.move_ids.filtered(lambda m: m.state not in ("draft", "done", "cancel"))
            line.transient_qty = sum(
                m.product_uom._compute_quantity(m.shipped_qty, line.product_uom_id or m.product_uom) for m in moves)
