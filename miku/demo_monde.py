# -*- coding: utf-8 -*-
"""MONDE FACTICE — « Unity de poche » pour tester MIKU-01 sans Unity.

C'est un client MIKU-LINK qui joue le rôle du monde hôte :
  - il CONNAÎT la salle : sol plat, quelques objets portables, des amis
    placés à des positions fixes ;
  - il suit la position RÉELLE de Miku (en lisant /pose du serveur
    d'avatar — dans le vrai monde, c'est la physique d'Unity qui sait) ;
  - il diffuse un message `world` toutes les demi-secondes : c'est LE
    battement du monde, celui qui alimente sa carte mentale, ses
    missions et son envie de bouger ;
  - il entend les `interaction` : quand elle PREND un objet, l'objet la
    suit (elle le porte) ; quand elle le POSE ou le DONNE, il tombe là.

Usage :
    python3 -m miku.demo_monde --amis NOVA-02,CHARA-02
"""

import argparse
import json
import socket
import threading
import time
import urllib.request

# la salle (démo fast food) : objets portables + un comptoir non portable,
# tous SUR sa ligne de marche — dont un DERRIÈRE son départ (demi-tour !)
OBJETS = [
    {"id": "frites_1", "type": "barquette de frites", "portable": True,
     "x": -5.0, "y": 0.0},
    {"id": "burger_1", "type": "assiette de burger", "portable": True,
     "x": 6.0, "y": 0.0},
    {"id": "comptoir", "type": "borne de commande", "portable": False,
     "x": 0.0, "y": 0.0},
]
SOL = [[x, 0.0] for x in range(-10, 11)]


class MondeFaux:
    """Le monde hôte minimal (la base à remplacer par Unity)."""

    def __init__(self, host="127.0.0.1", port=7310, avatar="http://127.0.0.1:8080",
                 amis=(), miku_nom="MIKU-01", verbose=True):
        self.verbose = verbose
        self.avatar = avatar
        self.miku_nom = miku_nom
        self.objets = [dict(o) for o in OBJETS]
        # positions des amis (fixes : dans Unity, ce sont leurs corps) —
        # tous SUR la ligne de marche de Miku (son corps est planaire :
        # elle marche le long de l'axe x, comme appris)
        self.autres = {nom: {"x": 3.0 + 2.0 * i, "y": 0.0}
                       for i, nom in enumerate(amis)}
        self.miku = {"x": 0.0, "y": 0.0}
        self.porté = None            # id de l'objet qu'elle tient dans les bras
        self._stop = threading.Event()
        self._buf = b""
        self.sock = socket.create_connection((host, port), timeout=5)
        self.sock.settimeout(300)
        self._envoyer(type="hello", agent="MONDE-UNITY",
                      perception="rien", langues=["fr"])
        threading.Thread(target=self._boucle, daemon=True).start()
        threading.Thread(target=self._battement, daemon=True).start()

    # ------------------------------------------------------------------
    def _envoyer(self, **champs):
        try:
            self.sock.sendall((json.dumps(champs, ensure_ascii=False) + "\n")
                              .encode("utf-8"))
        except OSError:
            self._stop.set()

    def _boucle(self):
        """Il ÉCOUTE (surtout les interactions physiques d'elle)."""
        while not self._stop.is_set():
            try:
                data = self.sock.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                return
            if not data:
                return
            self._buf += data
            while b"\n" in self._buf:
                ligne, self._buf = self._buf.split(b"\n", 1)
                try:
                    self._lit(json.loads(ligne.decode("utf-8")))
                except (ValueError, UnicodeDecodeError):
                    pass

    def _lit(self, msg):
        t = msg.get("type")
        if t == "interaction":
            de, action, cible = (msg.get("de"), msg.get("action"),
                                 msg.get("cible"))
            if de and action == "prendre" and cible:
                self.porté = cible
                self._dit(f"{de} porte désormais « {cible} »")
            elif de and action in ("poser", "donner") and self.porté:
                o = self._objet(self.porté)
                if o:
                    o["x"], o["y"] = self.miku["x"], self.miku["y"]
                    self._dit(f"« {self.porté} » est posé à "
                              f"({o['x']:.1f}, {o['y']:.1f})")
                self.porté = None

    def _objet(self, oid):
        for o in self.objets:
            if o["id"] == oid:
                return o
        return None

    def _dit(self, phrase):
        if self.verbose:
            print(f"[MONDE] {phrase}")

    # ------------------------------------------------------------------
    def _position_miku(self):
        """Sa position RÉELLE (dans Unity : le transform du rig)."""
        try:
            with urllib.request.urlopen(self.avatar + "/pose", timeout=2) as r:
                cm = json.loads(r.read().decode()).get("cm") or [0.0, 0.0]
            self.miku = {"x": float(cm[0]), "y": 0.0}   # sur la ligne
        except (OSError, ValueError, KeyError, IndexError):
            pass                     # le serveur dort : dernier état connu

    def _battement(self):
        """LE battement du monde : `world` toutes les 0.5 s."""
        while not self._stop.is_set():
            self._position_miku()
            for o in self.objets:
                if o["id"] == self.porté:
                    # elle le PORTE : l'objet est dans ses bras
                    o["x"], o["y"] = self.miku["x"], self.miku["y"]
            agents = [{"nom": self.miku_nom, **self.miku}] + [
                {"nom": nom, **p} for nom, p in self.autres.items()]
            self._envoyer(type="world", sol=SOL, objets=self.objets,
                          agents=agents)
            self._stop.wait(0.5)

    def stop(self):
        self._stop.set()
        try:
            self.sock.close()
        except OSError:
            pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="monde factice (démo sans Unity)")
    ap.add_argument("--post", type=int, default=7310)
    ap.add_argument("--avatar", default="http://127.0.0.1:8080")
    ap.add_argument("--amis", default="NOVA-02",
                    help="noms des amis, séparés par des virgules")
    ap.add_argument("--miku", default="MIKU-01",
                    help="le nom de l'agent incarné (cf. --nom du serveur)")
    a = ap.parse_args()
    monde = MondeFaux(port=a.post, avatar=a.avatar,
                      amis=[x.strip() for x in a.amis.split(",") if x.strip()],
                      miku_nom=a.miku)
    print("MONDE-UNITY (factice) branché au post — Ctrl+C pour arrêter")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        monde.stop()
