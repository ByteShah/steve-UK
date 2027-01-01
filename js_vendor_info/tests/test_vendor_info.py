from odoo.tests import TransactionCase, tagged
from odoo.tests.common import Form


@tagged("post_install", "-at_install", "js_vendor_info")
class TestVendorInfo(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.factory = cls.env["res.partner"].create({
            "name": "Dongguan Panju Wood Products Co., Ltd.", "is_company": True,
            "factory_customer": "SAXBY & NASH LTD (Attn: Michael)", "fob_port": "Yantian",
            "info_source": "PI PJ261216-003 / 2026-12-16"})

    def test_bank_account_keeps_branch_code_and_account_type(self):
        bank = self.env["res.bank"].create({"name": "Bank of Test", "bic": "TESTCNBJXXX"})
        account = self.env["res.partner.bank"].create({
            "acc_number": "105602070029", "partner_id": self.factory.id, "bank_id": bank.id,
            "clearing_number": "007", "branch_code": "863", "account_kind": "RMB Account"})
        self.assertEqual((account.clearing_number, account.branch_code, account.account_kind), ("007", "863", "RMB Account"))

    def test_fob_port_becomes_the_port_of_loading(self):
        order = self.env["purchase.order"].create({"partner_id": self.factory.id})
        self.assertEqual(order.port_of_loading, "Yantian")
        own = self.env["purchase.order"].create({"partner_id": self.factory.id, "port_of_loading": "Felixstowe"})
        self.assertEqual(own.port_of_loading, "Felixstowe")

    def test_form_fills_the_port_of_loading_when_the_vendor_is_chosen(self):
        with Form(self.env["purchase.order"]) as form:
            form.partner_id = self.factory
            self.assertEqual(form.port_of_loading, "Yantian")
            form.port_of_loading = "Felixstowe"
            form.partner_id = self.env["res.partner"].create({"name": "Other", "fob_port": "Ningbo"})
            self.assertEqual(form.port_of_loading, "Felixstowe")  # an entered port is not overwritten
