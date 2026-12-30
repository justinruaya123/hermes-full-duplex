"""Use real Hermes profile overrides and isolated config files. No provider calls."""

import tempfile
import unittest
from pathlib import Path

from fastapi import HTTPException
from hermes_constants import reset_hermes_home_override, set_hermes_home_override

from dashboard import plugin_api as api


class ProfileIsolation(unittest.IsolatedAsyncioTestCase):
    async def test_enabling_a_second_profile_does_not_transfer_audio(self):
        with tempfile.TemporaryDirectory() as root:
            profiles = Path(root) / "profiles"
            a, b = profiles / "alpha", profiles / "beta"
            for profile in (a, b):
                profile.mkdir(parents=True)
                (profile / "config.yaml").write_text(
                    "plugins:\n  enabled: [hermes-full-duplex]\n"
                )
            token = set_hermes_home_override(a)
            try:
                api.require_enabled()
                first = await api.start(api.Start(asr="hermes"))
                packet = api.Packet(id=first["id"], sequence=0, audio="")
                other = set_hermes_home_override(b)
                try:
                    api.require_enabled()
                    with self.assertRaises(HTTPException) as error:
                        await api.cancel(packet)
                    self.assertEqual(error.exception.status_code, 404)
                    second = await api.start(api.Start(asr="hermes"))
                    await api.cancel(api.Packet(id=second["id"], sequence=0, audio=""))
                finally:
                    reset_hermes_home_override(other)
                await api.cancel(packet)
                self.assertEqual(api.turns, {})
            finally:
                reset_hermes_home_override(token)

    def test_disabled_profile_refuses_even_when_listed_as_enabled(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / "config.yaml").write_text(
                "plugins:\n  enabled: [hermes-full-duplex]\n"
                "  disabled: [hermes-full-duplex]\n"
            )
            token = set_hermes_home_override(root)
            try:
                with self.assertRaises(HTTPException) as error:
                    api.require_enabled()
                self.assertEqual(error.exception.status_code, 403)
            finally:
                reset_hermes_home_override(token)
