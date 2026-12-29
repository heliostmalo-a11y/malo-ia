"""Évite les demandes en trop avec « Accepter tout seul » : programme Python collé dans la commande.

Claude Code demande l'accord dès qu'un tel programme contient des accolades et des guillemets, même si Python est permis.
Appelé avant chaque commande Bash, il n'accepte que ces formes exactes, sans rien que Bash puisse transformer ou enchaîner :
    [cd "projet" &&] python - <<'PY' [2>&1] [| tail -20]      et      [cd "projet" &&] python -c "..."
Tout le reste suit les règles habituelles. Le programme reste limité au dossier de travail (limite/sitecustomize.py).
"""

import json
import os
import pathlib
import re
import sys

ENTREE = r"(?:cd (?P<g>[\"']?)(?P<dossier>[^\"'\n$`;&|<>\\]+)(?P=g) && )?(?:python|py)(?: -X utf8| -u| -B)*"
SORTIE = r"(?: 2>&1)?(?: \| (?:tail|head)(?: -n)? ?-?\d+)?"
COLLE = re.compile(ENTREE + r" - <<(?P<q>[\"'])(?P<fin>\w+)(?P=q)" + SORTIE)
DIRECT = re.compile(ENTREE + r" -c (?:\"(?:[^\"$`\\!]|\\[^\"$`!])*\"|'[^']*')" + SORTIE)


def _dans_le_projet(dossier, projet):
    d = re.sub(r"^/([a-zA-Z])(?=/|$)", r"\1:", dossier.strip())
    return (projet / d).resolve().is_relative_to(projet)


def accepter(commande, projet):
    commande = commande.replace("\r\n", "\n").strip()
    premiere, _, reste = commande.partition("\n")
    m = COLLE.fullmatch(premiere)
    if m:
        lignes = reste.split("\n")
        if lignes[-1] != m["fin"] or m["fin"] in lignes[:-1]:  # une commande suivrait la fin du programme
            return False
    else:
        m = DIRECT.fullmatch(commande)
    return bool(m) and (m["dossier"] is None or _dans_le_projet(m["dossier"], projet))


def main():
    j = json.loads(sys.stdin.buffer.read())
    dossier = os.environ.get("MALO_DOSSIER")  # absent : la limite n'est pas en place, donc rien n'est accepté
    if dossier and j.get("tool_name") == "Bash" and accepter(str(j["tool_input"].get("command", "")), pathlib.Path(dossier).resolve()):
        r = {"hookEventName": "PreToolUse", "permissionDecision": "allow", "permissionDecisionReason": "Programme Python limité au dossier de travail"}
        sys.stdout.write(json.dumps({"hookSpecificOutput": r}))


if __name__ == "__main__":
    main()
