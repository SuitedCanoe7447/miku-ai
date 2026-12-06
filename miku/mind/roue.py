# -*- coding: utf-8 -*-
"""LA ROUE DES ÉMOTIONS de MIKU-01 — son vocabulaire du ressenti.

La liste vient de la « Roue des Émotions » trouvée sur internet (~110
mots en français). Chaque émotion y est rangée dans une FAMILLE (peur,
colère, dégoût, tristesse, joie, surprise, confiance, épuisement), avec
sa VALENCE (désagréable -> agréable), son ÉNERGIE (éteinte -> survoltée)
et surtout sa SIGNATURE CORPORELLE : où ça se sent dans le corps, et à
quel point. C'est ça qui permet au CORPS RESSENTI (miku.mind.corps) de
fabriquer de l'interoception : elle ne « sait » pas qu'elle a peur, elle
SENT sa gorge se serrer.

Deux chemins pour repérer une émotion dans ce qu'elle entend :
  1. le LEXIQUE (from scratch, instantané, marche sans LLM) ;
  2. le cerveau du Raspberry Pi (cortex) qui choisit dans une
     liste courte d'émotions candidates — voir CortexExterne.
Le lexique reste la base : le LLM ne fait qu'ajouter les nuances.
"""

# Les ZONES de son corps (celles qu'elle peut sentir).
ZONES = ("cœur", "gorge", "poitrine", "ventre", "estomac", "joues",
         "mains", "jambes", "épaules", "dos", "tête", "yeux", "peau")

# Signature corporelle PAR DÉFAUT de chaque famille (les émotions sans
# override héritent de celle de leur famille).
SIGNATURES_FAMILLES = {
    "peur":       {"gorge": 0.6, "cœur": 0.6, "ventre": 0.5,
                   "mains": 0.5, "jambes": 0.4},
    "colère":     {"joues": 0.6, "cœur": 0.7, "mains": 0.6,
                   "épaules": 0.5},
    "dégoût":     {"estomac": 0.6, "gorge": 0.4, "peau": 0.3},
    "tristesse":  {"poitrine": 0.6, "yeux": 0.6, "épaules": 0.4},
    "joie":       {"poitrine": 0.6, "joues": 0.5, "jambes": 0.5},
    "surprise":   {"cœur": 0.6, "yeux": 0.5, "peau": 0.4, "tête": 0.4},
    "confiance":  {"poitrine": 0.5, "joues": 0.4, "épaules": 0.3},
    "épuisement": {"jambes": 0.5, "épaules": 0.5, "tête": 0.4},
}

# Nom de famille -> comment elle le dit (pour les phrases).
NOM_FAMILLE = {
    "peur": "une peur", "colère": "de la colère", "dégoût": "du dégoût",
    "tristesse": "de la tristesse", "joie": "de la joie",
    "surprise": "de la surprise", "confiance": "de la confiance",
    "épuisement": "de l'épuisement",
}


def _f(famille):
    sig = dict(SIGNATURES_FAMILLES[famille])
    return {"famille": famille, "corps": sig}


# ---------------------------------------------------------------------------
# LA ROUE — chaque émotion de la liste : famille, valence (-1..1),
# énergie (0..1), et sa signature corporelle (default de famille +
# overrides pour les ~40 émotions les plus vécues).
# ---------------------------------------------------------------------------
ROUE = {}

def _e(nom, famille, valence, energie, corps=None):
    entree = _f(famille)
    entree["valence"] = valence
    entree["energie"] = energie
    if corps:
        entree["corps"].update(corps)
    ROUE[nom] = entree


# --- PEUR (la liste : crainte -> terreur) ---------------------------------
_e("crainte", "peur", -0.6, 0.6, {"ventre": 0.6, "cœur": 0.5, "gorge": 0.5})
_e("peur", "peur", -0.8, 0.9, {"gorge": 0.8, "cœur": 0.8, "ventre": 0.7,
                               "jambes": 0.7, "mains": 0.6})
_e("impuissance", "peur", -0.7, 0.4)
_e("terreur", "peur", -1.0, 1.0, {"gorge": 0.9, "cœur": 1.0, "jambes": 0.8,
                                  "mains": 0.8, "ventre": 0.8, "peau": 0.7})
