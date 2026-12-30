import sys
import os
import re
import subprocess
import unicodedata

SOURCE_DIR = "/Volumes/Music/Stereo/Classical/FLAC 16-bit"
CONFIG_FILE = os.path.expanduser("~/.config/beets/config.yaml")
OUTPUT_LIST = os.path.expanduser("~/Music/untagged_albums_FLAC16.txt")

if len(sys.argv) > 1:
    SOURCE_DIR = os.path.expanduser(sys.argv[1])
if len(sys.argv) > 2:
    CONFIG_FILE = os.path.expanduser(sys.argv[2])

def clean_text(text):
    if not text:
        return ""
    text = unicodedata.normalize('NFD', text)
    text = "".join(c for c in text if unicodedata.category(c) != 'Mn')
    text = re.sub(r'[^a-zA-Z0-9\s]', ' ', text)
    return re.sub(r'\s+', ' ', text).strip().upper()

def get_imported_tokens_and_numbers():
    tokens = set()
    digits_set = set()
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
                c_text = clean_text(text)
                if c_text:
                    tokens.add(re.sub(r'[^A-Z0-9]', '', c_text))
                for num in re.findall(r'\d{3,}', text):
                    digits_set.add(num)
                    digits_set.add(num.lstrip('0'))
    except Exception as e:
        print(f"Warning loading beets library: {e}")
    return tokens, digits_set

def is_already_imported(folder_name, tokens, digits_set):
    # 1. Check numeric catalog tokens
    num_matches = re.findall(r'\d{3,}', folder_name)
    for num in num_matches:
        if num in digits_set or num.lstrip('0') in digits_set:
            return True

    # 2. Clean folder name & strip artist prefix (e.g. "Beethoven - ")
    clean_name = re.sub(r'\s*\\([^)]*\\)\s*$', '', folder_name).strip()
    if ' - ' in clean_name:
        clean_name = clean_name.split(' - ', 1)[1]

    norm_name = re.sub(r'[^A-Z0-9]', '', clean_text(clean_name))
    if norm_name and norm_name in tokens:
        return True

    # 3. Word set overlap test for long titles
    words = set(w for w in clean_text(clean_name).split() if len(w) > 3)
    if len(words) >= 3:
        for t in tokens:
            matched_words = sum(1 for w in words if w in t)
            if matched_words / len(words) >= 0.7:
                return True

    return False

def main():
    print(f"Loading live beets database records from {CONFIG_FILE}...")
    tokens, digits_set = get_imported_tokens_and_numbers()
    print(f"Loaded {len(tokens)} title tokens and {len(digits_set)} catalog number tokens.\n")

    folders = sorted(
        os.path.join(SOURCE_DIR, d)
        for d in os.listdir(SOURCE_DIR)
        if os.path.isdir(os.path.join(SOURCE_DIR, d)) and not d.startswith('.')
    )

    untagged_folders = []
    skipped_count = 0

    for fpath in folders:
        fname = os.path.basename(fpath)
        if is_already_imported(fname, tokens, digits_set):
            skipped_count += 1
        else:
            untagged_folders.append(fpath)

    with open(OUTPUT_LIST, 'w', encoding='utf-8') as f:
        for folder in untagged_folders:
            f.write(folder + '\n')

    print(f"Scan Complete!")
    print(f" - Already Tagged / Bypassed: {skipped_count} folders")
    print(f" - Truly Untagged Folders: {len(untagged_folders)}")
    print(f" - Updated untagged list written to: {OUTPUT_LIST}")

if __name__ == "__main__":
    main()
