import os
import sys
import re
import subprocess
import musicbrainzngs

musicbrainzngs.set_useragent("ClassicalLibraryTagger", "1.0", "https://musicbrainz.org")

CONFIG = os.path.expanduser("~/.config/beets/config.yaml")
SOURCE_DIR = "/Volumes/Music/Stereo/Classical/FLAC 16-bit"
UNTAGGED_LIST = os.path.expanduser("~/Music/untagged_albums_FLAC16.txt")

# Updated to capture sub-volume suffix letters (e.g. BIS1806A, BIS1806B)
BIS_RE = re.compile(r'BIS(?:-CD|-SACD)?-?(\d+[A-Za-z]*)', re.IGNORECASE)

def get_imported_digits():
    digits_set = set()
    try:
        out = subprocess.check_output(
            ["beet", "-c", CONFIG, "list", "-a", "-f", "$catalognum\t$album\t$path"],
            text=True
        )
        for line in out.splitlines():
            for num in re.findall(r'\d{3,}', line):
                digits_set.add(num)
                digits_set.add(num.lstrip('0'))
    except Exception as e:
        print(f"Warning loading beets db: {e}")
    return digits_set

def fetch_mbid_for_bis(raw_code, folder_name):
    clean_title = re.sub(r'\s*\\([^)]*\\)\s*$', '', folder_name).strip()
    if ' - ' in clean_title:
        clean_title = clean_title.split(' - ', 1)[1]

    queries = [
        f'catno:"BIS-CD-{raw_code}"',
        f'catno:"BIS-SACD-{raw_code}"',
        f'catno:"BIS-{raw_code}"',
        f'catno:"BIS {raw_code}"',
        f'catno:"{raw_code}" AND label:BIS',
        f'release:"{clean_title}" AND label:BIS'
    ]
    for q in queries:
        try:
            res = musicbrainzngs.search_releases(query=q, limit=10)
            releases = res.get("release-list", [])
            if releases:
                return releases[0]["id"]
        except Exception:
            continue
    return None

def main():
    print("Loading live beets database records...")
    digits_set = get_imported_digits()

    target_folders = []
    if os.path.exists(UNTAGGED_LIST):
        print(f"Reading target folders from: {UNTAGGED_LIST}")
        with open(UNTAGGED_LIST, 'r', encoding='utf-8') as f:
            for line in f:
                p = line.strip()
                if p and os.path.isdir(p):
                    target_folders.append(p)
    else:
        target_folders = sorted(
            os.path.join(SOURCE_DIR, d)
            for d in os.listdir(SOURCE_DIR)
            if os.path.isdir(os.path.join(SOURCE_DIR, d)) and not d.startswith('.')
        )

    print(f"Loaded {len(target_folders)} target folders. Scanning for untagged BIS releases...\n")

    bis_count = 0
    imported_count = 0

    for folder in target_folders:
        fname = os.path.basename(folder)
        m = BIS_RE.search(fname)
        if not m:
            continue

        raw_code = m.group(1).upper()
        digits_only = re.sub(r'[^\d]', '', raw_code)

        if digits_only in digits_set or digits_only.lstrip('0') in digits_set:
            print(f"Bypassing (Already in beets DB): {fname}")
            continue

        bis_count += 1
        print(f"[{bis_count}] Processing BIS Catalog #{raw_code}: {fname}")
        mbid = fetch_mbid_for_bis(raw_code, fname)

        if mbid:
            print(f" -> Resolved UUID: {mbid}")
            print(f" -> Importing non-interactively...")
            res = subprocess.run([
                "beet", "-c", CONFIG, "import", "-q",
                "--set", "quiet_fallback=asis",
                "--search-id", mbid, folder
            ])
            if res.returncode == 0:
                imported_count += 1
                digits_set.add(digits_only)
        else:
            print(f" -> Could not resolve MusicBrainz UUID for BIS-{raw_code}")

    print(f"\nCompleted BIS UUID import sweep!")
    print(f" - Untagged BIS albums processed: {bis_count}")
    print(f" - Successfully imported via UUID: {imported_count}")

if __name__ == "__main__":
    main()
