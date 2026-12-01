import assert from "node:assert/strict";
import { test } from "node:test";
import { classify, GameAutomation } from "./automation.mjs";

function page(labels) {
    return { width: 1280, height: 720, lines: labels.map(([text, x, y]) => ({
        text, words: [{ text, x, y, w: 84, h: 18 }]
    })) };
}

const menu = page([["New Game", 160, 300], ["Load Game", 160, 400], ["Start Co-op", 160, 500]]);
const picker = page([["List of Saved Games", 10, 44], ["Slot 2", 386, 190], ["Slot 3", 655, 190],
    ["Black River", 420, 350], ["mod_level_sr_center_yard", 674, 350]]);
const blocked = page([["WARNING", 500, 300], ["Previous game will be lost.", 370, 450],
    ["Accept", 500, 490], ["Refuse", 640, 490]]);
const yard = page([["Create", 1020, 60], ["Free Camera", 1020, 186], ["Mod manager", 1020, 320]]);
function fixture(screens) {
    const win = { app: "process:D:\\SteamLibrary\\SnowRunner\\Sources\\Bin\\SnowRunner.exe", id: 12, title: "SnowRunner ::" };
    let position = 0, seq = 0;
    const actions = [];
    const sky = {
        list_windows: async () => [win], get_window: async () => win, activate_window: async () => {},
        get_window_state: async () => ({ window: win, accessibility: { focused_element: "0 window SnowRunner ::" },
            screenshots: [{ id: String(++seq), width: 1280, height: 720, test: screens[position] }] }),
        click: async event => { actions.push(event); position++; },
        press_key: async event => { actions.push(event); position++; }
    };
    return { ctl: new GameAutomation(sky, shot => shot.test, () => true), actions };
}
test("confirmations require their exact gameplay purpose", () => {
    assert.equal(classify(blocked), "blocked");
    assert.equal(classify(page([["WARNING", 0, 0], ["Accept Refuse", 0, 20]])), "unknown");
    assert.equal(classify(page([["WARNING", 0, 0], ["Do you wish to return to Main Menu?", 0, 20],
        ["Accept Refuse", 0, 40]])), "confirmMain");
    assert.equal(classify(page([["Press Enter", 0, 0]])), "unknown");
    assert.equal(classify(page([["SNOW RUNNER", 0, 0], ["SHOWRUNNER", 0, 0], ["Press", 0, 20]])), "title");
    for (const question of ["Do you wish to exit and discard this campaign?",
        "Do you wish to return to Main Menu and reset the profile?"]) {
        assert.equal(classify(page([["Warning", 0, 0], [question, 0, 20],
            ["Accept Refuse", 0, 40]])), "unknown");
    }
    assert.equal(classify(page([["Warning", 0, 0], ["Do you wish to return to Main Menu?", 0, 20],
        ["Do you wish to return to Main Menu and reset the profile?", 0, 20], ["Accept Refuse", 0, 40]])), "unknown");
});
test("an existing yard can only be selected after the Load Game route", async () => {
    const isolated = fixture([picker]);
    const state = await isolated.ctl.connect();
    await assert.rejects(isolated.ctl.step("loadYard", state.id), /provenance/);
    assert.equal(isolated.actions.length, 0);
    const { ctl, actions } = fixture([menu, picker, yard]);
    const start = await ctl.connect();
    const slots = await ctl.step("loadGame", start.id);
    assert.equal(slots.verified, true);
    const loaded = await ctl.step("loadYard", slots.id);
    assert.equal(loaded.verified, true);
    assert.equal(actions[1].x, 716);
});
test("changed screenshots and overwrite screens cannot supply input", async () => {
    const { ctl, actions } = fixture([blocked]);
    const state = await ctl.connect();
    await assert.rejects(ctl.step("acceptReturn", state.id));
    await assert.rejects(ctl.step("loadGame", "stale"));
    assert.deepEqual(actions, []);
});
test("parking HUD without a verified alternative cannot cause repeated Escape", async () => {
    const { ctl, actions } = fixture([yard, yard]);
    const start = await ctl.connect();
    const still = await ctl.step("pause", start.id);
    assert.equal(still.verified, false);
    await assert.rejects(ctl.step("pause", still.id), /one visible control/);
    assert.equal(actions.length, 1);
});

