"""Second moteur, pour les PC modestes : une petite IA qui tient entièrement sur la carte graphique, avec Ollama.

La page de discussion est celle de Strata, inchangée. Ce module répond à sa place sur le même port et traduit vers un serveur
Ollama privé : port libre pris au hasard, dossier de modèles à part. Un Ollama déjà ouvert sur le PC n'est ni utilisé ni modifié."""

import ctypes
import hashlib
import http.client
import json
import os
import pathlib
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
import zipfile
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import psutil

import config
import reglages as R

FAMILLE = "ollama"
MODELE = config.C["ollama"]["modele"]
DOSSIER = config.BASE / "ollama"
MODELES = pathlib.Path(config.C["ollama"]["modeles"] or DOSSIER / "modeles")
PROGRAMME = DOSSIER / "programme"
VERSION_MINIMALE = (0, 40, 21)  # celle des essais
ARCHIVE = {
    "adresse": "https://github.com/ollama/ollama/releases/download/v0.40.26/ollama-windows-amd64.zip",
    "octets": 1812044673,
    "sha256": "29af00634c3e9122d0c48bc4973b96b5a1fd62ce359b0a25043c36c522bfc891",
}
MODELE_GO = 3.34
CONTEXTES = [8192, 16384, 32768]
PART_QUESTION = 0.75  # le reste de la mémoire de conversation est gardé pour la réponse
CARACTERES_PAR_MOT = 3  # estimation prudente pour du français
TOURS_INTERNET = 3
PLACE_MINIMALE_INTERNET = 1500  # caractères ; en dessous, un résultat ne servirait à rien
EXTRAITS_POUR_8K = 6
DEBUT_COUPE = "\n\n---\n*Conversation longue : le début n'est plus relu.*"
REPONSE_COUPEE = "\n\n---\n*Réponse coupée : la mémoire de la conversation est pleine. Ouvrez une nouvelle conversation, ou augmentez « Longueur de texte retenue » dans Réglages.*"
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".json": "application/json", ".woff2": "font/woff2"}
HORS_CARTE = "\n\n---\n*L'IA ne tient pas entière sur la carte graphique (%d %%) : elle est ralentie. Fermez les logiciels qui utilisent la carte, ou réduisez « Longueur de texte retenue » dans Réglages.*"
# Même protection que la page d'origine : le contenu écrit par l'IA ne peut pas ouvrir une autre page.
PROTECTION = "frame-src 'none'"
# Cette IA ne propose pas de réflexion réglable : le choix de la page resterait sans effet.
STYLE = b"<style>#thinking-field,#show-thinking-row{display:none!important}</style></head>"

serveur = page = travail = None
port = contexte = 0
capacites = []
version = ""
part_carte = 1.0
charge = False
verrou = threading.Lock()
direct = {"etat": "idle"}
demandes = []
totaux = {}


class Panne(Exception):
    pass


# ---------------------------------------------------------------- programme et modèle
def version_de(programme):
    try:
        s = subprocess.run(
            [str(programme), "--version"], env=dict(os.environ, OLLAMA_HOST="127.0.0.1:1"), creationflags=R.NW, capture_output=True, text=True, timeout=20
        )
        v = re.search(r"(\d+)\.(\d+)\.(\d+)", s.stdout + s.stderr)
        return tuple(map(int, v.groups())) if v else (0, 0, 0)
    except (OSError, subprocess.SubprocessError):
        return (0, 0, 0)


_programme = None


def trouver_programme():
    """Le programme Ollama à utiliser : le nôtre, sinon celui du PC s'il est assez récent."""
    global _programme
    if _programme and _programme.is_file():
        return _programme
    candidats = [PROGRAMME / "ollama.exe", config.C["ollama"]["programme"], pathlib.Path(os.environ["LOCALAPPDATA"]) / "Programs/Ollama/ollama.exe", shutil.which("ollama")]
    for c in candidats:
        if c and pathlib.Path(c).is_file() and version_de(c) >= VERSION_MINIMALE:
            _programme = pathlib.Path(c)
            return _programme
    return None


def manifeste():
    nom, _, etiquette = MODELE.partition(":")
    return MODELES / "manifests" / "registry.ollama.ai" / "library" / nom / (etiquette or "latest")


