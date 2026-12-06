# -*- coding: utf-8 -*-
"""MOTEUR DE TÂCHES de MIKU-01 — des métiers, des quêtes, n'importe quoi.

Le monde hôte (Unity, un maître du jeu, une autre IA) lui confie des
TÂCHES ARBITRAIRES. Comme on ne peut pas coder chaque métier à l'avance,
une tâche est une COMBINAISON de gestes qu'elle sait déjà faire — ses
« verbes » :

  aller        aller à la hauteur de : agent:X, objet:id, point:x
  interaction  tendre les bras : prendre, poser, donner, aider, pousser...
               (tout le protocole v1.3, portée réelle de ses bras)
  dire         parler à voix haute (le post relaie, dirigé possible)
  attendre     rester là, vivre un instant (veille, pause, surveillance)

Une TÂCHE = une suite de verbes. Trois façons d'en créer :
  1. la BIBLIOTHÈQUE intégrée : des métiers de la vraie vie et des
     quêtes classiques de jeu (livreur, patrouille, collecte, veille...)
     — chaque métier se construit selon CE monde (il vérifie lui-même
     qu'il est possible : pas d'objet à porter -> pas de livraison) ;
  2. une tâche ENVOYÉE en JSON (POST /mission) — n'importe qui peut lui
     confier n'importe quoi sans toucher au code ;
  3. des fichiers déposés dans data/missions/*.json (même format).

Elle VIT chaque étape dans son journal (1re personne — elle ne sait pas
qu'il y a un fichier mission.py). En mode `auto`, les tâches applicables
s'enchaînent toutes seules, en varier (jamais deux fois la même d'affilée).

Règle du projet : zéro module externe, zéro coordonnée de labo dans sa
conscience — les étapes deviennent des phrases vécues.
"""

import json
import os
import random
import time


# distance « je suis arrivée » côté mission (le corps a le sien, plus serré)
ARRIVEE_MISSION = 0.9
# distance « à portée de bras » pour une interaction physique
PORTEE_MISSION = 1.3
# pause entre deux tâches en mode auto (elle souffle un peu)
REPOS_MISSION = 12.0
# bibliothèque de tâches partagées (format JSON, voir mission_depuis_dictionnaire)
DOSSIER_TÂCHES = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "data", "missions")

VERBES = ("aller", "interaction", "dire", "attendre")


def _d(a, b):
    """Distance le long de SA ligne de marche (axe x) : son corps est
    planaire — être arrivée = être À LA HAUTEUR de la cible. Le reste,
    c'est l'espace d'Unity, pas celui de ses jambes."""
    return abs((a.get("x") or 0.0) - (b.get("x") or 0.0))


def résout(carte, ref):
    """« agent:NOVA-02 » / « objet:caisse_1 » / « point:12.5 » -> position
    dans la carte (None si inconnu OU sans position : on ne marche pas
    vers le vide). La casse du nom n'a pas d'importance (vu en combat :
    « agent:sans » abandonnait la tâche parce que l'agent s'appelle
    SANS — un auteur de tâche extérieur ne devinera pas la casse)."""
    genre, _, nom = (ref or "").partition(":")
    p = None
    if genre == "agent":
        p = carte.agents.get(nom)
        if p is None:
            bas = nom.lower()
            for n, pos in carte.agents.items():
                if n.lower() == bas:
                    p = pos
                    break
    elif genre == "objet":
        bas = nom.lower()
        for o in carte.objets:
            if o.get("id", "").lower() == bas:
                p = o
                break
    elif genre == "point":
        try:
            p = {"x": float(nom), "y": 0.0}
        except ValueError:
            p = None
    if p is None or p.get("x") is None:
        return None
    return p


class Mission:
    """Une tâche concrète : une suite d'étapes (verbes), un nom, une raison."""

    def __init__(self, nom, description, étapes):
        self.nom = nom
        self.description = description
        self.étapes = étapes       # [{"faire": verbe, ...}, ...]

    def résumé(self, i):
        """Ce que l'étape courante donne comme phrase à elle."""
        e = self.étapes[i]
        quoi = (e.get("pourquoi") or e.get("action")
                or e.get("texte") or e["faire"])
        return f"{self.nom} — {quoi}"


