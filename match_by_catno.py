import sys
import os
import re
import shutil
import subprocess
import time
import unicodedata
import musicbrainzngs
import mutagen

LIST_FILE = None
SOURCE_DIR = "/Volumes/Music/Stereo/Classical/FLAC 16-bit"
CONFIG_FILE = os.path.expanduser("~/.config/beets/config.yaml")

args = sys.argv[1:]
if "--list" in args:
    idx = args.index("--list")
    if idx + 1 < len(args):
        LIST_FILE = os.path.expanduser(args[idx + 1])
    args = [a for i, a in enumerate(args) if i not in (idx, idx + 1)]

if len(args) > 0:
    SOURCE_DIR = os.path.expanduser(args[0])
if len(args) > 1:
    CONFIG_FILE = os.path.expanduser(args[1])

SKIP_LOG = os.path.expanduser("~/Music/beets_catno_16bit_remaining.log")
CATNO_RE = re.compile(r'([A-Za-z0-9.-]+)\s+(?:FLAC|AAC|DSF|ALAC|MP3|24-bit|16-bit)', re.IGNORECASE)

LABEL_NAME_MAP = {
    "BIS": ["BIS", "BIS RECORDS"],
    "PTC": ["PENTATONE", "PENTATONE CLASSICS", "PTC"],
    "HMC": ["HARMONIA MUNDI", "HARMONIA MUNDI CLASSIQUE", "HMC", "HMM"],
    "HMM": ["HARMONIA MUNDI", "HARMONIA MUNDI CLASSIQUE", "HMC", "HMM"],
    "BPHR": ["BERLINER", "BERLINER PHILHARMONIKER", "BPHR"],
    "NAXOS": ["NAXOS"],
    "CHAN": ["CHANDOS", "CHAN"],
}

GENERIC_STOP_WORDS = {
    'flac', 'bit', 'stereo', 'classical', 'music', 'album', 'volume', 'works',
    'records', 'recording', 'major', 'minor', 'part', 'piano', 'violin',
    'concerto', 'sonata', 'suite', 'orchestra', 'symphony', 'quartet'
}

musicbrainzngs.set_useragent("ClassicalLibraryTagger", "1.0", "https://musicbrainz.org")

