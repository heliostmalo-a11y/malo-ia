# Composants tiers

Ce dépôt ne contient ni le moteur ni les modèles. L'installateur contient Python et le terminal Strata (sans leurs fichiers de débogage) ; le moteur et les modèles sont téléchargés ensuite.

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

## DFlash2 (accélérateur de réponse, téléchargé par Strata)

Copyright Inco AI, licence Apache 2.0. Strata en propose aussi une version modifiée : voir le fichier `NOTICE.md` fourni avec Strata.

## Fenêtre

pywebview (BSD 3-Clause) et Microsoft Edge WebView2, fourni par Windows 11.

## Python

Python 3.13, Python Software Foundation, licence PSF.

## Modèles

Chaque modèle garde la licence de ses auteurs. Qwen3.8-Flash-Next : Qwen Community License 1.0, https://huggingface.co/Qwen/Qwen3.8-Flash-Next. Inkling-2-Mini, de Thinking Machines : Apache 2.0, https://huggingface.co/thinkingmachines/Inkling-2-Mini. Qwen3-VL 4B : Apache 2.0, https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct
