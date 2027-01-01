import base64
import io

from PIL import Image

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

PASSWORD = 'occasion-portal-test-pw'
# EXIF-taggen för kamerans modell, som ersättare för allt kameran skriver i bilden.
CAMERA_MODEL = 0x0110


def _photo():
    exif = Image.Exif()
    exif[CAMERA_MODEL] = 'Hemlig kamera'
    output = io.BytesIO()
    Image.new('RGB', (40, 30), 'white').save(output, 'JPEG', exif=exif)
    return base64.b64encode(output.getvalue())


@tagged('post_install', '-at_install')
class TestOccasionPortal(HttpCase):

    def setUp(self):
        super().setUp()
        self.anna = self._user('occasion.anna')
        self.creator = self._user('occasion.creator')
        self.host = self._user('occasion.host.portal')
        self.member = self._user('occasion.member')
        self.outsider = self._user('occasion.outsider')
        self.bo = self.env['res.partner'].create({'name': 'Bo Bordsgäst'})
        self.circle = self.env['clio.food.circle'].create({
            'name': 'Testsällskapet',
            'host_ids': [Command.set(self.host.partner_id.ids)]})
        self.env['clio.food.membership'].create(
            {'circle_id': self.circle.id, 'partner_id': self.member.partner_id.id})
        self.recipe = self.env['clio.food.recipe'].create({'name': 'Testgryta'})
        self.recipe._record_answer(self.bo, 'like')
        self.recipe._record_answer(self.outsider.partner_id, 'dislike')
        self.occasion = self._occasion(
            name='Testmiddagen', note='Bos ljus brann ner', circle_ids=self.circle,
            participants=self.anna.partner_id | self.bo)
        self.other = self._occasion(name='Främmande lunch', participants=self.bo)
        self.url = f'/my/occasions/{self.occasion.id}'
        self.photo_url = f'{self.url}/photo/{self.occasion.photo_ids.id}'

    def _user(self, login):
        return new_test_user(self.env, login=login, password=PASSWORD,
                             groups='base.group_portal', name=login)

    def _occasion(self, name, participants, note=False, circle_ids=None):
        return self.env['clio.food.occasion'].with_user(self.creator).sudo().create({
            'name': name, 'note': note,
            'participant_ids': [Command.set(participants.ids)],
            'circle_ids': [Command.set(circle_ids.ids if circle_ids else [])],
            'dish_ids': [Command.create({'recipe_ids': [Command.set(self.recipe.ids)]})],
            'drink_ids': [Command.create({'beverage_id': self.env['clio.food.beverage'].create(
                {'name': 'Testcider', 'vintage': '2022'}).id})],
            'photo_ids': [Command.create({'image': _photo()})],
        })

    def _get(self, login, url):
        self.authenticate(login, PASSWORD)
        return self.url_open(url)

    def test_participant_sees_the_evening(self):
        page = self._get('occasion.anna', self.url).text
        for text in ('Testmiddagen', 'Bos ljus brann ner', 'Testcider', '2022',
                     'Bo Bordsgäst: Gillar', f'/my/recipes/{self.recipe.id}', self.photo_url):
            self.assertIn(text, page)
        self.assertNotIn('occasion.outsider:', page, 'Bara dem som var med')
        overview = self.url_open('/my/occasions').text
        self.assertIn('Testmiddagen', overview)
        self.assertNotIn('Främmande lunch', overview)
        self.assertIn('/my/occasions', self.url_open('/my').text)

    def test_food_text_is_a_bullet_list(self):
        self.occasion.food_text = 'Soppa\n\n- Vildand\n'
        page = self._get('occasion.anna', self.url).text
        self.assertIn('<li>Soppa</li>', page)
        self.assertIn('<li>Vildand</li>', page)
        self.assertNotIn('<li></li>', page)

    def test_recipe_picture_follows_the_rights(self):
        image_url = f'/my/recipes/{self.recipe.id}/image'
        self.assertNotIn(image_url, self._get('occasion.anna', self.url).text)
        self.recipe.sudo().write({'image_1920': _photo()})
        self.assertIn(image_url, self._get('occasion.anna', self.url).text)
        self.assertEqual(self.url_open(image_url).status_code, 200)
        # Från nätet utan adress att fråga på: andras bild visas inte.
        self.recipe.sudo().write({'url': 'https://example.com/recept', 'image_is_own': False})
        self.assertNotIn(image_url, self._get('occasion.anna', self.url).text)

    def test_creator_and_host_see_it(self):
        for login in ('occasion.creator', 'occasion.host.portal'):
            self.assertEqual(self._get(login, self.url).status_code, 200, login)
            self.assertEqual(self.url_open(self.photo_url).status_code, 200, login)

    def test_others_see_nothing(self):
        for login in ('occasion.outsider', 'occasion.member'):
            for url in (self.url, self.photo_url):
                self.assertEqual(self._get(login, url).status_code, 404, f'{login} {url}')
            self.assertNotIn('Testmiddagen', self.url_open('/my/occasions').text, login)

    def test_photo_of_another_occasion_is_not_reachable(self):
        url = f'{self.url}/photo/{self.other.photo_ids.id}'
        self.assertEqual(self._get('occasion.anna', url).status_code, 404)

    def test_photo_is_served_without_metadata(self):
        response = self._get('occasion.anna', self.photo_url)
        self.assertEqual(response.headers['Content-Type'], 'image/jpeg')
        with Image.open(io.BytesIO(response.content)) as image:
            self.assertFalse(dict(image.getexif()))

    def test_drink_picture(self):
        drink = self.occasion.drink_ids
        url = f'{self.url}/drink/{drink.id}/image'
        self.assertNotIn(url, self._get('occasion.anna', self.url).text)
        self.assertEqual(self.url_open(url).status_code, 404, 'Ingen bild än')
        drink.beverage_id.sudo().image = _photo()
        self.assertIn(url, self._get('occasion.anna', self.url).text)
        response = self.url_open(url)
        self.assertEqual(response.headers['Content-Type'], 'image/jpeg')
        with Image.open(io.BytesIO(response.content)) as image:
            self.assertFalse(dict(image.getexif()))
        self.assertEqual(self._get('occasion.outsider', url).status_code, 404)
        # Drycken nås bara genom sitt eget tillfälle.
        self.other.drink_ids.beverage_id.sudo().image = _photo()
        foreign = f'{self.url}/drink/{self.other.drink_ids.id}/image'
        self.assertEqual(self._get('occasion.anna', foreign).status_code, 404)

    def test_declined_recipe_is_hidden(self):
        self.recipe.sudo().write({'consent_state': 'declined'})
        for url in (self.url, '/my/occasions'):
            self.assertNotIn('Testgryta', self._get('occasion.anna', url).text, url)

    def test_anonymous_is_sent_to_login(self):
        self.authenticate(None, None)
        self.assertIn('/web/login', self.url_open(self.url).url)

    def test_preview_is_for_system_administrators(self):
        new_test_user(self.env, login='occasion.admin', password=PASSWORD,
                      groups='base.group_user,base.group_system')
        base = f'/my/preview/{self.anna.partner_id.id}/occasions'
        urls = (base, f'{base}/{self.occasion.id}',
                f'{base}/{self.occasion.id}/photo/{self.occasion.photo_ids.id}')
        for url in urls:
            self.assertEqual(self._get('occasion.admin', url).status_code, 200, url)
            self.assertEqual(self._get('occasion.outsider', url).status_code, 404, url)
        # Förhandsvisningen visar bara det personen själv får se.
        self.assertEqual(
            self._get('occasion.admin', f'{base}/{self.other.id}').status_code, 404)

    def test_privacy_text_mentions_the_table(self):
        page = self._get('occasion.anna', '/my/food/privacy').text
        self.assertIn('o_food_privacy_occasions', page)
