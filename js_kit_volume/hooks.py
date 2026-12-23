from odoo import api, SUPERUSER_ID


def post_init_hook(env):
    """Calculate the volume and weight of the kits that already exist."""
    boms = env["mrp.bom"].with_context(active_test=False).search([("type", "=", "phantom")])
    products = boms.product_id | boms.product_tmpl_id.with_context(active_test=False).product_variant_ids
    for name in ("volume", "weight"):
        env.add_to_compute(env["product.product"]._fields[name], products)
        env.add_to_compute(env["product.template"]._fields[name], products.product_tmpl_id)
    env.flush_all()
