from odoo import api, fields, models


class AccountPayment(models.Model):
    _inherit = "account.payment"

    sales_channel_id = fields.Many2one("sales.channel", string="Sales Channel", check_company=True, copy=False)

    @api.depends("sales_channel_id")
    def _compute_outstanding_account_id(self):
        # a posted payment keeps its account; a payment method with its own special account wins over the channel
        posted = self.filtered(lambda p: p.state != "draft")
        for pay in posted:
            pay.outstanding_account_id = pay.outstanding_account_id
        draft = self - posted
        super(AccountPayment, draft)._compute_outstanding_account_id()
        for pay in draft.filtered(lambda p: p.payment_type == "inbound" and p.sales_channel_id.outstanding_account_id):
            if not pay.outstanding_account_id or pay.outstanding_account_id == pay.company_id._generic_inbound_outstanding_account():
                pay.outstanding_account_id = pay.sales_channel_id.outstanding_account_id


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    def _get_line_batch_key(self, line):
        key = super()._get_line_batch_key(line)
        key["sales_channel_id"] = line.move_id.sales_channel_id.id  # one payment per channel, so each goes to its own account
        return key

    def _create_payment_vals_from_wizard(self, batch_result):
        values = super()._create_payment_vals_from_wizard(batch_result)
        values["sales_channel_id"] = batch_result["lines"].move_id.sales_channel_id.id
        return values

    def _create_payment_vals_from_batch(self, batch_result):
        values = super()._create_payment_vals_from_batch(batch_result)
        values["sales_channel_id"] = batch_result["lines"].move_id.sales_channel_id.id
        return values
