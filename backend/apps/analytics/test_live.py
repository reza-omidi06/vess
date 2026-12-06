from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase
from PIL import Image, ImageDraw

from apps.accounts.models import Organization
from apps.cameras.models import Camera

from .models import AnalyticsRule


class LiveAnalysisTests(TestCase):
    def setUp(self):
        org = Organization.objects.create(name="Camera site", slug="camera-site")
        self.camera = Camera.objects.create(name="Camera", organization=org, nvr_channel=4)
        cache.clear()

    def test_crossing_detects_each_separate_pass_in_the_configured_direction(self):
        from .live import LiveFrameAnalysis

        rule = AnalyticsRule.objects.create(organization=self.camera.organization, camera=self.camera, kind="tripwire",
            config={"lines": [[[.15, .5], [.85, .5]]], "direction": "a-to-b"})
        analysis = LiveFrameAnalysis()
        positions = [None, 30, 42, 50, 58, 72, None, None, None,
                     75, 60, 40, 23, None, None, None, 27, 44, 54, 67]
        hits = []
        for center in positions:
            frame = Image.new("L", (112, 100))
            if center is not None:
                ImageDraw.Draw(frame).rectangle((42, center - 5, 58, center + 5), fill=255)
            hits.extend(analysis.analyze(frame, [rule]))
        self.assertEqual([event.details["direction"] for event in hits], ["a-to-b", "a-to-b"])

    def test_motion_still_uses_the_rule_when_camera_recording_is_off(self):
        from .live import LiveFrameAnalysis

        rule = AnalyticsRule.objects.create(organization=self.camera.organization, camera=self.camera, kind="motion",
            config={"regions": [[.35, .35, .65, .65]], "min_changed_percent": 6})
        analysis = LiveFrameAnalysis()
        blank = Image.new("L", (100, 100))
        outside = blank.copy()
        ImageDraw.Draw(outside).rectangle((2, 2, 24, 24), fill=255)
        inside = outside.copy()
        ImageDraw.Draw(inside).rectangle((38, 38, 62, 62), fill=255)
        self.assertFalse(self.camera.is_recording)
        self.assertEqual(list(analysis.analyze(blank, [rule])), [])
        self.assertEqual(list(analysis.analyze(outside, [rule])), [])
        self.assertEqual([event.rule.pk for event in analysis.analyze(inside, [rule])], [rule.pk])

    def test_periodic_worker_leaves_live_rules_to_the_stream_reader(self):
        from .tasks import run_enabled_rules

        for kind in ("motion", "tripwire", "alpr"):
            AnalyticsRule.objects.create(organization=self.camera.organization, camera=self.camera, kind=kind)
        with self.settings(LIVE_ANALYTICS_ENABLED=True), patch("apps.analytics.tasks.dispatch_rule", return_value=True) as dispatch:
            self.assertEqual(run_enabled_rules(), 1)
            self.assertEqual(dispatch.call_args.args[0].kind, "alpr")
