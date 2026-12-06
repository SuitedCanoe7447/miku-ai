# -*- coding: utf-8 -*-
"""CARTE MENTALE de MIKU-01 — comment elle SE REPRÉSENTE le monde 3D.

Unity (ou n'importe quel monde hôte) envoie `world` : le profil du sol,
les obstacles, les positions des présences. La carte mentale transforme
ça en ce qu'une humaine percevrait :
  - le TERRAIN sous ses pieds (plat, pente douce, pente raide) ;
  - ce qui GÊNE autour (un obstacle devant, un truc qui traîne) ;
  - la DENSITÉ (elle est seule, à deux, en plein monde) ;
  - une INTENTION de déplacement sociale : se rapprocher de qui lui
    fait du bien, s'éloigner de qui lui fait peur — le corps décide
    comment marcher, la carte décide POURQUOI et VERS OÙ.

Règle du projet : zéro module externe, zéro coordonnée de labo dans sa
conscience — tout devient des lieux et des ressentis.
"""

import math


def _d(a, b):
    """Distance (x,y), tolère les y absents (monde planaire 1D+)."""
    dx = (a.get("x") or 0.0) - (b.get("x") or 0.0)
    dy = (a.get("y") or 0.0) - (b.get("y") or 0.0)
    return math.sqrt(dx * dx + dy * dy)


def _pos(p):
    """Normalise une position : dict {x, y} ou liste [x, y, ...]."""
    if isinstance(p, dict):
        return {"x": p.get("x"), "y": p.get("y")}
    if isinstance(p, (list, tuple)) and len(p) >= 2:
        return {"x": p[0], "y": p[1]}
    return None


