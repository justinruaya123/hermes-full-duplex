"""Convert extraction replay JSONL on stdin into per-trial CSV without transcripts."""

import csv
import json
import math
import sys
from statistics import median


def measurement(row):
    costs = sorted(row['costs'])
    paced = row['paced']
    return dict(
        trial='paced' if paced else 'unpaced',
        model=row['path'], target=row['key'], other=row['speaker'], sir_db=row['db'],
        words=row['words'], edits=row['errors'], has_final=int(bool(row['text'])),
        verified_ms=row['verified'] if paced else None,
        caption_audio_ms=row.get('caption_audio_ms'),
        first_caption_ms=row['caption'] if paced else None,
        end_ms=row['end'] if paced else None,
        exit=row['reason'], early=int(row['early']), packets=len(costs),
        packet_median_ms=round(median(costs), 2),
        packet_p95_ms=round(costs[math.ceil(.95 * len(costs)) - 1], 2),
        last_part_median_ms=round(median(row.get('tails', costs)), 2),
    )


if __name__ == '__main__':
    rows = [measurement(json.loads(line)) for line in sys.stdin]
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
