from pathlib import Path
import socket
import subprocess
import sys
import unittest


class LevelProtocolTest(unittest.TestCase):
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
