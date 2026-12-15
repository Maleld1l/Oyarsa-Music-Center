# Copyright (C) 2026 Roger Barthares
# SPDX-License-Identifier: GPL-3.0-only
"""Deep verification for oyarsa.py.

Run:  QT_QPA_PLATFORM=offscreen python3 tests/deep_check.py

Every run builds a throw-away home and points OYARSA_DATA/OYARSA_CACHE into it, so a
real library, config or device list on this machine can never be touched. The suite
covers the places a regression has actually hurt before: settings surviving a save and
a restart, the config backup, remembered devices and shared presets, the two grids, the
Audiobooks tab, playlists,
smart playlists, multi-folder and selected-item sync, and session restore. Exit code 0
means every check passed.
"""
import atexit
import ast
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import wave

import mutagen

HOME = tempfile.mkdtemp(prefix="oyarsa-deep-")
os.environ["HOME"] = HOME
DATA = os.path.join(HOME, "Oyarsa")
CACHE = os.path.join(HOME, ".cache", "Oyarsa")
os.environ["OYARSA_DATA"] = DATA
os.environ["OYARSA_CACHE"] = CACHE
# Keep the suite off the real session bus: the app under test must not take over
# the desktop's media-player name while the user is listening to something.
os.environ["OYARSA_NO_MPRIS"] = "1"
# no real MTP work in a test run: no daemon, no USB list, no gvfs question
os.environ["OYARSA_NO_MTP"] = "1"
os.environ["XDG_RUNTIME_DIR"] = HOME
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
atexit.register(shutil.rmtree, HOME, True)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
sys.path.insert(0, ROOT)
sys.path.insert(0, ASSETS)

from mutagen.id3 import ID3, TALB, TCON, TDRC, TIT2, TPE1, TRCK, USLT  # noqa: E402
from mutagen.wave import WAVE  # noqa: E402
from PySide6.QtCore import QRect, Qt  # noqa: E402
from PySide6.QtGui import QTextCursor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QInputDialog,  # noqa: E402
                               QLabel, QMessageBox, QPushButton, QToolButton)

import oyarsa  # noqa: E402

RESULTS = []
SECTION = [""]


def section(name):
    SECTION[0] = name
    print(f"\n== {name}")


def check(name, condition, detail=""):
    ok = bool(condition)
    RESULTS.append((SECTION[0], name, ok, detail))
    print(("  PASS  " if ok else "  FAIL  ") + name + ("" if ok else f"   <- {detail}"))
    return ok


def ffmpeg(*args):
    return subprocess.run(["ffmpeg", "-y", "-v", "error", *args], capture_output=True,
                          text=True)


