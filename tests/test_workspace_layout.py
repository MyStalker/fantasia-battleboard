"""Static DOM contract for the local responsive workspace; no browser dependency."""
from html.parser import HTMLParser
from pathlib import Path
import unittest

WEB=Path(__file__).resolve().parents[1]/"battleboard"/"web"


class Markup(HTMLParser):
    void={"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}

    def __init__(self):
        super().__init__()
        self.stack=[]
        self.ids={}
        self.panels={}
        self.errors=[]

    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        ident=attrs.get("id")
        if ident:
            if ident in self.ids:self.errors.append("Duplicate ID: "+ident)
            self.ids[ident]=(tag,attrs,tuple(x[1] for x in self.stack if x[1]))
        if "data-panel" in attrs:
            name=attrs["data-panel"]
            if name in self.panels:self.errors.append("Duplicate panel: "+name)
            self.panels[name]=attrs
        if tag not in self.void:self.stack.append((tag,ident))

    def handle_endtag(self, tag):
        if tag in self.void:return
        if not self.stack or self.stack[-1][0]!=tag:
            self.errors.append("Mismatched closing markup: "+tag)
            return
        self.stack.pop()


class WorkspaceMarkupTests(unittest.TestCase):
    def setUp(self):
        self.doc=Markup()
        self.doc.feed((WEB/"index.html").read_text(encoding="utf-8"))

    def test_entire_editor_has_balanced_markup_unique_controls_and_all_panels(self):
        self.assertEqual([],self.doc.errors)
        self.assertEqual([],self.doc.stack)
        expected={"tokens","arena","terrain","combatant","actions","statuses","movement",
                  "targeting","environment","medium","zones","effects","journal"}
        self.assertEqual(expected,set(self.doc.panels))
        self.assertEqual(["tokens"],[name for name,attrs in self.doc.panels.items() if attrs["aria-pressed"]=="true"])
        for name,attrs in self.doc.panels.items():
            self.assertEqual(name,attrs["aria-controls"])
            self.assertEqual("section",self.doc.ids[name][0])
            self.assertIn("editor-inspector-body",self.doc.ids[name][2])
        ids=self.doc.ids
        for name in ("undo","redo","open-history","open-dice","new-encounter","open-player",
                     "open-presets","restore-png","board","side-view","range","ruler","grid","show-trails",
                     "snap-token","snap-region","fit","zoom-in","zoom-out","initiative-form","next-turn"):
            self.assertIn(name,ids)

    def test_global_picker_and_status_survive_panel_switch_or_dock_collapse(self):
        ids=self.doc.ids
        for name in ("token-list","selected-context","select-active-token","use-range-token"):
            ancestors=ids[name][2]
            self.assertIn("editor-inspector",ancestors)
            self.assertNotIn("editor-inspector-body",ancestors)
        self.assertNotIn("editor-inspector",ids["status"][2])
        self.assertNotIn("initiative-panel",ids["status"][2])
        self.assertEqual("status",ids["status"][1]["role"])
        self.assertNotIn("editor-inspector",ids["current-turn"][2])
        self.assertEqual("editor-inspector",ids["toggle-inspector"][1]["aria-controls"])
        self.assertEqual("true",ids["toggle-inspector"][1]["aria-expanded"])
        self.assertEqual("initiative-panel",ids["open-initiative"][1]["aria-controls"])
        self.assertEqual("false",ids["focus-map"][1]["aria-pressed"])
        self.assertEqual({"editor-inspector","initiative-panel"},set(ids["focus-map"][1]["aria-controls"].split()))
        self.assertNotIn("hidden",ids["editor-inspector"][1])
        self.assertIn("hidden",ids["initiative-panel"][1])


if __name__=="__main__":
    unittest.main()
