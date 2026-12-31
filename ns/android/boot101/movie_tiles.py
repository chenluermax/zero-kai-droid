"""Strict run-thumb01 overlay for native Android movie textures."""

from hashlib import sha256


HOST = "hle_nvn.c"
UPLOAD = "gfx_vk_tex.c"
BEFORE = {
    HOST: "6827514aa5572938f66325d03c4e1287d2dfb5328b78224fb2f7d0478a4e456a",
    UPLOAD: "4d496c31711d9cf941b2e123f74c8827efa29a38bba9e7ab63e3e00a07eda849",
}
AFTER = {
    HOST: "2f6ad6337ac79a29d54a7746c7c04c7263eecd79f54792d0518c97fabb8db7aa",
    UPLOAD: "62e287031bd683b8f0b99a78dbf6fa3344b690d088528c113edbab9d6f0d081d",
}

COMMON = """
#ifdef __ANDROID__
enum {
    MOVIE_PITCH = 7680, MOVIE_ROWS = 1080, MOVIE_COLUMNS = 120,
    MOVIE_BYTES = MOVIE_PITCH * MOVIE_ROWS, MOVIE_STORAGE = 9 * MOVIE_COLUMNS * 8192
};
static uint64_t boot101_movie_serial;
static unsigned boot101_movie_hits[2];

static int boot101_movie_ranges(uintptr_t tiled, uintptr_t linear, uintptr_t base,
                                uint64_t length, int64_t offset) {
    const uintptr_t limit = UINT64_C(0x00ffffffffffffff);
    tiled &= limit;
    linear &= limit;
    base &= limit;
    if (!tiled || !linear || !base || (tiled & 511) || offset < 0 || (offset & 511) ||
        length > limit - base || length < MOVIE_STORAGE || (uint64_t)offset > length - MOVIE_STORAGE ||
        tiled != base + (uint64_t)offset || MOVIE_BYTES > limit - linear) return 0;
    return linear + MOVIE_BYTES <= tiled || tiled + MOVIE_STORAGE <= linear;
}

static int boot101_movie_shape(const tex_t *texture, int width, int height, size_t pitch) {
    const nvn_texdesc *desc = &texture->d;
    const nvn_texlayout *layout = &texture->L;
    return width == 1920 && height == MOVIE_ROWS && pitch == MOVIE_PITCH &&
        texture->magic == MAGIC('T', 'E', 'X', 0) && texture->serial && texture->mem && texture->pool &&
        !texture->has_layout && !texture->has_pkg_data && !texture->stencil &&
        desc->target == NVN_TEXTURE_TARGET_2D && desc->format == NVN_FORMAT_RGBA8 &&
        desc->width == 1920 && desc->height == MOVIE_ROWS && desc->depth == 1 &&
        desc->levels == 1 && (unsigned)desc->samples <= 1 && !desc->stride && !desc->pkg_block_h &&
        !(desc->flags & ~(NVN_TEXTURE_FLAGS_VIDEO_DECODE | NVN_TEXTURE_FLAGS_IMAGE)) &&
        layout->size == MOVIE_STORAGE && layout->layer_size == MOVIE_STORAGE &&
        layout->align == 512 && layout->layers == 1 && layout->bpb == 4 &&
        layout->tileH == 4 && !layout->tileD;
}

static int boot101_movie_pool(const pool_t *pool) {
    return pool->magic == MAGIC('P', 'O', 'O', 'L') && !pool->vp && !pool->vmode &&
        !(pool->flags & (NVN_MEMORY_POOL_FLAGS_PHYSICAL | NVN_MEMORY_POOL_FLAGS_VIRTUAL));
}

static int boot101_movie_valid(const tex_t *texture, const void *linear) {
    pool_t pool;
    vm_size_t got = 0;
    if (getenv("DM_MOVIE_FAST") || !linear ||
        vm_read_overwrite(mach_task_self(), (vm_address_t)texture->pool, sizeof pool,
                          (vm_address_t)&pool, &got) != KERN_SUCCESS || got != sizeof pool ||
        !boot101_movie_pool(&pool) ||
        !boot101_movie_ranges((uintptr_t)texture->mem, (uintptr_t)linear, (uintptr_t)pool.mem,
                              pool.size, texture->off)) return 0;
    uint32_t pitch, rows, slices, bytes;
    uint64_t base, offset, length;
    unsigned tile, depth;
    return !nvn_deswizzle_geom(&texture->d, 0, 0, &pitch, &rows, &slices, &base, &tile, &depth, &bytes) &&
        pitch == MOVIE_PITCH && rows == MOVIE_ROWS && slices == 1 && !base && tile == 4 && !depth &&
        bytes == 4 && nvn_tex_level_gobs(&texture->d, 0) == MOVIE_COLUMNS &&
        nvn_tex_level_slice(&texture->d, &texture->L, 0, 0, &offset, &length) && !offset && length == MOVIE_STORAGE;
}

static unsigned boot101_movie_hit(unsigned reading) {
    unsigned *counter = &boot101_movie_hits[reading];
    unsigned count = __atomic_load_n(counter, __ATOMIC_RELAXED);
    while (count < 4096) {
        if (__atomic_compare_exchange_n(counter, &count, count + 1, 0, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
            ++count;
            return count == 1 || count == 2 || count == 256 || count == 1024 || count == 4096 ? count : 0;
        }
    }
    return 0;
}

static void boot101_movie_time(unsigned hit, const char *direction, uint64_t start, uint64_t finish) {
    if (hit && finish >= start)
        LOG("boot101 movie-tiles direction=%s hit=%u copy_us=%llu", direction, hit,
            (unsigned long long)((finish - start) / 1000));
}

static unsigned boot101_movie_count(unsigned block_row) {
    return block_row == 8 ? 7 : 16;
}

static size_t boot101_movie_physical(unsigned block_row, unsigned column, unsigned gob) {
    return ((block_row * MOVIE_COLUMNS + column) * 16 + gob) * 512;
}

static size_t boot101_movie_linear(unsigned block_row, unsigned column, unsigned gob) {
    return (block_row * 128 + gob * 8) * MOVIE_PITCH + column * 64;
}

"""


