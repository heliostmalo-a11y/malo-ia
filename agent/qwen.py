"""Agent de codage du bouton « Coder » : Qwen Code, le programme de l'équipe Qwen, branché sur l'IA locale de Malo-IA.

Facultatif : installé par l'utilisateur avec npm. Sa configuration est à part, dans le dossier « qwen » de Malo-IA. Rien n'est envoyé hors du PC par ce lancement :
statistiques, mises à jour et catalogue de modèles sont coupés.
"""

import ctypes
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import threading

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import config  # noqa: E402
from agent import accord_qwen, boucle, debit, malo  # noqa: E402

DOSSIER = config.BASE / "qwen"
PROGRAMME = DOSSIER / "programme" / "node_modules" / "@qwen-code" / "qwen-code" / "cli-entry.js"
MAISON = DOSSIER / "config"  # réglages et conversations de Qwen Code
MODELE = "malo-ia"
INSTALLER = "npm install -g --ignore-scripts @qwen-code/qwen-code@0.34.0"
CLE = "MALO_CLE"  # nom d'une variable : Qwen Code exige une clé, le moteur local l'ignore
DELAI_REPONSE_MS = 600000
MAX_REPONSE = 16384
MODE, MODE_FICHIERS = "default", "auto-edit"
OUTILS = ("edit", "write_file", "read_file", "grep_search", "glob", "run_shell_command", "ask_user_question", "task_stop")
# Le reste est retiré : Internet, sous-agents, images, planification. Moins de texte à lire pour l'IA, moins de surprises.
OUTILS_RETIRES = (
    "exec zoom_image list_directory todo_write save_memory manage_memory search_memory agent skill exit_plan_mode enter_plan_mode web_fetch web_search "
    "image_gen video_gen lsp ask_user_question_async wait_for_user_input cron_create cron_list cron_delete autofix_pr loop_wakeup create_sub_session "
    "list_sub_sessions wait_sub_sessions list_agents get_context_remaining task_create task_update task_list team_create team_delete team_plan_approval "
    "request_shutdown send_message monitor notebook_edit tool_call tool_search read_mcp_resource mcp_events subscribe_mcp_event advisor enter_worktree "
    "exit_worktree workflow artifact record_artifact record_source report_findings get_goal update_goal propose_goal display_image prune_tool_result"
).split()
A_DEMANDER = ("rm", "rmdir", "mv", "sed", "pip", "pip3")  # passe avant toute acceptation automatique
CONSIGNES_AUTO = (
    " Mode sans accord : pour ne pas faire attendre l'utilisateur, reste dans le dossier du projet, y compris pour chercher des fichiers. "
    "Le terminal est Bash, jamais PowerShell. Écris des commandes simples, sans variable, sans « for » ni « $( ) ». Pour écrire un fichier : l'outil write_file, ou Python. "
    "Lance Python sans les options -I, -E ni -S."
)


