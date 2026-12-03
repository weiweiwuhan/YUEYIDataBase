"""Bundle the offline page into the main script so old servers need no new JS route."""
from pathlib import Path
root=Path(__file__).resolve().parent
marker='\n// OFFLINE_BUNDLE_START\n'
app=root/'static/app.js'
app.write_text(app.read_text('utf-8').split(marker)[0]+marker+(root/'static/offline.js').read_text('utf-8')+'\n// ASSISTANT_BUNDLE_START\n'+(root/'static/assistant.js').read_text('utf-8')+'\n// TECHNICAL_BUNDLE_START\n'+(root/'static/technical.js').read_text('utf-8')+'\n// KNOWLEDGE_BUNDLE_START\n'+(root/'static/knowledge.js').read_text('utf-8')+'\n// RESOURCE_BUNDLE_START\n'+(root/'static/resources.js').read_text('utf-8')+'\n// CATALOG_BUNDLE_START\n'+(root/'static/catalog.js').read_text('utf-8')+'\n// PRESALES_BUNDLE_START\n'+(root/'static/presales.js').read_text('utf-8')+'\n// PRIVATE_KNOWLEDGE_BUNDLE_START\n'+(root/'static/private_knowledge.js').read_text('utf-8')+'\n// CRM_BUNDLE_START\n'+(root/'static/crm.js').read_text('utf-8'),encoding='utf-8')
css=root/'static/style.css'
css_marker='\n/* OFFLINE_BUNDLE_START */\n'
css.write_text(css.read_text('utf-8').split(css_marker)[0]+css_marker+(root/'static/offline.css').read_text('utf-8')+'\n/* ASSISTANT_BUNDLE_START */\n'+(root/'static/assistant.css').read_text('utf-8')+'\n/* CATALOG_BUNDLE_START */\n'+(root/'static/catalog.css').read_text('utf-8')+'\n/* TECHNICAL_BUNDLE_START */\n'+(root/'static/technical.css').read_text('utf-8')+'\n/* PRESALES_BUNDLE_START */\n'+(root/'static/presales.css').read_text('utf-8')+'\n/* PRIVATE_KNOWLEDGE_BUNDLE_START */\n'+(root/'static/private_knowledge.css').read_text('utf-8')+'\n/* CRM_BUNDLE_START */\n'+(root/'static/crm.css').read_text('utf-8'),encoding='utf-8')
if __name__=='__main__':print('Frontend bundle updated')
