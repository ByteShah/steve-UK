from odoo import fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    sales_channel_id = fields.Many2one("sales.channel", string="Sales Channel", check_company=True, index="btree_not_null")
