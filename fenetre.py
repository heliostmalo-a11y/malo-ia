"""Fenêtre du programme, dans un processus à part : le lanceur surveille sa fermeture.

WebView2 est utilisé plutôt que Chrome : Chrome relit la liste des appareils USB à chaque branchement, ce qui fait
redémarrer en boucle certains petits écrans USB (0483:0065) et répète le son de connexion de Windows.

Avec le réglage « Garder l'IA prête », la croix cache la fenêtre au lieu de la fermer : une icône près de l'horloge permet
de la rouvrir ou de tout fermer, et le délai choisi la ferme pour de bon.
"""

import ctypes
import json
import threading
import urllib.request

import psutil
import webview

import config
import reglages

IDENTIFIANT = "MaloIA.Fenetre"
WM_SETICON, IMAGE_ICON, LR_LOADFROMFILE = 0x80, 1, 0x10
ATTENTE_INFINIE = 0xFFFFFFFF
WINDOWS_S_ARRETE = 0x2000  # GetSystemMetrics(SM_SHUTTINGDOWN)
OUI_NON, QUESTION, NON_PAR_DEFAUT, DEVANT, OUI = 0x4, 0x20, 0x100, 0x10000, 6  # MessageBoxW
ADRESSE = "http://127.0.0.1:%d" % config.C["port_page"]

K = ctypes.WinDLL("kernel32")
K.CreateEventW.restype = ctypes.c_void_p
K.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
K.CloseHandle.argtypes = [ctypes.c_void_p]


def poser_icone():
    u = ctypes.windll.user32
    u.FindWindowW.restype = u.LoadImageW.restype = ctypes.c_void_p
    u.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    h = u.FindWindowW(None, config.NOM)
    for genre, taille in ((0, 16), (1, 48)):
        icone = u.LoadImageW(None, str(config.APP / "malo_ia.ico"), IMAGE_ICON, taille, taille, LR_LOADFROMFILE)
        if h and icone:
            u.SendMessageW(h, WM_SETICON, genre, icone)


def ia_prete():
    try:
        with urllib.request.urlopen(ADRESSE + "/depart", timeout=2) as r:
            return json.load(r)["etat"] == "pret"
    except (OSError, ValueError, KeyError):
        return False


def ia_occupee():
    try:
        with urllib.request.urlopen(ADRESSE + "/metrics", timeout=1) as r:
            return (json.load(r).get("live") or {}).get("state") in ("reading", "generating")
    except (OSError, ValueError, AttributeError):
        return False


def agent_ouvert():
    chemins = [str(config.APP / "agent" / n).lower() for n in ("malo.py", "qwen.py")]
    lignes = [" ".join(p.info["cmdline"] or []).lower() for p in psutil.process_iter(["cmdline"])]
    return any(c in ligne for c in chemins for ligne in lignes)


def texte_confirmation(agent, occupee):
    lignes = ["Voulez-vous quitter %s ?" % config.NOM]
    if agent:
        lignes.append("L'agent « Coder » est ouvert : il ne pourra plus travailler. Les fichiers déjà écrits restent.")
    elif occupee:
        lignes.append("L'IA est en train d'écrire : sa réponse sera coupée.")
    return "\n\n".join(lignes)


def confirmer(proprietaire):
    u = ctypes.windll.user32
    if u.GetSystemMetrics(WINDOWS_S_ARRETE):  # une question empêcherait le PC de s'éteindre
        return True
    u.MessageBoxW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
    texte = texte_confirmation(agent_ouvert(), ia_occupee())
    return u.MessageBoxW(proprietaire, texte, config.NOM, OUI_NON | QUESTION | NON_PAR_DEFAUT | DEVANT) == OUI


