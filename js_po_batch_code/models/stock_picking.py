from odoo import fields, models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    po_payment_term_id = fields.Many2one(
        "account.payment.term", string="Payment Terms", related="purchase_id.payment_term_id")
    po_incoterm_id = fields.Many2one("account.incoterms", string="Incoterms", related="purchase_id.incoterm_id")
    po_port_of_loading = fields.Char("Port of Loading", related="purchase_id.port_of_loading")
