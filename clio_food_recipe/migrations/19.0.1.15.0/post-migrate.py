"""Upphovspersonerna blir kontakter. En kontakt med samma adress återanvänds."""
import logging

from odoo import SUPERUSER_ID, api
from odoo.tools import email_normalize

_logger = logging.getLogger(__name__)


def _partner_for(env, name, email):
    address = email_normalize(email or '')
    if address:
        found = env['res.partner'].search([('email_normalized', '=', address)])
        if len(found) == 1:
            return found
        return env['res.partner'].create({'name': name, 'email': email})
    # Webbadresser har skrivits i e-postfältet, eftersom det var obligatoriskt.
    website = email if (email or '').startswith(('http://', 'https://')) else False
    return env['res.partner'].create({'name': name, 'website': website})


def migrate(cr, version):
    cr.execute("SELECT to_regclass('clio_food_recipe_author')")
    if not cr.fetchone()[0]:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    cr.execute('SELECT id, name, email, token, link_sent_date FROM clio_food_recipe_author')
    partners = env['res.partner']
    for old_id, name, email, token, sent in cr.fetchall():
        partner = _partner_for(env, name, email)
        partners |= partner
        if token:
            partner.write({'recipe_consent_token': token, 'recipe_link_sent_date': sent})
        partner.flush_recordset()
        # SQL: en skrivning via modellen hade nollat lämnade svar.
        cr.execute('UPDATE clio_food_recipe SET author_id = %s WHERE legacy_author_id = %s',
                   (partner.id, old_id))
        cr.execute("UPDATE mail_message SET model = 'res.partner', res_id = %s "
                   "WHERE model = 'clio.food.recipe.author' AND res_id = %s", (partner.id, old_id))
    cr.execute('ALTER TABLE clio_food_recipe DROP COLUMN legacy_author_id')
    env.invalidate_all()
    for field in ('authored_recipe_count', 'authored_approved_count'):
        env.add_to_compute(env['res.partner']._fields[field], partners)
    env.flush_all()
    _logger.info('clio_food_recipe: %s upphovspersoner flyttade till kontakter', len(partners))
