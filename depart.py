"""Ouverture de l'IA : départ direct quand rien n'a changé, avancement lu dans les journaux du moteur, page d'attente.

Le départ complet (strata launch) recalcule la configuration et recontrôle les fichiers à chaque fois. Quand la demande,
les fichiers et les versions sont les mêmes qu'à la dernière ouverture réussie, « strata runtime start » suffit.
"""

import hashlib
import json
import os
import pathlib
import re
import threading
import time

import psutil

import config
import programmes

ETAT = config.ETAT
FICHIER = ETAT / "depart_direct.json"
STRATA_ETAT = ETAT / "Local" / "Strata"
VERSION = 1
MARGE_HORLOGE = 1  # la date d'un fichier peut être en retard de quelques millisecondes sur l'horloge
# Écrits par le moteur après chaque départ : leur changement ne dit rien sur la configuration.
CLES_VARIABLES = {"engine_ready_s"}
# Fichier que le moteur réécrit pendant l'usage (experts les plus demandés) et relit de lui-même à chaque départ.
CLE_HABITUDES = "expert_profile_save"
VRAM_GENANTE = 1.5 * 2**30
DUREES = ETAT / "durees_ouverture.json"
DUREE_INCONNUE = 30  # secondes, avant la première mesure sur ce PC
# (repère dans les journaux, pourcentage atteint, texte affiché)
REPERES = (
    (r"loading the vision encoder|loading the model \(", 25, "Démarrage du moteur…"),
    (r"strata: sm_\d+|memory guard:", 40, "Lecture du modèle…"),
    (r"expert cache \d+ slots", 52, "Remplissage de la carte graphique…"),
    (r"allocating .* cache complement", 58, "Mise en mémoire du modèle…"),
    (r"cache complement ready", 90, "Derniers réglages…"),
    (r"^ready: http", 98, "L'IA est prête."),
)
COUCHES = re.compile(r"cache complement through layer (\d+)/(\d+)")
MEMOIRE_DEBUT, MEMOIRE_FIN = 58, 88

_marques = {}
_debut = 0.0  # essai en cours
_ouverture = 0.0
_prevue = 0.0  # durée attendue, pour un moteur dont les journaux ne disent pas l'avancement
_occupants = []


def _trace(chemin):
    p = pathlib.Path(chemin)
    if p.is_dir():
        return [[f.name, f.stat().st_size, f.stat().st_mtime_ns] for f in sorted(p.iterdir()) if f.is_file()]
    s = p.stat()
    return [s.st_size, s.st_mtime_ns]


def _chemins(valeur):
    if isinstance(valeur, dict):
        for v in valeur.values():
            yield from _chemins(v)
    elif isinstance(valeur, list):
        for v in valeur:
            yield from _chemins(v)
    elif isinstance(valeur, str) and re.match(r"[A-Za-z]:\\", valeur) and not valeur.endswith(".log") and os.path.exists(valeur):
        yield valeur


def signature(arguments, configuration, installation, profil):
    """Empreinte de tout ce qui décide du départ. OSError ou ValueError : pas de départ direct."""
    c = {k: v for k, v in json.loads(pathlib.Path(configuration).read_text(encoding="utf-8-sig")).items() if k not in CLES_VARIABLES}
    source = pathlib.Path(installation).read_text(encoding="utf-8-sig") if installation else ""
    suivis = set(_chemins(c)) - {c.get(CLE_HABITUDES)}
    traces = {f: _trace(f) for f in sorted(suivis)}
    versions = [os.path.realpath(config.BASE / "terminal" / "current")]
    versions += sorted(p.name for p in (config.BASE / "components" / "engine").iterdir())
    accelerateur = config.BASE / "dflash2"
    traces["dflash2"] = _trace(accelerateur) if accelerateur.is_dir() else []
    donnees = [VERSION, list(arguments), profil, c, source, traces, versions]
    return hashlib.sha256(json.dumps(donnees, sort_keys=True).encode()).hexdigest()


def _configuration(profil):
    return STRATA_ETAT / "launch" / (profil.removeprefix("launch-") + ".json")


