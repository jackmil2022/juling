"""Preserve published schema identifiers when HTTP models move packages."""

from typing import Any

from fastapi import FastAPI

_CREDENTIAL_MODELS = (
    "CreateCredentialRequest",
    "CredentialListResponse",
    "CredentialResponse",
    "UpdateCredentialRequest",
)
_LEGACY_NAMES = {
    f"app__schemas__{domain}__{model}": f"server__routers__{domain}__{model}"
    for domain in ("agent_config", "providers")
    for model in _CREDENTIAL_MODELS
}
_SCHEMA_REF = "#/components/schemas/"


def _update_references(node: Any, names: dict[str, str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(value, str) and value in names:
                node[key] = names[value]
            else:
                _update_references(value, names)
    elif isinstance(node, list):
        for child in node:
            _update_references(child, names)


class JulingAPI(FastAPI):
    def openapi(self) -> dict[str, Any]:
        cached = self.openapi_schema
        document = super().openapi()
        if document is cached:
            return document

        schemas = document.get("components", {}).get("schemas", {})
        references = {}
        for current, published in _LEGACY_NAMES.items():
            if current in schemas:
                schemas[published] = schemas.pop(current)
                references[_SCHEMA_REF + current] = _SCHEMA_REF + published
        if references:
            _update_references(document, references)
        return document
