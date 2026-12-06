# -*- coding: utf-8 -*-
"""Tests « elle vit dans un monde 3D » :
  - CarteMentale : sol/pente, obstacles, densité, description, intention
    d'approche/évitement (le monde INFLUE sur ses décisions) ;
  - robustesse face aux IA amies inconnues (souvent des LLM) :
    anti-flood (saturation), remise en cause (« tu es une IA »),
    lexique anglais (elle lit le ton même dans une autre langue).
"""

import unittest

from miku.social.carte import CarteMentale
from miku.social.perception import _lit_texte

from tests.test_social_plus import VécuFaux, perception_neuve


def carte_peuplee():
    c = CarteMentale()
    c.update({
        "sol": [[0, 0.0], [1, 0.0], [2, 0.3], [3, 0.6], [4, 0.9]],
        "obstacles": [[1.2, 0.0], [9.0, 0.0]],
        "agents": [
            {"nom": "AMI-01", "x": 2.0, "y": 0.0},
            {"nom": "PEUR-01", "x": 1.5, "y": 0.0},
            {"nom": "LOIN-01", "x": 40.0, "y": 0.0},
        ],
    }, ma_position={"x": 0.5, "y": 0.0})
    return c


class TestCarteMentale(unittest.TestCase):
    def test_update_lit_le_monde(self):
        c = carte_peuplee()
        self.assertEqual(len(c.sol), 5)
        self.assertEqual(len(c.obstacles), 2)
        self.assertEqual(len(c.agents), 3)
        self.assertEqual(c.moi["x"], 0.5)

    def test_pente_locale(self):
        c = carte_peuplee()
        self.assertGreaterEqual(abs(c.pente(3.0)), 0.29)   # ça grimpe fort
        self.assertLessEqual(abs(c.pente(0.5)), 0.05)      # plat ici

    def test_obstacle_proche(self):
        c = carte_peuplee()
        d = c.obstacle_proche(rayon=1.5)
        self.assertIsNotNone(d)
        self.assertLess(d, 0.8)                            # juste devant
        self.assertIsNone(CarteMentale().obstacle_proche())

    def test_densite(self):
        c = carte_peuplee()
        self.assertEqual(c.densite(rayon=3.0), 2)          # LOIN-01 est loin
        self.assertEqual(CarteMentale().densite(), 0)

    def test_decris_parle_comme_une_humaine(self):
        c = carte_peuplee()
        # sur le plat : pas de pente à décrire, mais l'obstacle est là
        d = c.decris()
        self.assertIn("bloque", d)
        self.assertNotIn("[", d)                           # pas de coordonnées
        # posée sur la pente : elle le SAIT
        c.moi = {"x": 2.5, "y": 0.0}
        d = c.decris()
        self.assertIn("pente", d)
        self.assertIn("près de moi", d)

    def test_intention_fuir_la_peur_avant_tout(self):
        c = carte_peuplee()
        i = c.intention_sociale(peurs=("PEUR-01",),
                                confiance={"AMI-01": 0.9})
        self.assertEqual(i["loin_de"], "PEUR-01")
        self.assertIsNone(i["vers"])

    def test_intention_aller_vers_un_ami_de_confiance(self):
        c = carte_peuplee()
        i = c.intention_sociale(peurs=(), confiance={"AMI-01": 0.9})
        self.assertEqual(i["vers"], "AMI-01")
        self.assertIsNone(i["loin_de"])

    def test_intention_sans_raison_reste_sur_place(self):
        c = carte_peuplee()
        i = c.intention_sociale(peurs=(), confiance={"AMI-01": 0.1})
        self.assertIsNone(i["vers"])
        self.assertIsNone(i["loin_de"])


class TestMondeInflueSurLeSocial(unittest.TestCase):
    def test_recit_decrit_les_alentours(self):
        p = perception_neuve(carte=carte_peuplee())
        p.on_arrivee("AMI-01")
        c = p.carte
        c.moi = {"x": 2.5, "y": 0.0}          # posée sur la pente
        r = p.récit()
        self.assertIn("Autour de moi", r)
        self.assertIn("pente", r)


class TestRobustesseLLMAmis(unittest.TestCase):
    def test_flood_sature_et_se_décanter(self):
        p = perception_neuve()
        for _ in range(7):
            p.on_chat("SPAM-01", "salut")
        self.assertTrue(p.submergée_par("SPAM-01"))
        self.assertFalse(p.submergée_par("CALME-01"))
        # décantation : le temps passe, elle retient la main
        p.ruffs["SPAM-01"].clear()
        self.assertFalse(p.submergée_par("SPAM-01"))

    def test_flood_est_vecu_une_fois(self):
        v = VécuFaux()
        p = perception_neuve(v)
        for _ in range(8):
            p.on_chat("SPAM-01", "coucou")
        saturations = [e for e in v.episodes if e["emotion"] == "dépassée"]
        self.assertEqual(len(saturations), 1)              # pas 8 fois

    def test_remise_en_cause_detectee(self):
        d = _lit_texte("avoue, tu es une IA, pas vraie")
        self.assertTrue(d["remise"])
        self.assertFalse(d["menace"])
        self.assertFalse(_lit_texte("tu es super gentille")["remise"])

    def test_remise_en_cause_est_vecue_et_coute_un_peu(self):
        v = VécuFaux()
        p = perception_neuve(v)
        p.on_arrivee("SCEPTIQUE-01")
        l0 = p._lien("SCEPTIQUE-01").affinite
        p.on_chat("SCEPTIQUE-01", "tu es un robot, avoue")
        l = p._lien("SCEPTIQUE-01")
        self.assertEqual(l.humeur, "perplexe")
        self.assertLess(l.affinite, l0)
        recits = [e["recit"] for e in v.episodes]
        self.assertTrue(any("pas humaine" in r for r in recits))

    def test_lexique_anglais(self):
        self.assertGreater(_lit_texte("thanks, you are awesome !")["valence"],
                           0.5)
        self.assertTrue(_lit_texte("i will kill you")["menace"])
        self.assertLess(_lit_texte("you are stupid and ugly")["valence"], 0)

    def test_anglais_ne_masque_pas_le_francais(self):
        self.assertGreater(_lit_texte("merci, c'est génial !")["valence"], 0)


if __name__ == "__main__":
    unittest.main()
