"""Build full replacements for one assigned world.

Consumers order responses by (boot_id, sequence) within the requested world.
A changed boot_id requires a new session. The durable world revision describes
map/clock state. The snapshot sequence also advances when live poses change or
expire between two reads of the same world revision.

Players represent current managed heartbeat leases. Entities represent only
registered current vehicles with a fresh full transform on the assigned map.
An absent entity must be removed from the consumer's latest snapshot.
"""
import hashlib
import hmac


PROTOCOL_VERSIONS = (2, 1)
POSE_FRESHNESS_MS = 2000


def player_id(name, credential):
    subject = b"snowrunner-public-player-id-v1\0" + name.encode("ascii")
    return hmac.digest(credential, subject, hashlib.sha256)[:16].hex()


class WorldSnapshots:
    """Called while the runtime's lock covers membership, bindings and world selection."""

    def __init__(self):
        self.samples = {}
        self.sequence = 0

    def forget(self, player):
        self.samples.pop(player, None)

    def record(self, player, world, level, vehicle_id, sample_time_ms, position_mm, heading_centideg, basis):
        self.samples[player] = (world, dict(vehicle_id=vehicle_id, level=level, sample_time_ms=sample_time_ms,
                               position_mm=list(position_mm), heading_centideg=heading_centideg,
                               basis_millionths=list(basis)))

    def collect(self, record, sessions, bindings, credentials, boot_id, now_ms):
        world = record["world"]
        level = record["state"]["active_map"]
        players = []
        entities = []
        for name, session in sorted(sessions.items()):
            binding = bindings.get(name)
            if not binding or not session["managed"] or session["world"] != world or binding["world"] != world:
                continue
            owner = player_id(name, credentials[name])
            vehicle = binding.get("vehicle") if binding.get("vehicle_level") == session["level"] else None
            players.append(dict(player=name, player_id=owner, level=session["level"], vehicle_id=vehicle))
            sample = self.samples.get(name)
            if sample is None:
                continue
            source_world, pose = sample
            if (source_world == world and session["level"] == level == pose["level"] and
                    vehicle == pose["vehicle_id"] and abs(now_ms - pose["sample_time_ms"]) <= POSE_FRESHNESS_MS):
                entities.append(dict(pose, player=name, player_id=owner))
        self.sequence += 1
        return dict(protocol_version=2, world=world, level=level, hour=record["state"]["clock_hour"],
                    revision=record["revision"], boot_id=boot_id, sequence=self.sequence,
                    server_time_ms=now_ms, players=players, entities=entities)
