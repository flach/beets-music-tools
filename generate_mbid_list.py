import os
import re
import sys
import time
import musicbrainzngs

musicbrainzngs.set_useragent("ClassicalMBIDLookup", "1.0", "https://musicbrainz.org")

LIST_FILE = os.path.expanduser("~/Music/untagged_folders.txt")
OUTPUT_FILE = os.path.expanduser("~/Music/mbid_candidates.txt")

CATNO_RE = re.compile(r'([A-Za-z0-9.-]+)\s+(?:FLAC|AAC|DSF|ALAC|MP3|24-bit|16-bit)', re.IGNORECASE)

def expand_catno_variants(raw_cat):
    variants = [raw_cat]
    m_bis = re.match(r'^(BIS)(\d+)([A-Za-z]*)$', raw_cat, re.IGNORECASE)
    if m_bis:
        p, num_raw, s = m_bis.group(1).upper(), m_bis.group(2), m_bis.group(3)
        num_clean = num_raw.lstrip('0') or '0'
        num_padded = num_raw.zfill(4) if len(num_raw) < 4 else num_raw
        for n in set([num_clean, num_raw, num_padded]):
            variants.extend([f"{p}-SACD-{n}{s}", f"{p}-CD-{n}{s}", f"{p}-{n}{s}", f"{p} {n}{s}", f"{p}{n}{s}"])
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

def search_mb(raw_cat):
    cat_variants = expand_catno_variants(raw_cat)
    cat_queries = [f'catno:"{c}"' for c in cat_variants]
    lucene_q = " OR ".join(cat_queries)

    for attempt in range(3):
        try:
            res = musicbrainzngs.search_releases(query=lucene_q, limit=5)
            return res.get("release-list", [])
        except Exception as e:
            if "503" in str(e) and attempt < 2:
                time.sleep(3.0 * (attempt + 1))
            else:
                return []
    return []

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

        if not raw_cat:
            out_lines.append("  *Warning: No catalog number parsed.*\n")
            continue

        releases = search_mb(raw_cat)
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
            if label_info and isinstance(label_info, dict):
                cat_found = label_info.get("catalog-number", "")
                lbl_obj = label_info.get("label")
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
