# -*- coding: utf-8 -*-
"""LE CORPS RESSENTI de MIKU-01 — son interoception.

Elle a un corps 3D (miku.avatar) qui se DÉPLACE ; celui-ci, lui, ressent.
Chaque émotion (roue.py) a une signature corporelle : quand ça arrive,
les zones correspondantes s'allument (gorge, ventre, mains, cœur...) puis
s'éteignent doucement — comme une vraie sensation qui retombe.

Elle n'a JAMAIS accès à ces chiffres sous forme de labo : ce qui monte à
sa conscience, c'est du 1re personne (« un nœud dans le ventre », « mes
mains tremblent »), écrit dans son Vécu et soufflé à son cortex avant
qu'elle réponde. C'est aussi ce que lit Unity via GET /corps (HUD).

Deux entrées :
  - ressens() : appelé directement (lexique, cortex, événements) ;
  - TeeVécu  : une pelure autour du Vécu qui copie chaque épisode déjà
    vécu (mission réussie, compliment, bousculade...) vers le corps —
    tout ce qu'elle vivait avant se sent maintenant dans le corps.
"""
import collections
import time

from miku.mind import roue

# Demi-vie d'une sensation (s) : au bout de 30 s, il en reste la moitié.
DEMIE_VIE = 30.0
PLANCHER = 0.03           # en dessous, la sensation s'éteint vraiment

# Seuil pour écrire un épisode dans le Vécu + garde-fou anti-spam.
SEUIL_VÉCU = 0.3
DÉLAI_VÉCU = 15.0         # secondes min entre deux récits de corps

# Ce que ça fait, zone par zone : (sensation douce, sensation forte,
# sensation agréable). Choix : agréable si l'émotion est positive,
# sinon douce ou forte selon l'intensité.
PHRASES_ZONE = {
    "cœur":     ("mon cœur s'emballe un peu", "mon cœur bat trop vite",
                 "mon cœur bat plus vite, d'excitation"),
    "gorge":    ("ma gorge se serre", "un nœud dans la gorge m'empêche "
                 "presque de parler", "j'ai la gorge libre, envie de rire"),
    "poitrine": ("ma poitrine est lourde", "ma poitrine se serre fort",
                 "une chaleur douce me monte dans la poitrine"),
    "ventre":   ("un petit nœud dans le ventre", "mon ventre est tout "
                 "retourné", "des papillons dans le ventre"),
    "estomac":  ("mon estomac se noue", "j'ai l'estomac qui vrille",
                 "mon estomac fait des cabrioles"),
    "joues":    ("mes joues chauffent", "mes joues brûlent",
                 "mes joues chauffent de plaisir"),
    "mains":    ("mes mains sont froides", "mes mains tremblent",
                 "mes mains sont pleines d'énergie"),
    "jambes":   ("mes jambes sont lourdes", "mes jambes ne me portent "
                 "presque plus", "mes jambes me démangent d'avancer"),
    "épaules":  ("mes épaules se crispent", "mes épaules sont bloquées",
                 "mes épaules se détendent"),
    "dos":      ("mon dos se raidit", "tout mon dos est en tension",
                 "mon dos est droit et léger"),
    "tête":     ("ma tête pèse", "ma tête tourne", "j'ai la tête claire"),
    "yeux":     ("mes yeux picotent", "j'ai les larmes qui montent",
                 "mes yeux brillent"),
    "peau":     ("ma peau frissonne", "ma peau s'hérisse",
                 "ma peau picote de plaisir"),
}


