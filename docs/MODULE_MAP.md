# 文件与命令迁移对照

旧入口 `app.py` 和 `crm_service_mcp.py` 保留为薄启动器；以下是实现与工具的新位置。

| 旧位置 | 新位置 |
|---|---|
| `BOSSARD_COLLECTOR_API.md` | [docs/collector/API.md](collector/API.md) |
| `BOSSARD_COLLECTOR_GUIDE.md` | [docs/collector/GUIDE.md](collector/GUIDE.md) |
| `CATALOG_IMPORT.md` | [docs/catalog/IMPORT.md](catalog/IMPORT.md) |
| `CRM_REPLAY.md` | [docs/crm/REPLAY.md](crm/REPLAY.md) |
| `CRM_SETUP.md` | [docs/crm/SETUP.md](crm/SETUP.md) |
| `OFFLINE_TESTING.md` | [docs/offline/GUIDE.md](offline/GUIDE.md) |
| `PERFORMANCE.md` | [docs/operations/PERFORMANCE.md](operations/PERFORMANCE.md) |
| `RAG_ASSISTANT.md` | [docs/assistant/GUIDE.md](assistant/GUIDE.md) |
| `app.py` | [aoi/web/app.py](../aoi/web/app.py) |
| `assistant_service.py` | [aoi/assistant/service.py](../aoi/assistant/service.py) |
| `auth.py` | [aoi/security/auth.py](../aoi/security/auth.py) |
| `backfill_previews.py` | [aoi/cli/backfill_previews.py](../aoi/cli/backfill_previews.py) |
| `bossard_catalog.py` | [aoi/collector/bossard_catalog.py](../aoi/collector/bossard_catalog.py) |
| `bossard_images.py` | [aoi/collector/bossard_images.py](../aoi/collector/bossard_images.py) |
| `build_frontend.py` | [aoi/cli/build_frontend.py](../aoi/cli/build_frontend.py) |
| `catalog_import.py` | [aoi/catalog/importer.py](../aoi/catalog/importer.py) |
| `catalog_migrations.py` | [aoi/assets/migrations.py](../aoi/assets/migrations.py) |
| `catalog_storage.py` | [aoi/assets/storage.py](../aoi/assets/storage.py) |
| `configure_offline.py` | [aoi/cli/configure_offline.py](../aoi/cli/configure_offline.py) |
| `convert_checkpoint.py` | [aoi/cli/convert_checkpoint.py](../aoi/cli/convert_checkpoint.py) |
| `crm_accounts.py` | [aoi/crm/accounts.py](../aoi/crm/accounts.py) |
| `crm_activity.py` | [aoi/crm/activity.py](../aoi/crm/activity.py) |
| `crm_activity_report.py` | [aoi/crm/activity_report.py](../aoi/crm/activity_report.py) |
| `crm_agent.py` | [aoi/crm/agent.py](../aoi/crm/agent.py) |
| `crm_ai_context.py` | [aoi/crm/ai_context.py](../aoi/crm/ai_context.py) |
| `crm_case_analytics.py` | [aoi/crm/case_analytics.py](../aoi/crm/case_analytics.py) |
| `crm_case_report.py` | [aoi/crm/case_report.py](../aoi/crm/case_report.py) |
| `crm_clarification.py` | [aoi/crm/clarification.py](../aoi/crm/clarification.py) |
| `crm_customer_cache.py` | [aoi/crm/customer_cache.py](../aoi/crm/customer_cache.py) |
| `crm_dates.py` | [aoi/crm/dates.py](../aoi/crm/dates.py) |
| `crm_jobs.py` | [aoi/crm/jobs.py](../aoi/crm/jobs.py) |
| `crm_order_analytics.py` | [aoi/crm/order_analytics.py](../aoi/crm/order_analytics.py) |
| `crm_order_cache.py` | [aoi/crm/order_cache.py](../aoi/crm/order_cache.py) |
| `crm_periods.py` | [aoi/crm/periods.py](../aoi/crm/periods.py) |
| `crm_replay.py` | [aoi/crm/replay.py](../aoi/crm/replay.py) |
| `crm_service.py` | [aoi/crm/service.py](../aoi/crm/service.py) |
| `crm_service_mcp.py` | [aoi/crm/server.py](../aoi/crm/server.py) |
| `diagnose_crm.py` | [aoi/cli/diagnose_crm.py](../aoi/cli/diagnose_crm.py) |
| `diagnose_crm_data.py` | [aoi/cli/diagnose_crm_data.py](../aoi/cli/diagnose_crm_data.py) |
| `diagnose_crm_links.py` | [aoi/cli/diagnose_crm_links.py](../aoi/cli/diagnose_crm_links.py) |
| `dictionary_maintenance.py` | [aoi/storage/dictionaries.py](../aoi/storage/dictionaries.py) |
| `ensure_deps.py` | [aoi/cli/ensure_deps.py](../aoi/cli/ensure_deps.py) |
| `experience_import.py` | [aoi/assistant/experience_import.py](../aoi/assistant/experience_import.py) |
| `export_contract.py` | [aoi/cli/export_contract.py](../aoi/cli/export_contract.py) |
| `knowledge_contract.py` | [aoi/knowledge/contract.py](../aoi/knowledge/contract.py) |
| `knowledge_graph.py` | [aoi/knowledge/graph.py](../aoi/knowledge/graph.py) |
| `make_sample.py` | [aoi/cli/make_sample.py](../aoi/cli/make_sample.py) |
| `manage_users.py` | [aoi/cli/manage_users.py](../aoi/cli/manage_users.py) |
| `media_preview.py` | [aoi/assets/previews.py](../aoi/assets/previews.py) |
| `migration-v1.2.mysql.sql` | [schemas/migrations/v1.2.mysql.sql](../schemas/migrations/v1.2.mysql.sql) |
| `offline_models.example.json` | [examples/offline_models.json](../examples/offline_models.json) |
| `offline_queue.py` | [aoi/offline/queue.py](../aoi/offline/queue.py) |
| `offline_registry.py` | [aoi/offline/registry.py](../aoi/offline/registry.py) |
| `offline_runner.py` | [aoi/offline/runner.py](../aoi/offline/runner.py) |
| `presales.py` | [aoi/presales/service.py](../aoi/presales/service.py) |
| `private_knowledge.py` | [aoi/knowledge/private.py](../aoi/knowledge/private.py) |
| `provision_accounts.py` | [aoi/cli/provision_accounts.py](../aoi/cli/provision_accounts.py) |
| `rag_assistant.py` | [aoi/assistant/rag.py](../aoi/assistant/rag.py) |
| `requirements-catalog.txt` | [requirements/catalog.txt](../requirements/catalog.txt) |
| `requirements-crm.txt` | [requirements/crm.txt](../requirements/crm.txt) |
| `requirements-dev.txt` | [requirements/dev.txt](../requirements/dev.txt) |
| `requirements-offline.txt` | [requirements/offline.txt](../requirements/offline.txt) |
| `run_bossard_collector.py` | [aoi/collector/run_bossard_collector.py](../aoi/collector/run_bossard_collector.py) |
| `sample.json` | [examples/sample.json](../examples/sample.json) |
| `schema.mysql.sql` | [schemas/schema.mysql.sql](../schemas/schema.mysql.sql) |
| `schema.py` | [aoi/storage/schema.py](../aoi/storage/schema.py) |
| `setup_mysql.py` | [aoi/cli/setup_mysql.py](../aoi/cli/setup_mysql.py) |
| `static/assistant.css` | [static/src/assistant/assistant.css](../static/src/assistant/assistant.css) |
| `static/assistant.js` | [static/src/assistant/assistant.js](../static/src/assistant/assistant.js) |
| `static/catalog.css` | [static/src/catalog/catalog.css](../static/src/catalog/catalog.css) |
| `static/catalog.js` | [static/src/catalog/catalog.js](../static/src/catalog/catalog.js) |
| `static/crm.css` | [static/src/crm/crm.css](../static/src/crm/crm.css) |
| `static/crm.js` | [static/src/crm/crm.js](../static/src/crm/crm.js) |
| `static/knowledge.js` | [static/src/knowledge/knowledge.js](../static/src/knowledge/knowledge.js) |
| `static/offline.css` | [static/src/offline/offline.css](../static/src/offline/offline.css) |
| `static/offline.js` | [static/src/offline/offline.js](../static/src/offline/offline.js) |
| `static/presales.css` | [static/src/presales/presales.css](../static/src/presales/presales.css) |
| `static/presales.js` | [static/src/presales/presales.js](../static/src/presales/presales.js) |
| `static/private_knowledge.css` | [static/src/private_knowledge/private_knowledge.css](../static/src/private_knowledge/private_knowledge.css) |
| `static/private_knowledge.js` | [static/src/private_knowledge/private_knowledge.js](../static/src/private_knowledge/private_knowledge.js) |
| `static/resources.js` | [static/src/knowledge/resources.js](../static/src/knowledge/resources.js) |
| `static/technical.css` | [static/src/knowledge/technical.css](../static/src/knowledge/technical.css) |
| `static/technical.js` | [static/src/knowledge/technical.js](../static/src/knowledge/technical.js) |
| `test_app.py` | [tests/http/test_app.py](../tests/http/test_app.py) |
| `test_assistant_http.py` | [tests/http/test_assistant_http.py](../tests/http/test_assistant_http.py) |
| `test_assistant_ui.js` | [tests/frontend/test_assistant_ui.js](../tests/frontend/test_assistant_ui.js) |
| `test_bossard_catalog.py` | [tests/collector/test_bossard_catalog.py](../tests/collector/test_bossard_catalog.py) |
| `test_bossard_images.py` | [tests/collector/test_bossard_images.py](../tests/collector/test_bossard_images.py) |
| `test_bossard_runtime.py` | [tests/collector/test_bossard_runtime.py](../tests/collector/test_bossard_runtime.py) |
| `test_catalog_import.py` | [tests/catalog/test_catalog_import.py](../tests/catalog/test_catalog_import.py) |
| `test_catalog_storage.py` | [tests/catalog/test_catalog_storage.py](../tests/catalog/test_catalog_storage.py) |
| `test_catalog_ui.js` | [tests/frontend/test_catalog_ui.js](../tests/frontend/test_catalog_ui.js) |
| `test_checkpoint_conversion.py` | [tests/offline/test_checkpoint_conversion.py](../tests/offline/test_checkpoint_conversion.py) |
| `test_concurrency.py` | [tests/http/test_concurrency.py](../tests/http/test_concurrency.py) |
| `test_crm.py` | [tests/crm/test_crm.py](../tests/crm/test_crm.py) |
| `test_crm_agent.py` | [tests/crm/test_crm_agent.py](../tests/crm/test_crm_agent.py) |
| `test_crm_cache_jobs.py` | [tests/crm/test_crm_cache_jobs.py](../tests/crm/test_crm_cache_jobs.py) |
| `test_crm_case_analytics.py` | [tests/crm/test_crm_case_analytics.py](../tests/crm/test_crm_case_analytics.py) |
| `test_crm_contracts.py` | [tests/crm/test_crm_contracts.py](../tests/crm/test_crm_contracts.py) |
| `test_crm_credentials.py` | [tests/crm/test_crm_credentials.py](../tests/crm/test_crm_credentials.py) |
| `test_crm_customer_e2e.py` | [tests/crm/test_crm_customer_e2e.py](../tests/crm/test_crm_customer_e2e.py) |
| `test_crm_customer_fallback.py` | [tests/crm/test_crm_customer_fallback.py](../tests/crm/test_crm_customer_fallback.py) |
| `test_crm_customer_names.py` | [tests/crm/test_crm_customer_names.py](../tests/crm/test_crm_customer_names.py) |
| `test_crm_dates_recovery.py` | [tests/crm/test_crm_dates_recovery.py](../tests/crm/test_crm_dates_recovery.py) |
| `test_crm_errors.py` | [tests/crm/test_crm_errors.py](../tests/crm/test_crm_errors.py) |
| `test_crm_http.py` | [tests/crm/test_crm_http.py](../tests/crm/test_crm_http.py) |
| `test_crm_links.py` | [tests/crm/test_crm_links.py](../tests/crm/test_crm_links.py) |
| `test_crm_mapping.py` | [tests/crm/test_crm_mapping.py](../tests/crm/test_crm_mapping.py) |
| `test_crm_mcp.py` | [tests/crm/test_crm_mcp.py](../tests/crm/test_crm_mcp.py) |
| `test_crm_oauth.py` | [tests/crm/test_crm_oauth.py](../tests/crm/test_crm_oauth.py) |
| `test_crm_order_analytics.py` | [tests/crm/test_crm_order_analytics.py](../tests/crm/test_crm_order_analytics.py) |
| `test_crm_query_regressions.py` | [tests/crm/test_crm_query_regressions.py](../tests/crm/test_crm_query_regressions.py) |
| `test_crm_replay.py` | [tests/crm/test_crm_replay.py](../tests/crm/test_crm_replay.py) |
| `test_crm_scope_clarify.py` | [tests/crm/test_crm_scope_clarify.py](../tests/crm/test_crm_scope_clarify.py) |
| `test_crm_server.py` | [tests/crm/test_crm_server.py](../tests/crm/test_crm_server.py) |
| `test_crm_single_action_activity.py` | [tests/crm/test_crm_single_action_activity.py](../tests/crm/test_crm_single_action_activity.py) |
| `test_crm_ui.js` | [tests/frontend/test_crm_ui.js](../tests/frontend/test_crm_ui.js) |
| `test_dictionary_http.py` | [tests/storage/test_dictionary_http.py](../tests/storage/test_dictionary_http.py) |
| `test_experience_import.py` | [tests/assistant/test_experience_import.py](../tests/assistant/test_experience_import.py) |
| `test_feature_migrations.py` | [tests/storage/test_feature_migrations.py](../tests/storage/test_feature_migrations.py) |
| `test_fixtures/schema_v1_6.sqlite.sql` | [tests/fixtures/schema_v1_6.sqlite.sql](../tests/fixtures/schema_v1_6.sqlite.sql) |
| `test_image_search.js` | [tests/frontend/test_image_search.js](../tests/frontend/test_image_search.js) |
| `test_knowledge_contract.py` | [tests/knowledge/test_knowledge_contract.py](../tests/knowledge/test_knowledge_contract.py) |
| `test_knowledge_http.py` | [tests/knowledge/test_knowledge_http.py](../tests/knowledge/test_knowledge_http.py) |
| `test_media_preview.py` | [tests/assets/test_media_preview.py](../tests/assets/test_media_preview.py) |
| `test_offline.py` | [tests/offline/test_offline.py](../tests/offline/test_offline.py) |
| `test_offline_http.py` | [tests/offline/test_offline_http.py](../tests/offline/test_offline_http.py) |
| `test_offline_ui.js` | [tests/frontend/test_offline_ui.js](../tests/frontend/test_offline_ui.js) |
| `test_offline_unified.py` | [tests/offline/test_offline_unified.py](../tests/offline/test_offline_unified.py) |
| `test_presales_http.py` | [tests/presales/test_presales_http.py](../tests/presales/test_presales_http.py) |
| `test_private_knowledge_http.py` | [tests/knowledge/test_private_knowledge_http.py](../tests/knowledge/test_private_knowledge_http.py) |
| `test_rag_assistant.py` | [tests/assistant/test_rag_assistant.py](../tests/assistant/test_rag_assistant.py) |
| `test_streaming.py` | [tests/assistant/test_streaming.py](../tests/assistant/test_streaming.py) |
| `verify_knowledge.py` | [aoi/cli/verify_knowledge.py](../aoi/cli/verify_knowledge.py) |
| `数据结构说明.md` | [docs/data/MODEL.md](data/MODEL.md) |

