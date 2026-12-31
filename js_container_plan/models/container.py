from datetime import datetime

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare

from .fill_logic import EPS


class PlanContainer(models.Model):
    _name = "plan.container"
    _description = "Container"
    _inherit = ["mail.thread"]
    _order = "id desc"

    name = fields.Char(default="New", copy=False, readonly=True, tracking=True)
    state = fields.Selection(
        [("open", "Open"), ("full", "Full")],
        default="open", required=True, copy=False, tracking=True)
    capacity = fields.Float("Capacity", required=True, digits=(16, 4), tracking=True,
                            default=lambda self: self.env.company.container_capacity,
                            help="Volume the container holds. A new container gets the default capacity from "
                                 "Settings > Purchase; you can change it here.")
    volume_uom_name = fields.Char(compute="_compute_volume_uom_name")
    allow_overfill = fields.Boolean(
        "Allow Over-fill", groups="purchase.group_purchase_manager", copy=False,
        help="A purchase manager can allow more than the capacity.")
    expected_arrival = fields.Date("Expected Arrival", tracking=True)
    tracking_ref = fields.Char("Container / Tracking No.", tracking=True)
    company_id = fields.Many2one("res.company", default=lambda self: self.env.company, required=True)
    line_ids = fields.One2many("plan.container.line", "container_id", string="Loaded Lines")
    used_volume = fields.Float("Used", compute="_compute_volume", digits=(16, 4))
    free_volume = fields.Float("Free", compute="_compute_volume", digits=(16, 4))
    fill_percent = fields.Float("Filled %", compute="_compute_volume")
    received_percent = fields.Float("Received %", compute="_compute_received", help="Share of the loaded goods that the warehouse has received.")
    receipt_state = fields.Selection(
        [("none", "Nothing Received"), ("partial", "Partly Received"), ("full", "Fully Received")],
        string="Receipt", compute="_compute_received")
    port_of_loading = fields.Char("Port of Loading", compute="_compute_order_terms")
    incoterm_names = fields.Char("Incoterms", compute="_compute_order_terms")
    payment_term_names = fields.Char("Payment Terms", compute="_compute_order_terms")
    order_names = fields.Char("Orders", compute="_compute_order_names")
    order_count = fields.Integer("Orders in it", compute="_compute_order_names")

    @api.depends("line_ids.volume", "capacity")
    def _compute_volume(self):
        for container in self:
            used = sum(container.line_ids.mapped("volume"))
            container.used_volume = used
            container.free_volume = container.capacity - used
            container.fill_percent = used / container.capacity * 100 if container.capacity else 0.0

    @api.depends("line_ids.qty", "line_ids.received_qty")
    def _compute_received(self):
        for container in self:
            loaded = sum(container.line_ids.mapped("qty"))
            received = sum(container.line_ids.mapped("received_qty"))
            container.received_percent = received / loaded * 100 if loaded else 0.0
            if not loaded or not received:
                container.receipt_state = "none"
            elif float_compare(received, loaded, precision_digits=4) >= 0:
                container.receipt_state = "full"
            else:
                container.receipt_state = "partial"

    @api.depends("line_ids.order_id.port_of_loading", "line_ids.order_id.incoterm_id",
                 "line_ids.order_id.payment_term_id")
    def _compute_order_terms(self):
        def names(values):
            return ", ".join(dict.fromkeys(v for v in values if v))
        for container in self:
            orders = container.line_ids.order_id.sorted("name")
            container.port_of_loading = names(orders.mapped("port_of_loading"))
            container.incoterm_names = names(orders.mapped("incoterm_id.code"))
            container.payment_term_names = names(orders.mapped("payment_term_id.name"))

    @api.depends("line_ids.order_id")
    def _compute_order_names(self):
        for container in self:
            orders = container.line_ids.order_id.sorted("name")
            container.order_names = ", ".join(orders.mapped("name"))
            container.order_count = len(orders)

    def _compute_volume_uom_name(self):
        name = self.env["product.template"]._get_volume_uom_name_from_ir_config_parameter()
        for container in self:
            container.volume_uom_name = name

    @api.constrains("capacity")
    def _check_capacity(self):
        for container in self:
            if container.capacity <= 0:
                raise ValidationError(_("The capacity of a container must be more than zero."))
            if (not container.sudo().allow_overfill
                    and float_compare(container.used_volume, container.capacity, precision_digits=4) > 0):
                raise ValidationError(_(
                    "%(container)s already holds %(used)s. The capacity cannot be lower than that.",
                    container=container.name, used=container.used_volume))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("plan.container") or "New"
        return super().create(vals_list)

    # ---- automatic planning ----------------------------------------------------------------

    def _load_lines(self, purchase_lines):
        """Put as much as fits of `purchase_lines` (oldest first) in this open container."""
        self.ensure_one()
        from .fill_logic import plan_fill
        specs = [{
            "key": pol.id,
            "unplanned": pol.container_unplanned_qty,
            "unit_volume": pol.container_unit_volume,
            "split_type": pol.product_id.product_tmpl_id.container_split,
            "pack_size": pol.product_id.product_tmpl_id.container_pack_size,
            "rounding": pol.product_uom_id.rounding or 0.01,
        } for pol in purchase_lines]
        result = plan_fill(self.free_volume, specs)
        loaded = False
        for pol in purchase_lines:
            qty = result[pol.id][0]
            if qty <= EPS:
                continue
            existing = self.line_ids.filtered(lambda l: l.purchase_line_id == pol)[:1]
            if existing:
                existing.qty += qty
            else:
                self.env["plan.container.line"].create({"container_id": self.id, "purchase_line_id": pol.id, "qty": qty})
            loaded = True
        if self.free_volume <= EPS:
            self.state = "full"
        return loaded

    @api.model
    def _plan_lines(self, purchase_lines, capacity=None, use_open=True, only_containers=None):
        """Fill the open containers with the lines, oldest order first, and create new containers when they are
        full. Returns a dict: touched, created, stuck (lines that cannot go in an empty container), no_volume."""
        far = datetime.max
        lines = purchase_lines.filtered(
            lambda l: not l.display_type and l.product_id.type == "consu" and l.order_id.state in ("purchase", "done")
        ).sorted(key=lambda l: (l.order_id.date_order or far, l.order_id.id, l.sequence, l.id))
        no_volume = lines.filtered(lambda l: l.container_unit_volume <= EPS)
        lines -= no_volume
        company = lines.company_id[:1] or self.env.company
        touched = created = self.browse()
        stuck = self.env["purchase.order.line"]

        def todo():
            return lines.filtered(lambda l: l.container_unplanned_qty > EPS)

        if only_containers is not None:
            open_containers = only_containers.filtered(lambda c: c.state == "open").sorted("id")
        elif use_open:
            open_containers = self.search([("state", "=", "open"), ("company_id", "=", company.id)], order="id")
        else:
            open_containers = self.browse()
        for container in open_containers:
            if not todo():
                break
            if container.free_volume > EPS and container._load_lines(todo()):
                touched |= container
        while todo():
            container = self.create({"company_id": company.id, "capacity": capacity or company.container_capacity})
            if not container._load_lines(todo()):
                container.unlink()
                stuck = todo()
                break
            created |= container
            touched |= container
        return {"touched": touched, "created": created, "stuck": stuck, "no_volume": no_volume}

    @api.model
    def _plan_message(self, result):
        parts = []
        if result["touched"]:
            parts.append(_("Packed in %(names)s.", names=", ".join(result["touched"].sorted("name").mapped("name"))))
            if result["created"]:
                parts.append(_("%s new container(s) created.", len(result["created"])))
        else:
            parts.append(_("Nothing to load."))
        def short(names, limit=3):
            names = list(dict.fromkeys(names))
            return ", ".join(names[:limit]) + (" ..." if len(names) > limit else "")

        if result["stuck"]:
            parts.append(_("Too big for an empty container: %s.", short(
                result["stuck"].mapped(lambda l: "%s / %s" % (l.order_id.name, l.product_id.name)))))
        if result["no_volume"]:
            parts.append(_("%(n)s line(s) not packed because the product has no volume (%(names)s).",
                           n=len(result["no_volume"]), names=short(result["no_volume"].mapped("product_id.name"))))
        return " ".join(parts)

    @api.model
    def _open_action(self, containers):
        """Open one container as a form, several as a list; nothing to open means a reload."""
        if not containers:
            return {"type": "ir.actions.client", "tag": "soft_reload"}
        action = {"type": "ir.actions.act_window", "res_model": "plan.container", "name": _("Containers")}
        if len(containers) == 1:
            return dict(action, view_mode="form", views=[(False, "form")], res_id=containers.id)
        return dict(action, view_mode="list,form", views=[(False, "list"), (False, "form")],
                    domain=[("id", "in", containers.ids)])

    def _notify_plan(self, result, next_action=None):
        bad = bool(result["stuck"] or result["no_volume"])
        return {
            "type": "ir.actions.client", "tag": "display_notification",
            "params": {
                "title": _("Container Plan"), "message": self._plan_message(result),
                "type": "warning" if bad else "success", "sticky": bad,
                "next": next_action or {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    def action_plan_all(self):
        """Plan every open line of the confirmed orders of the company (a list button, so it may get ids)."""
        lines = self.env["purchase.order.line"].search([
            ("order_id.state", "in", ("purchase", "done")), ("order_id.company_id", "=", self.env.company.id),
            ("display_type", "=", False), ("product_id.type", "=", "consu"),
            ("container_unplanned_qty", ">", EPS)])
        return self._notify_plan(self._plan_lines(lines))

    # ---- buttons -------------------------------------------------------------------------

    def action_fill(self):
        self.ensure_one()
        if self.state != "open":
            raise UserError(_("Only an open container can be filled."))
        wizard = self.env["plan.container.fill"].create({"container_id": self.id})
        return {
            "type": "ir.actions.act_window",
            "name": _("Fill Container %s", self.name),
            "res_model": "plan.container.fill",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
            "context": {"dialog_size": "extra-large"},
        }

    def action_mark_full(self):
        self.filtered(lambda c: c.state == "open").write({"state": "full"})

    def action_reopen(self):
        self.filtered(lambda c: c.state == "full").write({"state": "open"})


class PlanContainerLine(models.Model):
    _name = "plan.container.line"
    _description = "Container Line"
    _order = "container_id, id"

    container_id = fields.Many2one("plan.container", required=True, ondelete="cascade", index=True)
    purchase_line_id = fields.Many2one("purchase.order.line", string="Purchase Line", required=True,
                                       ondelete="restrict", index=True)
    order_id = fields.Many2one("purchase.order", related="purchase_line_id.order_id", store=True, string="Purchase Order")
    batch_code = fields.Char(related="order_id.batch_code", string="Batch Code")
    partner_id = fields.Many2one(related="order_id.partner_id", string="Vendor")
    payment_term_id = fields.Many2one(related="order_id.payment_term_id", string="Payment Terms")
    incoterm_id = fields.Many2one(related="order_id.incoterm_id", string="Incoterms")
    port_of_loading = fields.Char(related="order_id.port_of_loading", string="Port of Loading")
    product_id = fields.Many2one(related="purchase_line_id.product_id", store=True)
    uom_id = fields.Many2one(related="purchase_line_id.product_uom_id", string="Unit")
    qty = fields.Float("Loaded", required=True, digits="Product Unit")
    unit_volume = fields.Float("Unit Volume", compute="_compute_volume", store=True, digits=(16, 6))
    volume = fields.Float("Volume", compute="_compute_volume", store=True, digits=(16, 4))
    state = fields.Selection(related="container_id.state", store=True)
    received_qty = fields.Float(
        "Received", compute="_compute_received_qty", digits="Product Unit",
        help="What the warehouse has received of the order line is given to its containers in order, "
             "the oldest container first.")

    @api.depends("qty", "purchase_line_id.qty_received", "purchase_line_id.container_line_ids.qty")
    def _compute_received_qty(self):
        for line in self:
            pool = line.purchase_line_id.qty_received
            for other in line.purchase_line_id.container_line_ids.sorted(lambda l: (l.container_id.id, l.id or 0)):
                take = max(min(other.qty, pool), 0.0)
                pool -= take
                if other.id == line.id or (not line.id and other == line):
                    line.received_qty = take
                    break
            else:
                line.received_qty = 0.0

    @api.depends("qty", "purchase_line_id.container_unit_volume")
    def _compute_volume(self):
        for line in self:
            line.unit_volume = line.purchase_line_id.container_unit_volume
            line.volume = line.qty * line.unit_volume

    @api.constrains("qty", "purchase_line_id")
    def _check_qty(self):
        for line in self:
            if line.qty <= 0:
                raise ValidationError(_("The loaded quantity must be more than zero."))
            pol = line.purchase_line_id
            total = sum(pol.container_line_ids.mapped("qty"))
            if float_compare(total, pol.product_qty, precision_rounding=pol.product_uom_id.rounding or 0.01) > 0:
                raise ValidationError(_(
                    "%(order)s / %(product)s: %(loaded)s is loaded in containers but only %(ordered)s was ordered.",
                    order=pol.order_id.name, product=pol.product_id.display_name, loaded=total, ordered=pol.product_qty))

    @api.constrains("volume", "container_id")
    def _check_capacity(self):
        for container in self.container_id:
            if container.sudo().allow_overfill:
                continue
            if float_compare(container.used_volume, container.capacity, precision_digits=4) > 0:
                raise ValidationError(_(
                    "%(container)s holds %(capacity)s. The lines would use %(used)s. "
                    "Load less, or ask a purchase manager to allow an over-fill.",
                    container=container.name, capacity=container.capacity, used=container.used_volume))

    def _check_open(self):
        if self.env.context.get("container_unload"):
            return
        if any(line.container_id.state != "open" for line in self):
            raise UserError(_("The lines of a container can only be changed while it is Open."))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._check_open()
        return lines

    def write(self, vals):
        self._check_open()
        return super().write(vals)

    def unlink(self):
        self._check_open()
        return super().unlink()
