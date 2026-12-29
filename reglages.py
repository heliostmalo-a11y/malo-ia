# Reglages : disques, modele, memoire. Rien n'est efface sans demande explicite depuis l'onglet Reglages.
# Le moteur lit toujours les dossiers models et packs du programme. Quand une piece est sur un autre disque, ce chemin est une jonction
# (un renvoi Windows) vers le dossier du meme nom sur l'autre disque. Chaque copie est verifiee par empreinte SHA-256 avant d'etre utilisee.
import json, os, re, time, threading, subprocess, pathlib, hashlib, shutil, ctypes, mmap, _winapi
from ctypes import wintypes
import psutil
import config
import depart
import pannes
import programmes

BASE = config.BASE
L = config.ETAT
AILLEURS = config.C["dossier_autres_disques"]
FICHIER = L / "reglages.json"
CATA = L / "catalogue.json"
LOCAL = BASE.drive[0]
A_PART = {"ollama", "polystrata"}  # petites IA avec leur propre moteur, rangées dans le dossier de Malo-IA
EXTRAITS_POUR_8K = 6  # au-delà, les extraits d'un dossier rempliraient la mémoire de la conversation
FLASH = {"qwen", "swift", "coder", "unsloth", "gyro", "nvfp4"}
NW = subprocess.CREATE_NO_WINDOW
journal = lambda *a: None
derniere_erreur = ""
ETAPE_MOTEUR = "Téléchargement du moteur"
ETAPE_MOTEUR_FIN = "Installation et essai du moteur (parfois quelques minutes)"
ENV = {}
STRATA = ""
DEFAUT = {
    "famille": "qwen",
    "modele": "IQ3_XXS",
    "placement": {},
    "contexte": "64k",
    "experts": "ram",
    "marge_ram": 8,
    "reserve_vram": 0,
    "cache_conv": 1500,
    "brouillon": "auto",
    "images": "off",
    "avance": "",
    "extraits": 16,
    "reflexion": "low",
    "alerte_ram": 41,
    "question_nuit": True,
    "garder_prete": 0,
}
MOTEUR_CLES = (
    "famille",
    "modele",
    "placement",
    "contexte",
    "experts",
    "marge_ram",
    "reserve_vram",
    "cache_conv",
    "brouillon",
    "images",
    "avance",
)
GARDER_MAX = 240  # minutes
moteur = {"etat": "arret", "message": ""}
tache = {"etat": "libre"}
attente = None
a_redemarrer = threading.Event()
a_relancer = threading.Event()  # « Réessayer » de la page d'attente
VIT = L / "vitesses.json"
stop = threading.Event()
verrou = threading.Lock()
_disques = None
vitesses = {}
try:
    vitesses.update(json.loads(VIT.read_text()))
except Exception:
    pass


class Refus(Exception):
    pass


class Arrete(Exception):
    pass


# ---------------------------------------------------------------- reglages
def lire():
    r = dict(DEFAUT)
    try:
        r.update({k: v for k, v in json.loads(FICHIER.read_text(encoding="utf-8")).items() if k in DEFAUT})
    except FileNotFoundError:
        pass
    except Exception as e:
        journal("reglages illisibles, valeurs de base", repr(e)[:150])
    return r


def ecrire(r):
    t = FICHIER.with_suffix(".tmp")
    t.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(t, FICHIER)


def entier(r, k, mini, maxi, nom):
    try:
        v = int(r[k])
    except Exception:
        raise Refus(nom + " : valeur invalide.")
    if not mini <= v <= maxi:
        raise Refus("%s : entre %d et %d." % (nom, mini, maxi))
    r[k] = v


def lignes_avance(t):
    S = []
    for l in str(t or "").splitlines():
        l = l.strip()
        if not l or l.startswith("#"):
            continue
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{1,60}=[A-Za-z0-9_.,:-]{1,60}", l):
            raise Refus("Réglage avancé refusé : « %s ». Il faut une ligne NOM=valeur." % l[:60])
        if re.match(r"(host|port|api|listen|pack|native|model|gguf|ple|STRATA_(HOME|DATA|COMPONENTS|INSTALL|UPDATE|PYTHON))", l, re.I):
            raise Refus("Ce réglage est géré par le logiciel : « %s »." % l[:60])
        S.append(l)
    return S


