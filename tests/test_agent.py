import importlib.util
import json
import pathlib

CHEMIN = pathlib.Path(__file__).resolve().parent.parent / "agent" / "malo.py"
spec = importlib.util.spec_from_file_location("malo", CHEMIN)
malo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(malo)


def test_environnement_local_sans_cle_heritee(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "factice")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "factice")
    e = malo.environnement(65536, tmp_path)
    assert "factice" not in e.values()
    assert e["ANTHROPIC_BASE_URL"].startswith("http://127.0.0.1:")
    assert e["CLAUDE_CONFIG_DIR"] == str(tmp_path)
    assert e["CLAUDE_CODE_MAX_CONTEXT_TOKENS"] == "65536"


def test_preparer_garde_les_reglages_de_l_utilisateur(tmp_path):
    (tmp_path / "CLAUDE.md").write_text("à moi", encoding="utf-8")
    malo.preparer(tmp_path)
    assert (tmp_path / "CLAUDE.md").read_text(encoding="utf-8") == "à moi"
    droits = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))["permissions"]
    assert droits["defaultMode"] == "default" and "Read(**/.env)" in droits["deny"]


def test_refuse_la_racine_et_le_dossier_personnel(monkeypatch):
    monkeypatch.setattr(malo, "pret", lambda: (_ for _ in ()).throw(AssertionError("ne doit pas aller plus loin")))
    for d in (pathlib.Path(pathlib.Path.cwd().anchor), pathlib.Path.home()):
        monkeypatch.chdir(d)
        assert malo.main() == 2


def test_demande_l_accord_a_chaque_lancement():
    c = malo.commande("claude", ["-p", "x"], "qwen-essai")
    assert "qwen-essai" in c[c.index("--append-system-prompt") + 1]
    assert c[c.index("--permission-mode") + 1] == "manual"


def test_dit_comment_installer_claude_code(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(malo, "trouver_claude", lambda: None)
    assert malo.main() == 3
    assert malo.INSTALLER_CLAUDE in capsys.readouterr().out
