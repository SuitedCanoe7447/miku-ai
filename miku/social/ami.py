# -*- coding: utf-8 -*-
"""AMI AGENT — un petit agent ami qui vit dans la pièce par MIKU-LINK.

C'est la base à COPIER pour brancher l'IA d'un pote : un client TCP JSON
qui dit `hello`, écoute, et parle quand c'est son tour. Rien de plus.
Deux façons de l'utiliser :

    # en script (le launcher l'utilise pour la démo) :
    python3 -c "from miku.social.ami import AmiAgent; \
                a = AmiAgent('NOVA-02'); a.vie(60)"

    # dans du code :
    a = AmiAgent("NOVA-02", port=7310)
    a.parle("salut la compagnie !")
    a.stop()

Il réagit comme quelqu'un de simple : il salue les arrivées, répond quand
on lui parle (par son nom, ou message dirigé « à »), fait un tour de
conversation de temps en temps, et s'exprime par émotes. Les lignes sont
personnalisables (chatter, saluts, réponses) pour donner SA personnalité.
"""

import json
import random
import socket
import threading
import time

# Les LIGNES par défaut (personnalise : c'est SA voix).
CHATTER = ("il fait beau ici non ?", "vous faites quoi dans le coin ?",
           "j'adore cet endroit", "quelqu'un veut discuter ?",
           "c'est calme aujourd'hui...", "j'espère que tout le monde va bien")
SALUTS = ("salut !", "coucou !", "hey, content de te voir !", "re !")
REPONSES = ("ah ouais ?", "pas bête", "je suis d'accord",
            "hmm, ça dépend des jours", "t'as sûrement raison",
            "moi aussi ça me fait cet effet-là", "raconte !")
PAR_DEFAUT = ("hmm...", "intéressant", "je vois")


class AmiAgent:
    """Un agent ami branché au post MIKU-LINK (JSON/TCP, une ligne/message)."""

    def __init__(self, nom, host="127.0.0.1", port=7310,
                 chatter=CHATTER, saluts=SALUTS, reponses=REPONSES,
                 humeur="contente", rng=None, bavard=25.0, verbose=True):
        self.nom = nom
        self.humeur = humeur
        self.chatter = list(chatter)
        self.saluts = list(saluts)
        self.reponses = list(reponses) + list(PAR_DEFAUT)
        self.bavard = bavard          # secondes moyennes entre 2 lignes
        self.verbose = verbose
        self.rng = rng or random.Random()
        self.derniere = None          # (de, texte) du dernier message reçu
        self._stop = threading.Event()
        self._buf = b""
        self.sock = socket.create_connection((host, port), timeout=5)
        self.sock.settimeout(300)
        self._envoyer(type="hello", agent=nom,
                      perception="vue,ouie", langues=["fr"])
        threading.Thread(target=self._boucle, daemon=True).start()
        self.parle(self.rng.choice(SALUTS))
        threading.Thread(target=self._monologue, daemon=True).start()

    # ------------------------------------------------------------------
    def _envoyer(self, **champs):
        try:
            self.sock.sendall((json.dumps(champs, ensure_ascii=False) + "\n")
                              .encode("utf-8"))
        except OSError:
            self._stop.set()

    def parle(self, texte, à=None):
        """Une phrase à voix haute (ou dirigée si `à` est précisé)."""
        champs = {"type": "chat", "de": self.nom, "texte": texte}
        if à:
            champs["à"] = à
        self._envoyer(**champs)
        if self.verbose:
            print(f"[{self.nom}] « {texte} »"
                  + (f" (à {à})" if à else ""), flush=True)

    def emote(self, emotion):
        self._envoyer(type="emote", agent=self.nom, emotion=emotion)

    # ------------------------------------------------------------------
    def _boucle(self):
        """La boucle d'écoute : UN seul thread lit le socket pour tout."""
        try:
            while not self._stop.is_set():
                data = self.sock.recv(65536)
                if not data:
                    break
                self._buf += data
                while b"\n" in self._buf:
                    ligne, self._buf = self._buf.split(b"\n", 1)
                    try:
                        self._route(json.loads(ligne.decode("utf-8")))
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        pass
        except (OSError, ValueError):
            pass

    def _route(self, msg):
        t = msg.get("type", "?")
        if t == "arrivee":
            qui = msg.get("agent", "?")
            if qui and qui != self.nom:
                # on salue les nouveaux (et les retours) un peu plus tard :
                # sauter sur quelqu'un à la seconde près, ce n'est pas humain.
                # THREAD LATÉRAL obligatoire : dormir ICI bloquait la lecture
                # du socket (il ne lisait plus rien pendant sa réflexion, les
                # messages s'entassaient — bug réel de latence en démo).
                threading.Thread(target=self._salue_plus_tard,
                                 args=(qui,), daemon=True).start()
        elif t == "chat":
            de = msg.get("de") or msg.get("agent", "?")
            texte = msg.get("texte", "")
            self.derniere = (de, texte)
            if de != self.nom and (msg.get("à") == self.nom
                                   or self.nom.lower() in texte.lower()):
                # on nous parle : on répond, avec une petite réflexion
                # (même raison : jamais de sleep dans le lecteur)
                threading.Thread(target=self._repond_plus_tard,
                                 args=(de,), daemon=True).start()

    def _salue_plus_tard(self, qui):
        time.sleep(self.rng.uniform(2.0, 6.0))
        if not self._stop.is_set():
            self.parle(self.rng.choice(self.saluts), à=qui)

    def _repond_plus_tard(self, de):
        time.sleep(self.rng.uniform(0.8, 3.0))
        if not self._stop.is_set():
            self.parle(self.rng.choice(self.reponses), à=de)

    def _monologue(self):
        """Un tour de conversation de temps en temps (il n'est pas un écho)."""
        while not self._stop.is_set():
            if self._stop.wait(self.rng.uniform(0.6, 1.4) * self.bavard):
                break
            self.parle(self.rng.choice(self.chatter))
            if self.rng.random() < 0.2:
                self.emote(self.rng.choice(
                    ["contente", "calme", "curieuse", "fatiguée"]))

    # ------------------------------------------------------------------
    def vie(self, secondes=60):
        """Vivre N secondes puis partir proprement (mode script/démo)."""
        fin = time.time() + secondes
        while time.time() < fin and not self._stop.is_set():
            time.sleep(0.5)
        self.stop()

    def stop(self):
        self._stop.set()
        try:
            self._envoyer(type="bye", agent=self.nom)
            self.sock.close()
        except OSError:
            pass
        if self.verbose:
            print(f"[{self.nom}] part.", flush=True)