def write_wav(path, title, artist, album, track, seconds=1.0, year="1992"):
    with wave.open(path, "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(44100)
        n = int(44100 * seconds)
        f.writeframes(b"".join(struct.pack("<hh", int(900 * ((i // 40) % 3)), 0)
                               for i in range(n)))
    audio = WAVE(path)
    if audio.tags is None:
        audio.add_tags()
    audio.tags.add(TIT2(encoding=3, text=title))
    audio.tags.add(TPE1(encoding=3, text=artist))
    audio.tags.add(TALB(encoding=3, text=album))
    audio.tags.add(TRCK(encoding=3, text=str(track)))
    audio.tags.add(TDRC(encoding=3, text=year))
    audio.tags.add(TCON(encoding=3, text="Electronic"))
    audio.save()


def all_items(tree):
    out = []
    stack = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    while stack:
        item = stack.pop()
        out.append(item)
        stack.extend(item.child(i) for i in range(item.childCount()))
    return out


# ---------------------------------------------------------------- fixtures
MUSIC = os.path.join(HOME, "Music")
ALBUM_A = os.path.join(MUSIC, "Aphex Twin", "Selected Ambient Works")
ALBUM_B = os.path.join(MUSIC, "Boards of Canada", "Music Has the Right")
os.makedirs(ALBUM_A)
os.makedirs(ALBUM_B)
WAV1 = os.path.join(ALBUM_A, "01 - Alpha.wav")
WAV2 = os.path.join(ALBUM_A, "02 - Beta.wav")
FLAC1 = os.path.join(ALBUM_B, "01 - Gamma.flac")
MP3A = os.path.join(ALBUM_B, "01 - Delta.mp3")
write_wav(WAV1, "Alpha", "Aphex Twin", "Selected Ambient Works", 1)
write_wav(WAV2, "Beta", "Aphex Twin", "Selected Ambient Works", 2)
ffmpeg("-i", WAV1, "-c:a", "flac", "-metadata", "title=Gamma", "-metadata",
       "artist=Boards of Canada", "-metadata", "album=Music Has the Right", "-metadata",
       "tracknumber=1", "-metadata", "date=1998", FLAC1)
ffmpeg("-i", WAV2, "-c:a", "libmp3lame", "-b:a", "128k", "-metadata", "title=Delta",
       "-metadata", "artist=MP3 Artist", "-metadata", "album=Compilation", "-metadata",
       "tracknumber=1", MP3A)

AB = os.path.join(HOME, "Audiobooks")
AB_BOOK = os.path.join(AB, "Dune")
os.makedirs(AB_BOOK)
chapters = "".join(f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={i * 3000}\nEND={(i + 1) * 3000}\n"
                   f"title=Chapter {i + 1}\n" for i in range(4))
meta = os.path.join(HOME, "chapters.txt")
with open(meta, "w", encoding="utf-8") as f:
    f.write(";FFMETADATA1\n" + chapters)
ffmpeg("-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "12", "-c:a", "aac",
       os.path.join(HOME, "silence.m4a"))
AB_CH1 = os.path.join(AB_BOOK, "Chapter 01.m4b")
AB_CH2 = os.path.join(AB_BOOK, "Chapter 02.m4b")
for path, title in ((AB_CH1, "Chapter 01"), (AB_CH2, "Chapter 02")):
    ffmpeg("-i", os.path.join(HOME, "silence.m4a"), "-i", meta, "-map_metadata", "1",
           "-c", "copy", "-metadata", f"title={title}", "-metadata",
           "artist=Frank Herbert", "-metadata", "album=Dune", path)
AB_LOOSE = os.path.join(AB, "The Hobbit.m4b")
ffmpeg("-i", os.path.join(HOME, "silence.m4a"), "-c", "copy", "-metadata",
       "title=The Hobbit", "-metadata", "artist=J. R. R. Tolkien", AB_LOOSE)

app = QApplication([])
oyarsa.install_app_style(app)
REAL_DETECT_DEVICES = oyarsa.detect_devices
oyarsa.detect_devices = lambda: []
oyarsa.cd_drive_states = lambda: {}


def fresh_config(**values):
    cfg = json.loads(json.dumps(oyarsa.DEFAULT_CONFIG))
    cfg.update(values)
    return cfg


# ---------------------------------------------------------------- isolation
section("isolation and version")
check("the suite writes only inside its throw-away home",
      oyarsa.CONFIG_FILE.startswith(HOME + os.sep) and oyarsa.DB_FILE.startswith(HOME + os.sep),
      (oyarsa.CONFIG_FILE, oyarsa.DB_FILE))
check("the real settings file was not opened",
      not oyarsa.CONFIG_FILE.startswith("/home/rba/Oyarsa"), oyarsa.CONFIG_FILE)
check("file dialogs use the system's native chooser",
      not (oyarsa.FILE_DIALOG_OPTIONS & QFileDialog.Option.DontUseNativeDialog)
      and oyarsa.DIRECTORY_DIALOG_OPTIONS == QFileDialog.Option.ShowDirsOnly,
      (oyarsa.FILE_DIALOG_OPTIONS, oyarsa.DIRECTORY_DIALOG_OPTIONS))
dialog_source = open(os.path.join(ROOT, "oyarsa.py"), encoding="utf-8").read()
dialog_calls = [
    node for node in ast.walk(ast.parse(dialog_source))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    and isinstance(node.func.value, ast.Name) and node.func.value.id == "QFileDialog"
    and node.func.attr.startswith("get")]
check("every file dialog call passes the native chooser options",
      len(dialog_calls) == 29 and all(
          any(keyword.arg == "options" and isinstance(keyword.value, ast.Name)
              and keyword.value.id in {"FILE_DIALOG_OPTIONS", "DIRECTORY_DIALOG_OPTIONS"}
              for keyword in call.keywords)
          for call in dialog_calls),
      [(call.func.attr, [keyword.arg for keyword in call.keywords]) for call in dialog_calls])
launcher = open(os.path.join(ROOT, "run.sh"), encoding="utf-8").read()
check("the launcher passes the desktop GTK theme to the native chooser",
      "GTK_THEME" in launcher
      and "org.gnome.desktop.interface gtk-theme" in launcher
      and "color-scheme" in launcher, launcher[:1200])
launcher_assignments = [line.strip() for line in launcher.splitlines()
                        if line.strip().startswith(("XDG_CONFIG_HOME=", "XDG_DATA_HOME="))]
check("the launcher leaves the desktop config and data homes alone",
      not launcher_assignments, launcher_assignments)
check("version is 1.36", oyarsa.VERSION == "1.36", oyarsa.VERSION)
readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("README title matches the release",
      readme.startswith("# Oyarsa Music Center 1.36"), readme[:40])
check("README has the 1.36 entry and the limits",
      "## What's new in 1.36" in readme and "## Honest limitations" in readme
      and "mtp-mount" in readme, readme[:400])
build = open(os.path.join(ROOT, "packaging", "build-deb.sh"), encoding="utf-8").read()
check("the package script builds 1.36", "\nV=1.36\n" in build, build[:200])
check("the package carries the new name",
      "PKG=oyarsa-music-center\n" in build, build[:200])

# ------------------------------------------------------- the move from 1.35
section("the 1.35 folders move to the new name")
legacy = tempfile.mkdtemp(dir=HOME, prefix="legacy-")
old_root = os.path.join(legacy, "Ariance")
os.makedirs(os.path.join(old_root, "settings"))
with open(os.path.join(old_root, "settings", "config.json"), "w", encoding="utf-8") as fh:
    fh.write("{}")
new_root = os.path.join(legacy, "Oyarsa")
check("the old library is moved, not copied",
      oyarsa.migrate_legacy_root("OYARSA_TEST_ROOT", new_root, old_root) == new_root
      and os.path.isfile(os.path.join(new_root, "settings", "config.json"))
      and not os.path.exists(old_root),
      os.listdir(legacy))
os.makedirs(old_root)
open(os.path.join(old_root, "stale.txt"), "w", encoding="utf-8").close()
check("a folder already at the new name wins",
      oyarsa.migrate_legacy_root("OYARSA_TEST_ROOT", new_root, old_root) == new_root
      and os.path.isdir(old_root), os.listdir(legacy))
blocked = os.path.join(legacy, "blocked")
open(blocked, "w", encoding="utf-8").close()      # a file where the parent must be
old_root2 = os.path.join(legacy, "Ariance2")
os.makedirs(old_root2)
check("a failed move keeps using the old folder",
      oyarsa.migrate_legacy_root("OYARSA_TEST_ROOT",
                                  os.path.join(blocked, "Oyarsa"), old_root2) == old_root2,
      oyarsa.migrate_legacy_root("OYARSA_TEST_ROOT",
                                  os.path.join(blocked, "Oyarsa"), old_root2))
os.environ["OYARSA_TEST_ROOT"] = new_root
check("an explicit OYARSA_DATA-style root is used as given",
      oyarsa.migrate_legacy_root("OYARSA_TEST_ROOT",
                                  os.path.join(legacy, "other"), old_root2) == new_root)
del os.environ["OYARSA_TEST_ROOT"]
launcher_text = open(os.path.join(ROOT, "run.sh"), encoding="utf-8").read()
check("the launcher has the new data and cache roots",
      "OYARSA_DATA:-$HOME/Oyarsa" in launcher_text
      and "OYARSA_CACHE:-$HOME/.cache/Oyarsa" in launcher_text,
      launcher_text[:600])
check("the launcher moves the old library only when the new one is absent",
      '[ ! -e "$HOME/Oyarsa" ] && [ -d "$HOME/Ariance" ]' in launcher_text
      and '[ ! -e "$HOME/.cache/Oyarsa" ]' in launcher_text,
      launcher_text[:900])
launch_env = {k: v for k, v in os.environ.items()
              if k not in ("OYARSA_DATA", "OYARSA_CACHE")}
launch = subprocess.run(["sh", os.path.join(ROOT, "run.sh"), "--check"], cwd=ROOT,
                        env=launch_env, capture_output=True, text=True, timeout=120)
data_root = os.path.join(HOME, "Oyarsa")
cache_root = os.path.join(HOME, ".cache", "Oyarsa")
check("the launcher gives the app its data and cache roots",
      launch.returncode == 0
      and f"data    : {data_root}" in launch.stdout
      and f"cache   : {cache_root}" in launch.stdout,
      (launch.stdout[-400:], launch.stderr[-300:]))
legacy_home = tempfile.mkdtemp(dir=HOME, prefix="legacy-home-")
os.makedirs(os.path.join(legacy_home, "Ariance", "settings"))
with open(os.path.join(legacy_home, "Ariance", "settings", "config.json"),
          "w", encoding="utf-8") as fh:
    fh.write("{}")
os.makedirs(os.path.join(legacy_home, ".cache", "Ariance", "covers"))
legacy_env = dict(launch_env)
legacy_env["HOME"] = legacy_home
legacy_launch = subprocess.run(["sh", os.path.join(ROOT, "run.sh"), "--check"], cwd=ROOT,
                               env=legacy_env, capture_output=True, text=True, timeout=120)
check("the launcher moves a 1.35 library and cache to the new names",
      legacy_launch.returncode == 0
      and os.path.isfile(os.path.join(legacy_home, "Oyarsa", "settings", "config.json"))
      and not os.path.exists(os.path.join(legacy_home, "Ariance"))
      and os.path.isdir(os.path.join(legacy_home, ".cache", "Oyarsa", "covers"))
      and not os.path.exists(os.path.join(legacy_home, ".cache", "Ariance"))
      and f"data    : {legacy_home}/Oyarsa" in legacy_launch.stdout,
      (legacy_launch.stdout[-300:], legacy_launch.stderr[-300:],
       sorted(os.listdir(legacy_home))))

# ---------------------------------------------------------------- config
section("config: defaults, types, backup and recovery")
cfg = oyarsa.load_config()
check("every default key is present",
      all(k in cfg for k in oyarsa.DEFAULT_CONFIG), sorted(set(oyarsa.DEFAULT_CONFIG) - set(cfg)))
check("defaults keep the current UI revision", cfg["ui_revision"] == 46, cfg["ui_revision"])

cfg["library_folders"] = [MUSIC]
cfg["audiobook_folders"] = [AB]
cfg["volume"] = 11
cfg["tab"] = 2
cfg["window"] = [1111, 777]
cfg["device_registry"] = [{"id": "mass:/stick", "name": "Stick", "kind": "mass",
                           "root": "/stick", "uri": ""}]
cfg["device_names"] = {"mass:/stick": "My Stick"}
cfg["collections"] = [{"name": "Music", "folders": [MUSIC], "db": oyarsa.DB_FILE}]
cfg["active_collection"] = 0
oyarsa.save_config(cfg)
loaded = oyarsa.load_config()
check("library folders survive a save and load", loaded["library_folders"] == [MUSIC],
      loaded["library_folders"])
check("collections keep their folder list",
      loaded["collections"][0]["folders"] == [MUSIC], loaded["collections"])
check("remembered devices survive a save and load",
      loaded["device_registry"][0]["id"] == "mass:/stick", loaded["device_registry"])
check("device nicknames survive", loaded["device_names"] == {"mass:/stick": "My Stick"})
check("the audiobook folder list survives", loaded["audiobook_folders"] == [AB])
check("window, tab and volume survive",
      (loaded["window"], loaded["tab"], loaded["volume"]) == ([1111, 777], 2, 11),
      (loaded["window"], loaded["tab"], loaded["volume"]))

# a second save keeps the file it replaced
loaded["volume"] = 22
oyarsa.save_config(loaded)
backup = json.load(open(oyarsa.CONFIG_FILE + ".bak", encoding="utf-8"))
check("a save keeps the previous config as config.json.bak", backup["volume"] == 11,
      backup.get("volume"))
check("the backup holds the folders too", backup["library_folders"] == [MUSIC],
      backup.get("library_folders"))

# a truncated write is recovered from the backup instead of starting over
with open(oyarsa.CONFIG_FILE, "w", encoding="utf-8") as f:
    f.write('{"library_folders": [')
recovered = oyarsa.load_config()
check("a truncated config is read from the backup",
      recovered["library_folders"] == [MUSIC] and recovered["volume"] == 11,
      (recovered.get("library_folders"), recovered.get("volume")))
check("the recovery brings the devices back too",
      recovered["device_registry"][0]["id"] == "mass:/stick", recovered.get("device_registry"))

# an unreadable config with no backup keeps working with defaults
os.remove(oyarsa.CONFIG_FILE)
os.remove(oyarsa.CONFIG_FILE + ".bak")
check("no config at all still starts with defaults",
      oyarsa.load_config()["library_folders"] == [])
check("saving with no previous file does not fail",
      (oyarsa.save_config(fresh_config()), os.path.exists(oyarsa.CONFIG_FILE))[1])

# wrong types are repaired rather than crashing a tab
with open(oyarsa.CONFIG_FILE, "w", encoding="utf-8") as f:
    json.dump({"library_folders": "Music", "volume": "loud", "window": 12,
               "collections": "nope", "custom_key": {"kept": True}}, f)
repaired = oyarsa.load_config()
check("a string in place of the folder list is repaired",
      repaired["library_folders"] == [], repaired["library_folders"])
check("a bad number becomes the default", repaired["volume"] == 70, repaired["volume"])
check("an unknown key is left alone", repaired["custom_key"] == {"kept": True})
check("the repaired config has a usable collection",
      repaired["collections"][0]["name"] == "Music", repaired["collections"])

# the 1.07 tab-index migration must not run again, but must still work on old configs
with open(oyarsa.CONFIG_FILE, "w", encoding="utf-8") as f:
    json.dump({"ui_revision": 0, "tab": 2}, f)
migrated = oyarsa.load_config()
check("a pre-1.07 tab index moves past the Audiobooks and Podcasts tabs",
      migrated["tab"] == 4 and migrated["ui_revision"] == 46,
      (migrated["tab"], migrated["ui_revision"]))

# 1.31: the 1.30 move left ~/Ariance in the config's absolute paths (the
# collection database), so the app died at startup with "unable to open database
# file". 1.36 moves ~/Ariance to ~/Oyarsa, so they have to follow that move.
stale_db = os.path.join(oyarsa.LEGACY_DATA_ROOT, "library", "library.db")
with open(oyarsa.CONFIG_FILE, "w", encoding="utf-8") as f:
    json.dump({"ui_revision": 43, "library_folders": [MUSIC],
               "collections": [{"name": "Music", "folders": [MUSIC], "db": stale_db}]}, f)
followed = oyarsa.load_config()
check("a collection database that moved with the app is repointed",
      followed["collections"][0]["db"] == oyarsa.DB_FILE,
      followed["collections"][0]["db"])
check("the path migration is recorded so it runs once", followed["ui_revision"] == 46,
      followed["ui_revision"])
# 1.32: a config that saved revision 44 while still naming ~/Ariance must be repaired
# on the next load; 1.31 bumped the revision even when it could not follow the move.
with open(oyarsa.CONFIG_FILE, "w", encoding="utf-8") as f:
    json.dump({"ui_revision": 44, "library_folders": [MUSIC],
               "collections": [{"name": "Music", "folders": [MUSIC],
                                "db": os.path.join(oyarsa.LEGACY_DATA_ROOT,
                                                   "library", "library.db")}],
               "active_collection": 0}, f)
repaired = oyarsa.load_config()
check("a 1.31 config still naming the old database is repaired on load",
      repaired["collections"][0]["db"] ==
      os.path.join(oyarsa.DATA_ROOT, "library", "library.db"),
      repaired["collections"][0]["db"])
# 1.33: a 1.32 config has Tags at index 2, which moves past the new Podcasts tab,
# and its podcast downloads move from Music/Podcasts to their own Podcasts folder.
with open(oyarsa.CONFIG_FILE, "w", encoding="utf-8") as f:
    json.dump({"ui_revision": 44, "tab": 2, "library_folders": [MUSIC],
               "device_podcast_folder": "Music/Podcasts"}, f)
pod_migrated = oyarsa.load_config()
check("a 1.32 config moves past the Podcasts tab and adopts /Podcasts",
      pod_migrated["tab"] == 3
      and pod_migrated["device_podcast_folder"] == "Podcasts"
      and pod_migrated["ui_revision"] == 46,
      (pod_migrated["tab"], pod_migrated["device_podcast_folder"],
       pod_migrated["ui_revision"]))
check("a music folder that merely shares the old name is left alone",
      oyarsa.follow_moved_root(AB, oyarsa.LEGACY_DATA_ROOT,
                                oyarsa.DATA_ROOT) == AB, AB)
check("a path outside a real move is left alone",
      oyarsa.follow_moved_root(os.path.join(oyarsa.LEGACY_DATA_ROOT, "nope.db"),
                                oyarsa.LEGACY_DATA_ROOT, oyarsa.LEGACY_DATA_ROOT)
      == os.path.join(oyarsa.LEGACY_DATA_ROOT, "nope.db"))

# defaults filled into an old config must be copies, not shared module state
with open(oyarsa.CONFIG_FILE, "w", encoding="utf-8") as f:
    json.dump({"library_folders": [MUSIC]}, f)
missing_defaults = oyarsa.load_config()
missing_defaults["grid_layouts"]["leak"] = {"order": [0, 1], "widths": [10, 20]}
check("a default added to an old config is a private copy",
      "leak" not in oyarsa.DEFAULT_CONFIG["grid_layouts"],
      oyarsa.DEFAULT_CONFIG["grid_layouts"])

section("collections")
cols = oyarsa.migrate_collections(fresh_config())
check("one default collection is created", len(cols) == 1 and cols[0]["name"] == "Music", cols)
cfg = fresh_config()
cfg["collections"] = [{"name": "Music", "folders": [], "db": "a.db"},
                      {"name": "Music", "folders": [], "db": "b.db"},
                      {"name": "", "folders": [], "db": "c.db"},
                      "junk"]
cols = oyarsa.migrate_collections(cfg)
check("duplicate collection names are made unique",
      [c["name"] for c in cols] == ["Music", "Music 2"], [c["name"] for c in cols])
check("a nameless collection is dropped", len(cols) == 2, cols)
cfg["active_collection"] = 99
check("an out-of-range collection index is clamped",
      oyarsa.migrate_collections(cfg) and cfg["active_collection"] == 1,
      cfg["active_collection"])
cfg["library_folders"] = [MUSIC]
oyarsa.store_active_collection(cfg)
check("the active collection's folder list follows the live one",
      cfg["collections"][1]["folders"] == [MUSIC], cfg["collections"])
check("a new collection database lives under library/collections",
      oyarsa.new_collection_db("Deep Test").startswith(
          os.path.join(oyarsa.LIBRARY_DIR, "collections") + os.sep))

# ---------------------------------------------------------------- library
section("tags, scanning and the library database")
tags = oyarsa.read_tags(WAV1)
check("WAV tags are read", tags["title"] == "Alpha" and tags["artist"] == "Aphex Twin",
      tags)
specs = oyarsa.read_specs(WAV1)
check("WAV specs are read",
      (specs["bits_per_sample"], specs["sample_rate"], specs["channels"]) == (16, 44100, 2),
      specs)
check("FLAC tags are read", oyarsa.read_tags(FLAC1)["artist"] == "Boards of Canada",
      oyarsa.read_tags(FLAC1))
check("MP3 tags are read", oyarsa.read_tags(MP3A)["title"] == "Delta")

section("lyrics: sidecars, embedded tags and source order")
parsed = oyarsa.parse_lyrics("[ar:Test]\n[offset:100]\n"
                             "[00:01.50][00:03.00]Hello\n[00:02.00]World\n")
check("LRC timestamps, repeats and the offset tag parse",
      parsed["synced"] and parsed["lines"] == [(1600, "Hello"), (2100, "World"),
                                                (3100, "Hello")], parsed)
plain = oyarsa.parse_lyrics("Plain one\n\nPlain two")
check("plain lyrics keep their paragraphs",
      not plain["synced"] and plain["text"] == "Plain one\n\nPlain two", plain)
sidecar_audio = os.path.join(HOME, "lyrics-sidecar.mp3")
with open(os.path.join(HOME, "lyrics-sidecar.lrc"), "w", encoding="utf-8") as handle:
    handle.write("[00:00.00]Sidecar line one\n[00:02.00]Sidecar line two\n")
check("a case-insensitive LRC sidecar is found",
      oyarsa.parse_lyrics(oyarsa.read_lrc_lyrics(sidecar_audio))["text"]
      == "Sidecar line one\nSidecar line two", oyarsa.read_lrc_lyrics(sidecar_audio))
lyrics_mp3 = os.path.join(HOME, "lyrics-tag.mp3")
shutil.copyfile(MP3A, lyrics_mp3)
audio = mutagen.File(lyrics_mp3)
audio.tags.add(USLT(encoding=3, lang="eng", desc="",
                    text="Embedded line one\nEmbedded line two"))
audio.save()
check("USLT lyrics are read from an MP3",
      oyarsa.read_embedded_lyrics(lyrics_mp3) == "Embedded line one\nEmbedded line two",
      oyarsa.read_embedded_lyrics(lyrics_mp3))
lyrics_wav = os.path.join(HOME, "lyrics-tag.wav")
shutil.copyfile(WAV1, lyrics_wav)
audio = mutagen.File(lyrics_wav)
if audio.tags is None:
    audio.add_tags()
audio.tags.add(USLT(encoding=3, lang="eng", desc="", text="WAV line"))
audio.save()
check("USLT lyrics are read from a WAV",
      oyarsa.read_embedded_lyrics(lyrics_wav) == "WAV line",
      oyarsa.read_embedded_lyrics(lyrics_wav))
blank_lyrics_audio = os.path.join(HOME, "lyrics-blank.mp3")
shutil.copyfile(MP3A, blank_lyrics_audio)
blank_sidecar = oyarsa.write_lrc_lyrics(
    blank_lyrics_audio, lines=[(1000, ""), (2000, "Line")])
blank_saved = oyarsa.read_lrc_lyrics(blank_sidecar)
check("timed empty lines save as clear cues without the editor label",
      blank_saved == "[00:01.00]\n[00:02.00]Line",
      blank_saved)
blank_result = oyarsa._lyrics_result(blank_saved, "lrc")
check("timed empty lines survive loading a sidecar",
      blank_result is not None
      and blank_result["lines"] == [(1000, ""), (2000, "Line")],
      blank_result)
lyrics_flac = os.path.join(HOME, "lyrics-tag.flac")
shutil.copyfile(FLAC1, lyrics_flac)
audio = mutagen.File(lyrics_flac)
audio["LYRICS"] = "Vorbis line one\nVorbis line two"
audio.save()
check("LYRICS is read from a Vorbis comment",
      oyarsa.read_embedded_lyrics(lyrics_flac) == "Vorbis line one\nVorbis line two",
      oyarsa.read_embedded_lyrics(lyrics_flac))
lyrics_m4a = os.path.join(HOME, "lyrics-tag.m4a")
shutil.copyfile(AB_CH1, lyrics_m4a)
audio = mutagen.File(lyrics_m4a)
audio["\xa9lyr"] = "M4A line"
audio.save()
check("©lyr lyrics are read from an M4A",
      oyarsa.read_embedded_lyrics(lyrics_m4a) == "M4A line",
      oyarsa.read_embedded_lyrics(lyrics_m4a))
check("the default lyric order puts local sources first",
      oyarsa.lyric_order(fresh_config()) == ["lrc", "tags", "lrclib", "lyrics_ovh"],
      oyarsa.lyric_order(fresh_config()))
local_only = fresh_config(lyric_order=[["lrc", True], ["tags", True],
                                       ["lrclib", False], ["lyrics_ovh", False]])
check("lyrics resolve from a sidecar first",
      oyarsa.resolve_lyrics(sidecar_audio, local_only)["source"] == "lrc",
      oyarsa.resolve_lyrics(sidecar_audio, local_only))
check("lyrics fall through to the embedded tag",
      oyarsa.resolve_lyrics(lyrics_mp3, local_only)["source"] == "tags",
      oyarsa.resolve_lyrics(lyrics_mp3, local_only))
calls = []
def fake_lyrics_get(url, timeout=8):
    calls.append(url)
    return json.dumps({"instrumental": False,
                       "syncedLyrics": "[00:01.00]Online line\n[00:03.00]Online two",
                       "plainLyrics": "Online line\nOnline two"}).encode("utf-8")
real_lyrics_get = oyarsa._lyrics_http_get
oyarsa._lyrics_http_get = fake_lyrics_get
try:
    remote = oyarsa.lookup_lrclib(lyrics_mp3)
finally:
    oyarsa._lyrics_http_get = real_lyrics_get
check("LRCLIB exact lookup returns synchronized lyrics",
      remote and remote["source"] == "lrclib"
      and remote["lines"] == [(1000, "Online line"), (3000, "Online two")]
      and "/api/get?" in calls[0] and "duration=1" in calls[0],
      (remote, calls))


def fake_search_lyrics_get(url, timeout=8):
    if "/api/get?" in url:
        raise oyarsa.urllib.error.HTTPError(url, 404, "Not Found", {}, None)
    return json.dumps([
        {"id": 1, "trackName": "Delta", "artistName": "MP3 Artist",
         "albumName": "First", "duration": 1, "instrumental": False,
         "syncedLyrics": "[00:01.00]First version", "plainLyrics": "First version"},
        {"id": 2, "trackName": "Delta", "artistName": "MP3 Artist",
         "albumName": "Second", "duration": 2, "instrumental": False,
         "syncedLyrics": "[00:02.00]Second version", "plainLyrics": "Second version"},
        {"id": 3, "trackName": "Delta", "artistName": "MP3 Artist",
         "albumName": "Third", "duration": 10, "instrumental": False,
         "syncedLyrics": "[00:01.00]Long version", "plainLyrics": "Plain long version"},
    ]).encode("utf-8")
remote_only = fresh_config(lyric_order=[["lrc", False], ["tags", False],
                                        ["lrclib", True], ["lyrics_ovh", False]])
oyarsa._lyrics_http_get = fake_search_lyrics_get
try:
    match_result = oyarsa.resolve_lyrics(lyrics_mp3, remote_only)
finally:
    oyarsa._lyrics_http_get = real_lyrics_get
check("multiple LRCLIB matches are offered as choices",
      match_result and len(match_result.get("choices") or []) == 3
      and [choice["label"] for choice in match_result["choices"]]
      == ["Delta - MP3 Artist · First (0:01)", "Delta - MP3 Artist · Second (0:02)",
          "Delta - MP3 Artist · Third (0:10) · unsynced (length differs)"],
      match_result)
check("a length-mismatched match uses its plain lyrics",
      match_result["choices"][2]["result"].get("duration_mismatch")
      and match_result["choices"][2]["result"]["text"] == "Plain long version"
      and not match_result["choices"][2]["result"]["lines"],
      match_result["choices"][2]["result"])
oyarsa.forget_lyrics_match(lyrics_mp3)
check("lyric shifts default to zero and save per track",
      oyarsa.get_lyrics_offset(lyrics_mp3) == 0.0
      and oyarsa.save_lyrics_offset(lyrics_mp3, 1.25)
      and abs(oyarsa.get_lyrics_offset(lyrics_mp3) - 1.25) < 1e-9,
      oyarsa.get_lyrics_offset(lyrics_mp3))
oyarsa._LYRICS_MATCH_CACHE = None
check("a lyric shift reloads from disk",
      abs(oyarsa.get_lyrics_offset(lyrics_mp3) - 1.25) < 1e-9,
      oyarsa.get_lyrics_offset(lyrics_mp3))
check("saving a match keeps the track's lyric shift",
      oyarsa.save_lyrics_match(lyrics_mp3, 8, "Shifted match")
      and abs(oyarsa.get_lyrics_offset(lyrics_mp3) - 1.25) < 1e-9,
      oyarsa.get_lyrics_match(lyrics_mp3))
check("a zero shift removes only the shift",
      oyarsa.save_lyrics_offset(lyrics_mp3, 0)
      and oyarsa.get_lyrics_offset(lyrics_mp3) == 0.0
      and (oyarsa.get_lyrics_match(lyrics_mp3) or {}).get("id") == 8,
      oyarsa.get_lyrics_match(lyrics_mp3))
oyarsa.forget_lyrics_match(lyrics_mp3)
check("a chosen LRCLIB match is saved for its track",
      oyarsa.save_lyrics_match(lyrics_mp3, 2, "Second")
      and (oyarsa.get_lyrics_match(lyrics_mp3) or {}).get("id") == 2,
      oyarsa.get_lyrics_match(lyrics_mp3))
oyarsa._LYRICS_MATCH_CACHE = None
check("a saved match reloads from disk",
      (oyarsa.get_lyrics_match(lyrics_mp3) or {}).get("id") == 2,
      oyarsa.get_lyrics_match(lyrics_mp3))
saved_calls = []
def fake_saved_lyrics_get(url, timeout=8):
    saved_calls.append(url)
    return json.dumps({"id": 2, "trackName": "Delta", "artistName": "MP3 Artist",
                       "albumName": "Second", "duration": 2, "instrumental": False,
                       "syncedLyrics": "[00:02.00]Saved version",
                       "plainLyrics": "Saved version"}).encode("utf-8")
oyarsa._lyrics_http_get = fake_saved_lyrics_get
try:
    saved_result = oyarsa.lookup_lrclib(lyrics_mp3)
finally:
    oyarsa._lyrics_http_get = real_lyrics_get
check("a saved match is fetched by its LRCLIB id",
      saved_result and saved_result.get("saved_match")
      and saved_result.get("lrclib_id") == 2
      and saved_result.get("lines") == [(2000, "Saved version")]
      and saved_calls == ["https://lrclib.net/api/get/2"],
      (saved_result, saved_calls))
oyarsa.forget_lyrics_match(lyrics_mp3)

section("tag writes: every field and format")
tag_values = {
    "title": "Matrix Title", "artist": "Matrix Artist", "album": "Matrix Album",
    "albumartist": "Matrix Album Artist", "tracknumber": "3/12",
    "discnumber": "1/2", "date": "2024", "genre": "Rock",
    "composer": "Matrix Composer", "comment": "Matrix Comment",
}
tag_sources = {
    "FLAC": (FLAC1, ".flac"),
    "M4A": (AB_CH1, ".m4a"),
    "MP3": (MP3A, ".mp3"),
    "WAV": (WAV1, ".wav"),
}
for label, (source, ext) in tag_sources.items():
    target = os.path.join(HOME, "matrix-" + label.lower() + ext)
    shutil.copyfile(source, target)
    skipped = oyarsa.write_tags(target, dict(tag_values))
    core = oyarsa.read_tags(target)
    extra = oyarsa.read_extra_tags(target)
    missing = [key for key, value in tag_values.items()
               if (extra.get(key, "") if key == "comment" else core.get(key, "")) != value]
    check(f"{label}: every tag writes and reads back", not skipped and not missing,
          (skipped, missing, core, extra))
    skipped = oyarsa.write_tags(target, {key: "" for key in tag_values})
    core = oyarsa.read_tags(target)
    extra = oyarsa.read_extra_tags(target)
    still = [key for key in tag_values
             if (extra.get(key, "") if key == "comment" else core.get(key, ""))]
    check(f"{label}: every tag clears again", not skipped and not still,
          (skipped, still, core, extra))

db_file = os.path.join(HOME, "library.db")
library = oyarsa.Library(db_file)

# A catalogue path that cannot be opened (the folder moved away, a drive is not
# mounted) must not stop the app from starting: it falls back and still works.
broken = oyarsa.Library(os.path.join(HOME, "no-such-folder", "library.db"))
check("an unopenable catalogue path falls back to the default catalogue",
      os.path.abspath(broken.db_file) == os.path.abspath(oyarsa.DB_FILE), broken.db_file)
check("the fallback catalogue answers queries", broken.count() == 0, broken.count())
library.scan([MUSIC])
check("the scan indexes every track", library.count() == 4, library.count())
rows = library.tracks(order_by="title")
check("tracks come back ordered", [r["title"] for r in rows][:2] == ["Alpha", "Beta"],
      [r["title"] for r in rows])
check("the library knows a path", FLAC1 in library.by_path())
library.scan([MUSIC])
check("a rescan keeps the same track count", library.count() == 4, library.count())
oyarsa.save_lyrics_match(WAV1, 7, "Alpha match")
oyarsa.save_lyrics_offset(WAV1, 1.5)
gone = library.forget_prefix(ALBUM_A)
library.rescan = None
check("forgetting a folder drops only its tracks and its saved lyrics state",
      gone == 2 and library.count() == 2 and oyarsa.get_lyrics_match(WAV1) is None
      and oyarsa.get_lyrics_offset(WAV1) == 0.0,
      (gone, library.count(), oyarsa.get_lyrics_match(WAV1),
       oyarsa.get_lyrics_offset(WAV1)))
oyarsa.save_lyrics_match(lyrics_mp3, 9, "Removed match")
oyarsa.save_lyrics_offset(lyrics_mp3, 2.0)
library.remove_paths([lyrics_mp3])
check("removing a track from the library forgets its saved lyrics state",
      oyarsa.get_lyrics_match(lyrics_mp3) is None
      and oyarsa.get_lyrics_offset(lyrics_mp3) == 0.0,
      (oyarsa.get_lyrics_match(lyrics_mp3), oyarsa.get_lyrics_offset(lyrics_mp3)))
library.scan([MUSIC])
check("a rescan brings a forgotten folder back", library.count() == 4, library.count())

section("playlists and smart playlists")
playlists = oyarsa.PlaylistStore(lambda: [MUSIC])
playlists.write("Mix", [WAV1, FLAC1])
raw = open(playlists.path("Mix"), encoding="utf-8").read().splitlines()
check("a playlist starts with #EXTM3U", raw[0] == "#EXTM3U", raw[:2])
check("a playlist stores portable paths",
      raw[1] == os.path.join("Aphex Twin", "Selected Ambient Works", "01 - Alpha.wav"),
      raw[1:])
check("a playlist reads back to absolute paths", playlists.read("Mix") == [WAV1, FLAC1],
      playlists.read("Mix"))
external = os.path.join(HOME, "external.m3u8")
with open(external, "w", encoding="utf-8") as f:
    f.write("#EXTM3U\n" + MP3A + "\n")
imported = playlists.import_file(external)
check("an external .m3u8 is imported", imported and playlists.read(imported) == [MP3A],
      imported)
check("a playlist can be renamed", playlists.rename(imported, "Imported")
      and playlists.read("Imported") == [MP3A])
playlists.remove("Imported")
check("a playlist can be deleted", "Imported" not in playlists.names())

store = oyarsa.SmartStore(library)
never = next(p for p in oyarsa.SMART_PRESETS if p["name"] == "Never Played")
check("a smart playlist runs against the real library",
      len(store.preset_tracks(library, never)) == 4,
      len(store.preset_tracks(library, never)))
where, params = oyarsa.build_smart_where(
    [{"field": "artist", "op": "contains", "value": "Aphex"}])
check("the rule builder returns parameterised SQL", "?" in where and params == ["%Aphex%"],
      (where, params))
check("the rule builder query runs",
      [r["title"] for r in library.tracks(where=where, args=params)] == ["Alpha", "Beta"],
      library.tracks(where=where, args=params))
where, params = oyarsa.parse_filter("artist:Aphex")
check("the filter language parses a field",
      where and [r["title"] for r in library.tracks(where=where, args=params)][:2]
      == ["Alpha", "Beta"], (where, params))

# ---------------------------------------------------------------- main window
section("main window, menus and the two regressions")
boot = fresh_config()
boot["library_folders"] = [MUSIC]
boot["audiobook_folders"] = [AB]
boot["collections"] = [{"name": "Music", "folders": [MUSIC], "db": oyarsa.DB_FILE}]
boot["device_registry"] = [{"id": "mass:/stick", "name": "Stick", "kind": "mass",
                            "root": "/stick", "uri": ""}]
boot["device_names"] = {"mass:/stick": "My Stick"}
oyarsa.save_config(boot)

w = oyarsa.MainWindow()
w.show()
app.processEvents()
check("the main window is titled Oyarsa Music Center",
      w.windowTitle() == oyarsa.APP_NAME == "Oyarsa Music Center",
      (w.windowTitle(), oyarsa.APP_NAME))
titles = [w.tabs.tabText(i) for i in range(w.tabs.count())]
check("the tabs are Music, Audiobooks, Podcasts, Tags, Devices, Syncing",
      titles == ["Music", "Audiobooks", "Podcasts", "Tags", "Devices", "Syncing"],
      titles)
check("Podcasts sits right after Audiobooks",
      titles.index("Podcasts") == titles.index("Audiobooks") + 1, titles)
# A window that insists on being taller than the display gets its bottom cut off:
# the Syncing form alone used to force 1017 px, more than a 1000 px screen.
check("the window's minimum fits a 1366x768 laptop",
      w.minimumSizeHint().height() <= 700, w.minimumSizeHint().height())
check("the Syncing page scrolls instead of forcing the window taller",
      w.tabs.widget(5).minimumSizeHint().height() < 200,
      w.tabs.widget(5).minimumSizeHint().height())
_screen = oyarsa.QApplication.primaryScreen().availableGeometry()
w.config["window"] = [9999, 9999]
w._restore_window_size()
check("a saved window larger than the screen is clamped to it",
      w.width() <= _screen.width() and w.height() <= _screen.height(),
      (w.width(), w.height(), _screen.width(), _screen.height()))
w.config["window"] = [1360, 860]
w._restore_window_size()
check("the minimum height still fits a 1366x768 screen", w.minimumHeight() <= 768,
      w.minimumHeight())
# 1.29/1.30 stored the size a maximized window reported as its normal size. Restored
# as a normal window, the title bar pushed its bottom behind the taskbar.
w.config["window"] = [_screen.width(), _screen.height() - 60]
w.config.pop("window_maximized", None)
w._restore_window_size()
check("a size saved while maximized comes back maximized instead of oversized",
      getattr(w, "_start_maximized", False) is True
      and (w.width(), w.height()) == (min(1360, _screen.width()),
                                      min(860, _screen.height())),
      (getattr(w, "_start_maximized", None), w.width(), w.height()))
w.config["window"] = [600, 500]
w.config.pop("window_maximized", None)
w._restore_window_size()
check("an ordinary saved size opens as a normal window",
      getattr(w, "_start_maximized", None) is False,
      getattr(w, "_start_maximized", None))
# Sizes are logical pixels, so the same rules must hold on 1080p, 1440p and 4K.
check("a maximized window saved on 1440p is recognised on 1080p",
      oyarsa.saved_size_fills_screen(2560, 1400, QRect(0, 0, 1920, 1040)))
check("a maximized window saved on 4K is recognised on 1080p",
      oyarsa.saved_size_fills_screen(3840, 2080, QRect(0, 0, 1920, 1040)))
check("a maximized window saved on 4K is recognised on 1440p",
      oyarsa.saved_size_fills_screen(3840, 2080, QRect(0, 0, 2560, 1400)))
check("a maximized window is recognised at 100% and 200% scaling alike",
      oyarsa.saved_size_fills_screen(3840, 2120, QRect(0, 0, 3840, 2120))
      and oyarsa.saved_size_fills_screen(1920, 1060, QRect(0, 0, 1920, 1060)))
check("an ordinary 1600x900 window is not mistaken for maximized on 4K",
      not oyarsa.saved_size_fills_screen(1600, 900, QRect(0, 0, 3840, 2120)))
check("an ordinary 1360x860 window is not mistaken for maximized on 1440p",
      not oyarsa.saved_size_fills_screen(1360, 860, QRect(0, 0, 2560, 1400)))
check("an ordinary window saved on a big screen stays normal on a small one",
      oyarsa.saved_size_fills_screen(1600, 900, QRect(0, 0, 1920, 1040)) is False)
w.config["window"] = [1360, 860]
w._restore_window_size()
w.resize(1200, w.minimumHeight())
check("the window can be made as short as its minimum",
      w.height() == w.minimumHeight(), (w.height(), w.minimumHeight()))
_min_screen = oyarsa.QApplication.primaryScreen().availableGeometry()
_want_min = (min(1080, max(320, _min_screen.width())),
             min(720, max(240, _min_screen.height())))
check("the smallest window is 1080x720 on a screen that fits it",
      (w.minimumWidth(), w.minimumHeight()) == _want_min,
      (w.minimumWidth(), w.minimumHeight(), _want_min))
check("the minimum never exceeds the screen",
      w.minimumWidth() <= _min_screen.width() and w.minimumHeight() <= _min_screen.height(),
      (w.minimumWidth(), w.minimumHeight(), _min_screen.width(), _min_screen.height()))
check("F11 is bound to fullscreen",
      any(s.key().toString() == "F11" for s in w.findChildren(oyarsa.QShortcut)),
      [s.key().toString() for s in w.findChildren(oyarsa.QShortcut)])
check("a fullscreen window covers the screen's own geometry",
      w.toggle_fullscreen() is None and w.isFullScreen())
w.toggle_fullscreen()
check("leaving fullscreen gives the window back", not w.isFullScreen(), w.windowState())
w.resize(1360, 860)
w.library_tab.refresh()
w.audiobooks_tab.refresh()
app.processEvents()


def menu_titles():
    return [a.text().replace("&", "") for a in w.menuBar().actions()]


check("the Music tab shows the player menus",
      menu_titles() == ["Music", "Playlist", "Tools", "Playback", "Help"], menu_titles())
w.tabs.setCurrentWidget(w.audiobooks_tab)
app.processEvents()
check("the Audiobooks tab hides the music player bar", w.player.isHidden())
check("the Audiobooks tab shows its own player bar",
      not w.audiobooks_tab.ab_player.isHidden())
w.tabs.setCurrentWidget(w.library_tab)
check("leaving Audiobooks brings the music player bar back", not w.player.isHidden())
stop_calls = []
real_stop = w.player.pause_playback
w.player.pause_playback = lambda: stop_calls.append(True)
w.tabs.setCurrentWidget(w.audiobooks_tab)
check("switching to Audiobooks pauses music", bool(stop_calls))
w.player.pause_playback = real_stop
check("the Audiobooks tab has its own menu set",
      menu_titles() == ["Audiobooks", "Playlist", "Tools", "Playback", "Help"],
      menu_titles())
playback_menu = next(a.menu() for a in w.menuBar().actions()
                     if a.text().replace("&", "") == "Playback")
playback_actions = [a.text() for a in playback_menu.actions() if a.text()]
check("Playback holds stop-after, gapless, crossfade and the sleep timer",
      playback_actions == ["Stop after this track", "Gapless playback", "Crossfade…",
                           "Sleep timer…", "Cancel sleep timer"],
      playback_actions)
check("the Tools menu no longer holds the sleep timer",
      "Sleep timer…" not in [a.text() for a in
                             next(a.menu() for a in w.menuBar().actions()
                                  if a.text().replace("&", "") == "Tools").actions()],
      [a.text() for a in next(a.menu() for a in w.menuBar().actions()
                              if a.text().replace("&", "") == "Tools").actions()])
w._playback_after.setChecked(True)
w._playback_gapless.setChecked(True)
check("the Playback actions drive the player",
      w.player.stop_after and w.player.gapless,
      (w.player.stop_after, w.player.gapless))
w._playback_after.setChecked(False)
w._playback_gapless.setChecked(False)
crossfade = oyarsa.CrossfadeDialog(w.player, w)
crossfade.spin.setValue(2.5)
check("the crossfade window updates the player and config",
      abs(w.player.crossfade_seconds - 2.5) < 0.01
      and abs(w.config["crossfade_seconds"] - 2.5) < 0.01,
      (w.player.crossfade_seconds, w.config.get("crossfade_seconds")))
w._sync_playback_menu()
check("the Playback menu shows the crossfade length",
      w._playback_crossfade.text() == "Crossfade… (2.5 s)",
      w._playback_crossfade.text())
crossfade.close()
w.player.set_crossfade(0)
w.player.set_queue([sidecar_audio], start=0)
lyrics_dialog = oyarsa.LyricsDialog(w.player, fresh_config(
    lyric_order=[["lrc", True], ["tags", False], ["lrclib", False], ["lyrics_ovh", False]]), w)
lyrics_dialog.show()
for _attempt in range(50):
    app.processEvents()
    if lyrics_dialog.source_label.text() != "Looking for lyrics…":
        break
    QTest.qWait(100)

def lyric_text(index):
    item = lyrics_dialog.list.item(index)
    if item is None:
        return ""
    widget = lyrics_dialog.list.itemWidget(item)
    label = widget.findChild(QLabel, "LyricText") if widget is not None else None
    return label.text() if label is not None else item.text()

def lyric_item_for(millis):
    for index in range(lyrics_dialog.list.count()):
        item = lyrics_dialog.list.item(index)
        if item is not None and item.data(Qt.ItemDataRole.UserRole) == millis:
            return item
    return None

check("the lyrics window uses the compact wider layout",
      lyrics_dialog.windowTitle() == "Lyrics - Oyarsa Music Center"
      and lyrics_dialog.width() >= 775
      and lyrics_dialog.height() <= 460,
      (lyrics_dialog.windowTitle(), lyrics_dialog.width(), lyrics_dialog.height()))
check("the unchanged LRC has a disabled Save and Revert",
      lyrics_dialog.save_lrc_btn.text() == "Save"
      and not lyrics_dialog.save_lrc_btn.isEnabled()
      and lyrics_dialog.revert_btn.text() == "Revert"
      and not lyrics_dialog.revert_btn.isEnabled(),
      (lyrics_dialog.save_lrc_btn.text(), lyrics_dialog.save_lrc_btn.isEnabled(),
       lyrics_dialog.revert_btn.text(), lyrics_dialog.revert_btn.isEnabled()))
check("the synced view keeps the helper note out of the way",
      not lyrics_dialog.note.isVisible(), lyrics_dialog.note.isVisible())
check("the lyrics window shows a three-line synced view centered on the current line",
      lyrics_dialog.source_label.text() == "LRC file · synced"
      and lyrics_dialog.list.count() == 3
      and lyric_text(0) == ""
      and lyric_text(1) == "Sidecar line one"
      and lyric_text(2) == "Sidecar line two",
      (lyrics_dialog.source_label.text(), lyrics_dialog.list.count(),
       [lyric_text(i) for i in range(lyrics_dialog.list.count())]))
lyrics_dialog._show_result({"source": "lrc", "lines": [(0, ""), (15000, "Next line")]})
check("the lyrics window shows a blank line as a live countdown",
      lyrics_dialog.list.count() == 3
      and lyric_text(0) == ""
      and lyric_text(1) == "Next lyric in 15.0s"
      and lyric_text(2) == "Next line",
      [lyric_text(i) for i in range(lyrics_dialog.list.count())])
check("the lyrics window has a hundredth-second shift control",
      lyrics_dialog.offset_spin.minimum() == -4.0
      and lyrics_dialog.offset_spin.maximum() == 4.0
      and lyrics_dialog.offset_spin.decimals() == 2
      and abs(lyrics_dialog.offset_spin.singleStep() - 0.01) < 1e-9,
      (lyrics_dialog.offset_spin.minimum(), lyrics_dialog.offset_spin.maximum(),
       lyrics_dialog.offset_spin.decimals(), lyrics_dialog.offset_spin.singleStep()))
oyarsa.forget_lyrics_match(lyrics_mp3)
lyrics_dialog._lyrics_path = lyrics_mp3
lyrics_dialog.offset_spin.setValue(1.5)
check("the lyrics window saves a per-track shift",
      abs(oyarsa.get_lyrics_offset(lyrics_mp3) - 1.5) < 1e-9,
      oyarsa.get_lyrics_offset(lyrics_mp3))
lyrics_dialog._render(match_result or {})
shifted_item = lyric_item_for(2500)
check("a positive shift moves synced timestamps later",
      shifted_item is not None
      and "shift +1.50 s" in lyrics_dialog.source_label.text(),
      (shifted_item.data(Qt.ItemDataRole.UserRole) if shifted_item else None,
       lyrics_dialog.source_label.text()))
check("the lyrics window lists multiple LRCLIB matches",
      lyrics_dialog.match_row.isVisible()
      and lyrics_dialog.match_combo.count() == 3
      and "First version" in [lyric_text(i)
                               for i in range(lyrics_dialog.list.count())],
      (lyrics_dialog.match_combo.count(),
       [lyric_text(i) for i in range(lyrics_dialog.list.count())]))
check("the first match is saved for the track",
      (oyarsa.get_lyrics_match(lyrics_mp3) or {}).get("id") == 1,
      oyarsa.get_lyrics_match(lyrics_mp3))
lyrics_dialog.match_combo.setCurrentIndex(1)
check("choosing another match switches the lyrics",
      "Second version" in [lyric_text(i)
                            for i in range(lyrics_dialog.list.count())]
      and lyric_item_for(3500) is not None,
      ([lyric_text(i) for i in range(lyrics_dialog.list.count())],
       lyric_item_for(3500) is not None))
lyrics_dialog.match_combo.setCurrentIndex(2)
check("a length-mismatched match shows its plain lyrics",
      lyric_text(0) == "Plain long version"
      and "unsynced (length differs)" in lyrics_dialog.source_label.text()
      and "not synchronized" in lyrics_dialog.note.text(),
      (lyrics_dialog.source_label.text(), lyrics_dialog.note.text(),
       [lyric_text(i) for i in range(lyrics_dialog.list.count())]))
check("choosing a match replaces the saved one",
      (oyarsa.get_lyrics_match(lyrics_mp3) or {}).get("id") == 3,
      oyarsa.get_lyrics_match(lyrics_mp3))
lyrics_dialog.match_combo.setCurrentIndex(0)
lrc_target = os.path.splitext(lyrics_mp3)[0] + ".lrc"
check("Save as LRC is offered for a local track",
      lyrics_dialog.save_lrc_btn.text() == "Save as LRC"
      and lyrics_dialog.save_lrc_btn.isEnabled(),
      (lyrics_dialog.save_lrc_btn.text(),
       lyrics_dialog.save_lrc_btn.isEnabled(), lyrics_dialog._lyrics_path))
lyrics_dialog.save_lrc_btn.click()
with open(lrc_target, encoding="utf-8") as handle:
    saved_lrc = handle.read()
check("Save as LRC writes adjusted timestamps beside the audio",
      saved_lrc.startswith("[00:02.50]First version")
      and lyrics_dialog.source_label.text() == "LRC file · synced"
      and lyric_item_for(2500) is not None,
      (saved_lrc, lyrics_dialog.source_label.text(),
       lyric_item_for(2500) is not None))
check("saving as LRC clears the now-baked-in shift",
      lyrics_dialog.offset_spin.value() == 0.0
      and oyarsa.get_lyrics_offset(lyrics_mp3) == 0.0,
      (lyrics_dialog.offset_spin.value(), oyarsa.get_lyrics_offset(lyrics_mp3)))
check("matching LRC disables Save as LRC",
      lyrics_dialog.save_lrc_btn.text() == "Save"
      and not lyrics_dialog.save_lrc_btn.isEnabled()
      and not lyrics_dialog.revert_btn.isEnabled()
      and lyrics_dialog.source_label.text() == "LRC file · synced",
      (lyrics_dialog.save_lrc_btn.text(), lyrics_dialog.save_lrc_btn.isEnabled(),
       lyrics_dialog.revert_btn.isEnabled(), lyrics_dialog.source_label.text()))
with open(lrc_target, "w", encoding="utf-8") as handle:
    handle.write("[ar:Test Artist]\n[00:02.50]First version\n")
line_item = lyric_item_for(2500)
line_widget = lyrics_dialog.list.itemWidget(line_item) if line_item else None
line_buttons = line_widget.findChildren(QToolButton) if line_widget else []
line_adjustment = (line_widget.findChild(QLabel, "LyricAdjustment")
                   if line_widget else None)
check("each synchronized lyric line shows its adjustment and controls",
      len(line_buttons) == 2
      and sorted(button.text() for button in line_buttons) == ["+", "-"]
      and line_adjustment is not None
      and line_adjustment.text() == "[+0.00]",
      ([button.text() for button in line_buttons],
       line_adjustment.text() if line_adjustment is not None else None))
plus = next((button for button in line_buttons if button.text() == "+"), None)
if plus is not None:
    plus.click()
QTest.qWait(10)
line_item = lyric_item_for(2510)
line_widget = lyrics_dialog.list.itemWidget(line_item) if line_item else None
line_adjustment = (line_widget.findChild(QLabel, "LyricAdjustment")
                   if line_widget else None)
check("a line adjustment moves only that line's timestamp",
      lyric_item_for(2510) is not None
      and line_adjustment is not None
      and line_adjustment.text() == "[+0.01]"
      and lyrics_dialog.save_lrc_btn.text() == "Save"
      and lyrics_dialog.save_lrc_btn.isEnabled()
      and lyrics_dialog.revert_btn.isEnabled()
      and "line edits" in lyrics_dialog.source_label.text(),
      (lyric_item_for(2510) is not None,
       line_adjustment.text() if line_adjustment is not None else None,
       lyrics_dialog.save_lrc_btn.text(), lyrics_dialog.save_lrc_btn.isEnabled(),
       lyrics_dialog.revert_btn.isEnabled(), lyrics_dialog.source_label.text()))
lyrics_dialog.save_lrc_btn.click()
with open(lrc_target, encoding="utf-8") as handle:
    updated_lrc = handle.read()
check("saving an existing LRC updates timestamps and keeps metadata",
      updated_lrc == "[ar:Test Artist]\n[00:02.51]First version\n"
      and lyrics_dialog.save_lrc_btn.text() == "Save"
      and lyrics_dialog.source_label.text() == "LRC file · synced"
      and not lyrics_dialog.save_lrc_btn.isEnabled()
      and not lyrics_dialog.revert_btn.isEnabled(),
      (updated_lrc, lyrics_dialog.save_lrc_btn.text(),
       lyrics_dialog.source_label.text(),
       lyrics_dialog.save_lrc_btn.isEnabled(), lyrics_dialog.revert_btn.isEnabled()))
line_item = lyric_item_for(2510)
line_widget = lyrics_dialog.list.itemWidget(line_item) if line_item else None
line_buttons = line_widget.findChildren(QToolButton) if line_widget else []
plus = next((button for button in line_buttons if button.text() == "+"), None)
if plus is not None:
    plus.click()
QTest.qWait(10)
check("changes after saving offer Revert",
      lyric_item_for(2520) is not None
      and lyrics_dialog.save_lrc_btn.isEnabled()
      and lyrics_dialog.revert_btn.isEnabled(),
      (lyric_item_for(2520) is not None,
       lyrics_dialog.save_lrc_btn.isEnabled(), lyrics_dialog.revert_btn.isEnabled()))
lyrics_dialog.revert_btn.click()
QTest.qWait(10)
check("Revert restores the LRC file and disables both buttons",
      lyric_item_for(2510) is not None
      and not lyrics_dialog.save_lrc_btn.isEnabled()
      and not lyrics_dialog.revert_btn.isEnabled()
      and lyrics_dialog.save_lrc_btn.text() == "Save",
      (lyric_item_for(2510) is not None,
       lyrics_dialog.save_lrc_btn.isEnabled(), lyrics_dialog.revert_btn.isEnabled(),
       lyrics_dialog.save_lrc_btn.text()))
oyarsa.forget_lyrics_match(lyrics_mp3)
lyrics_dialog.close()
w.player.set_queue([])

section("lyrics editor")
editor = oyarsa.LyricsEditorDialog(w.library, w.config, w.player, w)
check("the lyrics editor has the reference tabs and a song chooser",
      hasattr(editor, "song_btn")
      and [editor.editor_tabs.tabText(i) for i in range(editor.editor_tabs.count())]
      == ["Lyrics", "Syncer", "Preview", "Metadata", "Save"],
      (hasattr(editor, "song_btn"),
       [editor.editor_tabs.tabText(i) for i in range(editor.editor_tabs.count())]))
chooser = oyarsa.LyricsSongChooserDialog(library, w.config, WAV1, w)
check("the song chooser has a full-width library search",
      chooser.search.placeholderText() == "Search the library"
      and chooser.search.isVisibleTo(chooser),
      (chooser.search.placeholderText(), chooser.search.isVisibleTo(chooser)))
chooser.search.setText("Gamma")
app.processEvents()
search_paths = []
stack = [chooser.tree.topLevelItem(i)
         for i in range(chooser.tree.topLevelItemCount())]
while stack:
    item = stack.pop()
    if item.data(0, oyarsa.LyricsSongChooserDialog.KIND_ROLE) == "file":
        search_paths.append(item.data(0, oyarsa.LyricsSongChooserDialog.PATH_ROLE))
    stack.extend(item.child(i) for i in range(item.childCount()))
check("searching the song chooser finds library tracks",
      FLAC1 in search_paths,
      search_paths)
chooser.search.clear()
app.processEvents()
chooser_roots = [chooser.tree.topLevelItem(i)
                 for i in range(chooser.tree.topLevelItemCount())]
music_root = next((item for item in chooser_roots
                   if item.data(0, oyarsa.LyricsSongChooserDialog.PATH_ROLE) == MUSIC), None)
check("the song chooser shows only music library folders",
      music_root is not None and chooser.selected_path() == WAV1
      and all(item.data(0, oyarsa.LyricsSongChooserDialog.PATH_ROLE) != AB
              for item in chooser_roots),
      ([(item.text(0), item.data(0, oyarsa.LyricsSongChooserDialog.PATH_ROLE))
        for item in chooser_roots], chooser.selected_path()))
if music_root is not None:
    stack = [music_root]
    while stack:
        item = stack.pop()
        if item.data(0, oyarsa.LyricsSongChooserDialog.KIND_ROLE) == "dir":
            item.setExpanded(True)
            app.processEvents()
        stack.extend(item.child(i) for i in range(item.childCount()))
chooser_paths = []
stack = [chooser.tree.topLevelItem(i) for i in range(chooser.tree.topLevelItemCount())]
while stack:
    item = stack.pop()
    if item.data(0, oyarsa.LyricsSongChooserDialog.KIND_ROLE) == "file":
        chooser_paths.append(item.data(0, oyarsa.LyricsSongChooserDialog.PATH_ROLE))
    stack.extend(item.child(i) for i in range(item.childCount()))
check("the song chooser lazy-loads tracks inside folders",
      WAV1 in chooser_paths and len(chooser_paths) >= 4,
      chooser_paths)
chooser.close()
editor._load_track(lyrics_mp3)
check("the lyrics editor opens an existing LRC",
      editor.table.rowCount() == 1
      and editor.table.item(0, 1).text() == "[00:02.51]"
      and editor.table.item(0, 2).text() == "First version",
      (editor.table.rowCount(),
       editor.table.item(0, 1).text() if editor.table.rowCount() else "",
       editor.table.item(0, 2).text() if editor.table.rowCount() else ""))
check("the lyrics editor loads LRC metadata and defaults Tool to Oyarsa Music Center",
      editor.meta_fields["ar"][0].isChecked()
      and editor.meta_fields["ar"][1].text() == "Test Artist"
      and editor.meta_fields["tool"][0].isChecked()
      and editor.meta_fields["tool"][1].text() == oyarsa.APP_NAME,
      (editor.meta_fields["ar"][0].isChecked(),
       editor.meta_fields["ar"][1].text(),
       editor.meta_fields["tool"][0].isChecked(),
       editor.meta_fields["tool"][1].text()))
editor._apply_lyrics_text("[tool:SubtitleTools.com]\n[00:01.00]Line A")
check("a pasted Tool header cannot replace Oyarsa Music Center",
      editor.meta_fields["tool"][1].text() == oyarsa.APP_NAME
      and editor.table.rowCount() == 1,
      (editor.meta_fields["tool"][1].text(), editor.table.rowCount()))
editor._apply_lyrics_text("[00:01.00]Line A\n[00:03.50]Line B")
check("pasted timestamps become the line times",
      editor.table.rowCount() == 2
      and editor.table.item(0, 1).text() == "[00:01.00]"
      and editor.table.item(1, 1).text() == "[00:03.50]"
      and editor.table.item(0, 2).text() == "Line A",
      [(editor.table.item(i, 1).text(), editor.table.item(i, 2).text())
       for i in range(editor.table.rowCount())])
check("the Lyrics tab is one plain-text document without row boxes",
      isinstance(editor.lyrics_text, oyarsa.QPlainTextEdit)
      and not editor.lyrics_text.isReadOnly()
      and editor.table.isHidden()
      and editor.lyrics_text.toPlainText() == "[00:01.00] Line A\n[00:03.50] Line B",
      (type(editor.lyrics_text).__name__, editor.lyrics_text.isReadOnly(),
       editor.table.isHidden(), editor.lyrics_text.toPlainText()))
check("Tab 1 has no separate Paste lyrics button", not hasattr(editor, "paste_btn"),
      hasattr(editor, "paste_btn"))
editor.lyrics_text.moveCursor(QTextCursor.MoveOperation.Start)
editor.lyrics_text.moveCursor(QTextCursor.MoveOperation.Down)
app.processEvents()
check("the plain-text caret selects the matching Syncer line",
      editor.table.currentRow() == 1,
      (editor.lyrics_text.textCursor().blockNumber(), editor.table.currentRow()))
editor.lyrics_text.setPlainText("[00:01.00]Line A\n[00:04.00]Typed line")
app.processEvents()
check("editing the plain text updates the timed lyric rows",
      editor.table.rowCount() == 2
      and editor.table.item(1, 1).text() == "[00:04.00]"
      and editor.table.item(1, 2).text() == "Typed line",
      [(editor.table.item(i, 1).text(), editor.table.item(i, 2).text())
       for i in range(editor.table.rowCount())])
editor._apply_lyrics_text("[00:01.00]Line A\n[00:03.50]Line B")
editor.table.setCurrentCell(0, 2)
editor._set_time_to_current()
app.processEvents()
check("R sets the current timestamp and advances to the next line",
      editor.table.currentRow() == 1 and editor.sync_list.currentRow() == 1,
      (editor.table.currentRow(), editor.sync_list.currentRow(),
       editor.table.item(0, 1).text()))
editor._apply_lyrics_text("[00:01.00]Line A\n[00:03.50]Line B")
editor.table.setCurrentCell(1, 2)
editor._insert_line()
app.processEvents()
check("T adds an untimed blank line in the gap before the current line",
      editor.table.rowCount() == 3
      and editor.table.currentRow() == 1
      and editor.table.item(1, 1).text() == ""
      and editor.table.item(1, 2).text() == ""
      and editor.sync_list.item(1).text().strip() == "--:--.--"
      and editor.lyrics_text.toPlainText()
      == "[00:01.00] Line A\n\n[00:03.50] Line B",
      ([(editor.table.item(i, 1).text(), editor.table.item(i, 2).text())
        for i in range(editor.table.rowCount())],
       editor.lyrics_text.toPlainText(), editor.sync_list.item(1).text()))
editor._apply_lyrics_text("[00:01.00]Line A\n[00:03.50]Line B")
editor.table.setCurrentCell(1, 2)
editor._insert_line(empty=True)
app.processEvents()
check("Y inserts a clear line before the current line",
      editor.table.rowCount() == 3
      and editor.table.currentRow() == 2
      and editor.table.item(1, 1).text().startswith("[")
      and editor.table.item(1, 2).text() == ""
      and editor.sync_list.count() == 3
      and "- clear previous lyric -" in editor.sync_list.item(1).text(),
      ([(editor.table.item(i, 1).text(), editor.table.item(i, 2).text())
        for i in range(editor.table.rowCount())],
       editor.sync_list.item(1).text() if editor.sync_list.count() > 1 else ""))
editor._apply_lyrics_text("[00:01.00]Line A\n[00:03.50]Line B")
check("the Syncer tab mirrors the lyric rows and follows selection",
      editor.sync_list.count() == 2
      and "00:01.00" in editor.sync_list.item(0).text()
      and "Line A" in editor.sync_list.item(0).text(),
      [editor.sync_list.item(i).text() for i in range(editor.sync_list.count())])
editor.sync_list.setCurrentRow(1)
app.processEvents()
check("selecting a Syncer row selects the matching lyric row",
      editor.table.currentRow() == 1, editor.table.currentRow())
editor._select_relative(-1)
check("Syncer keyboard selection moves to the previous line",
      editor.table.currentRow() == 0, editor.table.currentRow())
check("the Preview tab shows a three-line first-lyric countdown",
      "First lyric in 1.0s" in editor.preview_current.text()
      and editor.preview_prev.text() == ""
      and "[00:01.00] Line A" in editor.preview_next.text(),
      (editor.preview_prev.text(), editor.preview_current.text(),
       editor.preview_next.text()))
sample_lyrics = [(29860, "One more time"), (31810, ""),
                 (45420, "One more time"), (47720, "")]
sample_slots = oyarsa.lyric_display_slots(sample_lyrics, 33000)
check("a blank current lyric becomes a live countdown to the next lyric",
      oyarsa.lyric_slot_text(sample_slots[0], sample_lyrics, 33000,
                             timestamp=True) == "[00:29.86] One more time"
      and "[00:31.81] Next lyric in 12.4s"
      == oyarsa.lyric_slot_text(sample_slots[1], sample_lyrics, 33000,
                                timestamp=True)
      and oyarsa.lyric_slot_text(sample_slots[2], sample_lyrics, 33000,
                                 timestamp=True) == "[00:45.42] One more time",
      [oyarsa.lyric_slot_text(slot, sample_lyrics, 33000, timestamp=True)
       for slot in sample_slots])
editor._save_lrc()
with open(lrc_target, encoding="utf-8") as handle:
    editor_lrc = handle.read()
check("the lyrics editor saves timestamps and metadata",
      f"[tool:{oyarsa.APP_NAME}]" in editor_lrc
      and "[ar:Test Artist]" in editor_lrc
      and "[00:01.00] Line A" in editor_lrc
      and "[00:03.50] Line B" in editor_lrc,
      editor_lrc)
editor._apply_lyrics_text("[00:01.00]Line A\n[00:02.00]\n[00:03.50]Line B")
check("a timestamp with no lyric is kept as an empty timing",
      editor.table.rowCount() == 3
      and editor.table.item(1, 1).text() == "[00:02.00]"
      and editor.table.item(1, 2).text() == ""
      and "- clear previous lyric -" in editor.sync_list.item(1).text(),
      ([(editor.table.item(i, 1).text(), editor.table.item(i, 2).text())
        for i in range(editor.table.rowCount())],
       editor.sync_list.item(1).text() if editor.sync_list.count() > 1 else ""))
editor._save_lrc()
with open(lrc_target, encoding="utf-8") as handle:
    empty_timing_lrc = handle.read()
check("empty timings are saved without a trailing lyric",
      "[00:02.00]\n" in empty_timing_lrc,
      empty_timing_lrc)
check("the Syncer clear reminder is not written to the LRC",
      "clear previous lyric" not in empty_timing_lrc,
      empty_timing_lrc)
editor.table.setCurrentCell(1, 2)
QTest.keyClick(editor.sync_list, Qt.Key.Key_Backspace)
app.processEvents()
check("Backspace clears the timing but keeps the line",
      editor.table.rowCount() == 3
      and editor.table.item(1, 1).text() == ""
      and editor.table.item(1, 2).text() == ""
      and "- clear previous lyric -" not in editor.sync_list.item(1).text(),
      ([(editor.table.item(i, 1).text(), editor.table.item(i, 2).text())
        for i in range(editor.table.rowCount())],
       editor.sync_list.item(1).text()))
QTest.keyClick(editor.sync_list, Qt.Key.Key_Delete)
app.processEvents()
check("Delete removes the selected line",
      editor.table.rowCount() == 2
      and editor.sync_list.count() == 2
      and editor.table.item(0, 2).text() == "Line A"
      and editor.table.item(1, 2).text() == "Line B"
      and editor.lyrics_text.toPlainText()
      == "[00:01.00] Line A\n[00:03.50] Line B",
      ([editor.table.item(i, 2).text() for i in range(editor.table.rowCount())],
       editor.sync_list.count(), editor.lyrics_text.toPlainText()))
editor._apply_lyrics_text("[00:01.00]Line A\n[00:02.00]Line B")
editor.shift_all.setChecked(True)
editor._nudge_time(10)
check("shift all moves the timestamps together",
      editor.table.item(0, 1).text() == "[00:01.01]"
      and editor.table.item(1, 1).text() == "[00:02.01]",
      [editor.table.item(i, 1).text() for i in range(editor.table.rowCount())])
editor.shift_all.setChecked(False)
editor._apply_lyrics_text("[00:01.00]Line A\n[00:02.00]Line B")
editor.table.setCurrentCell(0, 2)
QTest.keyClick(editor.table, Qt.Key.Key_Down)
app.processEvents()
check("the Syncer keyboard shortcut moves to the next line",
      editor.table.currentRow() == 1, editor.table.currentRow())
editor._apply_lyrics_text("[00:01.00]Line A\n[00:01.20]Line B")
check("the Save tab warns about lyrics within 0.5 seconds",
      "within 0.5 seconds" in editor.download_warning.text()
      and not editor.download_warning.isHidden(),
      (editor.download_warning.text(), editor.download_warning.isHidden()))
editor._load_track(WAV1)
check("the lyrics editor starts empty when there is no LRC",
      editor.table.rowCount() == 0 and "No .lrc" in editor.status.text(),
      (editor.table.rowCount(), editor.status.text()))
editor.close()
tools_menu = next(a.menu() for a in w.menuBar().actions()
                  if a.text().replace("&", "") == "Tools")
check("Tools includes the lyrics editor",
      "Lyrics editor…" in [action.text() for action in tools_menu.actions()],
      [action.text() for action in tools_menu.actions()])
ab_menu = next(a.menu() for a in w.menuBar().actions() if a.text() == "&Audiobooks")
ab_actions = [a.text() for a in ab_menu.actions() if a.text()]
check("its menu has Select, Remove and Refresh",
      ab_actions == ["Select folder…", "Remove folder…", "Refresh"], ab_actions)
w.tabs.setCurrentWidget(w.tagger_tab)
app.processEvents()
check("the Tags tab still swaps to mp3tag's menus",
      menu_titles()[:3] == ["File", "Edit", "View"], menu_titles())
w.tabs.setCurrentWidget(w.library_tab)
app.processEvents()

check("the config still has the library folder after start-up",
      w.config["library_folders"] == [MUSIC], w.config["library_folders"])
check("the window lists the remembered device without it being plugged in",
      any(r["name"] == "My Stick" and not r["connected"]
          for r in w.devices_tab._device_rows()),
      w.devices_tab._device_rows())

# the 1.09 regression: the folder question must only appear when there are no folders
asked = []
real_question = QMessageBox.question
QMessageBox.question = staticmethod(
    lambda *a, **k: asked.append(a[2] if len(a) > 2 else "") or QMessageBox.No)
oyarsa.save_config(w.config)
w2 = oyarsa.MainWindow()
QTest.qWait(650)
check("an existing library folder is not asked about again", not asked, asked)
w2.close()
QMessageBox.question = real_question

# and the opposite: a genuinely empty config does ask once
empty = fresh_config()
empty["collections"] = [{"name": "Music", "folders": [], "db": oyarsa.DB_FILE}]
oyarsa.save_config(empty)
asked.clear()
QMessageBox.question = staticmethod(
    lambda *a, **k: asked.append(a[2] if len(a) > 2 else "") or QMessageBox.No)
w3 = oyarsa.MainWindow()
QTest.qWait(650)
check("an empty library asks for a folder", len(asked) == 1, asked)
w3.close()
QMessageBox.question = real_question
oyarsa.save_config(w.config)

prefs = oyarsa.PreferencesDialog(w.library_tab, w)
check("Preferences offers the gvfs MTP handoff",
      "gvfs_mtp_auto" in prefs.widgets
      and prefs.widgets["gvfs_mtp_auto"].text().startswith("Turn off gvfs"),
      list(prefs.widgets))
check("Preferences has an Audiobooks page",
      [prefs.sidebar.item(i).text() for i in range(prefs.sidebar.count())]
      == ["Theme", "Library", "Audiobooks", "Podcasts", "Devices",
          "Playback", "Performance", "Syncing", "Backup", "Audio CD",
          "Identification", "Lyrics", "Scrobbling"],
      [prefs.sidebar.item(i).text() for i in range(prefs.sidebar.count())])
check("Preferences has a Lyrics source list in priority order",
      [prefs.lyric_list.item(i).data(Qt.ItemDataRole.UserRole)
       for i in range(prefs.lyric_list.count())]
      == ["lrc", "tags", "lrclib", "lyrics_ovh"],
      [prefs.lyric_list.item(i).text() for i in range(prefs.lyric_list.count())])
prefs.lyric_list.setCurrentRow(1)
prefs._lyric_move(-1)
check("the Lyrics page can move a source up",
      [prefs.lyric_list.item(i).data(Qt.ItemDataRole.UserRole)
       for i in range(prefs.lyric_list.count())]
      == ["tags", "lrc", "lrclib", "lyrics_ovh"],
      [prefs.lyric_list.item(i).text() for i in range(prefs.lyric_list.count())])
prefs.lyric_list.item(0).setCheckState(Qt.CheckState.Unchecked)
check("the Lyrics page can switch a source off",
      prefs._lyric_order_value()[0] == ["tags", False], prefs._lyric_order_value())
prefs.lyric_list.item(0).setCheckState(Qt.CheckState.Checked)
check("Preferences no longer has .aax import settings",
      not any(key in prefs.widgets for key in
              ("audiobook_import_mode", "audiobook_import_artist_album",
               "audiobook_import_keep_cover")))
check("target folders move out of Preferences into each sync profile",
      not any(key in prefs.widgets for key in
              ("device_music_folder", "device_audiobook_folder", "device_podcast_folder"))
      and w.sync_tab.target_button.text() == "Choose Target Folders"
      and not hasattr(w.sync_tab, "target")
      and not hasattr(w.sync_tab, "music_folder"))
check("Preferences has settings export and import",
      prefs.backup_export.text() == "Export settings…"
      and prefs.backup_import.text() == "Import settings…"
      and len(prefs.backup_checks) == 4
      and all(box.isChecked() for box in prefs.backup_checks.values()))
prefs.close()

# --------------------------------------------- 1.33 tray running and limits
section("1.33: running in the tray and what the app may use")
check("a closed window stays in the tray by default",
      oyarsa.DEFAULT_CONFIG["close_to_tray"] is True
      and oyarsa.DEFAULT_CONFIG["start_in_tray"] is False
      and oyarsa.DEFAULT_CONFIG["poll_hidden"] is True,
      (oyarsa.DEFAULT_CONFIG["close_to_tray"],
       oyarsa.DEFAULT_CONFIG["start_in_tray"],
       oyarsa.DEFAULT_CONFIG["poll_hidden"]))
check("the app can be started with no window at all",
      oyarsa.start_hidden({"start_in_tray": True}) is True
      and oyarsa.start_hidden({"start_in_tray": False}, ["--tray"]) is True
      and oyarsa.start_hidden({"start_in_tray": False}, ["--hidden"]) is True
      and oyarsa.start_hidden({"start_in_tray": False}) is False)
check("the tray probe answers with a decision",
      oyarsa.tray_available() in (True, False), oyarsa.tray_available())
real_tray_available = oyarsa.tray_available
oyarsa.tray_available = lambda: False
check("a desktop with no tray closes the window for real",
      w._close_to_tray() is False)
oyarsa.tray_available = real_tray_available
w.config["close_to_tray"] = False
check("switching the tray setting off closes the window for real",
      w._close_to_tray() is False and w._started_hidden is False)
w.config["close_to_tray"] = True
perf = oyarsa.PreferencesDialog(w.library_tab, w)
titles = [perf.sidebar.item(i).text() for i in range(perf.sidebar.count())]
check("Preferences has a Performance page right after Playback",
      titles[titles.index("Playback") + 1] == "Performance", titles)
check("the Performance page has the tray and resource controls",
      {"close_to_tray", "start_in_tray", "poll_hidden", "cpu_cores",
       "memory_limit_mb"} <= set(perf.widgets), sorted(perf.widgets))
cores = oyarsa.system_cpus()
check("the core list is the CPUs this app was handed",
      cores == sorted(oyarsa.ALL_CPUS)
      and perf.widgets["cpu_cores"].count() == max(1, len(cores)),
      (cores, perf.widgets["cpu_cores"].count()))
check("every core is the default",
      perf.widgets["cpu_cores"].currentData() == 0
      and perf.widgets["cpu_cores"].itemText(0).startswith("All"),
      (perf.widgets["cpu_cores"].currentData(),
       perf.widgets["cpu_cores"].itemText(0)))
check("the memory budget runs from no limit to 4 GB",
      [perf.widgets["memory_limit_mb"].itemData(i)
       for i in range(perf.widgets["memory_limit_mb"].count())]
      == [mb for mb, _label in oyarsa.MEMORY_LIMITS]
      and perf.widgets["memory_limit_mb"].currentData() == 0,
      [perf.widgets["memory_limit_mb"].itemData(i)
       for i in range(perf.widgets["memory_limit_mb"].count())])
perf.widgets["cpu_cores"].setCurrentIndex(perf.widgets["cpu_cores"].findData(1))
collected = perf._collect()
check("the Performance page collects the limits",
      collected["cpu_cores"] == 1 and collected["memory_limit_mb"] == 0
      and collected["close_to_tray"] is True and collected["poll_hidden"] is True,
      {k: collected[k] for k in ("cpu_cores", "memory_limit_mb", "close_to_tray",
                                 "poll_hidden")})
perf.close()
check("one core leaves the app on one CPU",
      oyarsa.apply_cpu_limit(1) == 1 and len(os.sched_getaffinity(0)) == 1,
      sorted(os.sched_getaffinity(0)))
check("choosing every core gives them all back",
      oyarsa.apply_cpu_limit(0) == len(cores)
      and sorted(os.sched_getaffinity(0)) == cores,
      sorted(os.sched_getaffinity(0)))
w.config["poll_hidden"] = True
check("a shown window polls for devices", w._timer.isActive())
w._hide_to_tray()
check("a window hidden in the tray stops device polling",
      not w.isVisible() and not w._timer.isActive(),
      (w.isVisible(), w._timer.isActive()))
w._show_from_tray()
QTest.qWait(50)
check("the tray brings the window and its polling back",
      w.isVisible() and w._timer.isActive(),
      (w.isVisible(), w._timer.isActive()))
w.config["poll_hidden"] = False
w._hide_to_tray()
check("polling can be kept while the window is hidden", w._timer.isActive())
w._show_from_tray()
w.config["poll_hidden"] = True
w._update_polling()
tray_texts = [a.text() for a in w._tray.contextMenu().actions() if a.text()]
check("the tray menu still offers the window and a real quit",
      f"Show {oyarsa.APP_SHORT}" in tray_texts and tray_texts[-1] == "Quit",
      tray_texts)
w.config["memory_limit_mb"] = 1          # a budget no process can stay under
check("a memory budget over the limit releases cached covers",
      w._enforce_memory_budget() is True)
w.config["memory_limit_mb"] = 0
check("no budget means no trimming", w._enforce_memory_budget() is False)
w.config["cpu_cores"] = 1
check("the window applies the core limit from its config",
      w.apply_resource_limits() == 1 and len(os.sched_getaffinity(0)) == 1,
      sorted(os.sched_getaffinity(0)))
w.config["cpu_cores"] = 0
w.apply_resource_limits()
check("the window removes the limit when it is taken away",
      sorted(os.sched_getaffinity(0)) == cores, sorted(os.sched_getaffinity(0)))

# 1.33.1: a second launch brings the running copy back instead of starting again
check("a cold start is not mistaken for a second launch",
      oyarsa.notify_running_instance(200) is False)
instance_server = oyarsa.claim_instance_socket()
check("a running copy can claim the app's instance socket",
      instance_server is not None)
asked = []


def _instance_request():
    while instance_server is not None and instance_server.hasPendingConnections():
        sock = instance_server.nextPendingConnection()
        if sock is None:
            break
        if not sock.waitForReadyRead(300):
            sock.deleteLater()
            continue
        asked.append(bytes(sock.readAll()))
        sock.disconnectFromServer()
        sock.deleteLater()


if instance_server is not None:
    instance_server.newConnection.connect(_instance_request)
    reached = oyarsa.notify_running_instance(500)
    app.processEvents()
    check("a second launch asks the running copy to show its window",
          reached and b"show" in b"".join(asked), (reached, asked))
    instance_server.close()
    oyarsa.QLocalServer.removeServer(oyarsa.instance_socket_name())
else:
    check("a second launch asks the running copy to show its window", False,
          "no instance socket")

# ---------------------------------------------------------------- grids
section("grids: movable columns, remembered order and widths")
ab_tab = w.audiobooks_tab
check("the Audiobooks grid is full width, with no folder panel",
      not hasattr(ab_tab, "folder_list") and not hasattr(ab_tab, "remove_btn"))
check("the Audiobooks header has no folder picker",
      not hasattr(ab_tab, "target_combo"))
check("the Import button uses the ordinary button style",
      ab_tab.import_btn.objectName() != "Primary", ab_tab.import_btn.objectName())
check("the Audiobooks grid has Cover, Title, Author, Chapters, Length",
      [ab_tab.tree.headerItem().text(i) for i in range(ab_tab.tree.columnCount())]
      == ["", "Title", "Author", "Chapters", "Length"])
check("the Audiobooks grid has a search box",
      ab_tab.search.placeholderText().startswith("Search")
      and ab_tab.search.isClearButtonEnabled(), ab_tab.search.placeholderText())
check("its columns can be dragged",
      ab_tab.tree.header().sectionsMovable())
w.config["grid_layouts"] = {}
ab_tab.tree.header().moveSection(0, 2)
ab_tab.tree._grid_store()
order = w.config["grid_layouts"]["audiobooks"]["order"]
check("a reordered column order is written to the config", order == [1, 2, 0, 3, 4], order)
ab_tab.tree.setColumnWidth(1, 321)
ab_tab.tree._grid_store()
widths = w.config["grid_layouts"]["audiobooks"]["widths"]
check("column widths are written too", widths[1] == 321, widths)
saved_layout = json.loads(json.dumps(w.config["grid_layouts"]["audiobooks"]))
ab2 = oyarsa.AudiobooksTab(w.player, dict(w.config, audiobook_folders=[AB]))
check("a fresh Audiobooks tab restores the order",
      [ab2.tree.header().logicalIndex(v) for v in range(5)] == saved_layout["order"],
      [ab2.tree.header().logicalIndex(v) for v in range(5)])
check("a fresh Audiobooks tab restores the width", ab2.tree.columnWidth(1) == 321,
      ab2.tree.columnWidth(1))
legacy = fresh_config(audiobook_folders=[AB], grid_layouts={
    "audiobooks": {"order": [1, 2, 0, 3], "widths": [300, 200, 80, 70]}})
legacy_tab = oyarsa.AudiobooksTab(w.player, legacy)
check("a 1.16 audiobook layout gains the cover column in front",
      [legacy_tab.tree.header().logicalIndex(v) for v in range(5)] == [0, 2, 3, 1, 4],
      [legacy_tab.tree.header().logicalIndex(v) for v in range(5)])
legacy_tab.close()

w.config["lib_details"] = True
w.library_tab._apply_columns()
check("the Music grid's columns can be dragged too",
      w.library_tab.tree.header().sectionsMovable())
header = w.library_tab.tree.header()
header.moveSection(0, 1)
w.library_tab.tree._grid_store()
lib_order = w.config["grid_layouts"]["library"]["order"]
check("the Music grid remembers its own order", lib_order == [1, 0] + list(range(2, len(lib_order))),
      lib_order)
check("the remembered order is applied when the grid is rebuilt",
      w.library_tab.tree.header().logicalIndex(0) == 1,
      [header.logicalIndex(v) for v in range(header.count())])
w.config["lib_details"] = False

# ---------------------------------------------------------------- audiobooks
section("audiobooks: titles, chapters and import")
ab_cfg = fresh_config(audiobook_folders=[AB])
ab = oyarsa.AudiobooksTab(w.player, ab_cfg)
names = [ab.tree.topLevelItem(i).text(1) for i in range(ab.tree.topLevelItemCount())]
check("the Audiobooks header has no .aax import button", not hasattr(ab, "aax_btn"))
check("the .aax settings are gone",
      not any(key in fresh_config() for key in
              ("audiobook_import_mode", "audiobook_import_artist_album",
               "audiobook_import_keep_cover", "audible_activation_bytes",
               "rcrack_path", "rainbow_tables_dir")))
check("a subfolder is one title and a loose file is a title of its own",
      sorted(names) == ["Dune", "The Hobbit"], names)

# Opening the tab must not re-read every chapter's tags when nothing changed.
real_details = oyarsa.audiobook_details
detail_calls = []

def spy_details(paths, cache=None):
    detail_calls.append(list(paths))
    return real_details(paths, cache)

oyarsa.audiobook_details = spy_details
try:
    ab.refresh()
finally:
    oyarsa.audiobook_details = real_details
check("reopening an unchanged Audiobooks tab skips its tag and chapter scan",
      detail_calls == [], detail_calls)

ab._sort_by(3)
check("clicking Chapters sorts the titles by chapter count",
      [ab.tree.topLevelItem(i).text(1) for i in range(ab.tree.topLevelItemCount())]
      == ["The Hobbit", "Dune"],
      [ab.tree.topLevelItem(i).text(1) for i in range(ab.tree.topLevelItemCount())])
ab._sort_by(3)
check("clicking the same heading again reverses the sort",
      [ab.tree.topLevelItem(i).text(1) for i in range(ab.tree.topLevelItemCount())]
      == ["Dune", "The Hobbit"],
      [ab.tree.topLevelItem(i).text(1) for i in range(ab.tree.topLevelItemCount())])
check("the heading shows which way it is sorted",
      ab.tree.header().sortIndicatorSection() == 3
      and ab.tree.header().sortIndicatorOrder() == Qt.DescendingOrder,
      (ab.tree.header().sortIndicatorSection(), ab.tree.header().sortIndicatorOrder()))
ab._sort_by(1)
check("sorting by Title puts the titles back in order",
      [ab.tree.topLevelItem(i).text(1) for i in range(ab.tree.topLevelItemCount())]
      == ["Dune", "The Hobbit"],
      [ab.tree.topLevelItem(i).text(1) for i in range(ab.tree.topLevelItemCount())])
dune = next(ab.tree.topLevelItem(i) for i in range(ab.tree.topLevelItemCount())
            if ab.tree.topLevelItem(i).text(1) == "Dune")
check("the title shows its chapter count", dune.text(3) == "8", dune.text(3))
check("the author is shown in its own column",
      dune.text(2) == "Frank Herbert", dune.text(2))
ab._sort_by(2)
check("clicking Author sorts by author",
      [ab.tree.topLevelItem(i).text(1) for i in range(ab.tree.topLevelItemCount())]
      == ["Dune", "The Hobbit"],
      [ab.tree.topLevelItem(i).text(1) for i in range(ab.tree.topLevelItemCount())])
ab._sort_by(1)
dune = next(ab.tree.topLevelItem(i) for i in range(ab.tree.topLevelItemCount())
            if ab.tree.topLevelItem(i).text(1) == "Dune")
check("a real .m4b chapter list is counted",
      oyarsa.m4b_chapter_count(AB_CH1) == 4, oyarsa.m4b_chapter_count(AB_CH1))
check("both M4B files expand to their embedded chapters",
      dune.childCount() == 8, dune.childCount())
check("embedded chapter names are shown",
      [dune.child(i).text(1) for i in range(dune.childCount())]
      == [f"Chapter {i}" for i in range(1, 5)] * 2,
      [dune.child(i).text(1) for i in range(dune.childCount())])
check("the first chapter has a length", dune.child(0).text(4) not in ("", "0:00"),
      dune.child(0).text(4))
solo_rows = oyarsa.audiobook_chapters([AB_CH1], [12])
check("a single M4B uses one file with embedded chapter offsets",
      len(solo_rows) == 4 and all(row["path"] == AB_CH1 for row in solo_rows)
      and [row["start"] for row in solo_rows] == [0, 3, 6, 9],
      solo_rows)
separate_rows = oyarsa.audiobook_chapters([WAV1, WAV2], [1, 1])
check("separate chapter files use one row each, just like embedded chapters",
      [(row["name"], row["path"], row["start"]) for row in separate_rows]
      == [("Alpha", WAV1, 0.0), ("Beta", WAV2, 0.0)], separate_rows)
check("a chapter-file folder gets one book key",
      oyarsa.audiobook_book_key([WAV1, WAV2]) == os.path.normpath(os.path.dirname(WAV1)),
      oyarsa.audiobook_book_key([WAV1, WAV2]))
cover_file = os.path.join(AB_BOOK, "cover.png")
shutil.copyfile(os.path.join(ROOT, "oyarsa.png"), cover_file)
ab.refresh(force=True)
dune = next(ab.tree.topLevelItem(i) for i in range(ab.tree.topLevelItemCount())
            if ab.tree.topLevelItem(i).text(1) == "Dune")
check("the cover column shows a book's cover", not dune.icon(0).isNull())
ab.search.setText("hob")
check("the search box finds a title",
      [ab.tree.topLevelItem(i).text(1) for i in range(ab.tree.topLevelItemCount())]
      == ["The Hobbit"],
      [ab.tree.topLevelItem(i).text(1) for i in range(ab.tree.topLevelItemCount())])
ab.search.setText("frank")
check("the search box finds an author",
      [ab.tree.topLevelItem(i).text(1) for i in range(ab.tree.topLevelItemCount())]
      == ["Dune"],
      [ab.tree.topLevelItem(i).text(1) for i in range(ab.tree.topLevelItemCount())])
ab.search.clear()
check("the search box restores every title",
      ab.tree.topLevelItemCount() == 2, ab.tree.topLevelItemCount())
dune = next(ab.tree.topLevelItem(i) for i in range(ab.tree.topLevelItemCount())
            if ab.tree.topLevelItem(i).text(1) == "Dune")
check("the audiobook grid has a right-click menu",
      ab.tree.contextMenuPolicy() == Qt.CustomContextMenu)
book_paths = ab._book_paths[dune.data(0, Qt.UserRole)]
book_key = oyarsa.audiobook_book_key(book_paths)
check("the chapter drawer starts closed", ab.chapter_panel.isHidden())
ab.tree.setCurrentItem(dune)
ab._show_chapters(True)
check("the chapter drawer lists every embedded chapter",
      not ab.chapter_panel.isHidden() and ab.chapter_list.topLevelItemCount() == 8,
      ab.chapter_list.topLevelItemCount())
check("the chapter drawer shows chapter names",
      ab.chapter_list.topLevelItem(0).text(0) == "Chapter 1"
      and ab.chapter_list.topLevelItem(7).text(0) == "Chapter 4",
      [ab.chapter_list.topLevelItem(i).text(0) for i in range(ab.chapter_list.topLevelItemCount())])
check("the chapter buttons draw a |< and a >| glyph, not text",
      ab.ab_player.prev_btn.text() == "" and ab.ab_player.next_btn.text() == ""
      and not ab.ab_player.prev_btn.icon().isNull()
      and not ab.ab_player.next_btn.icon().isNull())
check("the audiobook bar can redraw its glyphs after a theme change",
      not ab.ab_player.chapters_btn.icon().isNull()
      and not ab.ab_player.prev_btn.icon().pixmap(22, 22).isNull()
      and not ab.ab_player.next_btn.icon().pixmap(22, 22).isNull())
drawer_real_load = ab.ab_player.load_book
drawer_real_load({"key": "drawer-test", "title": "Drawer", "author": "Author"},
                 ab._book_chapters[book_key], 0, 0.0, autoplay=False)
drawer_played = []
ab.ab_player.load_book = lambda *args, **kwargs: drawer_played.append((args, kwargs))
ab._chapter_clicked(ab.chapter_list.topLevelItem(3))
check("a single click on a chapter in the drawer plays that chapter",
      drawer_played and drawer_played[-1][0][2] == 3
      and drawer_played[-1][1].get("autoplay") is True, drawer_played[-1])
ab.ab_player.load_book = drawer_real_load
ab._show_chapters(False)
check("the chapter drawer can be closed again", ab.chapter_panel.isHidden())
played = []
real_load = ab.ab_player.load_book
ab.ab_player.load_book = lambda *args, **kwargs: played.append((args, kwargs))
queue_before = list(ab.player.queue)
ab.ab_player.bookmarks.remember(book_key, 5, 2.0)
ab._play_item(dune)
check("double-clicking a book resumes its saved chapter and timestamp",
      played and played[-1][0][2] == 5 and played[-1][0][3] == 2.0
      and played[-1][1].get("autoplay") is True, played[-1])
ab._play_item(dune.child(0))
check("double-clicking a different chapter starts that chapter at zero",
      played[-1][0][2] == 0 and played[-1][0][3] == 0.0, played[-1])
ab.ab_player.load_book = real_load
check("audiobook playback never touches the music queue",
      ab.player.queue == queue_before, (queue_before, ab.player.queue))
check("audiobook bookmarks have a file of their own, next to the config",
      oyarsa.AUDIOBOOK_STATE_FILE ==
      os.path.join(oyarsa.SETTINGS_DIR, "audiobooks.json") and
      os.path.exists(oyarsa.AUDIOBOOK_STATE_FILE), oyarsa.AUDIOBOOK_STATE_FILE)
check("config.json no longer holds any audiobook position",
      "audiobook_positions" not in oyarsa.load_config()
      and "audiobook_last" not in oyarsa.load_config(),
      sorted(oyarsa.load_config()))
ab.ab_player.load_book({"key": "book", "title": "Book", "author": "Author"},
                       ab._book_chapters[book_key], 2, 2.0, autoplay=False)
ab.ab_player.save_state()
check("the audiobook player writes its chapter and timestamp to the bookmark file",
      ab.ab_player.bookmarks.state("book") == (2, 2.0),
      ab.ab_player.bookmarks.books.get("book"))
book_file = json.load(open(oyarsa.AUDIOBOOK_STATE_FILE, encoding="utf-8"))
check("the bookmark file is readable on its own: title, author and chapter name",
      book_file.get("last") == "book"
      and book_file["books"]["book"]["title"] == "Book"
      and book_file["books"]["book"]["author"] == "Author"
      and book_file["books"]["book"]["chapter_name"], book_file["books"].get("book"))
ab.ab_player.load_book({"key": "first", "title": "First", "author": "Author"},
                       ab._book_chapters[book_key], 1, 2.0, autoplay=False)
ab.ab_player._chapter_pos = 7.25
ab.ab_player.load_book({"key": "second", "title": "Second", "author": "Author"},
                       ab._book_chapters[book_key], 0, 0.0, autoplay=False)
check("opening another book saves the outgoing book's exact position",
      ab.ab_player.bookmarks.state("first") == (1, 7.25),
      ab.ab_player.bookmarks.state("first"))
check("the book that was playing before keeps its own place in the file",
      ab.ab_player.bookmarks.state("book") == (2, 2.0)
      and ab.ab_player.bookmarks.state("second") == (0, 0.0),
      ab.ab_player.bookmarks.books)
check("a second book does not become another position for the first",
      ab.ab_player.saved_state("book") == (2, 2.0)
      and ab.ab_player.saved_state("first") == (1, 7.25),
      (ab.ab_player.saved_state("book"), ab.ab_player.saved_state("first")))
ab.ab_player.bookmarks.remember("other", 0, 1.0)
ab.ab_player.load_book({"key": "book", "title": "Book", "author": "Author"},
                       ab._book_chapters[book_key], 2, 2.0, autoplay=False)
check("opening a book updates the startup bookmark even at the same position",
      ab.ab_player.bookmarks.last == "book", ab.ab_player.bookmarks.last)
check("reopening a book leaves the other bookmarks untouched",
      ab.ab_player.bookmarks.state("other") == (0, 1.0),
      ab.ab_player.bookmarks.state("other"))
ab.ab_player.load_book({"key": "book", "title": "Book", "author": "Author"},
                       ab._book_chapters[book_key], 0, 0.0, autoplay=False)
ab.ab_player._position_changed(4500)
check("a multi-M4B book advances through its first file's embedded chapters",
      ab.ab_player.chapter == 1, ab.ab_player.chapter)
ab.ab_player.load_book({"key": "book", "title": "Book", "author": "Author"},
                       ab._book_chapters[book_key], 4, 0.0, autoplay=False)
ab.ab_player._position_changed(4500)
check("the second M4B in the same book advances by its own chapters",
      ab.ab_player.chapter == 5, ab.ab_player.chapter)
check("double-clicking a book does not unfold its chapters",
      not ab.tree.expandsOnDoubleClick())

# one small file for the whole audiobook library
bookmark_path = os.path.join(HOME, "bookmark-test", "audiobooks.json")
store = oyarsa.AudiobookBookmarks(path=bookmark_path)
check("a bookmark store starts empty", store.books == {} and store.last == "",
      (store.books, store.last))
store.remember("a", 1, 12.5, title="A", author="Author", chapter_name="Two")
store.remember("b", 0, 3.0, title="B")
store.remember("a", 1, 20.0, title="A", author="Author", chapter_name="Two")
reloaded = oyarsa.AudiobookBookmarks(path=bookmark_path)
check("one file keeps every book's own chapter and timestamp",
      reloaded.state("a") == (1, 20.0) and reloaded.state("b") == (0, 3.0),
      reloaded.books)
check("the bookmark file knows which book was played last", reloaded.last == "a",
      reloaded.last)
check("an unknown book starts at its first chapter",
      reloaded.state("nope") == (0, 0.0), reloaded.state("nope"))
old_bookmarks = {"audiobook_positions": {"b": {"chapter": 4, "position": 1.0},
                                         "c": {"chapter": 2, "position": 9.5}},
                 "audiobook_last": "c"}
oyarsa.migrate_audiobook_bookmarks(old_bookmarks, path=bookmark_path)
moved = oyarsa.AudiobookBookmarks(path=bookmark_path)
check("the config's old bookmarks move into the file, leaving the config",
      "audiobook_positions" not in old_bookmarks
      and "audiobook_last" not in old_bookmarks
      and moved.state("c") == (2, 9.5), (old_bookmarks, moved.books))
check("a migrated bookmark never overwrites the newer place in the file",
      moved.state("b") == (0, 3.0) and moved.last == "c", moved.books)

# Audiobook speed: chosen from the gauge button, kept per book, and handed to the
# player. The file must keep the rate while remember() rewrites the place.
check("the audiobook bar offers 0.5x to 2x in 0.1 steps",
      oyarsa.AUDIOBOOK_SPEEDS == tuple(round(0.5 + 0.1 * i, 1) for i in range(16)),
      oyarsa.AUDIOBOOK_SPEEDS)
check("a rate saved by the older 0.25-step menu lands on the new 0.1 grid",
      oyarsa._saved_speed(1.75) == 1.8 and oyarsa._saved_speed(3.0) == 2.0,
      (oyarsa._saved_speed(1.75), oyarsa._saved_speed(3.0)))
check("the speed button starts at normal speed with the gauge glyph",
      ab.ab_player.speed == 1.0 and ab.ab_player.speed_btn.text() == "1×"
      and not ab.ab_player.speed_btn.icon().isNull(),
      (ab.ab_player.speed, ab.ab_player.speed_btn.text()))
ab.ab_player.load_book({"key": "speed", "title": "Speed", "author": "Author"},
                       ab._book_chapters[book_key], 0, 0.0, autoplay=False)
ab.ab_player.set_speed(1.5)
check("choosing 1.5x updates the button and the player's rate",
      ab.ab_player.speed == 1.5 and ab.ab_player.speed_btn.text() == "1.5×",
      (ab.ab_player.speed, ab.ab_player.speed_btn.text()))
speed_file = json.load(open(oyarsa.AUDIOBOOK_STATE_FILE, encoding="utf-8"))
check("the chosen speed is saved with the book it belongs to",
      speed_file["books"]["speed"].get("speed") == 1.5,
      speed_file["books"].get("speed"))
ab.ab_player.load_book({"key": "speedless", "title": "Plain", "author": "Author"},
                       ab._book_chapters[book_key], 0, 0.0, autoplay=False)
check("a book with no saved speed opens at normal speed",
      ab.ab_player.speed == 1.0, ab.ab_player.speed)
ab.ab_player.load_book({"key": "speed", "title": "Speed", "author": "Author"},
                       ab._book_chapters[book_key], 0, 0.0, autoplay=False)
check("reopening a book restores its own speed",
      ab.ab_player.speed == 1.5 and ab.ab_player.speed_btn.text() == "1.5×",
      (ab.ab_player.speed, ab.ab_player.speed_btn.text()))
ab.ab_player.set_speed(9.0)
check("a rate the menu does not offer is ignored",
      ab.ab_player.speed == 1.5, ab.ab_player.speed)
rate_probe = oyarsa.QMediaPlayer()
rate_probe.setPlaybackRate(1.75)
check("Qt keeps the playback rates the audiobook bar offers",
      abs(rate_probe.playbackRate() - 1.75) < 0.001, rate_probe.playbackRate())
rate_probe.deleteLater()

# 1.34: the audiobook speed dial left the music strip. The rate lives in the
# audiobook bar (and its menu) only, where the book it belongs to is shown.
check("the music strip no longer carries the audiobook speed dial",
      not hasattr(w.library_tab, "speed_strip_btn")
      and not hasattr(w.library_tab, "speed_strip_actions"))
abp = w.audiobooks_tab.ab_player
abp.book = {"key": "bar-speed", "title": "Bar"}
abp.set_speed(1.1)
check("the audiobook bar still sets and shows the speed",
      abp.speed == 1.1 and abp.speed_btn.text() == "1.1\u00d7",
      (abp.speed, abp.speed_btn.text()))
abp.book = {}
abp.set_speed(1.0)

# A queue may hold the same file twice; only the entry the player is on is playing.
saved_queue, saved_index = list(w.player.queue), w.player.index
saved_stopped = w.player._stopped
w.player.set_queue([WAV1, WAV2, WAV1], start=2)
w.player._stopped = False
w.library_tab.rebuild_queue()
w.library_tab.table.clearSelection()
w.library_tab._on_index_changed(2)
lit = [r for r in range(3)
       if w.library_tab.table.item(r, 1).background().color().name().lower()
       == oyarsa.ACCENT_DIM.lower()]
check("a file queued twice shows only one playing row", lit == [2], lit)
w.player.index = 0
w.library_tab._highlight(WAV1)
lit = [r for r in range(3)
       if w.library_tab.table.item(r, 1).background().color().name().lower()
       == oyarsa.ACCENT_DIM.lower()]
check("moving to the first copy moves the playing row with it", lit == [0], lit)
w.player.set_queue(saved_queue, start=saved_index if saved_index >= 0 else None)
w.player._stopped = saved_stopped


class _StubMedia:
    """Just enough of a QMediaPlayer to watch when the resume seek is issued."""

    def __init__(self, state, seekable=True):
        self.state = state
        self.seekable = seekable
        self.seeks = []
        self.rates = []

    def setPlaybackRate(self, rate):
        self.rates.append(rate)

    def isSeekable(self):
        return self.seekable

    def playbackState(self):
        return self.state

    def setPosition(self, ms):
        self.seeks.append(ms)

    def play(self):
        pass


ab.ab_player.load_book({"key": "rate", "title": "Rate", "author": "Author"},
                       ab._book_chapters[book_key], 0, 0.0, autoplay=False)
rate_media = _StubMedia(oyarsa.QMediaPlayer.PlayingState)
ab.ab_player.media = rate_media
ab.ab_player.set_speed(2.0)
check("changing speed tells the player the rate the button shows",
      rate_media.rates == [2.0], rate_media.rates)
ab.ab_player.set_speed(1.0)

# MPRIS: what a desktop media key, lock screen or sound menu reads and calls.
section("MPRIS")
check("the bundled Qt provides QtDBus for MPRIS", oyarsa.MPRIS_AVAILABLE)
first_id = oyarsa.mpris_track_id(WAV1)
check("a track gets a stable MPRIS object path",
      first_id == oyarsa.mpris_track_id(WAV1)
      and first_id.startswith("/org/oyarsa/MediaPlayer2/Track/t")
      and first_id != oyarsa.mpris_track_id(WAV2),
      (first_id, oyarsa.mpris_track_id(WAV2)))
mpris_values = oyarsa.mpris_metadata(WAV1, 60000)
check("MPRIS metadata carries the tags, length and file URL",
      mpris_values.get("mpris:trackid") == first_id
      and mpris_values.get("mpris:length") == 60000000
      and mpris_values.get("xesam:title")
      and mpris_values.get("xesam:artist")
      and mpris_values.get("xesam:url", "").startswith("file://"),
      mpris_values)
check("nothing playing means empty MPRIS metadata",
      oyarsa.mpris_metadata("", 0) == {})
check("the MPRIS service name belongs to Oyarsa",
      oyarsa.MPRIS_BUS_NAME == "org.mpris.MediaPlayer2.oyarsa")
quiet_mpris = oyarsa.MprisServer(ab.player, None)
check("the test run keeps MPRIS off the real session bus",
      not quiet_mpris.available, quiet_mpris.available)

media_before = ab.ab_player.media
ab.ab_player.load_book({"key": "resume", "title": "Resume", "author": "Author"},
                       ab._book_chapters[book_key], 2, 120.0, autoplay=False)
stopped = _StubMedia(oyarsa.QMediaPlayer.StoppedState)
ab.ab_player.media = stopped
ab.ab_player._media_status = oyarsa.QMediaPlayer.BufferedMedia
ab.ab_player._pending_seek = 120.0
ab.ab_player._pending_play = False
ab.ab_player._apply_pending_seek()
check("a resume seek is not issued while the player is still stopped",
      stopped.seeks == [] and ab.ab_player._pending_seek == 120.0,
      (stopped.seeks, ab.ab_player._pending_seek))
ab.ab_player._chapter_pos = 120.0
ab.ab_player._position_changed(300)
check("a position reported before the seek lands is not taken as the bookmark",
      ab.ab_player._chapter_pos == 120.0, ab.ab_player._chapter_pos)
stopped.state = oyarsa.QMediaPlayer.PlayingState
ab.ab_player._apply_pending_seek()
check("the resume seek is offered once playback is running",
      stopped.seeks == [120000] and ab.ab_player._pending_seek == 120.0,
      (stopped.seeks, ab.ab_player._pending_seek))

# Switching books: the backend keeps answering for the file it has just closed,
# so a seek sent right after another book starts playing is dropped and the
# chapter plays from the top. The position report tells whether it took.
ab.ab_player.load_book({"key": "seek-test", "title": "Seek", "author": "Author"},
                       [{"name": "One", "path": WAV1, "start": 0.0,
                         "duration": 3600.0}], 0, 0.0, autoplay=False)
fresh = _StubMedia(oyarsa.QMediaPlayer.PlayingState)
ab.ab_player.media = fresh
ab.ab_player._media_status = oyarsa.QMediaPlayer.BufferedMedia
ab.ab_player._pending_seek = 300.0
ab.ab_player._pending_play = False
ab.ab_player._seek_tries = 0
ab.ab_player._seek_settle = 0
ab.ab_player._chapter_pos = 300.0
ab.ab_player._position_changed(0)
check("a seek the player drops is asked for again at the next position",
      fresh.seeks == [300000] and ab.ab_player._pending_seek == 300.0
      and ab.ab_player._chapter_pos == 300.0,
      (fresh.seeks, ab.ab_player._pending_seek, ab.ab_player._chapter_pos))
ab.ab_player._position_changed(300400)
check("a landed seek is not trusted until playback has moved past it",
      ab.ab_player._pending_seek == 300.0, ab.ab_player._pending_seek)
ab.ab_player._position_changed(302400)
check("the book has arrived once playback moves past the bookmark",
      ab.ab_player._pending_seek is None
      and ab.ab_player._chapter_pos == 302.4, ab.ab_player._chapter_pos)
fresh.seeks = []
ab.ab_player._pending_seek = 300.0
ab.ab_player._seek_tries = 0
ab.ab_player._seek_settle = 0
for _ in range(14):
    ab.ab_player._position_changed(0)
check("a file that refuses every seek is not scrubbed over and over",
      len(fresh.seeks) == 8 and ab.ab_player._pending_seek is None,
      (len(fresh.seeks), ab.ab_player._pending_seek))
ab.ab_player.media = media_before
ab.ab_player._pending_seek = None
ab.ab_player._seek_tries = 0
ab.ab_player._seek_settle = 0
ab.ab_player.load_book(
    {"key": "display", "title": "Out of the Silent Planet: Ransom", "author": "C.S. Lewis"},
    [{"name": "Out of the Silent Planet: Chapter 4", "path": WAV1,
      "start": 0.0, "duration": 3600.0}], 0, 0.0, autoplay=False)
check("the chapter line drops a repeated book-title prefix",
      ab.ab_player.chapter_label.text() == "Chapter 4",
      ab.ab_player.chapter_label.text())
check("the default import folder is ~/Music/Audiobooks",
      oyarsa.audiobook_default_folder() == os.path.join(HOME, "Music", "Audiobooks"),
      oyarsa.audiobook_default_folder())
legacy_folder = os.path.join(HOME, "Music", "Nebula - Audiobooks")
new_folder = os.path.join(HOME, "Music", "Audiobooks")
legacy_cfg = {"audiobook_folders": [legacy_folder, new_folder],
              "audiobook_import_target": legacy_folder}
oyarsa.migrate_audiobook_folder_name(legacy_cfg)
check("an old Nebula - Audiobooks folder becomes Audiobooks",
      legacy_cfg["audiobook_folders"] == [new_folder]
      and legacy_cfg["audiobook_import_target"] == new_folder, legacy_cfg)
os.makedirs(legacy_folder)
kept_cfg = {"audiobook_folders": [legacy_folder]}
oyarsa.migrate_audiobook_folder_name(kept_cfg)
check("an old folder still on disk stays and the new one joins it",
      kept_cfg["audiobook_folders"] == [legacy_folder, new_folder], kept_cfg)
os.rmdir(legacy_folder)
default_tab = oyarsa.AudiobooksTab(w.player, fresh_config())
check("with no folder configured the destination is the default folder",
      default_tab._target_folder() == oyarsa.audiobook_default_folder(),
      default_tab._target_folder())
check("with a folder configured its first folder is the destination",
      ab._target_folder() == AB, ab._target_folder())
check("the import progress bar is hidden when no import is running",
      ab.import_progress.isHidden(), ab.import_progress.isVisible())
check("an existing name gets a (2) suffix", oyarsa.unique_path(WAV1).endswith(" (2).wav"),
      oyarsa.unique_path(WAV1))
import_root = os.path.join(HOME, "import-src")
incoming = os.path.join(HOME, "import-dst")
os.makedirs(import_root)
os.makedirs(incoming)
check("audiobooks default to the Artist / Album / Track - Title layout",
      oyarsa.DEFAULT_CONFIG["audiobook_layout"] == oyarsa.AUDIOBOOK_LAYOUT_DEFAULT
      == "%artists%/%album%/%track% - %title%",
      (oyarsa.DEFAULT_CONFIG["audiobook_layout"], oyarsa.AUDIOBOOK_LAYOUT_DEFAULT))
check("the audiobook layout fills the tags and stays inside the import folder",
      oyarsa.audiobook_layout_relpath(
          {"artists": "Frank Herbert", "album": "Dune", "track": "7",
           "title": "Chapter 7"}, oyarsa.AUDIOBOOK_LAYOUT_DEFAULT, ".m4b")
      == "Frank Herbert/Dune/07 - Chapter 7.m4b",
      oyarsa.audiobook_layout_relpath(
          {"artists": "Frank Herbert", "album": "Dune", "track": "7",
           "title": "Chapter 7"}, oyarsa.AUDIOBOOK_LAYOUT_DEFAULT, ".m4b"))
check("a track number pads to the width of its book",
      [oyarsa.podcast_track_number("1", total)
       for total in (9, 99, 100, 999, 1000, 3216)]
      == ["01", "01", "001", "001", "0001", "0001"],
      [oyarsa.podcast_track_number("1", total)
       for total in (9, 99, 100, 999, 1000, 3216)])
check("a track tag that names its total pads to that total",
      oyarsa.podcast_track_number("7/3216") == "0007"
      and oyarsa.podcast_track_number("2/99") == "02"
      and oyarsa.audiobook_layout_relpath(
          {"artists": "Frank Herbert", "album": "Dune", "track": "1/3216",
           "title": "Chapter 1"}, oyarsa.AUDIOBOOK_LAYOUT_DEFAULT, ".m4b")
      == "Frank Herbert/Dune/0001 - Chapter 1.m4b",
      (oyarsa.podcast_track_number("7/3216"),
       oyarsa.podcast_track_number("2/99")))
to_import = os.path.join(import_root, "Incoming Book.m4b")
shutil.copyfile(AB_CH1, to_import)
ab_cfg["audiobook_import_target"] = incoming
ab_cfg["audiobook_folders"] = []
ab = oyarsa.AudiobooksTab(w.player, ab_cfg)
real_import_audio, real_import_folder = (
    ab.import_audio, ab.import_folder)
seen_imports = []
ab.import_audio = lambda background=True: seen_imports.append(("audio", background))
ab.import_folder = lambda background=True: seen_imports.append(("folder", background))
ab.import_btn.click()
ab.folder_btn.click()
ab.import_audio, ab.import_folder = (
    real_import_audio, real_import_folder)
check("every import button starts its work in the background",
      seen_imports == [("audio", True), ("folder", True)],
      seen_imports)
real_open = QFileDialog.getOpenFileNames
QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: ([to_import], ""))
ab.import_audio(background=False)
imported_path = os.path.join(incoming, "Frank Herbert", "Dune", "Chapter 01.m4b")
check("Import lays the file out with the audiobook layout",
      os.path.exists(imported_path) and not os.path.exists(to_import),
      sorted(os.listdir(incoming)))
check("the import folder is added to the audiobook folders",
      incoming in ab_cfg["audiobook_folders"], ab_cfg["audiobook_folders"])
check("the imported file is in the grid",
      any(imported_path in paths for paths in ab._book_paths.values()),
      (imported_path, list(ab._book_paths.values())))
menu_labels = ([label for label, _slot in ab._tree_menu_actions(ab.tree.topLevelItem(0))
                if label] if ab.tree.topLevelItemCount() else [])
check("an audiobook's right-click menu edits tags and opens the Tagger",
      "Edit tags\u2026" in menu_labels and "Edit tags in Tagger" in menu_labels,
      menu_labels)
w.open_in_tagger([AB_CH1])
check("Edit tags in Tagger opens an audiobook in the Tags tab",
      w.tabs.currentWidget() is w.tagger_tab
      and any(entry["path"] == AB_CH1 for entry in w.tagger_tab.files),
      [entry["path"] for entry in w.tagger_tab.files])
book_tags = os.path.join(HOME, "book-tags.m4b")
shutil.copyfile(AB_CH1, book_tags)
skipped = oyarsa.write_tags(book_tags, {"composer": "Book Composer"})
check("an M4B stores composer like any MP4",
      not skipped and oyarsa.read_tags(book_tags).get("composer") == "Book Composer",
      (skipped, oyarsa.read_tags(book_tags).get("composer")))
skipped = oyarsa.write_extended(book_tags, {"Mood": "Calm"})
check("an M4B stores extended tags like any MP4",
      not skipped and oyarsa.read_extended(book_tags).get("Mood") == "Calm",
      (skipped, oyarsa.read_extended(book_tags)))
w.open_in_tagger([book_tags])
book_row = [entry["path"] for entry in w.tagger_tab.files].index(book_tags)
w.tagger_tab.files[book_row]["tags"]["title"] = "Book Changed"
w.tagger_tab._refresh_rows([book_row])
w.tagger_tab.save()
check("saving a book in Tagger does not add it to the music library",
      all(track["path"] != book_tags for track in w.library.tracks()),
      [track["path"] for track in w.library.tracks() if track["path"] == book_tags])
w.tabs.setCurrentWidget(w.audiobooks_tab)
check("a book with no cover gets the default artwork",
      not ab._cover_pixmap(["no-cover.m4b"], None).isNull())
w.player._paint_cover("")
check("the music player shows default artwork when a song has none",
      not oyarsa.default_cover_pixmap(64).isNull()
      and not w.player.cover.pixmap().isNull(),
      w.player.cover.pixmap())

# The queue comes back at launch without playback. The bar must stay on the default
# cover then, and a click must not open a cover for a track that is not playing.
idle_bar = oyarsa.PlayerBar(w.config)
idle_cover_dir = os.path.join(HOME, "idle-cover")
os.makedirs(idle_cover_dir)
idle_track = os.path.join(idle_cover_dir, "01 - Idle.wav")
shutil.copyfile(WAV1, idle_track)
shutil.copyfile(os.path.join(ROOT, "oyarsa.png"),
                os.path.join(idle_cover_dir, "cover.png"))
idle_bar.set_queue([idle_track], 0)
idle_bar.refresh_theme()
check("a restored queue keeps the default cover while nothing plays",
      idle_bar.cover.pixmap().toImage() == oyarsa.default_cover_pixmap(64).toImage(),
      idle_bar.cover.pixmap())
opened_covers = []
real_viewer_exec = oyarsa.CoverViewer.exec
oyarsa.CoverViewer.exec = lambda self: opened_covers.append(self.title)
try:
    idle_bar.show_cover()
finally:
    oyarsa.CoverViewer.exec = real_viewer_exec
check("clicking the cover while nothing plays opens no cover",
      not opened_covers, opened_covers)
idle_bar.play_index(0)
idle_bar.refresh_theme()
check("a theme change while a track is loaded repaints its cover",
      idle_bar.cover.pixmap().toImage() != oyarsa.default_cover_pixmap(64).toImage()
      and idle_bar.cover.toolTip() == "Click to enlarge the cover",
      (idle_bar.cover.pixmap(), idle_bar.cover.toolTip()))
idle_bar.stop()
check("Stop puts the default cover back",
      idle_bar.cover.pixmap().toImage() == oyarsa.default_cover_pixmap(64).toImage()
      and idle_bar.now_title.text() == "Nothing playing"
      and idle_bar.cover.toolTip() == "Nothing playing to show",
      (idle_bar.cover.pixmap(), idle_bar.now_title.text(), idle_bar.cover.toolTip()))
idle_bar.deleteLater()

cover_view = oyarsa.CoverViewer(oyarsa.default_cover_pixmap(200), "Cover",
                                 "Artist - Album", w)
cover_view.show()
app.processEvents()
check("the cover view has a Close button",
      cover_view.close_btn.text() == "Close" and cover_view.close_btn.isVisible(),
      cover_view.close_btn.text())
closed_covers = []
cover_view.destroyed.connect(lambda *_: closed_covers.append(True))
cover_view.close_btn.click()
app.processEvents()
check("the Close button closes the cover view", bool(closed_covers), closed_covers)
book_prefs = oyarsa.PreferencesDialog(w.library_tab, w)
check("Preferences > Audiobooks has the podcast folder layout setting",
      book_prefs.widgets["audiobook_layout"].text()
      == oyarsa.AUDIOBOOK_LAYOUT_DEFAULT
      and book_prefs.widgets["podcast_layout"].text()
      == oyarsa.AUDIOBOOK_LAYOUT_DEFAULT,
      (book_prefs.widgets["audiobook_layout"].text(),
       book_prefs.widgets["podcast_layout"].text()))
book_prefs.close()
second = os.path.join(import_root, "Incoming Book.m4b")
shutil.copyfile(AB_CH1, second)
QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: ([second], ""))
ab.import_audio(background=False)
check("a second file of the same name does not overwrite the first",
      os.path.exists(os.path.join(incoming, "Frank Herbert", "Dune",
                                  "Chapter 01 (2).m4b")),
      sorted(os.listdir(incoming)))
QFileDialog.getOpenFileNames = real_open

folder_book = os.path.join(HOME, "folder-source", "Folder Book")
os.makedirs(folder_book)
folder_part = os.path.join(folder_book, "Part 1.m4b")
shutil.copyfile(AB_CH1, folder_part)
oyarsa.write_tags(folder_part, {"title": "Part 1", "artist": "Folder Author",
                                 "album": "Folder Book", "tracknumber": "1"})
shutil.copyfile(os.path.join(ROOT, "oyarsa.png"),
                os.path.join(folder_book, "cover.png"))
real_dir = QFileDialog.getExistingDirectory
QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: folder_book)
ab.import_folder(background=False)
QFileDialog.getExistingDirectory = real_dir
check("Import folder lays a book out with the audiobook layout",
      os.path.exists(os.path.join(incoming, "Folder Author", "Folder Book",
                                  "01 - Part 1.m4b"))
      and os.path.exists(os.path.join(incoming, "Folder Author", "Folder Book",
                                      "cover.png"))
      and not os.path.exists(folder_book), sorted(os.listdir(incoming)))
check("the imported folder appears as a title",
      any(ab.tree.topLevelItem(i).text(1) == "Folder Book"
          for i in range(ab.tree.topLevelItemCount())),
      [ab.tree.topLevelItem(i).text(1) for i in range(ab.tree.topLevelItemCount())])
book_shelf = os.path.join(HOME, "folder-source", "Book Shelf")
for book in ("First Book", "Second Book"):
    os.makedirs(os.path.join(book_shelf, book))
    shelf_part = os.path.join(book_shelf, book, "Chapter.m4b")
    shutil.copyfile(AB_CH2, shelf_part)
    oyarsa.write_tags(shelf_part, {"title": "", "artist": "", "albumartist": "",
                                    "album": "", "tracknumber": ""})
QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: book_shelf)
ab.import_folder(background=False)
QFileDialog.getExistingDirectory = real_dir
check("Import folder keeps each untagged book in its own folder",
      os.path.exists(os.path.join(incoming, "Audiobooks", "First Book",
                                  "Chapter.m4b"))
      and os.path.exists(os.path.join(incoming, "Audiobooks", "Second Book",
                                      "Chapter.m4b")),
      sorted(os.listdir(incoming)))

# 1.36: a book's numbers pad to the width of the whole book, so a 120-chapter
# book is 001 ... 120 even when its tags only carry "1".
long_book = os.path.join(HOME, "folder-source", "Long Book")
os.makedirs(long_book)
for number in range(1, 121):
    part = os.path.join(long_book, f"part{number}.m4a")
    shutil.copyfile(AB_CH1, part)
    oyarsa.write_tags(part, {"title": f"Chapter {number}", "artist": "Long Author",
                              "album": "Long Book", "tracknumber": str(number)})
QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: long_book)
ab.import_folder(background=False)
QFileDialog.getExistingDirectory = real_dir
long_dir = os.path.join(incoming, "Long Author", "Long Book")
check("a book of 120 chapters pads its numbers to three digits",
      os.path.exists(os.path.join(long_dir, "001 - Chapter 1.m4a"))
      and os.path.exists(os.path.join(long_dir, "120 - Chapter 120.m4a")),
      sorted(os.listdir(long_dir))[:3] if os.path.isdir(long_dir) else long_dir)

