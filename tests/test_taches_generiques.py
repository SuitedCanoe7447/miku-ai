# -*- coding: utf-8 -*-
"""Tests du MOTEUR DE TÂCHES GÉNÉRIQUES.

Une tâche = une suite de verbes qu'elle sait déjà faire (aller,
interaction, dire, attendre). Trois sources : la bibliothèque intégrée
(métiers, quêtes), le JSON envoyé de l'extérieur (POST /mission) et les
fichiers data/missions/*.json. Ici on vérifie que tout ça tient debout.
"""

import json
import os
import random
import tempfile
import time
import unittest

from miku.social.carte import CarteMentale

from tests.test_social_plus import VécuFaux
from tests.test_pilote_missions import SourceFaux


def monde_plat():
    c = CarteMentale()
    c.sol = [[x, 0.0] for x in range(-10, 11)]
    return c


def carte_riche():
    """Un monde avec de tout : 2 objets portables, 2 agents, un sol."""
    c = monde_plat()
    c.moi = {"x": 0.0, "y": 0.0}
    c.objets = [
        {"id": "frites_1", "type": "barquette de frites",
         "portable": True, "x": 4.0, "y": 0.0},
        {"id": "burger_1", "type": "burger",
         "portable": True, "x": -6.0, "y": 0.0},
        {"id": "comptoir", "type": "comptoir",
         "portable": False, "x": 0.0, "y": 2.0},
    ]
    c.agents = {"NOVA-02": {"x": -3.0, "y": 0.0},
                "JUNO-03": {"x": 8.0, "y": 0.0}}
    return c


def gestion(v=None, envoyes=None):
    v = v or VécuFaux()
    envoyes = envoyes if envoyes is not None else []
    g = Gestion(v, envoyes)
    return g, v, envoyes


def Gestion(v, envoyes):
    from miku.mission import GestionMissions
    return GestionMissions(nom="MIKU-01", vécu=v,
                           diffuser=lambda t, **c: envoyes.append((t, c)))


class TestFormatJSON(unittest.TestCase):
    """Le format compact que le monde (ou un pote) envoie en JSON."""

    def test_tache_complete_normalisee(self):
        from miku.mission import mission_depuis_dictionnaire
        m = mission_depuis_dictionnaire({
            "nom": "commande 42", "description": "servir la table 2",
            "étapes": [{"aller": "objet:caisse_1"},
                       {"interaction": "prendre", "cible": "objet:caisse_1"},
                       {"dire": "et voilà !", "à": "agent:NOVA-02"},
                       {"attendre": 5}]})
        self.assertEqual(m.nom, "commande 42")
        self.assertEqual([e["faire"] for e in m.étapes],
                         ["aller", "interaction", "dire", "attendre"])
        self.assertEqual(m.étapes[0]["cible"], "objet:caisse_1")
        self.assertEqual(m.étapes[1]["action"], "prendre")
        self.assertEqual(m.étapes[2]["texte"], "et voilà !")
        self.assertEqual(m.étapes[2]["cible"], "agent:NOVA-02")
        self.assertEqual(m.étapes[3]["durée"], 5.0)

    def test_refus_si_pas_d_etapes(self):
        from miku.mission import mission_depuis_dictionnaire
        for mauvais in [{}, {"étapes": []}, "bonjour", 42, None]:
            with self.assertRaises(ValueError):
                mission_depuis_dictionnaire(mauvais)

    def test_refus_si_verbe_inconnu(self):
        from miku.mission import mission_depuis_dictionnaire
        with self.assertRaises(ValueError):
            mission_depuis_dictionnaire({"étapes": [{"voler": "haut"}]})

    def test_refus_si_attendre_incomprehensible(self):
        from miku.mission import mission_depuis_dictionnaire
        with self.assertRaises(ValueError):
            mission_depuis_dictionnaire({"étapes": [{"attendre": "beaucoup"}]})

    def test_attendre_borne(self):
        from miku.mission import mission_depuis_dictionnaire
        m = mission_depuis_dictionnaire({"étapes": [{"attendre": 9999}]})
        self.assertEqual(m.étapes[0]["durée"], 120.0)

    def test_texte_tronque(self):
        from miku.mission import mission_depuis_dictionnaire
        m = mission_depuis_dictionnaire({"étapes": [{"dire": "a" * 500}]})
        self.assertEqual(len(m.étapes[0]["texte"]), 160)