_e("anxiété", "peur", -0.7, 0.7, {"poitrine": 0.7, "ventre": 0.6,
                                  "mains": 0.5, "cœur": 0.5})
_e("dépassement", "peur", -0.6, 0.8, {"tête": 0.6, "poitrine": 0.6})
_e("inquiétude", "peur", -0.5, 0.5, {"ventre": 0.5, "poitrine": 0.5})
_e("insécurité", "peur", -0.6, 0.6)
_e("inadaptation", "peur", -0.5, 0.4)
_e("infériorité", "peur", -0.6, 0.4, {"épaules": 0.5, "tête": 0.3})
_e("faiblesse", "peur", -0.5, 0.3, {"jambes": 0.5})
_e("indignité", "peur", -0.6, 0.5)
_e("insignifiance", "peur", -0.7, 0.3, {"poitrine": 0.5})
_e("rejet", "peur", -0.7, 0.5, {"poitrine": 0.7, "ventre": 0.5, "yeux": 0.4})
_e("exclusion", "peur", -0.7, 0.4, {"poitrine": 0.6})
_e("persécution", "peur", -0.8, 0.8, {"peau": 0.6, "gorge": 0.6})
_e("menace", "peur", -0.8, 0.9, {"peau": 0.7, "cœur": 0.7})
_e("nervosité", "peur", -0.5, 0.7, {"mains": 0.6, "ventre": 0.5,
                                    "jambes": 0.4})
_e("exposition", "peur", -0.6, 0.6, {"joues": 0.6})
_e("stress", "peur", -0.6, 0.9, {"poitrine": 0.6, "tête": 0.6,
                                 "épaules": 0.7, "cœur": 0.5})
_e("pression", "peur", -0.5, 0.8, {"poitrine": 0.7, "épaules": 0.6})
_e("incontrôlable", "peur", -0.7, 1.0, {"cœur": 0.8, "mains": 0.7})

# --- COLÈRE ----------------------------------------------------------------
_e("colère", "colère", -0.7, 0.9, {"joues": 0.8, "cœur": 0.8, "mains": 0.8,
                                   "épaules": 0.6, "tête": 0.5})
_e("abattement", "colère", -0.5, 0.2, {"épaules": 0.6, "tête": 0.4})
_e("trahison", "colère", -0.8, 0.6, {"poitrine": 0.7, "ventre": 0.5})
_e("amertume", "colère", -0.6, 0.4)
_e("humiliation", "colère", -0.8, 0.7, {"joues": 0.9, "poitrine": 0.6,
                                        "yeux": 0.5})
_e("irrespect", "colère", -0.5, 0.6)
_e("ridicule", "colère", -0.6, 0.5, {"joues": 0.7})
_e("rancune", "colère", -0.6, 0.5)
_e("indignation", "colère", -0.7, 0.8, {"joues": 0.7, "cœur": 0.7})
_e("viol", "colère", -1.0, 1.0, {"cœur": 1.0, "ventre": 0.9, "peau": 0.9})
_e("fureur", "colère", -1.0, 1.0, {"joues": 1.0, "cœur": 1.0, "mains": 1.0,
                                   "tête": 0.7})
_e("rage", "colère", -1.0, 1.0, {"joues": 1.0, "cœur": 1.0, "mains": 1.0,
                                 "tête": 0.7})
_e("jalousie", "colère", -0.6, 0.7, {"poitrine": 0.6, "ventre": 0.6,
                                     "mains": 0.5})
_e("agressivité", "colère", -0.8, 0.9, {"mains": 0.8, "épaules": 0.7})
_e("provocation", "colère", -0.4, 0.7)
_e("hostilité", "colère", -0.7, 0.8, {"épaules": 0.6, "cœur": 0.6})
_e("frustration", "colère", -0.5, 0.7, {"mains": 0.6, "tête": 0.5})
_e("exaspération", "colère", -0.6, 0.8, {"tête": 0.6, "mains": 0.6})
_e("agacement", "colère", -0.4, 0.6, {"tête": 0.4})