# ---------------------------------------------------------------------
# Format COMPACT (pour les tâches envoyées de l'extérieur, en JSON) :
#   {"nom": "...", "description": "...",
#    "étapes": [{"aller": "objet:caisse_1"},
#               {"interaction": "prendre", "cible": "objet:caisse_1"},
#               {"dire": "voilà !", "à": "agent:NOVA-02"},
#               {"attendre": 5}]}
# -> normalisé au format interne [{"faire": verbe, ...}, ...]
# ---------------------------------------------------------------------
def mission_depuis_dictionnaire(d):
    """Une tâche JSON (compacte) -> Mission. Lève ValueError si incohérente
    (on ne lui confie pas du n'importe quoi mal formé)."""
    if not isinstance(d, dict):
        raise ValueError("une tâche est un objet JSON {nom, étapes}")
    étapes_brutes = d.get("étapes")
    if not isinstance(étapes_brutes, list) or not étapes_brutes:
        raise ValueError("une tâche a besoin d'étapes (liste non vide)")
    nom = str(d.get("nom") or "tâche")[:60]
    description = str(d.get("description") or nom)[:120]
    étapes = []
    for e in étapes_brutes:
        if not isinstance(e, dict):
            raise ValueError("chaque étape est un objet {verbe: ...}")
        e = dict(e)
        if "aller" in e:
            étapes.append({"faire": "aller", "cible": e["aller"],
                           "pourquoi": e.get("pourquoi", "")})
        elif "interaction" in e:
            étapes.append({"faire": "interaction", "action": e["interaction"],
                           "cible": e.get("cible"),
                           "pourquoi": e.get("pourquoi", e["interaction"])})
        elif "dire" in e:
            étapes.append({"faire": "dire", "texte": str(e["dire"])[:160],
                           "cible": e.get("à"),
                           "pourquoi": e.get("pourquoi", "")})
        elif "attendre" in e:
            try:
                duree = max(0.5, min(120.0, float(e["attendre"])))
            except (TypeError, ValueError):
                raise ValueError("attendre : durée en secondes")
            étapes.append({"faire": "attendre", "durée": duree,
                           "pourquoi": e.get("pourquoi", "attendre")})
        else:
            raise ValueError(f"verbe inconnu : choisis parmi {', '.join(VERBES)}")
    return Mission(nom, description, étapes)


# ---------------------------------------------------------------------
# LA BIBLIOTHÈQUE : métiers de la vraie vie + quêtes classiques de jeu.
# Chaque entrée vérifie ELLE-MÊME qu'elle est possible dans CE monde
# (renvoie None sinon) — on ne lui confie que du faisable.
# ---------------------------------------------------------------------
def _agents_connus(carte):
    return [a for a in carte.agents
            if not a.startswith("?") and carte.agents[a].get("x") is not None]


def _objets_portables(carte):
    return [o for o in carte.objets
            if o.get("portable") and o.get("x") is not None]


