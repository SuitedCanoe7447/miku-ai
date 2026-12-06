# -*- coding: utf-8 -*-
"""Tests du PILOTE DE MARCHE, des MISSIONS et de la fuite physique.

Idée : elle ne pense pas seulement « j'aimerais parler à NOVA-02 » —
elle y va, avec ses jambes apprises. Et quand le monde lui confie une
mission (fast food), elle enchaîne : aller, prendre, porter, donner.
"""

import math
import time
import unittest

from miku.social.carte import CarteMentale
from miku.social.perception import PerceptionSociale

from tests.test_social_plus import VécuFaux, perception_neuve


# ---------------------------------------------------------------------
def monde_plat():
    c = CarteMentale()
    c.sol = [[x, 0.0] for x in range(-10, 11)]
    return c


def avance(p, secondes):
    """Fait vivre le moteur `secondes` (temps figé : déterministe).
    Reproduit la boucle interne de PoseSource sans dépendre de l'horloge."""
    pas = int(secondes / p.dt)
    for _ in range(pas):
        if p._tick_vie(p.dt) and p._tick_cible():
            p.body.step(p.pol.act(p.body.state(), p.dt))


class TestTerrainRelatif(unittest.TestCase):
    """Le monde relu depuis son orientation : exact, pas approximatif."""

    def test_face_au_monde_identique(self):
        from miku.avatar.serve2 import TerrainRelatif
        from miku.body.physics import SlopeTerrain
        t = TerrainRelatif(SlopeTerrain(0.2))
        for lx in (-3.0, 0.0, 2.5):
            self.assertAlmostEqual(t.height(lx),
                                   math.tan(0.2) * lx, places=6)
            self.assertAlmostEqual(t.slope(lx), math.tan(0.2), places=6)

    def test_demie_tour_pente_inversee(self):
        """Tournée à 180°, une montée devient une descente — et le sol
        sous un même point du monde reste LE MÊME."""
        from miku.avatar.serve2 import TerrainRelatif
        from miku.body.physics import SlopeTerrain
        monde = SlopeTerrain(0.2)
        t = TerrainRelatif(monde)
        h_face = t.height(4.0)               # 4 m devant elle
        t.sens, t.ancre = -1, 0.0
        h_tourne = t.height(-4.0)            # « -4 devant elle » = +4 monde
        self.assertAlmostEqual(h_face, h_tourne, places=6)
        self.assertAlmostEqual(t.slope(0.0), -math.tan(0.2), places=6)


class TestPiloteMarche(unittest.TestCase):
    """Elle MARCHE vers ce qu'elle veut — et s'arrête arrivée."""

    @classmethod
    def setUpClass(cls):
        from miku.avatar.serve2 import PoseSource
        cls.p = PoseSource("flat")
        cls.p.mode = "test"
        cls.p.vécu = VécuFaux()

    def test_marche_vers_cible_devant(self):
        p = self.p
        p.body.reset()
        p.terrain.sens, p.terrain.ancre = 1, 0.0
        p.cible = {"x": 6.0, "y": 0.0, "nom": "NOVA-02",
                   "pourquoi": "aller parler à NOVA-02"}
        for _ in range(4000):
            if p.cible is None:
                break
            avance(p, 0.5)
        self.assertIsNone(p.cible, "elle doit finir par arriver")
        self.assertGreaterEqual(p.monde_x, 6.0 - 0.9)
        arrives = [e for e in p.vécu.episodes
                   if e.get("intention") == "rejoindre NOVA-02"]
        self.assertTrue(arrives, "elle doit VIVRE son arrivée")

    def test_demi_tour_cible_derriere(self):
        """Cible derrière elle : elle se retourne (sens inversé, position
        monde préservée) puis y va."""
        p = self.p
        p.body.reset()
        p.terrain.sens, p.terrain.ancre = 1, 0.0
        avance(p, 1.0)                       # elle avance un peu d'abord
        x_avant = p.monde_x
        p.cible = {"x": x_avant - 4.0, "y": 0.0, "nom": "le comptoir",
                   "pourquoi": ""}
        avance(p, 0.2)
        self.assertEqual(p.terrain.sens, -1, "elle s'est retournée")
        self.assertAlmostEqual(p.monde_x, x_avant, places=1)
        # puis elle progresse VERS la cible (dans le monde)
        for _ in range(4000):
            if p.cible is None:
                break
            avance(p, 0.5)
        self.assertIsNone(p.cible)
        self.assertLessEqual(p.monde_x, x_avant - 3.0)

    def test_aller_vers_sanitise_et_refroidit(self):
        p = self.p
        p.cible = None
        p._cible_interdite.clear()
        self.assertFalse(p.aller_vers("n'importe quoi"), "non-numérique refusé")
        self.assertTrue(p.aller_vers(5.0, 0.0, nom="NOVA-02"))
        self.assertEqual(p.cible["nom"], "NOVA-02")
        # la même cible qui bouge : on la suit (pas de re-création)
        self.assertTrue(p.aller_vers(6.0, 0.0, nom="NOVA-02"))
        self.assertEqual(p.cible["x"], 6.0)


