from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    channel_id = fields.Many2one("sales.channel", string="Sales Channel", check_company=True, index="btree_not_null", tracking=True)

    def _prepare_invoice(self):
        values = super()._prepare_invoice()
        values["sales_channel_id"] = self.channel_id.id
        return values
