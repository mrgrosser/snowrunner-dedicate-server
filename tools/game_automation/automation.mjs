import { spawnSync } from "node:child_process";
import { homedir } from "node:os";
import { join } from "node:path";

const APP = "steam://rungameid/1465360";
const GAME = /[\\/]SnowRunner[\\/]Sources[\\/]Bin[\\/]SnowRunner\.exe$/i;
const STEAM = /[\\/]Steam[\\/]bin[\\/]cef[\\/]cef\.win(?:64|7)[\\/]steamwebhelper\.exe$/i;
const normalize = value => value.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
const adapter = join(homedir(), "AppData", "Local", "Temp", "SnowRunnerGameAutomation", "MenuOcr.exe");

function nativeForeground(window, steam = false) {
    const r = spawnSync(adapter, [steam ? "--steam-foreground" : "--foreground", String(window.id)],
        { windowsHide: true, timeout: 3000, encoding: "utf8" });
    return r.status === 0 && r.stdout.trim() === "true";
}

function recognize(shot) {
    const image = Buffer.from(shot.url.slice(shot.url.indexOf(",") + 1), "base64");
    const result = spawnSync(adapter, [], {
        input: image, timeout: 15000, maxBuffer: 4 * 1024 * 1024, windowsHide: true
    });
    if (result.error || result.status !== 0) {
        throw new Error(result.error?.message || String(result.stderr) || "Windows OCR failed.");
    }
    return JSON.parse(result.stdout);
}

export function classify(page) {
    const lines = page.lines.map(line => normalize(line.text));
    const has = phrase => lines.some(line => (" " + line + " ").includes(" " + phrase + " "));
    const every = (...phrases) => phrases.every(has);
    const all = lines.join(" ");
    if (has("on screen keyboard")) return "blocked";
    if (/\b(password|authenticat\w*|sign in|log in|login|verification code|licen[cs]e agreement|licen[cs]ing|end user licen[cs]e|terms of service|user account control|security (?:prompt|approval)|permission to|delete save|overwrite|previous game|will be lost)\b/.test(all)) return "blocked";
    if (has("warning") || has("warning i") || has("do you wish")) {
        const questions = lines.filter(line => line.includes("do you wish"));
        if (!questions.length || !every("accept", "refuse")) return "unknown";
        if (questions.every(line => line === "do you wish to return to main menu")) return "confirmMain";
        if (questions.every(line => /^do you wish to exit(?: the game)?$/.test(line))) return "confirmExit";
        return "unknown";
    }
    if (every("summer proving grounds", "winter proving grounds")) return "provingGroundsPicker";
    if (every("more options", "select map")) return "modOptions";
    if (every("mod browser", "more") && !has("new game") && !has("exit game")) return "modBrowser";
    if (every("load game", "start co op", "new game") ||
        every("trials", "mod browser", "credits", "exit game")) return "main";
    if (every("continue", "return to main menu", "settings")) return "pause";
    if (has("list of saved games") && [1, 2, 3, 4].filter(n => has("slot " + n)).length >= 2) return "slots";
    if (every("truck storage", "truck store", "leave garage")) return "garage";
    if (has("trucks trailers") && (has("task giver") || has("buildings"))) return "map";
    if (every("create", "free camera", "mod manager")) return "yard";
    if (has("handbrake") && (has("functions") || has("auto"))) return "driving";
    if (has("loading")) return "loading";
    if (has("press") && (has("snowrunner") || has("snow runner")) &&
        !has("accept") && !has("refuse") && new Set(lines).size <= 5) return "title";
    return "unknown";
}

// Each target is located in this observation's own OCR word boxes. For
// coalesced rows (e.g. "Accept Refuse"), click the matched words only.
function locate(page, phrase, region = () => true) {
    const sought = normalize(phrase);
    const masked = [], full = [];
    for (const row of page.lines) {
        const matches = row.mask ? masked : full;
        const words = row.words.filter(word => region(word, page));
        for (let start = 0; start < words.length; start++) {
            let value = "";
            for (let end = start; end < words.length; end++) {
                value = normalize(value + " " + words[end].text);
                if (value === sought) {
                    const a = words[start], b = words[end];
                    const center = { x: (a.x + b.x + b.w) / 2, y: a.y + a.h / 2 };
                    // Duplicate word detections within a single OCR pass.
                    if (!matches.some(p => Math.hypot(p.x - center.x, p.y - center.y) < 6)) matches.push(center);
                    break;
                }
                if (!sought.startsWith(value)) break;
            }
        }
    }
    const matches = masked.length ? masked : full;
    if (matches.length !== 1) throw new Error("Expected one visible control: " + phrase);
    return matches[0];
}

