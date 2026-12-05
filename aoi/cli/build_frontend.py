"""Build static/app.js and style.css from editable static/src feature files."""
import argparse
from aoi.paths import PROJECT_ROOT

JS=[('OFFLINE','offline/offline.js'),('ASSISTANT','assistant/assistant.js'),('RETRIEVAL_EVALUATION','assistant/evaluation.js'),('TECHNICAL','knowledge/technical.js'),('KNOWLEDGE','knowledge/knowledge.js'),('RESOURCE','knowledge/resources.js'),('CATALOG','catalog/catalog.js'),('PRESALES','presales/presales.js'),('PRIVATE_KNOWLEDGE','private_knowledge/private_knowledge.js'),('CRM','crm/crm.js'),('MAINTENANCE','maintenance/maintenance.js')]
CSS=[('OFFLINE','offline/offline.css'),('ASSISTANT','assistant/assistant.css'),('CATALOG','catalog/catalog.css'),('TECHNICAL','knowledge/technical.css'),('PRESALES','presales/presales.css'),('PRIVATE_KNOWLEDGE','private_knowledge/private_knowledge.css'),('CRM','crm/crm.css'),('MAINTENANCE','maintenance/maintenance.css')]

def artifacts():
    source=PROJECT_ROOT/'static/src'
    js=(source/'core.js').read_text('utf-8').rstrip('\n')
    for label,name in JS:js+='\n// '+label+'_BUNDLE_START\n'+(source/name).read_text('utf-8')
    css=(source/'base.css').read_text('utf-8').rstrip('\n')
    for label,name in CSS:css+='\n/* '+label+'_BUNDLE_START */\n'+(source/name).read_text('utf-8')
    return {'static/app.js':js,'static/style.css':css}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--check',action='store_true');args=parser.parse_args()
    for name,content in artifacts().items():
        path=PROJECT_ROOT/name
        if args.check:
            if not path.is_file() or path.read_text('utf-8')!=content:raise SystemExit('Frontend drift: '+name+'; run python manage.py build-frontend')
        else:path.write_text(content,encoding='utf-8')
    print('Frontend bundle '+('verified' if args.check else 'updated'))

if __name__=='__main__':main()
