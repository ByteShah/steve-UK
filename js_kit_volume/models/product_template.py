from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    is_kit_dimensions = fields.Boolean(
        "Dimensions from Kit", compute="_compute_is_kit_dimensions",
        help="The volume and weight of this product are calculated from its kit components.")

    def _compute_is_kit_dimensions(self):
        for template in self:
            template.is_kit_dimensions = any(template.product_variant_ids.mapped("is_kit_dimensions"))
