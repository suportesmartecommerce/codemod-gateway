"""Finds provider bundles via entry points.

Set CODEMOD_PROVIDER_BUNDLE=internal to use the private one.
"""

from __future__ import annotations

from importlib.metadata import entry_points

from codemod_gateway.providers.base import ProviderBundle

GROUP = "codemod_gateway.providers"


def available_bundles() -> list[str]:
    return sorted(ep.name for ep in entry_points(group=GROUP))


def load_bundle(name: str = "reference") -> ProviderBundle:
    for ep in entry_points(group=GROUP):
        if ep.name == name:
            bundle = ep.load()()
            if not isinstance(bundle, ProviderBundle):
                raise TypeError(f"entry point {name!r} does not implement ProviderBundle")
            return bundle
    if name == "reference":
        # running from a checkout without pip install -e
        from codemod_gateway.providers.reference import ReferenceBundle

        return ReferenceBundle()
    raise LookupError(f"provider bundle {name!r} not installed; available: {available_bundles()}")
