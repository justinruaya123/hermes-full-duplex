"""The managed client may change. The installed Freefall app may not."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from dashboard import freefall_patch as build
from dashboard import freefall_qwen as qwen


class ClientTests(unittest.TestCase):
    def test_only_release_tags(self):
        for tag in ('latest', '0.6.0/other', '1.0.1-rc', '0.6.0\n'):
            with self.assertRaises(ValueError):
                build.release_url(tag)
        self.assertIn('v0.6.0', build.release_url('0.6.0'))

    def test_changed_or_ambiguous_anchor_stops_update(self):
        for text in ('upstream changed', 'live live'):
            with self.assertRaises(ValueError):
                build.once(text, 'live', 'voice')

    def test_warm_start_does_not_build_or_download(self):
        with TemporaryDirectory() as td:
            home = Path(td)
            stock = home/'Freefall.app'
            stock.mkdir()
            (stock/'untouched').write_text('upstream')
            with patch.object(build, 'identity', return_value=('0.6.0', 'one')) as version, \
                 patch.object(build, 'compile_copy') as compile_app, \
                 patch.object(build, 'verify'):
                def stage(stock, dest, tag):
                    dest.mkdir()
                    (dest/'marker').write_text(tag)
                compile_app.side_effect = stage
                one = build.ensure(stock, home/'cache')
                self.assertEqual(one, build.ensure(stock, home/'cache'))
                compile_app.assert_called_once()
                version.return_value = ('0.7.0', 'two')
                compile_app.side_effect = ValueError('unsupported upstream')
                with self.assertRaises(ValueError):
                    build.ensure(stock, home/'cache')
                self.assertEqual((one/'marker').read_text(), '0.6.0')
                compile_app.side_effect = stage
                two = build.ensure(stock, home/'cache')
                self.assertEqual((two/'marker').read_text(), '0.7.0')
                self.assertEqual((stock/'untouched').read_text(), 'upstream')

    def test_route_never_reuses_credential_for_another_model_or_cleartext(self):
        route = dict(default_model=qwen.MODEL, key_env='HERMES_HUB_INFERENCE_KEY',
                     base_url='https://hub.test/hub-sync/inference/eeei/v1')
        for field, value in [('key_env','OTHER'), ('default_model','other'), ('base_url','http://host')]:
            with self.assertRaises(ValueError):
                qwen.environment({**route, field:value}, 'private')
        with patch.dict(os.environ, {'OTHER_API_KEY':'private2', 'FREEFALL_OWNER_TOKEN':'owner'}):
            env = qwen.environment(route,'private')
            self.assertNotIn('OTHER_API_KEY',env)
            self.assertEqual(env['FREEFALL_OWNER_TOKEN'],'owner')
            self.assertEqual(env['OPENAI_COMPATIBLE_API_KEY'],'private')
            self.assertEqual(env['FREEFALL_EXIT_WITH_APP'],'1')
