#!/bin/bash

CONFIG="$HOME/.config/beets/config.yaml"
BASE_DIR="/Volumes/Music/Stereo/Classical/FLAC 16-bit"

echo "Starting non-interactive targeted import for 25 single BIS releases..."
echo "---------------------------------------------------------------------"

import_album() {
    local search_id="$1"
    local folder_name="$2"
    local full_path="$BASE_DIR/$folder_name"

    if [ -d "$full_path" ]; then
        echo "Processing: $folder_name..."
        beet -c "$CONFIG" import -q --search-id "$search_id" "$full_path"
    else
        echo "Skipping (folder not found): $folder_name"
    fi
}

import_album "BIS-CD-1130" "A la française - Music for saxophone and piano (BIS1130 FLAC 16-bit)"
import_album "BIS-SACD-1686" "Aho - Concert for Chamber Orchestra (BIS1686 FLAC 16-bit)"
import_album "BIS-CD-936" "Aho - Symphonies Nos 2  7 (BIS936 FLAC 16-bit)"
import_album "BIS-CD-396" "Aho - Symphony No.1 (BIS396 FLAC 16-bit)"
import_album "BIS-CD-706" "Aho - Symphony No.9 (BIS706 FLAC 16-bit)"
import_album "BIS-CD-856" "Aho - Symphony No.10 (BIS856 FLAC 16-bit)"
import_album "BIS-CD-1229" "Antiquities - Music for viola and accordion (BIS1229 FLAC 16-bit)"
import_album "47d08f8f-c35c-4100-abde-ad3cb246ca53" "Bach - Oboe Concertos (BIS1769 FLAC 16-bit)"
import_album "BIS-CD-1218" "Beethoven - Grosse Fuge for string orchestra (BIS1218 FLAC 16-bit)"
import_album "BIS-CD-726" "Borodin - Symphonies No.1 and 2 (BIS726 FLAC 16-bit)"
import_album "BIS-CD-1353" "Brahms - Clarinet Sonatas & Trio (BIS1353 FLAC 16-bit)"
import_album "BIS-CD-213" "Brahms - Viola Sonatas (BIS213 FLAC 16-bit)"
import_album "BIS-CD-946" "Bruckner - Symphony No.8 (BIS946 FLAC 16-bit)"
import_album "BIS-CD-1248" "Classical Trombone Concertos (BIS1248 FLAC 16-bit)"
import_album "BIS-CD-1414" "Feinberg - Piano Sonatas Nos. 7-12 (BIS1414 FLAC 16-bit)"
import_album "BIS-CD-1358" "Glazunov - Symphony No.3 (BIS1358 FLAC 16-bit)"
import_album "BIS-SACD-1521" "Handel - Messiah Highlights (BIS1521 FLAC 16-bit)"
import_album "BIS-CD-955" "Handel - The Recorder Sonatas (BIS955 FLAC 16-bit)"
import_album "BIS-SACD-2107" "Hungarian String Trios (BIS2107 FLAC 16-bit)"
import_album "BIS-CD-943" "J.S. Bach - Guitar Sonatas (BIS943 FLAC 16-bit)"
import_album "BIS-CD-1106" "Piano music by Agathe Backer Grondahl (BIS1106 FLAC 16-bit)"
import_album "BIS-CD-1040" "Saint-SaÃ«ns - Piano Concertos Nos.1 & 2 (BIS1040 FLAC 16-bit)"
import_album "BIS-CD-555" "Saint-Saens - Symphony No.3 (BIS555 FLAC 16-bit)"
import_album "BIS-CD-507" "Schnittke - Cello Concerto No.1 (BIS507 FLAC 16-bit)"
import_album "BIS-CD-577" "Schnittke - Symphony no.1 (BIS577 FLAC 16-bit)"

echo "---------------------------------------------------------------------"
echo "All 25 BIS single CD imports completed!"
