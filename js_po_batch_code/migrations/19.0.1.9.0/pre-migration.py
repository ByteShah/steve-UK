def migrate(cr, version):
    cr.execute("ALTER TABLE purchase_order_line ADD COLUMN IF NOT EXISTS is_kit_note boolean")
    cr.execute("UPDATE purchase_order_line SET is_kit_note = TRUE WHERE kit_parent_id IS NOT NULL")
