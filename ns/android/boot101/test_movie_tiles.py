"""Offline byte-mapping and Clang syntax/constant checks for run-thumb01."""

from hashlib import sha256
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import movie_tiles as tiles
from test_load_texture import PINS, check, declarations, locked, span


def constexpr(source):
    return re.sub(r"^(?:static )?(fmt_t|void|int|uint32_t|uint64_t|unsigned|size_t) (\w+\()",
                  r"constexpr \1 \2", source, flags=re.MULTILINE)


class MovieTiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = cls.directory
        cls.original = {tiles.HOST: (root / "../gfx/nvn/hle_nvn.c").read_bytes(),
                        tiles.UPLOAD: (root / tiles.UPLOAD).read_bytes()}
        cls.result = tiles.apply(dict(cls.original, extra=b"untouched"))
        cls.host = cls.result[tiles.HOST].decode()
        cls.upload = cls.result[tiles.UPLOAD].decode()
        data = {Path(path).name: locked(root / path, digest) for path, digest in PINS.items()
                if Path(path).name in ("nvn.h", "nvn_obj.h", "nvn_tex.h", "gfx_vk.h", "nvn_tex.c")}
        api = data["nvn.h"].splitlines()
        cls.types = declarations(data) + "\nenum {\n" + api[434] + """
    VK_FORMAT_R8G8B8A8_UNORM=37
};
""" + "\n".join(api[210:218]) + "\n"
        cls.layout = data["nvn_tex.c"]
        cls.deswizzle = locked(root / "../gfx/tex/nvn_deswizzle.c",
                              "88389bdf8f7b93db6f21fc4d092e6a7df1331b830246293459abff04b8e7c2f1")
        cls.movie = locked(root / "../host/hle_movie.c",
                          "d0a9b5b5e13737ff983e22bb0219dc64da693d026dfba2f2137db1e3755fc0d1")
        cls.constants = span(cls.host, "enum {\n    MOVIE_PITCH", "static uint64_t boot101_movie_serial;")
        cls.guards = span(cls.host, "static int boot101_movie_ranges", "static int boot101_movie_valid")
        cls.offsets = span(cls.host, "static unsigned boot101_movie_count", "static void boot101_movie_pack")

    def test_locked_delta(self):
        self.assertEqual(set(self.result), {tiles.HOST, tiles.UPLOAD})
        for name in self.original:
            self.assertEqual(sha256(self.original[name]).hexdigest(), tiles.BEFORE[name])
            self.assertEqual(sha256(self.result[name]).hexdigest(), tiles.AFTER[name])
            for invalid in (b"", self.original[name] + b" ", self.result[name], bytearray(self.original[name])):
                with self.assertRaises(ValueError):
                    tiles.apply({**self.original, name: invalid})
            with self.assertRaises(ValueError):
                tiles.apply({name: self.original[name]})
        helper = span(self.host, "\n#ifdef __ANDROID__\nenum {\n    MOVIE_PITCH", "int nvn_host_write_texture(")
        self.assertEqual(self.result[tiles.HOST].replace(helper.encode(), b"").replace(tiles.WRITE_HOOK, b""),
                         self.original[tiles.HOST])
        self.assertEqual(self.result[tiles.UPLOAD].replace(tiles.DECL, b"").replace(tiles.READ_HOOK, tiles.READ),
                         self.original[tiles.UPLOAD])
        self.assertIn("if (d->out[i].pic && d->out[i].frm) nvn_host_write_texture(", self.movie)
        self.assertLess(self.movie.index("if (d->out[i].pic && d->out[i].frm) nvn_host_write_texture("),
                        self.movie.index("if (sy && nvn_host_signal_sync"))
        write = span(self.host, "static int boot101_movie_write(", "int boot101_movie_read(")
        order = [write.index(item) for item in ("boot101_movie_valid(", "prepare_region(", "boot101_movie_pack(",
                                                "__atomic_store_n(", "mtl_tex_cpu_written(")]
        self.assertEqual(order, sorted(order))
        self.assertIn('if (getenv("DM_MOVIE_FAST") || !linear ||', self.host)
        self.assertEqual(self.host.count("boot101 movie-tiles"), 1)
        self.assertIn("count < 4096", self.host)
        self.assertIn("if (src && boot101_movie_write(", self.host)
        self.assertIn("__atomic_load_n(&boot101_movie_serial, __ATOMIC_ACQUIRE) != texture->serial", self.host)
        self.assertIn("track_writes && !lv && !ly && !copy && !blocks && !im->pkg_sparse", self.upload)
        self.assertIn("!im->novl && !im->fb_on && !im->bc_of && !im->lin_mem", self.upload)

    def test_clang_hooks(self):
        base = self.types + """
#define __ANDROID__ 1
#define LOG(...) fprintf(stderr, __VA_ARGS__)
#define KERN_SUCCESS 0
typedef uintptr_t vm_address_t;
typedef size_t vm_size_t;
int mach_task_self(void);
int vm_read_overwrite(int, vm_address_t, vm_size_t, vm_address_t, vm_size_t *);
uint64_t now_ns(void);
void mtl_tex_cpu_written(const tex_t *);
void dm_guest_write_prepare(void *, uint64_t);
void write_texels(const tex_t *, const void *, const NVNcopyRegion *, const uint8_t *, size_t, size_t);
int nvn_deswizzle(const nvn_texdesc *, unsigned, unsigned, const void *, void *, size_t);
"""
        functions = self.layout_functions() + span(self.host, "static void prepare_region(", "static void write_texels(")
        reader = tiles.DECL.decode() + """
int upload_gate(const tex_t *t, vkimg_t *im, const vkfmt_t *f, const uint8_t *mem,
                uint8_t *dst, int track_writes, unsigned lv, unsigned ly, void *copy, void *blocks,
                unsigned bw, unsigned bh, unsigned bpb, size_t pitch, size_t slab, int linear) {
    if (linear) { return 0;
""" + tiles.READ_HOOK.decode() + " return -1;\n    return 0;\n}\n"
        check(base + functions + span(self.host, "#ifdef __ANDROID__\nenum {\n    MOVIE_PITCH",
                                     "// work the host finished on the CPU") + reader)

    def layout_functions(self):
        return (span(self.layout, "typedef struct { uint8_t bpb", "int nvn_tex_sparse_tiles(")
                + span(self.layout, "void nvn_tex_level_tiles(", "int nvn_tbuf_rows(")
                + span(self.deswizzle, "int nvn_deswizzle_geom(", "static int move("))

    def test_reference_offsets(self):
        reference = span(self.deswizzle, "static uint32_t gob_off(", "static uint32_t mip(")
        functions = self.layout_functions().replace("static const ", "const ").replace(
            "b8 ? 8 : 16", "uint8_t(b8 ? 8 : 16)")
        assertions = "\n".join(f"static_assert(verify_row({row}));" for row in range(9))
        check(self.types + self.constants + constexpr(functions + reference + self.offsets + self.guards) + """
constexpr bool layout_valid(int samples, int flags) {
    tex_t texture{};
    pool_t pool{};
    uint8_t memory{};
    texture.magic=MAGIC('T','E','X',0);
    texture.serial=1;
    texture.pool=&pool;
    texture.mem=&memory;
    texture.d={1,0x25,flags,samples,1920,1080,1,1,0,0};
    nvn_tex_layout(&texture.d,&texture.L);
    unsigned tile,depth;
    uint32_t pitch,rows,slices,bytes;
    uint64_t base,offset,length;
    if (!boot101_movie_shape(&texture,1920,1080,7680) ||
        nvn_deswizzle_geom(&texture.d,0,0,&pitch,&rows,&slices,&base,&tile,&depth,&bytes) ||
        pitch!=7680 || rows!=1080 || slices!=1 || base || tile!=4 || depth || bytes!=4 ||
        nvn_tex_level_gobs(&texture.d,0)!=120 ||
        !nvn_tex_level_slice(&texture.d,&texture.L,0,0,&offset,&length) || offset || length!=8847360) return false;
    if (boot101_movie_shape(&texture,1919,1080,7680)) return false;
    if (boot101_movie_shape(&texture,1920,1079,7680)) return false;
    if (boot101_movie_shape(&texture,1920,1080,7681)) return false;
    for (int variant=0; variant<19; ++variant) {
        tex_t other=texture;
        switch (variant) {
        case 0: other.serial=0; break;
        case 1: other.d.format=41; other.d.width=228; other.d.height=128; break;
        case 2: other.d.flags=0x10; break;
        case 3: other.d.flags=0x20; break;
        case 4: other.d.flags=0x40; break;
        case 5: other.d.samples=2; break;
        case 6: other.d.target=2; break;
        case 7: other.d.depth=2; break;
        case 8: other.d.levels=2; break;
        case 9: other.d.stride=7680; break;
        case 10: other.d.pkg_block_h=5; break;
        case 11: other.has_layout=1; break;
        case 12: other.has_pkg_data=1; break;
        case 13: other.L.size--; break;
        case 14: other.L.tileH--; break;
        case 15: other.L.layers=2; break;
        case 16: other.d.format=0x38; break;
        case 17: other.d.flags=8; break;
        case 18: other.L.layer_size--; break;
        }
        if (boot101_movie_shape(&other,1920,1080,7680)) return false;
    }
    return true;
}
static_assert(layout_valid(0,0) && layout_valid(1,2) && layout_valid(1,4) && layout_valid(0,6));
constexpr bool verify_row(unsigned row) {
    if (boot101_movie_count(row)!=(row<8 ? 16 : 7)) return false;
    for (unsigned column=0; column<120; ++column)
        for (unsigned gob=0; gob<boot101_movie_count(row); ++gob) {
            unsigned left=column*64, top=row*128+gob*8;
            if (boot101_movie_physical(row,column,gob)!=nvn_bl_offset(left,top,0,7680,1080,4,0) ||
                boot101_movie_linear(row,column,gob)!=top*7680+left) return false;
        }
    return true;
}
static_assert(MOVIE_BYTES==8294400 && MOVIE_STORAGE==8847360 && MOVIE_COLUMNS==120);
""" + assertions + """
constexpr bool verify_tile() {
    for (unsigned row=0; row<8; ++row)
        for (unsigned byte=0; byte<64; ++byte)
            if (gob_off(byte,row)!=(byte/32)*256+(row/2)*64+((byte/16)%2)*32+(row%2)*16+byte%16)
                return false;
    return true;
}
static_assert(verify_tile());
""", True)

    def test_alias_and_wrap(self):
        check(self.types + self.constants + constexpr(self.guards) + """
constexpr uintptr_t base=0x10000000, after=base+MOVIE_STORAGE, before=base-MOVIE_BYTES;
constexpr bool valid(uintptr_t linear) {
    return boot101_movie_ranges(base,linear,base,MOVIE_STORAGE,0);
}
static_assert(valid(before) && valid(after) && !valid(before+1) && !valid(after-1));
static_assert(!valid(0) && !valid(base) && !valid(UINTPTR_MAX-1024));
static_assert(!valid(base | UINT64_C(0xab00000000000000)) && valid(after | UINT64_C(0xaa00000000000000)));
static_assert(!boot101_movie_ranges(base,after,base,MOVIE_STORAGE-1,0));
static_assert(!boot101_movie_ranges(base,after,base,UINT64_MAX,0));
static_assert(!boot101_movie_ranges(base,after,base,MOVIE_STORAGE,-1));
static_assert(!boot101_movie_ranges(base,after,base,MOVIE_STORAGE,512));
static_assert(!boot101_movie_ranges(base,after,base,MOVIE_STORAGE+512,512));
static_assert(boot101_movie_ranges(base,after,base-512,MOVIE_STORAGE+512,512));
static_assert(!boot101_movie_ranges(base+1,after,base+1,MOVIE_STORAGE,0));
static_assert(!boot101_movie_ranges(UINTPTR_MAX-511,after,UINTPTR_MAX-511,MOVIE_STORAGE,0));
static_assert([]{
    pool_t pool{};
    pool.magic=MAGIC('P','O','O','L');
    if (!boot101_movie_pool(&pool)) return false;
    pool.vmode=1;
    if (boot101_movie_pool(&pool)) return false;
    pool.vmode=0;
    pool.flags=0x200;
    if (boot101_movie_pool(&pool)) return false;
    pool.flags=0x100;
    return !boot101_movie_pool(&pool);
}());
""", True)

    def test_dispatch(self):
        expression = tiles.READ_HOOK.decode().removeprefix("} else if (").removesuffix(")")
        expression = expression.replace("(uint64_t)(uintptr_t)t->pool", "pool_id")
        eligible = span(self.host, "    if (!texture->serial || __atomic_load_n(&boot101_movie_serial,",
                        "    unsigned hit = boot101_movie_hit(1);")
        eligible = eligible.replace("__atomic_load_n(&boot101_movie_serial, __ATOMIC_ACQUIRE)", "published")
        eligible = eligible.replace("boot101_movie_shape(texture, 1920, MOVIE_ROWS, pitch)", "shape")
        eligible = eligible.replace("boot101_movie_valid(texture, dest)", "valid")
        env = span(self.host, 'getenv("DM_MOVIE_FAST") || !linear', ' ||\n        vm_read_overwrite')
        check(self.types + """
constexpr bool reject(const char *setting, bool linear) {
    return """ + env.replace('getenv("DM_MOVIE_FAST")', "setting") + """;
}
static_assert(!reject(nullptr,true) && reject(nullptr,false));
static_assert(reject("1",true) && reject("0",true) && reject("",true));
constexpr bool reader(const tex_t *texture, uint64_t published, bool shape, bool valid) {
""" + eligible + """
    return true;
}
constexpr bool dispatch(int variant) {
    tex_t texture{};
    vkimg_t image{};
    vkfmt_t format{};
    uint8_t storage{}, scratch{};
    tex_t *t=&texture;
    vkimg_t *im=&image;
    vkfmt_t *f=&format;
    t->serial=71;
    t->mem=&storage;
    uint8_t *mem=t->mem, *dst=&scratch;
    uint64_t pool_id=33, published=71;
    im->w=1920; im->h=1080; im->d=im->levels=im->layers=im->samples=1;
    im->target=NVN_TEXTURE_TARGET_2D; im->nvn_format=NVN_FORMAT_RGBA8;
    im->fmt=f->vk=VK_FORMAT_R8G8B8A8_UNORM; im->pool=pool_id; im->size=8847360;
    unsigned pitch=7680, slab=8294400, lv=0, ly=0, bw=1, bh=1, bpb=4;
    bool track_writes=true, copy=false, blocks=false, shape=true, valid=true;
    switch (variant) {
    case 1: published++; break;
    case 2: published=t->serial=0; break;
    case 3: track_writes=false; break;
    case 4: copy=true; break;
    case 5: blocks=true; break;
    case 6: im->novl=1; break;
    case 7: im->fb_on=1; break;
    case 8: im->pkg_sparse=1; break;
    case 9: im->pool++; break;
    case 10: im->off++; break;
    case 11: f->dec=1; break;
    case 12: im->fmt++; break;
    case 13: slab--; break;
    case 14: mem=nullptr; break;
    case 15: dst=nullptr; break;
    case 16: shape=false; break;
    case 17: valid=false; break;
    case 18: lv++; break;
    case 19: ly++; break;
    }
    int hits=0, fallbacks=0;
    auto boot101_movie_read=[&](const tex_t *item, uint8_t *, size_t) {
        if (!reader(item,published,shape,valid)) return false;
        ++hits;
        return true;
    };
    auto nvn_deswizzle=[&](auto...) { ++fallbacks; return 0; };
    if (""" + expression + """) return false;
    return variant ? fallbacks==1 && !hits : !fallbacks && hits==1;
}
static_assert([]{ for (int variant=0; variant<=19; ++variant) if (!dispatch(variant)) return false; return true; }());
""", True)

    def test_every_byte(self):
        pack = span(self.host, "static void boot101_movie_pack(", "static void boot101_movie_unpack(")
        unpack = span(self.host, "static void boot101_movie_unpack(", "static int boot101_movie_write(")
        for body in (pack, unpack):
            self.assertIn("block_row < 9", body)
            self.assertIn("column < MOVIE_COLUMNS", body)
            self.assertIn("gob < boot101_movie_count(block_row)", body)
            self.assertEqual(body.count("memcpy("), 33)
        self.assertIn("memcpy(dest + physical, tile, sizeof tile);", pack)
        self.assertIn("memcpy(tile, source + physical, sizeof tile);", unpack)
        writes = re.findall(r"memcpy\(tile \+ (\d+), source \+ linear \+ (\d+), 16\);", pack)
        reads = re.findall(r"memcpy\(dest \+ linear \+ (\d+), tile \+ (\d+), 16\);", unpack)
        self.assertEqual(len(writes), 32)
        self.assertEqual([(linear, tiled) for tiled, linear in writes], reads)
        inverse = {}
        for tiled, linear in writes:
            for byte in range(16):
                inverse[int(tiled)+byte] = int(linear)+byte
        self.assertEqual(len(inverse), 512)
        visited = bytearray(8847360)
        count = 0
        for row in range(1080):
            for column in range(120):
                physical = (row // 128 * 120 + column) * 8192 + row % 128 // 8 * 512
                for byte in range(64):
                    offset = byte // 32 * 256 + row % 8 // 2 * 64 + byte % 32 // 16 * 32 + row % 2 * 16 + byte % 16
                    if inverse[offset] != row % 8 * 7680 + byte or visited[physical+offset]:
                        self.fail((row, column, byte))
                    visited[physical+offset] = 1
                    count += 1
        self.assertEqual(count, 8294400)
        self.assertEqual(visited.count(1), count)
        self.assertEqual(visited.count(0), 552960)
        for column in range(120):
            end = (8 * 120 + column) * 8192 + 7 * 512
            self.assertFalse(any(visited[end:end+4608]))


if __name__ == "__main__":
    MovieTiles.directory = Path(sys.argv.pop(1))
    unittest.main(verbosity=2)
