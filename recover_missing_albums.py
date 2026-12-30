import os
import sys
import subprocess

CONFIG = os.path.expanduser("~/.config/beets/config.yaml")
MISSING_LOG = os.path.expanduser("/workspace/knowledge/missing_files_FLAC16.txt")
SOURCE_DIR = "/Volumes/Music/Stereo/Classical/FLAC 16-bit"

def purge_orphaned_db_records():
    print("Checking beets database for missing file references...")
    out = subprocess.check_output(
        ["beet", "-c", CONFIG, "list", "-f", "$id\t$path"],
        text=True
    )
    
    missing_ids = []
    for line in out.splitlines():
        parts = line.strip().split('\t')
        if len(parts) == 2:
            item_id, path = parts[0], parts[1]
            if not os.path.exists(path):
                missing_ids.append(item_id)
                
    print(f"Found {len(missing_ids)} orphaned track records in database.")
    
    if missing_ids:
        print("Purging orphaned records from database...")
        # Remove in batches of 100
        for i in range(0, len(missing_ids), 100):
            batch = missing_ids[i:i+100]
            subprocess.run(["beet", "-c", CONFIG, "remove", "-x"] + batch)
        print("Database purge complete.\n")

def main():
    purge_orphaned_db_records()

    print("Next step: Run interactive import for your untagged source list:")
    print(f"  beet -c ~/.config/beets/config.yaml import -l ~/Music/untagged_albums_FLAC16.txt")

if __name__ == "__main__":
    main()