class TestVerbes(unittest.TestCase):
    """Chaque verbe se joue pour de vrai dans le monde."""

    def test_verbe_dire_diffuse_et_dirige(self):
        g, v, envoyes = gestion()
        from miku.mission import Mission
        g.démarrer(Mission("annonce", "dire bonjour",
                           [{"faire": "dire", "texte": "coucou !",
                             "cible": "NOVA-02", "pourquoi": ""}]))
        carte = carte_riche()
        src = SourceFaux()
        g.tick(carte, src)
        self.assertIsNone(g.mission, "une seule étape -> tâche finie")
        self.assertIn(("chat", {"de": "MIKU-01", "texte": "coucou !",
                                "à": "NOVA-02"}), envoyes)
        self.assertTrue(any("coucou" in e["recit"] for e in v.episodes))

    def test_verbe_dire_sans_cible(self):
        g, v, envoyes = gestion()
        from miku.mission import Mission
        g.démarrer(Mission("cris", "parler à la salle",
                           [{"faire": "dire", "texte": "rien à signaler."}]))
        g.tick(carte_riche(), SourceFaux())
        types = [t for t, _ in envoyes]
        self.assertIn("chat", types)
        self.assertNotIn("à", envoyes[-1][1])

    def test_verbe_attendre_patience_puis_suite(self):
        g, v, envoyes = gestion()
        from miku.mission import Mission
        g.démarrer(Mission("pause", "souffler",
                           [{"faire": "attendre", "durée": 0.5,
                             "pourquoi": "une petite pause"},
                            {"faire": "dire", "texte": "on y retourne."}]))
        carte = carte_riche()
        src = SourceFaux()
        g.tick(carte, src)                     # elle note qu'elle patiente
        self.assertEqual(g.étape, 0)
        self.assertIn("patiente", v.episodes[-1]["recit"])
        time.sleep(0.6)
        g.tick(carte, src)                     # 0.5 s écoulées -> étape 2
        self.assertEqual(g.étape, 1)
        g.tick(carte, src)
        self.assertIsNone(g.mission)

    def test_verbe_inconnu_interne_ignorie(self):
        """Une étape interne bancale ne bloque pas sa journée."""
        g, v, envoyes = gestion()
        from miku.mission import Mission
        g.démarrer(Mission("bancal", "étape bizarre",
                           [{"faire": "flotter"},
                            {"faire": "dire", "texte": "c'est passé."}]))
        src = SourceFaux()
        carte = carte_riche()
        g.tick(carte, src)                     # « flotter » : ignoré, vivement
        self.assertEqual(g.étape, 1)
        g.tick(carte, src)                     # puis elle parle, et finit
        self.assertIsNone(g.mission)

    def test_verbe_aller_point_resolu(self):
        """BUG CORRIGÉ : « point:12.5 » doit se résoudre (rangement,
        exploration et patrouille en dépendent)."""
        from miku.mission import résout
        carte = carte_riche()
        p = résout(carte, "point:12.5")
        self.assertIsNotNone(p)
        self.assertEqual(p["x"], 12.5)
        self.assertIsNone(résout(carte, "point:pas_un_nombre"))
        self.assertIsNone(résout(carte, "objet:inconnu"))
        self.assertIsNone(résout(carte, ""))


