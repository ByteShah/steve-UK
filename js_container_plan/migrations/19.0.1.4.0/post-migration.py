def migrate(cr, version):
    # containers are made on their own from now on: the setting is switched on for the existing companies
    cr.execute("UPDATE res_company SET container_auto_plan = true")
