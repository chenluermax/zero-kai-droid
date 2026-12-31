"""Read-only run-map01 + LoadUI checks. Clang parses Android and evaluates synthetic cases."""

from hashlib import sha256
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import load_strip as strip
import load_ui
import test_vertex_values as vertex


LOCKS = {
    "gfx_vk_exec.c": "919f5d8d5c0adc13b1ab90e7805d50f907dec67ebeeadf107777b02fec3c5a04",
    "gfx_vk_exec_walker.inc": "3822a020b51b93ed8e5402a07f22caf4540ef50bf2f618bfaa6539e1bfe9c4b7",
    "gfx_vk_exec_pipelines.inc": "90f0da0b68f2471ad4173736e486d690c3f949681e70d82bde03864b5a332db8",
    "gfx_vk_exec_formats.inc": "c3b2a54e263a97f0837af66bc1d65c3c18434ba7eb1df9f382888b5c367249c1",
    "gfx_vk_exec_passes.inc": "d9fa278d33976f08d0144c7b3975e46ec9d66cc87fdc957d2896435e110c2f81",
    "gfx_vk_core.c": "f8e59e9ea645b2ff7c94fb6766d6e53588e44fb1e3cdfcb01330c149beaaec17",
    "gfx_vk_exec_state.inc": "43cb21482d0edf742247c0a7a0111ecc7162cd04f19ff200e4aed45ff98772c3",
    "../gfx/nvn/nvn_dirty.c": "b8de92678623b5e3c4ddf8963a191c1dd1a80ce96d289c901def0979dc634e6a",
}


def portion(text, first, last):
    start = text.index(first)
    return text[start:text.index(last, start)]