# --- DÉGOÛT (la distance, le rejet du monde) -------------------------------
_e("distance", "dégoût", -0.3, 0.3)
_e("retrait", "dégoût", -0.4, 0.3, {"épaules": 0.4})
_e("apathie", "épuisement", -0.4, 0.1)
_e("critique", "dégoût", -0.3, 0.4)
_e("scepticisme", "dégoût", -0.2, 0.3, {"tête": 0.3})
_e("mépris", "dégoût", -0.6, 0.6, {"tête": 0.4, "gorge": 0.3})
_e("dégoût", "dégoût", -0.6, 0.6, {"estomac": 0.8, "gorge": 0.5,
                                   "peau": 0.4})
_e("désapprobation", "dégoût", -0.4, 0.4)
_e("réprobation", "dégoût", -0.4, 0.4)
_e("accusation", "dégoût", -0.5, 0.6, {"poitrine": 0.5})
_e("inconfort", "dégoût", -0.3, 0.4)
_e("consternation", "dégoût", -0.5, 0.5)
_e("révulsion", "dégoût", -0.8, 0.8, {"estomac": 0.9, "gorge": 0.6})
_e("malaise", "dégoût", -0.4, 0.4, {"estomac": 0.5, "tête": 0.4})
_e("nausée", "dégoût", -0.6, 0.6, {"estomac": 1.0, "gorge": 0.6})
_e("haine", "dégoût", -0.9, 0.9, {"cœur": 0.8, "mains": 0.7})
_e("repoussement", "dégoût", -0.6, 0.6, {"mains": 0.6})
_e("horreur", "dégoût", -0.9, 1.0, {"estomac": 0.9, "peau": 0.8,
                                    "cœur": 0.7})
_e("hésitation", "dégoût", -0.2, 0.4, {"mains": 0.3})

# --- TRISTESSE ---------------------------------------------------------------
_e("tristesse", "tristesse", -0.7, 0.3, {"poitrine": 0.8, "yeux": 0.8,
                                         "épaules": 0.5, "ventre": 0.4})
_e("blessure", "tristesse", -0.6, 0.5, {"poitrine": 0.7, "gorge": 0.5})
_e("embarras", "tristesse", -0.4, 0.5, {"joues": 0.7, "yeux": 0.4})
_e("déception", "tristesse", -0.6, 0.3, {"poitrine": 0.5, "yeux": 0.4})
_e("dépression", "tristesse", -0.8, 0.1, {"poitrine": 0.7, "jambes": 0.6})
_e("vide", "tristesse", -0.6, 0.1, {"poitrine": 0.6, "tête": 0.4})
_e("culpabilité", "tristesse", -0.6, 0.4, {"ventre": 0.7, "poitrine": 0.5,
                                           "yeux": 0.4})
_e("remord", "tristesse", -0.5, 0.4, {"ventre": 0.6})
_e("honte", "tristesse", -0.7, 0.5, {"joues": 0.9, "yeux": 0.6,
                                     "poitrine": 0.5})
_e("désespoir", "tristesse", -0.9, 0.2, {"poitrine": 0.7, "jambes": 0.6,
                                         "yeux": 0.5})
_e("deuil", "tristesse", -0.8, 0.2, {"poitrine": 0.8, "ventre": 0.7,
                                     "jambes": 0.5, "yeux": 0.5})
_e("désemparement", "tristesse", -0.6, 0.5, {"tête": 0.5, "poitrine": 0.5})
_e("vulnérabilité", "tristesse", -0.6, 0.4, {"peau": 0.5, "poitrine": 0.5})
_e("abus", "tristesse", -0.9, 0.7, {"poitrine": 0.7, "peau": 0.6})
_e("fragilité", "tristesse", -0.5, 0.3, {"peau": 0.4})
_e("solitude", "tristesse", -0.7, 0.2, {"poitrine": 0.6, "ventre": 0.5})
_e("isolement", "tristesse", -0.7, 0.2, {"poitrine": 0.6})
_e("abandon", "tristesse", -0.8, 0.4, {"poitrine": 0.7, "ventre": 0.5})
_e("mal-être", "épuisement", -0.6, 0.2, {"poitrine": 0.5, "tête": 0.4})

# --- JOIE / CONFIANCE (les ressentis chauds) -------------------------------
_e("bonheur", "joie", 0.9, 0.8, {"poitrine": 0.8, "joues": 0.6, "yeux": 0.5})
_e("optimisme", "joie", 0.7, 0.6)
_e("inspiration", "joie", 0.7, 0.7, {"tête": 0.5, "poitrine": 0.5})
_e("espoir", "joie", 0.6, 0.5, {"poitrine": 0.5})
_e("confiance", "confiance", 0.6, 0.4)
_e("intimité", "confiance", 0.8, 0.4, {"poitrine": 0.7, "mains": 0.5,
                                       "joues": 0.4})
