"""Check the frozen observations, derived delta and isolated host compiler fixtures."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import load_ui as load
import test_vertex_values as vertex


SUPPORT = {
    "passes": "d9fa278d33976f08d0144c7b3975e46ec9d66cc87fdc957d2896435e110c2f81",
    "pipelines": "90f0da0b68f2471ad4173736e486d690c3f949681e70d82bde03864b5a332db8",
    "descriptors": "9b62eb891e4de936d757c1d390b9ee60aed692c01bccaa56bc531b15c669d0f8",
    "xfb": "cb7823cf75e462e51e37703ab4846d4e8568b3b0de70a6d0b406b10c3ebb641d",
}
MARK = b"boot101 load-ui"


def lines(text, start, end):
    return "\n".join(text.splitlines()[start-1:end]) + "\n"


def fixture():
    obj = (directory / "../gfx/nvn/nvn_obj.h").read_text()
    nvn = (directory / "../gfx/nvn/include/nvn.h").read_text()
    desc = support["descriptors"]
    types = (vertex.declarations(directory) + lines(obj, 110, 110).split("FITS")[0] +
             lines(obj, 135, 135) + lines(obj, 164, 164) + "enum {" + lines(nvn, 727, 727) +
             "};\n" + lines(support["pipelines"], 242, 252) + lines(desc, 115, 134) +
             lines(desc, 184, 192))
    state = lines(source.decode(), 7, 8).replace("static struct", "struct") + """
struct {
    vkshader_t *sh[6]; NVNbufferRange vbuf[16]; vs_st vstream[16]; uint32_t vattr[16];
    uint32_t pass_w, pass_h; poly_st poly; uint8_t vp_sw[16][4];
    float vp[16][4], dnear, dfar; p_scissor sc; int sc_set;
} S;
int g_bc_stale, g_dbg_draw_live, g_tf_on, g_var_now, g_lower_left, g_flipy;
int g_x_nobc, g_front_ovr, g_no_cull;
uint64_t g_cmd_gen, g_tex_frame;
""" + lines(support["passes"], 467, 469)
    return types, state


class LoadUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if "directory" not in globals():
            raise unittest.SkipTest("supply the locked run-map01 Android directory")
        for name, digest in SUPPORT.items():
            data = (directory / f"gfx_vk_exec_{name}.inc").read_bytes()
            if sha256(data).hexdigest() != digest:
                raise AssertionError(name)
            support[name] = data.decode()

    def test_locked_insertions(self):
        tree = {load.NAME: source, "other": b"unchanged"}
        self.assertEqual(load.apply(tree), {load.NAME: revised})
        self.assertEqual(tree, {load.NAME: source, "other": b"unchanged"})
        original = revised
        for anchor, insertion in load.EDITS:
            self.assertEqual(original.count(insertion + anchor), 1)
            original = original.replace(insertion + anchor, anchor)
        self.assertEqual(original, source)
        self.assertEqual(revised.count(MARK), 1)
        self.assertLess(revised.rindex(b"vkCmdBindVertexBuffers("), revised.index(load.REPORT))
        self.assertIn(b"buf = vk_zero_buffer(); off = 0; boot101_load_zero |= 1u << b;", revised)
        for token in (b"vkCmd", b"vk_buf_at", b"mtl_addr", b"vk_ubd_read", b"%p", b"tid=", b"sid=",
                      b"cpu_xyz", b"->front =", b".front =", b"boot101_frame", b"boot101_value_ticket"):
            self.assertNotIn(token, load.HELPERS + load.REPORT)
        for bad in (None, {}, *({load.NAME: v} for v in (revised, source+b" ", bytearray(source), ""))):
            with self.assertRaises(ValueError):
                load.apply(bad)
        for edits in ([(b"missing anchor", b"")], [(b" ", b"")], load.EDITS[:-1]):
            with patch.object(load, "EDITS", edits), self.assertRaises(ValueError):
                load.apply(tree)

    def test_host_marker_and_format(self):
        types, state = fixture()
        code = (types + state + lines(support["passes"], 1319, 1328) +
                lines(source.decode(), 355, 370) + lines(support["descriptors"], 397, 414) + """
