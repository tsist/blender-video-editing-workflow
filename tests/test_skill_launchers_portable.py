"""Offline skill-entry contract; does not run Blender, encoders, render or GUI."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/blender-video-editing/scripts"


class SkillLaunchers(unittest.TestCase):
    def call(self, name, *args, root=ROOT):
        return subprocess.run([sys.executable, "-B", str(SCRIPTS / (name+".py")), *map(str,args)],
                              cwd=ROOT, env=dict(os.environ, BLENDERCTL_ROOT=str(root)),
                              capture_output=True, text=True)

    def test_help(self):
        for name in ("prepare_media", "prepare_proxy", "srt_to_clips"):
            with self.subTest(name=name):
                p = self.call(name, "--help")
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertIn("usage:", p.stdout)

    def test_templates(self):
        p = self.call("video_templates","list")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(len(json.loads(p.stdout)["result"]["templates"]),4)
        with tempfile.TemporaryDirectory() as d:
            p = self.call("video_templates","list",root=d)
            self.assertNotEqual(p.returncode,0)
            self.assertIn("Missing or mismatched",p.stderr)

    def test_template_json_pipe_encodings(self):
        # Exercise both success and error via the pinned skill entry point.
        # Capture bytes, independent of the test runner's own console locale.
        for argv, status in ((["list"], 0),
                             (["describe", "--template-file", str(ROOT/"不存在.json"),
                               "--expected-template-sha", "0"*64], 1)):
            values = []
            for encoding in ("utf-8", "cp1252"):
                with self.subTest(argv=argv, encoding=encoding):
                    result = subprocess.run(
                        [sys.executable, "-B", str(SCRIPTS/"video_templates.py"), *argv],
                        cwd=ROOT, env=dict(os.environ, BLENDERCTL_ROOT=str(ROOT),
                                           PYTHONIOENCODING=encoding), capture_output=True)
                    self.assertEqual(result.returncode, status, result.stderr)
                    output = result.stdout.decode(encoding)
                    self.assertEqual(output.isascii(), encoding == "cp1252")
                    values.append(json.loads(output))
            self.assertEqual(values[0], values[1])

    def test_srt_descriptor_only(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)
            (f/"cue.srt").write_text("1\n00:00:00,000 --> 00:00:00,500\nfixture\n",encoding="utf-8")
            # JSON input hashing only; does not load or render a font.
            (f/"descriptor-font.bin").write_bytes(b"descriptor-only")
            p = self.call("srt_to_clips","--root",ROOT,"--srt",f/"cue.srt","--output",f/"clips.json","--font",f/"descriptor-font.bin","--fps","24/1")
            self.assertEqual(p.returncode,0,p.stderr)
            result = json.loads((f/"clips.json").read_text())
            cue, = result["clips"]
            self.assertEqual((cue["text"],cue["start"],cue["duration"]),("fixture",1,12))
            self.assertEqual(len(result["resources"]),2)

if __name__ == "__main__":
    unittest.main()
