"""NegPy Silver Edition: the photographer-inspired presets that ship with the app."""

import json
import os

import pytest

from negpy.desktop.settings_catalog import preset_config, rows_for_keys
from negpy.features.process.models import ProcessMode
from negpy.services.assets.presets import bundled_presets_dir, preset_fields, preset_notes, seed_bundled_presets

pytestmark = pytest.mark.bw_edition

_NAMES = (
    "Inspired by Mark Steinmetz",
    "Inspired by Henry Wessel",
    "Inspired by Garry Winogrand",
    "Inspired by Sage Sohier",
    "Inspired by Daido Moriyama",
    "Inspired by Ansel Adams",
    "Inspired by Sebastiao Salgado",
)


def _load(name):
    with open(os.path.join(bundled_presets_dir(), f"{name}.json")) as f:
        return json.load(f)


def test_every_preset_ships():
    shipped = sorted(f[:-5] for f in os.listdir(bundled_presets_dir()) if f.endswith(".json"))
    assert shipped == sorted(_NAMES)


@pytest.mark.parametrize("name", _NAMES)
def test_every_field_is_a_preset_row(name):
    data = _load(name)
    fields = set(preset_fields(data))
    covered = {f for r in rows_for_keys(data) for f in r.fields}
    assert fields <= covered, fields - covered


@pytest.mark.parametrize("name", _NAMES)
def test_each_preset_loads_as_a_metered_bw_print_on_a_bw_paper(name):
    data = _load(name)
    cfg = preset_config(data)
    assert cfg.process.process_mode == ProcessMode.BW
    assert cfg.exposure.auto_exposure and cfg.exposure.auto_normalize_contrast
    assert cfg.exposure.paper_profile in {
        "ilford_mg_rc",
        "ilford_fb_classic",
        "foma_fomatone",
        "foma_fomabrom",
        "kodak_polymax_ii",
        "kodak_polycontrast_iv",
    }
    assert 50.0 <= cfg.exposure.grade <= 180.0
    assert cfg.exposure.paper_profile == data["paper_profile"]
    assert "not affiliated with or endorsed by" in preset_notes(data)


def test_seeding_copies_once_and_a_deleted_preset_stays_deleted(tmp_path):
    target = tmp_path / "presets"
    assert sorted(seed_bundled_presets(target_dir=str(target))) == sorted(_NAMES)
    (target / "Inspired by Daido Moriyama.json").unlink()
    assert seed_bundled_presets(target_dir=str(target)) == []
    assert not (target / "Inspired by Daido Moriyama.json").exists()


def test_seeding_never_overwrites_a_users_preset(tmp_path):
    target = tmp_path / "presets"
    target.mkdir()
    mine = target / "Inspired by Henry Wessel.json"
    mine.write_text('{"grade": 140}')
    copied = seed_bundled_presets(target_dir=str(target))
    assert "Inspired by Henry Wessel" not in copied
    assert json.loads(mine.read_text()) == {"grade": 140}


def test_a_new_bundled_preset_arrives_in_a_later_release(tmp_path):
    source = tmp_path / "bundled"
    source.mkdir()
    (source / "A.json").write_text('{"grade": 100}')
    target = tmp_path / "presets"
    assert seed_bundled_presets(str(source), str(target)) == ["A"]
    (source / "B.json").write_text('{"grade": 90}')
    assert seed_bundled_presets(str(source), str(target)) == ["B"]


def test_the_seeding_ledger_is_not_listed_as_a_preset(tmp_path, monkeypatch):
    from negpy.kernel.system.config import APP_CONFIG
    from negpy.services.assets.presets import Presets

    target = tmp_path / "presets"
    seed_bundled_presets(target_dir=str(target))
    monkeypatch.setattr(APP_CONFIG, "presets_dir", str(target))
    assert sorted(Presets.list_presets()) == sorted(_NAMES)


_NOT_TONAL = (
    "selenium_strength",
    "sepia_strength",
    "gold_strength",
    "blue_strength",
    "copper_strength",
    "vanadium_strength",
    "shadow_tint_strength",
    "highlight_tint_strength",
    "vignette_stops",
    "sharpen",
    "glow_amount",
    "halation_strength",
)


