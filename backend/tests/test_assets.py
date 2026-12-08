import importlib.util
import re
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.assets.base import GenerationContext, GeneratorNotImplemented
from app.assets.catalogue import BY_KEY, CATALOGUE
from app.assets.registry import AssetRegistry, registry
from app.models.assets import AssetType

ROOT = Path(__file__).resolve().parents[2]
MIGRATION = (
    Path(__file__).resolve().parents[1] / "app/db/migrations/versions/0002_seed_asset_types.py"
)


def _doc_keys() -> list[str]:
    text = (ROOT / "docs/ASSET_LIBRARY.md").read_text()
    return [m.group(1) for m in re.finditer(r"^\| ([a-z_]+) \|", text, re.M) if m.group(1) != "key"]


def test_catalogue_matches_asset_library_doc() -> None:
    assert [d.key for d in CATALOGUE] == _doc_keys()


def test_seed_migration_matches_catalogue() -> None:
    spec = importlib.util.spec_from_file_location("seed", MIGRATION)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    frozen = [(k, n, c, d, g) for k, n, c, d, g in mod.ASSET_TYPES]
    current = [
        (d.key, d.name, d.category.value, d.description, d.generated_by_code) for d in CATALOGUE
    ]
    assert frozen == current, "catalogue changed: add a new migration to update asset_types"


def test_seeded_table_covers_registry(db: Session) -> None:
    rows = db.scalars(select(AssetType)).all()
    assert {r.key for r in rows} == set(registry.all_keys())
    assert all(r.enabled and not r.is_ai_invented for r in rows)
    assert all(r.version == 1 and r.created_by == "system" and r.reason for r in rows)
    by_code = {r.key for r in rows if r.generated_by_code}
    assert {"numeric_problem", "spreadsheet_exercise"} <= by_code


def test_every_type_has_stub_generator_and_validator() -> None:
    ctx = GenerationContext(course_id=uuid.uuid4())
    for key in registry.all_keys():
        reg = registry.get(key)
        with pytest.raises(GeneratorNotImplemented):
            reg.generator.generate(ctx)
        assert reg.validator.validate({"title": "A title"}).ok is not BY_KEY[key].requires_citations


def test_basic_validator_rules() -> None:
    lesson = registry.get("lesson_text").validator
    assert not lesson.validate("not an object").ok
    assert "payload.title is required" in lesson.validate({"citations": [{"url": "u"}]}).errors
    assert not lesson.validate({"title": "T", "citations": []}).ok
    assert not lesson.validate({"title": "T", "citations": [{"note": "?"}]}).ok
    assert lesson.validate({"title": "T", "citations": [{"url": "https://example.org"}]}).ok


def test_register_custom_generator() -> None:
    reg = AssetRegistry()

    class Echo:
        def generate(self, ctx: GenerationContext) -> dict[str, object]:
            return {"title": "generated", "course": str(ctx.course_id)}

    reg.register_generator("quiz_mcq", Echo(), "echo")
    assert reg.get("quiz_mcq").generator_name == "echo"
    assert (
        reg.get("quiz_mcq").generator.generate(GenerationContext(uuid.uuid4()))["title"]
        == "generated"
    )
    with pytest.raises(KeyError):
        reg.get("nope")
