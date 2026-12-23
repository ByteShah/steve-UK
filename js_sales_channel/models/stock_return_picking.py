from odoo import models


class StockReturnPicking(models.TransientModel):
    _inherit = "stock.return.picking"

    def _prepare_picking_default_values_based_on(self, picking):
        vals = super()._prepare_picking_default_values_based_on(picking)
        # goods of a channel order come back to the channel's stock location, not to the warehouse stock
        channel_location = picking.sale_id.channel_id.stock_location_id
        destination = self.env["stock.location"].browse(vals.get("location_dest_id"))
        stock = picking.picking_type_id.warehouse_id.lot_stock_id
        if channel_location and destination and destination == stock and channel_location.parent_path.startswith(stock.parent_path):
            vals["location_dest_id"] = channel_location.id
        return vals
