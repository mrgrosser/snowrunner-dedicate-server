from pathlib import Path
import socket
import subprocess
import sys
import unittest


class LevelProtocolTest(unittest.TestCase):
    def test_activity_requires_current_challenges_and_resumed_interval(self):
        script = Path(__file__).resolve().parents[1] / "server" / "level_session.py"
        with subprocess.Popen([sys.executable, str(script), "--port", "0", "--expect-level",
                               "test_map", "--expect-activity", "running", "--seconds", "7",
                               "--hold-seconds", "1"], stdout=subprocess.PIPE, text=True) as server:
            try:
                port = int(server.stdout.readline().split()[-1])
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                    client.connect(("127.0.0.1", port))
                    client.settimeout(2)
                    client.send(b"SR1 HELLO")
                    nonces = set()
                    # Return an unrelated nonce before each real answer. Report
                    # a paused transition between two stretches of running.
                    for flags in [b"1 0", b"1 1", b"1 0", b"1 0", b"1 0"]:
                        challenge = client.recv(256)
                        self.assertRegex(challenge, rb"^SR1 STATE\? [0-9a-f]{32}$")
                        nonce = challenge.split()[-1]
                        self.assertNotIn(nonce, nonces)
                        nonces.add(nonce)
                        client.send(b"SR1 STATE " + b"x" * 32 + b" test_map 1 0")
                        client.send(b"SR1 STATE " + nonce + b" test_map " + flags)
                    self.assertEqual(server.wait(timeout=2), 0)
                    self.assertIn("in_game=1, paused=0", server.stdout.read())
            finally:
                if server.poll() is None:
                    server.terminate()
                    server.wait(timeout=3)

    def test_challenge_and_ack(self):
        script = Path(__file__).resolve().parents[1] / "server" / "level_session.py"
        server = subprocess.Popen([sys.executable, str(script), "--port", "0"],
                                  stdout=subprocess.PIPE, text=True)
        try:
            port = int(server.stdout.readline().split()[-1])
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                client.connect(("127.0.0.1", port))
                client.settimeout(2)
                client.send(b"SR1 HELLO")
                challenge = client.recv(256)
                self.assertRegex(challenge, rb"^SR1 LEVEL\? [0-9a-f]{32}$")
                nonce = challenge.split()[-1]
                client.send(b"SR1 LEVEL " + nonce + b" test_map")
                self.assertEqual(client.recv(256), b"SR1 ACK " + nonce + b" test_map")
        finally:
            server.terminate()
            server.wait(10)
            server.stdout.close()
