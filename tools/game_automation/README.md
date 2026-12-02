# SnowRunner development desktop automation

### One-use stock CK1500 placement

The Summer Proving Grounds experiment uses the stock catalog and a calibrated preview on the development machine. The game, camera, original truck positions and preview must match the calibration before the Add action can run. The private preview image stays on that machine. This gate is opt-in and has no background listener.

With the CK1500 preview staged, the managed desktop operator calls `prepare(directory, gamePid)` in `proving_add.mjs`. Run the following command with the ignored trial directory and the lab VM's pinned identity files.

```text
python deployment/deliver_stock_spawn.py <user@lab-vm> <identity-file> <known-hosts-file> <trial-directory>
```

This commits the fixed placement intent in the separate Docker world `pg_spawn_trial`. Delivery uses the authenticated SSH session to the lab VM. Pass the SHA-256 digest printed by that command to the managed driver's `consume` function. The receiver compares the digest, grant lifetime, challenge, process, active map, player and stock preview, claims the grant locally, and clicks Add once. A lost click acknowledgement requires a fresh scene survey. Each successful creation still needs independent game-side readback. This experiment requires a prepared catalog on the development desktop.

This toolkit drives the licensed game on the Windows development desktop. The caller supplies its managed Computer Use `sky` object. The JS driver never generates desktop-wide input. The helper accepts screenshot bytes on stdin and checks foreground ownership when invoked with `--foreground`.

Build the helper from a normal terminal with the Windows 10 SDK and .NET Framework installed.

```powershell
python tools/game_automation/build_ocr.py
node --test tools/game_automation/*.test.mjs
```

In the managed Node REPL, import `GameAutomation` from `automation.mjs` using its local file URL. Pass the `sky` instance supplied by the Computer Use integration. An action requires the ID returned by a recent observation. Inspect each resulting screenshot and check the reported state before continuing. The following example assumes the game is at its main menu.

```js
const game = new GameAutomation(sky);
const main = await game.connect();
const picker = await game.step('loadGame', main.id);
if (picker.verified && picker.state === 'slots') {
    const selected = await game.step('loadYard', picker.id);
    console.log(selected.state, selected.verified);
}
```

`launch()` starts the installed Steam title or connects to its existing window. `observe()` captures a fresh screenshot, checks foreground focus and reports recognized labels. `waitFor(['garage', 'yard'], 30000)` observes through loading without issuing input. The driver also supports `pause`, `resume`, `openMap`, `closeMap`, `returnToMain`, `acceptReturn`, `leavePicker`, `loadCampaign`, `exit` and `acceptExit`. The disposable Black River campaign is slot 2 on this development machine. The custom center yard is slot 3. Each is selectable only through an observed Load Game transition and a matching visible card. Reconnect clears picker provenance.

The driver rechecks the foreground process, window, screenshot state and control coordinates before each input. An unchanged state can receive at most one verified retry, including a visible alternative control where available. Protected dialogs and ambiguous screens stop the route. A managed window close can be requested through `closeWindow(id)` on recognized screens with an actual accessibility title-bar Close button. Windowed and borderless modes can expose different controls.

The managed observation includes the window screenshot. `game.current.shot` holds its dimensions, capture ID and in-memory PNG. Use that fresh observation for visual verification. Raw game captures stay outside version control.

`closeGame` sends the normal Windows Alt+F4 window-close chord to the verified game and waits for the window to disappear or a recognized game prompt to appear. This worked in the running borderless test yard and save picker. Steam Library Play also relaunches the game when the managed Steam launch URI times out. Check the destination screen and the installed game title before selecting Play.

## Live results

On the development desktop, the game accepted title-bar close, Steam launch, title-screen Return, and clicks on the in-game Tools, Garage, Mod Manager and Video settings. The following transitions were exercised in the retail client in borderless mode at 1920 × 1080. All input came from the managed desktop backend.

| Requested action | Observed result |
|---|---|
| Open pause | Escape left the CK1500 in the Black River garage. Clicking the visible Menu control opened the pause menu. |
| Close pause | Continue returned to the same CK1500 garage. |
| Open map | M left the garage visible. Clicking Local Map opened the Black River map with the truck and garage entrance indicated. |
| Close map | M left the map visible. The driver detected and rejected a stale Close location before sending a click. A fresh observation and Close click returned to the garage. |
| Load the disposable campaign | Load Game opened the picker. The first slot 2 click highlighted Black River, the second entered the loading screen, and the game reached the CK1500 garage. |
| Handle gameplay confirmation | Return to Main Menu showed the specific warning and both choices. The driver recognized the exact question and clicked Accept. |
| Return to main menu | After the transition, the retail menu displayed New Game, Start Co-op, Load Game and Exit Game. |
| Load the custom development map | After a normal Steam launch with the original development PAK, Load Game exposed the named slot 3. Two verified clicks on its card reached the loading screen and then the centered yard. The parked blue CK1500, handbrake and Proving Grounds Tools panel were visible. |

These garage results exercise visible fallback controls. In both the original windowed center yard and the reloaded borderless yard, focused Escape and M left the yard open. The garage buttons are absent in that driving view. During a later check, Windows+Ctrl+O opened the standard On-Screen Keyboard. A managed click on its M transferred foreground to the keyboard and the yard stayed visible. Windows+Ctrl+O closed it. The driver stops when a required control cannot be read. On a second visit to the garage screen, the managed operator inspected the screenshot and clicked Menu after OCR failed to read its dim lettering. The helper now additionally enlarges and recognizes the footer region.

During the package comparison the first experimental contract PAK produced four blank cards on two Load Game entries. After restoring the original PAK and relaunching through Steam Library Play, all four cards populated, including the named slot 3, and the yard loaded. A rebuilt archive retaining stock alignment and the complete experimental objective produced the same blank catalog twice. Keeping its new locators and restoring the original objective payload restored the four cards and the running yard. A card is never selected based on its column alone.

The Node suite exercises guards using synthetic captures. Live acceptance requires seeing the resulting game screen for every transition. See [input methods](../../docs/game-input-methods.md) for the Windows input investigation.

The stock Summer map has a separate route from the local slot-3 yard. From the main menu the actions are `openModBrowser`, `moreModOptions`, `selectProvingGrounds` and `loadSummer`. They follow visible labels and stop on authentication. After selecting Summer, wait for the yard and verify the Tools panel. This route has a synthetic regression test. The live acceptance entry above used slot 3. [Saber’s instructions for opening the Proving Ground](https://expeditions-guides.saber.games/truck_modding/getting_started/sample_mod_by_the_game/opening_the_proving_ground/)

In a further outdoor test the managed backend opened Windows On-Screen Keyboard. Clicking M transferred foreground to that keyboard and the yard stayed visible. The locator-only yard subsequently loaded through the normal slot-3 route.

## Entering a server-assigned test map

The managed development desktop can load the existing disposable Black River campaign when the installed native client reports a matching authenticated assignment. The lab operator authorizes a specific copy of slot 2 by verifying its current campaign hash, registered disposable-slot record, Black River map and enrolled certificate. Keep the resulting permit outside Git. Recheck the saved campaign after ordinary play, since SnowRunner can autosave it.

From the managed desktop runtime, pass the authenticated client profile directory and private permit path to `localEntryPermit(profile, permitFile)`, then run `enterAssignedCampaign(game, permit)`. The driver verifies title or main menu, ordinary Load Game provenance, the visible slot card, foreground process and current grant before selecting it. Completion requires a playable screen and a fresh matching map receipt. The helper only reads the selected campaign.

In the 0.2.5 retail test the program followed the title, main menu and slot picker into Black River. The same process reported the assigned map, the managed capture showed the parked pickup, and the standalone server independently observed the player's map. This exercises ordinary local campaign loading. Shared simulation and the effect of server commands on a live truck have separate acceptance tests. The managed desktop driver is development tooling. The generic client ZIP supplies the native receipt fields.

The 0.2.6 combined trial started with a normal Steam launch. The extension's title-screen picker initially showed North Port, Alaska for the connected world. The operator selected the other world, Black River, and clicked Join world. Its new authenticated assignment appeared while the title screen was still open. After the picker closed, one call to the managed driver selected the authorized campaign and verified arrival in the Black River garage. The retail process stayed the same across both world assignments. The screenshot showed an empty garage bay, Truck Storage and Local Map. No vehicle was deployed in this trial.
