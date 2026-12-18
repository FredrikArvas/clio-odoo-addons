# Plan: Byt source Char → Many2one i clio.media.article

**Datum:** 2026-11-21  
**Status:** Förslag — ej påbörjad  
**Repo:** clio-odoo-addons (19.0)

---

## Problem

`clio.media.article.source` är ett `fields.Char` — fri text, ingen validering,
ingen koppling till källregistret. Användaren kan skriva vad som helst.
Vidare är `clio.media.source` för smal för manuella poster (URL required, bara RSS).

---

## Mål

- Formuläret visar en dropdown med kända källor
- Nya källor kan skapas inline (Odoo quick-create)
- Vigil-agentens skriptkod behöver minimala ändringar
- Befintlig data migreras utan dataförlust

---

## Steg

### 1. Utvidga `clio.media.source` (clio_media)

Filen: `clio_media/models/clio_media_source.py`

- Gör `url` optional (`required=False`)
- Lägg till source_type-alternativ: `podcast`, `web`, `manual`, `archive`
- Lägg till `domain`-fält om det behövs (ufo / ai / general)

### 2. Byt fält på `clio.media.article` (clio_media)

Filen: `clio_media/models/clio_media_article.py`

```python
# Ersätt:
source = fields.Char(string="Källa")

# Med:
source_id = fields.Many2one(
    comodel_name = "clio.media.source",
    string       = "Källa",
    ondelete     = "set null",
    index        = True,
)
source = fields.Char(
    string  = "Källnamn (text)",
    related = "source_id.name",
    store   = True,
    readonly = True,
)
```

`source` blir ett computed/related-fält som hålls i sync automatiskt —
agentskripten som *läser* `article.source` fortsätter fungera utan ändringar.

### 3. Agentskript: skriv source_id istället för source

Berörda filer (kontrollera med grep):
- `clio-vigil/odoo_writer.py`
- `clio-uap/main.py` och `uap_classify.py`
- Övriga som skriver `source=` på article

Ändringen: slå upp eller skapa `clio.media.source` via namn,
skicka `source_id=<id>` istället för `source="Riksarkivet"`.

Hjälpfunktion i `clio_core` eller i varje agent:

```python
def get_or_create_source(env, name, url=None, source_type="manual"):
    src = env["clio.media.source"].search([("name", "=", name)], limit=1)
    if not src:
        src = env["clio.media.source"].create({
            "name": name, "url": url or "", "source_type": source_type
        })
    return src.id
```

### 4. Migreringsskript (Odoo shell)

```python
# Kör en gång efter deploy
articles = env["clio.media.article"].search([
    ("source_id", "=", False),
    ("source", "!=", False),
])
for name in set(articles.mapped("source")):
    src = env["clio.media.source"].search([("name", "=", name)], limit=1)
    if not src:
        src = env["clio.media.source"].create({
            "name": name, "source_type": "manual"
        })
    articles.filtered(lambda a: a.source == name).write({"source_id": src.id})
env.cr.commit()
```

### 5. Vy-uppdatering (clio_media)

Filen: `clio_media/views/clio_media_article_views.xml`

- Byt `<field name="source"/>` mot `<field name="source_id"/>` i formulär och lista
- Lägg till `<field name="source_id"/>` i sökvyn

### 6. Versionsbump och test

- Bumpa `clio_media` version
- Kör `pytest` för berörda moduler
- Manuellt verifiera: skapa artikel, välj källa i dropdown, spara

---

## Risker

| Risk | Mitigation |
|------|-----------|
| Agentskript som skriver `source=` slutar sätta källan | Steg 3 — grep + uppdatera alla writers |
| Befintlig data hänger utan source_id | Steg 4 — migreringsskript |
| `clio.media.source` saknar poster för alla strängvärden | Migreringen skapar dem |

---

## Filer att ändra

```
clio-odoo-addons/
  clio_media/
    models/clio_media_source.py      ← utvidga (url optional, fler typer)
    models/clio_media_article.py     ← source → source_id + related
    views/clio_media_article_views.xml ← byt fält i vy
    __manifest__.py                  ← versionsbump
  clio_vigil/
    (odoo_writer.py via clio-tools)  ← source_id istället för source
clio-tools/
  clio-vigil/odoo_writer.py         ← get_or_create_source
  clio-uap/main.py + uap_classify.py ← get_or_create_source
```
