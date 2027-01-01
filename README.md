<p align="center"><img src="logo.svg" width="120" alt="Logo de Malo-IA : un château en forme de M"></p>

<h1 align="center">Malo-IA</h1>

Malo-IA ouvre une fenêtre de discussion en français avec une IA installée sur le PC, choisie selon sa puissance. Les questions, les réponses et les documents restent sur la machine, sauf si vous allumez la recherche Internet.

**Basé sur [Strata](https://github.com/Niko1221/Strata)**, le moteur de Niko1221 et de ses contributeurs (licence MIT).

**[Télécharger l'installateur](https://github.com/heliostmalo-a11y/malo-ia/releases/download/v0.7.16/Malo-IA-Installation.exe)** (Windows 11, 43 Mo, version d'essai). L'IA se télécharge ensuite : 5 à 76 Go selon le PC.

![Fenêtre de Malo-IA : une question en français et la réponse de l'IA](docs/capture.png)

## Ce que fait Malo-IA

- Une seule icône : l'IA se charge à l'ouverture, la mémoire est libérée à la fermeture.
- Un onglet **Réglages** en français : choix du modèle, du disque, de la mémoire et de la longueur de texte.
- Si l'IA ne démarre pas, retour automatique aux réglages précédents.
- En option, la lecture d'images : photo ou capture jointe avec le trombone (réglage « Lecture des images », environ 6 secondes par image sur le PC utilisé).
- En option, des questions sur un **dossier de documents**, avec les sources citées. Le service de recherche n'est pas fourni.
- En option, la **recherche Internet** en lecture seule : un bouton, éteint à chaque ouverture et bloqué dès qu'un dossier de documents sert. Tout le web et la **météo**, gratuits et sans compte ; si la recherche ne répond pas, Wikipédia prend le relais ; pages difficiles et PDF avec une clé [Firecrawl](https://www.firecrawl.dev).
- En option, la **lecture à voix haute** des réponses : une voix française, sur le PC et sans Internet. À télécharger une fois (235 Mo) : Réglages → « Outils et connexions » → « Installer la voix ».
- En option, un **navigateur piloté** par l'IA, avec votre accord avant chaque nouveau site, chaque clic et chaque saisie. Éteint au départ, à installer à part (voir « Clés et navigateur »).
- En haut de la fenêtre : le nom de l'IA utilisée, la meilleure vitesse atteinte et la mémoire prise sur le PC et la carte graphique. Le bouton **« Libérer »** liste les programmes qui l'occupent ; aucun ne se ferme sans votre clic et une confirmation.
- **Longues conversations** : avant que la mémoire soit pleine, l'IA résume le début et continue au même endroit. Vos messages restent affichés.
- En option, un **agent pour coder** : le bouton « Coder » crée ou ouvre un dossier, où l'agent lit, écrit et corrige les fichiers avec votre accord. Il marche aussi dans PowerShell avec la commande `malo`.
- En option, la mise en pause d'Ollama pendant l'usage.

## Captures

**Réglages** : où le modèle est rangé et ce qui est chargé en mémoire.

![Onglet Réglages : les disques, la mémoire du PC et la carte graphique](docs/reglages.png)

La même page plus bas : le choix du disque et la liste des modèles à télécharger.

![Onglet Réglages : choix du disque et liste des modèles](docs/reglages-modeles.png)

**Moniteur** : la vitesse, la mémoire et la température en direct. Ici, une réponse de 7 455 tokens à 71,3 tokens par seconde.

![Onglet Moniteur : vitesse, carte graphique, mémoire et dernières demandes](docs/moniteur.png)

**À propos** : le modèle, le moteur et le PC. Les onglets Moniteur et À propos viennent de Strata et sont encore en partie en anglais.

![Onglet À propos : modèle, moteur et matériel](docs/a-propos.png)

## Le PC utilisé

Windows 11, carte RTX 5080 16 Go, 64 Go de mémoire, SSD NVMe. Modèle Qwen3.8-Flash-Next IQ3_XXS (177 milliards de paramètres) : 60 à 82 tokens par seconde mesurés sur des réponses courtes, ouverture en une minute environ.

## Comment une si grande IA tient sur un PC

| IA | Paramètres | Actifs à chaque passage | Fichiers d'origine | Dans Malo-IA |
|---|---|---|---|---|
| Grande ([Qwen3.8-Flash-Next](https://huggingface.co/Qwen/Qwen3.8-Flash-Next)) | 177 milliards | 6 milliards | 360 Go | 76 Go |
| Petite ([Inkling-2-Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini)) | 26,4 milliards | 3,4 milliards, en trois passages | 20 Go | 10,5 Go |

Aucune de ces deux IA ne tient entièrement sur la carte graphique prévue pour elle (16 Go et 6 Go). Trois choses les rendent utilisables :

- **Le partage.** Une partie de l'IA va sur la carte graphique, le reste dans la mémoire du PC, et le processeur aide au calcul. C'est le travail de Strata.
- **Le type d'IA.** Elle est faite de nombreux « experts » et n'en réveille que quelques-uns pour chaque mot. Une IA de même taille qui utiliserait tout à chaque mot serait beaucoup plus lente.
- **La compression.** Les nombres qui composent l'IA sont arrondis. Elle prend moins de place et perd un peu en précision.

D'autres logiciels savent aussi partager une IA entre la carte et la mémoire. Ils n'ont pas été comparés ici.

## À savoir avant d'installer

- Version d'essai. L'IA proposée dépend du PC :

| IA | Carte NVIDIA | Mémoire | À télécharger | Essais |
|---|---|---|---|---|
| Grande (Qwen3.8-Flash-Next IQ3_XXS) | 16 Go | 64 Go | 76 Go | sur le PC ci-dessus |
| Grande allégée (Q2_0) | 8 Go | 32 Go | 66 Go | aucun |
| Petite et rapide ([Qwen3-VL 4B](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct)) | 6 Go | 16 Go | 5 Go avec son moteur | sur le PC ci-dessus seulement |
| Petite et savante (Inkling-2-Mini UD-Q2_K_XL) | 6 Go | 16 Go | 10 Go avec son moteur | sur le PC ci-dessus seulement |
| Petite et savante, version précise (Inkling-2-Mini SQ-10) | 8 Go | 16 Go | 12 Go | sur un portable (voir dessous) |

- La petite IA rapide (4 milliards de paramètres) est conseillée pour une carte de 6 Go : elle en occupe environ 4,6, donc elle devrait y tenir entièrement. Elle lit les images et cherche sur Internet, mais retient environ 12 pages et sait moins de choses. Sa vitesse sur un portable reste à mesurer.
- Elle utilise [Ollama](https://github.com/ollama/ollama) (licence MIT), dans un serveur séparé. Un Ollama déjà installé garde ses modèles et ses réglages.
- La petite IA savante (26 milliards de paramètres) utilise [PolyStrata](https://github.com/simplexai-labs/PolyStrata) (licence MIT), un moteur dérivé de Strata et prévu pour les petites cartes. Sur le PC ci-dessus, en limitant la carte à 5,6 Go : 40 à 120 tokens par seconde. Ce PC est bien plus rapide qu'un portable : la vitesse sur un portable reste à mesurer.
- Sur une carte de moins de 10 Go, elle utilise des réglages qui gagnent de la vitesse et perdent un peu de précision. Elle ne lit pas les images et demande un pilote NVIDIA 580.65 ou plus récent.
- La version précise (SQ-10) a été essayée sur un portable RTX 4050 6 Go et 16 Go de mémoire : elle fonctionne, mais lentement, 1,3 à 2,5 tokens par seconde. Elle n'est donc plus proposée à l'installation pour une carte de 6 Go.
- Les petites IA savent moins de choses et se trompent plus souvent. Avec 16 Go de mémoire, fermer les autres logiciels.
- Comme toute IA, elle peut se tromper : vérifier les réponses importantes.

## Installation

Il faut Windows 11, une carte NVIDIA avec un pilote 576.02 ou plus récent et, sur un SSD, environ 135 Go libres pour la grande IA, 25 Go pour la petite, ou 15 Go pour la petite rapide ou la petite savante.

1. Télécharger [`Malo-IA-Installation.exe`](https://github.com/heliostmalo-a11y/malo-ia/releases/download/v0.7.16/Malo-IA-Installation.exe), le lancer et choisir le disque. Python et le terminal Strata sont inclus.
2. À la première ouverture, Malo-IA contrôle le PC, propose l'IA qui convient, puis la télécharge avec son moteur. Le téléchargement reprend après une coupure. Si quelque chose bloque, la fenêtre dit ce qui ne va pas, pourquoi et quoi faire.

L'installateur n'est pas signé : Windows peut afficher « éditeur inconnu ». L'IA garde sa propre licence, à accepter avant le téléchargement.

Si les fichiers de l'IA sont déjà sur un disque, le bouton « L'IA est déjà sur un disque… » les copie au lieu de les télécharger.

### Coder avec l'agent

Il utilise [Claude Code](https://claude.com/claude-code), un logiciel d'Anthropic à installer à part. C'est l'IA locale qui répond : aucun compte n'est nécessaire. Dans PowerShell :

```powershell
irm https://claude.ai/install.ps1 | iex
```

Dans Malo-IA, cliquer ensuite sur **« Coder »** sous la question : donner un nom au nouveau projet, ou laisser le nom vide pour ouvrir un dossier existant. L'agent s'ouvre dans une fenêtre à part, dans ce dossier. La première fois, il demande en anglais si vous faites confiance au dossier : descendre avec la flèche sur « Yes, I trust this folder », puis Entrée.

#### Ou avec Qwen Code (libre)

[Qwen Code](https://github.com/QwenLM/qwen-code) (équipe Qwen, licence Apache-2.0) est facultatif. S'il est installé, le bouton « Coder » l'ouvre à la place de Claude Code, avec la même IA locale. Il faut [Node.js](https://nodejs.org) 22 ou plus, puis, dans PowerShell :

```powershell
npm install -g --ignore-scripts @qwen-code/qwen-code@0.34.0
```

- Ses statistiques, ses mises à jour automatiques et son catalogue de modèles sont coupés au lancement. Sa configuration est dans le dossier `qwen` de Malo-IA : une installation personnelle de Qwen Code n'est pas modifiée.
- La boucle, « Accepter tout seul » et la reprise d'un projet marchent de la même façon. Toute écriture hors du dossier du projet demande votre accord.
- Il accepte les fichiers sans les valider un par un avec **Tab**, et se quitte avec `/quit`. La vitesse s'affiche en bas et dans le titre de sa fenêtre.
- La commande `malo` dans PowerShell reste celle de Claude Code.
- Essayé sur un seul PC, avec la version 0.34.0.

Le même agent (Claude Code) se lance aussi depuis PowerShell, dans une nouvelle fenêtre :

```powershell
cd D:\MonProjet
malo
```

- **Continuer jusqu'à ce que ce soit fini** : case à cocher dans « Coder », ou `malo --boucle`. L'agent écrit ses étapes dans `A_FAIRE.md` et il est relancé tant qu'il en reste, avec une vérification à la fin. Il s'arrête s'il a une question, s'il ne progresse plus ou après 30 relances ; Échap l'arrête à tout moment. Il écrit alors les fichiers du projet sans demander, mais attend l'accord pour les commandes et les suppressions.
- **Accepter tout seul** : case à cocher dans « Coder », ou `malo --auto`. L'agent écrit les fichiers du projet et lance ses programmes Python sans demander, dans le dossier du projet seulement : un programme qui veut écrire, déplacer ou effacer ailleurs est bloqué (sauf dans le dossier temporaire de Windows). Il peut encore lire ailleurs. Les suppressions, les installations et les autres commandes attendent toujours l'accord. C'est une protection contre les erreurs, pas contre un programme conçu pour la contourner : gardez une copie de vos projets.
- Avec cette case, il lit et cherche aussi dans le dossier du projet, et lit des pages web, sans attendre. Une commande qui sort du dossier ou qui est trop compliquée lui est renvoyée pour qu'il la corrige ; s'il insiste, l'accord est demandé.
- La vitesse en tokens par seconde s'affiche en bas de sa fenêtre.
- **Reprendre un projet** : dans « Coder », un clic sur un projet récent reprend la conversation avec l'agent, avec un choix s'il y en a plusieurs (`malo --continue` dans PowerShell pour la dernière).
- Malo-IA s'ouvre toute seule si elle est fermée.
- L'agent lit les fichiers du dossier sans demander. Il demande l'accord avant de les modifier ou de lancer une commande : lire ce qu'il propose avant d'accepter.
- Il refuse de démarrer à la racine d'un disque ou dans le dossier personnel. Les fichiers `.env` lui sont interdits.
- La configuration habituelle de Claude Code n'est pas modifiée. Malo-IA range la sienne, avec les conversations de l'agent, dans son dossier `agent`.
- Essais, sur le PC ci-dessus : un petit programme corrigé et vérifié en 22 secondes avec la grande IA, en une minute environ avec la petite, mémoire de la carte volontairement réduite. Sur un PC modeste, compter une à deux minutes par demande, ou plus.
- La commande `malo` ne fonctionne pas avec la petite IA rapide. Avec la petite IA savante, elle demande une « Longueur de texte retenue » d'au moins « Moyenne » ; cet usage n'a pas encore été essayé.
- Une IA locale se trompe plus souvent qu'un grand service en ligne : commencer par de petites tâches, sur une copie des fichiers importants.

### Installation à la main

Il faut Windows 11 (il contient WebView2), Python 3.13 et les modules de `requirements.txt` (`pip install -r requirements.txt`).

1. Créer un dossier, par exemple `D:\Malo-IA`, et y copier ce dépôt sous le nom `app`.
2. Télécharger l'archive *Strata Terminal* depuis les [versions de Strata](https://github.com/Niko1221/Strata/releases) et la décompresser dans `terminal\current` : le fichier `terminal\current\bin\strata.cmd` doit exister.
3. Installer un modèle avec les commandes ci-dessous, dans une même fenêtre PowerShell. Prévoir environ 120 Go libres pour Qwen3.8-Flash-Next IQ3_XXS.
4. Facultatif : copier `config.exemple.json` à côté de `app` sous le nom `config.json`, puis l'adapter.
5. Lancer `malo_ia.pyw`.

Commandes de l'étape 3 (Malo-IA garde l'état du moteur dans son propre dossier `etat`, d'où les variables) :

```powershell
$d = "D:\Malo-IA"
$env:LOCALAPPDATA = "$d\etat\Local"; $env:APPDATA = "$d\etat\Roaming"
$env:STRATA_DATA_DIR = $d; $env:STRATA_HOME = "$d\etat\home"; $env:STRATA_COMPONENTS_DIR = "$d\components"
New-Item -ItemType Directory -Force $env:LOCALAPPDATA, $env:APPDATA | Out-Null
& "$d\terminal\current\bin\strata.cmd" install --family qwen --model IQ3_XXS --data-dir $d --vision no --drafter dflash2 --yes --no-start --no-browser
```

### Fabriquer l'installateur

Avec le Python 3.13 de python.org, les modules de `requirements.txt` et Inno Setup 6 :

```powershell
pip download --no-deps --only-binary=:all: --dest D:\roues ddgs==9.16.1 primp==2.0.3
python installation\fabriquer.py --terminal D:\Malo-IA\terminal\current --travail D:\fabrication --roues D:\roues --version 0.7.16
```

### Dossiers

```
Malo-IA\
  app\          ce dépôt
  config.json   réglages propres au PC
  terminal\     Strata
  components\   moteur téléchargé par Strata
  models\ packs\  modèle
  modules\     voix, si elle est installée
  etat\         réglages, journal
  fenetre\      données de la fenêtre, avec les conversations
  agent\        réglages et conversations de l'agent
  commande\     commande malo
```

## Configuration

| Réglage | Rôle |
|---|---|
| `nom` | nom affiché |
| `port_moteur`, `port_page` | ports locaux |
| `rag` | service de recherche dans des documents. Il n'est pas fourni : il doit répondre à `/chantiers` et `/recherche`, avec un dossier d'index par affaire |
| `internet` | `propose: false` retire le bouton de recherche Internet |
| `navigateur` | `propose: true` donne à l'IA un navigateur visible, si Playwright est installé |
| `ollama` | `suspendre: true` arrête Ollama pendant l'usage, puis le relance |
| `nuit` | plage horaire réservée à un autre programme |

## Clés et navigateur

Les clés sont facultatives. Réglages → « Outils et connexions » montre ce qui est branché ; le bouton « Ouvrir le fichier des clés » crée et ouvre le fichier `.env`, à côté du dossier `app`, avec une ligne par service :

```
TAVILY_API_KEY=
FIRECRAWL_API_KEY=
```

La recherche marche sans clé, avec [ddgs](https://github.com/deedy5/ddgs) par Yahoo ; si Yahoo refuse ou change sa page, l'IA cherche dans Wikipédia et le dit. Avec une clé [Tavily](https://www.tavily.com), Tavily passe en premier. Si Firecrawl refuse ou échoue, la page est lue directement. Ces deux services peuvent être payants : voir leurs tarifs. Ils n'ont pas encore été essayés avec une vraie clé.

Le navigateur piloté utilise [Playwright](https://playwright.dev) et son Firefox, dans une fenêtre à part, sans vos mots de passe enregistrés. Il n'est pas dans l'installateur. Pour l'ajouter, avec un Python déjà présent sur le PC et `D:\Malo-IA` remplacé par votre dossier :

```powershell
py -m pip install --target "D:\Malo-IA\python\Lib\site-packages" --python-version 3.13 --only-binary=:all: playwright
D:\Malo-IA\python\python.exe -m playwright install firefox
```

Mettez ensuite `"navigateur": {"propose": true}` dans `config.json`, puis rouvrez Malo-IA. Il ne fonctionne pas avec la petite IA rapide. Il a été essayé avec Playwright 1.54. L'IA ne peut pas remplir les champs reconnus comme mot de passe ou paiement, et les sites ouverts n'atteignent ni le PC ni le réseau local. Elle peut se tromper : lisez chaque demande avant d'accepter.

## Confidentialité

La page et le moteur n'écoutent que sur `127.0.0.1`. Les conversations restent dans les dossiers `fenetre` et `agent`. Internet sert à télécharger le moteur, les modèles et la voix. La lecture à voix haute se fait sur le PC, sans rien envoyer.

Quand le bouton de recherche est allumé, les mots cherchés partent vers Yahoo, ou vers Tavily si sa clé est dans le fichier `.env` ; sans réponse, vers Wikipédia. Avec une clé Firecrawl, l'adresse des pages lues part chez Firecrawl. Pour la météo, le nom de la ville part vers [Open-Meteo](https://open-meteo.com). L'IA peut chercher et lire des pages, rien d'autre, sauf si vous ajoutez le navigateur piloté. La recherche est refusée si un dossier de documents est choisi ou si la conversation en contient des extraits.

## Origine

Projet personnel d'Hélio, mené avec deux IA : ChatGPT (GPT-6.3 Astra) pour les recherches, les mesures et un premier prototype, et Claude (Opus 5.6) pour le code de Malo-IA.

Le moteur qui fait tourner le modèle est Strata, de Niko1221 et ses contributeurs, sans lien avec ce projet ; Malo-IA y ajoute la fenêtre, les réglages et la gestion de la mémoire.

## Licence

**Usage non commercial seulement** : [PolyForm Noncommercial 1.0.0](LICENSE). Seul le texte anglais du fichier fait foi ; en résumé :

- permis : utiliser, modifier et partager Malo-IA à titre personnel, pour apprendre, ou dans une association, une école ou un service public, en gardant la licence et la mention de l'auteur ;
- non permis sans accord de l'auteur : le vendre ou s'en servir dans une activité commerciale. Pour demander un accord, ouvrir une [fiche](https://github.com/heliostmalo-a11y/malo-ia/issues/new).

Les versions jusqu'à la 0.7.15 ont été publiées sous licence MIT et le restent. Strata et les autres composants tiers gardent leur propre licence : [NOTICE.md](NOTICE.md).
