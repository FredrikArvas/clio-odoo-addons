{
    "name":        "Clio Versionsbevakning",
    "version":     "19.0.1.0.0",
    "category":    "Extra Tools",
    "summary":     "Göralista och statistik från clio-versionwatch: bevakat, hittat och löst.",
    "author":      "Fredrik Arvas / Arvas International AB",
    "license":     "AGPL-3",
    "website":     "https://github.com/FredrikArvas/clio-odoo-addons/tree/19.0/clio_versionwatch",
    "depends":     ["mail", "clio_cockpit"],
    "data": [
        "security/ir.model.access.csv",
        "views/clio_versionwatch_item_views.xml",
        "views/clio_versionwatch_run_views.xml",
        "views/menu.xml",
        "data/ir_cron.xml",
    ],
    "installable": True,
    "application": False,
}
