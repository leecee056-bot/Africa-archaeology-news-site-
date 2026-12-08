"""YAML config loading helpers for Archaeology News Africa."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = REPO_ROOT / "config"

CONFIG_FILES = {
    "sources": "sources.yaml",
    "keywords": "keywords.yaml",
    "scholars": "scholars.yaml",
    "curated": "curated.yaml",
    "heritage_sites": "heritage_sites.yaml",
    "artefacts": "artefacts.yaml",
    "playlists": "playlists.yaml",
}


def load_yaml(path: Path) -> Any:
    """Load a YAML file and return its parsed contents."""
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    return {} if data is None else data


def load_config(name: str, config_dir: Path | None = None) -> Any:
    """Load a named config file from the config directory.

    ``name`` is one of: sources, keywords, scholars, curated, heritage_sites,
    artefacts, playlists.
    """
    if name not in CONFIG_FILES:
        raise KeyError(f"Unknown config name: {name!r}")
    directory = config_dir or CONFIG_DIR
    return load_yaml(directory / CONFIG_FILES[name])


def load_all_configs(config_dir: Path | None = None) -> dict[str, Any]:
    """Load every Phase 1 config file into a dict keyed by name."""
    return {name: load_config(name, config_dir=config_dir) for name in CONFIG_FILES}