# 1.36: the default audiobook folder is read even before an import adds it to the
# folder list, so changing it in Preferences shows the books already in it.
default_cfg = fresh_config(audiobook_import_target=AB)
default_tab = oyarsa.AudiobooksTab(w.player, default_cfg)
check("the Audiobooks tab reads the default folder before it is in the list",
      default_tab.tree.topLevelItemCount() == 2, default_cfg["audiobook_folders"])
check("the default folder counts as audiobook for sync before it is in the list",
      oyarsa.media_kind_for_path(
          os.path.join(HOME, "Books", "Dune", "Chapter.m4a"),
          {"audiobook_folders": [],
           "audiobook_import_target": os.path.join(HOME, "Books")}) == "audiobook"
      and oyarsa.media_kind_for_path(
          os.path.join(HOME, "Books", "Dune", "Chapter.m4a"),
          {"audiobook_folders": []}) == "music",
      oyarsa.media_kind_for_path(
          os.path.join(HOME, "Books", "Dune", "Chapter.m4a"),
          {"audiobook_import_target": os.path.join(HOME, "Books")}))
default_tab.close()
new_books = os.path.join(HOME, "new-books")
os.makedirs(os.path.join(new_books, "Shelf Book"))
shutil.copyfile(AB_CH2, os.path.join(new_books, "Shelf Book", "Chapter.m4b"))
book_prefs = oyarsa.PreferencesDialog(w.library_tab, w)
book_prefs.widgets["audiobook_import_target"].setText(new_books)
book_prefs._apply()
check("applying a new default audiobook folder adds it to the folders",
      os.path.abspath(new_books) in w.config["audiobook_folders"],
      w.config["audiobook_folders"])
