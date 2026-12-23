from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import float_compare


class StockPicking(models.Model):
    _inherit = "stock.picking"

    shipping_state = fields.Selection(
        [("not_shipped", "Not Shipped"), ("partial", "Partially Shipped"), ("shipped", "Shipped")],
        string="Shipping Status", compute="_compute_shipping_state", store=True,
        help="Only for receipts of purchase orders that are not done yet.")
    is_purchase_receipt = fields.Boolean(compute="_compute_shipping_state", store=True)

    @api.depends("state", "picking_type_code", "move_ids.state", "move_ids.shipped_qty", "move_ids.product_uom_qty",
                 "move_ids.purchase_line_id")
    def _compute_shipping_state(self):
        for picking in self:
            moves = picking.move_ids.filtered(lambda m: m.state != "cancel")
            picking.is_purchase_receipt = picking.picking_type_code == "incoming" and any(m.purchase_line_id for m in moves)
            if not picking.is_purchase_receipt or picking.state in ("draft", "done", "cancel"):
                picking.shipping_state = False
            elif not any(m.shipped_qty > 0 for m in moves):
                picking.shipping_state = "not_shipped"
            elif all(float_compare(m.shipped_qty, m.product_uom_qty, precision_rounding=m.product_uom.rounding) >= 0 for m in moves):
                picking.shipping_state = "shipped"
            else:
                picking.shipping_state = "partial"

    def action_mark_shipped(self):
        self.ensure_one()
        moves = self.move_ids.filtered(lambda m: m.state not in ("done", "cancel", "draft") and m.purchase_line_id)
        first = moves[:1]
        wizard = self.env["stock.picking.ship"].create({
            "picking_id": self.id,
            "expected_arrival": first.expected_arrival,
            "tracking_ref": first.tracking_ref,
            "line_ids": [(0, 0, {
                "move_id": move.id,
                "shipped_now": max(move.product_uom_qty - move.shipped_qty, 0.0),
            }) for move in moves],
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("Mark as Shipped"),
            "res_model": "stock.picking.ship",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_undo_shipped(self):
        if not self.env.user.has_group("stock.group_stock_manager"):
            raise AccessError(_("Only an Inventory Manager can undo the shipped quantities."))
        for picking in self:
            moves = picking.move_ids.filtered(lambda m: m.state not in ("done", "cancel") and m.shipped_qty)
            moves.write({"shipped_qty": 0.0, "expected_arrival": False, "tracking_ref": False})
            moves._sync_receipt_quantity()
            if moves:
                picking.message_post(body=_("Shipped quantities cleared."))
        return True

    def _check_backorder(self):
        # the rest of a partly shipped order goes to the next receipt by itself: only ask
        # when the warehouse receives less than what was shipped
        pickings = super()._check_backorder()
        prec = self.env["decimal.precision"].precision_get("Product Unit")
        result = self.browse()
        for picking in pickings:
            if not picking.is_purchase_receipt:
                result |= picking
                continue
            for move in picking.move_ids.filtered(lambda m: m.state != "cancel"):
                if float_compare(move._get_picked_quantity(), move.shipped_qty, precision_digits=prec) < 0:
                    result |= picking
                    break
        return result

    def _create_backorder(self, backorder_moves=None):
        backorders = super()._create_backorder(backorder_moves=backorder_moves)
        backorders.move_ids._sync_receipt_quantity()
        return backorders
