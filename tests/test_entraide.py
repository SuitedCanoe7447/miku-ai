# -*- coding: utf-8 -*-
"""Tests de l'ENTRAIDE — travailler en équipe, même dans le pire.

Le scénario : une maison, un tueur, un ami qui crie « AU SECOURS ».
Elle entend, elle Y VA (sa mission attend), elle AIDE, elle GUIDE vers
la sortie, et après l'épreuve le lien est plus solide. Et quand c'est
ELLE qui a peur, elle crie elle-même à l'aide (une fois, pas dix).
"""

import time
import unittest

from miku.coop import Entraide, en_détresse
from miku.mission import Mission
from miku.social.carte import CarteMentale

from tests.test_social_plus import VécuFaux, perception_neuve
from tests.test_pilote_missions import SourceFaux


def maison_du_tueur():
    """Le pire des pires : un sol, une victime au bout, le tueur au milieu."""
    c = CarteMentale()
    c.sol = [[x, 0.0] for x in range(-10, 11)]
    c.moi = {"x": 0.0, "y": 0.0}
    c.agents = {"NOVA-02": {"x": -6.0, "y": 0.0},     # la victime
                "TUEUR-07": {"x": 3.0, "y": 0.0}}     # l'homme de la maison
    return c


def equipe(v=None, perception=None):
    v = v or VécuFaux()
    envoyes = []
    e = Entraide(nom="MIKU-01", vécu=v,
                 diffuser=lambda t, **c: envoyes.append((t, c)),
                 perception=perception)
    return e, v, envoyes


class TestAppels(unittest.TestCase):
    """Un VRAI cri de détresse, pas un bavardage qui ressemble."""

    def test_lexique_detresse(self):
        for cri in ("AU SECOURS il est là !", "à l'aide !!",
                    "il veut me tuer", "cache-toi !", "help me",
                    "il arrive, cours"):
            self.assertTrue(en_détresse(cri), cri)

    def test_faux_appels(self):
        for phrase in ("tu peux m'aider à porter ça ?",
                       "j'adore ce cours de maths",
                       "on se retrouve à la sortie ?"):
            self.assertFalse(en_détresse(phrase), phrase)

    def test_son_propre_cri_ne_declenche_rien(self):
        e, v, envoyes = equipe()
        self.assertFalse(e.écouter("MIKU-01", "au secours"))
        self.assertFalse(e.en_secours())

    def test_sans_position_connue_elle_s_inquiete_seulement(self):
        e, v, envoyes = equipe()
        e.carte = CarteMentale()               # le monde est vide pour elle
        e.carte.agents = {}
        self.assertFalse(e.écouter("JUNO-03", "au secours !!"))
        self.assertFalse(e.en_secours())
        self.assertTrue(any("glace le sang" in ep["recit"]
                            for ep in v.episodes))


