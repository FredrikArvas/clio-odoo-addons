"""Bruttolista med förslag till "Saknas något?" (ren Python).

{familjens xml-id: namnen}. Det som redan finns i databasen, som namn eller
annat namn, föreslås inte. Familjen avgör vilka allergier som träffar, så lägg
bara hit sådant som säkert hör dit, och inga sammansatta rätter.
"""

SUGGESTIONS = {
    'clio_food.item_fruit': [
        'Ananas', 'Apelsin', 'Avokado', 'Blåbär', 'Citron', 'Granatäpple', 'Jordgubbar',
        'Kiwi', 'Körsbär', 'Lingon', 'Melon', 'Nektarin', 'Persika', 'Plommon', 'Päron',
        'Rabarber', 'Vindruvor', 'Äpple'],
    'clio_food.group_vegetables': [
        'Aubergine', 'Blomkål', 'Broccoli', 'Brysselkål', 'Fänkål', 'Gurka', 'Kikärtor',
        'Linser', 'Morot', 'Palsternacka', 'Paprika', 'Pumpa', 'Sallad', 'Sparris', 'Spenat',
        'Tomat', 'Vitkål', 'Zucchini', 'Ärtor'],
    'clio_food.item_onion': ['Purjolök', 'Rödlök'],
    'clio_food.item_celery': ['Rotselleri'],
    'clio_food.item_soy': ['Tofu', 'Tempeh'],
    'clio_food.item_spices': [
        'Basilika', 'Dill', 'Ingefära', 'Kardemumma', 'Kryddnejlika', 'Muskot', 'Mynta',
        'Oregano', 'Persilja', 'Rosmarin', 'Timjan'],
    'clio_food.group_cereals': ['Bovete', 'Hirs', 'Quinoa'],
    'clio_food.item_wheat': ['Dinkel'],
    'clio_food.item_fish': [
        'Abborre', 'Ansjovis', 'Gädda', 'Makrill', 'Röding', 'Rödspätta', 'Sej', 'Tonfisk'],
    'clio_food.item_crustaceans': ['Havskräfta'],
    'clio_food.item_molluscs': ['Pilgrimsmussla'],
    'clio_food.item_milk': ['Crème fraiche', 'Gräddfil', 'Kvarg'],
    'clio_food.item_cheese': ['Cheddar', 'Fetaost', 'Mozzarella'],
    'clio_food.item_nuts': ['Macadamianötter', 'Paranötter', 'Pinjenötter'],
    'clio_food.group_nuts_seeds': ['Chiafrön', 'Solrosfrön', 'Vallmofrön'],
    'clio_food.item_meat': ['Kanin'],
    'clio_food.item_beef': ['Kalv'],
    'clio_food.item_poultry': ['Anka', 'Kalkon'],
    'clio_food.item_game': ['Renkött'],
    'clio_food.item_drinks': ['Juice', 'Kaffe', 'Läsk', 'Te'],
    'clio_food.group_sweets': ['Lönnsirap', 'Sirap'],
}
