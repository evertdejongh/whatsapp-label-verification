import unittest

from spec_title_normalize import normalize_segments, normalize_title


class NormalizeTitleTest(unittest.TestCase):
    def check(self, raw, expected):
        self.assertEqual(normalize_title(raw), expected)
        self.assertEqual(normalize_title(expected), expected)  # idempotent

    def test_wrapped_country_name(self):
        self.check("KINGDOM OF | SAUDI ARABIA | 4.5 kg", "KINGDOM OF SAUDI ARABIA | 4.5 kg")

    def test_missing_pack_size_split(self):
        self.check("KINGDOM OF SAUDI ARABIA 4.5 kg", "KINGDOM OF SAUDI ARABIA | 4.5 kg")
        self.check("17d VIETNAM 4.5 kg", "17d VIETNAM | 4.5 kg")

    def test_wrapped_customer(self):
        self.check("EDEKA | NETTO | 10x500g clamshell punnets | Trauben Mix label",
                   "EDEKA NETTO | 10x500g clamshell punnets | Trauben Mix label")
        self.check("EDEKA | NETTO | 4.5 kg | Netto paperbag", "EDEKA NETTO | 4.5 kg | Netto paperbag")

    def test_umlauts(self):
        self.check("EDEKA | 4.5 kg Black carton | Herzstűcke paper bag",
                   "EDEKA | 4.5 kg Black carton | Herzstücke paper bag")
        self.check("EDEKA: | 10 x 500g clamshell punnets | GUT & GüNSTIG label",
                   "EDEKA | 10 x 500g clamshell punnets | GUT & GÜNSTIG label")
        # decomposed u + combining diaeresis
        self.check("Herzstücke", "Herzstücke")

    def test_leaves_good_titles_alone(self):
        for title in [
            "USA | DAYKA & HACKETT | for SAM'S CLUB | 6 x 1.36 kg (3 lbs) Punnets | Double sided labels",
            "MALAYSIA | 4.5 kg slider bags / 10x500 g | clamshell punnets",
            "ALDI & LIDL UK | 11x400 g heatseal punnets | SABLE SEEDLESS®",
            "DOLE NORDIC | for Costco Nordic | 6x1.36 kg (3 lb) clamshell punnets | Dole (Nordic) labels",
            "LIDL EU | 4.5 kg carton | Generic Paper bag",
            "Grower meeting notes March 2027",
        ]:
            self.assertEqual(normalize_title(title), title)

    def test_segments_from_ocr_lines(self):
        self.assertEqual(
            normalize_segments(["KINGDOM OF", "SAUDI ARABIA", "4.5 kg"]),
            ["KINGDOM OF SAUDI ARABIA", "4.5 kg"],
        )


if __name__ == "__main__":
    unittest.main()
