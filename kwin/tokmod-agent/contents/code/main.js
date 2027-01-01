// The agent's terminal as a panel that slides in from the top. The terminal is a service (tokmod-agent.service)
// that keeps running: hidden means minimized, and left out of the task bar and the window switcher.
"use strict";

const ID = "tokmod-agent";
const WIDTH = readConfig("Width", 70) / 100;    // parts of the screen
const HEIGHT = readConfig("Height", 50) / 100;
const DURATION = readConfig("Duration", 160);   // milliseconds, 0 for none

let panel = null;
let place = null;      // where it is meant to be: the geometry of a window lags behind until the program has redrawn
let wanted = false;    // whether it is shown, or is to be as soon as it exists
let edge = 0;          // the top of its screen
let before = null;     // the window that had the focus

const timer = new QTimer();
timer.interval = 10;
let slide = null;
timer.timeout.connect(() => {
    const part = DURATION > 0 ? Math.min(1, (Date.now() - slide.start) / DURATION) : 1;
    const eased = 1 - Math.pow(1 - part, 3);
    move(slide.from + (slide.to - slide.from) * eased);
    if (part === 1) {
        timer.stop();
        slide.done();
    }
});

function move(y) {
    place.y = Math.round(y);
    panel.frameGeometry = place;
}

function slideTo(y, done) {
    slide = { from: place.y, to: y, start: Date.now(), done: done };
    timer.start();
}

function area() {
    return workspace.clientArea(KWin.MaximizeArea, workspace.activeScreen, workspace.currentDesktop);
}

// Above the screen, in the size for it.
function put(screen) {
    const width = Math.round(screen.width * WIDTH), height = Math.round(screen.height * HEIGHT);
    place = { x: screen.x + Math.round((screen.width - width) / 2), y: 0, width: width, height: height };
    edge = screen.y;
    move(edge - height);
}

function show() {
    wanted = true;
    if (!panel) {
        callDBus("org.freedesktop.systemd1", "/org/freedesktop/systemd1", "org.freedesktop.systemd1.Manager",
                 "StartUnit", ID + ".service", "replace");
        return;
    }
    before = workspace.activeWindow;
    const screen = area();
    if (panel.minimized) {
        panel.minimized = false;
        put(screen);
    }
    workspace.activeWindow = panel;
    slideTo(edge, () => {});
}

function hide() {
    wanted = false;
    const target = before;
    slideTo(edge - place.height, () => {
        const focused = workspace.activeWindow === panel;
        panel.minimized = true;
        if (focused && target && !target.deleted && !target.minimized) {
            workspace.activeWindow = target;
        }
    });
}

function toggle() {
    if (panel && wanted && workspace.activeWindow === panel) {
        hide();
    } else {
        show();
    }
}

function adopt(window) {
    if (panel || window.desktopFileName !== ID) {
        return;
    }
    panel = window;
    window.noBorder = true;
    window.keepAbove = true;
    window.onAllDesktops = true;
    window.skipTaskbar = true;
    window.skipPager = true;
    window.skipSwitcher = true;
    put(area());    // now, so that it has redrawn by the time it is shown
    window.minimized = true;
    if (wanted) {
        show();
    }
}

workspace.windowAdded.connect(adopt);
workspace.windowRemoved.connect(window => {
    if (window === before) {
        before = null;
    }
    if (window === panel) {
        timer.stop();
        panel = null;
        wanted = false;
    }
});
workspace.windowList().forEach(adopt);

registerShortcut(ID, "Show or Hide the Agent", "Meta+Ctrl+Shift+A", toggle);
