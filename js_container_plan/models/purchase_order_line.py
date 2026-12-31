from odoo import _, api, fields, models
from odoo.tools import float_compare


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    container_line_ids = fields.One2many("plan.container.line", "purchase_line_id", string="Container Lines")
    container_qty = fields.Float("In Containers", compute="_compute_container_qty", store=True, digits="Product Unit",
                                 help="Quantity already loaded in containers.")
    container_unplanned_qty = fields.Float("Not in a Container", compute="_compute_container_qty", store=True, digits="Product Unit",
                                           help="Ordered quantity that is not loaded in any container yet.")
    container_status = fields.Selection(
        [("none", "Not Loaded"), ("partial", "Partly Loaded"), ("full", "Fully Loaded")],
        string="Container Status", compute="_compute_container_qty", store=True)
    container_names = fields.Char("Containers", compute="_compute_container_names")
    container_unit_volume = fields.Float("Unit Volume", compute="_compute_container_unit_volume", digits=(16, 6),
                                         help="Volume of one unit of the line, in the unit of the line.")

    @api.depends("container_line_ids.qty", "product_qty", "display_type", "product_uom_id")
    def _compute_container_qty(self):
        for line in self:
            loaded = sum(line.container_line_ids.mapped("qty"))
            line.container_qty = loaded
            line.container_unplanned_qty = max(line.product_qty - loaded, 0.0)
            if line.display_type or not loaded:
                line.container_status = "none"
            elif float_compare(loaded, line.product_qty, precision_rounding=line.product_uom_id.rounding or 0.01) >= 0:
                line.container_status = "full"
            else:
                line.container_status = "partial"

    @api.depends("container_line_ids.container_id.name")
    def _compute_container_names(self):
        for line in self:
            line.container_names = ", ".join(line.container_line_ids.container_id.sorted("name").mapped("name"))

    @api.depends("product_id.volume", "product_id.uom_id", "product_uom_id")
    def _compute_container_unit_volume(self):
        for line in self:
            product = line.product_id
            if product and line.product_uom_id:
                factor = line.product_uom_id._compute_quantity(1.0, product.uom_id, round=False)
                line.container_unit_volume = product.volume * factor
            else:
                line.container_unit_volume = 0.0

    def _unload_containers(self, keep=0.0):
        """Take back from the containers what an order line no longer needs (cancelled or ordered less).
        The newest container lines go first; a Full container with free space opens again."""
        touched = self.env["plan.container"]
        for line in self:
            extra = sum(line.container_line_ids.mapped("qty")) - max(keep if keep else 0.0, 0.0)
            for cl in line.container_line_ids.sorted(lambda l: (l.container_id.id, l.id), reverse=True):
                if extra <= 1e-9:
                    break
                touched |= cl.container_id
                cl = cl.with_context(container_unload=True)
                if cl.qty <= extra + 1e-9:
                    extra -= cl.qty
                    cl.unlink()
                else:
                    cl.qty -= extra
                    extra = 0.0
        for container in touched.filtered(lambda c: c.state == "full" and c.free_volume > 1e-9):
            container.state = "open"
            container.message_post(body=_("Reopened: an order was cancelled or reduced and space is free again."))
        return touched

    def write(self, vals):
        res = super().write(vals)
        if "product_qty" in vals:
            for line in self.filtered(lambda l: l.container_line_ids and not l.display_type):
                if sum(line.container_line_ids.mapped("qty")) > line.product_qty + 1e-9:
                    line._unload_containers(keep=line.product_qty)
            self.order_id._auto_create_containers()
        return res
