#!/usr/bin/env python3
import os
import sys
import re
import shutil
import subprocess

SOURCE_DIR = sys.argv[1] if len(sys.argv) > 1 else "/Volumes/Music/Stereo/Classical/FLAC 16-bit"
CONFIG_FILE = os.path.expanduser(sys.argv[2]) if len(sys.argv) > 2 else os.path.expanduser("~/.config/beets/config.yaml")

CATNO_RE = re.compile(r'([A-Za-z0-9-]+)\s+(?:FLAC|AAC|DSF|ALAC|MP3|24-bit|16-bit)', re.IGNORECASE)
ART_EXTS = {'.pdf', '.jpg', '.jpeg', '.png'}

def get_imported_album_map():
    """Queries beets for all imported albums and returns a mapping of catalog tokens -> library folder path."""
    try:
        out = subprocess.check_output(
            ["beet", "-c", CONFIG_FILE, "list", "-a", "-f", "$catalognum\t$path"],
            text=True
        )
        album_map = {}
        for line in out.splitlines():
            parts = line.strip().split('\t')
            if len(parts) == 2:
                catno, path = parts
                clean_cat = re.sub(r'[^A-Z0-9]', '', catno.upper())
                if clean_cat:
                    album_map[clean_cat] = path
                digits = re.sub(r'^[A-Z]+', '', clean_cat).lstrip('0')
                if digits:
                    album_map[digits] = path
        return album_map
    except Exception as e:
        print(f"Error reading beets database: {e}")
        return {}

def sync_booklets():
    album_map = get_imported_album_map()
    print(f"Loaded {len(album_map)} catalog entries from beets library database.\n")

    if not os.path.exists(SOURCE_DIR):
        print(f"Source directory not found: {SOURCE_DIR}")
        return

    folders = sorted(
        os.path.join(SOURCE_DIR, d)
        for d in os.listdir(SOURCE_DIR)
        if os.path.isdir(os.path.join(SOURCE_DIR, d)) and not d.startswith('.')
    )

    copied_count = 0
    already_present = 0

    for folder in folders:
        folder_name = os.path.basename(folder)
        m = CATNO_RE.search(folder_name)
        if not m:
            continue

        raw_cat = m.group(1)
        norm_cat = re.sub(r'[^A-Z0-9]', '', raw_cat.upper())

        # Match against beets database path map
        dest_dir = album_map.get(norm_cat)
        if not dest_dir:
            digits = re.sub(r'^[A-Z]+', '', norm_cat).lstrip('0')
            dest_dir = album_map.get(digits)

        if not dest_dir or not os.path.exists(dest_dir):
            continue

        # Find and copy all PDF booklets and image scans (including from subfolders like Booklet/ or Scans/)
        for root, dirs, files in os.walk(folder):
            for f in files:
                if f.startswith('.'):
                    continue
                ext = os.path.splitext(f)[1].lower()
                if ext in ART_EXTS:
                    src_file = os.path.join(root, f)
                    dst_file = os.path.join(dest_dir, f)
                    if not os.path.exists(dst_file):
                        shutil.copyfile(src_file, dst_file)
                        print(f" -> [Copied Booklet/Art]: {f} -> {os.path.basename(dest_dir)}")
                        copied_count += 1
                    else:
                        already_present += 1

    print(f"\nFinished! Copied {copied_count} booklet/art file(s). ({already_present} were already present).")

if __name__ == "__main__":
    sync_booklets()
