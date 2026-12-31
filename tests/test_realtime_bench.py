import unittest

from experiments import realtime_bench as bench


class WorkerTests(unittest.TestCase):
    def test_only_inert_fixture_allowed(self):
        for tools in ([], ['terminal'], [bench.TOOL, 'write_file']):
            with self.assertRaises(ValueError):
                bench.check_tools(tools)
        bench.check_tools([bench.TOOL])

    def test_steer_must_change_output(self):
        for result in ('Fruit: apple', 'Vegetables: fruit', 'steer did not land: vegetables'):
            self.assertFalse(bench.changed(result))
        self.assertTrue(bench.changed('Vegetables: carrot, cabbage, broccoli'))

    def test_stop_measurements_keep_first_duck_and_exclude_warmup(self):
        run = [{'event': k, 'ms': t, 'value': 'Stop.' if k == 'final' else None}
               for k, t in [('duck', 10), ('duck', 20), ('final', 40), ('cut', 43)]]
        self.assertEqual(bench.stop_rows(run * 2), [(10, 40, 43)])
        with self.assertRaises(ValueError):
            bench.stop_rows(run + run[:-1])

    def test_incomplete_and_mixed_results_do_not_pass(self):
        for response in ('Vegetables: carrot', 'Vegetables: carrot, apple, pear',
                         'Vegetables: carrot, carrot, carrot'):
            self.assertFalse(bench.changed(response))
