from __future__ import annotations

import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts.install_rhino_ui import (
    ROOT,
    icon_block,
    patch_alias_text,
    patch_rui_text,
)


class RhinoUiInstallerTests(unittest.TestCase):
    def setUp(self):
        self.light = (
            ROOT / "assets" / "branding" / "PF-light.svg"
        ).read_text(encoding="utf-8")
        self.dark = (ROOT / "assets" / "branding" / "PF.svg").read_text(
            encoding="utf-8"
        )
        self.rui = """<RhinoUI>
  <tool_bar_groups>
  </tool_bar_groups>
  <tool_bars>
  </tool_bars>
  <macros>
  </macros>
  <icons>
  </icons>
</RhinoUI>
"""

    def test_icon_block_embeds_both_svg_files(self):
        block = icon_block(self.light, self.dark)
        self.assertIn('filename="PF-light.svg"', block)
        self.assertIn('filename="PF.svg"', block)
        self.assertIn("clip0_617_1478", block)
        self.assertIn("clip0_596_215", block)
        ET.fromstring(f"<root>{block}</root>")

    def test_patch_rui_adds_macro_toolbar_and_icons(self):
        patched, changed = patch_rui_text(
            self.rui, self.light, self.dark
        )
        self.assertTrue(changed)
        root = ET.fromstring(patched)
        self.assertIsNotNone(root.find(".//macros/macro_item"))
        self.assertIsNotNone(root.find(".//icons/icon"))
        self.assertIsNotNone(root.find(".//tool_bars/tool_bar"))
        self.assertIsNotNone(
            root.find(".//tool_bar_groups/tool_bar_group")
        )
        script = root.find(".//macros/macro_item/script")
        self.assertEqual(script.text, "PFUI")

    def test_patch_rui_is_idempotent(self):
        patched, _ = patch_rui_text(self.rui, self.light, self.dark)
        again, changed = patch_rui_text(patched, self.light, self.dark)
        self.assertFalse(changed)
        self.assertEqual(patched, again)

    def test_alias_is_created_in_minimal_settings(self):
        settings = """<settings id="2.0"><settings>
  <child key="Options">
    <child key="AliasList">
      <entry key="AliasDictionary"><dictionary /></entry>
    </child>
  </child>
</settings></settings>
"""
        patched = patch_alias_text(settings, '_-RunPythonScript "ui.py"')
        root = ET.fromstring(patched)
        value = root.find(
            ".//child[@key='AliasList']/entry[@key='AliasDictionary']"
            "/dictionary/value[@key='PFUI']"
        )
        self.assertIsNotNone(value)
        self.assertEqual(value.text, '_-RunPythonScript "ui.py"')

    def test_alias_replaces_existing_value(self):
        settings = """<settings id="2.0"><settings>
  <child key="Options">
    <child key="AliasList">
      <entry key="AliasDictionary">
        <dictionary><value key="PFUI">old</value></dictionary>
      </entry>
    </child>
  </child>
</settings></settings>
"""
        patched = patch_alias_text(settings, "new")
        root = ET.fromstring(patched)
        value = root.find(
            ".//child[@key='AliasList']/entry[@key='AliasDictionary']"
            "/dictionary/value[@key='PFUI']"
        )
        self.assertEqual(value.text, "new")
        self.assertEqual(patched.count('key="PFUI"'), 1)


if __name__ == "__main__":
    unittest.main()
