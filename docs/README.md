# 文档导航

第一次维护本项目，请先读[项目上下文](../PROJECT.md)；Codex 同时遵循[项目规范](../AGENTS.md)。理解实现时阅读[开发文档](DEVELOPMENT.md)，再按任务查找操作说明。[文件迁移表](MODULE_MAP.md)用于把旧教程中的文件名转换成新位置与命令。

| 文档 | 适用任务 |
|---|---|
| [详细开发文档](DEVELOPMENT.md) | 理解架构、源码、数据流、API、测试和技术栈 |
| [文件与命令迁移表](MODULE_MAP.md) | 从旧根目录文件找到新模块 |
| [数据表字段参考](data/SCHEMA_REFERENCE.md) | 查询表、字段、约束和关联 |
| [历史数据结构说明](data/MODEL.md) | 了解历史迁移，现状以字段参考和源码为准 |
| [CRM配置与统计口径](crm/SETUP.md) | Windows授权、MCP、缓存和业务分析 |
| [CRM脱敏回放](crm/REPLAY.md) | 本机检查、生成脱敏数据、离线复现 |
| [AI问答与知识库](assistant/GUIDE.md) | DeepSeek配置、知识导入与反馈 |
| [离线模型测试](offline/GUIDE.md) | 模型工程、检查点发现、环境和队列 |
| [并发与部署](operations/PERFORMANCE.md) | 本地服务器、账号、并发边界 |
| [审核目录导入](catalog/IMPORT.md) | 外部目录预览、去重和确认 |
| [本地采集指南](collector/GUIDE.md) | 独立采集工具参数与原理 |
| [采集接口说明](collector/API.md) | 采集函数和数据契约 |
| [历史更新记录](CHANGELOG.md) | 各版本的行为变化 |

说明中的示例路径和业务数据不是当前公司生产配置。密钥配置在运行服务的环境中，业务数据留在实际AOI_DATA目录，不写入文档或版本库。

- [数据回退与Git stash恢复排查](operations/DATA_RECOVERY.md)

- [同类公开项目对比与本工程优化](research/OPEN_SOURCE_REVIEW.md)
- [系统维护、巡检与完整备份](operations/BACKUP.md)
- [知识检索诊断与评测](assistant/EVALUATION.md)
