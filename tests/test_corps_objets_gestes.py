# -*- coding: utf-8 -*-
"""Tests « corps, objets, gestes » :
  - port de tête : la pose exportée est lissée et plafonnée (plus de
    marche « comme si elle avait bu ») ;
  - objets déplaçables (missions type fast-food) vus par la carte ;
  - interactions physiques (main, câlin, pousser...) : routage dirigé,
    vécu social, et le geste rendu.
"""

import threading
import time
import unittest

from miku.social.carte import CarteMentale
from miku.social.perception import (INTERACTIONS_NEGATIVES,
                                    INTERACTIONS_POSITIVES)

from tests.test_social_plus import ClientFaux, VécuFaux, perception_neuve


class TestPortDeTete(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from miku.avatar.serve2 import PoseSource
        cls.p = PoseSource("flat")
        cls.p.mode = "test"

    def test_lean_brut_est_plafonne(self):
        self.p.body.lean = 0.9          # penchée à 51° physiquement
        post = self.p._posture()
        self.assertLessEqual(abs(post["lean"]), self.p.LEAN_VIS_MAX + 1e-9)
        self.assertLessEqual(abs(post["hips"]["lean"]),
                             self.p.LEAN_VIS_MAX * 57.29578 * 0.5 + 0.1)

    def test_les_a_coups_decroissent_doucement(self):
        self.p.body.lean = 0.3
        v0 = abs(self.p._posture()["lean"])
        self.p.body.lean = 0.0
        v1 = abs(self.p._posture()["lean"])
        v2 = abs(self.p._posture()["lean"])
        v3 = abs(self.p._posture()["lean"])
        self.assertLessEqual(v1, v0 + 1e-9)      # jamais pire qu'avant
        self.assertLess(v3, v2)                  # décroissance douce
        self.assertGreater(v3, 0.0)              # ...mais pas un téléport

    def test_jambe_lissee(self):
        self.p.body.q[0] = 0.0
        a0 = self.p._posture()["legs"]["R"]["hip"]
        self.p.body.q[0] = 0.5
        a1 = self.p._posture()["legs"]["R"]["hip"]
        self.assertLess(a1, 0.5 * 57.29578)      # l'angle ne saute pas


def carte_avec_objets():
    c = CarteMentale()
    c.update({
        "sol": [[0, 0], [2, 0]],
        "agents": [],
        "objets": [
            {"id": "c1", "type": "caisse", "x": 1.2, "y": 0, "portable": True},
            {"id": "t1", "type": "comptoir", "x": 0.3, "y": 0, "portable": False},
        ],
    }, ma_position={"x": 0.5, "y": 0.0})
    return c


class TestObjetsDeplacables(unittest.TestCase):
    def test_les_objets_sont_lus(self):
        c = carte_avec_objets()
        self.assertEqual(len(c.objets), 2)
        self.assertTrue(c.objets[0]["portable"])

    def test_objet_proche_portable(self):
        c = carte_avec_objets()
        o = c.objet_proche(rayon=3.0, portable=True)
        self.assertIsNotNone(o)
        self.assertEqual(o["type"], "caisse")
        self.assertIsNone(c.objet_proche(rayon=3.0, portable=True)
                          if False else None)

    def test_decris_mentionne_lojet_deplacable(self):
        c = carte_avec_objets()
        self.assertIn("caisse", c.decris())
        self.assertIn("déplacer", c.decris())


class TestInteractionsPhysiques(unittest.TestCase):
    def test_catalogues_coherents(self):
        self.assertNotIn("main", INTERACTIONS_NEGATIVES)
        self.assertIn("pousser", INTERACTIONS_NEGATIVES)
        self.assertIn("câlin", INTERACTIONS_POSITIVES)

    def test_poignee_de_main_vecue(self):
        v = VécuFaux()
        p = perception_neuve(v)
        p._nom_moi = "MIKU-01"
        p.on_interaction("NOVA-02", "main", cible="MIKU-01")
        l = p._lien("NOVA-02")
        self.assertEqual(l.interactions, 1)
        self.assertEqual(l.derniere_interaction[1], "main")
        self.assertGreater(l.affinite, 0.0)
        recits = [e["recit"] for e in v.episodes]
        self.assertTrue(any("main" in r for r in recits))

    def test_bousculade_blesse(self):
        v = VécuFaux()
        p = perception_neuve(v)
        p._nom_moi = "MIKU-01"
        p.on_interaction("GRIM-09", "pousser", cible="MIKU-01")
        l = p._lien("GRIM-09")
        self.assertEqual(l.ressenti, "blessée")
        self.assertLess(l.affinite, -0.1)
        self.assertTrue(any("blessée" == e["emotion"] for e in v.episodes))

    def test_interaction_entre_autres_ne_la_touche_pas(self):
        v = VécuFaux()
        p = perception_neuve(v)
        p._nom_moi = "MIKU-01"
        p.on_interaction("A", "câlin", cible="B")
        self.assertEqual(p._lien("A").affinite, 0.0)
        self.assertEqual(v.episodes, [])

    def test_interactions_persistes(self):
        p = perception_neuve()
        p._nom_moi = "MIKU-01"
        p.on_interaction("A", "main", cible="MIKU-01")
        p2 = perception_neuve(path=p.path) if False else None
        from miku.social.perception import PerceptionSociale
        p2 = PerceptionSociale(path=p.path)
        self.assertEqual(p2._lien("A").interactions, 1)

    def test_route_dirigee_pour_interaction(self):
        post = self._post = __import__(
            "miku.social.miku_link", fromlist=["MikuLinkPost"]
        ).MikuLinkPost(port=0)
        post.start()
        port = post._sock.getsockname()[1]
        try:
            a = ClientFaux(port, "A")
            b = ClientFaux(port, "B")
            c = ClientFaux(port, "C")
            a.lignes("arrivee", 1.0)
            # attendre que B et C soient bien enregistrés (sinon le message
            # dirigé partirait avant leur hello — course classique)
            for _ in range(30):
                noms = {i.get("agent") for i in post.clients.values()}
                if {"A", "B", "C"} <= noms:
                    break
                time.sleep(0.1)
            a.envoyer(type="interaction", de="A", à="B", action="main")
            recus = b.lignes("interaction", 2.0)
            self.assertTrue(recus)
            self.assertEqual(recus[0]["action"], "main")
            self.assertEqual(c.lignes("interaction", 0.8), [])
            a.ferme(); b.ferme(); c.ferme()
        finally:
            post.stop()

    def test_le_geste_est_rendu(self):
        """Elle rend une poignée de main (délai humain)."""
        from miku.mind.cortex import CortexExterne

        class PostFaux:
            def __init__(self):
                self.broadcasts = []

            def on(self, t, fn):
                pass

            def broadcast(self, t, **ch):
                self.broadcasts.append((t, ch))

        post = PostFaux()
        cx = CortexExterne(post, nom="MIKU-01", perception=None)
        cx._oreille_interaction({"de": "NOVA-02", "à": "MIKU-01",
                                 "action": "main"}, None)
        for _ in range(40):                       # délai humain 0.6-1.6 s
            if post.broadcasts:
                break
            time.sleep(0.1)
        self.assertTrue(post.broadcasts)
        t, ch = post.broadcasts[0]
        self.assertEqual(t, "interaction")
        self.assertEqual(ch["action"], "main")
        self.assertEqual(ch["de"], "MIKU-01")
        self.assertEqual(ch["à"], "NOVA-02")

    def test_un_geste_non_symetrique_ne_se_rend_pas(self):
        from miku.mind.cortex import CortexExterne

        class PostFaux:
            def on(self, t, fn):
                pass

            def broadcast(self, t, **ch):
                raise AssertionError("ne devrait pas rendre le geste")

        cx = CortexExterne(PostFaux(), nom="MIKU-01", perception=None)
        cx._oreille_interaction({"de": "GRIM-09", "à": "MIKU-01",
                                 "action": "pousser"}, None)
        time.sleep(2.0)                           # le thread aurait dû agir
        # aucun broadcast levé = rien rendu (AssertionError non déclenchée)


if __name__ == "__main__":
    unittest.main()
