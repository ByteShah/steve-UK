def migrate(cr, version):
    """Version 19.0.1.6.0 replaced the whole purchase order print and made it landscape. Remove that layout
    before the views are loaded again, otherwise the batch code and CBM additions cannot find their place in the print."""
    cr.execute("""
        SELECT res_id FROM ir_model_data
         WHERE module = 'js_po_batch_code' AND name = 'report_purchaseorder_sheet' AND model = 'ir.ui.view'
    """)
    view_ids = [row[0] for row in cr.fetchall()]
    if view_ids:
        cr.execute("DELETE FROM ir_ui_view WHERE id = ANY(%s)", (view_ids,))
        cr.execute("DELETE FROM ir_model_data WHERE module = 'js_po_batch_code' AND name = 'report_purchaseorder_sheet'")
    cr.execute("""
        SELECT res_id FROM ir_model_data
         WHERE module = 'js_po_batch_code' AND name = 'paperformat_po_landscape' AND model = 'report.paperformat'
    """)
    formats = [row[0] for row in cr.fetchall()]
    if formats:
        cr.execute("UPDATE ir_act_report_xml SET paperformat_id = NULL WHERE paperformat_id = ANY(%s)", (formats,))
        cr.execute("DELETE FROM report_paperformat WHERE id = ANY(%s)", (formats,))
        cr.execute("DELETE FROM ir_model_data WHERE module = 'js_po_batch_code' AND name = 'paperformat_po_landscape'")
    # the removed fields of that version (Max CBM, Required Week / Year) are dropped by the upgrade itself
