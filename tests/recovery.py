"""Exercise SIGKILL, broker outage, outbox replay and a real duplicate Kafka record."""
from support import *


def main():
    ready()
    admin,buyer=account(True),account()
    sku=product(admin,3)
    key=unique()
    try:
        compose("stop","-t","5","kafka")
        status,order=buy(buyer,sku,key)
        assert status==200,order
        oid=order["id"]
        event=int(sql(f"SELECT id FROM outbox WHERE order_id='{oid}' AND sent_at IS NULL"))
        # Kill the application process while this committed event cannot be acknowledged.
        compose("kill","-s","SIGKILL","app")
        assert sql(f"SELECT stock FROM products WHERE id={sku}")=="2"
    finally:
        compose("start","kafka")
        compose("start","app")
    ready()
    status,replay=buy(buyer,sku,key)
    assert status==200 and replay["id"]==oid
    eventually(lambda:sql(f"SELECT COUNT(*) FROM audit_events JOIN outbox ON event_id=id WHERE id={event} AND sent_at IS NOT NULL")=="1")
    def deliveries():
        raw=ok("/actuator/prometheus",token=admin)
        return float(next(line.split()[-1] for line in raw.splitlines() if line.startswith("tradeflow_consumer_deliveries_total ")))
    before=deliveries()
    compose("exec","-T","kafka","/opt/kafka/bin/kafka-console-producer.sh","--bootstrap-server","kafka:9092","--topic","tradeflow.order-events.v1",stdin=(str(event)+"\n")*3)
    eventually(lambda:deliveries()>=before+3)
    assert sql(f"SELECT COUNT(*) FROM audit_events WHERE event_id={event}")=="1"
    assert sql(f"SELECT COUNT(*) FROM orders WHERE product_id={sku}")=="1"
    result={"broker_stopped_before_commit":True,"signal":"SIGKILL","retried_order_same_id":True,
            "starting_stock":3,"ending_stock":int(sql(f"SELECT stock FROM products WHERE id={sku}")),
            "event_id":event,"extra_kafka_records":3,"deliveries_before":before,"deliveries_after":deliveries(),"audit_rows_for_event":1}
    assert result["ending_stock"]==2
    save("recovery.json",result)
    print(json.dumps(result))


if __name__=="__main__": main()

