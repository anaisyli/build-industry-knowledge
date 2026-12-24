"""web_research.py offline: unrelated web results are dropped."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import web_research  # noqa: E402


class WebResearchTests(unittest.TestCase):
    def test_unrelated_results_are_dropped(self) -> None:
        rows = [{"title": "阿凡达 火与烬 在线观看", "url": "https://v.qq.com/x"},
                {"title": "Vacuum belt drying of fruit extracts", "url": "https://doi.org/x"}]
        self.assertEqual(web_research.relevant(rows, "vacuum belt dryer principle"), rows[1:])

    def test_html_is_reduced_to_text(self) -> None:
        self.assertEqual(web_research.strip_html("<p>A&amp;B</p><script>x</script>").strip(), "A&B")


if __name__ == "__main__":
    unittest.main()
