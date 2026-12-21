from odoo import api, fields, models


class ProductTerritory(models.Model):
    _inherit = "product.territory"

    payable_account_id = fields.Many2one(
        "account.account", string="Payable Account", company_dependent=True,
        domain="[('account_type', '=', 'liability_payable')]",
        default=lambda self: self._default_accounts(self.env.company)[0],
        help="Vendor bills of this Territory are posted here. Filled with the company's own payable account, per company.")
    outstanding_payment_account_id = fields.Many2one(
        "account.account", string="Outstanding Payments Account", company_dependent=True,
        domain="[('reconcile', '=', True), ('account_type', '=', 'asset_current')]",
        default=lambda self: self._default_accounts(self.env.company)[1],
        help="Vendor payments of this Territory wait here until the bank statement shows them. "
             "Filled with the company's own outstanding payments account, per company.")

    @api.model
    def _default_accounts(self, company):
        """The company's own payable and outstanding payments account (the chart's generic set-up)."""
        return company._generic_payable_account(), company._generic_outbound_outstanding_account()

    @api.model
    def _fill_default_accounts(self, companies):
        """Territories that already exist get the defaults for every company with a chart of accounts."""
        for company in companies.filtered("chart_template"):
            payable, outstanding = self._default_accounts(company)
            for territory in self.with_company(company).with_context(active_test=False).search([]):
                if not territory.payable_account_id:
                    territory.payable_account_id = payable
                if not territory.outstanding_payment_account_id:
                    territory.outstanding_payment_account_id = outstanding
