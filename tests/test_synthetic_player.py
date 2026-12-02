import hmac
import ssl
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'deployment'))
from synthetic_player import replay_frames, request, run, trial_pose
from verify_snapshot_replay import Config, HOST, LEVEL, Runtime, serve, unused_ports, yaw_basis


class SyntheticTrial(unittest.TestCase):
    def test_registered_remote_replays_and_leaves(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            root = Path(directory)
            cfg = Config(root/'data', root/'config', 'trial', HOST, *unused_ports(), root/'config'/'admin.token', 'trial')
            runtime = Runtime(cfg)
            stack.callback(runtime.db.close)
            shutdown = threading.Event()
            thread = threading.Thread(target=serve, args=(runtime, shutdown, HOST))
            thread.start()
            stack.callback(thread.join)
            stack.callback(shutdown.set)
            ca = cfg.config/'host.pem'
            tls = ssl.create_default_context(cafile=str(ca))
            deadline = time.monotonic()+5
            while True:
                try:
                    request(tls, HOST, cfg.admin_port, '/healthz', {})
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(.05)
            trial = runtime.enroll('synthetic')
            trial.update(level=LEVEL, identity='abcdef1234567890', position_mm=[1000,0,2000],
                         heading_centideg=0, basis_millionths=yaw_basis(0),
                         code=runtime.world_api.codes.issue('trial','private','synthetic',120)['code'])
            observer = runtime.enroll('observer')
            headers = {'X-Player':'observer', 'Content-Type':'application/json', 'Authorization':'Bearer '+
                       hmac.digest(bytes.fromhex(observer['key']), b'checkpoint-v1', 'sha256').hex()}
            def api(path, body=None):
                return request(tls, HOST, cfg.https, path, headers, body)
            grant = api('/world-session', {'world':'trial', 'protocol_versions':[2]})
            headers.update({'X-Session':grant['session'],'X-World':'trial'})
            capture = root/'capture.csv'
            capture.write_text('server_ms,receiver_ms,x_mm,y_mm,z_mm,heading_centideg\n0,0,0,0,0,0\n100,120,1000,0,0,9000\n', encoding='ascii')
            motion = replay_frames(trial_pose(trial), capture, 1)
            stopped = threading.Event()
            with ThreadPoolExecutor(max_workers=1) as pool:
                job = pool.submit(run, trial, ca, HOST, 3, .4, motion, stopped)
                try:
                    seen = []
                    deadline = time.monotonic()+5
                    while not job.done() and time.monotonic()<deadline:
                        entities = api('/world-snapshot')['entities']
                        if entities:
                            entity, = entities
                            if not seen or seen[-1]['position_mm'] != entity['position_mm']:
                                seen.append(entity)
                        if len(seen) == 2:
                            break
                        time.sleep(.03)
                    if job.done():
                        job.result()
                    self.assertEqual([e['position_mm'] for e in seen], [[1000,0,2000],[2000,0,2000]])
                    self.assertEqual(seen[0]['vehicle_id'],seen[1]['vehicle_id'])
                    self.assertEqual(seen[1]['basis_millionths'],yaw_basis(9000))
                    self.assertEqual(runtime.sessions['synthetic']['vehicle_model'],'chevrolet_ck1500')
                finally:
                    stopped.set()
                job.result(timeout=6)
            self.assertEqual(api('/world-snapshot')['entities'],[])
            self.assertEqual(api('/peers')['players'],[])
