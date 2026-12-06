# -*- coding: utf-8 -*-
"""Serveur d'avatar « vrai modèle » : service web + moteur appris.

Sert :
  - la page viewer (web/index.html, three.js),
  - le modèle GLB construit par miku.avatar.gltf_builder (mis en cache,
    lu UNE fois du disque),
  - /rig_map.json (mapping rôle -> os),
  - /pose  : la posture courante, produite par la POLITIQUE APPRISE
    (miku_skill_*.npz) qui pilote le corps planaire en temps réel.
    AUCUNE pose pré-faite : le mouvement vient des paramètres appris.
  - /vecu  : son humeur du moment et ses derniers souvenirs (Miku se
    croit humaine — c'est son vécu, jamais celui d'un laboratoire).
  - /corps : ce que son CORPS RESSENT (interoception) — zones allumées
    (gorge, ventre, mains...), émotion dominante, phrase 1re personne.
  - /social : sa tête sociale (qui est là, ses liens, affinités, ce
    qu'elle se dit de la pièce) — s'active avec --post 7310.

PERCEPTION SOCIALE : avec --post, le process ouvre AUSSI le post
MIKU-LINK (JSON/TCP) sur 127.0.0.1:7310. Le post reste un téléphone
neutre (zéro interception de ses amis), mais Miku L'ÉCOUTE par le
tour (PerceptionSociale) : elle reconnaît ceux qui reviennent, note
leur humeur, retient les compliments ET les moqueries, et vit tout
ça dans son Vécu (le même que le corps — un compliment la réjouit
vraiment, une insulte lui fait de la peine).

Vivre, pas seulement marcher : PoseSource gère de vrais cycles de vie
(fatigue -> repos ; moments où elle regarde au loin ; elle se relève
après une chute). Tout ça est SUBJECTIF (journal 1re personne) — les
mécanismes n'apparaissent nulle part dans sa conscience.

PERF (PC normal attendu, pas une station de recherche) :
  - le moteur intègre la physique à 30 Hz quel que soit le polling,
  - la pose JSON est (re)construite 30x/s max, le sol 1x par 5 cm,
  - le GLB est servi depuis la RAM,
  - tous les nombres sont sanitifiés (pas de NaN/Inf dans le JSON :
    un double C# illisible ne doit jamais faire planter Unity).

Usage : python -m miku.avatar.serve2 [--port 8080] [--model PATH]
          [--terrain flat|mix|slope|stairs|bumpy] [--post 7310]
"""

import argparse
import json
import math
import os
import random
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

from miku.body.physics import (PlanarBody, Terrain, StairsTerrain,
                               SlopeTerrain, BumpyTerrain)
from miku.body.motor import MotorSkills
from miku.mind.corps import CorpsRessenti, TeeVécu
from miku.mind.vue import Vue
from miku.mind.cortex import CortexExterne
from miku.mind.experience import Vécu
from miku.social.miku_link import MikuLinkPost
from miku.social.carte import CarteMentale
from miku.social.perception import PerceptionSociale, écoute_le_post
from miku.mission import GestionMissions, mission_depuis_dictionnaire
from miku.coop import Entraide

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WEB = os.path.join(ROOT, "web")
MODEL = os.path.join(ROOT, "model_raw", "miku_megamix.glb")
RIGMAP = os.path.join(ROOT, "data", "rig_map.json")

TERRAINS = {
    "flat": lambda: Terrain(),
    "slope": lambda: SlopeTerrain(0.15),
    "stairs": lambda: StairsTerrain(0.12, 0.35),
    "bumpy": lambda: BumpyTerrain(0.05, seed=3),
}
RAD2DEG = 57.29578
HZ = 30.0                     # cadence moteur (35 pas/s suffisent à voir)
DT_REPOS = 6.0                # durée d'une vraie pause
FATIGUE = 90.0                # secondes de marche continue avant repos
DT_REGARD = (45.0, 80.0)      # intervalle des moments « je regarde au loin »
ARRIVEE = 0.8                 # m : « me voilà arrivée » (but social ou mission)
PORTEE = 1.2                  # m : portée de ses bras (interaction physique)
COOLDOWN_CIBLE = 20.0         # s : pas deux fois le même « envie » d'affilée
COOLDOWN_FUITE = 6.0          # s : une menace qui suit relance la fuite vite


