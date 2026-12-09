"""Receipt replay, conditional capacity checks, and the operator's browser flow."""
from playwright.sync_api import sync_playwright, expect
import shutil
from support import *


def main():
    ready()
    admin,buyer=account(True),account()
    sku=product(admin,5,"入库测试 "+unique()[:6])
    path=f"/api/admin/products/{sku}/receipts"
    key=unique()
    assert request(path,"POST",{"quantity":7},buyer,key)[0]==403
    receipts=parallel(12,lambda _:ok(path,"POST",{"quantity":7},admin,key))
    assert len({r["id"] for r in receipts})==1
    assert request(path,"POST",{"quantity":1},admin,key)[0]==409
    assert ok(f"/api/products/{sku}")["stock"]==12
    # Age-independent INT boundary fixture, scoped to this new SKU.
    boundary=product(admin,1,"容量边界")
    sql(f"UPDATE products SET stock=2147483647 WHERE id={boundary}")
    status,order=buy(buyer,boundary)
    assert status==200
    assert request(f"/api/admin/products/{boundary}/receipts","POST",{"quantity":1},admin,unique())[0]==409
    ok("/api/orders/"+order["id"]+"/cancel","POST",token=buyer)
    assert ok(f"/api/products/{boundary}")["stock"]==2147483647
    sql(f"UPDATE products SET stock=1 WHERE id={boundary}")
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"))
        page=browser.new_page()
        page.goto(BASE)
        page.get_by_label("用户名").fill("operator")
        page.get_by_label("密码").fill(os.getenv("ADMIN_PASSWORD","demo-operator-2026"))
        page.get_by_role("button",name="登录",exact=True).click()
        page.get_by_role("button",name="商品库存",exact=True).click()
        name=ok(f"/api/products/{sku}")["name"]
        row=page.get_by_role("row").filter(has_text=name)
        row.get_by_role("button",name="入库",exact=True).click()
        page.get_by_label("入库数量").fill("3")
        page.get_by_role("button",name="确认入库").click()
        expect(row.get_by_role("cell").nth(3)).to_have_text("15")
        browser.close()
    save("receipts.json",{"parallel_replays":12,"initial":5,"receipt_units":7,"browser_receipt_units":3,
                          "final":15,"reserved_return_headroom":True,"buyer_denied":True})


if __name__=="__main__": main()

