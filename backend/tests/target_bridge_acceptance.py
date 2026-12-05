"""Static browser via a real separate broker process; synthetic content only."""
import multiprocessing
import socket
import time

import pytest
from playwright.sync_api import Error, sync_playwright
from qaforge.target_bridge import Document, attach_static_routes, request_document, serve_connection
from qaforge.target_scope import ProposedReadScope

ORIGIN = "https://example.com"
SCOPE = ProposedReadScope(ORIGIN, ("/", "/catalog"))


def broker(path, ready, result):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
        server.bind(path)
        server.listen(2)
        server.settimeout(10)
        ready.set()
        calls=[]
        def fetch(url):
            if not SCOPE.matches(url,"GET"):
                raise ValueError("outside scope")
            calls.append(url)
            if url == ORIGIN+"/":
                return Document(200,b'<h1>Home</h1><a href="/catalog">Catalog</a><script>document.body.innerText="BAD"</script><img src="https://other.example.com/secret">')
            return Document(404,b'<h1>Missing catalog</h1><a href="/outside">Outside</a>')
        for _ in range(2):
            conn,_=server.accept()
            with conn:
                serve_connection(conn,fetch,scope=SCOPE,deadline=time.monotonic()+3)
        result.put(calls)


def run_browser(browser,tmp_path):
    path=str(tmp_path/"browser.sock")
    ctx=multiprocessing.get_context("spawn")
    ready,result=ctx.Event(),ctx.Queue()
    process=ctx.Process(target=broker,args=(path,ready,result),daemon=True)
    process.start()
    try:
        assert ready.wait(5)
        context=browser.new_context(java_script_enabled=False,service_workers="block")
        try:
            page=context.new_page()
            attach_static_routes(context,page,lambda url:request_document(path,url,deadline=time.monotonic()+3),SCOPE)
            assert page.goto(ORIGIN+"/",wait_until="load").status==200
            assert page.locator("h1").inner_text()=="Home"
            with page.expect_navigation() as navigation:
                page.get_by_role("link",name="Catalog").click()
            assert navigation.value.status==404
            assert page.locator("h1").inner_text()=="Missing catalog"
            with pytest.raises(Error):
                page.goto(ORIGIN+"/outside",timeout=3000)
            with pytest.raises(Error):
                page.goto("https://other.example.com/",timeout=3000)
        finally:
            context.close()
        assert result.get(timeout=3)==[ORIGIN+"/",ORIGIN+"/catalog"]
        process.join(3)
        assert process.exitcode==0
    finally:
        if process.is_alive():
            process.kill()
        process.join()
        process.close()
        result.close()


def test_static_bridge_browser(tmp_path):
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,chromium_sandbox=True)
        try:
            run_browser(browser,tmp_path)
        finally:
            browser.close()
