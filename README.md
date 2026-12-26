# Malo-IA

Fenêtre Windows en français pour utiliser une grande IA **sur son propre PC**, sans envoyer ses documents sur Internet.

**Basé sur [Strata](https://github.com/Niko1221/Strata)**, le moteur de Niko1221 et de ses contributeurs (licence MIT) : c'est lui qui fait tourner le modèle. Malo-IA ajoute autour :

- une fenêtre unique : le modèle se charge à l'ouverture, tout est libéré à la fermeture ;
- un onglet **Réglages** : disque de chaque partie du modèle, choix du modèle, mémoire, longueur de texte ;
- un retour automatique aux réglages précédents si le modèle ne démarre pas ;
- en option, un menu pour interroger un **dossier de documents**, avec les sources citées ;
- en option, la mise en pause d'Ollama pendant l'usage.

Le code a été écrit avec l'aide d'une IA. Projet personnel, sans lien avec les auteurs de Strata.

## État

Version 0.1, essayée sur **un seul PC** : Windows 11, RTX 5080 16 Go, 64 Go de RAM, SSD NVMe, Qwen3.8-Flash-Next IQ3_XXS. L'installation sur un autre PC n'a pas encore été essayée.

## Installation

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

```
Malo-IA\
  app\          ce dépôt
  config.json   réglages propres au PC
  terminal\     Strata
  components\   moteur téléchargé par Strata
  models\ packs\  modèle
  etat\         réglages, journal
  fenetre\      données de la fenêtre, avec les conversations
```

## Configuration

| Réglage | Rôle |
|---|---|
| `nom` | nom affiché |
| `port_moteur`, `port_page` | ports locaux |
| `rag` | service de recherche dans des documents. Il n'est pas fourni : il doit répondre à `/chantiers` et `/recherche`, avec un dossier d'index par affaire |
| `ollama` | `suspendre: true` arrête Ollama pendant l'usage, puis le relance |
| `nuit` | plage horaire réservée à un autre programme |

## Confidentialité

La page et le moteur n'écoutent que sur `127.0.0.1`. Les conversations restent dans le dossier `fenetre`. Internet sert à télécharger les modèles.

## Licence

MIT, voir [LICENSE](LICENSE). Composants tiers : [NOTICE.md](NOTICE.md).
