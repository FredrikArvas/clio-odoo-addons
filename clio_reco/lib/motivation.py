"""Motiveringstext: prompt (för LLM) och mall (reserv). Ingen Odoo, ingen I/O.

Integritet: in hit kommer bara titel, upphovsperson, genre och siffror.
Inga namn på personer eller tvillingar skickas till LLM.
"""
from __future__ import annotations

import json

CONFIDENCE_LABELS = {'high': 'hög', 'medium': 'medel', 'low': 'låg'}

SYSTEM_PROMPT = (
    "Du skriver korta, sakliga motiveringar på svenska till en bokklubb eller "
    "familj som ska välja nästa bok eller film. Du får bara titel, upphovsperson, "
    "genre och statistik från en lokal rekommendationsmotor. Hitta inte på "
    "handling, priser eller fakta som inte står i underlaget utöver allmänt känd "
    "kunskap om verket. Nämn inga personer. Högst två meningar per verk."
)

USER_PROMPT_TEMPLATE = (
    "Gruppen har {persons} personer. För varje verk nedan: skriv en motivering "
    "som förklarar varför det passar gruppen, utifrån att smaktvillingar (personer "
    "med liknande smak) har gillat det. Svara ENDAST med JSON: "
    '{{"motiveringar": [{{"id": <id>, "text": "<motivering>"}}]}}\n\n'
    "Underlag:\n{items}"
)


def llm_items(recommendations: list[dict]) -> list[dict]:
    """Minimerat underlag till LLM — bara tillåtna fält."""
    items = []
    for r in recommendations:
        item = {
            'id': r['work_id'],
            'titel': r['title'],
            'upphov': r.get('author') or '',
            'genre': r.get('genres') or [],
            'tvillingar_som_gillat': r['liker_count'],
            'gemensamma_verk_i_snitt': r['mean_overlap'],
            'konfidens': CONFIDENCE_LABELS.get(r['confidence'], r['confidence']),
        }
        if r['twin_avg']:
            item['tvillingars_snittbetyg'] = r['twin_avg']
        items.append(item)
    return items


def build_user_prompt(recommendations: list[dict], person_count: int) -> str:
    items = json.dumps(llm_items(recommendations), ensure_ascii=False, indent=1)
    return USER_PROMPT_TEMPLATE.format(persons=person_count, items=items)


def parse_llm_response(text: str, valid_ids) -> dict:
    """{work_id: text}. Ogiltigt svar ⇒ tom dict (mallen tar över)."""
    start, end = text.find('{'), text.rfind('}')
    if start < 0 or end <= start:
        return {}
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return {}
    result = {}
    for item in data.get('motiveringar', []) if isinstance(data, dict) else []:
        try:
            work_id = int(item.get('id'))
        except (TypeError, ValueError, AttributeError):
            continue
        motivation = str(item.get('text') or '').strip()
        if work_id in valid_ids and motivation:
            result[work_id] = motivation[:600]
    return result


def template_text(rec: dict) -> str:
    """Reservmotivering utan LLM."""
    likers = rec['liker_count']
    twins = f"{likers} smaktvilling{'ar' if likers != 1 else ''}"
    if rec['twin_avg']:
        parts = [f"{twins} gav i snitt {rec['twin_avg']:.1f} av 5".replace('.', ',')]
    else:
        parts = [f'{twins} har gillat den']
    if rec.get('mean_overlap'):
        parts.append(f"ni delar i snitt {rec['mean_overlap']:.0f} verk med dem")
    if rec.get('genres'):
        parts.append('genre: ' + ', '.join(rec['genres'][:2]))
    text = '; '.join(parts) + '.'
    text = text[0].upper() + text[1:]
    if rec.get('wished_in_group'):
        text += ' Finns redan på någons vill-läsa-lista.'
    if rec.get('read_in_group'):
        text += f" {rec['read_in_group']} i gruppen har redan läst/sett den."
    if rec.get('is_relaxed'):
        text += ' (Svagt underlag — bara en tvilling.)'
    return text