def fiche():
    """Entrée ajoutée à la liste des modèles de Strata, au même format."""
    programme = trouver_programme()
    return {
        "famille": FAMILLE,
        "titre": "Petite IA rapide",
        "modele": MODELE,
        "tag": MODELE,
        "description": "Tient entièrement sur une carte de 6 Go. Moteur Ollama.",
        "telechargement": MODELE_GO + (0 if programme else ARCHIVE["octets"] / 1e9),
        "ram": 4,
        "verdict": "fits",
        "installe": bool(programme and manifeste().is_file()),
        "dossier": str(DOSSIER),
        "config": None,
        "pieces": [],
        "contextes": CONTEXTES,
    }


def telecharger_programme():
    zip_ = DOSSIER / "ollama.zip"
    neuf = DOSSIER / "programme.neuf"
    DOSSIER.mkdir(parents=True, exist_ok=True)
    R.tache.update(detail="Téléchargement du moteur Ollama", fait=0, total=ARCHIVE["octets"])
    deja = zip_.stat().st_size if zip_.exists() else 0
    if deja > ARCHIVE["octets"]:
        zip_.unlink()
        deja = 0
    if deja < ARCHIVE["octets"]:
        q = urllib.request.Request(ARCHIVE["adresse"], headers={"User-Agent": "Malo-IA", "Range": "bytes=%d-" % deja})
        try:
            with urllib.request.urlopen(q, timeout=60) as r:
                reprise = r.status == 206
                R.tache["fait"] = deja if reprise else 0
                with open(zip_, "ab" if reprise else "wb") as f:
                    while bloc := r.read(2**20):
                        f.write(bloc)
                        R.avancer(len(bloc))
        except OSError as e:
            raise R.echec("could not be downloaded: %s" % e) from None
    R.tache.update(detail="Vérification du moteur Ollama", fait=0)
    h = hashlib.sha256()
    with open(zip_, "rb") as f:
        while bloc := f.read(2**22):
            h.update(bloc)
            R.avancer(len(bloc))
    if h.hexdigest() != ARCHIVE["sha256"]:
        if zip_.stat().st_size >= ARCHIVE["octets"]:
            zip_.unlink()  # abîmé ; s'il est seulement incomplet, il sert à la reprise
            raise R.echec("hash mismatch")
        raise R.echec("connection closed before the end")
    if neuf.exists():
        shutil.rmtree(neuf)
    with zipfile.ZipFile(zip_) as z:
        membres = z.infolist()
        R.tache.update(detail="Installation du moteur Ollama", fait=0, total=sum(m.file_size for m in membres))
        for m in membres:
            z.extract(m, neuf)
            R.avancer(m.file_size)
    if not (neuf / "ollama.exe").is_file():
        raise R.Refus("L'archive d'Ollama n'a pas le contenu attendu.")
    if PROGRAMME.exists():
        shutil.rmtree(PROGRAMME)
    neuf.rename(PROGRAMME)
    zip_.unlink()


def telecharger_modele():
    R.tache.update(detail="Téléchargement de l'IA", fait=0, total=int(MODELE_GO * 1e9))
    seul = serveur is None
    if seul:
        lancer_serveur()
    morceaux = {}
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=300)
    try:
        c.request("POST", "/api/pull", json.dumps({"model": MODELE, "stream": True}), {"Content-Type": "application/json"})
        fin = ""
        for ligne in c.getresponse():
            if R.stop.is_set():
                raise R.Arrete()
            j = json.loads(ligne)
            if j.get("error"):
                raise R.echec("could not be downloaded: " + j["error"])
            fin = j.get("status", "")
            if j.get("digest"):
                morceaux[j["digest"]] = (j.get("completed") or 0, j.get("total") or 0)
                R.tache.update(fait=sum(a for a, _ in morceaux.values()), total=max(int(MODELE_GO * 1e9), sum(b for _, b in morceaux.values())))
            elif fin.startswith("verifying"):
                R.tache["detail"] = "Vérification de l'IA"
        if fin != "success":
            raise R.echec("connection closed before the end")
    except (OSError, http.client.HTTPException) as e:
        raise R.echec("connection: %s" % e) from None
    finally:
        c.close()
        if seul:
            arreter_serveur()


def installer():
    if not trouver_programme():
        telecharger_programme()
        if not trouver_programme():
            raise R.echec("Ollama could not be started")
    if not manifeste().is_file():
        telecharger_modele()


