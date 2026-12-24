import re

from odoo import api, fields, models

COMPANY_ENDINGS = {"ltd", "limited", "llp", "llc", "inc", "plc", "pvt", "private", "corp", "co", "company"}


def short_name_from(name):
    """Maitrik Dave -> MD, Maitrik -> MA, ZS Ltd -> ZS."""
    words = [w for w in re.findall(r"[^\W_]+", name or "") if w.lower() not in COMPANY_ENDINGS]
    if not words:
        return False
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[1][0]).upper()


class ResPartner(models.Model):
    _inherit = "res.partner"

    short_name = fields.Char(
        string="Short Name", compute="_compute_short_name", store=True, readonly=False, size=5,
        help="Used in the batch code of purchase orders. Two words give the two initials, one word gives its first two letters.")

    @api.depends("name")
    def _compute_short_name(self):
        for partner in self:
            partner.short_name = short_name_from(partner.name)
