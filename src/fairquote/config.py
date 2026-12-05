"""Configuration from a TOML file. The bot key is a path to the file FairVenue's
"Create API key & download JSON" button gives you; the key itself never enters this repo."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, fields
from decimal import Decimal
from pathlib import Path

from .strategy import Params, Risk

PINS_SHA256 = "ba25da81e3ebc9f6679a184993dbc4a64fd089684f54e174e8ad654b725232d4"


@dataclass
class Config:
    bot_key_path: Path = Path("~/.fairquote/bot-key.json")
    installation_path: Path = Path("~/.fairquote/installation.json")
    installation_sha256: str = PINS_SHA256
    continuity_dir: Path = Path("~/.fairquote/continuity")
    state_dir: Path = Path("~/.fairquote/state")
    api_url: str = "https://app.fairvenue.xyz/"
    loop_seconds: float = 3.0
    heartbeat_seconds: int = 90
    paper_wallet: Decimal = Decimal(10000)
    params: Params = field(default_factory=Params)
    risk: Risk = field(default_factory=Risk)


def _coerce(cls, table: dict):
    kw = {}
    for f in fields(cls):
        if f.name in table:
            v = table[f.name]
            kw[f.name] = Decimal(str(v)) if "Decimal" in str(f.type) else v
    return cls(**kw)


def load(path: str | Path | None) -> Config:
    cfg = Config()
    if path:
        data = tomllib.loads(Path(path).expanduser().read_text())
        fv = data.get("fairvenue", {})
        for k in ("bot_key_path", "installation_path", "continuity_dir", "state_dir"):
            if k in fv:
                setattr(cfg, k, Path(fv[k]))
        for k in ("api_url", "installation_sha256"):
            if k in fv:
                setattr(cfg, k, fv[k])
        run = data.get("run", {})
        for k in ("loop_seconds", "heartbeat_seconds"):
            if k in run:
                setattr(cfg, k, run[k])
        if "paper_wallet" in run:
            cfg.paper_wallet = Decimal(str(run["paper_wallet"]))
        cfg.params = _coerce(Params, data.get("strategy", {}))
        cfg.risk = _coerce(Risk, data.get("risk", {}))
    for k in ("bot_key_path", "installation_path", "continuity_dir", "state_dir"):
        setattr(cfg, k, getattr(cfg, k).expanduser())
    return cfg