# ---------------------------------------------------------------- serveur Ollama privé
class _Limites(ctypes.Structure):
    _fields_ = [
        ("temps", ctypes.c_int64 * 2), ("options", wintypes.DWORD), ("mini", ctypes.c_size_t), ("maxi", ctypes.c_size_t), ("nombre", wintypes.DWORD),
        ("affinite", ctypes.c_size_t), ("priorite", wintypes.DWORD), ("plan", wintypes.DWORD), ("es", ctypes.c_uint64 * 6), ("memoire", ctypes.c_size_t * 4),
    ]  # fmt: skip


def attacher(processus):
    """Windows arrête Ollama et ses enfants si Malo-IA disparaît, même brutalement."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    h = k.CreateJobObjectW(None, None)
    limites = _Limites(options=0x2000)
    if not (k.SetInformationJobObject(h, 9, ctypes.byref(limites), ctypes.sizeof(limites)) and k.AssignProcessToJobObject(h, int(processus._handle))):
        R.journal("ollama : fermeture automatique indisponible", ctypes.get_last_error())
    return h


def port_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def appeler(chemin, corps=None, delai=600):
    q = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (port, chemin), json.dumps(corps).encode() if corps is not None else None, {"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(q, timeout=delai) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise Panne(lire_erreur(e.read())) from None


def lire_erreur(octets):
    try:
        return str(json.loads(octets)["error"])
    except (ValueError, KeyError, TypeError):
        return octets[:300].decode("utf-8", "replace") or "erreur inconnue"


def lancer_serveur():
    global serveur, port, travail, version
    port = port_libre()
    MODELES.mkdir(parents=True, exist_ok=True)
    e = {k: v for k, v in os.environ.items() if not k.upper().startswith("OLLAMA_")}
    e.update(
        OLLAMA_HOST="127.0.0.1:%d" % port,
        OLLAMA_MODELS=str(MODELES),
        OLLAMA_NOPRUNE="1",
        OLLAMA_NUM_PARALLEL="1",
        OLLAMA_MAX_LOADED_MODELS="1",
        OLLAMA_FLASH_ATTENTION="1",
        OLLAMA_KV_CACHE_TYPE="q8_0",  # moitié moins de mémoire vidéo pour la conversation
        OLLAMA_KEEP_ALIVE="-1",
    )
    with open(config.ETAT / "ollama.log", "w", encoding="utf-8") as sortie:
        serveur = subprocess.Popen([str(trouver_programme()), "serve"], env=e, creationflags=R.NW, stdin=subprocess.DEVNULL, stdout=sortie, stderr=sortie)
    travail = attacher(serveur)
    for _ in range(120):
        if serveur.poll() is not None:
            break
        try:
            version = str(appeler("/api/version", delai=2).get("version"))
            R.journal("ollama", version)
            return
        except (OSError, Panne):
            time.sleep(0.25)
    arreter_serveur()
    raise Panne("Ollama ne démarre pas.")


def arreter_serveur():
    global serveur, travail, charge
    charge = False
    if serveur:
        try:
            arbre = [*psutil.Process(serveur.pid).children(recursive=True), psutil.Process(serveur.pid)]
        except psutil.Error:
            arbre = []
        for p in arbre:
            try:
                p.terminate()
            except psutil.Error:
                pass
        psutil.wait_procs(arbre, timeout=10)
    if travail:
        ctypes.WinDLL("kernel32").CloseHandle(wintypes.HANDLE(travail))
    serveur = travail = None


def charger():
    """Met l'IA en mémoire et note où elle est : une part hors de la carte ralentit fortement les réponses."""
    global charge, part_carte
    t = time.time()
    appeler("/api/generate", {"model": MODELE, "keep_alive": -1, "options": {"num_ctx": contexte}})
    charge = True
    m = (appeler("/api/ps").get("models") or [{}])[0]
    total, carte = m.get("size") or 0, m.get("size_vram") or 0
    part_carte = carte / total if total else 1.0
    R.journal("ollama : %s, %.1f Go dont %.1f sur la carte, contexte %s, %.0f s" % (MODELE, total / 1e9, carte / 1e9, m.get("context_length"), time.time() - t))
    return total, carte


def ouvrir_page(delai=10):
    """L'autre moteur peut mettre quelques secondes à libérer le port."""
    fin = time.time() + delai
    while True:
        try:
            return Serveur(("127.0.0.1", config.C["port_moteur"]), Page)
        except OSError:
            if time.time() > fin:
                raise
            time.sleep(0.5)


