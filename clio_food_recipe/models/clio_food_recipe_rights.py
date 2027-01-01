"""Vem som lagt upp ett recept och dess bilder, och vad de intygat om rätten att visa det.

Bara ett uttryckligt nej från upphovspersonen döljer ett recept. Recept utan intyg
eller svar visas.
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import email_normalize

from .res_partner_author import CONSENT_STATES, CONSENT_TEXT, NO_CONSENT

# Någon annans recept godkänns bara av upphovspersonen själv, inte av uppladdaren.
BASES = [
    ('own', 'Mitt eget'),
    ('other', 'Någon annans'),
]
# Texten sparas med intyget, så att det går att se vad personen faktiskt intygade.
STATEMENT = 'Jag intygar att receptet och bilderna är mina egna och får visas i tjänsten.'
ATTEST_FIELDS = ('attested_by_id', 'attested_date', 'attested_text')
# Fylls bara i av servern, aldrig av den som anropar.
LOCKED_FIELDS = ATTEST_FIELDS + ('added_by_id', 'image_added_by_id') + tuple(NO_CONSENT)
NO_ATTEST = dict.fromkeys(ATTEST_FIELDS, False)


class ClioFoodRecipe(models.Model):
    _inherit = 'clio.food.recipe'

    added_by_id = fields.Many2one('res.users', string='Upplagt av', readonly=True, copy=False)
    image_added_by_id = fields.Many2one(
        'res.users', string='Bilden upplagd av', readonly=True, copy=False)
    rights_basis = fields.Selection(BASES, string='Upphovsrätt', tracking=True, copy=False)
    attested_by_id = fields.Many2one(
        'res.users', string='Intygat av', readonly=True, copy=False, tracking=True)
    attested_date = fields.Datetime(string='Intygat', readonly=True, copy=False)
    attested_text = fields.Char(string='Intygad text', readonly=True, copy=False)
    author_id = fields.Many2one(
        'res.partner', string='Upphovsperson', index=True, tracking=True,
        copy=False, ondelete='restrict')
    consent_state = fields.Selection(
        CONSENT_STATES, string='Upphovspersonens svar', readonly=True, tracking=True, copy=False)
    consent_date = fields.Datetime(string='Svarade', readonly=True, copy=False)
    consent_email = fields.Char(string='Svar från adressen', readonly=True, copy=False)
    consent_text = fields.Char(string='Godkänd text', readonly=True, copy=False)

    is_own_words = fields.Boolean(
        string='Instruktionerna är mina egna ord', tracking=True, copy=False,
        help='Skriven på nytt, med egna ord och egen uppläggning. Att byta enstaka ord '
             'räcker inte.')
    image_is_own = fields.Boolean(
        string='Fotot har tagits av den som lade upp det', tracking=True, copy=False)
    is_restricted = fields.Boolean(compute='_compute_is_restricted')

    @api.depends('url', 'rights_basis', 'consent_state', 'author_id.email')
    def _compute_is_restricted(self):
        """Hämtat från nätet, utan godkännande och utan adress att fråga på."""
        for rec in self:
            rec.is_restricted = bool(
                (rec.url or '').strip() and rec.rights_basis != 'own'
                and rec.consent_state != 'approved'
                and not email_normalize(rec.sudo().author_id.email or ''))

    def _is_full_for(self, partner):
        self.ensure_one()
        return not self.is_restricted or self.sudo().added_by_id.partner_id == partner

    def _instructions_for(self, partner):
        if self.is_own_words or self._is_full_for(partner):
            return self.instructions
        return False

    def _shows_image_to(self, partner):
        self.ensure_one()
        return bool(self.image_128) and (self.image_is_own or self._is_full_for(partner))

    def _takes_photo_from(self, partner):
        """Ett foto som andra ser byts bara av den som lade upp det."""
        self.ensure_one()
        return (not self.image_128 or self.sudo().image_added_by_id.partner_id == partner
                or (self.is_restricted and not self.image_is_own))

    def _add_own_photo(self, user, image):
        """Fotot från någon som lagat rätten. Anropas bara av portalen.

        Går förbi write(): godkännandet av receptet står kvar.
        """
        self.ensure_one()
        super(ClioFoodRecipe, self.sudo()).write({
            'image_1920': image, 'image_added_by_id': user.id, 'image_is_own': True})
        self.sudo().message_post(
            body=f'{user.name} har lagt upp ett eget foto.', subtype_xmlid='mail.mt_note')

    @api.model
    def _shown_domain(self):
        """Recept som får visas, i portalen och bland förslagen."""
        return [('consent_state', '!=', 'declined')]

    def _check_locked(self, vals):
        if not self.env.su and any(name in vals for name in LOCKED_FIELDS):
            raise AccessError('Uppgiften om vem som lagt upp eller intygat går inte att ändra.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._check_locked(vals)
        records = super().create(vals_list)
        for record, vals in zip(records, vals_list):
            added = {'added_by_id': self.env.uid}
            if vals.get('image_1920'):
                added['image_added_by_id'] = self.env.uid
            super(ClioFoodRecipe, record.sudo()).write(added)
        return records

    def write(self, vals):
        self._check_locked(vals)
        # Ett intyg gäller den grund och de bilder som fanns när det gavs.
        if 'image_1920' in vals:
            image_by = self.env.uid if vals['image_1920'] else False
            super(ClioFoodRecipe, self.sudo()).write(
                dict(NO_ATTEST, image_added_by_id=image_by, image_is_own=False))
            # Godkännandet gällde bilden som visades. Ett nej står kvar.
            approved = self.filtered(lambda r: r.consent_state == 'approved')
            super(ClioFoodRecipe, approved.sudo()).write(dict(NO_CONSENT))
        if 'rights_basis' in vals:
            basis = vals['rights_basis'] or False
            changed = self.filtered(lambda r: (r.rights_basis or False) != basis)
            super(ClioFoodRecipe, changed.sudo()).write(dict(NO_ATTEST))
        if 'author_id' in vals:
            changed = self.filtered(lambda r: r.author_id.id != (vals['author_id'] or False))
            super(ClioFoodRecipe, changed.sudo()).write(dict(NO_CONSENT))
        return super().write(vals)

    def _record_consent(self, state):
        """Upphovspersonens svar från länken. Anropas bara av servern."""
        self.ensure_one()
        if self.consent_state == state:
            return
        approved = state == 'approved'
        super(ClioFoodRecipe, self.sudo()).write({
            'consent_state': state,
            'consent_date': fields.Datetime.now(),
            'consent_email': self.author_id.email,
            'consent_text': CONSENT_TEXT if approved else False,
        })
        # Vid nej får den som lade upp receptet ett meddelande.
        notify = [] if approved else self.added_by_id.filtered('active').partner_id.ids
        self.sudo().message_post(
            body=f'{self.author_id.name} har '
                 f'{"godkänt receptet" if approved else "sagt nej till att receptet visas"}.',
            partner_ids=notify, subtype_xmlid='mail.mt_comment' if notify else 'mail.mt_note')

    def action_attest_rights(self):
        """Den inloggade intygar att recepten är dens egna."""
        self.check_access('write')
        for rec in self:
            if rec.consent_state == 'declined':
                raise UserError(f'{rec.name}: upphovspersonen har sagt nej.')
            if rec.rights_basis != 'own':
                raise UserError(
                    f'{rec.name}: bara egna recept går att intyga. Andras godkänns av '
                    'upphovspersonen själv.')
        super(ClioFoodRecipe, self.sudo()).write({
            'attested_by_id': self.env.uid,
            'attested_date': fields.Datetime.now(),
            'attested_text': STATEMENT,
        })
