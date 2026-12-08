from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_spa_served_with_deep_link_fallback(settings: Settings, tmp_path: Path) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<div id=root></div>")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "favicon.svg").write_text("<svg/>")
    (tmp_path.parent / "secret.txt").write_text("nope")

    app = create_app(settings.model_copy(update={"web_dist_dir": tmp_path}))
    with TestClient(app) as c:
        for path in ("/", "/skill-tree", "/class/123"):
            r = c.get(path)
            assert r.status_code == 200 and "root" in r.text, path
        assert c.get("/assets/app.js").text == "console.log(1)"
        assert c.get("/favicon.svg").text == "<svg/>"
        # API namespaces never fall back to the SPA.
        assert c.get("/api/unknown").status_code == 404
        assert c.get("/agent/unknown").status_code == 404
        # No escaping the dist directory.
        assert "nope" not in c.get("/..%2Fsecret.txt").text
