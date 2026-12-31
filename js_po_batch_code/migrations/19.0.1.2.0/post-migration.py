from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    lines = env["purchase.order.line"].search([("display_type", "=", False), ("order_id.state", "!=", "cancel")])
    lines._sync_kit_lines()
