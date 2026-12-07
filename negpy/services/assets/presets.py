from negpy.kernel.system.i18n import tr
import hashlib
import json
import os
from typing import List, Dict, Any, Optional
from negpy.kernel.system.config import APP_CONFIG
from negpy.kernel.system.paths import get_resource_path

# Preset-level data that is not a config field. Reserved keys are stripped before a preset
# reaches WorkspaceConfig.from_flat_dict, which would otherwise warn about them as unknown.
PRESET_NOTES_KEY = "__notes"
_RESERVED_PRESET_KEYS = frozenset({PRESET_NOTES_KEY})


# A preset name is a filename. These characters, the control range and the traversal
# forms have to go before it reaches a path.
_INVALID_NAME_CHARS = '/\\:*?"<>|'


def sanitize_preset_name(name: str) -> str:
    """The usable part of a name: unusable characters become spaces, and leading or
    trailing dots go, so "../escaped" and ".." cannot address anything."""
    cleaned = "".join(" " if c in _INVALID_NAME_CHARS or ord(c) < 32 else c for c in name)
    return cleaned.strip().strip(".").strip()


def is_valid_preset_name(name: str) -> bool:
    """True when the name can be written as-is, with nothing silently rewritten."""
    return bool(name.strip()) and sanitize_preset_name(name) == name.strip()


def preset_fields(data: Dict[str, Any]) -> Dict[str, Any]:
    """Just the config fields, without the preset's own bookkeeping."""
    return {k: v for k, v in data.items() if k not in _RESERVED_PRESET_KEYS}


def preset_notes(data: Dict[str, Any]) -> str:
    value = data.get(PRESET_NOTES_KEY)
    return str(value) if value else ""


def with_preset_notes(fields: Dict[str, Any], notes: str) -> Dict[str, Any]:
    """A preset payload ready to save: fields plus notes, which are dropped when empty."""
    out = preset_fields(fields)
    if notes.strip():
        out[PRESET_NOTES_KEY] = notes.strip()
    return out


class Presets:
    """
    JSON I/O for user presets.
    """

    # Subdirectory of presets_dir. Empty = the edit presets themselves.
    _SUBDIR = ""

    @classmethod
    def _dir(cls) -> str:
        return os.path.join(APP_CONFIG.presets_dir, cls._SUBDIR) if cls._SUBDIR else APP_CONFIG.presets_dir

    @classmethod
    def _path(cls, name: str) -> str:
        return os.path.join(cls._dir(), f"{name}.json")

    @classmethod
    def exists(cls, name: str) -> bool:
        """Case-folded: on macOS and Windows a differently-cased name is the same file."""
        return name.strip().casefold() in {n.casefold() for n in cls.list_presets()}

    @classmethod
    def rename_preset(cls, old: str, new: str) -> bool:
        """One os.replace. Writing the new file and deleting the old one would delete the
        file it just wrote whenever the two names differ only in case."""
        if not is_valid_preset_name(new):
            return False
        src = cls._path(old)
        if not os.path.isfile(src):
            return False
        os.replace(src, cls._path(new.strip()))
        return True

    @classmethod
    def save_preset(cls, name: str, settings: Dict[str, Any]) -> None:
        # Written through a temp file: notes save on every keystroke, and a crash
        # mid-write would otherwise leave a truncated preset behind.
        if not is_valid_preset_name(name):
            raise ValueError(tr("Unusable preset name: {value!r}", value=name))
        os.makedirs(cls._dir(), exist_ok=True)
        filepath = cls._path(name.strip())
        tmp = filepath + ".tmp"
        with open(tmp, "w") as f_out:
            json.dump(settings, f_out, indent=4)
        os.replace(tmp, filepath)

    @classmethod
    def load_preset(cls, name: str) -> Optional[Dict[str, Any]]:
        filepath = cls._path(name)
        if not os.path.exists(filepath):
            return None
        try:
            with open(filepath, "r") as f_in:
                res = json.load(f_in)
        except (OSError, ValueError):
            return None
        return res if isinstance(res, dict) else None

    @classmethod
    def list_presets(cls) -> List[str]:
        directory = cls._dir()
        if not os.path.exists(directory):
            return []
        return [f[:-5] for f in os.listdir(directory) if f.endswith(".json")]

    @classmethod
    def delete_preset(cls, name: str) -> bool:
        filepath = cls._path(name)
        if not os.path.exists(filepath):
            return False
        os.remove(filepath)
        return True


class MetadataPresets(Presets):
    """Named sets of Metadata-panel values, in their own namespace so the edit
    preset list stays a list of looks."""

    _SUBDIR = "metadata"


