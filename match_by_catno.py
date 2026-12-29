import sys
import os
import re
import shutil
import subprocess
import time
import musicbrainzngs
import mutagen

SOURCE_DIR = sys.argv[1] if len(sys.argv) > 1 else "/Volumes/Music/Stereo/Classical/FLAC 16-bit"
CONFIG_FILE = os.path.expanduser(sys.argv[2]) if len(sys.argv) > 2 else os.path.expanduser("~/.config/beets/config.yaml")
SKIP_LOG = os.path.expanduser("~/Music/beets_catno_16bit_remaining.log")
STAGE_DIR = "/Volumes/Music/.beets_stage"
CATNO_RE = re.compile(r'([A-Za-z0-9-]+)\s+(?:FLAC|AAC|DSF|ALAC|MP3|24-bit|16-bit)', re.IGNORECASE)

musicbrainzngs.set_useragent("ClassicalLibraryTagger", "1.0", "https://musicbrainz.org")

def get_imported_catnos():
    try:
        out = subprocess.check_output(["beet", "-c", CONFIG_FILE, "list", "-a", "-f", "$catalognum"], text=True)
        imported = set()
        for line in out.splitlines():
            clean = re.sub(r'[^A-Z0-9]', '', line.strip().upper())
            if clean:
                imported.add(clean)
        return imported
    except Exception:
        return set()

def expand_catno_variants(raw_cat):
    # 1. BIS releases
    m = re.match(r'^(BIS)(\d+)([A-Za-z]*)$', raw_cat, re.IGNORECASE)
    if m:
        p = m.group(1).upper()
        num_raw = m.group(2)
        num_clean = num_raw.lstrip('0') or '0'
        suffix = m.group(3)
        variants = []
        for n in dict.fromkeys([num_clean, num_raw]):
            variants.extend([
                f"{p}-SACD-{n}{suffix}",
                f"{p}-CD-{n}{suffix}",
                f"{p}-LP-{n}{suffix}",
                f"{p}-{n}{suffix}",
                f"{p} {n}{suffix}",
                f"{p}{n}{suffix}",
            ])
        return variants

    # 2. Harmonia Mundi digital
    hm = re.match(r'^(90\d{4})(\d{2})?DI$', raw_cat, re.IGNORECASE)
    if hm:
        base, disc2 = hm.group(1), hm.group(2)
        if disc2:
            return [f"HMM {base}.{disc2}", f"HMM {base}/{disc2}", f"HMC {base}.{disc2}", f"HMM {base}-{disc2}"]
        return [f"HMM {base}", f"HMC {base}", f"HMM-{base}", f"HMC-{base}"]

    # 3. Berliner Philharmoniker 7-digit download codes
    bp = re.match(r'^(BPHR)(\d{6})\d$', raw_cat, re.IGNORECASE)
    if bp:
        return [f"BPHR {bp.group(2)}", f"BPHR-{bp.group(2)}", f"BPHR{bp.group(2)}", raw_cat]

    # 4. General label prefixes
    m2 = re.match(r'^([A-Za-z]+)(\d+)([A-Za-z]*)$', raw_cat)
    if m2:
        p = m2.group(1).upper()
        num_raw = m2.group(2)
        num_clean = m2.group(3) if len(m2.groups()) > 2 else ""
        num_clean_val = num_raw.lstrip('0') or '0'
        suffix = m2.group(3)
        suffixes = list(dict.fromkeys([suffix, ""])) if suffix.upper() in {"W", "H", "D"} else [suffix]
        variants = []
        for n in dict.fromkeys([num_raw, num_clean_val]):
            for s in suffixes:
                variants.extend([
                    f"{p}-{n}{s}",
                    f"{p} {n}{s}",
                    f"{p}{n}{s}",
                ])
        return list(dict.fromkeys(variants))

    # 5. Naxos 7-digit codes
    if re.match(r'^\d{7}$', raw_cat):
        return [f"{raw_cat[0]}.{raw_cat[1:]}", raw_cat]

    return [raw_cat]

def get_cat_from_release(r, fallback):
    """Safely extracts catalog number without Index/Key errors if label-info-list is empty."""
    label_info = r.get("label-info-list")
    if label_info and len(label_info) > 0:
        return label_info[0].get("catalog-number", fallback) or fallback
    return fallback

def find_mb_release_id(cat_variants, track_count, tolerance=2):
    terms = [f'catno:"{c}"' for c in cat_variants] + [f'catno:{c}' for c in cat_variants if '-' not in c and ' ' not in c]
    lucene_q = " OR ".join(list(dict.fromkeys(terms)))
    try:
        res = musicbrainzngs.search_releases(query=lucene_q, limit=25)
        releases = res.get("release-list", [])
        if not releases:
            return None, None

        # Pass 1: Exact track count match
        for r in releases:
            mb_count = int(r.get("medium-track-count", 0) or r.get("track-count", 0))
            if mb_count == track_count:
                cat_found = get_cat_from_release(r, cat_variants[0])
                return r["id"], cat_found

        # Pass 2: Sum tracks across multi-disc media
        for r in releases:
            media_total = sum(int(m.get("track-count", 0)) for m in r.get("medium-list", []))
            if media_total == track_count:
                cat_found = get_cat_from_release(r, cat_variants[0])
                print(f"   [Multi-Disc Sum Match]: Local has {track_count} tracks matching combined media total")
                return r["id"], cat_found

        # Pass 3: Tolerant match (within ±tolerance tracks)
        for r in releases:
            mb_count = int(r.get("medium-track-count", 0) or r.get("track-count", 0))
            if mb_count > 0 and abs(mb_count - track_count) <= tolerance:
                cat_found = get_cat_from_release(r, cat_variants[0])
                print(f"   [Tolerance Match]: Local has {track_count} tracks, MB release has {mb_count}")
                return r["id"], cat_found

        # Pass 4: Single-result fallback
        if len(releases) == 1:
            r = releases[0]
            cat_found = get_cat_from_release(r, cat_variants[0])
            print(f"   [Single Result Fallback]: Accepting MBID {r['id']} for {cat_found}")
            return r["id"], cat_found

        # Pass 5: Catalog Match Fallback for eClassical movement splits
        # If catalog search returned matching releases, accept the first matching release
        r = releases[0]
        cat_found = get_cat_from_release(r, cat_variants[0])
        mb_count = int(r.get("medium-track-count", 0) or r.get("track-count", 0))
        print(f"   [Catalog Match Fallback]: Accepting MBID {r['id']} ({cat_found}) — local has {track_count} tracks, MB lists {mb_count}")
        return r["id"], cat_found

    except Exception as e:
        print(f" [MB API warning]: {e}")

    return None, None