def valider(n):
    r = dict(lire())
    r.update({k: v for k, v in n.items() if k in DEFAUT})
    m = fiche(r["famille"], r["modele"])
    if not m:
        raise Refus("Modèle inconnu.")
    if not m["installe"]:
        raise Refus("Ce modèle n'est pas encore téléchargé.")
    if r["contexte"] not in ("8k", "16k", "32k", "64k", "128k", "256k"):
        raise Refus("Longueur de mémoire inconnue.")
    if m["contextes"] and int(r["contexte"][:-1]) * 1024 not in m["contextes"]:
        raise Refus("Ce modèle ne propose pas cette longueur de conversation.")
    if (
        r["experts"] not in ("ram", "auto")
        or r["brouillon"] not in ("auto", "dflash2", "off")
        or r["images"] not in ("off", "cpu")
        or r["reflexion"] not in ("none", "low", "medium", "high")
    ):
        raise Refus("Réglage inconnu.")
    entier(r, "marge_ram", 3, 24, "Mémoire laissée au PC")
    entier(r, "reserve_vram", 0, 8000, "Mémoire vidéo laissée libre")
    entier(r, "cache_conv", 0, 6000, "Mémoire des conversations")
    entier(r, "extraits", 4, 30, "Nombre d'extraits")
    if r["famille"] in A_PART:
        maxi = EXTRAITS_POUR_8K * int(r["contexte"][:-1]) // 8
        if r["extraits"] > maxi:
            raise Refus("Avec cette longueur de texte, cette IA peut lire %d extraits au plus." % maxi)
    entier(r, "alerte_ram", 4, 60, "Alerte mémoire")
    entier(r, "garder_prete", 0, GARDER_MAX, "Garder l'IA prête")
    r["question_nuit"] = bool(r["question_nuit"])
    lignes_avance(r["avance"])
    D = {d["lettre"] for d in disques() if d["eligible"]}
    P = {p["cle"] for p in pieces(m)}
    r["placement"] = {k: v for k, v in dict(r["placement"] or {}).items() if k in P}
    for k, v in r["placement"].items():
        if v not in D:
            raise Refus("Le disque %s: ne peut pas être utilisé." % str(v)[:3])
    return r


def arguments(r, port):
    a = [
        "launch",
        "--family",
        r["famille"],
        "--model",
        r["modele"].lower(),
        "--data-dir",
        str(BASE),
        "--access",
        "local",
        "--vision",
        r["images"],
        "--context",
        r["contexte"],
        "--port",
        str(port),
        "--tune",
        "skip",
        "--no-tui",
        "--yes",
    ]
    if r["brouillon"] != "auto":
        a += ["--drafting", r["brouillon"]]
    elif r["famille"] in FLASH:
        a += ["--mtp", "on"]  # sans ce mot, le moteur garde un ancien « Désactivé » ; il choisit ensuite lui-même l'accélérateur
    if r["reserve_vram"]:
        a += ["--vram-reserve-mib", str(r["reserve_vram"])]
    if r["famille"] in FLASH and r["experts"] == "ram":
        a += [
            "--set",
            "resident-experts=on",
            "--set",
            "STRATA_PIN_RESERVE_MIB=4000",
            "--set",
            "STRATA_RESIDENT_HEADROOM_GIB=%d" % r["marge_ram"],
        ]
    if r["famille"] in FLASH:
        a += ["--set", "conversation-cache-mib=%d" % r["cache_conv"]]
    for l in lignes_avance(r["avance"]):
        a += ["--set", l]
    return a


# Petite IA (Inkling) : ce que l'installation de Strata a pu enregistrer, et que part_memoire recalcule à chaque démarrage.
PETITE_IA = "inkling-2-mini"
PETITE_IA_MARGE_GIO = 1.4  # laissé à Windows, comme le calcul de Strata
OCTETS_PAR_MOT_RETENU = 16384


def part_memoire(r, libre_gio):
    """Réglages de répartition de la petite IA, d'après la mémoire libre maintenant.

    L'installation fige la répartition selon la mémoire libre à ce moment-là. Si elle était juste, elle ajoute « ssd-experts » :
    le moteur n'utilise alors plus la mémoire et relit le disque à chaque mot, même quand la mémoire est libre."""
    if r["famille"] != PETITE_IA:
        return []
    conversation = int(r["contexte"].rstrip("k")) * 1024 * OCTETS_PAR_MOT_RETENU / 2**30
    part = libre_gio - PETITE_IA_MARGE_GIO - conversation  # un plafond : le moteur ne prend que le nécessaire
    voulus = {"ssd-experts": "off", "vram-experts-gb": "off", "ram-experts-gb": "%.2f" % part if part >= 1 else "off"}
    choisis = {ligne.split("=")[0].lower() for ligne in lignes_avance(r["avance"])}
    return [x for k, v in voulus.items() if k not in choisis for x in ("--set", "%s=%s" % (k, v))]


