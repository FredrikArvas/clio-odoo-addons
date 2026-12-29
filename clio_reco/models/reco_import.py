"""Importtjänst: normaliserade rader (lib.parsers) → verk, läsningar, betyg, kö.

Körs från `odoo shell` (scripts/run_import.py) eller från tester. Ingen fil-I/O
här — anroparen läser källfilerna och skickar in listor med dictar.
"""
import logging
from datetime import timedelta

from odoo import api, fields, models

from ..lib import matching

_logger = logging.getLogger(__name__)

CONTEXT_BY_TYPE = {
    'book': 'clio_reco.context_bokbetyg',
    'film': 'clio_reco.context_filmbetyg',
    'series': 'clio_reco.context_filmbetyg',
}
SAME_READING = timedelta(days=60)  # närmare än så är det samma läsning som i en annan källa
NOLOG = {'mail_create_nolog': True, 'mail_create_nosubscribe': True, 'tracking_disable': True}


class RecoImport(models.AbstractModel):
    _name = 'clio.reco.import'
    _description = 'Smakrådgivare — importtjänst'

    # ------------------------------------------------------------ verk

    @api.model
    def import_works(self, works, work_type_code='book', dry_run=False):
        """Upsert av verk. Befintliga verk ändras aldrig, bara kopplas."""
        work_type = self._work_type(work_type_code)
        index = self._match_index(work_type)
        stats = {'created': 0, 'existing': 0, 'similar_kept_apart': 0}
        for row in works:
            work = self._find_by_isbn(row.get('isbn'))
            if not work:
                result = matching.match(row['title'], row.get('author', ''), index)
                if result.decision == 'match':
                    work = self.env['clio.media.work'].browse(result.work_id)
                elif result.decision == 'queue':
                    stats['similar_kept_apart'] += 1
            if work:
                stats['existing'] += 1
                continue
            stats['created'] += 1
            if dry_run:
                index.append(matching.make_key(-stats['created'], row['title'], row.get('author', '')))
                continue
            work = self._create_work(row, work_type)
            index.append(matching.make_key(work.id, work.name, work.author or ''))
        _logger.info('clio_reco: import_works %s (dry_run=%s)', stats, dry_run)
        return stats

    # ------------------------------------------------------------ läsningar/betyg

    @api.model
    def import_entries(self, entries, work_type_code='book', dry_run=False):
        """Läsningar + betyg per person. Oklara träffar → kö, inget betyg skrivs."""
        work_type = self._work_type(work_type_code)
        index = self._match_index(work_type)
        users = self._users_by_label()
        stats = {'matched': 0, 'queued': 0, 'created_work': 0, 'unknown_person': 0,
                 'readings': 0, 'ratings': 0, 'rows': len(entries)}
        for entry in entries:
            user = users.get(entry['person'])
            if not user:
                stats['unknown_person'] += 1
                continue
            work = self._find_by_isbn(entry.get('isbn'))
            result = None if work else matching.match(entry['title'], entry.get('author', ''), index)
            if result and result.decision == 'match':
                work = self.env['clio.media.work'].browse(result.work_id)
            if result and result.decision == 'queue':
                stats['queued'] += 1
                if not dry_run:
                    self._queue(user, entry, result, work_type)
                continue
            if not work:
                stats['created_work'] += 1
                if dry_run:
                    continue
                work = self._create_work(entry, work_type)
                index.append(matching.make_key(work.id, work.name, work.author or ''))
            stats['matched'] += 1
            if dry_run:
                continue
            written = self._write_entry(user, work, entry)
            stats['readings'] += written['reading']
            stats['ratings'] += written['rating']
        _logger.info('clio_reco: import_entries %s (dry_run=%s)', stats, dry_run)
        return stats

    @api.model
    def _write_entry(self, user, work, entry):
        """Upsert av läsning och (vid betyg) betyg. Manuella betyg skrivs aldrig över.

        En läsning från en annan källa behåller källa, format och tillagt datum.
        ``outcome`` är 'new_readings', 'updated' eller 'unchanged'.
        """
        written = {'reading': 1, 'rating': 0}
        reading_model = self.env['clio.reco.reading'].with_context(**NOLOG)
        date_read = entry.get('date_read') or False
        source = entry.get('source') or 'manual'
        reading = self._find_reading(reading_model, user, work, date_read, source)
        status = entry.get('status') or 'read'
        if reading and self._keeps_status(reading, status, entry):
            status = reading.status
        vals = self._reading_vals(reading, entry, status, source)
        if reading:
            if date_read and not reading.date_read:
                vals['date_read'] = date_read
            changes = self._changes(reading, vals)
            if changes:
                reading.write(changes)
            written['outcome'] = 'updated' if changes else 'unchanged'
        else:
            reading_model.create(dict(vals, user_id=user.id, work_id=work.id, date_read=date_read))
            written['outcome'] = 'new_readings'
        if entry.get('rating'):
            written['rating'] = self._write_rating(user, work, entry)
        return written

    @api.model
    def _reading_vals(self, reading, entry, status, source):
        vals = {'status': status}
        # En önskad men oläst bok tar källan som säger att den är läst.
        if not reading or reading.source == source or (not reading.is_read and status != 'to-read'):
            vals['source'] = source
        if entry.get('format') and entry['format'] != 'unknown':
            vals['format'] = entry['format']
        if entry.get('date_added') and (not reading.date_added or reading.source == source):
            vals['date_added'] = entry['date_added']
        if entry.get('progress') is not None:
            vals['progress'] = entry['progress']
        if entry.get('episode_count'):
            vals['episode_count'] = entry['episode_count']
        if entry.get('tags'):
            # Bara tillägg: taggar satta i Odoo ska överleva en ny import.
            vals['tag_ids'] = [(4, tag.id) for tag in self._tags(entry['tags'])]
        return vals

    @api.model
    def _changes(self, reading, vals):
        """Det i ``vals`` som faktiskt skiljer sig från läsningen."""
        changes = {}
        for name, value in vals.items():
            if name == 'tag_ids':
                added = [command for command in value if command[1] not in reading.tag_ids.ids]
                if added:
                    changes[name] = added
                continue
            if name in ('date_read', 'date_added'):
                value = fields.Date.to_date(value)
            if reading[name] != value:
                changes[name] = value
        return changes

    @api.model
    def _keeps_status(self, reading, status, entry):
        """Sant när importen inte får ändra läsningens status.

        En läst bok blir aldrig "vill läsa" igen. "Pågår"/"avbruten" rättar bara
        en odaterad "läst" från samma källa (en tidigare gissning); en daterad
        eller annanstans ifrån registrerad läsning står kvar (omläsning).
        """
        if reading.status == 'not_seen':
            return status != 'to-read'
        if status == 'to-read':
            return reading.is_read
        if status in ('reading', 'dnf') and reading.status == 'read':
            return bool(reading.date_read) or reading.source != (entry.get('source') or 'manual')
        return False

    @api.model
    def _tags(self, names):
        tag_model = self.env['clio.reco.tag']
        tags = tag_model.search([('name', 'in', names)])
        missing = set(names) - set(tags.mapped('name'))
        return tags | tag_model.create([{'name': name} for name in sorted(missing)])

    @api.model
    def _find_reading(self, reading_model, user, work, date_read, source='manual'):
        """Befintlig läsning att uppdatera i stället för att skapa en dubblett.

        Samma datum matchar alltid. Annars: en källa med datum fyller i en
        odaterad läsning eller träffar en annan källas läsning inom 60 dagar,
        och en källa utan datum uppdaterar den senaste läsningen. Två olika
        datum i övrigt är två läsningar (omläsning).
        """
        base = [('user_id', '=', user.id), ('work_id', '=', work.id)]
        reading = reading_model.search(base + [('date_read', '=', date_read)], limit=1)
        if reading:
            return reading
        if not date_read:
            return reading_model.search(base, order='date_read desc', limit=1)
        undated = reading_model.search(base + [('date_read', '=', False)], limit=1)
        if undated:
            return undated
        day = fields.Date.to_date(date_read)
        return reading_model.search(base + [
            ('source', '!=', source), ('date_read', '>=', day - SAME_READING),
            ('date_read', '<=', day + SAME_READING)], limit=1)

    @api.model
    def _write_rating(self, user, work, entry):
        context = self.env.ref(CONTEXT_BY_TYPE.get(work.work_type_id.code, CONTEXT_BY_TYPE['book']))
        rating_model = self.env['clio.reco.rating'].sudo()
        existing = rating_model.search([
            ('work_id', '=', work.id), ('context_id', '=', context.id), ('user_id', '=', user.id),
        ], limit=1)
        if existing and existing.origin == 'manual':
            return 0
        score = int(entry['rating'])
        if existing:
            if existing.score != score:
                existing.write({'score': score, 'source': entry.get('source')})
            return 1
        rating_model.create({
            'work_id': work.id, 'context_id': context.id, 'user_id': user.id,
            'score': score, 'origin': 'import', 'source': entry.get('source'),
            'date': fields.Datetime.to_datetime(entry.get('date_read') or entry.get('date_added'))
            or fields.Datetime.now(),
        })
        return 1

    # ------------------------------------------------------------ hjälpare

    @api.model
    def _run_preview(self, run, dry_run):
        """Förhandsvisningen är en riktig körning som rullas tillbaka: exakta siffror."""
        savepoint = self.env.cr.savepoint()
        try:
            result = run()
        except Exception:
            savepoint.close(rollback=True)
            raise
        savepoint.close(rollback=dry_run)
        if dry_run:
            self.env.invalidate_all(flush=False)
        return result

    @api.model
    def _work_type(self, code):
        work_type = self.env['clio.media.work.type'].search([('code', '=', code)], limit=1)
        if not work_type:
            raise ValueError(f'Verkstyp saknas: {code}')
        return work_type

    @api.model
    def _match_index(self, work_type):
        works = self.env['clio.media.work'].search_read(
            [('work_type_id', '=', work_type.id)], ['name', 'author'], order='id')
        return [matching.make_key(w['id'], w['name'], w['author'] or '') for w in works]

    @api.model
    def _users_by_label(self):
        maps = self.env['clio.reco.person.map'].sudo().search([])
        return {m.label: m.user_id for m in maps}

    @api.model
    def _find_by_isbn(self, isbn):
        if not isbn:
            return self.env['clio.media.work']
        value = isbn.replace('-', '').replace(' ', '')
        ident = self.env['clio.media.work.identifier'].search(
            [('scheme', '=', 'isbn'), ('value', '=', value)], limit=1)
        return ident.work_id

    @api.model
    def _create_work(self, row, work_type):
        title, series, number = matching.split_series(row['title'])
        row = dict(row, series=row.get('series') or series,
                   series_number=row.get('series_number') or number)
        vals = {
            'name': title,
            'author': matching.author_display(row.get('author') or '') or False,
            'year': row.get('year') or False,
            'work_type_id': work_type.id,
            'reco_series': row.get('series') or False,
            'reco_series_number': row.get('series_number') or False,
            'genre_ids': [(6, 0, [self._genre(name).id for name in row.get('genres') or []])],
        }
        if row.get('description'):
            vals['description'] = row['description']
        work = self.env['clio.media.work'].create(vals)
        isbn = (row.get('isbn') or '').replace('-', '').replace(' ', '')
        if isbn and not self._find_by_isbn(isbn):
            self.env['clio.media.work.identifier'].create(
                {'work_id': work.id, 'scheme': 'isbn', 'value': isbn})
        return work

    @api.model
    def _genre(self, name):
        genre = self.env['clio.media.genre'].search([('name', '=ilike', name)], order='id', limit=1)
        return genre or self.env['clio.media.genre'].create({'name': name})

    @api.model
    def _queue(self, user, entry, result, work_type):
        queue = self.env['clio.reco.match.queue'].with_context(**NOLOG)
        domain = [('user_id', '=', user.id), ('source', '=', entry.get('source') or 'manual'),
                  ('raw_title', '=', entry['title']), ('raw_author', '=', entry.get('author') or False)]
        tags = [(4, tag.id) for tag in self._tags(entry.get('tags') or [])]
        queued = queue.search(domain, limit=1)
        if queued:
            if tags:
                queued.write({'tag_ids': tags})
            return
        queue.create({
            'user_id': user.id,
            'source': entry.get('source') or 'manual',
            'raw_title': entry['title'],
            'raw_author': entry.get('author') or False,
            'suggested_work_id': result.work_id or False,
            'similarity': result.ratio,
            'reason': result.reason,
            'rating': entry.get('rating') or 0,
            'status': entry.get('status') or 'read',
            'date_read': entry.get('date_read') or False,
            'date_added': entry.get('date_added') or False,
            'work_type_id': work_type.id,
            'tag_ids': tags,
        })
