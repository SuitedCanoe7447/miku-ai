# -*- coding: utf-8 -*-
"""Chasse aux bugs — chaque test ici est un bug RÉELlement trouvé et
corrigé (reproduit d'abord, corrigé ensuite). Ils restent pour que rien
ne revienne.

  1. post figé : un socket qui meurt pendant un broadcast (deadlock)
  2. elle se comptait elle-même dans le monde (densité, décris, cibles)
  3. les modes vécus (« je vais vers X », « me voilà arrivée ») écrasés
  4. world : écriture disque 2x/s pour rien + arrivées manquées
  5. routage dirigé : course sur l'annuaire des clients
"""

import json
import socket
import threading
import time
import unittest

from miku.social.carte import CarteMentale
from miku.social.miku_link import MikuLinkPost

from tests.test_social_plus import VécuFaux, perception_neuve


class ConnMorte:
    """Un client dont le socket est mort mais encore dans l'annuaire —
    l'état exact entre deux tours de boucle du post (send ET close
    lèvent OSError, comme un vrai socket réinitialisé)."""

    def sendall(self, data):
        raise OSError("connexion réinitialisée par le correspondant")

    def close(self):
        raise OSError("déjà morte")


class TestNegationLexique(unittest.TestCase):
    """BUG CORRIGE (vu en demo) : un ami POLI qui repond « pas bete »
    etait lu comme un insulteur (« bete » sans le « pas ») -> memoire de
    relation a l'aigre toute seule, « relation tendue » apres 45 s de
    coucou. La negation retourne le mot."""

    def test_pas_bete_est_un_compliment(self):
        from miku.social.perception import _lit_texte
        d = _lit_texte("pas bête !")
        self.assertGreater(d["valence"], 0.0, "'pas bête' = gentil")
        self.assertNotEqual(d["miku_ressenti"], "blessée")

    def test_pas_contente_reste_negatif(self):
        from miku.social.perception import _lit_texte
        d = _lit_texte("je suis pas contente")
        self.assertLess(d["valence"], 0.0)

    def test_insulte_seule_toujours_negatif(self):
        from miku.social.perception import _lit_texte
        d = _lit_texte("tu es nulle et stupide")
        self.assertLessEqual(d["valence"], -0.6)
        self.assertEqual(d["miku_ressenti"], "blessée")

    def test_conversation_polie_ne_tourne_pas_a_la_brouille(self):
        """La reproduction exacte du bug : 10 messages de bots polis."""
        import tempfile
        from miku.social.perception import PerceptionSociale

        class V:
            def __init__(self):
                self.episodes = []

            def on_episode(self, e):
                self.episodes.append(e)

        v = V()
        p = PerceptionSociale(vécu=v, path=tempfile.mkdtemp(), carte=None)
        for t in ["hey, content de te voir !", "coucou !", "raconte !",
                  "pas bête", "je suis d'accord", "pas bête",
                  "t'as sûrement raison", "pas bête", "ah ouais ?",
                  "pas bête"]:
            p.on_chat("NOVA-02", t)
        l = p._lien("NOVA-02")
        self.assertGreaterEqual(l.affinite, 0.0,
                                "une conversation polie ne doit pas aigrir")
        self.assertNotIn("tendue", l.relation)
        self.assertFalse(l.brouille)


class TestPostSansDeadlock(unittest.TestCase):
    """Bug 1 : broadcast -> send() en OSError -> _drop() reprend le verrou
    que broadcast tient déjà : LE POST ENTIER SE FIGEAIT."""

    def test_broadcast_avec_client_mort_ne_bloque_pas(self):
        post = MikuLinkPost(port=7397)
        post.clients[ConnMorte()] = {"agent": "FANTOME"}
        fait = []
        t = threading.Thread(
            target=lambda: (post.broadcast("chat", de="X", texte="salut"),
                            fait.append(True)), daemon=True)
        t.start()
        t.join(timeout=3.0)
        self.assertTrue(fait, "DEADLOCK : le broadcast ne rend jamais la main")
        self.assertNotIn("FANTOME",
                         [i.get("agent") for i in post.clients.values()],
                         "le client mort devait être retiré")

    def test_le_post_repond_apres_un_incident(self):
        post = MikuLinkPost(port=7396)
        post.clients[ConnMorte()] = {"agent": "FANTOME"}
        post.broadcast("chat", de="X", texte="salut")   # l'incident
        # le verrou doit être LIBRE : un hello doit passer tout de suite
        avec_verrou = []

        def prends():
            if post.lock.acquire(timeout=2.0):
                avec_verrou.append(True)
                post.lock.release()

        t = threading.Thread(target=prends, daemon=True)
        t.start()
        t.join(3.0)
        self.assertTrue(avec_verrou, "le verrou reste pris : post figé")


