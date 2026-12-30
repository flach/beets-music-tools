import os
import sys
import subprocess

CONFIG = os.path.expanduser("~/.config/beets/config.yaml")

def purge_orphaned_db_records():
    print("Checking beets database for missing file references...")
    out = subprocess.check_output(
        ["beet", "-c", CONFIG, "list", "-f", "$id\t$path"],
        text=True
    )
    
    missing_queries = []
    for line in out.splitlines():
        parts = line.strip().split('\t')
        if len(parts) == 2:
            item_id, path = parts[0], parts[1]
            if not os.path.exists(path):
                missing_queries.append(f"id:{item_id}")
                
    print(f"Found {len(missing_queries)} orphaned track records in database.")
    
    if missing_queries:
        print("Purging orphaned records from database...")
        # Remove in batches of 50 using -f (force, no file deletion)
        for i in range(0, len(missing_queries), 50):
            batch = missing_queries[i:i+50]
            subprocess.run(["beet", "-c", CONFIG, "remove", "-f"] + batch)
        print("Database purge complete.\n")
    else:
        print("No orphaned records found.")

def main():
    purge_orphaned_db_records()

    print("Next step: Run interactive import for your remaining untagged albums:")
    print(f"  beet -c ~/.config/beets/config.yaml import -l ~/Music/untagged_albums_FLAC16.txt")

if __name__ == "__main__":
    main()
