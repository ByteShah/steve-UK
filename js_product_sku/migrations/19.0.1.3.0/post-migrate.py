from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    # sku_base gets dots and the SKU gets its P digit: rebuild both.
    env = api.Environment(cr, SUPERUSER_ID, {})
    templates = env["product.template"].with_context(active_test=False).search([("unique_number", "!=", False)])
    env.add_to_compute(templates._fields["sku_base"], templates)
    templates.product_variant_ids._compute_sku_code()
