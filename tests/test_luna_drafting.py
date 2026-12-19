"""Regression checks for the BSC Luna response and built-in fallback."""
import runpy
import unittest
from types import SimpleNamespace
from unittest.mock import patch


class DraftingModelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Import with directory creation and dotenv loading disabled.
        with patch("pathlib.Path.mkdir"), patch("dotenv.load_dotenv"):
            from app import drafting
        cls.drafting = drafting

    def test_model_selection(self):
        for configured, expected in (
            ("", "gpt-6-luna"),
            ("gpt-4.1-mini", "gpt-6-luna"),
            ("gpt-4.1-mini-2025-04-14", "gpt-6-luna"),
            ("gpt-5.6-sol", "gpt-5.6-sol"),
        ):
            with self.subTest(configured=configured), patch.dict(
                "os.environ", {"OPENAI_MODEL": configured}
            ), patch("pathlib.Path.mkdir"), patch("dotenv.load_dotenv"):
                self.assertEqual(runpy.run_module("app.settings", run_name="bsc_test_settings")["OPENAI_MODEL"], expected)

    def test_luna_request_and_fallback(self):
        case = {"observations": ["Synthetic example: dividend risks were not documented."]}
        valid = '{"appeal_justification":"We acknowledge the missing disclosure.", "crf_wording":"I understand yields are not guaranteed."}'
        for status, output, mode in (
            ("completed", valid, "openai_style_guided"),
            ("incomplete", valid, "built_in_example_style_rules"),
            ("completed", "invalid-json", "built_in_example_style_rules"),
            ("completed", '{"appeal_justification":"ok","crf_wording":null}', "built_in_example_style_rules"),
        ):
            with self.subTest(status=status, mode=mode), patch.multiple(
                self.drafting, OPENAI_API_KEY="dummy", OPENAI_MODEL="gpt-6-luna"
            ), patch.object(self.drafting, "similar_memory", return_value=[]), patch("openai.OpenAI") as api:
                create = api.return_value.responses.create
                create.return_value = SimpleNamespace(status=status, output_text=output)
                result = self.drafting.draft_case(case.copy())
                request = create.call_args.kwargs
                self.assertEqual(request["model"], "gpt-6-luna")
                self.assertEqual(request["reasoning"], {"effort": "none"})
                self.assertNotIn("temperature", request)
                fmt = request["text"]["format"]
                self.assertEqual(fmt["type"], "json_schema")
                self.assertTrue(fmt["strict"])
                self.assertEqual(fmt["schema"]["required"], ["appeal_justification", "crf_wording"])
                self.assertEqual(result["drafting_mode"], mode)
                self.assertTrue(result["appeal_justification"].strip())
                self.assertTrue(result["crf_wording"].strip())
