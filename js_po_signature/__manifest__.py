{
    "name": "Purchase Order Signatures",
    "version": "19.0.1.3.1",
    "category": "Inventory/Purchase",
    "summary": "Authorized signature before a purchase order is confirmed, then the supplier signs through Sign",
    "description": """
The buyer asks an authorized person to sign the purchase order first. The order cannot be confirmed
before that. After the order is confirmed it can be sent to the supplier for signature. All signing,
emails and the signed documents are done by the standard Sign app.
""",
    "author": "ByteShah",
    "license": "LGPL-3",
    "depends": ["purchase", "js_po_batch_code", "sign"],
    "data": [
        "security/security.xml",
        "data/sign_data.xml",
        "views/purchase_views.xml",
        "views/res_config_settings_views.xml",
        "views/purchase_report.xml",
    ],
    "assets": {
        "web.assets_backend": ["js_po_signature/static/src/sign_frame_off.js"],
        "web.assets_frontend": ["js_po_signature/static/src/sign_frame_off.js"],
        "sign.assets_public_sign": ["js_po_signature/static/src/sign_frame_off.js"],
    },
    "installable": True,
    "application": False,
}