class CarteMentale:
    """Sa carte à elle : le monde tel qu'elle le vit, pas tel qu'il est."""

    def __init__(self):
        self.sol = []           # [[x, h], ...] profil du sol (trié par x)
        self.obstacles = []     # [{"x":.., "y":..}, ...]
        self.objets = []        # [{"id","type","x","y","portable"}, ...]
        self.agents = {}        # nom -> {"x":.., "y":..}
        self.moi = {"x": 0.0, "y": 0.0}
        self.moi_nom = None     # son nom d'agent (pour NE PAS se voir elle-même)

    # ------------------------------------------------------------------
    def update(self, msg, ma_position=None):
        """Mettre à jour sa carte depuis un message `world` du post."""
        sol = msg.get("sol")
        if isinstance(sol, list):
            self.sol = sorted(([float(s[0]), float(s[1])] for s in sol
                               if isinstance(s, (list, tuple))
                               and len(s) >= 2), key=lambda s: s[0])
        obs = msg.get("obstacles")
        if isinstance(obs, list):
            self.obstacles = [p for p in (_pos(o) for o in obs) if p]
        objs = msg.get("objets")
        if isinstance(objs, list):
            self.objets = []
            for o in objs:
                if not isinstance(o, dict):
                    continue
                p = _pos(o)
                if p:
                    self.objets.append({
                        "id": o.get("id", "?"),
                        "type": str(o.get("type", "objet")),
                        "portable": bool(o.get("portable", False)),
                        **p})
        ags = msg.get("agents")
        if isinstance(ags, list):
            for a in ags:
                p = _pos(a)
                if p and isinstance(a, dict) and a.get("nom"):
                    if self.moi_nom and a["nom"] == self.moi_nom:
                        continue    # Unity envoie TOUS les corps, elle aussi :
                                    # se compter soi-même = se voir de dehors
                    self.agents[a["nom"]] = p
                elif p:
                    self.agents[f"?{len(self.agents)}"] = p
        if ma_position:
            p = _pos(ma_position)
            if p:
                self.moi = p

    # ------------------------------------------------------------------
    def hauteur(self, x=None):
        """La hauteur du sol près de x (échantillon le plus proche)."""
        if not self.sol:
            return None
        x = self.moi["x"] if x is None else x
        s = min(self.sol, key=lambda p: abs(p[0] - x))
        return s[1]

    def pente(self, x=None):
        """La pente locale (-1..1) : ça monte ou ça descend sous ses pieds.
        Interpolée entre les DEUX échantillons de sol qui encadrent x
        (robuste à n'importe quel pas d'échantillonnage)."""
        if len(self.sol) < 2:
            return 0.0
        x = self.moi["x"] if x is None else x
        avant = [s for s in self.sol if s[0] <= x]
        apres = [s for s in self.sol if s[0] > x]
        if not avant or not apres:
            # x est au bord : les deux plus proches du même côté
            deux = (avant or apres)[-2:] if len(avant or apres) >= 2 \
                else None
            if not deux:
                return 0.0
            (x1, h1), (x2, h2) = deux
        else:
            (x1, h1), (x2, h2) = avant[-1], apres[0]
        if x2 == x1:
            return 0.0
        return max(-1.0, min(1.0, (h2 - h1) / (x2 - x1)))

    def obstacle_proche(self, rayon=1.5):
        """La distance de l'obstacle le plus proche (None si rien)."""
        if not self.obstacles:
            return None
        d = min(_d(o, self.moi) for o in self.obstacles)
        return d if d <= rayon else None

    def objet_proche(self, rayon=2.0, portable=None):
        """L'objet le plus proche d'elle (None si rien dans le rayon).
        `portable=True` ne garde que ce qu'elle pourrait déplacer."""
        cands = []
        for o in self.objets:
            if portable is not None and o["portable"] is not portable:
                continue
            d = _d(o, self.moi)
            if d <= rayon:
                cands.append((d, o))
        if not cands:
            return None
        return min(cands, key=lambda c: c[0])[1]

    def densite(self, rayon=3.0):
        """Combien de présences autour d'elle (elle non comptée)."""
        return sum(1 for p in self.agents.values() if _d(p, self.moi) <= rayon)

    # ------------------------------------------------------------------
    def decris(self):
        """Ce qu'elle dirait si on lui demandait où elle est."""
        morceaux = []
        p = self.pente()
        if abs(p) >= 0.20:
            morceaux.append("une sacrée pente " +
                            ("qui monte" if p > 0 else "qui descend"))
        elif abs(p) >= 0.08:
            morceaux.append("une pente " +
                            ("légère qui monte" if p > 0
                             else "légère qui descend"))
        d = self.obstacle_proche()
        if d is not None and d < 0.8:
            morceaux.append("quelque chose bloque juste devant moi")
        elif d is not None:
            morceaux.append("une chose qui traîne pas loin")
        o = self.objet_proche(rayon=2.5, portable=True)
        if o is not None:
            morceaux.append(f"une {o['type']} traîne juste là "
                            "(je pourrais la déplacer)")
        n = self.densite()
        if n == 0:
            morceaux.append("je suis seule dans ce coin")
        elif n <= 2:
            morceaux.append("quelqu'un est près de moi")
        else:
            morceaux.append(f"du monde autour de moi ({n} présences)")
        return ", ".join(morceaux) or "un espace tranquille"

    # ------------------------------------------------------------------
    def intention_sociale(self, peurs=(), confiance=None,
                          rayon_peur=4.0, rayon_ami=12.0):
        """Vouloir bouger, comme une humaine :
          - la PEUR d'abord : un agent qui m'a fait peur et qui traîne
            à moins de rayon_peur → je m'éloigne ;
          - sinon l'ENVIE : l'ami de confiance le plus proche → je vais
            vers lui (parler, être avec quelqu'un de bien).
        Renvoie {"vers": nom, "loin_de": nom, "raison": phrase}."""
        confiance = confiance or {}
        peurs = set(peurs)
        proche_peur, d_peur = None, None
        proche_ami, d_ami = None, None
        for nom, p in self.agents.items():
            dist = _d(p, self.moi)
            if nom in peurs and dist <= rayon_peur \
                    and (d_peur is None or dist < d_peur):
                proche_peur, d_peur = nom, dist
            if confiance.get(nom, 0.0) >= 0.5 and dist <= rayon_ami \
                    and (d_ami is None or dist < d_ami):
                proche_ami, d_ami = nom, dist
        if proche_peur:
            return {"vers": None, "loin_de": proche_peur,
                    "raison": (f"je préfère prendre mes distances avec "
                               f"{proche_peur}") }
        if proche_ami:
            return {"vers": proche_ami, "loin_de": None,
                    "raison": (f"j'ai envie d'aller parler à {proche_ami}")}
        return {"vers": None, "loin_de": None,
                "raison": "je suis bien où je suis"}
