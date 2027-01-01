# Changelog

## 0.7.16 - 2027-01-01 (version d'essai)

- Licence : Malo-IA passe de MIT à PolyForm Noncommercial 1.0.0, usage non commercial seulement. Les versions jusqu'à la 0.7.15 restent sous MIT. Strata et les autres composants gardent leur licence. Rien d'autre ne change.

## 0.7.15 - 2027-01-01 (version d'essai)

- Ouverture : deux secondes d'attente inutile retirées. La vérification des deux ports attendait une seconde chacun. Mesuré sur une RTX 5080 (Qwen3.8 IQ3_XXS, moteur 0.1.97) : 22,5 et 23,4 s, contre 24,4 s juste avant.

## 0.7.14 - 2027-01-01 (version d'essai)

- Ouverture plus courte avec une carte NVIDIA. Le dossier où NVIDIA garde les programmes de la carte déjà préparés peut maintenant atteindre 4 Go au lieu de 1 Go : une fois plein, une partie était refaite à chaque ouverture. Mesuré sur une RTX 5080 (Qwen3.8 IQ3_XXS, moteur 0.1.97) : 25 s au lieu de 45 à 51 s, à partir de la troisième ouverture.
- Le démarrage rapide n'est plus refusé quand le moteur a mis à jour son fichier des experts les plus demandés.

## 0.7.13 - 2026-12-30 (version d'essai)

- Barre du haut : l'onglet « Réglages » ne recouvre plus le nom de l'IA ; dans une fenêtre moyenne, les indicateurs passent à la ligne.
- Désinstallation : les conversations de Qwen Code sont proposées à la suppression avec les autres, et leur dossier n'empêche plus de réinstaller au même endroit.
- « À propos » : liens « Signaler une réponse inappropriée » et « Confidentialité ».

## 0.7.12 - 2026-12-30 (version d'essai)

