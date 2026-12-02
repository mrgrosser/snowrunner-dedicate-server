import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { homedir } from "node:os";
import { basename, dirname, join } from "node:path";

const blackRiver = "level_us_01_01";
const titleMap = /^level_main_menu(?:_[a-z0-9]+)*$/;
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

function requireValue(value, message) {
    if (!value) throw new Error(message);
}

// This permit authorizes selecting an existing development save through Load Game.
// It does not change the save, the campaign ownership ledger, or a server checkpoint.
export function localEntryPermit(profile, permitFile) {
    const permit = JSON.parse(readFileSync(permitFile, "utf8"));
    requireValue(permit.slot === 2 && permit.level === blackRiver &&
        typeof permit.world === "string" && /^[a-z0-9_-]{1,32}$/.test(permit.world) &&
        typeof permit.player === "string" && /^[a-z0-9_-]{1,32}$/.test(permit.player),
        "No authorized development campaign for this assignment.");
    return {
        permit,
        verifySave() {
            requireValue(hash(readFileSync(join(profile, "host.pem"))) === permit.serverCertificateSha256,
                "Enrolled server certificate changed.");
            const registration = readFileSync(join(profile, "disposable.json"));
            requireValue(hash(registration) === permit.sourceRegistrationSha256, "Disposable slot registration changed.");
            const { remote, slot } = JSON.parse(registration);
            requireValue(slot === permit.slot && basename(remote) === "remote" &&
                basename(dirname(remote)) === "1465360", "Unexpected development slot or Steam directory.");
            const file = "CompleteSave" + (slot - 1);
            const raw = readFileSync(join(remote, file + ".cfg"));
            requireValue(hash(raw) === permit.campaignSha256, "Campaign changed since entry was authorized.");
            const save = JSON.parse(raw.toString("utf8").replace(/\0+$/, ""));
            requireValue(save[file]?.SslValue?.lastLoadedLevel === permit.level, "Saved campaign belongs to another map.");
        },
        receipt() { return JSON.parse(readFileSync(join(profile, "native-state.json"), "utf8")); },
        gamePid(window) {
            const helper = join(homedir(), "AppData", "Local", "Temp", "SnowRunnerGameAutomation", "MenuOcr.exe");
            const run = spawnSync(helper, ["--game-pid", String(window.id)], {
                encoding: "utf8", windowsHide: true, timeout: 3000
            });
            return run.status === 0 ? Number(run.stdout.trim()) : 0;
        }
    };
}

export async function enterAssignedCampaign(game, context, { arrivalTimeout = 60000 } = {}) {
    requireValue(Number.isInteger(arrivalTimeout) && arrivalTimeout > 0 && arrivalTimeout <= 120000,
        "Arrival timeout must be bounded.");
    context.verifySave();
    let grant, pid;
    const actions = [];
    const validate = (window, beforeInput) => {
        const received = context.receipt();
        const age = Date.now() - received.captured_at_ms;
        requireValue(received.authenticated === true && Number.isSafeInteger(received.captured_at_ms) &&
            age >= 0 && age <= 3000 && received.world === context.permit.world &&
            received.player === context.permit.player && received.assigned_level === context.permit.level &&
            typeof received.entry_session === "string" && /^[a-f0-9]{32}$/.test(received.entry_session),
            "A fresh authenticated assignment matching the authorized world, player and map is required.");
        requireValue(Number.isSafeInteger(received.game_pid) && received.game_pid > 0 &&
            context.gamePid(window) === received.game_pid, "Assignment belongs to another process or focus changed.");
        if (grant === undefined) {
            grant = received.entry_session;
            pid = received.game_pid;
        }
        requireValue(grant === received.entry_session && received.game_pid === pid, "Session changed during entry.");
        if (beforeInput) {
            requireValue(titleMap.test(received.level), "The game already left its title map.");
            context.verifySave();
        }
        return received;
    };

    let page = await game.connect();
    if (page.state === "unknown" || page.state === "loading") page = await game.waitFor(["title", "main"], 20000);
    requireValue(page.focused && ["title","main"].includes(page.state), "Start at the game title or main menu.");
    const take = async (action, expected) => {
        for (let n = 0; n < 2; n++) {
            validate(game.current.window, true);
            const source = page.state;
            page = await game.step(action, page.id, window => validate(window, true));
            if (page.state === "unknown")
                page = await game.waitFor([...expected, source], 5000);
            actions.push({action, source, destination:page.state});
            if (expected.includes(page.state)) return;
            if (page.state !== source || !page.focused) break;
        }
        throw new Error("Game did not complete its verified " + action + " transition.");
    };
    if (page.state === "title") await take("start", ["main"]);
    await take("loadGame", ["slots"]);
    await take("loadCampaign", ["loading","driving","garage"]);
    const deadline = Date.now() + arrivalTimeout;
    do {
        const status = context.receipt();
        if (status.authenticated !== true) {
            requireValue(status.game_pid === pid && context.gamePid(game.current.window) === pid,
                "Game process changed during loading.");
            await sleep(250);
            continue;
        }
        const received = validate(game.current.window, false);
        if (received.level === context.permit.level) {
            const arrived = await game.waitFor(["garage","driving"], Math.max(0, deadline-Date.now()));
            requireValue(arrived.focused && ["garage","driving"].includes(arrived.state),
                "Server map matched but the playable screen was not verified.");
            requireValue(validate(game.current.window, false).level === context.permit.level,
                "Reported map changed before the playable screen appeared.");
            return { world:received.world, level:received.level, slot:context.permit.slot, pid,
                playableScreen:arrived.state, actions };
        }
        requireValue(titleMap.test(received.level) || received.level === "", "Game entered an unexpected map.");
        await sleep(250);
    } while (Date.now() < deadline);
    throw new Error("The authenticated client did not report arrival on its assigned map.");
}
