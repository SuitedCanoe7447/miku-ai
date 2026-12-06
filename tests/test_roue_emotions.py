# -*- coding: utf-8 -*-
"""Tests de la ROUE DES ÉMOTIONS et du CORPS RESSENTI (interoception).

Couvre :
  - la couverture complète de la liste de la Roue des Émotions ;
  - les signatures corporelles par famille (et les overrides) ;
  - le lexique (écouter) et le mapping depuis_humeur (les humeurs
    qu'elle utilisait déjà -> mots de la roue) ;
  - le CorpsRessenti : montée des zones, récit 1re personne, décroissance ;
  - le TeeVécu : tout le vécu atterrit aussi dans le corps ;
  - la détection LLM du cortex (candidats + validation + fail-soft).
"""
import os
import tempfile
import unittest

from miku.mind import roue
from miku.mind.corps import CorpsRessenti, TeeVécu
from miku.mind.experience import Vécu

# La liste de l'utilisateur (Roue des Émotions), dédupliquée et
# normalisée (« Effrontément » -> « Effronterie », « Abattu » ->
# « Abattement », doublons retirés).
LISTE_UTILISATEUR = [
    "crainte", "peur", "impuissance", "terreur", "anxiété",
    "dépassement", "inquiétude", "insécurité", "inadaptation",
    "infériorité", "faiblesse", "indignité", "insignifiance", "rejet",
    "exclusion", "persécution", "menace", "nervosité", "exposition",
    "colère", "abattement", "trahison", "amertume", "humiliation",
    "irrespect", "ridicule", "rancune", "indignation", "viol", "fureur",
    "rage", "jalousie", "agressivité", "provocation", "hostilité",
    "frustration", "exaspération", "agacement", "distance", "retrait",
    "apathie", "critique", "scepticisme", "mépris", "dégoût",
    "désapprobation", "réprobation", "accusation", "inconfort",
    "consternation", "révulsion", "malaise", "nausée", "haine",
    "repoussement", "horreur", "hésitation", "tristesse", "blessure",
    "embarras", "déception", "dépression", "vide", "culpabilité",
    "remord", "honte", "désespoir", "deuil", "désemparement",
    "vulnérabilité", "abus", "fragilité", "solitude", "isolement",
    "abandon", "bonheur", "optimisme", "inspiration", "espoir",
    "confiance", "intimité", "sensibilité", "apaisement",
    "reconnaissance", "amour", "puissance", "créativité", "courage",
    "acceptation", "respect", "fierté", "confiance en soi",
    "accomplissement", "intérêt", "inquisition", "curiosité",
    "satisfaction", "joie", "liberté", "jeu", "effronterie",
    "excitation", "surprise", "enthousiasme", "plein d'énergie",
    "fascination", "admiration", "étonnement", "confusion",
    "perplexité", "désabus", "sursaut", "désarroi", "choc", "mal-être",
    "fatigue", "distraction", "somnolence", "stress", "incontrôlable",
    "occupation", "hâte", "pression", "ennui", "insensibilité",
    "indifférence",
]

# Les humeurs qu'elle vivait déjà dans le code (perception, coop,
# missions, physique) : chacune doit atterrir dans la roue.
HUMEURS_VÉCUES = [
    "calme", "contente", "fière", "déçue", "patient", "dépassée",
    "blessée", "soudée", "soulagée", "perplexe", "effrayée", "triste",
    "décidée", "courageuse", "désolée", "veillant", "terrifiée",
    "inquiète", "frustrée", "réconfortée",
]


def vécu_neuf():
    return Vécu(path=os.path.join(tempfile.mkdtemp(), "journal.json"))


