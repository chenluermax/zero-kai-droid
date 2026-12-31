package org.nx2a.guide;

import org.nx2a.guide.GuideRoute.Screen;

public final class GuideRouteTest {
    private static final Screen MAIN = new Screen(0, "Main", 1920, 1080, true, false);
    private static final Screen LOWER = lower(17);
    private static final Screen OTHER = lower(34);
    private static final Screen OFF = new Screen(17, "Screen-2", 1240, 1080, false, true);
    private static final Screen[] BOTH = {MAIN, LOWER};
    private static final Screen[] ONLY_LOWER = {LOWER};
    private static int checks;

    private static Screen lower(int id) {
        return new Screen(id, "Screen-2", 1240, 1080, true, true);
    }

    private static void check(String name, boolean passed) {
        if (!passed) throw new AssertionError(name);
        checks++;
    }

    private static void denied(String name, Screen[] visible, Screen[] presentations) {
        check(name, GuideRoute.select(true, MAIN, visible, presentations, true, null) == GuideRoute.NONE);
    }

    private static void rejectLower(String name, Screen screen) {
        denied(name, new Screen[]{MAIN, screen}, new Screen[]{screen});
    }

    private static final class Fixture implements GuideRoute.Host {
        GuideRoute.Recovery recovery = new GuideRoute.Recovery(this);
        Screen secondary;
        boolean local = true;
        Runnable queued;
        Runnable duringCreate;
        Runnable duringShow;
        TestPanel last;
        int probes;
        int openings;

        @Override public void schedule(Runnable request) {
            if (queued != null) throw new AssertionError("overlapping requests");
            queued = request;
        }

        @Override public void cancel(Runnable request) {
            if (queued == request) queued = null;
        }

        void settle() {
            Runnable request = queued;
            if (request == null) throw new AssertionError("no recheck scheduled");
            queued = null;
            request.run();
        }

        @Override public TestPanel create() {
            probes++;
            Screen[] visible = secondary == null ? new Screen[]{MAIN} : new Screen[]{MAIN, secondary};
            Screen[] presentations = secondary == null ? new Screen[0] : new Screen[]{secondary};
            if (GuideRoute.select(true, MAIN, visible, presentations, local, null) == GuideRoute.NONE) {
                return null;
            }
            last = new TestPanel(this);
            if (duringCreate != null) duringCreate.run();
            return last;
        }

        void standby(String name, int expectedOpenings) {
            check(name, queued == null && recovery.owns(last) && last.shown && last.close == null
                    && openings == expectedOpenings);
        }
    }

    private static final class TestPanel implements GuideRoute.Panel {
        final Fixture host;
        final GuideRoute.Recovery owner;
        boolean shown;
        Runnable close;
        int shutdowns;

        TestPanel(Fixture host) {
            this.host = host;
            owner = host.recovery;
        }

        @Override public void present() {
            if (shown || shutdowns != 0) throw new AssertionError("stale show");
            shown = true;
            if (host.duringShow != null) host.duringShow.run();
        }

        @Override public void read(Runnable request) {
            if (!shown || close != null) throw new AssertionError("stale or repeated read");
            close = request;
            host.openings++;
        }

        @Override public void standby() {
            if (!shown || close == null) throw new AssertionError("stale close");
            close = null;
        }

        @Override public void shutdown() {
            if (++shutdowns != 1) throw new AssertionError("recursive shutdown");
            shown = false;
            if (close != null) close.run();
            close = null;
            owner.retire(this);
        }
    }

