{
    "name": "Purchase Order Batch Code",
    "summary": "Batch code on every purchase order: Order No / Supplier short name / Week / Year.",
    "description": """
* Supplier Short Name on the contact: two words give the two initials (Maitrik Dave = MD), one word gives its
  first two letters (Maitrik = MA). Company endings such as Ltd are ignored. It can be edited.
* Batch Code on the purchase order, for example 00021/ZS/04/27 = order number / supplier short name /
  week of the year / year (from the Expected Arrival date, or the Order Deadline when there is none).
* The code follows changes until the order is confirmed and is fixed after that.
* Shown on the order form, the list and printed on the purchase order as text and barcode.
""",
    "version": "19.0.1.0.0",
    "category": "Inventory/Purchase",
    "author": "Jaimin Shah",
    "license": "LGPL-3",
    "depends": ["purchase"],
    "post_init_hook": "post_init_hook",
    "data": [
        "views/res_partner_views.xml",
        "views/purchase_views.xml",
        "views/purchase_report.xml",
    ],
}
