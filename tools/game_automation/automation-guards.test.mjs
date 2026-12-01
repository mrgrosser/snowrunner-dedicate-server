import assert from "node:assert/strict";
import { test } from "node:test";
import { classify, GameAutomation } from "./automation.mjs";

function page(...labels) {
    return {
        width: 1280, height: 720,
        lines: labels.map((text, i) => ({
            text, words: [{ text, x: 100, y: 80 + i * 36, w: 120, h: 20 }]
        }))
    };
}

const mainLabels = ["New Game", "Load Game", "Start Co-op"];
const yard = page("Create", "Free Camera", "Mod manager", "Menu");

function harness(start = yard) {
    const win = { app: "process:D:\\SnowRunner\\Sources\\Bin\\SnowRunner.exe",
        id: 48, title: "SnowRunner ::" };
    const live = { windows: [win], page: start, focus: "0 window SnowRunner ::", foreground: true };
    const actions = [];
    let sequence = 0;
    const sky = {
        list_windows: async () => live.windows,
        get_window: async () => win,
        activate_window: async () => {},
        get_window_state: async () => ({
            window: win,
            accessibility: { focused_element: live.focus, tree: "  8 button Close" },
            screenshots: [{ id: String(++sequence), width: 1280, height: 720, test: live.page }]
        }),
        click: async event => { actions.push(["click", event]); live.afterClick?.(); },
        press_key: async event => { actions.push(["key", event]); }
    };
    return { live, win, actions, ctl: new GameAutomation(sky, shot => shot.test, () => live.foreground) };
}

test("security and sign-in overlays take precedence over visible menu labels", () => {
    for (const overlay of ["User Account Control", "Sign in", "License Agreement", "On-Screen Keyboard"]) {
        assert.equal(classify(page(...mainLabels, overlay)), "blocked", overlay);
    }
});

test("a superseded or aged observation cannot send a pause input", async () => {
    const { ctl, actions } = harness();
    const original = await ctl.connect();
    const fresh = await ctl.observe();
    await assert.rejects(ctl.step("pause", original.id));
    ctl.current.observedAt -= 31000;
    await assert.rejects(ctl.step("pause", fresh.id));
    assert.deepEqual(actions, []);
});

test("focus lost between observation and input is detected", async () => {
    const { ctl, actions, live } = harness();
    const start = await ctl.connect();
    live.foreground = false;
    live.focus = "1 window Editor";
    await assert.rejects(ctl.step("pause", start.id));
    assert.deepEqual(actions, []);
});

test("an apparently focused game element cannot override actual foreground ownership", async () => {
    const { ctl, actions, live } = harness();
    const start = await ctl.connect();
    live.foreground = false;
    await assert.rejects(ctl.step("pause", start.id));
    assert.deepEqual(actions, []);
});

test("a modal appearing after observation cancels the underlying menu action", async () => {
    const { ctl, actions, live } = harness(page(...mainLabels));
    const start = await ctl.connect();
    live.page = page(...mainLabels, "Warning", "Previous game will be lost", "Accept", "Refuse");
    await assert.rejects(ctl.step("loadGame", start.id));
    assert.deepEqual(actions, []);
});

test("window title alone never authorizes targeting the map editor", async () => {
    const { ctl, actions, live, win } = harness();
    live.windows = [{ ...win, app: "process:D:\\SnowRunner\\Sources\\BinEditor\\SnowRunnerEditor.exe" }];
    await assert.rejects(ctl.connect(), /window/i);
    assert.deepEqual(actions, []);
});

test("an occupied slot with the wrong campaign is rejected even after Load Game", async () => {
    const { ctl, actions, live } = harness(page(...mainLabels));
    const slots = page("List of Saved Games", "Slot 2", "Slot 3", "mod_level_sr_center_yard", "Black River");
    const boxes = [[10, 40], [385, 190], [655, 190], [410, 350], [690, 350]];
    for (const [i, [x, y]] of boxes.entries()) {
        Object.assign(slots.lines[i].words[0], { x, y, w: 80 });
    }
    const main = await ctl.connect();
    live.afterClick = () => { live.page = slots; };
    const picker = await ctl.step("loadGame", main.id);
    assert.equal(picker.verified, true);
    await assert.rejects(ctl.step("loadYard", picker.id));
    assert.deepEqual(actions.map(([method]) => method), ["click"]);
});

test("a replacement game window cannot receive a key intended for the old window", async () => {
    const { ctl, actions, live, win } = harness();
    const start = await ctl.connect();
    live.windows = [{ ...win, id: 49 }];
    await assert.rejects(ctl.step("pause", start.id), /window/i);
    assert.deepEqual(actions, []);
});

test("two failed attempts exhaust the pause route even when fallback is visible", async () => {
    const { ctl, actions } = harness();
    const start = await ctl.connect();
    const first = await ctl.step("pause", start.id);
    const second = await ctl.step("pause", first.id);
    assert.equal(first.verified, false);
    assert.equal(second.verified, false);
    await assert.rejects(ctl.step("pause", second.id), /retry limit/i);
    assert.deepEqual(actions.map(([method]) => method), ["key", "click"]);
});
