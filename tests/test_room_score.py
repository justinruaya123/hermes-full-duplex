import json
import tempfile
import unittest
from pathlib import Path

from experiments.score_room import measure


class RoomScoring(unittest.TestCase):
    def test_worker_boundaries_drops_and_warmup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'sample').mkdir()
            cases = dict(room0=dict(key='x', speaker='B', level='6', text='hello there',
                                    first=100, last=200))
            (root/'sample/cases.json').write_text(json.dumps(cases))
            feed = [dict(event='result', job=1, model='test', seconds=1, chars=4, calls=1)]
            for mode in ('native', 'realtime'):
                common = dict(mode=mode, label='room0', trial=2, job=1)
                feed.append(dict(event='committed', trial=1, mode=mode, value='warm'))
                feed.append(dict(event='trial', covered=True, **common))
                feed.append(dict(event='partial', covered=True, ms=150, **common))
                if mode == 'native':
                    feed.append(dict(event='rejected', covered=True, **common))
                else:
                    feed.append(dict(event='committed', covered=False, ms=250, value='Hello there.', **common))
            (root/'baseline-sample.out').write_text('\n'.join(map(json.dumps, feed)))
            first, second = measure(root, 'baseline', 'sample')
            self.assertEqual((first['edits'], first['covered'], first['commit_ms']), (2, 1, None))
            self.assertEqual((second['edits'], second['covered'], second['caption_ms']), (0, 0, 50))