def clean_text_for_search(text):
    if not text:
        return ""
    text = unicodedata.normalize('NFD', text)
    text = "".join(c for c in text if unicodedata.category(c) != 'Mn')
    text = re.sub(r'[^a-zA-Z0-9\s]', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()

def get_imported_catalog_info():
    imported_tokens = set()
    album_path_map = {}
    try:
        out = subprocess.check_output(
            ["beet", "-c", CONFIG_FILE, "list", "-a", "-f", "$catalognum\t$album\t$path"],
            text=True
        )
        for line in out.splitlines():
            parts = line.strip().split('\t')
            if not parts:
                continue
            catno = parts[0] if len(parts) > 0 else ""
            album = parts[1] if len(parts) > 1 else ""
            path = parts[2] if len(parts) > 2 else ""

            for text in (catno, album, os.path.basename(path)):
                clean_text = clean_text_for_search(text)
                clean_token = re.sub(r'[^A-Z0-9]', '', clean_text.upper())
                if clean_token:
                    imported_tokens.add(clean_token)
                    if path:
                        album_path_map[clean_token] = path

                clean_path_title = re.sub(r'\s*\[[^\]]*\]', '', os.path.basename(path))
                clean_path_token = re.sub(r'[^A-Z0-9]', '', clean_text_for_search(clean_path_title).upper())
                if clean_path_token:
                    imported_tokens.add(clean_path_token)

                for dig in re.findall(r'\d{3,}', text):
                    imported_tokens.add(dig)
                    imported_tokens.add(dig.lstrip('0'))
                    if path:
                        album_path_map[dig] = path
                        album_path_map[dig.lstrip('0')] = path
    except Exception as e:
        print(f"Warning loading beets library info: {e}")
    return imported_tokens, album_path_map

def expand_catno_variants(raw_cat):
    variants = [raw_cat]

    # Range expansions like BIS1731-33 or BIS1731-1733
    m_range = re.match(r'^([A-Za-z]+)(\d+)-(\d+)$', raw_cat, re.IGNORECASE)
    if m_range:
        p = m_range.group(1).upper()
        start_str = m_range.group(2)
        end_str = m_range.group(3)

        if len(end_str) < len(start_str):
            prefix_len = len(start_str) - len(end_str)
            full_end_str = start_str[:prefix_len] + end_str
            end_num_val = int(full_end_str)
            short_end_str = end_str
        else:
            full_end_str = end_str
            end_num_val = int(end_str)
            short_end_str = end_str[len(start_str)-len(end_str):] if len(end_str) == len(start_str) else end_str

        start_num_val = int(start_str)

        for n in range(start_num_val, end_num_val + 1):
            n_str = str(n)
            n_clean = n_str.lstrip('0') or '0'
            variants.extend([
                f"{p}-{n_str}", f"{p} {n_str}", f"{p}{n_str}",
                f"{p}-CD-{n_str}", f"{p}-SACD-{n_str}",
                f"{p}-{n_clean}", f"{p} {n_clean}", f"{p}{n_clean}"
            ])

        variants.extend([
            f"{p}-{start_str}/{full_end_str}", f"{p} {start_str}/{full_end_str}",
            f"{p}-{start_str}/{short_end_str}", f"{p} {start_str}/{short_end_str}",
            f"{p}-CD-{start_str}/{full_end_str}", f"{p}-CD-{start_str}/{short_end_str}",
            f"{p}-SACD-{start_str}/{full_end_str}", f"{p}-SACD-{start_str}/{short_end_str}",
            f"{p}-{start_str}-{end_str}", f"{p} {start_str}-{end_str}", f"{p}{start_str}-{end_str}"
        ])
        return list(dict.fromkeys(variants))

    # BIS with optional leading zero and disc suffix (e.g. BIS0273, BIS1806A)
    m_bis = re.match(r'^(BIS)(\d+)([A-Za-z]*)$', raw_cat, re.IGNORECASE)
    if m_bis:
        p = m_bis.group(1).upper()
        num_raw = m_bis.group(2)
        num_clean = num_raw.lstrip('0') or '0'
        num_padded = num_raw.zfill(4) if len(num_raw) < 4 else num_raw
        suffix = m_bis.group(3)
        suffixes = list(dict.fromkeys([suffix, ""])) if suffix else [""]

        for n in dict.fromkeys([num_clean, num_raw, num_padded]):
            for s in suffixes:
                variants.extend([
                    f"{p}-SACD-{n}{s}", f"{p}-CD-{n}{s}",
                    f"{p}-{n}{s}", f"{p} {n}{s}", f"{p}{n}{s}",
                    f"CD-{n}{s}", f"SACD-{n}{s}"
                ])
        return list(dict.fromkeys(variants))

    # PTC format e.g. PTC5187034D or PTC5186001
    m_ptc = re.match(r'^(PTC)(\d{4})(\d{3})([A-Za-z]*)$', raw_cat, re.IGNORECASE)
    if m_ptc:
        p = m_ptc.group(1).upper()
        n1, n2 = m_ptc.group(2), m_ptc.group(3)
        full_num = f"{n1}{n2}"
        suffix = m_ptc.group(4)
        variants.extend([
            f"{p} {n1} {n2}{suffix}", f"{p}-{n1}-{n2}{suffix}",
            f"{p} {full_num}{suffix}", f"{p}-{full_num}{suffix}", f"{p}{full_num}{suffix}",
            f"{p} {n1} {n2}", f"{p}-{n1}-{n2}", f"{p} {full_num}", f"{p}-{full_num}", f"{full_num}"
        ])
        return list(dict.fromkeys(variants))

    # Harmonia Mundi format e.g. 902197, 902695DI, 90273132DI
    hm = re.match(r'^(\d{6})(\d{2})?(DI)?$', raw_cat, re.IGNORECASE)
    if hm:
        base = hm.group(1)
        disc2 = hm.group(2)
        if disc2:
            variants.extend([
                f"HMM {base}.{disc2}", f"HMM {base}/{disc2}", f"HMC {base}.{disc2}", f"HMM {base}-{disc2}",
                f"{base}.{disc2}", f"{base}/{disc2}", f"{base}-{disc2}"
            ])
        else:
            variants.extend([f"HMM {base}", f"HMC {base}", f"HMM-{base}", f"HMC-{base}", base])
        return list(dict.fromkeys(variants))

    # Berliner Philharmoniker e.g. BPHR240484
    bp = re.match(r'^(BPHR)(\d{6})\d?$', raw_cat, re.IGNORECASE)
    if bp:
        num = bp.group(2)
        variants.extend([f"BPHR {num}", f"BPHR-{num}", f"BPHR{num}", raw_cat])
        return list(dict.fromkeys(variants))

    # Naxos dotted / non-dotted e.g. 8.574428 or 8574428
    m_naxos_dot = re.match(r'^(8)\.(\d{6})$', raw_cat)
    if m_naxos_dot:
        raw_combined = f"{m_naxos_dot.group(1)}{m_naxos_dot.group(2)}"
        variants.extend([raw_cat, raw_combined, f"NAXOS {raw_cat}", f"NAXOS-{raw_cat}", f"NAXOS {raw_combined}"])
        return list(dict.fromkeys(variants))

    if re.match(r'^8\d{6}$', raw_cat):
        dotted = f"{raw_cat[0]}.{raw_cat[1:]}"
        variants.extend([dotted, raw_cat, f"NAXOS {dotted}", f"NAXOS-{dotted}", f"NAXOS {raw_cat}"])
        return list(dict.fromkeys(variants))

    # Chandos e.g. CHAN20400W
    m_chan = re.match(r'^(CHAN)(\d+)([A-Za-z]*)$', raw_cat, re.IGNORECASE)
    if m_chan:
        p = m_chan.group(1).upper()
        n = m_chan.group(2)
        s = m_chan.group(3)
        variants.extend([f"{p} {n}{s}", f"{p}-{n}{s}", f"{p}{n}{s}", f"{p} {n}", f"{p}-{n}", f"{p}{n}", n])
        return list(dict.fromkeys(variants))

    # Generic Prefix + Digits + Suffix
    m2 = re.match(r'^([A-Za-z]+)(\d+)([A-Za-z]*)$', raw_cat)
    if m2:
        p = m2.group(1).upper()
        num_raw = m2.group(2)
        num_clean_val = num_raw.lstrip('0') or '0'
        suffix = m2.group(3) if len(m2.groups()) >= 3 else ""
        suffixes = list(dict.fromkeys([suffix, ""])) if suffix else [""]
        for n in dict.fromkeys([num_raw, num_clean_val]):
            for s in suffixes:
                variants.extend([f"{p}-{n}{s}", f"{p} {n}{s}", f"{p}{n}{s}"])
        return list(dict.fromkeys(variants))

    return list(dict.fromkeys(variants))

def get_release_label_and_cat(r):
    try:
        label_info = r.get("label-info-list")
        label_name = ""
        cat_num = ""
        if isinstance(label_info, (list, tuple)) and len(label_info) > 0:
            info = label_info[0]
            if isinstance(info, dict):
                cat_num = str(info.get("catalog-number", "") or "")
                label_obj = info.get("label")
                if isinstance(label_obj, dict):
                    label_name = str(label_obj.get("name", "") or "")
        return label_name, cat_num
    except Exception:
        return "", ""

def is_valid_release_candidate(r, raw_cat, clean_title, cat_variants):
    try:
        label_name, cat_found = get_release_label_and_cat(r)
        rel_title = str(r.get("title") or "").upper()
        clean_cat_found = re.sub(r'[^A-Z0-9]', '', cat_found.upper())

        # Check catalog number variants matching MB catalog number
        for v in cat_variants:
            clean_v = re.sub(r'[^A-Z0-9]', '', v.upper())
            if clean_v and (clean_v in clean_cat_found or clean_cat_found in clean_v):
                return True

        # Determine brand prefix for label matching
        prefix = ""
        num = ""
        if re.match(r'^(8\.|8\d{6})', raw_cat):
            prefix = "NAXOS"
            num = re.sub(r'[^0-9]', '', raw_cat)
        elif re.match(r'^\d{6}', raw_cat):
            prefix = "HMM"
            num = raw_cat[:6]
        else:
            m_p = re.match(r'^([A-Za-z]+)(\d+)', raw_cat)
            if m_p:
                prefix = m_p.group(1).upper()
                num = m_p.group(2).lstrip('0')

        if prefix:
            allowed_labels = LABEL_NAME_MAP.get(prefix, [prefix])
            label_match = any(l in label_name.upper() for l in allowed_labels)
            prefix_cat_match = (prefix in clean_cat_found)
            num_match = (num in clean_cat_found) if num else False

            if num_match and (label_match or prefix_cat_match):
                return True
            if label_match and any(v.upper() in rel_title for v in cat_variants):
                return True

        # Title fallback validation
        clean_search_title = clean_text_for_search(clean_title)
        title_words = [w.upper() for w in re.findall(r'\w+', clean_search_title)
                       if len(w) > 3 and w.lower() not in GENERIC_STOP_WORDS]
        if title_words and any(w in rel_title for w in title_words):
            return True

        return False
    except Exception:
        return False

def find_mb_release_id(raw_cat, folder_name, track_count, tolerance=3):
    cat_variants = expand_catno_variants(raw_cat)
    clean_title = re.sub(r'\s*\\([^)]*\\)\s*$', '', folder_name).strip()

    cat_queries = [f'catno:"{c}"' for c in cat_variants]
    lucene_q = " OR ".join(cat_queries)

    releases = []
    try:
        res = musicbrainzngs.search_releases(query=lucene_q, limit=25)
        releases = res.get("release-list", [])
    except Exception as e:
        print(f" [MB API catalog query warning]: {e}")

    if not releases and clean_title:
        search_title = clean_text_for_search(clean_title)
        num_m = re.search(r'\d+', raw_cat)
        num_str = num_m.group(0) if num_m else ""
        title_q = f'release:"{search_title}" AND catno:{num_str}' if num_str else f'release:"{search_title}"'
        try:
            res = musicbrainzngs.search_releases(query=title_q, limit=25)
            releases = res.get("release-list", [])
        except Exception as e:
            print(f" [MB API title query warning]: {e}")

    if not releases and clean_title:
        search_title = clean_text_for_search(clean_title)
        try:
            res = musicbrainzngs.search_releases(query=f'release:"{search_title}"', limit=25)
            releases = res.get("release-list", [])
        except Exception as e:
            print(f" [MB API pure title query warning]: {e}")

    if not releases:
        return None, None

    try:
        valid_releases = [r for r in releases if is_valid_release_candidate(r, raw_cat, clean_title, cat_variants)]
        if not valid_releases:
            print(f"   [Validation Guard]: Rejected {len(releases)} candidate(s) failing label/title checks")
            return None, None

        # 1. Exact total track count match
        for r in valid_releases:
            mb_count = int(r.get("medium-track-count", 0) or r.get("track-count", 0))
            if mb_count == track_count:
                _, cat_found = get_release_label_and_cat(r)
                return r["id"], cat_found or cat_variants[0]

        # 2. Multi-disc sum track count match
        for r in valid_releases:
            media_list = r.get("medium-list", []) or []
            media_total = sum(int(m.get("track-count", 0) or 0) for m in media_list if isinstance(m, dict))
            if media_total == track_count:
                _, cat_found = get_release_label_and_cat(r)
                print(f"   [Multi-Disc Sum Match]: Local has {track_count} tracks matching combined media total")
                return r["id"], cat_found or cat_variants[0]

        # 3. Single Disc in Box Set match (NEW in v24)
        for r in valid_releases:
            media_list = r.get("medium-list", []) or []
            for m in media_list:
                if isinstance(m, dict):
                    disc_count = int(m.get("track-count", 0) or 0)
                    if disc_count == track_count:
                        _, cat_found = get_release_label_and_cat(r)
                        print(f"   [Box Set Single Disc Match]: Local folder track count {track_count} matches Disc {m.get('position','?')} track count")
                        return r["id"], cat_found or cat_variants[0]

        # 4. Single Disc in Box Set within tolerance (NEW in v24)
        for r in valid_releases:
            media_list = r.get("medium-list", []) or []
            for m in media_list:
                if isinstance(m, dict):
                    disc_count = int(m.get("track-count", 0) or 0)
                    if disc_count > 0 and abs(disc_count - track_count) <= tolerance:
                        _, cat_found = get_release_label_and_cat(r)
                        print(f"   [Box Set Disc Tolerance Match]: Local folder has {track_count} tracks, Disc {m.get('position','?')} has {disc_count}")
                        return r["id"], cat_found or cat_variants[0]

        # 5. Overall track count tolerance match
        for r in valid_releases:
            mb_count = int(r.get("medium-track-count", 0) or r.get("track-count", 0))
            if mb_count > 0 and abs(mb_count - track_count) <= tolerance:
                _, cat_found = get_release_label_and_cat(r)
                print(f"   [Tolerance Match]: Local has {track_count} tracks, MB release lists {mb_count}")
                return r["id"], cat_found or cat_variants[0]

        # 6. Catalog match fallback for verified label/catalog candidates
        for r in valid_releases:
            _, cat_found = get_release_label_and_cat(r)
            clean_found = re.sub(r'[^A-Z0-9]', '', cat_found.upper())
            for v in cat_variants:
                clean_v = re.sub(r'[^A-Z0-9]', '', v.upper())
                if clean_v and (clean_v in clean_found or clean_found in clean_v):
                    mb_count = int(r.get("medium-track-count", 0) or r.get("track-count", 0))
                    print(f"   [Catalog Match Fallback]: Accepting MBID {r['id']} ({cat_found}) — local has {track_count} tracks, MB lists {mb_count}")
                    return r["id"], cat_found

        print(f"   [Validation Guard]: None of the {len(valid_releases)} candidate(s) matched catalog number or track count")
        return None, None
    except Exception as e:
        print(f"   [Matching Logic Warning]: {e}")
        return None, None

def stage_and_unify_album(src_folder, folder_name, stage_dir):
    if os.path.exists(stage_dir):
        shutil.rmtree(stage_dir)
    os.makedirs(stage_dir, exist_ok=True)

    clean_title = re.sub(r'\s*\\([^)]*\\)\s*$', '', folder_name).strip()
    exts = {'.flac', '.m4a', '.aac', '.dsf', '.dff', '.mp3', '.alac', '.wav', '.jpg', '.jpeg', '.png', '.pdf'}
    count = 0
    for root, dirs, files in os.walk(src_folder):
        for f in files:
            if f.startswith('.'):
                continue
            ext = os.path.splitext(f)[1].lower()
            if ext in exts:
                src_path = os.path.join(root, f)
                rel_path = os.path.relpath(src_path, src_folder)
                dst_path = os.path.join(stage_dir, rel_path)
                os.makedirs(os.path.dirname(dst_path), exist_ok=True)
                shutil.copyfile(src_path, dst_path)
                if ext not in {'.jpg', '.jpeg', '.png', '.pdf'}:
                    audio = mutagen.File(dst_path, easy=True)
                    if audio is not None:
                        audio['album'] = [clean_title]
                        audio['albumartist'] = ['Various']
                        audio.save()
                    count += 1
    return count

def copy_booklets_and_extra_art(src_folder, matched_cat, album_path_map):
    try:
        norm_cat = re.sub(r'[^A-Z0-9]', '', matched_cat.upper())
        digits = re.sub(r'^[A-Z]+', '', norm_cat).lstrip('0')

        dest_album_dir = album_path_map.get(norm_cat) or album_path_map.get(digits)
        if not dest_album_dir:
            out = subprocess.check_output(
                ["beet", "-c", CONFIG_FILE, "list", "-a", "-f", "$path", f"catalognum:{matched_cat}"],
                text=True
            ).strip()
            if out:
                lines = out.splitlines()
                if lines:
                    dest_album_dir = lines[-1]

        if dest_album_dir and os.path.exists(dest_album_dir) and os.path.isdir(dest_album_dir):
            for root, dirs, files in os.walk(src_folder):
                for f in files:
                    if f.startswith('.'):
                        continue
                    ext = os.path.splitext(f)[1].lower()
                    if ext in {'.pdf', '.jpg', '.jpeg', '.png'}:
                        src_file = os.path.join(root, f)
                        rel_file = os.path.relpath(src_file, src_folder)
                        dst_file = os.path.join(dest_album_dir, os.path.basename(rel_file))
                        if not os.path.exists(dst_file):
                            shutil.copyfile(src_file, dst_file)
                            print(f"   [Booklet/Art Copied]: {os.path.basename(rel_file)} -> {os.path.basename(dest_album_dir)}")
    except Exception as e:
        print(f"   [Booklet Copy Warning]: {e}")

def main():
    imported_tokens, album_path_map = get_imported_catalog_info()
    print(f"Loaded {len(imported_tokens)} already-imported catalog/album tokens from {CONFIG_FILE}.")

    folders = []
    if LIST_FILE and os.path.exists(LIST_FILE):
        print(f"Reading target untagged album list from: {LIST_FILE}")
        with open(LIST_FILE, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line.startswith('/') and os.path.isdir(line):
                    folders.append(line)
        print(f"Loaded {len(folders)} explicit target folders from list file.\n")
    else:
        folders = sorted(
            os.path.join(SOURCE_DIR, d)
            for d in os.listdir(SOURCE_DIR)
            if os.path.isdir(os.path.join(SOURCE_DIR, d)) and not d.startswith('.')
        )
        print(f"Scanning {len(folders)} folders in {SOURCE_DIR}...\n")

    skipped_count = 0
    processed_count = 0

    for folder in folders:
        name = os.path.basename(folder)
        m = CATNO_RE.search(name)
        if not m:
            continue

        raw_cat = m.group(1)
        norm_cat = re.sub(r'[^A-Z0-9]', '', raw_cat.upper())
        digits = re.sub(r'^[A-Z]+', '', norm_cat).lstrip('0')

        clean_folder_title = re.sub(r'\s*\\([^)]*\\)\s*$', '', name).strip()
        norm_folder_title = re.sub(r'[^A-Z0-9]', '', clean_text_for_search(clean_folder_title).upper())

        if norm_cat in imported_tokens or (digits and digits in imported_tokens) or (norm_folder_title and norm_folder_title in imported_tokens):
            skipped_count += 1
            continue

        exts = {'.flac', '.m4a', '.aac', '.dsf', '.dff', '.mp3', '.alac', '.wav'}
        track_count = 0
        for root, dirs, files in os.walk(folder):
            for f in files:
                if not f.startswith('.') and os.path.splitext(f)[1].lower() in exts:
                    track_count += 1
        if track_count == 0:
            continue

        stage_dir = f"/Volumes/Music/.beets_stage_{norm_cat}"
        processed_count += 1

        print(f"Checking [{processed_count}]: {name} ({track_count} tracks)")
        try:
            mbid, matched_cat = find_mb_release_id(raw_cat, name, track_count)

            if mbid:
                print(f" -> Found MBID {mbid} via {matched_cat}! Staging & importing...")
                stage_and_unify_album(folder, name, stage_dir)
                time.sleep(1.0)
                subprocess.run([
                    "beet", "-c", CONFIG_FILE, "import", "-q",
                    "--search-id", mbid,
                    "-l", SKIP_LOG, stage_dir
                ])
                time.sleep(1.0)
                copy_booklets_and_extra_art(folder, matched_cat, album_path_map)
                if os.path.exists(stage_dir):
                    shutil.rmtree(stage_dir)
            else:
                print(f" -> No valid MusicBrainz match for {raw_cat}")
                if os.path.exists(stage_dir):
                    shutil.rmtree(stage_dir)
        except Exception as e:
            print(f" -> Error processing {name}: {e}")
            if os.path.exists(stage_dir):
                shutil.rmtree(stage_dir)

    print(f"\nDone! Fast-bypassed {skipped_count} already-tagged folders. Inspected {processed_count} remaining untagged folders.")

if __name__ == "__main__":
    main()
