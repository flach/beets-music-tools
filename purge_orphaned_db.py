import os
import sqlite3

DB_PATH = os.path.expanduser("~/Music/beets_stereo.db")

def purge_orphaned_db():
    if not os.path.exists(DB_PATH):
        print(f"Error: Database file not found at {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT id, path FROM items")
    rows = cursor.fetchall()

    missing_ids = []
    for item_id, path_data in rows:
        if isinstance(path_data, bytes):
            path_str = path_data.decode('utf-8', errors='ignore')
        else:
            path_str = str(path_data)
        
        if not os.path.exists(path_str):
            missing_ids.append((item_id,))

    print(f"Scanned {len(rows)} database track records.")
    print(f"Found {len(missing_ids)} orphaned records pointing to missing files.")

    if missing_ids:
        cursor.executemany("DELETE FROM items WHERE id = ?", missing_ids)
        # Clean up any album records that no longer have any tracks
        cursor.execute(
            "DELETE FROM albums WHERE id NOT IN "
            "(SELECT DISTINCT album_id FROM items WHERE album_id IS NOT NULL AND album_id != '')"
        )
        conn.commit()
        print(f"Successfully purged {len(missing_ids)} orphaned track records and cleaned empty album entries!")
    else:
        print("Database is already clean. No orphaned records found.")

    conn.close()

if __name__ == "__main__":
    purge_orphaned_db()