def constexpr_fixture(before):
    nvn = (directory / "../gfx/nvn/include/nvn.h").read_text().splitlines()
    obj = (directory / "../gfx/nvn/nvn_obj.h").read_text().splitlines()
    pipes = (directory / "gfx_vk_exec_pipelines.inc").read_text().splitlines()
    header = vertex.declarations(directory) + "\n".join([
        *pipes[241:252], obj[134], "enum {", *(nvn[i-1] for i in (727, 950, 951, 970, 1063)), "};", "",
    ])
    # Real frozen helpers with typed constant-evaluation substitutes for pointer casts.
    xfb, draws = before[strip.XFB].decode(), before[strip.DRAWS].decode()
    passes = (directory / "gfx_vk_exec_passes.inc").read_text()
    body = (portion(xfb, "static uint32_t vfmt_bytes(", "static uint64_t g_vbound_n;") +
            portion(xfb, "static const char *boot101_vmap(", "static const char *boot101_vindices(") +
            portion(xfb, "static unsigned boot101_vwidth(", "static const char *boot101_vfetch(") +
            portion(xfb, "static double boot101_varea(", "static void boot101_vemit(") +
            portion(passes, "static VkRect2D scissor_rect(", "// A clear of some channels only") +
            portion(draws, "static int boot101_facing_view(", "static int boot101_title_pair(") +
            portion(draws, "static int boot101_load_strip(", "static const boot101_resolution *") +
            strip.DIRECT.decode() +
            portion(strip.TRIAL.decode(), "enum boot101_strip_reason {", "static int boot101_strip_trial("))
    body = (body.replace("static ", "constexpr ")
            .replace("__atomic_load_n(&p->has_inner, __ATOMIC_ACQUIRE)", "p->has_inner")
            .replace("__atomic_load_n(&p->lazy, __ATOMIC_ACQUIRE)", "p->lazy")
            .replace("(const void *)(uintptr_t)base", "base")
            .replace("void *chunk = NULL", "const uint8_t *chunk = NULL").replace("(uintptr_t)chunk", "p.lo")
            .replace("const void *ptr =", "const uint8_t *ptr =")
            .replace("(const void *)(uintptr_t)at[b]", "bytes + (at[b] - 1024)")
            .replace("memcmp(&a, &b, sizeof a)", "changed(a,b)"))
    state = (vertex.STATE.replace("struct { VkBuffer", "struct { VkViewport vp; VkRect2D sc; VkBuffer")
             .replace("uint32_t vattr", "va_st vattr")
             .replace("int prim_restart", """VkPipeline bound_pipe; uint32_t pass_w, pass_h;
        float vp[16][4], dnear, dfar; uint8_t vp_sw[16][4]; p_scissor sc;
        int sc_set, prim_restart"""))
    model = (vertex.MODEL.replace("bytes[128]", "bytes[256]").replace("a != 1056", "a != 1088"))
    return header + "VkFormat vertex_format(int,int,int);\n" + model + state + """
    int g_bc_slot, g_gs_split_mode, g_gs_flushing, g_front_ovr, g_no_cull, g_bis_on, g_bis_trace;
    int g_lower_left, g_flipy, prim, recorded, indexed, builds, binds, race;
    unsigned zero;
    VkBuffer bridges[16];
    pkey k;
    p_draw d;
    p_draw_idx idx;
    bool has_idx, dirty, missing;
    constexpr uint64_t nvn_dirty_now() { return 13; }
    constexpr bool nvn_dirty_since_span(const void *, const void *, size_t, uint64_t stamp) {
        return stamp!=13 || dirty;
    }
""" + body + """
    constexpr bool changed(const boot101_strip_sample &a, const boot101_strip_sample &b) {
        for (int n=0;n<2;++n) for (int i=0;i<4;++i) for (int j=0;j<4;++j)
            if (a.v[n][i][j]!=b.v[n][i][j]) return true;
        return false;
    }
    constexpr VkPipeline graphics_pipeline(const pkey *next, VkPipelineLayout layout) {
        if (next->front!=1 || next->cull!=2 || next->dt || next->st || next->blend_en!=1 ||
            k.front || layout!=9 || reads!=8) throw 11;
        ++builds;
        if (race==1) ++gen;
        if (race==2) dirty=true;
        if (race==3) bytes[0]^=1;
        if (race==4) g_bc.vb[1]++;
        if (race==5) deferred=true;
        return missing ? 0 : 11;
    }
    constexpr void vkCmdBindPipeline(VkCommandBuffer, VkPipelineBindPoint bp, VkPipeline pipe) {
        if (pipe!=11 || bp!=VK_PIPELINE_BIND_POINT_GRAPHICS || reads!=16) throw 12;
        ++binds;
    }
    constexpr void put(unsigned at, float value) {
        uint32_t bits=__builtin_bit_cast(uint32_t,value);
        for (int j=0;j<4;++j) bytes[at+j]=(uint8_t)(bits>>(j*8));
    }
    constexpr void rectangle(int first, bool transpose=false, float width=1) {
        d.first=first;
        S.vbuf[0].size=(first+4)*12; S.vbuf[1].size=(first+4)*16;
        for (unsigned i=0;i<4;++i) {
            unsigned at=(first+i)*12;
            float x=(i&1) ? width : 0, y=(i&2) ? -1 : 0;
            put(at,transpose ? -y : x); put(at+4,transpose ? x : y); put(at+8,.5f);
            put(64+(first+i)*16,1);
        }
    }
    constexpr void setup() {
        k.key[0]=vs.key=UINT64_C(0xdf171aeb178a4209); k.key[1]=fs.key=UINT64_C(0xff52068bc10377f8);
        S.sh[0]=&vs; S.sh[1]=&fs; fs.stage=1; vs.local[0]=9;
        S.pass_w=S.vp[0][2]=1920; S.pass_h=S.vp[0][3]=1080; S.dfar=1;
        S.bound_pipe=10; g_bc.vp={0,0,1920,1080,0,1}; g_bc.sc.extent={1920,1080};
        g_front_ovr=g_bc_slot=g_bis_trace=-1; recorded=1;
        d.prim=prim=5; d.count=4; d.instances=1;
        k.topo=VK_PRIMITIVE_TOPOLOGY_TRIANGLE_STRIP; k.cull=2; k.mode=2;
        k.samples=k.ncol=k.blend_en=1; k.wmask[0]=7; k.cfmt[0]=91;
        k.bl[0].src=5; k.bl[0].dst=6; k.bl[0].eq=1;
        k.nattr=k.nbind=2; k.attr[0]={0,0,106,0}; k.attr[1]={3,1,109,0};
        k.bind[0]={0,12,0,0}; k.bind[1]={1,16,0,0};
        S.vattr[0]={34,0,0}; S.vattr[3]={46,0,1};
        S.vstream[0]={12,0}; S.vstream[1]={16,0};
        S.vbuf[0].address=1024; S.vbuf[1].address=1088;
        p.base=p.lo=1024; p.end=p.hi=1280; p.serial=p.zero_copy=1; p.boff=32;
        p.flags=NVN_MEMORY_POOL_FLAGS_CPU_UNCACHED | NVN_MEMORY_POOL_FLAGS_GPU_CACHED;
        g_bc.vb[0]=g_bc.vb[1]=p.buf=2; g_bc.vo[0]=32; g_bc.vo[1]=96;
        rectangle(0);
    }
    constexpr bool trial(int expected) {
        unsigned front=k.front,cull=k.cull;
        int result=-1;
        if (boot101_load_strip(&k,prim,indexed,has_idx ? &idx : nullptr))
            result=boot101_strip_select(&k,boot101_strip_direct(&d,recorded),bridges,zero,nullptr,9);
        if (result!=expected || k.cull!=cull) return false;
        if (!result) return k.front==1 && binds==1 && builds==1 && S.bound_pipe==11 && reads==16;
        if (result<B101_STRIP_READ && reads) return false;
        return !binds && front==k.front && S.bound_pipe==10;
    }
};
"""


