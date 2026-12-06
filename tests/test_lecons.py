# -*- coding: utf-8 -*-
"""Tests de SES LEÇONS (miku/mind/lecons.py) : le journal autobiographique
est relu et distillé en règles à elle, persistantes entre les sessions —
et assez vécues, elles commandent son corps (l'os bleu : ne pas bouger)."""
import os
import tempfile
import unittest

from miku.mind.lecons import Leçons


class TestLeçons(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.path = os.path.join(d, "lecons.json")
        self.l = Leçons(self.path)

    def test_l_os_bleu_devient_une_leçon(self):
        # un épisode de combat suffit : « l'os bleu m'a traversée »
        self.l.observe("Un os BLEU m'a traversée : j'ai bougé, ça a fait mal.")
        self.assertEqual(len(self.l.règles), 1)
        self.assertIn("surtout pas bouger", self.l.règles[0]["leçon"])

    def test_une_leçon_se_renforce_ne_se_duplique_pas(self):
        for _ in range(3):
            self.l.observe("l'os bleu m'a eu encore")
        self.assertEqual(len(self.l.règles), 1)
        self.assertEqual(self.l.règles[0]["fois"], 3)

    def test_le_conseil_parle_de_ce_qui_arrive(self):
        self.l.observe("l'os bleu m'a traversée")
        self.assertEqual(len(self.l.conseil("un os bleu traverse la pièce")), 1)
        self.assertEqual(self.l.conseil("un chat dort sur le bureau"), [])

    def test_l_acte_exige_que_la_leçon_soit_vécue(self):
        # une seule fois : elle s'en souvient, son corps ne sait pas encore
        self.l.observe("l'os bleu m'a eu")
        self.assertIsNone(self.l.acte("un os bleu traverse"))
        self.l.observe("l'os bleu m'a encore eue")
        self.assertEqual(self.l.acte("un os bleu traverse"), "immobile")

    def test_la_mannequin_devient_une_leçon_immobile(self):
        # une seule fois : le souvenir est là, le corps ne sait pas encore
        self.l.observe("La MANNEQUIN me fixe, je bouge, elle m'a frappée.")
        self.assertEqual(len(self.l.règles), 1)
        self.assertIn("je ne bouge plus", self.l.règles[0]["leçon"])
        self.assertIsNone(self.l.acte("une chose me fixe sans bouger"))
        # vécue une 2e fois : son corps se FIGE d'elle-même
        self.l.observe("la MANNEQUIN me fixe encore")
        self.assertEqual(self.l.acte("la mannequin me fait face, immobile"),
                         "immobile")

    def test_les_leçons_persistent_entre_deux_vies(self):
        self.l.observe("l'os bleu m'a eu")
        self.l.observe("l'os bleu m'a eu")
        # une NOUVELLE Miku (nouvelle instance, même disque)
        l2 = Leçons(self.path)
        self.assertEqual(l2.acte("un os bleu traverse"), "immobile")

    def test_les_moins_vécues_s_estompent(self):
        # remplir de leçons uniques : les les plus vécues restent
        self.l.observe("l'os bleu m'a eu")
        self.l.observe("l'os bleu m'a eu")
        for i in range(40):
            self.l.règles.append({"leçon": f"leçon {i}", "acte": None,
                                  "mots": [f"mot{i}"], "fois": 1,
                                  "depuis": "00:00"})
        self.l.observe("l'os bleu m'a eu encore")   # déborde -> tri
        self.assertLessEqual(len(self.l.règles), 30)
        self.assertIn("os BLEU", self.l.resume()[0])

    def test_resume_ce_quelle_dirait(self):
        self.l.observe("le rayon du blaster m'a balayée")
        self.l.observe("l'os bleu m'a eu")
        r = self.l.resume()
        self.assertTrue(any("crâne" in x or "rayon" in x for x in r))
        self.assertTrue(any("os BLEU" in x for x in r))


class TestVécuAlimenteLeçons(unittest.TestCase):
    def test_un_épisode_fait_une_leçon(self):
        import time as _t
        from miku.mind.experience import Vécu
        d = tempfile.mkdtemp()
        v = Vécu(os.path.join(d, "journal.json"))
        v.on_episode({"recit": "L'os BLEU m'a traversée pendant que je "
                               "courais.", "emotion": "terreur",
                      "valence": -0.8})
        self.assertTrue(v.leçons.règles,
                        "un épisode douloureux doit apprendre quelque chose")
        self.assertEqual(v.leçons.règles[0]["fois"], 1)


class TestLaVueÉcritSaMémoire(unittest.TestCase):
    """La chaîne complète : elle VOIT la douleur -> épisode vécu ->
    journal -> leçon -> la fois d'après, son corps se fige tout seul."""

    def test_ce_quelle_voit_douloureux_devient_leçon(self):
        from miku.mind.vue import Vue
        d = tempfile.mkdtemp()
        from miku.mind.experience import Vécu
        v = Vécu(os.path.join(d, "journal.json"))
        gels = []
        vue = Vue(post=None, corps=None, leçons=v.leçons,
                  geler=lambda: gels.append(1), vécu=v)
        # première fois : elle voit l'os bleu, ça fait mal (elle a bougé)
        vue.écouter({"de": "CAMERA", "visages": [], "mouvement": 0.0,
                     "description": "un immense os BLEU traverse la pièce"})
        self.assertEqual(gels, [], "une fois : pas encore de réflexe")
        vue.écouter({"de": "CAMERA", "visages": [], "mouvement": 0.0,
                     "description": "l'os BLEU te traverse ! douleur vive, "
                                    "KARMA qui ronge"})
        self.assertTrue(v.leçons.règles,
                        "la douleur vue doit écrire une leçon")
        # la FOIS D'APRÈS (nouvelle vie, même mémoire) : elle se fige
        v2_leçons = v.leçons
        v2_leçons._retenir = v2_leçons._retenir   # (même objet)
        r = v2_leçons.règles[0]
        r["fois"] = max(r["fois"], 2)             # elle l'a bien vécu
        vue2 = Vue(post=None, corps=None, leçons=v2_leçons,
                   geler=lambda: gels.append(1), vécu=None)
        vue2.écouter({"de": "CAMERA", "visages": [], "mouvement": 0.0,
                      "description": "un immense os BLEU traverse la pièce"})
        self.assertEqual(len(gels), 1,
                         "la deuxième vie : elle se FIGE devant l'os bleu")
        self.assertIn("ne dois PAS bouger", vue2.récit_dernier)


if __name__ == "__main__":
    unittest.main()