test("the Summer Proving Grounds route only follows its named game menus", async () => {
    const entry = page([["New Game", 30, 20], ["Start Co-op", 30, 40], ["Load Game", 30, 60],
        ["Mod Browser", 30, 80]]);
    const browser = page([["Mod Browser", 20, 30], ["More", 960, 630]]);
    const options = page([["More Options", 490, 245], ["Select Map", 490, 285], ["Clean All Up", 490, 325]]);
    const maps = page([["Summer Proving Grounds", 600, 285], ["Winter Proving Grounds", 600, 325]]);
    const {ctl, actions} = fixture([entry, browser, options, maps, yard]);
    let screen = await ctl.connect();
    for (const action of ["openModBrowser", "moreModOptions", "selectProvingGrounds", "loadSummer"]) {
        screen = await ctl.step(action, screen.id);
        assert.equal(screen.verified, true, action);
    }
    assert.equal(screen.state, "yard");
    assert.equal(actions.length, 4);
    const auth = fixture([entry, page([["Authentication", 30, 30], ["Mod Browser", 30, 70], ["More", 30, 100]])]);
    const at = await auth.ctl.connect();
    const prompt = await auth.ctl.step("openModBrowser", at.id);
    assert.equal(prompt.state, "blocked");
    await assert.rejects(auth.ctl.step("moreModOptions", prompt.id));
    assert.equal(auth.actions.length, 1);
});

test("a card can be selected when OCR misses the other neighbour's header", async () => {
    const cropped = page([["List of Saved Games", 50, 30], ["Slot 1", 117, 190], ["Slot 2", 386, 190],
        ["Black River", 154, 350], ["Black River", 420, 350]]);
    const { ctl, actions } = fixture([menu, cropped, page([["LOADING", 10, 10]])]);
    const start = await ctl.connect();
    const slots = await ctl.step("loadGame", start.id);
    const campaign = await ctl.step("loadCampaign", slots.id);
    assert.equal(campaign.state, "loading");
    assert.equal(actions[1].x, 462);
    assert.ok(actions[1].y > 368);
});

test("borderless close sends one ordinary window-close chord and checks disappearance", async () => {
    const { ctl, actions } = fixture([yard]);
    const state = await ctl.connect();
    let open = true;
    const list = ctl.sky.list_windows;
    ctl.sky.list_windows = async () => open ? list() : [];
    ctl.sky.press_key = async event => { actions.push(event); open = false; };
    const result = await ctl.step('closeGame', state.id);
    assert.equal(result.verified, true);
    assert.equal(result.state, 'closed');
    assert.deepEqual(actions.map(action => action.key), ['Alt+F4']);
});

test("Steam requires the game banner in the detail pane even when the sidebar lists SnowRunner", async () => {
    const { ctl, actions } = fixture([page([["LIBRARY", 150, 30], ["CLOUD STATUS", 550, 380],
        ["SnowRunner", 90, 390], ["PLAY", 375, 380]])]);
    ctl.sky.list_windows = async () => [{ id:24, app:"C:\\Program Files (x86)\\Steam\\bin\\cef\\cef.win64\\steamwebhelper.exe", title:"Steam" }];
    await assert.rejects(ctl.observeLibrary(), /banner/);
    assert.equal(actions.length, 0);
});

test("a managed stop during Steam launch propagates without retry", async () => {
    const { ctl } = fixture([]);
    let enumerations = 0;
    ctl.sky.list_windows = async () => { enumerations++; return []; };
    ctl.sky.launch_app = async () => { throw new Error('Computer Use was stopped.'); };
    await assert.rejects(ctl.launch(), /was stopped/);
    assert.equal(enumerations, 1);
});
