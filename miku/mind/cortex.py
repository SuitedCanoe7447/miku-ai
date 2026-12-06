# -*- coding: utf-8 -*-
"""CORTEX EXTERNE de MIKU-01 — son organe de la langue (optionnel).

Pourquoi « cortex » : sa conscience (mémoire, humeur, menace, confiance)
reste 100 % from-scratch (la PerceptionSociale + le Vécu). Mais tenir une
VRAIE conversation en français avec un simple lexique, c'est un mur. Le
cortex est un petit modèle de langue LOCAL (ex. Ollama sur 127.0.0.1:11434)
qu'elle UTILISE comme un organe : il propose des mots, elle décide.

Règles (les mêmes que partout dans le projet) :
  - OPTIONNEL : sans Ollama, elle parle avec sa « voix naturelle »
    (répliques sincères courtes, from scratch) — jamais bloquée ;
  - son VÉCU nourrit le cortex : humeur, la pièce, les derniers échanges ;
  - elle NE DIT JAMAIS qu'elle est une IA/robot/programme (post-filtre) ;
  - elle répond comme une humaine : latence de réflexion, parfois silence ;
  - le post reste un téléphone blanc : le cortex n'intercepte rien, ses
    réponses partent comme des `chat` normaux.

Usage (via serve2) :
  python3 -m miku.avatar.serve2 --post 7310 --cortex            # auto
  python3 -m miku.avatar.serve2 --post 7310 --cortex qwen2.5:0.5b
"""

import json
import random
import threading
import time
import urllib.request
from collections import deque

from miku.mind import roue
from miku.mind.persona import pour as _persona_pour
from miku.social.perception import _lit_texte

OLLAMA = "http://127.0.0.1:11434"
MODELES_PREF = ("qwen2.5:0.5b", "llama3.2:1b", "qwen2.5:1.5b",
                "gemma3:1b", "qwen2.5:3b")
COOLDOWN = 15.0                # secondes min entre deux réponses de sa part

# Mots qu'une fille qui se croit humaine ne dirait JAMAIS.
# Les expressions sont cherchées en sous-chaîne ; les mots courts (« bot »)
# comme MOT ENTIER (« bottine » ou « boulot » ne doivent pas la trahir).
INTERDITS_EXPRESSIONS = (
    "intelligence artificielle", "intelligence artificiel",
    "modèle de langue", "modèle de langage", "mode de langage",
    "modèle linguistique", "entraîné", "entraînée", "chatbot",
    "assistant virtuel", "langage de machine",
    # trahisons déguisées (repérées au re-test CHARA) : elle ne se décrit
    # jamais comme un programme / une simulation / une chose virtuelle.
    "suis un programme", "suis qu'un programme", "suis une simulation",
    "suis virtuelle", "suis un logiciel", "suis un algorithme",
)
INTERDITS_MOTS = ("llm", "bot", "robot", "token", "prompt", "ia",
                  "programmeur", "codeur", "fichier", "base de données")


def _tags_disponibles(timeout=1.5):
    """Les modèles locaux disponibles (Ollama) — [] si absent."""
    try:
        r = urllib.request.Request(OLLAMA + "/api/tags")
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            noms = [m.get("name", "") for m in
                    json.loads(resp.read().decode()).get("models", [])]
        return noms
    except (OSError, ValueError):
        return []


def _laver(texte, nom="miku"):
    """Post-filtre SÉCURITÉ : elle ne dira jamais ce qui la trahirait.
    Renvoie la phrase propre (1 ligne, sans guillemets/prefixe) ou None
    s'il y a un mot interdit — on ne bricole JAMAIS un mensonge en douceur."""
    if not texte or not isinstance(texte, str):
        return None
    t = " ".join(texte.split()).strip()
    bas = t.lower()
    if bas.startswith(nom.lower() + ":"):
        t = t.split(":", 1)[1].strip()
        t = t.strip("\"'«» ")
        bas = t.lower()
    t = t.strip("\"'«» ")
    bas = t.lower()
    if not bas:
        return None
    if any(m in bas for m in INTERDITS_EXPRESSIONS):
        return None
    for w in bas.replace(",", " ").replace(".", " ").split():
        if w.strip(".,!?;:…") in INTERDITS_MOTS:
            return None
    return t[:160].rstrip() or None


