from odoo import _, fields, models
from odoo.exceptions import UserError


class StockPickingShip(models.TransientModel):
    _name = "stock.picking.ship"
    _description = "Mark a receipt as shipped"

    picking_id = fields.Many2one("stock.picking", required=True, readonly=True, ondelete="cascade")
    expected_arrival = fields.Date("Expected Arrival")
    tracking_ref = fields.Char("Tracking Reference")
    line_ids = fields.One2many("stock.picking.ship.line", "wizard_id", string="Products")

    def action_confirm(self):
        self.ensure_one()
        lines = self.line_ids.filtered(lambda l: l.shipped_now)
        if not lines:
            raise UserError(_("Enter the shipped quantity of at least one product."))
        notes = []
        for line in lines:
            if line.shipped_now < 0:
                raise UserError(_("The shipped quantity of %s cannot be negative.", line.product_id.display_name))
            move = line.move_id
            vals = {"shipped_qty": move.shipped_qty + line.shipped_now}
            if self.expected_arrival:
                vals["expected_arrival"] = self.expected_arrival
            if self.tracking_ref:
                vals["tracking_ref"] = self.tracking_ref
            move.write(vals)
            move._sync_receipt_quantity()
            notes.append(_("%(qty)s %(uom)s of %(product)s", qty=line.shipped_now, uom=move.product_uom.name, product=line.product_id.display_name))
        body = _("Marked as shipped by the vendor: %s.", ", ".join(notes))
        if self.expected_arrival:
            body += " " + _("Expected arrival: %s.", self.expected_arrival)
        if self.tracking_ref:
            body += " " + _("Tracking: %s.", self.tracking_ref)
        self.picking_id.message_post(body=body)
        return {"type": "ir.actions.act_window_close"}


class StockPickingShipLine(models.TransientModel):
    _name = "stock.picking.ship.line"
    _description = "Line of the shipped wizard"

    wizard_id = fields.Many2one("stock.picking.ship", required=True, ondelete="cascade")
    move_id = fields.Many2one("stock.move", required=True, readonly=True, ondelete="cascade")
    product_id = fields.Many2one(related="move_id.product_id")
    uom_id = fields.Many2one(related="move_id.product_uom")
    demand = fields.Float("Ordered", related="move_id.product_uom_qty", digits="Product Unit")
    already_shipped = fields.Float("Already Shipped", related="move_id.shipped_qty", digits="Product Unit")
    shipped_now = fields.Float("Shipped Now", digits="Product Unit")
