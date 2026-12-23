from odoo import api, fields, models


class ProductProduct(models.Model):
    _inherit = "product.product"

    volume = fields.Float(compute="_compute_kit_dimensions", store=True, readonly=False, recursive=True)
    weight = fields.Float(compute="_compute_kit_dimensions", store=True, readonly=False, recursive=True)
    is_kit_dimensions = fields.Boolean(
        "Dimensions from Kit", compute="_compute_is_kit_dimensions",
        help="The volume and weight of this product are calculated from its kit components.")

    def _kit_bom_lines(self, bom, product):
        """Components that count in the total: active products on lines that apply to the product."""
        return bom.bom_line_ids.filtered(lambda l: l.product_id.active and not l._skip_bom_line(product))

    def _kit_dimensions(self, bom):
        """(volume, weight) of one unit of the product, from the components of its kit BoM."""
        self.ensure_one()
        volume = weight = 0.0
        for line in self._kit_bom_lines(bom, self):
            component = line.product_id
            qty = line.product_uom_id._compute_quantity(line.product_qty, component.uom_id, round=False)
            volume += component.volume * qty
            weight += component.weight * qty
        made = bom.product_uom_id._compute_quantity(bom.product_qty, self.uom_id, round=False) or 1.0
        return volume / made, weight / made

    def _kit_boms(self):
        """{product: kit BoM that has at least one counted component}"""
        boms = self.env["mrp.bom"]._bom_find(self, bom_type="phantom")
        return {p: b for p, b in boms.items() if b and self._kit_bom_lines(b, p)}

    @api.depends(
        "product_tmpl_id.bom_ids.type", "product_tmpl_id.bom_ids.active",
        "product_tmpl_id.bom_ids.product_qty", "product_tmpl_id.bom_ids.product_uom_id",
        "product_tmpl_id.bom_ids.bom_line_ids.product_id",
        "product_tmpl_id.bom_ids.bom_line_ids.product_qty",
        "product_tmpl_id.bom_ids.bom_line_ids.product_uom_id",
        "product_tmpl_id.bom_ids.bom_line_ids.bom_product_template_attribute_value_ids",
        "product_tmpl_id.bom_ids.bom_line_ids.product_id.active",
        "product_tmpl_id.bom_ids.bom_line_ids.product_id.volume",
        "product_tmpl_id.bom_ids.bom_line_ids.product_id.weight")
    def _compute_kit_dimensions(self):
        kits = self._kit_boms()
        for product in self:
            bom = kits.get(product)
            if bom:
                product.volume, product.weight = product._kit_dimensions(bom)
            else:
                # not a kit (or an empty kit): the manual values stay
                product.volume = product.volume
                product.weight = product.weight

    @api.depends(
        "product_tmpl_id.bom_ids.type", "product_tmpl_id.bom_ids.active",
        "product_tmpl_id.bom_ids.bom_line_ids.product_id",
        "product_tmpl_id.bom_ids.bom_line_ids.product_id.active")
    def _compute_is_kit_dimensions(self):
        kits = self._kit_boms()
        for product in self:
            product.is_kit_dimensions = product in kits
