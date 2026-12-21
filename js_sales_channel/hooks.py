def post_init_hook(env):
    env["sales.channel"]._create_default_channels(env["res.company"].search([]))
