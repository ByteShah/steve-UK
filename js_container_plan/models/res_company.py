from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    container_capacity = fields.Float(
        "Default Container Capacity", default=33.0, digits=(16, 4),
        help="Volume of a new container, in the volume unit of the products (for example 33 m3 for a 20 ft container).")
    container_auto_plan = fields.Boolean(
        "Plan Containers when an Order is Confirmed", default=True,
        help="When on, a confirmed purchase order gets its containers on its own, in the container size set "
             "on the order, and again when it is saved with other quantities.")


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    container_capacity = fields.Float(related="company_id.container_capacity", readonly=False, digits=(16, 4))
    container_auto_plan = fields.Boolean(related="company_id.container_auto_plan", readonly=False)
    container_volume_uom_name = fields.Char(compute="_compute_container_volume_uom_name")

    def _compute_container_volume_uom_name(self):
        name = self.env["product.template"]._get_volume_uom_name_from_ir_config_parameter()
        for settings in self:
            settings.container_volume_uom_name = name