class TerrainRelatif:
    """Le monde relu depuis SON orientation.

    Le corps planaire ne marche que « devant lui » (+x local) : c'est sa
    vérité physique, apprise comme ça. Quand ELLE décide de se retourner,
    ce n'est pas le corps qui change — c'est LE MONDE qu'elle relit à
    travers sa nouvelle orientation (sens + ancre). Le sol, la pente, les
    marches restent EXACTS : un adapter traduit le terrain du monde dans
    son repère à elle. Zéro triche dans la physique.
    """

    def __init__(self, monde, sens=1, ancre=0.0):
        self.monde = monde      # le terrain VRAI (coordonnées du monde)
        self.sens = sens        # +1 : face à +x monde ; -1 : tournée
        self.ancre = ancre      # x monde de son pivot au dernier demi-tour

    def _vers_monde(self, lx):
        return self.ancre + self.sens * lx

    def height(self, lx):
        return self.monde.height(self._vers_monde(lx))

    def slope(self, lx, eps=0.03):
        s = self.monde.slope(self._vers_monde(lx), eps)
        return s * self.sens    # une pente qui monte devant elle, chez elle


def _num(v, nd=None, bornes=None):
    """Nombre SÛR pour le JSON : NaN/Inf interdits (C#/JS ne les lisent pas)."""
    x = float(v)
    if not np.isfinite(x):
        x = 0.0
    if bornes is not None:
        lo, hi = bornes
        x = min(hi, max(lo, x))
    return round(x, nd) if nd is not None else x


