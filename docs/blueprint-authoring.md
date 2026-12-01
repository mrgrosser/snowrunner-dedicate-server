# Truck blueprint authoring experiment

The centred yard already provides two independently identified trucks. This experiment checks whether a local map mod can supply an actor property to the engine. A valid result for movement still requires the same live replica to respond to a server command while the player stays parked.

## Installed editor and retail data

Static inspection on build 26218478 produced these results.

| Check | Observation |
|---|---|
| Traverse named members, including nested dictionary and array element types, inherited fields, and subclasses in `meta_desc_ssl.ps` | The search reached 154 types from `MapWithZonesDesc` and 303 from `ObjectiveSettings`. Neither declared member graph reached a blueprint. Starting from `PropBlueprints`, the same search reached the transform node through `blueprints`, `BluePrint.nodes` and the `BluePrintNode` subclass. Native and string-based resource bindings fall outside this check. |
| Search every installed `level*.pak` scene script data member | The 69 level archives yielded no literal ASCII transform-node name, blueprint property name, or even the word `blueprint` in `data_for_ssl.bin`. The positive control `chevrolet_ck1500` occurred in 25 maps. Numeric or indirect references remain possible. |
| Compare per-level `*_brands.desc_block` contents | All 69 files were byte-identical, including the transform-node and property labels. Their contents cannot distinguish levels that instantiate a node from levels that only list its type. |
| Inspect editor loading rules | In `editor.pak`, the file `[project]/prebuild/config/loading.cfg` selects a descriptor loader for `.prop`, `.sso`, and `.ssolib`. Packed builds separately exclude loose `.ssl` and `.ssc` sources. Loader selection alone says nothing about which files the local map packer includes or which scene owns the descriptor. |
| Inspect source and packed objective/zone JSON from the two local test yards | None of these files contained a nonempty `ExternalData` example that could demonstrate binding an actor property. |

