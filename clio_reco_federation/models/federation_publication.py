"""Utskickstabellen: det som just nu är publicerat till varje mottagare.

En rad per mottagare, person och verk. Ett enda jobb jämför tabellen med vad som får delas och
delar ut löpnummer. En borttagen rad töms och ligger kvar, så att mottagaren får veta det.
"""
import uuid

from odoo import api, fields, models


class ClioRecoFederationPublication(models.Model):
    _name = 'clio.reco.federation.publication'
    _description = 'Federation: publicerat betyg'
    _order = 'peer_id, sequence'

    peer_id = fields.Many2one(
        'clio.reco.federation.peer', string='Mottagare', required=True, ondelete='cascade')
    sequence = fields.Integer(string='Löpnummer', required=True)
    item_uid = fields.Char(string='Radens id', required=True)
    is_deleted = fields.Boolean(string='Borttagen')
    # Avsiktligt inga relationer till användare och verk: raden ska finnas kvar när de raderas.
    person_uid = fields.Char(string='Person-id')
    work_ref = fields.Integer(string='Lokalt verksnummer')
    payload = fields.Json(string='Innehåll')

    _unique_item_uid = models.Constraint('UNIQUE(item_uid)', 'Radens id finns redan.')
    _unique_live_rating = models.UniqueIndex(
        '(peer_id, person_uid, work_ref) WHERE is_deleted IS NOT TRUE')
    _peer_sequence = models.Index('(peer_id, sequence)')

    @api.model
    def _wanted(self):
        """{mottagarens id: {(person-id, verksnummer): innehåll}} för det som får delas nu."""
        selection = self.env['clio.reco.federation.selection']
        users = self.env['res.users'].sudo().search([('reco_federation_is_sharing', '=', True)])
        wanted = {}
        for user in users:
            recipients = user._reco_federation_recipients()
            if not recipients:
                continue
            for rating in selection._shareable_ratings(user).sorted('id'):
                content = selection._payload(rating)
                person = content.pop('person')
                for peer in recipients:
                    wanted.setdefault(peer.id, {})[(person, rating.work_id.id)] = content
        return wanted

    @api.model
    def _publish(self):
        """Uppdaterar tabellen. Returnerar antalet rader som fått nytt löpnummer."""
        wanted = self._wanted()
        peers = self.env['clio.reco.federation.peer'].sudo().with_context(active_test=False)
        return sum(self._publish_to(peer, wanted.get(peer.id, {})) for peer in peers.search([]))

    def _publish_to(self, peer, wanted):
        rows = self.sudo().search([('peer_id', '=', peer.id), ('is_deleted', '=', False)])
        live = {(row.person_uid, row.work_ref): row for row in rows}
        last = start = peer.publish_sequence
        for key in sorted(live.keys() - wanted.keys()):
            last += 1
            live[key].write({'sequence': last, 'is_deleted': True, 'person_uid': False,
                             'work_ref': False, 'payload': False})
        created = []
        for key in sorted(wanted):
            row = live.get(key)
            if row and row.payload == wanted[key]:
                continue
            last += 1
            values = {'sequence': last, 'payload': wanted[key]}
            if row:
                row.write(values)
            else:
                created.append(dict(values, peer_id=peer.id, item_uid=str(uuid.uuid4()),
                                    person_uid=key[0], work_ref=key[1]))
        self.sudo().create(created)
        if last != start:
            # Radlåset på mottagaren hindrar två samtidiga körningar att dela ut samma nummer.
            peer.publish_sequence = last
        return last - start

    @api.model
    def _changes(self, peer, since, limit):
        """(ändringar efter nummer `since`, nästa nummer att fråga från, finns det mer)."""
        rows = self.sudo().search(
            [('peer_id', '=', peer.id), ('sequence', '>', since)],
            order='sequence', limit=limit + 1)
        page = rows[:limit]
        changes = [row._change() for row in page]
        return changes, page[-1].sequence if page else since, len(rows) > limit

    def _change(self):
        self.ensure_one()
        change = {'seq': self.sequence, 'id': self.item_uid, 'deleted': self.is_deleted}
        if not self.is_deleted:
            change.update(self.payload, person=self.person_uid)
        return change
