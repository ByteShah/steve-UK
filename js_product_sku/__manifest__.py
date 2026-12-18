{
    "name": "Product SKU",
    "summary": "SKU per variant: territory, department, unique number, colour, size and kit size (TT.D.UUUU.CCC.SS.P).",
    "description": """
Every variant gets a SKU in its Internal Reference::

    TT  D  UUUU  CCC  SS  P
    01  3  0005  005  03  1   ->  01.3.0005.005.03.1

* TT   code of the product's territory (Inventory > Configuration > Territories), the default territory proposed
* D    department code of the product category's top-level category
* UUUU unique number per department across all companies and territories, assigned on save (SKU managers can change it)
* CCC  SKU code of the value of the attribute whose SKU Part is Colour (000 if none)
* SS   SKU code of the value of the attribute whose SKU Part is Size (00 if none)
* P    number of components of the product's kit (Bill of Materials of type Kit), 1 if it is not a kit or has one component

Inventory > Configuration > SKU Setup sets the codes and gives existing products their SKU,
keeping the numbers of old 9-digit references (D UUU CCC SS).
""",
    "version": "19.0.1.3.0",
    "category": "Inventory/Inventory",
    "author": "Jaimin Shah",
    "license": "LGPL-3",
    "depends": ["product", "stock", "mrp"],
    "data": [
        "security/product_sku_security.xml",
        "security/ir.model.access.csv",
        "data/product_territory_data.xml",
        "views/product_territory_views.xml",
        "views/product_category_views.xml",
        "views/product_attribute_views.xml",
        "views/product_template_views.xml",
        "wizard/product_sku_setup_views.xml",
    ],
    "installable": True,
}
