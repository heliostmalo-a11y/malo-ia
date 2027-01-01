# Composants tiers

La licence non commerciale de Malo-IA ne s'applique pas aux composants ci-dessous, ni aux fichiers `voix_francais.yaml` et `profil_savante.txt` qui en viennent : chacun garde sa propre licence.

Ce dépôt ne contient ni le moteur ni les modèles. L'installateur contient Python, le terminal Strata (sans leurs fichiers de débogage) et les modules de la recherche gratuite ; le moteur et les modèles sont téléchargés ensuite.

## Strata

https://github.com/Niko1221/Strata

```
MIT License

Copyright (c) 2026 Niko1221 and the Strata contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Ollama (moteur de la petite IA rapide, téléchargé seulement si elle est choisie)

https://github.com/ollama/ollama, Copyright (c) Ollama, licence MIT. Malo-IA lance son propre serveur Ollama, séparé de celui du PC.

## Recherche gratuite (dans l'installateur)

ddgs 9.16.1, https://github.com/deedy5/ddgs, et primp 2.0.3, https://github.com/deedy5/primp : Copyright (c) deedy5, licence MIT. lxml, https://lxml.de : licence BSD 3-Clause. Leurs licences complètes sont dans `python\Lib\site-packages`.

## Pocket TTS (lecture à voix haute, téléchargée seulement à la demande)

https://github.com/kyutai-labs/pocket-tts, Copyright (c) Kyutai, programme 3.3.0 sous licence MIT, utilisé sans modification. Le fichier `voix_francais.yaml` vient de ce projet (`pocket_tts/config/french.yaml`), avec des noms de fichiers à la place des adresses.

Modèle français : Kyutai, https://huggingface.co/kyutai/pocket-tts-without-voice-cloning, licence CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/), utilisé sans modification. Voix « Estelle » : https://huggingface.co/kyutai/tts-voices, CC0.

## Playwright (navigateur piloté, installé à part par l'utilisateur)

https://github.com/microsoft/playwright-python, Copyright (c) Microsoft Corporation, licence Apache 2.0. Il n'est pas dans l'installateur.

## Open-Meteo (météo)

https://open-meteo.com, données sous licence CC BY 4.0.

## PolyStrata (moteur de la petite IA savante, téléchargé seulement si elle est choisie)

https://github.com/simplexai-labs/PolyStrata, Copyright (c) 2026 Niko1221 and the Strata contributors, Copyright (c) 2026 VecSzn and the PolyStrata contributors, licence MIT (même texte que ci-dessus). Le programme est utilisé sans modification. Le fichier `profil_savante.txt` vient de ce projet (`terminal/data/expert-profile-inkling-mini.txt`).

Ce moteur a besoin de la bibliothèque cuBLAS de NVIDIA. Si elle n'est pas déjà là, elle est téléchargée depuis le paquet `nvidia-cublas` publié par NVIDIA sur PyPI, avec sa licence.

L'IA est la version `UD-Q2_K_XL` d'Inkling-2-Mini préparée par Unsloth (https://huggingface.co/unsloth/Inkling-2-Mini-GGUF), licence Apache 2.0.

## DFlash2 (accélérateur de réponse, téléchargé par Strata)

Copyright Inco AI, licence Apache 2.0. Strata en propose aussi une version modifiée : voir le fichier `NOTICE.md` fourni avec Strata.

## Fenêtre

pywebview (BSD 3-Clause) et Microsoft Edge WebView2, fourni par Windows 11.

## Python

Python 3.13, Python Software Foundation, licence PSF.

## Modèles

Chaque modèle garde la licence de ses auteurs. Qwen3.8-Flash-Next : Qwen Community License 1.0, https://huggingface.co/Qwen/Qwen3.8-Flash-Next. Inkling-2-Mini, de Thinking Machines : Apache 2.0, https://huggingface.co/thinkingmachines/Inkling-2-Mini. Qwen3-VL 4B : Apache 2.0, https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct
