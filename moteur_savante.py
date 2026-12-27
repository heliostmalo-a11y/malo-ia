"""Troisième moteur, pour les PC modestes : la petite IA de 26 milliards de paramètres, avec PolyStrata.

La page, l'API et les outils sont ceux de Strata, lancés par « lanceur_savante.py ». Seul le programme de calcul change."""

import json
import os
import pathlib
import shutil
import subprocess
import time
import urllib.request
from ctypes import WinDLL, wintypes

import psutil

import config
import pannes
import reglages as R
import telechargement
from moteur_ollama import attacher

FAMILLE = "polystrata"
MODELE = "UD-Q2_K_XL"
DOSSIER = config.BASE / "polystrata"
PROGRAMME = DOSSIER / "programme"
NVIDIA = DOSSIER / "nvidia"
VOCABULAIRE = DOSSIER / "vocabulaire"
PROFIL = DOSSIER / "profil.txt"
CONFIG = DOSSIER / "config.json"
POIDS = DOSSIER / "Inkling-2-Mini-UD-Q2_K_XL.gguf"
DLL = ("cublas64_13.dll", "cublasLt64_13.dll")
SOURCE_IA = {
    "adresse": "https://huggingface.co/unsloth/Inkling-2-Mini-GGUF/resolve/8078d149286eec7193795413b9e0643da6d11fa1/Inkling-2-Mini-UD-Q2_K_XL.gguf",
    "octets": 9138716608,
    "sha256": "b42841608ea380ddde5a3f1125081357128a3c71b80d006246de4e31292fc6c1",
}
SOURCE_PROGRAMME = {
    "adresse": "https://github.com/simplexai-labs/PolyStrata/releases/download/v0.2.20-poly.18/strata-poly-windows-x64-932700327a247a50.zip",
    "octets": 141403554,
    "sha256": "963bcf47bf0670d9e422ac0569669d0fc5ae93736b1619c52b5009f5e760e701",
}
# La bibliothèque de calcul de NVIDIA, dans le paquet publié par NVIDIA. Inutile si le moteur de Strata l'a déjà apportée.
SOURCE_NVIDIA = {
    "adresse": "https://files.pythonhosted.org/packages/f3/91/bda39230b7a4c102bb724c21b50823efc63544490a885fea0b604911c0ab/nvidia_cublas-13.0.2.14-py3-none-win_amd64.whl",
    "octets": 401887280,
    "sha256": "5f7a90456b1392db60e28719547ba6e00696bfa81304b6887cf287f9edf2c1d7",
}
PILOTE_MINIMAL = "580.65"  # comme le moteur de Strata compilé avec la même version de CUDA
CONTEXTES = [8192, 16384, 32768]
PETITE_CARTE = 10 * 2**30
# Conseillés par PolyStrata pour une petite carte : moins de transferts, environ 98 % de mots identiques.
# « vram-pool » déplace la mémoire de la carte vers la conversation quand elle s'allonge. Un long texte a été refusé une fois sans lui, carte pleine.
OPTIONS_PETITE_CARTE = ["--attn-requant", "q5_k", "--loop-bf16", "--tail-skip", "4", "--vram-pool"]
RESERVE_MINIMALE = 256  # Mio, limite du moteur
DELAI_DEMARRAGE = 600

serveur = travail = None


def nvidia():
    """Dossier qui contient la bibliothèque de NVIDIA, ou None."""
    for d in [NVIDIA, *(p.parent for p in sorted((config.BASE / "components").glob("**/" + DLL[0]), reverse=True))]:
        if all((d / n).is_file() for n in DLL):
            return d
    return None


def installe():
    return CONFIG.is_file() and (PROGRAMME / "strata-poly.exe").is_file() and POIDS.is_file() and nvidia() is not None


def fiche():
    """Entrée ajoutée à la liste des modèles de Strata, au même format."""
    sources = [(POIDS, SOURCE_IA), (PROGRAMME, SOURCE_PROGRAMME), (nvidia(), SOURCE_NVIDIA)]
    complet = installe()  # la taille est alors celle sur le disque, sinon ce qui reste à télécharger
    return {
        "famille": FAMILLE,
        "titre": "Petite IA savante",
        "modele": MODELE,
        "tag": MODELE,
        "description": "Inkling-2-Mini avec le moteur PolyStrata. Ne lit pas les images.",
        "telechargement": sum(s["octets"] for f, s in sources if complet or not (f and f.exists())) / 1e9,
        "ram": 7,
        "verdict": "fits",
        "installe": complet,
        "dossier": str(DOSSIER),
        "config": str(CONFIG),
        "pieces": [],
        "contextes": CONTEXTES,
    }


# ---------------------------------------------------------------- installation
def refuser_pilote_ancien():
    version = (R.carte() or {}).get("pilote")
    if pannes.pilote_ancien(version, PILOTE_MINIMAL):
        raise R.Refus(pannes.pilote(version, PILOTE_MINIMAL))


def racine_strata():
    return pathlib.Path(R.STRATA).resolve().parent.parent


def python_strata(*arguments, **k):
    e = dict(R.ENV or os.environ, PYTHONNOUSERSITE="1", PYTHONUTF8="1")
    return [str(racine_strata() / "python" / "python.exe"), *map(str, arguments)], dict(env=e, creationflags=R.NW, stdin=subprocess.DEVNULL, **k)


