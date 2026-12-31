"""Run offline with run-playcheck01/source/nxnative/dm/android as argv[1]."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clear_layer as delta


def section(text, start, end):
    pos = text.index(start)
    return text[pos:text.index(end, pos)]


class ClearLayerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = (android / delta.NAME).read_bytes()
        cls.output = delta.apply({delta.NAME: cls.original})[delta.NAME]

    def test_single_delta(self):
        tree = {delta.NAME: self.original, "other": b"keep"}
        before = tree.copy()
        self.assertEqual(delta.apply(tree), {delta.NAME: self.output})
        self.assertEqual(tree, before)
        self.assertEqual(sha256(self.output).hexdigest(), delta.POSTIMAGE)
        restored = self.output.replace(delta.REVISED, delta.ORIGINAL, 1)
        restored = restored.replace(delta.BOUND, delta.REQUESTED, 1)
        self.assertEqual(restored.replace(delta.BEFORE_TRANSFER, delta.MASK_TEST, 1), self.original)

    def test_guards(self):
        for tree in (None, {}, {delta.NAME: bytearray(self.original)}, {delta.NAME: self.output},
                     {delta.NAME: self.original + b"\n"}):
            with self.assertRaisesRegex(ValueError, "preimage"):
                delta.apply(tree)
        for anchor in (delta.REQUESTED, delta.ORIGINAL, delta.MASK_TEST):
            for source in (self.original + anchor, self.original.replace(anchor, b"", 1)):
                with patch.object(delta, "PREIMAGE", sha256(source).hexdigest()):
                    with self.assertRaisesRegex(ValueError, "anchors"):
                        delta.apply({delta.NAME: source})
        with patch.object(delta, "POSTIMAGE", "0" * 64):
            with self.assertRaisesRegex(ValueError, "postimage"):
                delta.apply({delta.NAME: self.original})

    def test_clear_commands(self):
        nvn = android.parent / "gfx/nvn"
        hle = (nvn / "hle_nvn.c").read_text()
        tex = (android / "gfx_vk_tex.c").read_text()
        # Exercise the real view layout, setter, snapshot, attachment bounds and both clear paths.
        setup = STUBS + section(hle, "#define VW(v)", "NVN(nvnTextureViewSetFormat")
        setup += section(hle, "static void copy_view(", "// Records with textures")
        setup += section(tex, "static unsigned layers_of(", "// storage key:")
        setup += VIEW + section(tex, "    uint32_t lv0 = vw &&", "    // A block-compressed image drawn")
        setup += END_VIEW
        for original, data in ((1, self.original), (0, self.output)):
            source = data.decode()
            program = setup + section(source, "static VkImageSubresourceLayers sub_of(", "static int copy_span")
            program += section(source, "static int tex_clear_masked(", "enum { CF_MIRROR_X")
            program += source[source.index("static void clear_tex("):] + CASES
            with self.subTest(original=original), TemporaryDirectory() as tmp:
                exe = Path(tmp) / "clear"
                subprocess.run(["clang", "-std=gnu11", "-Werror", "-O2", "-fsanitize=undefined",
                                "-fsanitize-trap=undefined", "-x", "c", f"-DORIGINAL={original}",
                                f"-I{nvn}", f"-I{nvn / 'include'}",
                                f"-I{android.parent / 'third_party/vulkan-headers/include'}",
                                "-", "-lm", "-o", exe], input=program, text=True, check=True)
                subprocess.run([exe], check=True)


STUBS = r"""
#include <assert.h>
#include <limits.h>
#include <math.h>
#include <stddef.h>
#include <stdlib.h>
#include <vulkan/vulkan_core.h>
#include "nvn_obj.h"
_Static_assert(sizeof(view_t) == 16 && offsetof(view_t, min_layer) == 6 && offsetof(view_t, nlayers) == 8,
               "view layout drift");
