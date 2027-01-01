from odoo import api, models


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("partner_id") and not vals.get("port_of_loading"):
                port = self.env["res.partner"].browse(vals["partner_id"]).commercial_partner_id.fob_port
                if port:
                    vals["port_of_loading"] = port
        return super().create(vals_list)

    @api.onchange("partner_id")
    def _onchange_partner_fob_port(self):
        """The FOB port of the vendor is the Port of Loading of the order, unless it was already filled in."""
        port = self.partner_id.commercial_partner_id.fob_port
        if port and not self.port_of_loading:
            self.port_of_loading = port
