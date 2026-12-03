import json
from pathlib import Path
import subprocess
import sys
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "positive_moment_certificate.py"


class MomentCertificates(unittest.TestCase):
    def check_cli(self, arguments, code):
        proc = subprocess.run([sys.executable, str(SCRIPT), *arguments.split()],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, code, proc.stderr)
        return json.loads(proc.stdout) if code != 2 else proc.stderr

    def test_interval_worst_negative_off_diagonal(self):
        data = self.check_cli("interval --a=2,3 --b=-3/4,1/4 --c=2,4 --threshold 1", 0)
        self.assertEqual(data["minimum_box_determinant"], "7/16")

    def test_strict_boundary_and_negative_diagonal(self):
        for a,b,c in (("2,2","1,1","2,2"), ("-2,-1","0,0","-3,-2")):
            self.assertFalse(self.check_cli(f"interval --a={a} --b={b} --c={c} --threshold 1", 1)["certified"])

    def test_invalid_interval_and_number(self):
        self.check_cli("interval --a=2,1 --b=0,0 --c=1,1 --threshold 0", 2)
        self.check_cli("interval --a=0,1 --b=0,0 --c=1,1 --threshold 1/0", 2)

    def test_two_completions_for_same_moments(self):
        fixed = "completion --q=2,0,2 --m=0,0,0 --g=4,0,4 --s="
        for s in ("1/2,0,1/2", "5/4,0,5/4"):
            self.assertTrue(self.check_cli(fixed+s, 0)["certified"])
        self.assertFalse(self.check_cli(fixed+"2,0,2", 1)["certified"])

    def test_nondiagonal_sandwich_and_zero_slack(self):
        # D=0, Q=[[2,1],[1,2]], S=[[2,0],[0,1]], G=2*S*inv(Q)*S.
        args = "completion --q=2,1,2 --m=2,0,1 --s=2,0,1 --g=16/3,-4/3,4/3"
        self.assertEqual(self.check_cli(args, 0)["slack"], ["0", "0", "0"])
        self.check_cli(args.replace("16/3", "5"), 1)

    def test_invalid_shapes_for_construction(self):
        form = "completion --q={} --m={} --s={} --g=100,0,100"
        for q,m,s in (("1,1,1","0,0,0","1,0,1"), ("1,0,1","0,0,0","0,0,1"),
                      ("1,0,1","1,1,1","1,0,1")):
            self.check_cli(form.format(q,m,s), 1)
