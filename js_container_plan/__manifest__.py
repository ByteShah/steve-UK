{
    "name": "Container Plan",
    "summary": "Fill a container from the open purchase order lines, oldest order first, with partial lines.",
    "description": """
* Settings > Purchase: the default container capacity (and an option to plan containers when an order is confirmed).
* One button, Add to Container, on a confirmed order (or Plan All Orders on the Containers list) fills the open containers
  and creates new ones when they are full. Nobody has to create a container by hand.
* Lines are taken oldest order first: a line that fits is loaded whole, a line that does not fit is loaded partly
  (whole units, decimals or packs, set on the product), and later lines that still fit fill the gap.
* Every order shows its packing status (Not Packed, Partly Packed, Fully Packed) and the container of each line.
* One purchase order stays one order. Its lines may be in different containers; the rest stays open for the next one.
""",
    "version": "19.0.1.4.1",
    "category": "Inventory/Purchase",
    "author": "Jaimin Shah",
    "license": "LGPL-3",
    "depends": ["purchase_stock", "js_po_batch_code"],
    "data": [
        "security/ir.model.access.csv",
        "security/container_security.xml",
        "data/sequence.xml",
        "views/container_views.xml",
        "views/product_views.xml",
        "views/purchase_views.xml",
        "views/res_config_settings_views.xml",
        "wizard/container_fill_views.xml",
        "report/container_report.xml",
    ],
    "installable": True,
    "application": False,
}
