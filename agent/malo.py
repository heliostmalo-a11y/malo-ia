"""Commande « malo » : Claude Code branché sur l'IA locale de Malo-IA, avec sa propre configuration.

Les variables ne valent que pour ce lancement : le Claude habituel de l'utilisateur n'est pas modifié.
"""

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time
import urllib.request

import psutil

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import config  # noqa: E402
from agent import accord, boucle  # noqa: E402

ADRESSE = "http://127.0.0.1:%d" % config.C["port_page"]
DOSSIER = config.BASE / "agent"
PROGRAMME = config.APP / "malo_ia.pyw"
ICONES = (
    pathlib.Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / (config.NOM + ".lnk"),
    pathlib.Path.home() / "Desktop" / (config.NOM + ".lnk"),
)
INSTALLER_CLAUDE = "irm https://claude.ai/install.ps1 | iex"
OUTILS = "Bash,PowerShell,Read,Edit,Write,Glob,Grep"
OUTILS_AUTO = "Bash,Read,Edit,Write,Glob,Grep"  # accord.py ne sait vérifier que Bash : PowerShell poserait des questions
ATTENTE_OUVERTURE = 240
BOUCLE = "--boucle"  # l'agent continue jusqu'au bout de sa liste d'étapes
AUTO = "--auto"  # fichiers du projet et programmes Python lancés sans demander, sans pouvoir écrire hors du dossier
RAFRAICHIR = 2  # secondes entre deux mises à jour de la vitesse affichée
LIGNE = {
    "statusLine": {
        "type": "command",
        "command": '"%s" -E -X utf8 "%s"' % (pathlib.Path(sys.executable).as_posix(), (config.APP / "agent" / "debit.py").as_posix()),
        "refreshInterval": RAFRAICHIR,
    }
}
CONSIGNES_AUTO = (
    " Mode sans accord : pour ne pas faire attendre l'utilisateur, reste dans le dossier du projet, y compris pour chercher des fichiers. "
    "Toutes les commandes passent par l'outil Bash : PowerShell n'est pas disponible dans ce mode, même si une autre consigne en parle. Écris des commandes simples, sans variable, sans « for » ni « $( ) ». Pour écrire un fichier : l'outil Write, ou Python. "
    "Lance Python sans les options -I, -E ni -S."
)
LIMITE = config.APP / "agent" / "limite"  # sitecustomize.py, chargé par chaque Python que l'agent lance
SUITE, LISTE_SUITES = "--continue", "--resume"  # options de Claude Code : dernière conversation du dossier, ou choix dans une liste
FENETRE = "--fenetre"  # ajouté par le bouton « Coder » : la fenêtre n'appartient qu'à l'agent
# Imposé à chaque lancement : Claude Code propose de rendre le mode automatique permanent, or une IA locale juge mal les risques.
MODE = "manual"
MODE_FICHIERS = "acceptEdits"  # choisi par l'utilisateur avec la boucle ou l'acceptation : fichiers du projet écrits sans demander
CONSIGNES = """# Consignes de l'agent Malo-IA

- Réponds toujours en français, brièvement.
- Le PC est sous Windows 11 : utilise des commandes PowerShell.
- Lis un fichier avant de le modifier. Ne modifie que ce qui est demandé.
- Avant de supprimer, déplacer ou écraser un fichier, dis lequel et attends l'accord.
- Après une modification, vérifie le résultat et dis honnêtement s'il est bon.
- Si tu ne sais pas, dis-le. N'invente ni commande, ni fichier, ni résultat.
"""


def pret():
    try:
        with urllib.request.urlopen(ADRESSE + "/health", timeout=3) as r:
            return r.status == 200
    except OSError:
        return False


def ouvrir_malo():
    icone = next((i for i in ICONES if i.is_file()), None)
    if not icone:
        return False
    print("Malo-IA est fermée : je l'ouvre (une minute ou plus)…", flush=True)
    # Par l'Explorateur : lancée d'ici, Malo-IA se refermerait avec la commande.
    subprocess.run(["explorer.exe", str(icone)])
    debut = time.time()
    while time.time() - debut < ATTENTE_OUVERTURE:
        if pret():
            return True
        if time.time() - debut > 15 and not malo_lancee():
            return False
        time.sleep(2)
    return False


def malo_lancee():
    for p in psutil.process_iter(["name", "cmdline"]):
        if (p.info["name"] or "").lower().startswith("python") and any(str(a).lower() == str(PROGRAMME).lower() for a in p.info["cmdline"] or []):
            return True
    return False


