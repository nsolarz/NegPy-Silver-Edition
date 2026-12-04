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
