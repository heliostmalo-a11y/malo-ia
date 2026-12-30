"""Ligne du bas de la fenêtre de l'agent : vitesse de l'IA et place prise par la conversation."""

import json
import pathlib
import sys
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import config  # noqa: E402


def ligne(mesures, session):
    direct, faites = mesures.get("live") or {}, mesures.get("requests") or []
    if direct.get("state") == "generating" and direct.get("tok_s"):
        t = "Écrit : %d tokens/s" % round(direct["tok_s"])
    elif direct.get("state") == "reading":
        lus, total = direct.get("prompt_read"), direct.get("prompt_total")
        t = "Lit la conversation" + (" : %d %%" % (100 * lus // total) if lus and total else "…")
    else:
        vitesses = [(r["time"], r["decode_tok_s"]) for r in faites if r.get("decode_tok_s")]
        t = "Dernière réponse : %d tokens/s" % round(max(vitesses)[1]) if vitesses else "En attente"
    rempli = (session.get("context_window") or {}).get("used_percentage")
    return t + ("  ·  Conversation remplie à %d %%" % rempli if rempli else "")


def lire(session):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/metrics" % config.C["port_page"], timeout=1.5) as r:
            return ligne(json.load(r), session)
    except (OSError, ValueError):
        return "%s ne répond pas" % config.NOM


def main():
    try:
        session = json.loads(sys.stdin.buffer.read() or b"{}")
    except ValueError:
        session = {}
    sys.stdout.buffer.write(lire(session).encode("utf-8"))


if __name__ == "__main__":
    main()