check("a new default audiobook folder is scanned without an import",
      any(w.audiobooks_tab.tree.topLevelItem(i).text(1) == "Shelf Book"
          for i in range(w.audiobooks_tab.tree.topLevelItemCount())),
      [w.audiobooks_tab.tree.topLevelItem(i).text(1)
       for i in range(w.audiobooks_tab.tree.topLevelItemCount())])
book_prefs.close()

# 1.36: the Rename action fixes the names of books that are already imported.
rename_root = os.path.join(HOME, "rename-books")
rename_book = os.path.join(rename_root, "Old Names")
os.makedirs(rename_book)
for number in (1, 2):
    path = os.path.join(rename_book, f"0{number}.m4a")
    shutil.copyfile(AB_CH1, path)
    oyarsa.write_tags(path, {"title": f"Chapter {number}", "artist": "Rename Author",
                              "album": "Rename Book",
                              "tracknumber": f"{number}/3216"})
watson = os.path.join(rename_book, "03.m4a")
shutil.copyfile(AB_CH1, watson)
oyarsa.write_tags(watson, {"title": "Watson M.D", "artist": "Rename Author",
                            "album": "Rename Book", "tracknumber": "3/3216"})
rename_tab = oyarsa.AudiobooksTab(w.player, fresh_config(audiobook_folders=[rename_root]))
check("Rename files with the layout is in a book's right-click menu",
      "Rename files with the layout" in
      [label for label, _slot in rename_tab._tree_menu_actions(
          rename_tab.tree.topLevelItem(0)) if label],
      [label for label, _slot in rename_tab._tree_menu_actions(
          rename_tab.tree.topLevelItem(0)) if label])
rename_item = rename_tab.tree.topLevelItem(0)
rename_tab._current_book_key = oyarsa.audiobook_book_key(
    rename_tab._book_paths[rename_item.data(0, Qt.UserRole)])
notices = []
guard_window = rename_tab.window()
real_notify = getattr(guard_window, "notify", None)
guard_window.notify = lambda message, *a, **k: notices.append(message)
rename_tab.rename_files(rename_item)
if real_notify is None:
    del guard_window.notify
else:
    guard_window.notify = real_notify
check("the book in the player is not renamed under it",
      sorted(os.listdir(rename_book)) == ["01.m4a", "02.m4a", "03.m4a"]
      and notices and "Stop the book" in notices[-1],
      (notices, sorted(os.listdir(rename_book))))
rename_tab._current_book_key = ""
rename_tab.rename_files(rename_item)
rename_deadline = time.time() + 10.0
while rename_tab._import_worker is not None and time.time() < rename_deadline:
    app.processEvents()
    QTest.qWait(25)
check("Rename files with the layout pads a book already on disk",
      sorted(os.listdir(rename_book))
      == ["0001 - Chapter 1.m4a", "0002 - Chapter 2.m4a",
          "0003 - Watson M.D.m4a"],
      sorted(os.listdir(rename_book)))
rename_tab.close()

remove_cfg = fresh_config(audiobook_folders=[AB, incoming])
remove_tab = oyarsa.AudiobooksTab(w.player, remove_cfg)
real_get_item = QInputDialog.getItem
QInputDialog.getItem = staticmethod(lambda *a, **k: (AB, True))
remove_tab.remove_folder()
check("Remove folder takes the folder away without touching the files",
      remove_cfg["audiobook_folders"] == [incoming] and os.path.isdir(AB),
      remove_cfg["audiobook_folders"])
QInputDialog.getItem = real_get_item

# ---------------------------------------------------------------- devices
section("devices and presets")
dev_cfg = fresh_config()
dev1 = oyarsa.Device(id="mass:/stick", name="Stick", kind="mass", root="/media/stick")
dev2 = oyarsa.Device(id="mtp:host=PHONE", name="Phone", kind="mtp", root="/run/phone",
                     uri="mtp://PHONE/")
check("a new device is recorded", oyarsa.remember_device(dev_cfg, dev1) is True)
check("recording it again changes nothing", oyarsa.remember_device(dev_cfg, dev1) is False)
check("the record has id, name, kind and root",
      dev_cfg["device_registry"][0] ==
      {"id": "mass:/stick", "name": "Stick", "kind": "mass", "root": "/media/stick",
       "uri": ""}, dev_cfg["device_registry"])
oyarsa.remember_device(dev_cfg, dev2)
oyarsa.save_config(dev_cfg)
reloaded = oyarsa.load_config()
check("remembered devices survive a restart",
      [r["id"] for r in reloaded["device_registry"]] == ["mass:/stick", "mtp:host=PHONE"],
      reloaded["device_registry"])

dev_root = os.path.join(HOME, "stick")
os.makedirs(os.path.join(dev_root, "Music"), exist_ok=True)
live_stick = oyarsa.Device(id="mass:/stick", name="Stick", kind="mass", root=dev_root)
dev_tab = oyarsa.DevicesTab(w.player, reloaded, oyarsa.Library(db_file))
dev_tab.set_devices([live_stick])
app.processEvents()
rows = dev_tab._device_rows()
check("a plugged-in device is connected and an absent one is still listed",
      [(r["id"], r["connected"]) for r in rows] ==
      [("mass:/stick", True), ("mtp:host=PHONE", False)],
      [(r["id"], r["connected"]) for r in rows])
