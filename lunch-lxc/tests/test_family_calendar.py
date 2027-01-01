import importlib.util
import pathlib
import sys
import unittest


MODULE = pathlib.Path(__file__).parents[1] / "src" / "family_calendar.py"
SPEC = importlib.util.spec_from_file_location("family_calendar", MODULE)
calendar = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
sys.modules[SPEC.name] = calendar
SPEC.loader.exec_module(calendar)


class FamilyCalendarTests(unittest.TestCase):
    def test_only_safe_fields_survive(self):
        source = {
            "summary": "School lunch",
            "start": "2027-01-01",
            "end": "2027-01-02",
            "description": "Private details",
            "location": "A location",
            "url": "https://private.example/",
        }
        self.assertEqual(calendar.sanitize_event(source), {
            "title": "School lunch", "start": "2027-01-01", "end": "2027-01-02", "all_day": True,
        })

    def test_unknown_or_incomplete_event_is_hidden(self):
        self.assertIsNone(calendar.sanitize_event({"summary": "Unknown", "start": "2027-01-01"}))
        self.assertIsNone(calendar.sanitize_event({"summary": "", "start": "2027-01-01", "end": "2027-01-02"}))

    def test_calendar_client_uses_fixed_allowlist(self):
        requests = []

        class Response:
            def __enter__(self): return self
            def __exit__(self, *unused): return False
            def read(self): return b'[]'

        def opener(request, timeout):
            requests.append(request.full_url)
            return Response()

        config = calendar.load_config({
            "HA_URL": "https://ha.example", "HA_TOKEN": "test", "ALLOWED_NETWORKS": "10.20.0.0/16",
        })
        calendar.HomeAssistantClient(config, opener).events(
            __import__("datetime").date(2027, 1, 1), __import__("datetime").date(2027, 2, 1))
        self.assertEqual(len(requests), len(calendar.SAFE_CALENDAR_ENTITIES))
        self.assertTrue(all("calendar.tv_" in url for url in requests))
        self.assertFalse(any("?entity=" in url for url in requests))

    def test_network_must_be_explicit(self):
        with self.assertRaises(ValueError):
            calendar.load_config({"HA_URL": "https://ha.example", "HA_TOKEN": "test"})


if __name__ == "__main__":
    unittest.main()
