# -*- coding: utf-8 -*-
"""ENTRAIDE — travailler en équipe, MÊME DANS LE PIRE.

Elle n'est pas seule dans la pièce. Quand un ami crie à l'aide, elle
ENTEND, elle Y VA, elle l'AIDE, et elle le GUIDE vers la sortie. Et
quand c'est ELLE qui a peur, elle DEMANDE de l'aide — demander de
l'aide, c'est aussi un geste d'équipe.

Le scénario le plus pire : une maison, un tueur, un ami qui crie.
  1. l'appel     « AU SECOURS ! » (lexique de détresse, pas « peux-tu
                 m'aider à porter ça » : les faux appels ne déclenchent rien)
  2. le départ   elle y va — sa mission attend (on ne sert des frites
                 pas pendant qu'un ami se fait agripper) ;
  3. le secours  à portée de bras : interaction `aider` + parole d'équipe ;
  4. la sortie   elle choisit le point du sol le plus LOIN de la menace,
                 dit « suis-moi ! » et marche EN PREMIER (on guide, on
                 ne pousse pas) ;
  5. après       une épreuve partagée resserre les liens (son journal le
                 dit, sa mémoire de relation le note).

Règle du projet : zéro module externe, tout devient des phrases vécues
(1re personne — elle ne sait pas qu'il y a un fichier coop.py).
"""

import time

from miku.mission import ARRIVEE_MISSION, PORTEE_MISSION


# mots qui CRIENT (contenus dans la phrase, minuscules) — les faux amis
# du lexique (« aider » tout court) ne déclenchent pas une évasion
APPELS_SECOURS = (
    "au secours", "à l'aide", "a l'aide", "secours", "sauve", "help",
    "cache-toi", "cache toi", "fuis", "cours !", "il est là", "il est ici",
    "il arrive", "attrape", "pitié", "il veut me", "il va me", "déchire",
)
# quand C'EST ELLE qui a peur : ce qu'elle crie
SON_APPEL = ("AU SECOURS ! {menace} est là, il faut partir, aidez-moi !")
# l'épreuve partagée resserre les liens
BONUS_LIEN_SAUVETAGE = 0.15
# un sauvetage ne traîne pas : au-delà, elle assume de n'avoir pas réussi
DEPASSEMENT_SECOURS = 180.0
# elle ne crie pas à l'aide en boucle (une fois toutes les 30 s suffit)
COOLDOWN_APPEL = 30.0


def _d(a, b):
    """Distance le long de SA ligne de marche (corps planaire : être
    arrivé = être à la hauteur)."""
    return abs((a.get("x") or 0.0) - (b.get("x") or 0.0))


def en_détresse(texte):
    """Un VRAI appel au secours ? (les faux positifs restent du bavardage)"""
    t = (texte or "").lower()
    return any(mot in t for mot in APPELS_SECOURS)


