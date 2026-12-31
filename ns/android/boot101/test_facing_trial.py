"""Verify in memory. Clang only parses isolated fragments and evaluates static_assert."""

from hashlib import sha256
from pathlib import Path
import re
import sys


POST = {
    "gfx_vk_exec_draws.inc": "bd78fb20ff505e592a6e75fac40c2999b13d39bd382cc3c26ac949e6b3bd24c6",
    "gfx_vk_exec_xfb.inc": "cb7823cf75e462e51e37703ab4846d4e8568b3b0de70a6d0b406b10c3ebb641d",
}


def locked(path, digest):
    data = path.read_bytes()
    assert sha256(data).hexdigest() == digest, path.name
    return data.decode()


def delta(f, d):
    tree = {k: (d / k).read_bytes() for k in POST}
    tree["other.inc"] = b"untouched"
    before = dict(tree)
    out = f.apply(tree)
    assert tree == before and {k: sha256(v).hexdigest() for k, v in out.items()} == POST
    for bad in [None, {}, out, *({n: v} for n, v in tree.items()),
                *({**tree, n: v} for n in POST for v in (tree[n]+b" ", bytearray(tree[n]), None))]:
        try:
            f.apply(bad)
        except ValueError:
            continue
        raise AssertionError("accepted invalid preimage")
    draws, xfb = (out[k].decode() for k in POST)
    orig = tree[f.DRAWS].decode()
    rule, = [line for line in orig.splitlines() if line.startswith("    k.front = ")]
    assert draws.count(rule) == 1
    assert draws.index(rule) < draws.index(f.SELECT) < draws.index("graphics_pipeline(&k, layout)")
    assert draws.index("set_dynamic(cb);") < draws.index(f.REPORT) < draws.index(".front = k.front")
    restored = draws.replace(f.GATE, "").replace(f.SELECT, "").replace(f.REPORT, "")
    assert restored.replace(", const p_draw_idx *facing_idx", "") == orig
    assert "prepare_draw(prim == 7 ? 4 : prim, prim == 7, NULL)" in xfb
    assert "prepare_draw(prim == 7 ? 4 : prim, 1, xib ? NULL : d)" in xfb
    assert xfb.count("prepare_draw(") == 2
    assert xfb.index("if (!pair) return;") < xfb.index(f.SECOND)
    assert xfb.index("vkCmdDrawIndexed(cb, (uint32_t)d->count") < xfb.index("boot101_vemit(NULL, d, (uint32_t)d->count")
    for name in POST:
        tokens = rb"(?:vkCmd\w+|getenv|vk_ubd_read|vk_gpu_pending|vk_ubd_overlaps)\([^;]*?;"
        assert re.findall(tokens, tree[name]) == re.findall(tokens, out[name])
    assert not re.search(r"getenv|DM_|vkCmd|%[px]|%llx|vk_wait|vk_buf_at|vk_pool_of", f.GATE+f.SELECT+f.REPORT+f.SECOND)
    assert re.findall(r"k->(\w+)\s*=(?!=)", f.GATE) == ["front"]
    return draws, xfb, rule


# The fixture fills fields absent from R2 with ordinary, explicit synthetic values.
SETUP = """
    constexpr bool trial(int scenario, bool hit) {
        setup();
        pkey k = {};
        k.key[0]=vs.key; k.key[1]=fs.key;
        k.topo=VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST; k.cull=2; k.mode=2;
        k.ncol=1; k.wmask[0]=7; k.blend_en=1; k.bl[0].src=5; k.bl[0].dst=6; k.bl[0].eq=1;
        k.cfmt[0]=44; k.nattr=k.nbind=3;
        k.attr[0]={0,0,106,0}; k.attr[1]={2,2,103,0}; k.attr[2]={3,1,109,0};
        k.bind[0]={0,12,0,0}; k.bind[1]={1,16,0,0}; k.bind[2]={2,8,0,0};
        S.vattr[0]={34,0,0}; S.vattr[2]={22,0,2}; S.vattr[3]={46,0,1};
        for (int i=0;i<3;++i) S.vbuf[i]={1056,72};
        S.pass_w=1280; S.pass_h=720; S.dfar=1; S.vp[0][2]=1280; S.vp[0][3]=720;
        S.poly.front=1; g_front_ovr=-1; g_lower_left=g_flipy=1;
        p_draw_idx d={4,2,6,0,0,1,1024};
        const p_draw_idx *facing_idx=&d;
        int indexed=1;
        VkBuffer xvb[16]={};
        switch (scenario) {
        CASES
        default: return false;
        }
        RULE
        unsigned keep_cull = k.cull;
        SELECT
        return k.cull == keep_cull &&
               k.front == (hit ? 1u : facing_before) &&
               (!__builtin_strcmp(facing_result,"trial_ccw")) == hit && reads==0;
    }
"""

