import os
import sys
import re
import subprocess

CONFIG = os.path.expanduser("~/.config/beets/config.yaml")
UNTAGGED_LIST = os.path.expanduser("~/Music/untagged_albums_FLAC16.txt")

BIS_UUID_MAP = {
    "1130": "53086eb0-7058-45be-bb3e-bfae070868f0",
    "1686": "6b886c55-1f19-4806-a67a-1ce43026ad9b",
    "936":  "827d00f6-d866-41ee-966e-3d8434ce3d05",
    "396":  "16b9cb4b-24fb-4b57-b286-17b5f889ef51",
    "706":  "c2c19e54-bf6e-49c0-9a25-2e6ddcfddc6e",
    "856":  "650638ce-21ed-44fa-9f4c-12dbcaec2215",
    "1229": "9003f4c0-99a3-4462-bfdc-cfa5eb05e1cb",
    "1769": "47d08f8f-c35c-4100-abde-ad3cb246ca53",
    "1218": "c04e2863-bd43-4fec-8869-d3e91515ef82",
    "726":  "9926df49-8c29-4171-8bc4-9d518210dded",
    "1353": "82798e94-0cfc-4e89-8d19-5d27295edcc3",
    "213":  "161bc740-4c31-4127-b507-6cbab6022e03",
    "946":  "72eddf2c-a058-466d-8c10-e7a9e335567b",
    "1248": "5c11a1ef-4301-4d1c-8f1d-9bd93a114a1a",
    "1136": "f4b11e29-65cf-424a-b5e0-192c7ca69603",
    "249":  "7dfa8112-6eb6-4441-b847-5d25cd29efab",
    "1226": "24a1b026-b52b-4029-ba9a-e8d13264624b",
    "273":  "53a7801a-f3b1-4f32-a548-c70e7f77b789",
    "0273": "53a7801a-f3b1-4f32-a548-c70e7f77b789",
    "1414": "eef618df-d5c4-4d22-b5f7-f8fb2c422c53",
    "1358": "46346012-ec7d-45ec-940e-39adca71e425",
    "1083": "2fa84b80-1a73-455b-a78b-d7d810a95b87",
    "1521": "6b88b0b5-2fb0-4543-9828-563dd0bb183a",
    "955":  "9296f30f-b27b-4026-b816-1f6445ea64e3",
    "1806A": "d3fa6a79-5683-4317-9195-23fa97607a97",
    "1806B": "6bfdf694-814d-4951-b8ef-51a4c49d6bd1",
    "1806C": "f75143a5-fdf5-4673-9ef2-19bc3235bca5",
    "1806D": "6687fb49-43df-40cb-9fb3-81b8ae4ec52a",
    "994":  "9dacb1c2-c538-4737-ba8e-352189b09b75",
    "2107": "6a43b2f6-3c0f-4889-8d1d-0e4eb1e6871a",
    "943":  "34db7a9d-b4b6-4b20-9226-0e3f28cfca99",
    "1106": "1fb20a97-9e7f-4318-8686-21aa5c52c78f",
    "1040": "bfef6dca-1a1a-47bd-b118-2ad194e43f11",
    "555":  "56379b8a-efe7-447b-b0b1-62459bad0eb0",
    "507":  "bf3f49d4-976e-4209-91be-30b57c320161",
    "577":  "827d05e2-6bf5-408a-b855-83e9bbfdf1d6",
}

BIS_RE = re.compile(r'BIS(?:-CD|-SACD)?-?(\d+[A-Za-z]*)', re.IGNORECASE)

def get_imported_digits():
    digits_set = set()
    try:
        out = subprocess.check_output(
            ["beet", "-c", CONFIG, "list", "-a", "-f", "$catalognum\t$album\t$path"],
            text=True
        )
        for line in out.splitlines():
            for num in re.findall(r'\d{3,}', line):
                digits_set.add(num)
                digits_set.add(num.lstrip('0'))
    except Exception as e:
        pass
    return digits_set

def main():
    imported_digits = get_imported_digits()
    with open(UNTAGGED_LIST, 'r', encoding='utf-8') as f:
        target_folders = [line.strip() for line in f if line.strip() and os.path.isdir(line.strip())]

    print("--- MANUAL INTERACTIVE COMMANDS FOR MISMATCHED BIS RELEASES ---")
    print("Run these directly in Terminal to review track alignments:\n")

    for folder in target_folders:
        fname = os.path.basename(folder)
        m = BIS_RE.search(fname)
        if not m:
            continue
        raw_code = m.group(1).upper()
        num_digits = re.sub(r'[^\d]', '', raw_code)

        if num_digits in imported_digits or num_digits.lstrip('0') in imported_digits:
            continue

        mbid = BIS_UUID_MAP.get(raw_code) or BIS_UUID_MAP.get(num_digits.lstrip('0'))
        if mbid:
            print(f'beet -c ~/.config/beets/config.yaml import --search-id {mbid} "{folder}"')

if __name__ == "__main__":
    main()
