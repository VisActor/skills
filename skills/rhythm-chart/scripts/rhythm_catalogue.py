"""Load the same market and soundtrack catalogue for the UI and CLI."""

from market import load_evidenced_prices
from story import ASSETS, read_json, require

LIBRARY = ASSETS / "rhythm"
CATALOGUE_PATH = LIBRARY / "catalogue.json"
_CATALOGUE_MTIME = 0
CATALOGUE = {}
MUSIC = {}
MARKETS = {}
TRACKS = {}
TRACK_PATHS = {}
DEFAULT_TRACK = None


def track_path(track):
    if track in TRACK_PATHS:
        return TRACK_PATHS[track]
    folder = "local-music" if MUSIC.get(track, {}).get("local") else "music"
    return LIBRARY / folder / f"{track}.m4a"


def track_beats(track):
    path = track_path(track).with_suffix(".beats.csv")
    return path.read_text(encoding="utf-8-sig") if path.is_file() else None


def refresh_catalogue(*, force=False):
    """Hot-reload ``catalogue.json`` into module dicts whenever the file changes on disk."""
    global _CATALOGUE_MTIME, DEFAULT_TRACK
    mtime = CATALOGUE_PATH.stat().st_mtime_ns
    if not force and mtime == _CATALOGUE_MTIME and CATALOGUE:
        return CATALOGUE
    raw = read_json(CATALOGUE_PATH)
    MUSIC.clear()
    MUSIC.update(raw["music"])

    raw_markets = {
        market: entry for market, entry in raw["markets"].items()
        if not entry.get("local") or (LIBRARY / "markets" / f"{market}.csv").is_file()
    }
    for market_id, entry in list(raw_markets.items()):
        if "dataset" in entry:
            raw_markets[market_id] = {**raw_markets[entry["dataset"]], **entry}
    MARKETS.clear()
    MARKETS.update(raw_markets)

    TRACK_PATHS.clear()
    for track, entry in MUSIC.items():
        folder = "local-music" if entry.get("local") else "music"
        candidate = LIBRARY / folder / f"{track}.m4a"
        if candidate.is_file():
            TRACK_PATHS[track] = candidate
    TRACKS.clear()
    TRACKS.update({track: MUSIC[track] for track in TRACK_PATHS})

    visible_music = {
        track: entry for track, entry in TRACKS.items() if not entry.get("archived")
    }
    visible_markets = {
        market: entry for market, entry in MARKETS.items() if not entry.get("archived")
    }
    DEFAULT_TRACK = next(
        (track for track in (raw.get("defaultTrack"), "unity") if track in visible_music),
        None,
    )
    CATALOGUE.clear()
    CATALOGUE.update(raw)
    CATALOGUE["music"] = visible_music
    CATALOGUE["markets"] = visible_markets
    CATALOGUE["defaultTrack"] = DEFAULT_TRACK
    _CATALOGUE_MTIME = mtime
    return CATALOGUE


refresh_catalogue(force=True)


def add_music_credit(data, track):
    music = TRACKS[track]
    license_name = music.get("license", "CC BY 4.0")
    license_url = music.get("licenseUrl", "https://creativecommons.org/licenses/by/4.0/")
    label = f"{music['name']} · {music['artist']} · {license_name}"
    existing_ids = {s.get("id") for s in data["sources"]}
    if any(s.get("label") == label for s in data["sources"]):
        return
    src_id = "soundtrack"
    if src_id in existing_ids:
        k = 2
        while f"soundtrack-{k}" in existing_ids:
            k += 1
        src_id = f"soundtrack-{k}"
    data["sources"].append({
        "id": src_id,
        "label": label,
        "kind": "public",
        "url": music["url"],
        "note": f"{license_name} · {license_url} · {music.get('edit', 'M4A 转码，可叠加节拍')}，可选裁剪和淡出",
    })


def market_dataset_id(market):
    require(market in MARKETS, "请选择内置行情或上传行情 CSV。")
    return MARKETS[market].get("dataset", market)


def market_evidence(market):
    """Read the single unified evidence JSON for built-in ``market``."""
    dataset = market_dataset_id(market)
    path = LIBRARY / "markets" / f"{dataset}.json"
    return read_json(path) if path.is_file() else {}


def load_market_inputs(market, title=None):
    """Unified 2-file entry point for built-in markets (``<id>.csv`` + ``<id>.json``).

    Returns ``(data, evidence)`` parsed through the exact same ``load_evidenced_prices``
    pipeline used for user-uploaded CSV + evidence JSON pairs.
    """
    dataset = market_dataset_id(market)
    snapshot = LIBRARY / "markets" / dataset
    evidence = read_json(snapshot.with_suffix(".json"))
    data = load_evidenced_prices(snapshot.with_suffix(".csv"), evidence, title)
    return data, evidence


def sample_market(market, title=None):
    data, _ = load_market_inputs(market, title)
    return data