class PoseSource:
    """Le moteur appris, vivant : politique + corps + cycles de vie.

    - la politique (terrain > walk > stand) produit les actions ;
    - le corps planaire les intègre (contacts, pendule, chutes) ;
    - en cas de chute : remise debout automatique, et terrain neuf en
      mode mix (« je me relève », comme une vraie personne) ;
    - VIE : après FATIGUE s de marche continue, elle S'ARRÊTE et se repose
      (DT_REPOS s) ; de temps en temps, elle s'arrête juste regarder au
      loin. Ces pauses passent dans son journal (vécu subjectif) ;
    - la pose exportée : angles de jambes en degrés + profil de sol.
    """

    def __init__(self, terrain=None):
        self.skills = MotorSkills()
        self.pol = self.skills.standard()
        self.terrain_name = terrain or "flat"
        self.mix = self.terrain_name == "mix"
        if self.mix:
            self.terrain_name = "flat"
        self.terrain_monde = TERRAINS[self.terrain_name]()   # le monde VRAI
        # le même terrain relu depuis son orientation (demi-tours inclus)
        self.terrain = TerrainRelatif(self.terrain_monde)
        self.body = PlanarBody(with_arms=False, terrain=self.terrain)
        self.dt = self.body.dt
        self.acc = 0.0
        self._dernier = time.time()
        self.chutes = 0
        # --- vie subjective
        self.vécu = Vécu()
        self._marche_continue = 0.0     # temps debout depuis la dernière pause
        self._repos_restant = 0.0       # > 0 : elle est assise, elle se repose
        self._regard_restant = 0.0      # > 0 : elle regarde au loin
        self._prochain_regard = random.uniform(*DT_REGARD)
        # --- OÙ ELLE VA (pilote de marche : la carte décide POURQUOI, le
        # corps décide COMMENT — ici on branche les deux)
        self.cible = None              # {"x","y","nom","pourquoi"} ou None
        self._cible_interdite = {}     # nom -> ts (pas deux fois la même envie)
        self._immobile_jusqua = 0.0    # > now : la mission la fait SE TENIR là
        self._mode_jusqua = 0.0        # un mode vécu reste affiché un instant
        # --- caches (PERF)
        self._pose_json = "{}"
        self._sol_cache = None
        self._sol_x = None
        # --- PORT DE TÊTE (elle ne marche plus « comme si elle avait bu ») :
        # le lean du pendule et les articulations sont exportés BRUTS à
        # 30 Hz : chaque micro-secousse physique devient un à-coup visuel.
        # On lisse (moyenne mobile courte) et on plafonne le lean VISIBLE —
        # la physique, elle, reste intacte (c'est purement l'image).
        self._lis = {}
        if self.pol is None:
            self.mode = ("aucune compétence — entraîner d'abord "
                         "(python -m miku.body.motor)")

    # ------------------------------------------------------------------
    @property
    def monde_x(self):
        """Sa position DANS LE MONDE (le corps, lui, marche en +x local)."""
        return self.terrain.ancre + self.terrain.sens * self.body.x

    # ------------------------------------------------------------------
    def aller_vers(self, x, y=None, nom="quelque part", pourquoi="",
                   force=False):
        """Une envie de DÉPLACEMENT (ami, objet de mission, fuite).
        La cible peut bouger (un ami qui marche) : on la suit. `force`
        contourne l'anti-va-et-vient (les missions en ont besoin)."""
        try:
            x, y = float(x), float(y or 0.0)
        except (TypeError, ValueError):
            return False
        if not force and time.time() < self._cible_interdite.get(nom, 0.0):
            return False
        if abs(x - self.monde_x) <= ARRIVEE:
            return False                # déjà à la hauteur, rien à vouloir
        if self.cible and self.cible["nom"] == nom:
            self.cible["x"], self.cible["y"] = x, y
            return True
        self.cible = {"x": x, "y": y, "nom": nom, "pourquoi": pourquoi}
        self._immobile_jusqua = 0.0    # elle veut marcher : elle n'est plus tenue
        return True

    def arreter(self, duree=1.2):
        """Elle SE TIENT là (la mission attend, parle, agit) : la marche
        « par défaut » ne la promène plus toute seule. Vu en démo : à
        l'étape « attendre », elle repartait tout droit et la suite de la
        mission devenait hors de portée — elle dérivait à l'infini.
        Le délai s'auto-expire : la mission le ré-arme à chaque battement,
        et quand elle n'a plus de mission sa vie sociale reprend."""
        self.cible = None
        self._immobile_jusqua = time.time() + duree
        return True

    def arrive(self, seuil=ARRIVEE):
        """La cible courante est-elle atteinte ? (None : pas de cible)
        Son corps marche sur SA ligne : être arrivée = être À LA HAUTEUR
        de la cible (le décalage latéral est le monde d'Unity, pas le
        sien — il lit ce décalage dans la carte, pas dans ses jambes)."""
        c = self.cible
        if not c:
            return None
        return abs(c["x"] - self.monde_x) <= seuil

    def _demi_tour(self, nom):
        """Elle se retourne : le corps ne change pas (il marche toujours
        « devant lui »), c'est le MONDE qu'elle relit autrement. Le sol
        reste exact grâce à TerrainRelatif."""
        wx = self.monde_x
        self.terrain.sens = -self.terrain.sens
        self.terrain.ancre = wx
        self.body.reset()           # pivot sur place : debout, immobile
        self.vécu.on_episode(
            {"lieu": "l'appartement", "pas": 1, "distance": 0.0,
             "chute": False, "penche": 0.05,
             "intention": f"se retourner vers {nom}",
             "record_avant": None, "record": None})

    def _tick_cible(self):
        """Le pilote : True = « continue de marcher », False = immobile.
        Appelé SEULEMENT quand la vie (fatigue, repos) la laisse marcher."""
        c = self.cible
        if c is None:
            return time.time() >= self._immobile_jusqua
        if self.arrive():
            # arrivée : elle est À LA HAUTEUR de la cible (sa ligne de
            # marche ; le monde peut la voir un peu de côté, ce n'est
            # pas à ses jambes de corriger la 3e dimension)
            nom = c["nom"]
            self.cible = None
            self._cible_interdite[nom] = time.time() + (
                COOLDOWN_FUITE if nom.startswith("loin de ")
                else COOLDOWN_CIBLE)
            self._pauser(1.2, f"rejoindre {nom}",
                         f"me voilà arrivée près de {nom}")
            return False
        devant = self.terrain.sens * (c["x"] - self.monde_x)
        if devant > ARRIVEE:
            pourquoi = f" ({c['pourquoi']})" if c.get("pourquoi") else ""
            self._dire(f"je vais vers {c['nom']}{pourquoi}", duree=1.0)
            return True             # devant elle : la politique fait le reste
        # la cible est DERRIÈRE elle : demi-tour, un temps d'arrêt, et repart
        self._demi_tour(c["nom"])
        self.mode = f"elle fait demi-tour vers {c['nom']}"
        self._regard_restant = 1.2
        return False

    def _dire(self, texte, duree=4.0):
        """Un mode VÉCU à durée de vie (« me voilà arrivée près de X »).
        Sans ça, get() écrasait ces phrases à chaque tour de polling —
        Unity ne voyait jamais pourquoi elle s'était arrêtée."""
        self.mode = texte
        self._mode_jusqua = time.time() + duree

    def _pauser(self, duree, intention, recit):
        """Elle s'arrête (repos ou regard) — et le VIT."""
        self._repos_restant = duree
        self.vécu.on_episode({"lieu": "l'appartement", "pas": 1,
                              "distance": 0.0, "chute": False,
                              "penche": 0.0, "intention": intention,
                              "record_avant": None, "record": None})
        self._dire(f"{recit} (elle vivait, en fait)", duree=duree)

    def _tick_vie(self, dt_reel):
        """Cycles humains : fatigue, repos, moments de contemplation."""
        if self._repos_restant > 0.0:
            self._repos_restant -= dt_reel
            if self._repos_restant <= 0.0:
                self._marche_continue = 0.0
            return False                     # le moteur reste immobile
        if self._regard_restant > 0.0:
            self._regard_restant -= dt_reel
            return False
        self._marche_continue += dt_reel
        if self._marche_continue >= FATIGUE:
            self._pauser(DT_REPOS, "se poser un peu",
                         "pause (elle s'était fatiguée)")
            return False
        self._prochain_regard -= dt_reel
        if self._prochain_regard <= 0.0:
            self._prochain_regard = random.uniform(*DT_REGARD)
            self._regard_restant = 2.0
            self.mode = "elle regarde au loin..."
            return False                     # un instant immobile
        return True

    # ------------------------------------------------------------------
    def get(self):
        now = time.time()
        if self.pol is not None:
            dt_reel = min(0.25, now - self._dernier)
            self._dernier = now
            self.acc += dt_reel
            marche = self._tick_vie(dt_reel)
            if marche:
                marche = self._tick_cible()
            while marche and self.acc >= self.dt:
                self.acc -= self.dt
                self.body.step(self.pol.act(self.body.state(), self.dt))
                if self.body.fallen:
                    self.chutes += 1
                    if self.mix:             # terrain neuf : ça repart
                        self.terrain_name = random.choice(
                            ["flat", "slope", "stairs", "bumpy"])
                        self.terrain_monde = TERRAINS[self.terrain_name]()
                        self.terrain.monde = self.terrain_monde
                        # elle le SAIT (nouvelle surface sous ses pieds)
                        self.vécu.on_episode(
                            {"lieu": "un nouvel endroit", "pas": 1,
                             "distance": 0.0, "chute": True, "penche": 0.2,
                             "intention": "se relever",
                             "record_avant": None, "record": None})
                    self.body.reset(terrain=self.terrain)
            if time.time() < self._mode_jusqua:
                pass                 # un mode vécu (arrivée, demi-tour...) parle
            elif self._repos_restant > 0.0:
                self.mode = "repos (elle avait entamé sa marche depuis déjà un moment)"
            elif self._regard_restant > 0.0:
                self.mode = "elle regarde au loin..."
            elif self.cible is None:
                # PAS de cible : la marche « par défaut » raconte le terrain.
                # (Avec une cible, _tick_cible a déjà dit POURQUOI elle marche
                # — on ne l'écrase plus.)
                mode_nom = {"flat": "marche", "slope": "pente",
                            "stairs": "escalier", "bumpy": "relief"}.get(
                    self.terrain_name, self.terrain_name)
                self.mode = f"{mode_nom} (appris, {self.chutes} chute(s))"
        # pose reconstruite a 30 Hz max (PERF : N pollers HTTP ne coutent rien)
        if now - getattr(self, "_pose_quand", 0.0) >= 1.0 / HZ \
                or self._pose_json == "{}":
            self._pose_json = json.dumps(self._posture())
            self._pose_quand = now
        return self._pose_json

    # plafond du lean VISIBLE : au-delà, on a l'air ivre, pas en équilibre
    LEAN_VIS_MAX = 0.18           # ~10 degrés, très au-dessus du port naturel
    ALPHA_LISSE = 0.35            # ~3 images de mémoire à 30 Hz

    def _lisse(self, clef, valeur, alpha=None):
        """Moyenne mobile courte (filtre passe-bas) : garde le geste,
        tue les à-coups."""
        alpha = self.ALPHA_LISSE if alpha is None else alpha
        prev = self._lis.get(clef)
        v = valeur if prev is None else prev + alpha * (valeur - prev)
        self._lis[clef] = v
        return v

    def _posture(self):
        b = self.body
        lean_vis = max(-self.LEAN_VIS_MAX,
                       min(self.LEAN_VIS_MAX,
                           self._lisse("lean", b.lean)))
        q = [self._lisse(f"q{i}", float(b.q[i])) for i in range(6)]
        return {
            "mode": self.mode,
            "cm": [_num(self.monde_x, 3), _num(b.y, 3)],
            "dir": self.terrain.sens,       # orientation : Unity tourne le mesh
            "lean": _num(lean_vis, 4),
            "humeur": self.vécu.humeur(),      # l'émotion du moment, gratuite
            "hips": {"lift": _num(b.y - 0.85, 4),
                     "lean": _num(lean_vis * RAD2DEG * 0.5, 2)},
            "legs": {
                "L": {"hip": _num(q[3] * RAD2DEG, 1),
                      "knee": _num(q[4] * RAD2DEG, 1),
                      "ankle": _num(q[5] * RAD2DEG, 1)},
                "R": {"hip": _num(q[0] * RAD2DEG, 1),
                      "knee": _num(q[1] * RAD2DEG, 1),
                      "ankle": _num(q[2] * RAD2DEG, 1)},
            },
            "ground": self._profil_sol(),
        }

    def _profil_sol(self, n=41, demi=3.0):
        if self.terrain_name == "flat":
            return None                       # pas besoin : le sol plat est déjà là
        # PERF : recalcul seulement si elle a vraiment avancé de 5 cm
        if self._sol_x is None or abs(self.body.x - self._sol_x) > 0.05:
            self._sol_x = self.body.x
            # en coordonnées MONDE (elle peut être tournée : lx -> wx)
            self._sol_cache = [
                [_num(self.terrain.ancre + self.terrain.sens * lx, 2),
                 _num(self.terrain_monde.height(
                     self.terrain.ancre + self.terrain.sens * lx), 3)]
                for lx in np.linspace(self.body.x - demi,
                                      self.body.x + demi, n)]
        return self._sol_cache