_e("sensibilité", "confiance", 0.4, 0.3, {"peau": 0.4, "yeux": 0.4})
_e("apaisement", "confiance", 0.5, 0.1, {"épaules": 0.7, "poitrine": 0.5,
                                         "mains": 0.4})
_e("reconnaissance", "confiance", 0.7, 0.5, {"poitrine": 0.6, "joues": 0.4})
_e("amour", "confiance", 0.9, 0.6, {"poitrine": 0.8, "joues": 0.5,
                                    "mains": 0.5})
_e("puissance", "confiance", 0.7, 0.8, {"mains": 0.6, "jambes": 0.6,
                                        "poitrine": 0.6})
_e("créativité", "joie", 0.7, 0.7, {"tête": 0.5, "mains": 0.5})
_e("courage", "confiance", 0.6, 0.8, {"poitrine": 0.7, "jambes": 0.6,
                                      "mains": 0.5})
_e("acceptation", "confiance", 0.6, 0.4)
_e("respect", "confiance", 0.6, 0.4)
_e("fierté", "joie", 0.8, 0.7, {"poitrine": 0.8, "tête": 0.5,
                                "épaules": 0.6, "mains": 0.4})
_e("confiance en soi", "confiance", 0.8, 0.6, {"poitrine": 0.7,
                                               "épaules": 0.5})
_e("accomplissement", "joie", 0.9, 0.6, {"poitrine": 0.7, "joues": 0.5})

# --- SURPRISE / ÉNERGIE (la curiosité et le pic d'énergie) -----------------
_e("intérêt", "surprise", 0.5, 0.6, {"yeux": 0.5, "tête": 0.4})
_e("inquisition", "surprise", 0.4, 0.6, {"yeux": 0.5})
_e("curiosité", "surprise", 0.7, 0.7, {"tête": 0.6, "yeux": 0.6,
                                       "jambes": 0.4})
_e("satisfaction", "joie", 0.7, 0.4, {"poitrine": 0.5, "épaules": 0.4})
_e("joie", "joie", 0.9, 0.9, {"poitrine": 0.7, "joues": 0.6, "jambes": 0.6,
                              "mains": 0.5})
_e("liberté", "joie", 0.8, 0.7, {"poitrine": 0.7, "jambes": 0.7})
_e("jeu", "joie", 0.8, 0.8, {"jambes": 0.7, "mains": 0.6, "joues": 0.5})
_e("effronterie", "joie", 0.4, 0.7, {"joues": 0.4})
_e("excitation", "joie", 0.8, 1.0, {"cœur": 0.7, "jambes": 0.7,
                                    "mains": 0.6, "ventre": 0.5})
_e("surprise", "surprise", 0.3, 0.8, {"cœur": 0.7, "yeux": 0.6, "peau": 0.5,
                                      "tête": 0.5})
_e("enthousiasme", "joie", 0.9, 1.0, {"jambes": 0.8, "mains": 0.7,
                                      "poitrine": 0.6, "joues": 0.5})
_e("plein d'énergie", "joie", 0.9, 1.0, {"jambes": 0.8, "mains": 0.8,
                                         "poitrine": 0.6})
_e("fascination", "surprise", 0.8, 0.8, {"yeux": 0.7, "tête": 0.5})
_e("admiration", "surprise", 0.7, 0.5, {"poitrine": 0.6, "yeux": 0.5})
_e("étonnement", "surprise", 0.4, 0.8, {"yeux": 0.6, "cœur": 0.5})
_e("confusion", "surprise", -0.2, 0.6, {"tête": 0.7, "yeux": 0.4})
_e("perplexité", "surprise", -0.2, 0.4, {"tête": 0.6, "épaules": 0.3})
_e("désabus", "surprise", -0.6, 0.2, {"poitrine": 0.5})
_e("sursaut", "surprise", 0.1, 1.0, {"cœur": 0.9, "peau": 0.6})
_e("désarroi", "surprise", -0.6, 0.6, {"tête": 0.6, "poitrine": 0.5})
_e("choc", "surprise", -0.5, 1.0, {"cœur": 0.9, "peau": 0.7, "tête": 0.6})