class TestSauvetage(unittest.TestCase):
    """Le scénario complet : entendre, y aller, aider, guider, après."""

    def test_sauvetage_complet(self):
        v = VécuFaux()
        p = perception_neuve(v)
        e, v, envoyes = equipe(v, p)
        carte = maison_du_tueur()
        src = SourceFaux(x=0.0)

        # 1. L'APPEL
        self.assertTrue(e.écouter("NOVA-02", "AU SECOURS il est là !"))
        self.assertEqual(e.état()["victime"], "NOVA-02")
        self.assertTrue(any("j'entends" in c.get("texte", "")
                            for _, c in envoyes if c.get("à") == "NOVA-02"))

        # 2. LE DEPART : elle y va, la mission attendra
        e.tick(carte, src)
        self.assertEqual(src.allers[-1][1], "NOVA-02")
        self.assertTrue(src.allers[-1][3], "force=True (elle court)")

        # 3. LE SECOURS : à portée de bras -> aider + parole d'équipe
        src.x = -6.0
        carte.moi = {"x": -6.0, "y": 0.0}
        e.tick(carte, src)
        types = [t for t, _ in envoyes]
        self.assertIn("interaction", types)
        self.assertTrue(any(c.get("action") == "aider"
                            for t, c in envoyes if t == "interaction"))
        self.assertTrue(any("je suis là" in c.get("texte", "")
                            for _, c in envoyes if c.get("à") == "NOVA-02"))
        self.assertEqual(e.état()["secours"], "sortir")

        # 4. LA SORTIE : pas de menace identifiée -> le bout le plus loin
        #    de la victime (elle est à -6, donc la sortie est à +10)
        e.tick(carte, src)
        self.assertEqual(src.allers[-1][0], 10.0)
        self.assertTrue(any("suis-moi" in c.get("texte", "")
                            for _, c in envoyes if c.get("à") == "NOVA-02"))

        # elle guide, elle arrive : l'épreuve resserre le lien
        avant = p._lien("NOVA-02").affinite
        src.x = 10.0
        carte.moi = {"x": 10.0, "y": 0.0}
        e.tick(carte, src)
        self.assertFalse(e.en_secours())
        self.assertTrue(any("dehors" in ep["recit"] for ep in v.episodes))
        self.assertAlmostEqual(p._lien("NOVA-02").affinite,
                               min(1.0, avant + 0.15), places=3)
        self.assertTrue(any("tenu bon" in ep["recit"] for ep in v.episodes))

    def test_sortie_le_plus_loin_de_la_menace(self):
        """Sans menace identifiée : le bout loin de la victime. Avec une
        frayeur fraîche : le bout OPPOSÉ au tueur."""
        # (a) pas de peurs -> +10 (la victime est à -6)
        e, v, envoyes = equipe()
        carte = maison_du_tueur()
        src = SourceFaux(x=0.0)
        e.écouter("NOVA-02", "il est là, au secours !")
        e.tick(carte, src)                     # elle part
        src.x = -6.0
        carte.moi = {"x": -6.0, "y": 0.0}
        e.tick(carte, src)                     # aider -> phase sortir
        e.tick(carte, src)                     # elle choisit la sortie
        self.assertEqual(src.allers[-1][0], 10.0)

        # (b) elle a PEUR de TUEUR-07 (à droite) -> sortie par la GAUCHE
        e2, _, _ = equipe()
        carte2 = maison_du_tueur()
        src2 = SourceFaux(x=0.0)
        e2.écouter("NOVA-02", "au secours !!")
        e2.tick(carte2, src2, peurs=("TUEUR-07",))  # sa frayeur du moment
        src2.x = -6.0
        carte2.moi = {"x": -6.0, "y": 0.0}
        # aider -> sortir : c'est CE tick qui choisit la sortie, donc la
        # frayeur doit etre la aussi (en vrai, peurs_du_moment la donne
        # a chaque battement du monde)
        e2.tick(carte2, src2, peurs=("TUEUR-07",))
        e2.tick(carte2, src2)
        self.assertEqual(src2.allers[-1][0], -10.0)

    def test_le_secours_passe_avant_une_mission(self):
        """Une mission en cours ATTEND : on ne sert pas des frites quand
        un ami se fait agripper."""
        from miku.mission import GestionMissions
        e, v, envoyes = equipe()
        carte = maison_du_tueur()
        src = SourceFaux(x=0.0)
        g = GestionMissions(nom="MIKU-01", vécu=VécuFaux())
        g.démarrer(Mission("service", "servir",
                           [{"faire": "aller", "cible": "objet:frites_1",
                             "pourquoi": ""}]))
        e.écouter("NOVA-02", "au secours !!")
        self.assertTrue(e.tick(carte, src))    # l'entraide pilote
        self.assertTrue(g.encours())
        self.assertEqual(g.étape, 0)           # la mission n'a pas bougé

    def test_victime_introuvable_abandon_assume(self):
        e, v, envoyes = equipe()
        carte = maison_du_tueur()
        src = SourceFaux()
        e.écouter("NOVA-02", "au secours !!")
        carte.agents = {"TUEUR-07": carte.agents["TUEUR-07"]}
        self.assertFalse(e.tick(carte, src))
        self.assertFalse(e.en_secours())
        self.assertTrue(any("trouve plus" in ep["recit"]
                            for ep in v.episodes))

    def test_deuxieme_victime_pas_oubliee(self):
        e, v, envoyes = equipe()
        carte = maison_du_tueur()
        carte.agents["JUNO-03"] = {"x": -7.0, "y": 0.0}
        e.écouter("NOVA-02", "au secours !!")
        self.assertTrue(e.écouter("JUNO-03", "il arrive, aidez-nous !"))
        self.assertEqual(e.secours["victime"], "NOVA-02")  # le 1er d'abord
        src = SourceFaux(x=0.0)
        e.tick(carte, src)
        src.x = -6.0
        carte.moi = {"x": -6.0, "y": 0.0}
        e.tick(carte, src)                     # aider -> elle parle à tous
        self.assertTrue(any("JUNO-03" in c.get("texte", "")
                            for _, c in envoyes))

    def test_depassement_assume(self):
        e, v, envoyes = equipe()
        carte = maison_du_tueur()
        e.écouter("NOVA-02", "au secours !!")
        e.secours["depuis"] = time.time() - 999
        self.assertFalse(e.tick(carte, SourceFaux()))
        self.assertTrue(any("à temps" in ep["recit"] for ep in v.episodes))


class TestAppelerAide(unittest.TestCase):
    """Quand c'est ELLE qui a peur : elle crie (une fois, pas dix)."""

    def test_un_seul_cri_malgre_la_panique(self):
        v = VécuFaux()
        p = perception_neuve(v)
        p.on_world({"NOVA-02": {"x": -3.0, "y": 0.0}})
        e, v, envoyes = equipe(v, p)
        carte = maison_du_tueur()
        carte.agents = {"NOVA-02": {"x": -3.0, "y": 0.0}}
        self.assertTrue(e.appeler_aide(carte, "TUEUR-07"))
        n = len(envoyes)
        for _ in range(5):
            self.assertFalse(e.appeler_aide(carte, "TUEUR-07"))
        self.assertEqual(len(envoyes), n)
        # le cri est DIRIGÉ vers l'ami le plus digne de confiance
        cri = envoyes[0][1]
        self.assertEqual(cri["à"], "NOVA-02")
        self.assertIn("TUEUR-07", cri["texte"])
        # après le cooldown, elle peut recrier
        e._aide_demandee_a = time.time() - 999
        self.assertTrue(e.appeler_aide(carte, "TUEUR-07"))

    def test_sans_ami_sur_le_post_elle_crie_dans_le_vide(self):
        e, v, envoyes = equipe()
        carte = maison_du_tueur()
        carte.agents = {"TUEUR-07": {"x": 3.0, "y": 0.0}}
        self.assertTrue(e.appeler_aide(carte, "TUEUR-07"))
        cri = envoyes[0][1]
        self.assertNotIn("à", cri)
        self.assertTrue(any("quelqu'un" in ep["recit"]
                            for ep in v.episodes))


if __name__ == "__main__":
    unittest.main()