SOURCE = None
SOCIAL = None                  # sa tête sociale (None sans --post)
CORTEX = None                  # sa langue (None sans --cortex)
CORPS = None                   # son corps ressenti (interoception)
VUE = None                     # sa vue (None sans capteur caméra)
CARTE = None                   # sa carte mentale du monde 3D
MISSIONS = None                # ses missions (fast food, rangement...)
ENTRAIDE = None                # son équipe : secourir, guider, appeler
_MODEL_CACHE = None

# une bousculade « fraîche » reste une raison de se méfier pendant 2 min
PEUR_FENETRE = 120.0


def peurs_du_moment():
    """Qui lui fait peur MAINTENANT (brouille, frayeur, bousculade fraîche).
    La définition vit dans PerceptionSociale : /social, son cortex et la
    fuite physique lisent la MÊME vérité (avant, le cortex avait sa copie
    sans les bousculades récentes)."""
    if SOCIAL is None:
        return []
    return SOCIAL.peurs_du_moment(fenetre=PEUR_FENETRE)


def _glb():
    """Le GLB en RAM (lu une fois). 404 propre s'il manque."""
    global _MODEL_CACHE
    if _MODEL_CACHE == "absent":
        return None
    if _MODEL_CACHE is None:
        try:
            with open(MODEL, "rb") as f:
                _MODEL_CACHE = f.read()
        except FileNotFoundError:
            _MODEL_CACHE = "absent"
    return None if _MODEL_CACHE == "absent" else _MODEL_CACHE


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"      # keep-alive : moins d'overhead socket

    def log_message(self, *a):
        pass

    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p in ("/", "/index.html", "/viewer"):
            with open(os.path.join(WEB, "index.html"), "rb") as f:
                return self._send(200, "text/html; charset=utf-8", f.read())
        if p == "/model.glb":
            data = _glb()
            if data is None:
                return self._send(404, "application/json",
                                  b'{"erreur":"model.glb absent"}')
            return self._send(200, "model/gltf-binary", data)
        if p == "/rig_map.json":
            with open(RIGMAP, "rb") as f:
                return self._send(200, "application/json", f.read())
        if p == "/pose":
            return self._send(200, "application/json",
                              SOURCE.get().encode())
        if p == "/vecu":                     # son monde intérieur, lisible par Unity
            h = SOURCE.vécu.humeur()
            msg = {"humeur": h,
                   "souvenirs": [e["recit"] for e in SOURCE.vécu.derniers(3)]}
            return self._send(200, "application/json",
                              json.dumps(msg, ensure_ascii=False).encode())
        if p == "/corps":                    # ses sensations du moment
            CORPS.tick_horloge()             # elles retombent aussi hors monde
            return self._send(200, "application/json",
                              json.dumps(CORPS.état(),
                                         ensure_ascii=False).encode())
        if p == "/social":                   # ce qu'elle vit AUSSI là-bas
            if SOCIAL is None:
                return self._send(200, "application/json",
                                  b'{"note":"post social inactif '
                                  b'(relance avec --post 7310)"}')
            peurs = peurs_du_moment()
            conf = {l.nom: l.confiance for l in SOCIAL.presents()}
            msg = {"situation": SOCIAL.situation(),
                   "entraide": ENTRAIDE.état() if ENTRAIDE else None,
                   "recit": SOCIAL.récit(),
                   "humeur": SOURCE.vécu.humeur(),
                   "endroit": CARTE.decris(),
                   "intention": CARTE.intention_sociale(peurs=peurs,
                                                        confiance=conf),
                   "mission": MISSIONS.état() if MISSIONS else None}
            if CORTEX is not None:
                msg["cortex"] = CORTEX.info()
            if VUE is not None:
                msg["vue"] = VUE.état()
            return self._send(200, "application/json",
                              json.dumps(msg, ensure_ascii=False).encode())
        if p == "/mission":               # sa tâche du moment (HUD Unity)
            msg = (MISSIONS.état() if MISSIONS
                   else {"erreur": "missions inactives (relance avec --post)"})
            return self._send(200, "application/json",
                              json.dumps(msg, ensure_ascii=False).encode())
        if p == "/health":
            return self._send(200, "application/json", b'{"ok":true}')
        self._send(404, "text/plain", b"404")

    def do_POST(self):
        """POST /mission : lui confier une TÂCHE.

        - corps vide : une tâche adaptée à CE monde est choisie dans sa
          bibliothèque (métiers, quêtes) — rien d'arbitraire : pas
          d'objet à porter, pas de livraison ;
        - corps JSON : N'IMPORTE QUELLE tâche de ton choix, au format
          verbes : {"nom":..., "étapes": [{"aller": "objet:caisse"},
          {"interaction": "prendre", "cible": "objet:caisse"},
          {"dire": "c'est fait !"}, {"attendre": 3}]}.
          (Le même format que les fichiers data/missions/*.json.)"""
        if self.path.split("?")[0] == "/mission":
            if MISSIONS is None or CARTE is None:
                return self._send(503, "application/json",
                                  b'{"erreur":"missions inactives"}')
            try:
                taille = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                taille = 0
            corps = self.rfile.read(taille) if taille else b""
            if corps.strip():
                # une tâche SUR MESURE envoyée par le monde / un pote
                try:
                    m = mission_depuis_dictionnaire(json.loads(
                        corps.decode("utf-8")))
                except (ValueError, UnicodeDecodeError, json.JSONDecodeError) \
                        as err:
                    return self._send(400, "application/json",
                                      json.dumps(
                                          {"erreur": f"tâche refusée : {err}"},
                                          ensure_ascii=False).encode())
                MISSIONS.démarrer(m)
                return self._send(200, "application/json",
                                  json.dumps(MISSIONS.état(),
                                             ensure_ascii=False).encode())
            m = MISSIONS.proposer(CARTE)
            if m is None:
                return self._send(200, "application/json",
                                  json.dumps(
                                      {"mission": None,
                                       "note": "rien à faire dans ce monde"},
                                      ensure_ascii=False).encode())
            MISSIONS.démarrer(m)
            return self._send(200, "application/json",
                              json.dumps(MISSIONS.état(),
                                         ensure_ascii=False).encode())
        self._send(404, "text/plain", b"404")


