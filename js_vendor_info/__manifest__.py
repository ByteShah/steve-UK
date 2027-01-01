{
    "name": "Vendor (Factory) Information",
    "version": "19.0.1.0.0",
    "category": "Inventory/Purchase",
    "summary": "Customer, FOB port and source of a factory, branch code and account type of its bank account",
    "description": """
The factory information sheet has a few columns Odoo does not have: the customer the factory works for,
its FOB port, where the data came from, and the branch code and type of its bank account. They are added
to the vendor and to its bank account. The FOB port is put in the Port of Loading of a new purchase order.
""",
    "author": "ByteShah",
    "license": "LGPL-3",
    "depends": ["purchase", "account", "js_po_batch_code"],
    "data": [
        "views/res_partner_views.xml",
        "views/res_partner_bank_views.xml",
    ],
    "installable": True,
    "application": False,
}