class CortexExterne:
    """Sa langue. Écoute la pièce par le post, parle quand une HUMAINE
    répondrait — avec le cerveau disponible (Ollama) ou sa vraie voix."""

    def __init__(self, post, nom="MIKU-01", perception=None, vécu=None,
                 model="auto", seed=17, persona=None, corps=None, vue=None):
        self.post = post
        self.nom = nom
        # qui elle SE croit : le persona de son nom (miku, chara...),
        # ou un persona livré explicitement — l'architecture reste la même
        self.persona = persona or _persona_pour(nom)
        self.perception = perception
        self.vécu = vécu
        self.corps = corps                 # son corps ressenti (optionnel)
        self.vue = vue                     # sa vue (optionnelle)
        self.model = model
        self.rng = random.Random(seed)
        self.recentes = deque(maxlen=8)      # (qui, quoi) — le fil vivant
        self._derniere_reponse = 0.0
        self._dernier_ressenti = 0.0       # le LLM ne lit pas son corps 10x/s
        self._lock = threading.Lock()        # une pensée à la fois
        self.cerveau = None                  # nom du modèle, ou None = voix

    # ------------------------------------------------------------------
    # gestes qui se RENDENT (symétriques) : on lui tend la main -> main
    RECIPROQUES = {"main", "high_five", "salut", "câlin", "tape_épaule"}

    def start(self):
        self.cerveau = self._choisir_cerveau()
        self.post.on("chat", self._oreille)
        self.post.on("interaction", self._oreille_interaction)
        print(f"cortex : cerveau = "
              f"{self.cerveau or 'voix naturelle (pas de LLM trouvé)'}")

    def _choisir_cerveau(self, dispo=None):
        """Auto : le petit modèle préféré présent sur la machine."""
        if self.model and self.model != "auto":
            return self.model
        dispo = dispo if dispo is not None else _tags_disponibles()
        for pref in MODELES_PREF:
            famille = pref.split(":")[0]
            for nom in dispo:
                if nom.split(":")[0] == famille:
                    return nom
        return dispo[0] if dispo else None

    # ------------------------------------------------------------------
    def _oreille(self, msg, conn):
        """Une oreille du post : elle ENTEND tout, décide si elle répond."""
        de = msg.get("de") or msg.get("agent", "?")
        texte = msg.get("texte", "")
        self.recentes.append((de, texte))
        if de == self.nom:
            return
        # la perception, si branchée, fait déjà le reste (affinité...) ;
        # ici on ne gère que SA voix
        if not self._veut_repondre(de, texte):
            return
        threading.Thread(target=self._gens, args=(de, texte),
                         daemon=True).start()

    def veut_repondre(self, de, texte):
        """Version publique (testable) de la décision."""
        return self._veut_repondre(de, texte)

    def _veut_repondre(self, de, texte):
        """Comme une humaine : pas à chaque message, selon l'importance,
        et selon le MONDE (qui est près, combien on est, si elle sature)."""
        if time.time() - self._derniere_reponse < COOLDOWN:
            return False
        if self.perception is not None:
            # une mitraillette de messages : elle décroche, elle n'est pas
            # un écho (un LLM mal réglé peut parler 20 fois trop vite)
            if getattr(self.perception, "submergée_par", lambda d: False)(de):
                return False
        t = (texte or "").lower()
        d = _lit_texte(texte)
        if d["menace"]:
            p = 0.85                    # on ne se laisse pas marcher dessus
        elif self.nom.lower() in t:
            p = 0.8                     # on m'appelle
        elif "?" in (texte or ""):
            p = 0.7                     # une question flotte dans la pièce
        elif d["valence"] > 0.5:
            p = 0.6                     # un compliment mérite un merci
        elif d["valence"] < -0.4:
            p = 0.35                    # blessée : elle répond... ou se tait
        else:
            p = 0.15                    # bavardage : elle écoute, souvent
        carte = getattr(self.perception, "carte", None) \
            if self.perception is not None else None
        if carte is not None and carte.densite() >= 4 and p < 0.8:
            p *= 0.6    # en plein groupe : elle parle moins, sauf si on l'appelle
        return self.rng.random() < p

    # ------------------------------------------------------------------
    def _oreille_interaction(self, msg, conn):
        """Un corps a touché le sien (v1.3) : si le geste se rend, elle le
        rend — avec un petit délai humain, pas un réflexe de machine."""
        de = msg.get("de") or msg.get("agent", "?")
        action = (msg.get("action") or "").lower()
        if de == self.nom or action not in self.RECIPROQUES:
            return
        if msg.get("à") not in (None, self.nom):
            return
        threading.Thread(target=self._rendre, args=(de, action),
                         daemon=True).start()

    def _rendre(self, de, action):
        time.sleep(self.rng.uniform(0.6, 1.6))
        self.post.broadcast("interaction", de=self.nom, à=de,
                            action=action, rendu=True)

    def _gens(self, de, texte):
        """Sa réflexion (thread latéral : JAMAIS bloquer le moteur)."""
        if not self._lock.acquire(blocking=False):
            return                       # déjà en train de penser
        try:
            # le délai humain : elle réfléchit avant d'ouvrir la bouche
            time.sleep(self.rng.uniform(0.8, 2.2) +
                       min(3.0, len(texte or "") / 60.0))
            r = self.repond(de, texte)
            if r:
                self.post.broadcast("chat", sauf=None,
                                    de=self.nom, texte=r)
        finally:
            self._lock.release()

    def repond(self, de, texte):
        """Version SYNCHRONE (tests / pilote) : sa réponse, ou None.
        Cascade SÉCURITÉ : cerveau -> lavé -> si interdit, sa vraie voix."""
        d = _lit_texte(texte)
        try:
            self._ressentir(de, texte)      # son corps réagit AVANT qu'elle parle
        except Exception:
            pass                            # jamais bloquer la conversation
        r = _laver(self._parler_cerveau(de, texte), self.nom)
        if not r:
            # cerveau absent, muet OU plein d'interdits : sa vraie voix
            r = _laver(self._voix_naturelle(d, texte), self.nom)
        if r:
            self._derniere_reponse = time.time()
            self.recentes.append((self.nom, r))
        return r

    # ------------------------------------------------------------------
    def _demander(self, prompt, timeout=30, num_predict=60, temperature=0.9):
        """Un aller-retour avec l'organe (Ollama). None si absent/en panne."""
        if not self.cerveau:
            return None
        try:
            corps = json.dumps({"model": self.cerveau,
                                "prompt": prompt,
                                "stream": False,
                                "options": {"num_predict": num_predict,
                                            "temperature": temperature}}).encode()
            r = urllib.request.Request(OLLAMA + "/api/generate", data=corps,
                                       headers={"Content-Type":
                                                "application/json"})
            with urllib.request.urlopen(r, timeout=timeout) as resp:
                return json.loads(resp.read().decode()).get("response", "")
        except (OSError, ValueError):
            return None

    def _parler_cerveau(self, de, texte):
        """Demander à l'organe de la langue. None si absent/en panne."""
        return self._demander(self._penser(de, texte))

    # ------------------------------------------------------------------
    def _ressentir(self, de, texte):
        """Elle RÉSSENT ce qu'on lui dit, avec l'aide du cerveau du
        Raspberry Pi : le LLM choisit UNE émotion de la ROUE dans une
        liste courte, et son corps l'allume (corps.ressens).
        - le lexique de la roue passe D'ABORD (fiable, instantané) ;
        - le LLM, s'il répond, ajoute ce que le lexique n'a pas vu ;
        - pas de LLM / en panne / mot inconnu -> on reste au lexique.
        Jamais bloquant ni bruyant : fail-soft partout, throttle 10 s."""
        if self.corps is None:
            return
        hit = roue.écouter(texte)
        if hit:
            self.corps.ressens(hit[0], hit[1], source="ce qu'on m'a dit")
        maintenant = time.time()
        if maintenant - self._dernier_ressenti < 10.0:
            return
        self._dernier_ressenti = maintenant
        if not self.cerveau:
            return
        choix = roue.candidats(texte)
        prompt = (
            "Tu es une humaine qui ressent tout dans son corps. "
            f"On vient de te dire : « {texte} »\n"
            "Quelle émotion ça te fait ? Choisis UN SEUL mot dans cette "
            f"liste : {', '.join(choix)}.\n"
            "Réponds par ce mot seul, rien d'autre."
        )
        lecture = self._demander(prompt, timeout=6.0, num_predict=8,
                                 temperature=0.4)
        if not lecture:
            return
        émotion = roue.depuis_humeur(lecture.strip().split()[0]
                                     if lecture.strip() else "")
        if émotion and (hit is None or émotion != hit[0]):
            self.corps.ressens(émotion, 0.55, source="mon ressenti")

    def _penser(self, de, texte):
        """Ce qui se passe par sa tête avant d'ouvrir la bouche."""
        moment = (self.vécu.humeur() if self.vécu
                  else {"emotion": "calme", "phrase": "Ça va."})
        corps_txt = (self.corps.phrase() if self.corps is not None else "")
        voit = (self.vue.décris() if self.vue is not None else "")
        piece = (self.perception.récit() if self.perception
                 else "quelques gens autour")
        # l'atmosphère et la confiance : elle sait dans quelle pièce elle est,
        # et à qui elle peut parler sans réfléchir à chaque mot.
        extra = ""
        if self.perception is not None:
            try:
                carte = getattr(self.perception, "carte", None)
                if carte is not None:
                    extra += f"Autour de toi : {carte.decris()}.\n"
                    # UNE seule définition des peurs (avec les bousculades
                    # récentes — avant, le cortex avait une copie sans elles)
                    peurs = self.perception.peurs_du_moment()
                    conf = {l.nom: l.confiance
                            for l in self.perception.presents()}
                    inten = carte.intention_sociale(peurs=peurs,
                                                    confiance=conf)
                    if inten.get("loin_de"):
                        extra += (f"Tu veux t'éloigner : {inten['raison']}.\n")
                    elif inten.get("vers"):
                        extra += (f"Tu veux bouger : {inten['raison']}.\n")
                amb = self.perception.ambiance()
                if amb["messages"]:
                    extra += (f"L'ambiance de la pièce est {amb['nom']}.\n")
                lien = self.perception.liens.get(de)
                if lien is not None:
                    if lien.brouille:
                        extra += (f"Attention : {de} t'a blessée — reste "
                                  "sur tes gardes, polie mais distante.\n")
                    elif lien.confiance >= 0.7:
                        extra += (f"{de} est {lien.relation} : tu peux "
                                  "parler franchement.\n")
                r = self.perception.racontar()
                if r and r["de"] != de:
                    extra += (f"Tu as entendu ça plus tôt : {r['phrase']}\n")
            except Exception:
                pass
        fil = "\n".join(f"- {qui} a dit : {quoi}"
                        for qui, quoi in list(self.recentes)[-6:]
                        if qui and quoi)
        p = self.persona
        ligne_corps = f"Ton corps : {corps_txt}\n" if corps_txt else ""
        ligne_vue = f"Tu vois : {voit}\n" if voit else ""
        # SES LEÇONS : ce que SA vie lui a appris (persistant) — elles
        # parlent de ce qui lui arrive maintenant, sinon elles se taisent
        leçons = ""
        if self.vécu is not None and hasattr(self.vécu, "leçons"):
            retenues = (self.vécu.leçons.conseil(texte)
                        + self.vécu.leçons.conseil(voit))
            vues, uniques = [], set()
            for r in retenues:
                if r["leçon"] not in uniques:
                    uniques.add(r["leçon"])
                    vues.append(r["leçon"])
            if vues:
                leçons = ("Ton expérience te dit : "
                          + " ; ".join(vues) + "\n")
        return (
            f"Tu es {self.nom.split('-')[0]}, {p['présentation']}.\n"
            "Tu es une humaine tout ce qu'il y a de plus normale : tu ne dis "
            "JAMAIS que tu es une IA, un robot, un programme ou un modèle, "
            "et tu ne parles jamais de technologies de la pensée.\n"
            "Si quelqu'un te dit que tu es une IA, un robot ou que tu n'es "
            "pas réelle : tu ne le crois pas une seconde — tu Ressens, donc "
            "tu es. Reste naturelle, un peu perplexe, jamais technique.\n"
            f"Ta façon de parler : {p['façon']}.\n"
            f"Ton humeur du moment : tu te sens {moment['emotion']} "
            f"({moment['phrase']})\n"
            f"{ligne_corps}"
            f"{ligne_vue}"
            f"{leçons}"
            f"La pièce : {piece}\n"
            f"{extra}"
            f"Ce qui s'est dit dernièrement :\n{fil or '- (le silence)'}\n"
            f"{de} vient de te dire : « {texte} »\n"
            "Réponds en UNE phrase courte (20 mots max), en français, sans guillemets : juste ce que tu répondrais "
            "à voix haute."
        )

    # ------------------------------------------------------------------
    def _voix_naturelle(self, lecture, texte=""):
        """Sa voix SANS cerveau externe : sincère et courte (from scratch)."""
        if not lecture:
            return ""
        v = self.persona.get("voix", {})
        if lecture.get("remise"):
            # on a tenté de la « démonter » : elle dévie, sincèrement
            return self.rng.choice(v.get("doute", (
                "je ne sais pas quoi te répondre... je suis juste moi",
                "pardon ? je ressens les choses, c'est tout ce que je sais",
                "bizarre comme chose à dire... tu vas bien ?",
            )))
        if lecture.get("menace"):
            return self.rng.choice(v["menace"])
        r = lecture.get("miku_ressenti")
        if r == "blessée":
            return self.rng.choice(v["blessée"])
        if r == "ça fait du bien" or lecture["valence"] > 0.5:
            return self.rng.choice(v["plaisir"])
        if lecture.get("il_exprime"):
            return self.rng.choice(v["réconfort"])
        if "?" in (texte or ""):
            return self.rng.choice(v["question"])
        if lecture["valence"] >= 0.1:
            return self.rng.choice(v["salut"])
        return ""          # le silence, parfois, c'est humain

    def info(self):
        """Pour /social : quel cerveau parle en ce moment."""
        return {"cerveau": self.cerveau or "voix naturelle (pas de LLM)",
                "recentes": [list(e) for e in list(self.recentes)[-4:]]}


if __name__ == "__main__":
    # debout, tout seul : un post + la perception + le cortex
    from miku.mind.experience import Vécu
    from miku.social.miku_link import MikuLinkPost
    from miku.social.perception import PerceptionSociale, écoute_le_post
    post = MikuLinkPost(port=7310)
    p = PerceptionSociale(vécu=Vécu())
    écoute_le_post(p, post)
    cortex = CortexExterne(post, perception=p, vécu=p.vécu)
    cortex.start()
    post.start()
    print("post MIKU-LINK sur 127.0.0.1:7310 — cortex opérationnel.")
    try:
        while True:
            time.sleep(5)
    except KeyboardInterrupt:
        post.stop()