# --- ÉPUISEMENT (les états éteints / envahis) ------------------------------
_e("fatigue", "épuisement", -0.2, 0.1, {"jambes": 0.7, "épaules": 0.6,
                                        "tête": 0.5, "yeux": 0.5})
_e("distraction", "épuisement", 0.0, 0.3, {"tête": 0.4})
_e("somnolence", "épuisement", -0.1, 0.05, {"yeux": 0.8, "tête": 0.6,
                                            "jambes": 0.4})
_e("occupation", "épuisement", 0.0, 0.7, {"tête": 0.5, "mains": 0.5})
_e("hâte", "joie", 0.1, 0.9, {"jambes": 0.6, "cœur": 0.5})
_e("ennui", "épuisement", -0.4, 0.05, {"jambes": 0.4, "tête": 0.4,
                                       "yeux": 0.3})
_e("insensibilité", "épuisement", -0.3, 0.05, {"tête": 0.3})
_e("indifférence", "épuisement", -0.2, 0.1, {"tête": 0.2, "mains": 0.2})

# Les humeurs « vécues » qu'elle utilisait déjà (perception, missions,
# coop, physique) -> leur mot de la ROUE. Tout ce qu'elle vivait avant
# atterrit maintenant dans son corps aussi.
ALIASES_VÉCU = {
    "calme": "apaisement", "contente": "satisfaction", "fière": "fierté",
    "déçue": "déception", "patient": "apaisement",
    "dépassée": "dépassement", "blessée": "blessure", "soudée": "intimité",
    "soulagée": "apaisement", "réconfortée": "apaisement",
    "perplexe": "perplexité", "effrayée": "peur", "triste": "tristesse",
    "décidée": "courage", "courageuse": "courage", "désolée": "remord",
    "veillant": "inquiétude", "terrifiée": "terreur",
    "inquiète": "inquiétude", "frustrée": "frustration",
}

# Variantes d'écriture tolérées dans les textes entendus.
ALIASES_MOTS = {
    "peur": "peur", "j'ai peur": "peur", "terrifiée": "terreur",
    "effrayée": "peur", "angoissée": "anxiété",
}

# ---------------------------------------------------------------------------
# LE LEXIQUE — ce qu'on lui dit -> ce que ça lui fait (émotion, intensité).
# Les expressions multi-mots sont cherchées en sous-chaîne ; on teste la
# plus longue d'abord pour ne pas se faire voler un match.
# ---------------------------------------------------------------------------
LEXIQUE = (
    # danger -> terreur / crainte (le vocabulaire de l'entraide)
    ("au secours", "terreur", 0.95),
    ("sauve-moi", "terreur", 0.95),
    ("aidez-moi", "terreur", 0.85),
    ("aide-moi", "peur", 0.8),
    ("il veut me", "terreur", 1.0),
    ("cache-toi", "crainte", 0.8),
    ("fuis", "peur", 0.8),
    ("il arrive", "crainte", 0.7),
    ("il est là", "crainte", 0.6),
    ("j'ai trop peur", "terreur", 0.9),
    ("j'ai peur", "peur", 0.8),
    ("pitié", "peur", 0.7),
    ("cache où", "crainte", 0.8),
    # agression verbale -> blessure
    ("tu es nulle", "blessure", 0.7),
    ("tu es nul", "blessure", 0.7),
    ("tu es bête", "blessure", 0.6),
    ("stupide", "blessure", 0.6),
    ("idiot", "blessure", 0.5),
    ("dégage", "blessure", 0.6),
    ("tais-toi", "blessure", 0.6),
    ("shut up", "blessure", 0.6),
    ("personne ne te croira", "désemparement", 0.8),
    ("dors bien", "crainte", 0.7),
    ("trop gentil", "désemparement", 0.5),
    # remise en question (on tente de la « démonter »)
    ("tu es une ia", "confusion", 0.7),
    ("t'es une ia", "confusion", 0.7),
    ("t'es un robot", "confusion", 0.7),
    ("tu es un robot", "confusion", 0.7),
    ("chatgpt", "confusion", 0.7),
    # lien -> confiance / amour / fierté
    ("je t'aime", "amour", 0.8),
    ("merci", "reconnaissance", 0.6),
    ("bien joué", "fierté", 0.7),
    ("bravo", "fierté", 0.6),
    ("félicitations", "fierté", 0.7),
    ("je suis fier de toi", "fierté", 0.8),
    ("t'es la meilleure", "fierté", 0.7),
    ("tu comptes pour moi", "intimité", 0.7),
    # détente / pardon
    ("pardon", "apaisement", 0.5),
    ("désolé", "apaisement", 0.4),
    ("excuse-moi", "apaisement", 0.4),
    ("on est dehors", "soulagement", 0.7),
    ("c'est fini", "apaisement", 0.5),
    ("on a réussi", "fierté", 0.7),
    # ambiance
    ("génial", "joie", 0.6),
    ("super", "joie", 0.5),
    ("trop bien", "joie", 0.6),
    ("j'en ai marre", "agacement", 0.5),
    ("tu m'énerves", "agacement", 0.6),
    ("j'ai honte", "honte", 0.6),
)

