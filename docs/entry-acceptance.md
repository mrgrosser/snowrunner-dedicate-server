# Evening acceptance

## Choose the trial before changing either PC

Use the stock trial first when both licensed Steam accounts are available. It requires one invitation acceptance and no driving. Keep both player identities and any screenshots or logs containing them private.

Before the stock run the operator records client hashes and verifies that the retail guest is running without a project ASI or proxy loaded. A previously installed extension requires a closed-game rollback or the established reversible stock-control procedure. Check the running game again after launch.

1. Confirm a normal retail private invitation loads the reference host's world. The guest must actually see the host's map.
2. Close the development host's retail game and run the [independent lobby command](steam-lobby-experiments.md#two-pc-test-with-the-docker-endpoint). On the otherwise idle 0.2.4 lab, record `python3 deployment/verify_native_lab.py --traffic` before the invitation and after the guest accepts.
3. Record the guest's visible result, the guest's presence or absence in the host-side membership events, and the change in UDP counters within one container boot. If retail stays at its menu or displays the join warning, end this trial there. A recognized Steam lobby and a received UDP packet each provide only platform or transport evidence.

## Test the install-once world selector

The candidate has its own Docker project, volumes, certificate and UDP/HTTPS ports. Its initial `native_lab` assignment is North Port, Alaska. Selecting `black_river` assigns Black River, Michigan. The stable 0.2.4 lab uses a different certificate and its own world database.

The candidate portal's authenticated generic ZIP is version 0.2.6 with SHA-256 `ac204e2dde790eb7ef0282972365e5d7a8f83b771d0173187ac2acc87ecb6edf`. The separately prepared private evening kit contains identical package files plus its own enrollment and candidate certificate. Keep it private. The production and stable lab portals still serve their original packages.

**Operator preparation.** Run `python3 deployment/verify_entry_lab.py` from the candidate worktree. It uses a temporary participant and two configured worlds, performs the title-only switch, checks the old credentials are stale, and revokes the test enrollment. Save the gaming PC's previous client files and private connection configuration locally before using candidate Setup. Retain its current production kit and certificate. Use a distinct candidate enrollment for each player and transfer any enrolled kit privately.

**Player action.** With the game closed, extract the candidate kit and run **Setup.cmd** once. Choose **Y** for normal Steam connection. Launch from Steam. At the title screen focus the game, press **Ctrl+Shift+F9**, select **black_river** and choose **Join world**. The operator verifies the assignment on Docker while the game still reports its title scene.

**Map entry.** On the development PC the operator can use the guarded menu driver with the current permit for its disposable Black River slot. It rechecks the player, world, certificate, map, slot and campaign digest. On a gaming PC with only the generic package, use SnowRunner's Load Game menu and an already designated test campaign. An absent or ambiguous slot ends the test for that PC. Never use an occupied personal campaign as a substitute. The game's own autosave can update the disposable campaign.

**Stop condition.** Verify the post-load map and the visible scene on each PC. Look for a separate, identifiable remote truck before asking anyone to drive. If no such truck appears, record that result and stop. When a supported remote actor is available, keep the local truck parked, move the remote truck approximately one metre, measure both vehicles after settling, and check removal on disconnect.

## Rollback

Close SnowRunner normally. The operator restores the pretest player configuration, certificate, opt-in setting and recorded client binaries, and checks them against their pretest hashes. Keep newer campaign saves under their original ownership. Revoke the temporary candidate enrollment. To withdraw only the candidate, use `sh deployment/native-lab.sh --candidate stop` from its worktree. The 0.2.4 lab and 0.2.1 production continue on their own containers and volumes.
