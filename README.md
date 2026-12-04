<div align="center">
  <img src="media/icons/icon.svg" width="96" height="96" alt="NegPy Silver Edition logo"><h1>NegPy Silver Edition</h1>

  [![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-blue.svg)](LICENSE)
  [![Platform](https://img.shields.io/badge/platform-linux%20%7C%20macos%20%7C%20windows-lightgrey)](#getting-started)
  [![Film](https://img.shields.io/badge/film-B%26W%20negative-lightgrey?logo=googlephotos&logoColor=white)](#how-it-differs-from-negpy)
  [![Based on NegPy](https://img.shields.io/badge/based%20on-NegPy-red)](https://github.com/marcinz606/NegPy)

  [![Python](https://img.shields.io/badge/python-3.13%2B-blue)](pyproject.toml)
  [![Rust](https://img.shields.io/badge/rust-negpy__core-orange?logo=rust)](negpy_core)
  [![GPU](https://img.shields.io/badge/GPU-WebGPU-005A9C)](docs/PIPELINE.md)
  [![Qt](https://img.shields.io/badge/UI-PyQt6-41CD52?logo=qt&logoColor=white)](https://www.riverbankcomputing.com/software/pyqt/)
</div>

NegPy Silver Edition turns scans of black and white negatives into finished prints. It is a fork of [NegPy](https://github.com/marcinz606/NegPy) by Marcin Zawalski, cut down to one job: B&W negative conversion. Every frame is printed as a B&W negative on a modelled darkroom paper, and the color negative and slide controls are gone from the interface. It runs on Linux, macOS and Windows.

![NegPy main window](docs/media/0680.webp)

The [User Guide](docs/USER_GUIDE.md) and [PIPELINE.md](docs/PIPELINE.md) are NegPy's own. They still describe the color and slide modes, which this edition does not show. Everything they say about B&W Negative applies here.

## How it differs from NegPy

* **B&W only.** Every frame, new or old, opens as a B&W Negative. Edits, presets and roll defaults saved in a color or slide mode are read as B&W. The film mode switch is hidden.
* **Color scans of B&W film still work.** Detection still notices when a scan was captured in color, and the Filter row (Wratten filters on a panchromatic film) uses it to mix the channels into one density.
* **Color-only controls are hidden.** Orange mask removal, color filtration, Cast Removal, crosstalk, Fade Restoration, Dye Separation, chroma denoise and the color print stocks do not appear.
* **Its own data folder.** Edits, settings and presets live in `Documents/NegPy Silver Edition`, separate from NegPy's. You can install both, and this edition never rewrites edits saved by NegPy.
* **Its own app.** On macOS it installs as *NegPy Silver Edition.app* with its own bundle id, beside NegPy.app. The updater checks this repository's releases, never NegPy's.
* **Soft fork.** NegPy's color code stays in the tree, switched off, so upstream fixes keep merging cleanly. All of the fork's switches are in [`negpy/edition.py`](negpy/edition.py).

## Features

### Conversion

* The print is built in density space on an H&D curve (toe, straight section, shoulder) and graded in ISO-R points like darkroom paper.
* Split Grade and Zone Density shape shadows and highlights separately.
* Auto Density and Auto Grade meter each frame to adjustable targets.
* B&W paper profiles from Ilford (Multigrade RC, Multigrade FB Classic), Foma (Fomatone MG Classic, Fomabrom Variant) and Kodak (Polymax II RC, Polycontrast IV RC) datasheets, plus a neutral *Digital* curve.

### Rolls

* The library is a list of rolls: imported folders, or virtual rolls built from any frames.
* Roll-wide defaults for crop, calibration, metering, raw decode, lens and metadata, with per-frame overrides.
* Roll Analysis gives every frame of a roll, or of a scene within it, the same baseline.
* Keep/reject triage, half-frame splitting, stitching, and search by metadata or (opt-in) content.

### Capture

* Film scanners: Plustek OpticFilm 8200i SE, 8200i, 8100 V2, 8300i SE, 7600i v1 and 7600i v2 over USB, Nikon Coolscan, Reflecta, Pacific Image, and anything SANE supports.
* Tethered camera scanning (macOS and Linux) ([guide](docs/CAMERA_SCANNING.md)).
* Flat-field correction and lens correction read from the file.
* Camera RAWs, TIFF, DNG, JPEG XL and scanner formats such as Pakon, Coolscan NEF, Flextight FFF and Noritsu.

### Darkroom

* Dodge and burn with polygon, oval and card-edge masks, each with its own strength, feather, contrast grade and tone limit.
* Chemical toning: selenium, sepia, gold, iron blue, copper and vanadium, plus split toning.
* Alternative processes: lith, cyanotype and Sabattier.
* Darkroom tools: test strips, ring-around, step wedge, zone overlay, spot densitometer and zone placement.
* Contrast mask, tilt and swing, edge burn, filed carrier and print mats.
* Dust, hair and scratch removal, automatic or painted, keeping the film grain. (IR dust removal does not work on silver film, which blocks infrared.)
* GPU rendering through wgpu (Vulkan, Metal or DX12), and a multi-core CPU path in Rust that gives the same result.

### Output

* ICC color management, monitor profile detection and soft proofing, including a Gray Gamma 2.2 greyscale profile.
* Export to JPEG, TIFF, PNG, WebP and JPEG XL, with borders, presets, contact sheets and [filename templates](docs/TEMPLATING.md).
* A flat 16-bit TIFF master for other editors, or a linear export that skips the pipeline.
* Gear and capture metadata written to EXIF and XMP.

### Your data

* Non-destructive: source files are never modified.
* Edits live in a local SQLite database keyed by file content, so files can move. Optional `.negpy` sidecars sit next to the scans.
* Undo history and named work prints survive a restart.
* [Keyboard shortcuts](docs/KEYBOARD.md) can be remapped.

## Languages

The interface is NegPy's, translated into English, Simplified Chinese, Japanese, Korean, German, Vietnamese, Norwegian Bokmål and Italian. Choose one in **Preferences → Interface → Language**, then restart. The fork's own additions, such as the About box note, are in English only. [README.it.md](README.it.md) is NegPy's Italian README and does not describe this edition.

## Getting started

Run it from source: [CONTRIBUTING.md](CONTRIBUTING.md#development-setup) has the steps. Install `uv` and `rustup`, then run `make install` and `make run`.

```bash
git clone https://github.com/nsolarz/NegPy-Silver-Edition.git
cd NegPy-Silver-Edition
make install
make run
```

Builds, when published, are on this repository's [Releases page](https://github.com/nsolarz/NegPy-Silver-Edition/releases). They are not signed, so expect a warning on first run.

### Linux

Make the `.AppImage` executable with `chmod +x` and run it. Linux packages still carry the name *NegPy*.

Optional, for SANE and camera scanning:
```
sudo apt install libsane        # Debian/Ubuntu
sudo pacman -S sane libgphoto2  # Arch
```

### macOS

1. Open the `.dmg` and drag *NegPy Silver Edition* to `/Applications`.
2. Run `xattr -cr "/Applications/NegPy Silver Edition.app"` in Terminal, or right-click the app and choose **Open** the first time.
3. Launch it.

Optional, for SANE and camera scanning ([Homebrew](https://brew.sh/)):
```
brew install sane-backends libgphoto2
```

To build the DMG yourself on a Mac:
```bash
CFLAGS="-I$(brew --prefix)/include" LDFLAGS="-L$(brew --prefix)/lib" uv sync --all-groups
NEGPY_MACOS_ARCH=arm64 uv run python build.py   # or x86_64 for Intel
```
The DMG lands in `dist/`. `VERSION` must hold a valid Python version, such as `0.71.1` or `0.71.1+silver.1`, when you run `uv sync`.

### Windows

Run the installer past the warnings. The Windows installer still carries the name *NegPy*.

Plustek OpticFilm scanners need the WinUSB driver, installed with [Zadig](https://zadig.akeo.ie/) in place of the SilverFast driver. See [PLUSTEK_WINDOWS.md](docs/PLUSTEK_WINDOWS.md). Camera scanning is not available on Windows.

## Data location

Everything is in `Documents/NegPy Silver Edition`, separate from NegPy's `Documents/NegPy`. On Windows, if that folder is blocked, the app asks for another and suggests Local AppData. `NEGPY_USER_DIR` overrides both.

* `edits.db`: your edits.
* `settings.db`: app settings.
* `cache/`: thumbnails. Safe to delete.
* `export/`: default export folder.
* `icc/`: paper and printer profiles.
* `override.toml`: startup overrides (below).

## Troubleshooting

If NegPy Silver Edition crashes on startup or renders wrong, edit `override.toml` (written on first run). Most `[performance]` values are also in Preferences (`Ctrl + ,`), but the file wins.

```toml
[rendering]
# Options: "auto", "vulkan" (Linux/Win), "dx12" (Win), "metal" (macOS), "cpu"
backend = "vulkan"

[display]
# Qt scene-graph backend. Options: "auto", "vulkan", "d3d12", "metal", "opengl", "software"
qt_rhi_backend = "auto"

# Window system plugin (Linux only). Options: "auto", "xcb", "wayland"
qt_platform = "auto"

[performance]
# Cap GPU texture size in pixels — useful on low-VRAM cards. "auto" = no limit.
max_texture_size = "auto"

# Force HQ preview on/off. Uncomment to override saved preference.
# force_hq_preview = false

# Long edge of the interactive preview in pixels (512-8192). Higher is a sharper
# canvas and more VRAM per frame.
# preview_render_size = 1600

# Preview cache size — keeps recently-viewed photos in memory for instant navigation.
# Lower these on low-RAM machines. Uncomment to override defaults (~1.2 GB / 8 photos).
# preview_cache_max_bytes = 1200000000
# preview_cache_max_entries = 8

[logging]
# "debug", "info", "warning", "error"
level = "info"
```

`backend = "cpu"` turns GPU rendering off if the GPU backend crashes.

## More

* [Upstream roadmap](docs/ROADMAP.md)
* [Upstream changelog](docs/CHANGELOG.md)
* [Contributing](CONTRIBUTING.md)

## License

[GPL-3](LICENSE), the same as NegPy.

## Credits

NegPy Silver Edition is built on [NegPy](https://github.com/marcinz606/NegPy) by Marcin Zawalski and its contributors. All of the conversion engine, darkroom tools, scanner support and UI are theirs. This fork only locks the app to black and white and renames it. Third-party credits are in [NOTICE.md](NOTICE.md).

If you like NegPy, you can buy its author a roll of film:

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/marcinzawalski)
