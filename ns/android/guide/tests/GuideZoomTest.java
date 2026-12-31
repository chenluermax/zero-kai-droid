package org.nx2a.guide;

public final class GuideZoomTest {
    private static int checks;

    private static void check(boolean condition) {
        if (!condition) throw new AssertionError("zoom check " + checks);
        checks++;
    }

    private static void close(float actual, float expected) {
        check(Math.abs(actual - expected) < 0.01f);
    }

    public static void main(String[] args) {
        GuideZoom zoom = new GuideZoom();
        zoom.layout(1240, 1080, 1280, 2560);
        close(zoom.left(), 350);
        close(zoom.top(), 0);
        close(zoom.right(), 890);
        close(zoom.bottom(), 1080);
        zoom.pan(-82, 315);
        close(zoom.left(), 350);
        close(zoom.top(), 0);
        zoom.zoom(3, 620, 80);
        close(zoom.left(), -190);
        close(zoom.top(), -160);
        zoom.pan(-20000, 20000);
        close(zoom.right(), 1240);
        close(zoom.top(), 0);
        zoom.pan(20000, -20000);
        close(zoom.left(), 0);
        close(zoom.bottom(), 1080);
        zoom.zoom(Float.NaN, 8, 9);
        zoom.pan(Float.NEGATIVE_INFINITY, 0);
        zoom.zoom(0, 8, 9);
        close(zoom.scale(), 3);
        close(zoom.left(), 0);
        zoom.zoom(100, 40, 0);
        close(zoom.scale(), 8);
        zoom.zoom(0.001f, 800, 550);
        close(zoom.scale(), 1);
        close(zoom.left(), 350);
        zoom.layout(1080, 1240, 1280, 720);
        close(zoom.top(), 316.25f);
        zoom.zoom(2, 540, 620);
        close(zoom.left(), -540);
        close(zoom.top(), 12.5f);
        zoom.reset();
        close(zoom.right(), 1080);
        close(zoom.bottom(), 923.75f);
        check(GuideZoom.sampleSize(1800, 1904, true) == 1);
        check(GuideZoom.sampleSize(1280, 720, false) == 2);
        check(GuideZoom.sampleSize(1280, 2560, false) == 4);
        check(GuideZoom.sampleSize(4096, 4096, true) == 2);
        check(GuideZoom.sampleSize(4097, 4096, true) == 0);
        check(GuideZoom.sampleSize(8193, 32, true) == 0);
        check(GuideZoom.sampleSize(32, 1, false) == 0);
        check(GuideZoom.sampleSize(-1, 0, false) == 0);
        System.out.println("GuideZoomTest PASS " + checks);
    }
}