#define NVN(name, ret, ...) static ret name(__VA_ARGS__)
typedef struct {
    VkImage img; VkFormat fmt; VkImageViewType vtype;
    uint32_t aspect, layers, levels, samples, w, h, d, gpu_w;
} vkimg_t;
typedef struct { VkFormat vk; int is_int, compressed; } vkfmt_t;
static vkimg_t image;
static tex_t texture;
static p_clear_tex cmd;
static unsigned writes, prepares, notes, barriers, draws;
static VkImageSubresourceRange result;
static const char *branch;
static unsigned vk_view_lv0, vk_view_ly0, vk_view_layers, g_bc_stale;
static VkFormat vk_view_fmt;
static struct { int has_dynrender; } V = {1};
static struct { VkPipeline bound_pipe; } S;
static void boot101_clear_value(const p_clear_tex *c, const vkimg_t *im,
                                const VkImageSubresourceLayers *l, unsigned count, const char *path) {
    assert(!branch && im == &image);
    branch = path;
    if (writes) assert(l && l->baseArrayLayer == result.baseArrayLayer && count == result.layerCount);
    if (draws) assert(l && l->baseArrayLayer == (ORIGINAL ? c->view.min_layer : vk_view_ly0) && count == 1);
}
static const vkfmt_t *vk_fmt(unsigned f) { static vkfmt_t fmt; return &fmt; }
#define vk_tex(t) (&image)
#define vk_cmd() VK_NULL_HANDLE
#define vk_end_pass() ((void)0)
#define vk_tex_prepare(...) (++prepares)
#define vk_img_barrier_all(...) (++barriers)
#define boot101_note(...) (++notes)
#define VKRED_ONCE(...) ((void)0)
#define tcm_pipeline(...) ((VkPipeline)1)
#define vkCmdBeginRendering(...) ((void)0)
#define vkCmdBindPipeline(...) ((void)0)
#define vkCmdSetViewport(...) ((void)0)
#define vkCmdSetScissor(...) ((void)0)
#define vkCmdPushConstants(...) ((void)0)
#define vkCmdDraw(...) (++draws)
#define vkCmdEndRendering(...) ((void)0)
#define vkCmdClearColorImage(cb, img, layout, val, n, rg) (++writes, result = *(rg))
#define vkCmdClearDepthStencilImage vkCmdClearColorImage
"""

VIEW = r"""
static VkImageView vk_tex_view(const tex_t *t, const view_t *vw, int dim, int arrayed,
                               int as_attachment, vkimg_t **out) {
    vkimg_t *im = *out = &image;
"""
END_VIEW = r"""
    vk_view_lv0 = lv0; vk_view_ly0 = ly0; vk_view_layers = nly;
    return (VkImageView)1;
}
"""

CASES = r"""
static void setup(int target, unsigned layers, unsigned base, unsigned span, int z, int depth) {
    texture.d = (nvn_texdesc){.target=target, .height=720, .depth=layers};
    image = (vkimg_t){.aspect=VK_IMAGE_ASPECT_COLOR_BIT, .fmt=VK_FORMAT_R16G16B16A16_UNORM,
        .w=1280, .h=720, .d=target == NVN_TEXTURE_TARGET_3D ? layers : 1, .levels=1,
        .layers=layers_of(&texture.d), .vtype=vtype_of(target)};
    cmd = (p_clear_tex){.tex=&texture, .mask=15, .r={0,0,z,1280,720,depth}};
    _Alignas(view_t) NVNtextureView guest;
    nvnTextureViewSetDefaults(&guest);
    nvnTextureViewSetLevels(&guest, 0, 1);
    nvnTextureViewSetLayers(&guest, base, span);
    copy_view(&cmd.view, &cmd.has_view, &guest);
    nvnTextureViewSetDefaults(&guest);
    assert(cmd.has_view && cmd.view.set_layers && cmd.view.min_layer == base && cmd.view.nlayers == span);
    writes = prepares = notes = barriers = draws = 0;
    branch = NULL;
}
static void expect(unsigned base, unsigned count) {
    p_clear_tex before;
    memcpy(&before, &cmd, sizeof cmd);
    clear_tex(&cmd);
    assert(!memcmp(&before, &cmd, sizeof cmd));
    assert(writes == 1 && prepares == 1 && image.gpu_w && barriers == 2 && !draws);
    assert(result.baseArrayLayer == base && result.layerCount == count && result.levelCount == 1);
    assert(result.aspectMask == image.aspect && result.baseMipLevel == cmd.view.base_level);
    assert(notes == (image.aspect == VK_IMAGE_ASPECT_COLOR_BIT));
    assert(!strcmp(branch, notes ? "whole_color" : "depth_stencil"));
}
static void reject(void) {
    clear_tex(&cmd);
    assert(!writes && !prepares && !notes && !image.gpu_w && !barriers && !draws);
    assert(branch && !strcmp(branch, "range_skip"));
}
int main(void) {
    const int plain = NVN_TEXTURE_TARGET_2D, array = NVN_TEXTURE_TARGET_2D_ARRAY;
    assert(!setenv("DM_VK_TEX_CLEAR_MASK", "1", 1));
    setup(plain,1,256,1,0,1);
    vkimg_t *im;
    vk_tex_view(&texture, &cmd.view, 0xff, 0, 1, &im);
    assert(im->layers == 1 && !vk_view_ly0 && vk_view_layers == 1);
    expect(ORIGINAL ? 256 : 0,1);
    setup(array,257,256,1,0,1); expect(256,1);
    setup(array,8,2,6,1,5); expect(3,5);
    setup(array,8,2,0,1,0); expect(3,1);
    setup(array,8,2,5,1,2); image.aspect = VK_IMAGE_ASPECT_DEPTH_BIT | VK_IMAGE_ASPECT_STENCIL_BIT; expect(3,2);
    setup(array,8,5,1,2,3); cmd.has_view = 0; expect(2,3);
    setup(array,8,5,1,2,3); cmd.view.set_layers = 0; expect(2,3);
    setup(array,8,1,3,2,1); image.levels = 3; cmd.view.base_level = 2; expect(3,1);
    setup(NVN_TEXTURE_TARGET_CUBEMAP,6,5,1,0,1); expect(5,1);
    setup(NVN_TEXTURE_TARGET_3D,8,0,0,0,8); expect(0,1);
    setup(plain,1,0,1,0,1); expect(0,1);
    setup(plain,1,256,1,0,1); cmd.mask = 7; clear_tex(&cmd);
    assert(!writes && draws == 1 && notes == 1 && !strcmp(branch,"masked_draw") && !vk_view_ly0);
    if (ORIGINAL) {
        setup(array,8,7,1,0,2); expect(7,2);
        setup(array,8,1,1,-1,1); expect(0,1);
        return 0;
    }
    setup(NVN_TEXTURE_TARGET_1D,1,9,1,0,1); expect(0,1);
    setup(array,1,1,1,0,1); reject();
    setup(array,256,256,1,0,1); reject();
    setup(array,8,7,1,0,2); reject();
    setup(array,8,1,2,1,2); reject();
    setup(array,8,1,2,2,1); reject();
    setup(array,8,1,1,-1,1); reject();
    setup(array,8,1,0,0,-1); reject();
    setup(array,8,1,0,INT_MAX,1); reject();
    setup(array,8,1,0,0,INT_MAX); reject();
    setup(array,8,1,0,0,1); cmd.view.base_level = 1; reject();
    setup(array,8,1,0,0,1); image.layers = 0; reject();
    setup(plain,1,256,1,1,1); reject();
    setup(plain,1,256,1,0,2); reject();
    setup(NVN_TEXTURE_TARGET_CUBEMAP,6,6,1,0,1); reject();
    setup(NVN_TEXTURE_TARGET_3D,8,2,1,0,1); reject();
    setup(NVN_TEXTURE_TARGET_3D,8,2,1,0,1); cmd.mask = 7; clear_tex(&cmd);
    assert(draws == 1 && !writes && vk_view_ly0 == 2 && !strcmp(branch,"masked_draw"));
    setup(array,8,2,2,0,2); cmd.mask = 7; clear_tex(&cmd);
    assert(!draws && !writes && !notes && !strcmp(branch,"layer_skip"));
    setup(array,8,2,2,1,1); cmd.mask = 7; clear_tex(&cmd);
    assert(!draws && !writes && !notes && !strcmp(branch,"masked_skip"));
    return 0;
}
"""


if __name__ == "__main__":
    android = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
