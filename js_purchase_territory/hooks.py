def post_init_hook(env):
    env["product.territory"]._fill_default_accounts(env["res.company"].search([]))