def _move(reading: bool) -> str:
    name = "unpack" if reading else "pack"
    lines = []
    if reading:
        lines.append("memcpy(tile, source + physical, sizeof tile);")
    for segment in range(32):
        row = (segment & 1) + ((segment >> 2) & 3) * 2
        column = ((segment >> 1) & 1) * 16 + (segment >> 4) * 32
        tiled = f"tile + {16 * segment}"
        linear = f"linear + {row * 7680 + column}"
        target, origin = ("dest + " + linear, tiled) if reading else (tiled, "source + " + linear)
        lines.append(f"memcpy({target}, {origin}, 16);")
    if not reading:
        lines.append("memcpy(dest + physical, tile, sizeof tile);")
    body = "\n                ".join(lines)
    return f"""static void boot101_movie_{name}(uint8_t *dest, const uint8_t *source) {{
    uint8_t tile[512];
    for (unsigned block_row = 0; block_row < 9; ++block_row)
        for (unsigned column = 0; column < MOVIE_COLUMNS; ++column)
            for (unsigned gob = 0; gob < boot101_movie_count(block_row); ++gob) {{
                size_t physical = boot101_movie_physical(block_row, column, gob);
                size_t linear = boot101_movie_linear(block_row, column, gob);
                {body}
            }}
}}

"""