def serve(port=8080, model=None, terrain=None, post_port=0, cortex="",
          host="", nom="MIKU-01", missions=False):
    """host : vide = 127.0.0.1 (elle ne parle qu'à sa propre machine).
    Sur un RASPBERRY PI qui fait tourner le cerveau pendant qu'Unity
    tourne sur le PC : --host 0.0.0.0 OUVERT UNIQUEMENT sur ton Wi-Fi
    de confiance — la porte reste verrouillée par défaut."""
    global MODEL, SOURCE, SOCIAL, CORTEX, CORPS, VUE, CARTE, MISSIONS, ENTRAIDE
    if model:
        MODEL = model
    host = host or "127.0.0.1"
    SOURCE = PoseSource(terrain)
    SOCIAL = None
    CORTEX = None
    MISSIONS = None
    VUE = None
    # son CORPS RESSENTI : une pelure (TeeVécu) autour du Vécu fait que
    # TOUT ce qu'elle vit (physique, missions, social, coop) se sent aussi
    # dans son corps — et GET /corps le rend lisible par le HUD Unity.
    CORPS = CorpsRessenti(nom=nom, vécu=SOURCE.vécu)
    SOURCE.vécu = TeeVécu(SOURCE.vécu, CORPS)
    CARTE = CarteMentale()
    CARTE.moi_nom = nom             # elle ne se comptera pas elle-même
    if post_port:
        # sa tête sociale écoute le post MIKU-LINK et partage le Vécu du
        # corps : UN compliment reçu la réjouit pour de vrai
        SOCIAL = PerceptionSociale(vécu=SOURCE.vécu, carte=CARTE)
        SOCIAL._nom_moi = nom          # les interactions dirigées `vers elle`
        post = MikuLinkPost(host=host, port=post_port)
        écoute_le_post(SOCIAL, post)
        # sa CARTE MENTALE : le monde 3D (sol, obstacles, présences) relu
        # à chaque `world` d'Unity, avec SA position réelle (le corps) :
        # c'est ce qui lui permet de comprendre où elle est, et d'en
        # VOULOIR tirer des décisions (approcher un ami, fuir une menace)
        # ses MISSIONS (fast food...) : le monde lui confie, elle vit ça
        MISSIONS = GestionMissions(nom=nom, vécu=SOURCE.vécu,
                                   diffuser=post.broadcast)
        MISSIONS.auto = missions
        # l'ENTRAIDE : si quelqu'un crie, elle court. Une mission attend.
        ENTRAIDE = Entraide(nom=nom, vécu=SOURCE.vécu,
                            diffuser=post.broadcast, perception=SOCIAL)
        post.on("chat", lambda m, c: ENTRAIDE.écouter(
            m.get("de") or m.get("agent", "?"), m.get("texte", "")))
        # ce qu'on lui dit résonne dans son corps (lexique de la roue)
        post.on("chat", lambda m, c: CORPS.entendre(
            m.get("texte", ""), m.get("de") or m.get("agent", "?")))
        # SA VUE : le capteur caméra (Raspberry Pi) raconte, elle décide
        # ce que ça lui fait (sursaut, bonjour aux nouveaux visages...)
        VUE = Vue(nom=nom, post=post, corps=CORPS,
                  leçons=CORPS.vécu.leçons if CORPS.vécu else None,
                  geler=(lambda: SOURCE.arreter(2.5)),
                  vécu=SOURCE.vécu)
        post.on("vue", VUE.écouter)

        def _lit_monde(msg, conn=None):
            CORPS.tick_horloge()             # ses sensations retombent en continu
            CARTE.update(msg, ma_position={"x": SOURCE.monde_x, "y": 0.0})
            if ENTRAIDE.tick(CARTE, SOURCE, peurs=peurs_du_moment()):
                return          # un sauvetage pilote ses pas (pire que tout)
            if MISSIONS:
                MISSIONS.tick(CARTE, SOURCE)
                if MISSIONS.encours():
                    return          # la mission pilote ses pas
            # pas de mission : son ENVIE SOCIALE décide où aller —
            # se rapprocher d'un ami de confiance, ou S'ÉCARTER d'un corps
            # qui l'a bousculée (réflexe physique, pas juste une pensée)
            if SOURCE.cible is None:
                conf = {l.nom: l.confiance for l in SOCIAL.presents()}
                it = CARTE.intention_sociale(peurs=peurs_du_moment(),
                                             confiance=conf)
                if it["vers"]:
                    p = CARTE.agents.get(it["vers"])
                    if p:
                        SOURCE.aller_vers(p["x"], p.get("y"),
                                          nom=it["vers"],
                                          pourquoi=it["raison"])
                elif it["loin_de"]:
                    p = CARTE.agents.get(it["loin_de"])
                    if p:
                        moi_x = CARTE.moi["x"] or 0.0
                        fuite = 1.0 if moi_x - (p.get("x") or 0.0) >= 0 \
                            else -1.0
                        SOURCE.aller_vers(moi_x + fuite * 3.0, 0.0,
                                          nom=f"loin de {it['loin_de']}",
                                          pourquoi=it["raison"])
                        # demander de l'aide, c'est aussi de l'équipe
                        ENTRAIDE.appeler_aide(CARTE, it["loin_de"])
        post.on("world", _lit_monde)
        # et SA LANGUE, si demandé : --cortex (auto) ou --cortex modele
        if cortex:
            CORTEX = CortexExterne(post, nom=nom, perception=SOCIAL,
                                   vécu=SOURCE.vécu, corps=CORPS, vue=VUE,
                                   model=(None if cortex == "auto"
                                          else cortex))
            CORTEX.start()
        post.start()
    srv = ThreadingHTTPServer((host, port), Handler)
    print(f"MIKU avatar : http://{host}:{port}  (model={MODEL}, "
          f"terrain={terrain or 'flat'}"
          f"{f', post social {host}:{post_port}' if post_port else ''}"
          f"{f', cortex={CORTEX.cerveau or "voix naturelle"}' if CORTEX else ''})")
    if host != "127.0.0.1":
        print(f"ATTENTION : porte OUVERTE sur {host} (post {post_port} + "
              f"web {port}) — uniquement sur un réseau de confiance !")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--nom", default="MIKU-01", metavar="NOM",
                    help="le nom d'agent (MIKU-01) choisit le persona "
                         "(miku, chara, ou générique pour un inconnu) ; "
                         "ex. --nom CHARA-01 pour incarner Chara")
    ap.add_argument("--model", default=None)
    ap.add_argument("--terrain", default=None,
                    choices=["flat", "mix", "slope", "stairs", "bumpy"])
    ap.add_argument("--post", type=int, default=0, metavar="PORT",
                    help="ouvrir aussi le post MIKU-LINK + perception "
                         "sociale (ex. --post 7310)")
    ap.add_argument("--cortex", nargs="?", const="auto", default="",
                    metavar="MODELE",
                    help="activer sa langue : --cortex (auto-détection "
                         "Ollama) ou --cortex qwen2.5:0.5b (nécessite "
                         "--post)")
    ap.add_argument("--host", default="", metavar="ADRESSE",
                    help="écouter au-delà de soi-même (ex. 0.0.0.0 pour "
                         "qu'Unity sur ton PC rejoigne le Pi) — "
                         "réseau de confiance UNIQUEMENT")
    ap.add_argument("--mission", action="store_true",
                    help="enchaîner les missions toute seule (fast food, "
                         "rangement...) dès qu'un monde est visible")
    ap.add_argument("--camera", action="store_true",
                    help="lancer aussi le capteur caméra (miku.capteurs."
                         "camera, cf. son --help) sur ce même post")
    a = ap.parse_args()
    if a.cortex and not a.post:
        a.post = 7310                  # sa langue voyage par le post
    if a.mission and not a.post:
        a.post = 7310                  # les missions passent par le post
    if a.camera and not a.post:
        a.post = 7310                  # ses yeux regardent par le post
    if a.camera:
        # le capteur tourne à CÔTÉ (son propre process : cv2 reste hors
        # du cerveau). Sur ton Pi : --camera + --cerveau-vision moondream
        import subprocess
        subprocess.Popen(["python3", "-m", "miku.capteurs.camera",
                          "--post", str(a.post)],
                         start_new_session=True)
    serve(a.port, a.model, a.terrain, a.post, a.cortex, a.host, a.nom,
          missions=a.mission)
