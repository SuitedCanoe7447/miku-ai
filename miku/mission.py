# -*- coding: utf-8 -*-
"""MISSIONS de MIKU-01 — « tu gères le fast-food ce soir ».

Le monde hôte (Unity, ou la démo) lui confie des TÂCHES concrètes qui
utilisent tout ce qu'elle sait faire avec son corps :
  - ALLER vers un objet ou un ami (le pilote de marche du corps) ;
  - INTERAGIR : prendre, poser, donner (protocole v1.3, portée des bras).

Une mission = une suite d'étapes. Chaque étape est vécue dans son journal
(1re personne — elle ne sait pas qu'il y a un fichier mission.py). Quand
`auto` est actif, les missions s'enchaînent toutes seules : un vrai shift
de fast-food.

Règle du projet : zéro module externe, zéro coordonnée de labo dans sa
conscience — les étapes deviennent des phrases vécues.
"""

import time


# distance « je suis arrivée » côté mission (le corps a le sien, plus serré)
ARRIVEE_MISSION = 0.9
# distance « à portée de bras » pour une interaction physique
PORTEE_MISSION = 1.3
# pause entre deux missions en mode auto (elle souffle un peu)
REPOS_MISSION = 12.0


def _d(a, b):
    """Distance le long de SA ligne de marche (axe x) : son corps est
    planaire — être arrivée = être À LA HAUTEUR de la cible. Le reste,
    c'est l'espace d'Unity, pas celui de ses jambes."""
    return abs((a.get("x") or 0.0) - (b.get("x") or 0.0))


def résout(carte, ref):
    """« agent:NOVA-02 » / « objet:caisse_1 » -> position dans la carte
    (None si inconnu OU sans position : on ne marche pas vers le vide)."""
    genre, _, nom = (ref or "").partition(":")
    p = None
    if genre == "agent":
        p = carte.agents.get(nom)
    elif genre == "objet":
        for o in carte.objets:
            if o.get("id") == nom:
                p = o
                break
    if p is None or p.get("x") is None:
        return None
    return p


class Mission:
    """Une tâche concrète : une suite d'étapes, un nom, une raison."""

    def __init__(self, nom, description, étapes):
        self.nom = nom
        self.description = description
        self.étapes = étapes       # [{"faire": "aller"/"interaction", ...}]

    def résumé(self, i):
        """Ce que l'étape courante donne comme phrase à elle."""
        e = self.étapes[i]
        quoi = e.get("pourquoi") or e.get("action") or e["faire"]
        return f"{self.nom} — {quoi}"


# ---------------------------------------------------------------------
# Les missions qu'elle peut recevoir (le monde décide, elle vit ça).
# ---------------------------------------------------------------------
def mission_fastfood(carte):
    """Un client, une commande : aller la chercher, la lui porter."""
    objets = [o for o in carte.objets
              if o.get("portable") and o.get("x") is not None]
    agents = [a for a in carte.agents
              if not a.startswith("?") and (carte.agents[a].get("x")
                                            is not None)]
    if not objets or not agents:
        return None
    paquet = objets[int(time.time() * 1000) % len(objets)]
    client = agents[int(time.time() * 7) % len(agents)]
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


def mission_rangement(carte):
    """Un objet traîne : le ranger près d'un point fixe (le comptoir)."""
    objets = [o for o in carte.objets if o.get("portable")]
    if not objets:
        return None
    if carte.sol:
        coin = max(carte.sol, key=lambda s: s[0])
        but = {"x": coin[0] - 0.5, "y": 0.0}
        lieu = "au bout de la salle"
    else:
        but = {"x": carte.moi["x"] + 2.0, "y": 0.0}
        lieu = "un peu plus loin"
    o = objets[int(time.time()) % len(objets)]
    return Mission(
        "rangement",
        f"ranger la {o['type']} {lieu}",
        [{"faire": "aller", "cible": f"objet:{o['id']}",
          "pourquoi": f"aller vers la {o['type']} qui traîne"},
         {"faire": "interaction", "action": "prendre",
          "cible": f"objet:{o['id']}",
          "pourquoi": f"prendre la {o['type']}"},
         {"faire": "aller", "cible": f"point:{but['x']:.2f}",
          "pourquoi": f"la porter {lieu}"},
         {"faire": "interaction", "action": "poser",
          "cible": f"point:{but['x']:.2f}",
          "pourquoi": "la poser là"}])