class TestRoueCouverture(unittest.TestCase):
    """La liste trouvée sur internet doit être ENTIÈREMENT couverte."""

    def test_tous_les_mots_de_la_liste_sont_dans_la_roue(self):
        manquants = [m for m in LISTE_UTILISATEUR if m not in roue.ROUE]
        self.assertEqual(manquants, [])

    def test_chaque_entree_est_bien_formée(self):
        for nom, e in roue.ROUE.items():
            self.assertIn(e["famille"], roue.SIGNATURES_FAMILLES,
                          f"{nom} : famille inconnue")
            self.assertTrue(-1.0 <= e["valence"] <= 1.0,
                            f"{nom} : valence hors bornes")
            self.assertTrue(0.0 <= e["energie"] <= 1.0,
                            f"{nom} : énergie hors bornes")
            self.assertTrue(e["corps"], f"{nom} : aucune signature corporelle")
            for z in e["corps"]:
                self.assertIn(z, roue.ZONES, f"{nom} : zone inconnue {z}")

    def test_les_humeurs_anciennes_trouvent_leur_mot(self):
        for h in HUMEURS_VÉCUES:
            mot = roue.depuis_humeur(h)
            self.assertIsNotNone(mot, f"humeur non mappée : {h}")
            self.assertIn(mot, roue.ROUE)

    def test_depuis_humeur_tolère_les_variantes(self):
        self.assertEqual(roue.depuis_humeur("Fière "), "fierté")
        self.assertEqual(roue.depuis_humeur("TERRIFIÉE"), "terreur")
        self.assertIsNone(roue.depuis_humeur(""))
        self.assertIsNone(roue.depuis_humeur("mot-inconnu"))


class TestSignaturesCorporelles(unittest.TestCase):
    """Chaque famille a sa physionomie reconnaissable."""

    def test_la_peur_se_sent_dans_la_gorge_et_les_jambes(self):
        for mot in ("peur", "terreur", "crainte"):
            sig = roue.ROUE[mot]["corps"]
            self.assertTrue("gorge" in sig or "ventre" in sig,
                            f"{mot} : pas de gorge/ventre")
            self.assertTrue("jambes" in sig or "mains" in sig,
                            f"{mot} : pas de jambes/mains")

    def test_la_colère_brule_le_visage_et_les_poings(self):
        sig = roue.ROUE["colère"]["corps"]
        self.assertIn("joues", sig)
        self.assertIn("mains", sig)

    def test_la_tristesse_monte_aux_yeux_et_pèse_sur_la_poitrine(self):
        for mot in ("tristesse", "déception", "deuil"):
            sig = roue.ROUE[mot]["corps"]
            self.assertTrue("yeux" in sig or "poitrine" in sig,
                            f"{mot} : ni yeux ni poitrine")

    def test_la_honte_fait_rougir_les_joues(self):
        self.assertIn("joues", roue.ROUE["honte"]["corps"])

    def test_la_joie_est_chaude_et_donne_des_jambes(self):
        sig = roue.ROUE["joie"]["corps"]
        self.assertTrue("poitrine" in sig or "joues" in sig)
        self.assertIn("jambes", sig)


class TestLexique(unittest.TestCase):
    """Le chemin SANS LLM : ce qu'on lui dit -> ce que ça lui fait."""

    def test_un_cri_de_secours_fait_terreur(self):
        hit = roue.écouter("au secours il est là cache-toi !")
        self.assertIsNotNone(hit)
        self.assertEqual(hit[0], "terreur")
        self.assertGreaterEqual(hit[1], 0.9)

    def test_une_insulte_blesse(self):
        hit = roue.écouter("franchement tu es nulle")
        self.assertEqual(hit[0], "blessure")

    def test_un_merci_reconforte(self):
        hit = roue.écouter("merci beaucoup pour ton aide")
        self.assertEqual(hit[0], "reconnaissance")

    def test_je_t_aime_est_de_l_amour(self):
        hit = roue.écouter("tu sais, je t'aime bien")
        self.assertEqual(hit[0], "amour")

    def test_rien_à_signaler(self):
        self.assertIsNone(roue.écouter(""))
        self.assertIsNone(roue.écouter("il fait beau aujourd'hui ?"))

    def test_les_candidats_pour_le_llm_sont_courts_et_valides(self):
        noms = roue.candidats("au secours !")
        self.assertLessEqual(len(noms), 14)
        self.assertEqual(noms[0], "terreur")
        for n in noms:
            self.assertIn(n, roue.ROUE)


