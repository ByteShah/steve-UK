def migrate(cr, version):
    # the Shipped state was removed: a shipped container is a Full container
    cr.execute("UPDATE plan_container SET state = 'full' WHERE state = 'shipped'")
