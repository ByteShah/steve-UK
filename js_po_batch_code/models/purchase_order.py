import re

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    batch_code = fields.Char(
        string="Batch Code", compute="_compute_batch_code", store=True, readonly=True, copy=False, index=True,
        help="Order No / Supplier short name / Week / Year. It follows changes until the order is confirmed.")

    port_of_loading = fields.Char("Port of Loading", tracking=True, copy=True,
                                  help="Port where the goods are loaded, as written on the purchase order.")
    total_cbm = fields.Float("Total CBM", compute="_compute_total_cbm", digits=(16, 4),
                             help="Sum of Total CBM of the lines (volume of the whole order).")

    kit_line_ids = fields.One2many("purchase.order.kit.line", "order_id", string="Kit Components", readonly=True)

    @api.depends("order_line.total_cbm")
    def _compute_total_cbm(self):
        for order in self:
            order.total_cbm = sum(order.order_line.mapped("total_cbm"))

    @api.depends("name", "partner_id.short_name", "partner_id.commercial_partner_id.short_name",
                 "date_planned", "date_order", "state")
    def _compute_batch_code(self):
        for order in self:
            if order.state in ("purchase", "done", "cancel") and order.batch_code:
                order.batch_code = order.batch_code
                continue
            order.batch_code = order._get_batch_code()

    def _resequence_for_kit_notes(self):
        """Give the lines clear sequence numbers so that the kit notes always come right under their kit line."""
        self.ensure_one()
        main = self.order_line.filtered(lambda l: not l.is_kit_note).sorted(lambda l: (l.sequence, l.id))
        notes = self.order_line.filtered("is_kit_note")
        for index, line in enumerate(main, start=1):
            wanted = index * 100
            if line.sequence != wanted:
                line.sudo().write({"sequence": wanted})
            for offset, note in enumerate(notes.filtered(lambda n: n.kit_parent_id == line).sorted("id"), start=1):
                if note.sequence != wanted + offset:
                    note.sudo().write({"sequence": wanted + offset})

    @api.onchange("order_line")
    def _onchange_order_line_kit_notes(self):
        """Show the kit components under a kit line at once, before the order is saved, and remove them with the kit."""
        lines = self.order_line
        has_notes = any(lines.mapped("is_kit_note"))
        if not has_notes and not any(line.product_id and line._kit_components() for line in lines if not line.display_type):
            return
        others = lines.filtered(lambda l: not l.is_kit_note)
        # a line just added keeps the default sequence 10 and must go to the end, behind the lines already numbered
        ordered = sorted(others, key=lambda l: (not l._origin and l.sequence == 10, l.sequence))
        Line = self.env["purchase.order.line"]
        wanted = []
        for index, line in enumerate(ordered, start=1):
            line.sequence = index * 100
            if line.display_type or not line.product_id:
                continue
            for offset, (product, uom, qty) in enumerate(line._kit_components(), start=1):
                wanted.append({
                    "display_type": "line_note", "is_kit_note": True, "product_qty": 0.0,
                    "sequence": index * 100 + offset,
                    "name": line._kit_note_text(product, uom, qty),
                })
        # the notes already on the screen are reused, so they keep their place under the kit line
        existing = lines.filtered("is_kit_note")
        keep = Line
        for position, vals in enumerate(wanted):
            if position < len(existing):
                existing[position].update(vals)
                keep |= existing[position]
            else:
                keep |= Line.new(vals)
        self.order_line = others | keep

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        orders._rebuild_kit_notes()
        return orders

    def write(self, vals):
        res = super().write(vals)
        if "order_line" in vals:
            self._rebuild_kit_notes()
        return res

    def _rebuild_kit_notes(self):
        for order in self:
            for line in order.order_line.filtered("kit_line_ids"):
                line._sync_kit_notes()
            if order.order_line.filtered("is_kit_note"):
                order._resequence_for_kit_notes()

    def action_create_invoice(self):
        res = super().action_create_invoice()
        notes = self.env["account.move.line"].search([
            ("move_id", "in", self.invoice_ids.filtered(lambda m: m.state == "draft").ids),
            ("purchase_line_id.is_kit_note", "=", True)])
        notes.unlink()
        return res

    def _check_sku_and_ean(self, action=None):
        """A goods product needs an SKU and an EAN before the order is confirmed (its kit components too)."""
        missing = {}
        for line in self.order_line.filtered(lambda l: not l.display_type and l.product_id):
            products = line.product_id | line.kit_line_ids.product_id
            for product in products.filtered(lambda p: p.type == "consu"):
                lacks = [label for label, value in ((_("SKU"), product.default_code), (_("EAN"), product.ean_code))
                         if not value]
                if lacks:
                    missing.setdefault(product, (line.order_id, lacks))
        if missing:
            rows = "\n".join("- %s: %s" % (product.display_name, ", ".join(lacks))
                             for product, (_order, lacks) in missing.items())
            raise UserError(_(
                "%(action)s until every product has an SKU and an EAN number. Missing:\n%(rows)s",
                action=action or _("The order cannot be confirmed"), rows=rows))

    def button_confirm(self):
        if not self.env.context.get("skip_ean_sku_check"):
            self.filtered(lambda o: o.state in ("draft", "sent", "to approve"))._check_sku_and_ean()
        return super().button_confirm()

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
