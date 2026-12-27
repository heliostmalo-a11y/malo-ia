"""Lancé par le Python de Strata : sert la page et l'API de Strata, sans les modifier, avec le moteur PolyStrata derrière.

Les deux moteurs parlent le même langage, mais Strata ajoute aux options du modèle Inkling celles de son propre moteur, que
PolyStrata refuserait. Ici, les options écrites dans la configuration sont transmises telles quelles."""

import sys

RACINE = sys.argv.pop(1)
sys.path[0] = RACINE  # à la place du dossier de Malo-IA, dont les modules pourraient masquer ceux de Strata

from serve import inkling_kind, server  # noqa: E402

if not (callable(getattr(inkling_kind, "engine_args", None)) and callable(getattr(server, "main", None))):
    sys.exit("cette version de Strata ne permet pas de brancher le moteur PolyStrata")
inkling_kind.engine_args = lambda cfg, exe=None, **k: [str(a) for a in cfg["args"]]
sys.exit(server.main(sys.argv[1:]))
