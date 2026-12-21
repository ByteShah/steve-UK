from odoo import api, models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    @api.depends("move_id.sales_channel_id")
    def _compute_account_id(self):
        # Hierarchy of the receivable account: an account already on a posted document is kept; else the partner's own
        # special account (inter-company, fiscal position, ...) wins; else the channel's account; else the company default.
        posted = self.filtered(lambda line: line.move_id.state != "draft")
        for line in posted:
            line.account_id = line.account_id
        draft = self - posted
        super(AccountMoveLine, draft)._compute_account_id()
        for line in draft.filtered(lambda l: l.display_type == "payment_term"):
            move = line.move_id
            account = move.sales_channel_id.receivable_account_id
            if account and move.is_sale_document(include_receipts=True) and line.account_id == move.company_id._generic_receivable_account():
                line.account_id = account
