const targets = {
    "steam_api64.dll": [
        "SteamAPI_RestartAppIfNecessary", "SteamAPI_Init", "SteamAPI_RunCallbacks",
        "SteamInternal_GameServer_Init", "SteamGameServer_RunCallbacks",
        "SteamGameServer_GetHSteamUser", "SteamInternal_FindOrCreateGameServerInterface"
    ],
    "eossdk-win64-shipping.dll": [
        "EOS_Lobby_CreateLobby", "EOS_Sessions_CreateSessionModification",
        "EOS_Sessions_UpdateSession"
    ]
};
const counts = {};
const observer = Process.attachModuleObserver({
    onAdded(module) {
        const names = targets[module.name.toLowerCase()];
        if (!names) return;
        for (const name of names) {
            const address = module.findExportByName(name);
            if (!address) {
                send({missing: name});
                continue;
            }
            counts[name] = 0;
            Interceptor.attach(address, {
                onEnter() {
                    counts[name]++;
                    if (counts[name] === 1) send({first: name});
                }
            });
        }
        send({instrumented: module.name, counts: {...counts}});
    }
});
rpc.exports.snapshot = () => ({...counts});
setInterval(() => send({counts: {...counts}}), 5000);
