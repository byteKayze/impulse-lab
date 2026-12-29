#!/usr/bin/env python3
"""Independent recovery of bounded validated public CI result records."""
import base64,gzip,hashlib,io,pathlib,re,sys
FILES={"meta.json":65536,"frozen_policy.json":65536,"summary.json":65536,"trials.jsonl":589824}
def digest(x):return hashlib.sha256(x).hexdigest()
inp=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2])
assert inp.stat().st_size<=4_000_000 and not out.exists()
headers={};chunks={};complete=0
for ln in inp.read_text(encoding="utf-8").splitlines():
 if "IMPULSE_CI " not in ln:continue
 line=ln.split("IMPULSE_CI ",1)[1].strip()
 if line=="COMPLETE 4 288":complete+=1;continue
 p=line.split()
 if p[0]=="FILE":
  assert len(p)==7
  _,name,rawlen,rawsha,gzlen,gzsha,n=p
  assert name in FILES and name not in headers and 0<int(rawlen)<=FILES[name] and 0<int(gzlen)<=FILES[name]+65536 and 0<int(n)<=1024
  assert all(re.fullmatch(r"[a-f0-9]{64}",h) for h in (rawsha,gzsha))
  headers[name]=(int(rawlen),rawsha,int(gzlen),gzsha,int(n));chunks[name]={}
 elif p[0]=="CHUNK":
  assert len(p)==4
  _,name,idx,data=p
  assert name in headers and 0<len(data)<=2048 and re.fullmatch(r"[A-Za-z0-9+/]+={0,2}",data)
  i,n=map(int,idx.split("/"))
  assert n==headers[name][-1] and 1<=i<=n and i not in chunks[name]
  chunks[name][i]=data
 else:raise ValueError("unexpected record")
assert complete==1 and set(headers)==set(FILES)
assert sum(len(x) for rows in chunks.values() for x in rows.values())<=1100000
validated={}
for name,(rawlen,rawsha,gzlen,gzsha,n) in headers.items():
 assert set(chunks[name])==set(range(1,n+1))
 gz=base64.b64decode("".join(chunks[name][i] for i in range(1,n+1)),validate=True)
 assert len(gz)==gzlen and digest(gz)==gzsha
 with gzip.GzipFile(fileobj=io.BytesIO(gz),mode="rb") as f:raw=f.read(rawlen+1)
 assert len(raw)==rawlen and digest(raw)==rawsha
 validated[name]=raw
out.mkdir(mode=0o700)
for name,data in validated.items():
 (out/name).write_bytes(data);print(name,len(data),digest(data))
