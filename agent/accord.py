"""Évite les demandes en trop avec « Accepter tout seul » : dit oui aux commandes sans risque dans le dossier de travail.

Claude Code demande l'accord pour des commandes banales : « cd » suivi d'une lecture, programme collé avec des accolades…
Appelé avant chaque commande Bash, ce programme n'accepte que ce qu'il comprend en entier : lectures dans le projet,
pages web lues sans rien envoyer d'autre que l'adresse, et programmes Python, limités au dossier de travail (limite/sitecustomize.py). Au moindre doute il se tait, et les
règles habituelles s'appliquent : suppression, installation, écriture par redirection ou sortie du dossier demandent l'accord.
"""

import json
import os
import pathlib
import re
import sys

TEXTE = {"echo", "pwd", "true"}  # leurs arguments ne sont pas des fichiers
NOMS = {"ls", "find", "mkdir", "touch", "basename", "dirname", "du", "stat"}  # ne montrent ou ne créent que des noms
CONTENU = {"cat", "head", "tail", "wc", "grep", "sort", "uniq", "cut", "tr", "nl", "diff", "cmp"}
FIND_AGIT = re.compile(r"-(exec|execdir|ok|okdir|delete|fprint\w*|fls)$")
SORT_ECRIT = re.compile(r"-[a-zA-Z]*o|--(o|c|T|t)")  # fichier de sortie, programme de compression, dossier temporaire
PYTHON = {"python", "py"}
PYTHON_SIMPLES = re.compile(r"-(u|B|V|3(\.\d+)?)|--version")
INSTALLATEURS = {"pip", "ensurepip", "venv"}
ADRESSE_WEB = re.compile(r"https://([a-z0-9-]+\.)+[a-z]{2,}(/|\?|$)", re.I)  # ni port, ni identifiant, ni adresse en chiffres
CURL_SIMPLES = re.compile(r"-[sSLfiI]+|--(silent|show-error|location|fail|compressed|head|include)")
SECRETS = re.compile(r"\.env|credentials|(^|/)\.[\[*?]", re.I)  # mêmes fichiers que les interdictions de malo.py
IGNORES = {".git", "__pycache__", "node_modules", ".venv", "venv"}
MAX_DOSSIERS = 2000

ESPACE = re.compile(r"[ \t]+")
SANS_EFFET = re.compile(r"(2>&1|[12&]?> ?/dev/null)(?=[\s;|]|$)")
PROGRAMME = re.compile(r"<<([\"'])(\w+)\1")  # guillemets obligatoires : Bash ne touche alors pas au texte
SUITE = re.compile(r"&&|\|\||\||;|\n")
# Rien que Bash puisse transformer : ni $, ni `, ni accolade, ni parenthèse hors guillemets.
MOT = re.compile(r"(?:\"(?:[^\"$`\\!]|\\[^$`!\n])*\"|'[^']*'|\\[|(). *]|[\w./:=,+@%^*?\[\]-])+")


def _decouper(texte):
    """Liste de commandes simples (mots, programme collé ou non), ou None si une partie n'est pas comprise."""
    texte = texte.strip()
    if "\r" in texte:
        return None
    commandes, mots, colle, i = [], [], False, 0
    while i < len(texte):
        if m := ESPACE.match(texte, i) or SANS_EFFET.match(texte, i):
            i = m.end()
        elif m := PROGRAMME.match(texte, i):
            i = m.end()
            ligne = texte.find("\n", i)  # le programme commence à la ligne suivante : on l'enlève pour lire la suite
            fin = re.compile("^" + m[2] + "$", re.M).search(texte, ligne + 1)
            if colle or not mots or ligne < 0 or not fin or re.search("[\"'\\\\]", texte[i:ligne]):
                return None
            texte, colle = texte[:ligne] + texte[fin.end():], True
        elif m := SUITE.match(texte, i):
            i = m.end()
            if mots:
                commandes.append((mots, colle))
                mots, colle = [], False
            elif m[0] != "\n":
                return None
        elif m := MOT.match(texte, i):
            mots.append(_nu(m[0]))
            i = m.end()
        else:
            return None
    return [*commandes, (mots, colle)] if mots else commandes


