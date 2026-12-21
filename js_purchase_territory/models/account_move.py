from odoo import fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    territory_id = fields.Many2one("product.territory", string="Territory", index="btree_not_null", ondelete="restrict")
