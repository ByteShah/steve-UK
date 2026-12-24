def post_init_hook(env):
    """Fill the short name of existing contacts and the code of existing orders."""
    partners = env["res.partner"].with_context(active_test=False).search([])
    env.add_to_compute(partners._fields["short_name"], partners)
    orders = env["purchase.order"].with_context(active_test=False).search([])
    env.add_to_compute(orders._fields["batch_code"], orders)
