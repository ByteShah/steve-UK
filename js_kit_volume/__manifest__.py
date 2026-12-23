{
    "name": "Kit Volume and Weight",
    "version": "19.0.1.0.0",
    "category": "Manufacturing",
    "summary": "Volume and weight of a kit product = sum of its components",
    "description": """
For a product that has a Kit (phantom) Bill of Materials, Volume and Weight are
calculated from the components (component value x quantity, unit of measure
converted, divided by the quantity the BoM produces). Products without a kit
BoM keep their manual values.
""",
    "author": "Jaimin Shah",
    "license": "LGPL-3",
    "depends": ["mrp"],
    "data": ["views/product_views.xml"],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": False,
}