@pytest.mark.parametrize("name", _NAMES)
def test_each_preset_is_tone_and_contrast_only(name):
    fields = set(preset_fields(_load(name)))
    assert not fields & set(_NOT_TONAL), fields & set(_NOT_TONAL)


def _release(source, name, data):
    source.mkdir(exist_ok=True)
    (source / f"{name}.json").write_text(json.dumps(data))


def test_a_revised_preset_replaces_an_unedited_copy(tmp_path):
    source, target = tmp_path / "bundled", tmp_path / "presets"
    _release(source, "A", {"grade": 100})
    assert seed_bundled_presets(str(source), str(target)) == ["A"]
    _release(source, "A", {"grade": 90})
    assert seed_bundled_presets(str(source), str(target)) == ["A"]
    assert json.loads((target / "A.json").read_text()) == {"grade": 90}
    assert seed_bundled_presets(str(source), str(target)) == []


def test_a_revised_preset_keeps_the_users_edits(tmp_path):
    source, target = tmp_path / "bundled", tmp_path / "presets"
    _release(source, "A", {"grade": 100})
    seed_bundled_presets(str(source), str(target))
    (target / "A.json").write_text('{"grade": 130}')
    _release(source, "A", {"grade": 90})
    assert seed_bundled_presets(str(source), str(target)) == []
    assert json.loads((target / "A.json").read_text()) == {"grade": 130}


def test_a_revised_preset_does_not_bring_back_a_deleted_one(tmp_path):
    source, target = tmp_path / "bundled", tmp_path / "presets"
    _release(source, "A", {"grade": 100})
    seed_bundled_presets(str(source), str(target))
    (target / "A.json").unlink()
    _release(source, "A", {"grade": 90})
    assert seed_bundled_presets(str(source), str(target)) == []
    assert not (target / "A.json").exists()


def test_a_revised_preset_never_replaces_a_users_own_same_name_preset(tmp_path):
    source, target = tmp_path / "bundled", tmp_path / "presets"
    target.mkdir()
    (target / "A.json").write_text('{"grade": 140}')
    _release(source, "A", {"grade": 100})
    seed_bundled_presets(str(source), str(target))
    _release(source, "A", {"grade": 90})
    assert seed_bundled_presets(str(source), str(target)) == []
    assert json.loads((target / "A.json").read_text()) == {"grade": 140}


def test_an_unedited_copy_from_the_first_release_is_updated(tmp_path):
    from negpy.services.assets import presets as presets_mod

    target = tmp_path / "presets"
    target.mkdir()
    first = {"paper_profile": "ilford_mg_rc", "grade": 60}
    edited = {"paper_profile": "ilford_mg_rc", "grade": 75}
    (target / "Inspired by Daido Moriyama.json").write_text(json.dumps(first, indent=4))
    (target / "Inspired by Henry Wessel.json").write_text(json.dumps(edited))
    (target / ".bundled_presets.ledger").write_text(json.dumps(sorted(f"{n}.json" for n in _NAMES)))
    legacy = dict(presets_mod._LEGACY_SEEDED_HASHES)
    legacy["Inspired by Daido Moriyama.json"] = presets_mod._content_hash(first)
    legacy["Inspired by Henry Wessel.json"] = presets_mod._content_hash({"paper_profile": "ilford_mg_rc", "grade": 110})
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(presets_mod, "_LEGACY_SEEDED_HASHES", legacy)
        copied = seed_bundled_presets(target_dir=str(target))
    assert copied == ["Inspired by Daido Moriyama"]
    assert json.loads((target / "Inspired by Daido Moriyama.json").read_text()) == _load("Inspired by Daido Moriyama")
    assert json.loads((target / "Inspired by Henry Wessel.json").read_text()) == edited


def test_legacy_hashes_match_the_first_release(tmp_path):
    """The recorded hashes are of the first release's files, which differ from today's."""
    from negpy.services.assets.presets import _LEGACY_SEEDED_HASHES

    assert set(_LEGACY_SEEDED_HASHES) == {f"{n}.json" for n in _NAMES}