def preparer_vocabulaire():
    """Le découpage en mots est dans le fichier de l'IA : l'outil de Strata l'en extrait."""
    R.tache.update(detail="Préparation de l'IA", fait=0, total=0)
    code = "import sys,pathlib;sys.path[:0]=[sys.argv[1]+'/tools',sys.argv[1]];import strata_tokenizer as t;t.extract_dir(*map(pathlib.Path,sys.argv[2:]))"
    a, k = python_strata("-c", code, racine_strata(), POIDS, VOCABULAIRE, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    p = subprocess.run(a, **k)
    if p.returncode or not (VOCABULAIRE / "vocab.json").is_file():
        raise R.echec("vocabulary could not be extracted: " + p.stderr[-300:])


def installer():
    refuser_pilote_ancien()
    CONFIG.unlink(missing_ok=True)  # réécrit seulement si tout le reste est bon
    if not (PROGRAMME / "strata-poly.exe").is_file():
        zip_ = DOSSIER / "programme.zip"
        telechargement.recuperer(SOURCE_PROGRAMME, zip_, "du moteur PolyStrata")
        telechargement.deballer(zip_, PROGRAMME, "du moteur PolyStrata")
        zip_.unlink()
    if not nvidia():
        zip_ = DOSSIER / "nvidia.zip"
        telechargement.recuperer(SOURCE_NVIDIA, zip_, "de la bibliothèque NVIDIA")
        telechargement.deballer(zip_, NVIDIA, "de la bibliothèque NVIDIA", lambda n: os.path.basename(n) if n.endswith((*DLL, "License.txt")) else None)
        zip_.unlink()
    # Un fichier copié depuis un autre disque a déjà son nom définitif : il est contrôlé de la même façon.
    partiel = POIDS.with_suffix(".part")
    if POIDS.exists():
        POIDS.replace(partiel)
    telechargement.recuperer(SOURCE_IA, partiel, "de l'IA")
    partiel.replace(POIDS)
    preparer_vocabulaire()
    if not PROFIL.exists():
        shutil.copyfile(config.APP / "profil_savante.txt", PROFIL)
    if not (PROGRAMME / "strata-poly.exe").is_file() or not nvidia():
        raise R.echec("the engine could not be started")
    CONFIG.write_text("{}", encoding="utf-8")


# ---------------------------------------------------------------- réglages et marche
def options(regl, carte):
    a = [
        "--model", str(POIDS), "--max-context", str(int(regl["contexte"].rstrip("k")) * 1024), "--kv", "fp8",
        "--expert-profile", str(PROFIL),
    ]  # fmt: skip
    if regl["reserve_vram"]:
        a += ["--vram-reserve-mib", str(max(RESERVE_MINIMALE, regl["reserve_vram"]))]
    if carte and carte["total"] < PETITE_CARTE:
        a += OPTIONS_PETITE_CARTE
    return a


def ecran_ailleurs():
    """Vrai si aucun écran n'est branché sur la carte NVIDIA, comme sur beaucoup de portables. Faux dans le doute."""
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=display_active,display_attached", "--format=csv,noheader"],
            creationflags=R.NW, capture_output=True, text=True, timeout=8,
        )  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return False
    return [x.strip() for x in r.stdout.strip().split(",")] == ["Disabled", "No"]


def ecrire_config(regl):
    a, e = options(regl, R.carte()), {}
    if ecran_ailleurs():
        e["STRATA_VRAM_PHYSICAL"] = "1"  # sinon Windows laisse environ 1 Go de la carte inutilisé
    for ligne in R.lignes_avance(regl["avance"]):
        nom, valeur = ligne.split("=", 1)
        if nom.isupper():
            e[nom] = valeur
        else:
            a += ["--" + nom, valeur]
    c = {
        "exe": str(PROGRAMME / "strata-poly.exe"),
        "args": a,
        "arch": "inkling2_loop",
        "tokenizer": str(VOCABULAIRE),
        "model_name": "Inkling-2-Mini 26B " + MODELE,
        "cwd": str(DOSSIER),
        "lib_dirs": [str(nvidia())],
        "log": str(config.ETAT / "moteur_savante.log"),
        "drafting": "off",
        "reasoning_effort": "none",
        "env": e,
    }
    t = CONFIG.with_suffix(".tmp")
    t.write_text(json.dumps(c, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(t, CONFIG)


def repond(port):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=2) as r:
            return bool(json.loads(r.read()).get("loaded"))
    except (OSError, ValueError):
        return False


def demarrer(regl, port=None):
    """Rend la main quand l'IA est prête."""
    global serveur, travail
    port = port or config.C["port_moteur"]
    arreter()
    debut = time.time()
    sortie = config.ETAT / "serveur_savante.log"
    a, k = python_strata(config.APP / "lanceur_savante.py", racine_strata(), "--engine", "strata", "--config", CONFIG, "--host", "127.0.0.1", "--port", port, "--no-api-key")
    with open(sortie, "w", encoding="utf-8") as f:
        p = serveur = subprocess.Popen(a, stdout=f, stderr=f, cwd=str(racine_strata()), **k)
    travail = attacher(p)
    while p.poll() is None and time.time() - debut < DELAI_DEMARRAGE:
        if repond(port):
            R.journal("petite IA savante : prête en %.0f s" % (time.time() - debut))
            return subprocess.CompletedProcess([], 0, "", "")
        time.sleep(0.3)
    arreter()
    return subprocess.CompletedProcess([], 1, "", sortie.read_text(encoding="utf-8", errors="replace")[-1500:])


def arreter():
    """Vrai si ce moteur tournait."""
    global serveur, travail
    actif = serveur is not None
    if actif:
        try:
            enfants = psutil.Process(serveur.pid).children(recursive=True)
        except psutil.Error:
            enfants = []
        serveur.terminate()
        # Privé de son serveur, le moteur se ferme seul après avoir enregistré les experts les plus utilisés.
        psutil.wait_procs(enfants, timeout=8)
        serveur.wait(10)
    if travail:
        WinDLL("kernel32").CloseHandle(wintypes.HANDLE(travail))  # Windows arrête alors ce qui resterait
    serveur = travail = None
    return actif