class TestElleNeSeComptePas(unittest.TestCase):
    """Bug 2 : Unity envoie TOUS les corps (le sien inclus, c'est normal) —
    elle se voyait elle-même comme « quelqu'un près de moi » en étant
    seule, et la densité ne descendait jamais à 0."""

    def _carte(self, moi_nom=None):
        c = CarteMentale()
        c.moi_nom = moi_nom
        c.sol = [[x, 0.0] for x in range(-6, 7)]
        c.update({"agents": [{"nom": "MIKU-01", "x": 0.0, "y": 0.0},
                             {"nom": "NOVA-02", "x": 9.0, "y": 0.0}]},
                 ma_position={"x": 0.0, "y": 0.0})
        return c

    def test_sans_son_nom_elle_se_compte(self):
        c = self._carte()          # (l'ancien comportement, pour mémoire)
        self.assertGreaterEqual(c.densite(), 1)

    def test_avec_son_nom_elle_est_seule(self):
        c = self._carte(moi_nom="MIKU-01")
        self.assertEqual(c.densite(rayon=3.0), 0)
        self.assertNotIn("MIKU-01", c.agents)
        self.assertIn("je suis seule", c.decris())

    def test_perception_ignore_son_propre_corps(self):
        p = perception_neuve(vécu=VécuFaux())
        p._nom_moi = "MIKU-01"
        p.on_world({"MIKU-01": {"x": 0.0, "y": 0.0}})
        self.assertNotIn("MIKU-01", p.liens, "elle ne doit pas se 'connaître'")


class TestModesVecus(unittest.TestCase):
    """Bug 3 : get() écrasait « je vais vers X » par « marche (appris) »
    et « me voilà arrivée près de X » par « repos (...) » à chaque tour de
    polling — Unity ne voyait jamais POURQUOI elle s'arrêtait."""

    @classmethod
    def setUpClass(cls):
        import tests.test_pilote_missions as t
        from miku.avatar.serve2 import PoseSource
        cls.t = t
        cls.p = PoseSource("flat")
        cls.p.mode = "test"
        cls.p.vécu = VécuFaux()
        cls.p.vécu.humeur = lambda: {"emotion": "calme", "phrase": ""}

    def _get(self):
        self.p._dernier = time.time() - 0.05
        return self.p.get()

    def test_le_pourquoi_de_la_marche_survit_au_polling(self):
        p = self.p
        p.body.reset()
        p.terrain.sens, p.terrain.ancre = 1, 0.0
        p.cible = {"x": 6.0, "y": 0.0, "nom": "NOVA-02", "pourquoi": ""}
        self.t.avance(p, 0.5)
        self._get()
        self.assertIn("je vais vers NOVA-02", p.mode,
                      f"mode écrasé : {p.mode}")

    def test_l_arrivee_survit_au_polling(self):
        p = self.p
        p.body.reset()
        p.terrain.sens, p.terrain.ancre = 1, 0.0
        p.cible = {"x": p.monde_x + 0.3, "y": 0.0, "nom": "NOVA-02",
                   "pourquoi": ""}
        self.t.avance(p, 0.5)
        self._get()
        self.assertIn("arrivée près de NOVA-02", p.mode,
                      f"mode écrasé : {p.mode}")

    def test_le_mode_defaut_revient_apres(self):
        p = self.p
        p.cible = None
        p._mode_jusqua = time.time() - 1.0     # expiré
        p._repos_restant = p._regard_restant = 0.0
        self._get()
        self.assertIn("marche (appris", p.mode)


