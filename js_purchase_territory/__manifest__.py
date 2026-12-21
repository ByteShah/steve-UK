{
    "name": "Purchase Territory",
    "summary": "Territory on purchase orders and vendor bills; payables and vendor payments go to the Territory's accounts.",
    "description": """
* A Territory field on the purchase order (below Payment Terms), the default Territory is proposed.
* The Territory goes from the order to the vendor bill, whose payable line is posted to the Territory's Payable account.
* The vendor payment of that bill waits in the Territory's Outstanding Payments account.
* Both accounts are set per company on the Territory (Purchase > Configuration > Territories) and are filled with
  the company's own accounts by default; nothing new is created. Without a Territory the usual accounts are used.
""",
    "version": "19.0.1.0.0",
    "category": "Inventory/Purchase",
    "author": "Jaimin Shah",
    "license": "LGPL-3",
    "depends": ["purchase", "account", "js_product_sku"],
    "post_init_hook": "post_init_hook",
    "data": [
        "security/ir.model.access.csv",
        "views/product_territory_views.xml",
        "views/purchase_views.xml",
        "views/account_views.xml",
    ],
}
