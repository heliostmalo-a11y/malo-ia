"""Boucle de l'agent : le relance tant qu'il reste des étapes dans la liste du projet (A_FAIRE.md).

Appelé par Claude Code à chaque demande de l'utilisateur (UserPromptSubmit) et à chaque arrêt de l'agent (Stop).
C'est la liste qui décide, pas le modèle : une IA locale annonce trop vite que tout est fini.
La boucle s'arrête d'elle-même : liste terminée et vérifiée, question à l'utilisateur, plus aucun progrès, ou trop de relances.
"""

import hashlib
import json
import os
import pathlib
import re
import sys
import time

LISTE = "A_FAIRE.md"
MAX_RELANCES = 30
MAX_SANS_PROGRES = 3
MAX_VERIFICATIONS = 2
MAX_FICHIERS = 3000
DEBUT_DEMANDE = 30  # « continue » se dit au début ; plus loin, « terminer » peut être une fonction du logiciel demandé
IGNORES = {".git", "__pycache__", "node_modules", ".venv", "venv", ".claude", "dist", "build"}
ETAPE = re.compile(r"^\s*[-*]\s*\[([ xX?])\]\s*(.+?)\s*$", re.M)
REPRISE = re.compile(r"\b(continue\w*|reprend\w*|termine\w*|fini\w*|poursui\w*)\b", re.I)
ARRET = re.compile(r"\b(arr[eê]t\w*|stop\w*|pause)\b", re.I)
CONSIGNES = (
    " Mode boucle : pour toute demande de création ou de modification, écris d'abord le fichier A_FAIRE.md à la racine du projet, "
    "avec une ligne « - [ ] étape » par étape vérifiable ; la dernière étape est l'essai du logiciel. "
    "Fais les étapes une par une. Après chaque étape, vérifie-la puis coche-la : « - [x] étape ». Ne coche jamais une étape non faite ou non vérifiée. "
    "Si une étape demande une décision ou une action de l'utilisateur, écris « - [?] ta question » et arrête-toi. "
    "Tu es relancé tant qu'il reste une étape non cochée. Pour une simple question, réponds sans créer de liste."
)


def _empreinte(liste):
    try:
        return hashlib.sha256(liste.read_bytes()).hexdigest()
    except OSError:
        return ""


def _dernier_ecrit(projet):
    """Date du fichier le plus récent du projet, hors liste : dit si l'agent a travaillé."""
    recent = vus = 0
    for racine, dossiers, fichiers in os.walk(projet):
        dossiers[:] = [d for d in dossiers if d not in IGNORES]
        for f in fichiers:
            if f == LISTE and pathlib.Path(racine) == projet:
                continue
            vus += 1
            if vus > MAX_FICHIERS:
                return recent
            try:
                recent = max(recent, os.stat(os.path.join(racine, f)).st_mtime)
            except OSError:
                pass
    return recent


def demande(projet, texte):
    """Nouvelle demande de l'utilisateur : la boucle repart de zéro."""
    return {
        "debut": time.time(),
        "liste": _empreinte(projet / LISTE),
        "reprise": bool(REPRISE.search((texte or "")[:DEBUT_DEMANDE])) and not ARRET.search(texte or ""),
        "relances": 0,
        "sans_progres": 0,
        "verifications": 0,
        "trace": "",
    }


def arret(projet, etat):
    """Décide si l'agent peut s'arrêter. Renvoie (relancer, message) et met « etat » à jour."""
    liste = projet / LISTE
    ecrit = _dernier_ecrit(projet)
    if not etat["reprise"] and _empreinte(liste) == etat["liste"]:
        if ecrit <= etat["debut"] or etat["relances"]:
            return False, ""  # simple question, ou demande d'arrêt : rien à poursuivre
        etat["relances"] = 1
        return True, "Tu as modifié des fichiers sans tenir la liste. Écris %s : « - [x] » pour ce qui est fait et vérifié, « - [ ] » pour ce qui reste." % LISTE
    try:
        etapes = ETAPE.findall(liste.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        etapes = []
    if not etapes:
        return False, ""
    questions = [t for c, t in etapes if c == "?"]
    if questions:
        return False, "Boucle en pause, l'agent attend votre réponse : " + questions[0]
    reste = [t for c, t in etapes if c == " "]
    if not reste and etat["verifications"] >= MAX_VERIFICATIONS:
        return False, "Boucle terminée : %d étapes cochées." % len(etapes)
    trace = "%s %s" % (_empreinte(liste), ecrit)
    etat["sans_progres"] = etat["sans_progres"] + 1 if trace == etat["trace"] else 0
    etat["trace"] = trace
    if not reste:
        if etat["verifications"] and etat["sans_progres"]:  # la vérification n'a rien changé : c'est fini
            return False, "Boucle terminée : %d étapes cochées." % len(etapes)
        etat["verifications"] += 1
        etat["relances"] += 1
        return True, (
            "Toutes les étapes sont cochées. Dernière vérification : relis la demande de l'utilisateur et les fichiers, essaie le logiciel ou ses tests. "
            "S'il manque quelque chose, ajoute une ligne « - [ ] » dans %s et fais-la. Sinon, ne modifie rien et résume ce qui est fait, ce qui a été essayé et ce qui ne l'a pas été." % LISTE
        )
    if etat["sans_progres"] >= MAX_SANS_PROGRES:
        return False, "Boucle arrêtée : plus de progrès. Il reste %d étape(s), dont : %s" % (len(reste), reste[0])
    if etat["relances"] >= MAX_RELANCES:
        return False, "Boucle arrêtée après %d relances. Il reste %d étape(s). Écrivez « continue » pour repartir." % (MAX_RELANCES, len(reste))
    etat["relances"] += 1
    return True, (
        "Il reste %d étape(s) dans %s. Continue avec : « %s ». Vérifie-la avant de la cocher. "
        "Si elle dépend de l'utilisateur, remplace « [ ] » par « [?] » avec ta question." % (len(reste), LISTE, reste[0])
    )


def main():
    j = json.loads(sys.stdin.buffer.read())
    projet = pathlib.Path(os.environ.get("CLAUDE_PROJECT_DIR") or j["cwd"])
    f = pathlib.Path(sys.argv[1]) / (re.sub(r"[^\w-]", "", j["session_id"]) + ".json")
    if j["hook_event_name"] == "UserPromptSubmit":
        etat, reponse = demande(projet, j.get("prompt")), None
    else:
        try:
            etat = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        relancer, message = arret(projet, etat)
        reponse = {"decision": "block", "reason": message} if relancer else {"systemMessage": message} if message else None
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(etat), encoding="utf-8")
    if reponse:
        sys.stdout.write(json.dumps(reponse))  # ASCII : aucun souci d'accents selon la console


if __name__ == "__main__":
    main()
