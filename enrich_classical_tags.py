import sys
import os
import re
import subprocess
import time
import musicbrainzngs
import mutagen
from mutagen.flac import FLAC
from mutagen.mp4 import MP4

CONFIG_FILE = os.path.expanduser(sys.argv[1]) if len(sys.argv) > 1 else os.path.expanduser("~/.config/beets/config.yaml")

musicbrainzngs.set_useragent("ClassicalTagEnricher", "1.0", "https://musicbrainz.org")

# In-memory caches so repeated movements/composers never trigger duplicate API calls
recording_cache = {}
work_cache = {}
artist_cache = {}
composer_name_cache = {}

PERIOD_RANGES = [
    (500, 1399, "Medieval"),
    (1400, 1599, "Renaissance"),
    (1600, 1649, "Early Baroque"),
    (1650, 1699, "High Baroque"),
    (1700, 1749, "Late Baroque"),
    (1750, 1774, "Early Classical"),
    (1775, 1799, "Late Classical"),
    (1800, 1834, "Early Romantic"),
    (1835, 1869, "High Romantic"),
    (1870, 1899, "Late Romantic"),
    (1900, 1944, "Early Modern"),
    (1945, 9999, "Contemporary"),
]

def derive_classical_period(comp_date_str):
    if not comp_date_str:
        return ""
    # Use completion year (e.g., "1970-1995" -> 1995, "1804" -> 1804)
    years = [int(y) for y in re.findall(r'\d{4}', comp_date_str)]
    if not years:
        return ""
    ref_year = years[-1]
    for start, end, label in PERIOD_RANGES:
        if start <= ref_year <= end:
            return label
    return ""

def extract_year(date_str):
    if not date_str:
        return ""
    m = re.match(r'^(\d{4})', str(date_str).strip())
    return m.group(1) if m else ""

def get_artist_lifespan(artist_id):
    if not artist_id:
        return "", ""
    if artist_id in artist_cache:
        return artist_cache[artist_id]
    try:
        res = musicbrainzngs.get_artist_by_id(artist_id)
        ls = res.get("artist", {}).get("life-span", {})
        birth = extract_year(ls.get("begin"))
        death = extract_year(ls.get("end"))
        artist_cache[artist_id] = (birth, death)
        return birth, death
    except Exception as e:
        print(f"    [Artist lookup warning {artist_id}]: {e}")
        artist_cache[artist_id] = ("", "")
        return "", ""

def search_composer_lifespan(composer_name):
    if not composer_name:
        return "", ""
    # Clean multiple composers (take primary/first composer)
    primary = re.split(r'[;/]', composer_name)[0].strip()
    if primary in composer_name_cache:
        return composer_name_cache[primary]
    try:
        res = musicbrainzngs.search_artists(artist=primary, limit=3)
        artists = res.get("artist-list", [])
        if artists:
            ls = artists[0].get("life-span", {})
            birth = extract_year(ls.get("begin"))
            death = extract_year(ls.get("end"))
            composer_name_cache[primary] = (birth, death)
            return birth, death
    except Exception as e:
        print(f"    [Composer search warning {primary}]: {e}")
    composer_name_cache[primary] = ("", "")
    return "", ""

def get_work_details(work_id):
    if not work_id:
        return "", None
    if work_id in work_cache:
        return work_cache[work_id]
    try:
        res = musicbrainzngs.get_work_by_id(work_id, includes=["artist-rels"])
        work = res.get("work", {})
        ls = work.get("life-span", {})
        begin = extract_year(ls.get("begin"))
        end = extract_year(ls.get("end"))

        if begin and end and begin != end:
            comp_date = f"{begin}-{end}"
        elif begin:
            comp_date = begin
        elif end:
            comp_date = end
        else:
            # Fallback: look for (YYYY) or (YYYY-YYYY) in work title
            m = re.search(r'\((\d{4}(?:\s*[-–]\s*\d{4})?)\)', work.get("title", ""))
            comp_date = m.group(1).replace("–", "-").replace(" ", "") if m else ""

        composer_id = None
        for rel in work.get("artist-relation-list", []):
            if rel.get("type") == "composer":
                composer_id = rel.get("artist", {}).get("id")
                break

        work_cache[work_id] = (comp_date, composer_id)
        return comp_date, composer_id
    except Exception as e:
        print(f"    [Work lookup warning {work_id}]: {e}")
        work_cache[work_id] = ("", None)
        return "", None

