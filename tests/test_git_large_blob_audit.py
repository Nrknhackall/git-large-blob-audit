from __future__ import annotations
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from git_large_blob_audit import GitError, audit

class Fixture(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(prefix="blob audit "); self.repo=Path(self.tmp.name)/"日本語 repo"; self.repo.mkdir()
  self.git("init","-b","main"); self.git("config","user.name","Fixture"); self.git("config","user.email","fixture@example.invalid")
  self.put("small.txt",b"tiny"); self.git("add","."); self.git("commit","-m","base")
 def tearDown(self): self.tmp.cleanup()
 def git(self,*args):
  p=subprocess.run(["git",*args],cwd=self.repo,text=True,encoding="utf-8",errors="replace",capture_output=True)
  if p.returncode: raise AssertionError(p.stderr)
  return (p.stdout or "").strip()
 def put(self,name,data):
  path=self.repo/name; path.parent.mkdir(parents=True,exist_ok=True); path.write_bytes(data)
 def add_commit(self,msg): self.git("add","."); self.git("commit","-m",msg)

class AuditTests(Fixture):
 def test_inclusive_threshold_and_size_sort(self):
  self.put("exact.bin",b"a"*8); self.put("larger.bin",b"b"*13); self.add_commit("large files")
  r=audit(self.repo,8)
  self.assertEqual([x["size_bytes"] for x in r["matches"]],[13,8])
  self.assertEqual({x["path"] for x in r["matches"]},{"exact.bin","larger.bin"})
  self.assertEqual(r["scanned_blobs"],3)
 def test_old_blob_remains_reachable_after_deletion(self):
  self.put("historic.bin",b"z"*9); self.add_commit("add history blob")
  (self.repo/"historic.bin").unlink(); self.add_commit("remove current file")
  r=audit(self.repo,9)
  self.assertEqual(len(r["matches"]),1); self.assertEqual(r["matches"][0]["path"],"historic.bin")
 def test_duplicate_content_is_deduplicated_by_object(self):
  data=b"same payload"*4; self.put("a.bin",data); self.put("b.bin",data); self.add_commit("duplicates")
  r=audit(self.repo,len(data))
  selected=[x for x in r["matches"] if x["size_bytes"]==len(data)]
  self.assertEqual(len(selected),1)
 def test_limit_and_truncated(self):
  for i in range(3): self.put(f"{i}.bin",bytes([65+i])*10)
  self.add_commit("three blobs"); r=audit(self.repo,10,2)
  self.assertEqual(len(r["matches"]),2); self.assertTrue(r["truncated"])
 def test_no_matches(self): self.assertEqual(audit(self.repo,999)["matches"],[])
 def test_invalid_arguments(self):
  with self.assertRaises(ValueError): audit(self.repo,-1)
  with self.assertRaises(ValueError): audit(self.repo,1,0)
 def test_non_repository(self):
  with self.assertRaises(GitError): audit(self.tmp.name,1)
 def test_read_only_leaves_head_status_and_refs_unchanged(self):
  before=(self.git("rev-parse","HEAD"),self.git("status","--porcelain"),self.git("for-each-ref","--format=%(refname) %(objectname)"))
  audit(self.repo,0)
  after=(self.git("rev-parse","HEAD"),self.git("status","--porcelain"),self.git("for-each-ref","--format=%(refname) %(objectname)"))
  self.assertEqual(before,after)

class CLITests(Fixture):
 def test_json_cli(self):
  script=str(Path(__file__).resolve().parents[1]/"git_large_blob_audit.py")
  p=subprocess.run([sys.executable,script,str(self.repo),"--threshold","0","--format","json"],capture_output=True,text=True,encoding="utf-8")
  self.assertEqual(p.returncode,0,p.stderr); self.assertEqual(json.loads(p.stdout)["threshold_bytes"],0)
 def test_invalid_repository_exit_two(self):
  script=str(Path(__file__).resolve().parents[1]/"git_large_blob_audit.py")
  p=subprocess.run([sys.executable,script,self.tmp.name],capture_output=True,text=True,encoding="utf-8")
  self.assertEqual(p.returncode,2); self.assertIn("error:",p.stderr)
