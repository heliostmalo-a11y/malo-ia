"""Évite les demandes en trop avec « Accepter tout seul » : dit oui aux commandes sans risque dans le dossier de travail.

Claude Code demande l'accord pour des commandes banales : « cd » suivi d'une lecture, programme collé avec des accolades…
Appelé avant chaque commande Bash, ce programme n'accepte que ce qu'il comprend en entier : lectures dans le projet,
pages web lues sans rien envoyer d'autre que l'adresse, et programmes Python, limités au dossier de travail (limite/sitecustomize.py). Quand la commande peut être
corrigée (sortie du dossier, Python sans limite, écriture trop compliquée), il la refuse deux fois en disant à l'agent comment
faire : l'utilisateur n'est pas dérangé. Relancée encore à l'identique, elle lui est soumise. Suppressions, installations et programmes
inconnus suivent les règles habituelles.
"""

import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile

TEXTE = {"echo", "pwd", "true"}  # leurs arguments ne sont pas des fichiers
NOMS = {"ls", "find", "mkdir", "touch", "basename", "dirname", "du", "stat"}  # ne montrent ou ne créent que des noms
CONTENU = {"cat", "head", "tail", "wc", "grep", "sort", "uniq", "cut", "tr", "nl", "diff", "cmp"}
FIND_AGIT = re.compile(r"-(exec|execdir|ok|okdir|delete|fprint\w*|fls)$")
SORT_ECRIT = re.compile(r"-[a-zA-Z]*o|--(o|c|T|t)")  # fichier de sortie, programme de compression, dossier temporaire
PYTHON = {"python", "py"}
CONNUS = TEXTE | NOMS | CONTENU | PYTHON | {"cd", "pytest", "curl"}
PYTHON_SANS_LIMITE = re.compile(r"-[a-zA-Z]*[IES][a-zA-Z]*")
PYTHON_SIMPLES = re.compile(r"-(u|B|V|3(\.\d+)?)|--version")
INSTALLATEURS = {"pip", "ensurepip", "venv"}
# Ni port, ni identifiant, ni adresse en chiffres, ni nom du réseau local.
ADRESSE_WEB = re.compile(r"https?://([a-z0-9-]+\.)+(?!(localhost|local|lan|home|internal|localdomain|box|arpa)(/|\?|$))[a-z]{2,}(/|\?|$)", re.I)
CURL_VALEUR = {"-m", "--max-time", "--connect-timeout", "--retry", "-w", "--write-out", "-H", "--header", "-A", "--user-agent"}
CURL_QUESTION = re.compile(r"\w+=")  # « nom=valeur » : curl ne lit alors aucun fichier
CURL_SIMPLES = re.compile(r"-[sSLfiIG]+|--(silent|show-error|location|fail|compressed|head|include|get)")
SECRETS = re.compile(r"\.env|credentials|(^|/)\.[\[*?]", re.I)  # mêmes fichiers que les interdictions de malo.py
IGNORES = {".git", "__pycache__", "node_modules", ".venv", "venv"}
MAX_DOSSIERS = 2000
REFUS_AVANT_QUESTION = 2
MAX_REFUS = 200  # refus gardés par conversation
SANS_I = "Lance Python sans les options -I, -E ni -S : il est alors accepté sans déranger l'utilisateur."
DEHORS = "Reste dans le dossier du projet, y compris pour les fichiers provisoires. Pour lire une page web : curl -s ADRESSE | python -c \"...\", sans fichier intermédiaire."
SIMPLE = "Utilise des commandes simples : ni variable, ni « for », ni « $( ) », ni redirection vers un fichier. Pour une boucle, un calcul ou un fichier à écrire : un programme Python collé avec <<'PY', ou l'outil Write."
CORRIGER = " Ne relance pas la même commande : corrige-la."
INSISTER = " Si l'utilisateur a vraiment demandé cela, relance exactement la même commande : il décidera."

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
    """Le mot tel que Bash le lira. Hors guillemets, « \\. » vaut « . » : sans cela « \\.\\./ » sortirait du dossier sans être vu."""
    return re.sub(r"\"((?:[^\"\\]|\\.)*)\"|'([^']*)'|\\(.)", lambda m: next(g for g in m.groups() if g is not None), mot, flags=re.S)


def _lieu(mot, ici):
    return (ici / re.sub(r"^/([a-zA-Z])(?=/|$)", r"\1:/", mot)).resolve()


def _options(mots):
    """Options données à Python lui-même, avant le programme."""
    options, suite = [], iter(mots)
    for m in suite:
        if not m.startswith("-") or m in ("-", "-c", "-m"):
            break
        options.append(m)
        if m in ("-X", "-W"):  # leur valeur est le mot suivant
            next(suite, None)
    return options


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
    return colle or "-V" in mots  # sans programme collé, Python lancerait ce qu'il reçoit : une page web, par exemple