def preparer(dossier=DOSSIER):
    """Configuration propre à l'agent. Les fichiers déjà présents sont gardés : l'utilisateur peut les adapter."""
    dossier.mkdir(parents=True, exist_ok=True)
    for nom, contenu in (
        ("CLAUDE.md", CONSIGNES),
        (".claude.json", json.dumps({"hasCompletedOnboarding": True, "hasSeenAutoDefaultNudge": True, "theme": "dark"})),
        ("settings.json", json.dumps({"permissions": {"defaultMode": "default", "deny": ["Read(**/.env)", "Read(**/.credentials.json)"]}}, indent=1)),
    ):
        if not (dossier / nom).exists():
            (dossier / nom).write_text(contenu, encoding="utf-8")


def environnement(contexte, dossier=DOSSIER):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE_CODE_", "CLAUDECODE"))}
    e.update(
        CLAUDE_CONFIG_DIR=str(dossier),
        ANTHROPIC_BASE_URL=ADRESSE,
        ANTHROPIC_AUTH_TOKEN="local",  # exigé par Claude Code, ignoré par le moteur
        CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
        DISABLE_AUTOUPDATER="1",
        DISABLE_TELEMETRY="1",
        CLAUDE_CODE_USE_POWERSHELL_TOOL="1",
        CLAUDE_CODE_MAX_CONTEXT_TOKENS=str(contexte),
        CLAUDE_CODE_MAX_OUTPUT_TOKENS=str(min(8192, contexte // 4)),
    )
    for k in ("ANTHROPIC_MODEL", "ANTHROPIC_SMALL_FAST_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL", "ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_HAIKU_MODEL"):
        e[k] = "malo-ia"
    return e


def limiter(e, dossier):
    """Les programmes Python de l'agent n'écrivent que dans ce dossier et dans le dossier temporaire."""
    e["MALO_DOSSIER"] = str(dossier)
    e["PYTHONPATH"] = os.pathsep.join(x for x in (str(LIMITE), e.get("PYTHONPATH")) if x)
    return e


def conversations(dossier):
    """Conversations de l'agent dans ce dossier. Claude Code range ses conversations sous un nom tiré de l'adresse."""
    return list((DOSSIER / "projects" / re.sub(r"[^a-zA-Z0-9]", "-", str(dossier))).glob("*.jsonl"))


def suite_a_choisir(options, dossier):
    """La dernière conversation n'est pas toujours la bonne : s'il y en a plusieurs, l'utilisateur choisit."""
    return [LISTE_SUITES if o == SUITE and len(conversations(dossier)) > 1 else o for o in options]


def modele_charge():
    try:
        with urllib.request.urlopen(ADRESSE + "/v1/models", timeout=5) as r:
            return str(json.load(r)["data"][0]["id"])
    except (OSError, ValueError, KeyError, IndexError):
        return "inconnu"


def _regles(*commandes):
    return ["%s(%s)" % (outil, c) for outil in ("Bash", "PowerShell") for c in commandes]


def _crochet(module, *suite):
    # -E : ces programmes appartiennent à Malo-IA, la limite du dossier de travail ne les concerne pas.
    return {"type": "command", "command": sys.executable, "args": ["-E", "-X", "utf8", str(pathlib.Path(module.__file__).resolve()), *suite], "timeout": 60}


def reglages_lancement(en_boucle, auto):
    """Réglages ajoutés pour ce lancement seulement. « ask » passe avant « allow » : suppressions et installations demandent toujours l'accord."""
    r = {"permissions": {"ask": _regles("rm *", "rmdir *", "mv *", "sed *", "Remove-Item *", "Clear-Content *", "Move-Item *", "pip *", "* pip *", "* -m venv *", "* -m ensurepip*", "py* -I*", "py* -E*", "py* -S*")}}
    r.update(LIGNE)
    if auto:
        r["permissions"]["allow"] = _regles("python *", "py *", "pytest *")
        r["hooks"] = {"PreToolUse": [{"matcher": "Bash|Read|Grep|Glob", "hooks": [_crochet(accord)]}]}
    if en_boucle:
        crochet = _crochet(boucle, str(DOSSIER / "boucle"))
        r.setdefault("hooks", {}).update({e: [{"hooks": [crochet]}] for e in ("UserPromptSubmit", "Stop")})
    return r


def git_bash():
    """Le bash.exe de Git Bash, ou None."""
    impose, git = os.environ.get("CLAUDE_CODE_GIT_BASH_PATH"), shutil.which("git")
    dossiers = list(pathlib.Path(git).resolve().parents)[:4] if git else []
    dossiers += [pathlib.Path(os.environ[v]) / "Git" for v in ("ProgramFiles", "ProgramFiles(x86)") if os.environ.get(v)]
    essais = ([pathlib.Path(impose)] if impose else []) + [d / "bin" / "bash.exe" for d in dossiers]
    return next((b for b in essais if b.is_file()), None)


def bash_present():
    """Git Bash est-il installé ? Sans lui, Claude Code n'a que PowerShell."""
    return bool(git_bash())


def commande(claude, options, modele="inconnu", en_boucle=False, auto=False):
    # Sans cette phrase, le modèle répète le texte de Claude Code et se présente comme Claude.
    identite = (
        "Identité : tu es Malo-IA, une IA locale qui tourne sur ce PC, sans service en ligne. Ton modèle est %s. "
        "Claude Code est seulement le logiciel qui t'affiche : tu n'es pas Claude et tu n'es pas fait par Anthropic. "
        "Si on te demande ton nom ou ton modèle, réponds cela."
    ) % modele
    mode, plus = MODE, ["--settings", json.dumps(LIGNE)]
    if en_boucle or auto:
        mode, plus = MODE_FICHIERS, ["--settings", json.dumps(reglages_lancement(en_boucle, auto))]
    if en_boucle:
        identite += boucle.CONSIGNES
    if auto:
        identite += CONSIGNES_AUTO
    return [claude, "--tools", OUTILS_AUTO if auto and bash_present() else OUTILS, "--strict-mcp-config", "--no-chrome", "--permission-mode", mode, *plus, "--append-system-prompt", identite, *options]


def contexte_actuel():
    try:
        return int(json.loads((config.BASE / "etat" / "reglages.json").read_text(encoding="utf-8"))["contexte"].rstrip("k")) * 1024
    except (OSError, ValueError, KeyError):
        return 65536


CONTEXTE_AGENT = 32768  # en dessous, les consignes de l'agent prennent presque toute la place


def famille_actuelle():
    try:
        return json.loads((config.BASE / "etat" / "reglages.json").read_text(encoding="utf-8"))["famille"]
    except (OSError, ValueError, KeyError):
        return ""


def trouver_claude():
    # Juste après son installation, Claude Code n'est pas toujours dans le PATH.
    seul = pathlib.Path.home() / ".local" / "bin" / "claude.exe"
    return shutil.which("claude") or (str(seul) if seul.is_file() else None)


def empechement_ia():
    """(code, explication) si l'IA choisie ne permet pas de coder, sinon None. Vaut pour les deux programmes d'agent."""
    if famille_actuelle() == "ollama":
        return 5, (
            "La commande malo ne marche pas avec la petite IA rapide : sa mémoire de conversation est trop courte pour cet usage.\n"
            "Pour l'utiliser, choisissez une autre IA dans l'onglet Réglages de Malo-IA."
        )
    if famille_actuelle() == "polystrata" and contexte_actuel() < CONTEXTE_AGENT:
        return 5, (
            "La mémoire de conversation de la petite IA savante est trop courte pour la commande malo.\n"
            "Dans l'onglet Réglages de Malo-IA, mettez « Longueur de texte retenue » sur « Moyenne », puis recommencez."
        )
    return None


def empechement():
    """(code, explication) si l'agent ne peut pas marcher sur ce PC ou avec l'IA choisie, sinon None."""
    refus = empechement_ia()
    if refus:
        return refus
    if not trouver_claude():
        return 3, (
            "Il manque Claude Code, le logiciel gratuit qui sert d'agent. Aucun compte n'est nécessaire avec l'IA locale.\n"
            "Pour l'installer, collez cette ligne dans PowerShell, puis recommencez :\n\n    " + INSTALLER_CLAUDE + "\n"
        )
    return None


def main():
    options = [o for o in sys.argv[1:] if o not in (BOUCLE, AUTO)]
    en_boucle, auto = BOUCLE in sys.argv[1:], AUTO in sys.argv[1:]
    ici = pathlib.Path.cwd()
    if ici == pathlib.Path(ici.anchor) or ici == pathlib.Path.home():
        print("Placez-vous d'abord dans le dossier de travail, par exemple :  cd D:\\MonProjet")
        print("Lancé ici, l'agent aurait accès à tout le disque ou à tout votre dossier personnel.")
        return 2
    refus = empechement()
    if refus:
        print(refus[1])
        return refus[0]
    if not pret() and not ouvrir_malo():
        print("Malo-IA ne répond pas. Ouvrez-la avec son icône, puis recommencez.")
        return 4
    preparer()
    env = environnement(contexte_actuel())
    if auto:
        limiter(env, ici)
    return subprocess.run(commande(trouver_claude(), options, modele_charge(), en_boucle, auto), env=env).returncode


if __name__ == "__main__":
    seule = FENETRE in sys.argv
    if seule:
        sys.argv.remove(FENETRE)
        sys.argv[1:] = suite_a_choisir(sys.argv[1:], pathlib.Path.cwd())
    try:
        code = main()
    except KeyboardInterrupt:
        code = 130
    if seule and code:  # sinon la fenêtre se fermerait avant qu'on ait lu l'explication
        try:
            input("\nAppuyez sur Entrée pour fermer cette fenêtre.")
        except (EOFError, KeyboardInterrupt):
            pass
    sys.exit(code)
