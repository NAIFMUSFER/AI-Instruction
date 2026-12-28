#!/usr/bin/env python3
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[2]
UI=ROOT/'public/app/ui/connected-workspace.mjs'

class ConnectedTypologyIsolation(unittest.TestCase):
    def test_generation_routes_residential_options_only_for_residential(self):
        src=UI.read_text(encoding='utf-8')
        start=src.index('async function generation(option)')
        body=src[start:src.index('\n}\n',start)]
        # home: the type chosen on the page; an uploaded plan never takes the options either.
        self.assertIn("const home=$('cwType').value==='residential'",body)
        self.assertIn("program=!source.source_id&&home?residentialOptions.program(briefProgram(doubts),option):briefProgram(doubts);",body)
        self.assertEqual(body.count('residentialOptions.program('),1)
        self.assertNotIn("const program=source.source_id?briefProgram():residentialOptions.program(briefProgram(),option);",src)

    def test_warehouse_help_remains_typology_specific(self):
        src=UI.read_text(encoding='utf-8')
        self.assertIn("$('cwType').value==='residential'",src)
        # The side help box was removed (2026-11 redesign); the typed example in
        # the description box now carries the warehouse-specific guidance.
        copy=src[src.index('function projectCopy()'):src.index('let root,')]
        self.assertIn("$('cwBrief').placeholder=residential?",copy)
        self.assertIn("مثال للمستودعات",copy)

if __name__=='__main__': unittest.main()
