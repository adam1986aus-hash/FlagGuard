import unittest,json,os,subprocess,sys,tempfile
from pathlib import Path
from unittest.mock import patch
from guard import plan,review,parse,snapshot,live_review
def s(env,value=1,enabled=True): return {"environment":env,"flags":[{"feature":{"name":"checkout"},"enabled":enabled,"feature_state_value":value}]}
class Guard(unittest.TestCase):
    def test_utf8_snapshot_on_legacy_locale(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=s("stage"),s("prod",2)
            for x in (a,b): x["flags"][0]["feature"]["name"]="café"
            paths=[Path(d)/"a.json",Path(d)/"b.json"]
            for path,obj in zip(paths,(a,b)):
                path.write_text(json.dumps(obj,ensure_ascii=False),encoding="utf-8")
            env=dict(os.environ,LC_ALL="C",PYTHONCOERCECLOCALE="0",PYTHONUTF8="0")
            result=subprocess.run([sys.executable,"-B",str(Path(__file__).with_name("guard.py")),"review",*map(str,paths)],env=env,capture_output=True,timeout=10)
            self.assertEqual(result.returncode,1,result.stderr)
            self.assertEqual(json.loads(result.stdout)["changes"][0]["flag"],"café")
    def test_exact(self):
        a,b=s("stage"),s("prod",2); p=plan(a,b)
        self.assertEqual(review(a,b)["decision"],"review_required")
        self.assertEqual(review(a,b,{"approved_plan_id":p["plan_id"]})["decision"],"approved")
    def test_stale_before(self):
        a,b=s("stage"),s("prod",2); approval={"approved_plan_id":plan(a,b)["plan_id"]}
        self.assertEqual(review(s("stage",3),b,approval)["decision"],"review_required")
    def test_environment_binding(self):
        a,b=s("stage"),s("prod",2); self.assertEqual(review(a,s("other",2),{"approved_plan_id":plan(a,b)["plan_id"]})["decision"],"review_required")
    def test_no_drift(self): self.assertEqual(review(s("stage"),s("prod"))["decision"],"no_drift")
    def test_bool_number(self): self.assertEqual(review(s("stage",1),s("prod",True))["decision"],"review_required")
    def test_duplicate_rows(self):
        a=s("stage"); a["flags"]*=2
        with self.assertRaises(ValueError): plan(a,s("prod"))
    def test_duplicate_json(self):
        with self.assertRaises(ValueError): parse('{"a":1,"a":2}')
    def test_malformed(self):
        with self.assertRaises(ValueError): plan(s("stage",enabled=1),s("prod"))
    def test_values_redacted(self): self.assertNotIn("PRIVATE-VALUE",json.dumps(plan(s("stage","PRIVATE-VALUE"),s("prod",2))))
    def test_remove(self):
        a,b=s("stage"),{"environment":"prod","flags":[]}; self.assertEqual(plan(a,b)["changes"][0]["kind"],"removed")
    def test_bad_approval(self):
        a,b=s("stage"),s("prod",2); self.assertEqual(review(a,b,{"approved_plan_id":plan(a,b)["plan_id"],"extra":True})["decision"],"review_required")
    @patch("guard.build_opener")
    def test_api_adapter(self,build):
        response=build.return_value.open.return_value.__enter__.return_value
        response.read.return_value=json.dumps(s("stage")["flags"]).encode()
        self.assertEqual(snapshot("stage","synthetic")["flags"],s("stage")["flags"])
        request=build.return_value.open.call_args.args[0]
        self.assertEqual(request.get_header("X-environment-key"),"synthetic")
    @patch("guard.build_opener")
    def test_loopback(self,build):
        response=build.return_value.open.return_value.__enter__.return_value
        response.read.return_value=json.dumps(s("stage")["flags"]).encode()
        snapshot("stage","synthetic",18080)
        self.assertEqual(build.return_value.open.call_args.args[0].full_url,"http://127.0.0.1:18080/api/v1/flags/")
    def test_invalid_local_port(self):
        with self.assertRaises(ValueError): snapshot("stage","synthetic",70000)
    @patch("guard.snapshot")
    def test_live_review_fresh(self,fetch):
        a,b=s("stage"),s("prod",2)
        fetch.side_effect=[a,b,a,b,s("stage",3),b]
        first=live_review("stage","prod","key-a","key-b",18080)
        self.assertEqual(first["decision"],"review_required")
        self.assertEqual(live_review("stage","prod","key-a","key-b",18080,first["plan_id"])["decision"],"approved")
        self.assertEqual(live_review("stage","prod","key-a","key-b",18080,first["plan_id"])["decision"],"review_required")
        self.assertEqual(fetch.call_count,6)
    @patch("guard.snapshot")
    def test_live_rejects_same_environment_or_key(self,fetch):
        for args in [("stage","stage","a","b"),("stage","prod","a","a"),("stage","prod","","b")]:
            with self.assertRaises(ValueError): live_review(*args)
        fetch.assert_not_called()
    @patch("guard.build_opener")
    def test_loopback_proxy_disabled(self,build):
        response=build.return_value.open.return_value.__enter__.return_value
        response.read.return_value=json.dumps(s("stage")["flags"]).encode()
        snapshot("stage","synthetic",18080)
        from urllib.request import ProxyHandler
        self.assertTrue(any(isinstance(h,ProxyHandler) and h.proxies=={} for h in build.call_args.args))
    def test_http_transport_failure_exit_two(self):
        from http.client import IncompleteRead, BadStatusLine
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from guard import main
        for error in (IncompleteRead(b"synthetic-secret"), BadStatusLine("synthetic-secret")):
            for cmd in (["guard.py","snapshot","stage","unused.json"],
                        ["guard.py","live-review","stage","prod","--approved-plan-id","old"]):
                with self.subTest(error=type(error).__name__,cmd=cmd[1]):
                    out,err=StringIO(),StringIO()
                    with patch("sys.argv",cmd), patch.dict(os.environ,{"FLAGSMITH_ENVIRONMENT_KEY":"fake","FLAGSMITH_SOURCE_KEY":"a","FLAGSMITH_TARGET_KEY":"b"}), patch("guard.build_opener") as opener, redirect_stdout(out), redirect_stderr(err):
                        opener.return_value.open.return_value.__enter__.return_value.read.side_effect=error
                        self.assertEqual(main(),2)
                    self.assertEqual(out.getvalue(),"")
                    self.assertEqual(err.getvalue(),"Invalid input or API failure: "+type(error).__name__+"\n")
                    self.assertFalse(Path("unused.json").exists())
if __name__=="__main__": unittest.main()
