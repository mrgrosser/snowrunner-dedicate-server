"""Exercise the actual deployment shell with an isolated, simulated Docker engine."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROJECT = "snowrunner-persistence-lab"
DATA = PROJECT + "-world"
CONFIG = PROJECT + "-config"
CONTAINER = "abc012345678"
DOCKER = r"""#!/bin/sh
set -eu
echo "$*" >> engine.log
case "$1" in
    info)
        [ "$FAIL" != info ] && { [ "$NEED_SUDO" = 0 ] || [ "${ELEVATED:-0}" = 1 ]; } ;;
    ps)
        [ "$FAIL" != ps ] || exit 7
        [ "$*" = 'ps --all --quiet --filter label=com.docker.compose.project=snowrunner-persistence-lab --filter label=com.docker.compose.service=server' ]
        printf '%s\n' "$CONTAINERS" ;;
    volume)
        [ "$FAIL" != volume ] || exit 8
        [ "$*" = 'volume ls --quiet --filter name=snowrunner-persistence-lab-config' ]
        printf '%s\n' "$VOLUMES" ;;
    inspect)
        [ "$FAIL" != inspect ] || exit 9
        [ "$2" = --format ] && [ "$4" = abc012345678 ] || exit 12
        case "$3" in *'"/srv/data"'*'"/srv/config"'*) ;; *) exit 11 ;; esac
        printf '%s\n' "$MOUNTS" ;;
    compose)
        shift
        [ "$1" = --env-file ] && [ "$3" = -p ] && [ "$4" = snowrunner-persistence-lab ] || exit 13
        cat "$2" > selected.env
        shift 4
        echo "$*" >> compose.log
        [ "$FAIL" != config ] || exit 10 ;;
    *) exit 99 ;;
esac
"""


def shell():
    found = shutil.which("sh")
    if found:
        return found
    git = shutil.which("git")
    if os.name == "nt" and git:
        bundled = Path(git).resolve().parents[1] / "usr/bin/sh.exe"
        if bundled.is_file():
            return str(bundled)


@unittest.skipUnless(shell(), "the deployment regression requires POSIX sh")
class LabVolumeSelectionTest(unittest.TestCase):
    def run_lab(self, *, containers="", volumes="", mounts="", fail="", elevated=False):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            scripts = work / "deployment"
            scripts.mkdir()
            for name in ("native-lab.sh", "compose.sh"):
                (scripts/name).write_bytes((ROOT/"deployment"/name).read_bytes().replace(b"\r\n", b"\n"))
            binary = work / "testbin"
            binary.mkdir()
            for name, script in (
                ("docker", DOCKER),
                # Git for Windows MinGit supplies sh but omits printenv.
                ("printenv", '#!/bin/sh\nenv | grep "^$1=" | cut -d= -f2-\n'),
                ("sudo", '#!/bin/sh\n[ "$1" = -n ] || exit 20\nshift\nexport ELEVATED=1\nexec "$@"\n'),
                ("git", '#!/bin/sh\ncase "$1" in status) ;; rev-parse) echo 0123456 ;; *) exit 23 ;; esac\n'),
            ):
                (binary/name).write_bytes(script.encode())
                (binary/name).chmod(0o755)
            env = dict(os.environ, CONTAINERS=containers, VOLUMES=volumes, MOUNTS=mounts, FAIL=fail,
                       NEED_SUDO=str(int(elevated)), SR_CONFIG_VOLUME="production-config",
                       SR_DATA_VOLUME="production-world", COMPOSE_PROJECT_NAME="production")
            proc = subprocess.run([shell(), "-c", 'export PATH="$PWD/testbin:/usr/bin:/bin:$PATH"; '
                                   'exec sh deployment/native-lab.sh --persistence up'], env=env,
                                  cwd=work, capture_output=True, text=True, timeout=20)
            settings = work/"selected.env"
            selected = dict(line.split("=",1) for line in settings.read_text().splitlines()) if settings.exists() else {}
            actions = work/"compose.log"
            return proc, selected, actions.read_text().splitlines() if actions.exists() else []

    def check_selection(self, expected, **kwargs):
        result, settings, actions = self.run_lab(**kwargs)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual((settings["SR_CONFIG_VOLUME"],settings["SR_DATA_VOLUME"]),(expected,DATA))
        self.assertEqual(actions, ["config --quiet","up --build --detach --wait --wait-timeout 120 server"])

    def test_existing_service_keeps_its_mounted_authority_and_world(self):
        for config in (CONFIG,CONFIG+"-lan"):
            with self.subTest(config=config):
                self.check_selection(config,containers=CONTAINER,mounts=f"volume:{DATA}|volume:{config}",
                                     volumes=CONFIG+"\n"+CONFIG+"-lan", elevated=config.endswith("-lan"))

    def test_new_and_previously_down_projects(self):
        self.check_selection(CONFIG)
        self.check_selection(CONFIG+"-lan",volumes=CONFIG+"-lan\n"+CONFIG+"-unrelated")
        self.check_selection(CONFIG,volumes=CONFIG+"-unrelated\n"+CONFIG)

    def test_failures_and_ambiguous_sources_never_invoke_compose(self):
        mounts=f"volume:{DATA}|volume:{CONFIG}"
        cases = [dict(containers=CONTAINER+"\n123456abcdef"), dict(volumes=CONFIG+"\n"+CONFIG+"-lan"),
                 dict(fail="ps"),dict(fail="info"),dict(fail="volume"),dict(containers=CONTAINER,fail="inspect")]
        for invalid in ("",f"volume:{DATA}|",f"volume:{DATA}|bind:",f"volume:{DATA}|volume:production-config",
                        f"volume:production-world|volume:{CONFIG}",mounts+"volume:"+CONFIG):
            cases.append(dict(containers=CONTAINER,mounts=invalid))
        for case in cases:
            with self.subTest(case=case):
                result, settings, actions = self.run_lab(**case)
                self.assertNotEqual(result.returncode,0)
                self.assertEqual((settings,actions),({},[]))

    def test_failed_compose_validation_does_not_recreate_server(self):
        result, _, actions = self.run_lab(fail="config")
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(actions,["config --quiet"])
