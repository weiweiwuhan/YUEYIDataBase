"""Stable website entry point: python app.py [--host ... --port ...]."""
import sys
from aoi.web import app as _application

if __name__=='__main__':_application.main()
else:sys.modules[__name__]=_application

def __getattr__(name):return getattr(_application,name)
