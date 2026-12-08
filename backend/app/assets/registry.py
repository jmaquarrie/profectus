"""In-process registry: asset-type key → definition, generator, validator.

The `asset_types` table is the persisted, agent-visible list (including
AI-invented types); this registry supplies the code behind each built-in key.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.assets.base import AssetGenerator, AssetValidator, BasicValidator, StubGenerator
from app.assets.catalogue import CATALOGUE, AssetTypeDef

STUB_GENERATOR = "stub"
BASIC_VALIDATOR = "basic"


@dataclass
class RegisteredType:
    definition: AssetTypeDef
    generator: AssetGenerator
    validator: AssetValidator
    generator_name: str = STUB_GENERATOR
    validator_name: str = BASIC_VALIDATOR


class AssetRegistry:
    def __init__(self, definitions: tuple[AssetTypeDef, ...] = CATALOGUE) -> None:
        self._types: dict[str, RegisteredType] = {
            d.key: RegisteredType(
                definition=d,
                generator=StubGenerator(d.key),
                validator=BasicValidator(requires_citations=d.requires_citations),
            )
            for d in definitions
        }

    def all_keys(self) -> list[str]:
        return list(self._types)

    def get(self, key: str) -> RegisteredType:
        try:
            return self._types[key]
        except KeyError:
            raise KeyError(f"Unknown asset type {key!r}") from None

    def register_generator(self, key: str, generator: AssetGenerator, name: str) -> None:
        reg = self.get(key)
        reg.generator, reg.generator_name = generator, name

    def register_validator(self, key: str, validator: AssetValidator, name: str) -> None:
        reg = self.get(key)
        reg.validator, reg.validator_name = validator, name


registry = AssetRegistry()
