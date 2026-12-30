import os
import sys
import re
import shutil
import subprocess
import unicodedata

SOURCE_DIR = "/Volumes/Music/Stereo/Classical/FLAC 16-bit"
ARCHIVE_DIR = os.path.join(SOURCE_DIR, "_Tagged_Archive")
CONFIG_FILE = os.path.expanduser("~/.config/beets/config.yaml")

CATNO_RE = re.compile(r'([A-Za-z0-9.-]+)\s+(?:FLAC|AAC|DSF|ALAC|MP3|24-bit|16-bit)', re.IGNORECASE)

def clean_text(text):
    if not text:
        return ""
    text = unicodedata.normalize('NFD', text)
    text = "".join(c for c in text if unicodedata.category(c) != 'Mn')
    text = re.sub(r'[^a-zA-Z0-9\s]', ' ', text)
    return re.sub(r'\s+', ' ', text).strip().upper()

def get_imported_tokens():
    imported_tokens = set()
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
                clean_tok = re.sub(r'[^A-Z0-9]', '', clean_text(text))
                if clean_tok:
                    imported_tokens.add(clean_tok)
                for dig in re.findall(r'\d{3,}', text):
                    imported_tokens.add(dig)
                    imported_tokens.add(dig.lstrip('0'))
    except Exception as e:
        print(f"Error querying beets DB: {e}")
        sys.exit(1)
    return imported_tokens

def main():
    print("Checking live beets database for imported albums...")
    imported_tokens = get_imported_tokens()
    print(f"Loaded {len(imported_tokens)} catalog/album tokens from beets DB.\n")

    if not os.path.exists(SOURCE_DIR):
        print(f"Error: Source directory does not exist: {SOURCE_DIR}")
        sys.exit(1)

    folders_to_move = []

    for d in sorted(os.listdir(SOURCE_DIR)):
        folder_path = os.path.join(SOURCE_DIR, d)
        if not os.path.isdir(folder_path) or d.startswith('.') or d.startswith('_'):
            continue

        m = CATNO_RE.search(d)
        raw_cat = m.group(1) if m else ""
        norm_cat = re.sub(r'[^A-Z0-9]', '', raw_cat.upper()) if raw_cat else ""
        digits = re.sub(r'^[A-Z]+', '', norm_cat).lstrip('0') if norm_cat else ""

        digits_in_name = re.findall(r'\d{3,}', d)
        clean_title_tok = re.sub(r'[^A-Z0-9]', '', clean_text(re.sub(r'\s*\\([^)]*\\)\s*$', '', d)))

        is_imported = (
            (norm_cat and norm_cat in imported_tokens) or
            (digits and digits in imported_tokens) or
            (clean_title_tok and clean_title_tok in imported_tokens) or
            any((dig in imported_tokens or dig.lstrip('0') in imported_tokens) for dig in digits_in_name)
        )

        if is_imported:
            folders_to_move.append((d, folder_path))

    if not folders_to_move:
        print("No tagged albums found in source folder to move.")
        return

    print(f"Found {len(folders_to_move)} tagged album folder(s) ready to be archived:")
    for name, _ in folders_to_move:
        print(f" - {name}")

    print(f"\nTarget Subfolder: {ARCHIVE_DIR}")
    confirm = input("\nDo you want to move these folders now? (y/n): ").strip().lower()

    if confirm == 'y':
        os.makedirs(ARCHIVE_DIR, exist_ok=True)
        moved_count = 0
        for name, folder_path in folders_to_move:
            dest_path = os.path.join(ARCHIVE_DIR, name)
            try:
                shutil.move(folder_path, dest_path)
                moved_count += 1
                print(f"Moved: {name}")
            except Exception as e:
                print(f"Error moving {name}: {e}")
        print(f"\nSuccessfully moved {moved_count} tagged album folder(s) to {ARCHIVE_DIR}")
    else:
        print("\nOperation cancelled. No files were moved.")

if __name__ == "__main__":
    main()
