"""Static Clang checks for the locked recorder. No generated code is run."""

import hashlib
from pathlib import Path
import subprocess
import sys

PINS = {
    "hle_nvn.c": "1d70fb307a51b7cf1458c5af05633e4db1b39c84fa9d8a2e87cea59d6e95436a",
    "nvn_obj.h": "d4df3f175954265b95b5583abd2bfde86ca3dca200b16bf658d625501155e639",
    "include/nvn.h": "b01289f873f0885a0f644d199266d4071ae38dac752a42ae0b07585d42231735",
    "nvn_protos.h": "5d6fe2990dce08d24fe0043ecf509be93ec8db9475bd87b58c55dff5c1763a90",
}


def read_locked(directory):
    inputs = {}
    for name, digest in PINS.items():
        payload = (directory / name).read_bytes()
        if hashlib.sha256(payload).hexdigest() != digest:
            raise ValueError(name)
        inputs[name] = payload.decode()
    return inputs


def span(source, first, last):
    start = source.index(first)
    return source[start:source.index(last, start)]


def clang(text, language="c++", standard="c++20", *flags):
    result = subprocess.run(["/usr/bin/clang", "-x", language, "-std=" + standard, "-fsyntax-only",
                             "-Werror", *flags, "-"], input=text, text=True, capture_output=True, timeout=10)
    if result.returncode:
        raise AssertionError(result.stderr[:1800])


def declarations(inputs):
    header = inputs["nvn_obj.h"].splitlines()
    public = inputs["include/nvn.h"].splitlines()
    return "\n".join(["#include <stdint.h>", "#include <stddef.h>", "#include <stdlib.h>",
                      "#include <string.h>", public[40], *public[148:152],
                      header[9], header[62].split("FITS")[0], header[139], ""])


MODEL = """
typedef prog_t NVNprogram;
typedef p_bind_program NVNcommandBuffer;
#define NVN(name, result, ...) constexpr result name(__VA_ARGS__)
#define REC(command, operation, record) (command)
#define LOG(...) ((void)0)
#define memcpy __builtin_memcpy
struct Model {
    unsigned g_pk_mu, g_pk_again, g_pk_dropped, g_pk_nctl;
    pk_rec g_pk[2];
    unsigned g_pk_bucket[PK_NB];
    constexpr void pthread_mutex_lock(unsigned *lock) { if ((*lock)++) throw 1; }
    constexpr void pthread_mutex_unlock(unsigned *lock) { if (--(*lock)) throw 2; }
    constexpr void pk_front(pk_rec *) {}
    constexpr void pk_log_gone(uint64_t, unsigned) {}
    pk_rec *pk_new(uint64_t, uint64_t *);
    int keys_hash(const NVNshaderData *,int,uint8_t *);
    void (*g_nvn_on_shader)(uint8_t *,const void *,uint64_t,uint32_t);
"""


def fixture(inputs):
    source = inputs["hle_nvn.c"]
    record = span(source, "NVN(nvnCommandBufferBindProgram,", "static void bind_state(")
    cache = span(source, "enum { PK_CAP0 =", "static pthread_mutex_t g_pk_mu")
    find = span(source, "static pk_rec *pk_find(", "uint64_t dm_nvn_frame_count").replace("static ", "constexpr ")
    lookup = span(source, "int prog_key(const prog_t", "NVN(nvnProgramSetShaders,")
    return declarations(inputs) + cache + MODEL + find + record + "constexpr " + lookup


OLD = """
constexpr int reproduce(bool reset) {
    g_pk[0].serial = 1; g_pk[0].ok = 1; g_pk[0].key[0][0] = 11; g_pk_bucket[1] = 1;
    g_pk[1].serial = 2; g_pk[1].ok = 1; g_pk[1].key[0][0] = 22; g_pk_bucket[2] = 2;
    prog_t program = {MAGIC('P','R','O','G'), 1, {}, 1};
    p_bind_program record = {};
    nvnCommandBufferBindProgram(&record, &program, 0x11);
    uint8_t key[8] = {};
    if (!prog_key(record.prog, 0, key) || key[0] != 11) return -1;
    if (reset) program = {};
    else program.serial = 2;
    return prog_key(record.prog, 0, key) ? key[0] : 0;
}
};
constexpr int demo(bool reset) { Model state = {}; return state.reproduce(reset); }
static_assert(demo(false) == 22);
static_assert(demo(true) == 0);
"""

