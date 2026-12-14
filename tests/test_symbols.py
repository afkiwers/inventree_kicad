import unittest
from pathlib import Path

from inventree_kicad.symbols import scan


class SymbolTests(unittest.TestCase):
    def test_native_library(self):
        rows = scan(
            Path(__file__).with_name("library.kicad_sym").read_text(encoding="utf-8")
        )
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[1]["fields"]["MPN"], "C100N-25V/R")
        self.assertEqual(rows[1]["fields"]["Voltage"], "25 V")
        self.assertEqual(rows[2]["fields"]["Voltage"], "16 V")
        self.assertEqual(
            rows[1]["fields"]["Footprint"], "Example:SmallCap"
        )
        self.assertTrue(rows[3]["error"])

    def test_forward_reference_and_units(self):
        rows = scan(r"""(kicad_symbol_lib
            (symbol "derived" (extends "mid"))
            (symbol "mid" (extends "base") (property "Value" "0"))
            (symbol "base" (property "Value" "1")
                (property "Note" "±5% \"typ\" (25 °C)")
                (symbol "base_1_1") (symbol "base_2_1")))""")
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["fields"], {"Value": "0", "Note": '±5% "typ" (25 °C)'})

    def test_bad_entries_are_isolated(self):
        rows = scan("""(kicad_symbol_lib (symbol "a" (extends "b"))
          (symbol "b" (extends "a")) (symbol "x" (property "Value"))
          (symbol "y" (property "Value" "1")) (symbol "y" (property "Value" "2"))
          (symbol "ok" (property "Value" "0")))""")
        self.assertTrue(all(row["error"] for row in rows[:-1]))
        self.assertFalse(rows[-1]["error"])

    def test_bom_exclusion(self):
        rows = scan(
            '(kicad_symbol_lib (symbol "A" (in_bom no) (property "MPN" "123"))'
            ' (symbol "B" (extends "A")) (symbol "C" (extends "B") (in_bom yes)))'
        )
        self.assertEqual([r["outside_bom"] for r in rows], [True, True, False])
        self.assertFalse(any(r["error"] for r in rows))

    def test_net_ties(self):
        rows = scan(
            '(kicad_symbol_lib (symbol "link" (property "Footprint" "NetTie:NetTie-2_SMD"))'
            ' (symbol "NetTie_2" (property "Reference" "NT"))'
            ' (symbol "NTC" (in_bom no) (property "Reference" "NT")))'
        )
        self.assertEqual([bool(r["error"]) for r in rows], [True, True, False])

    def test_programming_pads_and_real_parts(self):
        rows = scan(
            '(kicad_symbol_lib (symbol "Pads" (property "Footprint" '
            '"Example:Tag-Connect_TC9999-IDC-FP_Example"))'
            ' (symbol "Pads NL" (in_bom no) (property "Footprint" '
            '"Example:Tag-Connect_TC9999-IDC-NL_Example"))'
            ' (symbol "Tag-Connect cable" (property "MPN" "EXAMPLE-CABLE"))'
            ' (symbol "Cap" (in_bom no) (property "Reference" "C")))'
        )
        self.assertEqual([bool(r["error"]) for r in rows], [True, True, False, False])
        self.assertTrue(rows[-1]["outside_bom"])

    def test_invalid_library(self):
        for text in [
            "",
            "(kicad_sch)",
            "(kicad_symbol_lib)",
            '(kicad_symbol_lib (symbol "x)',
            '("',
        ]:
            with self.assertRaises(ValueError):
                scan(text)