def profil_direct(arguments, installation):
    """Nom du profil à relancer tel quel, ou None quand il faut le départ complet."""
    try:
        d = json.loads(FICHIER.read_text(encoding="utf-8"))
        profil = d["profil"]
        if d["signature"] == signature(arguments, _configuration(profil), installation, profil):
            return profil
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def retenir(arguments, installation):
    """Après un départ complet réussi. Le profil est celui que Strata vient d'écrire."""
    L = [p for p in (STRATA_ETAT / "launch").glob("*.json") if not p.name.endswith(".choices.json")]
    if not L:
        return False
    recent = max(L, key=lambda p: p.stat().st_mtime)
    if recent.stat().st_mtime < _debut - MARGE_HORLOGE:
        return False
    profil = "launch-" + recent.stem
    t = FICHIER.with_suffix(".tmp")
    t.write_text(json.dumps({"profil": profil, "signature": signature(arguments, recent, installation, profil)}), encoding="utf-8")
    os.replace(t, FICHIER)
    return True


def oublier():
    FICHIER.unlink(missing_ok=True)


def _journaux():
    for d, motif in ((STRATA_ETAT / "launch", "*.engine.log"), (STRATA_ETAT / "runtime", "*.server.log")):
        yield from d.glob(motif) if d.is_dir() else ()


def marquer(ouverture=False):
    """Début d'un essai : seules les lignes écrites après comptent."""
    global _debut, _ouverture, _prevue
    _prevue = 0.0
    _debut = time.time()
    if ouverture:
        _ouverture = _debut
    _marques.clear()
    _marques.update({str(p): p.stat().st_size for p in _journaux()})


def lire_avancement(texte):
    pct, message = 5, "Vérification des fichiers…"
    for motif, valeur, libelle in REPERES:
        if valeur > pct and re.search(motif, texte, re.M):
            pct, message = valeur, libelle
    couches = COUCHES.findall(texte)
    if couches and pct < MEMOIRE_FIN:
        n, total = map(int, couches[-1])
        pct = int(MEMOIRE_DEBUT + (MEMOIRE_FIN - MEMOIRE_DEBUT) * n / max(total, 1))
    return pct, message


def avancement():
    if _prevue:
        return int(min(95, 5 + 90 * (time.time() - _debut) / _prevue)), "Chargement de l'IA…"
    morceaux = []
    for p in _journaux():
        try:
            with open(p, "rb") as f:
                debut = _marques.get(str(p), 0)
                f.seek(debut if debut <= p.stat().st_size else 0)
                morceaux.append(f.read(400_000).decode("utf-8", "replace"))
        except OSError:
            continue
    return lire_avancement("\n".join(morceaux))


def _lire_durees():
    try:
        d = json.loads(DUREES.read_text(encoding="utf-8"))
        return {k: float(v) for k, v in d.items()} if isinstance(d, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def prevoir(cle):
    """Ce moteur n'écrit pas son avancement : la barre suit la durée de la dernière ouverture réussie."""
    global _debut, _prevue
    _debut = time.time()
    _prevue = max(1.0, _lire_durees().get(cle, DUREE_INCONNUE))


def noter_duree(cle):
    d = _lire_durees()
    d[cle] = round(time.time() - _debut, 1)
    t = DUREES.with_suffix(".tmp")
    t.write_text(json.dumps(d), encoding="utf-8")
    os.replace(t, DUREES)


def _mesurer_occupants():
    global _occupants
    try:
        _occupants = [{"nom": x["nom"], "taille": x["vram"]} for x in programmes.lister() if x["vram"] >= VRAM_GENANTE]
    except (OSError, psutil.Error):
        _occupants = []


def mesurer_occupants():
    threading.Thread(target=_mesurer_occupants, daemon=True).start()


def occupants():
    return list(_occupants)


def suivi(moteur):
    pct, texte = avancement() if moteur["etat"] == "chargement" else (100 if moteur["etat"] == "pret" else 0, "")
    return {
        "etat": moteur["etat"],
        "message": moteur["message"],
        "pct": pct,
        "texte": texte,
        "secondes": int(time.time() - _ouverture) if _ouverture else 0,
        "occupants": occupants(),
    }
