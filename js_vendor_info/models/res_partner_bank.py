from odoo import fields, models


class ResPartnerBank(models.Model):
    _inherit = "res.partner.bank"

    branch_code = fields.Char("Branch Code", tracking=True)
    account_kind = fields.Char(
        "Account Type (Business / RMB)", tracking=True,
        help="For example Business Account or RMB Account. It is a remark; Odoo's own account type is Normal or IBAN.")