STUBS = """
typedef int NVNboolean;
typedef int NVNdevice;
unsigned g_pk_fin, g_pk_sets, g_pk_n, g_pk_cap, next_serial;
constexpr uint64_t nvn_new_serial() { return ++next_serial; }
constexpr void mtl_prog_release(prog_t *) {}
constexpr pk_rec *pk_new(uint64_t serial, uint64_t *) {
    if (g_pk_mu != 1) throw 3;
    unsigned slot = g_pk_n++;
    g_pk[slot] = {};
    g_pk[slot].serial = serial;
    g_pk[slot].hnext = g_pk_bucket[serial & (PK_NB-1)];
    g_pk_bucket[serial & (PK_NB-1)] = slot + 1;
    return &g_pk[slot];
}
constexpr int keys_hash(const NVNshaderData *stage, int, uint8_t *key) {
    key[0] = stage->data;
    return stage->data != 0;
}
bool dumping;
constexpr const char *getenv(const char *) { return dumping ? "1" : nullptr; }
#define memcmp __builtin_memcmp
#define OLOG(...) ((void)0)
#define calloc(count, size) ((uint8_t *)nullptr)
"""

CASES = """
constexpr int read(const p_bind_program& record, unsigned slot = 0) {
    uint8_t key[8] = {};
    return prog_key(record.prog, slot, key) ? key[0] : -1;
}
constexpr bool examples() {
    prog_t live = {};
    NVNshaderData stages[2] = {{11, nullptr}, {12, nullptr}};
    nvnProgramInitialize(&live, nullptr);
    if (!nvnProgramSetShaders(&live, 2, stages)) return false;
    p_bind_program old = {}, repeat = {}, newer = {};
    nvnCommandBufferBindProgram(&old, &live, 0x11);
    prog_t copied = live;
    nvnCommandBufferBindProgram(&repeat, &copied, 2);
    if (old.prog == &live || old.stages != 0x11 || repeat.stages != 2 || repeat.prog != old.prog) return false;
    if (old.prog->sd[0].control || old.prog->sd[0].data || read(old) != 11 || read(old, 1) != 12) return false;
    p_bind_program job = old;
    next_serial = PK_NB;
    stages[0].data = 22;
    if (!nvnProgramSetShaders(&live, 1, stages)) return false;
    nvnCommandBufferBindProgram(&newer, &live, 0);
    nvnCommandBufferBindProgram(&repeat, &copied, 1);
    if (newer.stages || repeat.prog != old.prog || newer.prog == old.prog || boot101_used != 2) return false;
    if (read(job) != 11 || read(newer) != 22 || read(job, 1) != 12 || read(newer, 1) != -1) return false;
    g_pk[0] = {};
    g_pk_bucket[1] = 0;
    if (boot101_record(&copied) != &copied || read(old) != 11 || read(job, 1) != 12) return false;
    nvnProgramFinalize(&live);
    nvnProgramInitialize(&live, nullptr);
    nvnCommandBufferBindProgram(&repeat, &live, 1);
    return read(old) == 11 && read(newer) == 22 && read(repeat) == -1 && !g_pk_mu;
}
constexpr bool bypass() {
    prog_t live = {};
    p_bind_program record = {};
    nvnCommandBufferBindProgram(&record, nullptr, 0x11);
    if (record.prog || record.stages != 0x11) return false;
    NVNshaderData stages[2] = {{1, nullptr}, {0, nullptr}};
    nvnProgramInitialize(&live, nullptr);
    if (!nvnProgramSetShaders(&live, 2, stages) || boot101_record(&live) != &live) return false;
    prog_t shortened = live;
    shortened.nstage = 1;
    g_pk[0].ctl[1] = g_pk[0].key[1];
    if (boot101_record(&shortened) != &shortened) return false;
    if (!nvnProgramSetShaders(&live, 1, stages)) return false;
    prog_t other = live;
    other.magic = 0;
    if (boot101_record(&other) != &other || read({&other,1}) != 1) return false;
    other = live; other.nstage = 2;
    if (boot101_record(&other) != &other) return false;
    other.nstage = 1; other.serial = 0;
    if (boot101_record(&other) != &other) return false;
    dumping = true;
    if (boot101_record(&live) != &live) return false;
    dumping = false;
    const prog_t *saved = boot101_record(&live);
    if (saved == &live) return false;
    g_pk[1].key[0][0] = 3;
    if (boot101_record(&live) != &live || read({saved,1}) != 1) return false;
    g_pk[1].key[0][0] = 1;
    g_pk[1].ctl[0] = g_pk[1].key[0];
    if (boot101_record(&live) != &live) return false;
    g_pk[1].ctl[0] = nullptr;
    g_pk[1].ok = 0;
    if (boot101_record(&live) != &live) return false;
    g_pk[1].ok = 1;
    if (boot101_record(&live) != saved) return false;
    other = live;
    other.nstage = 7;
    if (boot101_record(&other) != &other) return false;
    if (!nvnProgramSetShaders(&live, 0, stages) || boot101_record(&live) != &live) return false;
    stages[0].data = 256;
    if (!nvnProgramSetShaders(&live, 1, stages) || boot101_record(&live) != &live) return false;
    return !g_pk_mu && boot101_used == 1;
}
constexpr bool full() {
    boot101_used = PK_CAP0 - 1;
    prog_t live = {};
    nvnProgramInitialize(&live, nullptr);
    NVNshaderData stage = {44,nullptr};
    if (!nvnProgramSetShaders(&live,1,&stage)) return false;
    p_bind_program old = {};
    nvnCommandBufferBindProgram(&old,&live,1);
    prog_t copied = live;
    stage.data = 55;
    if (!nvnProgramSetShaders(&live,1,&stage)) return false;
    p_bind_program extra = {};
    nvnCommandBufferBindProgram(&extra,&live,2);
    return live.serial == 2 && live.sd[0].data == 55 && extra.prog == &live && extra.stages == 2 &&
           old.prog == boot101_record(&copied) && read(old) == 44 && read(extra) == 55 &&
           !g_pk_mu && boot101_used == PK_CAP0;
}

constexpr bool readers() {
    prog_t live = {};
    nvnProgramInitialize(&live, nullptr);
    NVNshaderData stages[6] = {{31, nullptr}, {32, nullptr}, {33, nullptr},
                               {34, nullptr}, {35, nullptr}, {36, nullptr}};
    if (!nvnProgramSetShaders(&live, 6, stages)) return false;
    p_bind_program reader = {}, other = {};
    nvnCommandBufferBindProgram(&reader, &live, 1);
    nvnCommandBufferBindProgram(&other, &live, 2);
    if (reader.prog != other.prog || read(reader) != 31) return false;
    stages[0].data = 41;
    if (!nvnProgramSetShaders(&live, 1, stages)) return false;
    p_bind_program latest = {};
    nvnCommandBufferBindProgram(&latest, &live, 1);
    g_pk_mu = 1;
    bool stable = read(other, 5) == 36 && read(latest) == 41 && read(reader, 1) == 32 &&
                  read(latest, 1) == -1 && read(other) == 31 && read(reader, 6) == -1;
    g_pk_mu = 0;
    return stable && boot101_used == 2;
}
};
static_assert(Model{}.readers());
static_assert(Model{}.examples());
static_assert(Model{}.bypass());
static_assert(Model{}.full());
"""


