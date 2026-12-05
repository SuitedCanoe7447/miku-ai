# -*- coding: utf-8 -*-
"""Tests des GRANDES améliorations sociales :
  - ambiance de la pièce (fenêtre glissante des échanges) ;
  - confiance, brouille, pardon, événements de relation (dans le Véçu) ;
  - racontars (le truc marquant entendu récemment) ;
  - messages dirigés « à » (routage neutre du post) ;
  - AmiAgent : un vrai agent ami qui se connecte et répond.
"""

import json
import os
import socket
import tempfile
import time
import unittest

from miku.social.miku_link import MikuLinkPost
from miku.social.perception import PerceptionSociale


class VécuFaux:
    """Un vécu enregistreur : capture ce que Miku VIT socialement."""

    def __init__(self):
        self.episodes = []

    def on_episode(self, info):
        self.episodes.append(info)


def perception_neuve(vécu=None, carte=None):
    d = tempfile.mkdtemp()
    return PerceptionSociale(vécu=vécu, carte=carte,
                             path=os.path.join(d, "social.json"))


class TestAmbiance(unittest.TestCase):
    def test_silencieuse_sans_echanges(self):
        p = perception_neuve()
        amb = p.ambiance()
        self.assertEqual(amb["nom"], "silencieuse")
        self.assertEqual(amb["messages"], 0)

    def test_chaleureuse_apres_compliments(self):
        p = perception_neuve()
        p.on_chat("A", "salut super génial merci !")
        p.on_chat("B", "bravo, trop bien !")
        amb = p.ambiance()
        self.assertEqual(amb["nom"], "chaleureuse")
        self.assertGreater(amb["valence"], 0.3)

    def test_tendue_apres_mechancete(self):
        p = perception_neuve()
        p.on_chat("A", "tu es nulle et stupide")
        self.assertEqual(p.ambiance()["nom"], "tendue")


class TestConfianceEtBrouille(unittest.TestCase):
    def test_confiance_monte_avec_les_liens(self):
        p = perception_neuve()
        l = p._lien("A")
        l.rencontres, l.temps_present, l.messages = 8, 1800, 40
        l.affinite = 0.5
        self.assertGreaterEqual(l.confiance, 0.75)
        l.brouille = True
        self.assertLessEqual(l.confiance, 0.25)

    def test_menace_provoque_une_brouille(self):
        v = VécuFaux()
        p = perception_neuve(v)
        p.on_chat("A", "je vais te tuer")
        p.on_chat("A", "meurs, personne ne te croira")
        l = p._lien("A")
        self.assertTrue(l.brouille)
        self.assertLess(l.affinite, -0.5)
        emotions = [e["emotion"] for e in v.episodes]
        self.assertIn("effrayée", emotions + ["blessée"])
        self.assertIn("blessée", emotions)

    def test_pardon_apres_brouille(self):
        v = VécuFaux()
        p = perception_neuve(v)
        p.on_chat("A", "je vais te tuer")
        p.on_chat("A", "meurs")
        for _ in range(3):
            p.on_chat("A", "je suis désolé, tu es super géniale merci !")
        l = p._lien("A")
        self.assertFalse(l.brouille)
        emotions = [e["emotion"] for e in v.episodes]
        self.assertIn("soulagée", emotions)

    def test_le_bavardage_neutre_ne_pardonne_pas(self):
        p = perception_neuve()
        p.on_chat("A", "je vais te tuer")
        p.on_chat("A", "meurs")
        l = p._lien("A")
        l.affinite = -0.1            # le temps a passé, l'orage est retombé
        p.on_chat("A", "il fait beau aujourd'hui")   # neutre : pas un pardon
        self.assertTrue(l.brouille)
        p.on_chat("A", "je suis vraiment désolé, tu es super géniale")
        self.assertFalse(l.brouille)

    def test_un_simple_hihi_n_est_pas_un_grand_moment(self):
        v = VécuFaux()
        p = perception_neuve(v)
        p.on_arrivee("A")
        p.on_chat("A", "hihi")
        self.assertFalse(any("chaud au cœur" in e["recit"]
                             for e in v.episodes))

    def test_amitie_devient_un_moment_vecu(self):
        v = VécuFaux()
        p = perception_neuve(v)
        l = p._lien("A")
        l.rencontres, l.temps_present, l.messages = 3, 600, 20
        # ce chat fait passer la familiarité le seuil 0.4 -> « un copain »
        p.on_chat("A", "super génial merci !")
        self.assertEqual(l.relation, "un copain")
        emotions = [e["emotion"] for e in v.episodes]
        self.assertIn("contente", emotions)
        self.assertTrue(any("copain" in e["recit"] for e in v.episodes))

    def test_brouille_persiste(self):
        p = perception_neuve()
        p.on_chat("A", "je vais te tuer")
        p.on_chat("A", "meurs")
        p2 = PerceptionSociale(path=p.path)
        self.assertTrue(p2._lien("A").brouille)


