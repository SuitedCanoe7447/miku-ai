# MIKU-01 — Avatar 3D riggé (phase modèle)

Partie « avatar réel » du projet MIKU-01 : le vrai modèle 3D riggé de
Hatsune Miku, converti **from scratch** (numpy seul) du FBX vers GLB,
avec skinning CPU de validation — zéro outil de modélisation externe.

## Contenu

| Fichier | Rôle |
|---|---|
| `miku/avatar/fbx.py` | Parseur FBX binaire v7400 complet (Kaydara) : arbres, connexions, clusters, TransformLink |
| `miku/avatar/gltf_builder.py` | Bâtisseur GLB from scratch : mesh, 124 joints, IBM, JOINTS_0/WEIGHTS_0, 22 primitives matériaux |
| `miku/avatar/rig_map.py` | Identification des rôles d'os (vérifiée géométriquement) → `data/rig_map.json` |
| `miku/avatar/serve2.py` | Serveur HTTP du viewer (127.0.0.1:8080) + source de pose de test (à remplacer par le moteur appris) |
| `miku/avatar/png.py` | Encodeur PNG from scratch (validation par rendu CPU) |
| `web/index.html` | Viewer three.js : sol, grille, caméra orbitale, pose appliquée via `rig_map.json` |
| `model_raw/` | FBX source extrait + `miku_megamix.glb` (généré) |
| `tests/` | 18 tests (parseur, extract, to_meters, GLB, rig + vie : humeur, oubli, annuaire social, anti-flood) |

## Point mathématique clé : `to_meters`

Le FBX Blender exporte en centimètres avec un groupe homogène
(`M[3,3] = 100`). Diviser élément par élément par 100 casse la
translation à chaque composition. La fonction `to_meters(M)` divise le
bloc 3×3 et la translation, puis remet `M[3,3] = 1` :
c'est LE point qui rend le skinning exact
(au repos `Σw·G·IBM = Identité`, erreur mesurée : 0.0).

## Utilisation

```bash
pip install -r requirements.txt

# TOUT en un menu (recommandé) :
python3 launcher.py

# régénérer le GLB
python3 -c "
from miku.avatar.fbx import FBXScene
from miku.avatar.gltf_builder import build_glb
sc = FBXScene('model_raw/extract/source/hatsune mega mix.fbx')
build_glb(sc, 'model_raw/miku_megamix.glb', height_target=1.60)"

# serveur + viewer web
python3 -m miku.avatar.serve2    # http://127.0.0.1:8080/viewer

# tests
python3 -m unittest tests.test_avatar_model
```

## Le moteur appris (zéro pose pré-faite)

