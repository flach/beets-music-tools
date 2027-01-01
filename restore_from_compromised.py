import os
import re
import shutil
import sys
import mutagen

SOURCE_DIR = "/Volumes/Music/Stereo/Classical/FLAC 16-bit"
COMPROMISED_DIR = "/Volumes/Music/Stereo_Tagged_compromised"
EXTS = {'.flac', '.m4a', '.aac', '.dsf', '.dff', '.mp3', '.alac', '.wav'}

CATNO_RE = re.compile(r'([A-Za-z0-9.-]+)\s+(?:FLAC|AAC|DSF|ALAC|MP3|24-bit|16-bit)', re.IGNORECASE)

DRY_RUN = "--apply" not in sys.argv

def main():
    if not os.path.exists(COMPROMISED_DIR):
        print(f"Error: {COMPROMISED_DIR} does not exist.")
        return

    print("==================================================")
    print("      RESTORING AUDIO FROM COMPROMISED STORE     ")
    print("==================================================")
    if DRY_RUN:
        print(" [DRY RUN MODE] No files will be moved. Pass '--apply' to execute moves.\n")
    else:
        print(" [APPLY MODE] Moving matched audio files back into source folders...\n")

    # 1. Map catalog numbers to target FLAC 16-bit folders missing audio
    target_folders = {}
    for d in os.listdir(SOURCE_DIR):
        folder_path = os.path.join(SOURCE_DIR, d)
        if os.path.isdir(folder_path) and not d.startswith('.'):
            # Count current audio files
            audio_count = sum(1 for root, _, files in os.walk(folder_path) 
                              for f in files if not f.startswith('.') and os.path.splitext(f)[1].lower() in EXTS)
            
            m = CATNO_RE.search(d)
            if m:
                raw_cat = m.group(1)
                norm_cat = re.sub(r'[^A-Z0-9]', '', raw_cat.upper())
                digits = re.sub(r'^[A-Z]+', '', norm_cat).lstrip('0')
                target_folders[norm_cat] = (folder_path, audio_count)
                if digits:
                    target_folders[digits] = (folder_path, audio_count)

    # 2. Scan compromised folder for audio tracks
    matched_files = []
    for root, _, files in os.walk(COMPROMISED_DIR):
        for f in files:
            if f.startswith('.'):
                continue
            ext = os.path.splitext(f)[1].lower()
            if ext in EXTS:
                file_path = os.path.join(root, f)
                
                # Check tags and path for catalog tokens
                catno_found = ""
                try:
                    audio = mutagen.File(file_path, easy=True)
                    if audio:
                        catno_found = " ".join(audio.get('catalognum', []))
                except Exception:
                    pass

                search_text = f"{file_path} {catno_found}"
                norm_text = re.sub(r'[^A-Z0-9]', '', search_text.upper())
                
                # Try matching against known catalog numbers
                matched_target = None
                for cat_token, (dst_dir, current_count) in target_folders.items():
                    if len(cat_token) >= 3 and cat_token in norm_text:
                        matched_target = dst_dir
                        break

                if matched_target:
                    matched_files.append((file_path, matched_target))

    print(f"Found {len(matched_files)} audio file(s) matching missing source folders.\n")

    restored_count = 0
    for src_file, dst_dir in matched_files:
        filename = os.path.basename(src_file)
        dst_file = os.path.join(dst_dir, filename)
        
        rel_src = os.path.relpath(src_file, COMPROMISED_DIR)
        rel_dst = os.path.basename(dst_dir)
        
        if DRY_RUN:
            print(f" [Match]: {filename} -> {rel_dst}/")
        else:
            if not os.path.exists(dst_file):
                shutil.move(src_file, dst_file)
                restored_count += 1
                print(f" [Moved]: {filename} -> {rel_dst}/")

    print("--------------------------------------------------")
    if DRY_RUN:
        print(f"Dry run complete. Found {len(matched_files)} file(s) ready to restore.")
        print("Run 'python3 ~/Music/beets-music-tools/restore_from_compromised.py --apply' to move them.")
    else:
        print(f"Successfully restored {restored_count} audio file(s) back to {SOURCE_DIR}!")

if __name__ == "__main__":
    main()
