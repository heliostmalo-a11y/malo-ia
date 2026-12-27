"""Programmes ouverts qui prennent de la mémoire, et fermeture à la demande de l'utilisateur.

« Fermer » envoie la même demande que la croix de la fenêtre : le programme peut proposer d'enregistrer. L'arrêt forcé est
une seconde demande, distincte. Windows, les services et Malo-IA ne sont ni montrés ni arrêtables.
"""

import ctypes
import os
import subprocess
from ctypes import wintypes

import psutil

import config

SEUIL = 200 * 2**20
WM_CLOSE = 0x10
WINDOWS = os.path.normcase(os.environ.get("SystemRoot", r"C:\Windows")) + os.sep
PROTEGES = {"msedgewebview2.exe", "ollama.exe", "ollama app.exe"}
# Un même fichier sert à des programmes différents : les distinguer par leur script.
INTERPRETES = {"python.exe", "pythonw.exe", "node.exe", "java.exe", "javaw.exe"}
NW = subprocess.CREATE_NO_WINDOW
# Classe WMI plutôt que Get-Counter : le nom des compteurs change avec la langue de Windows.
MESURE_CARTE = (
    "Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUProcessMemory | "
    'Where-Object DedicatedUsage -gt 50MB | ForEach-Object { "$($_.Name)|$($_.DedicatedUsage)" }'
)
U = ctypes.WinDLL("user32")
_noms = {}


class Refus(Exception):
    """Demande refusée, avec un texte à montrer."""


def carte_par_pid(lignes=None):
    if lignes is None:
        try:
            r = subprocess.run(
                ["powershell", "-NoProfile", "-Command", MESURE_CARTE], creationflags=NW, capture_output=True, text=True, timeout=30
            )
            lignes = r.stdout.splitlines()
        except (OSError, subprocess.SubprocessError):
            lignes = []
    total = {}
    for ligne in lignes:
        nom, _, octets = ligne.strip().rpartition("|")
        morceaux = nom.split("_")
        if len(morceaux) > 1 and morceaux[0] == "pid" and morceaux[1].isdigit() and octets.isdigit():
            total[int(morceaux[1])] = total.get(int(morceaux[1]), 0) + int(octets)
    return total


def nom_affiche(exe):
    """Nom lisible inscrit dans le programme, sinon le nom du fichier."""
    if exe in _noms:
        return _noms[exe]
    nom = os.path.splitext(os.path.basename(exe))[0]
    v = ctypes.WinDLL("version")
    n = v.GetFileVersionInfoSizeW(exe, None)
    if n:
        b = ctypes.create_string_buffer(n)
        p, k = ctypes.c_void_p(), wintypes.UINT()
        if v.GetFileVersionInfoW(exe, 0, n, b) and v.VerQueryValueW(b, r"\VarFileInfo\Translation", ctypes.byref(p), ctypes.byref(k)) and k.value >= 4:
            langue, page = ctypes.cast(p, ctypes.POINTER(ctypes.c_uint16))[:2]
            champ = r"\StringFileInfo\%04x%04x\FileDescription" % (langue, page)
            if v.VerQueryValueW(b, champ, ctypes.byref(p), ctypes.byref(k)) and k.value > 1:
                nom = ctypes.wstring_at(p).strip() or nom
    _noms[exe] = nom
    return nom


def script(p):
    try:
        L = p.cmdline()[1:]
    except psutil.Error:
        return "?"
    return next((os.path.basename(a) for a in L if a.lower().endswith((".py", ".pyw", ".js", ".mjs", ".cjs", ".jar"))), "sans nom")


def _les_miens():
    """Ce programme, ses parents et ses enfants."""
    p = psutil.Process()
    try:
        return {p.pid, *(x.pid for x in p.parents()), *(x.pid for x in p.children(recursive=True))}
    except psutil.Error:
        return {p.pid}


def groupes():
    """{fichier du programme, et script s'il y en a un: [processus]} pour les programmes de l'utilisateur."""
    moi = psutil.Process().username()
    miens = _les_miens()
    base = os.path.normcase(str(config.BASE)) + os.sep
    G = {}
    for p in psutil.process_iter(["pid", "name", "exe", "username", "memory_info"]):
        exe = os.path.normcase(p.info["exe"] or "")
        if not exe or p.info["username"] != moi or p.pid in miens or exe.startswith((WINDOWS, base)):
            continue
        nom = (p.info["name"] or "").lower()
        if nom not in PROTEGES:
            G.setdefault(exe + "|" + script(p) if nom in INTERPRETES else exe, []).append(p)
    return G


def lister(carte=None):
    carte = carte_par_pid() if carte is None else carte
    ouvertes = {pid for pid, _ in fenetres()}
    L = []
    for cle, P in groupes().items():
        ram = sum(p.info["memory_info"].rss for p in P if p.info["memory_info"])
        vram = sum(carte.get(p.pid, 0) for p in P)
        if ram + vram >= SEUIL:
            nom = nom_affiche(P[0].info["exe"]) + (" : " + cle.partition("|")[2] if "|" in cle else "")
            L.append({"cle": cle, "nom": nom, "ram": ram, "vram": vram, "fenetre": any(p.pid in ouvertes for p in P)})
    return sorted(L, key=lambda x: -(x["ram"] + x["vram"]))


def fenetres():
    """(processus, fenêtre) pour chaque fenêtre visible."""
    L = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def voir(h, _):
        if U.IsWindowVisible(h) and U.GetWindowTextLengthW(h):
            pid = wintypes.DWORD()
            U.GetWindowThreadProcessId(h, ctypes.byref(pid))
            L.append((pid.value, h))
        return True

    U.EnumWindows(voir, 0)
    return L


def fermer(cle, forcer=False):
    P = groupes().get(cle)
    if not P:
        raise Refus("Ce programme n'est plus ouvert, ou il ne peut pas être fermé d'ici.")
    if forcer:
        for p in P:
            try:
                p.terminate()
            except psutil.NoSuchProcess:
                pass
            except psutil.Error as e:
                raise Refus("Windows a refusé d'arrêter ce programme.") from e
        psutil.wait_procs(P, timeout=5)
    else:
        pids = {p.pid for p in P}
        H = [h for pid, h in fenetres() if pid in pids]
        if not H:
            raise Refus("Ce programme n'a pas de fenêtre à fermer.")
        for h in H:
            U.PostMessageW(wintypes.HWND(h), WM_CLOSE, 0, 0)
        psutil.wait_procs(P, timeout=4)
    return {"ferme": cle not in groupes()}
