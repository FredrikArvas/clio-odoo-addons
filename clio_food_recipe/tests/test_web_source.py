import base64
import io
import re

from PIL import Image

from odoo.tests import HttpCase, new_test_user, tagged

PASSWORD = 'web-source-test-pw'
GROUPS = 'base.group_portal,clio_food_recipe.group_clio_food_recipe_portal'


def picture(image_format='JPEG'):
    output = io.BytesIO()
    Image.new('RGB', (40, 30), 'red').save(output, image_format)
    return output.getvalue()


@tagged('post_install', '-at_install')
class TestWebSource(HttpCase):

    def setUp(self):
        super().setUp()
        self.adder = new_test_user(self.env, login='web.adder', password=PASSWORD, groups=GROUPS)
        self.cook = new_test_user(self.env, login='web.cook', password=PASSWORD, groups=GROUPS)
        self.recipe = self.env['clio.food.recipe'].create({
            'name': 'Nätkaka', 'ingredient_text': '1 dl grädde',
            'instructions': 'Vispa länge.', 'url': 'https://example.com/kaka',
            'image_1920': base64.b64encode(picture())})
        self.recipe.sudo().added_by_id = self.adder
        self.url = f'/my/recipes/{self.recipe.id}'

    def _page(self, user):
        self.authenticate(user.login, PASSWORD)
        return self.url_open(self.url).text

    def _upload(self, user, data, own=True):
        token = re.search(r'name="csrf_token" value="([^"]+)"', self._page(user)).group(1)
        response = self.url_open(
            f'{self.url}/photo', data=dict({'csrf_token': token}, **({'own_photo': '1'} if own else {})),
            files={'photo': ('foto.jpg', data, 'image/jpeg')})
        self.env.invalidate_all()
        return response

    def test_others_get_the_link_not_the_text_or_photo(self):
        page = self._page(self.cook)
        self.assertIn('1 dl grädde', page)
        self.assertIn('https://example.com/kaka', page)
        self.assertNotIn('Vispa länge', page)
        self.assertEqual(self.url_open(f'{self.url}/image').status_code, 404)
        self.assertIn('Vispa länge', self._page(self.adder))
        self.assertEqual(self.url_open(f'{self.url}/image').status_code, 200)

    def test_own_words_are_shown(self):
        self.recipe.is_own_words = True
        self.assertIn('Vispa länge', self._page(self.cook))

    def test_an_address_or_approval_lifts_the_limit(self):
        self.recipe.author_id = self.env['res.partner'].create(
            {'name': 'Bagare', 'website': 'https://example.com'})
        self.assertTrue(self.recipe.is_restricted)
        self.recipe.author_id.email = 'bagare@example.com'
        self.assertFalse(self.recipe.is_restricted)
        self.assertIn('Vispa länge', self._page(self.cook))

    def test_cook_adds_own_photo_and_it_is_protected(self):
        self._upload(self.cook, picture('PNG'))
        self.assertTrue(self.recipe.image_is_own)
        self.assertEqual(self.recipe.image_added_by_id, self.cook)
        self.assertEqual(self.url_open(f'{self.url}/image').status_code, 200)
        self.assertEqual(self._upload(self.adder, picture()).status_code, 404)

    def test_bad_upload_changes_nothing(self):
        self.assertIn('Fotot sparades inte', self._upload(self.cook, b'<svg/>').text)
        self.assertIn('Fotot sparades inte', self._upload(self.cook, picture(), own=False).text)
        self.assertFalse(self.recipe.image_is_own)
