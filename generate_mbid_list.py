import os
import re
import sys
import time
import unicodedata
import musicbrainzngs

musicbrainzngs.set_useragent("ClassicalMBIDLookup", "1.0", "https://musicbrainz.org")

LIST_FILE = os.path.expanduser("~/Music/untagged_folders.txt")
OUTPUT_FILE = os.path.expanduser("~/Music/mbid_candidates.txt")

CATNO_RE = re.compile(r'([A-Za-z0-9.-]+)\s+(?:FLAC|AAC|DSF|ALAC|MP3|24-bit|16-bit)', re.IGNORECASE)

def clean_text_for_search(text):
    if not text:
        return ""
    text = unicodedata.normalize('NFD', text)
    text = "".join(c for c in text if unicodedata.category(c) != 'Mn')
    text = re.sub(r'[^a-zA-Z0-9\s]', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()

def expand_catno_variants(raw_cat):
    variants = [raw_cat]
    m_bis = re.match(r'^(BIS)(\d+)([A-Za-z]*)$', raw_cat, re.IGNORECASE)
    if m_bis:
        p, num_raw, s = m_bis.group(1).upper(), m_bis.group(2), m_bis.group(3)
        num_clean = num_raw.lstrip('0') or '0'
        num_padded = num_raw.zfill(4) if len(num_raw) < 4 else num_raw
        for n in set([num_clean, num_raw, num_padded]):
            variants.extend([f"{p}-SACD-{n}{s}", f"{p}-CD-{n}{s}", f"{p}-{n}{s}", f"{p} {n}{s}", f"{p}{n}{s}", f"CD-{n}{s}", f"SACD-{n}{s}"])
        return list(dict.fromkeys(variants))

    m_ptc = re.match(r'^(PTC)(\d{4})(\d{3})([A-Za-z]*)$', raw_cat, re.IGNORECASE)
    if m_ptc:
        p, n1, n2, s = m_ptc.group(1).upper(), m_ptc.group(2), m_ptc.group(3), m_ptc.group(4)
        full_num = f"{n1}{n2}"
        variants.extend([f"{p} {n1} {n2}{s}", f"{p}-{n1}-{n2}{s}", f"{p} {full_num}{s}", f"{p}-{full_num}{s}", f"{p}{full_num}{s}"])
        return list(dict.fromkeys(variants))

    hm = re.match(r'^(\d{6})(\d{2})?(DI)?$', raw_cat, re.IGNORECASE)
    if hm:
        base, disc2 = hm.group(1), hm.group(2)
        if disc2:
            variants.extend([f"HMM {base}.{disc2}", f"HMM {base}/{disc2}", f"HMC {base}.{disc2}", f"{base}.{disc2}"])
        else:
            variants.extend([f"HMM {base}", f"HMC {base}", f"HMM-{base}", base])
        return list(dict.fromkeys(variants))

    m2 = re.match(r'^([A-Za-z]+)(\d+)([A-Za-z]*)$', raw_cat)
    if m2:
        p, num_raw, s = m2.group(1).upper(), m2.group(2), m2.group(3)
        num_clean = num_raw.lstrip('0') or '0'
        for n in set([num_raw, num_clean]):
            variants.extend([f"{p}-{n}{s}", f"{p} {n}{s}", f"{p}{n}{s}"])
        return list(dict.fromkeys(variants))

    return list(dict.fromkeys(variants))

def get_track_count(folder):
    exts = {'.flac', '.m4a', '.aac', '.dsf', '.dff', '.mp3', '.alac', '.wav'}
    count = 0
    for root, dirs, files in os.walk(folder):
        for f in files:
            if not f.startswith('.') and os.path.splitext(f)[1].lower() in exts:
                count += 1
    return count

def search_mb(raw_cat, folder_name):
    cat_variants = expand_catno_variants(raw_cat) if raw_cat else []
    num_m = re.search(r'\d+', raw_cat) if raw_cat else None
    num_str = num_m.group(0) if num_m else ""

    if num_str and num_str not in cat_variants:
        cat_variants.append(num_str)

    releases = []

    # Strategy 1: Catalog number Lucene query
    if cat_variants:
        cat_queries = [f'catno:"{c}"' for c in cat_variants]
        lucene_q = " OR ".join(cat_queries)

        for attempt in range(3):
            try:
                res = musicbrainzngs.search_releases(query=lucene_q, limit=10)
                releases = res.get("release-list", [])
                if releases:
                    break
            except Exception as e:
                if "503" in str(e) and attempt < 2:
                    time.sleep(3.0 * (attempt + 1))
                else:
                    break

    # Clean folder title
    clean_title = re.sub(r'\s*\\([^\\)]*\)\s*$', '', folder_name).strip()
    search_title = clean_text_for_search(clean_title)

    # Strategy 2: Fallback to Release Title + Catalog Number
    if not releases and search_title:
        title_cat_q = f'release:"{search_title}" AND catno:{num_str}' if num_str else f'release:"{search_title}"'
        for attempt in range(2):
            try:
                res = musicbrainzngs.search_releases(query=title_cat_q, limit=10)
                releases = res.get("release-list", [])
                if releases:
                    break
            except Exception:
                pass

    # Strategy 3: Fallback to Pure Release Title
    if not releases and search_title:
        title_q = f'release:"{search_title}"'
        for attempt in range(2):
            try:
                res = musicbrainzngs.search_releases(query=title_q, limit=10)
                releases = res.get("release-list", [])
                if releases:
                    break
            except Exception:
                pass

    # Strategy 4: Fallback to Bare Numeric Catalog Search
    if not releases and num_str:
        cat_num_q = f'catno:{num_str}'
        for attempt in range(2):
            try:
                res = musicbrainzngs.search_releases(query=cat_num_q, limit=10)
                releases = res.get("release-list", [])
                if releases:
                    break
            except Exception:
                pass

    return releases

def main():
    if not os.path.exists(LIST_FILE):
        print(f"Error: {LIST_FILE} does not exist. Run make_untagged_list.py first.")
        return

    with open(LIST_FILE, 'r', encoding='utf-8') as f:
        folders = [line.strip() for line in f if line.strip() and os.path.isdir(line.strip())]

    print(f"Loaded {len(folders)} folders from {LIST_FILE}. Querying MusicBrainz...\n")

    out_lines = []
    out_lines.append("# MusicBrainz UUID Candidates for Untagged Albums\n")

    for idx, folder in enumerate(folders, 1):
        name = os.path.basename(folder)
        m = CATNO_RE.search(name)
        raw_cat = m.group(1) if m else ""
        local_tracks = get_track_count(folder)

        print(f"[{idx}/{len(folders)}] Fetching candidates for: {name} ({local_tracks} tracks)")
        out_lines.append(f"## [{idx}] {name}")
        out_lines.append(f"- **Local Path**: `{folder}`")
        out_lines.append(f"- **Local Tracks**: {local_tracks} | **Catalog No**: `{raw_cat}`")

        releases = search_mb(raw_cat, name)
        time.sleep(1.2)  # Respect API rate limit

        if not releases:
            out_lines.append("  *No candidates found on MusicBrainz.*\n")
            continue

        out_lines.append("  **MusicBrainz Candidates:**")
        for r in releases:
            mbid = r.get("id")
            title = r.get("title", "Unknown Title")
            artist_credit = r.get("artist-credit-phrase", "Unknown Artist")
            mb_tracks = r.get("medium-track-count", 0) or r.get("track-count", 0)

            label_info = r.get("label-info-list", [])
            cat_found, label_name = "", ""
            if label_info and isinstance(label_info, (list, tuple)) and label_info:
                info = label_info[0]
                if isinstance(info, dict):
                    cat_found = info.get("catalog-number", "")
                    lbl_obj = info.get("label")
                    if isinstance(lbl_obj, dict):
                        label_name = lbl_obj.get("name", "")

            url = f"https://musicbrainz.org/release/{mbid}"
            beet_cmd = f'beet -c ~/.config/beets/config.yaml import --search-id {mbid} "{folder}"'

            out_lines.append(f"  - **{title}** by *{artist_credit}*")
            out_lines.append(f"    - MBID: `{mbid}` | Tracks: {mb_tracks} | Label/Cat: {label_name} `{cat_found}`")
            out_lines.append(f"    - URL: {url}")
            out_lines.append(f"    - Command: `{beet_cmd}`")

        out_lines.append("")

    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        f.write("\n".join(out_lines))

    print(f"\nDone! Candidates saved to: {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