def demarrer(regl):
    global contexte, capacites, page, totaux
    arreter()
    contexte = int(regl["contexte"].rstrip("k")) * 1024
    try:
        lancer_serveur()
        capacites = appeler("/api/show", {"model": MODELE}).get("capabilities") or []
        charger()
        totaux = dict.fromkeys(("requests", "prompt_tokens", "reused", "output_tokens", "prompt_ms", "wrapup_ms", "decode_ms", "drafts_offered", "drafts_accepted"), 0)
        totaux["since"] = time.time()
        demandes.clear()
        page = ouvrir_page()
        threading.Thread(target=page.serve_forever, daemon=True).start()
    except (OSError, Panne) as e:
        arreter()
        return subprocess.CompletedProcess([], 1, "", str(e))
    return subprocess.CompletedProcess([], 0, "", "")


def arreter():
    """Vrai si ce moteur tournait."""
    global page
    actif = bool(page or serveur)
    if page:
        page.shutdown()
        page.server_close()
        page = None
    arreter_serveur()
    return actif


# ---------------------------------------------------------------- traduction
def traduire(messages):
    """Messages de la page (format OpenAI) vers ceux d'Ollama."""
    sortie, outils = [], {}
    for m in messages:
        role, contenu = m.get("role"), m.get("content")
        texte, images = contenu if isinstance(contenu, str) else "", []
        for p in contenu if isinstance(contenu, list) else []:
            if p.get("type") == "text":
                texte += ("\n" if texte else "") + str(p.get("text") or "")
            elif p.get("type") == "image_url":
                adresse = str((p.get("image_url") or {}).get("url") or "")
                if adresse.startswith("data:image/") and ";base64," in adresse:
                    images.append(adresse.split(",", 1)[1])
        n = {"role": role, "content": texte}
        if images:
            n["images"] = images
        appels = []
        for a in m.get("tool_calls") or []:
            f = a.get("function") or {}
            outils[a.get("id")] = f.get("name")
            try:
                appels.append({"function": {"name": f.get("name"), "arguments": json.loads(f.get("arguments") or "{}")}})
            except ValueError:
                pass
        if appels:
            n["tool_calls"] = appels
        if role == "tool":
            n["tool_name"] = outils.get(m.get("tool_call_id")) or "outil"
        if role in ("system", "user", "tool") or texte or appels:
            sortie.append(n)
    return sortie


def retirer_debut(messages):
    """Sans le plus ancien échange, ou None s'il ne reste que la dernière question."""
    questions = [i for i, m in enumerate(messages) if m["role"] == "user"]
    if len(questions) < 2:
        return None
    return [m for m in messages[: questions[1]] if m["role"] == "system"] + messages[questions[1] :]


def longueur(messages):
    return sum(len(m["content"]) for m in messages) / CARACTERES_PAR_MOT


def ajuster(messages):
    """(messages, vrai si le début a été retiré) : garde de la place pour la réponse."""
    coupe = False
    while longueur(messages) > contexte * PART_QUESTION and (plus_court := retirer_debut(messages)):
        messages, coupe = plus_court, True
    return messages, coupe


def options(corps):
    o = {"num_ctx": contexte}
    for ici, la in (("temperature", "temperature"), ("top_p", "top_p"), ("top_k", "top_k"), ("seed", "seed"), ("max_tokens", "num_predict")):
        if isinstance(corps.get(ici), (int, float)):
            o[la] = corps[ici]
    return o


def recherche():
    import recherche_web

    recherche_web.FICHIER_CLE = config.BASE / ".env"
    return recherche_web


def outils_internet():
    return [{"type": "function", "function": {"name": o["name"], "description": o["description"], "parameters": o["inputSchema"]}} for o in recherche().outils()]


def place_restante(messages):
    """Caractères encore disponibles sans entamer la place gardée pour la réponse."""
    return int((contexte * PART_QUESTION - longueur(messages)) * CARACTERES_PAR_MOT)


def executer(nom, arguments, place):
    """(texte, réussi) d'un outil Internet, coupé à la place disponible."""
    recherche_web = recherche()
    if nom not in recherche_web.FONCTIONS:
        return "Outil inconnu.", False
    f, champ = recherche_web.FONCTIONS[nom]
    try:
        return f((arguments or {}).get(champ))[: max(place, 0)], True
    except recherche_web.Erreur as e:
        return str(e), False
    except Exception as e:  # une page mal formée ne doit pas arrêter la réponse
        R.journal("recherche internet", type(e).__name__)
        return "La lecture a échoué.", False


