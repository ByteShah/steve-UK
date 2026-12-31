from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    container_line_ids = fields.One2many("plan.container.line", "order_id", string="Container Lines", readonly=True)
    container_ids = fields.Many2many("plan.container", string="Containers", compute="_compute_container_ids")
    container_count = fields.Integer("Containers", compute="_compute_container_ids")
    container_status = fields.Selection(
        [("none", "Not Packed"), ("partial", "Partly Packed"), ("full", "Fully Packed")],
        string="Packing", compute="_compute_container_status", store=True,
        help="Whether the goods of this confirmed order are in containers.")
    container_names = fields.Char("Containers", compute="_compute_container_names")
    container_max_cbm = fields.Float(
        "Container Size", compute="_compute_container_max_cbm", store=True, readonly=False, digits=(16, 4),
        help="The size of the containers made for this order. It starts as the default container capacity "
             "(Settings > Purchase) and can be changed on the order.")
    container_print_max_cbm = fields.Float(
        "Max CBM (print)", compute="_compute_container_print_max_cbm", digits=(16, 4),
        help="What the print shows: the size of the order's containers once planned, otherwise Max CBM.")

    @api.depends("company_id.container_capacity")
    def _compute_container_max_cbm(self):
        for order in self:
            if not order.container_max_cbm:
                order.container_max_cbm = order.company_id.container_capacity

    @api.depends("container_line_ids.container_id.capacity", "container_max_cbm")
    def _compute_container_print_max_cbm(self):
        for order in self:
            containers = order.container_line_ids.container_id
            order.container_print_max_cbm = sum(containers.mapped("capacity")) if containers else order.container_max_cbm

    @api.constrains("container_max_cbm")
    def _check_container_max_cbm(self):
        for order in self:
            if order.container_max_cbm <= 0:
                raise ValidationError(_("Max CBM must be more than zero."))

    @api.depends("state", "order_line.product_qty", "order_line.container_line_ids.qty", "order_line.display_type",
                 "order_line.product_id.type")
    def _compute_container_status(self):
        for order in self:
            lines = order.order_line.filtered(lambda l: not l.display_type and l.product_id.type == "consu" and l.product_qty > 0)
            if order.state not in ("purchase", "done") or not lines:
                order.container_status = False
                continue
            loaded = lines.filtered(lambda l: l.container_qty > 0)
            if not loaded:
                order.container_status = "none"
            elif all(l.container_status == "full" for l in lines):
                order.container_status = "full"
            else:
                order.container_status = "partial"

    @api.depends("order_line.container_line_ids.container_id.name")
    def _compute_container_names(self):
        for order in self:
            order.container_names = ", ".join(order.order_line.container_line_ids.container_id.sorted("name").mapped("name"))

    def button_cancel(self):
        res = super().button_cancel()
        self.order_line._unload_containers(keep=0.0)
        return res

    def action_plan_containers(self):
        """Add the lines of these orders to the open containers; new containers are created when needed."""
        containers = self.env["plan.container"]
        result = containers._plan_lines(self.order_line)
        return containers._notify_plan(result, next_action=containers._open_action(result["touched"]))

    def action_create_containers(self):
        """Pack this order alone, in new containers of its own Max CBM."""
        self.ensure_one()
        if self.state not in ("purchase", "done"):
            raise UserError(_("Confirm the order first. Containers are made for confirmed orders."))
        if self.container_max_cbm <= 0:
            raise UserError(_("Set Max CBM (the size of a container) first."))
        containers = self.env["plan.container"]
        result = containers._plan_lines(self.order_line, capacity=self.container_max_cbm, use_open=False)
        message = containers._plan_message(result)
        if result["touched"]:
            last = result["touched"].sorted("id")[-1]
            message += " " + _("Last container %(name)s is %(fill)d%% full.", name=last.name, fill=round(last.fill_percent))
        notification = containers._notify_plan(result, next_action=containers._open_action(result["touched"]))
        notification["params"]["message"] = message
        return notification

    def _auto_create_containers(self):
        """The containers of a confirmed order are made on their own, in the size set on the order: the order's
        own open containers first, then new ones. Only what is not yet in a container is added."""
        for order in self.filtered(lambda o: o.state in ("purchase", "done") and o.company_id.container_auto_plan
                                   and o.container_max_cbm > 0):
            self.env["plan.container"]._plan_lines(
                order.order_line, capacity=order.container_max_cbm, only_containers=order.container_ids)

    def button_confirm(self):
        res = super().button_confirm()
        self._auto_create_containers()
        return res

    def write(self, vals):
        res = super().write(vals)
        if "container_max_cbm" in vals or "order_line" in vals:
            self._auto_create_containers()
        return res

    @api.depends("container_line_ids.container_id")
    def _compute_container_ids(self):
        for order in self:
            order.container_ids = order.container_line_ids.container_id
            order.container_count = len(order.container_ids)

    def action_view_containers(self):
        """One container opens directly; several open as a list."""
        self.ensure_one()
        return self.env["plan.container"]._open_action(self.container_ids)