## 维护命令

从仓库根目录运行；子命令的参数跟在命令后。

| 原命令 | 新命令 |
|---|---|
| `python verify_knowledge.py ...` | `python manage.py verify-knowledge ...` |
| `python diagnose_crm.py ...` | `python manage.py diagnose-crm ...` |
| `python diagnose_crm_data.py ...` | `python manage.py diagnose-crm-data ...` |
| `python diagnose_crm_links.py ...` | `python manage.py diagnose-crm-links ...` |
| `python setup_mysql.py ...` | `python manage.py setup-mysql ...` |
| `python provision_accounts.py ...` | `python manage.py provision-accounts ...` |
| `python manage_users.py ...` | `python manage.py users ...` |
| `python make_sample.py ...` | `python manage.py make-sample ...` |
| `python ensure_deps.py ...` | `python manage.py ensure-deps ...` |
| `python convert_checkpoint.py ...` | `python manage.py convert-checkpoint ...` |
| `python configure_offline.py ...` | `python manage.py configure-offline ...` |
| `python build_frontend.py ...` | `python manage.py build-frontend ...` |
| `python export_contract.py ...` | `python manage.py export-contract ...` |
| `python backfill_previews.py ...` | `python manage.py backfill-previews ...` |
| `python crm_replay.py ...` | `python manage.py crm-replay ...` |
| `python run_bossard_collector.py ...` | `python manage.py collect-bossard ...` |
| `python bossard_catalog.py ...` | `python manage.py bossard-catalog ...` |

新代码使用完整包导入，例如 `from aoi.crm.service import CRMService`，不通过修改 `sys.path` 查找业务模块。模型工程与独立采集脚本有自己的运行边界，见开发文档。