class TestRacontar(unittest.TestCase):
    def test_retourne_le_moment_marquant(self):
        p = perception_neuve()
        p.on_chat("A", "le temps passe")
        p.on_chat("B", "tu es la plus impressionnante et formidable ici !")
        r = p.racontar()
        self.assertIsNotNone(r)
        self.assertEqual(r["de"], "B")
        self.assertGreater(r["valence"], 0.5)
        self.assertIn("B", r["phrase"])

    def test_rien_a_raconter_si_silence(self):
        p = perception_neuve()
        self.assertIsNone(p.racontar())


class TestSituationEtRecit(unittest.TestCase):
    def test_situation_expose_les_nouveautes(self):
        p = perception_neuve()
        p.on_arrivee("A")
        p.on_chat("A", "coucou, super de te voir !")
        s = p.situation()
        self.assertIn("ambiance", s)
        self.assertIn("racontar", s)
        self.assertIn("confiance", s["présents"]["A"])
        self.assertIn("brouille", s["présents"]["A"])

    def test_recit_parle_de_lambiance_et_des_distances(self):
        p = perception_neuve()
        p.on_arrivee("A")
        p.on_arrivee("B")
        p.on_chat("A", "je vais te tuer")
        p.on_chat("A", "meurs")
        p.on_chat("B", "super génial !")
        r = p.récit()
        self.assertIn("ambiance", r)
        self.assertIn("distances", r)


# ---------------------------------------------------------------------------
class ClientFaux:
    """Un client TCP brut du post (pour tester le routage dirigé)."""

    def __init__(self, port, nom):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=5)
        self.s.settimeout(0.2)
        self.buf = b""
        self.envoyer(type="hello", agent=nom, perception="vue")

    def envoyer(self, **champs):
        self.s.sendall((json.dumps(champs, ensure_ascii=False) + "\n")
                       .encode("utf-8"))

    def lignes(self, type_voulu, timeout=2.0):
        fin = time.time() + timeout
        recues = []
        while time.time() < fin and not recues:
            try:
                self.buf += self.s.recv(65536)
            except socket.timeout:
                pass
            while b"\n" in self.buf:
                ligne, self.buf = self.buf.split(b"\n", 1)
                try:
                    m = json.loads(ligne.decode("utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    continue
                if m.get("type") == type_voulu:
                    recues.append(m)
        return recues

    def ferme(self):
        try:
            self.s.close()
        except OSError:
            pass


class TestPostDirige(unittest.TestCase):
    def setUp(self):
        self.post = MikuLinkPost(port=0)
        self.post.start()
        self.port = self.post._sock.getsockname()[1]

    def tearDown(self):
        self.post.stop()

    def test_message_dirige_n_atteint_que_le_destinataire(self):
        a = ClientFaux(self.port, "A")
        b = ClientFaux(self.port, "B")
        c = ClientFaux(self.port, "C")
        a.lignes("arrivee", 1.0)            # il voit B et C arriver
        a.envoyer(type="chat", de="A", texte="psst, entre nous",
                  à="B")
        recus_par_b = b.lignes("chat", 2.0)
        self.assertTrue(recus_par_b)
        self.assertEqual(recus_par_b[0]["texte"], "psst, entre nous")
        self.assertEqual(c.lignes("chat", 0.8), [])   # C n'entend RIEN
        a.ferme(); b.ferme(); c.ferme()

    def test_message_dirige_vers_inconnu_reste_broadcast(self):
        a = ClientFaux(self.port, "A")
        b = ClientFaux(self.port, "B")
        a.lignes("arrivee", 1.0)
        a.envoyer(type="chat", de="A", texte="salut la pièce", à="PERSONNE")
        self.assertTrue(b.lignes("chat", 2.0))
        a.ferme(); b.ferme()


class TestAmiAgent(unittest.TestCase):
    def setUp(self):
        self.post = MikuLinkPost(port=0)
        self.post.start()
        self.port = self.post._sock.getsockname()[1]

    def tearDown(self):
        self.post.stop()

    def test_un_ami_vrai_se_connecte_parle_et_repond(self):
        from miku.social.ami import AmiAgent
        humain = ClientFaux(self.port, "HUMAIN-01")
        ami = AmiAgent("TOTO-01", port=self.port, bavard=10**6,
                       verbose=False)
        try:
            # il est enregistré au post (avec un délai de traitement)...
            for _ in range(20):
                if "TOTO-01" in [i.get("agent") for i in
                                 self.post.clients.values()]:
                    break
                time.sleep(0.1)
            self.assertIn("TOTO-01",
                          [i.get("agent") for i in
                           self.post.clients.values()])
            # ...il parle (broadcast)...
            self.assertTrue(humain.lignes("chat", 3.0))
            # ...et il répond quand on lui adresse la parole.
            humain.envoyer(type="chat", de="HUMAIN-01",
                           texte="bonjour TOTO-01 !", à="TOTO-01")
            reponses = humain.lignes("chat", 8.0)
            self.assertTrue(reponses)
            self.assertTrue(all(r.get("de") == "TOTO-01"
                                for r in reponses))
        finally:
            ami.stop()
            humain.ferme()


if __name__ == "__main__":
    unittest.main()
