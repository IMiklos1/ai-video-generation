import unittest

from assemble_short import ass_time, captions_from_narration, make_ass


class AssembleTests(unittest.TestCase):
    def test_caption_timing_covers_narration(self):
        caps = captions_from_narration(
            "Saturn's rings are disappearing. Not tomorrow, but eventually. "
            "Scientists are studying the particles falling into the planet.", 25.0
        )
        self.assertGreater(len(caps), 2)
        self.assertEqual(caps[0][0], 0)
        self.assertEqual(caps[-1][1], 25.0)
        for first, second in zip(caps, caps[1:]):
            self.assertAlmostEqual(first[1], second[0])

    def test_ass_formatting(self):
        text = make_ass([(0, 1.4, "Saturn's rings are disappearing")])
        self.assertIn("Dialogue: 0,0:00:00.00,0:00:01.40", text)
        self.assertIn("Saturn's rings", text)
        self.assertIn("PlayResY: 1920", text)

    def test_ass_clock(self):
        self.assertEqual(ass_time(62.25), "0:01:02.25")


if __name__ == "__main__":
    unittest.main()