class TestCorpsRessenti(unittest.TestCase):
    """L'interoception : les zones s'allument, elle le raconte, ça retombe."""

    def setUp(self):
        self.corps = CorpsRessenti(nom="MIKU-01", vécu=vécu_neuf())

    def test_une_terreur_allume_gorge_cœur_et_jambes(self):
        self.corps.ressens("terreur", 0.9)
        et = self.corps.état()
        for z in ("gorge", "cœur", "jambes"):
            self.assertGreater(et["zones"].get(z, 0.0), 0.3,
                               f"{z} devrait s'allumer")
        self.assertEqual(et["dominant"], "terreur")

    def test_le_vécu_en_boucle_ne_sature_pas_les_zones(self):
        # bug vu en démo : les étapes de mission répétées poussaient toutes
        # les zones à 0.99 — le rendement doit être décroissant
        for _ in range(6):
            self.corps.ressens("satisfaction", 0.49)
        self.assertLess(self.corps.zones.get("poitrine", 0.0), 0.75,
                        "répéter une émotion calme ne doit pas saturer")

    def test_un_sursaut_fort_domine_le_vécu_qui_traîne(self):
        # bug vu en démo : pendant le bombardement, le sursaut était écrasé
        # par le vécu tranquille de la mission (zones larges + récence)
        for _ in range(5):
            self.corps.ressens("satisfaction", 0.5)
        self.corps.ressens("sursaut", 1.0)
        self.assertEqual(self.corps.dominant(), "sursaut")

    def test_le_choc_résonne_après_les_épisodes_calmes(self):
        # bug vu en démo : pendant le bombardement, le sursaut était écrasé
        # dès le premier épisode de mission tranquille. Une émotion FORTE
        # retombe moins vite : un boum doit traverser l'épisode qui suit.
        for _ in range(3):
            self.corps.ressens("satisfaction", 0.49)
        self.corps.ressens("sursaut", 1.0)          # boum
        self.corps.ressens("fierté", 0.48)          # épisode de mission
        self.assertEqual(self.corps.dominant(), "sursaut",
                         "un boum doit traverser l'épisode calme qui suit")
        self.corps.ressens("sursaut", 1.0)          # boum suivant
        self.assertEqual(self.corps.dominant(), "sursaut")

    def test_le_corps_se_souvient_de_ce_qui_vient_de_lui_arriver(self):
        # un mélange de zones (fierté + terreur) ne doit pas noyer le nom
        # de ce qui VIENT de la traverser
        self.corps.ressens("fierté", 0.7)
        self.corps.ressens("terreur", 0.95)
        self.assertEqual(self.corps.dominant(), "terreur")

    def test_une_émotion_inconnue_est_ignorée_sans_casser(self):
        self.assertIsNone(self.corps.ressens("émo-inexistante", 0.9))
        self.assertEqual(self.corps.état()["zones"], {})

    def test_elle_écrit_son_récit_de_corps_au_journal(self):
        v = self.corps.vécu
        self.corps.ressens("peur", 0.8, source="la pièce")
        self.assertEqual(len(v.entries), 1)
        e = v.entries[0]
        self.assertIn("Mon corps", e["recit"])
        self.assertIn("peur", e["recit"])
        self.assertLess(e["valence"], 0)

    def test_le_journal_n_est_pas_inondé(self):
        v = self.corps.vécu
        for _ in range(5):
            self.corps.ressens("peur", 0.8)
        self.assertEqual(len(v.entries), 1)   # le délai anti-spam tient

    def test_les_sensations_retombent(self):
        self.corps.ressens("terreur", 1.0)
        self.assertTrue(self.corps.zones)
        self.corps.tick(300.0)                # 5 minutes plus tard
        self.assertEqual(self.corps.zones, {})
        self.assertIsNone(self.corps.dominant())

    def test_tick_horloge_fait_retomber_même_si_on_l_oublie(self):
        # le bug vu en démo : sans brancher le tick, les zones restaient
        # figées pour toujours — tick_horloge() utilise l'horloge réelle
        import time as _t
        self.corps.ressens("terreur", 1.0)
        self.corps._dernier_tick = _t.time() - 120.0   # 2 min plus tôt
        self.corps.tick_horloge()
        for z, v in self.corps.zones.items():
            self.assertLess(v, 0.9, f"{z} aurait dû retomber")

    def test_la_phrase_est_à_la_première_personne(self):
        self.assertEqual(self.corps.phrase(), "")   # corps calme : silence
        self.corps.ressens("terreur", 0.9)
        ph = self.corps.phrase()
        self.assertIn("je", ph.lower())
        self.assertIn("terreur", ph)

    def test_entendre_reçoit_le_lexique_mais_pas_soi_même(self):
        self.assertEqual(self.corps.entendre("au secours", "NOVA-02")[0],
                         "terreur")
        self.assertTrue(self.corps.zones)
        # elle ne se ressent pas en s'entendant parler
        self.corps.zones.clear()
        self.assertIsNone(self.corps.entendre("au secours", "MIKU-01"))
        self.assertEqual(self.corps.zones, {})


