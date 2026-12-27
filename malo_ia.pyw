# Ouvre le modele dans une fenetre, suspend Ollama pendant l'usage si demande, remet tout en place a la fermeture.
import os, sys, time, json, ctypes, socket, subprocess, threading, urllib.request, pathlib, datetime, traceback
import psutil, tkinter as tk

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
try:
    import config
except ValueError as e:
    ctypes.windll.user32.MessageBoxW(0, "Le fichier config.json est illisible.\n\n%s" % e, "Configuration", 0x10)
    sys.exit(1)

C = config.C
BASE = config.BASE
L = config.ETAT
L.mkdir(parents=True, exist_ok=True)
JOURNAL = L / "lanceur.log"
PORT = C["port_moteur"]
URL = "http://127.0.0.1:%d" % PORT
STRATA = str(BASE / r"terminal\current\bin\strata.cmd")
OLLAMA = C["ollama"]["programme"] or os.path.join(os.environ["LOCALAPPDATA"], r"Programs\Ollama\ollama.exe")
ETAT = L / "ollama_etat.json"
NW = subprocess.CREATE_NO_WINDOW
TITRE = config.NOM
import moteur_ollama, moteur_savante, passerelle, premiere_fois, reglages as R

# Le moteur range son etat sous LOCALAPPDATA et APPDATA : le garder dans notre dossier, separe de toute autre installation.
ENV = dict(
    os.environ,
    STRATA_DATA_DIR=str(BASE),
    STRATA_HOME=str(L / "home"),
    LOCALAPPDATA=str(L / "Local"),
    APPDATA=str(L / "Roaming"),
    STRATA_COMPONENTS_DIR=str(BASE / "components"),
    STRATA_UPDATE_CHECK="0",
    PYTHONIOENCODING="utf-8",
)
R.ENV = ENV
R.STRATA = STRATA


def log(*a):
    with open(JOURNAL, "a", encoding="utf-8") as f:
        f.write(datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S ") + " ".join(map(str, a)) + "\n")


def boite(texte, style=0x40, delai=0):
    # 6=oui 7=non 32000=delai depasse
    return ctypes.windll.user32.MessageBoxTimeoutW(0, texte, TITRE, style | 0x40000, 0, delai)


def http(u, t=4):
    with urllib.request.urlopen(u, timeout=t) as r:
        return r.read()


def ollama_ok():
    try:
        http("http://127.0.0.1:11434/api/version", 3)
        return True
    except Exception:
        return False


def ollama_procs():
    r = []
    for p in psutil.process_iter(["name", "exe"]):
        if (p.info["exe"] or "").lower().startswith(os.path.dirname(OLLAMA).lower()):
            r.append(p)
    return r


def suspendre():
    if not C["ollama"]["suspendre"]:
        return
    srv = [p for p in ollama_procs() if (p.info["name"] or "").lower() == "ollama.exe"]
    if not srv:
        log("Ollama deja arrete")
        return
    env = {}
    for p in srv:
        try:
            env = {k: v for k, v in p.environ().items() if k.upper().startswith("OLLAMA")}
            break
        except psutil.Error:
            pass
    fin = time.time() + 240
    while time.time() < fin:  # attendre la fin d'une demande en cours
        try:
            ms = json.loads(http("http://127.0.0.1:11434/api/ps"))["models"]
        except Exception:
            break
        if not ms:
            break
        occupe = False
        for m in ms:
            try:
                e = datetime.datetime.fromisoformat(m["expires_at"][:19] + m["expires_at"][-6:])
                reste = (e - datetime.datetime.now(e.tzinfo)).total_seconds()
                if 285 < reste <= 305:
                    occupe = True
            except Exception:
                pass
        if not occupe:
            break
        time.sleep(3)
    ETAT.write_text(json.dumps(env), encoding="utf-8")
    procs = ollama_procs()
    for p in procs:
        try:
            p.terminate()
        except psutil.Error:
            pass
    psutil.wait_procs(procs, timeout=10)
    log("Ollama suspendu")


def relancer():
    if not ETAT.exists():
        return True
    if not ollama_ok():
        env = dict(os.environ)
        env.update(json.loads(ETAT.read_text(encoding="utf-8")))
        subprocess.Popen(
            [OLLAMA, "serve"],
            env=env,
            cwd=r"C:\Windows\System32",
            creationflags=NW | subprocess.CREATE_NEW_PROCESS_GROUP,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(30):
            if ollama_ok():
                break
            time.sleep(1)
    ok = ollama_ok()
    log("Ollama relance", ok)
    if ok:
        ETAT.unlink()
    return ok


def strata(*a, t=300):
    return subprocess.run(
        ["cmd", "/c", STRATA, *a], env=ENV, creationflags=NW, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=t
    )


def agrandir_reserve(gio=44):
    # Demande d'avance la place au fichier d'echange (rien n'est ecrit), puis la rend : evite l'echec "page-locked memory".
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.VirtualAlloc.restype = ctypes.c_void_p
    k.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32]
    k.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]
    blocs = []
    rates = 0
    while len(blocs) < gio and rates < 25:
        p = k.VirtualAlloc(None, 2**30, 0x3000, 4)
        if p:
            blocs.append(p)
        else:
            rates += 1
            time.sleep(1)
    for p in blocs:
        k.VirtualFree(p, 0, 0x8000)
    log("reserve memoire %d/%d Go, attentes %d" % (len(blocs), gio, rates))


