# -*- coding: utf-8 -*-
"""Tests de LA VUE de MIKU-01 (miku/mind/vue.py) et de son câblage.

La vue reçoit les rapports du capteur caméra (Raspberry Pi) par le post
et décide ce que ça lui fait : sursaut, bonjour aux nouveaux visages,
et une description pour son cortex.
"""
import tempfile
import unittest

from miku.mind.corps import CorpsRessenti
from miku.mind.vue import Vue


def corps_neuf():
    return CorpsRessenti(nom="MIKU-01",
                         vécu=None)   # pas besoin du journal ici


class PostFaux:
    """Un post qui enregistre ce qu'elle diffuse (pour les bonjours)."""

    def __init__(self):
        self.diffusions = []

    def broadcast(self, type_msg, **champs):
        self.diffusions.append((type_msg, champs))


class TestVue(unittest.TestCase):
    """Ce qu'elle voit -> ce que ça lui fait."""

    def setUp(self):
        self.post = PostFaux()
        self.corps = corps_neuf()
        self.vue = Vue(nom="MIKU-01", post=self.post, corps=self.corps)

    def test_un_visage_en_face_est_décrit(self):
        self.vue.écouter({"de": "CAMERA",
                          "visages": [{"angle": 0.0, "distance": 1.5}],
                          "mouvement": 0.0})
        self.assertEqual(self.vue.nb_visages(), 1)
        self.assertIn("en face de toi", self.vue.décris())

    def test_les_visages_ont_leur_côté(self):
        self.vue.écouter({"de": "CAMERA",
                          "visages": [{"angle": -0.8}, {"angle": 0.7}]})
        d = self.vue.décris()
        self.assertIn("à gauche", d)
        self.assertIn("à droite", d)
        self.assertEqual(self.vue.nb_visages(), 2)

    def test_un_mouvement_fort_fait_sursauter_son_corps(self):
        self.vue.écouter({"de": "CAMERA", "visages": [],
                          "mouvement": 0.25})
        et = self.corps.état()
        self.assertTrue(et["zones"], "le sursaut devrait l'allumer")
        self.assertEqual(self.vue.état()["mouvement"], 0.25)

    def test_les_sursauts_ne_se_répètent_pas_en_série(self):
        for _ in range(5):
            self.vue.écouter({"de": "CAMERA", "mouvement": 0.3})
        # un seul sursaut en 10 s : les zones sont montées une seule fois
        # (chaque sursaut aurait empilé ~1.0 partout)
        self.assertLess(max(self.corps.zones.values()), 1.0)

    def test_un_nouveau_visage_recoit_un_bonjour(self):
        self.vue.écouter({"de": "CAMERA",
                          "visages": [{"angle": 0.1}], "mouvement": 0.0})
        self.assertEqual(len(self.post.diffusions), 0)  # pas encore stable
        import time as _t
        # on triche sur l'horloge : le visage « reste » depuis 2 s
        zone = list(self.vue.visages.keys())[0]
        self.vue.visages[zone]["depuis"] -= 2.0
        self.vue.écouter({"de": "CAMERA",
                          "visages": [{"angle": 0.1}], "mouvement": 0.0})
        # le visage est resté (même zone, même "depuis") -> bonjour
        saluts = [c for t, c in self.post.diffusions if t == "chat"]
        self.assertEqual(len(saluts), 1)
        self.assertEqual(saluts[0]["de"], "MIKU-01")
        self.assertTrue(saluts[0]["texte"])

    def test_un_visage_qui_change_de_côté_nest_pas_un_inconnu(self):
        # bug vu en démo : un visage qui passait de « en face » à « à
        # droite » (il tourne la tête !) redevenait un NOUVEAU arrivant —
        # bonjour, bonjour, bonjour...
        self.vue.écouter({"de": "CAMERA", "visages": [{"angle": 0.0}]})
        depuis = list(self.vue.visages.values())[0]["depuis"]
        self.vue.écouter({"de": "CAMERA", "visages": [{"angle": 0.7}]})
        info = self.vue.visages.get("à droite")
        self.assertIsNotNone(info)
        self.assertEqual(info["depuis"], depuis,
                         "la même personne qui tourne la tête garde son "
                         "ancienneté")

    def test_pas_de_deuxième_bonjour_tout_de_suite(self):
        import time as _t
        self.vue.écouter({"de": "CAMERA", "visages": [{"angle": 0.1}]})
        for info in self.vue.visages.values():
            info["depuis"] -= 5.0
        self.vue.écouter({"de": "CAMERA", "visages": [{"angle": 0.1}]})
        self.vue.écouter({"de": "CAMERA", "visages": [{"angle": 0.1}]})
        saluts = [c for t, c in self.post.diffusions if t == "chat"]
        self.assertEqual(len(saluts), 1)     # throttle 45 s

    def test_le_rapport_du_cerveau_vision_est_repris_tel_quel(self):
        self.vue.écouter({"de": "CAMERA", "visages": [], "mouvement": 0.0,
                          "description": "un chat dort sur le bureau"})
        self.assertIn("un chat dort sur le bureau", self.vue.décris())
        self.assertEqual(self.vue.état()["description"],
                         "un chat dort sur le bureau")

    def test_les_anciens_visages_disparaissent(self):
        self.vue.écouter({"de": "CAMERA", "visages": [{"angle": 0.0}]})
        self.vue.écouter({"de": "CAMERA", "visages": []})
        self.assertEqual(self.vue.nb_visages(), 1)   # encore dans la mémoire
        import time as _t
        for info in self.vue.visages.values():
            info["vu"] -= 10.0                       # 10 s sans le revoir
        self.vue.écouter({"de": "CAMERA", "visages": []})
        self.assertEqual(self.vue.nb_visages(), 0)

    def test_un_rapport_cassé_ne_casse_rien(self):
        for mauvais in (None, "pas un dict", {"de": "MIKU-01"},
                        {"visages": "pas une liste"},
                        {"mouvement": "beaucoup"}):
            try:
                self.vue.écouter(mauvais)
            except Exception as err:     # pragma: no cover
                self.fail(f"un rapport cassé a levé {err}")
        self.assertIsInstance(self.vue.décris(), str)

    def test_elle_ne_sécoute_pas_ellemême(self):
        self.vue.écouter({"de": "MIKU-01", "visages": [{"angle": 0.0}]})
        self.assertEqual(self.vue.nb_visages(), 0)


class TestVueDansCortex(unittest.TestCase):
    """Le cortex doit lui souffler ce qu'elle voit avant de parler."""

    def _cortex(self, vue):
        from miku.mind.cortex import CortexExterne
        return CortexExterne(post=None, vue=vue, model=None)

    def test_le_prompt_mentionne_ce_quelle_voit(self):
        vue = Vue(nom="MIKU-01")
        vue.écouter({"de": "CAMERA", "visages": [{"angle": 0.0}],
                     "description": "une porte entrouverte"})
        c = self._cortex(vue)
        pensée = c._penser("NOVA-02", "tu vois quelque chose ?")
        self.assertIn("Tu vois :", pensée)
        self.assertIn("une porte entrouverte", pensée)

    def test_sans_vue_pas_de_ligne(self):
        c = self._cortex(None)
        self.assertNotIn("Tu vois :", c._penser("NOVA-02", "salut"))

    def test_vue_vide_pas_de_ligne_non_plus(self):
        c = self._cortex(Vue(nom="MIKU-01"))   # aucun rapport reçu
        self.assertNotIn("Tu vois :", c._penser("NOVA-02", "salut"))


if __name__ == "__main__":
    unittest.main()