def mission_exploration(carte):
    """Rien à faire ? Aller voir au bout du monde (côté +x)."""
    if not carte.sol:
        return None
    bout = max(carte.sol, key=lambda s: s[0])
    if _d(carte.moi, {"x": bout[0], "y": 0.0}) < 2.0:
        return None
    return Mission(
        "exploration",
        "aller voir ce qu'il y a au bout de la salle",
        [{"faire": "aller", "cible": f"point:{bout[0] - 0.5:.2f}",
          "pourquoi": "aller voir au bout de la salle"}])


TEMPLATES = (mission_fastfood, mission_rangement, mission_exploration)


class GestionMissions:
    """Sa vie de taskworker (sans le savoir) : reçoit, fait, raconte."""

    def __init__(self, nom="MIKU-01", vécu=None, diffuser=None):
        self.nom = nom
        self.vécu = vécu           # son journal (Vécu)
        self.diffuser = diffuser   # callback(type_msg, **champs) — le post
        self.mission = None
        self.étape = 0
        self.auto = False          # True : les missions s'enchaînent seules
        self._fini_a = 0.0

    # ------------------------------------------------------------------
    def encours(self):
        return self.mission is not None

    def proposer(self, carte):
        """Une mission POSSIBLE dans CE monde (None si rien à faire)."""
        if not carte.objets and not carte.sol:
            return None
        for t in TEMPLATES:
            m = t(carte)
            if m:
                return m
        return None

    def démarrer(self, mission):
        self.mission = mission
        self.étape = 0
        self._vit(f"On m'a confié une mission : {mission.description}. "
                  "Allons-y.")

    # valence du ressenti par humeur (vécu subjectif)
    VALENCES = {"contente": 0.3, "fière": 0.45, "déçue": -0.3}

    def _vit(self, phrase, humeur="contente"):
        """Elle VIT l'étape de mission (journal 1re personne)."""
        if self.vécu:
            self.vécu.on_episode({"recit": phrase, "emotion": humeur,
                                  "valence": self.VALENCES.get(humeur, 0.2),
                                  "lieu": "le fast food"})

    def _abandon(self, raison):
        m = self.mission
        self.mission = None
        self._fini_a = time.time()
        self._vit(f"J'ai arrêté la mission {m.nom} : {raison}.",
                  "déçue")

    # ------------------------------------------------------------------
    def tick(self, carte, source):
        """À chaque battement du monde (message `world`) : avancer la
        mission. Rien de magique : elle marche (source), elle tend les
        bras (interaction), elle raconte (vécu)."""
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
        p = résout(carte, e.get("cible"))
        if e["faire"] == "aller":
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
        elif e["faire"] == "interaction":
            if p is None:
                self._abandon("je ne trouve plus ce que je tenais")
                return
            if _d(carte.moi, p) > PORTEE_MISSION:
                return              # pas encore à portée de bras
            self._faire_interaction(e, carte)
            # le geste a DÉJÀ été vécu (_faire_interaction) : on avance
            # sans le raconter deux fois, mais on finit la mission ici
            self.étape += 1
            if self.étape >= len(self.mission.étapes):
                self._fin()          # dernier geste = mission finie, là, maintenant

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
                   "poser": f"J'ai posé la {nom} par terre, bien droite."}
                  .get(action, f"J'ai fait : {action} ({nom})."))

    def _étape_suivante(self, phrase):
        self.étape += 1
        self._vit(phrase + "." if not phrase.endswith(".") else phrase)

    def _fin(self):
        m = self.mission
        self.mission = None
        self._fini_a = time.time()
        self._vit(f"Mission accomplie : {m.description}. "
                  "J'en tire une petite fierté.")

    # ------------------------------------------------------------------
    def état(self):
        """Ce qu'Unity (et /mission) peut lire : où elle en est."""
        if not self.mission:
            return {"mission": None,
                    "note": "pas de mission (POST /mission pour en lancer)"}
        return {"mission": self.mission.nom,
                "description": self.mission.description,
                "étape": self.étape + 1,
                "total": len(self.mission.étapes),
                "en cours": self.mission.résumé(self.étape),
                "auto": self.auto}
