import asyncio
from pathlib import Path
HERE = Path(__file__).resolve().parent
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(); pg=await b.new_page()
        await pg.goto((HERE / "build_manual.html").as_uri()); await pg.wait_for_timeout(500)
        await pg.pdf(path=str(HERE / "GridSetu_build_manual.pdf"), format="A4", print_background=True, margin={"top":"0","bottom":"0","left":"0","right":"0"}, prefer_css_page_size=True)
        await b.close()
asyncio.run(main())
