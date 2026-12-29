import os
import sys
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from mutagen import File as MutagenFile

SOURCE_DIR = "/Volumes/Music/Stereo/Classical/FLAC 16-bit"
DB_PATH = os.path.expanduser("~/Music/beets_stereo.db")
AUDIO_EXTS = {".flac", ".wav", ".aiff", ".m4a", ".mp3", ".ogg", ".dsf"}

def get_duration_signature(folder_path):
    """Reads track durations for a single folder."""
    durations = []
    try:
        entries = os.listdir(folder_path)
    except OSError:
        return folder_path, None

    for f in entries:
        if os.path.splitext(f)[1].lower() in AUDIO_EXTS:
            full_path = os.path.join(folder_path, f)
            try:
                audio = MutagenFile(full_path)
                if audio is not None and audio.info is not None:
                    durations.append(round(audio.info.length))
            except Exception:
                pass
    return folder_path, (tuple(sorted(durations)) if durations else None)

# 1. Load duration signatures from beets SQLite DB (local SSD - instant)
conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
cur.execute("SELECT path, length FROM items WHERE length IS NOT NULL")
folder_lengths = {}
for raw_path, length in cur.fetchall():
    p = raw_path.decode("utf-8", "surrogateescape") if isinstance(raw_path, bytes) else raw_path
    parent = os.path.dirname(p)
    folder_lengths.setdefault(parent, []).append(round(float(length)))
conn.close()

tagged_signatures = {tuple(sorted(lengths)) for lengths in folder_lengths.values()}
tagged_counts = {len(sig) for sig in tagged_signatures}
sys.stderr.write(f"Loaded {len(tagged_signatures)} signatures from {DB_PATH}\n")

# 2. List source folders & track counts (directory listing only - fast on NAS)
sys.stderr.write("Listing source folders on NAS...\n")
candidates_to_inspect = []
definitely_untagged = []
total_source = 0

for root, _, files in os.walk(SOURCE_DIR):
    audio_files = [f for f in files if os.path.splitext(f)[1].lower() in AUDIO_EXTS]
    if not audio_files:
        continue
    total_source += 1
    # If no tagged album even has this track count, it's definitely untagged!
    if len(audio_files) not in tagged_counts:
        definitely_untagged.append(root)
    else:
        candidates_to_inspect.append(root)

sys.stderr.write(
    f"Found {total_source} source folders: {len(definitely_untagged)} immediately unmatched by track count, "
    f"{len(candidates_to_inspect)} need duration check...\n"
)

# 3. Only read FLAC headers on the subset with matching track counts (4 threads for NAS)
remaining = list(definitely_untagged)
with ThreadPoolExecutor(max_workers=4) as pool:
    for idx, (src, sig) in enumerate(pool.map(get_duration_signature, candidates_to_inspect), 1):
        sys.stderr.write(f"\rChecking {idx}/{len(candidates_to_inspect)}: {os.path.basename(src)[:45]:<45}")
        sys.stderr.flush()
        if sig and sig not in tagged_signatures:
            remaining.append(src)

remaining.sort()
sys.stderr.write("\nDone!\n")

print(f"Database checked:           {DB_PATH}")
print(f"Known tagged signatures:    {len(tagged_signatures)}")
print(f"Total source album folders: {total_source}")
print(f"Remaining to be tagged:     {len(remaining)}\n")

for path in remaining:
    print(path)
