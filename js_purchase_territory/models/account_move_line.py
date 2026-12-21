from odoo import api, models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    @api.depends("move_id.territory_id")
    def _compute_account_id(self):
        # Hierarchy of the payable account: an account already on a posted document is kept; else the partner's own
        # special account (inter-company, fiscal position, ...) wins; else the Territory's account; else the company default.
        posted = self.filtered(lambda line: line.move_id.state != "draft")
        for line in posted:
            line.account_id = line.account_id
        draft = self - posted
        super(AccountMoveLine, draft)._compute_account_id()
        for line in draft.filtered(lambda l: l.display_type == "payment_term"):
            move = line.move_id
            account = move.territory_id.with_company(move.company_id).payable_account_id
            if account and move.is_purchase_document(include_receipts=True) and line.account_id == move.company_id._generic_payable_account():
                line.account_id = account
