from odoo.tests import Form, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestKitVolume(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Product = cls.env["product.product"]
        cls.unit = cls.env.ref("uom.product_uom_unit")
        cls.dozen = cls.env.ref("uom.product_uom_dozen")
        cls.pillow = Product.create({"name": "Pillow", "volume": 0.02, "weight": 0.5})
        cls.spread = Product.create({"name": "Bedspread", "volume": 0.05, "weight": 1.2})
        cls.cover = Product.create({"name": "Cushion cover", "volume": 0.01, "weight": 0.1})
        cls.kit = Product.create({"name": "Bedding Set", "volume": 9.0, "weight": 9.0})

    def _bom(self, product, lines, qty=1.0, bom_type="phantom", uom=None):
        return self.env["mrp.bom"].create({
            "product_tmpl_id": product.product_tmpl_id.id,
            "product_id": False,
            "product_qty": qty,
            "product_uom_id": (uom or self.unit).id,
            "type": bom_type,
            "bom_line_ids": [
                (0, 0, {"product_id": l[0].id, "product_qty": l[1], **({"product_uom_id": l[2].id} if len(l) > 2 else {})})
                for l in lines],
        })

    def test_simple_kit_with_quantities(self):
        self._bom(self.kit, [(self.pillow, 2), (self.spread, 1), (self.cover, 4)])
        self.assertAlmostEqual(self.kit.volume, 0.04 + 0.05 + 0.04)
        self.assertAlmostEqual(self.kit.weight, 1.0 + 1.2 + 0.4)
        self.assertAlmostEqual(self.kit.product_tmpl_id.volume, 0.13)

    def test_unit_of_measure_is_converted(self):
        self._bom(self.kit, [(self.cover, 1, self.dozen)])
        self.assertAlmostEqual(self.kit.volume, 0.12)

    def test_bom_that_makes_two_kits(self):
        self._bom(self.kit, [(self.pillow, 2), (self.spread, 2)], qty=2)
        self.assertAlmostEqual(self.kit.volume, 0.07)

    def test_kit_inside_a_kit(self):
        inner = self.env["product.product"].create({"name": "Pair of pillows"})
        self._bom(inner, [(self.pillow, 2)])
        self._bom(self.kit, [(inner, 2), (self.spread, 1)])
        self.assertAlmostEqual(inner.volume, 0.04)
        self.assertAlmostEqual(self.kit.volume, 0.08 + 0.05)

    def test_updates_when_component_or_line_changes(self):
        bom = self._bom(self.kit, [(self.pillow, 1), (self.spread, 1)])
        self.assertAlmostEqual(self.kit.volume, 0.07)
        self.pillow.volume = 0.03
        self.assertAlmostEqual(self.kit.volume, 0.08)
        bom.bom_line_ids.filtered(lambda l: l.product_id == self.spread).product_qty = 2
        self.assertAlmostEqual(self.kit.volume, 0.13)
        bom.bom_line_ids.filtered(lambda l: l.product_id == self.spread).unlink()
        self.assertAlmostEqual(self.kit.volume, 0.03)

    def test_archived_component_is_skipped(self):
        self._bom(self.kit, [(self.pillow, 1), (self.spread, 1)])
        self.spread.active = False
        self.assertAlmostEqual(self.kit.volume, 0.02)

    def test_kit_without_components_keeps_manual_value(self):
        self._bom(self.kit, [])
        self.assertEqual(self.kit.volume, 9.0)

    def test_normal_product_keeps_manual_value(self):
        self.assertEqual(self.pillow.volume, 0.02)
        self.pillow.volume = 0.04
        self.assertEqual(self.pillow.volume, 0.04)
        self.assertFalse(self.pillow.is_kit_dimensions)

    def test_bom_no_longer_a_kit_makes_volume_editable(self):
        bom = self._bom(self.kit, [(self.pillow, 1)])
        self.assertTrue(self.kit.is_kit_dimensions)
        self.env.flush_all()
        bom.type = "normal"
        self.assertFalse(self.kit.is_kit_dimensions)
        self.assertAlmostEqual(self.kit.volume, 0.02)  # last value stays
        self.kit.volume = 0.5
        self.assertEqual(self.kit.volume, 0.5)

    def test_normal_bom_is_ignored(self):
        self._bom(self.kit, [(self.pillow, 1)], bom_type="normal")
        self.assertEqual(self.kit.volume, 9.0)

    def test_variant_bom_only_for_that_variant(self):
        attribute = self.env["product.attribute"].create({"name": "Size", "value_ids": [(0, 0, {"name": "S"}), (0, 0, {"name": "L"})]})
        template = self.env["product.template"].create({
            "name": "Throw", "attribute_line_ids": [(0, 0, {"attribute_id": attribute.id, "value_ids": [(6, 0, attribute.value_ids.ids)]})]})
        small, large = template.product_variant_ids
        self.env["mrp.bom"].create({
            "product_tmpl_id": template.id, "product_id": small.id, "type": "phantom", "product_qty": 1,
            "bom_line_ids": [(0, 0, {"product_id": self.pillow.id, "product_qty": 1})]})
        self.assertAlmostEqual(small.volume, 0.02)
        self.assertEqual(large.volume, 0)

    def test_form_field_is_read_only_flag(self):
        self._bom(self.kit, [(self.pillow, 1)])
        self.assertTrue(self.kit.product_tmpl_id.is_kit_dimensions)
