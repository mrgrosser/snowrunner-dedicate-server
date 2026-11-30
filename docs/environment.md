# Reproducing the Windows baseline

Run from the checkout in PowerShell with Python 3 available.

    ./tools/validate-environment.ps1
    python -m unittest discover -s tests -v

For additional Steam libraries pass -Library pointing to the directory containing steamapps. Pass -SteamRoot separately for userdata discovery. The validator reports fingerprints and counts without account IDs.

The verified installation is C:\Program Files (x86)\Steam\steamapps\common\SnowRunner. App 1465360, build 26218478, product 1.907887.SNOW_DLC_19, SHA-256 D46623B23808D19A40F7EBEEC15332D11F97317637EC4D4E072A501BC78A77C8. Start the reference client from Steam Library or with steam.exe -applaunch 1465360. The first launch reached the licence dialog and main menu. Start Co-op opened four empty save slots.

Sources/Bin contains the game, resource converters, crash reporter, Steam API, EOS SDK, VC120 runtime, TBB and audio/graphics libraries. Sources/BinEditor contains map and zone editors. No separate host executable appeared. No exhaustive list of supported game arguments is available. See protocol-findings.md for the lobby argument candidate.

Steam userdata/<account>/1465360/remote held GameVersionSave.cfg, user_profile.cfg, user_settings.cfg and user_social_data.cfg on first launch. Local diagnostics are under Documents/My Games/SnowRunner. Prior campaign and compressed map formats are documented in research/FINDINGS.md. Keep test campaigns on the project account.