def change_moteur(a, b):
    return any(a.get(k) != b.get(k) for k in MOTEUR_CLES)


# ---------------------------------------------------------------- modeles
def catalogue(refaire=False):
    if refaire or not CATA.exists():
        racine = pathlib.Path(STRATA).parent.parent
        e = dict(ENV, PYTHONNOUSERSITE="1", PYTHONUTF8="1")
        p = subprocess.run(
            [str(racine / "python" / "python.exe"), str(config.APP / "catalogue.py"), str(racine.resolve()), str(BASE)],
            env=e,
            creationflags=NW,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        s = [x for x in p.stdout.splitlines() if x.startswith("@@")]
        if not s:
            journal("catalogue", p.stderr[-400:])
            raise Refus("La liste des modèles est illisible.")
        t = CATA.with_suffix(".tmp")
        t.write_text(s[-1][2:], encoding="utf-8")
        os.replace(t, CATA)
    import moteur_ollama  # ces modules ont besoin de celui-ci
    import moteur_savante

    return [*json.loads(CATA.read_text(encoding="utf-8")), moteur_ollama.fiche(), moteur_savante.fiche()]


def fiche(f, m):
    return next((x for x in catalogue() if x["famille"] == f and x["modele"].lower() == str(m).lower()), None)


def taille(d):
    try:
        return sum(p.stat().st_size for p in pathlib.Path(d).rglob("*") if p.is_file())
    except OSError:
        return 0


def pieces(m):
    # Les dossiers du modele sous models et packs, d'apres sa configuration installee.
    V = {}
    for v in m["pieces"]:
        q = pathlib.PureWindowsPath(v).parts[len(BASE.parts) :]
        if len(q) >= 2 and q[0].lower() in ("models", "packs"):
            V.setdefault((q[0].lower() + "/" + q[1]).lower(), q[0].lower() + "/" + q[1])
    S = []
    for c in V.values():
        k, n = c.split("/")
        S.append({"cle": c, "genre": k, "nom": n})
    return sorted(S, key=lambda p: p["genre"])


def logique(c):
    return BASE.joinpath(*c.split("/"))


def physique(l, c):
    return pathlib.Path(l + ":\\" + AILLEURS).joinpath(*c.split("/"))


def marque(l, c):
    return (pathlib.Path(l + ":\\" + AILLEURS) / "verifie") / (c.replace("/", "__") + ".json")


def actif(c):
    p = logique(c)
    return os.path.realpath(p)[0].upper() if p.is_dir() else None


def fichiers(d):
    d = pathlib.Path(d)
    return sorted((p.relative_to(d).as_posix(), p.stat().st_size) for p in d.rglob("*") if p.is_file() and not p.name.endswith(".part"))


def copie_ok(l, c):
    # Copie complete : la marque de verification existe et toutes les tailles correspondent.
    if actif(c) == l:
        return True
    try:
        m = json.loads(marque(l, c).read_text(encoding="utf-8"))["fichiers"]
    except Exception:
        return False
    p = physique(l, c)
    try:
        return bool(m) and all((p / n).stat().st_size == t for n, t, _ in m)
    except OSError:
        return False


def copies(c):
    return [d["lettre"] for d in disques() if copie_ok(d["lettre"], c)]


# ---------------------------------------------------------------- disques
def disques(refaire=False):
    global _disques
    if _disques is None or refaire:
        ps = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;$p=@{};Get-PhysicalDisk|%{$p[[string]$_.DeviceId]=$_};Get-Partition|?{$_.DriveLetter}|%{$v=Get-Volume -DriveLetter $_.DriveLetter;$q=$p[[string]$_.DiskNumber];[pscustomobject]@{l=[string]$_.DriveLetter;n=$v.FileSystemLabel;t=[string]$v.DriveType;f=$v.FileSystemType.ToString();b=[string]$q.BusType;m=$q.FriendlyName;d=[int]$_.DiskNumber}}|ConvertTo-Json"
        s = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            creationflags=NW,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        ).stdout
        J = json.loads(s)
        J = J if isinstance(J, list) else [J]
        _disques = [
            {
                "lettre": x["l"],
                "nom": x["n"] or "",
                "fs": x["f"],
                "type": x["b"],
                "materiel": x["m"],
                "numero": x["d"],
                "fixe": x["t"] == "Fixed",
            }
            for x in sorted(J, key=lambda x: x["l"])
        ]
    S = []
    for d in _disques:
        d = dict(d)
        try:
            u = psutil.disk_usage(d["lettre"] + ":\\")
            d["libre"], d["total"] = u.free, u.total
        except OSError:
            continue
        d["eligible"] = d["fixe"] and d["fs"] == "NTFS"
        d["vitesse"] = vitesses.get(d["lettre"])
        d["marge"] = (40 if d["lettre"] == "C" else 10) * 2**30
        S.append(d)
    return S