    private static void sameForeground() {
        Fixture host = new Fixture();
        GuideRoute.Recovery recovery = host.recovery;
        recovery.changed();
        host.settle();
        check("initially missing, no polling", host.last == null && host.queued == null);
        host.secondary = LOWER;
        recovery.changed();
        host.settle();
        host.standby("ready after initial miss", 0);
        TestPanel first = host.last;
        recovery.confirm(first);
        Runnable staleClose = first.close;
        recovery.confirm(first);
        check("one session per confirmation", host.openings == 1 && staleClose != null);

        host.secondary = OFF;
        recovery.changed();
        check("QA: off immediately releases", !first.shown && first.close == null && first.shutdowns == 1);
        host.settle();
        check("QA: asleep, no polling", host.queued == null && !recovery.owns(first));
        host.secondary = LOWER;
        recovery.changed();
        host.settle();
        host.standby("QA: on again without activity reentry", 1);
        TestPanel second = host.last;
        recovery.confirm(first);
        recovery.retire(first);
        staleClose.run();
        host.standby("old touch, dismiss and close ignored", 1);
        recovery.confirm(second);
        Runnable close = second.close;
        staleClose.run();
        check("old window cannot close current session", second.close == close && close != null);
        close.run();
        host.standby("normal close", 2);
        recovery.confirm(second);
        close.run();
        check("old close on same panel", second.close != null && host.openings == 3);

        recovery.changed();
        check("configuration change revokes", second.shutdowns == 1 && second.close == null);
        Runnable staleProbe = host.queued;
        int probes = host.probes;
        for (int change = 0; change < 20; change++) recovery.changed();
        staleProbe.run();
        check("replaced probe ignored", host.probes == probes && host.queued != null);
        host.settle();
        host.standby("stable configuration", 3);
        check("one probe after burst", host.probes == probes + 1);

        host.secondary = null;
        recovery.changed();
        host.settle();
        check("disconnected", !host.last.shown && host.queued == null);
        host.secondary = OTHER;
        recovery.changed();
        host.settle();
        host.standby("reconnected with new id", 3);
        host.local = false;
        recovery.changed();
        host.settle();
        check("remote remains hidden", !host.last.shown && host.queued == null);
        host.local = true;
        recovery.changed();
        host.settle();
        host.standby("local again", 3);
        recovery.stop();
    }

    private static void reentry() {
        Fixture host = new Fixture();
        host.secondary = LOWER;
        GuideRoute.Recovery recovery = host.recovery;
        host.duringCreate = recovery::changed;
        recovery.changed();
        host.settle();
        check("invalidated before show", !host.last.shown && host.last.shutdowns == 1);
        host.duringCreate = null;
        host.duringShow = recovery::changed;
        host.settle();
        check("invalidated during show", !host.last.shown && host.last.shutdowns == 1);
        host.duringShow = () -> { throw new IllegalStateException("show rejected"); };
        host.settle();
        check("show failure does not retry", host.queued == null && host.last.shutdowns == 1);
        host.duringShow = null;
        recovery.changed();
        host.settle();
        host.standby("next event after rejection", 0);
        recovery.retire(host.last);
        check("dismiss does not reschedule", host.last.shutdowns == 1 && host.queued == null);
        recovery.changed();
        Runnable late = host.queued;
        recovery.stop();
        int probes = host.probes;
        late.run();
        recovery.changed();
        check("stopped monitor rejects queued and late events", host.queued == null && host.probes == probes);

        for (int cycle = 0; cycle < 4; cycle++) {
            GuideRoute.Recovery previous = host.recovery;
            TestPanel old = host.last;
            host.recovery = new GuideRoute.Recovery(host);
            host.recovery.changed();
            host.settle();
            previous.changed();
            previous.retire(old);
            late.run();
            host.standby("restart " + cycle, cycle);
            host.recovery.confirm(host.last);
            host.recovery.stop();
            host.recovery.stop();
            check("stop " + cycle, host.last.shutdowns == 1 && host.last.close == null && host.queued == null);
        }
    }

    private static void lowerTouch() {
        String lower = "fts_ts_3";
        boolean external = true;
        boolean virtual = false;
        boolean acceptedByRun02 = !virtual && !external;
        check("reported lower panel rejected by run-02, accepted now",
                !acceptedByRun02 && GuideRoute.lowerTouch(lower, virtual, true, true, true));
        check("upper panel", !GuideRoute.lowerTouch("fts_ts", false, true, true, true));
        check("unrelated touchscreen", !GuideRoute.lowerTouch("USB Touchscreen", false, true, true, true));
        check("similar name", !GuideRoute.lowerTouch("fts_ts_30", false, true, true, true));
        check("case mismatch", !GuideRoute.lowerTouch("FTS_TS_3", false, true, true, true));
        check("no name", !GuideRoute.lowerTouch(null, false, true, true, true));
        check("virtual duplicate", !GuideRoute.lowerTouch(lower, true, true, true, true));
        check("no touchscreen capability", !GuideRoute.lowerTouch(lower, false, false, true, true));
        check("non-touch event", !GuideRoute.lowerTouch(lower, false, true, false, true));
        check("non-finger tool", !GuideRoute.lowerTouch(lower, false, true, true, false));
    }

