from odoo import api, fields, models

NBSP = "\u00a0"


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    unit_cbm = fields.Float(
        "Unit CBM", compute="_compute_unit_cbm", digits=(16, 6),
        help="Volume of one unit of the line, taken from the product (in the unit of the line).")
    total_cbm = fields.Float("Total CBM", compute="_compute_total_cbm", digits=(16, 4), help="Unit CBM x Quantity.")
    ean_code = fields.Char("EAN", related="product_id.ean_code")
    kit_parent_id = fields.Many2one(
        "purchase.order.line", string="Kit Line", ondelete="cascade", index=True, copy=False,
        help="Set on the note lines that list the components of a kit line.")
    is_kit_note = fields.Boolean(copy=True, help="This line only shows a component of the kit line above it.")
    kit_line_ids = fields.One2many("purchase.order.kit.line", "line_id", string="Kit Components", readonly=True)

    @api.depends("product_id.volume", "product_id.uom_id", "product_uom_id")
    def _compute_unit_cbm(self):
        for line in self:
            product = line.product_id
            if product and line.product_uom_id:
                factor = line.product_uom_id._compute_quantity(1.0, product.uom_id, round=False)
                line.unit_cbm = product.volume * factor
            else:
                line.unit_cbm = 0.0

    @api.depends("unit_cbm", "product_qty", "display_type")
    def _compute_total_cbm(self):
        for line in self:
            line.total_cbm = 0.0 if line.display_type else line.unit_cbm * line.product_qty

    # ---- kit components (a copy of the kit at order time, read only) ---------------------------

    def _kit_components(self):
        """The components of the kit on this line as a list of (product, unit, quantity); empty when it is no kit.
        It also works on lines that are not saved yet."""
        self.ensure_one()
        product = self.product_id
        if not product or self.display_type or self.is_kit_note or not self.product_qty:
            return []
        uom = self.product_uom_id or product.uom_id
        company = self.company_id or self.order_id.company_id or self.env.company
        bom = self.env["mrp.bom"].sudo()._bom_find(product, company_id=company.id, bom_type="phantom").get(product)
        if not bom:
            return []
        qty_in_product_uom = uom._compute_quantity(self.product_qty, product.uom_id)
        _boms, parts = bom.explode(product, qty_in_product_uom)
        totals = {}
        for bom_line, data in parts:
            key = (bom_line.product_id, bom_line.product_uom_id)
            totals[key] = totals.get(key, 0.0) + data["qty"]
        return [(product_, uom, qty) for (product_, uom), qty in totals.items()]

    def _kit_note_text(self, product, uom, qty):
        """One readable line for a component: SKU, name, EAN, quantity and CBM."""
        factor = uom._compute_quantity(1.0, product.uom_id, round=False) if uom else 1.0
        unit_cbm = product.volume * factor
        gap = NBSP * 6
        uom_label = self.env.user.has_group("uom.group_uom") and uom
        return (NBSP * 32 + "\u21b3" + NBSP * 3 + "KIT PART" + NBSP * 3 + "\u00b7" + NBSP * 3
                + ("[%s] " % product.default_code if product.default_code else "") + product.name
                + " " + gap + "|" + gap + "EAN %s" % (product.ean_code or "-")
                + gap + "|" + gap + "Qty %s%s" % (("%.2f" % qty).rstrip("0").rstrip("."), " %s" % uom.name if uom_label else "")
                + gap + "|" + gap + "Unit CBM %.2f" % unit_cbm
                + gap + "|" + gap + "Total CBM %.2f" % (unit_cbm * qty))

    def _sync_kit_lines(self):
        """Rebuild the read-only components of the kit lines and the note lines that show them under the kit."""
        Kit = self.env["purchase.order.kit.line"].sudo()
        orders = self.env["purchase.order"]
        for line in self.exists().filtered(lambda l: not l.display_type and not l.is_kit_note):
            vals_list = [{"line_id": line.id, "sequence": index, "product_id": product.id, "uom_id": uom.id, "qty": qty}
                         for index, (product, uom, qty) in enumerate(line._kit_components(), start=1)]
            line.kit_line_ids.sudo().unlink()
            if vals_list:
                Kit.create(vals_list)
            line._sync_kit_notes()
            orders |= line.order_id
        for order in orders:
            order._resequence_for_kit_notes()

    def _sync_kit_notes(self):
        """Show the components of a kit as read-only note lines right under the kit line."""
        self.ensure_one()
        Line = self.env["purchase.order.line"].sudo().with_context(kit_note_sync=True)
        Line.search([("kit_parent_id", "=", self.id)]).unlink()
        if not self.kit_line_ids or not self.order_id:
            return
        Line.create([{
            "order_id": self.order_id.id,
            "display_type": "line_note",
            "is_kit_note": True,
            "kit_parent_id": self.id,
            "product_qty": 0.0,
            "sequence": self.sequence,
            "name": self._kit_note_text(kit.product_id, kit.uom_id, kit.qty),
        } for kit in self.kit_line_ids])

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("kit_note_sync"):
            # the notes shown while editing the form are only a preview, they are rebuilt when the order is saved
            vals_list = [vals for vals in vals_list if not vals.get("is_kit_note")]
        lines = super().create(vals_list)
        lines._sync_kit_lines()
        return lines

    def write(self, vals):
        res = super().write(vals)
        if {"product_id", "product_qty", "product_uom_id"} & set(vals):
            self._sync_kit_lines()
        return res


class PurchaseOrderKitLine(models.Model):
    _name = "purchase.order.kit.line"
    _description = "Kit Component of a Purchase Order Line"
    _order = "line_id, sequence, id"

    line_id = fields.Many2one("purchase.order.line", required=True, ondelete="cascade", index=True)
    order_id = fields.Many2one("purchase.order", related="line_id.order_id", store=True, index=True)
    sequence = fields.Integer(default=1)
    product_id = fields.Many2one("product.product", string="Component", required=True, ondelete="restrict")
    default_code = fields.Char("SKU", related="product_id.default_code")
    ean_code = fields.Char("EAN", related="product_id.ean_code")
    uom_id = fields.Many2one("uom.uom", string="Unit")
    qty = fields.Float("Quantity", digits="Product Unit")
    unit_cbm = fields.Float("Unit CBM", compute="_compute_cbm", digits=(16, 6))
    total_cbm = fields.Float("Total CBM", compute="_compute_cbm", digits=(16, 4))

    @api.depends("product_id.volume", "product_id.uom_id", "uom_id", "qty")
    def _compute_cbm(self):
        for kit in self:
            product = kit.product_id
            factor = kit.uom_id._compute_quantity(1.0, product.uom_id, round=False) if kit.uom_id else 1.0
            kit.unit_cbm = product.volume * factor
            kit.total_cbm = kit.unit_cbm * kit.qty