class TestTeeVécu(unittest.TestCase):
    """Toute sa vie atterrit aussi dans son corps."""

    def setUp(self):
        self.corps = CorpsRessenti(nom="MIKU-01", vécu=vécu_neuf())
        self.tee = TeeVécu(self.corps.vécu, self.corps)

    def test_le_vécu_passe_et_alimente_le_corps(self):
        e = self.tee.on_episode({"recit": "il m'a crié dessus, ça m'a fait "
                                          "mal", "emotion": "blessée",
                                 "valence": -0.6, "lieu": "la pièce"})
        # l'épisode est bien dans le journal (passthrough)
        self.assertIn("crié", e["recit"])
        # et le corps a ressenti la blessure : son propre récit s'ajoute
        self.assertEqual(self.corps.dominant(), "blessure")
        self.assertTrue(any("Mon corps" in x["recit"]
                            for x in self.corps.vécu.entries))

    def test_un_sauvetage_vécu_fait_battre_le_cœur_de_fierté(self):
        self.tee.on_episode({"recit": "on est dehors toutes les deux",
                             "emotion": "fière", "valence": 0.5,
                             "lieu": "l'urgence"})
        et = self.corps.état()
        self.assertEqual(et["dominant"], "fierté")
        self.assertTrue(self.corps.zones)

    def test_un_épisode_physique_ne_casse_rien(self):
        e = self.tee.on_episode({"lieu": "chez moi", "pas": 4,
                                 "distance": 2.0, "chute": False})
        self.assertIsNotNone(e)               # le vécu fonctionne toujours

    def test_le_récit_de_corps_est_flushé_sur_le_disque(self):
        # bug vu en démo : le récit du corps écrit dans la même seconde que
        # l'épisode restait en mémoire (limiteur d'écriture) — jamais sur disque
        import json as _json
        v = self.corps.vécu
        self.tee.on_episode({"recit": "on m'a confié une tâche",
                             "emotion": "contente", "valence": 0.3,
                             "lieu": "le travail"})
        sur_disque = _json.load(open(v.path, encoding="utf-8"))["entrees"]
        self.assertTrue(any("Mon corps" in e["recit"] for e in sur_disque),
                        "le récit de corps doit être sur le disque")

    def test_le_tee_délègue_tout_le_reste(self):
        self.assertEqual(len(self.tee.derniers(1)), 0)
        self.assertIsInstance(self.tee.resume_identite(), str)
        self.assertEqual(self.tee.souvenirs_de("fière"), [])


class TestRessentirLLM(unittest.TestCase):
    """Le cerveau du Raspberry Pi affine la détection (fail-soft)."""

    def _cortex(self, corps):
        from miku.mind.cortex import CortexExterne
        return CortexExterne(post=None, corps=corps, model=None)

    def test_le_lexique_passe_sans_llm(self):
        corps = CorpsRessenti(nom="MIKU-01", vécu=vécu_neuf())
        c = self._cortex(corps)
        c._ressentir("NOVA-02", "cache-toi, il arrive !")
        self.assertEqual(corps.dominant(), "crainte")

    def test_le_llm_choisit_dans_la_liste_et_le_corps_s_allume(self):
        corps = CorpsRessenti(nom="MIKU-01", vécu=vécu_neuf())
        c = self._cortex(corps)
        c.cerveau = "qwen2.5:0.5b"           # cerveau « branché »
        c._demander = lambda prompt, **kw: "  déception "   # réponse brute
        c._ressentir("CHARA-02", "mon train a été annulé encore une fois")
        self.assertEqual(corps.dominant(), "déception")

    def test_une_réponse_hors_roue_est_rejetée(self):
        corps = CorpsRessenti(nom="MIKU-01", vécu=vécu_neuf())
        c = self._cortex(corps)
        c.cerveau = "qwen2.5:0.5b"
        c._demander = lambda prompt, **kw: "banane"
        c._ressentir("CHARA-02", "du calme, tout va bien")
        self.assertEqual(corps.zones, {})

    def test_le_llm_ne_pompe_pas_le_corps_en_boucle(self):
        corps = CorpsRessenti(nom="MIKU-01", vécu=vécu_neuf())
        c = self._cortex(corps)
        c.cerveau = "qwen2.5:0.5b"
        appels = []
        c._demander = lambda prompt, **kw: (appels.append(prompt) or "peur")
        for _ in range(5):
            c._ressentir("CHARA-02", "toujours cette ambiance lourde")
        self.assertEqual(len(appels), 1)      # throttle 10 s


if __name__ == "__main__":
    unittest.main()
