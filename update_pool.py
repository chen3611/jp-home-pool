#!/usr/bin/env python3
"""Generate clean JP residential pool yaml for proxy-provider hosting.
Runs in GitHub Actions hourly. Only public VPN Gate nodes, no credentials."""
import json, os, re, subprocess, sys, urllib.request, time
import yaml
MIRROR="https://cdn.jsdelivr.net/gh/GeorgeXie2333/vpngate-list-mirror@latest/data/vpngate.csv"
BAD_EXIT=("laud",)
urllib.request.urlretrieve(MIRROR,"vpngate-mirror.csv")
rows=[l for l in open("vpngate-mirror.csv",encoding="utf-8",errors="ignore") if not l.startswith("public-vpn-")]
open("vpngate-nopub.csv","w").writelines(rows)
env=dict(os.environ,VPNGATE_IP_CHECK_BUDGET="100")
r=subprocess.run(["python3","vpngate-auto-sub/scripts/build_clash.py","--country","JP","--top-n","80","--tcp-only","--csv","vpngate-nopub.csv","--out","vpngate-jp-wide.yaml"],capture_output=True,text=True,env=env)
if r.returncode!=0:
    print(r.stderr[-1000:]); sys.exit(1)
report=json.loads(r.stderr.strip().splitlines()[-1])
res=[x for x in report if x.get("ip_check") and not x["ip_check"]["hosting"] and not any(b in x["name"] for b in BAD_EXIT)]
keep=sorted(res,key=lambda x:x["ip_check"]["proxy"])[:30]
if len(keep)<3:
    print("too few clean",len(keep)); sys.exit(1)
body=json.dumps([{"query":x["ip"],"fields":"query,city,isp,proxy,hosting,mobile"} for x in keep]).encode()
isps=[]
for _ in range(3):
    try:
        req=urllib.request.Request("http://ip-api.com/batch",data=body,headers={"Content-Type":"application/json"})
        isps=json.load(urllib.request.urlopen(req,timeout=20)); break
    except Exception: time.sleep(3)
wide=open("vpngate-jp-wide.yaml").read()
prox=wide.split("proxies:\n",1)[1].split("\nproxy-groups:",1)[0]
blocks=[b.rstrip("\n") for b in re.split(r"(?m)(?=^  - name: )",prox) if b.strip()]
ISP_SHORT=[("Internet Initiative Japan","IIJ"),("BIGLOBE","BIGLOBE"),("Chubu Telecommunications","Chubu"),("OPTAGE","OPTAGE"),("SoftBank","SoftBank"),("Sony Network","Sony"),("JCOM","JCOM"),("NTT","NTT"),("KDDI","KDDI"),("ARTERIA","ARTERIA"),("Asahi Net","AsahiNet")]
def isp_short(isp):
    for k,v in ISP_SHORT:
        if k.lower() in (isp or "").lower(): return v
    return re.sub(r"[^A-Za-z0-9]","",(isp or "ISP").split()[0])[:10]
info={x["ip"]:r for x,r in zip(keep,isps)} if len(isps)==len(keep) else {}
def purity(x):
    r=info.get(x["ip"],{})
    bonus={"IIJ":8,"NTT":7,"BIGLOBE":6,"Chubu":6,"Sony":6,"OPTAGE":5,"JCOM":5,"AsahiNet":5,"KDDI":3,"SoftBank":0}.get(isp_short(r.get("isp")),2)
    return 90+bonus-(10 if r.get("mobile") else 0)
keep.sort(key=purity,reverse=True)
rename={}
for i,x in enumerate(keep,1):
    r=info.get(x["ip"],{}); city=re.sub(r"[^A-Za-z]","",r.get("city") or "") or "JP"
    rename[x["name"]]=f"JP-{i:02d}-{purity(x)}-{isp_short(r.get('isp'))}-{city}"
home=[]
for b in blocks:
    m=re.search(r'- name: "([^"]+)"',b)
    if m and m.group(1) in rename:
        b=b.replace(f'- name: "{m.group(1)}"',f'- name: "{rename[m.group(1)]}"',1)
        home.append(b+'\n    dialer-proxy: "前置"')
home.sort(key=lambda b:re.search(r'- name: "([^"]+)"',b).group(1))
if len(home)!=len(keep): print("assemble mismatch",len(home),len(keep)); sys.exit(1)
d=yaml.safe_load("proxies:\n"+"\n".join(home))
yaml.safe_dump(d,open("jp-home-pool.yaml","w"),allow_unicode=True,sort_keys=False)
print(json.dumps({"ok":True,"nodes":len(home)}))
