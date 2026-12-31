package org.nx2a.guide;

final class GuideRoute {
    static final int NONE = -1;

    interface Host {
        void schedule(Runnable check);
        void cancel(Runnable check);
        Panel create();
    }

    interface Panel {
        void present();
        void read(Runnable close);
        void standby();
        void shutdown();
    }

    static final class Recovery {
        private final Host host;
        private boolean stopped;
        private Runnable pending;
        private Panel current;
        private Runnable closeRequest;

        Recovery(Host host) {
            this.host = host;
        }

        void changed() {
            if (stopped) return;
            if (pending != null) host.cancel(pending);
            pending = new Runnable() {
                @Override public void run() { recheck(this); }
            };
            host.schedule(pending);
            retire(current);
        }

        private void recheck(Runnable request) {
            if (pending != request) return;
            Panel next;
            try {
                next = host.create();
            } catch (RuntimeException unavailable) {
                if (pending == request) pending = null;
                return;
            }
            if (pending != request) {
                if (next != null) next.shutdown();
                return;
            }
            pending = null;
            if (next == null) return;
            current = next;
            try {
                next.present();
            } catch (RuntimeException rejected) {
                retire(next);
            }
        }

        boolean owns(Panel panel) {
            return panel != null && panel == current;
        }

        void confirm(Panel panel) {
            if (!owns(panel) || closeRequest != null) return;
            closeRequest = new Runnable() {
                @Override public void run() {
                    if (!owns(panel) || closeRequest != this) return;
                    closeRequest = null;
                    try {
                        panel.standby();
                    } catch (RuntimeException failure) {
                        retire(panel);
                    }
                }
            };
            try {
                panel.read(closeRequest);
            } catch (RuntimeException failure) {
                retire(panel);
            }
        }

        void retire(Panel panel) {
            if (!owns(panel)) return;
            current = null;
            closeRequest = null;
            panel.shutdown();
        }

        void stop() {
            stopped = true;
            if (pending != null) host.cancel(pending);
            pending = null;
            retire(current);
        }
    }

    static final class Screen {
        final int id;
        final String name;
        final int width;
        final int height;
        final boolean available;
        final boolean presentation;

        Screen(int id, String name, int width, int height, boolean available, boolean presentation) {
            this.id = id;
            this.name = name;
            this.width = width;
            this.height = height;
            this.available = available;
            this.presentation = presentation;
        }

        boolean primary() {
            return available && id == 0 && !presentation && width > 0 && height > 0;
        }

        boolean sameMode(Screen other) {
            return id == other.id && width == other.width && height == other.height;
        }

        boolean lower() {
            return available && id > 0 && presentation && "Screen-2".equals(name)
                    && ((width == 1240 && height == 1080) || (width == 1080 && height == 1240));
        }
    }

    static boolean supported(String device, String model) {
        return "kalama".equals(device) && "AYN Thor".equals(model);
    }

    static boolean lowerTouch(String name, boolean virtual, boolean touchDevice,
                              boolean touchEvent, boolean finger) {
        return "fts_ts_3".equals(name) && !virtual && touchDevice && touchEvent && finger;
    }

    static int select(boolean foreground, Screen host, Screen[] visible, Screen[] presentations,
                      boolean localDefault, Screen routed) {
        if (!foreground || host == null || !host.primary() || !localDefault
                || visible == null || visible.length != 2
                || presentations == null || presentations.length != 1) {
            return NONE;
        }
        Screen target = presentations[0];
        if (target == null || !target.lower()
                || (routed != null && (!routed.lower() || !routed.sameMode(target)))) {
            return NONE;
        }
        boolean foundMain = false;
        boolean foundTarget = false;
        for (Screen screen : visible) {
            if (screen == null) {
                return NONE;
            }
            foundMain |= screen.primary() && screen.sameMode(host);
            foundTarget |= screen.lower() && screen.sameMode(target);
        }
        return foundMain && foundTarget ? target.id : NONE;
    }

    private GuideRoute() {}
}