ENTRY = """static int boot101_movie_write(const tex_t *texture, const void *source, int width, int height, size_t pitch) {
    if (!boot101_movie_shape(texture, width, height, pitch) || !boot101_movie_valid(texture, source)) {
        uint64_t serial = texture->serial;
        if (serial) __atomic_compare_exchange_n(&boot101_movie_serial, &serial, 0, 0, __ATOMIC_RELEASE, __ATOMIC_RELAXED);
        return 0;
    }
    prepare_region(texture, 0, 0, 1);
    unsigned hit = boot101_movie_hit(0);
    uint64_t start = hit ? now_ns() : 0;
    boot101_movie_pack(texture->mem, source);
    uint64_t finish = hit ? now_ns() : 0;
    __atomic_store_n(&boot101_movie_serial, texture->serial, __ATOMIC_RELEASE);
    mtl_tex_cpu_written(texture);
    boot101_movie_time(hit, "write", start, finish);
    return 1;
}

int boot101_movie_read(const tex_t *texture, uint8_t *dest, size_t pitch) {
    if (!texture->serial || __atomic_load_n(&boot101_movie_serial, __ATOMIC_ACQUIRE) != texture->serial ||
        !boot101_movie_shape(texture, 1920, MOVIE_ROWS, pitch) || !boot101_movie_valid(texture, dest)) return 0;
    unsigned hit = boot101_movie_hit(1);
    uint64_t start = hit ? now_ns() : 0;
    boot101_movie_unpack(dest, texture->mem);
    boot101_movie_time(hit, "read", start, hit ? now_ns() : 0);
    return 1;
}
#endif

"""
WRITE = b"    if (src) { NVNcopyRegion r = {0, 0, 0, w, h, 1}; write_texels(t, NULL, &r, src, row, 0); }"
WRITE_HOOK = b"""#ifdef __ANDROID__
    if (src && boot101_movie_write(t, src, w, h, row)) return (int)t->d.format;
#endif
"""
READ = b"} else if (nvn_deswizzle(&t->d, lv, ly, mem, dst, pitch))"
READ_HOOK = b"""} else if (!(track_writes && !lv && !ly && !copy && !blocks && !im->pkg_sparse &&
                         pitch == 7680 && slab == 8294400 && mem == t->mem && dst &&
                         im->w == 1920 && im->h == 1080 && im->d == 1 && im->levels == 1 &&
                         im->layers == 1 && im->samples == 1 && im->target == NVN_TEXTURE_TARGET_2D &&
                         im->nvn_format == NVN_FORMAT_RGBA8 && im->fmt == VK_FORMAT_R8G8B8A8_UNORM &&
                         f->vk == im->fmt && !f->dec && !f->compressed && bw == 1 && bh == 1 && bpb == 4 &&
                         im->pool == (uint64_t)(uintptr_t)t->pool && im->off == t->off &&
                         im->size == 8847360 && !im->novl && !im->fb_on && !im->bc_of && !im->lin_mem &&
                         boot101_movie_read(t, dst, pitch)) &&
                       nvn_deswizzle(&t->d, lv, ly, mem, dst, pitch))"""
WRITE_FUNC = b"int nvn_host_write_texture(const void *nvntex,"
READ_FUNC = b"static size_t pkg_upload_(vkimg_t *im, const tex_t *t, const vkfmt_t *f, int track_writes, const uint64_t *since) {"
DECL = b"extern int boot101_movie_read(const tex_t *, uint8_t *, size_t);\n\n"


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    changes = {
        HOST: ((WRITE_FUNC, (COMMON + _move(False) + _move(True) + ENTRY).encode() + WRITE_FUNC),
               (WRITE, WRITE_HOOK + WRITE)),
        UPLOAD: ((READ_FUNC, DECL + READ_FUNC), (READ, READ_HOOK)),
    }
    result = {}
    for name, edits in changes.items():
        source = tree.get(name) if isinstance(tree, dict) else None
        if type(source) is not bytes or sha256(source).hexdigest() != BEFORE[name]:
            raise ValueError(f"movie tiles preimage mismatch: {name}")
        for anchor, replacement in edits:
            if source.count(anchor) != 1:
                raise ValueError(f"movie tiles anchor mismatch: {name}")
            source = source.replace(anchor, replacement, 1)
        if sha256(source).hexdigest() != AFTER[name]:
            raise ValueError(f"movie tiles postimage mismatch: {name}")
        result[name] = source
    return result
