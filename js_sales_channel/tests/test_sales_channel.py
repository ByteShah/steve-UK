from odoo import Command
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestSalesChannel(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.amazon_account = cls.env["account.account"].create({
            "code": "131010", "name": "Outstanding Amazon", "account_type": "asset_current", "reconcile": True})
        cls.amazon_receivable = cls.env["account.account"].create({
            "code": "120110", "name": "Debtors Amazon", "account_type": "asset_receivable"})
        cls.amazon = cls.env["sales.channel"].create({
            "name": "Amazon", "outstanding_account_id": cls.amazon_account.id, "receivable_account_id": cls.amazon_receivable.id})
        cls.bank = cls.company_data["default_journal_bank"]

    def _pay(self, channel):
        invoice = self.init_invoice("out_invoice", products=[self.product_a], amounts=[100], post=True)
        invoice.sales_channel_id = channel
        return self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=invoice.ids).create({"journal_id": self.bank.id})._create_payments()

    def test_payment_goes_to_channel_account(self):
        payment = self._pay(self.amazon)
        self.assertEqual(payment.sales_channel_id, self.amazon)
        self.assertEqual(payment.outstanding_account_id, self.amazon_account)
        self.assertIn(self.amazon_account, payment.move_id.line_ids.account_id)

    def test_without_channel_method_account_is_used(self):
        payment = self._pay(self.env["sales.channel"])
        self.assertFalse(payment.sales_channel_id)
        self.assertEqual(payment.outstanding_account_id, payment.payment_method_line_id.payment_account_id)

    def test_order_channel_reaches_invoice(self):
        order = self.env["sale.order"].sudo().create({
            "partner_id": self.partner_a.id, "channel_id": self.amazon.id,
            "order_line": [Command.create({"product_id": self.product_a.id, "product_uom_qty": 1})]})
        self.assertEqual(order._prepare_invoice()["sales_channel_id"], self.amazon.id)

    def test_channel_account_counts_as_journal_outstanding_account(self):
        self.assertIn(self.amazon_account, self.bank._get_journal_inbound_outstanding_payment_accounts())

    def test_two_invoices_of_different_channels_are_not_mixed(self):
        shopify = self.env["sales.channel"].create({"name": "Shopify"})
        one = self.init_invoice("out_invoice", products=[self.product_a], amounts=[10], post=True)
        two = self.init_invoice("out_invoice", products=[self.product_a], amounts=[20], post=True)
        one.sales_channel_id, two.sales_channel_id = self.amazon, shopify
        payments = self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=(one + two).ids).create({"journal_id": self.bank.id})._create_payments()
        self.assertEqual(sorted(payments.mapped("sales_channel_id.name")), ["Amazon", "Shopify"])

    def test_name_is_unique_per_company(self):
        with self.assertRaises(Exception), mute_logger("odoo.sql_db"), self.cr.savepoint():
            self.env["sales.channel"].create({"name": "Amazon"})

    def test_sales_user_can_pick_but_not_edit_channels(self):
        user = new_test_user(self.env, login="channel_sales", groups="sales_team.group_sale_salesman")
        self.assertEqual(self.env["sales.channel"].with_user(user).search([("name", "=", "Amazon")]), self.amazon)
        with self.assertRaises(AccessError):
            self.amazon.with_user(user).name = "Changed"

    def test_invoice_receivable_line_uses_channel_account(self):
        invoice = self.init_invoice("out_invoice", products=[self.product_a], amounts=[100], post=False)
        default = invoice.line_ids.filtered(lambda l: l.display_type == "payment_term").account_id
        self.assertNotEqual(default, self.amazon_receivable)
        invoice.sales_channel_id = self.amazon
        self.assertEqual(invoice.line_ids.filtered(lambda l: l.display_type == "payment_term").account_id, self.amazon_receivable)
        invoice.sales_channel_id = False
        self.assertEqual(invoice.line_ids.filtered(lambda l: l.display_type == "payment_term").account_id, default)

    def test_invoice_of_channel_is_paid_through_channel_accounts(self):
        invoice = self.init_invoice("out_invoice", products=[self.product_a], amounts=[100], post=False)
        invoice.sales_channel_id = self.amazon
        invoice.action_post()
        payment = self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=invoice.ids).create({"journal_id": self.bank.id})._create_payments()
        self.assertEqual(payment.destination_account_id, self.amazon_receivable)
        self.assertEqual(payment.outstanding_account_id, self.amazon_account)
        self.assertIn(invoice.payment_state, ("in_payment", "paid"))

    def test_new_channel_gets_the_company_default_accounts_and_creates_none(self):
        accounts = self.env["account.account"].search_count([])
        channel = self.env["sales.channel"].create({"name": "eBay"})
        receivable, outstanding = self.env["sales.channel"]._default_accounts(self.env.company)
        self.assertEqual(channel.receivable_account_id, receivable)
        self.assertEqual(channel.outstanding_account_id, outstanding)
        self.assertEqual(self.env["account.account"].search_count([]), accounts)  # no account is created
        channel.receivable_account_id = self.amazon_receivable  # the user can change them
        self.assertEqual(channel.receivable_account_id, self.amazon_receivable)

    def test_default_channels_are_created_once(self):
        company = self.env.company
        self.env["sales.channel"].search([("company_id", "=", company.id)]).unlink()
        accounts = self.env["account.account"].search_count([])
        self.env["sales.channel"]._create_default_channels(company)
        self.env["sales.channel"]._create_default_channels(company)
        channels = self.env["sales.channel"].search([("company_id", "=", company.id)])
        self.assertEqual(sorted(channels.mapped("name")), ["Amazon", "Shopify"])
        self.assertEqual(self.env["account.account"].search_count([]), accounts)
        receivable, outstanding = self.env["sales.channel"]._default_accounts(company)
        self.assertEqual(channels.receivable_account_id, receivable)
        self.assertEqual(channels.outstanding_account_id, outstanding)

    # --- hierarchy of the accounts ---
    def _receivable_account(self, invoice):
        return invoice.line_ids.filtered(lambda l: l.display_type == "payment_term").account_id

    def _channel_invoice(self, post=False):
        invoice = self.init_invoice("out_invoice", products=[self.product_a], amounts=[100], post=False)
        invoice.sales_channel_id = self.amazon
        if post:
            invoice.action_post()
        return invoice

    def test_partner_special_receivable_account_wins_over_the_channel(self):
        special = self.env["account.account"].create({"code": "121160", "name": "Intercompany", "account_type": "asset_receivable"})
        self.partner_a.property_account_receivable_id = special
        invoice = self._channel_invoice()
        self.assertEqual(self._receivable_account(invoice), special)

    def test_fiscal_position_mapping_wins_over_the_channel(self):
        mapped = self.env["account.account"].create({"code": "121170", "name": "Mapped", "account_type": "asset_receivable"})
        generic = self.env.company._generic_receivable_account()
        position = self.env["account.fiscal.position"].create({
            "name": "Mapping", "account_ids": [Command.create({"account_src_id": generic.id, "account_dest_id": mapped.id})]})
        self.partner_a.property_account_position_id = position
        invoice = self._channel_invoice()
        self.assertEqual(self._receivable_account(invoice), mapped)

    def test_posted_invoice_keeps_its_account_when_the_channel_changes(self):
        invoice = self._channel_invoice(post=True)
        self.assertEqual(self._receivable_account(invoice), self.amazon_receivable)
        invoice.sales_channel_id = False
        self.assertEqual(self._receivable_account(invoice), self.amazon_receivable)

    def test_posted_payment_keeps_its_account_when_the_channel_changes(self):
        payment = self._pay(self.amazon)
        payment.sales_channel_id = False
        self.assertEqual(payment.outstanding_account_id, self.amazon_account)

    def test_payment_method_with_its_own_account_wins_over_the_channel(self):
        card = self.env["account.account"].create({"code": "120301", "name": "Card clearing", "account_type": "asset_current", "reconcile": True})
        line = self.bank.inbound_payment_method_line_ids[:1]
        line.payment_account_id = card
        payment = self._pay(self.amazon)
        self.assertEqual(payment.payment_method_line_id, line)
        self.assertEqual(payment.outstanding_account_id, card)

    def test_credit_note_of_a_channel_invoice_follows_the_channel(self):
        invoice = self._channel_invoice(post=True)
        credit_note = invoice._reverse_moves([{"invoice_date": invoice.invoice_date}])
        self.assertEqual(credit_note.sales_channel_id, self.amazon)
        self.assertEqual(self._receivable_account(credit_note), self.amazon_receivable)