def _page_web(mots, ici, projet):
    """Lecture d'une page publique, sans envoi de fichier ni adresse de ce PC ou du réseau local. Renvoie (acceptée, conseil)."""
    options, adresses, conseil = iter(mots), 0, ""
    lecture_seule = any(re.fullmatch(r"-[sSLfiI]*G[sSLfiI]*|--get", o) for o in mots)  # sans cela, curl envoie un formulaire
    for o in options:
        if o in CURL_VALEUR:
            if next(options, "@").startswith("@"):
                return False, ""
        elif o == "--data-urlencode":
            if not lecture_seule or not CURL_QUESTION.match(next(options, "")):
                return False, ""
        elif o in ("-o", "--output"):
            fichier = next(options, "")
            lieu = _lieu(fichier, ici)
            if fichier == "/dev/null":
                continue
            if not fichier or not lieu.is_relative_to(projet):
                conseil = DEHORS
            elif any(p.startswith(".") for p in lieu.relative_to(projet).parts):  # réglages de l'agent, secrets
                return False, ""
        elif ADRESSE_WEB.match(o):
            adresses += 1
        elif not CURL_SIMPLES.fullmatch(o):
            return False, ""
    return adresses > 0 and not conseil, conseil


def _contient_un_secret(projet):
    for n, (_, dossiers, fichiers) in enumerate(os.walk(projet)):
        dossiers[:] = [d for d in dossiers if d not in IGNORES]
        if n > MAX_DOSSIERS or any(SECRETS.search(f) for f in fichiers):
            return True
    return False


def examiner(commande, projet, ici=None):
    """(acceptée, conseils pour l'agent). Ni l'un ni l'autre : les règles habituelles décident."""
    commandes, ici = _decouper(commande), ici or projet
    if commandes is None:
        return False, [SIMPLE]
    if not commandes or not ici.is_relative_to(projet) or any(mots[0] not in CONNUS for mots, _ in commandes):
        return False, []
    contenu, conseils = False, []
    for mots, colle in commandes:
        nom, suite = mots[0], mots[1:]
        if nom in PYTHON:
            if not _python(suite, colle):
                if not any(PYTHON_SANS_LIMITE.fullmatch(o) for o in _options(suite)):
                    return False, []
                conseils.append(SANS_I)
            continue
        if colle:
            return False, []
        if nom in TEXTE or nom == "pytest":
            continue
        if nom == "curl":
            bon, conseil = _page_web(suite, ici, projet)
            if not bon and not conseil:
                return False, []
            conseils += [conseil] if conseil else []
            continue
        if nom == "cd":
            if len(suite) != 1 or suite[0].startswith("-"):
                return False, []
            if _lieu(suite[0], ici).is_relative_to(projet):
                ici = _lieu(suite[0], ici)
            else:
                conseils.append(DEHORS)
            continue
        contenu = contenu or nom in CONTENU
        for mot in suite:
            if SECRETS.search(mot) or (nom == "find" and FIND_AGIT.match(mot)) or (nom == "sort" and SORT_ECRIT.match(mot)):
                return False, []
            if mot.startswith("-"):
                if re.search(r"\.\.|[/:]", mot):  # adresse collée à une option
                    return False, []
            elif mot != "/dev/null" and not _lieu(mot, ici).is_relative_to(projet):
                conseils.append(DEHORS)
    if contenu and _contient_un_secret(projet):
        return False, []
    return not conseils, list(dict.fromkeys(conseils))


def accepter(commande, projet, ici=None):
    return examiner(commande, projet, ici)[0]


def lecture(entree, projet):
    """Conseils pour les outils Read, Grep et Glob : l'agent ne fouille pas le reste du PC sans raison."""
    chemin = entree.get("file_path") or entree.get("path")
    if not chemin:
        return []
    lieu = _lieu(str(chemin), projet)
    permis = [projet, pathlib.Path(tempfile.gettempdir()).resolve(), pathlib.Path(os.environ.get("CLAUDE_CONFIG_DIR") or projet).resolve()]
    return [] if any(lieu.is_relative_to(p) for p in permis) else [DEHORS]


def refus_precedents(session, demande):
    """Nombre de fois où cette demande a déjà été refusée dans la conversation. Retient celle-ci."""
    dossier = pathlib.Path(os.environ.get("CLAUDE_CONFIG_DIR") or tempfile.gettempdir()) / "accord"
    f = dossier / (re.sub(r"[^\w-]", "", session) + ".json")
    marque = hashlib.sha256(demande.encode("utf-8", "replace")).hexdigest()
    try:
        refus = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        refus = []
    deja = refus.count(marque)
    if deja < REFUS_AVANT_QUESTION:
        dossier.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps([*refus, marque][-MAX_REFUS:]), encoding="utf-8")
    return deja


def main():
    j = json.loads(sys.stdin.buffer.read())
    dossier = os.environ.get("MALO_DOSSIER")  # absent : la limite n'est pas en place, donc rien n'est accepté
    if not dossier:
        return
    projet, entree = pathlib.Path(dossier).resolve(), j.get("tool_input") or {}
    if j.get("tool_name") == "Bash":
        bonne, conseils = examiner(str(entree.get("command", "")), projet, pathlib.Path(j.get("cwd") or projet).resolve())
        demande = str(entree.get("command", ""))
    else:
        bonne, conseils = False, lecture(entree, projet) if j.get("tool_name") in ("Read", "Grep", "Glob") else []
        demande = json.dumps([j.get("tool_name"), entree], sort_keys=True)
    if bonne:
        r = {"permissionDecision": "allow", "permissionDecisionReason": "Sans risque dans le dossier de travail"}
    elif conseils and (deja := refus_precedents(str(j.get("session_id", "")), demande)) < REFUS_AVANT_QUESTION:
        r = {"permissionDecision": "deny", "permissionDecisionReason": " ".join(conseils) + (INSISTER if deja else CORRIGER)}
    else:
        return
    sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", **r}}))


if __name__ == "__main__":
    main()
