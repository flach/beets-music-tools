import os
import sqlite3

DB_PATH = os.path.expanduser("~/Music/beets_stereo.db")
SOURCE_DIR = "/Volumes/Music/Stereo/Classical/FLAC 16-bit"

def audit_library():
    print("==================================================")
    print("         POST-PURGE BEETS LIBRARY AUDIT           ")
    print("==================================================\n")

    if not os.path.exists(DB_PATH):
        print(f"Error: Database file not found at {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # 1. Audit DB Items (Tracks) vs Disk
    cursor.execute("SELECT id, path, album_id FROM items")
    tracks = cursor.fetchall()
    
    total_tracks = len(tracks)
    missing_files = []
    valid_track_count = 0
    db_album_ids = set()

    for item_id, path_data, album_id in tracks:
        if isinstance(path_data, bytes):
            path_str = path_data.decode('utf-8', errors='ignore')
        else:
            path_str = str(path_data)
            
        if os.path.exists(path_str):
            valid_track_count += 1
            if album_id:
                db_album_ids.add(album_id)
        else:
            missing_files.append((item_id, path_str))

    # 2. Audit DB Albums
    cursor.execute("SELECT id, albumartist, album, catalognum FROM albums")
    albums = cursor.fetchall()
    total_albums = len(albums)

    print("DATABASE & FILE STORE HEALTH:")
    print(f"  • Total Track Records in DB:    {total_tracks}")
    print(f"  • Verified FLAC Files on Disk:   {valid_track_count}")
    print(f"  • Missing / Orphaned DB Records: {len(missing_files)}")
    print(f"  • Total Registered Albums in DB:  {total_albums}")
    print(f"  • Active Albums with Valid Files: {len(db_album_ids)}")
    print("--------------------------------------------------")

    if missing_files:
        print(f"\nWARNING: Found {len(missing_files)} track record(s) in DB missing from disk:")
        for _, p in missing_files[:10]:
            print(f"   - {p}")
        if len(missing_files) > 10:
            print(f"   ... and {len(missing_files) - 10} more.")
    else:
        print("\nPERFECT: 100% of database track records match existing files on disk!")

    # 3. Source Directory Status
    if os.path.exists(SOURCE_DIR):
        source_folders = [
            d for d in os.listdir(SOURCE_DIR)
            if os.path.isdir(os.path.join(SOURCE_DIR, d)) and not d.startswith('.') and not d.startswith('_')
        ]
        print(f"\nRAW SOURCE DIRECTORY STATUS ({SOURCE_DIR}):")
        print(f"  • Total Source Folders Available: {len(source_folders)}")
    
    print("\n==================================================")
    conn.close()

if __name__ == "__main__":
    audit_library()
