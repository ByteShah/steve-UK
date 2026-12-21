from odoo import Command
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests import new_test_user, tagged


@tagged("post_install", "-at_install")
class TestPurchaseTerritory(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Account = cls.env["account.account"]
        cls.payable = Account.create({"code": "210110", "name": "Payable UK", "account_type": "liability_payable"})
        cls.outstanding = Account.create({"code": "131110", "name": "Outstanding UK", "account_type": "asset_current", "reconcile": True})
        cls.uk = cls.env["product.territory"].create({
            "code": "81", "name": "UK test", "payable_account_id": cls.payable.id, "outstanding_payment_account_id": cls.outstanding.id})
        cls.us = cls.env["product.territory"].create({"code": "82", "name": "US test"})
        cls.bank = cls.company_data["default_journal_bank"]

    def _bill(self, territory, amount=100):
        bill = self.init_invoice("in_invoice", products=[self.product_a], amounts=[amount], post=False)
        bill.territory_id = territory
        return bill

    def _pay(self, bills):
        return self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=bills.ids).create({"journal_id": self.bank.id})._create_payments()

    def _payable_line(self, bill):
        return bill.line_ids.filtered(lambda l: l.display_type == "payment_term")

    def test_bill_uses_the_territory_payable_account(self):
        bill = self._bill(self.env["product.territory"])
        usual = self._payable_line(bill).account_id
        bill.territory_id = self.uk
        self.assertEqual(self._payable_line(bill).account_id, self.payable)
        bill.territory_id = False
        self.assertEqual(self._payable_line(bill).account_id, usual)

    def test_payment_goes_to_the_territory_outstanding_account(self):
        bill = self._bill(self.uk)
        bill.action_post()
        payment = self._pay(bill)
        self.assertEqual(payment.territory_id, self.uk)
        self.assertEqual(payment.destination_account_id, self.payable)
        self.assertEqual(payment.outstanding_account_id, self.outstanding)
        self.assertIn(self.outstanding, payment.move_id.line_ids.account_id)
        self.assertIn(bill.payment_state, ("in_payment", "paid"))

    def test_territories_are_paid_separately(self):
        one, two = self._bill(self.uk, 10), self._bill(self.us, 20)
        (one + two).action_post()
        payments = self._pay(one + two)
        self.assertEqual(sorted(payments.mapped("territory_id.code")), ["81", "82"])

    def test_territory_without_accounts_uses_the_usual_ones(self):
        self.us.payable_account_id = self.us.outstanding_payment_account_id = False
        bill = self._bill(self.us)
        self.assertEqual(self._payable_line(bill).account_id.account_type, "liability_payable")
        bill.action_post()
        payment = self._pay(bill)
        self.assertEqual(payment.outstanding_account_id, payment.payment_method_line_id.payment_account_id)

    def test_order_territory_reaches_the_bill(self):
        order = self.env["purchase.order"].sudo().create({
            "partner_id": self.partner_a.id, "territory_id": self.uk.id,
            "order_line": [Command.create({"product_id": self.product_a.id, "product_qty": 1, "price_unit": 5})]})
        self.assertEqual(order._prepare_invoice()["territory_id"], self.uk.id)

    def test_new_order_proposes_the_default_territory_and_new_territory_gets_default_accounts(self):
        default = self.env["product.territory"].search([("is_default", "=", True)], limit=1)
        order = self.env["purchase.order"].sudo().new({"partner_id": self.partner_a.id})
        self.assertEqual(order.territory_id, default)
        accounts = self.env["account.account"].search_count([])
        new = self.env["product.territory"].create({"code": "83", "name": "Default accounts"})
        payable, outstanding = self.env["product.territory"]._default_accounts(self.env.company)
        self.assertEqual(new.payable_account_id, payable)
        self.assertEqual(new.outstanding_payment_account_id, outstanding)
        self.assertEqual(self.env["account.account"].search_count([]), accounts)  # nothing is created

    def test_territory_account_counts_as_journal_outstanding_account(self):
        self.assertIn(self.outstanding, self.bank._get_journal_outbound_outstanding_payment_accounts())

    def test_purchase_manager_can_set_territory_accounts_but_not_a_sales_user(self):
        manager = new_test_user(self.env, login="terr_pm", groups="purchase.group_purchase_manager")
        self.uk.with_user(manager).payable_account_id = self.payable
        sales = new_test_user(self.env, login="terr_sales", groups="sales_team.group_sale_salesman")
        from odoo.exceptions import AccessError
        with self.assertRaises(AccessError):
            self.uk.with_user(sales).name = "Changed"

    # --- hierarchy of the accounts ---
    def test_vendor_special_payable_account_wins_over_the_territory(self):
        special = self.env["account.account"].create({"code": "201160", "name": "Intercompany payable", "account_type": "liability_payable"})
        self.partner_a.property_account_payable_id = special
        bill = self._bill(self.uk)
        self.assertEqual(self._payable_line(bill).account_id, special)

    def test_fiscal_position_mapping_wins_over_the_territory(self):
        mapped = self.env["account.account"].create({"code": "201170", "name": "Mapped", "account_type": "liability_payable"})
        generic = self.env.company._generic_payable_account()
        position = self.env["account.fiscal.position"].create({
            "name": "Mapping", "account_ids": [Command.create({"account_src_id": generic.id, "account_dest_id": mapped.id})]})
        self.partner_a.property_account_position_id = position
        bill = self._bill(self.uk)
        self.assertEqual(self._payable_line(bill).account_id, mapped)

    def test_posted_bill_keeps_its_account_when_the_territory_changes(self):
        bill = self._bill(self.uk)
        bill.action_post()
        bill.territory_id = self.us
        self.assertEqual(self._payable_line(bill).account_id, self.payable)

    def test_posted_payment_keeps_its_account_when_the_territory_changes(self):
        bill = self._bill(self.uk)
        bill.action_post()
        payment = self._pay(bill)
        payment.territory_id = self.us
        self.assertEqual(payment.outstanding_account_id, self.outstanding)

    def test_payment_method_with_its_own_account_wins_over_the_territory(self):
        card = self.env["account.account"].create({"code": "120302", "name": "Card clearing", "account_type": "asset_current", "reconcile": True})
        line = self.bank.outbound_payment_method_line_ids[:1]
        line.payment_account_id = card
        bill = self._bill(self.uk)
        bill.action_post()
        payment = self._pay(bill)
        self.assertEqual(payment.payment_method_line_id, line)
        self.assertEqual(payment.outstanding_account_id, card)

    def test_bill_refund_follows_the_territory(self):
        bill = self._bill(self.uk)
        bill.action_post()
        refund = bill._reverse_moves([{"invoice_date": bill.invoice_date or bill.date}])
        self.assertEqual(refund.territory_id, self.uk)
        self.assertEqual(self._payable_line(refund).account_id, self.payable)
