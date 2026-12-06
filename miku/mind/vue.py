# -*- coding: utf-8 -*-
"""LA VUE de MIKU-01 — son organe de la vue.

Le CAPTEUR (miku/capteurs/camera.py, sur le Raspberry Pi à côté du LLM)
regarde par la caméra, détecte visages et mouvements, et envoie des
messages `vue` sur le post MIKU-LINK. Cet organe, lui, est 100 % from
scratch : il décide ce que ça lui FAIT.

Ce qu'elle en tire :
  - elle SAIT qu'il y a du monde autour d'elle, même si le monde 3D
    d'Unity ne décrit pas les vrais humains devant la caméra ;
  - un mouvement brusque -> un SURSAUT dans son corps (interoception) ;
  - un nouveau visage qui reste -> elle dit bonjour (throttle) ;
  - `décris()` nourrit le cortex (« Tu vois : ... ») avant qu'elle parle ;
  - si le capteur a un cerveau-vision (NPU + modèle vision via Ollama),
    sa description arrive dans le message et elle s'en sert telle quelle.

Fail-soft partout : un message cassé n'est qu'ignoré.
"""
import time

from miku.mind.persona import pour as _persona_pour

# Seuils / durées (secondes, proportions de pixels)
SEUIL_MOUVEMENT = 0.04      # 4 % de l'image qui change = ça bouge VRAIMENT
SURSAUT_MOUVEMENT = 0.10    # 10 % = brusque -> elle sursaute
DÉLAI_SURSAUT = 10.0        # pas deux sursauts en 10 s
DÉLAI_BONJOUR = 45.0        # pas deux bonjours rapprochés
VISAGE_STABLE = 1.0         # un visage vu depuis 1 s mérite un bonjour
PERD_DE_VUE = 4.0           # après 4 s sans nouvelles, on a disparu

ZONES_REGARD = ("à gauche", "en face de toi", "à droite")


def _zone(angle):
    """L'angle du visage (-1..1, 0 = droit devant) -> où elle le voit."""
    if angle < -0.2:
        return ZONES_REGARD[0]
    if angle > 0.2:
        return ZONES_REGARD[2]
    return ZONES_REGARD[1]