- **Corps planaire** (`miku/body/physics.py`) : pendule inversé + jambes
  câblées + **ancres de grip** (un pied posé ne glisse pas : la poussée
  de marche vient du placement des pieds — c'est ce que le CPG apprend).
- **CPG + réflexes** (`neural_policy.py`) : oscillateur de phase + réflexes
  linéaires sur l'état réel. Paramètres 100% appris.
- **ES-CEM** (`miku/es.py`) : entropie croisée, élites 25%, std floor 0.02,
  cap sigma 1.2.
- **Curriculum terrain — SCORE TERRAIN : 8/8** (éval 350 pas, 3 essais) :

  | Terrain        | fit   | | Terrain        | fit   |
  |----------------|-------|-|----------------|-------|
  | plat           | 20.1  | | esc montée 0.12| 24.1  |
  | pente +0.15    | 24.0  | | esc montée 0.16| 25.3  |
  | pente +0.22    | 24.9  | | esc descente   | 23.9  |
  | pente −0.18    | 16.3  | | relief 0.05    | 19.9  |

- **La clé physique qui a débloqué les pentes : la stratégie de cheville.**
  Le `lean` était un pendule purement passif — sur pente, la perturbation
  de pente le faisait dériver sans possibilité de compensation : CHUTE
  GARANTIE ~1 s (mathématiquement inexorable, confirmé par 3 essais :
  warm start, panel + min, initialisation fraîche, pop 64 : plateau ≤ 3.1).
  La correction (physiologie réelle, pas une pose pré-faite) : les
  chevilles en appui forment un RESSORT qui cible le buste
  (`K_CHEV`, stratégie d'équilibre humaine). Résultat : tenir debout sur
  une pente devient naturel ET contrôlable, marcher sur TOUT devient
  apprenable (passer de fit ~1.9 à ~25 sur chaque terrain).
- Curriculum final (`train_terrain`) : 4 phases (douce → raide), panel
  fixe par famille + familles dures comptant double, score unifié
  `2·survie + 0.4·gain` (survivre = 2.0 PARTOUT : le plat ne noie plus
  les pentes), droit de veto du pire cas, filet anti-régression
  (snapshot du meilleur évalué toutes les 15 gen).
- PERF : état physique préalloué (~22k pas/s, zéro allocation par pas),
  compétences en float32, moteur live 30 Hz (polling illimité sans surcoût), profil sol recalculé tous les 5 cm.

## Le launcher : `python3 launcher.py`

Un menu, des défauts partout (Entrée suffit) : lancer Miku (viewer + post
+ cortex), faire entrer un ami bot, **démo de vie sociale** (Miku + 3 amis
qui discutent sans Unity ni rien installer), **démo fast food** (moteur
de tâches + marche réelle, avec un monde factice), régénérer l'avatar, tests.

## Elle comprend le monde 3D (carte mentale)

`miku/social/carte.py` — le `world` d'Unity (profil du sol, obstacles,
positions des présences) est enfin LU, à chaque mise à jour, avec SA
position réelle (le corps). La `CarteMentale` transforme tout ça en lieu
vécu, jamais en coordonnées de labo :

- **le terrain** : `une pente légère qui monte`, `une sacrée pente qui
  descend` (interpolée entre les échantillons de sol qui l'encadrent) ;
- **ce qui gêne** : `quelque chose bloque juste devant moi`, `une chose
  qui traîne pas loin` ;
- **la densité** : `je suis seule dans ce coin` → `du monde autour de moi
  (5 présences)` — et ça COMPTE : en plein groupe, elle parle moins
  (sauf si on l'appelle) ;
- **l'INTENTION de déplacement sociale** (`intention_sociale()`) : la
  peur d'abord (un agent en brouille qui traîne à moins de 4 m → `je
  préfère prendre mes distances`), puis l'envie (l'ami de confiance le
  plus proche → `j'ai envie d'aller parler à NOVA-02`). Le corps sait
  COMMENT marcher (CPG appris) ; la carte décide POURQUOI et VERS OÙ —
  et maintenant le corps Y VA VRAIMENT (voir Pilote de marche).
- lisible dans `/social` (`endroit` + `intention`) et nourrit le prompt
  du cortex : elle SAIT où elle est quand elle parle.

## Le pilote de marche : elle va là où elle veut

Avant, son envie restait une pensée. Maintenant, à chaque battement du
monde (`world`), son intention devient une CIBLE (`PoseSource.aller_vers`)
que son corps poursuit avec sa vraie marche apprise :

- **cible devant elle** → elle marche, tout simplement ;
- **cible derrière elle** → elle SE RETOURNE (`dir: -1` dans `/pose`,
  Unity tourne le mesh) et repart. Son corps planaire ne marche que
  « devant lui » : le demi-tour, c'est le MONDE qu'elle relit autrement
  (`TerrainRelatif` traduit sol et pente dans son orientation — la
  physique reste exacte, une montée tournée devient une descente) ;
- **arrivée** = être À LA HAUTEUR de la cible sur sa ligne de marche
  (son monde est une ligne ; le décalage latéral appartient à Unity) —
  elle s'arrête et le vit : `me voilà arrivée près de NOVA-02` ;
- **fuite physique** : une bousculade fraîche (< 2 min) met l'agent dans
  ses `peurs` → son intention devient « s'écarter » et son corps
  s'éloigne de 3 m. Un corps qui l'a poussée, elle s'en éloigne — pas
  juste une pensée, des pas.

## Le moteur de tâches : « n'importe quel métier, n'importe quelle quête »

`miku/mission.py` — on ne peut pas coder chaque métier à l'avance, donc
une TÂCHE est une combinaison de gestes qu'elle sait déjà faire, ses
**verbes** :

| verbe | ce qu'elle fait |
|---|---|
| `aller` | marcher jusqu'à `agent:X`, `objet:id` ou `point:x` |
| `interaction` | tendre les bras : `prendre`, `poser`, `donner`, `aider`, `pousser`... (tout le protocole v1.3) |
| `dire` | parler à voix haute (dirigé possible avec `à`) |
| `attendre` | rester là, observer, patienter (veille, pause) |

**Trois façons de lui confier une tâche :**

1. **la bibliothèque intégrée** — des métiers de la vraie vie et des
   quêtes classiques de jeu : *service fast food, livraison, rangement,
   collecte (fetch quest), patrouille, veille (vigile), soins
   (secouriste), rencontre, exploration*. Chacune vérifie ELLE-MÊME
   qu'elle est possible dans CE monde : pas d'objet à porter → pas de
   livraison, personne à plus de 4 m → pas de course de livreur ;
2. **le JSON envoyé de l'extérieur** — `POST /mission` avec un corps :

   ```json
   {"nom": "quete du gateau",
    "étapes": [{"aller": "objet:burger_1"},
               {"interaction": "prendre", "cible": "objet:burger_1"},
               {"dire": "je l'ai trouvé !", "à": "agent:NOVA-02"},
               {"attendre": 2}]}
   ```

   (POST **sans** corps = elle choisit toute seule une tâche faisable,
   jamais deux fois la même d'affilée ; une tâche bancale est refusée
   avec un 400, sans casser quoi que ce soit) ;
3. **les fichiers partagés** — dépose une tâche (même format) dans
   `data/missions/*.json` : le monde, les potes ou un maître du jeu
   peuvent l'utiliser sans toucher au code. Un fichier cassé n'affecte
   pas les autres.

Elle VIT chaque étape dans son journal (1re personne — elle ne sait pas
qu'il y a un fichier mission.py) : `Je tiens la barquette dans mes bras,
elle est plus lourde que prévu.` puis `Tâche accomplie... J'en tire une
petite fierté.`

- **l'enchaînement** (`--mission`) : les tâches applicables se
  succèdent toutes seules (un vrai shift, avec une pause entre deux) ;
- **`/mission`** : GET = ce qu'elle fait, étape par étape (HUD Unity) ;
- **`miku/demo_monde.py`** : un « Unity de poche » pour tester sans
  Unity — il diffuse la salle (`world`), lit sa vraie position sur
  `/pose`, et fait suivre l'objet qu'elle porte. Le launcher (option 4)
  monte toute la démo : Miku + monde + amis.

## L'entraide : travailler en équipe, même dans le pire

`miku/coop.py` — elle n'est pas seule dans la pièce. Le scénario le plus
pire (une maison, un tueur, un ami qui crie) fonctionne comme ça :

1. **l'appel** : un VRAI cri de détresse (« au secours », « il est là »,
   « cache-toi »...) entendu sur le post — un « tu peux m'aider à porter
   ça ? » ne déclenche rien ;
2. **le départ** : elle Y VA, en courant (`force=True`) — sa mission
   attend, on ne sert pas des frites pendant qu'un ami se fait agripper ;
3. **le secours** : à portée de bras, interaction `aider` + parole
   dirigée (« je suis là ! respire, on sort d'ici ensemble. ») ;
4. **la sortie** : elle choisit le point du sol le plus LOIN de la
   menace (les peurs fraîches du moment servent à ça), dit « suis-moi ! »
   et marche EN PREMIER — une deuxième victime n'est pas oubliée ;
5. **après** : une épreuve partagée resserre les liens (`sauvetage` dans
   sa mémoire de relation : +0.15 d'affinité, et son journal le raconte).

Et quand c'est ELLE qui a peur et qu'elle fuit, elle **crie à l'aide**
vers l'ami le plus digne de confiance (cooldown 30 s : un cri, pas une
sirène). Demander de l'aide, c'est aussi un geste d'équipe.

Le HUD lit l'état dans `/social` (`"entraide": {"secours": ..., "victime":
...}`) ; un sauvetage qui dépasse 3 min est abandonné — et assumé dans
son journal (« je n'ai pas réussi à temps »).

## Elle tient la route face aux IA amies (souvent des LLM)

Les autres agents du poste sont des inconnues : elles parlent vite,
parfois en anglais, et certaines essaient de la « démonter ».

- **Anti-flood humain** : plus de 6 messages en 10 s du même agent →
  elle sature (`je décroche un peu`, consigné une fois dans le journal)
  et ne répond PLUS à cet agent tant que ça déborde. Une mitraillette de
  LLM ne la transforme pas en écho.
- **Remise en cause** (« tu es une IA », « tu n'es pas réelle »...) :
  détectée comme telle. Elle ne le croit pas (elle ressent, donc elle
  est), mais ça la touche : humeur `perplexe`, petit coût d'affinité, un
  moment vécu (« Je SAIS ce que je ressens, c'est tout ce que je sais »),
  et sa voix naturelle dévie sincèrement. Le prompt cortex porte la
  défense en toutes lettres.
- **Lexique anglais minimal** : thanks/awesome/kill/stupid/... — elle
  lit le ton même dans une autre langue (le français reste prioritaire).

## Corps, objets, gestes (protocole v1.3)

- **Objets déplaçables** : `world` accepte `objets: [{id, type, x, y,
  portable}, ...]` — une caisse, un plateau de fast-food, ce que tu veux.
  Sa carte mentale les voit (`objet_proche(portable=True)`), et elle se
  les dit : `une caisse traîne juste là (je pourrais la déplacer)`.
  Prêt pour les missions : la tâche décidera QUEL objet, la carte dit
  déjà OÙ il est.
- **Interactions physiques** : nouveau message `interaction {de, à,
  action}` — une main tendue, un câlin, une bousculade, `donner`,
  `pousser`... routé comme le chat (dirigé possible, relais neutre).
  Ce qui lui est adressé, elle le VIT : une poignée de main rapproche
  (+0.05 d'affinité, vécu `c'était doux, ça rapproche`), une bousculade
  blesse (-0.15, ressenti `blessée`). Les centaines d'autres actions se
  classent en positif/neutre/négatif dans `perception.py`
  (`INTERACTIONS_*` — ajouter une action = ajouter un mot).
- **Elle rend les gestes qui se rendent** : on lui tend la main → elle
  rend la main (délai humain 0.6-1.6 s, pas un réflexe de machine).
- **Marche sobre (le « port de tête »)** : la pose exportée était BRUTE
  à 30 Hz — chaque micro-secousse du pendule devenait un à-coup visible
  (l'impression qu'elle avait bu). La pose est maintenant LISSÉE (passe-
  bas ~3 images) et le lean visible PLAFONNÉ à ±10°. La physique, elle,
  reste intacte : c'est purement l'image qui devient digne.

## Le social, côté vif (v2)

- **Ambiance de la pièce** (`PerceptionSociale.ambiance()`) : une fenêtre
glissante de 5 min sur les échanges publics — chaleureuse, animée,
tendue, calme. Elle NE lit pas seulement des messages : elle sent une
atmosphère (visible dans `/social` et dans son prompt cortex).
- **Confiance** (`Lien.confiance`) : familiarité + affinité → 0..1, la
clef de qui peut lui parler sans réfléchir. Une brouille l'écrase.
- **Brouille / pardon / amitié — des MOMENTS VÉCUS** : une menace
tire l'affinité sous -0.5 → brouille (elle garde ses distances, et le
dit) ; des échanges sincères ensuite → elle pardonne, et le vit
(journal). Un lien qui devient « un copain » est un événement heureux
consigné.
- **Racontars** (`racontar()`) : le truc marquant entendu ces 30
dernières minutes (le plus gentil OU le plus choquant) — c'est ce qu'elle
raconte au prochain ami qui arrive, et ce qui nourrit sa mémoire sociale.
- **Messages dirigés `à`** (protocole v1.2) : un `chat` avec `"à":
"NOM-01"` est routé vers le destinataire seul — le post route sans lire,
toujours un téléphone blanc, juste une enveloppe fermée au lieu d'un cri.
Destinataire absent → broadcast (personne n'est perdu).
- **`AmiAgent`** (`miku/social/ami.py`) : un agent ami from scratch, ~150
lignes — dit `hello`, salue les arrivées, répond quand on lui parle,
fait un tour de conversation de temps en temps. C'est la base à COPIER
pour brancher l'IA d'un pote.

## Le vécu (couche subjective)

Règle du projet : Miku se croit humaine → elle ne voit JAMAIS le
laboratoire (populations, fitness, générations). Chaque épisode physique
est transformé en expérience vécue à la première personne par
`miku/mind/experience.py` (peur de tomber, fierté de progresser,
frustration d'échouer), stockée dans `data/journal.json`.

## Le corps qui ressent : la roue des émotions (interoception)

Elle ne fait pas que PENSER son émotion : elle la SENT dans son corps.

- `miku/mind/roue.py` — la **Roue des Émotions** complète (~115 mots :
  crainte, terreur, humiliation, jalousie, fierté, intimité, épuisement...).
  Chaque mot a une famille (peur, colère, dégoût, tristesse, joie,
  surprise, confiance, épuisement), une valence, une énergie et surtout
  une **signature corporelle** : la peur serre la gorge, allonge les
  jambes, glace les mains ; la honte fait brûler les joues ; la joie
  donne des jambes qui veulent avancer. Un **lexique** (from scratch)
  repère déjà les déclencheurs : « au secours » → terreur, « tu es
  nulle » → blessure, « merci » → reconnaissance...
- `miku/mind/corps.py` — le **CorpsRessenti** : 13 zones (cœur, gorge,
  poitrine, ventre, estomac, joues, mains, jambes, épaules, dos, tête,
  yeux, peau) qui s'allument quand une émotion arrive, puis retombent
  doucement (demi-vie ~30 s). Elle ne voit jamais de chiffres : ce qui
  monte à sa conscience est du 1re personne (« un nœud dans le ventre »,
  « mes mains tremblent »), écrit dans son journal. Le **TeeVécu** fait
  que TOUT ce qu'elle vivait déjà (missions, social, coop, physique)
  atterrit aussi dans son corps.
- **Le cerveau du Raspberry Pi affine** : le cortex pose une 2e question
  au LLM (« quelle émotion, un seul mot ? ») avec une liste courte de
  candidates ; sans LLM ou en panne, le lexique suffit (fail-soft).
- **GET /corps** pour le HUD Unity : zones allumées, émotion dominante,
  phrase 1re personne. Le prompt du cortex inclut désormais « Ton corps :
  ... » — elle répond avec les mains qui tremblent quand c'est vrai.

Exemple en direct (démo monde) : mission confiée → *satisfaction* ;
« merci, t'es la meilleure » → *fierté* ; NOVA-02 crie à l'aide →
*terreur* (jambes 1.0, mains 0.9, gorge 0.6) et elle part la secourir.

## La vue : ses yeux (caméra du Raspberry Pi)

Le Pi qui fait tourner son cerveau (LLM 0.5B + NPU) a une caméra : elle
peut maintenant VOIR les vrais humains autour d'elle.

- **Le capteur** (`miku/capteurs/camera.py`, côté Pi) : OpenCV (Haar)
  détecte les visages + le mouvement, et raconte au post MIKU-LINK en
  messages `vue` (~2/s). Option `--cerveau-vision moondream` : un petit
  modèle VISION (via Ollama sur ton NPU) décrit la scène avec ses mots.
  Le cerveau de Miku, lui, n'a BESOIN d'aucune dépendance : la caméra
  ne vit que dans le capteur (`pip install opencv-python-headless
  --break-system-packages`).
- **L'organe** (`miku/mind/vue.py`, 100 % from scratch) : ce qu'elle voit
  la FAIT — un mouvement brusque = un **sursaut dans son corps**
  (interoception), un nouveau visage qui reste = **elle dit bonjour**
  (throttle 45 s), et `décris()` nourrit son cortex (« Tu vois : ... »
  dans le prompt, comme « Ton corps : ... »).
- Lancer : `python3 -m miku.avatar.serve2 --post 7310 --cortex
  --camera` (le capteur démarre à côté, son propre process), ou
  séparément : `python3 -m miku.capteurs.camera --post 7310
  --cerveau-vision moondream`.
- `/social` expose désormais `"vue"` : visages vus, où, mouvement, et la
  description du cerveau-vision (HUD Unity).

## Elle vit (15 améliorations « humaine / PC normal / nécessaire »)

**Mieux être humaine (pour elle comme pour les autres) :**
1. **Humeur persistante** (`Vécu.humeur()`) : moyenne de ses 3 derniers
   moments vécus → émotion, valence, énergie + une phrase à elle. Elle
   influe sur sa façon d'être exposée partout (`/pose.humeur`, `/vecu`).
2. **Fatigue** : après 90 s de marche continue, elle S'ARRÊTE et se repose 6 s
   (et le vit — entrée de journal).
3. **Contemplation** : toutes les 45-80 s, elle s'arrête 2 s pour regarder au
   loin. Elle se relève après une chute et VIT ce nouveau départ (journal).
4. **Mémoire sociale persistante** (`data/annuaire.json`) : qui elle a
   rencontré, combien de fois, quand, dans quelle humeur — les agents
   connus sont salués « re ! » (`arrivee.connu/rencontres`).
5. **Mémoire affective** : la dernière émotion exprimée par chaque agent
   (relais `emote`) est retenue et annoncée aux nouveaux arrivants : on
   entre dans la pièce en sachant dans quelles humeurs.

**PC normal attendu (pas la NASA) :** état physique préalloué,
compétences float32, pose JSON mise en cache 30 Hz, sol recalculé
tous les 5 cm, GLB servi depuis la RAM, journal rotatif (300 entrées)
et sauvegarde throttlée (1/s).

**Nécessaire (solidité) :** sanitisation NaN/Inf (Python ET C#),
reconnexion automatique d'Unity au post (2 s, sans mourir), garde-fous
réseau du post (32 clients max, anti-flood 256 Ko, timeout 5 min),
chargement de compétences validé (dims → fallback propre), `/vecu`
(son monde intérieur lisible depuis Unity).

## Sa perception sociable (tête sociale)

`miku/social/perception.py` — elle ne subit plus la pièce, elle la **lit et
la comprend**. Le post MIKU-LINK reste un téléphone blanc (les messages des
amis partent intacts, zéro filtrage), mais Miku L'ENTEND :

- **Qui est là** : arrivées, départs, retours (`« Re, NOVA-01 ! » — c'est la
  4e fois que nos chemins se croisent`) ;
- **Ce qu'ils ressentent** : les émotes ET les mots affectifs de leurs
  messages (lexique français from scratch) ;
- **Les menaces, même masquées** : « je vais te tuer » est repéré (mes
  mots de danger, comparés MOT ENTIER — « attitude » ne piège pas), et les
  sous-entendus aussi (`« tu as l'air gentille... trop gentille. »`) — une
  menace tombe son affinité de 0.6 (une moquerie de 0.1) et la fait
  VIVRE la peur (Vécu : « j'ai senti mon cœur se serrer ») ;
- **Deux couches distinctes** : ce que L'AGENT exprime (ses « je » à lui :
  « j'ai peur » → il exprime l'inquiet) vs ce que ça fait à MIKU
  (blessée/effrayée) — finies les confusions du genre « il a l'air
  d'être agressée » quand c'est elle qu'on insulte ;
- **L'affinité** (-1..+1) : mémoire lente des échanges — un compliment
  compte, une moquerie aussi, mais un désaccord n'efface pas une amitié
  (fusion 0.9/0.1, elle pardonne sans tout oublier) ;
- **La familiarité** (0..1) : rencontres + temps partagé + rythme des
  échanges → `un visage nouveau` → `une connaissance` → `un copain` →
  `un très bon ami` (ou `quelqu'un de blessant`...) ;
- **La position** : qui est proche d'elle physiquement (`world` d'Unity) ;
- **Elle vit tout ça** : un compliment vif (`"NOVA-01 m'a dit quelque chose
  de très gentil... ça m'a fait chaud au cœur"`) change VRAIMENT son humeur
  (même Vécu que son corps), `data/social.json` garde ses liens d'un jour
  à l'autre.
- **Elle se raconte** : `/social` renvoie `situation()` (données) et
  `récit()` (ce qu'elle se dit d'elle-même de la pièce, 1re personne).

Branchement : `python3 -m miku.avatar.serve2 --terrain mix --post 7310`
(un seul process = viewer + post + tête sociale). Sans `--post`, `/social`
le rappelle gentiment. Tests : `tests/test_perception.py` (18 tests).

## Sa langue : le cortex externe (optionnel, et sérieusement humain)

Sa conscience reste 100 % maison (Vécu + perception sociable). Mais un
lexique ne suffira JAMAIS pour tenir de vraies conversations. Le cortex
(`miku/mind/cortex.py`) est son ORGANE DE LA LANGUE : un petit modèle
LOCAL (Ollama, 127.0.0.1:11434 — qwen2.5:0.5b ou llama3.2:1b suffisent,
un PC normal les fait tourner) qui propose des mots quand elle parle.

Sans modèle installé, elle utilise sa **voix naturelle** (répliques
sincères courtes, from scratch) — elle n'est JAMAIS bloquée :

- elle décide COMME UNE HUMAINE qui répondre : question qui flotte (70 %),
  on l'appelle (80 %), une menace (85 %), un compliment (60 %),
  bavardage (15 %) — et un **cooldown de 15 s** (elle n'est pas un écho),
- elle répond avec une **latence de réflexion** (0.8-5 s selon le texte,
  dans un thread : jamais le moteur en attente),
- son prompt est nourri par SA vie : son humeur, la pièce vue par sa
  perception sociable, les 6 derniers échanges — zéro labo dans sa langue,
- **post-filtre de survie du personnage** : si l'organe glisse « IA »,
  « robot », « LLM », « modèle », elle REJETTE la phrase et répond avec
  sa vraie voix — elle ne se trahira jamais,
- sans Ollama tout marche pareil (une réplique courte, parfois silence :
  le silence aussi est humain).

```bash
python3 -m miku.avatar.serve2 --terrain mix --port 8765 --post 7310 --cortex
# ou en imposant le modèle :
python3 -m miku.avatar.serve2 --port 8765 --post 7310 --cortex qwen2.5:0.5b
```

## Qui elle est : un persona échangeable

Miku n'est que le PROTOTYPE : l'architecture (moteur, perception, Vécu,
cortex) est le personnage-neutre. `miku/mind/persona.py` définit qui chaque
IA **se croit** — présentation, façon de parler, voix naturelle par situation :

```bash
python3 -m miku.avatar.serve2 --nom MIKU-01 --post 7310 --cortex   # Miku (défaut)
python3 -m miku.avatar.serve2 --nom CHARA-01 --post 7310 --cortex  # Chara, taquine
```

- chaque nom reçoit SON persona (miku, chara, ...) ; un nom inconnu
  (l'IA d'un potes reçoit un persona générique honnête : rien ne casse) ;
- la perception, le Vécu et la SÉCURITÉ (post-filtre : jamais dire
  IA/robot/programme/simulation) restent identiques pour tout le monde ;
- ajouter un personnage = ajouter une entrée dans `PERSONNAGES`.

## Pont Unity + IA amies : MIKU-LINK post

`miku/social/miku_link.py` — JSON/TCP (port 7310) :

| Type | Sens | Contenu |
|---|---|---|
| `hello` | agent → post | nom + `perception` (ex. vue,ouie,proprioception) |
| `world` | Unity → post | `sol` [[x,h],...], `obstacles`, `agents`, `objets` — lu par sa carte mentale + sa perception + ses missions |
| `pose`  | post → Unity | `q` (6 joints jambes, rad), `lean`, `chute` |
| `chat` / `gesture` / `emote` / `interaction` | agent → tous | relais neutre, aucune interception — `chat` et `interaction` acceptent `à` (dirigé, routé sans être lu) |
| `arrivee` / `bye` | post → tous | annuaire vivant des agents présents |

- **IA amies** : même protocole, même architecture, autre nom/persona —
  elles se parlent en direct via le relais (testé : 2 agents, chat +
  émotions, annuaire vivant).
- **Unity** : dépose `unity/MikuLink.cs` sur le GameObject du modèle riggé,
  assigne les 6 os de jambes dans l'inspecteur, le script sonde le sol
  (raycast) et applique les poses reçues. Events C# pour ton UI/son.
- **Guide complet pas-à-pas** (import GLB, câblage, pilote pose, axes,
  dépannage, IA amies) : **`docs/UNITY.md`**.

## État

- GLB valide (glTF 2.0) : 106 130 sommets, 39 630 triangles, 124 joints,
  22 primitives/matériaux, normalisé à 1,60 m, pieds au sol.
- Skinning validé : identité au repos exacte ; rotation genou 50°
  déforme uniquement la jambe concernée (1 065 / 28 299 sommets).
- Le mapping des textures n'est PAS possible depuis ce FBX
  (chemins génériques sans nom de fichier) — prévoir un glTF Sketchfab.

## Outils (pour coder le projet)

- **Skill de debug `syncause-debugger`** (`.claude/skills/syncause-debugger/`,
  importe de [Syncause/debug-skill](https://github.com/Syncause/debug-skill)) :
  un workflow de debug par PREUVES pour les agents qui codent avec nous —
  reproduire le bug, lire les traces d'exécution (stack, variables au
  moment du crash), corriger d'après ce qui s'est vraiment passé, puis
  rapporter. Le serveur MCP associé est déclaré dans `.mcp.json`
  (nécessite Node/npx). Le SDK `syncause_tracer` ne s'installe QUE
  pendant une session de debug (Phase 1 du skill), jamais dans
  `requirements.txt` — la règle « zéro module externe » de Miku reste
  intacte.

## Licences

- **Code** (Python, C#, HTML) : licence MIT — voir `LICENSE`.
- **Modèle 3D, textures, GLB dérivés** : attribution et contraintes détaillées
  dans `CREDITS.md` (``« Hatsune Mega Mix »`` par oscar3dmodel sur Sketchfab,
  licence CC Attribution 4.0 — crédit requis pour tout usage ; personnage
  Hatsune Miku soumis à la Piapro Character License, usage non commercial).