def brancher_internet(regl):
    # Declare le connecteur au moteur. L'autorisation se joue a chaque question, dans la passerelle.
    f = (R.fiche(regl["famille"], regl["modele"]) or {}).get("config")
    if not f or not os.path.exists(f):
        return
    p = pathlib.Path(f)
    c = json.loads(p.read_text(encoding="utf-8-sig"))
    avant = json.dumps(c)
    serveurs = c.setdefault("mcp_servers", {})
    serveurs.pop("internet", None)
    if C["internet"]["propose"]:
        python = pathlib.Path(sys.executable).with_name("python.exe")
        serveurs["internet"] = {
            "command": str(python if python.exists() else sys.executable),
            "args": ["-I", "-X", "utf8", str(config.APP / "recherche_web.py"), str(BASE / ".env")],
        }
        c["mcp"] = dict(c.get("mcp") or {}, timeout_s=40, max_rounds=5, max_result_chars=9000)
    if json.dumps(c) != avant:
        t = p.with_suffix(".tmp")
        t.write_text(json.dumps(c, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(t, p)


def arreter_moteur(t=60):
    """Code de retour de l'arrêt. Les moteurs partagent le même port : un seul tourne à la fois."""
    return 0 if moteur_ollama.arreter() or moteur_savante.arreter() else strata("launch", "--stop", t=t).returncode


def demarrer_savante(regl):
    agrandir_reserve(14)  # ce moteur en engage environ 13
    moteur_savante.ecrire_config(regl)
    try:
        brancher_internet(regl)
    except (OSError, ValueError) as e:
        log("connecteur internet non branche", e)
    r = moteur_savante.demarrer(regl)
    if r.returncode:
        log("petite ia savante", r.stderr[-700:])
    return r


def demarrer(regl=None):
    regl = regl or R.lire()
    if regl["famille"] == moteur_ollama.FAMILLE:
        r = moteur_ollama.demarrer(regl)
        if r.returncode:
            log("ollama", r.stderr[-700:])
        return r
    if regl["famille"] == moteur_savante.FAMILLE:
        return demarrer_savante(regl)
    try:
        brancher_internet(regl)
    except (OSError, ValueError) as e:
        log("connecteur internet non branche", e)
    for essai in (1, 2, 3):
        if regl["famille"] in R.FLASH and regl["experts"] == "ram":
            agrandir_reserve()
        elif regl["famille"] == "inkling-2-mini":
            agrandir_reserve(20)  # ce moteur en engage environ 18, plus que la memoire d'un PC de 16 Go
        libre = psutil.virtual_memory().available / 2**30
        part = R.part_memoire(regl, libre)
        if part:
            log("memoire libre", round(libre, 1), "Gio ; repartition", " ".join(part[1::2]))
        r = strata(*R.arguments(regl, PORT), *part, t=1500 if regl["images"] != "off" else 600)
        if r.returncode == 0:
            return r
        log("essai", essai, "echec", (r.stdout + r.stderr)[-700:])
        strata("launch", "--stop", t=60)
        time.sleep(5)
    return r


def ouvrir():
    regl = R.lire()
    try:
        R.placer(regl)
    except R.Refus as e:
        log("placement", e)
        return subprocess.CompletedProcess([], 9, "", str(e))
    r = demarrer(regl)
    R.moteur.update(etat="pret" if r.returncode == 0 else "arret", message="")
    return r


def redemarrer():
    # Applique les reglages demandes ; si le modele ne demarre pas, remet les reglages precedents.
    neuf = R.attente
    av = R.lire()
    av["placement"] = {p["cle"]: R.actif(p["cle"]) for p in R.pieces(R.fiche(av["famille"], av["modele"]))}
    R.a_redemarrer.clear()
    d = time.time()
    err = ""

    def essai(x, texte):
        R.moteur.update(etat="chargement", message="Arrêt du modèle…")
        arreter_moteur(90)
        time.sleep(2)
        R.placer(x)
        R.moteur.update(message=texte)
        return demarrer(x).returncode == 0

    try:
        ok = essai(neuf, "Chargement du modèle…")
    except Exception as e:
        ok = False
        err = str(e)[:200]
        log("reglages", traceback.format_exc()[-600:])
    if ok:
        R.ecrire(neuf)
        log("reglages appliques", "%.0f s" % (time.time() - d))
        R.moteur.update(etat="pret", message="")
        return
    try:
        ok = essai(av, "Ces réglages ne passent pas : retour aux précédents…")
    except Exception:
        ok = False
        log(traceback.format_exc()[-600:])
    log("reglages refuses, retour aux precedents", ok)
    R.moteur.update(
        etat="erreur",
        message=(
            "Le modèle n'a pas démarré avec ces réglages. " + err + " Les réglages précédents sont remis."
            if ok
            else "Le modèle ne démarre plus. Ferme la fenêtre puis relance le programme."
        ),
    )


def garder_ram(fin, seuil=5.0):
    # Le moteur garde en memoire les pages de fichier relues : les rendre a Windows quand la RAM baisse (aucune donnee perdue).
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = ctypes.c_void_p
    k.K32EmptyWorkingSet.argtypes = [ctypes.c_void_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    n = 0
    mini = 99
    while not fin.wait(1.5):
        a = psutil.virtual_memory().available / 2**30
        mini = min(mini, a)
        if a < seuil:
            for p in psutil.process_iter(["name"]):
                if (p.info["name"] or "").lower() == "strata.exe":
                    h = k.OpenProcess(0x0500, False, p.pid)
                    if h:
                        k.K32EmptyWorkingSet(h)
                        k.CloseHandle(h)
                        n += 1
            fin.wait(8)
    log("RAM libre minimale %.1f Go, liberations %d" % (mini, n))


def modele_ok():
    try:
        http(URL + "/health", 3)
        return True
    except Exception:
        return False


def nuit(d=None):
    n = C["nuit"]
    if not n["actif"]:
        return False
    d = d or datetime.datetime.now()
    m = d.hour * 60 + d.minute
    a, b = config.minutes(n["debut"]), config.minutes(n["fin"])
    return a <= m < b if a < b else m >= a or m < b


def rappel_nuit(d):
    n = C["nuit"]
    m = d.hour * 60 + d.minute
    return n["actif"] and config.minutes(n["rappel"]) <= m < config.minutes(n["limite"])


def port_pris(p):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", p)) == 0


class Attente:
    def __init__(s):
        s.r = tk.Tk()
        s.r.title(TITRE)
        s.r.configure(bg="#1e1f22")
        s.r.attributes("-topmost", True)
        s.r.resizable(False, False)
        w, h = 420, 130
        s.r.geometry("%dx%d+%d+%d" % (w, h, (s.r.winfo_screenwidth() - w) // 2, (s.r.winfo_screenheight() - h) // 2))
        s.t = tk.Label(s.r, text="", fg="white", bg="#1e1f22", font=("Segoe UI", 12))
        s.t.pack(pady=(34, 6))
        s.c = tk.Label(s.r, text="", fg="#9aa0a6", bg="#1e1f22", font=("Segoe UI", 10))
        s.c.pack()
        s.r.protocol("WM_DELETE_WINDOW", lambda: None)

    def faire(s, texte, f):
        res = {}
        s.t.config(text=texte)
        d = time.time()

        def go():
            try:
                res["v"] = f()
            except Exception as e:
                res["e"] = e

        th = threading.Thread(target=go, daemon=True)
        th.start()
        while th.is_alive():
            s.c.config(text="%d s" % (time.time() - d))
            s.r.update()
            time.sleep(0.1)
        if "e" in res:
            raise res["e"]
        return res["v"]

    def fermer(s):
        s.r.destroy()


def main():
    m = ctypes.windll.kernel32.CreateMutexW(None, True, "Malo_IA")
    if ctypes.windll.kernel32.GetLastError() == 183:
        boite("%s est déjà ouvert." % TITRE, 0x40, 8000)
        return
    if port_pris(PORT) or port_pris(passerelle.PORT):
        boite("Une autre version du programme est déjà ouverte. Ferme-la, puis recommence.", 0x30, 15000)
        return
    if premiere_fois.necessaire() and not premiere_fois.ouvrir():
        log("installation non terminee")
        return
    if "--sans-question" not in sys.argv:
        premiere_fois.proposer_rapide(lambda t: boite(t, 0x4 | 0x20, 120000))
    regl = R.lire()
    if (
        regl["question_nuit"]
        and nuit()
        and "--sans-question" not in sys.argv
        and boite(
            "De %s à %s, la carte graphique est réservée : %s.\n\nOuvrir quand même ?"
            % (C["nuit"]["debut"], C["nuit"]["fin"], C["nuit"]["usage"]),
            0x4 | 0x30 | 0x100,
            60000,
        )
        != 6
    ):
        return
    libre = psutil.virtual_memory().available / 2**30
    log("ouverture, RAM libre %.1f" % libre)
    if (
        libre < regl["alerte_ram"]
        and "--sans-question" not in sys.argv
        and boite(
            "Il ne reste que %.0f Go de mémoire libre ; c'est peu pour ce modèle.\nFerme quelques logiciels pour éviter que le PC ralentisse.\n\nContinuer quand même ?"
            % libre,
            0x4 | 0x30 | 0x100,
            120000,
        )
        != 6
    ):
        return
    fenetre = None
    a = None
    message = None
    fin_ram = None
    try:
        a = Attente()
        a.faire("Préparation de la carte graphique…", suspendre)
        r = a.faire("Chargement de l'IA (environ 1 min)…", ouvrir)
        a.fermer()
        a = None
        log("chargement code", r.returncode, "RAM libre %.1f" % (psutil.virtual_memory().available / 2**30))
        if r.returncode != 0:
            message = "L'IA n'a pas pu démarrer. Ferme quelques logiciels et réessaie. Le détail est dans " + str(JOURNAL)
            return
        try:
            C["rag"]["actif"] and http(passerelle.RAG + "/chantiers", 3)
        except Exception as e:
            log("service RAG absent", repr(e)[:120])
        passerelle.demarrer(log)
        fin_ram = threading.Event()
        fil = threading.Thread(target=garder_ram, args=(fin_ram,), daemon=True)
        fil.start()
        fenetre = subprocess.Popen([sys.executable, "-X", "utf8", str(config.APP / "fenetre.py")])
        averti = False
        bas = 0
        muet = 0
        while fenetre.poll() is None:
            time.sleep(2)
            n = datetime.datetime.now()
            if R.a_redemarrer.is_set():
                redemarrer()
                muet = 0
                continue
            if not averti and rappel_nuit(n):
                averti = True
                if (
                    boite(
                        "La carte graphique est attendue à %s : %s.\n\nGarder cette fenêtre ouverte ? (sans réponse, elle se ferme dans 3 minutes)"
                        % (C["nuit"]["limite"], C["nuit"]["usage"]),
                        0x4 | 0x30 | 0x100,
                        180000,
                    )
                    != 6
                ):
                    log("fermeture, plage de nuit")
                    break
            bas = bas + 1 if psutil.virtual_memory().available < 1.5 * 2**30 else 0
            if bas == 5:
                boite("Le PC manque de mémoire. Ferme un logiciel, ou ferme cette fenêtre.", 0x30, 30000)
            muet = 0 if modele_ok() else muet + 1
            if muet == 15:
                log("modele muet")
                boite("L'IA ne répond plus. Ferme la fenêtre puis relance-la.", 0x30, 30000)
    except Exception:
        log(traceback.format_exc())
        message = "Une erreur est survenue. Le détail est dans " + str(JOURNAL)
    finally:
        R.stop.set()
        for _ in range(20):
            if R.tache["etat"] != "cours":
                break
            time.sleep(0.5)
        if fin_ram:
            fin_ram.set()
            fil.join(3)
        if a:
            try:
                a.fermer()
            except Exception:
                pass
        if fenetre and fenetre.poll() is None:
            for c in psutil.Process(fenetre.pid).children(recursive=True):
                try:
                    c.terminate()
                except psutil.Error:
                    pass
            fenetre.terminate()
        try:
            log("arret", arreter_moteur())
        except Exception:
            log(traceback.format_exc())
        if not relancer():
            boite("Ollama n'a pas redémarré. Redémarre le PC pour le relancer.", 0x30, 0)
        log("ferme, RAM libre %.1f" % (psutil.virtual_memory().available / 2**30))
        if message:
            boite(message, 0x10, 120000)


if __name__ == "__main__":
    main()