Saber documents per-map source files under `Media/prebuild`, compiled levels and objective/zone JSON under `Media/levels`, and the testing archive under `Media/Mods`. Its guide describes unit placement, delivery, repair and other objective stages. [Map file paths](https://expeditions-guides.saber.games/map_modding/getting_started/file_paths_and_naming/file_paths/) · [SnowRunner objective stages](https://expeditions-guides.saber.games/map_modding/creating_a_map/objectives/objectives_in_snowrunner/stages/stages_in_snowrunner/)

## Isolated pack test

The local experiment uses a separate map named `level_sr_descriptor_probe`. Its source terrain XML and terrain directory are copies of the centred test yard. Its two truck IDs provide a positive control in the compiled scene. The active yard and its save are independent of this experiment.

1. In each of the **per-map** directories `Media/prebuild/level_sr_descriptor_probe` and `Media/levels/level_sr_descriptor_probe`, create a descriptor and a text control. For location `prebuild` or `levels`, the stem is `sr_descriptor_probe_<location>`. The `.prop` sample is JSON with `SslType` set to `PropBlueprints`, and `SslValue` containing `name` set to that stem and an empty `blueprints` array. Its syntax is a test hypothesis. The `.txt` contains the distinct marker `sr_text_control_<location>`.
2. Open the probe terrain XML in the stock editor and choose **Pack terrain for PC only**. The output archive must be newer than the fixture inputs.
3. Execute `python tools/inspect_descriptor_probe.py "<editor Media directory>"`. The tool reads the local source controls, verifies both truck IDs in the packaged scene, checks every archive name and searches every decompressed member for each marker in UTF-8 and UTF-16LE.

Appearance of a marker would establish literal inclusion or retention. Proving a valid property requires a bound actor instance. Proving dispatch requires an observable effect on the identified live truck.

**Real editor result.** The PC-only pack completed with 23 members and both named trucks in the scene. The editor skipped the same invalid material layout mask in block `0_0` as in the original yard. All four control files remained in their input directories. The output archive was newer than all four. None of their filenames or content markers appeared in the archive. Dropping this sample into either tested map directory failed to deliver an identifiable property to the local package. Whether another registered asset location or an authoring tool can bind the property remains open.

## Existing model and objective bindings

**Static positive control.** In `editor.pak`, three instances in the supplied `ref_ru17_motel_01.xml` reference use the tag `obj`. Resolving the smoke chimney model's `Brand` into the `classes/models` collection in `initial.pak` yields the named subsets `state_start` and `state_end`. Activation of the latter defines a particle effect. The objective schema supplies `ZoneModelBuildingSettings.modelTag` and `stagesProgress` to select a tagged model and its named states. Saber documents this association for objective model animations. [Objective for Farming Area](https://expeditions-guides.saber.games/map_modding/creating_a_map/farming/objective_for_farming_area/)

**Scope of the control.** The editor references contain model placement records in 676 XML files. Their observed attributes were `Brand`, `Tag`, physics freezing and shadow settings. Of 5,003 retail model class XML files, 4,999 parsed as XML fragments. All 154 recorded parent references resolved to a model class in the collection. The three included template libraries were `models`, `plants` and `environment`. None named the blueprint property. The parsed classes defined 165 `OnSubsetActivateEvent` elements with sound or particle effects, and 5,046 `AnimEvent` elements with fade, sound or particle effects. A separate literal check covered the four XML fragment parse failures. No class with either event named a blueprint, actor property or `.prop` resource. These results establish a real model-state association in the shipped data. Applying it to a truck transform still requires an actor-property binding and a game-owned trigger.

### Black River actor check

Static inspection of the installed retail objective cache and Black River scene found exactly one Chevrolet CK1500 delivery target among the deliveries referencing this map: `FARMER_TRUCK_02` at the farm delivery zone. This stage specifies no alternate restart zone. The named truck belongs to the stock objective. Reusing it would couple the test to local mission state and would not identify the remote player's truck. Keep the separately authored replica as the target for the one-metre trial.

## Reproduce the disposable yard restart test

### Stock objective and scene controls

Offline validation on Steam build 26218478 matched two publisher-authored delivery records to their compiled scene objects. In Michigan, the delivery objective names a specific CK1500 and its delivery zone. In the map archive `level_ru_13_01`, a delivery record names one heavy-equipment semitrailer, a delivery zone and an alternate restart zone. Each objective references a single target. The local yard uses the same adjacent length-prefixed model and instance fields for its two CK1500s. Replacing only the replica model in a temporary copy of the scene left its ID intact and caused validation to fail.

Run this read-only check with the installed game directory and the editor's Media directory. It reads the retail cache and compiled scenes locally.

```powershell
python tools/inspect_yard_restart.py "<editor Media directory>" --stock-controls "<installed SnowRunner directory>"
```

The installed editor schema represents the contract list as a collection, the stages and truck deliveries as arrays, and each delivery-zone reference as a nullable object. The packaged retail cache contains compiled objective definitions. A validated serialization of a populated custom contract into the editor's JSON format is still needed. The exact next action is to create a single delivery for `yard_replica` in the private map copy through Zone Settings, select the delivery and alternate restart locators, save, and compare that file to the handwritten fixture before packing. Saber documents collaborative editing of this generated JSON and describes the alternate restart as an objective action triggered by the player. A server-callable trigger, continuity of the original chassis and repeated physical motion remain unverified. [Objective authoring](https://expeditions-guides.saber.games/map_modding/creating_a_map/objectives/objectives_overview/) · [Sharing generated objective JSON](https://expeditions-guides.saber.games/map_modding/additional_info_on_maps/collaborative_work_on_maps/process_of_collaboration/collaboration_objectives/) · [Truck Delivery](https://expeditions-guides.saber.games/map_modding/creating_a_map/objectives/objectives_in_snowrunner/stages/truck_delivery/)

### Prepare the yard

A private source copy is ready as `Media/prebuild/level_sr_stock_yard.xml` and `Media/prebuild/level_sr_stock_yard/` (182 files in the directory). The managed launch of the map editor reported missing shader cache, effects and an environment texture during startup. Launching the Zone Settings executable alone briefly opened a window and exited without a map. The private copy has no serialized contract or staged package from this attempt. Resume by opening the stock map editor from its installed BinEditor directory, confirming that its assets load, opening the private source XML, and launching Zone Settings from its toolbar.

The SnowRunner truck delivery stage accepts a named truck, a delivery zone and an alternate restart zone. The publisher describes restarting as spawning the truck in the alternate zone. Continuity of the original live chassis therefore needs a separate measurement. The stock objective cache confirms the global zone name format `level_name || local_id` and the employer `GarlicOil`. [Truck delivery stage](https://expeditions-guides.saber.games/map_modding/creating_a_map/objectives/objectives_in_snowrunner/stages/truck_delivery/) · [Objective editing and error log](https://expeditions-guides.saber.games/map_modding/creating_a_map/objectives/objectives_overview/)

The existing centred yard has `yard_replica` at authored X = −4 and `yard_player` at X = +4. Both are at Z = 1. The fixture places the first restart at X = −3 and reserves X = −2 for a possible second move. One contract owns the replica. Its delivery target at (0, −7) remains clear of both parked trucks. The test never requires completing the delivery.

1. Use the current user's SnowRunner editor `Media` directory. The private rollback for this run is under Windows temporary files at `sr-center-restart-backup-wad5ixo6`. It contains 201 original mod files and `rollback-manifest.json` with SHA-256 values keyed by relative paths. Preserve this directory. To reproduce on another installation, first copy the original map's source directories, compiled directory, source XML and matching mod packages into a separate private directory with the same relative paths.
2. Copy `fixtures/yard_restart/_zones.xml` to `Media/prebuild/level_sr_center_yard/_zones.xml`. Open the existing XML for the centred yard in the stock editor and load the disk version. Open its zone settings to compile the locators. Verify `Media/levels/level_sr_center_yard/link_zones.ps` lists the three fixture IDs as type 2 and `data_for_ssl.bin` contains each ID once. The stock editor performed this step in the recorded run.
3. Copy `fixtures/yard_restart/objective_settings.json` to `Media/levels/level_sr_center_yard/objective_settings.json`. The installed game supplies its own campaign saves separately. All paths in these steps are mod-authoring paths.
4. Use the editor's **Pack terrain for PC only** action if available. In this run its modal settings window prevented activation of the parent editor. The fallback below reproduces the tested package from its original stock archive, the stock editor's new compiled scene and the authored objective. It checks every other member for matching content and ZIP metadata. A successful check establishes package content. The retail client must separately recognize the objective.

```powershell
$map = 'level_sr_center_yard'
$media = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'My Games/SnowRunner/Media'
$backup = Join-Path $env:TEMP 'sr-center-restart-backup-wad5ixo6'
$original = Join-Path $backup "Mods/$map.pak"
$installed = Join-Path $media "Mods/$map.pak"
$stage = Join-Path $media "Mods/$map.staging"
$stockHash = 'ef2bd30a337812e0b7cc43ef60ff8ce627a52dc596b758c0c8a38f7f4678f6e9'
if ((Get-FileHash $original).Hash -ne $stockHash) { throw 'Unexpected stock backup' }
$control = Join-Path $backup "$map.control.staging"
python tools/inspect_yard_restart.py $media --original $original --output $control --variant control
if ($LASTEXITCODE -ne 0 -or (Get-FileHash $control).Hash -ne $stockHash) { throw 'Control differs from stock' }
python tools/inspect_yard_restart.py $media --original $original --output $stage --variant contract
if ($LASTEXITCODE -ne 0) { throw 'Staging validation failed' }
if ((Get-FileHash $installed).Hash -ne $stockHash) { throw 'Installed package changed since backup' }
[IO.File]::Replace($stage, $installed, [NullString]::Value)
python tools/inspect_yard_restart.py $media
```

**Real session, original experimental writer.** With the first variant installed, four save cards remained empty across two bounded menu entries. All four cards reappeared when the original mod bytes were restored and the client relaunched. That writer preserved ZIP payloads, but normalized 60 filename separators across the local headers and directory and removed 4,031 trailing zero bytes. Logical ZIP checks concealed these differences. This run established a package-level regression and did not isolate its individual cause.

**Offline control, corrected writer.** The stock pack uses raw Windows filename separators and pads through the next 4,096-byte boundary. With those properties preserved, the zero-change control reproduced all 10,043,392 bytes of the stock archive. The locator-only variant (`--variant locators`) changes only the editor-compiled scene and has SHA-256 `8215270abdfb3bfa09b911056be74152569e1079bc86d8a686ebbfd869ff01d8`. The contract variant changes `[scene]/data_for_ssl.bin` and `objective_settings.json`; its SHA-256 is `0e7763f72868ebcfe945b2e9566e8d8de073c57e4c99fdca01e63a1358ae9ad9`. The other 21 members retain their contents, order and metadata. The verifier rejected a stale stock scene, an incorrect input archive and an existing staging destination. Staging failures leave the destination unchanged.

**Real session, aligned package A/B.** The full aligned variant again left all four save cards blank on two Load Game entries. After normal shutdown, the aligned locators-only variant restored all four cards, including the centred yard. Both variants contain the same stock-compiled scene and preserve the stock PAK layout. The objective JSON is the isolated difference. The draft objective requires a stock serializer control before another runtime attempt. The game emitted no ModMapError messages during the failed catalog load.

5. After stock serialization, start the retail game normally. Choose **Load Game** and the existing centred yard in slot 3. Inspect Contracts for the replica restart and check the timestamp and content of `base/logs/ModMapError.txt` after this load. Arm continuous observation of both chassis before restarting the active objective. Count only a one-metre move of the original replica with its original binding and stationary player in the running simulation. A respawn, change during load, or stale log does not establish that result.

### Roll back the local package

With game and editor closed, reuse the variables above. Restore only the known test variant.

```powershell
$variantHash = '0e7763f72868ebcfe945b2e9566e8d8de073c57e4c99fdca01e63a1358ae9ad9'
if ((Get-FileHash $installed).Hash -ne $variantHash) { throw 'Local package has changed' }
if ((Get-FileHash $original).Hash -ne $stockHash) { throw 'Backup mismatch' }
[IO.File]::Copy($original, $stage, $false)
[IO.File]::Replace($stage, $installed, [NullString]::Value)
if ((Get-FileHash $installed).Hash -ne $stockHash) { throw 'Restore did not match stock package' }
```

To restore the author's workspace too, compare `rollback-manifest.json` with the editor tree. The pre-existing changed files in this run were `prebuild/level_sr_center_yard/_zones.xml`, `levels/level_sr_center_yard/objective_settings.json` and `levels/level_sr_center_yard/data_for_ssl.bin`. Restore those three files from the same relative paths in the backup after verifying their original hashes from the manifest. The editor also created `levels/level_sr_center_yard/link_zones.ps`; move this generated test file into the private backup if its SHA-256 still matches `7e611d0db1f298670a189d1e86281615d156b8ec145756b0b3f3461c0c7e2285`. No campaign files participate in either rollback.
