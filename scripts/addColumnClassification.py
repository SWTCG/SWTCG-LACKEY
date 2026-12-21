import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SETS_FOLDER = os.path.join(SCRIPT_DIR, "..", "starwars", "sets")

# From swtcg-deck-db/static/setsView.js
MINI_SET_CODES = {'IA', 'EAW', 'BEP', 'GPC', 'WAE', 'VV1', 'VV2', 'VDR', 'HWN', 'MAM', 'LOTA'}

# From swtcg-deck-db/static/cardAliases.js SET_RELEASE_ORDER
SET_RELEASE_ORDER = [
    'AOTC','SR','ANH','BOY','JG','ESB','RAS','PM','ROTJ','ROTS','FOTR','SAV','BOE','RAW',
    'ION','BOH','BH','MAND','SITH','SMUG','JEDI','RO2','TOR','CWSO','RS','ER','EE','AGD',
    'TDT','CAD','TEN','TFA','VP','TAL','SBS','DAN','BL','RO','BOSB','TLJ','SOR','BF','JK',
    'TUF','BOC','SOLO','KAE','TM','TROS','15TH','AAA','FOR','BOTS','TMW','IA','BOBF','EAW',
    'BEP','GPC','MAM','BAE','WAE','ALTA','VV1','VV2','UNION','OBWN','VDR','HWN','LEG',
]

def _build_col_map():
    main_sets = [s for s in SET_RELEASE_ORDER if s not in MINI_SET_CODES]
    mini_sets = [s for s in SET_RELEASE_ORDER if s in MINI_SET_CODES]
    col_map = {}
    for i, s in enumerate(main_sets):
        col_map[s] = f"COL{(i % 5) + 1}"
    for i, s in enumerate(mini_sets):
        col_map[s] = f"COL{(i % 5) + 1}"
    return col_map

SET_TO_COL = _build_col_map()

# Sets not in SET_RELEASE_ORDER but still assigned columns
SET_TO_COL['LOTA'] = 'COL1'
SET_TO_COL['TMR'] = 'COL1'
SET_TO_COL['YV'] = 'COL2'


def _detect_encoding(path):
    for enc in ['utf-8', 'latin1']:
        try:
            with open(path, 'r', encoding=enc) as f:
                f.read()
            return enc
        except UnicodeDecodeError:
            continue
    return 'cp1252'


def process_set_file(path, col_value, dry_run=False):
    encoding = _detect_encoding(path)
    with open(path, 'r', encoding=encoding, newline='') as f:
        lines = f.readlines()

    if not lines:
        return 0

    header_fields = lines[0].rstrip('\r\n').split('\t')
    try:
        class_idx = header_fields.index('Classification')
    except ValueError:
        print(f"  WARNING: no Classification column")
        return 0

    updated_count = 0
    new_lines = [lines[0]]

    for line in lines[1:]:
        stripped = line.rstrip('\r\n')
        if not stripped:
            new_lines.append(line)
            continue

        ending = line[len(stripped):]
        fields = stripped.split('\t')

        while len(fields) <= class_idx:
            fields.append('')

        existing = fields[class_idx]
        entries = [e.strip() for e in existing.split(',') if e.strip()]

        if col_value not in entries:
            if existing.strip():
                fields[class_idx] = existing + ', ' + col_value
            else:
                fields[class_idx] = col_value
            updated_count += 1

        new_lines.append('\t'.join(fields) + ending)

    if not dry_run and updated_count > 0:
        with open(path, 'w', encoding=encoding, newline='') as f:
            f.writelines(new_lines)

    return updated_count


def main():
    dry_run = '--dry-run' in sys.argv

    if dry_run:
        print("DRY RUN - no files will be modified\n")

    print(f"{'Set':<8} {'Col':<6} {'Cards':<8} Notes")
    print("-" * 40)

    total_updated = 0
    skipped = []

    for filename in sorted(os.listdir(SETS_FOLDER)):
        if not filename.endswith('.txt'):
            continue

        set_code = filename[:-4]

        if set_code not in SET_TO_COL:
            skipped.append(set_code)
            continue

        col_value = SET_TO_COL[set_code]
        path = os.path.join(SETS_FOLDER, filename)
        count = process_set_file(path, col_value, dry_run=dry_run)
        label = "updated" if not dry_run else "would update"
        print(f"{set_code:<8} {col_value:<6} {count:<8} cards {label}")
        total_updated += count

    print("-" * 40)
    action = "would update" if dry_run else "updated"
    print(f"Total: {total_updated} cards {action}")

    if skipped:
        print(f"\nSkipped (no column assigned): {', '.join(skipped)}")


if __name__ == '__main__':
    main()
