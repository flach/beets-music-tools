import os
import re
import subprocess

CONFIG_FILE = os.path.expanduser('~/.config/beets/config.yaml')
SOURCE_DIR = '/Volumes/Music/Stereo/Classical/FLAC 16-bit'
OUTPUT_FILE = os.path.expanduser('~/Music/untagged_folders.txt')

imported_tokens = set()
try:
    out = subprocess.check_output(
        ["beet", "-c", CONFIG_FILE, "list", "-a", "-f", "$catalognum\t$album\t$path"],
        text=True
    )
    for line in out.splitlines():
        parts = line.strip().split('\t')
        for part in parts:
            clean = re.sub(r'[^A-Z0-9]', '', part.upper())
            if clean:
                imported_tokens.add(clean)
                digits = re.sub(r'^[A-Z]+', '', clean).lstrip('0')
                if digits:
                    imported_tokens.add(digits)
except Exception as e:
    print(f"Error reading beets library: {e}")
    exit(1)

CATNO_RE = re.compile(r'([A-Za-z0-9.-]+)\s+(?:FLAC|AAC|DSF|ALAC|MP3|24-bit|16-bit)', re.IGNORECASE)

untagged = []
for d in sorted(os.listdir(SOURCE_DIR)):
    full_path = os.path.join(SOURCE_DIR, d)
    if os.path.isdir(full_path) and not d.startswith('.'):
        m = CATNO_RE.search(d)
        if m:
            raw_cat = m.group(1)
            norm_cat = re.sub(r'[^A-Z0-9]', '', raw_cat.upper())
            digits = re.sub(r'^[A-Z]+', '', norm_cat).lstrip('0')

            if norm_cat not in imported_tokens and (not digits or digits not in imported_tokens):
                untagged.append(full_path)

with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
    for path in untagged:
        f.write(path + '\n')

print(f"Successfully wrote {len(untagged)} untagged source folders to {OUTPUT_FILE}")