const routes = {
    start: { from: ["title"], to: ["main"], key: "Return" },
    pause: { from: ["driving", "yard", "garage"], to: ["pause"], key: "Escape", fallback: "Menu" },
    resume: { from: ["pause"], to: ["garage", "yard", "driving"], click: "Continue" },
    openMap: { from: ["driving", "yard", "garage"], to: ["map"], key: "m", fallback: "Local Map" },
    closeMap: { from: ["map"], to: ["driving", "yard", "garage"], key: "m", fallback: "Close" },
    returnToMain: { from: ["pause"], to: ["confirmMain", "main"], click: "Return to Main Menu" },
    acceptReturn: { from: ["confirmMain"], to: ["main", "loading"], click: "Accept" },
    loadGame: { from: ["main"], to: ["slots"], click: "Load Game" },
    leavePicker: { from: ["slots"], to: ["main"], click: "Back" },
    loadCampaign: { from: ["slots"], to: ["loading", "garage", "driving"], slot: 2, title: "Black River" },
    loadYard: { from: ["slots"], to: ["loading", "yard"], slot: 3, title: "mod level sr center yard" },
    closeGame: { from: ["main", "slots", "yard", "garage", "driving", "pause"], to: ["closed", "confirmExit"], key: "Alt+F4" },
    openModBrowser: { from: ["main"], to: ["modBrowser"], click: "Mod Browser" },
    moreModOptions: { from: ["modBrowser"], to: ["modOptions"], click: "More" },
    selectProvingGrounds: { from: ["modOptions"], to: ["provingGroundsPicker"], click: "Select Map" },
    loadSummer: { from: ["provingGroundsPicker"], to: ["loading", "yard"], click: "Summer Proving Grounds" },
    exit: { from: ["pause", "main"], to: ["confirmExit", "closed"], click: "Exit Game" },
    acceptExit: { from: ["confirmExit"], to: ["closed"], click: "Accept" }
};

// The slot picker is shared with New Game. Preserve the preceding Load Game
// transition, and require both the expected slot number and its displayed map.
function slotPoint(page, slot, title) {
    const header = locate(page, "slot " + slot);
    const neighborSlot = slot === 3 || page.lines.some(row => normalize(row.text) === "slot 1") ? slot - 1 : slot + 1;
    const neighbor = locate(page, "slot " + neighborSlot);
    const columnWidth = Math.abs(header.x - neighbor.x);
    if (columnWidth < page.width * 0.12 || columnWidth > page.width * 0.3)
        throw new Error("Unrecognized save picker layout.");
    const titleRegion = word => word.y > header.y && word.x >= header.x - columnWidth * 0.15 &&
        word.x + word.w < header.x + columnWidth * 0.87;
    const point = locate(page, title, titleRegion);
    return { x: point.x, y: point.y + page.height * 0.035 };
}

function libraryPlayPoint(page) {
    if (classify(page) === "blocked") throw new Error("Steam requires review.");
    const menu = page.lines.map(row => normalize(row.text)).join(" ");
    if (!menu.includes("library") || !menu.includes("cloud status")) throw new Error("Steam Library game page required.");
    // The game's own banner is inside the detail pane. A title appearing in
    // the sidebar alone cannot establish which Steam game would launch.
    const banner = page.lines.some(row => {
        const words = row.words.filter(w => w.x > page.width * .2 && w.y > page.height * .12 && w.y < page.height * .5);
        return /^snowrunner$/.test(normalize(words.map(w => w.text).join(" ")).replaceAll(" ", ""));
    });
    if (!banner) throw new Error("SnowRunner game banner not recognized.");
    return locate(page, "Play", w => w.x > page.width * .2 && w.x < page.width * .4 &&
        w.y > page.height * .4 && w.y < page.height * .68);
}

export class GameAutomation {
    constructor(sky, readScreenshot = recognize, foreground = nativeForeground) {
        this.sky = sky;
        this.readScreenshot = readScreenshot;
        this.foreground = foreground;
        this.window = null;
        this.current = null;
        this.pending = null;
        this.loadPicker = false;
        this.library = null;
    }

    async observeLibrary(activate = false) {
        this.library = null;
        const windows = (await this.sky.list_windows()).filter(w => STEAM.test(w.app) && w.title === "Steam");
        if (windows.length !== 1) throw new Error("Unique Steam Library window required.");
        const window = windows[0];
        if (activate) await this.sky.activate_window({window});
        if (!this.foreground(window, true)) throw new Error("Steam Library is not foreground.");
        const capture = await this.sky.get_window_state({window, include_screenshot:true, include_text:false});
        if (capture.screenshots.length !== 1) throw new Error("Unexpected Steam modal.");
        const shot = capture.screenshots[0], page = this.readScreenshot(shot);
        const play = libraryPlayPoint(page);
        this.library = {window, shot, page, play, observedAt:Date.now()};
        return {state:"steamLibrary", id:shot.id};
    }

