import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from dashboard import titan


class RecognitionCheck(unittest.IsolatedAsyncioTestCase):
    async def test_opt_in_probe_uses_handshake_only_and_no_unverified_remote(self):
        with patch.object(titan, 'configured') as configured, patch.object(
                titan, 'pressure', return_value=(True, 93)):
            configured.return_value = AsyncMock()
            for status in ({'nemotron': True}, {'nemotron': True, 'enrolled': True, 'reenroll': True}):
                result = await titan.check(status)
                self.assertEqual(result['suggested'], 'nemotron')
                configured.assert_not_called()
            result = await titan.check(dict(nemotron=True, speaker=True, enrolled=True))
            self.assertEqual(result['suggested'], 'titan-eou')
            configured.return_value.feed.assert_not_called()
            self.assertEqual(configured.return_value.connect.await_count, configured.return_value.close.await_count)

    async def test_normal_unknown_spike_and_sustained_pressure(self):
        status = dict(nemotron=True, speaker=True, enrolled=True)
        with patch.object(titan, 'available', return_value='titan-nemotron'):
            for memory, gpu, choice in [(None, None, 'nemotron'), (False, 79, 'nemotron'),
                                        (True, 5, 'titan-nemotron'), (False, 95, 'titan-nemotron')]:
                with patch.object(titan, 'pressure', return_value=(memory, gpu)):
                    self.assertEqual((await titan.check(status))['suggested'], choice)
        with patch.object(titan, 'pressure', return_value=(True, 93)), patch.object(
                titan, 'available', return_value=None):
            self.assertIsNone((await titan.check({**status, 'nemotron': False}))['suggested'])

    async def test_slow_endpoint_cannot_hold_settings_open(self):
        with patch.object(titan, 'configured') as configured:
            client = AsyncMock()
            client.connect.side_effect = asyncio.Event().wait
            configured.return_value = client
            self.assertIsNone(await asyncio.wait_for(titan.available(timeout=.05), .6))
            self.assertTrue(client.close.await_count)
