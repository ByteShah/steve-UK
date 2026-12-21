from odoo import models


class AccountJournal(models.Model):
    _inherit = "account.journal"

    def _get_journal_outbound_outstanding_payment_accounts(self):
        # the Territory accounts hold this journal's outstanding vendor payments too (bank reconciliation report)
        accounts = super()._get_journal_outbound_outstanding_payment_accounts()
        territories = self.env["product.territory"].with_company(self.company_id).with_context(active_test=False).search([])
        return accounts | territories.outstanding_payment_account_id