_autres = None


def autres():
    # Autres gros modeles presents : affiches pour information, jamais modifies ici.
    global _autres
    if _autres is None:
        S = []
        u = pathlib.Path.home()
        o = os.environ.get("OLLAMA_MODELS")
        try:
            o = json.loads((L / "ollama_etat.json").read_text(encoding="utf-8")).get("OLLAMA_MODELS") or o
        except Exception:
            for q in psutil.process_iter(["name"]):
                if (q.info["name"] or "").lower() == "ollama.exe":
                    try:
                        v = q.environ().get("OLLAMA_MODELS")
                        o = v if v and BASE not in pathlib.Path(v).parents else o  # pas le nôtre
                    except psutil.Error:
                        pass
        for d, n in (
            (pathlib.Path(o or u / ".ollama" / "models") / "blobs", "modèles Ollama"),
            (u / ".lmstudio" / "models", "modèles LM Studio"),
        ):
            if d.is_dir():
                t = taille(d)
                if t > 2**28:
                    S.append({"lettre": os.path.realpath(d)[0].upper(), "nom": n, "taille": t})
        _autres = S
    return _autres


K = ctypes.WinDLL("kernel32", use_last_error=True)
K.CreateFileW.restype = wintypes.HANDLE
K.CreateFileW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE,
]
K.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
K.CloseHandle.argtypes = [wintypes.HANDLE]


def lire_direct(p, bloc=8 * 2**20):
    # Lecture sans passer par la memoire de Windows : verifie vraiment le disque, et ne remplit pas la RAM.
    h = K.CreateFileW("\\\\?\\" + str(p), 0x80000000, 7, None, 3, 0x20000000 | 0x08000000, None)
    if h in (None, wintypes.HANDLE(-1).value):
        raise OSError("lecture impossible : %s (%d)" % (p, ctypes.get_last_error()))
    b = mmap.mmap(-1, bloc)
    vue = memoryview(b)
    c = (ctypes.c_char * bloc).from_buffer(b)
    n = wintypes.DWORD()
    try:
        while True:
            if not K.ReadFile(h, c, bloc, ctypes.byref(n), None):
                if ctypes.get_last_error() == 38:
                    break
                raise OSError("lecture interrompue : %s (%d)" % (p, ctypes.get_last_error()))
            if not n.value:
                break
            yield vue[: n.value]
            if n.value < bloc:
                break
    finally:
        K.CloseHandle(h)
        del c


def avancer(n):
    tache["fait"] += n
    if stop.is_set():
        raise Arrete()


