"""Balanced ABBA comparison. Each round owns a new disposable Compose project."""
import csv
import math
import statistics
import threading
from collections import Counter
from contextlib import ExitStack
from datetime import datetime, timezone
import support as tf
from support import *

WORKERS, WARM, COUNT = 16, 256, 2048
SERVICES=("app","db","redis","kafka")


def snapshot(service):
    raw=compose("exec","-T",service,"sh","-c","cat /proc/1/stat /proc/1/status")
    stat,*status=raw.splitlines()
    fields=stat[stat.rindex(")")+2:].split()
    memory={line.split(":")[0]:int(line.split()[1]) for line in status if line.startswith(("VmRSS:","VmHWM:"))}
    return {"process":stat.split("(",1)[1].split(")",1)[0],"cpu_ticks":int(fields[11])+int(fields[12]),**memory}


def resources():
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        return dict(zip(SERVICES,pool.map(snapshot,SERVICES)))


def round_load(user,sku,n):
    local=threading.local()
    loc=urlsplit(tf.BASE)
    with ExitStack() as sockets:
        def send(i):
            if not hasattr(local,"conn"):
                local.conn=http.client.HTTPConnection(loc.hostname,loc.port,timeout=30)
                sockets.callback(local.conn.close)
            start=time.perf_counter_ns()
            try:
                status,_=buy(user,sku,"req-"+str(sku)+"-"+str(i),client=local.conn)
            except (OSError,http.client.HTTPException):
                status=0
            return i,status,(time.perf_counter_ns()-start)//1000
        start=time.perf_counter()
        rows=parallel(n,send,WORKERS)
        elapsed=time.perf_counter()-start
    return elapsed,rows


def run_round(mode,index,folder):
    project="tfbench"+unique()[:12]
    os.environ.update(COMPOSE_PROJECT_NAME=project,ORDER_STRATEGY=mode,ORDER_RATE="10000",PORT="18180",RESERVATION_SECONDS="900")
    # All resources under this fresh random project name belong to this round.
    assert not compose("ps","-aq")
    try:
        compose("up","-d","--no-build")
        ready()
        admin,buyer=account(True),account()
        warm_sku=product(admin,WARM,"预热")
        _,warm=round_load(buyer,warm_sku,WARM)
        assert all(s==200 for _,s,_ in warm)
        eventually(lambda:sql("SELECT COUNT(*) FROM audit_events")==str(WARM))
        sku=product(admin,COUNT,"对照实验")
        before=resources()
        elapsed,rows=round_load(buyer,sku,COUNT)
        after=resources()
        stem=f"{index}-{mode}"
        with (folder/(stem+".csv")).open("w",newline="") as f:
            writer=csv.writer(f);writer.writerow(["request","http_status","latency_us"]);writer.writerows(rows)
        statuses=Counter(status for _,status,_ in rows)
        samples=sorted(us/1000 for _,_,us in rows)
        result={"round":index,"strategy":mode,"elapsed_s":elapsed,"throughput_rps":len(rows)/elapsed,
                **{f"p{q}_ms":samples[math.ceil(len(rows)*q/100)-1] for q in (50,95,99)},
                "http_counts":dict(statuses),"error_rate":1-statuses[200]/len(rows),"before":before,"after":after,
                "cpu_cores":{s:(after[s]["cpu_ticks"]-before[s]["cpu_ticks"])/os.sysconf("SC_CLK_TCK")/elapsed for s in SERVICES}}
        assert statuses=={200:COUNT},statuses
        check=sql(f"SELECT COUNT(*),SUM(quantity),COUNT(DISTINCT request_key) FROM orders WHERE product_id={sku}")
        assert check==f"{COUNT}\t{COUNT}\t{COUNT}" and ok("/api/products/"+str(sku))["stock"]==0
        eventually(lambda:sql("SELECT COUNT(*) FROM audit_events")==str(WARM+COUNT))
        result["orders_units_distinct_keys"]=[int(x) for x in check.split()]
        result["ending_stock"]=0
        print(stem,round(result["throughput_rps"],2),"req/s",flush=True)
        return result
    finally:
        compose("down","--volumes","--timeout","5")


def main():
    os.environ["COMPOSE_FILE"]=str(ROOT/"compose.yaml")+os.pathsep+str(ROOT/"tests/compose.bench.yaml")
    tf.BASE="http://127.0.0.1:18180"
    folder=EVIDENCE/"benchmark"
    folder.mkdir(parents=True,exist_ok=True)
    metadata={"utc":datetime.now(timezone.utc).isoformat(),"workers":WORKERS,"warm":WARM,"requests":COUNT,
              "source":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"clock_ticks_per_sec":os.sysconf("SC_CLK_TCK"),
              "images":{tag:subprocess.check_output(["docker","image","inspect","-f","{{.Id}}",tag],text=True).strip()
                        for tag in ("tradeflow-app","mysql:8.4","redis:7.4-alpine","apache/kafka:3.9.1")},"rounds":[]}
    for i,mode in enumerate(("baseline","conditional","conditional","baseline"),1):
        metadata["rounds"].append(run_round(mode,i,folder))
        save("benchmark/results.json",metadata)


if __name__=="__main__": main()