    async playFromLibrary(id) {
        const old = this.library;
        if (!old || old.shot.id !== id || Date.now()-old.observedAt > 30000 || await this.find())
            throw new Error("Fresh Steam game page and closed retail client required.");
        await this.observeLibrary();
        const fresh = this.library;
        if (old.window.id !== fresh.window.id || Math.hypot(old.play.x-fresh.play.x, old.play.y-fresh.play.y) > 3 ||
            !this.foreground(fresh.window, true)) throw new Error("Steam foreground or Play control changed.");
        this.library = null;
        await this.sky.click({window:fresh.window,screenshotId:fresh.shot.id,
            x:Math.round(fresh.play.x*fresh.shot.width/fresh.page.width),
            y:Math.round(fresh.play.y*fresh.shot.height/fresh.page.height)});
        return this.waitForLaunch();
    }

    async find() {
        const matches = (await this.sky.list_windows()).filter(w => GAME.test(w.app) && /^SnowRunner\s*::/.test(w.title));
        if (matches.length > 1) throw new Error("Multiple retail windows.");
        return matches[0] || null;
    }

    async connect() {
        this.pending = null;
        this.loadPicker = false;
        this.current = null;
        const window = await this.find();
        if (!window) throw new Error("Game window unavailable.");
        this.window = await this.sky.get_window({ id: window.id, app: window.app });
        await this.sky.activate_window({ window: this.window });
        return this.observe();
    }

    async launch() {
        if (await this.find()) return this.connect();
        // The Steam URI is the installed app identifier observed on this PC.
        // Some Sky versions report a timeout while Steam finishes launching.
        let launchError;
        try { await this.sky.launch_app({ app: APP }); }
        catch (error) {
            if (!/time(?:d\s*out|out)/i.test(error.message) || /stop|approval|denied|cancel/i.test(error.message)) throw error;
            launchError = error;
        }
        return this.waitForLaunch(launchError);
    }

    async waitForLaunch(launchError) {
        for (let n = 0; n < 30; n++) {
            if (await this.find()) {
                // A fresh Steam process can expose a placeholder window while
                // Windows is still transferring foreground ownership.
                try { return await this.connect(); }
                catch (error) {
                    if (!/foreground window did not report a process id|game window unavailable/i.test(error.message)) throw error;
                    launchError = error;
                }
            }
            await new Promise(resolve => setTimeout(resolve, 1000));
        }
        throw new Error("Retail window did not appear after Steam launch.", { cause: launchError });
    }

    async observe() {
        this.current = null;
        const window = await this.find();
        if (!window) {
            this.window = null;
            this.loadPicker = false;
            return { state: "closed" };
        }
        if (!this.window || window.id !== this.window.id) throw new Error("Window changed. Reconnect.");
        const capture = await this.sky.get_window_state({ window, include_text: true, include_screenshot: true });
        const shot = capture.screenshots[0];
        if (!shot?.id || capture.screenshots.length !== 1) throw new Error("Ambiguous or unavailable game image.");
        const page = this.readScreenshot(shot);
        const state = classify(page);
        // Game-rendered controls do not require UIA. A nonresponding native
        // provider can leave this field null while HWND and capture are valid.
        const focused = (capture.accessibility == null ||
            /(?:window|pane) SnowRunner\s*::/i.test(capture.accessibility.focused_element || "")) &&
            this.foreground(window);
        const closeButton = capture.accessibility?.tree?.match(/^\s*(\d+) button Close\s*$/m);
        this.current = { shot, window: capture.window, page, state, focused, observedAt: Date.now(),
            closeButton: closeButton ? Number(closeButton[1]) : null };
        if (state !== "slots") this.loadPicker = false;
        if (this.pending?.name === "loadGame" && state === "slots") this.loadPicker = true;
        if (this.pending && routes[this.pending.name].to.includes(state)) this.pending = null;
        return { state, focused, id: shot.id, labels: page.lines.map(row => row.text) };
    }

    // Wait through load screens and fades without generating additional input.
    async waitFor(expected, timeoutMs = 30000) {
        if (!Array.isArray(expected) || !expected.length || !Number.isFinite(timeoutMs) || timeoutMs < 0 || timeoutMs > 120000)
            throw new Error("Supply expected game states and a timeout up to 120 seconds.");
        const deadline = Date.now() + timeoutMs;
        let report;
        do {
            report = await this.observe();
            if (expected.includes(report.state) || report.state === "blocked" || report.state === "closed") return report;
            if (Date.now() < deadline) await new Promise(resolve => setTimeout(resolve, 500));
        } while (Date.now() < deadline);
        return report;
    }