# ---------------------------------------------------------------------
class SourceFaux:
    """Un corps factice pour tester les missions sans la physique."""

    def __init__(self, x=0.0):
        self.x = x
        self.cible = None
        self.allers = []
        self.arrets = []

    @property
    def monde_x(self):
        return self.x

    def arreter(self, duree=1.2):
        self.arrets.append(time.time())
        self.cible = None
        return True

    def aller_vers(self, x, y=None, nom="", pourquoi="", force=False):
        self.allers.append((x, nom, pourquoi, force))
        self.cible = {"x": x, "y": y or 0.0, "nom": nom, "pourquoi": pourquoi}
        return True

    def arrive(self, seuil=0.8):
        if not self.cible:
            return None
        return abs(self.cible["x"] - self.x) <= seuil


def carte_fastfood():
    c = monde_plat()
    c.objets = [{"id": "frites_1", "type": "barquette de frites",
                 "portable": True, "x": 4.0, "y": 0.0}]
    c.agents = {"NOVA-02": {"x": -3.0, "y": 0.0}}
    return c


class TestMissions(unittest.TestCase):
    def test_mission_fastfood_complete(self):
        from miku.mission import GestionMissions, tache_fastfood
        v = VécuFaux()
        envoyes = []
        g = GestionMissions(nom="MIKU-01", vécu=v,
                            diffuser=lambda t, **c: envoyes.append((t, c)))
        g.auto = True
        carte = carte_fastfood()
        src = SourceFaux(x=0.0)

        # démarrage EXPLICITE : le mode auto choisit au hasard parmi tout
        # ce qui est faisable — on veut tester LE fast food, précisément.
        g.démarrer(tache_fastfood(carte))
        self.assertTrue(g.encours())
        self.assertIn("tâche", v.episodes[-1]["recit"].lower())

        # étape 1 : aller vers les frites (le corps reçoit l'ordre)
        g.tick(carte, src)
        self.assertTrue(src.allers and src.allers[-1][1] == "objet:frites_1")
        src.x = 4.0                          # elle est arrivée (physiquement)
        carte.moi = {"x": 4.0, "y": 0.0}      # ... et le monde le voit
        g.tick(carte, src)
        self.assertEqual(g.étape, 1)

        # étape 2 : à portée de bras -> PRENDRE (le monde le voit)
        g.tick(carte, src)
        self.assertEqual(g.étape, 2)
        types = [t for t, _ in envoyes]
        self.assertIn("interaction", types)
        interaction = envoyes[-1][1]
        self.assertEqual(interaction["action"], "prendre")
        self.assertEqual(interaction["cible"], "frites_1")

        # étape 3 : porter la commande à NOVA-02
        g.tick(carte, src)
        self.assertEqual(src.allers[-1][1], "agent:NOVA-02")
        src.x = -3.0
        carte.moi = {"x": -3.0, "y": 0.0}
        g.tick(carte, src)
        self.assertEqual(g.étape, 3)

        # étape 4 : DONNER (interagie, dirigée au client)
        g.tick(carte, src)
        self.assertIsNone(g.mission, "mission finie")
        dernier = [e for e in v.episodes if "accomplie" in e["recit"]]
        self.assertTrue(dernier, "elle doit être fière d'elle")

        # auto : après le repos, une nouvelle mission repart
        g._fini_a = time.time() - 999
        g.tick(carte, src)
        self.assertTrue(g.encours())

    def test_mission_abandonnee_si_cible_disparait(self):
        from miku.mission import GestionMissions
        v = VécuFaux()
        g = GestionMissions(nom="MIKU-01", vécu=v)
        g.démarrer(__import__("miku.mission", fromlist=["Mission"]).Mission(
            "test", "aller voir",
            [{"faire": "aller", "cible": "objet:disparu", "pourquoi": ""}]))
        g.tick(carte_fastfood(), SourceFaux())
        self.assertIsNone(g.mission)
        self.assertIn("disparu", v.episodes[-1]["recit"])

    def test_proposer_refuse_monde_vide(self):
        from miku.mission import GestionMissions
        g = GestionMissions()
        c = CarteMentale()                   # aucun objet, aucun sol
        self.assertIsNone(g.proposer(c))

    def test_resout_la_casse_na_pas_dimportance(self):
        # bug vu en combat contre SANS : « agent:sans » abandonnait la
        # tâche parce que l'agent s'appelle SANS — un auteur de tâche
        # extérieur ne devinera jamais la casse exacte des noms
        from miku.mission import résout
        carte = carte_fastfood()
        self.assertEqual(résout(carte, "agent:nova-02"),
                         carte.agents["NOVA-02"])
        self.assertEqual(résout(carte, "agent:NOVA-02"),
                         carte.agents["NOVA-02"])
        carte.objets.append({"id": "Nid_MG42", "type": "os",
                             "portable": False, "x": 5.0, "y": 0.0})
        self.assertEqual(résout(carte, "objet:nid_mg42")["x"], 5.0)
        self.assertIsNone(résout(carte, "agent:personne"))

    def test_interaction_hors_de_portee_la_fait_avancer(self):
        # bug vu en démo (Omaha Beach) : l'étape « tirer » hors de portée
        # laissait la mission coincée et son corps dérivait à l'infini
        from miku.mission import GestionMissions, mission_depuis_dictionnaire
        v = VécuFaux()
        g = GestionMissions(nom="MIKU-01", vécu=v)
        g.démarrer(mission_depuis_dictionnaire({
            "nom": "tir au 75", "étapes": [
                {"interaction": "tirer", "cible": "objet:nid_mg",
                 "pourquoi": "tir au 75"}]}))
        carte = carte_fastfood()
        carte.objets.append({"id": "nid_mg",
                             "type": "nid de mitrailleuse MG42",
                             "portable": False, "x": 11.0, "y": 0.0})
        src = SourceFaux(x=0.0)
        carte.moi = {"x": 0.0, "y": 0.0}
        g.tick(carte, src)
        self.assertTrue(src.allers,
                        "hors de portée, elle doit MARCHER vers la cible")
        self.assertEqual(src.allers[-1][0], 11.0)
        self.assertTrue(src.allers[-1][3], "la mission force le déplacement")
        self.assertTrue(g.encours())

    def test_attendre_et_dire_la_tiennent_sur_place(self):
        # bug vu en démo : pendant « attendre », la marche par défaut la
        # faisait dériver — la suite de la tâche devenait hors de portée
        from miku.mission import GestionMissions, mission_depuis_dictionnaire
        v = VécuFaux()
        g = GestionMissions(nom="MIKU-01", vécu=v)
        g.démarrer(mission_depuis_dictionnaire({
            "nom": "souffler", "étapes": [
                {"attendre": 5, "pourquoi": "calculer la hausse"},
                {"dire": "c'est fait"}]}))
        carte = carte_fastfood()
        src = SourceFaux(x=2.0)
        carte.moi = {"x": 2.0, "y": 0.0}
        g.tick(carte, src)
        self.assertTrue(src.arrets, "attendre : elle doit SE TENIR là")
        g.tick(carte, src)                   # toujours en train d'attendre
        self.assertGreaterEqual(len(src.arrets), 2)
        src.x = 9.0
        carte.moi = {"x": 9.0, "y": 0.0}
        g._attend_depuis = time.time() - 99  # l'attente est finie
        g.tick(carte, src)                   # elle passe à « dire »
        g.tick(carte, src)                   # ... et elle le dit (battement suivant)
        self.assertTrue(src.arrets, "dire : elle reste immobile aussi")
        self.assertFalse(g.encours())