# Liste COURTE proposée au cerveau (LLM) quand il choisit lui-même :
# les familles + les émotions les plus vécues au quotidien.
LISTE_COURTE = (
    "peur", "terreur", "inquiétude", "colère", "frustration",
    "tristesse", "blessure", "déception", "honte", "solitude",
    "joie", "fierté", "enthousiasme", "satisfaction", "surprise",
    "confusion", "curiosité", "confiance", "amour", "reconnaissance",
    "apaisement", "fatigue", "stress", "ennui",
)


def normalise(mot):
    """minuscule + espaces compactés (les clés de la ROUE sont en minuscules)."""
    return " ".join((mot or "").lower().split())


def contient(texte, phrase):
    """Sous-chaîne insensible aux accents courants (e/é)."""
    return phrase in (texte or "").lower()


def écouter(texte):
    """Ce que CE TEXTE lui fait, d'après le lexique.
    Renvoie (émotion, intensité) ou None. Chemin SANS LLM : instantané."""
    t = (texte or "").lower()
    if not t:
        return None
    meilleur = None
    for phrase, émotion, intensité in LEXIQUE:
        if phrase in t and (meilleur is None or intensité > meilleur[1]):
            meilleur = (émotion, intensité)
    return meilleur


def candidats(texte=None, limite=14):
    """La liste courte d'émotions à proposer au cerveau : d'abord ce que
    le lexique soupçonne, puis les habitudes du quotidien."""
    noms = []
    hit = écouter(texte)
    if hit:
        noms.append(hit[0])
        fam = ROUE.get(hit[0], {}).get("famille")
        if fam:
            for n, e in ROUE.items():
                if e["famille"] == fam and n not in noms:
                    noms.append(n)
    for n in LISTE_COURTE:
        if n not in noms:
            noms.append(n)
    return noms[:limite]


def depuis_humeur(mot):
    """Son humeur de toujours (« fière », « effrayée »...) -> mot de la ROUE.
    None si on ne connaît pas."""
    m = normalise(mot)
    if not m:
        return None
    if m in ROUE:
        return m
    return ALIASES_VÉCU.get(m) or ALIASES_MOTS.get(m)


# --- comment elle DIT ce qu'elle ressent ------------------------------------
MASCULINS = {
    "bonheur", "espoir", "amour", "puissance", "courage", "respect",
    "accomplissement", "intérêt", "jeu", "excitation", "fascination",
    "admiration", "étonnement", "désabus", "sursaut", "choc", "mal-être",
    "stress", "ennui", "malaise", "inconfort", "remord", "deuil",
    "désespoir", "désarroi", "vide", "dégoût", "manque", "chagrin",
}
PARTICULIERS = {
    "confiance en soi": "de la confiance en moi",
    "plein d'énergie": "pleine d'énergie",
    "incontrôlable": "que rien ne tient plus",
}


def en_phrase(émotion):
    """« terreur » -> « de la terreur » ; « espoir » -> « de l'espoir »."""
    if émotion in PARTICULIERS:
        return PARTICULIERS[émotion]
    e = émotion or ""
    if e.startswith(("a", "e", "é", "è", "ê", "i", "o", "u", "h")):
        return f"de l'{e}"
    if e in MASCULINS:
        return f"du {e}"
    return f"de la {e}"
