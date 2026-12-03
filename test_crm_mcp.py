"""Optional stdio transport contract with a fake MCP server; never contacts CRM."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from crm_service import call

@unittest.skipUnless(importlib.util.find_spec('mcp'), 'Install requirements-crm.txt for stdio contract')
class MCPTransportTests(unittest.TestCase):
    def test_real_stdio_client_structured_result_and_whitelist(self):
        with tempfile.TemporaryDirectory() as tmp:
            script=Path(tmp)/'fixture_mcp.py'
            script.write_text('''from mcp.server.fastmcp import FastMCP
mcp=FastMCP("test-only")
@mcp.tool()
def list_monthly_cases(month:str,case_type:str="售后",page_size:int=20)->dict:
    return {"月份":month,"工单":[{"工单编号":"FAKE-STDIO"}],"还有下一页":False}
if __name__=="__main__":mcp.run(transport="stdio")
''',encoding='utf-8')
            with patch.dict(os.environ,{'AOI_CRM_MCP_SCRIPT':str(script),'AOI_CRM_MCP_PYTHON':sys.executable,'AOI_CRM_AFTERSALES_TYPE_IDS':''}):
                result=call('list_monthly_cases',{'month':'2026-11','page_size':50})
                self.assertEqual(result['工单'][0]['工单编号'],'FAKE-STDIO')
                self.assertEqual(result['月份'],'2026-11')
                with self.assertRaises(ValueError):call('delete_case',{})

    def test_bundled_server_registers_only_expected_read_tools(self):
        import asyncio
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        async def check():
            async with asyncio.timeout(20):
                async with stdio_client(StdioServerParameters(command=sys.executable,args=[str(Path(__file__).resolve().with_name('crm_service_mcp.py'))])) as streams:
                    async with ClientSession(*streams) as session:
                        await session.initialize()
                        result=await session.list_tools()
                        self.assertEqual({t.name for t in result.tools},{'list_customer_cases','list_monthly_cases','summarize_monthly_cases'})
                        self.assertTrue(all(t.annotations.readOnlyHint for t in result.tools))
                        self.assertTrue(all(t.annotations.destructiveHint is False for t in result.tools))
        asyncio.run(check())
