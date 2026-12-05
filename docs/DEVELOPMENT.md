# AOI 数据资产平台开发与维护手册

适用版本：1.23.0。本文按现有源码解释实现，示例中的路径、名称与数据均用于学习。它不代表公司真实CRM权限、模型精度或生产并发能力已经验收。

当前 Windows 部署的数据目录、启动约定和重要历史决策见 [PROJECT.md](../PROJECT.md)。用户已确认的正常数据位于工程外 `F:\AOI_RuntimeData`；本文提及的仓库 `data/` 是代码默认路径，不能据此判断实际运行库。

阅读目标：能启动项目、找到功能代码、理解数据关系、追踪一次请求、修改一个字段、增加一个受控工具，并知道怎样验证和回滚。技术栈、依赖及术语集中放在文末附录。

## 目录

1. [系统定位与阅读顺序](#1-系统定位与阅读顺序)
2. [目录与稳定入口](#2-目录与稳定入口)
3. [运行架构与进程边界](#3-运行架构与进程边界)
4. [开发环境与启动](#4-开发环境与启动)
5. [数据模型与知识关系](#5-数据模型与知识关系)
6. [请求、权限与文件事务](#6-请求权限与文件事务)
7. [前端源码与构建](#7-前端源码与构建)
8. [AI问答与售后知识更新](#8-ai问答与售后知识更新)
9. [CRM检索与MCP](#9-crm检索与mcp)
10. [离线缺陷检测](#10-离线缺陷检测)
11. [售前方案、经验资料与私人备份](#11-售前方案经验资料与私人备份)
12. [接口与扩展实例](#12-接口与扩展实例)
13. [测试、调试与故障定位](#13-测试调试与故障定位)
14. [版本、升级与备份](#14-版本升级与备份)
15. [学习练习与维护约定](#15-学习练习与维护约定)
16. [附录：技术栈与术语](#附录技术栈与术语)

## 1. 系统定位与阅读顺序

平台把工业检测过程中的产品、项目、图片、缺陷、检测工程、协议、测试结果和售后经验连接起来。核心价值是资料有出处、判断有依据、经验有适用条件。

项目目前是模块化单体：一个Python网站服务组合多个业务模块；需要独立运行环境的MCP和视觉模型放在子进程中。HTTP入口仍集中处理部分CRUD和文件操作，各业务校验、检索、缓存与模型运行逻辑分别放在对应包中。

建议依次阅读：

| 次序 | 文件 | 要理解的问题 |
|---|---|---|
| 1 | [根入口](../app.py)、[路径定义](../aoi/paths.py) | 服务从哪里启动、默认数据放哪里 |
| 2 | [HTTP实现](../aoi/web/app.py) | 浏览器请求怎样找到对应功能 |
| 3 | [表定义](../aoi/storage/schema.py)、[字段参考](data/SCHEMA_REFERENCE.md) | 主键、外键和关联表解决什么问题 |
| 4 | [前端主逻辑](../static/src/core.js) | 表单、列表和导航怎样使用后端元数据 |
| 5 | [普通问答](../aoi/assistant/service.py)、[CRM调度](../aoi/crm/service.py) | 文档检索与结构化业务查询的区别 |
| 6 | [离线队列](../aoi/offline/queue.py)、[运行器](../aoi/offline/runner.py) | 如何隔离网页环境与GPU模型环境 |

可以先跟踪一条图片上传，再跟踪一次问答，最后阅读CRM缓存和模型队列。不要从所有文件逐行读起。

## 2. 目录与稳定入口

```text
YUEYIDataBase/
├── app.py                       网站稳定启动入口
├── crm_service_mcp.py           Windows授权/MCP稳定入口
├── manage.py                    维护命令入口
├── start*.bat / start*.sh       常用启动脚本
├── version.json                应用版本与变更说明
├── requirements.txt            网站基础依赖
├── requirements/               CRM、模型、采集和开发附加依赖
├── aoi/                        Python业务源码
│   ├── paths.py                仓库路径的唯一基础定义
│   ├── web/                    HTTP服务、通用数据操作
│   ├── storage/                表定义、字典引用维护
│   ├── security/               账号、会话和角色
│   ├── assets/                 资源目录、迁移和预览
│   ├── assistant/              BM25检索、模型调用、CSV/XLSX知识导入
│   ├── knowledge/              知识关系、术语约束、管理员私人资料
│   ├── crm/                    MCP、路由、统计、缓存、回放
│   ├── offline/                模型发现、队列、独立运行器
│   ├── presales/               相机工位与方案完整性
│   ├── catalog/                外部审核目录的导入
│   ├── collector/              独立Bossard采集工具
│   └── cli/                    维护工具实现
├── static/
│   ├── index.html              页面外壳
│   ├── app.js / style.css      生成文件，供浏览器加载
│   └── src/                    可编辑前端源码，按功能分组
├── tests/                      Python及前端回归
├── schemas/                    生成的SQL、JSON Schema及历史迁移
├── examples/                   示例数据与离线配置
├── docs/                       开发、操作和历史说明
└── data/                       默认路径；遗留文件仍被Git跟踪，实际部署使用工程外AOI_DATA
```

完整文件列表见[迁移对照](MODULE_MAP.md)。根目录仅保留少量入口，不再放所有业务文件和测试。

### 2.1 为什么保留两个根入口

用户已经用 `python app.py` 启动网站，也可能把 `crm_service_mcp.py` 的绝对路径配置进Windows环境变量。两个文件只负责转到包实现，保留这些操作方式。

正常导入旧入口时，模块别名指向真实实现，避免出现两套不同的服务全局状态。新代码应直接使用包导入：

```python
from aoi.crm.service import CRMService
from aoi.offline.queue import OfflineQueue
from aoi.storage.schema import TABLES
```

修改网站逻辑应编辑 `aoi/web/app.py`，修改CRM服务端应编辑 `aoi/crm/server.py`，不在根启动器中继续堆代码。

### 2.2 源码路径与数据路径

`PROJECT_ROOT` 来自 `aoi/paths.py` 所在位置，不依赖终端当前目录。源码移动后，默认数据仍是仓库下的 `data/`。设置 `AOI_DATA` 时，以该变量为准。

```python
from aoi.paths import PROJECT_ROOT
config_path = PROJECT_ROOT / 'examples' / 'offline_models.json'
```

新模块不要用自己的 `__file__.parent / 'data'` 推导生产数据位置，否则移动模块就可能创建另一个空数据库。模型运行器自己的相邻脚本、采集工具自己的便携配置属于另一种场景，源码中单独处理。

## 3. 运行架构与进程边界

```mermaid
flowchart TB
    Browser[浏览器：界面、表单、文件选择]
    Web[Python HTTP服务：身份、路由、事务]
    DB[(SQLite或MySQL：业务主库)]
    Files[(AOI_DATA：附件、预览、任务)]
    RAG[本地知识检索与问答]
    CRM[CRM问题规划与任务]
    MCP[本机MCP Python子进程]
    Model[独立模型Python子进程]
    AI[DeepSeek兼容API]
    SaaS[销售易开放API]
    Browser --> Web
    Web --> DB
    Web --> Files
    Web --> RAG
    RAG --> AI
    Web --> CRM
    CRM --> AI
    CRM -->|stdio| MCP
    MCP --> SaaS
    MCP --> Cache[(管理员私有CRM缓存)]
    Web --> Queue[离线队列]
    Queue --> Model
    Model --> Maps[概率图与分割结果]
    Maps --> Files
```

网站主进程处理页面请求。视觉模型可以使用另一套Python、PyTorch和GPU依赖。CRM子进程可以使用另一套Python，但读取的是服务器当前Windows用户保存的销售易授权。

浏览器所在电脑与服务器可以不同。浏览器不直接读取服务器模型权重、Windows凭据管理器或数据库文件。

主服务有线程、锁和短期状态快照。它不等同于分布式任务平台：CRM查询任务保存在内存，服务重启会丢失当前任务；离线任务另外持久化为JSON，重启时会标明中断。

## 4. 开发环境与启动

推荐Python 3.12。CRM客户端使用 `asyncio.timeout` 等能力，维护时统一用经过验证的解释器，避免网页Python与MCP Python装了不同的依赖却误认为是同一环境。

从仓库根目录操作：

```sh
python -m venv .venv
# Windows：.venv\Scripts\activate
# Linux：source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -r requirements/dev.txt -r requirements/crm.txt
python manage.py build-frontend --check
python manage.py export-contract --check
python app.py --no-browser
```

第一次建立管理员：

```sh
python manage.py users
```

批量账号工具要求密码清单放在仓库之外，避免把初始密码提交到Git：

```text
python manage.py provision-accounts --count 50 --output <仓库外的CSV文件>
```

内网访问可使用 `start-lan.bat` 或：

```sh
python app.py --host 0.0.0.0 --port 8765 --no-browser
```

`0.0.0.0` 是监听地址，其他电脑使用服务器实际内网IP访问；可达性还取决于服务器防火墙和网络配置。

MySQL启动使用 `python manage.py setup-mysql` 或现有 `start-mysql.bat`，会调用Docker Compose。业务主库的选择由 `DB_ENGINE` 及 `DB_*` 环境变量决定。网站账号不是MySQL账号，也不是CRM授权账号。

Docker部署用于网站及数据库。当前CRM授权实现依赖Windows凭据管理器，不能因网站容器启动成功就认为容器已经取得Windows授权。离线模型也需要真实可用的模型Python与文件路径。

## 5. 数据模型与知识关系

### 5.1 表定义为什么是维护入口

[aoi/storage/schema.py](../aoi/storage/schema.py) 的 `T` 是业务表元数据列表，`TABLES` 是按表名查找的索引。元数据描述字段名称、类型、长度、必填、选项、数值范围和引用。

同一套定义用于建表DDL、录入校验、前端表单元数据和JSON Schema。增加一个字段时应同时考虑旧数据库怎样迁移，不能只改网页输入框。

当前注册37张业务表；账号、会话、审计及各私有模块内部表另有定义。字段全表见[数据表参考](data/SCHEMA_REFERENCE.md)。

### 5.2 项目、产品、资源和缺陷

```mermaid
erDiagram
    projects ||--o{ project_products : 包含
    products ||--o{ project_products : 参与
    projects ||--o{ project_assets : 关联
    assets ||--o{ project_assets : 归档
    products ||--o{ asset_products : 关联
    assets ||--o{ asset_products : 描述
    assets ||--o| images : 图像信息
    images ||--o{ image_defects : 标记
    defect_types ||--o{ image_defects : 定义
    projects ||--o{ after_sales : 积累
    products ||--o{ after_sales : 涉及
    presales_plans ||--o{ presales_stations : 配置
```

一张图片对应多个缺陷，用 `image_defects` 多行表达。不要把缺陷写成一个逗号分隔文本字段，否则难以统计、解除关联和保证引用存在。

`assets` 统一登记文件身份，`images` 保存图像属性，`engineering_projects` 保存检测工程属性。资源可以属于多个项目、多个产品；文件身份与业务归属分开维护，减少重复上传。

检测工程的人工图片数量是工程统计字段，不应通过新增若干虚构图片记录来凑数。首页统计遵循实际已定义口径。

### 5.3 知识图谱如何建立

知识关系主要位于 `knowledge_links`，关系允许的实体和类型由 [contract.py](../aoi/knowledge/contract.py) 定义，由 [graph.py](../aoi/knowledge/graph.py) 验证和投影。

学习时可以把一条关系理解为：

```text
来源对象 ──关系──> 目标对象
           条件、确认状态、测试或文档依据
```

例如“某成像条件下的一组测试，为某条经验提供依据”。关系中的条件、确认状态和证据比单纯连线更重要。没有验证依据，不应因为模型生成了一句话就写成已验证知识。

图谱沿用关系数据库存储；页面上的图是对实体和关联的投影。项目上下文、可复用缺陷、材料/工艺和技术经验共同组织知识，不要求把所有知识压成单一产品树。

### 5.4 外键与删除保护

外键保护的是数据一致性。产品引用材质、图片引用缺陷时，直接删除字典会留下无法解释的记录，因此服务会阻止。

管理员应先查看引用，纠正产品材质/工艺或解除确认过的绑定，再删除字典。多态知识关系还需要业务层检查；数据库外键无法单独表达所有跨实体约束。

### 5.5 生成契约和迁移

```sh
python manage.py export-contract
python manage.py export-contract --check
```

生成目标是 `schemas/schema.mysql.sql` 与 `schemas/catalog.schema.json`。前者是建表契约，后者是交换格式；它们不能替代所有历史迁移步骤。

启动初始化和 [assets/migrations.py](../aoi/assets/migrations.py) 负责兼容处理已有库。修改字段时至少验证：旧数据保留、ID不变化、附件仍可访问、外键仍有效、失败可回滚。`schemas/migrations/` 保留历史SQL用于理解旧版本，不应反复对生产库盲目执行。

## 6. 请求、权限与文件事务

### 6.1 一次写入请求怎样执行

以保存一条普通记录为例：

1. 浏览器向 `/api/save` 提交表名、记录和可选ID。
2. HTTP层读取会话，检查是否有录入权限。
3. 表名必须来自注册表，字段必须属于该表。
4. 字段校验处理必填、类型、范围、选项及外键。
5. 执行参数化SQL，补充作者和修改记录。
6. 提交事务并使短期状态缓存失效。
7. 失败时回滚，前端显示可处理的错误。

`execute()` 统一SQLite的 `?` 占位符与MySQL的 `%s`。参数值交给驱动绑定，避免把用户文本直接拼进SQL。表名和列名来自服务端白名单。

### 6.2 角色边界

| 身份 | 典型权限 |
|---|---|
| 游客 | 读取公开业务资料和列表 |
| editor | 登录后录入、编辑和上传，受具体接口约束 |
| admin | 删除、账号管理、CRM、私人资料、导入及维护操作 |

前端隐藏按钮只是交互提示，真正授权在后端。增加删除或私有文件接口时必须在服务端校验，不能只在导航中隐藏。

密码使用PBKDF2-HMAC-SHA256和独立盐计算；会话使用随机Token并保存服务端哈希。密码明文不作为普通业务记录导出。账号和会话实现见 [security/auth.py](../aoi/security/auth.py)。

### 6.3 文件与数据库如何一起保持一致

文件系统不是数据库事务的一部分。保存记录成功但文件没写入，或重命名文件成功但数据库回滚，都会产生不一致。

当前HTTP层记录创建和重命名动作，在异常路径中清理或恢复；资源路径整理在提交前校验。维护时必须保留这些回滚路径，不要把“更新文件名”简化为仅修改某一列。

图片重命名默认保留后缀。`asset_id` 等身份关联继续使用ID，业务关系不以文件名作为唯一身份。

### 6.4 缩略图与预览

[aoi/assets/previews.py](../aoi/assets/previews.py) 使用图片、PDF首页、Office转换及视频首帧生成可重建预览。原始附件和预览分开保存。

预览失败不代表原文件丢失；排查原文件、转换依赖、人工封面引用和预览目录。Office转换与视频处理有独立超时，不能在浏览器中直接执行服务器任意命令。

## 7. 前端源码与构建

### 7.1 修改哪个文件

| 目标 | 编辑位置 |
|---|---|
| 导航、通用列表、录入、首页 | `static/src/core.js` |
| 全站基础样式 | `static/src/base.css` |
| AI问答界面 | `static/src/assistant/` |
| CRM界面、执行进度和结果 | `static/src/crm/` |
| 离线测试界面 | `static/src/offline/` |
| 知识图、资料检索与技术经验 | `static/src/knowledge/` |
| 售前方案 | `static/src/presales/` |
| 私人资料 | `static/src/private_knowledge/` |
| 外部审核目录 | `static/src/catalog/` |

`static/app.js` 和 `static/style.css` 是生成文件。直接在生成文件中修改，下一次构建会覆盖，因此要编辑 `static/src/`。

```sh
python manage.py build-frontend
python manage.py build-frontend --check
python manage.py test frontend
```

构建工具按固定顺序合并纯JavaScript和CSS，使用Python标准库，不需要Node打包器。Node用于前端逻辑回归。

### 7.2 导航顺序与权限

`core.js` 中的 `pages` 定义顺序影响左侧入口。CRM位于AI智能问答助手后面；导航渲染还会根据管理员角色过滤CRM和私人资料。

路由继续使用现有 `guide`、`crm` 等内部页面名。修改显示名称或位置时不要随意改变内部页面名，否则会影响页面切换、异步结果归属和已有自动化检查。

### 7.3 异步结果与大列表

问答和CRM界面记录页面版本或请求归属，用户切换页面、退出或再次提交后，旧请求不能覆盖新界面。新增异步功能也应检查同样的生命周期。

CRM清单默认折叠，展开后按可见行渲染，原始JSON默认只预览前20条；滚动的是已取得数据，不应每滚动一次又访问CRM。

展示用户或模型提供的文字时使用转义或 `textContent`，避免将内容直接当HTML执行。

## 8. AI问答与售后知识更新

### 8.1 当前知识从哪里来

[assistant/service.py](../aoi/assistant/service.py) 汇总：

- 已解决且有处理方案或经验的售后记录；
- 操作规范与技术经验正文、适用条件、确认状态及关联资料名称；
- 手工导入的问答知识；
- 已验证并符合条件的知识关系文档。

附件备份和文件名称登记不等于已自动理解完整PPT、视频或协议正文。当前功能边界必须以实际进入检索源的内容为准。

### 8.2 本地检索与模型生成

```mermaid
sequenceDiagram
    participant U as 用户
    participant W as 网站
    participant K as 本地知识检索
    participant L as 模型API
    U->>W: 问题与会话ID
    W->>K: 同步知识源指纹，检索相关依据
    K-->>W: 文档片段、来源和适用条件
    alt 模型可用且依据满足要求
        W->>L: 问题及有限的依据上下文
        L-->>W: 回答内容
    else 仅检索或依据不足
        W-->>U: 说明当前模式与可查依据
    end
    W-->>U: 答案、来源、反馈入口
```

[assistant/rag.py](../aoi/assistant/rag.py) 采用本地BM25式词项检索。它按词项出现、文档频率和长度计算相关性，并对中文词项作处理。当前不要求额外向量数据库或Embedding服务。

RAG的含义是先检索再把证据提供给生成模型。更新知识库是在更新可检索资料，不是在重新训练DeepSeek权重。

知识源内容指纹变化时索引可以重建；索引是可重建数据，业务库与已审核知识源才是原始依据。

### 8.3 对话、反馈和流式传输

问答历史和反馈写入 `data/rag/qa.sqlite3`，按用户和会话校验访问。普通业务JSON导出不能替代这份私有历史。

`/api/assistant/chat-stream` 使用SSE发送状态、内容和结束事件。浏览器中断后，不将中断内容保存为完整回答。CRM使用任务轮询，是另一条流程。

### 8.4 CSV/XLSX导入

[experience_import.py](../aoi/assistant/experience_import.py) 负责表头、类型、必填、重复项和来源信息。网页先生成预览，再按同一文件和预览状态确认。

导入时不要因CSV中缺少某行就删除旧记录。无法判断项目/产品身份时应明确匹配规则，不用同名文本覆盖已有对象。

维护步骤：整理已有案例 → 检查项目与产品 → 补齐现象/原因/方案/结果 → 预览导入 → 确认 → 核对知识源同步 → 使用有标准答案的问题验证。

### 8.5 模型配置

```text
AOI_RAG_API_KEY=<服务器环境中的密钥>
AOI_RAG_BASE_URL=https://api.deepseek.com
AOI_RAG_MODEL=deepseek-chat
```

配置由运行网站的进程读取。密钥不填写进CSV、Git、前端脚本或网页本地存储。模型接口采用OpenAI兼容的Chat Completions格式，具体服务由环境配置决定。

## 9. CRM检索与MCP

### 9.1 模块职责

| 文件 | 职责 |
|---|---|
| `crm/service.py` | 管理员权限、工具白名单、MCP客户端、答案组织 |
| `crm/agent.py`、`periods.py` | 意图、月份与年份、明确查询优先、澄清选择 |
| `crm/server.py` | FastMCP服务、Windows OAuth、销售易API调用 |
| `crm/order_analytics.py` | 状态核实、Decimal金额、客户和年度聚合 |
| `crm/case_analytics.py` | 工单队列、处理人与完成时间、正式问题分类 |
| `crm/activity.py` | 活动时间范围、客户/项目引用和时间线 |
| `crm/accounts.py` | 客户名称字段识别及批量兼容回退 |
| `crm/order_cache.py`、`customer_cache.py` | 原始记录与名称的私有缓存 |
| `crm/jobs.py` | 有限并发、任务所有者与执行事件 |
| `crm/replay.py` | 脱敏导出和离线回放 |

表中路径都位于 `aoi/` 下。

### 9.2 查询路线

```mermaid
sequenceDiagram
    participant B as 浏览器
    participant A as 网站任务/规划
    participant M as MCP子进程
    participant C as 私有缓存
    participant S as 销售易API
    B->>A: POST /api/crm/jobs
    A-->>B: job_id
    A->>A: 校验管理员，识别对象、时间与条件
    A->>M: initialize + call_tool
    M->>S: 读取字段元数据
    M->>C: 检查授权、字段和同步状态
    alt 需要同步
        M->>S: 自动分页或增量读取
        S-->>M: 当前授权可见记录
        M->>C: 事务提交快照
    end
    M->>M: 本地筛选、聚合、客户名称补齐
    M-->>A: 结构化事实与完整性标记
    A->>A: 程序报表或AI摘要、口径校验
    B->>A: GET /api/crm/job?id=...
    A-->>B: 进度或最终结果
```

MCP在这里是工具调用协议。网站是客户端，Python脚本是服务端，双方通过stdio传输JSON-RPC消息。销售易业务数据仍来自授权REST API。

模型可以输出受约束的JSON计划，代码校验工具名、参数和范围后再执行。执行程序、SQL与任意网络地址不交给模型自由决定。

### 9.3 工具及业务口径

主要工具为 `list_contracts`、`analyze_orders`、`analyze_service_cases`、`analyze_activity_records`，另外保留业务类型和早期分页查询工具。

订单金额按创建时间、审批通过、未取消和CNY口径核实；回款和会计收入是另一种指标。机器台数缺失时不拿订单数代替。跨年连续购买客户要从完整客户年度集合求交集，不能只对前30名求交集。

工单的完成量使用实际处理人与完成时间。创建人、负责人和实际处理人是不同角色。软件问题来自正式售后分类，清理后相同原文的出现次数也不等于语义故障根因聚类。

活动记录属于 `activityrecord`，普通活动总结没有售后类型过滤。直接客户引用和“活动→项目”引用分别保留；项目归属客户还需真实项目客户字段，不能凭正文猜测。

### 9.4 授权与Python环境

```sh
python crm_service_mcp.py --login --save-client
python manage.py diagnose-crm --check-api
```

授权Token通过Windows凭据管理器保存。MCP子进程需要以保存凭据的Windows用户运行。网页账号只控制是否允许使用入口，当前资料可见范围由服务器配置的CRM授权账号决定。

`AOI_CRM_MCP_PYTHON` 可指定MCP解释器；`AOI_CRM_MCP_SCRIPT` 可覆盖默认入口。默认入口依旧是仓库根目录兼容脚本，所以升级目录后通常无需改该变量。

`python manage.py diagnose-crm-links ...` 可验证指定客户和活动。诊断输出避免包含客户名称、记录ID值、活动正文或凭据。具体参数和统计边界见[CRM说明](crm/SETUP.md)。

### 9.5 缓存为什么可能重新同步

缓存保存原始记录，命中不依赖问题相似度。按管理员目录、CRM授权Token指纹、对象、字段列表和修改字段核对。

| 条件 | 当前行为 |
|---|---|
| 原始记录同步完成后默认300秒内 | 同一基础快照上重新筛选和计算 |
| 过期或要求最新 | 有修改字段则增量读取，水位回看5分钟 |
| 首次、字段变化、每日全量核对 | 重新全量读取 |
| 无可靠修改字段 | 过期时回退全量 |
| CRM授权Token改变 | 使用独立授权缓存 |

客户名称是独立正向缓存，默认24小时；名字读不到不做负缓存。原始活动记录仍默认5分钟。名称刷新与业务数据同步不能混为一谈。

批量名称读取最多20个ID；遇2040016可由IN切换OR等值组，最终回退到最多4并发的单条等值读取。权限或限流错误停止继续请求。默认名称读取预算180秒，未补齐数量如实返回，成功部分仍可缓存。

当前“首次/定期全量”进度文案合并了多种原因，准确触发条件看结果 `缓存状态.原因`。重启服务本身不等于删除持久缓存。

### 9.6 扫描、名称与摘要是三种完整性

- `完整扫描`：当前范围的记录是否读完。
- `客户名称完整`：匹配活动涉及的客户名是否补齐。
- `活动原文覆盖`：有限模型上下文是否覆盖全部匹配正文。

活动摘要最多输入30条按月份分配的近期样例并受字符预算限制。程序统计可以完整，而AI只看到样例；样例没有某月不等于该月没有查询。

摘要若误写为售后类型统计，或有名称却声称全部未解析，会自动重试一次；仍矛盾则保留程序事实。正文客户ID可以由本次真实关联补全名称，引用的活动后附程序核对的归属。

## 10. 离线缺陷检测

### 10.1 为什么使用独立运行器

网页处理HTTP、文件和队列；模型Python负责加载本地工程与权重。这样可以让模型环境使用单独的CUDA/PyTorch版本，并减少模型输出干扰网页协议。

`registry.py` 发现配置及检查点；`queue.py` 管理任务与文件；`runner.py` 是可直接执行的模型运行器，通过JSON行协议接收输入并返回结果。

运行器保留为独立脚本，不能随意加入依赖整个网站服务的导入。外部模型工程中的 `models`、`data`、`config` 等模块属于模型工程，不应被改造成网站包路径。

### 10.2 一个批量任务怎样执行

1. 用户选择模型及阈值，创建任务。
2. 图片分别上传，校验文件类型、大小和数量。
3. 提交后进入队列，页面轮询状态。
4. 服务启动独立模型Python，按模型配置加载检查点。
5. 逐张预测，保存概率图及结果。
6. 网页侧按阈值生成掩膜、轮廓框和红色叠加图。
7. 每张图片单独返回状态；一个文件失败不伪造成功结果。

当前每批最多200张、单图32MB、整批512MB。队列还有用户与全局任务上限，具体以代码参数为准。

### 10.3 概率图、阈值与复用

最终像素阈值在0至1范围。归一化来自当前模型概率输出，不应随意对每张图做独立最大最小拉伸，否则同一阈值会失去跨图片的意义。

有完整概率图时，可以重新分割而不重新执行昂贵推理。区域框和缺陷像素等预览指标来自最终掩膜，不能直接当成经标定的物理尺寸。

模型工程、输入尺寸、预处理、检查点格式和参数必须一致。当前统一模型的格式与历史DINOv3模型不同；不能用关闭安全加载的方式掩盖不兼容。

### 10.4 配置与验证

```sh
python manage.py configure-offline --help
python manage.py convert-checkpoint --help
```

配置写在实际AOI_DATA目录的模型注册文件中。模型Python应安装 `requirements/offline.txt` 及本地工程自己的依赖。转换检查点仅针对可信的自有训练文件，先保留原文件。

模拟预测测试验证队列与文件协议，不代表验证了真实模型召回率、显存或速度。模型验收还需要独立样本、漏检/误检口径与现场成像条件。

## 11. 售前方案、经验资料与私人备份

### 11.1 售前方案

当前一个相机对应一个工位。`presales_plans` 是方案主表，`presales_stations` 保存相机、分辨率、镜头、打光方式、角度、棱镜及光源参数，产品原图单独登记。

“倾斜打光”需要角度；角度等条件由 [presales/service.py](../aoi/presales/service.py) 校验。方案完成时要求每个工位有实验室效果图等完整性条件；上传图片本身不代表方案已经完成。

维护时要区分保存草稿与完成校验，避免用户尚未传完照片就无法保存基本信息。

### 11.2 操作规范与技术经验

技术经验可复用文档和视频。一个文件可以被不同经验引用，重命名和删除必须遵守资源身份及引用关系。预览、封面、附件是不同对象，不能因替换封面删除原始资料。

经验应记录适用条件、确认状态和依据。单次测试可支持有限范围的结论，不自动证明跨产品、跨批次稳定有效。

### 11.3 管理员私人资料

私人资料保存在 `AOI_DATA/private_knowledge/`，有独立 `vault.sqlite3`、原文件与预览。接口再次校验管理员角色，普通业务导出和公开知识库不包含这些资料。

这是管理员可访问的空间，不能把“仅管理员”误解成已经实现每个管理员之间相互不可见。需要更细粒度个人隔离时必须另行设计所有者校验。

备份包含原文件、移除附件和回收站内容。恢复时停止服务并完整备份现有目录，避免覆盖正在运行的SQLite文件。

## 12. 接口与扩展实例

### 12.1 常见接口

| 接口 | 用途 | 维护注意 |
|---|---|---|
| `GET /api/state` | 表元数据、公开业务快照和当前身份 | 不加入私有数据库记录 |
| `GET /api/records` | 表记录分页 | 表名白名单、分页上限 |
| `POST /api/save` | 新增/编辑 | 登录、字段校验和事务 |
| `POST /api/delete` | 删除 | 管理员、引用检查 |
| `POST /api/upload` | 文件上传 | 文件校验、业务关联和失败清理 |
| `POST /api/rename-image` | 图片重命名 | 保留扩展名和关联 |
| `POST /api/presales/save` | 保存方案 | 相机工位、图片引用 |
| `POST /api/presales/complete` | 完成方案 | 完整性校验 |
| `POST /api/assistant/chat-stream` | 知识问答 | SSE、用户会话隔离 |
| `POST /api/after-sales/import-preview` | 售后导入预览 | 文件/快照绑定 |
| `POST /api/crm/jobs` | 创建CRM后台查询 | 管理员、任务上限 |
| `GET /api/crm/job` | 查询CRM进度和结果 | 任务所有者校验 |
| `POST /api/offline/jobs` | 创建离线预测任务 | 模型可用性、参数范围 |
| `POST /api/offline/resegment` | 用已有概率图重新分割 | 图片/任务归属 |
| `/api/private-knowledge/*` | 私人资料与备份 | 管理员，文件不走公开资源接口 |

这是一张定位表，完整参数与状态处理以 `aoi/web/app.py` 及对应模块为准。新增功能优先复用当前接口边界，不直接开放任意SQL执行入口。

### 12.2 练习：为测试记录增加可选备注字段

这是开发练习，不表示当前已经新增该字段。

1. 在 `aoi/storage/schema.py` 中找到 `model_tests`，设计字段名、含义、长度及是否可空。
2. 查看初始化和迁移，给已有数据库补字段时保留原记录。
3. 找到前端测试记录表单与详情，加入录入及展示。
4. 如果备注需要参与搜索，明确搜索范围和索引成本。
5. 生成SQL/JSON契约，增加保存、空值、长度越界和旧库迁移检查。
6. 构建前端，使用临时数据库跑HTTP流程。
7. 更新字段参考、版本与变更说明。

为什么不能只加输入框：后端可能拒绝未知字段，数据库可能没有该列，导出也可能丢失它。

### 12.3 练习：增加一个CRM分析维度

增加“按机型统计”一类能力时，应先确认CRM对象、真实字段和业务定义。字段缺失时返回未确认状态。

推荐顺序：确认字段 → 数据层读取和缓存 → Python聚合 → 工具参数/白名单 → 意图路由 → 结果展示 → 失败与完整性回归。

不要为每一句自然语言写一个函数。一个通用工具可以接收时间、维度和筛选条件，服务多种问法；工具仍应保持明确、受控的输入与输出。

### 12.4 练习：增加一个本地模型后端

需要定义模型发现、配置验证、加载、预处理、推理、概率图输出和错误信息。模型输出应适配运行器协议，再由已有队列处理上传与渲染。

先用很小的可信模型或固定输出测试协议，再接真实权重。记录原始输入、预处理版本和阈值，避免网页与本地脚本给出不同结果却没有可比较依据。

## 13. 测试、调试与故障定位

### 13.1 常用命令

```sh
python manage.py test
python manage.py test python
python manage.py test frontend
python manage.py build-frontend --check
python manage.py export-contract --check
python -m unittest tests.crm.test_crm_customer_e2e -v
python -m unittest tests.offline.test_offline -v
```

测试按领域放在 `tests/`：CRM、问答、离线、HTTP、数据迁移、资源、售前、知识和采集。前端隔离逻辑检查位于 `tests/frontend/`，SQL旧库样例位于 `tests/fixtures/`。

HTTP和数据库测试使用临时目录。CRM整链路测试使用真实MCP子进程及本地模拟HTTP服务，重现批量2040016、短页、名称补齐和缓存；没有使用公司真实授权。可选真实模型测试需要本地工程和环境，缺少时跳过。

### 13.2 发现错误先定位到层

| 现象 | 首先检查 |
|---|---|
| 页面没有新入口 | 前端源码、构建结果、服务进程、浏览器刷新、角色 |
| 更新后看到空业务库 | AOI_DATA、启动目录与默认路径，不先导入示例 |
| 上传后记录未保存 | HTTP返回、文件校验、数据库回滚、完整性条件 |
| 文档可以下载但没封面 | 预览缓存、Office/PDF依赖、转换超时 |
| 问答只有检索结果 | 模型配置、依据是否足够、网络与接口模式 |
| CRM单条成功而批量失败 | 批量策略、业务码、回退与最终补齐数 |
| CRM反复全量 | Token、字段签名、修改时间、有效期和每日核对 |
| 预测一直排队 | 队列状态、模型Python、权重与模型工程 |
| 删除被阻止 | 实际引用与知识证据，不直接关闭外键 |

### 13.3 调试数据与凭据

不能把生产数据库、上传文件、真实检查点、客户金额、Token或密钥提交成测试样例。优先构造最小合成案例；需要真实问题分布时使用CRM脱敏回放并检查输出。

日志应记录阶段、字段、错误类别和完整性，避免打印Authorization、整个响应正文或本机凭据。

### 13.4 调试与验证的边界

单元测试通过说明局部逻辑符合样例。HTTP测试检查接口和权限。MCP模拟测试检查进程、协议、缓存与规划。浏览器测试检查真实布局和交互。公司CRM权限、GPU性能、模型效果、MySQL生产迁移与部署还需要对应环境验证。

不要把某一条客户可读，推断为全部批量路径都已验证；也不要把一次模型测试的好结果推断为长期生产稳定。

## 14. 版本、升级与备份

`version.json` 是网页版本与更新时间来源。CRM入口另有 `MCP_SCRIPT_VERSION`，用于识别是否仍启动了其他旧脚本；发布时保持一致。

本次是源码目录迁移，不迁移生产数据位置。已有AOI_DATA目录与默认 `data/` 保持语义；CRM授权继续在Windows凭据管理器。

升级流程：

1. 确认实际AOI_DATA和数据库引擎，做可恢复备份。
2. 停止旧服务进程，完整拉取所有新增、移动和删除的文件。
3. 更新对应Python环境的依赖。
4. 构建检查前端、检查生成契约，启动新服务。
5. 核对网页版本，登录、读取已有记录和原文件，再做少量录入验证。
6. 发生异常先保留日志及备份，回退代码与数据应按迁移实际情况处理。

普通业务JSON、MySQL SQL导出、AOI_DATA目录备份是不同产物。JSON不是原始附件、问答历史、CRM缓存与私人资料的完整备份。SQLite在运行时还有WAL等文件，使用停机备份或数据库备份方法保证一致。

Git同步只更新代码。它不等于网站服务已重启、Windows环境变量已刷新或网站已发布。当前仓库测试通过也不自动执行部署。

## 15. 学习练习与维护约定

### 15.1 四条请求阅读练习

- 找到一次普通保存，从表单追到 `validate()`、`save()` 与提交；解释失败为何回滚。
- 找到一次售后导入，从CSV表头追到预览令牌、确认写入和知识源指纹。
- 找到一次CRM双月总结，列出计划参数、缓存决定、聚合字段和AI样例覆盖。
- 找到一次离线批量任务，说明为什么模型Python可以与网站Python不同。

完成标准不是记住函数名，而是能指出输入、输出、副作用、权限和失败处理分别在哪里。

### 15.2 提交前的维护约定

- 修改可编辑源码，生成前端及数据契约后一起提交。
- 新增业务模块放入对应包，禁止重新把实现文件堆到根目录。
- 新增维护工具登记到 `aoi/cli/__init__.py` 的明确命令表。
- 文件引用与函数导入使用新包位置；旧入口仅做兼容启动。
- 修复数据完整性问题时增加能重现该失败的检查，不只测试理想输入。
- 在开发文档中把已实现能力、模拟验证与仍需现场验证分开说明。

### 15.3 架构进一步扩展的判断

如果数据量和访问量增长，应先测量具体瓶颈：大快照、磁盘预览、模型推理、外部API还是模型摘要。需要多服务进程时再设计共享队列、任务持久化、分布式锁和缓存一致性。

现有知识关系可以逐步增加条件和证据；更换专用图数据库应由查询需求驱动。现有BM25可逐步比较混合检索，但先建立有标准答案的评估集，证明改动提高了检索和回答质量。

## 附录：技术栈与术语

以下是现有代码采用的技术，不表示每台运行电脑都安装了全部可选项。依赖范围在requirements文件中，实际安装版本应在运行环境记录。

### A. 依赖与使用位置

| 技术 | 类型/依赖文件 | 用在何处 | 为什么使用 |
|---|---|---|---|
| Python 3.12 | 推荐开发解释器 | 网站、脚本、测试 | 同一语言处理HTTP、数据与模型接口 |
| `http.server` | Python标准库 | `aoi/web/app.py` | 轻量HTTP服务和自定义路由 |
| 原生JavaScript、HTML、CSS | 浏览器能力 | `static/src/` | 表单、预览、交互和任务状态 |
| Node.js | 开发工具 | 前端回归 | 在隔离DOM环境检查页面逻辑 |
| SQLite / `sqlite3` | Python标准库 | 主库可选、RAG历史、私人资料、缓存 | 本机持久化、事务和索引 |
| MySQL 8 / PyMySQL | `requirements.txt` | 主业务库可选 | 多客户端共享数据库与服务部署 |
| SQL、外键、唯一索引 | 数据库能力 | 表与关联 | 保证身份、引用和去重规则 |
| `threading`、`queue` | Python标准库 | HTTP、任务和离线队列 | 控制后台工作与并发 |
| `subprocess` | Python标准库 | MCP、模型、文档转换 | 隔离环境并执行明确命令 |
| `asyncio` | Python标准库 | MCP客户端 | 异步会话和超时 |
| MCP SDK / FastMCP | `requirements/crm.txt`，mcp >=1.12,<2 | CRM客户端与服务端 | 工具参数、调用和进度协议 |
| AnyIO | MCP相关依赖 | MCP线程桥接 | 同步业务与异步协议之间协作 |
| Requests | `requirements/crm.txt`，>=2.32,<3 | 销售易REST API | 授权HTTP读取与超时控制 |
| Keyring / Windows Vault | Windows条件依赖 | CRM凭据 | 避免把Token放入公开配置文件 |
| OAuth 2.0授权码 | 销售易授权协议 | 本机登录 | 用户授权后取得API Token |
| DeepSeek兼容API | 外部服务配置 | 问答、CRM规划和摘要 | 依据上下文生成文字与受控计划 |
| BM25式词项检索 | 当前自有Python实现 | 本地知识索引 | 在本机寻找相关案例和规范 |
| Pillow | `requirements.txt`，>=10,<13 | 图片验证、缩略图、叠加图 | 处理常见图像格式 |
| NumPy / SciPy | `requirements.txt` | 概率图、掩膜、连通区域 | 数组计算与区域分析 |
| PyMuPDF | `requirements.txt`，>=1.24,<2 | PDF首页与阅读预览 | 本地解析和渲染PDF |
| LibreOffice | 外部程序 | Office文档转PDF | 为PPT/文档生成预览 |
| FFmpeg | 外部程序 | 视频封面与媒体处理 | 处理视频帧 |
| openpyxl | `requirements.txt`，>=3.1,<4 | 审核Excel、知识导入 | 读写XLSX与图片嵌入 |
| PyTorch / torchvision | `requirements/offline.txt` | 模型Python | 加载并执行视觉模型 |
| safetensors | 模型可选依赖 | 基础权重 | 读取模型工程使用的权重格式 |
| Playwright / Chromium | 采集或浏览器验证附加依赖 | 动态公开目录、UI验证 | 执行真实浏览器交互 |
| lxml | `requirements/dev.txt` | 离线HTML解析样例 | 验证采集解析逻辑 |
| python-docx / python-pptx | `requirements/dev.txt` | 文档测试样例 | 生成真实Office测试文件 |
| unittest | Python标准库 | `tests/` | 回归与集成检查 |
| Docker Compose | 部署工具 | `compose.yaml` | 组合网站和MySQL服务 |
| GitHub Actions | CI | `.github/workflows/check.yml` | 持续回归、契约和构建检查 |

### B. 常见术语

| 术语 | 在本项目中的含义 |
|---|---|
| CRUD | 新建、读取、修改、删除记录 |
| 主键 | 某条记录的稳定身份，如asset_id对应的资产 |
| 外键 | 引用另一表的身份，阻止悬空关联 |
| 多对多 | 一张图片多个缺陷、一份资料多个产品，用关联表表达 |
| 事务 | 一组数据库修改一起成功或一起回滚 |
| 幂等 | 同一有效导入重复执行，不应制造重复业务记录 |
| 元数据 | 描述字段和对象的结构信息，而不是客户实际内容 |
| RAG | 先检索依据，再让模型根据依据回答 |
| MCP | 规范工具如何登记、调用、传参和报告进度 |
| Agent工作流 | 理解需求、选择受控工具、执行和核对结果的流程 |
| stdio | 进程通过标准输入输出通信，不需要额外MCP网络端口 |
| SSE | 服务端逐段推送事件，用于问答流式输出 |
| 轮询 | 浏览器定期请求任务状态，CRM和离线页面采用此方式 |
| TTL | 缓存多久后需要重新检查，不等于到时立即删除原记录 |
| 水位 | 上次增量同步的时间边界，当前会回看一段时间 |
| 指纹 | 对授权或内容计算哈希，用于隔离或判断是否变化 |
| 权限范围 | 账号和接口实际允许读取的数据集合 |
| 概率图 | 每个像素的模型输出，用于阈值分割 |
| 语义分割 | 给图像像素分配类别或异常区域，不直接等于质量决策 |
| 知识证据 | 支撑某个有限条件结论的测试、文档或原始记录 |