    public static void main(String[] args) {
        check("supported", GuideRoute.supported("kalama", "AYN Thor"));
        check("other model", !GuideRoute.supported("kalama", "Other Thor"));
        check("other device", !GuideRoute.supported("unknown", "AYN Thor"));
        check("missing build", !GuideRoute.supported(null, null));

        check("local, no hint", GuideRoute.select(true, MAIN, BOTH, ONLY_LOWER, true, null) == 17);
        check("same route, reverse order", GuideRoute.select(true, MAIN,
                new Screen[]{LOWER, MAIN}, ONLY_LOWER, true, lower(17)) == 17);
        Screen rotated = new Screen(62, "Screen-2", 1080, 1240, true, true);
        check("portrait, variable id", GuideRoute.select(true, MAIN, new Screen[]{MAIN, rotated},
                new Screen[]{rotated}, true, null) == 62);

        check("focus lost", GuideRoute.select(false, MAIN, BOTH, ONLY_LOWER, true, null) == GuideRoute.NONE);
        check("no host", GuideRoute.select(true, null, BOTH, ONLY_LOWER, true, null) == GuideRoute.NONE);
        check("moved host", GuideRoute.select(true, LOWER, BOTH, ONLY_LOWER, true, null) == GuideRoute.NONE);
        check("remote or unknown", GuideRoute.select(true, MAIN, BOTH, ONLY_LOWER, false, null) == GuideRoute.NONE);
        check("remote matching", GuideRoute.select(true, MAIN, BOTH, ONLY_LOWER, false, LOWER) == GuideRoute.NONE);
        check("wrong hint", GuideRoute.select(true, MAIN, BOTH, ONLY_LOWER, true, OTHER) == GuideRoute.NONE);
        check("stale hint", GuideRoute.select(true, MAIN, BOTH, ONLY_LOWER, true, OFF) == GuideRoute.NONE);

        denied("no enumeration", null, ONLY_LOWER);
        denied("no presentations", BOTH, null);
        denied("disconnected", new Screen[]{MAIN}, new Screen[0]);
        denied("disconnect during query", new Screen[]{MAIN}, ONLY_LOWER);
        denied("removed presentation", BOTH, new Screen[0]);
        denied("replaced display", BOTH, new Screen[]{OTHER});
        denied("third display", new Screen[]{MAIN, LOWER, OTHER}, ONLY_LOWER);
        denied("ambiguous presentation", BOTH, new Screen[]{LOWER, OTHER});
        denied("null entry", new Screen[]{MAIN, null}, ONLY_LOWER);
        denied("null presentation", BOTH, new Screen[]{null});
        denied("duplicate main", new Screen[]{MAIN, MAIN}, ONLY_LOWER);
        denied("duplicate lower", new Screen[]{LOWER, LOWER}, ONLY_LOWER);
        denied("default marked for presentation", BOTH, new Screen[]{MAIN});
        denied("missing primary", new Screen[]{OTHER, LOWER}, ONLY_LOWER);
        Screen sleeping = new Screen(0, "Main", 1920, 1080, false, false);
        denied("main off", new Screen[]{sleeping, LOWER}, ONLY_LOWER);
        check("stale host", GuideRoute.select(true, sleeping, BOTH, ONLY_LOWER, true, null) == GuideRoute.NONE);
        denied("unavailable in visible", new Screen[]{MAIN, OFF}, ONLY_LOWER);
        denied("unavailable in presentations", BOTH, new Screen[]{OFF});
        Screen changed = new Screen(17, "Screen-2", 1080, 1240, true, true);
        denied("mode changed during query", BOTH, new Screen[]{changed});
        check("stale route mode", GuideRoute.select(true, MAIN, BOTH, ONLY_LOWER, true, changed) == GuideRoute.NONE);
        Screen invalid = new Screen(0, "Main", 0, 1080, true, false);
        check("invalid primary mode", GuideRoute.select(true, invalid, new Screen[]{invalid, LOWER},
                ONLY_LOWER, true, null) == GuideRoute.NONE);
        rejectLower("private, disconnected or asleep", OFF);
        rejectLower("default id", lower(0));
        rejectLower("negative id", lower(-2));
        rejectLower("wrong name", new Screen(17, "HDMI", 1240, 1080, true, true));
        rejectLower("null name", new Screen(17, null, 1240, 1080, true, true));
        rejectLower("wrong size", new Screen(17, "Screen-2", 1240, 1079, true, true));
        rejectLower("missing flag", new Screen(17, "Screen-2", 1240, 1080, true, false));
        lowerTouch();
        sameForeground();
        reentry();
        System.out.println("GuideRouteTest PASS " + checks);
    }
}