HITS = [
    "", "k.cfmt[0]=91", "k.cfmt[0]=91; k.bl[0].dst=2", "d.instances=0",
    "S.vp[0][2]=S.vp[0][3]=0",
    "S.vp[0][3]=-720; S.vp[0][1]=720; S.vp_sw[0][1]=1",
    "S.sc_set=1; S.sc={0,0,1280,720}",
]
MISSES = [
    "k.key[0]++", "k.key[1]++", "k.key[2]=1", "S.sh[2]=&vs", "indexed=0", "facing_idx=nullptr",
    "d.prim=7", "d.prim=5", "d.ind=1", "d.mdi_cnt=1", "d.count=3", "d.count=7",
    "d.itype=1", "d.itype=3", "d.instances=2", "d.instances=-1", "d.ibuf=0", "d.ibuf++",
    "d.ibuf=UINT64_MAX-3", "k.topo=4", "k.restart=1", "xvb[1]=2",
    "g_front_ovr=0", "g_front_ovr=1", "g_front_ovr=2; S.poly.front=0", "g_no_cull=1",
    "S.poly.front=0", "k.cull=0", "k.cull=1", "k.mode=1", "k.raster_discard=1", "k.dt=1", "k.st=1",
    "k.clip_neg1=1", "k.debug_mode=1", "g_tf_on=1", "g_var_now=1", "debug=2", "k.alt=1",
    "k.um[1]=1", "k.im[0]=1", "k.dual=1", "k.atest=1", "k.gs_split=1",
    "k.ncol=2", "k.wmask[0]=15", "k.blend_en=0", "k.bl[0].src=6", "k.bl[0].dst=2",
    "k.bl[0].eq=2", "k.cfmt[0]=37", "k.nattr=2", "k.nbind=2", "vs.local[0]=7", "vs.local[1]=1",
    "S.vattr[0].fmt=33", "k.attr[2].loc=1", "k.attr[1].binding=1", "k.attr[0].fmt=109",
    "k.attr[0].off=4", "k.bind[0].stride=16", "k.bind[1].rate=1", "k.bind[2].divisor=1",
    "S.vbuf[2].size=0", "S.vbuf[1].address=0", "S.vbuf[0].size=UINT64_MAX",
    "S.pass_w=720", "S.pass_h=1280", "S.vp[0][0]=1", "S.vp[0][1]=1", "S.vp[0][2]=1279",
    "S.vp[0][3]=-720", "S.vp[0][3]=719", "S.dnear=.1f", "S.dfar=.9f", "S.sc_set=1",
    "S.sc_set=1; S.sc={0,1,1280,719}", "S.vp_sw[0][1]=1", "S.vp_sw[0][2]=1",
    "g_flipy=0; S.poly.front=0", "g_lower_left=0; S.poly.front=0",
]

