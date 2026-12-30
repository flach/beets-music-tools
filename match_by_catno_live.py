import os
import sys
import re
import subprocess
import musicbrainzngs

musicbrainzngs.set_useragent("ClassicalLibraryTagger", "2.0", "https://musicbrainz.org")

CONFIG = os.path.expanduser("~/.config/beets/config.yaml")
UNTAGGED_LIST = os.path.expanduser("~/Music/untagged_albums_FLAC16.txt")
AUDIO_EXTS = {'.flac', '.wav', '.m4a', '.mp3', '.ogg', '.dsf', '.dff', '.ape', '.wv'}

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
        print(f"Warning reading beets db: {e}")
    return digits_set

def count_audio_files(folder_path):
    count = 0
    for root, _, files in os.walk(folder_path):
        for f in files:
            if os.path.splitext(f)[1].lower() in AUDIO_EXTS:
                count += 1
    return count

def extract_catno_queries(folder_name):
    queries = []
    
    # 1. BIS specific
    m_bis = re.search(r'BIS(?:-CD|-SACD)?-?(\d+[A-Za-z]*)', folder_name, re.I)
    if m_bis:
        code = m_bis.group(1).upper()
        queries.extend([
            f'catno:"BIS-CD-{code}"',
            f'catno:"BIS-SACD-{code}"',
            f'catno:"BIS-{code}"',
            f'catno:"BIS {code}"',
            f'catno:"{code}" AND label:BIS'
        ])

    # 2. General label pattern (e.g., HMM 905340, OP 30556, ALPHA 123)
    m_gen = re.search(r'([A-Z]{2,8})[-\s]?(\d{3,6}[A-Z]?)', folder_name, re.I)
    if m_gen and not m_bis:
        label, num = m_gen.group(1).upper(), m_gen.group(2).upper()
        queries.extend([
            f'catno:"{label}-{num}"',
            f'catno:"{label} {num}"',
            f'catno:"{num}" AND label:{label}'
        ])

    # 3. Digit extraction fallback
    digits = re.findall(r'\d{3,}', folder_name)
    for d in digits:
        queries.append(f'catno:"{d}"')

    return queries

def get_mb_release_track_count(mbid):
    try:
        rel = musicbrainzngs.get_release_by_id(mbid, includes=['media'])
        media = rel.get('release', {}).get('medium-list', [])
        total = 0
        for m in media:
            total += int(m.get('track-count', len(m.get('track-list', []))))
        return total
    except Exception:
        return None

def find_matching_mbid(folder_path):
    folder_name = os.path.basename(folder_path)
    audio_count = count_audio_files(folder_path)
    if audio_count == 0:
        return None, audio_count, "No audio files found"

    queries = extract_catno_queries(folder_name)
    seen_ids = set()

    for q in queries:
        try:
            res = musicbrainzngs.search_releases(query=q, limit=10)
            releases = res.get("release-list", [])
            for r in releases:
                mbid = r["id"]
                if mbid in seen_ids:
                    continue
                seen_ids.add(mbid)

                mb_tracks = get_mb_release_track_count(mbid)
                if mb_tracks == audio_count:
                    return mbid, audio_count, f"Exact match ({mb_tracks} tracks)"
        except Exception:
            continue

    return None, audio_count, "No MB release matched audio track count"

def main():
    if not os.path.exists(UNTAGGED_LIST):
        print(f"Error: Could not find untagged list at {UNTAGGED_LIST}")
        sys.exit(1)

    print("Checking live beets database...")
    imported_digits = get_imported_digits()

    with open(UNTAGGED_LIST, 'r', encoding='utf-8') as f:
        target_folders = [line.strip() for line in f if line.strip() and os.path.isdir(line.strip())]

    print(f"Loaded {len(target_folders)} target folders.\n")

    imported_count = 0
    skipped_count = 0
    mismatch_count = 0

    for idx, folder in enumerate(target_folders, 1):
        fname = os.path.basename(folder)

        # Extract numeric digits to test if already imported
        digits_in_name = re.findall(r'\d{3,}', fname)
        if any(d in imported_digits or d.lstrip('0') in imported_digits for d in digits_in_name):
            print(f"[{idx}/{len(target_folders)}] Bypassing (Already Tagged): {fname}")
            skipped_count += 1
            continue

        print(f"[{idx}/{len(target_folders)}] Querying MusicBrainz for: {fname}")
        mbid, audio_count, status = find_matching_mbid(folder)

        if mbid:
            print(f" -> Found verified match: MBID {mbid} ({audio_count} FLACs)")
            print(f" -> Importing into beets...")
            cmd = [
                "beet",
                "-c", CONFIG,
                "import", "-q",
                "--search-id", mbid,
                folder
            ]
            res = subprocess.run(cmd)
            if res.returncode == 0:
                imported_count += 1
                for d in digits_in_name:
                    imported_digits.add(d)
                    imported_digits.add(d.lstrip('0'))
        else:
            print(f" -> Skipped: {status} ({audio_count} local FLACs)")
            mismatch_count += 1

    print("\n" + "=" * 50)
    print("Catalog Search Sweep Complete!")
    print(f" - Bypassed (Already Tagged): {skipped_count}")
    print(f" - Successfully Verified & Imported: {imported_count}")
    print(f" - Skipped (Track count or catalog mismatch): {mismatch_count}")

if __name__ == "__main__":
    main()
