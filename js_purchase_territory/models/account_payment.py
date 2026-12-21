from odoo import api, fields, models


class AccountPayment(models.Model):
    _inherit = "account.payment"

    territory_id = fields.Many2one("product.territory", string="Territory", copy=False, ondelete="restrict")

    @api.depends("territory_id")
    def _compute_outstanding_account_id(self):
        # a posted payment keeps its account; a payment method with its own special account wins over the Territory
        posted = self.filtered(lambda p: p.state != "draft")
        for pay in posted:
            pay.outstanding_account_id = pay.outstanding_account_id
        draft = self - posted
        super(AccountPayment, draft)._compute_outstanding_account_id()
        for pay in draft.filtered(lambda p: p.payment_type == "outbound"):
            account = pay.territory_id.with_company(pay.company_id).outstanding_payment_account_id
            if account and (not pay.outstanding_account_id or pay.outstanding_account_id == pay.company_id._generic_outbound_outstanding_account()):
                pay.outstanding_account_id = account


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    def _get_line_batch_key(self, line):
        key = super()._get_line_batch_key(line)
        key["territory_id"] = line.move_id.territory_id.id  # one payment per Territory, so each goes to its own account
        return key

    def _create_payment_vals_from_wizard(self, batch_result):
        values = super()._create_payment_vals_from_wizard(batch_result)
        values["territory_id"] = batch_result["lines"].move_id.territory_id.id
        return values

    def _create_payment_vals_from_batch(self, batch_result):
        values = super()._create_payment_vals_from_batch(batch_result)
        values["territory_id"] = batch_result["lines"].move_id.territory_id.id
        return values