- Sécurité : en « Accepter tout seul », un chemin écrit avec des barres obliques inverses pouvait sortir du dossier du projet sans accord (lecture et création d'éléments vides).

## 0.7.11 - 2026-12-30 (version d'essai)

- En haut de la page principale : la mémoire prise sur le PC et sur la carte graphique, avec un bouton « Libérer » (liste des programmes, fermeture après confirmation).
- « Coder » : si [Qwen Code](https://github.com/QwenLM/qwen-code) est installé, il est ouvert à la place de Claude Code, sur l'IA locale, avec la boucle et « Accepter tout seul » limité au dossier. Sinon rien ne change.

## 0.7.10 - 2026-12-29 (version d'essai)

- « Accepter tout seul » : l'agent n'utilise plus PowerShell dans ce mode, seulement Bash. Seules les commandes Bash pouvaient être acceptées sans question. Sans Git Bash sur le PC, il garde PowerShell et peut encore demander.

## 0.7.9 - 2026-12-29 (version d'essai)

- « Accepter tout seul » : un programme Python collé sous la forme `python <<'PY'` (sans tiret) est accepté lui aussi. Une page web envoyée directement à Python pour être exécutée ne l'est plus.

## 0.7.8 - 2026-12-29 (version d'essai)

- « Accepter tout seul » : quand une commande peut être corrigée (sortie du dossier du projet, Python lancé sans la limite, écriture trop compliquée), l'agent reçoit un conseil et la corrige lui-même, au lieu de vous poser la question. Les recherches sur des sites publics passent aussi. Suppressions et installations demandent toujours votre accord.

## 0.7.7 - 2026-12-29 (version d'essai)

- « Accepter tout seul » : beaucoup moins de demandes. L'agent lit et cherche dans le dossier du projet, lit une page web et lance ses programmes Python sans attendre, même quand il enchaîne plusieurs commandes. Suppressions, installations et sorties du dossier demandent toujours votre accord.
- Fenêtre de l'agent : la vitesse en tokens par seconde et la place prise par la conversation s'affichent en bas.

## 0.7.6 - 2026-12-29 (version d'essai)

- La croix demande « Voulez-vous quitter Malo-IA ? » avant de fermer. La question prévient si l'agent « Coder » est ouvert ou si l'IA est en train d'écrire.
- « Accepter tout seul » est limité au dossier du projet : un programme Python lancé par l'agent ne peut plus écrire, déplacer ou effacer ailleurs, sauf dans le dossier temporaire de Windows, ni lancer un autre logiciel. Il peut encore lire ailleurs. C'est une protection contre les erreurs, pas contre un programme conçu pour la contourner. Les programmes JavaScript demandent de nouveau votre accord.
- « Coder » : un projet de la liste « Reprendre un projet » reprend la conversation avec l'agent, avec un choix s'il y en a plusieurs. Avant, il en ouvrait une neuve. « Ouvrir et coder » en commence toujours une nouvelle.
- Réglages : après « Désactivé », remettre « Accélérateur de réponse » sur « Automatique » le rallume vraiment. Avant, il restait éteint sans le dire.
- Réglage `coder.accepter` dans `config.json` pour cocher cette case d'office.

## 0.7.5 - 2026-12-29 (version d'essai)

- « Coder » : les cases « Continuer jusqu'à ce que ce soit fini » et « Accepter tout seul » sont maintenant en haut, au-dessus des projets récents. Avant, un clic sur un projet récent ouvrait l'agent avant qu'on les voie.

## 0.7.4 - 2026-12-29 (version d'essai)

- Longue conversation : elle est compressée toute seule quand la mémoire est remplie à 70 %. L'IA écrit un résumé, le garde à la place des anciens messages, et vous continuez au même endroit. Vos messages restent affichés, et le résumé se lit dans la conversation.
- Un bandeau prévient dès 55 %, avec un bouton « Compresser maintenant ».
- Une conversation déjà bloquée parce qu'elle était pleine repart à la question suivante.
- Une conversation qui contient des documents privés le reste après la compression : Internet y demeure coupé.

## 0.7.3 - 2026-12-29 (version d'essai)

- « Coder » : case « Accepter tout seul ». L'agent écrit les fichiers du projet et lance ses programmes Python ou JavaScript sans demander. Les suppressions, les installations et les autres commandes attendent toujours votre accord. Attention : un programme lancé ainsi a accès à tout le PC. Dans PowerShell : `malo --auto`.

## 0.7.2 - 2026-12-29 (version d'essai)

- « Coder » : case « Continuer jusqu'à ce que ce soit fini ». L'agent écrit ses étapes dans `A_FAIRE.md` et il est relancé tant qu'il en reste, avec une vérification à la fin. Il s'arrête s'il a une question, s'il ne progresse plus ou après 30 relances. Avec cette case, il écrit les fichiers du projet sans demander ; les commandes et les suppressions attendent toujours votre accord. Dans PowerShell : `malo --boucle`.

## 0.7.1 - 2026-12-29 (version d'essai)

- Bouton « Coder » sous la question : donner un nom au projet ou choisir un dossier, et l'agent s'ouvre dedans, dans une fenêtre à part. Les derniers projets sont proposés. L'agent demande toujours votre accord avant de modifier un fichier ou de lancer une commande. Claude Code reste à installer à part ; s'il manque, la page explique comment faire.

## 0.7.0 - 2026-12-29 (version d'essai)

- Recherche Internet sur tout le web, gratuite et sans clé (ddgs, par Yahoo), incluse dans l'installateur. Si elle ne répond pas, l'IA cherche dans Wikipédia et le dit.
- Lecture à voix haute des réponses, en français, sur le PC et sans Internet (Pocket TTS). Facultative : bouton « Installer la voix » dans Réglages → « Outils et connexions », 235 Mo à télécharger une fois. Un haut-parleur apparaît alors sous chaque réponse.
- Perplexity est retiré : une clé `PERPLEXITY_API_KEY` déjà présente n'est plus utilisée. Tavily et Firecrawl restent possibles.

## 0.6.2 - 2026-12-27 (version d'essai)

- Réglages : partie « Outils et connexions », avec chaque outil de l'IA, son état et comment s'en servir. Un bouton ouvre le fichier des clés.

## 0.6.1 - 2026-12-27 (version d'essai)

- Le numéro de version s'affiche à côté du nom, pendant le chargement et dans « À propos ».

## 0.6.0 - 2026-12-27 (version d'essai)

- Météo d'une ville, sans clé, quand Internet est allumé : temps actuel, prochaines heures, jusqu'à 14 jours (Open-Meteo).
- Recherche Internet par Perplexity avec une clé (`PERPLEXITY_API_KEY` dans `.env`), prioritaire sur Tavily. Un refus de clé ou de crédit est expliqué.
- Lecture des pages par Firecrawl avec une clé (`FIRECRAWL_API_KEY`), PDF compris (5 premières pages) ; lecture directe s'il refuse.
- Navigateur piloté, éteint par défaut (`navigateur.propose`) : Playwright et son Firefox, installés à part. Accord avant chaque nouveau site, clic et saisie ; champs reconnus comme mot de passe ou paiement refusés ; PC et réseau local inaccessibles aux sites ouverts.
- La fenêtre s'ouvre tout de suite et montre l'avancement du chargement. La question peut être écrite pendant l'attente.
- En haut à droite, à côté d'« Inactif » : le nom de l'IA utilisée et la meilleure vitesse atteinte depuis l'ouverture (« Pic : 113 tokens/s »). Les réponses de moins de 32 tokens ne comptent pas.
- Grandes IA : ouverture plus courte quand rien n'a changé depuis la dernière fois.
- Réglages : résumé en haut, liste des programmes en mémoire, option « Garder l'IA prête après fermeture » (éteinte par défaut).
- Petite IA savante, portables dont l'écran n'est pas branché sur la carte NVIDIA : la mémoire de la carte que Windows laisse de côté est utilisée. Pas encore mesuré sur un portable. Pour l'éteindre : `STRATA_VRAM_PHYSICAL=0` dans les réglages avancés.

## 0.5.1 - 2026-12-27 (version d'essai)

- PC modestes : une troisième IA, la « petite IA savante » (Inkling-2-Mini, 26 milliards de paramètres), avec le moteur PolyStrata prévu pour les petites cartes. Vitesse à mesurer sur un portable. Elle ne lit pas les images.
- Sur une carte de moins de 10 Go, elle utilise les réglages conseillés par PolyStrata : plus de vitesse, avec une petite perte de précision.
- Cette IA demande un pilote NVIDIA 580.65 ou plus récent ; c'est vérifié avant le téléchargement.
- PC modestes : après une mise à jour, Malo-IA propose à l'ouverture l'une de ces petites IA si celle qui est installée est trop grosse pour la carte. L'ancienne reste installée.
- L'ancienne version d'Inkling (SQ-10) n'est plus proposée à l'installation sur une carte de 6 Go.
- Téléchargement des petites IA : après une coupure, il reprend tout seul.
- Une conversation trop longue est signalée en français.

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
