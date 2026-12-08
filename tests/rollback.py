"""Hold a SKU row, observe a live InnoDB waiter, then kill the app before commit."""
from support import *


def main():
    ready()
    admin,buyer=account(True),account()
    sku=product(admin,2,"事务中断")
    key=unique()
    holder=subprocess.Popen(["docker","compose","exec","-T","db","sh","-c",
        'MYSQL_PWD="$MYSQL_PASSWORD" mysql --unbuffered --batch --skip-column-names -utradeflow tradeflow'],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,cwd=ROOT)
    def waiting():
        statement="SELECT COUNT(*) FROM performance_schema.data_lock_waits w JOIN performance_schema.data_locks l ON w.BLOCKING_ENGINE_LOCK_ID=l.ENGINE_LOCK_ID WHERE l.OBJECT_SCHEMA='tradeflow' AND l.OBJECT_NAME='products'"
        value=compose("exec","-T","db","sh","-c",'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot -NB',stdin=statement+";\n")
        return int(value)>0
    try:
        holder.stdin.write(f"BEGIN; SELECT stock FROM products WHERE id={sku} FOR UPDATE;\n"); holder.stdin.flush()
        assert holder.stdout.readline().strip()=="2"
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            blocked=pool.submit(buy,buyer,sku,key)
            try:
                eventually(waiting,10)
                compose("kill","-s","SIGKILL","app")
            finally:
                holder.communicate("COMMIT;\n",timeout=10)
            try:
                response=blocked.result(timeout=10)
            except (OSError,http.client.HTTPException):
                response=(0,None)
            assert response[0]!=200
        assert int(sql(f"SELECT COUNT(*) FROM orders WHERE product_id={sku}"))==0
        assert sql(f"SELECT stock FROM products WHERE id={sku}")=="2"
    finally:
        if holder.poll() is None: holder.communicate("ROLLBACK;\n",timeout=10)
        compose("start","app")
    ready()
    status,order=buy(buyer,sku,key)
    assert status==200 and ok(f"/api/products/{sku}")["stock"]==1
    assert sql(f"SELECT COUNT(*) FROM outbox WHERE order_id='{order['id']}'")=="1"
    save("rollback.json",{"signal":"SIGKILL","observed_innodb_wait":True,"orders_after_crash":0,"stock_after_crash":2,
                         "same_request_after_restart":status,"stock_after_retry":1,"events_after_retry":1})


if __name__=="__main__": main()

