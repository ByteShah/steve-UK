{
    "name": "Purchase Order Batch Code",
    "summary": "Batch code on every purchase order: Order No / Supplier short name / Week / Year.",
    "description": """
* Supplier Short Name on the contact: two words give the two initials (Maitrik Dave = MD), one word gives its
  first two letters (Maitrik = MA). Company endings such as Ltd are ignored. It can be edited.
* Batch Code on the purchase order, for example 00021/ZS/04/27 = order number / supplier short name /
  week of the year / year (from the Expected Arrival date, or the Order Deadline when there is none).
* The code follows changes until the order is confirmed and is fixed after that.
* Each order line shows the EAN of its product, Unit CBM (product volume) and Total CBM = Unit CBM x Quantity.
* A kit product (Bill of Materials of type Kit) shows its components under the line, read only, on the form and in the print,
  with SKU, EAN, quantity, Unit CBM and Total CBM.
* Payment Terms and Incoterms sit at the top of the order, with a free-text Port of Loading. They are also shown on the
  receipts and on the containers of the order.
* An order cannot be confirmed while a goods product (or a kit component) has no SKU or no EAN number.
* Shown on the order form, the list and printed on the purchase order as text and barcode.
""",
    "version": "19.0.1.10.1",
    "category": "Inventory/Purchase",
    "author": "Jaimin Shah",
    "license": "LGPL-3",
    "depends": ["purchase_stock", "mrp", "js_product_sku"],
    "post_init_hook": "post_init_hook",
    "data": [
        "security/ir.model.access.csv",
        "data/purchase_terms_data.xml",
        "views/res_partner_views.xml",
        "views/purchase_views.xml",
        "views/stock_picking_views.xml",
        "views/purchase_report.xml",
    ],
}
