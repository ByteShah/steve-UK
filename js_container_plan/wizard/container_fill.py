from datetime import datetime

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

from ..models.fill_logic import EPS, NO_ROOM, NO_SPLIT, NO_VOLUME, PARTIAL, WHOLE, plan_fill


class PlanContainerFill(models.TransientModel):
    _name = "plan.container.fill"
    _description = "Fill a container"

    container_id = fields.Many2one("plan.container", required=True, readonly=True, ondelete="cascade")
    capacity = fields.Float(related="container_id.capacity", digits=(16, 4))
    free_volume = fields.Float("Free Now", related="container_id.free_volume", digits=(16, 4))
    volume_uom_name = fields.Char(related="container_id.volume_uom_name")
    new_volume = fields.Float("To Load", compute="_compute_new_volume", digits=(16, 4))
    left_volume = fields.Float("Left After", compute="_compute_new_volume", digits=(16, 4))
    line_ids = fields.One2many("plan.container.fill.line", "wizard_id", string="Open Purchase Lines")
    no_volume_count = fields.Integer(
        "Lines without Volume", readonly=True,
        help="Open lines that are not listed because their product has no volume.")

    @api.depends("line_ids.volume", "free_volume")
    def _compute_new_volume(self):
        for wizard in self:
            wizard.new_volume = sum(wizard.line_ids.mapped("volume"))
            wizard.left_volume = wizard.free_volume - wizard.new_volume

    @api.model
    def _candidate_lines(self, container):
        """Open lines of confirmed orders that are not fully in containers, oldest order first."""
        lines = self.env["purchase.order.line"].search([
            ("order_id.state", "=", "purchase"),
            ("order_id.company_id", "=", container.company_id.id),
            ("display_type", "=", False),
            ("product_id.type", "=", "consu"),
        ])
        lines = lines.filtered(lambda l: l.container_unplanned_qty > EPS)
        far = datetime.max
        return lines.sorted(key=lambda l: (l.order_id.date_order or far, l.order_id.id, l.sequence, l.id))

    def _proposal(self, container, purchase_lines):
        free = container.free_volume
        return plan_fill(free, [{
            "key": pol.id,
            "unplanned": pol.container_unplanned_qty,
            "unit_volume": pol.container_unit_volume,
            "split_type": pol.product_id.product_tmpl_id.container_split,
            "pack_size": pol.product_id.product_tmpl_id.container_pack_size,
            "rounding": pol.product_uom_id.rounding or 0.01,
        } for pol in purchase_lines])

    @api.model_create_multi
    def create(self, vals_list):
        wizards = super().create(vals_list)
        for wizard in wizards:
            if not wizard.line_ids:
                wizard._load_lines()
        return wizards

    def _load_lines(self):
        self.ensure_one()
        container = self.container_id
        purchase_lines = self._candidate_lines(container)
        with_volume = purchase_lines.filtered(lambda l: l.container_unit_volume > EPS)
        self.no_volume_count = len(purchase_lines) - len(with_volume)
        purchase_lines = with_volume
        proposal = self._proposal(container, purchase_lines)
        self.env["plan.container.fill.line"].create([{
            "wizard_id": self.id,
            "purchase_line_id": pol.id,
            "qty": proposal[pol.id][0],
            "klass": proposal[pol.id][1],
        } for pol in purchase_lines])

    def action_propose(self):
        """Go back to the automatic proposal."""
        self.ensure_one()
        purchase_lines = self.line_ids.purchase_line_id
        proposal = self._proposal(self.container_id, purchase_lines)
        for line in self.line_ids:
            qty, klass = proposal[line.purchase_line_id.id]
            line.write({"qty": qty, "klass": klass})
        return self._reopen()

    def _reopen(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Fill Container %s", self.container_id.name),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "context": {"dialog_size": "extra-large"},
        }

    def action_confirm(self):
        self.ensure_one()
        container = self.container_id
        if container.state != "open":
            raise UserError(_("Only an open container can be filled."))
        chosen = self.line_ids.filtered(lambda l: l.qty > EPS)
        if not chosen:
            raise UserError(_("Enter a quantity for at least one line."))
        for line in chosen:
            pol = line.purchase_line_id
            if float_compare(line.qty, pol.container_unplanned_qty, precision_rounding=pol.product_uom_id.rounding or 0.01) > 0:
                raise UserError(_(
                    "%(order)s / %(product)s: only %(left)s is still free to load.",
                    order=pol.order_id.name, product=pol.product_id.display_name, left=pol.container_unplanned_qty))
            if pol.container_unit_volume <= EPS:
                raise UserError(_("%s has no volume. Enter its volume on the product first.", pol.product_id.display_name))
            existing = container.line_ids.filtered(lambda l: l.purchase_line_id == pol)[:1]
            if existing:
                existing.qty += line.qty
            else:
                self.env["plan.container.line"].create({
                    "container_id": container.id, "purchase_line_id": pol.id, "qty": line.qty})
        if container.free_volume <= EPS:
            container.state = "full"
        return {"type": "ir.actions.act_window_close"}


class PlanContainerFillLine(models.TransientModel):
    _name = "plan.container.fill.line"
    _description = "Line of the fill container screen"
    _order = "id"

    wizard_id = fields.Many2one("plan.container.fill", required=True, ondelete="cascade")
    purchase_line_id = fields.Many2one("purchase.order.line", required=True, readonly=True, ondelete="cascade")
    order_id = fields.Many2one(related="purchase_line_id.order_id", string="Purchase Order")
    batch_code = fields.Char(related="order_id.batch_code")
    date_order = fields.Datetime(related="order_id.date_order", string="Order Date")
    product_id = fields.Many2one(related="purchase_line_id.product_id")
    uom_id = fields.Many2one(related="purchase_line_id.product_uom_id", string="Unit")
    ordered_qty = fields.Float("Ordered", related="purchase_line_id.product_qty", digits="Product Unit")
    unplanned_qty = fields.Float("Not in a Container", related="purchase_line_id.container_unplanned_qty", digits="Product Unit")
    unit_volume = fields.Float("Unit Volume", related="purchase_line_id.container_unit_volume", digits=(16, 6))
    qty = fields.Float("Load Now", digits="Product Unit")
    volume = fields.Float("Volume", compute="_compute_volume", digits=(16, 4))
    klass = fields.Selection(
        [(WHOLE, "Fits whole"), (PARTIAL, "Partly"), (NO_ROOM, "No room"),
         (NO_SPLIT, "Does not fit, not splittable"), (NO_VOLUME, "No volume")],
        string="Proposal", readonly=True)

    @api.depends("qty", "unit_volume")
    def _compute_volume(self):
        for line in self:
            line.volume = line.qty * line.unit_volume
