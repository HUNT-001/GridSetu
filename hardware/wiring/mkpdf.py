import asyncio
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(); pg=await b.new_page()
        await pg.goto("file:///home/claude/gridsetu/hardware/wiring/build_manual.html"); await pg.wait_for_timeout(500)
        await pg.pdf(path="/home/claude/gridsetu/hardware/wiring/GridSetu_build_manual.pdf", format="A4", print_background=True, margin={"top":"0","bottom":"0","left":"0","right":"0"}, prefer_css_page_size=True)
        await b.close()
asyncio.run(main())