CASES = {
    "OK": ["", "d.instances=0", "rectangle(1)", "rectangle(1,true)", "k.cfmt[0]=44",
           "g_flipy=g_lower_left=1", "p.boff=0; g_bc.vo[0]=0; g_bc.vo[1]=64",
           "S.pass_w=S.vp[0][2]=g_bc.vp.width=g_bc.sc.extent.width=1280; "
           "S.pass_h=S.vp[0][3]=g_bc.vp.height=g_bc.sc.extent.height=720"],
    "NONE": ["k.key[0]++", "k.key[1]++", "k.key[2]=1", "S.sh[2]=&fs", "indexed=1",
             "has_idx=true", "prim=7", "k.topo=3"],
    "DIRECT": ["recorded=0", "d.ind=1", "d.mdi_cnt=1", "d.mdi_i=1", "d.mdi_max=1", "d.mdi_stride=16",
               "d.prim=7", "g_tf_on=1",
               "g_bc_slot=0", "g_gs_split_mode=1", "g_gs_flushing=1", "k.restart=1"],
    "COUNT": ["d.first=-1", "d.first=INT32_MAX", "d.count=3", "d.count=5", "d.instances=-1",
              "d.instances=2", "d.base_instance=1"],
    "OVERRIDE": ["g_front_ovr=1", "g_no_cull=1", "debug=2", "g_var_now=5", "g_bis_on=1",
                 "g_bis_trace=2", "k.debug_mode=1", "k.gs_split=1", "k.alt=1", "vs.xfb=1",
                 "k.um[1]=1", "k.im[0]=1", "k.dual=1", "k.atest=1"],
    "RASTER": ["k.front=1", "k.cull=0", "k.cull=1", "k.mode=1", "k.raster_discard=1",
               "k.dt=1", "k.st=1", "k.clip_neg1=1", "k.bias_en=1"],
    "OUTPUT": ["k.ncol=2", "k.wmask[0]=15", "k.blend_en=0", "k.samples=2", "k.a2c=1",
               "k.logic_en=1", "k.bl[0].src=2", "k.bl[0].dst=2", "k.bl[0].eq=3", "k.cfmt[0]=37"],
    "VIEW": ["g_bc.vp.x=1", "g_bc.vp.height=-1080", "g_bc.vp.minDepth=.1f", "S.dfar=.5f",
             "S.vp_sw[0][1]=1", "g_lower_left=1", "S.vp[0][2]=1919", "g_bc.sc.extent.width=1919",
             "g_bc.sc.offset.y=1", "S.sc_set=1"],
    "INPUTS": ["k.nattr=3", "k.nbind=1", "vs.local[0]=13", "vs.local[1]=1", "vs.local[2]=1",
               "vs.key++", "fs.key++", "vs.stage=1", "fs.stage=0", "S.sh[0]=nullptr", "S.sh[1]=nullptr"],
    "LAYOUT": ["S.vattr[0].fmt=0", "S.vattr[3].stream=0", "S.vattr[0].offset=4", "k.attr[0].loc=2",
               "k.attr[0].binding=16", "k.attr[1].fmt=106", "k.attr[0].off=4", "k.bind[0].binding=1",
               "k.bind[0].stride=16", "k.bind[1].rate=1", "k.bind[0].divisor=1",
               "S.vstream[0].divisor=1", "S.vstream[1].stride=12"],
    "BIND": ["zero=1", "zero=2", "g_x_nobc=1", "g_bc_stale=1", "g_cmd_gen++", "bridges[0]=1",
             "bridges[1]=1", "g_bc.vb[0]=0", "boot101_zero=2", "g_bc.vo[1]++"],
    "RANGE": ["S.vbuf[0].address=0", "S.vbuf[1].address++", "S.vbuf[0].size=UINT64_MAX",
              "S.vbuf[0].size=47", "S.vbuf[1].size=63", "d.first=1", "d.first=INT32_MAX-3"],
    "MAP": ["sparse=true", "untracked=true", "p.has_inner=1", "p.lazy=1", "p.hi=1151",
            "p.flags=NVN_MEMORY_POOL_FLAGS_VIRTUAL", "g_bc.vb[0]++", "g_bc.vo[0]+=4", "g_bc.vo[1]+=4"],
    "BACKING": ["p.serial=0", "p.shadow=bytes", "p.shadow=bytes; p.zero_copy=0"],
    "BUSY": ["pending=true", "deferred=true", "fault=5"],
    "READ": [f"fault={i}" for i in (1, 2, 3, 4, 6, 7, 8, 9)],
    "FLOAT": ["put(36,__builtin_inff())", "put(112,__builtin_nanf(\"\"))"],
    "CHANGED": ["dirty=true", *(f"race={i}" for i in range(1, 6))],
    "COLOR": ["put(112,.25f)"],
    "CLIP": ["put(36,1.1f)", "put(44,-.5f)", "put(44,.25f)"],
    "SHAPE": ["put(36,.25f)", "put(16,.5f)", "rectangle(0,false,0)", "rectangle(0,false,.0001f)"],
    "WINDING": ["rectangle(0,false,-1)", "rectangle(0,true,-1)"],
    "PIPE": ["missing=true"],
}


