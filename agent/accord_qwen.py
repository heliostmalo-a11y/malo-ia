"""« Accepter tout seul » pour Qwen Code : mêmes règles que accord.py, dans les mots de Qwen Code.

PreToolUse : renvoie un conseil à l'agent quand la commande peut être corrigée. PermissionRequest : dit oui, juste avant que
la question s'affiche, si la commande est sans risque dans le dossier de travail. Sinon il se tait et la question s'affiche.
Toute écriture hors du dossier de travail est montrée à l'utilisateur, dans tous les modes : Qwen Code, lui, l'accepterait.
"""

import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from agent import accord  # noqa: E402

BASH = "MALO_BASH"  # posé au lancement : sans Git Bash, les commandes ne peuvent pas être vérifiées
TERMINAL = "run_shell_command"
ECRITURE = {"edit", "write_file"}
PROJET = "MALO_PROJET"  # dossier de travail, posé à chaque lancement
PROTEGES = {".git", ".qwen", ".env"}  # y écrire changerait les droits de l'agent ou lancerait un programme plus tard


def ecriture(entree, projet, ici):
    """Demande l'accord de l'utilisateur si le fichier est hors du projet ou protégé."""
    lieu = (ici / str(entree.get("file_path", ""))).resolve()
    if not lieu.is_relative_to(projet):
        return {"permissionDecision": "ask", "permissionDecisionReason": "Ce fichier est hors du dossier de travail : %s" % lieu}
    if PROTEGES & {p.lower() for p in lieu.relative_to(projet).parts}:
        return {"permissionDecision": "ask", "permissionDecisionReason": "Ce fichier change des réglages ou contient des clés : %s" % lieu}
    return None


def decider(j, projet, bash):
    """Réponse à donner à Qwen Code, ou None pour laisser faire ses règles habituelles."""
    outil, entree, demande_accord = j.get("tool_name"), j.get("tool_input") or {}, j.get("hook_event_name") == "PermissionRequest"
    if outil == TERMINAL:
        if not bash:
            return None
        texte = str(entree.get("command", ""))
        ici = pathlib.Path(entree.get("directory") or j.get("cwd") or projet).resolve()
        bonne, conseils = accord.examiner(texte, projet, ici)
        if demande_accord:
            return {"decision": {"behavior": "allow"}} if bonne else None
        if accord.SECRETS.search(texte):
            return {"permissionDecision": "ask", "permissionDecisionReason": "Cette commande parle d'un fichier de mots de passe ou de clés."}
        repere = texte
    else:
        conseils, repere = accord.lecture(entree, projet), json.dumps([outil, entree], sort_keys=True)
    if demande_accord or not conseils:
        return None
    deja = accord.refus_precedents(str(j.get("session_id", "")), repere)
    if deja >= accord.REFUS_AVANT_QUESTION:
        return {"permissionDecision": "ask", "permissionDecisionReason": "L'agent insiste. " + " ".join(conseils)}
    return {"permissionDecision": "deny", "permissionDecisionReason": " ".join(conseils) + (accord.INSISTER if deja else accord.CORRIGER)}


def main():
    j = json.loads(sys.stdin.buffer.read())
    if j.get("tool_name") in ECRITURE:
        projet = pathlib.Path(os.environ[PROJET]).resolve()
        repondre(j, ecriture(j.get("tool_input") or {}, projet, pathlib.Path(j.get("cwd") or projet)))
        return
    dossier = os.environ.get("MALO_DOSSIER")  # absent : la limite n'est pas en place, donc rien n'est accepté
    if not dossier:
        return
    if os.environ.get("QWEN_HOME"):
        os.environ["CLAUDE_CONFIG_DIR"] = os.environ["QWEN_HOME"]  # accord.py y range ses refus et y permet la lecture
    repondre(j, decider(j, pathlib.Path(dossier).resolve(), os.environ.get(BASH) == "1"))


def repondre(j, r):
    if r:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": j.get("hook_event_name"), **r}}))


if __name__ == "__main__":
    main()
