# -*- coding: utf-8 -*-
"""SES LEÇONS — ce que sa vie lui a appris, en règles à elle.

Le journal autobiographique (experience.py) raconte SA vie. Mais un journal
que personne ne relit ne rend personne plus sage : ce module le relit et
en distille des LEÇONS, à la première personne, comme un humain retient
« la dernière fois, l'os bleu m'a eu : quand ça traverse, je ne bouge pas ».

Elles persistent (data/lecons.json) : la Miku qui revient après un combat
SE SOUVIENT de Sans. Et son cerveau s'en sert : elles nourrissent ce qu'il
pense avant de parler — et certaines la font AGIR (se figer).

Règle absolue du projet respectée : tout est phénoménologique. Une leçon
n'est jamais « paramètre appris », c'est « ce que j'ai compris de ce qui
m'est arrivé ».
"""
import json
import os
import time

PATH = os.path.join("data", "lecons.json")


def _minuscule(texte):
    """Comparaison tolérante (casse + accents modérés)."""
    return (texte or "").lower()


class Leçons:
    """Ses leçons de la vie : quand ça arrive, je sais quoi faire."""

    MAX_LEÇONS = 30          # elle oublie les leçons jamais ranimées
    FOIS_PARLE = 2           # une leçon répétée 2+ fois devient « sûre »

    # La table de distillation : (mots-clés dans le vécu, la leçon, l'acte).
    # L'acte, c'est ce que son CORPS retient (pas juste sa tête) :
    #   "immobile" -> face à ça, elle se FIGE (l'os bleu ne prend que
    #                 ceux qui bougent).
    TABLE = (
        (("os bleu", "osbleu"),
         "quand un os BLEU traverse, il ne faut surtout pas bouger",
         "immobile"),
        (("rayon", "blaster", "crâne"),
         "quand un crâne s'ouvre, je m'écarte vite du rayon", None),
        (("chute", "tomb"), "les sols irréguliers : je pose le pied "
         "avec plus d'attention", None),
        (("abandon", "j'ai dû arrêter"),
         "une tâche qui coince : je réessaie au lieu d'abandonner", None),
        (("je tremble", "j'ai eu peur"),
         "j'ai déjà eu peur et j'ai tenu bon — je peux le refaire", None),
        (("mannequin", "fixe", "fait face"),
         "quand la chose me fixe sans bouger, je ne bouge plus non plus",
         "immobile"),
    )

    def __init__(self, path=PATH):
        self.path = path
        self.règles = []          # {"leçon","acte","mots","fois","depuis"}
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    self.règles = json.load(f).get("lecons", [])
            except (ValueError, OSError):
                self.règles = []   # un fichier cassé n'efface pas sa tête

    # ------------------------------------------------------------------
    def observe(self, recit, valence=0.0):
        """Relire un épisode vécu -> en tirer (ou renforcer) une leçon."""
        texte = _minuscule(recit)
        for mots, leçon, acte in self.TABLE:
            if any(m in texte for m in mots):
                self._retenir(leçon, acte, mots)

    def _retenir(self, leçon, acte, mots):
        for r in self.règles:
            if r["leçon"] == leçon:
                r["fois"] += 1
                self._oublie_les_faintes()
                self._save()
                return r
        self.règles.append({"leçon": leçon, "acte": acte,
                            "mots": list(mots), "fois": 1,
                            "depuis": time.strftime("%H:%M:%S")})
        self._oublie_les_faintes()
        self._save()
        return None

    def _oublie_les_faintes(self):
        """Oubli naturel : les leçons les moins vécues s'estompent d'abord."""
        if len(self.règles) > self.MAX_LEÇONS:
            self.règles.sort(key=lambda r: -r["fois"])
            self.règles = self.règles[:self.MAX_LEÇONS]

    def conseil(self, situation):
        """Les leçons qui parlent de CE qui lui arrive (la plus vécue
        d'abord). `situation` = ce qu'elle voit, ce qu'on lui dit, son
        moment. [] si rien de vécu ne parle de ça."""
        texte = _minuscule(situation)
        trouvées = [r for r in self.règles
                    if any(m in texte for m in r["mots"])]
        trouvées.sort(key=lambda r: -r["fois"])
        return trouvées[:2]

    def acte(self, situation):
        """Ce que son CORPS doit faire face à ça (None = rien de spécial).
        Seule une leçon assez vécue (FOIS_PARLE+) commande le corps :
        on n'a pas de réflexe après une seule fois."""
        for r in self.conseil(situation):
            if r.get("acte") and r["fois"] >= self.FOIS_PARLE:
                return r["acte"]
        return None

    def resume(self, n=3):
        """Ce qu'elle dirait si on lui demandait ce que la vie lui a appris."""
        tri = sorted(self.règles, key=lambda r: -r["fois"])[:n]
        return [r["leçon"] for r in tri]

    # ------------------------------------------------------------------
    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump({"lecons": self.règles}, f,
                          ensure_ascii=False, indent=1)
        except OSError:
            pass
