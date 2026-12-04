"""Run Python and frontend regressions from the repository root."""
import argparse
import subprocess
import sys
from aoi.paths import PROJECT_ROOT

def main():
    parser=argparse.ArgumentParser();parser.add_argument('suite',nargs='?',choices=('all','python','frontend'),default='all');args=parser.parse_args()
    if args.suite in ('all','python'):
        subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-t','.','-p','test_*.py','-q'],cwd=PROJECT_ROOT,check=True)
    if args.suite in ('all','frontend'):
        for path in sorted((PROJECT_ROOT/'tests/frontend').glob('test_*.js')):subprocess.run(['node',str(path)],cwd=PROJECT_ROOT,check=True)

if __name__=='__main__':main()
