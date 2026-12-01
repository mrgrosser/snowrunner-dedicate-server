# SnowRunner development desktop automation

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

These garage results exercise visible fallback controls. In both the original windowed center yard and the reloaded borderless yard, focused Escape and M left the yard open. The garage buttons are absent in that driving view. Windows OSK was installed. The user stopped managed Computer Use during its launch, before any OSK key delivery could be tested. The driver stops when a required control cannot be read. On a second visit to the garage screen, the managed operator inspected the screenshot and clicked Menu after OCR failed to read its dim lettering. The helper now additionally enlarges and recognizes the footer region.

During the package comparison the first experimental contract PAK produced four blank cards on two Load Game entries. After restoring the original PAK and relaunching through Steam Library Play, all four cards populated, including the named slot 3, and the yard loaded. A card is never selected based on its column alone.

The Node suite exercises guards using synthetic captures. Live acceptance requires seeing the resulting game screen for every transition. See [input methods](../../docs/game-input-methods.md) for the Windows input investigation.
