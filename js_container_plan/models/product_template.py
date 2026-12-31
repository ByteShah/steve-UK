from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ProductTemplate(models.Model):
    _inherit = "product.template"

    container_split = fields.Selection(
        [("unit", "Whole units"), ("decimal", "Decimal (unit rounding)"),
         ("pack", "Pack multiple"), ("none", "Do not split")],
        string="Container Split", default="unit", required=True,
        help="How a purchase line of this product may be cut when only a part of it fits in a container.\n"
             "Whole units: pieces. Decimal: metre, kg, litre. Pack multiple: cartons or pallets. "
             "Do not split: the line goes whole or waits for the next container.")
    container_pack_size = fields.Float("Pack Size", default=1.0, digits="Product Unit")

    @api.constrains("container_split", "container_pack_size")
    def _check_container_pack_size(self):
        for product in self:
            if product.container_split == "pack" and product.container_pack_size <= 0:
                raise ValidationError(_("The pack size of %s must be more than zero.", product.display_name))
