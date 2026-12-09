"""Use real form controls and Chromium. No API shortcuts for user actions."""
import shutil
from playwright.sync_api import sync_playwright, expect
from support import BASE, EVIDENCE, os, unique, save


def main():
    EVIDENCE.mkdir(parents=True,exist_ok=True)
    username="ui_"+unique()[:10]
    with sync_playwright() as runtime:
        browser=runtime.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"),headless=True)
        page=browser.new_page(viewport={"width":1360,"height":900},locale="zh-CN")
        errors=[]
        page.on("pageerror",lambda err:errors.append(str(err)))
        page.goto(BASE)
        button=lambda label:page.get_by_role("button",name=label,exact=True)
        def credentials(name,password):
            page.get_by_label("用户名").fill(name)
            page.get_by_label("密码").fill(password)
        button("注册买家账户").click()
        credentials(username,"demo-browser-2026")
        button("注册并登录").click()
        row=page.get_by_role("row").filter(has_text="岩灰便携键盘")
        def place():
            row.get_by_role("button",name="下单",exact=True).click()
            page.get_by_label("数量",exact=False).fill("1")
            button("提交订单").click()
            expect(page.get_by_role("dialog")).not_to_be_visible()
            button("我的订单").click()
            expect(button("模拟支付")).to_be_visible()
        def confirm(label):
            button(label).click()
            button("确认"+label).click()
            expect(page.get_by_role("dialog")).not_to_be_visible()
        place()
        confirm("模拟支付")
        expect(page.get_by_text("已支付",exact=True)).to_be_visible()
        page.screenshot(path=EVIDENCE/"buyer-paid.png")
        confirm("申请退款")
        expect(page.get_by_text("已退款",exact=True)).to_be_visible()
        button("商品库存").click()
        place()
        confirm("取消订单")
        expect(page.get_by_text("已取消",exact=True)).to_be_visible()
        button("退出").click()
        credentials("operator",os.getenv("ADMIN_PASSWORD","demo-operator-2026"))
        button("登录").click()
        expect(page.get_by_text("已审计事件")).to_be_visible()
        page.screenshot(path=EVIDENCE/"operations.png")
        button("商品库存").click()
        button("新增商品").click()
        name="演示商品 "+unique()[:6]
        page.get_by_label("商品名称").fill(name)
        page.get_by_label("单价（分）").fill("2890")
        page.get_by_label("初始库存").fill("23")
        button("保存商品").click()
        item=page.get_by_role("row").filter(has_text=name)
        item.get_by_role("button",name="调价").click()
        page.get_by_label("新单价（分）").fill("2990")
        button("保存价格").click()
        expect(item).to_contain_text("¥29.90")
        page.set_viewport_size({"width":390,"height":844})
        expect(button("新增商品")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not errors,errors
        save("browser.json",{"chromium":browser.version,"buyer":["register","order","pay","refund","cancel","logout"],
                             "operator":["login","desk","create product","change price"],"mobile_width":390,"page_errors":errors})
        browser.close()


if __name__=="__main__": main()

