import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
"""
Quick test: capture the full browse_nodes/autocomplete response from GeM.
This API fires when we type in the search box.
We want to see its full JSON structure to understand what node codes it returns.
"""
import asyncio, json, subprocess, socket, time
from playwright.async_api import async_playwright

CHROME_EXE    = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
CHROME_PROFILE = r"C:\cg-eproc-chatbot\tmp_chrome_profile"
GEM_BASE       = "https://mkp.gem.gov.in"

def launch_chrome():
    subprocess.run(["taskkill","/f","/im","chrome.exe"], capture_output=True, shell=True)
    time.sleep(2)
    proc = subprocess.Popen([
        CHROME_EXE,
        "--remote-debugging-port=9222",
        "--remote-allow-origins=*",
        f"--user-data-dir={CHROME_PROFILE}",
        "--no-first-run", "--start-maximized", GEM_BASE,
    ])
    for i in range(20):
        time.sleep(1)
        try:
            with socket.create_connection(("127.0.0.1", 9222), timeout=1):
                print(f"[OK] Port 9222 ready after {i+1}s")
                break
        except (ConnectionRefusedError, OSError):
            pass
    time.sleep(2)
    return proc

async def main():
    chrome = launch_chrome()
    all_responses = []

    async with async_playwright() as pw:
        browser = await pw.chromium.connect_over_cdp("http://127.0.0.1:9222")
        print(f"[OK] Connected: Chrome {browser.version}")
        ctx = browser.contexts[0]
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        # Wait for GeM to load
        try:
            await page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            pass
        await asyncio.sleep(5)
        print(f"[OK] Page: {await page.title()}")

        # Capture ALL responses
        async def on_resp(resp):
            if resp.status == 200:
                ct = resp.headers.get("content-type","")
                if "json" in ct or "text" in ct:
                    try:
                        body = await resp.json()
                        all_responses.append({"url": resp.url, "body": body})
                        print(f"[JSON] {resp.url[:120]}")
                        # Print first 500 chars of body
                        body_str = json.dumps(body, ensure_ascii=False)[:500]
                        print(f"       Body: {body_str}")
                        print()
                    except Exception:
                        pass
        page.on("response", on_resp)

        # Type in search box - try just typing without pressing Enter to get autocomplete
        for sel in ["input[name='q']","input[type='search']","input[placeholder*='Search']"]:
            try:
                el = await page.query_selector(sel)
                if el:
                    print(f"[SEARCH] Found: {sel}")
                    await page.click(sel)
                    await asyncio.sleep(0.5)
                    for ch in "laptop":
                        await page.keyboard.type(ch)
                        await asyncio.sleep(0.1)
                    await asyncio.sleep(3)   # Wait for autocomplete JSON
                    print("\n--- Now pressing ENTER ---")
                    await page.keyboard.press("Enter")
                    await asyncio.sleep(20)  # Wait for search results + product API
                    break
            except Exception as ex:
                print(f"[ERR] {ex}")

        await browser.close()

    chrome.terminate()
    print(f"\n[SUMMARY] Total JSON responses captured: {len(all_responses)}")
    for r in all_responses:
        print(f"  URL: {r['url'][:100]}")
        print(f"  Keys: {list(r['body'].keys()) if isinstance(r['body'], dict) else type(r['body']).__name__}")

asyncio.run(main())
