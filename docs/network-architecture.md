# Network architecture

Saber describes a player-hosted P2P session. On the licensed Windows launch, observe-session.ps1 counted two UDP bindings, 14 established TCP connections and 14 bound TCP entries while Steam and EOS libraries were loaded. Counts are one snapshot, not peer counts. No game session had been joined. No transport attribution is possible from these counts alone.

    Steam client --> SnowRunner.exe --> Steam API / EOS SDK
    SnowRunner.exe --> profile and campaign storage
    Guest --> discovery --> player host (documented model)
    Guest --> independent world process (unverified)

Reference: https://support.saber.games/hc/en/snowrunner/articles/snow-runner-connection-issues-8