def copier(c, l):
    src = pathlib.Path(os.path.realpath(logique(c)))
    dst = physique(l, c)
    F = fichiers(src)
    T = sum(t for _, t in F)
    d = next(x for x in disques() if x["lettre"] == l)
    if l == LOCAL and not os.path.isjunction(logique(c)):
        return
    deja = sum(p.stat().st_size for p in dst.rglob("*") if p.is_file()) if dst.is_dir() else 0
    if d["libre"] + deja < T + d["marge"]:
        raise Refus("Pas assez de place sur %s: : il faut %.0f Go, plus %.0f Go de marge." % (l, T / 1e9, d["marge"] / 1e9))
    tache.update(titre="Copie vers %s:" % l, fait=0, total=2 * T, debut=time.time())
    marque(l, c).unlink(missing_ok=True)
    R = []
    for n, t in F:
        a, b = src / n, dst / n
        b.parent.mkdir(parents=True, exist_ok=True)
        part = b.with_name(b.name + ".part")
        h = hashlib.sha256()
        tache["detail"] = "Copie de " + n
        try:
            with open(part, "wb") as f:
                for x in lire_direct(a):
                    h.update(x)
                    f.write(x)
                    avancer(len(x))
                f.flush()
                os.fsync(f.fileno())
            v = hashlib.sha256()
            tache["detail"] = "Vérification de " + n
            for x in lire_direct(part):
                v.update(x)
                avancer(len(x))
            if part.stat().st_size != t or v.digest() != h.digest():
                raise Refus("La copie de %s ne correspond pas à l'original. Rien n'a été changé." % n)
            os.replace(part, b)
        finally:
            part.unlink(missing_ok=True)
        R.append([n, t, h.hexdigest()])
    marque(l, c).parent.mkdir(parents=True, exist_ok=True)
    marque(l, c).write_text(json.dumps({"date": time.strftime("%Y-%m-%d %H:%M:%S"), "fichiers": R}, indent=1), encoding="utf-8")
    journal("copie verifiee", c, l, "%.1f Go" % (T / 1e9))


def basculer(c, l):
    # A faire moteur arrete. L'original du disque principal est renomme (instantane), jamais efface.
    p = logique(c)
    q = physique(l, c)
    if p.is_dir() and actif(c) == l:
        return
    if not copie_ok(l, c):
        raise Refus("Pas de copie vérifiée de %s sur %s:" % (c, l))
    if os.path.isjunction(p):
        os.rmdir(p)  # retire le renvoi, pas les fichiers
    elif p.is_dir():
        r = physique(LOCAL, c)
        if r.exists():
            raise Refus("Le dossier %s existe déjà." % r)
        F = [[n, t, None] for n, t in fichiers(p)]
        r.parent.mkdir(parents=True, exist_ok=True)
        marque(LOCAL, c).parent.mkdir(parents=True, exist_ok=True)
        os.rename(p, r)
        marque(LOCAL, c).write_text(json.dumps({"date": time.strftime("%Y-%m-%d %H:%M:%S"), "fichiers": F}, indent=1), encoding="utf-8")
    _winapi.CreateJunction(str(q), str(p))
    journal("bascule", c, "vers", l)


def placer(r):
    m = fiche(r["famille"], r["modele"])
    for p in pieces(m) if m else []:
        c = p["cle"]
        v = r["placement"].get(c)
        if v and copie_ok(v, c):
            basculer(c, v)
        elif not logique(c).is_dir():  # disque absent ou renvoi casse : prendre une autre copie verifiee
            if os.path.isjunction(logique(c)):
                os.rmdir(logique(c))
            autre = copies(c)
            if not autre:
                raise Refus("Le modèle est introuvable : le disque %s: est-il branché ?" % (v or "?"))
            basculer(c, autre[0])
            journal("disque absent, copie de secours", c, autre[0])


def effacer_copie(c, l):
    if actif(c) == l or not actif(c):
        raise Refus("Cette copie est celle qui sert : elle ne peut pas être effacée.")
    q = physique(l, c)
    if not q.is_dir() or os.path.isjunction(q):
        raise Refus("Copie introuvable.")
    a = dict(fichiers(os.path.realpath(logique(c))))
    if not a:
        raise Refus("La copie utilisée est illisible : rien n'est effacé.")
    for n, t in fichiers(q):
        if a.get(n) != t:
            raise Refus("Les deux copies diffèrent (%s) : rien n'est effacé." % n)
    marque(l, c).unlink(missing_ok=True)
    shutil.rmtree(q)
    journal("copie effacee", c, l)


# ---------------------------------------------------------------- taches longues
def lancer(titre, f):
    with verrou:
        if tache["etat"] == "cours" or moteur["etat"] == "chargement":
            raise Refus("Une opération est déjà en cours.")
        stop.clear()
        tache.clear()
        tache.update(etat="cours", titre=titre, detail="", fait=0, total=0, debut=time.time())

    def go():
        try:
            f()
            tache.update(etat="fini", detail="")
        except Arrete:
            tache.update(etat="annule", detail="Opération annulée. Rien n'a été changé.")
        except Refus as e:
            tache.update(etat="erreur", detail=str(e))
        except Exception as e:
            journal("tache", repr(e)[:400])
            tache.update(etat="erreur", detail="Erreur : " + str(e)[:200])

    threading.Thread(target=go, daemon=True).start()