class TestFuitePhysique(unittest.TestCase):
    """Une bousculade fraîche -> il devient une PEUR -> elle s'écarte."""

    def _perception_avec(self, action, age_s):
        p = perception_neuve(vécu=VécuFaux())
        p._nom_moi = "MIKU-01"
        l = p._lien("GROSSO-09")
        l.present = True                     # il est là (hello vu)
        l.derniere_interaction = (time.time() - age_s, action)
        return p

    def test_bousculade_recente_fait_peur(self):
        from miku.avatar.serve2 import peurs_du_moment
        import miku.avatar.serve2 as s2
        vieux = s2.SOCIAL
        s2.SOCIAL = self._perception_avec("bousculer", age_s=5.0)
        try:
            self.assertIn("GROSSO-09", peurs_du_moment())
        finally:
            s2.SOCIAL = vieux

    def test_bousculade_ancienne_oubliee(self):
        from miku.avatar.serve2 import peurs_du_moment
        import miku.avatar.serve2 as s2
        vieux = s2.SOCIAL
        s2.SOCIAL = self._perception_avec("bousculer", age_s=3600.0)
        try:
            self.assertNotIn("GROSSO-09", peurs_du_moment())
        finally:
            s2.SOCIAL = vieux

    def test_main_donne_confiance_pas_peur(self):
        from miku.avatar.serve2 import peurs_du_moment
        import miku.avatar.serve2 as s2
        vieux = s2.SOCIAL
        s2.SOCIAL = self._perception_avec("main", age_s=5.0)
        try:
            self.assertNotIn("GROSSO-09", peurs_du_moment())
        finally:
            s2.SOCIAL = vieux


if __name__ == "__main__":
    unittest.main()