def flux(corps):
    """Réponse d'Ollama, morceau par morceau. Fermer le générateur arrête le calcul."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=900)
    try:
        c.request("POST", "/api/chat", json.dumps(corps), {"Content-Type": "application/json"})
        r = c.getresponse()
        if r.status != 200:
            raise Panne(lire_erreur(r.read()))
        for ligne in r:
            j = json.loads(ligne)
            if j.get("error"):
                raise Panne(str(j["error"]))
            yield j
    finally:
        c.close()


def noter(bilan, debut):
    entree, sortie = bilan.get("prompt_eval_count") or 0, bilan.get("eval_count") or 0
    lecture, ecriture = (bilan.get("prompt_eval_duration") or 0) / 1e6, (bilan.get("eval_duration") or 0) / 1e6
    vitesse = sortie / ecriture * 1000 if ecriture else 0
    demandes.append({
        "id": len(demandes) + 1, "time": debut, "prompt_tokens": entree, "reused": 0, "prompt_ms": lecture, "output_tokens": sortie, "decode_ms": ecriture,
        "decode_tok_s": vitesse, "finish": bilan.get("done_reason") or "stop", "duration_s": round(time.time() - debut, 1),
    })  # fmt: skip
    del demandes[:-200]
    for k, v in (("requests", 1), ("prompt_tokens", entree), ("output_tokens", sortie), ("prompt_ms", lecture), ("decode_ms", ecriture)):
        totaux[k] += v
    R.journal("ollama : %d mots lus, %d écrits, %.1f par seconde, %.1f s en tout" % (entree, sortie, vitesse, time.time() - debut))


def repondre(corps):
    """Suite d'événements (genre, valeur) : texte, pensee, outil, fin."""
    messages, coupe = ajuster(traduire(corps.get("messages") or []))
    if not any(m["role"] == "user" for m in messages):
        raise Panne("Aucune question reçue.")
    internet = bool(corps.get("strata_mcp") and "tools" in capacites)
    lus = ecrits = 0
    fin = "stop"
    for tour in range(TOURS_INTERNET + 1):
        demande = {"model": MODELE, "stream": True, "keep_alive": -1, "truncate": False, "shift": False, "options": options(corps), "messages": messages}
        if "thinking" in capacites:
            demande["think"] = False
        if internet and tour < TOURS_INTERNET and place_restante(messages) > PLACE_MINIMALE_INTERNET:
            demande["tools"] = outils_internet()
        texte, appels, debut = "", [], time.time()
        while True:
            direct.update(etat="reading", debut=debut, ecrits=0, premier=None)
            try:
                for j in flux(demande):
                    m = j.get("message") or {}
                    if m.get("content") or m.get("thinking"):
                        direct.update(etat="generating", ecrits=direct["ecrits"] + 1, premier=direct["premier"] or time.time())
                    if m.get("thinking"):
                        yield "pensee", m["thinking"]
                    if m.get("content"):
                        texte += m["content"]
                        yield "texte", m["content"]
                    appels += m.get("tool_calls") or []
                    if j.get("done"):
                        noter(j, debut)
                        fin = j.get("done_reason") or "stop"
                        lus, ecrits = j.get("prompt_eval_count") or 0, ecrits + (j.get("eval_count") or 0)
                break
            except Panne as e:
                if "exceeds the available context" not in str(e):
                    raise
                plus_court = retirer_debut(messages)
                if not plus_court:
                    raise Panne(
                        "Ce texte est trop long pour cette IA. Raccourcissez-le, ou augmentez « Longueur de texte retenue » dans Réglages."
                    ) from None
                messages = demande["messages"] = plus_court
                coupe = True
        if not appels:
            break
        messages = [*messages, {"role": "assistant", "content": texte, "tool_calls": appels}]
        for n, a in enumerate(appels):
            f = a.get("function") or {}
            nom, arguments = str(f.get("name")), f.get("arguments") or {}
            ident, t = "outil-%d-%d-%d" % (debut, tour, n), time.time()
            yield "outil", {"event": "call", "id": ident, "name": nom, "server": "internet", "tool": nom, "arguments": arguments, "round": tour + 1}
            resultat, ok = executer(nom, arguments, place_restante(messages))
            yield "outil", {"event": "result", "id": ident, "name": nom, "text": resultat, "ok": ok, "chars": len(resultat), "ms": int((time.time() - t) * 1000)}
            messages.append({"role": "tool", "tool_name": nom, "content": resultat})
    if fin == "length" and not corps.get("max_tokens"):
        yield "texte", REPONSE_COUPEE
    elif coupe:
        yield "texte", DEBUT_COUPE
    if part_carte < 0.99:
        yield "texte", HORS_CARTE % (part_carte * 100)
    yield "fin", {"finish_reason": "length" if fin == "length" else "stop", "usage": {"prompt_tokens": lus, "completion_tokens": ecrits, "total_tokens": lus + ecrits}}