class Gardien:
    """Décide si la croix ferme ou cache la fenêtre, et tient l'icône près de l'horloge."""

    def __init__(self, fenetre):
        self.fenetre = fenetre
        self.pour_de_bon = False
        self.icone = None
        self.minuterie = None
        self.repere = None  # existe tant que la fenêtre est cachée : lu par le lanceur

    def fermeture(self):
        """Appelé par la croix. Faux : la fermeture est annulée."""
        minutes = 0 if self.pour_de_bon else reglages.lire()["garder_prete"]
        if not minutes or not ia_prete():
            if not self.pour_de_bon and not confirmer(self.fenetre.native.Handle.ToInt64()):
                return False
            self.retirer_icone()
            return True
        self.cacher(minutes)
        return False

    def cacher(self, minutes):
        if self.repere:
            return
        self.repere = K.CreateEventW(None, True, False, config.SIGNAL_CACHEE)
        self.fenetre.hide()
        self.poser_icone_horloge(minutes)
        self.minuterie = threading.Timer(minutes * 60, self.fermer)
        self.minuterie.daemon = True
        self.minuterie.start()

    def ouvrir(self):
        if self.minuterie:
            self.minuterie.cancel()
        self.sur_fenetre(self.retirer_icone)
        if self.repere:
            K.CloseHandle(self.repere)
            self.repere = None
            self.fenetre.show()
        else:
            self.fenetre.restore()
        self.fenetre.native.Invoke(self._action(self.fenetre.native.Activate))

    def fermer(self):
        self.pour_de_bon = True
        self.sur_fenetre(self.retirer_icone)
        self.fenetre.destroy()

    @staticmethod
    def _action(f):
        from System import Action

        return Action(f)

    def sur_fenetre(self, f):
        self.fenetre.native.Invoke(self._action(f))

    def poser_icone_horloge(self, minutes):
        import System.Windows.Forms as WF
        from System.Drawing import Icon

        i = WF.NotifyIcon()
        i.Icon = Icon(str(config.APP / "malo_ia.ico"))
        i.Text = config.NOM + " : IA prête"
        menu = WF.ContextMenuStrip()
        menu.Items.Add("Ouvrir " + config.NOM).Click += lambda *_: self.en_fond(self.ouvrir)
        menu.Items.Add("Fermer et libérer la mémoire").Click += lambda *_: self.en_fond(self.fermer)
        i.ContextMenuStrip = menu
        i.DoubleClick += lambda *_: self.en_fond(self.ouvrir)
        i.Visible = True
        i.ShowBalloonTip(6000, config.NOM + " reste prête", "Encore %d minutes. Pour libérer la mémoire : clic droit sur cette icône." % minutes, WF.ToolTipIcon(0))
        self.icone = i

    def retirer_icone(self):
        if self.icone:
            self.icone.Visible = False
            self.icone.Dispose()
            self.icone = None

    @staticmethod
    def en_fond(f):
        threading.Thread(target=f, daemon=True).start()


def ecouter(nom, f):
    evenement = K.CreateEventW(None, False, False, nom)

    def boucle():
        while K.WaitForSingleObject(evenement, ATTENTE_INFINIE) == 0:
            f()

    threading.Thread(target=boucle, daemon=True).start()


class Pont:
    """Seule fonction de Windows offerte à la page : choisir un dossier."""

    def choisir_dossier(self):
        r = webview.windows[0].create_file_dialog(webview.FileDialog.FOLDER)
        return r[0] if r else ""


def main():
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(IDENTIFIANT)
    webview.settings["ALLOW_DOWNLOADS"] = True
    w = webview.create_window(
        config.NOM, ADRESSE + "/?lang=fr", width=1200, height=900, min_size=(700, 500), text_select=True, zoomable=True, js_api=Pont()
    )
    g = Gardien(w)
    w.events.shown += lambda: threading.Timer(0.3, poser_icone).start()
    w.events.closing += g.fermeture
    ecouter(config.SIGNAL_OUVRIR, g.ouvrir)
    ecouter(config.SIGNAL_FERMER, g.fermer)
    webview.start(gui="edgechromium", private_mode=False, storage_path=str(config.BASE / "fenetre"))


if __name__ == "__main__":
    main()