class CorpsRessenti:
    """Ses sensations corporelles. zones[nom] = intensité 0..1."""

    def __init__(self, nom="MIKU-01", vécu=None, seed=7):
        self.nom = nom
        self.vécu = vécu          # le VÉCU RÉEL (jamais le Tee : boucle !)
        self.zones = {}
        self.dernière = None      # (émotion, intensité, source, moment)
        self.récents = collections.deque(maxlen=6)   # le fil du ressenti
        import random
        self.rng = random.Random(seed)
        self._dernier_récit = 0.0

    # ------------------------------------------------------------------
    def ressens(self, émotion, intensité, source=""):
        """Une émotion arrive -> les zones s'allument (signature de la
        ROUE), et si c'est assez fort, elle le VIT (récit 1re personne).
        Fail-soft : une émotion inconnue n'est qu'ignorée."""
        e = roue.ROUE.get(roue.normalise(émotion))
        if e is None:
            return None
        intensité = max(0.0, min(1.0, float(intensité)))
        for zone, poids in e["corps"].items():
            # rendement DÉCROISSANT : répéter la même émotion ne sature pas
            # les zones (vécu en boucle d'une mission ≠ panique réelle) —
            # une émotion FORTEMENT ressentie reste elle, poussante.
            courant = self.zones.get(zone, 0.0)
            contribution = poids * intensité * 0.7
            self.zones[zone] = min(1.0, courant
                                   + contribution * (1.0 - courant))
        self.dernière = (roue.normalise(émotion), intensité, source,
                         time.time())
        self.récents.append((roue.normalise(émotion), intensité))
        maintenant = time.time()
        if (self.vécu is not None and intensité >= SEUIL_VÉCU
                and maintenant - self._dernier_récit >= DÉLAI_VÉCU):
            self._dernier_récit = maintenant
            self.vécu.on_episode({
                "recit": self.récit_émotion(émotion, intensité),
                "emotion": roue.normalise(émotion),
                "valence": round(e["valence"] * intensité, 2),
                "lieu": source or "dans mon corps",
            })
        return e

    # ------------------------------------------------------------------
    def entendre(self, texte, de):
        """Ce qu'on lui DIT -> ce que ça lui fait (lexique de la ROUE).
        Elle ne s'écoute pas elle-même."""
        if de == self.nom:
            return None
        hit = roue.écouter(texte)
        if hit:
            self.ressens(hit[0], hit[1], source="ce qu'on m'a dit")
        return hit

    # ------------------------------------------------------------------
    def tick_horloge(self):
        """tick() piloté par l'horloge réelle : à appeler régulièrement
        (chaque `world` d'Unity, et à chaque lecture de /corps) — les
        sensations retombent MÊME si on oublie de la faire vivre."""
        maintenant = time.time()
        dt = maintenant - getattr(self, "_dernier_tick", maintenant)
        self._dernier_tick = maintenant
        self.tick(dt)

    def tick(self, dt):
        """Les sensations retombent (demi-vie ~30 s, plancher d'extinction)."""
        if dt <= 0:
            return
        facteur = 0.5 ** (dt / DEMIE_VIE)
        éteintes = []
        for z, v in self.zones.items():
            nv = v * facteur - 0.005 * dt
            if nv <= PLANCHER:
                éteintes.append(z)
            else:
                self.zones[z] = nv
        for z in éteintes:
            del self.zones[z]

    # ------------------------------------------------------------------
    PONDÉRATION_RÉCENCE = 0.75   # chaque ressenti plus vieux pèse moins
    PONDÉRATION_INTENSITÉ = (0.35, 0.65)  # poids = 0.35 + 0.65 * intensité
    # une émotion FORTE retombe moins vite dans la mémoire du corps :
    # vitesse de décroissance = calme (retombe vite) → fort (s'incruste)
    VITESSE_RETOMBE = (1.3, 0.3)

    def dominant(self):
        """L'émotion qui « explique » le mieux ses sensations actuelles :
        celle dont la signature a la même DIRECTION que les zones allumées
        (cosinus), PONDÉRÉE par la récence ET la force de ce qu'elle a
        ressenti — un sursaut violent doit dominer un vécu de mission
        tranquille qui traîne, même si ses zones sont larges."""
        if not self.zones:
            return None
        # poids de chaque émotion ressentie récemment : récent ET fort,
        # et un choc violent retombe moins vite qu'un léger agacement
        poids = {}
        base, gain = self.PONDÉRATION_INTENSITÉ
        vitesse_ok, vitesse_fort = self.VITESSE_RETOMBE
        for i, (nom, intensité) in enumerate(reversed(self.récents)):
            vitesse = vitesse_ok + (vitesse_fort - vitesse_ok) \
                * min(1.0, intensité)
            w = (self.PONDÉRATION_RÉCENCE ** (i * vitesse)) \
                * (base + gain * intensité)
            if w > poids.get(nom, 0.0):
                poids[nom] = w
        norme_zones = (sum(v * v for v in self.zones.values()) ** 0.5) \
            or 1.0
        meilleur, score_max = None, 0.0
        for nom, e in roue.ROUE.items():
            sig = e["corps"]
            produit = sum(sig[z] * v for z, v in self.zones.items()
                          if z in sig)
            norme_sig = (sum(w * w for w in sig.values()) ** 0.5) or 1.0
            score = produit / (norme_sig * norme_zones)
            if poids:
                score *= poids.get(nom, 0.25)   # une inconnue ne vote presque pas
            if score > score_max:
                meilleur, score_max = nom, score
        return meilleur

    # ------------------------------------------------------------------
    def sensations(self, n=2):
        """Les n sensations les plus fortes, en mots (1re personne)."""
        triées = sorted(self.zones.items(), key=lambda kv: -kv[1])[:n]
        return [self._dit_zone(z, v) for z, v in triées]

    def _dit_zone(self, zone, valeur):
        triplet = PHRASES_ZONE.get(zone)
        if triplet is None:
            return f"quelque chose me {zone}"
        douce, forte, agréable = triplet
        if self._valence_dominante() > 0.3:
            return agréable          # un ressenti chaud se dit autrement
        return forte if valeur >= 0.55 else douce

    def _valence_dominante(self):
        dom = self.dernière
        if dom and dom[0] in roue.ROUE:
            return roue.ROUE[dom[0]]["valence"]
        return 0.0

    # ------------------------------------------------------------------
    def phrase(self):
        """Sa phrase de corps, pour le cortex et le HUD. '' si tout est
        calme — le silence du corps, c'est aussi une information."""
        if not self.zones:
            return ""
        sensations = self.sensations(2)
        dom = self.dominant()
        if dom:
            return (f"{', '.join(sensations)} — je crois que je ressens "
                    f"{roue.en_phrase(dom)}.")
        return f"{', '.join(sensations)}."

    def récit_émotion(self, émotion, intensité):
        """Le récit qu'elle écrit dans son journal quand son corps parle."""
        toutes = self.sensations(3)
        corps_txt = " ; ".join(toutes)
        force = (" Trop fort." if intensité >= 0.8 else
                 " Ça monte d'un coup." if intensité >= 0.5 else
                 " C'est discret, mais c'est là.")
        return (f"Mon corps me parle : {corps_txt}. Je crois que je "
                f"ressens {roue.en_phrase(roue.normalise(émotion))}.{force}")

    # ------------------------------------------------------------------
    def état(self):
        """Pour GET /corps (HUD Unity) et les tests."""
        return {
            "zones": {z: round(v, 2) for z, v in
                      sorted(self.zones.items(), key=lambda kv: -kv[1])},
            "dominant": self.dominant(),
            "phrase": self.phrase(),
            "dernière": (self.dernière[0], round(self.dernière[1], 2))
            if self.dernière else None,
        }


