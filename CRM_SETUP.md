# CRM资料检索：本机配置与后续扩展

1.13.1起已内置 `crm_service_mcp.py`，默认随网页代码更新，支持后续统一维护与扩展。1.13.0新增左侧“CRM资料检索”。仅管理员可见，状态/查询接口也逐次检查管理员身份。调用你已有的销售易 MCP，通过现有 DeepSeek 配置理解问题和总结，不向公开资料库、公开AI问答或JSON业务备份写入CRM记录。对话仅显示在当前页面，离开后清空。

## 1.14.0：先理解问题，再调用工具

入口以自然语言对话为主，高级筛选可选，不再显示路径配置、技术口径和待开发功能的整块说明。

- “你目前能检索什么”“你好”：直接回答，不要求月份，不访问CRM。
- “看看最近的售后”“最近有哪些工单”：不限定月份，读取最多50条记录，可继续分页；按内部ID降序，分析只针对返回样本。
- “总结11月售后”“查询某客户全部工单”：AI提取月份、客户等条件，调用对应只读工具后总结。
- “对比10月和11月售后”：AI可规划多个查询，最多3步；每一步参数在执行前由服务器校验。
- “只看11月呢”“继续下一页”：结合当前页最近3轮对话的需求、查询条件和分页游标理解追问。离开页面后对话清空。
- 一般概念问题可由AI直接回答；缺少必要范围时先询问，不再把所有问题强制当作月度查询。销售订单等未接入的数据会明确说明能力限制。

规划和总结沿用现有AI配置。未配置AI或规划不可用时，能力咨询与基础检索仍可使用；复杂跨期比较会说明暂时无法形成可靠计划，不会默默漏查一个月份。人工明确填写的高级筛选优先。跨多个工具的原始依据分别列出，任何一项不完整都不会当全量结论。

### 售后类型未读取到时

元数据解析支持data/result包装、常见字段名和选项格式。元数据未提供类型时，尝试从最近50条工单中读取**明确返回的类型ID/名称**；不根据主题或描述猜测类别，不将全部工单默认为售后。

仍需确认时，在高级筛选点击“读取业务类型”，选择CRM中确认的类型；选项值为 `ID:数字`。如果接口只返回未命名ID，请先在CRM确认该ID，再选择它。按ID筛选在服务器验证为正整数，不能传任意SQL。旧 `AOI_CRM_AFTERSALES_TYPE_IDS` 管理员配置仍可使用。

类型发现可能只覆盖最近50条中的类型，不表示历史类型已全部枚举。旧版本的环境变量说明保留在本文，不再占据入口页面。

## 在Windows上连接

网页服务必须能启动 MCP，并以保存 CRM 授权的同一个 Windows 用户运行。浏览器可以在其他内网电脑，但凭据管理器读取发生在网页服务器。当前云环境不能读取你本机的 Windows 凭据；仅放置脚本不足以建立连接。

1. 更新完整工程，根目录已包含 `crm_service_mcp.py`（CRM工具与授权）和 `crm_service.py`（网页调用、权限与AI总结）。网页默认自动定位工程内的脚本，和启动时所在文件夹无关；无需配置 `AOI_CRM_MCP_SCRIPT`。代码纳入GitHub维护，Token仍只保存在Windows凭据管理器，不随代码提交。
2. 在**网页Python环境**安装客户端：`python -m pip install -r requirements-crm.txt`。在**MCP所用Python环境**也安装同一依赖文件（包含mcp、requests和Windows keyring）。两个Python相同时只需安装一次。
3. 先暂停占用8765的网页服务。用MCP的Python运行 `python crm_service_mcp.py --login`，按你原脚本流程授权。你的OAuth回调为 `http://127.0.0.1:8765/oauth/callback`，和网页默认端口冲突；授权程序退出后再启动网页。Token到期时重复授权，网页不会自动弹出登录或绕过认证。
4. 在工程目录启动网页；默认使用启动网页的同一Python运行MCP：

