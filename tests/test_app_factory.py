"""The app must work when started the normal way (no SECRET_KEY given by the caller)."""
from flashcards_app import create_app


def _plain_app(tmp_path):
    return create_app({"DATABASE": str(tmp_path / "db.sqlite"),
                       "UPLOAD_FOLDER": str(tmp_path / "up")},
                      instance_path=str(tmp_path / "instance"))


def test_secret_key_is_created_and_reused(tmp_path, monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    first = _plain_app(tmp_path)
    assert first.config["SECRET_KEY"]
    assert (tmp_path / "instance" / "secret_key.txt").exists()
    second = _plain_app(tmp_path)
    assert second.config["SECRET_KEY"] == first.config["SECRET_KEY"]


def test_secret_key_from_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "from-env")
    assert _plain_app(tmp_path).config["SECRET_KEY"] == "from-env"


def test_register_page_and_language_switch_work_without_manual_key(tmp_path, monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    client = _plain_app(tmp_path).test_client()
    assert client.get("/register").status_code == 200
    assert client.get("/lang/ru").status_code == 302
    assert "Регистрация" in client.get("/register").get_data(as_text=True)


def test_empty_key_file_is_replaced(tmp_path, monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    (tmp_path / "instance").mkdir()
    (tmp_path / "instance" / "secret_key.txt").write_text("", encoding="utf-8")
    assert _plain_app(tmp_path).config["SECRET_KEY"]