const boot101_binding *boot101_lookup(const vkshader_t *, int, VkDescriptorSet);
int boot101_texture_current(const boot101_binding *);
#define VKLOG(...) printf("[vk] " __VA_ARGS__)
""" + load.HELPERS.decode() + """
void prepared(pkey k, int prim, int indexed, const p_draw_idx *facing_idx, VkBuffer *xvb,
              unsigned boot101_load_zero, unsigned facing_before, const char *facing_result,
              VkViewport value_view, VkRect2D value_clip, VkPipelineLayout layout, int nsets,
              VkDescriptorSet *sets, uint32_t ndofs, uint32_t *dall) {
""" + load.REPORT.decode() + "}\n")
        # Stream the isolated host relocatable to memory. No link, execution or package.
        obj = subprocess.run(["/usr/bin/clang", "-std=gnu11", "-x", "c", "-Werror", "-Wformat=2",
                              "-O2", "-c", "-o", "-", "-"], input=code.encode(),
                             capture_output=True, timeout=10)
        self.assertEqual(obj.returncode, 0, obj.stderr[:2400])
        self.assertEqual(obj.stdout[:4], b"\x7fELF")
        self.assertEqual(obj.stdout.count(MARK), 1)

    def test_candidates_and_limits(self):
        types, state = fixture()
        # C++ constant evaluation uses typed attributes and single-thread equivalents of atomics.
        state = state.replace("uint32_t vattr", "va_st vattr").replace("static int ", "constexpr int ")
        helpers = load.HELPERS.decode().split("static void boot101_load_note")[0]
        helpers = (helpers.replace("static unsigned seen;", "").replace("static uint64_t seen[2][8];", "")
                   .replace("&seen[strip]", "&signatures[strip]").replace("static ", "constexpr ")
                   .replace("memcpy(&a, &S.vattr[loc], sizeof a);", "a = S.vattr[loc];")
                   .replace("memcmp(g_bc.dofs, dall, sizeof *dall * ndofs)", "different(dall, ndofs)"))
        model = types + """
#define strcmp __builtin_strcmp
#define __atomic_load_n(p, order) (*(p))
#define __atomic_exchange_n(p, value, order) exchange(p, value)
#define __atomic_compare_exchange_n(p, old, value, weak, success, failure) claim(p, old, value)
struct Replay {
""" + state + """
    unsigned seen, events, boot101_load_zero, facing_before;
    uint64_t signatures[2][8];
    vkshader_t vs, fs;
    pkey k;
    p_draw_idx draw;
    const p_draw_idx *facing_idx;
    VkBuffer xvb[16];
    VkViewport value_view;
    VkRect2D value_clip;
    int prim, indexed, nsets;
    VkPipelineLayout layout;
    VkDescriptorSet sets[2];
    uint32_t ndofs, dall[288];
    const char *facing_result;
    boot101_binding f;
    bool stale, missing;
    constexpr bool different(const uint32_t *p, unsigned n) {
        for (unsigned i=0;i<n;i++) if (g_bc.dofs[i]!=p[i]) return true;
        return false;
    }
    constexpr unsigned exchange(unsigned *p, unsigned x) { unsigned old=*p; *p=x; return old; }
    constexpr bool claim(uint64_t *p, uint64_t *old, uint64_t x) {
        if (*p) { *old=*p; return false; } *p=x; return true;
    }
    constexpr const boot101_binding *boot101_lookup(const vkshader_t *, int, VkDescriptorSet) {
        return missing ? nullptr : &f;
    }
    constexpr bool boot101_texture_current(const boot101_binding *) { return !stale; }
""" + helpers + """
    constexpr void boot101_load_note(const pkey *, const p_draw_idx *, const VkBuffer *, unsigned,
        unsigned, const char *, VkViewport, VkRect2D, unsigned strip, const boot101_resolution *thumb) {
        events += thumb ? 4 : strip ? 2 : 1;
    }
    constexpr void setup(bool strip) {
        prim = strip ? 5 : 4; indexed = !strip;
        facing_idx = strip ? nullptr : &draw;
        facing_result = strip ? "other" : "inputs";
        k.topo = strip ? VK_PRIMITIVE_TOPOLOGY_TRIANGLE_STRIP : VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
        k.key[0]=vs.key=strip ? UINT64_C(0xdf171aeb178a4209) : UINT64_C(0xe404f2c96f5a4db6);
        k.key[1]=fs.key=strip ? UINT64_C(0xff52068bc10377f8) : UINT64_C(0x44760c2d97b3b772);
        S.sh[0]=&vs; S.sh[1]=&fs; k.cull=2;
        k.nattr=2; k.nbind=2; k.attr[0]={0,0,106,0}; k.attr[1]={3,1,109,0};
        k.bind[0]={1,16,0,0}; k.bind[1]={0,12,0,0}; S.vattr[0].fmt=34;
        S.vbuf[0]={256,48}; S.vstream[0].stride=12; g_bc.vb[0]=g_bc.vb[16]=1;
        layout=g_bc.lay=1; nsets=g_bc.nsets=2; ndofs=g_bc.ndofs=1;
        sets[0]=g_bc.sets[0]=1; sets[1]=g_bc.sets[1]=2;
        f.texture="real"; f.epoch=f.resolution.image.epoch=1;
        f.resolution.tid=f.resolution.image.tid=2; f.resolution.tex=f.resolution.image.gen=3;
        f.resolution.image.view=1; f.resolution.image.width=228; f.resolution.image.height=128;
    }
    constexpr unsigned report() {
        unsigned front=k.front, cull=k.cull;
        events=0;
""" + load.REPORT.decode() + """
        if (k.front!=front || k.cull!=cull) throw 1;
        return events;
    }
    constexpr bool position(const char *reason) {
        auto a=boot101_load_input(&k,0,xvb,boot101_load_zero);
        return !strcmp(boot101_load_position(&a), reason);
    }
    constexpr bool budget() {
        for (unsigned group=0;group<2;++group) {
            for (unsigned i=1;i<=8;++i)
                if (!boot101_load_first(group,i) || boot101_load_first(group,i)) return false;
            if (boot101_load_first(group,9)) return false;
        }
        return true;
    }
};
static_assert(Replay{}.budget());
"""
        checks = []

        def case(strip, change, predicate):
            checks.append("static_assert([]{Replay r{}; r.setup(%d); %s; return %s;}());\n" %
                          (strip, change, predicate))

        for bad in ("r.k.key[0]++", "r.k.key[1]++", "r.S.sh[2]=&r.fs", "r.k.key[2]=1"):
            for strip in (0, 1):
                case(strip, bad, "r.report()==0")
        for bad in ("r.indexed=1", "r.facing_idx=&r.draw", "r.prim=4", "r.k.topo=3"):
            case(1, bad, "r.report()==0")
        for state in ("", "r.k.front=1", "r.k.cull=0", "r.g_tf_on=1", "r.value_view.height=-1080",
                      "r.k.dt=r.k.st=1", "r.xvb[0]=1", "r.boot101_load_zero=1"):
            case(1, state, "r.report()==2")
        case(0, "", "r.report()==5 && r.report()==1")
        case(0, 'r.facing_result="trial_ccw"; r.k.front=1', "r.report()==4 && !r.report()")
        case(0, 'r.facing_result="layout"; r.missing=true', "!r.report()")
        for bad in ("r.missing=true", "r.stale=true", "r.g_bc_stale=1", "r.g_cmd_gen++", "r.g_x_nobc=1",
                    "r.nsets=1", "r.g_bc.nsets++", "r.layout=0", "r.g_bc.lay++",
                    "r.sets[0]++", "r.sets[1]++", "r.sets[1]=r.g_bc.sets[1]=0",
                    "r.ndofs++", "r.ndofs=r.g_bc.ndofs=289", "r.dall[0]++", "r.vs.key++",
                    "r.fs.key++", "r.vs.set=1", "r.g_dbg_draw_live=4", "r.k.raster_discard=1",
                    'r.f.texture="dummy"', "r.f.epoch++", "r.f.resolution.tex++", "r.f.resolution.tid++",
                    "r.f.resolution.image.view=0", "r.f.resolution.image.width++",
                    "r.f.resolution.image.height--; r.S.pass_w=228; r.S.pass_h=128"):
            case(0, bad, "r.report()==1 && !r.seen")
        default = "r.k.attr[0].binding=r.k.bind[1].binding=16; "
        for reason, change in (
            ("layout_only", ""), ("absent", "r.k.nattr=0"), ("unbound", "r.k.nbind=1"),
            ("unbound", "r.g_bc.vb[0]=0"), ("unbound", "r.g_dbg_draw_live=2"),
            ("unbound", "r.g_bc_stale=1"), ("unbound", "r.g_x_nobc=1"), ("forced_zero", "r.g_var_now=5"),
            ("disabled_default", default+"r.S.vattr[0].fmt=0"),
            ("no_address", default+"r.S.vbuf[0].address=0"), ("invalid_default", default),
            ("lookup_zero", "r.boot101_load_zero=1"), ("bridge", "r.xvb[0]=1"),
            ("empty", "r.S.vbuf[0].size=0"), ("wrap", "r.S.vbuf[0].size=UINT64_MAX"),
            ("short_xyz", "r.S.vbuf[0].size=11"), ("format", "r.k.attr[0].fmt=109"),
            ("stream", "r.S.vattr[0].stream=1"), ("offset", "r.k.attr[0].off=4"),
            ("instance", "r.k.bind[1].rate=1"), ("stride", "r.k.bind[1].stride=16"),
            ("shared", "r.k.attr[1].binding=0"),
        ):
            case(0, change, f'r.position("{reason}")')
        vertex.clang(model + "".join(checks), cpp=True)


if __name__ == "__main__":
    directory = Path(sys.argv.pop(1))
    support = {}
    source = (directory / load.NAME).read_bytes()
    revised = load.apply({load.NAME: source})[load.NAME]
    unittest.main()
