"""Stable Windows OAuth/MCP entry; implementation lives in aoi.crm.server."""
import sys
from aoi.crm import server as _server

if __name__=='__main__':_server.main()
else:sys.modules[__name__]=_server

def __getattr__(name):return getattr(_server,name)