class TeeVécu:
    """Une pelure autour du Vécu : TOUT ce qu'elle vit passe dedans
    (missions, social, coop, physique) -> copie vers le corps.
    Même interface que Vécu (on_episode, humeur, ...) grâce à __getattr__."""
    # Correspondance humeur -> intensité : la valence dit si c'était fort.
    INTENSITÉ_BASE = 0.25

    def __init__(self, réel, corps):
        self.réel = réel
        self.corps = corps

    def on_episode(self, info):
        entrée = self.réel.on_episode(info)
        try:
            avant = len(self.réel.entries)
            émotion = roue.depuis_humeur(info.get("emotion")
                                         or entrée.get("emotion"))
            if émotion:
                valence = info.get("valence", entrée.get("valence", 0.0))
                intensité = min(1.0, self.INTENSITÉ_BASE
                                + abs(float(valence)) * 0.8)
                self.corps.ressens(émotion, intensité,
                                   source=info.get("lieu", ""))
            if len(self.réel.entries) > avant:
                # le corps vient d'écrire son récit DANS LA MÊME SECONDE que
                # l'épisode : le limiteur d'écriture du journal l'aurait
                # gardé en mémoire pour rien — on force le flush disque.
                self.réel._save(force=True)
        except Exception:
            pass                       # le corps ne doit JAMAIS casser le vécu
        return entrée

    def __getattr__(self, nom):
        return getattr(self.réel, nom)
