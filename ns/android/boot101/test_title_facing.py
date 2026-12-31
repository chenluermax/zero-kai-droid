"""Join the frozen title trace and compile the derived predicates without linking."""

from hashlib import sha256
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ui_facing as ui
import title_facing as title


SUPPORT = {
    "gfx_vk_exec_passes.inc": "27044115cf87fe821a58a1d30b707ceb383fa04fea0e7a4418d18c2c133eb1af",
    "gfx_vk_exec_pipelines.inc": "0e432c8bdc75d5229d34e0bead8a29b0edecf4c291d85ad5d26332a7f05221a8",
    "gfx_vk_exec_xfb.inc": "cb7823cf75e462e51e37703ab4846d4e8568b3b0de70a6d0b406b10c3ebb641d",
}

# Synthetic interleaved data. The log only proves the index parameters, not strides.
TITLE = """
    k.key[0]=vs.key=0x81ce775cd4efc853ull; k.key[1]=fs.key=0x9614b895c9f5552aull;
    S.pass_w=1920; S.pass_h=1080; S.vp[0][2]=1920; S.vp[0][3]=1080;
    d.count=12; k.cfmt[0]=91; vs.local[0]=15; k.nattr=4; k.nbind=1;
    k.attr[0]={0,0,106,0}; k.attr[1]={1,0,109,12};
    k.attr[2]={2,0,103,28}; k.attr[3]={3,0,109,36};
    k.bind[0]={0,52,0,0}; S.vbuf[0]={1056,4096};
"""
HITS = [
    "", "d.count=96", "d.instances=0", "d.count=96; d.ibuf=UINT64_MAX-387",
    "S.sc_set=1; S.sc={0,0,1920,1080}", "S.vp[0][2]=S.vp[0][3]=0",
    "k.attr[1]={1,16,109,0}; k.nbind=2; k.bind[1]={16,0,0,0}",
    "k.attr[3]={3,2,109,0}; k.nbind=2; k.bind[1]={2,16,0,0}",
]
MISSES = [
    "k.key[0]++", "k.key[1]++", "k.key[2]=1", "S.sh[2]=&vs", "indexed=0", "facing_idx=nullptr",
    "d.prim=7", "d.ind=1", "d.mdi_cnt=1", "d.itype=1", "d.instances=2", "d.instances=-1",
    "d.ibuf=0", "d.ibuf++", "d.count=96; d.ibuf=UINT64_MAX-383",
    "k.topo=4", "k.restart=1", "xvb[0]=1", "g_front_ovr=0", "g_front_ovr=1",
    "g_front_ovr=2; S.poly.front=0", "g_no_cull=1", "S.poly.front=0", "k.cull=0", "k.cull=1",
    "k.mode=1", "k.raster_discard=1", "k.dt=1", "k.st=1", "k.clip_neg1=1",
    "k.debug_mode=1", "g_tf_on=1", "g_var_now=1", "debug=2", "k.alt=1", "k.um[1]=1",
    "k.im[0]=1", "k.dual=1", "k.atest=1", "k.gs_split=1", "k.ncol=2", "k.wmask[0]=15",
    "k.blend_en=0", "k.bl[0].src=6", "k.bl[0].dst=2", "k.bl[0].eq=2", "k.cfmt[0]=44",
    "k.nattr=3", "k.nbind=0", "vs.local[0]=13", "vs.local[1]=1", "vs.local[2]=1",
    "k.attr[3].loc=4", "k.attr[0].binding=16", "k.attr[1]={1,16,109,16}",
    "k.bind[0].rate=1", "k.bind[0].divisor=1", "S.vbuf[0].address=0", "S.vbuf[0].size=0",
    "S.vbuf[0].size=UINT64_MAX", "S.pass_w=1280", "S.pass_h=720",
    "S.pass_w=S.vp[0][2]=1280; S.pass_h=S.vp[0][3]=720",
    "S.vp[0][0]=1", "S.vp[0][1]=1", "S.vp[0][2]=1919", "S.vp[0][3]=-1080",
    "S.dnear=.1f", "S.dfar=.9f", "S.sc_set=1", "S.sc_set=1; S.sc={0,1,1920,1079}",
    "S.sc_set=1; S.sc={0,0,1919,1080}", "S.vp_sw[0][1]=1", "S.vp_sw[0][2]=1",
] + [f"d.count={n}" for n in (-12, 0, 6, 11, 13, 18, 90, 95, 97, 102)]


class TitleFacingTest(unittest.TestCase):
    def test_delta(self):
        tree = {title.NAME: source, "other": b"unchanged"}
        self.assertEqual(title.apply(tree), {title.NAME: revised})
        self.assertEqual(tree, {title.NAME: source, "other": b"unchanged"})
        restored = revised
        for _, insertion in title.EDITS:
            self.assertEqual(restored.count(insertion), 1)
            restored = restored.replace(insertion, b"")
        self.assertEqual(restored, source)
        self.assertLess(revised.index(b"boot101_facing_trial(&k"), revised.index(b"graphics_pipeline(&k"))
        self.assertLess(revised.index(b"set_dynamic(cb);"), revised.index(title.REPORT))
        self.assertEqual(revised.count(b"boot101 ui-ready"), 1)
        self.assertEqual(revised.count(b"boot101 title-ready"), 1)
        self.assertEqual(revised.count(b"boot101 title-input"), 1)
        for bad in (None, {}, *({title.NAME: v} for v in (revised, source+b" ", bytearray(source), ""))):
            with self.assertRaises(ValueError):
                title.apply(bad)

    def test_predicates(self):
        for filename, digest in SUPPORT.items():
            self.assertEqual(sha256((ui.directory / filename).read_bytes()).hexdigest(), digest)
        hits = [TITLE + case for case in HITS]
        misses = [TITLE + case for case in MISSES]
        dock = "S.pass_w=1920; S.pass_h=1080; S.vp[0][2]=1920; S.vp[0][3]=1080; "
        old_hits = ui.baseline.HITS + ui.EXTRA + [dock + case for case in ui.EXTRA]
        old_misses = [case for case in ui.baseline.MISSES if case != ui.CLIPPED] + ui.REJECT
        ui.compile_cases(source.decode(), old_hits, old_misses + hits)
        # Include both contiguous reports in the fixture's C format check.
        with patch.object(ui.ui_facing, "REPORT", title.REPORT + ui.ui_facing.REPORT):
            self.assertIn(ui.ui_facing.REPORT, revised)
            ui.compile_cases(revised.decode(), old_hits + hits, old_misses + misses)


if __name__ == "__main__":
    ui.directory = Path(sys.argv.pop(1))
    source = (ui.directory / title.NAME).read_bytes()
    revised = title.apply({title.NAME: source})[title.NAME]
    unittest.main()
