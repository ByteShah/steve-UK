from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    po_require_authorization = fields.Boolean(
        "Require Authorized Signature to Confirm", default=True,
        help="When on, a purchase order cannot be confirmed before an authorized person has signed it.")
    po_require_supplier_signature = fields.Boolean(
        "Require Supplier Signature to Confirm", default=True,
        help="When on, a purchase order cannot be confirmed before the supplier has signed it through Sign.")


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    po_require_authorization = fields.Boolean(related="company_id.po_require_authorization", readonly=False)
    po_require_supplier_signature = fields.Boolean(related="company_id.po_require_supplier_signature", readonly=False)