class TestBibliotheque(unittest.TestCase):
    """Chaque métier/quête vérifie lui-même qu'il est possible ICI."""

    def test_fastfood_demande_objet_et_agent(self):
        from miku.mission import tache_fastfood
        c = carte_riche()
        self.assertIsNotNone(tache_fastfood(c))
        c.objets = []                          # plus rien à porter
        self.assertIsNone(tache_fastfood(c))
        c.objets = [{"id": "x", "type": "t", "portable": True, "x": 1.0}]
        c.agents = {}                          # plus personne à servir
        self.assertIsNone(tache_fastfood(c))

    def test_livreur_exige_un_client_loin(self):
        from miku.mission import tache_livreur
        c = carte_riche()
        self.assertIsNotNone(tache_livreur(c))   # JUNO-03 est à 8 m
        c.agents = {"NOVA-02": {"x": -3.0, "y": 0.0}}  # tout proche
        self.assertIsNone(tache_livreur(c))

    def test_collecte_demande_deux_objets_portables(self):
        from miku.mission import tache_collecte
        c = carte_riche()
        self.assertIsNotNone(tache_collecte(c))
        c.objets = [o for o in c.objets if o.get("portable")][:1]
        self.assertIsNone(tache_collecte(c))     # le comptoir ne compte pas

    def test_quetes_demandent_un_sol(self):
        from miku.mission import (tache_patrouille, tache_veille,
                                  tache_exploration)
        c = carte_riche()
        for t in (tache_patrouille, tache_veille, tache_exploration):
            self.assertIsNotNone(t(c))
        c2 = CarteMentale()                      # le vide : pas de salle
        c2.moi = {"x": 0.0, "y": 0.0}
        c2.objets = []
        c2.agents = {}
        for t in (tache_patrouille, tache_veille, tache_exploration):
            self.assertIsNone(t(c2))

    def test_rangement_aboutit_a_un_point_valide(self):
        """Le ménage se termine par un « poser » à un point: du sol."""
        from miku.mission import tache_rangement, résout
        c = carte_riche()
        m = tache_rangement(c)
        self.assertIsNotNone(m)
        dernier = m.étapes[-1]
        self.assertEqual(dernier["faire"], "interaction")
        self.assertEqual(dernier["action"], "poser")
        self.assertIsNotNone(résout(c, dernier["cible"]),
                             "le point du poser doit exister dans le monde")

    def test_rencontre_va_vers_un_agent(self):
        from miku.mission import tache_rencontre
        m = tache_rencontre(carte_riche())
        self.assertIsNotNone(m)
        self.assertEqual(m.étapes[0]["faire"], "aller")
        self.assertTrue(m.étapes[0]["cible"].startswith("agent:"))


class TestProposer(unittest.TestCase):
    """Le choix automatique : faisable ici, jamais deux fois pareil."""

    def test_propose_toujours_faisable(self):
        from miku.mission import GestionMissions
        g = GestionMissions(nom="MIKU-01")
        carte = carte_riche()
        for _ in range(30):
            m = g.proposer(carte)
            self.assertIsNotNone(m)
            # toute cible « objet: » doit exister (sinon elle abandonnerait)
            for e in m.étapes:
                if e.get("cible") and str(e["cible"]).startswith("objet:"):
                    self.assertTrue(any(o["id"] == e["cible"].split(":", 1)[1]
                                        for o in carte.objets))

    def test_jamais_deux_fois_la_meme_daffilee(self):
        from miku.mission import GestionMissions
        g = GestionMissions(nom="MIKU-01")
        carte = carte_riche()
        for _ in range(30):
            m = g.proposer(carte)
            self.assertIsNotNone(m)
            self.assertNotEqual(m.nom, g._dernier_nom,
                                "le hasard peut, la règle non")
            g._dernier_nom = m.nom

    def test_renvoie_none_si_rien_nest_faisable(self):
        from miku.mission import GestionMissions
        g = GestionMissions(nom="MIKU-01")
        vide = CarteMentale()
        vide.moi = {"x": 0.0, "y": 0.0}
        vide.objets, vide.agents, vide.sol = [], {}, []
        self.assertIsNone(g.proposer(vide))


class TestLectureConcurrente(unittest.TestCase):
    """BUG CORRIGÉ : le monde lit /mission DANS SON PROPRE FIL, parfois
    pile entre la dernière marche et la clôture — état() ne doit
    jamais lever IndexError."""

    def test_etat_borne_apres_derniere_etape(self):
        """Une tâche qui se termine par une MARCHE ou une ATTENTE reste
        une ligne de plus ou moins clôturée jusqu'au tick suivant (c'est
        comme ça qu'elle a planté en vrai, avec attendre en dernier)."""
        g, v, envoyes = gestion()
        from miku.mission import Mission
        g.démarrer(Mission("poste", "monter au poste et observer",
                           [{"faire": "aller", "cible": "point:8",
                             "pourquoi": "au bout"},
                            {"faire": "attendre", "durée": 0.5,
                             "pourquoi": "observer"}]))
        carte = carte_riche()
        src = SourceFaux()
        g.tick(carte, src)                     # elle monte la garde
        carte.moi = {"x": 8.0, "y": 0.0}
        g.tick(carte, src)                     # marche finie -> étape 1
        g.tick(carte, src)                     # elle note qu'elle attend
        time.sleep(0.6)
        g.tick(carte, src)                     # attente écoulée -> étape 2
        self.assertEqual(g.étape, 2)
        self.assertEqual(len(g.mission.étapes), 2)   # pas encore clôturée
        etat = g.état()                        # le monde lit MAINTENANT
        self.assertEqual(etat["mission"], "poste")
        self.assertEqual(etat["total"], 2)
        g.tick(carte, src)                     # au tick suivant : clôture
        self.assertIsNone(g.mission)


