{
    "name": "Sales Channel",
    "summary": "Sales Channel on orders and invoices; a payment of a channel goes to the channel's own Outstanding Receipts account.",
    "description": """
* On install, Amazon and Shopify are created for every company with a chart of accounts. A new channel gets the
  company's own Receivable and Outstanding Receipts accounts by default (nothing new is created); the user can change them.
* Sales > Configuration > Sales Channels (also in Accounting > Configuration): the channels (Amazon, Shopify, ...),
  each with its own Receivable account (for invoices) and Outstanding Receipts account (for payments).
* The Sales Channel is chosen on the sales order (below Payment Terms) and passed on to the invoice,
  whose receivable line is posted to the channel's Receivable account.
* When the invoice is paid, the payment is posted to the channel's Outstanding Receipts account,
  whatever the payment method. Without a channel the payment method's account is used as before.
* A channel can have its own Stock Location: the delivery of a sales order of that channel takes stock only from that
  location (and its children), so each channel has its own stock. Without a Stock Location nothing changes.
""",
    "version": "19.0.1.5.0",
    "category": "Sales/Sales",
    "author": "Jaimin Shah",
    "license": "LGPL-3",
    "depends": ["sale", "account", "sale_stock"],
    "post_init_hook": "post_init_hook",
    "data": [
        "security/sales_channel_security.xml",
        "security/ir.model.access.csv",
        "views/sales_channel_views.xml",
        "views/sale_order_views.xml",
        "views/account_views.xml",
    ],
}