def _points_de_la_salle(carte, n=3):
    """n points répartis dans la salle (le sol est la vérité d'Unity)."""
    if not carte.sol:
        return []
    xs = sorted({s[0] for s in carte.sol})
    if len(xs) < 2:
        return []
    pas = max(1, (len(xs) - 1) // max(1, n - 1) if n > 1 else 1)
    return [xs[i * pas] for i in range(min(n, (len(xs) - 1) // pas + 1))]


def tache_fastfood(carte):
    """MÉTIER — serveur de fast food : une commande, un client."""
    objets = _objets_portables(carte)
    agents = _agents_connus(carte)
    if not objets or not agents:
        return None
    paquet = random.choice(objets)
    client = random.choice(agents)
    return Mission(
        "service fast food",
        f"apporter la {paquet['type']} à {client}",
        [{"faire": "aller", "cible": f"objet:{paquet['id']}",
          "pourquoi": f"aller chercher la {paquet['type']}"},
         {"faire": "interaction", "action": "prendre",
          "cible": f"objet:{paquet['id']}",
          "pourquoi": f"prendre la {paquet['type']}"},
         {"faire": "aller", "cible": f"agent:{client}",
          "pourquoi": f"apporter la commande à {client}"},
         {"faire": "interaction", "action": "donner",
          "cible": f"agent:{client}",
          "pourquoi": f"donner la commande à {client}"}])


def tache_livreur(carte):
    """MÉTIER — livreur : un colis, quelqu'un de LOIN (sinon c'est du
    fast-food ; on exige au moins 4 m de trajet)."""
    objets = _objets_portables(carte)
    agents = [a for a in _agents_connus(carte)
              if _d(carte.moi, carte.agents[a]) >= 4.0]
    if not objets or not agents:
        return None
    paquet = random.choice(objets)
    client = random.choice(agents)
    return Mission(
        "livraison",
        f"livrer la {paquet['type']} à {client} (l'autre bout de la salle)",
        [{"faire": "aller", "cible": f"objet:{paquet['id']}",
          "pourquoi": f"charger la {paquet['type']}"},
         {"faire": "interaction", "action": "prendre",
          "cible": f"objet:{paquet['id']}",
          "pourquoi": f"charger la {paquet['type']}"},
         {"faire": "aller", "cible": f"agent:{client}",
          "pourquoi": f"traverser la salle jusqu'à {client}"},
         {"faire": "interaction", "action": "donner",
          "cible": f"agent:{client}",
          "pourquoi": f"livrer à {client}"},
         {"faire": "dire", "texte": "livraison pour toi !", "cible": client,
          "pourquoi": "annoncer la livraison"}])


def tache_rangement(carte):
    """MÉTIER — homme/femme de ménage : ce qui traîne va au bout."""
    objets = _objets_portables(carte)
    if not objets:
        return None
    if carte.sol:
        coin = max(carte.sol, key=lambda s: s[0])
        but, lieu = coin[0] - 0.5, "au bout de la salle"
    else:
        but, lieu = carte.moi["x"] + 2.0, "un peu plus loin"
    o = random.choice(objets)
    return Mission(
        "rangement",
        f"ranger la {o['type']} {lieu}",
        [{"faire": "aller", "cible": f"objet:{o['id']}",
          "pourquoi": f"aller vers la {o['type']} qui traîne"},
         {"faire": "interaction", "action": "prendre",
          "cible": f"objet:{o['id']}",
          "pourquoi": f"prendre la {o['type']}"},
         {"faire": "aller", "cible": f"point:{but:.2f}",
          "pourquoi": f"la porter {lieu}"},
         {"faire": "interaction", "action": "poser",
          "cible": f"point:{but:.2f}",
          "pourquoi": "la poser là"}])


def tache_exploration(carte):
    """QUÊTE — exploration : aller voir au bout du monde."""
    if not carte.sol:
        return None
    bout = max(carte.sol, key=lambda s: s[0])
    if _d(carte.moi, {"x": bout[0], "y": 0.0}) < 2.0:
        return None
    return Mission(
        "exploration",
        "aller voir ce qu'il y a au bout de la salle",
        [{"faire": "aller", "cible": f"point:{bout[0] - 0.5:.2f}",
          "pourquoi": "aller voir au bout de la salle"},
         {"faire": "dire", "texte": "et voilà, j'ai vu le bout !",
          "pourquoi": "constater"}])


def tache_collecte(carte):
    """QUÊTE — collecte (le fetch quest classique) : ramasser DEUX objets
    différents et les déposer au même endroit."""
    objets = _objets_portables(carte)
    if len(objets) < 2:
        return None
    a, b = random.sample(objets, 2)
    if carte.sol:
        coin = max(carte.sol, key=lambda s: s[0])
        but = coin[0] - 0.5
    else:
        but = carte.moi["x"] + 2.0
    return Mission(
        "collecte",
        f"ramasser la {a['type']} et la {b['type']}, et tout déposer au "
        "même endroit",
        [{"faire": "aller", "cible": f"objet:{a['id']}",
          "pourquoi": f"trouver la {a['type']}"},
         {"faire": "interaction", "action": "prendre",
          "cible": f"objet:{a['id']}", "pourquoi": f"prendre la {a['type']}"},
         {"faire": "aller", "cible": f"objet:{b['id']}",
          "pourquoi": f"trouver la {b['type']} (chargée en plus)"},
         {"faire": "interaction", "action": "prendre",
          "cible": f"objet:{b['id']}", "pourquoi": f"prendre la {b['type']}"},
         {"faire": "aller", "cible": f"point:{but:.2f}",
          "pourquoi": "porter le tout au dépôt"},
         {"faire": "interaction", "action": "poser",
          "cible": f"point:{but:.2f}", "pourquoi": "tout déposer"}])


def tache_patrouille(carte):
    """QUÊTE — patrouille (le classique du garde) : trois points, dans
    l'ordre, sans traîner."""
    points = _points_de_la_salle(carte, 3)
    if len(points) < 2:
        return None
    étapes = []
    for i, x in enumerate(points):
        étapes.append({"faire": "aller", "cible": f"point:{x:.2f}",
                       "pourquoi": f"poste de contrôle {i + 1}"})
        étapes.append({"faire": "attendre", "durée": 3.0,
                       "pourquoi": f"observer depuis le poste {i + 1}"})
    return Mission("patrouille",
                   "faire le tour des postes de contrôle", étapes)


def tache_veille(carte):
    """MÉTIER — vigile : tenir un poste, observer, rien à signaler."""
    if not carte.sol:
        return None
    xs = sorted({s[0] for s in carte.sol})
    poste = random.choice(xs)
    return Mission(
        "veille",
        "tenir le poste au bout de la salle",
        [{"faire": "aller", "cible": f"point:{poste:.2f}",
          "pourquoi": "monter au poste"},
         {"faire": "attendre", "durée": 8.0,
          "pourquoi": "observer (rien ne bouge)"},
         {"faire": "dire", "texte": "rien à signaler.",
          "pourquoi": "faire le rapport"}])


def tache_soins(carte):
    """MÉTIER — soigneuse/secouriste : aller voir quelqu'un et l'aider."""
    agents = _agents_connus(carte)
    if not agents:
        return None
    patient = random.choice(agents)
    return Mission(
        "soins",
        f"aller voir {patient} et s'assurer que tout va bien",
        [{"faire": "aller", "cible": f"agent:{patient}",
          "pourquoi": f"se rendre auprès de {patient}"},
         {"faire": "interaction", "action": "aider",
          "cible": f"agent:{patient}",
          "pourquoi": f"examiner {patient}"},
         {"faire": "dire", "texte": "tu as l'air en forme, c'est le principal !",
          "cible": patient, "pourquoi": "rassurer"}])


def tache_rencontre(carte):
    """SOCIAL — accueillir : aller parler à quelqu'un (parfois, c'est la
    tâche la plus importante de la journée)."""
    agents = _agents_connus(carte)
    if not agents:
        return None
    qui = random.choice(agents)
    return Mission(
        "rencontre",
        f"aller faire un coucou à {qui}",
        [{"faire": "aller", "cible": f"agent:{qui}",
          "pourquoi": f"rejoindre {qui}"},
         {"faire": "dire", "texte": "hey ! ça va ?", "cible": qui,
          "pourquoi": f"saluer {qui}"}])


BIBLIOTHÈQUE = (tache_fastfood, tache_livreur, tache_rangement,
                tache_exploration, tache_collecte, tache_patrouille,
                tache_veille, tache_soins, tache_rencontre)


def _taches_du_dossier():
    """Les tâches partagées (data/missions/*.json) — le monde, les potes
    ou le maître du jeu peuvent en déposer sans toucher au code. Un
    fichier cassé ne casse pas les autres."""
    tâches = []
    try:
        fichiers = sorted(os.listdir(DOSSIER_TÂCHES))
    except OSError:
        return tâches
    for f in fichiers:
        if not f.endswith(".json"):
            continue
        try:
            with open(os.path.join(DOSSIER_TÂCHES, f),
                      encoding="utf-8") as fh:
                tâches.append(mission_depuis_dictionnaire(json.load(fh)))
        except (OSError, json.JSONDecodeError, ValueError):
            continue                 # un JSON bancal : on l'ignore, elle aussi
    return tâches


class GestionMissions:
    """Sa vie de taskworker (sans le savoir) : reçoit, fait, raconte."""

    def __init__(self, nom="MIKU-01", vécu=None, diffuser=None):
        self.nom = nom
        self.vécu = vécu           # son journal (Vécu)
        self.diffuser = diffuser   # callback(type_msg, **champs) — le post
        self.mission = None
        self.étape = 0
        self.auto = False          # True : les tâches applicables s'enchaînent
        self._fini_a = 0.0
        self._dernier_nom = None   # jamais deux fois la même d'affilée
        self._attend_depuis = None

    # ------------------------------------------------------------------
    def encours(self):
        return self.mission is not None

    def proposer(self, carte):
        """Une tâche POSSIBLE dans CE monde, au hasard parmi tout ce qui
        est faisable (bibliothèque + fichiers partagés), jamais deux fois
        la même d'affilée. None si rien n'est faisable."""
        candidats = []
        for t in BIBLIOTHÈQUE:
            try:
                m = t(carte)
            except Exception:
                m = None
            if m:
                candidats.append(m)
        if carte.objets or carte.sol or carte.agents:
            candidats.extend(_taches_du_dossier())
        candidats = [m for m in candidats if m.nom != self._dernier_nom]
        if not candidats:
            # tout est tombé ? retombons sur la dernière quand même
            candidats = [m for m in
                         ([t(carte) for t in BIBLIOTHÈQUE]) if m]
        return random.choice(candidats) if candidats else None

    def démarrer(self, mission):
        self.mission = mission
        self.étape = 0
        self._attend_depuis = None
        if self.vécu:
            self._vit(f"On m'a confié une tâche : {mission.description}. "
                      "Allons-y.")

    def _vit(self, phrase, humeur="contente"):
        """Elle VIT l'étape (journal 1re personne)."""
        if self.vécu:
            self.vécu.on_episode({"recit": phrase, "emotion": humeur,
                                  "valence": self.VALENCES.get(humeur, 0.2),
                                  "lieu": "le travail"})

    # valence du ressenti par humeur (vécu subjectif)
    VALENCES = {"contente": 0.3, "fière": 0.45, "déçue": -0.3,
                "patient": 0.1}

    def _abandon(self, raison):
        m = self.mission
        self.mission = None
        self._fini_a = time.time()
        self._vit(f"J'ai arrêté la tâche {m.nom} : {raison}.", "déçue")

    # ------------------------------------------------------------------
    def tick(self, carte, source):
        """À chaque battement du monde (message `world`) : avancer la
        tâche. Rien de magique : elle marche (source), elle tend les
        bras (interaction), elle parle (dire), elle attend (attendre)."""
        if self.mission is None:
            if (self.auto and carte.objets
                    and time.time() - self._fini_a >= REPOS_MISSION):
                m = self.proposer(carte)
                if m:
                    self.démarrer(m)
            return
        if self.étape >= len(self.mission.étapes):
            self._fin()
            return
        e = self.mission.étapes[self.étape]
        verbe = e["faire"]
        if verbe == "aller":
            self._tick_aller(e, carte, source)
        elif verbe == "interaction":
            self._tick_interaction(e, carte, source)
        elif verbe == "dire":
            self._tick_dire(e, source)
        elif verbe == "attendre":
            self._tick_attendre(e, source)
        else:                          # verbe inconnu : elle l'ignore, vivement
            self.étape += 1

    def _tick_aller(self, e, carte, source):
        p = résout(carte, e.get("cible"))
        if p is None:
            self._abandon("la cible a disparu du monde")
            return
        if _d(carte.moi, p) <= ARRIVEE_MISSION:
            self._étape_suivante(f"me voilà à l'étape : "
                                 f"{e.get('pourquoi', 'arrivée')}")
            return
        # le corps pilote (et suit la cible si elle bouge)
        source.aller_vers(p.get("x"), p.get("y"), nom=e["cible"],
                          pourquoi=e.get("pourquoi", ""), force=True)

    def _tick_interaction(self, e, carte, source=None):
        p = résout(carte, e.get("cible"))
        if p is None:
            self._abandon("je ne trouve plus ce que je tenais")
            return
        if _d(carte.moi, p) > PORTEE_MISSION:
            # pas encore à portée de bras : elle Y VA (vu en démo : elle
            # restait plantée puis dérivait au loin, la tâche coincée)
            if source is not None:
                source.aller_vers(p.get("x"), p.get("y"),
                                  nom=e.get("cible") or e["action"],
                                  pourquoi=e.get("pourquoi", e["action"]),
                                  force=True)
            return
        if source is not None:
            source.arreter()           # le geste se fait immobile
        self._faire_interaction(e, carte)
        # le geste a DÉJÀ été vécu (_faire_interaction) : on avance sans
        # le raconter deux fois, mais on finit la tâche ici si c'était le
        # dernier geste
        self.étape += 1
        if self.étape >= len(self.mission.étapes):
            self._fin()

    def _tick_dire(self, e, source=None):
        """Parler à voix haute — une étape de tâche comme une autre."""
        if source is not None:
            source.arreter()           # on ne parle pas en marchant
        texte = e.get("texte") or "..."
        champs = {"de": self.nom, "texte": texte}
        if e.get("cible"):
            champs["à"] = e["cible"]
        if self.diffuser:
            self.diffuser("chat", **champs)
        self._vit(f"J'ai dit « {texte} »"
                  + (f" à {e['cible']}." if e.get("cible") else "."))
        self.étape += 1
        if self.étape >= len(self.mission.étapes):
            self._fin()

    def _tick_attendre(self, e, source=None):
        """Attendre, c'est aussi faire (veille, patience, surveillance) —
        IMMOBILE (vu en démo : la marche par défaut la faisait dériver
        pendant la pause, et la suite de la tâche se retrouvait hors de
        portée)."""
        if source is not None:
            source.arreter()
        duree = e.get("durée", 3.0)
        if self._attend_depuis is None:
            self._attend_depuis = time.time()
            self._vit(f"Je patiente ({e.get('pourquoi', 'attendre')})...",
                      "patient")
            return
        if time.time() - self._attend_depuis >= duree:
            self._attend_depuis = None
            self._étape_suivante(e.get("pourquoi") or "c'est fait, je repars")

    def _faire_interaction(self, e, carte):
        """Tendre les bras pour de vrai : le monde entier le voit."""
        action = e["action"]
        ref = e.get("cible") or ""
        genre, _, nom = ref.partition(":")
        champs = {"de": self.nom, "action": action, "cible": nom}
        if genre == "agent":
            champs["à"] = nom
        if self.diffuser:
            self.diffuser("interaction", **champs)
        self._vit({"prendre": f"Je tiens la {nom} dans mes bras, "
                              "elle est plus lourde que prévu.",
                   "donner": f"J'ai donné la commande à {nom}. "
                             "Service fait !",
                   "poser": f"J'ai posé la {nom} par terre, bien droite.",
                   "aider": f"Je me suis occupée de {nom}. "
                            "On ne sait jamais, ça peut sauver une journée."}
                  .get(action, f"J'ai fait : {action} ({nom})."))

    def _étape_suivante(self, phrase):
        self.étape += 1
        self._vit(phrase + "." if not phrase.endswith(".") else phrase)

    def _fin(self):
        m = self.mission
        self.mission = None
        self._fini_a = time.time()
        self._attend_depuis = None
        self._dernier_nom = m.nom
        self._vit(f"Tâche accomplie : {m.description}. "
                  "J'en tire une petite fierté.", "fière")

    # ------------------------------------------------------------------
    def état(self):
        """Ce qu'Unity (et /mission) peut lire : où elle en est."""
        if not self.mission:
            return {"mission": None,
                    "note": "pas de tâche (POST /mission pour en confier une)"}
        # le monde lit ça DANS SON PROPRE FIL : entre deux battements,
        # l'étape peut déjà dépasser la liste (dernière marche faite,
        # clôture au prochain tick) — on borne, on ne plante jamais.
        i = min(self.étape, len(self.mission.étapes) - 1)
        return {"mission": self.mission.nom,
                "description": self.mission.description,
                "étape": min(self.étape + 1, len(self.mission.étapes)),
                "total": len(self.mission.étapes),
                "en cours": self.mission.résumé(i),
                "auto": self.auto}