    async preflight(previous) {
        await this.observe();
        const fresh = this.current;
        if (!fresh || fresh.window.id !== previous.window.id ||
            fresh.state !== previous.state || !fresh.focused)
            throw new Error("Foreground or game screen changed. Reobserve.");
        return fresh;
    }

    // Ask the game to close through its ordinary title bar. Never kill the
    // process. A modal or delayed exit is left for inspection.
    async closeWindow(observationId) {
        const current = this.current;
        if (!current || !current.focused || current.shot.id !== observationId ||
            Date.now() - current.observedAt > 30000 || current.closeButton === null ||
            !["main", "yard", "pause", "garage"].includes(current.state))
            throw new Error("Window close requires a fresh known game screen.");
        const fresh = await this.preflight(current);
        if (fresh.closeButton === null || !this.foreground(fresh.window))
            throw new Error("Foreground or title bar changed.");
        this.current = null;
        await this.sky.click({window: fresh.window, element_index: fresh.closeButton});
        for (let n = 0; n < 8; n++) {
            if (!(await this.find())) return this.observe();
            await new Promise(resolve => setTimeout(resolve, 250));
        }
        return this.observe();
    }

    // One action per cell, after inspecting the screenshot and OCR report.
    // Unknown screens and protected dialogs have no outgoing input.
    async step(name, observationId, checkAssignment) {
        const route = routes[name], current = this.current;
        if (!route || !current || Date.now() - current.observedAt > 30000 ||
            !current.focused || current.shot.id !== observationId ||
            !route.from.includes(current.state)) throw new Error("Action does not match current focused screenshot.");
        const still = await this.find();
        if (!still || still.id !== current.window.id) throw new Error("Window changed. Reobserve.");
        if (route.slot && !this.loadPicker) throw new Error("Picker provenance unknown. Load through Load Game.");
        const same = this.pending?.name === name && this.pending?.from === current.state;
        const attempt = same ? this.pending.attempt + 1 : 1;
        if (attempt > 2) throw new Error("Retry limit reached for " + name);
        const clickLabel = route.click || (attempt === 2 && route.fallback);
        if (!route.slot && !clickLabel && attempt === 2) throw new Error("No alternative action validated.");
        const targetPoint = page => {
            if (route.slot) return slotPoint(page, route.slot, route.title);
            if (!clickLabel) return null;
            if (name === "loadGame" && attempt === 2 &&
                !page.lines.some(row => normalize(row.text).includes("load game"))) {
                // The cursor can cover LOAD GAME after the first click focuses
                // its row. Its immediate neighbours bracket only this row.
                const above = locate(page, "Mod Browser"), below = locate(page, "Settings");
                const spacing = (below.y - above.y) / page.height;
                if (spacing < 0.07 || spacing > 0.12) throw new Error("Menu row layout changed.");
                return {x: below.x, y: (above.y + below.y) / 2};
            }
            const pt = locate(page, clickLabel);
            if (name === "loadGame") pt.x += page.width * 0.068;
            return pt;
        };
        const expectedPoint = targetPoint(current.page);
        const fresh = await this.preflight(current);
        const point = targetPoint(fresh.page);
        if (point && Math.hypot(point.x - expectedPoint.x, point.y - expectedPoint.y) > 3)
            throw new Error("Visible control moved. Reobserve.");
        if (checkAssignment) checkAssignment(fresh.window);
        if (!this.foreground(fresh.window)) throw new Error("Foreground changed before input.");
        this.pending = { name, attempt, from: current.state };
        this.current = null;
        if (point) {
            const x = Math.round(point.x * fresh.shot.width / fresh.page.width);
            const y = Math.round(point.y * fresh.shot.height / fresh.page.height);
            await this.sky.click({ window: fresh.window, screenshotId: fresh.shot.id, x, y });
        } else {
            await this.sky.press_key({ window: fresh.window, key: route.key });
        }
        let next;
        try { next = await this.observe(); }
        catch (error) {
            // A graceful exit can destroy the window between enumeration and
            // capture. Only exit routes may resolve that race as success.
            if (!route.to.includes("closed") || !/no screenshot targets found|game window unavailable|window is not a usable app window/i.test(error.message) ||
                await this.find()) throw error;
            next = await this.observe();
        }
        if (name === "closeGame" && next.state === current.state)
            next = await this.waitFor(route.to, 3000);
        const verified = route.to.includes(next.state);
        if (verified) this.pending = null;
        return { ...next, action: name, attempt, verified };
    }
}