AREA = """
    double area;
    const char *issue;
    unsigned tails;
    constexpr void note(const char *, unsigned long long, unsigned, double a) { area=a; ++tails; }
    constexpr void note(const char *, unsigned long long, unsigned, const char *s) { issue=s; ++tails; }
    constexpr bool tail(int mode, const char *error) {
        setup();
        p_draw_idx d={4,2,6,-1,0,1,1024};
        g_bc.it=VK_INDEX_TYPE_UINT32;
        S.vbuf[0]={1056,48}; g_bc.vo[0]=64;
        S.vattr[0]={34,0,0}; S.vstream[0]={12,0};
        for (unsigned i=0;i<128;++i) bytes[i]=0;
        bytes[0]=1; bytes[4]=2; bytes[8]=3; bytes[12]=1; bytes[16]=3; bytes[20]=4;
        for (unsigned i : {44u,60u,68u,72u}) { bytes[i+2]=128; bytes[i+3]=63; }
        uint32_t id[3]={};
        if (mode==1) bytes[20]=0;
        if (mode==2) bytes[20]=5;
        if (mode==3) bytes[20]=3;
        if (mode==4) pending=true;
        if (mode==5) deferred=true;
        if (mode==6) p.hi=1047;
        if (mode==7) g_bc.ib=7;
        if (mode==8) bytes[71]=127;
        if (mode==9) fault=4;
        if (mode==10) fault=7;
        if (mode==11) d.count=5;
        if (mode==12) ticket=0;
        if (mode==13) number=25;
        if (mode==14) ticket=2100;
        if (mode==15) vs.key=0;
        if (mode==16) return !__builtin_strcmp(boot101_vindices(&d,id,0,4),"index_range") && !reads;
        if (mode==17) g_bc.it=VK_INDEX_TYPE_UINT16;
        if (mode==18) S.prim_restart=1;
        if (mode==18) for (unsigned i=20;i<24;++i) bytes[i]=255;
        if (mode==19) g_bc.vb[0]=boot101_zero=2;
        if (mode==20) S.vstream[0].stride=8;
        boot101_vemit(nullptr,&d,d.count,1,0);
        if (mode==11) return tails==0 && reads==10;
        if (mode==12 || mode==13 || mode==15) return !tails && !reads;
        if (tails!=1) return false;
        if (error) return issue && !__builtin_strcmp(issue,error);
        return !issue && area==(mode==3 ? 0 : -1) && reads==14;
    }
"""

ERRORS = {
    1:"base_vertex", 2:"vertex_range", 4:"gpu_pending", 5:"deferred_update", 6:"chunk_range",
    7:"replacement", 8:"nonfinite", 9:"replay_mismatch", 10:"pool_changed",
    17:"index_binding", 18:"restart", 19:"zero", 20:"stride",
}


