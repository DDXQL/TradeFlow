"""Exercise buyer recovery from a stock conflict and an expired session in Chromium."""
import os
import shutil

from playwright.sync_api import expect, sync_playwright
from support import BASE, EVIDENCE, account, buy, ok, product, ready, save, unique


def main():
    ready()
    admin, other = account(True), account()
    name = "限量样品 " + unique()[:6]
    sku = product(admin, 1, name)
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 1100, "height": 780}, locale="zh-CN")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(BASE)
        button = lambda name: page.get_by_role("button", name=name, exact=True)
        username = "ui_" + unique()[:8]
        password = "fixture-browser-2026"

        def credentials():
            page.get_by_label("用户名").fill(username)
            page.get_by_label("密码").fill(password)

        credentials()
        button("登录").click()
        expect(page.get_by_role("status")).to_have_text("用户名或密码错误")
        button("注册买家账户").click()
        credentials()
        button("注册并登录").click()
        row = page.get_by_role("row").filter(has_text=name)
        row.get_by_role("button", name="下单").click()
        expect(page.get_by_role("status")).to_be_empty()
        status, order = buy(other, sku)
        assert status == 200
        button("提交订单").click()
        expect(page.get_by_role("alert")).to_have_text("库存不足，请关闭窗口并刷新商品库存")
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=EVIDENCE / "stock-conflict.png")
        button("关闭").click()
        button("刷新数据").click()
        expect(row.get_by_role("button", name="已售罄")).to_be_disabled()
        ok(f"/api/orders/{order['id']}/cancel", "POST", token=other)
        button("刷新数据").click()
        row.get_by_role("button", name="下单").click()
        # Revoke only the newly-created test session, while its order dialog is open.
        token = page.evaluate('JSON.parse(sessionStorage.getItem("tradeflow-user")).token')
        ok("/api/logout", "POST", token=token)
        button("提交订单").click()
        expect(page.get_by_role("dialog")).not_to_be_visible()
        expect(button("登录")).to_be_visible()
        expect(page.get_by_role("status")).to_have_text("登录已过期，请重新登录")
        credentials()
        button("登录").click()
        button("我的订单").click()
        expect(page.get_by_text("暂无记录")).to_be_visible()
        assert not errors, errors
        save("browser-errors.json", {"browser": browser.version, "wrong_credentials": True,
             "concurrent_sellout": True, "expired_session_dismissed_dialog": True,
             "orders_after_relogin": 0, "page_errors": errors})
        browser.close()


if __name__ == "__main__":
    main()