class Entraide:
    """Sa vie d'équipière (sans le savoir) : entendre, y aller, aider,
    guider, et appeler à l'aide quand c'est elle qui a peur."""

    def __init__(self, nom="MIKU-01", vécu=None, diffuser=None,
                 perception=None):
        self.nom = nom
        self.vécu = vécu
        self.diffuser = diffuser       # callback(type_msg, **champs)
        self.perception = perception   # pour la confiance et les liens
        self.secours = None            # {"victime","phase","depuis",...}
        self._aide_demandee_a = 0.0    # cooldown de son propre appel
        self.carte = None              # le monde, reçu à chaque battement
        self._peurs = ()               # les noms qui lui font peur, l'instant

    # ------------------------------------------------------------------
    def en_secours(self):
        return self.secours is not None

    def état(self):
        """Ce que le HUD peut lire (rien si tout va bien)."""
        if not self.secours:
            return {"secours": None}
        s = self.secours
        return {"secours": s["phase"], "victime": s["victime"],
                "depuis_s": round(time.time() - s["depuis"])}

    def _dit(self, texte, à=None):
        if self.diffuser:
            champs = {"de": self.nom, "texte": texte}
            if à:
                champs["à"] = à
            self.diffuser("chat", **champs)

    def _vit(self, recit, emotion, valence, lieu="l'urgence"):
        if self.vécu:
            self.vécu.on_episode({"recit": recit, "emotion": emotion,
                                  "valence": valence, "lieu": lieu})

    # ------------------------------------------------------------------
    # 1. L'APPEL — elle écoute TOUT ce qui se dit dans la pièce
    # ------------------------------------------------------------------
    def écouter(self, agent, texte):
        """Branché sur le post : chaque chat passe par ici. Un vrai cri
        de détresse d'un autre que lui-même déclenche un sauvetage."""
        if not texte or agent == self.nom:
            return False
        if not en_détresse(texte):
            return False
        if self.secours:
            if agent != self.secours["victime"]:
                # une DEUXIÈME personne en détresse : elle n'oublie personne
                self.secours["autres"].add(agent)
            return True
        # pas de carte -> elle ne sait pas OÙ courir : elle s'inquiète seulement
        if self.carte is not None and agent not in self.carte.agents:
            self._vit(f"{agent} crie à l'aide quelque part... "
                      "Je ne sais pas où il est, ça me glace le sang.",
                      "inquiète", -0.5)
            return False
        self.secours = {"victime": agent, "phase": "y aller",
                        "depuis": time.time(), "sortie": None,
                        "autres": set()}
        self._vit(f"{agent} vient de crier AU SECOURS. "
                  "Ma mission attendra — j'y vais.", "décidée", -0.3)
        self._dit(f"j'entends, {agent} ! J'arrive, tiens bon !", à=agent)
        return True

    def _abandon(self, raison):
        s = self.secours
        self.secours = None
        self._vit(f"J'ai dû arrêter de secourir {s['victime']} : {raison}.",
                  "désolée", -0.4)

    # ------------------------------------------------------------------
    # 2-4. LE SAUVETAGE — y aller, aider, guider
    # ------------------------------------------------------------------
    def tick(self, carte, source, peurs=None):
        """À chaque battement du monde. Renvoie True si ELLE pilote ses
        pas (un sauvetage passe AVANT une mission)."""
        self.carte = carte
        self._peurs = peurs or ()
        if not self.secours:
            return False
        s = self.secours
        if time.time() - s["depuis"] > DEPASSEMENT_SECOURS:
            self._abandon("je n'ai pas réussi à temps")
            return False
        if s["phase"] == "y aller":
            return self._y_aller(carte, source)
        return self._sortir(carte, source)

    def _y_aller(self, carte, source):
        s = self.secours
        p = carte.agents.get(s["victime"])
        if not p or p.get("x") is None:
            self._abandon("je ne la trouve plus dans le monde")
            return False
        if _d(carte.moi, p) <= PORTEE_MISSION:
            # 3. LE SECOURS : à portée de bras — un geste, une parole
            if self.diffuser:
                self.diffuser("interaction", de=self.nom, action="aider",
                              cible=s["victime"], à=s["victime"])
            self._dit("je suis là ! respire, on sort d'ici ensemble.",
                      à=s["victime"])
            self._vit(f"J'ai attrapé {s['victime']} par le bras. "
                      "Je tremble, mais je suis là.", "courageuse", -0.1)
            s["phase"] = "sortir"
            # 4. LA SORTIE : elle choisit, elle dit, elle marche EN PREMIER
            s["sortie"] = self._point_de_sortie(carte, s["victime"])
            if s["sortie"] is None:
                self._dit("reste près de moi, on ne bouge pas d'ici.",
                          à=s["victime"])
            else:
                self._dit("suis-moi, on sort par là !", à=s["victime"])
                if self.secours["autres"]:
                    qui = ", ".join(sorted(self.secours["autres"]))
                    self._dit(f"toi aussi {qui} : par ici, tout le monde !")
            return True
        source.aller_vers(p.get("x"), p.get("y"), nom=s["victime"],
                          pourquoi=f"secourir {s['victime']}", force=True)
        return True

    def _sortir(self, carte, source):
        s = self.secours
        if s["sortie"] is None:
            # pas de sol connu : elle reste près de la personne
            self._fin(carte)
            return True
        if _d(carte.moi, {"x": s["sortie"], "y": 0.0}) <= ARRIVEE_MISSION:
            self._fin(carte)
            return True
        source.aller_vers(s["sortie"], 0.0, nom="la sortie",
                          pourquoi=f"sortir avec {s['victime']}", force=True)
        return True

    def _fin(self, carte):
        s = self.secours
        self.secours = None
        if s["sortie"] is not None:
            self._vit(f"On est dehors, {s['victime']} et moi. "
                      "On a tenu bon, ensemble.", "fière", 0.5)
        else:
            self._vit(f"{s['victime']} est en sécurité près de moi. "
                      "Je veille.", "veillant", 0.2)
        # l'épreuve partagée resserre les liens
        if self.perception:
            try:
                self.perception.sauvetage(s["victime"])
            except Exception:
                pass

    def _point_de_sortie(self, carte, victime):
        """Le point du sol le plus LOIN de la menace (si menaçant il y a ;
        sinon le plus loin de la victime). Le monde est une ligne de sol :
        elle choisit le BOUT opposé au danger."""
        xs = sorted({pt[0] for pt in (carte.sol or [])})
        if not xs:
            return None
        v = (carte.agents.get(victime) or {}).get("x") or 0.0
        menace = self._menace(carte)
        if menace is not None:
            m = menace.get("x") or 0.0
            return (min(xs) if m >= v else max(xs))
        # pas de menace identifiée : le bout le plus loin de la victime
        return max(xs, key=lambda x: abs(x - v))

    def _menace(self, carte):
        """Qui on fuit : une peur fraîche d'abord, sinon un agent que sa
        mémoire de relation note comme hostile."""
        for nom in self._peurs:
            p = carte.agents.get(nom)
            if p:
                return p
        if self.perception:
            for l in self.perception.presents():
                if l.affinite <= -0.3:
                    p = carte.agents.get(l.nom)
                    if p:
                        return p
        return None

    # ------------------------------------------------------------------
    # 5. QUAND C'EST ELLE QUI A PEUR — demander de l'aide
    # ------------------------------------------------------------------
    def appeler_aide(self, carte, menace_nom):
        """Elle fuit : elle CRIE vers l'ami le plus digne de confiance
        (demander de l'aide n'est pas une faiblesse, c'est de l'équipe).
        Cooldown : un cri, pas une sirène."""
        maintenant = time.time()
        if maintenant - self._aide_demandee_a < COOLDOWN_APPEL:
            return False
        self._aide_demandee_a = maintenant
        ami = self._confiance_la_plus_haute(carte)
        texte = SON_APPEL.format(menace=menace_nom or "quelqu'un")
        if ami:
            self._dit(texte, à=ami)
            self._vit(f"Je fuis et je crie à l'aide. {ami} m'a entendue.",
                      "terrifiée", -0.7)
        else:
            self._dit(texte)
            self._vit("Je fuis et je crie à l'aide. Y a-t-il quelqu'un ?",
                      "terrifiée", -0.7)
        return True

    def _confiance_la_plus_haute(self, carte):
        if not self.perception:
            return None
        meilleure, note = None, -1.0
        for l in self.perception.presents():
            if l.nom in carte.agents and l.confiance > note:
                meilleure, note = l.nom, l.confiance
        return meilleure
