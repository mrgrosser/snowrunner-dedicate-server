# Client 0.3.3 licensed Windows acceptance

The December 4, 2026 trial used the development PC’s licensed Steam copy of SnowRunner, build 26218478. The executable matched the release’s supported binary hash. The candidate Windows ZIP had SHA-256 `7887363ead48e331a9cec1c4cdad2df05c6daeefc388cb09ab51fdeb719afcfd`. The installed 0.3.2 files matched their ownership manifest before the normal installer upgraded them. The three installed 0.3.3 files subsequently matched their manifest.

Before launching, the operator copied all 30 Steam files privately and verified every hash, including the player’s reset controls and video preferences. Steam showed **Up to date**. The operator temporarily disabled per-game Cloud sync and used slot 2 for the trial.

## Ordinary single-player

The installed client selected ordinary mode. With the existing project wrapper still in Steam’s launch options, **Steam Play → Load Game → slot 2** loaded Black River. The player’s Chevrolet appeared beside the cable spools facing the KEEP CLEAR doors, with the driving HUD visible. Windows showed the packaged project extension loaded in the game process. The project connection log and native-state file retained their prelaunch hashes throughout this check.

## Ordinary private co-op

A second Steam Play launch reached **Start Co-op → slot 2 → Create Game**. The operator selected **Private**, left capacity at four, and entered the Black River garage. **Manage Party** showed one crowned host in the garage and three empty seats. Crossplay retained its original disabled setting. Guest admission and driving were outside this host-only trial.

The packaged client refused a mode change while SnowRunner was running. After a normal in-game exit and Steam shutdown, the operator preserved the two changed slot files and four changed account files privately, restored the pretrial originals, and verified all 30 files byte for byte.

## Managed campaign

With the game closed and Steam signed in, the 0.3.3 client switched back to managed play. The operator verified the detached copy against all nine native slot files from the authorized laboratory template. The isolated Docker enrollment accepted the seed at world revision 2 and personal revision 1. With Steam closed and Cloud disabled, the packaged client mounted the approved copy in slot 2. A subsequent attempt to switch to ordinary mode with the campaign mounted was refused. The active record still identified slot 2 and the ordinary-mode marker remained absent.

The operator launched with **Steam Play**. During the main menu, the installed helper reported an authenticated session in the intended laboratory world. **Load Game → slot 2** opened Black River, and the in-game view showed a Chevrolet parked in front of pipes, pallets and traffic cones with the handbrake set. The same scoped session subsequently reported `level_us_01_01`. These are separate observations of authentication and of a playable map. This run used one retail client.

During a timed synthetic Docker driver claim, the stock **Functions → Change Truck** menu showed one other Chevrolet CK1500. Clicking and double-clicking its highlighted marker left the selector open and the local view at the original truck by the pipes. The game displayed neither an entry confirmation nor an ownership refusal. The operator observed no seat transfer or driving. The test leaves native seat exclusivity unresolved.

## Recovery and incompatible inventory

After closing the managed game and Steam, the packaged client captured the trial files in the detached workspace, restored the personal slot and removed its lease. The four monitored account files had changed. The operator preserved their trial versions and restored the verified originals. All 30 local files then matched the pretrial backup byte for byte, including controls and video settings. All 30 Steam cache entries matched their pretrial file hashes. The operator re-enabled per-game Steam Cloud and verified the persisted setting and **Up to date** status in the Library. No conflict dialog appeared.

The operator used the frozen 0.3.3 executable for a separate negative test against the earlier post-sale laboratory enrollment. The client copied the pre-sale slot into a new workspace and projected the canonical progress into that detached copy. A mount request returned exit code 1 and the message `Native inventory template differs; only detached inspection is available`. Steam was running with Cloud enabled as an additional safeguard. After the rejection all 30 personal files and Steam cache hashes still matched. The game was closed, the installed client remained in managed mode with its original Steam launch option, all three 0.3.3 installed file hashes matched, and there was no active lease.
