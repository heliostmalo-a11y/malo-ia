"""Fenêtre du programme, dans un processus à part : le lanceur surveille sa fermeture.

WebView2 est utilisé plutôt que Chrome : Chrome relit la liste des appareils USB à chaque branchement, ce qui fait
redémarrer en boucle certains petits écrans USB (0483:0065) et répète le son de connexion de Windows.
"""

import ctypes
import threading

import webview

import config

IDENTIFIANT = "MaloIA.Fenetre"
WM_SETICON, IMAGE_ICON, LR_LOADFROMFILE = 0x80, 1, 0x10


def poser_icone():
    u = ctypes.windll.user32
    u.FindWindowW.restype = u.LoadImageW.restype = ctypes.c_void_p
    u.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    h = u.FindWindowW(None, config.NOM)
    for genre, taille in ((0, 16), (1, 48)):
        icone = u.LoadImageW(None, str(config.APP / "malo_ia.ico"), IMAGE_ICON, taille, taille, LR_LOADFROMFILE)
        if h and icone:
            u.SendMessageW(h, WM_SETICON, genre, icone)


def main():
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(IDENTIFIANT)
    webview.settings["ALLOW_DOWNLOADS"] = True
    page = "http://127.0.0.1:%d/?lang=fr" % config.C["port_page"]
    w = webview.create_window(config.NOM, page, width=1200, height=900, min_size=(700, 500), text_select=True, zoomable=True)
    w.events.shown += lambda: threading.Timer(0.3, poser_icone).start()
    webview.start(gui="edgechromium", private_mode=False, storage_path=str(config.BASE / "fenetre"))


if __name__ == "__main__":
    main()
