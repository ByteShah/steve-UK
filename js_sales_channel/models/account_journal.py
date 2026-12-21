from odoo import models


class AccountJournal(models.Model):
    _inherit = "account.journal"

    def _get_journal_inbound_outstanding_payment_accounts(self):
        # the channel accounts hold this journal's outstanding payments too (bank reconciliation report)
        accounts = super()._get_journal_inbound_outstanding_payment_accounts()
        return accounts | self.env["sales.channel"].search([("company_id", "=", self.company_id.id)]).outstanding_account_id
