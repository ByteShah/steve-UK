import re

from odoo import api, fields, models


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    batch_code = fields.Char(
        string="Batch Code", compute="_compute_batch_code", store=True, readonly=True, copy=False, index=True,
        help="Order No / Supplier short name / Week / Year. It follows changes until the order is confirmed.")

    @api.depends("name", "partner_id.short_name", "partner_id.commercial_partner_id.short_name",
                 "date_planned", "date_order", "state")
    def _compute_batch_code(self):
        for order in self:
            if order.state in ("purchase", "done", "cancel") and order.batch_code:
                order.batch_code = order.batch_code
                continue
            order.batch_code = order._get_batch_code()

    def _get_batch_code(self):
        self.ensure_one()
        number = re.sub(r"\D", "", self.name or "")
        partner = self.partner_id
        short_name = partner.short_name or partner.commercial_partner_id.short_name
        date = self.date_planned or self.date_order
        if not (number and short_name and date):
            return False
        iso = fields.Datetime.context_timestamp(self, date).isocalendar()
        return "%s/%s/%02d/%02d" % (number, short_name, iso.week, iso.year % 100)