# ---------------------------------------------------------------- état pour l'onglet Moniteur
def mesures(toutes=False):
    v = psutil.virtual_memory()
    carte = R.carte() or {}
    d = dict(direct)
    actif = d["etat"] != "idle"
    ecoule = time.time() - d["premier"] if d.get("premier") else 0
    vitesse = round(d["ecrits"] / ecoule, 1) if ecoule > 0.3 else None
    return {
        "engine": {"model": MODELE, "max_context": contexte, "images": "vision" in capacites, "version": version + " (Ollama)", "kv": "int8" if part_carte >= 0.99 else None, "gen": 1},
        "live": {
            "state": d["etat"] if charge or actif else "unloaded", "queued": 0, "phase": None, "prompt_tokens": None, "prompt_read": None, "prompt_total": None,
            "generated": d.get("ecrits") if actif else None, "max_tokens": None, "elapsed_s": round(time.time() - d["debut"], 1) if actif else None,
            "tok_s": vitesse, "tok_s_mean": vitesse, "prefill_tok_s_mean": None, "reused": None, "tok_s_window_s": None,
        },
        "requests": demandes[::-1][: None if toutes else 12],
        "requests_kept": len(demandes),
        "conversation_cache": None,
        "totals": totaux,
        "hardware": {
            "cpu": psutil.cpu_percent(), "ram_used": v.total - v.available, "ram_total": v.total, "gpu_mem_used": carte.get("utilise"),
            "gpu_mem_total": carte.get("total"), "gpus": [],
        },
        "hardware_static": {"gpu_name": carte.get("nom"), "threads": psutil.cpu_count(), "cpu_name": None, "gpu_note": None},
        "history": {},
        "time": time.time(),
    }  # fmt: skip


def connecteurs():
    if not (config.C["internet"]["propose"] and "tools" in capacites):
        return {"servers": [], "tools": 0}
    o = [{"tool": x["function"]["name"], "description": x["function"]["description"]} for x in outils_internet()]
    return {"servers": [{"name": "internet", "status": "ready", "transport": "local", "tools": o, "info": None, "error": None}], "tools": len(o)}


