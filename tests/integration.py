"""Run against the disposable TradeFlow Compose stack. Creates isolated fixtures."""
from collections import Counter
from support import *


def main():
    ready()
    admin, buyer, outsider = account(True), account(), account()
    result={}
    sku=product(admin,12)
    detail="/api/products/"+str(sku)
    assert ok(detail)["price_cents"]==ok(detail)["price_cents"]==1250
    ok("/api/admin/products/"+str(sku),"PATCH",{"priceCents":1300},admin)
    assert ok(detail)["price_cents"]==1300
    result["cache_revision"]=ok(detail)["revision"]
    assert request("/api/admin/desk",token=buyer)[0]==403
    assert request("/api/orders")[0]==401
    assert request("/actuator/prometheus",token=buyer)[0]==403
    assert request("/api/orders","POST",{"productId":sku,"quantity":0},buyer,unique())[0]==400
    key=unique()
    repeats=parallel(16,lambda _:buy(buyer,sku,key))
    ids={body["id"] for status,body in repeats if status==200}
    assert len(ids)==1 and all(s==200 for s,_ in repeats) and ok(detail)["stock"]==11
    assert buy(buyer,sku,key,2)==(409,{"error":"KEY_REUSED"})
    oid=ids.pop()
    assert request("/api/orders/"+oid+"/pay","POST",token=outsider)[0]==404
    result["idempotency"]={"attempts":16,"orders":1,"stock_after":11}
    responses=parallel(32,lambda _:buy(buyer,sku))
    counts=Counter(s for s,_ in responses)
    assert counts=={200:11,409:21},counts
    assert all(d["error"]=="STOCK_UNAVAILABLE" for s,d in responses if s==409)
    assert ok(detail)["stock"]==0
    assert int(sql(f"SELECT COUNT(*) FROM orders WHERE product_id={sku}"))==12
    result["contention"]={"initial_remaining":11,"attempts":32,"accepted":11,"sold_out":21,"final_stock":0}
    callback="/api/admin/payments/"+oid+"/callback"
    assert request(callback,"POST",{"amountCents":1},admin)[0]==409
    callbacks=parallel(12,lambda _:ok(callback,"POST",{"amountCents":1300},admin)["state"])
    assert set(callbacks)=={"PAID"}
    refunds=parallel(12,lambda _:ok("/api/orders/"+oid+"/refund","POST",token=buyer)["state"])
    assert set(refunds)=={"REFUNDED"} and ok(detail)["stock"]==1
    assert ok(callback,"POST",{"amountCents":1300},admin)["state"]=="REFUNDED"
    assert sql(f"SELECT GROUP_CONCAT(state ORDER BY id) FROM outbox WHERE order_id='{oid}'")=="PENDING,PAID,REFUNDED"
    result["payment"]={"callbacks":12,"refunds":12,"events":["PENDING","PAID","REFUNDED"],"restocked":1}
    competitor=next(d["id"] for s,d in responses if s==200)
    states=parallel(2,lambda i:request("/api/orders/"+competitor+["/cancel","/pay"][i],"POST",token=buyer))
    assert sorted(s for s,_ in states)==[200,409]
    result["pay_cancel_race"]=[s for s,_ in states]
    # Age only our own fixture to drive the real scheduled timeout path.
    expiry=next(d["id"] for s,d in responses if s==200 and d["id"]!=competitor)
    sql(f"UPDATE orders SET created_at=NOW()-INTERVAL 1 DAY WHERE id='{expiry}'")
    eventually(lambda:sql(f"SELECT state FROM orders WHERE id='{expiry}'")=="CANCELLED")
    result["reservation_expiry"]="CANCELLED"
    aid=sql(f"SELECT account_id FROM orders WHERE id='{oid}'")
    compose("exec","-T","redis","redis-cli","SET","limit:orders:"+aid,"120","EX","1")
    assert buy(buyer,sku)[0]==429
    ok("/api/logout","POST",token=outsider)
    assert request("/api/orders",token=outsider)[0]==401
    result["authorization_and_limits"]=["401","403","owner isolation","revocation","429 at seeded window boundary"]
    save("integration.json",result)
    print(json.dumps(result,ensure_ascii=False))


if __name__=="__main__": main()