def pieces(source):
    lifecycle = span(source, "NVN(nvnProgramInitialize,", "// A program's per-stage keys")
    marking = span(source, "static void pk_finalized(uint64_t serial) {", "static void pk_unlink")
    setter = span(source, "NVN(nvnProgramSetShaders,", "\n}\n") + "\n}\n"
    return lifecycle, marking, setter


def updated(inputs, source):
    lifecycle, marking, setter = pieces(source)
    initial = fixture(inputs)
    initial = initial[:initial.index("NVN(nvnCommandBufferBindProgram,")]
    initial = initial.replace("pk_rec g_pk[2]", "pk_rec g_pk[4]")
    initial = initial.replace("    pk_rec *pk_new(uint64_t, uint64_t *);", "")
    initial = initial.replace("    int keys_hash(const NVNshaderData *,int,uint8_t *);", "")
    initial = initial.replace("#define memcpy", "#define __ANDROID__ 1\n#define memcpy")
    pool = span(source, "#ifdef __ANDROID__\ntypedef struct {\n    prog_t view;", "#endif\n")
    pool = pool.removeprefix("#ifdef __ANDROID__\n").replace("static boot101_generation", "boot101_generation")
    pool = pool.replace("static uint32_t boot101_heads", "uint32_t boot101_heads").replace("static ", "constexpr ")
    lifecycle = lifecycle.replace("memset(p, 0, sizeof(prog_t));", "*p = {};")
    setter = setter.replace('static int dump = -1; if (dump < 0) dump = getenv("DM_NVN_SHDUMP") != NULL;', "int dump = 0;")
    record = span(source, "NVN(nvnCommandBufferBindProgram,", "static void bind_state(")
    lookup = span(source, "int prog_key(const prog_t", "NVN(nvnProgramSetShaders,")
    return (initial + STUBS + pool + marking.replace("static void", "constexpr void") +
            lifecycle + setter + record + "constexpr " + lookup + CASES)

