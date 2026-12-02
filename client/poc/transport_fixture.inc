// Test-only console entry point for the production wire client. No game or sensor is loaded.
#include <iostream>

int wmain(int argc, wchar_t** argv) {
    if (argc != 2) return 1;
    SteamJsonApartment json;
    WSADATA data;
    if (WSAStartup(MAKEWORD(2,2), &data)) return 1;
    const fs::path dir(argv[1]);
    Link link;
    Peers peers;
    std::string level = "level_us_01_01";
    std::string line, launch_id;
    while (std::getline(std::cin, line)) {
        std::istringstream input(line);
        std::string command;
        input >> command;
        bool ok = false;
        if (command == "connect-title") {
            level="level_main_menu";
            ok=link.open(dir,launch_id) && link.automatic && heartbeat(link,level);
            if (ok) publish_status(dir,&link,level,true,std::nullopt,peers);
        } else if (command == "choose-title") {
            std::string target;
            input >> target;
            auto names = link.title_session ? link.title_session->worlds() : std::vector<std::string>{};
            ok=level.starts_with("level_main_menu") && std::find(names.begin(),names.end(),target)!=names.end()
                && link.select_world(target,false) && heartbeat(link,level);
            if (ok) publish_status(dir,&link,level,true,std::nullopt,peers);
        } else if (command == "redeem-title") {
            std::string code;
            input >> code;
            ok=level.starts_with("level_main_menu") && link.select_world(code,true) && heartbeat(link,level);
            if (ok) publish_status(dir,&link,level,true,std::nullopt,peers);
        } else if (command == "enter-pickup-map") {
            level="level_us_01_01";
            ok=link.automatic && heartbeat(link,level) && link.full_pose;
        } else if (command == "witness") {
            ChassisPose pose;
            input >> pose.binding;
            link.check_pickup(dir,level,pose);
            ok=link.verified_binding==std::to_string(pose.binding) && !link.vehicle.empty();
        } else if (command == "expect-denied") {
            ok=!link.open(dir,launch_id);
        } else if (command == "connect") {
            ok = link.open(dir,launch_id) && heartbeat(link, level) && link.full_pose;
        } else if (command == "put") {
            ChassisPose pose;
            input >> pose.binding;
            for (auto& value : pose.wire) input >> value;
            for (auto& axis : pose.orientation) input >> axis;
            ok = input && send_pose(link, level, pose);
        } else if (command == "receive") {
            peers.update(link, level, dir);
            publish_status(dir, &link, level, true, std::nullopt, peers);
            ok = true;
        }
        std::cout << (ok ? "ok" : "failed") << std::endl;
        if (!ok) return 2;
    }
    return 0;
}