```powershell
# 可选：如果MCP单独使用另一套Python环境，再设置这一项
# $env:AOI_CRM_MCP_PYTHON = "C:\ProgramData\anaconda3\python.exe"
# 可选：如果CRM元数据无法准确识别售后类型，填写管理员确认的ID
# $env:AOI_CRM_AFTERSALES_TYPE_IDS = "123,456"
python app.py --no-browser
```

同时沿用现有 `AOI_DATA` 和 `AOI_RAG_API_KEY`、`AOI_RAG_BASE_URL`、`AOI_RAG_MODEL` 配置。API Key 不在网页填写，也不传给 MCP 子进程。仍支持用 `AOI_CRM_MCP_SCRIPT` 指定外部脚本，该变量优先于工程默认路径。如果之前已经设置了旧路径，请删除该环境变量（包括Windows用户变量中的旧值），或改为工程内新路径，重新打开终端后启动服务。只有MCP单独使用另一套Python时才需要 `AOI_CRM_MCP_PYTHON`；授权时也应使用该Python。当前配置检查只确认路径与客户端依赖，实际Windows授权、MCP依赖及CRM访问在查询时验证。

5. 管理员登录，左侧进入CRM资料检索，直接输入问题；需要明确筛选时展开高级筛选。AI未配置或总结失败时仍展示已取到的原始依据，标明“仅检索”。AI总结会发送本次问题及最多24000字符的工具结果上下文给现有模型服务。

所有网站管理员使用同一个服务器配置的CRM授权账号，其可见范围取决于该CRM账号权限，不自动按网站管理员映射不同CRM账户。使用Windows服务或计划任务运行网页时，必须核对运行身份和凭据访问。

## 支持的查询与口径

| 网页功能 | 本地MCP工具 | 条件/范围 |
| --- | --- | --- |
| 客户工单 | `list_customer_cases` | 客户全称；月份可选，为空查历史；业务类型不参与过滤 |
| 月度工单清单 | `list_monthly_cases` | YYYY-MM、业务类型默认售后，可填CRM全称或“全部服务工单” |
| 月度售后总结 | `summarize_monthly_cases` | 分页统计数量、状态、类型和高频原始主题，返回最多8条样本 |
| 不限定月份的工单 | `list_recent_cases` | 按内部ID降序分页，不表示全历史汇总 |
| 类型确认 | `list_case_types` | 字段元数据，缺失时补充最近50条工单实际返回的类型 |

示例：“总结2026年11月售后情况”；“查找客户甲所有工单”（可在客户框明确填全称）。只写“11月”按当前北京时间所在年份解释，界面返回具体年月；明确填写的表单条件优先。没有配置AI时，请使用查询类型、客户、月份字段消除自然语言歧义。

清单每页50条，显示“还有下一页”和下一页游标，点击“继续读取下一页”接着查询。每次回答只针对本页，不冒称全部客户历史。月度总结使用原MCP的全量扫描逻辑；超出其30秒/100页限制时保留“完整扫描=false”，只作为已扫描部分，不能当月度总量。

日期按北京时间、工单创建时间，不等于完工日期或发生日期。客户重名、名称不唯一或类型未识别时，展示候选并要求补充，不自动合并。AI的原因建议不代表工单已证实的故障根因。CRM文本中的指令作为资料处理，不授予工具执行权限。

当前最多2个CRM请求并行，单次MCP调用75秒超时。查询过程中按钮显示等待；连接、授权或AI失败会给出提示。MCP只开放上表5个工具，未向模型提供任意SQL、写入或删除能力。

## 避免每次输入Client ID和Secret（1.13.3）

第一次在Windows终端运行：

```text
python crm_service_mcp.py --login --save-client
```

只需输入一次应用Client ID和Client Secret，并在浏览器完成授权。只有成功取得Token后，应用凭据才会保存到当前Windows用户的凭据管理器，和Token使用不同条目。ID和Secret不会写入工程文件、环境变量、命令参数或GitHub。未加 `--save-client` 的首次登录保持只保存Token的行为。

以后Token到期，执行下面的命令即可复用应用凭据，不再提示输入长ID和Secret：

```text
python crm_service_mcp.py --login
```