class Vue:
    """Sa vue. Écoute le post (`vue`), reçoit les rapports du capteur."""

    def __init__(self, nom="MIKU-01", post=None, corps=None, persona=None,
                 leçons=None, geler=None, vécu=None):
        self.nom = nom
        self.post = post
        self.corps = corps
        self.persona = persona or _persona_pour(nom)
        self.leçons = leçons               # ce que sa vie lui a appris
        self.geler = geler                 # son corps obéit à l'expérience
        self.vécu = vécu                   # ce qu'elle voit fait sa mémoire
        self._dernière_douleur_vécue = 0.0
        self.visages = {}          # zone -> {"depuis": t, "vu": t}
        self.mouvement = 0.0
        self.description = ""      # la phrase du cerveau-vision (optionnel)
        self.dernier_rapport = 0.0
        self._dernier_sursaut = 0.0
        self._dernier_bonjour = 0.0
        self.récit_dernier = ""    # ce qu'elle a vu en dernier, en mots

    # ------------------------------------------------------------------
    def écouter(self, msg, conn=None):
        """Une oreille du post : le capteur raconte ce qu'il voit."""
        if not isinstance(msg, dict) or msg.get("de") == self.nom:
            return
        try:
            maintenant = time.time()
            self.dernier_rapport = maintenant
            self.description = str(msg.get("description") or "")[:200]

            # les visages (de vrais humains devant la caméra !)
            vus = {}
            for v in msg.get("visages") or []:
                angle = max(-1.0, min(1.0, float(v.get("angle", 0.0))))
                zone = _zone(angle)
                ancien = self.visages.get(zone)
                depuis = (ancien or {}).get("depuis", maintenant)
                if ancien is None:
                    # vu il y a un instant AILLEURS ? c'est la MÊME personne
                    # qui tourne la tête (vu en démo : un visage qui passait
                    # de « en face » à « à droite » redevenait un inconnu ->
                    # bonjour, bonjour, bonjour...)
                    recents = [i for z, i in self.visages.items()
                               if z not in vus
                               and maintenant - i["vu"] < PERD_DE_VUE]
                    if recents:
                        depuis = min(i["depuis"] for i in recents)
                vus[zone] = {"depuis": depuis, "vu": maintenant}
            self.visages = {z: i for z, i in self.visages.items()
                            if maintenant - i["vu"] < PERD_DE_VUE
                            or z in vus}
            self.visages.update(vus)

            # le mouvement
            self.mouvement = max(0.0, min(1.0,
                                          float(msg.get("mouvement", 0.0))))
            self._réagir(maintenant)
        except (TypeError, ValueError, AttributeError):
            pass                       # un rapport cassé n'est qu'ignoré

    # ------------------------------------------------------------------
    def _réagir(self, maintenant):
        """Ce que voir lui fait : sursaut, bonjour — et ce que SA VIE lui
        a appris (une leçon assez vécue commande son corps : l'os bleu ne
        prend que ceux qui bougent — la deuxième fois, elle se fige)."""
        if self.leçons is not None and self.geler is not None:
            acte = self.leçons.acte(self.description)
            if acte == "immobile":
                self.récit_dernier = ("je connais ça... je ne dois PAS "
                                      "bouger")
                self.geler()
        # ce qu'elle voit fait aussi SA MÉMOIRE : une douleur vue devient
        # un épisode vécu -> le journal -> une leçon (la prochaine fois,
        # elle saura)
        if self.vécu is not None and self.description:
            d = self.description.lower()
            if ("douleur" in d or "traverse" in d or "balaie" in d) \
                    and maintenant - self._dernière_douleur_vécue >= 5.0:
                self._dernière_douleur_vécue = maintenant
                self.vécu.on_episode({
                    "recit": f"J'ai vu : {self.description}. Ça m'a "
                             "fait mal.",
                    "emotion": "blessure", "valence": -0.6,
                    "lieu": "ce que je vois"})
        # 1. le mouvement brusque -> son corps sursaute
        if self.corps is not None and self.mouvement >= SURSAUT_MOUVEMENT \
                and maintenant - self._dernier_sursaut >= DÉLAI_SURSAUT:
            self._dernier_sursaut = maintenant
            self.corps.ressens("sursaut", min(1.0, self.mouvement * 4),
                               source="ce que je vois")
        # 2. un visage stable -> elle dit bonjour (une fois par moment)
        stable = [z for z, i in self.visages.items()
                  if maintenant - i["depuis"] >= VISAGE_STABLE]
        if stable and self.post is not None \
                and maintenant - self._dernier_bonjour >= DÉLAI_BONJOUR:
            self._dernier_bonjour = maintenant
            self.récit_dernier = "quelqu'un est arrivé devant moi"
            salut = self.persona.get("voix", {}).get("salut")
            if salut:
                import random
                self.post.broadcast("chat", de=self.nom,
                                    texte=random.Random(
                                        int(maintenant)).choice(salut))

    # ------------------------------------------------------------------
    def décris(self):
        """Ce qu'elle voit, en mots (pour son cortex). '' si rien."""
        morceaux = []
        for zone, info in self.visages.items():
            morceaux.append(f"quelqu'un {zone}")
        if self.mouvement >= SEUIL_MOUVEMENT:
            morceaux.append("ça bouge autour de toi")
        if self.description:
            morceaux.append(self.description)
        return " ; ".join(morceaux)

    def nb_visages(self):
        return len(self.visages)

    # ------------------------------------------------------------------
    def état(self):
        """Pour /social (HUD Unity)."""
        return {
            "visages": len(self.visages),
            "où": list(self.visages.keys()),
            "mouvement": round(self.mouvement, 3),
            "description": self.description,
            "phrase": self.décris(),
        }
