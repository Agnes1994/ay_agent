"""最小复现：直接用 httpx 调 CT.gov v2 API，定位 403 来源。"""

import asyncio
import httpx


URL = "https://clinicaltrials.gov/api/v2/studies"
PARAMS = {"query.term": "semaglutide", "pageSize": 2, "format": "json"}


async def case(label: str, **kwargs) -> None:
    headers = kwargs.pop("headers", {})
    async with httpx.AsyncClient(timeout=30, headers=headers, **kwargs) as c:
        try:
            r = await c.get(URL, params=PARAMS)
            print(f"[{label}] status={r.status_code} bytes={len(r.text)} server={r.headers.get('server', '-')}")
            if r.status_code != 200:
                print(f"  body[:300]: {r.text[:300]!r}")
        except Exception as exc:
            print(f"[{label}] FAIL {type(exc).__name__}: {exc}")


async def main() -> None:
    await case("A: 无任何 header（httpx 默认 UA）")
    await case("B: AY-Agent/1.0", headers={"User-Agent": "AY-Agent/1.0"})
    await case("C: Mozilla 浏览器 UA",
               headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0"})
    await case("D: AY-Agent + Accept",
               headers={"User-Agent": "AY-Agent/1.0", "Accept": "application/json"})
    await case("E: http2=True", http2=True, headers={"User-Agent": "AY-Agent/1.0"})
    await case("F: follow_redirects=True 显式", follow_redirects=True,
               headers={"User-Agent": "AY-Agent/1.0"})


if __name__ == "__main__":
    asyncio.run(main())