reloaded["device_names"] = {"mtp:host=PHONE": "Walkman"}
dev_tab._render_devices()
check("a nickname is used for a device that is not here",
      [r["name"] for r in dev_tab._device_rows()] == ["Stick", "Walkman"],
      [r["name"] for r in dev_tab._device_rows()])
dev_tab.set_devices([])
check("unplugging keeps both rows, now marked absent",
      all(not r["connected"] for r in dev_tab._device_rows())
      and len(dev_tab._device_rows()) == 2, dev_tab._device_rows())

index = next(i for i, r in enumerate(dev_tab._device_rows()) if r["id"] == "mtp:host=PHONE")
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
dev_tab._remove_device(index)
QMessageBox.question = real_question
check("removing a device hides it and remembers the removal",
      "mtp:host=PHONE" in reloaded["removed_devices"]
      and [r["id"] for r in dev_tab._device_rows()] == ["mass:/stick"],
      (reloaded["removed_devices"], [r["id"] for r in dev_tab._device_rows()]))
reloaded["removed_devices"].pop("mtp:host=PHONE", None)
oyarsa.save_config(reloaded)
dev_tab.refresh_list()
check("restoring it brings the row back with its name",
      [r["id"] for r in dev_tab._device_rows()] == ["mass:/stick", "mtp:host=PHONE"],
      [r["id"] for r in dev_tab._device_rows()])

presets = [oyarsa.DevicePreset(name="Stick sync", device_id="mass:/stick", source=MUSIC,
                               target="Music", mode="mirror", method="hash"),
           oyarsa.DevicePreset(name="Walkman sync", device_id="mtp:host=PHONE",
                               source=ALBUM_A, target="Music/Walkman", mode="add",
                               method="bytes", filesystem="exfat")]
oyarsa.save_presets(presets)
loaded_presets = oyarsa.load_presets()
check("presets keep their saved ids for compatibility",
      [(p.name, p.device_id) for p in loaded_presets] ==
      [("Stick sync", "mass:/stick"), ("Walkman sync", "mtp:host=PHONE")],
      [(p.name, p.device_id) for p in loaded_presets])
check("presets are shared, not filtered by device",
      len(oyarsa.load_presets()) == 2, oyarsa.load_presets())
check("a preset keeps its method and filesystem",
      loaded_presets[1].method == "bytes" and loaded_presets[1].filesystem == "exfat",
      (loaded_presets[1].method, loaded_presets[1].filesystem))
profile = oyarsa.Profile(name="temp", device_id="mtp:host=PHONE")
loaded_presets[1].apply_to(profile)
check("choosing a preset loads it into the profile",
      (profile.source, profile.target, profile.mode, profile.method, profile.filesystem,
       profile.sources) == (ALBUM_A, "Music/Walkman", "add", "bytes", "exfat", [ALBUM_A]),
      (profile.source, profile.target, profile.mode, profile.method, profile.filesystem,
       profile.sources))
check("presets are not lost when the device registry is",
      ("device_registry" not in fresh_config() and len(oyarsa.load_presets()) == 2))

# the Syncing tab shows every preset, whichever device the profile targets
w.sync_tab.presets = oyarsa.load_presets()
w.sync_tab.profiles = [oyarsa.Profile(name="Shared", device_id="mass:/stick", source=MUSIC)]
w.sync_tab._reload_list()
check("the Syncing tab lists presets saved for another device",
      w.sync_tab.preset.count() == 3, w.sync_tab.preset.count())
check("a profile can save a shared preset even when it has no device",
      w.sync_tab.preset_save.isEnabled())
w.sync_tab._fill_presets(loaded_presets[1].id)
check("a shared preset can be chosen from the list",
      w.sync_tab.preset.currentData() == loaded_presets[1].id,
      w.sync_tab.preset.currentData())
w.sync_tab.preset.setCurrentIndex(0)
w.sync_tab.preset.setCurrentIndex(w.sync_tab.preset.findData(loaded_presets[1].id))
check("the chosen preset is saved on the profile",
      w.sync_tab.current().preset_id == loaded_presets[1].id,
      getattr(w.sync_tab.current(), "preset_id", ""))
oyarsa.save_profiles(w.sync_tab.profiles)
restored_preset_profiles = oyarsa.load_profiles()
check("the chosen preset id survives a profile reload",
      restored_preset_profiles[0].preset_id == loaded_presets[1].id,
      restored_preset_profiles[0].preset_id)
w.sync_tab.profiles = restored_preset_profiles
w.sync_tab._reload_list()
check("the preset is selected again after a restart",
      w.sync_tab.preset.currentData() == loaded_presets[1].id,
      w.sync_tab.preset.currentData())

# force-transcode controls the Bitrate row
bit_profile = oyarsa.Profile(name="Bits", source=MUSIC)
w.sync_tab.profiles = [bit_profile]
w.sync_tab._reload_list()
check("Bitrate is hidden when Force transcode is off",
      w.sync_tab.transcode_bitrate.isHidden() and w.sync_tab.bitrate_label.isHidden())
codec_index = next(i for i in range(w.sync_tab.transcode.count())
                   if w.sync_tab.transcode.itemData(i))
w.sync_tab.transcode.setCurrentIndex(codec_index)
check("Bitrate appears when a transcode codec is chosen",
      not w.sync_tab.transcode_bitrate.isHidden()
      and w.sync_tab.transcode_bitrate.isEnabled())
w.sync_tab.transcode.setCurrentIndex(0)
check("Bitrate disappears again when transcode is turned off",
      w.sync_tab.transcode_bitrate.isHidden() and w.sync_tab.bitrate_label.isHidden())

# a profile can hold several source folders
w.sync_tab.sources_list.clear()
w.sync_tab.sources_list.addItem(MUSIC)
w.sync_tab.sources_list.addItem(ALBUM_B)
w.sync_tab._store()
check("a profile keeps every folder added to it",
      w.sync_tab.current().sources == [MUSIC, ALBUM_B]
      and w.sync_tab.current().source == MUSIC, w.sync_tab.current().sources)
w.sync_tab.selection_mode.setCurrentIndex(
    max(w.sync_tab.selection_mode.findData("selected"), 0))
check("choosing Selected items hides the folder list and its label",
      w.sync_tab.source_box.isHidden() and w.sync_tab.source_label.isHidden()
      and not w.sync_tab.select_btn.isHidden())
w.sync_tab.selection_mode.setCurrentIndex(
    max(w.sync_tab.selection_mode.findData("folders"), 0))
check("folder mode shows the source folder row again",
      not w.sync_tab.source_box.isHidden() and not w.sync_tab.source_label.isHidden())

check("new sync profiles start with Choose items, not whole folders",
      oyarsa.Profile().selection_mode == "selected"
      and w.sync_tab.selection_mode.itemData(0) == "selected"
      and w.sync_tab.selection_mode.itemData(1) == "folders",
      (oyarsa.Profile().selection_mode, w.sync_tab.selection_mode.itemData(0)))

section("sync engine")
src = os.path.join(HOME, "sync-src")
dst = os.path.join(HOME, "sync-dst")
os.makedirs(os.path.join(src, "Aphex Twin", "Selected Ambient Works"))
shutil.copyfile(WAV1, os.path.join(src, "Aphex Twin", "Selected Ambient Works",
                                   "01 - Alpha.wav"))
shutil.copyfile(WAV2, os.path.join(src, "Aphex Twin", "Selected Ambient Works",
                                   "02 - Beta.wav"))
os.makedirs(dst)
sync_profile = oyarsa.Profile(name="Stick", device_id=f"folder:{dst}", source=src,
                              target="Music", selection_mode="folders")
backend = oyarsa.LocalFolderBackend(dst)
plan = oyarsa.compare(sync_profile, backend)
check("the first compare plans both files as new",
      sorted(a.kind for a in plan) == ["new", "new"], [(a.kind, a.rel) for a in plan])
check("execute copies them without errors", oyarsa.execute(sync_profile, backend, plan) == 0)
mirrored = os.path.join(dst, "Music", "Artists", "Aphex Twin", "Selected Ambient Works",
                        "01 - Alpha.wav")
check("the copied file is equal", os.path.exists(mirrored)
      and oyarsa.files_equal(os.path.join(src, "Aphex Twin", "Selected Ambient Works",
                                          "01 - Alpha.wav"), lambda: open(mirrored, "rb")))
check("a second compare finds everything equal",
      [a.kind for a in oyarsa.compare(sync_profile, backend)] == ["equal", "equal"],
      [a.kind for a in oyarsa.compare(sync_profile, backend)])
with open(mirrored, "r+b") as f:
    f.seek(-1, os.SEEK_END)
    last = f.read(1)
    f.seek(-1, os.SEEK_END)
    f.write(bytes([last[0] ^ 1]))
changed = [a for a in oyarsa.compare(sync_profile, backend) if a.kind == "changed"]
check("a one-bit change at the same size is caught", len(changed) == 1, changed)
oyarsa.execute(sync_profile, backend, oyarsa.compare(sync_profile, backend))
check("the changed file is repaired", oyarsa.files_equal(
    os.path.join(src, "Aphex Twin", "Selected Ambient Works", "01 - Alpha.wav"),
    lambda: open(mirrored, "rb")))
extra = os.path.join(dst, "Music", "Extra", "extra.mp3")
os.makedirs(os.path.dirname(extra), exist_ok=True)
shutil.copyfile(MP3A, extra)
plan = oyarsa.compare(sync_profile, backend)
check("mirror notices a file the library does not have",
      any(a.kind in ("extra", "delete") for a in plan), [(a.kind, a.rel) for a in plan])
oyarsa.execute(sync_profile, backend, plan)
check("mirror removes the extra file", not os.path.exists(extra))

# Sync by folder: a renamed file is adopted by content, so nothing is deleted and
# the device keeps one copy. Only a chosen-item profile sends the new name.
folder_src = os.path.join(HOME, "folder-rename-src")
folder_dst = os.path.join(HOME, "folder-rename-dst")
os.makedirs(os.path.join(folder_src, "Book"))
os.makedirs(folder_dst)
folder_old = os.path.join(folder_src, "Book", "Chapter 1.wav")
shutil.copyfile(WAV1, folder_old)
folder_profile = oyarsa.Profile(
    name="Folder rename", device_id=f"folder:{folder_dst}", source=folder_src,
    sources=[folder_src], target="Music", method="hash", mode="mirror",
    selection_mode="folders")
folder_backend = oyarsa.LocalFolderBackend(folder_dst)
oyarsa.execute(folder_profile, folder_backend,
                oyarsa.compare(folder_profile, folder_backend))
folder_new = os.path.join(folder_src, "Book", "Chapter 1 Renamed.wav")
os.rename(folder_old, folder_new)
folder_plan = oyarsa.compare(folder_profile, folder_backend)
check("sync by folder keeps a renamed file's copy instead of deleting it",
      not any(a.kind == "delete" for a in folder_plan)
      and [(a.kind, a.dev) for a in folder_plan]
      == [("equal", "Artists/Book/Chapter 1.wav")],
      [(a.kind, a.rel, a.dev) for a in folder_plan])
check("sync by folder does not write a second copy for the new name",
      "Chapter 1 Renamed.wav" not in " ".join(str(a.dev or "") for a in folder_plan))

hash_dst = os.path.join(HOME, "hash-dst")
os.makedirs(hash_dst)
hash_profile = oyarsa.Profile(name="Hash", device_id=f"folder:{hash_dst}", source=src,
                              target="Music", method="hash", selection_mode="folders")
hash_backend = oyarsa.LocalFolderBackend(hash_dst)
oyarsa.execute(hash_profile, hash_backend, oyarsa.compare(hash_profile, hash_backend))
restore = os.path.join(hash_dst, "Music", "Artists", "Aphex Twin", "Selected Ambient Works",
                       "02 - Beta.wav")
os.remove(restore)
oyarsa.execute(hash_profile, hash_backend, oyarsa.compare(hash_profile, hash_backend))
check("hash sync restores a file deleted from the device", os.path.exists(restore))
oyarsa.save_profiles([hash_profile])
check("sync profiles survive a restart",
      oyarsa.load_profiles()[0].name == "Hash"
      and oyarsa.load_profiles()[0].method == "hash")
check("device file names drop FAT32-reserved characters",
      oyarsa.device_rel("A/VAMPIRE - DECO*27.m4a") == "A/VAMPIRE - DECO27.m4a",
      oyarsa.device_rel("A/VAMPIRE - DECO*27.m4a"))

src2_root = os.path.join(HOME, "sync-src2")
src2 = os.path.join(src2_root, "Second")
os.makedirs(src2)
shutil.copyfile(FLAC1, os.path.join(src2, "01 - Second.flac"))
multi_dst = os.path.join(HOME, "multi-dst")
os.makedirs(multi_dst)
multi_profile = oyarsa.Profile(name="Multi", device_id=f"folder:{multi_dst}", source=src,
                               sources=[src, src2_root], target="Music",
                               selection_mode="folders")
multi_backend = oyarsa.LocalFolderBackend(multi_dst)
multi_plan = oyarsa.compare(multi_profile, multi_backend)
check("both sync folders are planned together",
      sorted((a.kind, a.rel) for a in multi_plan) ==
      [("new", "Artists/Aphex Twin/Selected Ambient Works/01 - Alpha.wav"),
       ("new", "Artists/Aphex Twin/Selected Ambient Works/02 - Beta.wav"),
       ("new", "Artists/Second/01 - Second.flac")],
      [(a.kind, a.rel) for a in multi_plan])
oyarsa.execute(multi_profile, multi_backend, multi_plan)
check("both source folders reach the device",
      os.path.exists(os.path.join(multi_dst, "Music", "Artists", "Second",
                                  "01 - Second.flac"))
      and os.path.exists(os.path.join(multi_dst, "Music", "Artists", "Aphex Twin",
                                      "Selected Ambient Works", "01 - Alpha.wav")))

sel_dst = os.path.join(HOME, "selected-dst")
os.makedirs(sel_dst)
selected_rel = "Artists/Aphex Twin/Selected Ambient Works/01 - Alpha.wav"
sel_profile = oyarsa.Profile(
    name="Selected", device_id=f"folder:{sel_dst}", source=src, sources=[src],
    target="Music", mode="mirror", selection_mode="selected",
    selection=[{"path": WAV1, "rel": selected_rel}])
sel_backend = oyarsa.LocalFolderBackend(sel_dst)
sel_plan = oyarsa.compare(sel_profile, sel_backend)
check("selected mode plans only the chosen item",
      [(a.kind, a.rel) for a in sel_plan] == [("new", selected_rel)],
      [(a.kind, a.rel) for a in sel_plan])
oyarsa.execute(sel_profile, sel_backend, sel_plan)
check("only the chosen item is copied",
      os.path.exists(os.path.join(sel_dst, "Music", selected_rel))
      and not os.path.exists(os.path.join(sel_dst, "Music", "Artists", "Aphex Twin",
                                          "Selected Ambient Works", "02 - Beta.wav")))
sel_extra = os.path.join(sel_dst, "Music", "Other", "keep.mp3")
os.makedirs(os.path.dirname(sel_extra), exist_ok=True)
shutil.copyfile(MP3A, sel_extra)
sel_plan = oyarsa.compare(sel_profile, sel_backend)
check("selected Mirror removes an extra it never synced",
      any(a.kind == "delete" and a.rel == "Other/keep.mp3" for a in sel_plan),
      [(a.kind, a.rel) for a in sel_plan])
oyarsa.execute(sel_profile, sel_backend, sel_plan)
check("the extra is gone after a Mirror sync", not os.path.exists(sel_extra))

# A copy this profile synced before and has now unticked is removed by Mirror only.
beta_rel = "Artists/Aphex Twin/Selected Ambient Works/02 - Beta.wav"
both_profile = oyarsa.Profile(
    name="Selected both", device_id=f"folder:{sel_dst}", source=src, sources=[src],
    target="Music", mode="mirror", selection_mode="selected",
    selection=[{"path": WAV1, "rel": selected_rel}, {"path": WAV2, "rel": beta_rel}])
both_plan = oyarsa.compare(both_profile, sel_backend)
check("a second ticked item is planned as new",
      sorted((a.kind, a.rel) for a in both_plan) ==
      [("equal", selected_rel), ("new", beta_rel)],
      [(a.kind, a.rel) for a in both_plan])
oyarsa.execute(both_profile, sel_backend, both_plan)
both_profile.selection = [{"path": WAV1, "rel": selected_rel}]
both_profile.mode = "update"
update_plan = oyarsa.compare(both_profile, sel_backend)
check("update plans no deletion for an item that is no longer selected",
      not any(a.kind == "delete" for a in update_plan),
      [(a.kind, a.rel) for a in update_plan])
oyarsa.execute(both_profile, sel_backend, update_plan)
check("update leaves the unselected copy on the device",
      os.path.exists(os.path.join(sel_dst, "Music", beta_rel)))
both_profile.mode = "mirror"
untick_plan = oyarsa.compare(both_profile, sel_backend)
check("mirror plans to delete the item that is no longer selected",
      sorted((a.kind, a.rel) for a in untick_plan) ==
      [("delete", beta_rel), ("equal", selected_rel)],
      [(a.kind, a.rel) for a in untick_plan])
oyarsa.execute(both_profile, sel_backend, untick_plan)
check("the unselected copy is removed and the other one stays",
      not os.path.exists(os.path.join(sel_dst, "Music", beta_rel))
      and os.path.exists(os.path.join(sel_dst, "Music", selected_rel)))
check("the extra the profile never wrote stays gone", not os.path.exists(sel_extra))

# The same rule for Fast hash.
sel_hash_dst = os.path.join(HOME, "selected-hash-dst")
os.makedirs(sel_hash_dst)
sel_hash_profile = oyarsa.Profile(
    name="Selected hash", device_id=f"folder:{sel_hash_dst}", source=src, sources=[src],
    target="Music", method="hash", mode="mirror", selection_mode="selected",
    selection=[{"path": WAV1, "rel": selected_rel}, {"path": WAV2, "rel": beta_rel}])
sel_hash_backend = oyarsa.LocalFolderBackend(sel_hash_dst)
oyarsa.execute(sel_hash_profile, sel_hash_backend,
               oyarsa.compare(sel_hash_profile, sel_hash_backend))
hash_extra = os.path.join(sel_hash_dst, "Music", "Other", "keep.mp3")
os.makedirs(os.path.dirname(hash_extra), exist_ok=True)
shutil.copyfile(MP3A, hash_extra)
sel_hash_profile.selection = [{"path": WAV1, "rel": selected_rel}]
hash_untick = oyarsa.compare(sel_hash_profile, sel_hash_backend)
check("hash mirror plans to delete the unselected item and the extra",
      sorted((a.kind, a.rel) for a in hash_untick) ==
      [("delete", beta_rel), ("delete", "Other/keep.mp3"), ("equal", selected_rel)],
      [(a.kind, a.rel) for a in hash_untick])
oyarsa.execute(sel_hash_profile, sel_hash_backend, hash_untick)
check("hash mirror removes the unselected copy and keeps the other",
      not os.path.exists(os.path.join(sel_hash_dst, "Music", beta_rel))
      and os.path.exists(os.path.join(sel_hash_dst, "Music", selected_rel)))
check("hash mirror removes the extra it never synced", not os.path.exists(hash_extra))

# A chosen file renamed outside the app keeps its place when this profile's own
# recorded hash names one new file of the same size in the same folder. The device
# plan stays a delete of the old copy and a copy of the new name: MTP has no rename.
section("renamed files outside the app")
adopt_src = os.path.join(HOME, "adopt-src")
adopt_dst = os.path.join(HOME, "adopt-dst")
adopt_dir = os.path.join(adopt_src, "Books", "Adopt")
os.makedirs(adopt_dir)
os.makedirs(adopt_dst)
adopt_old = os.path.join(adopt_dir, "01 - Chapter 01.wav")
adopt_keep = os.path.join(adopt_dir, "02 - Chapter 02.mp3")
shutil.copyfile(WAV1, adopt_old)
shutil.copyfile(MP3A, adopt_keep)
adopt_rel = "Books/Adopt/01 - Chapter 01.wav"
adopt_keep_rel = "Books/Adopt/02 - Chapter 02.mp3"
adopt_profile = oyarsa.Profile(
    name="Adopt", device_id=f"folder:{adopt_dst}", source=adopt_src, sources=[adopt_src],
    target="Music", method="hash", mode="mirror", selection_mode="selected",
    selection=[{"path": adopt_old, "rel": adopt_rel, "kind": "audiobook"},
               {"path": adopt_keep, "rel": adopt_keep_rel, "kind": "audiobook"}])
adopt_backend = oyarsa.LocalFolderBackend(adopt_dst)
oyarsa.execute(adopt_profile, adopt_backend,
                oyarsa.compare(adopt_profile, adopt_backend))
adopt_new = os.path.join(adopt_dir, "01 - Chapter 01 (2).wav")
os.rename(adopt_old, adopt_new)
previous_profiles = w.sync_tab.profiles
w.sync_tab.profiles = [adopt_profile]
w.sync_tab.log.clear()
following = w.sync_tab._adopt_renamed(adopt_profile)
check("a file renamed outside the app is followed by its chosen item",
      following == 1 and adopt_profile.selection[0]["path"] == adopt_new
      and adopt_profile.selection[0]["rel"] == "Books/Adopt/01 - Chapter 01 (2).wav"
      and adopt_profile.selection[0]["kind"] == "audiobook",
      (following, adopt_profile.selection[0]))
check("the adoption says so in the log",
      "Renamed on the PC: 1 file follows the new name" in w.sync_tab.log.toPlainText(),
      w.sync_tab.log.toPlainText())
check("the chosen item follows the new name in the saved profile",
      oyarsa.load_profiles()[0].selection[0]["path"] == adopt_new,
      oyarsa.load_profiles()[0].selection[0])
adopt_plan = oyarsa.compare(adopt_profile, adopt_backend)
check("the device plan deletes the old copy and copies the new name",
      sorted((a.kind, a.rel) for a in adopt_plan) ==
      [("delete", "Audiobooks/" + adopt_rel),
       ("equal", "Audiobooks/" + adopt_keep_rel),
       ("new", "Audiobooks/Books/Adopt/01 - Chapter 01 (2).wav")],
      [(a.kind, a.rel) for a in adopt_plan])
check("a second run adopts nothing more", w.sync_tab._adopt_renamed(adopt_profile) == 0)

# Two identical files are not a rename: no adoption, and Mirror still warns.
same_src = os.path.join(HOME, "same-src")
same_dst = os.path.join(HOME, "same-dst")
same_dir = os.path.join(same_src, "Same")
os.makedirs(same_dir)
os.makedirs(same_dst)
same_old = os.path.join(same_dir, "Chapter 1.wav")
shutil.copyfile(WAV1, same_old)
shutil.copyfile(WAV1, os.path.join(same_dir, "Copy A.wav"))
shutil.copyfile(WAV1, os.path.join(same_dir, "Copy B.wav"))
same_profile = oyarsa.Profile(
    name="Same", device_id=f"folder:{same_dst}", source=same_src, sources=[same_src],
    target="Music", method="hash", mode="mirror", selection_mode="selected",
    selection=[{"path": same_old, "rel": "Same/Chapter 1.wav", "kind": "audiobook"}])
same_backend = oyarsa.LocalFolderBackend(same_dst)
oyarsa.execute(same_profile, same_backend,
                oyarsa.compare(same_profile, same_backend))
os.remove(same_old)
w.sync_tab.profiles = [same_profile]
w.sync_tab.log.clear()
check("two identical files are not guessed between",
      w.sync_tab._adopt_renamed(same_profile) == 0
      and same_profile.selection[0]["path"] == same_old,
      (same_profile.selection[0],))
check("the ambiguous file stays in the Mirror warning",
      oyarsa.missing_selection_paths(same_profile) == [(same_old, "Same/Chapter 1.wav")],
      oyarsa.missing_selection_paths(same_profile))

# A booked folder renamed with its files is still the same chosen item.
move_src = os.path.join(HOME, "move-src")
move_dst = os.path.join(HOME, "move-dst")
os.makedirs(os.path.join(move_src, "Old Book"))
os.makedirs(move_dst)
move_old = os.path.join(move_src, "Old Book", "Chapter 1.wav")
shutil.copyfile(WAV1, move_old)
move_profile = oyarsa.Profile(
    name="Move", device_id=f"folder:{move_dst}", source=move_src, sources=[move_src],
    target="Music", method="hash", mode="mirror", selection_mode="selected",
    selection=[{"path": move_old, "rel": "Old Book/Chapter 1.wav",
                "kind": "audiobook"}])
move_backend = oyarsa.LocalFolderBackend(move_dst)
oyarsa.execute(move_profile, move_backend,
                oyarsa.compare(move_profile, move_backend))
os.makedirs(os.path.join(move_src, "New Book"))
move_new = os.path.join(move_src, "New Book", "Chapter 1.wav")
os.rename(move_old, move_new)
w.sync_tab.profiles = [move_profile]
w.sync_tab.log.clear()
check("a renamed book folder is followed by its chosen item",
      w.sync_tab._adopt_renamed(move_profile) == 1
      and move_profile.selection[0]["path"] == move_new
      and move_profile.selection[0]["rel"] == "New Book/Chapter 1.wav",
      move_profile.selection[0])
check("the followed name is cached under its routed path",
      "Audiobooks/New Book/Chapter 1.wav" in oyarsa.HashStore(move_profile).records
      and "New Book/Chapter 1.wav" not in oyarsa.HashStore(move_profile).records,
      list(oyarsa.HashStore(move_profile).records))

# A name that differs only in case is a real rename on the PC.
case_src = os.path.join(HOME, "case-src")
case_dst = os.path.join(HOME, "case-dst")
os.makedirs(os.path.join(case_src, "Case"))
os.makedirs(case_dst)
case_old = os.path.join(case_src, "Case", "Chapter 1.wav")
shutil.copyfile(WAV2, case_old)
case_profile = oyarsa.Profile(
    name="Case", device_id=f"folder:{case_dst}", source=case_src, sources=[case_src],
    target="Music", method="hash", mode="mirror", selection_mode="selected",
    selection=[{"path": case_old, "rel": "Case/Chapter 1.wav", "kind": "audiobook"}])
case_backend = oyarsa.LocalFolderBackend(case_dst)
oyarsa.execute(case_profile, case_backend,
                oyarsa.compare(case_profile, case_backend))
case_new = os.path.join(case_src, "Case", "Chapter 1.WAV")
os.rename(case_old, case_new)
w.sync_tab.profiles = [case_profile]
w.sync_tab.log.clear()
check("a case-only rename is followed",
      w.sync_tab._adopt_renamed(case_profile) == 1
      and case_profile.selection[0]["path"] == case_new
      and case_profile.selection[0]["rel"] == "Case/Chapter 1.WAV",
      case_profile.selection[0])

# A chosen file whose hash record an old bad Mirror removed still follows the exact
# name an app rename leaves: the layout name or a " (2)" unique_path suffix.
lost_src = os.path.join(HOME, "lost-src")
lost_dir = os.path.join(lost_src, "Lost")
os.makedirs(lost_dir)
shutil.copyfile(WAV1, os.path.join(lost_dir, "Chapter 1.wav"))
shutil.copyfile(WAV2, os.path.join(lost_dir, "02 - Chapter 2 (2).wav"))
lost_profile = oyarsa.Profile(
    name="Lost", device_id="folder:" + os.path.join(HOME, "lost-dst"),
    source=lost_src, sources=[lost_src], target="Music", method="hash",
    mode="mirror", selection_mode="selected",
    selection=[{"path": os.path.join(lost_dir, "01 - Chapter 1.wav"),
                "rel": "Lost/01 - Chapter 1.wav", "kind": "audiobook"},
               {"path": os.path.join(lost_dir, "02 - Chapter 2.wav"),
                "rel": "Lost/02 - Chapter 2.wav", "kind": "audiobook"}])
w.sync_tab.profiles = [lost_profile]
w.sync_tab.log.clear()
check("chosen files with no hash record follow the names an app rename left",
      w.sync_tab._adopt_renamed(lost_profile) == 2
      and lost_profile.selection[0]["rel"] == "Lost/Chapter 1.wav"
      and lost_profile.selection[1]["rel"] == "Lost/02 - Chapter 2 (2).wav",
      lost_profile.selection)
check("the name repair is said in the log",
      "Renamed on the PC: 2 files follow the new name" in w.sync_tab.log.toPlainText(),
      w.sync_tab.log.toPlainText())
w.sync_tab.profiles = previous_profiles
oyarsa.save_profiles(previous_profiles)
w.sync_tab._reload_list()

# Copy to device adds the files to the profile that owns the device, instead of
# copying them where the next Mirror sync would delete them as unclaimed files.
section("copy to device ticks chosen items")
ctd_root = os.path.join(HOME, "ctd-dev")
os.makedirs(ctd_root)
ctd_device = oyarsa.Device(id=f"mass:{ctd_root}", name="CTD Stick", kind="mass",
                            root=ctd_root)
ctd_cfg = fresh_config(library_folders=[MUSIC], audiobook_folders=[AB])
ctd_paths = [WAV1, AB_CH1]
ctd_entries = oyarsa.copy_sync_entries(ctd_paths, ctd_cfg)
check("copy to device builds the same entries the picker stores",
      [(e["kind"], e["rel"]) for e in ctd_entries] ==
      [("music", "Aphex Twin/Selected Ambient Works/01 - Alpha.wav"),
       ("audiobook", "Dune/Chapter 01.m4b")], ctd_entries)
ctd_profile = oyarsa.Profile(
    name="CTD profile", device_id=ctd_device.id, target="Music",
    selection_mode="selected", selection=[{"path": WAV2, "rel": "keep.wav"}],
    transcode="opus", transcode_mode="vbr", transcode_quality=92)
check("copy to device ticks the files and keeps the old choice",
      len(oyarsa.add_selection_entries(ctd_profile, ctd_entries)) == 2
      and [e["path"] for e in ctd_profile.selection] == [WAV2, WAV1, AB_CH1],
      ctd_profile.selection)
check("copy to device does not tick the same file twice",
      oyarsa.add_selection_entries(ctd_profile, ctd_entries) == [])
ctd_dlg = oyarsa.CopyToDeviceDialog([ctd_device], ctd_cfg, ctd_paths,
                                     ctd_device.id, [ctd_profile])
check("copy to device has no transcode or folder controls",
      not any(hasattr(ctd_dlg, name)
              for name in ("force", "codec", "bitrate", "layout_mode", "folder")))
check("copy to device shows the profile and what it will do",
      ctd_dlg.chosen_profile() is ctd_profile
      and ctd_dlg.go.text() == "Copy"
      and ctd_dlg.transcode_note.text() == "Will be transcoded to Opus 92 kbps."
      and "below Music" in ctd_dlg.place_note.text(),
      (ctd_dlg.transcode_note.text(), ctd_dlg.place_note.text()))
# The note follows the preset: no transcode copies as is, any codec names itself.
plain_preset = oyarsa.DevicePreset(name="Plain")
plain_profile = oyarsa.Profile(name="Plain", device_id=ctd_device.id,
                               selection_mode="selected")
plain_preset.apply_to(plain_profile)
plain_profile.preset_id = plain_preset.id
plain_dlg = oyarsa.CopyToDeviceDialog([ctd_device], ctd_cfg, ctd_paths,
                                       ctd_device.id, [plain_profile])
check("a preset without a transcode says the files are copied as is",
      plain_dlg.transcode_note.text() == "Will be copied as is.",
      plain_dlg.transcode_note.text())
mp3_preset = oyarsa.DevicePreset(name="MP3 192", transcode="mp3",
                                  transcode_mode="cbr", transcode_quality=192)
mp3_profile = oyarsa.Profile(name="MP3", device_id=ctd_device.id,
                              selection_mode="selected")
mp3_preset.apply_to(mp3_profile)
mp3_profile.preset_id = mp3_preset.id
mp3_dlg = oyarsa.CopyToDeviceDialog([ctd_device], ctd_cfg, ctd_paths,
                                     ctd_device.id, [mp3_profile])
check("a preset with MP3 says the files are transcoded to MP3",
      mp3_dlg.transcode_note.text() == "Will be transcoded to MP3 192 kbps (CBR).",
      mp3_dlg.transcode_note.text())
aac_preset = oyarsa.DevicePreset(name="AAC 256", transcode="m4a",
                                  transcode_mode="cbr", transcode_quality=256)
aac_profile = oyarsa.Profile(name="AAC", device_id=ctd_device.id,
                              selection_mode="selected")
aac_preset.apply_to(aac_profile)
aac_profile.preset_id = aac_preset.id
aac_dlg = oyarsa.CopyToDeviceDialog([ctd_device], ctd_cfg, ctd_paths,
                                     ctd_device.id, [aac_profile])
check("a preset with AAC says the files are transcoded to AAC",
      aac_dlg.transcode_note.text() == "Will be transcoded to AAC 256 kbps.",
      aac_dlg.transcode_note.text())
mp3_v0_preset = oyarsa.DevicePreset(name="MP3 V0", transcode="mp3",
                                    transcode_mode="vbr", transcode_quality=0)
mp3_v0_profile = oyarsa.Profile(name="MP3 V0", device_id=ctd_device.id,
                                 selection_mode="selected")
mp3_v0_preset.apply_to(mp3_v0_profile)
mp3_v0_profile.preset_id = mp3_v0_preset.id
mp3_v0_dlg = oyarsa.CopyToDeviceDialog([ctd_device], ctd_cfg, ctd_paths,
                                        ctd_device.id, [mp3_v0_profile])
