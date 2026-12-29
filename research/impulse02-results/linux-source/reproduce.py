#!/usr/bin/env python3
"""Download pinned official runtime/model, validate SHA-256, launch warmbench."""
import argparse, os, pathlib, platform, shutil, subprocess, sys, tarfile, zipfile, urllib.request, stat, tempfile
from warmbench import sha, MODEL_HASH
ROOT=pathlib.Path(__file__).resolve().parent
BASE='https://github.com/ggml-org/llama.cpp/releases/download/b13368/'
MODEL='https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf?download=true'
ASSETS={
 'windows':('llama-b13368-bin-win-cpu-x64.zip','6ddc1b22f4d41c191097cb1474e6ccc64d76f006c2b178cb04c61e64cddc103f','llama-server.exe'),
 'linux':('llama-b13368-bin-ubuntu-x64.tar.gz','20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83','llama-server')}
def fetch(url,p,digest):
 if p.exists():
  if sha(p)!=digest:raise SystemExit(f'Checksum mismatch: {p.name}; delete only this invalid cached file and retry.')
  return
 part=p.with_suffix(p.suffix+'.part')
 print('Downloading',p.name,flush=True)
 with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'IMPULSE-reproduction/0.2'}),timeout=120) as r,open(part,'wb') as f:
  shutil.copyfileobj(r,f,1<<20)
 if sha(part)!=digest:raise SystemExit(f'Checksum mismatch: {part.name}; not executing.')
 part.replace(p)
def safe_path(root,name):
 # Also validate Windows path forms when inspecting archive elsewhere.
 name=name.replace('\\','/')
 child=pathlib.PurePosixPath(name)
 if not name or ':' in name or child.is_absolute() or '..' in child.parts:raise ValueError('unsafe archive member')
 dest=(root/pathlib.Path(*child.parts)).resolve()
 if not dest.is_relative_to(root.resolve()):raise ValueError('unsafe archive path')
 return dest
def unpack(archive,dest):
 # Extract each approved archive into a new private directory; reject links.
 if dest.exists():raise ValueError('new extraction directory required')
 dest.mkdir()
 if archive.suffix=='.zip':
  with zipfile.ZipFile(archive) as z:
   for x in z.infolist():
    p=safe_path(dest,x.filename)
    if stat.S_ISLNK(x.external_attr>>16):raise ValueError('archive symlink')
    if x.is_dir():p.mkdir(parents=True,exist_ok=True)
    else:
     p.parent.mkdir(parents=True,exist_ok=True)
     with z.open(x) as src,p.open('xb') as f:shutil.copyfileobj(src,f)
 else:
  # Pinned Linux distribution contains SONAME symlinks. Python's data
  # filter rejects escaping paths, link targets and special files.
  with tarfile.open(archive,'r:gz') as t:
   t.extractall(dest,filter='data')
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cache',type=pathlib.Path,default=ROOT/'downloads');p.add_argument('--out',type=pathlib.Path,required=True);p.add_argument('--threads',type=int,default=4);p.add_argument('--runs',type=int,default=3);p.add_argument('--tokens',type=int,default=64);a=p.parse_args()
 system=platform.system().lower()
 if system not in ASSETS or platform.machine().lower() not in ('x86_64','amd64'):raise SystemExit('Only Windows x64 and Linux x64 are supported.')
 a.cache=a.cache.resolve();a.cache.mkdir(parents=True,exist_ok=True)
 name,digest,exe=ASSETS[system]; archive=a.cache/name;model=a.cache/'model.gguf'
 fetch(BASE+name,archive,digest);fetch(MODEL,model,MODEL_HASH)
 # Verify the archive and extract to a fresh temp directory on every invocation, not an unverified previously-extracted binary.
 with tempfile.TemporaryDirectory(prefix='impulse-runtime-',dir=a.cache) as td:
  runtime=pathlib.Path(td)/'runtime';unpack(archive,runtime)
  matches=list(runtime.rglob(exe))
  if len(matches)!=1:raise SystemExit('Expected one server binary in pinned archive')
  print('SHA256 runtime archive:',sha(archive),'server:',sha(matches[0]),flush=True)
  subprocess.run([sys.executable,str(ROOT/'warmbench.py'),'--server',str(matches[0]),'--model',str(model),'--out',str(a.out.resolve()),'--threads',str(a.threads),'--runs',str(a.runs),'--tokens',str(a.tokens)],check=True)
if __name__=='__main__':main()