def _nu(mot):
    return re.sub(r"\"((?:[^\"\\]|\\.)*)\"|'([^']*)'", lambda m: m[1] if m[1] is not None else m[2], mot, flags=re.S)


def _lieu(mot, ici):
    return (ici / re.sub(r"^/([a-zA-Z])(?=/|$)", r"\1:/", mot)).resolve()


def _python(mots, colle):
    options = iter(mots)
    for o in options:
        if o == "-X":
            if next(options, "") != "utf8":
                return False
        elif o == "-m":
            return not colle and next(options, "pip") not in INSTALLATEURS
        elif o == "-":
            return colle
        elif not o.startswith("-") or o == "-c":
            return not colle
        elif not PYTHON_SIMPLES.fullmatch(o):
            return False
    return not colle and bool(mots)


def _page_web(mots):
    """Lecture d'une page publique : ni envoi de fichier, ni fichier écrit, ni adresse de ce PC ou du réseau local."""
    options, adresses = iter(mots), 0
    for o in options:
        if o in ("-m", "--max-time", "--connect-timeout", "-w", "--write-out"):
            if next(options, "@").startswith("@"):
                return False
        elif o in ("-o", "--output"):
            if next(options, "") != "/dev/null":
                return False
        elif ADRESSE_WEB.match(o):
            adresses += 1
        elif not CURL_SIMPLES.fullmatch(o):
            return False
    return adresses > 0


def _contient_un_secret(projet):
    for n, (_, dossiers, fichiers) in enumerate(os.walk(projet)):
        dossiers[:] = [d for d in dossiers if d not in IGNORES]
        if n > MAX_DOSSIERS or any(SECRETS.search(f) for f in fichiers):
            return True
    return False


def accepter(commande, projet, ici=None):
    commandes, ici = _decouper(commande), ici or projet
    if not commandes or not ici.is_relative_to(projet):
        return False
    contenu = False
    for mots, colle in commandes:
        nom, suite = mots[0], mots[1:]
        if nom in PYTHON:
            if not _python(suite, colle):
                return False
            continue
        if colle:
            return False
        if nom in TEXTE or nom == "pytest":
            continue
        if nom == "cd":
            if len(suite) != 1 or suite[0].startswith("-") or not _lieu(suite[0], ici).is_relative_to(projet):
                return False
            ici = _lieu(suite[0], ici)
            continue
        if nom == "curl" and _page_web(suite):
            continue
        if nom not in NOMS | CONTENU:
            return False
        contenu = contenu or nom in CONTENU
        for mot in suite:
            if SECRETS.search(mot) or (nom == "find" and FIND_AGIT.match(mot)) or (nom == "sort" and SORT_ECRIT.match(mot)):
                return False
            if mot.startswith("-"):
                if re.search(r"\.\.|[/:]", mot):  # adresse collée à une option
                    return False
            elif mot != "/dev/null" and not _lieu(mot, ici).is_relative_to(projet):
                return False
    return not (contenu and _contient_un_secret(projet))


def main():
    j = json.loads(sys.stdin.buffer.read())
    dossier = os.environ.get("MALO_DOSSIER")  # absent : la limite n'est pas en place, donc rien n'est accepté
    if not dossier or j.get("tool_name") != "Bash":
        return
    projet = pathlib.Path(dossier).resolve()
    if accepter(str(j["tool_input"].get("command", "")), projet, pathlib.Path(j.get("cwd") or projet).resolve()):
        r = {"hookEventName": "PreToolUse", "permissionDecision": "allow", "permissionDecisionReason": "Sans risque dans le dossier de travail"}
        sys.stdout.write(json.dumps({"hookSpecificOutput": r}))


if __name__ == "__main__":
    main()
