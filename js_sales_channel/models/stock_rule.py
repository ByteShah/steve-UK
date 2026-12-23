from odoo import models


class StockRule(models.Model):
    _inherit = "stock.rule"

    def _get_stock_move_values(self, product_id, product_qty, product_uom, location_dest_id, name, origin, company_id, values):
        move_values = super()._get_stock_move_values(
            product_id, product_qty, product_uom, location_dest_id, name, origin, company_id, values)
        location = self._get_channel_stock_location(values)
        if location:
            move_values["location_id"] = location.id
        return move_values

    def _get_channel_stock_location(self, values):
        """The stock location of the sales channel of the order, when this rule takes goods from the warehouse stock."""
        self.ensure_one()
        sale_line_id = values.get("sale_line_id")
        if not sale_line_id or self.action not in ("pull", "pull_push"):
            return self.env["stock.location"]
        location = self.env["sale.order.line"].browse(sale_line_id).order_id.channel_id.stock_location_id
        stock = self.location_src_id
        # only the step that reserves from the warehouse stock, and only a location inside that stock
        if location and stock and stock == self.warehouse_id.lot_stock_id and location.parent_path.startswith(stock.parent_path):
            return location
        return self.env["stock.location"]
