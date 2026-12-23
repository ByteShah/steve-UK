from odoo import api, fields, models
from odoo.fields import Domain

_CONTEXT = ("location", "search_location", "warehouse_id", "search_warehouse", "allowed_company_ids")


class ProductProduct(models.Model):
    _inherit = "product.product"

    transient_qty = fields.Float(
        "Transient", compute="_compute_transient_quantities", digits="Product Unit",
        help="Shipped by the vendor and not received yet.")
    awaiting_shipment_qty = fields.Float(
        "Awaiting Shipment", compute="_compute_transient_quantities", digits="Product Unit",
        help="Ordered from the vendor and not shipped yet. Forecast - On Hand - Transient, when no customer delivery is open.")

    @api.depends_context(*_CONTEXT)
    def _compute_transient_quantities(self):
        self.transient_qty = 0.0
        self.awaiting_shipment_qty = 0.0
        products = self.filtered(lambda p: p.is_storable)
        if not products:
            return
        _quant_domain, domain_move_in, _domain_move_out = products._get_domain_locations()
        domain = Domain.AND([
            [("product_id", "in", products.ids),
             ("state", "in", ("waiting", "confirmed", "assigned", "partially_available")),
             ("picking_type_id.code", "=", "incoming"),
             ("purchase_line_id", "!=", False)],
            domain_move_in,
        ])
        groups = self.env["stock.move"].with_context(active_test=False)._read_group(
            domain, ["product_id"], ["product_qty:sum", "shipped_product_qty:sum"])
        for product, ordered, shipped in groups:
            product.transient_qty = min(shipped, ordered)
            product.awaiting_shipment_qty = max(ordered - shipped, 0.0)


class ProductTemplate(models.Model):
    _inherit = "product.template"

    transient_qty = fields.Float("Transient", compute="_compute_transient_quantities", digits="Product Unit")
    awaiting_shipment_qty = fields.Float("Awaiting Shipment", compute="_compute_transient_quantities", digits="Product Unit")

    @api.depends("product_variant_ids.transient_qty", "product_variant_ids.awaiting_shipment_qty")
    @api.depends_context(*_CONTEXT)
    def _compute_transient_quantities(self):
        for template in self:
            template.transient_qty = sum(template.product_variant_ids.mapped("transient_qty"))
            template.awaiting_shipment_qty = sum(template.product_variant_ids.mapped("awaiting_shipment_qty"))
