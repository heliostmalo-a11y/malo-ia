# Changelog

## 0.5.1 - non publiée

- PC modestes : après une mise à jour, Malo-IA propose à l'ouverture de passer à la petite IA rapide si l'IA installée est trop grosse pour la carte. L'ancienne reste installée.

## 0.5.0 - 2026-12-26 (version d'essai)

- PC modestes : une petite IA rapide (Qwen3-VL 4B) occupe environ 4,6 Go de la carte, pour tenir entièrement sur 6 Go. Elle lit les images et cherche sur Internet. Vitesse à mesurer sur un portable.
- Elle utilise Ollama, dans un serveur séparé : un Ollama déjà installé garde ses modèles et ses réglages.
- Sa mémoire de conversation est courte (environ 12 pages) : un message prévient quand le début n'est plus relu ou quand une réponse est coupée.
- La commande `malo` ne fonctionne pas avec cette petite IA.
- Petite IA : la répartition entre carte graphique et mémoire est refaite à chaque démarrage. Avant, une mémoire trop juste pendant l'installation pouvait faire lire l'IA sur le disque ensuite, même avec de la mémoire libre. Gain de vitesse à mesurer.
- Installation : la barre avance aussi pendant le téléchargement du moteur, puis son essai est annoncé.

## 0.4.1 - 2026-12-26 (version d'essai)

- Installation : un pilote NVIDIA trop ancien est détecté avant le téléchargement, avec un bouton pour le mettre à jour.
- Installation : chaque échec indique ce qui ne va pas, pourquoi et quoi faire. Un bouton copie le détail à envoyer.

## 0.4.0 - 2026-12-26 (version d'essai)

- Commande `malo` : dans PowerShell, l'IA locale lit, écrit et corrige les fichiers d'un dossier, en demandant l'accord avant chaque modification. Elle utilise Claude Code, à installer à part, avec une configuration séparée.

## 0.3.0 - 2026-12-26 (version d'essai)

- PC moins puissants : une petite IA (Inkling-2-Mini, 12 Go) est proposée à partir de 6 Go de carte NVIDIA et 16 Go de mémoire.
- Seules les IA adaptées au PC sont proposées, chacune avec sa licence.

## 0.2.0 - 2026-12-26 (version d'essai)

- Installateur unique pour Windows, avec Python et le terminal Strata.
- Première ouverture guidée : contrôle du PC, choix de l'IA, téléchargement avec reprise, ou copie depuis un disque.
- Recherche Internet en lecture seule, éteinte à chaque ouverture et bloquée avec un dossier de documents.

## 0.1.0 - 2026-12-26

- Première version : fenêtre, onglet Réglages, dossiers de documents en option, configuration par fichier.
- Logo : un château en forme de M, jaune et bleu nuit.
- Fenêtre WebView2 à la place de Chrome : Chrome faisait redémarrer en boucle un petit écran USB (0483:0065).
- Lecture d'images essayée : une photo décrite, un tableau de calibres lu sans erreur.