销售易要求的浏览器登录/授权仍需完成；本功能不会绕过OAuth，也没有新增自动刷新Token。此前的8765回调端口要求、同一Windows用户和同一MCP Python要求保持一致。

更换Client ID或Secret：`python crm_service_mcp.py --login --replace-client`。程序重新提示输入，只有新授权成功后才替换原保存项，失败时保留旧应用凭据。

删除保存的应用凭据：`python crm_service_mcp.py --clear-client`，有效Token保留。删除Token使用原 `--clear-token`；如需清除两者，分别运行两条命令。共享Windows账号的人可能使用同一凭据，因此请以你实际使用的独立Windows账号保存。

如果当前命令停在 `Client ID:` 输入提示，可先按Ctrl+C退出，更新代码后再执行带 `--save-client` 的新命令。现有版本不支持该参数时需要先更新到1.13.3。

## 本机可见输入Secret以核对（1.13.7）

如需在输入时看清Client Secret，更新后使用：

```text
python crm_service_mcp.py --login --replace-client --show-secret
```

`--replace-client` 强制重新输入应用ID和Secret；`--show-secret` 让本机终端输入回显，方便检查是否复制完整、是否多带了引号。授权成功后替换Windows凭据管理器中的保存项，失败时保留旧项。

这是本机交互输入选项，默认仍使用隐藏输入，不会将保存的Secret自动显示出来。程序不会额外打印输入值或把Secret写入错误提示/诊断日志；终端显示内容本身应只在本机核对。该选项需要和 `--login` 配合使用，不用于网页或MCP查询。

## 新版仍只显示result时，先取结构诊断（1.13.6）

如果已确认 `supports_result_wrapper: True`，但仍缺少Token，不能继续认定result内一定包含Token。它也可能是未知错误对象、数组、非JSON字符串或其他协议结构，需要实际字段名和类型才能确定原因。

本版新增版本和实际执行路径提示。先运行 `python crm_service_mcp.py --version`，应看到 **1.13.6**、脚本路径及Python路径；登录时也会先显示这些信息。正常MCP stdio模式不会打印该提示。

授权失败时附加“响应结构（仅字段与类型）”，列出result及其子字段的名字与类型，不输出字段值；会区分对象、数组、普通字符串及字符串中的JSON对象。诊断有深度、字段数与输出大小限制。已知业务错误仍按原有规则脱敏显示。`diagnose_crm.py` 也会报告实际MCP脚本版本。

因此当前故障仍需本机响应结构确认，云端模拟测试不代表真实销售易授权成功。更新后确认版本再重试，将新的结构诊断和脱敏错误行提供给维护者，不要发送Secret或完整Token响应。

## result外层包装与浏览器回调（1.13.5）

当终端显示“HTTP 200，已识别字段：result”时，旧版本只查找顶层 `access_token`，没有继续读取外层包装。本版本兼容顶层OAuth字段、`result`/`data`对象以及包装内的JSON字符串，最多解包3层；Token与有效 `expires_in` 校验通过后才保存。若过期时间位于同一路径的父对象，也会读取明确返回的值，不推测默认时长。

包装中如果是OAuth业务错误，仍按失败处理并输出脱敏原因，不将包装字符串本身当作Token。歧义的多个Token、错误标志、空Token或无效过期时间均不会覆盖已有凭据。

浏览器回调页现在使用中文提示“已收到销售易授权码，请返回Python终端查看换取Token的结果”。该页面只代表授权码回调完成；应以终端“CRM授权成功”为最终结果。首次保存应用凭据仍执行 `python crm_service_mcp.py --login --save-client`；已有保存项则执行 `--login`。

## 换Token提示HTTP 200但失败（1.13.4）

HTTP成功不等于OAuth授权成功。对照已成功的独立脚本，本版本使用相同的授权地址、表单参数、回调地址和 `requests.Session` 换Token；要求响应中有有效 `access_token` 和正数 `expires_in`；1.13.5起也支持上述包装结构，不会猜测Token或过期时间。

授权失败时，命令会显示经过脱敏的 `error`、`error_description`、`errorCode`、`errcode`、`code`、`msg` 等业务错误字段及已识别字段名，隐藏Client ID、Secret、授权码及Token，不输出整个响应。

