{
    "name": "Stock Transient",
    "summary": "Shipped state for purchase receipts and two product numbers: Transient (shipped, not received) and Awaiting Shipment.",
    "description": """
* The buyer marks a purchase receipt as shipped, per product line, with an expected arrival date and a tracking reference.
* Every product shows Transient (shipped by the vendor, not received yet) and Awaiting Shipment (ordered, not shipped yet).
  Awaiting Shipment = Forecast - On Hand - Transient; the standard Forecast is not changed.
* Receipts get a Shipping Status, and Inventory > Reporting > In Transit lists what is on the road.
""",
    "version": "19.0.1.0.0",
    "category": "Inventory/Purchase",
    "author": "Jaimin Shah",
    "license": "LGPL-3",
    "depends": ["purchase_stock"],
    "data": [
        "security/ir.model.access.csv",
        "views/stock_picking_views.xml",
        "views/product_views.xml",
        "views/purchase_views.xml",
        "views/in_transit_views.xml",
        "wizard/stock_picking_ship_views.xml",
    ],
    "installable": True,
}
