from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ProductProduct(models.Model):
    _inherit = "product.product"

    # SKU = TT.D.UUUU.CCC.SS.P (P = number of products in the kit, 1 if not a kit). Products without an SKU base keep what was typed in.
    default_code = fields.Char(compute="_compute_sku_code", store=True, readonly=False, tracking=True)

    @api.depends(
        "product_tmpl_id.sku_base",
        "product_tmpl_id.bom_ids.type",
        "product_tmpl_id.bom_ids.product_id",
        "product_tmpl_id.bom_ids.bom_line_ids",
        "product_template_attribute_value_ids.product_attribute_value_id.sku_code",
        "product_template_attribute_value_ids.attribute_id.sku_part",
    )
    def _compute_sku_code(self):
        for template in self.filtered("product_tmpl_id.sku_base").product_tmpl_id:
            variants = self.filtered(lambda p: p.product_tmpl_id == template)
            codes = [variant._get_generated_sku() for variant in variants]
            # An SKU already used by another product: move to the department's next free number.
            if self.with_context(active_test=False).search_count(
                    [("default_code", "in", codes), ("product_tmpl_id", "!=", template.id)], limit=1):
                number = self.env["product.category"]._reserve_unique_numbers([(template.department_id, False)])[0]
                template.sudo().unique_number = number
                codes = [variant._get_generated_sku() for variant in variants]
            for variant, code in zip(variants, codes):
                variant.default_code = code

    def _get_generated_sku(self):
        self.ensure_one()
        if not self.product_tmpl_id.sku_base:
            return False
        codes = {
            ptav.attribute_id.sku_part: ptav.product_attribute_value_id.sku_code
            for ptav in self.product_template_attribute_value_ids
            if ptav.attribute_id.sku_part
        }
        kit = self.env["mrp.bom"]._bom_find(self, bom_type="phantom")[self]
        boxes = min(len(kit.bom_line_ids) or 1, 9)
        return f"{self.product_tmpl_id.sku_base}.{codes.get('colour') or '000'}.{codes.get('size') or '00'}.{boxes}"

    def _get_sku_change_warning(self, new_code):
        sku = self._get_generated_sku()
        if sku and new_code != sku:
            return {"warning": {
                "title": _("Internal Reference is the SKU"),
                "message": _(
                    "The Internal Reference is the generated SKU %s. Only change it if it is really needed: "
                    "the change is logged on the product.", sku),
            }}

    @api.onchange("default_code")
    def _onchange_default_code_sku(self):
        return self._get_sku_change_warning(self.default_code)

    @api.constrains("default_code")
    def _check_sku_unique(self):
        # An SKU cannot be shared with any other product, SKU or typed-in reference.
        products = self.filtered("default_code")
        sku_codes = products.filtered("product_tmpl_id.sku_base").mapped("default_code")
        duplicate = next((code for code in sku_codes if sku_codes.count(code) > 1), None)
        if not duplicate and products:
            others = self.with_context(active_test=False).search(
                [("default_code", "in", products.mapped("default_code")), ("id", "not in", products.ids)])
            duplicate = next((other.default_code for other in others
                              if other.product_tmpl_id.sku_base or other.default_code in sku_codes), None)
        if duplicate:
            raise ValidationError(_("The SKU %s is already used by another product.", duplicate))
