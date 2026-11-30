# Session lifecycle experiment

Observed on build 26218478: Steam launch -> first-run notice -> main menu -> Start Co-op -> profile selection. All four slots were empty. Selecting the empty first slot did not advance the co-op screen.

Use a separate test campaign on each account. From each interactive Windows session run ./tools/observe-session.ps1 -Phase menu. Create a private session in the reference host, record private-host, then have the other licensed account join. Record guest-joined on both computers. Move one identifiable truck, have the guest leave, record guest-left, then exit the host and repeat after restarting. Compare copied host and guest saves at each stage using the existing inspector. Also test host exit while the guest remains connected. Keep private invites outside the repo.

Record whether a map actually loaded, which player owned the truck, and what each client displayed. Match timestamps to the observed screen. The observer returns counts and loaded modules only. Determining direct versus relay or identifying application messages needs additional evidence.