class TestFichiersPartages(unittest.TestCase):
    """data/missions/*.json : des tâches déposées sans toucher au code."""

    def test_chargement_du_dossier(self):
        import miku.mission as mm
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "mystere.json"), "w",
                      encoding="utf-8") as fh:
                json.dump({"nom": "quête mystère",
                           "étapes": [{"aller": "point:5"},
                                      {"dire": "trouvé !"}]}, fh,
                          ensure_ascii=False)
            with open(os.path.join(tmp, "cassé.json"), "w",
                      encoding="utf-8") as fh:
                fh.write("{ pas du json")
            with open(os.path.join(tmp, "invalide.json"), "w",
                      encoding="utf-8") as fh:
                json.dump({"étapes": [{"faire_nimporte_quoi": 1}]}, fh)
            original = mm.DOSSIER_TÂCHES
            mm.DOSSIER_TÂCHES = tmp
            try:
                t = mm._taches_du_dossier()
            finally:
                mm.DOSSIER_TÂCHES = original
            self.assertEqual(len(t), 1, "un fichier cassé ne casse pas les autres")
            self.assertEqual(t[0].nom, "quête mystère")
            self.assertEqual(t[0].étapes[0]["faire"], "aller")

    def test_dossier_absent_ne_plante_pas(self):
        import miku.mission as mm
        original = mm.DOSSIER_TÂCHES
        mm.DOSSIER_TÂCHES = "/nimporte/quoi/introuvable"
        try:
            self.assertEqual(mm._taches_du_dossier(), [])
        finally:
            mm.DOSSIER_TÂCHES = original

    def test_fichiers_partages_proposees(self):
        """Une tâche déposée par un pote peut lui être confiée."""
        import miku.mission as mm
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "pote.json"), "w",
                      encoding="utf-8") as fh:
                json.dump({"nom": "tache du pote",
                           "étapes": [{"dire": "salut tout le monde !"}]},
                          fh, ensure_ascii=False)
            g, v, envoyes = gestion()
            original = mm.DOSSIER_TÂCHES
            biblio = mm.BIBLIOTHÈQUE
            mm.DOSSIER_TÂCHES = tmp
            mm.BIBLIOTHÈQUE = ()          # seules les tâches du pote comptent
            try:
                m = g.proposer(carte_riche())
            finally:
                mm.DOSSIER_TÂCHES = original
                mm.BIBLIOTHÈQUE = biblio
            self.assertEqual(m.nom, "tache du pote")
            g.démarrer(m)
            g.tick(carte_riche(), SourceFaux())
            self.assertTrue(any(t == "chat" for t, _ in envoyes))


class TestFinEtReprise(unittest.TestCase):
    """Après une tâche : fierté, pause, jamais deux fois la même."""

    def test_fin_note_dernier_nom_et_fierté(self):
        g, v, envoyes = gestion()
        from miku.mission import Mission
        g.démarrer(Mission("micro", "dire au revoir",
                           [{"faire": "dire", "texte": "bye !"}]))
        g.tick(carte_riche(), SourceFaux())
        self.assertEqual(g._dernier_nom, "micro")
        self.assertIn("accomplie", v.episodes[-1]["recit"])

    def test_auto_enchaine_apres_repos(self):
        g, v, envoyes = gestion()
        g.auto = True
        g._fini_a = time.time()                # elle vient de finir : repos
        carte = carte_riche()
        src = SourceFaux()
        g.tick(carte, src)                     # rien : elle souffle
        self.assertIsNone(g.mission)
        g._fini_a = time.time() - 999          # le repos est passé
        g.tick(carte, src)
        self.assertTrue(g.encours())
        premier = g.mission.nom
        # on la fait finir de force en vidant ses étapes restantes
        g.mission.étapes = g.mission.étapes[:g.étape]
        g.tick(carte, src)
        self.assertIsNone(g.mission)
        self.assertEqual(g._dernier_nom, premier)


if __name__ == "__main__":
    unittest.main()
