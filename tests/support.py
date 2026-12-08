"""Black-box helpers for the isolated local Compose project."""
import concurrent.futures
import http.client
import json
import os
import subprocess
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8180")
ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / os.getenv("EVIDENCE_DIR", "work/results")


def unique():
    return uuid.uuid4().hex


def request(path, method="GET", body=None, token=None, key=None, client=None):
    loc = urlsplit(BASE)
    connection = client or http.client.HTTPConnection(loc.hostname, loc.port, timeout=30)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if key:
        headers["Idempotency-Key"] = key
    try:
        connection.request(method, path, json.dumps(body) if body is not None else None, headers)
        res = connection.getresponse()
        raw = res.read().decode()
        return res.status, json.loads(raw) if raw and "json" in res.getheader("Content-Type","") else raw
    finally:
        if client is None:
            connection.close()


def ok(*args, **kwargs):
    status, data = request(*args, **kwargs)
    assert 200 <= status < 300, (args[0],status,data)
    return data


def account(admin=False):
    creds = {"username":"operator","password":os.getenv("ADMIN_PASSWORD","demo-operator-2026")} if admin else {
        "username":"buyer_"+unique()[:12],"password":"local-buyer-2026"}
    if not admin:
        ok("/api/register","POST",creds)
    return ok("/api/login","POST",creds)["token"]


def product(admin,stock,name="验收专用商品"):
    return ok("/api/admin/products","POST",{"name":name,"stock":stock,"priceCents":1250},admin)["id"]


def buy(user,sku,key=None,quantity=1,client=None):
    return request("/api/orders","POST",{"productId":sku,"quantity":quantity},user,key or unique(),client)


def compose(*args, stdin=None):
    return subprocess.run(["docker","compose",*args],input=stdin,capture_output=True,text=True,
                          cwd=ROOT,check=True,timeout=150).stdout.strip()


def sql(statement):
    return compose("exec","-T","db","sh","-c",'MYSQL_PWD="$MYSQL_PASSWORD" mysql -N -B -utradeflow tradeflow',stdin=statement+";\n")


def parallel(n,fn,workers=16):
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(fn,range(n)))


def eventually(fn,timeout=90):
    limit=time.monotonic()+timeout
    last=None
    while time.monotonic()<limit:
        try:
            last=fn()
            if last:
                return last
        except (OSError,http.client.HTTPException,subprocess.SubprocessError) as exc:
            last=type(exc).__name__
        time.sleep(.4)
    raise AssertionError(("timeout",last))


def save(name,obj):
    EVIDENCE.mkdir(parents=True,exist_ok=True)
    (EVIDENCE/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n")


def ready():
    return eventually(lambda:request("/actuator/health/readiness")[0]==200 and request("/actuator/health")[0]==200)

