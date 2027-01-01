import re
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestRecipeConsent(HttpCase):

    def setUp(self):
        super().setUp()
        self.host = new_test_user(
            self.env, login='consent.host', email='host@example.com',
            groups='base.group_user,base.group_partner_manager,'
                   'clio_food.group_clio_food_user')
        self.author = self.env['res.partner'].with_user(self.host).create(
            {'name': 'Upphov', 'email': 'author@example.com'})
        self.recipe = self.env['clio.food.recipe'].with_user(self.host).create({
            'name': 'Lånad gryta', 'ingredient_text': '# Såsen\n1 dl grädde',
            'rights_basis': 'other', 'author_id': self.author.id})

    def _send(self):
        sent = []
        mail_class = type(self.env['mail.mail'])
        with patch.object(mail_class, 'send', autospec=True,
                          side_effect=lambda mails, **kw: sent.extend(mails.mapped('body_html'))):
            self.author.action_send_recipe_link()
        return sent

    def _link(self):
        self._send()
        return f'/recipe-consent/{self.author.sudo().recipe_consent_token}'

    def _answer(self, url, answer):
        page = self.url_open(url).text
        csrf = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
        response = self.url_open(url, data={'csrf_token': csrf, f'answer_{self.recipe.id}': answer})
        self.env.invalidate_all()
        return response

    def test_link_goes_only_to_the_author(self):
        body = self._send()[0]
        token = self.author.sudo().recipe_consent_token
        self.assertIn(f'/recipe-consent/{token}', body)
        with self.assertRaises(AccessError):
            self.author.read(['recipe_consent_token'])
        self.assertNotIn(token, ' '.join(self.author.sudo().message_ids.mapped('body')))

    def test_own_address_is_refused(self):
        self.author.email = 'HOST@example.com'
        with self.assertRaises(UserError):
            self.author.action_send_recipe_link()

    def test_consent_cannot_be_written_by_hand(self):
        with self.assertRaises(AccessError):
            self.recipe.write({'consent_state': 'approved'})

    def test_opening_changes_nothing_and_answer_can_change(self):
        url = self._link()
        page = self.url_open(url).text
        self.assertIn('Lånad gryta', page)
        self.assertNotIn('# Såsen', page)
        self.env.invalidate_all()
        self.assertFalse(self.recipe.consent_state)
        self._answer(url, 'yes')
        self.assertEqual(self.recipe.consent_state, 'approved')
        self.assertEqual(self.recipe.consent_email, 'author@example.com')
        self.assertTrue(self.recipe.consent_text)
        self.assertEqual(self.author.authored_approved_count, 1)
        self._answer(url, 'no')
        self.assertEqual(self.recipe.consent_state, 'declined')
        self.assertFalse(self.recipe.consent_text)

    def test_declined_recipe_is_hidden_but_stays_answerable(self):
        url = self._link()
        self._answer(url, 'no')
        Recipe = self.env['clio.food.recipe']
        self.assertNotIn(self.recipe, Recipe.search(Recipe._shown_domain()))
        rows = self.env['clio.food.recipe.choose']._verdicts(self.host.partner_id)
        self.assertNotIn(self.recipe.id, [row['recipe_id'] for row in rows])
        self.assertNotIn(self.recipe, Recipe._suggest_for(self.host.partner_id))
        self.authenticate(None, None)
        viewer = new_test_user(
            self.env, login='consent.viewer', password='consent-viewer-pw',
            groups='base.group_portal,clio_food_recipe.group_clio_food_recipe_portal')
        self.authenticate(viewer.login, 'consent-viewer-pw')
        self.assertNotIn('Lånad gryta', self.url_open('/my/recipes').text)
        self.assertEqual(self.url_open(f'/my/recipes/{self.recipe.id}').status_code, 404)
        self.assertIn('Lånad gryta', self.url_open(url).text)
        self.author.email = 'other@example.com'
        self.assertEqual(self.recipe.consent_state, 'declined')

    def test_new_address_closes_link_and_drops_consent(self):
        url = self._link()
        self._answer(url, 'yes')
        self.author.email = 'other@example.com'
        self.assertFalse(self.recipe.consent_state)
        self.assertEqual(self.url_open(url).status_code, 404)

    def test_wrong_token_and_other_recipes(self):
        other = self.env['clio.food.recipe'].create({'name': 'Hemlig rätt'})
        url = self._link()
        self.assertNotIn('Hemlig rätt', self.url_open(url).text)
        self.assertEqual(self.url_open(f'{url}/image/{other.id}').status_code, 404)
        self.assertEqual(self.url_open('/recipe-consent/fel').status_code, 404)

    def test_own_change_of_address_keeps_consent(self):
        url = self._link()
        self._answer(url, 'yes')
        user = new_test_user(
            self.env, login='consent.author', groups='base.group_portal',
            partner_id=self.author.id, email='author@example.com')
        self.assertEqual(self.recipe.consent_state, 'approved')
        self.author.with_user(user).sudo().write({'email': 'new@example.com'})
        self.assertEqual(self.recipe.consent_state, 'approved')
