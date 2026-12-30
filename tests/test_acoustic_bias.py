import unittest

from experiments.acoustic_bias import PrefixBias, score


class AcousticTests(unittest.TestCase):
    def test_partial_and_overlapping_terms(self):
        tree = PrefixBias([[2, 10, 11], [2, 10, 12], [10, 13]], boundary=2)
        self.assertEqual(tree.next([]), set())
        self.assertEqual(tree.next([2]), set())  # standalone space
        self.assertEqual(tree.next([7, 2, 10]), {11, 12, 13})
        self.assertEqual(tree.next([7, 2, 10, 11]), set())
        self.assertEqual(tree.roots, {10})

    def test_substitution_and_spurious_term(self):
        self.assertEqual(score("pay cash", "Pay Cache!", ["Cache"]), (1, 2, 0, 0, 1))

    def test_repeated_hits(self):
        self.assertEqual(score("Redis, Redis.", "Redis", ["Redis"]), (1, 2, 1, 2, 0))


class NamesTests(unittest.TestCase):
    def test_names_mode_excludes_ordinary_words_and_both_casings(self):
        from experiments.acoustic_bias import name_paths
        self.assertEqual(name_paths(["Beets", "Hermes", "Cash"],
                                    [[i] for i in range(6)]), [[2], [3]])


class StreamTests(unittest.TestCase):
    def test_bias_only_follows_tokens_in_this_session(self):
        from types import SimpleNamespace
        from experiments.acoustic_bias import BiasedJoint

        tree = PrefixBias([[3, 4]], boundary=2)
        model = SimpleNamespace(joint=lambda *args: 10)
        vectors = {frozenset(): None, frozenset([4]): 2}
        tokens = []
        stream = BiasedJoint(model, tokens, tree, vectors)
        self.assertEqual(stream.joint(None, None), 10)
        tokens.append(3)
        self.assertEqual(stream.joint(None, None), 12)
        self.assertEqual(stream.joint(None, None), 12)
        other = BiasedJoint(model, [], tree, vectors)
        self.assertEqual(other.joint(None, None), 10)
        tokens.append(5)
        self.assertEqual(stream.joint(None, None), 10)


class CloudTests(unittest.IsolatedAsyncioTestCase):
    async def test_no_connection_for_unmatched_clip(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from experiments import acoustic_cloud

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "test0.pcm").write_bytes(b"different")
            with (patch.object(acoustic_cloud, "synth", return_value=b"generated"),
                  patch.object(acoustic_cloud, "measure") as measure):
                with self.assertRaises(ValueError):
                    await acoustic_cloud.run(root, "test")
                measure.assert_not_called()

    async def test_interim_is_timed_but_only_final_words_count(self):
        from unittest.mock import AsyncMock, patch
        from experiments import acoustic_cloud

        socket = AsyncMock()
        socket.__aiter__.return_value = [
            '{"type":"Results","channel":{"alternatives":[{"transcript":"red"}]}}',
            '{"type":"Results","is_final":true,"channel":{"alternatives":'
            '[{"transcript":"Redis"}]}}',
            '{"type":"Metadata"}',
        ]
        with patch("websockets.asyncio.client.connect", AsyncMock(return_value=socket)):
            data = await acoustic_cloud.measure("test", bytes(32), ["Redis"])
        self.assertEqual(data["raw"], "Redis")
        self.assertLessEqual(data["first"], data["first_final"])
        self.assertEqual(socket.send.await_count, 2)
        socket.close.assert_awaited_once()
