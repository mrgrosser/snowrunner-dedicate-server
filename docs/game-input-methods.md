# Windows input on the development PC

## Live observations

On Steam build 26218478, the managed computer-use input backend could select SnowRunner menu items with a mouse. In the driving view, an Escape tap and an M tap sometimes left the same view on screen. Clicking the game and checking its focus first reproduced the failure. Changing a screenshot alone can also be misleading because the HUD, cursor and scenery can change while the same menu stays open. The toolkit therefore checks the destination screen for each transition.

The retail window and its input helper both ran in the same interactive Windows session at medium integrity (RID 0x2000). Run `python tools/game_automation/input_environment.py` to repeat the query. The toolkit checks the executable and title returned by the managed window inventory, compares the selected window ID with the real foreground HWND and rechecks the visible control immediately before input. Both positive and negative HWND comparisons were verified on the development PC. Windows can restrict foreground activation even when both applications run with equal privileges. [Windows foreground activation](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setforegroundwindow)

The retail client's UI Automation tree exposed ordinary title-bar controls. The game rendered its own menus inside the window. The toolkit uses Windows OCR on managed screenshots for those controls. The editor's native confirmation dialogs do expose named buttons. Testing covered both the original windowed client and a borderless client selected through the Video settings. The live outcome for each transition belongs in the toolkit acceptance results.

## Input mechanisms evaluated

| Mechanism | Evidence and applicability |
|---|---|
| Windows SendInput | The managed backend uses this API. A successful call means Windows inserted the reported number of input events. The game must still handle them. Integrity restrictions apply. [Microsoft SendInput reference](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendinput) |
| Scan codes and key release | Windows supports physical scan-code events and a distinct key-up flag. A controlled dwell could distinguish a missed short tap from an unrecognized binding. The managed key API accepts a complete chord and exposes no hold-duration setting. The actual duration and the game's polling behavior remain unmeasured. [Microsoft KEYBDINPUT reference](https://learn.microsoft.com/en-us/windows/win32/api/winuser/ns-winuser-keybdinput) |
| AutoHotkey v2 | Its event-send mode supports a configurable press duration. The default input-send mode handles timing differently. This was a source evaluation. The live toolkit keeps input on the managed backend. [AutoHotkey v2 timing documentation](https://github.com/AutoHotkey/AutoHotkeyDocs/blob/v2/docs/lib/SetKeyDelay.htm) |
| PyDirectInput | The library wraps Windows SendInput and supplies scan codes and separate key-down and key-up calls. Its implementation would allow a timing comparison in a harness that exposes those controls. This was a source evaluation. [PyDirectInput implementation](https://github.com/learncodebygaming/pydirectinput/blob/master/pydirectinput/__init__.py) |
| Steam launch and shutdown | The installed Steam launch entry produced a new retail window even when the launcher call reported a timeout. Relaunch checks for a unique retail window first. The title-bar close action was exercised through UI Automation. The route checks whether the game closed or displayed a prompt. |

The managed backend retains target selection, confirmation review and screenshot verification for live actions. The OCR and foreground helper only reads the supplied image or queries the foreground window. A physical key working after a failed automated tap is evidence about that interaction. It does not establish whether SnowRunner polled between the tap's press and release events.

### Key timing calibration

The optional development window in `tools/game_automation/InputCalibration.cs` accepts Escape, M and Enter through its own focused Windows message handler. It displays each monitored key's scan code, extended-key flag and down-to-up message timestamp difference. It clears incomplete pairs on focus loss and closes after 60 seconds. The window uses no hooks or input drivers.

Build with the installed .NET Framework 4 compiler using `/target:winexe /r:System.Windows.Forms.dll /r:System.Drawing.dll` and a local output path. Running the compiled helper with `--self-test` passed a constructed decoder case covering a repeated M and a 66 ms down/up pair. During the live attempt the managed launch/selection/observation call was interrupted before it returned a window. Zero keypresses were sent. Actual managed key duration and scan codes remain unmeasured.
