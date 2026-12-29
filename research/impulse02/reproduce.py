#!/usr/bin/env python3
"""Download exact pinned official runtime/model, validate size and SHA-256, launch warmbench."""
import argparse, os, pathlib, platform, shutil, subprocess, sys, tarfile, zipfile, urllib.request, urllib.parse, stat, tempfile, time
from warmbench import sha, MODEL_HASH, clean_env, valid_args
ROOT=pathlib.Path(__file__).resolve().parent
BASE='https://github.com/ggml-org/llama.cpp/releases/download/b13368/'
MODEL='https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf?download=true'
MODEL_BYTES=491400032
ASSETS={
 'windows':('llama-b13368-bin-win-cpu-x64.zip','6ddc1b22f4d41c191097cb1474e6ccc64d76f006c2b178cb04c61e64cddc103f','llama-server.exe',27446602),
 'linux':('llama-b13368-bin-ubuntu-x64.tar.gz','20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83','llama-server',24501903)}
DOWNLOAD_SECONDS=600
MAX_EXPANDED=512*1024*1024
MAX_MEMBERS=4096
MAX_MEMBER=256*1024*1024
class HTTPSOnly(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):
  if urllib.parse.urlsplit(newurl).scheme!='https':raise ValueError('non-HTTPS download redirect')
  return super().redirect_request(req,fp,code,msg,headers,newurl)
def fetch(url,p,digest,size):
 if p.exists():
  if not p.is_file() or p.is_symlink() or p.stat().st_size!=size or sha(p)!=digest:raise ValueError('invalid cached pinned asset; remove only the invalid file and retry')
  return
 print('Downloading',p.name,flush=True)
 # Do not expose signed CDN URLs in output. Only fixed official starting URLs are used.
 if urllib.parse.urlsplit(url).hostname not in ('github.com','huggingface.co') or not url.startswith('https://'):raise ValueError('invalid official asset URL')
 part=None
 try:
  with tempfile.NamedTemporaryFile(dir=p.parent,prefix='impulse-',suffix='.part',delete=False) as f:
   part=pathlib.Path(f.name);total=0;deadline=time.monotonic()+DOWNLOAD_SECONDS
   opener=urllib.request.build_opener(HTTPSOnly())
   with opener.open(urllib.request.Request(url,headers={'User-Agent':'IMPULSE-reproduction/0.2'}),timeout=120) as r:
    declared=r.headers.get('Content-Length')
    if declared is not None and int(declared)!=size:raise ValueError('unexpected pinned archive length')
    while True:
     if time.monotonic()>deadline:raise TimeoutError('download deadline exceeded')
     chunk=r.read(min(1<<20,size-total+1))
     if not chunk:break
     total+=len(chunk)
     if total>size:raise ValueError('download exceeds exact pinned length')
     f.write(chunk)
  if total!=size or sha(part)!=digest:raise ValueError('pinned asset size or checksum mismatch')
  part.replace(p)
 finally:
  if part is not None:part.unlink(missing_ok=True)
def safe_path(root,name):
 name=name.replace('\\','/')
 child=pathlib.PurePosixPath(name)
 if not name or ':' in name or child.is_absolute() or '..' in child.parts:raise ValueError('unsafe archive member')
 if not child.parts or any(q.endswith((' ','.')) or pathlib.PureWindowsPath(q).is_reserved() or any(ord(c)<32 for c in q) for q in child.parts):raise ValueError('unsafe Windows archive member')
 dest=(root/pathlib.Path(*child.parts)).resolve()
 if not dest.is_relative_to(root.resolve()):raise ValueError('unsafe archive path')
 return dest
def unpack(archive,dest):
 if dest.exists():raise ValueError('new extraction directory required')
 dest.mkdir(mode=0o700)
 total=0;seen=set()
 def check(name,size):
  nonlocal total
  p=safe_path(dest,name)
  key=str(p.relative_to(dest.resolve())).casefold()
  if key in seen:raise ValueError('duplicate archive member')
  seen.add(key);total+=size
  if len(seen)>MAX_MEMBERS or not 0<=size<=MAX_MEMBER or total>MAX_EXPANDED:raise ValueError('runtime extraction bounds exceeded')
  return p
 if archive.suffix=='.zip':
  with zipfile.ZipFile(archive) as z:
   members=z.infolist()
   if len(members)>MAX_MEMBERS:raise ValueError('too many archive members')
   paths=[check(x.filename,x.file_size) for x in members]
   for x,p in zip(members,paths):
    kind=stat.S_IFMT(x.external_attr>>16)
    if kind not in (0,stat.S_IFREG,stat.S_IFDIR):raise ValueError('archive special member')
    if x.is_dir():p.mkdir(parents=True,exist_ok=True)
    else:
     p.parent.mkdir(parents=True,exist_ok=True)
     with z.open(x) as src,p.open('xb') as f:shutil.copyfileobj(src,f)
 else:
  # Official pinned Linux runtime includes local SONAME symlinks. The Python data filter
  # additionally rejects links escaping dest, special files and unsafe permissions.
  with tarfile.open(archive,'r:gz') as t:
   members=[]
   for x in t:
    check(x.name,x.size);members.append(x)
   t.extractall(dest,members=members,filter='data')
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cache',type=pathlib.Path,default=ROOT/'downloads');p.add_argument('--out',type=pathlib.Path,required=True);p.add_argument('--threads',type=int,default=4);p.add_argument('--runs',type=int,default=3);p.add_argument('--tokens',type=int,default=64);a=p.parse_args()
 system=platform.system().lower()
 if system not in ASSETS or platform.machine().lower() not in ('x86_64','amd64'):raise SystemExit('Only Windows x64 and Linux x64 are supported.')
 if not valid_args(a.runs,a.threads,a.tokens) or a.out.exists():raise SystemExit('invalid arguments or output already exists')
 a.cache=a.cache.resolve();a.cache.mkdir(parents=True,exist_ok=True)
 name,digest,exe,size=ASSETS[system]; archive=a.cache/name;model=a.cache/'model.gguf'
 fetch(BASE+name,archive,digest,size);fetch(MODEL,model,MODEL_HASH,MODEL_BYTES)
 with tempfile.TemporaryDirectory(prefix='impulse-runtime-',dir=a.cache) as td:
  runtime=pathlib.Path(td)/'runtime';unpack(archive,runtime)
  matches=list(runtime.rglob(exe))
  if len(matches)!=1 or not matches[0].is_file() or matches[0].is_symlink():raise ValueError('expected one server binary in pinned archive')
  print('Pinned runtime and model verified; runtime archive SHA-256:',digest,flush=True)
  code=subprocess.run([sys.executable,str(ROOT/'warmbench.py'),'--server',str(matches[0]),'--model',str(model),'--archive-sha256',digest,'--out',str(a.out.resolve()),'--threads',str(a.threads),'--runs',str(a.runs),'--tokens',str(a.tokens)],env=clean_env()).returncode
  if code!=0:raise SystemExit('benchmark failed; no public export is permitted')
if __name__=='__main__':
 try:main()
 except Exception as e:raise SystemExit(f'reproduction failed ({type(e).__name__}); no URLs, credentials or paths emitted') from None
