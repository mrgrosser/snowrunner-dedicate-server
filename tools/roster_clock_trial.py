"""Offline introduction adapter. The caller supplies its previously authenticated peer ID.

Values are Python records in project units. This module opens no endpoints and has
no retail wire representation. Run with --self-test to replay the two-level trial.
"""
import argparse
from dataclasses import dataclass
import json


@dataclass(frozen=True)
class RosterEntry:
    peer_id: str
    nickname: str
    level: str


@dataclass(frozen=True)
class Introduction:
    recipient: str
    level: str
    minute_of_day: int
    roster: tuple[RosterEntry, ...]


class RosterClock:
    def __init__(self, clocks):
        self.clocks = dict(clocks)
        if any(type(value) is not int or not 0 <= value < 1440 for value in self.clocks.values()):
            raise ValueError("Expected minutes from midnight")
        self._members = {}

    def introduce(self, *, authenticated_peer_id, profile):
        if not isinstance(authenticated_peer_id, str) or not authenticated_peer_id:
            raise ValueError("Expected caller's authenticated peer identity")
        if not isinstance(profile, dict) or set(profile) != {"nickname", "level"}:
            raise ValueError("Expected nickname and level")
        nickname = profile["nickname"]
        level = profile["level"]
        if not isinstance(nickname, str) or not nickname or not isinstance(level, str) or level not in self.clocks:
            raise ValueError("Expected a nickname and a known level")
        entry = RosterEntry(authenticated_peer_id, nickname, level)
        self._members[authenticated_peer_id] = entry
        return Introduction(authenticated_peer_id, level, self.clocks[level],
                            tuple(self._members[key] for key in sorted(self._members)))


def self_test():
    trial = RosterClock({"river":360, "yard":1260})
    first = {"nickname":"Scout", "level":"river"}
    second = {"nickname":"Driver", "level":"yard"}
    a = RosterEntry("peer_a", "Scout", "river")
    b = RosterEntry("peer_b", "Driver", "yard")
    def expect(actual, expected):
        if actual != expected:
            raise RuntimeError("Unexpected introduction projection")
    expect(trial.introduce(authenticated_peer_id="peer_a", profile=first),
           Introduction("peer_a", "river", 360, (a,)))
    expected = Introduction("peer_b", "yard", 1260, (a,b))
    expect(trial.introduce(authenticated_peer_id="peer_b", profile=second), expected)
    for invalid in (dict(second, peer_id="peer_a"), dict(second, level="unknown")):
        try:
            trial.introduce(authenticated_peer_id="peer_b", profile=invalid)
        except ValueError:
            continue
        raise RuntimeError("Invalid profile accepted")
    expect(trial.introduce(authenticated_peer_id="peer_b", profile=second), expected)
    moved = RosterEntry("peer_a", "Scout", "yard")
    expect(trial.introduce(authenticated_peer_id="peer_a", profile=dict(first, level="yard")),
           Introduction("peer_a", "yard", 1260, (moved,b)))
    return {"peers":2, "levels":2, "identity_override_rejected":True, "level_change_verified":True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true", required=True)
    parser.parse_args()
    print(json.dumps(self_test(), sort_keys=True))