def appliquer(n):
    global attente
    r = valider(n)
    av = lire()
    if not change_moteur(av, r):
        ecrire(r)
        return {"redemarrage": False}

    def go():
        global attente
        for c, l in r["placement"].items():
            if not copie_ok(l, c):
                try:
                    copier(c, l)
                except BaseException:  # copie incomplete faite ici : la retirer (elle n'a jamais servi)
                    if actif(c) != l and not marque(l, c).exists():
                        shutil.rmtree(physique(l, c), ignore_errors=True)
                    raise
        attente = r
        moteur.update(etat="chargement", message="Arrêt du modèle…")
        a_redemarrer.set()

    lancer("Préparation", go)
    return {"redemarrage": True}


def raison(j):
    """Texte complet d'un échec de Strata : l'explication est dans « hint », le titre seul ne dit rien."""
    return " ".join(str(j.get(k) or "").strip() for k in ("message", "hint")).strip() or str(j.get("text") or j)


def echec(texte):
    global derniere_erreur
    derniere_erreur = str(texte)
    journal("echec", derniere_erreur[:1500])
    return Refus(pannes.expliquer(texte, carte()))


def avancement_moteur(texte, partiels):
    """(étape, octets reçus, total) du moteur, ou None hors de cette étape. Strata l'écrit dans son journal, mais n'envoie pas sa progression."""
    annonces = list(re.finditer(r"Downloading the engine for .*\((\d+) MB\)", texte))
    if not annonces:
        return None
    suite = texte[annonces[-1].end() :]
    if re.search(r"Engine for .* is installed|\[ok\] engine", suite):
        return None
    if re.search(r"Unpacking|Checking the package|Test-starting", suite):
        return ETAPE_MOTEUR_FIN, 0, 0
    recu = 0
    for p in partiels:
        try:
            recu = max(recu, os.stat(p).st_size)
        except OSError:  # le fichier disparaît dès que le moteur est posé
            pass
    total = int(annonces[-1][1]) * 10**6
    return ETAPE_MOTEUR, min(recu, total), total


def suivre_moteur(p, journal_strata):
    """Remplit la barre tant que Strata installe le moteur ; s'efface dès que Strata envoie sa propre progression."""
    partiels = BASE / "components" / ".updates" / "partial"
    while p.poll() is None and not stop.wait(1) and not tache.get("progression"):
        a = avancement_moteur(journal_strata.read_text(encoding="utf-8", errors="replace"), partiels.glob("*.part"))
        if a and not tache.get("progression"):
            tache.update(detail=a[0], fait=a[1], total=a[2])