def c_fragment(inputs, source):
    public = inputs["include/nvn.h"].splitlines()
    proto = inputs["nvn_protos.h"].splitlines()
    types = [public[36], *public[144:147], "typedef int NVNdevice;", "typedef int NVNcommandBuffer;",
             proto[71], proto[72], proto[74], proto[353]]
    preamble = """
#include <pthread.h>
#define NVN(name, result, ...) static result name(__VA_ARGS__); static NVNT_##name check_##name = name; static result name(__VA_ARGS__)
#define LOG(...) ((void)0)
#define OLOG(...) ((void)0)
#define REC(command, operation, record) ((record *)cmd_alloc(command, sizeof(record)+8))
void *cmd_alloc(NVNcommandBuffer *,size_t);
void mtl_prog_release(prog_t *);
uint64_t nvn_new_serial(void);
int keys_hash(const NVNshaderData *, int, uint8_t *);
_Static_assert(sizeof(prog_t)==112 && sizeof(NVNprogram)==192 && sizeof(p_bind_program)==16, "binding ABI");
"""
    code = span(source, "// ---------- Programs ----------", "static int keys_hash(")
    if "boot101_generation" in source:
        code += span(source, "#ifdef __ANDROID__\ntypedef struct {\n    prog_t view;", "int prog_key(")
        code += """
#ifdef __ANDROID__
_Static_assert(sizeof boot101_pool + sizeof boot101_heads + sizeof boot101_used == 2768900, "snapshot storage");
#endif
"""
    code += span(source, "int prog_key(const prog_t", "NVN(nvnProgramSetShaders,")
    code += pieces(source)[2]
    code += span(source, "NVN(nvnCommandBufferBindProgram,", "static void bind_state(")
    return declarations(inputs) + "\n".join(types) + preamble + code

def verify(directory):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import program_binding as layer
    inputs = read_locked(directory)
    before = inputs["hle_nvn.c"]
    clang(fixture(inputs) + OLD)
    print("baseline: old record resolves B after replacement and no stage after reset")
    after = layer.apply(before.encode()).decode()
    expected = "8dab877ade8316e878e4afea37617fdfb34e1e10ca1a873e177799bf076015a0"
    assert hashlib.sha256(after.encode()).hexdigest() == expected
    for invalid in [before.encode() + b"\n", after.encode(), bytearray(before.encode())]:
        try:
            layer.apply(invalid)
        except ValueError:
            continue
        raise AssertionError("unlocked input accepted")
    for payload in ["", "ambiguous ambiguous"]:
        try:
            layer.change(payload, "ambiguous", "new")
        except ValueError:
            continue
        raise AssertionError("anchor count ignored")
    print("locks: exact input, expected output, duplicate and drift refused")
    for source in (before, after):
        code = c_fragment(inputs, source)
        clang(code, "c", "gnu11")
        clang(code, "c", "gnu11", "-D__ANDROID__")
    print("C11: original and derived signatures and command sizes, both platform branches")
    clang(updated(inputs, after))
    print("C++20: reuse, collision, reader interleaving, replacement, capacity, fallback")
    assert pieces(before) == pieces(after)
    for start, end in [("static size_t rec_flat(", "static void submit_now("),
                       ("static void *rec(", "static void copy_view("),
                       ("static void pk_unlink(", "static int keys_hash(")]:
        assert span(before, start, end) == span(after, start, end)
    assert "memcpy(d, p, hd.size)" in after
    assert "v >= (uintptr_t)p && v < (uintptr_t)p + hd.size" in after
    assert before.count("LOG(") == after.count("LOG(")
    assert "boot101_record(binding)" in after
    assert "(p_bind_program){binding, stages}" in after
    print("unchanged: record allocator, command flattening and submit, key table storage, log count")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not __debug__:
        raise SystemExit("test_program_binding.py <run-input01/source/nxnative/dm/gfx/nvn> without -O")
    verify(Path(sys.argv[1]))
