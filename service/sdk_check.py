"""Optional test with the official MCP Python client (not needed on the target)."""
import asyncio
import tempfile
from pathlib import Path
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from check import test_server

async def main(c):
    for role, n in [("reader",2),("admin",29)]:
        async with httpx.AsyncClient(headers={"Authorization":"Bearer "+c.keys[role]},trust_env=False) as client:
            async with streamable_http_client(c.base+"/mcp",http_client=client) as (r,w,_):
                async with ClientSession(r,w) as session:
                    init = await session.initialize()
                    assert len((await session.list_tools()).tools)==n
                    result = await session.call_tool("resolve_semantics",{"mentions":["虚拟温度"]})
                    assert not result.isError and "虚拟温度" in result.content[0].text
                    print("SDK PASS",role,init.protocolVersion,n,"tools and query")
if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        with test_server(Path(tmp)/"state") as local:
            asyncio.run(main(local))