def get_recording_work_and_composer(mb_trackid):
    if not mb_trackid:
        return None, None
    if mb_trackid in recording_cache:
        return recording_cache[mb_trackid]
    try:
        res = musicbrainzngs.get_recording_by_id(mb_trackid, includes=["work-rels", "artist-rels"])
        rec = res.get("recording", {})
        work_id = None
        for rel in rec.get("work-relation-list", []):
            if rel.get("type") == "performance":
                work_id = rel.get("work", {}).get("id")
                break
        composer_id = None
        for rel in rec.get("artist-relation-list", []):
            if rel.get("type") == "composer":
                composer_id = rel.get("artist", {}).get("id")
                break
        recording_cache[mb_trackid] = (work_id, composer_id)
        return work_id, composer_id
    except Exception as e:
        print(f"    [Recording lookup warning {mb_trackid}]: {e}")
        recording_cache[mb_trackid] = (None, None)
        return None, None

def write_custom_tags(filepath, comp_date, period, birth_year, death_year):
    ext = os.path.splitext(filepath)[1].lower()
    if ext == ".flac":
        audio = FLAC(filepath)
        audio["COMPOSITION_DATE"] = [comp_date]
        audio["CLASSICAL_PERIOD"] = [period]
        audio["COMPOSER_BIRTHYEAR"] = [birth_year]
        audio["COMPOSER_DEATHYEAR"] = [death_year]
        audio.save()
    elif ext in {".m4a", ".aac", ".alac"}:
        audio = MP4(filepath)
        audio["----:com.apple.iTunes:COMPOSITION_DATE"] = [comp_date.encode("utf-8")]
        audio["----:com.apple.iTunes:CLASSICAL_PERIOD"] = [period.encode("utf-8")]
        audio["----:com.apple.iTunes:COMPOSER_BIRTHYEAR"] = [birth_year.encode("utf-8")]
        audio["----:com.apple.iTunes:COMPOSER_DEATHYEAR"] = [death_year.encode("utf-8")]
        audio.save()

def main():
    print(f"Reading tracks from beets config: {CONFIG_FILE}...")
    # Query path, mb_trackid, composer, title from beets DB separated by tab
    cmd = ["beet", "-c", CONFIG_FILE, "list", "-f", "$path\t$mb_trackid\t$composer\t$title"]
    out = subprocess.check_output(cmd, text=True)
    lines = [l for l in out.splitlines() if l.strip()]
    print(f"Found {len(lines)} tracks to enrich.\n")

    updated = 0
    for idx, line in enumerate(lines, 1):
        parts = line.split("\t")
        if len(parts) < 4:
            continue
        filepath, mb_trackid, composer_tag, title = parts[0], parts[1].strip(), parts[2].strip(), parts[3].strip()
        if not os.path.exists(filepath):
            continue
        existing = mutagen.File(filepath)
        if existing and "COMPOSER_BIRTHYEAR" in existing:
            continue

        work_id, rec_composer_id = get_recording_work_and_composer(mb_trackid)
        comp_date, work_composer_id = get_work_details(work_id)

        # Fallback: check track title for (YYYY) if MusicBrainz work has no life-span
        if not comp_date:
            m = re.search(r'\((\d{4}(?:\s*[-–]\s*\d{4})?)\)', title)
            if m:
                comp_date = m.group(1).replace("–", "-").replace(" ", "")

        composer_id = work_composer_id or rec_composer_id
        if composer_id:
            birth_year, death_year = get_artist_lifespan(composer_id)
        else:
            birth_year, death_year = search_composer_lifespan(composer_tag)

        period = derive_classical_period(comp_date)

        try:
            write_custom_tags(filepath, comp_date, period, birth_year, death_year)
            updated += 1
            if idx % 25 == 0 or idx == len(lines):
                print(f"[{idx}/{len(lines)}] {os.path.basename(filepath)} -> Date='{comp_date}', Period='{period}', Composer={birth_year}-{death_year}")
        except Exception as e:
            print(f"  [Write error on {filepath}]: {e}")

    print(f"\nDone! Enriched {updated} tracks with bespoke classical tags.")

if __name__ == "__main__":
    main()