check("the note keeps the preset's own VBR bitrate",
      mp3_v0_dlg.transcode_note.text()
      == "Will be transcoded to MP3 V0 \u2014 about 245 kbps (VBR).",
      mp3_v0_dlg.transcode_note.text())
plain_dlg.close()
mp3_dlg.close()
aac_dlg.close()
mp3_v0_dlg.close()
ctd_empty = oyarsa.CopyToDeviceDialog([ctd_device], ctd_cfg, ctd_paths,
                                       ctd_device.id, [])
check("a device with no chosen-items profile asks to create one",
      ctd_empty.chosen_profile() is None
      and ctd_empty.go.text() == "Yes"
      and ctd_empty.intro_text() ==
      "This device doesn't have a sync by items profile. Would you like to create one?",
      (ctd_empty.go.text(), ctd_empty.intro_text()))
check("the second question names the device and the Finish button",
      ctd_empty.setup_text() ==
      "You are about to be taken to a new window to set up a sync by items profile "
      "for CTD Stick device. Once you are done, click \"Finish\" on the bottom right. "
      "Proceed?",
      ctd_empty.setup_text())
confirm = oyarsa.ProfileSetupConfirm("Proceed?", None)
confirm_row = confirm.layout().itemAt(1).layout()
check("the small question puts Cancel before Yes",
      confirm.cancel.text() == "Cancel" and confirm.yes.text() == "Yes"
      and confirm_row.itemAt(1).widget() is confirm.cancel
      and confirm_row.itemAt(2).widget() is confirm.yes,
      (confirm.cancel.text(), confirm.yes.text()))
confirm.close()
ctd_empty.ask_setup = lambda: True
ctd_requests = []
ctd_empty.create_requested.connect(lambda: ctd_requests.append(True))
ctd_empty._request_create()
check("Yes asks for the setup window", ctd_requests == [True], ctd_requests)
ctd_empty.show()
ctd_cancel = oyarsa.CopyToDeviceDialog([ctd_device], ctd_cfg, ctd_paths,
                                        ctd_device.id, [])
ctd_cancel.ask_setup = lambda: False
ctd_cancel._request_create()
check("Cancel on the setup question closes the copy window",
      ctd_cancel.result() == QDialog.DialogCode.Rejected,
      ctd_cancel.result())
ctd_cancel.close()
saved_sync_profiles = list(w.sync_tab.profiles)
w.sync_tab.devices = [ctd_device]
ctd_new = w.sync_tab.create_profile_with(ctd_device.id, ctd_entries,
                                         reset_plan=False)
check("the new profile is on the correct device with the files ticked",
      ctd_new is not None and ctd_new.device_id == ctd_device.id
      and ctd_new.selection_mode == "selected"
      and [os.path.basename(e["path"]) for e in ctd_new.selection]
      == ["01 - Alpha.wav", "Chapter 01.m4b"]
      and w.sync_tab.current() is ctd_new, ctd_new)
check("the new profile is saved and ready in Sync",
      any(p.id == ctd_new.id and len(p.selection) == 2
          for p in oyarsa.load_profiles()),
      [(p.name, p.device_id, len(p.selection)) for p in oyarsa.load_profiles()])
ghost = w.sync_tab.new_profile("mass:/ghost")
check("a profile keeps the device it was asked for",
      ghost is not None and ghost.device_id == "mass:/ghost",
      (ghost.name, ghost.device_id) if ghost else None)

# A device with no chosen-items profile asks first. Yes opens the Sync tab in its
# own window, with a Finish button at the bottom right. Finish gives the tab back
# and the copy window shows Copy; the copy itself waits for that button.
setup_seen = []
real_setup_exec = oyarsa.ProfileSetupWindow.exec


def _finish_setup(win):
    footer = win.box.itemAt(win.box.count() - 1).layout()
    setup_seen.append((win.finish.text(),
                       win.sync_tab is w.sync_tab,
                       w.tabs.indexOf(w.sync_tab) == -1,
                       footer is not None
                       and footer.itemAt(footer.count() - 1).widget() is win.finish,
                       win.devices_tab is w.devices_tab))
    return QDialog.DialogCode.Accepted


made_dialogs = []


class _CreateDialog(oyarsa.CopyToDeviceDialog):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        made_dialogs.append(self)

    def exec(self):
        self.ask_setup = lambda: True
        self._request_create()
        return QDialog.DialogCode.Rejected


oyarsa.ProfileSetupWindow.exec = _finish_setup
real_ctd_dialog = oyarsa.CopyToDeviceDialog
oyarsa.CopyToDeviceDialog = _CreateDialog
profiles_before_create = list(w.sync_tab.profiles)
devices_before_create = list(w.devices_tab.devices)
w.devices_tab.devices = [ctd_device]
w.tabs.setCurrentWidget(w.library_tab)
w.copy_to_device([WAV1, AB_CH1])
oyarsa.CopyToDeviceDialog = real_ctd_dialog
oyarsa.ProfileSetupWindow.exec = real_setup_exec
created = [p for p in w.sync_tab.profiles if p not in profiles_before_create]
check("a device with no profile opens a new Sync window and copies nothing",
      len(created) == 1 and created[0].device_id == ctd_device.id
      and w.sync_tab.current() is created[0]
      and w.tabs.currentWidget() is w.sync_tab
      and not w._ctd_workers,
      (len(created), w.tabs.currentWidget() is w.sync_tab, w._ctd_workers))
check("the setup window lends the Sync tab and puts Finish at the bottom right",
      len(setup_seen) == 1 and all(setup_seen[0]), setup_seen)
check("the Sync tab is back in the main window after Finish",
      w.tabs.indexOf(w.sync_tab) == w.tabs.count() - 1
      and w.tabs.count() == 6,
      (w.tabs.indexOf(w.sync_tab), w.tabs.count()))
check("after Finish the copy window shows Copy for the new profile",
      bool(made_dialogs) and made_dialogs[0].chosen_profile() is created[0]
      and made_dialogs[0].go.text() == "Copy"
      and "Would you like" not in made_dialogs[0].intro_text(),
      (made_dialogs[0].go.text() if made_dialogs else None,
       made_dialogs[0].chosen_profile() if made_dialogs else None))
check("the Sync tab counts the files it just ticked",
      w.sync_tab.selection_summary.text() == "2 items selected",
      w.sync_tab.selection_summary.text())
folder_only = oyarsa.Profile(name="Folders", device_id=ctd_device.id,
                             selection_mode="folders")
made_dialogs[0].set_profiles([folder_only], folder_only.id)
check("a profile that syncs folders leaves the question, not Copy",
      made_dialogs[0].chosen_profile() is None
      and made_dialogs[0].go.text() == "Yes",
      made_dialogs[0].go.text())
# Closing the setup window without Finish (X or Escape) abandons the new profile.
abort_root = os.path.join(HOME, "ctd-abort-dev")
os.makedirs(abort_root)
abort_device = oyarsa.Device(id=f"mass:{abort_root}", name="Abort Stick",
                              kind="mass", root=abort_root)
abort_dialogs = []


class _AbortDialog(oyarsa.CopyToDeviceDialog):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        abort_dialogs.append(self)

    def exec(self):
        self.ask_setup = lambda: True
        self._request_create()
        return QDialog.DialogCode.Rejected


profiles_before_abort = list(w.sync_tab.profiles)
sync_devices_before_abort = list(w.sync_tab.devices)
w.sync_tab.devices = list(sync_devices_before_abort) + [abort_device]
w.devices_tab.devices = [abort_device]
oyarsa.ProfileSetupWindow.exec = lambda _win: QDialog.DialogCode.Rejected
oyarsa.CopyToDeviceDialog = _AbortDialog
w.copy_to_device([WAV2])
oyarsa.CopyToDeviceDialog = real_ctd_dialog
oyarsa.ProfileSetupWindow.exec = real_setup_exec
w.sync_tab.devices = sync_devices_before_abort
w.devices_tab.devices = [ctd_device]
check("closing the setup window without Finish abandons the new profile",
      len(w.sync_tab.profiles) == len(profiles_before_abort)
      and bool(abort_dialogs) and abort_dialogs[0].chosen_device() is abort_device
      and abort_dialogs[0].chosen_profile() is None
      and abort_dialogs[0].go.text() == "Yes"
      and w.tabs.indexOf(w.sync_tab) == w.tabs.count() - 1
      and not w._ctd_workers,
      (len(w.sync_tab.profiles), len(profiles_before_abort),
       abort_dialogs[0].go.text() if abort_dialogs else None))
check("the new profile has the files ticked and is saved",
      bool(created) and [os.path.basename(e["path"]) for e in created[0].selection]
      == ["01 - Alpha.wav", "Chapter 01.m4b"]
      and any(p.id == created[0].id and len(p.selection) == 2
              for p in oyarsa.load_profiles()),
      [(p.name, len(p.selection)) for p in oyarsa.load_profiles()])
for made in made_dialogs + abort_dialogs:
    made.close()
w.sync_tab.profiles = saved_sync_profiles
oyarsa.save_profiles(saved_sync_profiles)
w.sync_tab._reload_list()
w.devices_tab.devices = devices_before_create
loose_pick = os.path.join(HOME, "loose-pick.wav")
shutil.copyfile(WAV1, loose_pick)
loose_dlg = oyarsa.SyncSelectionDialog(
    fresh_config(library_folders=[MUSIC], audiobook_folders=[AB]), library,
    [{"path": loose_pick, "rel": "loose-pick.wav", "kind": "music"}], None,
    select_all=False)
other_rows = [loose_dlg.tree.topLevelItem(i)
              for i in range(loose_dlg.tree.topLevelItemCount())
              if loose_dlg.tree.topLevelItem(i).text(0).startswith("Other (")]
check("a chosen file outside the library is visible in Choose items",
      len(other_rows) == 1 and other_rows[0].childCount() == 1
      and other_rows[0].child(0).checkState(0) == Qt.Checked
      and loose_dlg.entries() == [{"path": loose_pick, "rel": "loose-pick.wav",
                                   "kind": "music"}],
      loose_dlg.entries())
loose_dlg._select_none()
check("the file outside the library can be unticked", loose_dlg.entries() == [])
loose_dlg.close()
ctd_dlg.close()
ctd_empty.close()

# Copy to device does its own small sync: hash the picked files, check the device
# manifest, and copy only what the device lacks. No whole-tree compare.
section("copy to device syncs only the picked files")
ctd_sync_src = os.path.join(HOME, "ctd-sync-src")
ctd_sync_album = os.path.join(ctd_sync_src, "Test Album")
os.makedirs(ctd_sync_album)
ctd_sync_tracks = []
for n, source in enumerate((WAV1, WAV2, WAV1), 1):
    path = os.path.join(ctd_sync_album, f"0{n} - Track {n}.wav")
    shutil.copyfile(source, path)
    ctd_sync_tracks.append(path)
ctd_sync_cfg = fresh_config(library_folders=[ctd_sync_src], audiobook_folders=[])
ctd_sync_entries = oyarsa.copy_sync_entries(ctd_sync_tracks, ctd_sync_cfg)
ctd_sync_root = os.path.join(HOME, "ctd-sync-dev")
os.makedirs(ctd_sync_root)
ctd_sync_profile = oyarsa.Profile(
    name="CTD album", device_id=f"folder:{ctd_sync_root}", target="Music",
    source=ctd_sync_src, sources=[ctd_sync_src], selection_mode="selected",
    method="hash", mode="mirror", filesystem="exfat")
oyarsa.add_selection_entries(ctd_sync_profile, ctd_sync_entries)
ctd_sync_backend = oyarsa.LocalFolderBackend(ctd_sync_root)
ctd_dev_track = lambda n: os.path.join(
    ctd_sync_root, "Music", "Artists", "Test Album", f"0{n} - Track {n}.wav")
ctd_first = oyarsa.copy_to_device_sync(ctd_sync_profile, ctd_sync_backend,
                                        ctd_sync_entries)
check("copy to device copies the album through the sync engine",
      ctd_first["copied"] == 3 and ctd_first["already"] == []
      and all(os.path.isfile(ctd_dev_track(n)) for n in (1, 2, 3)), ctd_first)
os.remove(ctd_dev_track(2))
ctd_kept_mtime = os.path.getmtime(ctd_dev_track(1))
time.sleep(0.02)
ctd_second = oyarsa.copy_to_device_sync(ctd_sync_profile, ctd_sync_backend,
                                         ctd_sync_entries)
check("a partly present album gets only its missing track",
      ctd_second["copied"] == 1 and len(ctd_second["already"]) == 2
      and os.path.isfile(ctd_dev_track(2))
      and os.path.getmtime(ctd_dev_track(1)) == ctd_kept_mtime, ctd_second)
ctd_third = oyarsa.copy_to_device_sync(ctd_sync_profile, ctd_sync_backend,
                                        ctd_sync_entries)
check("a repeated copy to device copies nothing",
      ctd_third["copied"] == 0 and len(ctd_third["already"]) == 3, ctd_third)
ctd_manifest = oyarsa.DeviceManifest(ctd_sync_profile)
ctd_records = {n: ctd_manifest.get(
    f"Music/Artists/Test Album/0{n} - Track {n}.wav") for n in (1, 2, 3)}
check("copy to device records every copied file in the device manifest",
      all(rec and rec.get("profile") == ctd_sync_profile.id
          and rec.get("rel") == f"Artists/Test Album/0{n} - Track {n}.wav"
          and rec.get("size") == os.path.getsize(ctd_sync_tracks[n - 1])
          and rec.get("hash") for n, rec in ctd_records.items()),
      ctd_records)
ctd_full = oyarsa.compare(ctd_sync_profile, ctd_sync_backend)
check("a full compare after copy to device finds nothing to copy",
      all(a.kind == "equal" for a in ctd_full),
      [(a.kind, a.rel) for a in ctd_full])
# The source changes at the same path: the copy over must update the manifest too.
ctd_before = oyarsa.DeviceManifest(ctd_sync_profile).get(
    "Music/Artists/Test Album/01 - Track 1.wav")
with open(ctd_sync_tracks[0], "ab") as handle:
    handle.write(b"\0" * 512)
ctd_changed = oyarsa.copy_to_device_sync(ctd_sync_profile, ctd_sync_backend,
                                          ctd_sync_entries)
ctd_after = oyarsa.DeviceManifest(ctd_sync_profile).get(
    "Music/Artists/Test Album/01 - Track 1.wav")
check("a changed source is copied over and the manifest follows the new bytes",
      ctd_changed["copied"] == 1 and len(ctd_changed["already"]) == 2
      and ctd_after is not None
      and ctd_after["size"] == os.path.getsize(ctd_sync_tracks[0])
      and ctd_after["hash"] != ctd_before["hash"],
      (ctd_changed, ctd_before, ctd_after))
ctd_changed_full = oyarsa.compare(ctd_sync_profile, ctd_sync_backend)
check("a full compare trusts the copied-over change",
      all(a.kind == "equal" for a in ctd_changed_full),
      [(a.kind, a.rel) for a in ctd_changed_full])
check("the result names a file that was already on the device",
      oyarsa.copy_to_device_message(["01 - Track 1"], 0, 0, "CTD Stick")
      == "01 - Track 1 is already on device, not copied.")
check("the result says what was copied and what was already there",
      oyarsa.copy_to_device_message(["01 - Track 1"], 2, 0, "CTD Stick")
      == "Copied 2 file(s) to CTD Stick.\n\n"
         "01 - Track 1 is already on device, not copied.")
# A copy the full compare adopted under another name is still on the device. The
# small pass must keep it, not write a second canonical copy beside it.
adopted_old = "Music/Artists/Test Album/03 - Track 3.wav"
adopted_new = "Music/Other/03 - Track 3.wav"
os.makedirs(os.path.dirname(os.path.join(ctd_sync_root, adopted_new)), exist_ok=True)
os.replace(os.path.join(ctd_sync_root, adopted_old),
           os.path.join(ctd_sync_root, adopted_new))
adopted_manifest = oyarsa.DeviceManifest(ctd_sync_profile)
adopted_rec = adopted_manifest.get(adopted_old)
adopted_manifest.forget(adopted_old)
adopted_manifest.record(adopted_new, adopted_rec["rel"], adopted_rec["size"],
                        adopted_rec["hash"],
                        os.path.getmtime(os.path.join(ctd_sync_root, adopted_new)),
                        "another-profile", in_place=True)
adopted_manifest.save()
ctd_adopted = oyarsa.copy_to_device_sync(ctd_sync_profile, ctd_sync_backend,
                                          ctd_sync_entries)
ctd_adopted_record = oyarsa.DeviceManifest(ctd_sync_profile).get(adopted_new)
check("a copy already adopted elsewhere counts as on the device",
      ctd_adopted["copied"] == 0 and len(ctd_adopted["already"]) == 3
      and not os.path.exists(os.path.join(ctd_sync_root, adopted_old))
      and ctd_adopted_record is not None
      and ctd_adopted_record.get("profile") == ctd_sync_profile.id, ctd_adopted)
ctd_adopted_full = oyarsa.compare(ctd_sync_profile, ctd_sync_backend)
check("a full compare trusts the adopted copy after the small pass",
      all(a.kind == "equal" for a in ctd_adopted_full),
      [(a.kind, a.rel) for a in ctd_adopted_full])

# A transcode setting is part of equality: a new bitrate re-encodes, the same one does
# not. A fake encoder keeps this test about the plan and the manifest.
ctd_enc_lib = os.path.join(HOME, "ctd-enc-lib")
os.makedirs(ctd_enc_lib)
ctd_enc_src = os.path.join(ctd_enc_lib, "encode me.wav")
shutil.copyfile(WAV2, ctd_enc_src)
ctd_enc_entries = oyarsa.copy_sync_entries(
    [ctd_enc_src], fresh_config(library_folders=[ctd_enc_lib], audiobook_folders=[]))
ctd_enc_root = os.path.join(HOME, "ctd-enc-dev")
os.makedirs(ctd_enc_root)
ctd_enc_profile = oyarsa.Profile(
    name="Opus 92", device_id=f"folder:{ctd_enc_root}", target="Music",
    source=ctd_enc_lib, sources=[ctd_enc_lib], selection_mode="selected",
    method="hash", mode="mirror", transcode="opus", transcode_mode="vbr",
    transcode_quality=92)
oyarsa.add_selection_entries(ctd_enc_profile, ctd_enc_entries)
ctd_enc_backend = oyarsa.LocalFolderBackend(ctd_enc_root)


def ctd_fake_transcode(src, codec, tmpdir, mode=None, quality=None):
    out = os.path.join(tmpdir, os.path.basename(src) + "." + codec)
    shutil.copyfile(src, out)
    return out


real_transcode = oyarsa.transcode_for_device
oyarsa.transcode_for_device = ctd_fake_transcode
try:
    ctd_enc_first = oyarsa.copy_to_device_sync(ctd_enc_profile, ctd_enc_backend,
                                                ctd_enc_entries)
    ctd_enc_second = oyarsa.copy_to_device_sync(ctd_enc_profile, ctd_enc_backend,
                                                 ctd_enc_entries)
    ctd_enc_profile.transcode_quality = 128
    ctd_enc_third = oyarsa.copy_to_device_sync(ctd_enc_profile, ctd_enc_backend,
                                                ctd_enc_entries)
finally:
    oyarsa.transcode_for_device = real_transcode
check("the small sync encodes at the preset bitrate and notices a change",
      ctd_enc_first["copied"] == 1 and ctd_enc_second["copied"] == 0
      and ctd_enc_third["copied"] == 1,
      (ctd_enc_first, ctd_enc_second, ctd_enc_third))
ctd_enc_record = oyarsa.DeviceManifest(ctd_enc_profile).get(
    "Music/Artists/encode me.opus")
check("the manifest keeps the exact bitrate the copy used",
      ctd_enc_record is not None and ctd_enc_record.get("encode") == "opus:vbr:128",
      ctd_enc_record)
ctd_enc_full = oyarsa.compare(ctd_enc_profile, ctd_enc_backend)
check("a full compare after a transcoded copy finds nothing to copy",
      all(a.kind == "equal" for a in ctd_enc_full),
      [(a.kind, a.rel) for a in ctd_enc_full])

# A chosen .lrc sidecar is a copy too: it needs its own manifest record.
ctd_lrc_lib = os.path.join(HOME, "ctd-lrc-lib")
os.makedirs(ctd_lrc_lib)
ctd_lrc_audio = os.path.join(ctd_lrc_lib, "with lyrics.wav")
shutil.copyfile(WAV2, ctd_lrc_audio)
with open(os.path.join(ctd_lrc_lib, "with lyrics.lrc"), "w", encoding="utf-8") as handle:
    handle.write("[00:01.00] hello\n")
ctd_lrc_entries = oyarsa.copy_sync_entries(
    [ctd_lrc_audio],
    fresh_config(library_folders=[ctd_lrc_lib], audiobook_folders=[]))
ctd_lrc_root = os.path.join(HOME, "ctd-lrc-dev")
os.makedirs(ctd_lrc_root)
ctd_lrc_profile = oyarsa.Profile(
    name="Lyrics", device_id=f"folder:{ctd_lrc_root}", target="Music",
    source=ctd_lrc_lib, sources=[ctd_lrc_lib], selection_mode="selected",
    method="hash", mode="mirror", include_lrc=True)
oyarsa.add_selection_entries(ctd_lrc_profile, ctd_lrc_entries)
ctd_lrc_backend = oyarsa.LocalFolderBackend(ctd_lrc_root)
ctd_lrc_result = oyarsa.copy_to_device_sync(ctd_lrc_profile, ctd_lrc_backend,
                                             ctd_lrc_entries)
ctd_lrc_device = os.path.join(ctd_lrc_root, "Music", "Artists", "with lyrics.lrc")
ctd_lrc_record = oyarsa.DeviceManifest(ctd_lrc_profile).get(
    "Music/Artists/with lyrics.lrc")
check("the lyrics sidecar is copied and recorded in the manifest",
      ctd_lrc_result["copied"] == 1 and os.path.isfile(ctd_lrc_device)
      and ctd_lrc_record is not None
      and ctd_lrc_record.get("profile") == ctd_lrc_profile.id, ctd_lrc_result)
ctd_lrc_full = oyarsa.compare(ctd_lrc_profile, ctd_lrc_backend)
check("a full compare trusts the copied lyrics sidecar",
      all(a.kind == "equal" for a in ctd_lrc_full),
      [(a.kind, a.rel) for a in ctd_lrc_full])

# The small pass must not disturb a reviewed Sync list.
tree_profile = oyarsa.Profile(name="Tree", device_id=ctd_device.id,
                               selection_mode="selected")
w.sync_tab.profiles = [tree_profile]
w.sync_tab._reload_list()
w.sync_tab.plan = [oyarsa.Action("equal", "keep.wav")]
w.sync_tab.plan_profile = tree_profile.id
w.sync_tab.table.setRowCount(1)
w.sync_tab.summary.setText("reviewed plan")
tree_entry = {"path": WAV1, "rel": "keep.wav", "kind": "music"}
tree_added = w.sync_tab.add_chosen_items(tree_profile, [tree_entry], reset_plan=False)
check("copy to device leaves a reviewed Sync list exactly as it was",
      tree_added == 1 and len(w.sync_tab.plan) == 1
      and w.sync_tab.plan_profile == tree_profile.id
      and w.sync_tab.table.rowCount() == 1
      and w.sync_tab.summary.text() == "reviewed plan",
      (tree_added, w.sync_tab.table.rowCount(), w.sync_tab.summary.text()))
w.sync_tab.profiles = saved_sync_profiles
w.sync_tab.devices = []
oyarsa.save_profiles(saved_sync_profiles)
w.sync_tab._reload_list()

selection_dlg = oyarsa.SyncSelectionDialog(
    fresh_config(library_folders=[MUSIC], audiobook_folders=[AB]),
    library, [], None)
selection_labels = [selection_dlg.tree.topLevelItem(i).text(0).split(" (")[0]
                    for i in range(selection_dlg.tree.topLevelItemCount())]
music_rows = sum(1 for row in library.tracks()
                 if "podcast" not in str(row.get("genre") or "").lower())
book_files = sum(len(paths) for _name, paths in oyarsa.audiobook_books([AB]))
check("the selection window has Music, Audiobooks and Podcasts groups",
      selection_labels == ["Music", "Audiobooks", "Podcasts"], selection_labels)
check("everything is selected by default",
      len(selection_dlg.entries()) == music_rows + book_files,
      (len(selection_dlg.entries()), music_rows, book_files))
check("the selection tree starts collapsed",
      all(not selection_dlg.tree.topLevelItem(i).isExpanded()
          for i in range(selection_dlg.tree.topLevelItemCount())))
music_group = selection_dlg.tree.topLevelItem(0)
aphex_artist = next((music_group.child(i) for i in range(music_group.childCount())
                     if music_group.child(i).text(0) == "Aphex Twin"), None)
aphex_album = next((aphex_artist.child(i) for i in range(aphex_artist.childCount())
                    if aphex_artist.child(i).text(0) == "Selected Ambient Works"), None) \
    if aphex_artist is not None else None
check("Music opens as artist > album > tracks",
      aphex_artist is not None and aphex_album is not None
      and aphex_album.parent() is aphex_artist and aphex_album.childCount() >= 2
      and all(aphex_album.child(i).data(0, Qt.UserRole)
              for i in range(aphex_album.childCount())),
      (aphex_artist.text(0) if aphex_artist else None,
       aphex_album.childCount() if aphex_album else None))
check("Music does not list every track as a direct child",
      music_group.childCount() > 0
      and all(music_group.child(i).childCount() > 0
              for i in range(music_group.childCount())),
      [music_group.child(i).text(0) for i in range(music_group.childCount())])
audio_group = selection_dlg.tree.topLevelItem(1)
check("audiobook titles start collapsed",
      all(not audio_group.child(i).isExpanded() for i in range(audio_group.childCount())))
check("the selection buttons are Select All and Unselect All",
      {"Select All", "Unselect All"} <= {b.text() for b in
                                          selection_dlg.findChildren(QPushButton)})
check("an audiobook keeps its book folder on the device",
      any(e["rel"].startswith("Dune/") for e in selection_dlg.entries()),
      [e["rel"] for e in selection_dlg.entries()][:6])
all_entries = selection_dlg.entries()
without_dune = [entry for entry in all_entries if not entry["rel"].startswith("Dune/")]
partial = oyarsa.SyncSelectionDialog(
    fresh_config(library_folders=[MUSIC], audiobook_folders=[AB]), library,
    without_dune, None)
partial_books = partial.tree.topLevelItem(1)
dune_book = next(partial_books.child(i) for i in range(partial_books.childCount())
                 if partial_books.child(i).text(0) == "Dune")
check("a book with all chapters unselected reopens unchecked",
      dune_book.checkState(0) == Qt.Unchecked
      and all(dune_book.child(i).checkState(0) == Qt.Unchecked
              for i in range(dune_book.childCount())))
none_dlg = oyarsa.SyncSelectionDialog(
    fresh_config(library_folders=[MUSIC], audiobook_folders=[AB]), library,
    [], None, select_all=False)
check("an explicitly empty selection stays empty", none_dlg.entries() == [])

class PodcastLibrary:
    def tracks(self):
        return [
            {"path": os.path.join(MUSIC, "Podcasts", "Show", "episode.mp3"),
             "title": "Episode", "artist": "", "album": "", "genre": ""},
            {"path": WAV1, "title": "Tagged podcast", "artist": "", "album": "",
             "genre": "Podcast"},
        ]

podcast_dlg = oyarsa.SyncSelectionDialog(
    fresh_config(library_folders=[MUSIC], audiobook_folders=[]),
    PodcastLibrary(), [], None)
podcast_labels = [podcast_dlg.tree.topLevelItem(i).text(0).split(" (")[0]
                  for i in range(podcast_dlg.tree.topLevelItemCount())]
check("podcast files stay out of the music group in the sync picker",
      podcast_dlg.entries() == []
      and podcast_labels == ["Music", "Audiobooks", "Podcasts"],
      (podcast_dlg.entries(), podcast_labels))
podcast_dlg.close()
selection_dlg._select_none()
check("Unselect All clears every item", selection_dlg.entries() == [])
check("Unselect All clears the music artist branches",
      music_group.checkState(0) == Qt.Unchecked)
selection_dlg._select_all()
check("Select All selects every item again",
      len(selection_dlg.entries()) == music_rows + book_files)
check("Select All restores the music tree", music_group.checkState(0) == Qt.Checked)
partial.close()
none_dlg.close()
selection_dlg.close()

# Every profile carries its own target tree. Music, books and podcasts each land
# below the chosen device folder in their own subfolder.
os.makedirs(os.path.join(src, "Podcasts", "Show"), exist_ok=True)
shutil.copyfile(MP3A, os.path.join(src, "Podcasts", "Show", "episode.mp3"))
routed_dst = os.path.join(HOME, "routed-dst")
os.makedirs(routed_dst)
routed_profile = oyarsa.Profile(name="Routed", device_id=f"folder:{routed_dst}",
                               source=src, sources=[src, AB], target="Music",
                               audiobook_roots=[AB], selection_mode="folders")
routed_plan = oyarsa.compare(routed_profile, oyarsa.LocalFolderBackend(routed_dst))
check("the profile sends its music and audiobooks",
      sorted((a.kind, a.rel) for a in routed_plan) == [
          ("new", "Artists/Aphex Twin/Selected Ambient Works/01 - Alpha.wav"),
          ("new", "Artists/Aphex Twin/Selected Ambient Works/02 - Beta.wav"),
          ("new", "Audiobooks/Dune/Chapter 01.m4b"),
          ("new", "Audiobooks/Dune/Chapter 02.m4b"),
          ("new", "Audiobooks/The Hobbit.m4b")],
      [(a.kind, a.rel) for a in routed_plan])
oyarsa.execute(routed_profile, oyarsa.LocalFolderBackend(routed_dst), routed_plan)
check("the rendered paths use the selected folder and its music/audiobook subfolders",
      os.path.exists(os.path.join(routed_dst, "Music", "Artists", "Aphex Twin",
                                  "Selected Ambient Works", "01 - Alpha.wav"))
      and os.path.exists(os.path.join(routed_dst, "Music", "Audiobooks", "Dune",
                                      "Chapter 01.m4b"))
      and not os.path.exists(os.path.join(routed_dst, "Music", "Podcasts", "Show",
                                          "episode.mp3")))
target_dialog = oyarsa.SyncTargetsDialog(routed_profile, routed_dst)
target_dialog.base.setText("Walkman/Music")
target_dialog.music.setText("Artists")
target_dialog.audiobooks.setText("Audiobooks")
target_dialog.podcasts.setText("Podcasts")
check("Choose Target Folders edits the Music, Audiobooks and Podcasts paths",
      target_dialog.values() == ("Walkman/Music", "Artists", "Audiobooks", "Podcasts")
      and "Walkman/Music/Audiobooks" in target_dialog.preview.text()
      and "Walkman/Music/Podcasts" in target_dialog.preview.text(),
      (target_dialog.values(), target_dialog.preview.text()))
target_dialog.close()
legacy_podcast_profile = oyarsa.Profile(
    name="Legacy podcast", selection_mode="selected",
    selection=[{"path": WAV1, "rel": "Podcasts/Show/episode.wav", "kind": "podcast"}])
check("a selected podcast keeps its tree under Podcasts",
      list(oyarsa.profile_sync_files(legacy_podcast_profile))
      == ["Podcasts/Show/episode.wav"],
      list(oyarsa.profile_sync_files(legacy_podcast_profile)))
inactive_dst = os.path.join(HOME, "inactive-dst")
os.makedirs(os.path.join(inactive_dst, "Music", "Audiobooks"))
os.makedirs(os.path.join(inactive_dst, "Music", "Podcasts", "Keep"))
shutil.copyfile(AB_CH1, os.path.join(inactive_dst, "Music", "Audiobooks", "keep.m4b"))
shutil.copyfile(MP3A, os.path.join(inactive_dst, "Music", "Podcasts", "Keep", "keep.mp3"))
inactive_profile = oyarsa.Profile(name="Music only", device_id=f"folder:{inactive_dst}",
                                 source=src, sources=[src], target="Music", mode="mirror",
                                 selection_mode="folders")
inactive_plan = oyarsa.compare(inactive_profile, oyarsa.LocalFolderBackend(inactive_dst))
check("a music profile does not delete the Audiobooks or Podcasts trees it is not sending",
      not any(a.kind == "delete" and (a.rel.startswith("Audiobooks/")
                                       or a.rel.startswith("Podcasts/"))
              for a in inactive_plan)
      and os.path.exists(os.path.join(inactive_dst, "Music", "Podcasts", "Keep",
                                      "keep.mp3")),
      [(a.kind, a.rel) for a in inactive_plan])

saved_profiles = oyarsa.load_profiles()
empty_profile = oyarsa.Profile(name="Empty selection", selection_mode="selected",
                               selection=[], selection_all=False)
oyarsa.save_profiles([empty_profile])
loaded_empty = oyarsa.load_profiles()[0]
check("an empty selected-item choice survives a profile reload",
      loaded_empty.selection_mode == "selected" and not loaded_empty.selection
      and loaded_empty.selection_all is False)
oyarsa.save_profiles(saved_profiles)

# ---------------------------------------------------------------- podcasts
section("podcasts: feeds, naming, downloads, the tab and their sync")
PODCAST_RSS = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>Test Show</title>
    <itunes:author>Test Author</itunes:author>
    <description>A show about tests.</description>
    <link>https://example.com/show</link>
    <itunes:image href="https://example.com/cover.jpg"/>
    <item>
      <title>Episode One</title>
      <guid>ep-1</guid>
      <pubDate>Sat, 21 Nov 2026 10:00:00 +0000</pubDate>
      <description>The first one.</description>
      <itunes:duration>1:02:03</itunes:duration>
      <itunes:episode>1</itunes:episode>
      <enclosure url="{audio}" type="audio/mpeg" length="1234"/>
    </item>
  </channel>
