from . import models
from . import controllers


def post_init_hook(env):
    # Ta bort CMS-sidan /jubileum som annars skuggar controller-routen
    env["website.page"].search([("url", "=", "/jubileum")]).unlink()
