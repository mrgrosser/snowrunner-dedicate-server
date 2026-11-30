# Protocol findings

Static evidence from the installed EXE includes +connect_lobby with a numeric format string near Steam lobby callbacks. This suggests lobby-ID-based discovery. A valid private invitation and world load must be observed to confirm the path. The apparent -connect substring was part of Proxy-Connection.

Multiplayer.IsDedicatedServer and Debug.IsDedicatedServerDll are present in data. The read-only scanner found zero direct RIP-relative LEA or one-pointer descriptor references to either exact label on disk. The known lobby label also yielded zero, so this negative result cannot establish dead code. No runnable headless entry point has been validated. No game wire format, host migration or gameplay acknowledgement has been established.

Reproduce static inspection in a Python environment with capstone==5.0.6 and pefile==2024.8.26 installed, using python tools/inspect_host_labels.py PATH_TO_SNOWRUNNER_EXE. The output contains relative addresses and counts; no binary files are copied.
