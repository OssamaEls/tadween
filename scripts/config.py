"""Settings: built-in defaults (config.example.toml) overlaid with config.toml.

TADWEEN_CONFIG=/path/to/file.toml picks another settings file.
"""
import os
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(path=None):
    cfg = tomllib.loads((ROOT / "config.example.toml").read_text(encoding="utf-8"))
    chosen = path or os.environ.get("TADWEEN_CONFIG")
    p = Path(chosen) if chosen else ROOT / "config.toml"
    if not p.exists():
        if chosen:
            sys.exit(f"settings file not found: {p}")
        return cfg
    for section, values in tomllib.loads(p.read_text(encoding="utf-8")).items():
        if section not in cfg:
            sys.exit(f"{p}: unknown section [{section}]")
        for k, v in values.items():
            if k not in cfg[section]:
                sys.exit(f"{p}: unknown setting {section}.{k}")
            cfg[section][k] = v
    if cfg["cloud"]["method"] not in ("gemini-batch", "single"):
        sys.exit(f"{p}: cloud.method must be gemini-batch or single")
    return cfg


CFG = load()


def resolve(p):
    p = Path(p).expanduser()
    return p if p.is_absolute() else ROOT / p