def telecharger(f, m, l):
    x = fiche(f, m)
    d = next((v for v in disques() if v["lettre"] == l and v["eligible"]), None)
    if not x or x["installe"] or not x["dossier"]:
        raise Refus("Ce modèle ne peut pas être téléchargé.")
    if not d:
        raise Refus("Choisis un disque.")
    besoin = x["telechargement"] * 1e9 * (1.75 if f in FLASH else 1.6)
    if d["libre"] < besoin + d["marge"]:
        raise Refus("Pas assez de place sur %s: : prévoir environ %.0f Go." % (l, besoin / 1e9))
    if f in A_PART:
        import moteur_ollama
        import moteur_savante

        if l != LOCAL:
            raise Refus("Cette IA se range seulement sur le disque de Malo-IA (%s:)." % LOCAL)
        if f == moteur_savante.FAMILLE:
            moteur_savante.refuser_pilote_ancien()
        return lancer("Téléchargement de la p" + x["titre"][1:], {moteur_ollama.FAMILLE: moteur_ollama, moteur_savante.FAMILLE: moteur_savante}[f].installer)

    def go():
        q = pathlib.PureWindowsPath(x["dossier"]).parts[len(BASE.parts) :]
        if l != LOCAL and len(q) >= 2 and q[0].lower() == "models":
            for c in ("models/" + q[1], "packs/" + x["tag"]):
                if not logique(c).exists():
                    physique(l, c).mkdir(parents=True, exist_ok=True)
                    logique(c).parent.mkdir(exist_ok=True)
                    _winapi.CreateJunction(str(physique(l, c)), str(logique(c)))
        tache.update(titre="Téléchargement de %s %s" % (x["titre"], x["modele"]), total=int(x["telechargement"] * 1e9))
        a = [
            "install",
            "--family",
            f,
            "--model",
            x["modele"],
            "--data-dir",
            str(BASE),
            "--vision",
            "no",
            "--yes",
            "--no-start",
            "--no-browser",
            "--output",
            "jsonl",
        ] + (["--drafter", "dflash2"] if f in FLASH else [])
        p = subprocess.Popen(
            ["cmd", "/c", STRATA, *a],
            env=ENV,
            creationflags=NW,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=open(L / "telechargement.log", "w", encoding="utf-8"),
            text=True,
            encoding="utf-8",
            errors="replace",
        )

        def veille():
            while p.poll() is None:
                if stop.wait(1):
                    try:
                        for e in psutil.Process(p.pid).children(recursive=True):
                            e.kill()
                        p.kill()
                    except psutil.Error:
                        pass

        threading.Thread(target=veille, daemon=True).start()
        threading.Thread(target=suivre_moteur, args=(p, L / "telechargement.log"), daemon=True).start()
        err = ""
        for s in p.stdout:
            try:
                j = json.loads(s)
            except ValueError:
                continue
            e = j.get("event")
            if e == "progress":
                tache.update(progression=True, detail=str(j.get("label"))[:90], fait=j.get("done_bytes") or 0, total=j.get("total_bytes") or 0)
            elif e == "step":
                tache.update(detail=str(j.get("text") or j.get("message") or j.get("title") or "")[:120], fait=0, total=0)
            elif e == "error":
                err = raison(j)
        if stop.is_set():
            raise Refus("Téléchargement interrompu. Relance-le pour le terminer.")
        catalogue(True)
        if p.wait() or not fiche(f, m)["installe"]:
            raise echec(err)
        for c in pieces(fiche(f, m)):
            z = os.path.realpath(logique(c["cle"]))
            if os.path.isjunction(logique(c["cle"])):
                marque(z[0], c["cle"]).parent.mkdir(parents=True, exist_ok=True)
                marque(z[0], c["cle"]).write_text(
                    json.dumps({"date": time.strftime("%Y-%m-%d %H:%M:%S"), "fichiers": [[n, t, None] for n, t in fichiers(z)]}),
                    encoding="utf-8",
                )

    lancer("Téléchargement", go)


def mesurer(l):
    d = next((v for v in disques() if v["lettre"] == l and v["eligible"]), None)
    if not d:
        raise Refus("Disque non mesurable.")
    if d["libre"] < 20 * 2**30:
        raise Refus("Pas assez de place libre pour mesurer.")

    def go():
        g = None
        tache.update(titre="Mesure du disque %s:" % l, detail="Lecture d'un fichier de 2 Go", total=2**31)
        for p in [pathlib.Path(os.path.realpath(logique(p["cle"]))) for m in catalogue() if m["installe"] for p in pieces(m)]:
            if str(p)[0].upper() == l and p.is_dir():
                g = next((q for q in p.rglob("*") if q.is_file() and q.stat().st_size > 2**32), None)
            if g:
                break
        temp = None
        if not g:
            temp = pathlib.Path(l + ":\\" + AILLEURS) / "mesure.tmp"
            temp.parent.mkdir(exist_ok=True)
            b = os.urandom(2**24)
            tache["detail"] = "Écriture d'un fichier d'essai (effacé ensuite)"
            with open(temp, "wb") as f:
                for _ in range(128):
                    f.write(b)
                    avancer(0)
                f.flush()
                os.fsync(f.fileno())
            g = temp
        try:
            t = time.perf_counter()
            n = 0
            for x in lire_direct(g):
                n += len(x)
                avancer(len(x))
                if n >= 2**31:
                    break
            vitesses[l] = round(n / 1e6 / (time.perf_counter() - t))
            VIT.write_text(json.dumps(vitesses))
            journal("vitesse", l, vitesses[l], "Mo/s")
        finally:
            if temp:
                temp.unlink(missing_ok=True)
                try:
                    temp.parent.rmdir()
                except OSError:
                    pass

    lancer("Mesure", go)


_carte = (0, None)


def oublier_carte():
    global _carte
    _carte = (0, None)


