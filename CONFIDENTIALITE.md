# Confidentialité de Malo-IA

Mise à jour : 30 décembre 2026.

Malo-IA est un logiciel gratuit qui fait tourner une IA sur votre PC. Son auteur (heliostmalo-a11y) ne reçoit aucune donnée : pas de compte, pas de statistiques, pas de publicité.

## Ce qui reste sur votre PC

Vos questions, les réponses, vos conversations, vos réglages, vos documents et vos clés (fichier `.env`) restent dans le dossier de Malo-IA ou sur vos disques.

## Ce qui sort du PC, et quand

- **Téléchargements** : l'IA, les moteurs et les options viennent de Hugging Face, GitHub et PyPI. Ces services voient votre adresse IP.
- **Recherche Internet** (éteinte à chaque ouverture) : les mots recherchés sont envoyés à des moteurs de recherche ou à Wikipédia, ou à Tavily si vous avez ajouté votre clé. Les pages sont demandées aux sites concernés, ou à Firecrawl si vous avez ajouté sa clé.
- **Météo** : le nom de la ville demandée est envoyé à Open-Meteo.
- **Navigateur piloté** (option éteinte au départ) : les sites visités reçoivent ce que l'IA y fait, avec votre accord.
- **Agent pour coder** (option) : Claude Code et Qwen Code sont des logiciels tiers, avec leurs propres conditions. Malo-IA les branche sur l'IA du PC et coupe leurs statistiques. Les commandes que vous acceptez peuvent accéder à Internet.

## Effacer vos données

La désinstallation demande s'il faut aussi supprimer l'IA, les réglages et les conversations.

## Contact et signalement

Une réponse inappropriée ou une question : [ouvrir une demande sur GitHub](https://github.com/heliostmalo-a11y/malo-ia/issues/new). Cette page est publique : n'y mettez aucune donnée personnelle.
