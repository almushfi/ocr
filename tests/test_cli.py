from sera_ocr import cli


def test_development_api_enables_hot_reload(monkeypatch, settings):
    captured = {}
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **options: captured.update(app=app, **options))

    cli.api()

    assert captured["app"] == "sera_ocr.api.app:create_app"
    assert captured["factory"] is True
    assert captured["reload"] is True
    assert captured["reload_includes"] == ["*.py", "*.html", "*.js", "*.css"]


def test_production_api_disables_hot_reload(monkeypatch, settings):
    captured = {}
    settings.environment = "production"
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **options: captured.update(app=app, **options))

    cli.api()

    assert captured["reload"] is False
    assert captured["reload_dirs"] is None
    assert captured["reload_includes"] is None