# ---------------------------------------------------------------- page
class Serveur(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False


class Page(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(s, *a):
        pass

    def envoyer(s, code, octets, genre="application/json; charset=utf-8", protege=False):
        s.send_response(code)
        if protege:
            s.send_header("Content-Security-Policy", PROTECTION)
        s.send_header("Content-Type", genre)
        s.send_header("Content-Length", str(len(octets)))
        s.send_header("Cache-Control", "no-cache")
        s.end_headers()
        s.wfile.write(octets)

    def json(s, code, objet):
        s.envoyer(code, json.dumps(objet, ensure_ascii=False).encode())

    def erreur(s, code, texte):
        s.json(code, {"error": {"message": texte}})

    def garde(s):
        ici = {"127.0.0.1:%d" % config.C["port_moteur"], "localhost:%d" % config.C["port_moteur"]}
        origine = s.headers.get("Origin")
        if s.headers.get("Host") in ici and (not origine or origine.split("://")[-1] in ici):
            return True
        s.erreur(403, "refusé")
        return False

    def fichier(s, chemin):
        web = (pathlib.Path(R.STRATA).parent.parent / "serve" / "web").resolve()
        nom = "index.html" if chemin in ("/", "/index.html") else chemin[len("/web/") :] if chemin.startswith("/web/") else chemin[1:]
        f = (web / nom).resolve()
        if not f.is_relative_to(web) or f.suffix not in TYPES or not f.is_file():
            return s.erreur(404, "introuvable")
        octets = f.read_bytes()
        if nom == "index.html":
            octets = octets.replace(b"</head>", STYLE, 1)
        s.envoyer(200, octets, TYPES[f.suffix] + ("" if f.suffix == ".woff2" else "; charset=utf-8"), nom == "index.html")

    def do_GET(s):
        if not s.garde():
            return
        chemin, _, requete = s.path.partition("?")
        if chemin in ("/health", "/api/health"):
            if not serveur or serveur.poll() is not None:
                return s.erreur(503, "Ollama est arrêté.")
            s.json(200, {
                "status": "ok", "max_context": contexte, "model": MODELE, "family": FAMILLE, "images": "vision" in capacites, "api_key": False,
                "image_generation": False, "loaded": charge, "service": "malo-ia",
            })  # fmt: skip
        elif chemin == "/metrics":
            s.json(200, mesures("requests=all" in requete))
        elif chemin == "/settings":
            s.json(200, {"shared": False, "defaults": None})
        elif chemin == "/mcp":
            s.json(200, connecteurs())
        elif chemin in ("/v1/models", "/models"):
            s.json(200, {"object": "list", "data": [{"id": MODELE, "object": "model", "created": int(totaux["since"]), "owned_by": "ollama", "context_length": contexte}]})
        elif chemin in ("/", "/index.html") or chemin.startswith(("/web/", "/fonts/")):
            s.fichier(chemin)
        else:
            s.erreur(404, "introuvable")

    def do_POST(s):
        if not s.garde():
            return
        n = int(s.headers.get("Content-Length") or 0)
        try:
            corps = json.loads(s.rfile.read(n) or b"{}")
        except ValueError:
            return s.erreur(400, "demande illisible")
        chemin = s.path.partition("?")[0]
        try:
            if chemin == "/v1/chat/completions":
                with verrou:
                    s.discuter(corps)
            elif chemin == "/load":
                charger()
                s.json(200, {"status": "loaded"})
            elif chemin == "/unload":
                s.decharger()
            else:
                s.erreur(404, "Cette fonction n'existe pas avec la petite IA rapide.")
        except (Panne, OSError, http.client.HTTPException) as e:
            if not isinstance(e, ConnectionError):
                R.journal("ollama", str(e)[:300])
                try:
                    s.erreur(503, str(e))
                except OSError:
                    pass

    def decharger(s):
        global charge
        appeler("/api/generate", {"model": MODELE, "keep_alive": 0})
        charge = False
        s.json(200, {"status": "unloaded"})

    def discuter(s, corps):
        global charge
        base = {"id": "chatcmpl-%d" % (time.time() * 1000), "created": int(time.time()), "model": MODELE}
        en_flux, commence = bool(corps.get("stream")), False
        texte = pensee = ""
        suite = repondre(corps)

        def ligne(delta, fin=None, **k):
            x = dict(base, object="chat.completion.chunk", choices=[{"index": 0, "delta": delta, "finish_reason": fin}], **k)
            s.wfile.write(b"data: " + json.dumps(x, ensure_ascii=False).encode() + b"\n\n")

        try:
            for genre, v in suite:
                charge = True
                if en_flux and not commence:  # une erreur survenue avant ce point garde son vrai code
                    s.send_response(200)
                    s.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    s.send_header("Cache-Control", "no-cache")
                    s.end_headers()
                    commence = True
                    ligne({"role": "assistant"})
                if genre == "texte":
                    texte += v
                elif genre == "pensee":
                    pensee += v
                if en_flux:
                    if genre == "texte":
                        ligne({"content": v})
                    elif genre == "pensee":
                        ligne({"reasoning_content": v})
                    elif genre == "outil":
                        s.wfile.write(b"data: " + json.dumps(dict(base, choices=[], strata_mcp=v), ensure_ascii=False).encode() + b"\n\n")
                    else:
                        ligne({}, v["finish_reason"], usage=v["usage"])
                        s.wfile.write(b"data: [DONE]\n\n")
                elif genre == "fin":
                    message = {"role": "assistant", "content": texte}
                    if pensee:
                        message["reasoning_content"] = pensee
                    s.json(200, dict(base, object="chat.completion", choices=[{"index": 0, "message": message, "finish_reason": v["finish_reason"]}], usage=v["usage"]))
        except (Panne, http.client.HTTPException, TimeoutError) as e:
            if not commence:
                raise
            R.journal("ollama", str(e)[:300])
            s.wfile.write(b"data: " + json.dumps({"error": {"message": str(e)}}, ensure_ascii=False).encode() + b"\n\n")
        finally:
            suite.close()
            direct.update(etat="idle", premier=None)
