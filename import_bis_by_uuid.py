import os
import sys
import subprocess
import musicbrainzngs

musicbrainzngs.set_useragent("ClassicalLibraryTagger", "1.0", "https://musicbrainz.org")

CONFIG = os.path.expanduser("~/.config/beets/config.yaml")
BASE_DIR = "/Volumes/Music/Stereo/Classical/FLAC 16-bit"

BIS_TARGETS = [
    ("BIS1130", "A la française - Music for saxophone and piano (BIS1130 FLAC 16-bit)"),
    ("BIS1686", "Aho - Concert for Chamber Orchestra (BIS1686 FLAC 16-bit)"),
    ("BIS936",  "Aho - Symphonies Nos 2  7 (BIS936 FLAC 16-bit)"),
    ("BIS396",  "Aho - Symphony No.1 (BIS396 FLAC 16-bit)"),
    ("BIS706",  "Aho - Symphony No.9 (BIS706 FLAC 16-bit)"),
    ("BIS856",  "Aho - Symphony No.10 (BIS856 FLAC 16-bit)"),
    ("BIS1229", "Antiquities - Music for viola and accordion (BIS1229 FLAC 16-bit)"),
    ("BIS1769", "Bach - Oboe Concertos (BIS1769 FLAC 16-bit)"),
    ("BIS1218", "Beethoven - Grosse Fuge for string orchestra (BIS1218 FLAC 16-bit)"),
    ("BIS726",  "Borodin - Symphonies No.1 and 2 (BIS726 FLAC 16-bit)"),
    ("BIS1353", "Brahms - Clarinet Sonatas & Trio (BIS1353 FLAC 16-bit)"),
    ("BIS213",  "Brahms - Viola Sonatas (BIS213 FLAC 16-bit)"),
    ("BIS946",  "Bruckner - Symphony No.8 (BIS946 FLAC 16-bit)"),
    ("BIS1248", "Classical Trombone Concertos (BIS1248 FLAC 16-bit)"),
    ("BIS1414", "Feinberg - Piano Sonatas Nos. 7-12 (BIS1414 FLAC 16-bit)"),
    ("BIS1358", "Glazunov - Symphony No.3 (BIS1358 FLAC 16-bit)"),
    ("BIS1521", "Handel - Messiah Highlights (BIS1521 FLAC 16-bit)"),
    ("BIS955",  "Handel - The Recorder Sonatas (BIS955 FLAC 16-bit)"),
    ("BIS2107", "Hungarian String Trios (BIS2107 FLAC 16-bit)"),
    ("BIS943",  "J.S. Bach - Guitar Sonatas (BIS943 FLAC 16-bit)"),
    ("BIS1106", "Piano music by Agathe Backer Grondahl (BIS1106 FLAC 16-bit)"),
    ("BIS1040", "Saint-SaÃ«ns - Piano Concertos Nos.1 & 2 (BIS1040 FLAC 16-bit)"),
    ("BIS555",  "Saint-Saens - Symphony No.3 (BIS555 FLAC 16-bit)"),
    ("BIS507",  "Schnittke - Cello Concerto No.1 (BIS507 FLAC 16-bit)"),
    ("BIS577",  "Schnittke - Symphony no.1 (BIS577 FLAC 16-bit)"),
]

def fetch_mbid(cat_code):
    num = "".join(c for c in cat_code if c.isdigit())
    queries = [
        f'catno:"BIS-CD-{num}"',
        f'catno:"BIS-SACD-{num}"',
        f'catno:"BIS-{num}"',
        f'catno:"{num}" AND label:BIS'
    ]
    for q in queries:
        try:
            res = musicbrainzngs.search_releases(query=q, limit=5)
            releases = res.get("release-list", [])
            if releases:
                return releases[0]["id"]
        except Exception:
            continue
    return None

def main():
    print("Starting exact UUID resolution and quiet import...")
    print("--------------------------------------------------")
    for cat_code, folder in BIS_TARGETS:
        full_path = os.path.join(BASE_DIR, folder)
        if not os.path.exists(full_path):
            print(f"Skipping (not found): {folder}")
            continue

        print(f"Resolving UUID for {cat_code}...")
        mbid = fetch_mbid(cat_code)
        if mbid:
            print(f" -> Found UUID: {mbid} for {folder}")
            subprocess.run(["beet", "-c", CONFIG, "import", "-q", "--search-id", mbid, full_path])
        else:
            print(f" -> Could not resolve UUID for {cat_code}")

    print("--------------------------------------------------")
    print("UUID import sweep completed!")

if __name__ == "__main__":
    main()