class Strip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if "directory" not in globals():
            raise unittest.SkipTest("supply the locked run-map01 Android directory")
        for name, digest in LOCKS.items():
            if sha256((directory / name).read_bytes()).hexdigest() != digest:
                raise AssertionError(name)
        cls.before = load_ui.apply({strip.DRAWS: (directory / strip.DRAWS).read_bytes()})
        cls.before[strip.XFB] = (directory / strip.XFB).read_bytes()
        cls.after = strip.apply(cls.before)

    def test_delta(self):
        tree = {**self.before, "other": b"unchanged"}
        self.assertEqual(strip.apply(tree), self.after)
        self.assertEqual(tree, {**self.before, "other": b"unchanged"})
        self.assertEqual(set(self.after), {strip.DRAWS, strip.XFB})
        edits = strip.edits(tree[strip.DRAWS])
        for name, source in self.after.items():
            self.assertEqual(sha256(source).hexdigest(), strip.POSTIMAGES[name])
            for old, new in reversed(edits[name]):
                self.assertEqual(source.count(new), 1)
                source = source.replace(new, old)
            self.assertEqual(source, self.before[name])
            for bad in (self.after[name], source+b" ", bytearray(source), None):
                with self.assertRaises(ValueError):
                    strip.apply({**tree, name: bad})
            with patch.dict(strip.POSTIMAGES, {name: ""}), self.assertRaises(ValueError):
                strip.apply(tree)
            for anchor in (b"missing anchor", b" "):
                with patch.object(strip, "edits", return_value={name: [(anchor, b"")]}), self.assertRaises(ValueError):
                    strip.apply(tree)
        for bad in (None, {}, *({k: v} for k, v in tree.items())):
            with self.assertRaises(ValueError):
                strip.apply(bad)

    def test_join(self):
        draws, xfb = self.after[strip.DRAWS], self.after[strip.XFB]
        self.assertIn(load_ui.HELPERS, draws)
        self.assertIn(load_ui.REPORT, draws)
        self.assertEqual(xfb.count(b"prepare_draw("), 2)
        self.assertIn(b"prim == 7, NULL, boot101_strip_direct(d, recorded))", xfb)
        self.assertIn(b"1, xib ? NULL : d, NULL)", xfb)
        self.assertEqual(xfb.count(b"boot101_arrays(&d, 0)"), 2)
        self.assertEqual(xfb.count(b"boot101_arrays(d, 1)"), 1)
        self.assertIn(b"else boot101_arrays(&e->u.d, 0)", xfb)
        self.assertLess(draws.index(b"set_dynamic(cb);"), draws.index(strip.EARLY))
        self.assertLess(draws.index(strip.EARLY), draws.index(b".front = k.front"))
        self.assertLess(draws.index(strip.LATE), draws.index(load_ui.REPORT))
        self.assertEqual(draws.count(b"vk_buf_at("), self.before[strip.DRAWS].count(b"vk_buf_at("))
        for marker in (b"boot101 load-strip", b"boot101 load-ui", b"boot101 title-ready", b"boot101 ui-ready"):
            self.assertEqual((draws+xfb).count(marker), 1)
        for pattern in (rb"vkCmdDraw\w*\([^;]*;", rb"boot101_vemit\([^;]*;", rb"vbuf_bound\([^;]*;"):
            self.assertEqual(re.findall(pattern, xfb), re.findall(pattern, self.before[strip.XFB]))
        self.assertEqual(re.findall(rb"k->(\w+)\s*=(?!=)", strip.TRIAL), [b"front"])
        self.assertEqual(strip.TRIAL.count(b"VKLOG("), 1)
        self.assertNotRegex(strip.TRIAL, rb"%[pxfg]|%llx|vk_ubd_read|vk_buf_at|vkCmdDraw|vk_wait|fopen|getenv")

    def test_checked_replay(self):
        checks, cases = [], []
        for reason, variants in CASES.items():
            expected = "-1" if reason == "NONE" else f"Replay::B101_STRIP_{reason}"
            for change in variants:
                cases.append(f"case {len(checks)}: {change}; break;")
                checks.append("static_assert([]{Replay r{}; r.setup(); "
                              f"return r.check({expected}, {len(checks)});" + "}());\n")
        body = constexpr_fixture(self.before).rstrip().removesuffix("};")
        vertex.clang(body + "constexpr bool check(int why, int n) {switch(n) {\n" + "\n".join(cases) +
                     "\n} return trial(why);}\n};\n" + "".join(checks), cpp=True)


if __name__ == "__main__":
    directory = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