</rss>
"""
podcast_dir = os.path.join(MUSIC, "Podcasts")
os.makedirs(podcast_dir, exist_ok=True)
podcast_audio = os.path.join(podcast_dir, "source-episode.mp3")
shutil.copyfile(MP3A, podcast_audio)
podcast_feed_path = os.path.join(HOME, "podcast-feed.xml")
with open(podcast_feed_path, "w", encoding="utf-8") as fh:
    fh.write(PODCAST_RSS.format(audio="file://" + podcast_audio))

parsed = oyarsa.parse_podcast_feed(
    PODCAST_RSS.format(audio="file://" + podcast_audio).encode(),
    "https://example.com/feed.xml")
check("an RSS podcast feed gives its title, author and episodes",
      parsed["title"] == "Test Show" and parsed["author"] == "Test Author"
      and len(parsed["episodes"]) == 1, parsed)
check("iTunes artwork, duration and episode numbers are read",
      parsed["image"].endswith("cover.jpg")
      and parsed["episodes"][0]["duration"] == 3723
      and parsed["episodes"][0]["episode"] == "1", parsed["episodes"][0])
check("an episode date becomes YYYY-MM-DD",
      parsed["episodes"][0]["date"] == "2026-11-21", parsed["episodes"][0]["date"])
atom = (b'<feed xmlns="http://www.w3.org/2005/Atom"><title>Atom Cast</title>'
        b'<entry><id>a1</id><title>Atom Episode</title>'
        b'<published>2026-11-20T08:00:00Z</published>'
        b'<link rel="enclosure" href="https://example.com/a1.m4a" type="audio/mp4"/>'
        b'</entry></feed>')
atom_parsed = oyarsa.parse_podcast_feed(atom, "https://example.com/atom.xml")
check("an Atom podcast feed is read too",
      atom_parsed["title"] == "Atom Cast"
      and atom_parsed["episodes"][0]["url"] == "https://example.com/a1.m4a"
      and atom_parsed["episodes"][0]["date"] == "2026-11-20", atom_parsed)
check("a pasted address becomes a feed address",
      oyarsa.podcast_feed_url("example.com/feed.xml") == "https://example.com/feed.xml"
      and oyarsa.podcast_feed_url("feed://example.com/feed") == "http://example.com/feed"
      and oyarsa.podcast_feed_url("nonsense") == "",
      [oyarsa.podcast_feed_url(value) for value in
       ("example.com/feed.xml", "feed://example.com/feed", "nonsense")])
safe_name = oyarsa.podcast_safe_name('AC/DC: "Live" / Best')
check("episode names are made safe for any filesystem",
      safe_name and not (set(safe_name) & set('/\\:*?"<>|')), safe_name)
episode = parsed["episodes"][0]
check("episode file names follow the chosen style",
      oyarsa.podcast_episode_relpath(
          episode, "Test Show", {"podcast_naming": "date_title",
                                 "podcast_show_folders": True})
      == "Test Show/2026-11-21 - Episode One.mp3"
      and oyarsa.podcast_episode_relpath(
          episode, "Test Show", {"podcast_naming": "title",
                                 "podcast_show_folders": False})
      == "Episode One.mp3",
      oyarsa.podcast_episode_relpath(episode, "Test Show",
                                      {"podcast_naming": "date_title",
                                       "podcast_show_folders": True}))
check("the episode-number style is offered as well",
      oyarsa.podcast_episode_relpath(
          episode, "Test Show", {"podcast_naming": "number_title",
                                 "podcast_show_folders": False})
      == "Episode 1 - Episode One.mp3",
      oyarsa.podcast_episode_relpath(episode, "Test Show",
                                      {"podcast_naming": "number_title",
                                       "podcast_show_folders": False}))
layout_path = oyarsa.podcast_layout_relpath(
    oyarsa.podcast_tag_fields({"title": "Episode", "artist": "Host",
                                "album": "Season 2", "tracknumber": "3/12"},
                               "raw.mp3"),
    oyarsa.PODCAST_LAYOUT_DEFAULT, ".mp3")
check("the default layout is artist / album / track - title",
      layout_path == "Host/Season 2/03 - Episode.mp3", layout_path)
check("an unknown layout token is dropped, not written into a name",
      oyarsa.podcast_layout_relpath({"title": "Only"}, "%nothing%/%title%", ".mp3")
      == "Only.mp3",
      oyarsa.podcast_layout_relpath({"title": "Only"}, "%nothing%/%title%", ".mp3"))
check("the Preferences preview shows the preset path",
      oyarsa.podcast_layout_preview("%show%/%date% - %title%")
      == "~/Music/Podcasts/Example Show/2026-11-21 - A Very Good Episode.mp3",
      oyarsa.podcast_layout_preview("%show%/%date% - %title%"))
merged = {"url": "https://example.com/feed.xml", "episodes": {}}
oyarsa.podcast_merge_feed(merged, parsed, now=1000)
merged["episodes"]["ep-1"]["played"] = True
merged["episodes"]["ep-1"]["downloaded"] = WAV1
oyarsa.podcast_merge_feed(merged, parsed, now=2000)
check("checking a feed again keeps what was played and downloaded",
      merged["episodes"]["ep-1"]["played"] is True
      and merged["episodes"]["ep-1"]["downloaded"] == WAV1
      and merged["last_checked"] == 2000,
      merged["episodes"]["ep-1"])
only_newer = dict(parsed, episodes=[{"key": "ep-2", "title": "Episode Two",
                                    "url": "https://example.com/ep2.mp3",
                                    "date": "2026-11-22"}])
oyarsa.podcast_merge_feed(merged, only_newer, now=3000)
check("an episode the feed drops stays listed while its download is on disk",
      "ep-1" in merged["episodes"] and merged["episodes"]["ep-1"]["downloaded"] == WAV1,
      sorted(merged["episodes"]))
check("a feed can be fetched and parsed from a file address",
      oyarsa.parse_podcast_feed(
          oyarsa.podcast_fetch("file://" + podcast_feed_path))["title"] == "Test Show")

real_warning = QMessageBox.warning
warnings = []
QMessageBox.warning = staticmethod(
    lambda *a, **k: warnings.append(a[2] if len(a) > 2 else "") or QMessageBox.Ok)

def wait_until(condition, seconds=10.0):
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.processEvents()
        if condition():
            return True
        QTest.qWait(25)
    return bool(condition())

w.config["podcast_folder"] = podcast_dir
w.config["podcast_layout"] = "%show%/%date% - %title%"
pod = w.podcasts_tab
pod.subscribe(["file://" + podcast_feed_path])
wait_until(lambda: pod._worker is None)
check("subscribing to a feed adds it with its episodes",
      len(pod.store["feeds"]) == 1
      and len(pod.store["feeds"][0]["episodes"]) == 1
      and pod.store["feeds"][0]["title"] == "Test Show"
      and not warnings, (pod.store["feeds"], warnings))
check("the Podcasts header has Import and the list keeps Add",
      pod.import_btn.text() == "Import" and pod.import_btn.menu() is not None
      and [action.text() for action in pod.import_btn.menu().actions()]
      == ["Import files…", "Import folder…"]
      and pod.add_btn.text() == "Add…")
check("the Podcasts tab has the audiobook-style player bar",
      isinstance(pod.podcast_bar, oyarsa.PodcastBar)
      and pod.podcast_bar.speed_btn.menu() is not None
      and pod.podcast_bar.prev_btn.toolTip() == "Previous episode"
      and not pod.podcast_bar.play_btn.icon().isNull())
pod_feed = pod.store["feeds"][0]
pod_key = next(iter(pod_feed["episodes"]))
podcast_dest = os.path.join(podcast_dir, "Test Show",
                            "2026-11-21 - Episode One.mp3")
pod.download_episode(pod_feed, pod_key)
wait_until(lambda: pod._download_worker is None and not pod._download_id)
check("the tab downloads an episode into the chosen folder",
      os.path.isfile(podcast_dest) and not warnings,
      (podcast_dest, os.path.isdir(os.path.dirname(podcast_dest)), warnings))
check("the downloaded episode is remembered",
      pod_feed["episodes"][pod_key]["downloaded"] == podcast_dest,
      pod_feed["episodes"][pod_key].get("downloaded"))
pod.feed_list.setCurrentRow(1)
pod.tree.setCurrentItem(pod.tree.topLevelItem(0))
pod.mark_selected()
check("marking an episode played is remembered",
      pod_feed["episodes"][pod_key]["played"] is True,
      pod_feed["episodes"][pod_key].get("played"))
check("the Podcasts tab lists the subscription and its episode",
      pod.feed_list.count() == 2 and pod.tree.topLevelItemCount() == 1,
      (pod.feed_list.count(), pod.tree.topLevelItemCount()))
w.library.skip_folders = [oyarsa.podcast_folder(w.config)]
w.library.scan([MUSIC])
library_paths = [row["path"] for row in w.library.tracks()]
check("podcast downloads stay out of the music library",
      WAV1 in library_paths
      and not any(os.sep + "Podcasts" + os.sep in path for path in library_paths),
      library_paths)
pod_profile = oyarsa.Profile(sources=[MUSIC], target="Music", music_folder="Artists",
                              audiobook_folder="Audiobooks", podcast_folder="Podcasts",
                              selection_mode="folders")
pod_files = oyarsa.profile_sync_files(pod_profile)
check("a folder sync copies the music library and leaves podcast downloads out",
      pod_files and all(rel.startswith("Artists/") for rel in pod_files),
      sorted(pod_files))
selected_pod = oyarsa.Profile(
    selection_mode="selected", podcast_folder="Podcasts",
    selection=[{"path": podcast_dest, "kind": "podcast",
                "rel": "Test Show/2026-11-21 - Episode One.mp3"}])
check("a selected podcast is routed to the device's Podcasts folder",
      list(oyarsa.profile_sync_files(selected_pod))
      == ["Podcasts/Test Show/2026-11-21 - Episode One.mp3"],
      list(oyarsa.profile_sync_files(selected_pod)))
check("a device target keeps podcasts in /Podcasts by default",
      oyarsa.default_device_folder(
          fresh_config(),
          os.path.join(os.path.expanduser("~/Music/Podcasts"), "Show", "e.mp3"))
      == "Podcasts")
pod_sel = oyarsa.SyncSelectionDialog(
    fresh_config(library_folders=[MUSIC], podcast_folder=podcast_dir),
    w.library, [], None)
pod_labels = [pod_sel.tree.topLevelItem(i).text(0).split(" (")[0]
              for i in range(pod_sel.tree.topLevelItemCount())]
pod_entries = [entry for entry in pod_sel.entries() if entry.get("kind") == "podcast"]
check("the sync picker offers the downloaded episode under Podcasts",
      pod_labels == ["Music", "Audiobooks", "Podcasts"]
      and len(pod_entries) == 1
      and pod_entries[0]["rel"] == "Test Show/2026-11-21 - Episode One.mp3",
      (pod_labels, pod_entries))
pod_sel.close()
opml = oyarsa.podcast_opml(pod.store)
check("an OPML export carries every subscription",
      [url for _title, url in oyarsa.podcast_opml_urls(opml)] == [pod_feed["url"]])
itunes = oyarsa.parse_itunes_podcasts(json.dumps({"results": [{
    "collectionName": "Found Show", "artistName": "Someone",
    "feedUrl": "https://example.com/found.xml", "trackCount": 12,
    "primaryGenreName": "Technology"}]}))
check("directory results turn into subscribable shows",
      [row["feed"] for row in itunes] == ["https://example.com/found.xml"]
      and itunes[0]["episodes"] == 12, itunes)
pod_prefs = oyarsa.PreferencesDialog(w.library_tab, w)
check("Preferences has a Podcasts page with a folder and a layout",
      {"podcast_folder", "podcast_layout", "podcast_delete_played",
       "podcast_check_on_open"} <= set(pod_prefs.widgets)
      and pod_prefs.widgets["podcast_layout"].text()
      == w.config["podcast_layout"],
      (sorted(pod_prefs.widgets),
       pod_prefs.widgets.get("podcast_layout").text()
       if "podcast_layout" in pod_prefs.widgets else None))
pod_prefs.close()
w.tabs.setCurrentWidget(w.podcasts_tab)
app.processEvents()
check("the Podcasts tab swaps in its own menu",
      w._menu_mode == "podcasts"
      and w._menu_sets["podcasts"][0].title() == "&Podcasts",
      (w._menu_mode, [menu.title() for menu in w._menu_sets["podcasts"]]))
check("switching to Podcasts hides the music bar and shows the podcast bar",
      w.player.isHidden() and not pod.podcast_bar.isHidden(),
      (w.player.isHidden(), pod.podcast_bar.isHidden()))
w.tabs.setCurrentWidget(w.library_tab)
pod.tree.setCurrentItem(pod.tree.topLevelItem(0))
pod.delete_selected()
check("deleting a download keeps the episode in the list",
      not os.path.exists(podcast_dest)
      and pod_feed["episodes"][pod_key]["downloaded"] == ""
      and pod.tree.topLevelItemCount() == 1,
      (os.path.exists(podcast_dest), pod_feed["episodes"][pod_key].get("downloaded"),
       pod.tree.topLevelItemCount()))

# 1.34: Import moves a file into the podcast folder, lays it out from its tags,
# and lists it beside the subscriptions instead of playing it from the music queue.
import_src = os.path.join(HOME, "downloads", "field-recording.wav")
os.makedirs(os.path.dirname(import_src), exist_ok=True)
with wave.open(import_src, "wb") as fh:
    fh.setnchannels(1)
    fh.setsampwidth(2)
    fh.setframerate(8000)
    fh.writeframes(b"\x00\x00" * 800)
w.config["podcast_layout"] = oyarsa.PODCAST_LAYOUT_DEFAULT
pod.tree.setCurrentItem(None)
pod._import_paths([import_src])
wait_until(lambda: pod._import_worker is None)
local_feed = oyarsa.podcast_find_feed(pod.store, oyarsa.PODCAST_IMPORT_FEED)
local_episode = next(iter((local_feed or {}).get("episodes", {}).values()), {})
imported_path = str(local_episode.get("downloaded") or "")
check("Import moves a file into the podcast folder and lists it",
      local_feed is not None and os.path.isfile(imported_path)
      and imported_path.startswith(podcast_dir + os.sep)
      and not os.path.exists(import_src) and not warnings,
      (imported_path, os.path.exists(import_src), warnings))
check("an untagged import still lands in the chosen layout",
      imported_path
      and os.path.relpath(imported_path, podcast_dir)
      == os.path.join("Podcasts", "Podcasts", "field-recording.wav"),
      os.path.relpath(imported_path, podcast_dir) if imported_path else "")
w.config["podcast_layout"] = "%show%/%date% - %title%"
music_queue = list(w.player.queue)
played_in_bar = []
real_load_episode = pod.podcast_bar.load_episode
pod.podcast_bar.load_episode = lambda *args, **kwargs: played_in_bar.append((args, kwargs))
pod._start_playback(local_feed, next(iter(local_feed["episodes"])), local_episode,
                    imported_path)
pod.podcast_bar.load_episode = real_load_episode
check("an episode plays in the podcast bar, not the music queue",
      len(played_in_bar) == 1 and list(w.player.queue) == music_queue
      and played_in_bar[0][0][0] == imported_path,
      (played_in_bar, w.player.queue == music_queue))
QMessageBox.warning = real_warning

# ---------------------------------------------------------------- session
section("session restore and the reported data loss")
w.config["library_folders"] = [MUSIC]
w.config["device_registry"] = [
    {"id": "mass:/stick", "name": "Stick", "kind": "mass", "root": "/stick", "uri": ""},
    {"id": "mtp:host=PHONE", "name": "Phone", "kind": "mtp", "root": "/run/phone",
     "uri": "mtp://PHONE/"}]
w.config["device_names"] = {"mtp:host=PHONE": "Walkman"}
w.config["volume"] = 63
w.tabs.setCurrentIndex(1)
app.processEvents()
w.player.set_queue([WAV1, FLAC1])
w.library_tab._save_queue_state()
oyarsa.save_config(w.config)
w.close()

restored = oyarsa.load_config()
check("the library folder is still there after closing",
      restored["library_folders"] == [MUSIC], restored["library_folders"])
check("both remembered devices are still there after closing",
      [r["id"] for r in restored["device_registry"]] == ["mass:/stick", "mtp:host=PHONE"],
      restored["device_registry"])
check("the queue survives the restart", restored["queue"] == [WAV1, FLAC1],
      restored["queue"])
check("volume and tab survive the restart",
      restored["volume"] == 63 and restored["tab"] == 1,
      (restored["volume"], restored["tab"]))

asked.clear()
QMessageBox.question = staticmethod(
    lambda *a, **k: asked.append(a[2] if len(a) > 2 else "") or QMessageBox.No)
w4 = oyarsa.MainWindow()
QTest.qWait(650)
check("the next launch restores the queue", len(w4.player.queue) == 2, w4.player.queue)
check("the next launch restores the remembered devices",
      [r["id"] for r in w4.devices_tab._device_rows()] == ["mass:/stick", "mtp:host=PHONE"],
      w4.devices_tab._device_rows())
check("the next launch does not ask for the library folder", not asked, asked)
QMessageBox.question = real_question
w4.close()

# a stray defaults write must never replace a configured install
good = json.loads(json.dumps(restored))
oyarsa.save_config(good)
oyarsa.save_config(good)                    # make the backup the good config
stray = fresh_config()
check("a defaults write is refused over an existing configured install",
      oyarsa.save_config(stray) is False
      and oyarsa.load_config()["library_folders"] == [MUSIC]
      and oyarsa.load_config()["volume"] == 63,
      (oyarsa.load_config().get("library_folders"), oyarsa.load_config().get("volume")))
backup_data = json.load(open(oyarsa.CONFIG_FILE + ".bak", encoding="utf-8"))
check("the refused defaults write leaves the good backup untouched",
      backup_data["library_folders"] == [MUSIC]
      and len(backup_data["device_registry"]) == 2, backup_data.get("library_folders"))
# Bypass the guard deliberately: that is what an interrupted or external write
# would look like, and the previous good file must still be recoverable.
oyarsa.save_json(oyarsa.CONFIG_FILE, fresh_config())
with open(oyarsa.CONFIG_FILE, "w", encoding="utf-8") as f:
    f.write("{")
check("a damaged config after an external defaults write comes back from the backup",
      oyarsa.load_config()["library_folders"] == [MUSIC],
      oyarsa.load_config()["library_folders"])

# ---------------------------------------------------------------- settings backup
section("settings backup")
w.config["discogs_token"] = "secret-token"
w.config["discogs_secret"] = "secret-secret"
backup_groups = {"preferences", "sync_profiles", "device_presets", "smart_playlists"}
backup = oyarsa.build_settings_bundle(w.config, backup_groups)
check("a settings backup has all four parts",
      set(backup) >= {"oyarsa_settings", "preferences", "sync_profiles",
                      "device_presets", "smart_playlists"}, set(backup))
check("a settings backup leaves credentials out",
      not ({"discogs_token", "discogs_secret"}
           & set(backup["preferences"])), backup["preferences"].keys())
backup_path = os.path.join(HOME, "settings-backup.json")
oyarsa.write_settings_bundle(backup_path, w.config, backup_groups)
loaded_backup = oyarsa.read_settings_bundle(backup_path)
check("an exported settings file reads back",
      loaded_backup.get("preferences", {}).get("volume") == w.config["volume"])
old_backup_path = os.path.join(HOME, "settings-backup-1.35.json")
with open(old_backup_path, "w", encoding="utf-8") as f:
    json.dump({"nebula_settings": 1, "preferences": {"volume": 12}}, f)
check("a 1.35 settings backup still imports",
      oyarsa.read_settings_bundle(old_backup_path).get("preferences", {}).get("volume")
      == 12)
try:
    oyarsa.read_settings_bundle(oyarsa.CONFIG_FILE)
    bad_backup = False
except ValueError:
    bad_backup = True
check("an ordinary JSON file is not mistaken for a settings backup", bad_backup)
import_cfg = fresh_config(discogs_token="keep-me", volume=1)
import_bundle = {"oyarsa_settings": 1, "preferences": {"volume": 13,
                  "discogs_token": "do-not-copy"}}
imported = oyarsa.apply_settings_bundle(import_bundle, import_cfg, {"preferences"})
check("importing merges preferences and keeps credentials",
      import_cfg["volume"] == 13 and import_cfg["discogs_token"] == "keep-me"
      and imported.get("preferences") is True,
      (import_cfg["volume"], import_cfg["discogs_token"]))
try:
    oyarsa.apply_settings_bundle({"oyarsa_settings": 1}, import_cfg, {"preferences"})
    missing_ok = False
except ValueError:
    missing_ok = True
check("a settings file missing a selected part is refused", missing_ok)

# ---------------------------------------------------------------- mtp-mount
section("mtp-mount backend")

check("the mtp-mount build has no gvfs helper", not hasattr(oyarsa, "_gio"))
pairs = oyarsa._parse_mtp_list(
    "Found 1 MTP device(s):\n\n"
    "  [0] Sony WALKMAN (serial: 2027312, USB 054c:0e6e)\n\n"
    "Use -d SERIAL to mount a specific device.\n")
check("mtp-mount --list names the player and its serial",
      pairs == [("Sony WALKMAN", "2027312")], pairs)

mtp_root = os.path.join(HOME, "mtp-root")
mtp_device_dir = os.path.join(mtp_root, "2027312")
mtp_storage = os.path.join(mtp_device_dir, "Internal shared storage")
os.makedirs(os.path.join(mtp_storage, "Music"))
os.environ["OYARSA_MTP_MOUNT_ROOT"] = mtp_root
try:
    found = [d for d in REAL_DETECT_DEVICES() if d.kind == "mtp"]
    check("a folder under the mtp-mount root is a device",
          [d.id for d in found] == ["mtp-mount:2027312"], [d.id for d in found])
    check("the serial is the id and the folder is the root",
          bool(found) and found[0].root == mtp_device_dir, found)
    backend = oyarsa.Backend(found[0])
    check("the gvfs uri helper is gone from the backend",
          not hasattr(backend, "uri"), dir(backend))
    backend.mkdirs("Internal shared storage/Music/Oyarsa")
    target = "Internal shared storage/Music/Oyarsa/01 - Alpha.wav"
    backend.copy_in(WAV1, target)
    check("a copy lands on the mount and its size is checked",
          os.path.getsize(backend.local(target)) == os.path.getsize(WAV1))
    out = os.path.join(HOME, "from-mtp.wav")
    backend.copy_out(target, out)
    check("a read comes back byte for byte",
          open(out, "rb").read() == open(WAV1, "rb").read())
    folder_out = os.path.join(HOME, "from-folder")
    backend.copy_out_item("Internal shared storage/Music/Oyarsa", folder_out)
    check("a whole folder copies out",
          os.path.isfile(os.path.join(folder_out, "01 - Alpha.wav")),
          os.listdir(folder_out) if os.path.isdir(folder_out) else folder_out)
    backend.remove(target)
    check("remove deletes through the mount",
          not os.path.exists(backend.local(target)))
    check("free space on a plain folder is reported",
          backend.free_space() is None or backend.free_space()[1] > 0,
          backend.free_space())
finally:
    os.environ.pop("OYARSA_MTP_MOUNT_ROOT", None)

# ---------------------------------------------------------------- gvfs handoff
section("gvfs MTP handoff")

real_run = oyarsa.subprocess.run
calls = []

class _RunDone:
    returncode = 0
    stdout = ""
    stderr = ""

def fake_run(args, **kwargs):
    calls.append(list(args))
    return _RunDone()

try:
    oyarsa.subprocess.run = fake_run
    check("turning gvfs off stops then masks its MTP watcher",
          oyarsa.disable_gvfs_mtp() == "" and calls == [
              ["systemctl", "--user", "stop", "gvfs-mtp-volume-monitor.service"],
              ["systemctl", "--user", "mask", "gvfs-mtp-volume-monitor.service"]],
          calls)
    calls.clear()
    check("turning gvfs back on unmasks then starts it",
          oyarsa.enable_gvfs_mtp() == "" and calls == [
              ["systemctl", "--user", "unmask", "gvfs-mtp-volume-monitor.service"],
              ["systemctl", "--user", "start", "gvfs-mtp-volume-monitor.service"]],
          calls)
finally:
    oyarsa.subprocess.run = real_run

real_installed = oyarsa.gvfs_mtp_installed
real_disabled = oyarsa.gvfs_mtp_disabled
real_disable = oyarsa.disable_gvfs_mtp
real_enable = oyarsa.enable_gvfs_mtp
real_release = oyarsa.release_gvfs_mtp_mounts
real_owned = w._gvfs_mtp_owned
saved_cfg = {key: w.config.get(key) for key in
             ("gvfs_mtp_auto", "gvfs_mtp_asked", "gvfs_mtp_restore")}
saved_no_mtp = os.environ.pop("OYARSA_NO_MTP", None)
armed = []
state = {"disabled": False}

def fake_disable():
    armed.append("off")
    return ""

def fake_enable():
    armed.append("on")
    return ""

class _Box:
    def __init__(self, clicked):
        self._clicked = clicked

    def clickedButton(self):
        return self._clicked

try:
    oyarsa.gvfs_mtp_installed = lambda: True
    oyarsa.gvfs_mtp_disabled = lambda: state["disabled"]
    oyarsa.disable_gvfs_mtp = fake_disable
    oyarsa.enable_gvfs_mtp = fake_enable
    oyarsa.release_gvfs_mtp_mounts = lambda: (0, [])

    w._gvfs_mtp_owned = False
    w.config["gvfs_mtp_auto"] = True
    w.config["gvfs_mtp_asked"] = True
    w.config["gvfs_mtp_restore"] = False
    armed.clear()
    w._prepare_gvfs_for_session()
    check("auto mode masks gvfs before the mount daemon starts",
          armed == ["off"] and w._gvfs_mtp_owned and w.config["gvfs_mtp_restore"],
          armed)

    armed.clear()
    w._restore_gvfs_mtp()
    check("a real quit puts gvfs back and clears the crash marker",
          armed == ["on"] and not w._gvfs_mtp_owned
          and not w.config["gvfs_mtp_restore"], armed)
    armed.clear()
    w._restore_gvfs_mtp()
    check("a mask this app did not make is left alone", armed == [], armed)

    w.config["gvfs_mtp_auto"] = False
    w.config["gvfs_mtp_asked"] = False
    w.config["gvfs_mtp_restore"] = False
    w._gvfs_mtp_owned = False
    armed.clear()
    turn_off = object()
    w._gvfs_first_start_answered(_Box(turn_off), turn_off)
    check("the first answer turns the automatic handoff on",
          w.config["gvfs_mtp_auto"] and w.config["gvfs_mtp_asked"]
          and armed == ["off"],
          (w.config["gvfs_mtp_auto"], w.config["gvfs_mtp_asked"], armed))

    w.config["gvfs_mtp_auto"] = True
    w.config["gvfs_mtp_asked"] = True
    w.config["gvfs_mtp_restore"] = False
    w._gvfs_mtp_owned = False
    armed.clear()
    w._gvfs_first_start_answered(_Box(None), turn_off)
    check("keeping gvfs on is remembered and changes nothing",
          not w.config["gvfs_mtp_auto"] and w.config["gvfs_mtp_asked"]
          and armed == [], (w.config["gvfs_mtp_auto"], armed))

    state["disabled"] = True
    w.config["gvfs_mtp_auto"] = False
    w.config["gvfs_mtp_asked"] = False
    w.config["gvfs_mtp_restore"] = False
    w._gvfs_mtp_owned = False
    armed.clear()
    w._gvfs_first_start_answered(_Box(turn_off), turn_off)
    check("the first answer adopts a watcher that is already off",
          w._gvfs_mtp_owned and w.config["gvfs_mtp_restore"]
          and w.config["gvfs_mtp_auto"] and w.config["gvfs_mtp_asked"]
          and armed == [],
          (armed, w._gvfs_mtp_owned, w.config["gvfs_mtp_restore"]))
    armed.clear()
    w._restore_gvfs_mtp()
    check("the adopted watcher is turned back on at quit",
          armed == ["on"] and not w.config["gvfs_mtp_restore"], armed)

    state["disabled"] = True
    w.config["gvfs_mtp_auto"] = True
    w.config["gvfs_mtp_restore"] = False
    w._gvfs_mtp_owned = False
    armed.clear()
    w.sync_gvfs_setting()
    check("turning the Preferences choice on adopts a watcher that is already off",
          w._gvfs_mtp_owned and w.config["gvfs_mtp_restore"] and armed == [],
          (armed, w._gvfs_mtp_owned, w.config["gvfs_mtp_restore"]))
    armed.clear()
    w._restore_gvfs_mtp()
    check("the Preferences adoption is restored at quit",
          armed == ["on"] and not w.config["gvfs_mtp_restore"], armed)

    w.config["gvfs_mtp_auto"] = False
    w.config["gvfs_mtp_restore"] = True
    w._gvfs_mtp_owned = True
    state["disabled"] = True
    armed.clear()
    w.sync_gvfs_setting()
    check("turning the Preferences choice off restores gvfs at once",
          armed == ["on"] and not w.config["gvfs_mtp_restore"]
          and not w._gvfs_mtp_owned, armed)

    w.config["gvfs_mtp_auto"] = False
    w.config["gvfs_mtp_restore"] = True
    w._gvfs_mtp_owned = False
    state["disabled"] = True
    armed.clear()
    w._prepare_gvfs_for_session()
    check("a mask left by a crash is restored on the next start",
          armed == ["on"] and not w.config["gvfs_mtp_restore"], armed)
finally:
    oyarsa.gvfs_mtp_installed = real_installed
    oyarsa.gvfs_mtp_disabled = real_disabled
    oyarsa.disable_gvfs_mtp = real_disable
    oyarsa.enable_gvfs_mtp = real_enable
    oyarsa.release_gvfs_mtp_mounts = real_release
    w._gvfs_mtp_owned = real_owned
    for key, value in saved_cfg.items():
        w.config[key] = value
    if saved_no_mtp is not None:
        os.environ["OYARSA_NO_MTP"] = saved_no_mtp
    oyarsa.save_config(w.config)

# ------------------------------------------------- gvfs takeover of a player
section("gvfs takeover of a connected player")

real_run = oyarsa.subprocess.run
real_release = oyarsa.release_gvfs_mtp_mounts
real_start = w._start_mtp_mount_daemon
real_stop = w._stop_mtp_mount_daemon
real_installed = oyarsa.gvfs_mtp_installed
real_disabled = oyarsa.gvfs_mtp_disabled
real_disable = oyarsa.disable_gvfs_mtp
real_owned = w._gvfs_mtp_owned
saved_cfg = {key: w.config.get(key) for key in
             ("gvfs_mtp_auto", "gvfs_mtp_asked", "gvfs_mtp_restore")}
saved_daemon = w._mtp_daemon
calls = []


class _GioDone:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


def fake_gio(args, **kwargs):
    calls.append(list(args))
    if args[:3] == ["gio", "mount", "-l"]:
        # the shape `gio mount -l` prints: a volume line, then the volume mount
        # and its shadow mount for the same player, then a file mount
        return _GioDone(stdout=(
            "Volume(0): WALKMAN\n"
            "  Type: GProxyVolume (GProxyVolumeMonitorMTP)\n"
            "Mount(0): WALKMAN -> mtp://[usb:001,008]/\n"
            "  Type: GProxyMount (GProxyVolumeMonitorMTP)\n"
            "Mount(1): mtp -> mtp://[usb:001,008]/\n"
            "  Type: GDaemonMount\n"
            "Mount(2): Seagate3TB -> file:///media/rba/Seagate3TB\n"
            "  Type: GProxyMount (GProxyVolumeMonitorUDisks2)\n"))
    return _GioDone()


try:
    oyarsa.subprocess.run = fake_gio
    check("gvfs's listing gives each mtp location once, and no file mount",
          oyarsa.gvfs_mtp_uris() == ["mtp://[usb:001,008]/"],
          oyarsa.gvfs_mtp_uris())
    calls.clear()
    unmounted, errors = oyarsa.release_gvfs_mtp_mounts()
    check("a player gvfs holds is unmounted once, and a file mount is not touched",
          unmounted == 1 and errors == []
          and ["gio", "mount", "-u", "mtp://[usb:001,008]/"] in calls
          and not any("file:///media" in " ".join(c) for c in calls),
          (unmounted, errors, calls))

    def fake_gio_gone(args, **kwargs):
        calls.append(list(args))
        if args[:3] == ["gio", "mount", "-l"]:
            return _GioDone(stdout="Mount(0): WALKMAN -> mtp://[usb:001,008]/\n")
        return _GioDone(returncode=1, stderr=(
            "gio: mtp://[usb:001,008]/: The specified location is not mounted"))

    oyarsa.subprocess.run = fake_gio_gone
    unmounted, errors = oyarsa.release_gvfs_mtp_mounts()
    check("a player that leaves between the listing and the call is not an error",
          unmounted == 0 and errors == [], (unmounted, errors))

    def fake_gio_refused(args, **kwargs):
        calls.append(list(args))
        if args[:3] == ["gio", "mount", "-l"]:
            return _GioDone(stdout="Mount(0): WALKMAN -> mtp://[usb:001,008]/\n")
        return _GioDone(returncode=1, stderr="gio: operation failed")

    oyarsa.subprocess.run = fake_gio_refused
    unmounted, errors = oyarsa.release_gvfs_mtp_mounts()
    check("an unmount gvfs refuses is reported",
          unmounted == 0 and errors == ["gio: operation failed"],
          (unmounted, errors))
finally:
    oyarsa.subprocess.run = real_run

order = []
messages = []
real_process = oyarsa._process_running
real_notify = w.notify


def fake_release():
    order.append("release")
    return 1, []


def fake_release_failed():
    order.append("release")
    return 0, ["gio failed"]


class _Daemon:
    def poll(self):
        return None


def fake_start():
    order.append("start")
    w._mtp_daemon = _Daemon()


def fake_stop():
    order.append("stop")
    w._mtp_daemon = None


try:
    oyarsa.gvfs_mtp_installed = lambda: True
    oyarsa.gvfs_mtp_disabled = lambda: True      # already off, so it is adopted
    oyarsa.release_gvfs_mtp_mounts = fake_release
    oyarsa._process_running = lambda name: False
    w.notify = lambda msg: messages.append(msg)
    w._start_mtp_mount_daemon = fake_start
    w._stop_mtp_mount_daemon = fake_stop

    w._gvfs_mtp_owned = False
    w.config["gvfs_mtp_auto"] = True
    w.config["gvfs_mtp_asked"] = True
    w.config["gvfs_mtp_restore"] = False
    w._mtp_daemon = _Daemon()
    order.clear()
    w._disable_gvfs_for_session()
    check("a player gvfs already holds is released, and the daemon scans again",
          order == ["release", "stop", "start"] and w._gvfs_mtp_owned
          and w.config["gvfs_mtp_restore"], order)

    order.clear()
    oyarsa.gvfs_mtp_disabled = lambda: False
    oyarsa.disable_gvfs_mtp = lambda: (order.append("mask"), "")[1]
    w._mtp_daemon = _Daemon()
    w._gvfs_mtp_owned = False
    w.config["gvfs_mtp_auto"] = True
    w.config["gvfs_mtp_asked"] = True
    w.config["gvfs_mtp_restore"] = False
    w._disable_gvfs_for_session()
    check("a watcher that is on is masked, its player released, and the daemon rescans",
          order == ["mask", "release", "stop", "start"] and w._gvfs_mtp_owned
          and w.config["gvfs_mtp_restore"], order)
    oyarsa.gvfs_mtp_disabled = lambda: True

    order.clear()
    w._mtp_daemon = _Daemon()
    w._gvfs_mtp_owned = False
    w.config["gvfs_mtp_auto"] = False
    w.config["gvfs_mtp_asked"] = False
    w.config["gvfs_mtp_restore"] = False
    turn_off = object()
    w._gvfs_first_start_answered(_Box(turn_off), turn_off)
    check("the first answer takes over a player that was already connected",
          order == ["release", "stop", "start"]
          and w.config["gvfs_mtp_auto"] and w.config["gvfs_mtp_restore"],
          (order, w.config["gvfs_mtp_auto"], w.config["gvfs_mtp_restore"]))

    order.clear()
    messages.clear()
    oyarsa._process_running = lambda name: True
    w._mtp_daemon = None
    w._gvfs_mtp_owned = False
    w.config["gvfs_mtp_auto"] = True
    w.config["gvfs_mtp_restore"] = True
    w._disable_gvfs_for_session()
    check("a daemon this app did not start is not restarted, and the user is told to replug",
          order == ["release"] and any("another mtp-mountd" in m for m in messages),
          (order, messages))
    oyarsa._process_running = lambda name: False

    order.clear()
    w._mtp_daemon = _Daemon()
    oyarsa.DEVICE_CLAIMS.claim(HOME, "takeover-test", "Copying")
    try:
        w._disable_gvfs_for_session()
    finally:
        oyarsa.DEVICE_CLAIMS.release("takeover-test")
    check("a running copy is not interrupted by the takeover",
          order == ["release"] and w._mtp_daemon is not None, order)

    order.clear()
    messages.clear()
    oyarsa.release_gvfs_mtp_mounts = fake_release_failed
    w._mtp_daemon = _Daemon()
    w._gvfs_mtp_owned = False
    w.config["gvfs_mtp_auto"] = True
    w.config["gvfs_mtp_restore"] = True
    w._disable_gvfs_for_session()
    check("a release that gvfs refuses says to replug",
          order == ["release"] and any("Unplug it and plug it in again" in m
                                       for m in messages),
          (order, messages))
finally:
    oyarsa.release_gvfs_mtp_mounts = real_release
    oyarsa._process_running = real_process
    w.notify = real_notify
    w._start_mtp_mount_daemon = real_start
    w._stop_mtp_mount_daemon = real_stop
    oyarsa.gvfs_mtp_installed = real_installed
    oyarsa.gvfs_mtp_disabled = real_disabled
    oyarsa.disable_gvfs_mtp = real_disable
    w._gvfs_mtp_owned = real_owned
    w._mtp_daemon = saved_daemon
    for key, value in saved_cfg.items():
        w.config[key] = value
    oyarsa.save_config(w.config)

# ---------------------------------------------------------------- device cards
section("device cards")


# A busy MTP mount blinks out of the listing while a read or copy is in flight, and
# the app used to take the card back and announce the same device again afterwards -
# and again on every relaunch. That stacked identical "Connected" cards.
class _QuietTabs:
    def set_devices(self, listed, new=()):
        pass

    def refresh_status(self):
        pass


test_device = oyarsa.Device(id="mtp:host=Test_Phone", name="Test Phone",
                             kind="mtp", root=HOME)
current_device = [test_device]
present = {"on": True}
real_detection = oyarsa.detect_devices
oyarsa.detect_devices = lambda: list(current_device) if present["on"] else []
real_claims = oyarsa.DEVICE_CLAIMS
oyarsa.DEVICE_CLAIMS = oyarsa.DeviceClaims()
real_sync_tab, real_devices_tab = w.sync_tab, w.devices_tab
real_notify, real_close = w.device_notify, w.close_device_notification
announced, closed = [], []
w.sync_tab = _QuietTabs()
w.devices_tab = _QuietTabs()
w.device_notify = lambda device_id, name, message, timeout=5000, status=None: \
    announced.append((device_id, message))
w.close_device_notification = lambda device_id: closed.append(device_id)
clock = [500.0]


def poll_devices():
    w.poll_devices(now=clock[0])


def reset_cards(known_before=()):
    w._known, w._polled, w._missing_polls = {}, False, {}
    w._device_name_seen, w._device_roots = {}, {}
    w._device_absent, w._device_last_seen = {}, {}
    w._device_known_before, w._devices_started = set(known_before), False
    w._devices_started_at = 0.0
    announced.clear()
    closed.clear()
    clock[0] += 1.0


# a relaunch while the device is still plugged in: it was there at the last run
present["on"] = True
w.config["devices_present"] = ["mtp:host=Test_Phone"]
reset_cards(known_before=["mtp:host=Test_Phone"])
poll_devices()
check("a relaunch with the same device still plugged in is not announced again",
      announced == [], announced)
# the mount can list a moment after launch: still the same connection
present["on"] = False
reset_cards(known_before=["mtp:host=Test_Phone"])
poll_devices()
present["on"] = True
clock[0] += 3.0
poll_devices()
check("a mount that lists just after launch is not announced again",
      announced == [], announced)
# a device plugged in well after launch is a new connection
present["on"] = False
reset_cards(known_before=["mtp:host=Test_Phone"])
poll_devices()
present["on"] = True
clock[0] += oyarsa.DEVICE_STARTUP_GRACE + 1
poll_devices()
check("a device plugged in after the startup grace is announced",
      len(announced) == 1, announced)
# a device that was not there at the last run is a new connection
present["on"] = True
w.config["devices_present"] = []
reset_cards()
poll_devices()
check("plugging a device in announces it once",
      announced == [("mtp:host=Test_Phone", "Connected")], announced)
# it blinks out while busy: two missing polls is "gone" for the tabs, but the card
# stays and the return is the same connection
present["on"] = False
for _ in range(3):
    clock[0] += 1.0
    poll_devices()
present["on"] = True
clock[0] += 1.0
poll_devices()
check("a dropout while the device is busy does not announce it again",
      len(announced) == 1 and closed == [], (announced, closed))
check("the devices present are kept current for the next launch",
      w.config.get("devices_present") == ["mtp:host=Test_Phone"],
      w.config.get("devices_present"))
# a session that never sees the device clears what was remembered, so the next
# launch announces a device that is plugged in then
present["on"] = False
for _ in range(2):
    clock[0] += 1.0
    poll_devices()
check("a session without the device clears the remembered presence",
      w.config.get("devices_present") == [], w.config.get("devices_present"))
# a real unplug keeps the card while the device has only just gone...
check("the card is kept while the device is only briefly away", closed == [], closed)
clock[0] += oyarsa.DEVICE_CARD_GRACE + 1
poll_devices()
check("a device that stays away loses its card",
      closed == ["mtp:host=Test_Phone"], closed)
# ... and one that has been away for minutes is a new connection when it is back
clock[0] += oyarsa.DEVICE_REANNOUNCE_AFTER
present["on"] = True
clock[0] += 1.0
poll_devices()
check("a device that has been away for a long time is announced again",
      len(announced) == 2, announced)
# a quick replug stays the same connection
present["on"] = False
for _ in range(2):
    clock[0] += 1.0
    poll_devices()
present["on"] = True
clock[0] += 1.0
poll_devices()
check("a quick replug does not stack another Connected card",
      len(announced) == 2, announced)
# A Walkman-style mount can stay away for about a minute and come back, over and
# over. Taking the card back must not turn each return into a new connection.
for _ in range(10):
    present["on"] = False
    for _ in range(2):
        clock[0] += 1.0
        poll_devices()
    clock[0] += oyarsa.DEVICE_CARD_GRACE + 1
    poll_devices()
    present["on"] = True
    clock[0] += 1.0
    poll_devices()
check("repeated minute-long dropouts are not announced again",
      len(announced) == 2, announced)
# A remount can return under a new gvfs id; the name is the same connection.
current_device[0] = oyarsa.Device(id="mtp:host=Test_Phone_2", name="Test Phone",
                                   kind="mtp", root=HOME)
clock[0] += 2.0
poll_devices()
check("a remount under a new MTP id does not announce the same device again",
      len(announced) == 2, announced)
# A device connected at launch never gets a "Connected" card. It comes back under
# a new id after a long gap: still the same connection, not a new one.
current_device[0] = test_device
present["on"] = True
reset_cards(known_before=[test_device.id])
poll_devices()
present["on"] = False
for _ in range(2):
    clock[0] += 1.0
    poll_devices()
clock[0] += oyarsa.DEVICE_CARD_GRACE + 1
poll_devices()
current_device[0] = oyarsa.Device(id="mtp:host=Test_Phone_2", name="Test Phone",
                                   kind="mtp", root=HOME)
present["on"] = True
clock[0] += 1.0
poll_devices()
check("a device connected at launch stays quiet under a new id",
      announced == [], announced)
# A device connected at launch never gets a "Connected" card. A sync can hold it
# while the mount leaves the listing for more than a minute.
current_device[0] = test_device
present["on"] = True
w.config["devices_present"] = [test_device.id]
reset_cards(known_before=[test_device.id])
poll_devices()
check("a device connected at launch is not announced", announced == [], announced)
owner = ("device-cards-sync", 1)
oyarsa.DEVICE_CLAIMS.claim(test_device.root, owner, "Syncing Test Phone\u2026")
present["on"] = False
for _ in range(2):
    clock[0] += 1.0
    poll_devices()
clock[0] += oyarsa.DEVICE_CARD_GRACE + 1
poll_devices()
check("a sync keeps its device when the mount leaves the listing",
      announced == [] and closed == [] and list(w._known) == [test_device.id],
      (announced, closed, list(w._known)))
# The mount can come back with both a new id and a new name while the sync runs.
current_device[0] = oyarsa.Device(id="mtp:host=Test_Phone_2", name="WALKMAN",
                                   kind="mtp", root=HOME)
present["on"] = True
clock[0] += 1.0
poll_devices()
check("a mount that changes id and name during a sync is not announced",
      announced == [], announced)
oyarsa.DEVICE_CLAIMS.release(owner)
present["on"] = False
for _ in range(2):
    clock[0] += 1.0
    poll_devices()
check("the card stays for the grace after the sync", closed == [], closed)
clock[0] += oyarsa.DEVICE_CARD_GRACE + 1
poll_devices()
check("the card closes after the task when the device stays away",
      "mtp:host=Test_Phone_2" in closed, closed)
present["on"] = True
clock[0] += 1.0
poll_devices()
check("a quick return after that is not announced again",
      announced == [], announced)
w.config.pop("devices_present", None)
oyarsa.detect_devices = real_detection
oyarsa.DEVICE_CLAIMS = real_claims
w.sync_tab, w.devices_tab = real_sync_tab, real_devices_tab
w.device_notify, w.close_device_notification = real_notify, real_close
w._known, w._polled, w._missing_polls = {}, False, {}
w._device_name_seen, w._device_roots = {}, {}
w._device_absent, w._device_last_seen = {}, {}
w._device_known_before, w._devices_started = set(), False
w.poll_devices()                     # settle with the suite's empty device list
# a failed update must not add a second card next to the device's own
real_send = oyarsa.send_replaceable_notification
real_tray = w._tray
balloons = []


class _Tray:
    @staticmethod
    def isVisible():
        return True

    @staticmethod
    def showMessage(*args):
        balloons.append(args)


oyarsa.send_replaceable_notification = lambda *a, **k: 0
w._tray = _Tray()
w._device_notes = {"dev-1": 77}
w.device_notify("dev-1", "Phone", "Syncing\u2026", 6000)
check("a failed update does not add a second card beside a device's card",
      balloons == [], balloons)
w._device_notes = {}
w.device_notify("dev-1", "Phone", "Connected", 4000)
check("without a notification server the tray balloon is still used",
      len(balloons) == 1, balloons)
oyarsa.send_replaceable_notification = real_send
w._tray = real_tray

# ---------------------------------------------------------------- scrobbling
section("listenbrainz scrobbling")

check("a 40-second track needs 20 seconds", oyarsa.scrobble_needed(40) == 20)
check("a three-minute track counts at 90 seconds", oyarsa.scrobble_needed(180) == 90)
check("a nine-minute track counts at four minutes", oyarsa.scrobble_needed(540) == 240)
check("anything under 30 seconds never counts", oyarsa.scrobble_needed(20) <= 0)

entry = {"artist": "A", "title": "T", "album": "R", "duration": 200,
         "timestamp": 1700000000}
listen = oyarsa.listenbrainz_listen(entry)
meta = listen.get("track_metadata", {})
check("a listen carries artist, title, release and duration",
      listen.get("listened_at") == 1700000000 and meta.get("artist_name") == "A"
      and meta.get("track_name") == "T" and meta.get("release_name") == "R"
      and meta.get("additional_info", {}).get("duration_ms") == 200000, listen)

sent = {}
real_lb = oyarsa.lb_request

def fake_lb(path, payload=None, token="", timeout=20):
    sent["path"], sent["payload"], sent["token"] = path, payload, token
    return {}

try:
    oyarsa.lb_request = fake_lb
    count, error = oyarsa.listenbrainz_submit("tok", [entry])
    check("one queued play is submitted as a single listen",
          count == 1 and not error and sent["payload"]["listen_type"] == "single"
          and sent["path"] == "/1/submit-listens" and sent["token"] == "tok", sent)
    count, error = oyarsa.listenbrainz_submit("tok", [entry, dict(entry)])
    check("more than one queued play is sent as an import",
          count == 2 and not error and sent["payload"]["listen_type"] == "import", sent)
    check("no token means nothing is sent",
          oyarsa.listenbrainz_submit("", [entry])[0] == 0)

    def fake_validate(path, payload=None, token="", timeout=20):
        return {"valid": True, "user_name": "listener"}
    oyarsa.lb_request = fake_validate
    check("a valid token returns the profile name",
          oyarsa.listenbrainz_validate("t") == ("listener", ""))
finally:
    oyarsa.lb_request = real_lb

check("the token is kept out of settings backups and exports",
      "listenbrainz_token" in oyarsa.SETTINGS_SECRET_KEYS
      and "listenbrainz_token" in oyarsa.SETTINGS_EXPORT_SKIP)

import io as _io
import urllib.error as _ue

def _lb_http_error(code, body):
    return _ue.HTTPError("https://api.listenbrainz.org/1/submit-listens", code,
                         "error", {}, _io.BytesIO(body))

check("an unverified account reports the server's reason, not “bad token”",
      oyarsa.lb_error_text(_lb_http_error(
          401, b'{"code":401,"error":"The listens were rejected because your MetaBrainz '
               b'account does not have a verified email address."}'))
      .startswith("The listens were rejected because your MetaBrainz"),
      oyarsa.lb_error_text(_lb_http_error(401, b'{"code":401,"error":"x"}')))
check("a 401 without a body still points at the token and names the status",
      (lambda msg: "Reset token" in msg and "HTTP 401" in msg)(
          oyarsa.lb_error_text(_lb_http_error(401, b""))))
check("a server message is capped so a tooltip stays readable",
      (lambda msg: len(msg) == 401 and msg.endswith("…"))(
          oyarsa.lb_error_text(_lb_http_error(400, b'{"error":"' + b"x" * 600 + b'"}'))))
check("a browser-check page says to wait, not “not JSON”",
      "Wait a minute" in oyarsa._lb_reply_text(
          b"<!DOCTYPE html><title>Verifying your browser</title>", "text/html"))
check("a sign-in page is reported as a web page, not shown as HTML",
      "web page" in oyarsa._lb_reply_text(b"<html><body>Sign in</body></html>",
                                            "text/html"))
check("a plain-text reply gets a simple message",
      "not data" in oyarsa._lb_reply_text(b"upstream timeout", "text/plain"))
check("a 500 says the problem is on the ListenBrainz side",
      "problem on its side" in oyarsa.lb_error_text(_lb_http_error(500, b"")))
check("a 503 is not reported as a token problem",
      "token" not in oyarsa.lb_error_text(_lb_http_error(503, b"")))
check("a 403 browser-check body is not called a token problem",
      "checking the app" in oyarsa.lb_error_text(
          _lb_http_error(403, b"<html><title>Just a moment...</title></html>"))
      and "token" not in oyarsa.lb_error_text(
          _lb_http_error(403, b"<html><title>Just a moment...</title></html>")))
check("a 503 browser-check body says ListenBrainz is checking the app",
      "checking the app" in oyarsa.lb_error_text(
          _lb_http_error(503, b"<html><title>Verifying your browser</title></html>")))
check("a DNS failure points at the internet connection",
      "internet connection" in oyarsa.lb_error_text(
          _ue.URLError("Name or service not known")))
check("a timeout says ListenBrainz did not answer",
      "did not answer" in oyarsa.lb_error_text(
          "TimeoutError: The read operation timed out"))
check("a friendly reply error is not buried under “ValueError”",
      oyarsa.lb_error_text("ValueError: ListenBrainz is checking the app. Wait a minute.")
      == "ListenBrainz is checking the app. Wait a minute.")
check("a closed connection is not shown as a traceback",
      "closed" in oyarsa.lb_error_text(
          "http.client.RemoteDisconnected: Remote end closed connection without response"))
check("an unknown technical line becomes a plain message",
      oyarsa.lb_error_text("http.client.BadStatusLine: ''")
      == "ListenBrainz did not answer as expected. Try again in a minute.")

class _CutBody(_io.BytesIO):
    def read(self, *_args):
        import http.client
        raise http.client.IncompleteRead(b"partial")

check("a cut-off error body falls back instead of raising in a Qt slot",
      "Reset token" in oyarsa.lb_error_text(
          _ue.HTTPError("https://api.listenbrainz.org", 401, "x", {}, _CutBody())))
check("a 401 seen as a worker traceback still points at the token",
      "Reset token" in oyarsa.lb_error_text(
          "Traceback (most recent call last):\n  ...\nHTTPError: HTTP Error 401: Unauthorized"))

check("Scrobbling is the last section in the strip order",
      [key for key, _tip in oyarsa.LIBRARY_SECTIONS][-1] == "scrobbling")
check("auto-send is on for a fresh install",
      oyarsa.DEFAULT_CONFIG.get("scrobble_autosend") is True)

from PySide6.QtWidgets import QApplication as _QApp
if _QApp.instance() is not None:
    _panel = oyarsa.ScrobblingPanel(None)
    _slow = oyarsa.Worker(lambda progress, log, cancel: time.sleep(5), _panel)
    _slow.start()
    _panel._worker = _slow
    _began = time.monotonic()
    _panel.stop()
    check("closing during a profile read stops the panel worker",
          _panel._worker is None and time.monotonic() - _began < 2.5)
    _panel = oyarsa.ScrobblingPanel(None)
    check("a Scrobbling panel with no scrobbler disables Connect",
          not _panel.connect_btn.isEnabled())
    w.config["listenbrainz_token"] = "saved-token"
    w.config["listenbrainz_user"] = ""
    _panel.set_scrobbler(w.scrobbler)
    check("attaching the scrobbler enables Connect again",
          _panel.connect_btn.isEnabled() and _panel.connect_btn.text() == "Reconnect…",
          (_panel.connect_btn.isEnabled(), _panel.connect_btn.text()))
    prompts = []
    real_get_text = oyarsa.QInputDialog.getText
    oyarsa.QInputDialog.getText = staticmethod(
        lambda *args, **kwargs: (prompts.append(args[4] if len(args) > 4 else ""),
                                 ("", False))[1])
    try:
        _panel.connect_btn.click()
    finally:
        oyarsa.QInputDialog.getText = real_get_text
    check("pressing Reconnect opens the token prompt with the saved token",
          prompts == ["saved-token"], prompts)

    class _BusyConnect:
        def isRunning(self):
            return True

    _panel._connect_worker = _BusyConnect()
    _panel.refresh()
    before = len(prompts)
    _panel.connect()
    check("a second Connect click is ignored while the token check runs",
          not _panel.connect_btn.isEnabled() and len(prompts) == before,
          (prompts, _panel.connect_btn.isEnabled()))
    _panel._connect_worker = None
    _panel.refresh()
    w.config["listenbrainz_token"] = ""
    w.config["listenbrainz_user"] = ""
    _panel.set_scrobbler(None)
    _panel.stop()
    _panel.deleteLater()

seen_stats = {}
real_stats_lb = oyarsa.lb_request

def fake_stats(path, payload=None, token="", timeout=20):
    seen_stats["path"] = path
    if path.endswith("/artists?range=week&count=25"):
        return {"payload": {"artists": [{"artist_name": "A", "listen_count": 7}],
                            "last_updated": 1700000000}}
    return {"payload": {"recordings": [{"track_name": "T", "artist_name": "A",
                                         "listen_count": 3}],
                        "last_updated": 1700000001}}

try:
    oyarsa.lb_request = fake_stats
    rows, error, updated = oyarsa.listenbrainz_stats("u", "artists", "week")
    check("stats read top artists with play counts",
          rows == [{"name": "A", "detail": "", "plays": 7}]
          and not error and updated == 1700000000, rows)
    rows, error, updated = oyarsa.listenbrainz_stats("u", "recordings", "month")
    check("stats read top songs with the artist and the request carries the range",
          rows == [{"name": "T", "detail": "A", "plays": 3}]
          and "range=month" in seen_stats.get("path", "")
          and "/stats/user/u/recordings" in seen_stats.get("path", ""), rows)
    oyarsa.lb_request = lambda *a, **k: {}
    check("a 204 reply says the stats are not calculated yet, and is not an error",
          oyarsa.listenbrainz_stats("u", "artists", "week") == ([], "", -1))
    oyarsa.lb_request = lambda *a, **k: {"payload": {"artists": [],
                                                     "last_updated": 1700000000}}
    check("computed stats with no rows keep the update time",
          oyarsa.listenbrainz_stats("u", "artists", "week") == ([], "", 1700000000))
finally:
    oyarsa.lb_request = real_stats_lb

check("a 204 taste says ListenBrainz has not calculated the stats",
      oyarsa.lb_stats_status([], "", -1, [], "", -1)[0].startswith(
          "ListenBrainz has not calculated these stats yet"))
check("a computed empty taste says there are no plays in the range",
      oyarsa.lb_stats_status([], "", 1700000000, [], "", 1700000001)[0].startswith(
          "No plays in this range"))
check("a stats error is passed through and marked for a retry",
      oyarsa.lb_stats_status([], "slow down", 0, [], "", 0) == ("slow down", True))
check("one missing stats table is still not calculated",
      oyarsa.lb_stats_status([], "", -1, [], "", 0)[0].startswith(
          "ListenBrainz has not calculated these stats yet"))
check("a full taste names both counts and the update time",
      "2 artists and 1 song" in oyarsa.lb_stats_status(
          [{"name": "A"}, {"name": "B"}], "", 1700000000,
          [{"name": "T"}], "", 1700000001)[0])


# ---------------------------------------------------------------- sort-as tags
section("sort-as tags")
main_window = w          # the wave writer below reuses the name w
sort_path = os.path.join(HOME, "sort-as.wav")
with wave.open(sort_path, "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(8000)
    w.writeframes(b"\0\0" * 800)
raw_sort = mutagen.File(sort_path)
if raw_sort.tags is None:
    raw_sort.add_tags()
raw_sort.tags.add(mutagen.id3.TSOP(encoding=3, text=["Sorted Artist"]))
raw_sort.tags.add(mutagen.id3.TSO2(encoding=3, text=["Sorted Album Artist"]))
raw_sort.save()

sort_ext = oyarsa.read_extended(sort_path)
check("sort frames are read as extended tags",
      sort_ext.get("artistsort") == "Sorted Artist"
      and sort_ext.get("albumartistsort") == "Sorted Album Artist", sort_ext)
check("every common sort field maps to an ID3 frame and an MP4 atom",
      {"titlesort", "artistsort", "albumsort", "albumartistsort", "composersort"}
      <= set(oyarsa.EXT_SORT_FRAMES)
      and {"titlesort", "artistsort", "albumsort", "albumartistsort",
           "composersort", "showsort"} <= set(oyarsa.EXT_SORT_MP4))
check("extended keys canonicalise only the sort fields",
      oyarsa.canonical_ext_key("ARTISTSORT") == "artistsort"
      and oyarsa.canonical_ext_key("artistsort", ["ARTISTSORT"]) == "ARTISTSORT"
      and oyarsa.canonical_ext_key("Mood", ["mood"]) == "Mood"
      and oyarsa.canonical_ext_key("mood") == "mood"
      and oyarsa.ext_key_equal("ARTISTSORT", "artistsort")
      and not oyarsa.ext_key_equal("MOOD", "mood"))

oyarsa.write_extended(sort_path, {"artistsort": "New Sort", "titlesort": "New Title"})
sort_ext = oyarsa.read_extended(sort_path)
raw_sort = mutagen.File(sort_path)
check("a sort tag writes its own frame, not a TXXX",
      sort_ext.get("artistsort") == "New Sort"
      and sort_ext.get("titlesort") == "New Title"
      and "TSOP" in raw_sort.tags and "TSOT" in raw_sort.tags
      and "TXXX:artistsort" not in raw_sort.tags, sorted(raw_sort.tags.keys()))
oyarsa.write_extended(sort_path, {"artistsort": ""})
check("clearing a sort tag removes it",
      "artistsort" not in oyarsa.read_extended(sort_path))
oyarsa.write_tags(sort_path, {"title": "Core Save"})
check("a core tag save keeps the sort frame",
      oyarsa.read_extended(sort_path).get("titlesort") == "New Title"
      and oyarsa.read_tags(sort_path).get("title") == "Core Save",
      (oyarsa.read_extended(sort_path), oyarsa.read_tags(sort_path).get("title")))

# other free-form keys stay case-sensitive, as ID3 TXXX descriptions are
distinct = os.path.join(HOME, "sort-distinct.wav")
shutil.copyfile(sort_path, distinct)
raw_distinct = mutagen.File(distinct)
raw_distinct.tags.add(mutagen.id3.TXXX(encoding=3, desc="MOOD", text=["Upper mood"]))
raw_distinct.tags.add(mutagen.id3.TXXX(encoding=3, desc="mood", text=["Lower mood"]))
raw_distinct.save()
oyarsa.write_extended(distinct, {"MOOD": "New upper"})
moods = {f.desc: list(f.text) for f in mutagen.File(distinct).tags.getall("TXXX")
         if f.desc and f.desc.lower() == "mood"}
check("editing one free-form key leaves a differently-cased key alone",
      moods == {"MOOD": ["New upper"], "mood": ["Lower mood"]}, moods)
oyarsa.write_extended(sort_path, {"mood": "calm"})
check("free-form tags still use TXXX",
      oyarsa.read_extended(sort_path).get("mood") == "calm")

# The same fields exist as MP4 atoms and Vorbis comments: write, read, clear.
m4a_sort = os.path.join(HOME, "sort-tags.m4a")
shutil.copyfile(AB_CH1, m4a_sort)
oyarsa.write_extended(m4a_sort, {"artistsort": "Sorted Atom", "showsort": "Sorted Show"})
raw_m4a = mutagen.File(m4a_sort)
m4a_ext = oyarsa.read_extended(m4a_sort)
check("MP4 sort tags round-trip through their own atoms",
      m4a_ext.get("artistsort") == "Sorted Atom"
      and m4a_ext.get("showsort") == "Sorted Show"
      and "soar" in raw_m4a.tags and "sosn" in raw_m4a.tags,
      (m4a_ext, sorted(raw_m4a.tags.keys())))
oyarsa.write_extended(m4a_sort, {"artistsort": ""})
check("clearing an MP4 sort tag removes the atom",
      "artistsort" not in oyarsa.read_extended(m4a_sort))

flac_sort = os.path.join(HOME, "sort-tags.flac")
shutil.copyfile(FLAC1, flac_sort)
raw_flac = mutagen.File(flac_sort)
raw_flac["ARTISTSORT"] = ["Uppercase Sort"]
raw_flac.save()
check("a Vorbis ARTISTSORT reads as the friendly sort key",
      oyarsa.read_extended(flac_sort).get("artistsort") == "Uppercase Sort",
      oyarsa.read_extended(flac_sort))
oyarsa.write_extended(flac_sort, {"artistsort": "Lowercase Sort"})
check("rewriting a Vorbis sort tag keeps one value",
      oyarsa.read_extended(flac_sort).get("artistsort") == "Lowercase Sort"
      and sum(1 for k in mutagen.File(flac_sort).tags.keys()
              if k.upper() == "ARTISTSORT") == 1,
      (oyarsa.read_extended(flac_sort), list(mutagen.File(flac_sort).tags.keys())))
oyarsa.write_extended(flac_sort, {"artistsort": ""})
check("clearing a Vorbis sort tag removes it",
      "artistsort" not in oyarsa.read_extended(flac_sort))

# A real frame has to win over a same-named TXXX some taggers write.
legacy = os.path.join(HOME, "sort-legacy.wav")
shutil.copyfile(sort_path, legacy)
raw_legacy = mutagen.File(legacy)
raw_legacy.tags.add(mutagen.id3.TSOP(encoding=3, text=["Frame value"]))
raw_legacy.tags.add(mutagen.id3.TXXX(encoding=3, desc="ARTISTSORT", text=["TXXX value"]))
raw_legacy.tags.add(mutagen.id3.TXXX(encoding=3, desc="Artistsort", text=["Mixed case"]))
raw_legacy.save()
check("a real sort frame wins over an old TXXX of the same name",
      oyarsa.read_extended(legacy).get("artistsort") == "Frame value",
      oyarsa.read_extended(legacy))
oyarsa.write_extended(legacy, {"artistsort": "Only Frame"})
raw_legacy = mutagen.File(legacy)
check("saving a sort tag clears every legacy TXXX spelling",
      not any(k.startswith("TXXX:") and k[5:].lower() == "artistsort"
              for k in raw_legacy.tags.keys())
      and oyarsa.read_extended(legacy).get("artistsort") == "Only Frame",
      sorted(raw_legacy.tags.keys()))

# SHOWSORT has no ID3 frame, so it stays a TXXX there - but only one of them.
show = os.path.join(HOME, "sort-show.wav")
shutil.copyfile(sort_path, show)
raw_show = mutagen.File(show)
raw_show.tags.add(mutagen.id3.TXXX(encoding=3, desc="SHOWSORT", text=["Old Show"]))
raw_show.save()
check("an ID3 TXXX:SHOWSORT reads as showsort",
      oyarsa.read_extended(show).get("showsort") == "Old Show",
      oyarsa.read_extended(show))
oyarsa.write_extended(show, {"showsort": "New Show"})
raw_show = mutagen.File(show)
show_txxx = [k for k in raw_show.tags.keys() if k.upper().startswith("TXXX:SHOWSORT")]
check("rewriting showsort on ID3 keeps one TXXX",
      len(show_txxx) == 1 and oyarsa.read_extended(show).get("showsort") == "New Show",
      (show_txxx, oyarsa.read_extended(show)))

# ---------------------------------------------------------------- summary
section("summary")
failed = [r for r in RESULTS if not r[2]]
print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
for sec, name, _ok, detail in failed:
    print(f"  FAILED [{sec}] {name}: {detail}")
print(f"\nscratch home: {HOME} (removed when the run ends)")
# Thousands of widgets, players and worker threads are still alive here, and letting
# Python tear Qt down in its own order made this harness abort after the results were
# already printed (malloc_consolidate / segfault, about one run in three). Everything
# that matters has been written, so leave without running those destructors.
shutil.rmtree(HOME, ignore_errors=True)
sys.stdout.flush()
sys.stderr.flush()
os._exit(1 if failed else 0)