def verify(d):
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root))
    locked(root/"test_vertex_values.py", "d0713cef131e05296691c2f0f7d58ce2f0218ddcf7ae721b92fc4a22af7877d8")
    import test_vertex_values as v
    import facing_trial as f

    draws, xfb, rule = delta(f, d)
    pipes = locked(d/"gfx_vk_exec_pipelines.inc", "0e432c8bdc75d5229d34e0bead8a29b0edecf4c291d85ad5d26332a7f05221a8")
    passes = locked(d/"gfx_vk_exec_passes.inc", "d3a1307da43f43754d2f87dd01fa25497acb546e0f680599796f2c6025e50609")
    locked(d/"gfx_vk_exec_state.inc", "43cb21482d0edf742247c0a7a0111ecc7162cd04f19ff200e4aed45ff98772c3")
    for token in (".klen = sizeof(pkey)", "memcmp(k, &g_last_k, sizeof *k)", "memcmp(k, &fc[fi].k, sizeof *k)",
                  "g_apq[g_apq_h % APQ] = *k", "pkey k = g_apq[g_apq_t % APQ]", "build_pipeline(&k,",
                  "k->cull, k->front ? VK_FRONT_FACE_COUNTER_CLOCKWISE : VK_FRONT_FACE_CLOCKWISE"):
        assert token in pipes
    assert "VK_DYNAMIC_STATE_FRONT_FACE" not in pipes and "VK_DYNAMIC_STATE_CULL_MODE" not in pipes
    pkey = "\n".join(pipes.splitlines()[101:112])
    pair = passes[passes.index("static int boot101_target_pair"):passes.index("static int boot101_skip_window")]
    scissor = passes[passes.index("static VkRect2D scissor_rect"):passes.index("// A clear of some channels only")]
    header = v.declarations(d)
    obj = (d/"../gfx/nvn/nvn_obj.h").read_text().splitlines()
    nvn = (d/"../gfx/nvn/include/nvn.h").read_text().splitlines()
    header += "\n".join([pkey, obj[109].split("FITS")[0], obj[134], "enum {",
                         *(nvn[i-1] for i in (726,744,947,950,951,970,1037,1063)), "};", ""])
    state = v.STATE.replace("int prim_restart", """
        float vp[16][4], dnear, dfar;
        uint8_t vp_sw[16][4];
        uint32_t pass_w, pass_h;
        p_scissor sc;
        poly_st poly;
        int sc_set, prim_restart""") + "int g_no_cull,g_front_ovr,g_lower_left,g_flipy;\n"
    sizes = xfb[xfb.index("static uint32_t vfmt_bytes("):xfb.index("static uint64_t g_vbound_n;")]
    reads = xfb[xfb.index("// CPU view at command recording."):xfb.index("static void draw(const p_draw *d) {")]
    selected = """
void prepared(pkey k, const p_draw_idx *facing_idx, int indexed, VkBuffer *xvb, unsigned number, VkViewport value_view) {
""" + rule + "\n" + f.SELECT + f.REPORT + "}\n"
    v.clang(header + state + v.C_API + pair + scissor + f.GATE + selected + sizes + reads)
    # Use the locked R2 pool and mapping model. Substitute only constexpr-incompatible plumbing.
    body = (pair + scissor + f.GATE + sizes + reads[reads.index("static const char *boot101_vmap"):])
    body = body.replace("static ", "constexpr ")
    for key in ("has_inner", "lazy"):
        body = body.replace(f"__atomic_load_n(&p->{key}, __ATOMIC_ACQUIRE)", f"p->{key}")
    body = body.replace("(const void *)(uintptr_t)base", "base")
    body = body.replace("void *chunk = NULL", "const uint8_t *chunk = NULL").replace("(uintptr_t)chunk", "p.lo")
    changes = HITS + MISSES
    cases = "\n".join(f"case {i}: {s}; break;" for i, s in enumerate(changes))
    trial = SETUP.replace("CASES", cases).replace("RULE", rule).replace("SELECT", f.SELECT)
    setup = v.CASES.split("\n};")[0]
    checks = "".join(f"static_assert(Replay{{}}.trial({i},{int(i < len(HITS))}));\n" for i in range(len(changes)))
    for i in range(21):
        error = f'"{ERRORS[i]}"' if i in ERRORS else "nullptr"
        checks += f"static_assert(Replay{{}}.tail({i},{error}));\n"
    fmt = locked(d/"gfx_vk_exec_formats.inc", "c3b2a54e263a97f0837af66bc1d65c3c18434ba7eb1df9f382888b5c367249c1")
    tex = locked(d/"gfx_vk_tex.c", "09bd598418fc9089a5f5e63546609a1236acb22c6cc90db7b64338a590e2f486")
    rgb = re.search(r"uint16_t rgb\[\] = \{([^}]+)\}", fmt)[1]
    assert re.findall(r"VK_FORMAT_\w+", rgb)[0x22-0x19] == "VK_FORMAT_R32G32B32_SFLOAT"
    assert "[0x25] = F(VK_FORMAT_R8G8B8A8_UNORM)" in tex
    formats = """constexpr VkFormat vertex_format(int f, int, int) {
        return f==0x22 ? VK_FORMAT_R32G32B32_SFLOAT : f==0x25 ? VK_FORMAT_R8G8B8A8_UNORM : VK_FORMAT_UNDEFINED;
    }
    """
    v.clang("#include <initializer_list>\n" + header + v.MODEL + state.replace("uint32_t vattr", "va_st vattr")
            + formats + body + setup + AREA + trial + "\n};\n" + checks, cpp=True)
    print("Locked delta, original rule, pipeline key, C format/syntax passed")
    print("constexpr hit", len(HITS), "miss", len(MISSES), "triangle2", 21)
    for name, digest in POST.items():
        print(name, digest)


if __name__ == "__main__":
    if len(sys.argv) != 2 or not __debug__:
        raise SystemExit("test_facing_trial.py <run-values02/source/nxnative/dm/android> without -O")
    verify(Path(sys.argv[1]))
