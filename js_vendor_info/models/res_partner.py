from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    factory_customer = fields.Char(
        "Customer (TO)", tracking=False,
        help="The customer or company this factory makes the goods for, for example SN or Saxby & Nash Ltd (Attn: Michael).")
    fob_port = fields.Char(
        "FOB Port", help="The port the goods leave from. A new purchase order takes it as its Port of Loading.")
    info_source = fields.Char(
        "Source (PI No. / Date)", help="The proforma invoice (number and date) this information was taken from.")
