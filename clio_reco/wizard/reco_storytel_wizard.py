"""Ladda upp en Storytel-export och importera den till en persons konto."""
import base64

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

RESULT_LINES = (
    ('new_readings', 'Nya läsningar'),
    ('updated', 'Uppdaterade'),
    ('unchanged', 'Oförändrade'),
    ('new_works', 'Varav nya böcker i katalogen'),
    ('queued', 'Till Oklara träffar'),
    ('ignored', 'Tidigare ignorerade'),
    ('waiting', 'Väntar: författare saknas'),
    ('skipped', 'Överhoppade (under 10 % lyssnat eller läst)'),
)


class RecoStorytelWizard(models.TransientModel):
    _name = 'clio.reco.storytel.wizard'
    _description = 'Importera Storytel'

    user_id = fields.Many2one('res.users', required=True, string='Person',
                              domain=[('reco_is_machine', '=', False)])
    # Inte required i modellen: filen töms efter importen. Vyn kräver den.
    file = fields.Binary(string='CSV-fil', attachment=False)
    filename = fields.Char()
    state = fields.Selection(
        [('draft', 'Val'), ('preview', 'Förhandsvisning'), ('done', 'Klart')], default='draft')
    result = fields.Text(readonly=True, string='Resultat')

    @api.onchange('user_id', 'file')
    def _onchange_input(self):
        self.state = 'draft'
        self.result = False

    def action_preview(self):
        return self._run(dry_run=True)

    def action_import(self):
        return self._run(dry_run=False)

    def _import_lines(self, content, dry_run):
        """Kör importen och returnera raderna i resultatrutan."""
        stats = self.env['clio.reco.storytel']._import_file(self.user_id, content, dry_run=dry_run)
        lines = self._stat_lines(stats, RESULT_LINES)
        if stats['pending_isbn']:
            lines += ['', f'{stats["pending_isbn"]} ISBN slås upp i bakgrunden hos Libris. '
                          'Kör samma fil igen senare för att få med dem. Inget dubbleras.']
        return lines

    def _stat_lines(self, stats, result_lines):
        lines = [f'Böcker i filen: {stats["books"]}']
        return lines + [f'{label}: {stats[key]}' for key, label in result_lines if stats[key]]

    def _run(self, dry_run):
        self.ensure_one()
        # Importen skriver i en annan persons namn: bara reco-administratörer.
        if not self.env.user.has_group('clio_reco.group_clio_reco_manager'):
            raise AccessError('Bara administratörer för rekommendationer får importera.')
        if not self.file:
            raise UserError('Välj en fil först.')
        lines = self._import_lines(base64.b64decode(self.file), dry_run)
        vals = {'result': '\n'.join(lines), 'state': 'preview' if dry_run else 'done'}
        if not dry_run:
            vals.update(file=False, filename=False)  # filen sparas inte efter importen
        self.write(vals)
        return {
            'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
            'view_mode': 'form', 'target': 'new',
        }
