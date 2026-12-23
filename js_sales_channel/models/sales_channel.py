from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

DEFAULT_CHANNELS = ("Amazon", "Shopify")


class SalesChannel(models.Model):
    _name = "sales.channel"
    _description = "Sales Channel"
    _order = "sequence, name"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    receivable_account_id = fields.Many2one(
        "account.account", string="Receivable Account", check_company=True,
        domain="[('account_type', '=', 'asset_receivable')]",
        compute="_compute_default_accounts", store=True, readonly=False, precompute=True,
        help="Invoices of this channel are posted here. Filled with the company's own receivable account, change it if the channel needs another one.")
    outstanding_account_id = fields.Many2one(
        "account.account", string="Outstanding Receipts Account", check_company=True,
        domain="[('reconcile', '=', True), ('account_type', '=', 'asset_current')]",
        compute="_compute_default_accounts", store=True, readonly=False, precompute=True,
        help="Payments of this channel are posted here until the payout reaches the bank. Filled with the company's own outstanding receipts account, change it if the channel needs another one.")

    stock_location_id = fields.Many2one(
        "stock.location", string="Stock Location", check_company=True, index="btree_not_null",
        domain="[('usage', '=', 'internal')]",
        help="Sales orders of this channel are delivered from this location (and its children) only. "
             "Create it under the warehouse stock location, for example WH/Stock/Amazon. Leave empty to use the warehouse stock as usual.")

    _name_company_uniq = models.Constraint("UNIQUE (name, company_id)", "This sales channel already exists.")

    @api.constrains("stock_location_id")
    def _check_stock_location(self):
        for channel in self:
            if channel.stock_location_id and channel.stock_location_id.usage != "internal":
                raise ValidationError(_("The stock location of a sales channel must be an internal location."))

    @api.model
    def _default_accounts(self, company):
        """The company's own receivable and outstanding receipts account (the chart's generic set-up)."""
        return company._generic_receivable_account(), company._generic_inbound_outstanding_account()

    @api.depends("company_id")
    def _compute_default_accounts(self):
        for channel in self:
            channel.receivable_account_id, channel.outstanding_account_id = self._default_accounts(channel.company_id)

    @api.model
    def _create_default_channels(self, companies):
        """Amazon and Shopify for every company with a chart of accounts; they get the company's own accounts, which can be changed."""
        for company in companies.filtered("chart_template"):
            for name in DEFAULT_CHANNELS:
                if not self.with_context(active_test=False).search_count([("name", "=", name), ("company_id", "=", company.id)]):
                    self.create({"name": name, "company_id": company.id})
