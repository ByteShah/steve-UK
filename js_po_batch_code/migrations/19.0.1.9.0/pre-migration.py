def migrate(cr, version):
    cr.execute("ALTER TABLE purchase_order_line ADD COLUMN IF NOT EXISTS is_kit_note boolean")
    # a database coming from an older version has no kit_parent_id column yet: there are no kit notes to mark
    cr.execute("""
        SELECT 1 FROM information_schema.columns
         WHERE table_name = 'purchase_order_line' AND column_name = 'kit_parent_id'
    """)
    if cr.fetchone():
        cr.execute("UPDATE purchase_order_line SET is_kit_note = TRUE WHERE kit_parent_id IS NOT NULL")
