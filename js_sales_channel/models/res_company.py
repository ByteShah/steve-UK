from odoo import models


class ResCompany(models.Model):
    _inherit = "res.company"

    def _generic_receivable_account(self):
        """The receivable account of a customer without a special one: the company's default."""
        self.ensure_one()
        values = self.env["res.partner"].with_company(self).default_get(["property_account_receivable_id"])
        return self.env["account.account"].browse(values.get("property_account_receivable_id"))

    def _generic_inbound_outstanding_account(self):
        """The company's default outstanding receipts account."""
        self.ensure_one()
        xmlid = "account_journal_payment_debit_account_id"
        return self.env["account.chart.template"].with_company(self).ref(xmlid, raise_if_not_found=False) or self.transfer_account_id
