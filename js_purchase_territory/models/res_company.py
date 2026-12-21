from odoo import models


class ResCompany(models.Model):
    _inherit = "res.company"

    def _generic_payable_account(self):
        """The payable account of a vendor without a special one: the company's default."""
        self.ensure_one()
        values = self.env["res.partner"].with_company(self).default_get(["property_account_payable_id"])
        return self.env["account.account"].browse(values.get("property_account_payable_id"))

    def _generic_outbound_outstanding_account(self):
        """The company's default outstanding payments account."""
        self.ensure_one()
        xmlid = "account_journal_payment_credit_account_id"
        return self.env["account.chart.template"].with_company(self).ref(xmlid, raise_if_not_found=False) or self.transfer_account_id