class TestWorldSansSpam(unittest.TestCase):
    """Bug 4 : on_world réécrivait social.json DEUX FOIS PAR SECONDE pour
    n'y rien sauvegarder (les positions ne sont pas persistées). Et un
    corps visible dans le monde doit compter comme présent (arrivées
    manquées : ami connecté avant son réveil)."""

    def test_world_n_ecrit_pas_le_disque(self):
        import os
        import tempfile
        p = perception_neuve(vécu=VécuFaux())
        p._sauve()                       # état initial
        avant = os.path.getmtime(p.path)
        time.sleep(0.02)
        p.on_world({"NOVA-02": {"x": 1.0, "y": 0.0}})
        self.assertEqual(os.path.getmtime(p.path), avant,
                         "on_world ne doit PAS réécrire le fichier")

    def test_corps_visible_dans_le_monde_est_present(self):
        p = perception_neuve(vécu=VécuFaux())
        p.on_world({"NOVA-02": {"x": 1.0, "y": 0.0}})
        l = p.liens["NOVA-02"]
        self.assertTrue(l.present)
        self.assertEqual(p.situation()["nb_présents"], 1)


class TestRoutageDirige(unittest.TestCase):
    """Bug 5 : le routage dirigé itérait self.clients.items() SANS le
    verrou — la même course que celle de hello (dict changed size qui
    tuait le thread du client). Snapshot + vérification fonctionnelle."""

    def test_message_dirige_arrive_au_bon(self):
        post = MikuLinkPost(port=7395)
        post.start()
        time.sleep(0.2)
        c1 = socket.create_connection(("127.0.0.1", 7395), timeout=2)
        c1.settimeout(2)
        c1.sendall(b'{"type":"hello","agent":"ALICE"}\n')
        time.sleep(0.3)
        c2 = socket.create_connection(("127.0.0.1", 7395), timeout=2)
        c2.settimeout(2)
        c2.sendall(b'{"type":"hello","agent":"BOB"}\n')
        time.sleep(0.3)
        # ALICE chuchote à BOB
        c1.sendall(json.dumps({"type": "chat", "de": "ALICE",
                               "à": "BOB", "texte": "psst"}).encode() + b"\n")
        buf = b""
        debut = time.time()
        recu_bob = False
        while time.time() - debut < 2.0 and not recu_bob:
            try:
                buf += c2.recv(4096)
            except socket.timeout:
                break
            recu_bob = b"psst" in buf
        # ALICE, elle, ne doit PAS recevoir le chuchotement
        try:
            c1.settimeout(0.4)
            reste = c1.recv(4096)
        except socket.timeout:
            reste = b""
        self.assertTrue(recu_bob, "BOB devait entendre le message dirigé")
        self.assertNotIn(b"psst", reste, "ALICE ne devait pas l'entendre")
        c1.close()
        c2.close()
        post.stop()

    def test_stress_hello_plus_dirige(self):
        """Hellos et messages dirigés en parallèle : aucun thread tué
        (RuntimeError: dict changed size), aucun deadlock."""
        post = MikuLinkPost(port=7394)
        post.start()
        time.sleep(0.2)
        erreurs = []

        def client(n):
            try:
                s = socket.create_connection(("127.0.0.1", 7394), timeout=2)
                s.settimeout(2)
                s.sendall(json.dumps(
                    {"type": "hello", "agent": f"C{n}"}).encode() + b"\n")
                for i in range(20):
                    s.sendall(json.dumps(
                        {"type": "chat", "de": f"C{n}", "à": "C0",
                         "texte": f"coucou {i}"}).encode() + b"\n")
                    time.sleep(0.005)
                s.close()
            except OSError as e:
                erreurs.append(f"C{n}: {e}")

        fils = [threading.Thread(target=client, args=(n,))
                for n in range(8)]
        for f in fils:
            f.start()
        for f in fils:
            f.join(10.0)
        self.assertEqual(erreurs, [])
        post.stop()


if __name__ == "__main__":
    unittest.main()