def reglages(contexte, en_boucle, auto, confiance_a_demander=False):
    """Réglages imposés pour ce lancement : ils passent avant ceux de l'utilisateur et ceux du projet."""
    controle = malo._crochet(accord_qwen)
    # « block » : si ce contrôle tombe en panne, le fichier n'est pas écrit.
    crochets = {"PreToolUse": [{"matcher": "^(edit|write_file)$", "hooks": [{**controle, "onFailure": "block"}]}]}
    if auto:
        crochets["PreToolUse"].append({"matcher": "^(run_shell_command|read_file|grep_search|glob)$", "hooks": [controle]})
        crochets["PermissionRequest"] = [{"matcher": "^run_shell_command$", "hooks": [controle]}]
    if en_boucle:
        crochets.update({e: [{"hooks": [malo._crochet(boucle, str(DOSSIER / "boucle"))]}] for e in ("UserPromptSubmit", "Stop")})
    return {
        "general": {"enableAutoUpdate": False, "language": "fr", "outputLanguage": "French", "gitCoAuthor": {"commit": False, "pr": False}},
        "privacy": {"usageStatisticsEnabled": False},
        "telemetry": {"enabled": False},
        "security": {"auth": {"selectedType": "openai"}, "folderTrust": {"enabled": confiance_a_demander}},
        "modelProviders": {
            "openai": [
                {
                    "id": MODELE,
                    "name": "Malo-IA (Qwen local)",
                    "envKey": CLE,
                    "baseUrl": "http://127.0.0.1:%d/v1" % config.C["port_moteur"],
                    "generationConfig": {
                        "timeout": DELAI_REPONSE_MS,
                        "contextWindowSize": contexte,
                        "samplingParams": {"max_tokens": min(MAX_REPONSE, contexte // 4)},
                    },
                }
            ]
        },
        "model": {"name": MODELE, "catalogRefresh": False},
        "tools": {"approvalMode": MODE_FICHIERS if en_boucle or auto else MODE, "disabled": list(OUTILS_RETIRES), "shell": {"enableInteractiveShell": False}},
        # Sans aucune règle « allow », Qwen Code retire le terminal quand il est lancé pour une seule demande.
        "permissions": {"allow": ["run_shell_command(python --version)"] if auto else [], "ask": ["Bash(%s *)" % c for c in A_DEMANDER], "deny": ["Read(**/.env)", "Read(**/.credentials.json)"]},
        # Résumés et suggestions préparés en arrière-plan : ils occuperaient la carte graphique pendant le codage.
        "memory": {"enableManagedAutoMemory": False, "enableManagedAutoDream": False},
        "ui": {
            "allowedApprovalModes": ["plan", MODE, MODE_FICHIERS],  # sans « yolo », qui accepte tout, partout
            "enableFollowupSuggestions": False,
            "hideTips": True,
            "hideWindowTitle": True,  # le titre sert à afficher la vitesse (titrer)
            # Sinon Qwen Code prend la souris et l'écran : plus de sélection ni de copier-coller habituels dans la fenêtre.
            "mouseTracking": False,
            "useTerminalBuffer": False,
            "statusLine": malo.LIGNE["statusLine"],
        },
        "hooks": crochets,
    }


def environnement(fichier_reglages, dossier, bash):
    """Sans les clés d'IA en ligne du PC : seule l'IA locale doit répondre."""
    e = {k: v for k, v in os.environ.items() if not k.upper().startswith(("OPENAI_", "ANTHROPIC_", "CLAUDE", "QWEN_", "DASHSCOPE_", "GEMINI_", "GOOGLE_"))}
    e.update(
        {
            CLE: "local",
            accord_qwen.PROJET: str(dossier),
            "QWEN_HOME": str(MAISON),
            "QWEN_CODE_SYSTEM_SETTINGS_PATH": str(fichier_reglages),
            "QWEN_CODE_MODELS_DEV": "off",
            "QWEN_USAGE_STATISTICS_ENABLED": "false",
            "QWEN_CODE_STOP_HOOK_BLOCK_CAP": str(boucle.MAX_RELANCES + 1),  # c'est boucle.py qui décide quand s'arrêter
        }
    )
    if bash:
        e["MSYSTEM"] = "MINGW64"  # Qwen Code passe alors par « bash », le seul terminal que accord.py sait vérifier
        # Il prend le premier bash.exe du PATH : hors de Git Bash, c'est celui de Windows (Linux), qui fait échouer chaque commande.
        e["PATH"] = str(malo.git_bash().parent) + os.pathsep + e.get("PATH", "")
        e[accord_qwen.BASH] = "1"
    return e


def conversations(dossier):
    """Conversations de l'agent dans ce dossier, rangées par Qwen Code sous un nom tiré de l'adresse."""
    nom = re.sub(r"[^a-zA-Z0-9]", "-", str(dossier)).lower()
    return [f for d in (MAISON / "projects").glob("*") if d.name.lower() == nom for f in (d / "chats").glob("*.jsonl")]


def programme():
    """cli-entry.js de Qwen Code : celui du dossier de Malo-IA, sinon celui installé par « npm install -g ». None sinon."""
    if PROGRAMME.is_file():
        return PROGRAMME
    trouve = shutil.which("qwen")
    if not trouve:
        return None
    p = pathlib.Path(trouve).parent / "node_modules" / "@qwen-code" / "qwen-code" / "cli-entry.js"
    return p if p.is_file() else None


def installe():
    return bool(shutil.which("node") and programme())


def empechement():
    """(code, explication) si l'agent ne peut pas marcher sur ce PC, sinon None."""
    refus = malo.empechement_ia()
    if refus:
        return refus
    if not installe():
        return 3, "Qwen Code est introuvable sur ce PC. Il faut Node.js 22 ou plus, puis, dans PowerShell :\n\n    " + INSTALLER
    return None


def commande(options, modele):
    identite = (
        "Identité : tu es Malo-IA, une IA locale qui tourne sur ce PC, sans service en ligne. Ton modèle est %s. "
        "Qwen Code est seulement le logiciel qui t'affiche. Si on te demande ton nom ou ton modèle, réponds cela."
    ) % modele
    en_boucle, auto = malo.BOUCLE in options, malo.AUTO in options
    identite += (boucle.CONSIGNES if en_boucle else "") + (CONSIGNES_AUTO if auto else "")
    reste = [o for o in options if o not in (malo.BOUCLE, malo.AUTO)]
    return [shutil.which("node"), str(programme()), "--append-system-prompt", identite, *reste]


def preparer(contexte, en_boucle, auto, dossier):
    """Écrit les réglages de ce lancement. Un fichier par choix : deux fenêtres ouvertes ne se gênent pas."""
    MAISON.mkdir(parents=True, exist_ok=True)
    consignes = MAISON / "QWEN.md"
    if not consignes.exists():
        consignes.write_text(malo.CONSIGNES.replace("utilise des commandes PowerShell", "les commandes passent par le terminal Bash"), encoding="utf-8")
    f = DOSSIER / ("lancement%s%s.json" % ("-boucle" if en_boucle else "", "-auto" if auto else ""))
    # Un projet venu d'ailleurs peut contenir des réglages qui lancent un programme : Qwen Code demande alors s'il est de confiance.
    a_demander = any((dossier / n).exists() for n in (".qwen", ".mcp.json"))
    f.write_text(json.dumps(reglages(contexte, en_boucle, auto, a_demander), ensure_ascii=False, indent=1), encoding="utf-8")
    return f


def titrer(fin, ecrire=None):
    """La vitesse dans le titre de la fenêtre : Qwen Code masque sa ligne du bas dès qu'il affiche une question."""
    ecrire = ecrire or ctypes.windll.kernel32.SetConsoleTitleW
    while not fin.is_set():
        ecrire("%s  —  %s" % (debit.lire({}), config.NOM))
        fin.wait(malo.RAFRAICHIR)


def main(options):
    ici = pathlib.Path.cwd().resolve()
    maison = pathlib.Path.home().resolve()
    if ici == pathlib.Path(ici.anchor) or ici == maison or ici in maison.parents:
        print("Placez-vous d'abord dans le dossier de travail, par exemple :  cd D:\\MonProjet")
        print("Lancé ici, l'agent aurait accès à tout le disque ou à tout votre dossier personnel.")
        return 2
    refus = empechement()
    if refus:
        print(refus[1])
        return refus[0]
    if not malo.pret() and not (malo.ICONE.exists() and malo.ouvrir_malo()):
        print("Malo-IA ne répond pas. Ouvrez-la avec son icône, puis recommencez.")
        return 4
    bash, auto = malo.bash_present(), malo.AUTO in options
    env = environnement(preparer(malo.contexte_actuel(), malo.BOUCLE in options, auto, ici), ici, bash)
    if auto:
        malo.limiter(env, ici)
    if malo.SUITE in options and len(conversations(ici)) > 1:  # la dernière n'est pas toujours la bonne : l'utilisateur choisit
        options = [malo.LISTE_SUITES if o == malo.SUITE else o for o in options]
    fin = threading.Event()
    threading.Thread(target=titrer, args=(fin,), daemon=True).start()
    try:
        return subprocess.run(commande(options, malo.modele_charge()), env=env).returncode
    finally:
        fin.set()


if __name__ == "__main__":
    arguments = sys.argv[1:]
    seule = malo.FENETRE in arguments
    if seule:
        arguments.remove(malo.FENETRE)
    try:
        code = main(arguments)
    except KeyboardInterrupt:
        code = 130
    if seule and code:  # sinon la fenêtre se fermerait avant qu'on ait lu l'explication
        try:
            input("\nAppuyez sur Entrée pour fermer cette fenêtre.")
        except (EOFError, KeyboardInterrupt):
            pass
    sys.exit(code)