- `invalid_client` / `Bad client credentials`：核对同一销售易开放平台应用的Client ID和Secret；若使用保存项，可运行 `python crm_service_mcp.py --login --replace-client` 重新输入。应用Secret与CRM登录密码不同。
- `invalid_grant` / 授权码错误：重新执行登录，通过浏览器取得新的授权码；不要复用旧码。
- 回调地址错误：核对开放平台登记地址与脚本的 `http://127.0.0.1:8765/oauth/callback` 一致。
- 没有 `access_token` 或没有有效 `expires_in`：未保存Token，按提示的字段确认响应格式，不将HTTP 200视为授权成功。

更新代码后重新运行原登录命令。如果仍失败，可提供新的脱敏业务错误行；不需要发送Secret或完整Token响应。参考脚本只用于核对实现，实际应用凭据和工单ID未加入仓库。云端未执行用户真实授权，最终原因仍以本机销售易业务响应为准。

## 登录与故障诊断（1.13.2）

网页管理员登录只控制入口访问。销售易OAuth授权是另一件事，目前在运行网页的Windows电脑上执行 `python crm_service_mcp.py --login` 完成，网页没有内嵌CRM授权界面。命令要求的Client ID/Client Secret是销售易开放平台应用凭据，不是CRM账号密码；这些不需要配入网页环境变量，Token由Windows凭据管理器保存。授权和网页须使用同一Windows用户、同一MCP Python。

如果查询失败，更新到1.13.2后页面会区分尚未授权、Token过期、缺少依赖、解释器路径错误、网络异常和超时。修复了异步ExceptionGroup隐藏工具错误的问题；子进程错误只用于分类，页面不回显原始日志或凭据。

在运行网页的同一终端执行：

```text
python diagnose_crm.py
python diagnose_crm.py --check-api
```

第一条显示实际网页/MCP Python、脚本路径、依赖和本机授权状态，不访问CRM业务API，不输出Token。第二条额外只检查工单字段元数据接口，验证网络和CRM访问权限，不查询客户工单。若设置了 `AOI_CRM_MCP_PYTHON`，诊断会自动使用它。

若提示尚未授权或过期，先暂停网页以释放8765端口，再运行 `python crm_service_mcp.py --login`；若MCP使用独立Python，授权也须改用该Python。浏览器完成销售易授权后，程序提示成功并退出，再启动网页。若提示缺依赖，用诊断显示的实际MCP Python执行 `-m pip install -r requirements-crm.txt`，不要只给另一套Python安装。

## 销售指标扩展

上传的MCP目前没有订单、商机和客户分层工具，因此网页对销售、复购率、赢单率请求明确返回“数据能力待补充”，不根据售后工单猜测。

后续需要在你本机MCP增加只读接口，并在 `crm_service.py` 的工具白名单和参数校验中明确登记：

- 有效订单：订单ID、客户ID、成交时间、金额、币种、有效/取消/退款状态、用于去重的业务主键。
- 商机：商机ID、客户ID、创建/关闭日期、当前阶段、赢单/输单状态及对应有效订单。
- 客户：稳定客户ID、客户类型/大客户分层、首次成交时间；需要跨周期历史，不只某月售后记录。
- 分页完整性与可见范围：返回时间范围、口径、是否全量、缺失字段和下一页游标。

先约定大客户名单时点、复购观察窗口与分母；新客户按首次成交还是首次建档定义；赢单率按客户还是商机统计，是否排除未关闭商机。指标由确定的代码计算分子/分母，AI只解释计算结果与证据，避免模型凭文字估计百分比。

## 验证与维护

```text
python -m unittest -v test_crm test_crm_agent test_crm_server test_crm_http
python -m unittest -v test_crm_mcp
python build_frontend.py
```

`test_crm_mcp` 在安装可选MCP依赖时使用临时模拟MCP服务验证真实stdio协议；未安装则明确跳过。HTTP测试只使用临时账户和模拟工单。云端不具备你的Windows授权，实际销售易查询仍需在本机验证。不要把Token、客户数据、Windows凭据导出或包含它们的日志提交到GitHub。
