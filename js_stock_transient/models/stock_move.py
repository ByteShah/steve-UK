from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare


class StockMove(models.Model):
    _inherit = "stock.move"

    shipped_qty = fields.Float(
        "Shipped", digits="Product Unit", copy=False,
        help="Quantity the vendor has shipped and that has not been received yet, in the unit of the line.")
    shipped_product_qty = fields.Float(
        "Shipped (product unit)", compute="_compute_shipped_product_qty", store=True, digits="Product Unit")
    expected_arrival = fields.Date("Expected Arrival", copy=False)
    tracking_ref = fields.Char("Tracking Reference", copy=False)
    vendor_id = fields.Many2one("res.partner", string="Vendor", related="picking_id.partner_id", store=True)
    purchase_order_id = fields.Many2one("purchase.order", string="Purchase Order", related="purchase_line_id.order_id")

    @api.depends("shipped_qty", "product_uom", "product_id")
    def _compute_shipped_product_qty(self):
        for move in self:
            if move.product_id and move.product_uom:
                move.shipped_product_qty = move.product_uom._compute_quantity(
                    move.shipped_qty, move.product_id.uom_id, rounding_method="HALF-UP")
            else:
                move.shipped_product_qty = move.shipped_qty

    @api.constrains("shipped_qty")
    def _check_shipped_qty(self):
        for move in self:
            if move.shipped_qty < 0:
                raise ValidationError(_("The shipped quantity of %s cannot be negative.", move.product_id.display_name))
            if move.shipped_qty and float_compare(
                    move.shipped_qty, move.product_uom_qty, precision_rounding=move.product_uom.rounding) > 0:
                raise ValidationError(_(
                    "%(product)s: the shipped quantity (%(shipped)s) cannot be more than the ordered quantity (%(demand)s).",
                    product=move.product_id.display_name, shipped=move.shipped_qty, demand=move.product_uom_qty))

    def _is_purchase_receipt_move(self):
        self.ensure_one()
        return bool(self.purchase_line_id) and self.picking_type_id.code == "incoming"

    def _prepare_move_split_vals(self, qty):
        # a partly received receipt: the backorder keeps only the shipped quantity that is still on the road
        vals = super()._prepare_move_split_vals(qty)
        if self.shipped_qty:
            uom = self.env["uom.uom"].browse(self.env.context["force_split_uom_id"]) if self.env.context.get("force_split_uom_id") else self.product_uom
            shipped = self.product_uom._compute_quantity(self.shipped_qty, uom, round=False)
            demand = self.product_uom._compute_quantity(self.product_uom_qty, uom, round=False)
            vals["shipped_qty"] = max(0.0, min(shipped - (demand - qty), qty))
        return vals

    def _split(self, qty, restrict_partner_id=False):
        new_moves_vals = super()._split(qty, restrict_partner_id=restrict_partner_id)
        if self.shipped_qty > self.product_uom_qty:
            self.shipped_qty = self.product_uom_qty
        return new_moves_vals

    def _sync_receipt_quantity(self):
        """The Quantity of a purchase receipt line is what the vendor has shipped, not the whole order."""
        open_states = ("confirmed", "waiting", "assigned", "partially_available")
        for move in self.filtered(lambda m: m.state in open_states and not m.picked and m._is_purchase_receipt_move()):
            if move.product_uom.compare(move.quantity, move.shipped_qty) != 0:
                move.quantity = move.shipped_qty

    def _action_assign(self, force_qty=False):
        # a fresh receipt line gets its Quantity from the shipped quantity (0 until the buyer marks it shipped)
        fresh = self.filtered(lambda m: not m.picked and m.product_uom.is_zero(m.quantity))
        res = super()._action_assign(force_qty=force_qty)
        fresh._sync_receipt_quantity()
        return res
