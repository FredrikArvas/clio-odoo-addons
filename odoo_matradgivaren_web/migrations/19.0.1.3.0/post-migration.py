"""Lägg knappen till guiden på /kom-igang utan att skriva över redigerade texter.

Sidan är noupdate och kan ha ändrats i webbplatsredigeraren, så knappen läggs in
före listan i varje kopia av vyn i stället för att vyn ersätts.
"""
import logging

from lxml import etree

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

BUTTON = ('<p><a href="/my/food/start" class="btn btn-primary btn-lg o_food_start_link">'
          'Starta guiden</a></p>')


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    views = env['ir.ui.view'].with_context(active_test=False).search(
        [('key', '=', 'odoo_matradgivaren_web.page_start')])
    for view in views:
        arch = etree.fromstring(view.arch_db)
        steps = arch.xpath('//ol')
        if not steps or arch.xpath('//a[@href="/my/food/start"]'):
            _logger.warning('Vy %s: knappen till guiden lades inte in', view.id)
            continue
        steps[0].addprevious(etree.fromstring(BUTTON))
        view.arch_db = etree.tostring(arch, encoding='unicode')