def stage_and_unify_album(src_folder, folder_name):
    if os.path.exists(STAGE_DIR):
        shutil.rmtree(STAGE_DIR)
    os.makedirs(STAGE_DIR, exist_ok=True)

    clean_title = re.sub(r'\s*\([^)]*\)\s*$', '', folder_name).strip()
    exts = {'.flac', '.m4a', '.aac', '.dsf', '.dff', '.mp3', '.alac', '.wav', '.jpg', '.jpeg', '.png', '.pdf'}
    count = 0
    for root, dirs, files in os.walk(src_folder):
        for f in files:
            if f.startswith('.'):
                continue
            ext = os.path.splitext(f)[1].lower()
            if ext in exts:
                src_path = os.path.join(root, f)
                dst_path = os.path.join(STAGE_DIR, f)
                shutil.copyfile(src_path, dst_path)
                if ext not in {'.jpg', '.jpeg', '.png', '.pdf'}:
                    audio = mutagen.File(dst_path, easy=True)
                    if audio is not None:
                        audio['album'] = [clean_title]
                        audio['albumartist'] = ['Various']
                        audio.save()
                    count += 1
    return count

def copy_booklets_and_extra_art(src_folder, matched_cat):
    """Copies all PDF booklets and image files directly to the beets library album folder."""
    try:
        out = subprocess.check_output(
            ["beet", "-c", CONFIG_FILE, "list", "-a", "-f", "$path", f"catalognum:{matched_cat}"],
            text=True
        ).strip()
        if not out:
            return
        dest_album_dir = out.splitlines()[-1]
        if os.path.exists(dest_album_dir) and os.path.isdir(dest_album_dir):
            for root, dirs, files in os.walk(src_folder):
                for f in files:
                    if f.startswith('.'):
                        continue
                    ext = os.path.splitext(f)[1].lower()
                    if ext in {'.pdf', '.jpg', '.jpeg', '.png'}:
                        src_file = os.path.join(root, f)
                        dst_file = os.path.join(dest_album_dir, f)
                        if not os.path.exists(dst_file):
                            shutil.copyfile(src_file, dst_file)
                            print(f"   [Booklet/Art Copied]: {f} -> {os.path.basename(dest_album_dir)}")
    except Exception as e:
        print(f"   [Booklet Copy Warning]: {e}")

def main():
    already_imported = get_imported_catnos()
    print(f"Loaded {len(already_imported)} already-imported catalog tokens from {CONFIG_FILE}.")

    folders = sorted(
        os.path.join(SOURCE_DIR, d)
        for d in os.listdir(SOURCE_DIR)
        if os.path.isdir(os.path.join(SOURCE_DIR, d)) and not d.startswith('.')
    )
    print(f"Scanning {len(folders)} folders in {SOURCE_DIR}...\n")

    for folder in folders:
        name = os.path.basename(folder)
        m = CATNO_RE.search(name)
        if not m:
            continue

        raw_cat = m.group(1)
        norm_cat = re.sub(r'[^A-Z0-9]', '', raw_cat.upper())
        if norm_cat in already_imported:
            continue

        exts = {'.flac', '.m4a', '.aac', '.dsf', '.dff', '.mp3', '.alac', '.wav'}
        track_count = 0
        for root, dirs, files in os.walk(folder):
            for f in files:
                if not f.startswith('.') and os.path.splitext(f)[1].lower() in exts:
                    track_count += 1
        if track_count == 0:
            continue

        variants = expand_catno_variants(raw_cat)
        print(f"Checking: {name} ({track_count} tracks) -> {variants}")
        mbid, matched_cat = find_mb_release_id(variants, track_count)

        if mbid:
            print(f" -> Found MBID {mbid} via {matched_cat}! Staging & importing...")
            stage_and_unify_album(folder, name)
            time.sleep(1.5)
            subprocess.run([
                "beet", "-c", CONFIG_FILE, "import", "-q", "--noincremental",
                "--set", "match.strong_rec_thresh=1.00",
                "--set", "import.duplicate_action=overwrite",
                "--set", "match.distance_weights.missing_tracks=0.0",
                "--set", "match.distance_weights.unmatched_tracks=0.0",
                "--set", "match.distance_weights.albumartist=0.0",
                "--set", "match.distance_weights.album=0.1",
                "--search-id", mbid,
                "-l", SKIP_LOG, STAGE_DIR
            ])
            time.sleep(1.5)
            # Copy booklets and extra artwork directly to destination album directory
            copy_booklets_and_extra_art(folder, matched_cat)
        else:
            print(f" -> No track-count MusicBrainz match for {raw_cat}")
            if os.path.exists(STAGE_DIR):
                shutil.rmtree(STAGE_DIR)

if __name__ == "__main__":
    main()