# B&W fork: presets that ship with the app, in the repository's presets/ folder. They are
# copied into the user's presets folder, so they show in the Presets list and can be
# edited, renamed or deleted like the user's own. The ledger maps each bundled file to a
# hash of the content last copied (None for a same-name preset that was the user's own),
# so a deleted preset stays deleted, a later release adds its new ones, and a revised
# preset replaces the old copy only while the user has not edited it.
# Not a .json file, so list_presets never shows it as a preset.
_BUNDLED_LEDGER = ".bundled_presets.ledger"

# The first release's ledger was a plain list of file names. These are the hashes of the
# presets it copied, so an unedited copy from that release can still be updated.
_LEGACY_SEEDED_HASHES = {
    "Inspired by Ansel Adams.json": "b8a58fef34ba1674c0e1a640fb177b58966a9aa9cd93c5b68c32d329377a9f69",
    "Inspired by Daido Moriyama.json": "fdca61e957fa8e938c54bd4c44969a4ce6f24e9d7e178a855d332dac1573c513",
    "Inspired by Garry Winogrand.json": "9445bdea3f20c1ef8c2b85a2be5430cf5920e12eb6b2905e6ea37078f936fa8b",
    "Inspired by Henry Wessel.json": "71c12fb65a79ca659f2ec135bb664d68ecf4e8b4853f351d194b2dc5f4ae8c05",
    "Inspired by Mark Steinmetz.json": "76a357261e9cf5d6806f48270e4fe30b539305bf1a55785c1d8569ea5d661384",
    "Inspired by Sage Sohier.json": "7f2c8b3c882da7d60c321116dfcdb9917c0d498d3ab626986f87c71455e78733",
    "Inspired by Sebastiao Salgado.json": "ae5e327a7f4133d1cbc025966f5c2ce57b607f8557887f4edfaf057acce6d214",
}


def bundled_presets_dir() -> str:
    return get_resource_path("presets")


def _content_hash(data: Any) -> str:
    """Formatting-independent: the same settings hash the same however the file is laid out."""
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _read_json(path: str) -> Any:
    try:
        with open(path, "r") as f_in:
            return json.load(f_in)
    except (OSError, ValueError):
        return None


def _read_ledger(path: str) -> Dict[str, Optional[str]]:
    raw = _read_json(path)
    if isinstance(raw, dict):
        return {str(k): (v if isinstance(v, str) else None) for k, v in raw.items()}
    if isinstance(raw, list):
        return {str(k): _LEGACY_SEEDED_HASHES.get(str(k)) for k in raw}
    return {}


def _find_existing(target_dir: str, fname: str) -> Optional[str]:
    """The file in target_dir with this name, compared case-folded as macOS and Windows do."""
    for f in os.listdir(target_dir):
        if f.casefold() == fname.casefold():
            return os.path.join(target_dir, f)
    return None


def seed_bundled_presets(source_dir: Optional[str] = None, target_dir: Optional[str] = None) -> List[str]:
    """Copy each bundled preset into the presets folder: a new one once, and a revised one over
    the old copy only while that copy is unedited. Never over the user's own preset of the same
    name, and never back after a delete. Returns the names copied."""
    source_dir = source_dir or bundled_presets_dir()
    target_dir = target_dir or APP_CONFIG.presets_dir
    if not os.path.isdir(source_dir):
        return []
    ledger_path = os.path.join(target_dir, _BUNDLED_LEDGER)
    ledger = _read_ledger(ledger_path)
    os.makedirs(target_dir, exist_ok=True)
    copied: List[str] = []
    for fname in sorted(os.listdir(source_dir)):
        if not fname.endswith(".json"):
            continue
        data = _read_json(os.path.join(source_dir, fname))
        if not isinstance(data, dict):
            continue
        new_hash = _content_hash(data)
        existing = _find_existing(target_dir, fname)
        if fname not in ledger:
            if existing is not None:
                ledger[fname] = None  # the user's own preset: never touched
                continue
        else:
            old_hash = ledger[fname]
            if old_hash is None or old_hash == new_hash:
                continue
            if existing is None:
                ledger[fname] = new_hash  # deleted by the user: stays deleted
                continue
            if _content_hash(_read_json(existing)) != old_hash:
                ledger[fname] = new_hash  # edited by the user: kept
                continue
        dest = existing or os.path.join(target_dir, fname)
        tmp = dest + ".tmp"
        with open(tmp, "w") as f_out:
            json.dump(data, f_out, indent=4)
        os.replace(tmp, dest)
        ledger[fname] = new_hash
        copied.append(fname[:-5])
    with open(ledger_path, "w") as f_out:
        json.dump(dict(sorted(ledger.items())), f_out, indent=4)
    return copied