def carte():
    global _carte
    if time.time() - _carte[0] > 4:
        try:
            u, t, v, n = (
                subprocess.run(
                    ["nvidia-smi", "--query-gpu=memory.used,memory.total,driver_version,name", "--format=csv,noheader,nounits"],
                    creationflags=NW,
                    capture_output=True,
                    text=True,
                    timeout=8,
                )
                .stdout.strip()
                .split(", ", 3)
            )
            _carte = (time.time(), {"utilise": int(u) * 2**20, "total": int(t) * 2**20, "nom": n.replace("NVIDIA GeForce ", ""), "pilote": v})
        except Exception:
            _carte = (time.time(), None)
    return _carte[1]


_tailles = {}


def etat():
    depart.mesurer_occupants()
    r = lire()
    D = disques()
    M = catalogue()
    P = []
    for m in M:
        if not m["installe"]:
            continue
        for p in pieces(m):
            c = p["cle"]
            a = actif(c)
            k = (c, a)
            if k not in _tailles:
                _tailles[k] = taille(os.path.realpath(logique(c))) if a else 0
            P.append(dict(p, famille=m["famille"], modele=m["modele"], taille=_tailles[k], actif=a, copies=copies(c)))
    v = psutil.virtual_memory()
    return {
        "reglages": r,
        "defaut": DEFAUT,
        "disques": D,
        "pieces": P,
        "autres": autres(),
        "catalogue": [
            {
                k: m[k]
                for k in ("famille", "titre", "modele", "tag", "description", "telechargement", "ram", "verdict", "installe", "contextes")
            }
            for m in M
        ],
        "tache": dict(tache),
        "moteur": dict(moteur),
        "ram": {"total": v.total, "libre": v.available},
        "carte": carte(),
        "occupants": depart.occupants(),
        "ollama": bool(config.C["ollama"]["suspendre"]),
        "flash": sorted(FLASH),
        "local": LOCAL,
        "nuit": config.C["nuit"]["usage"] if config.C["nuit"]["actif"] else "",
    }


def suivi():
    v = psutil.virtual_memory()
    return {"tache": dict(tache), "moteur": dict(moteur), "ram": {"total": v.total, "libre": v.available}, "carte": carte(), "occupants": depart.occupants()}


def api(methode, ch, corps):
    try:
        if methode == "GET":
            if ch == "/reglages/outils":
                import connexions

                return 200, {"outils": connexions.lister(lire()["images"] != "off")}
            if ch == "/reglages/programmes":
                return 200, {"programmes": programmes.lister()}
            return 200, (etat() if ch == "/reglages/etat" else suivi() if ch == "/reglages/suivi" else None)
        j = json.loads(corps or b"{}")
        if ch == "/reglages/appliquer":
            return 200, appliquer(j)
        if ch == "/reglages/effacer":
            if tache["etat"] == "cours" or moteur["etat"] == "chargement":
                raise Refus("Une opération est déjà en cours.")
            if j.get("cle") not in {p["cle"] for m in catalogue() if m["installe"] for p in pieces(m)} or j.get("disque") not in {
                d["lettre"] for d in disques()
            }:
                raise Refus("Demande invalide.")
            effacer_copie(j["cle"], j["disque"])
            return 200, {"ok": True}
        if ch == "/reglages/telecharger":
            telecharger(j.get("famille"), j.get("modele"), j.get("disque"))
            return 200, {"ok": True}
        if ch == "/reglages/mesurer":
            mesurer(j.get("disque"))
            return 200, {"ok": True}
        if ch == "/reglages/fermer":
            journal("programme ferme a la demande", os.path.basename(str(j.get("cle"))), "force" if j.get("forcer") is True else "")
            r = programmes.fermer(str(j.get("cle")), j.get("forcer") is True)
            depart.mesurer_occupants()
            return 200, r
        if ch == "/reglages/cles":
            import connexions

            connexions.ouvrir_cles()
            return 200, {"ok": True}
        if ch == "/reglages/voix":
            import voix

            if voix.installe():
                raise Refus("La voix est déjà installée.")
            lancer("Installation de la voix", voix.installer)
            return 200, {"ok": True}
        if ch == "/reglages/annuler":
            stop.set()
            return 200, {"ok": True}
        if ch == "/reglages/actualiser":
            disques(True)
            catalogue(True)
            globals().update(_autres=None)
            _tailles.clear()
            return 200, {"ok": True}
        return 404, {"erreur": "inconnu"}
    except (Refus, programmes.Refus) as e:
        return 409, {"erreur": str(e)}
