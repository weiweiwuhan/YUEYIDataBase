# 本地数据回退：Git stash 排查与恢复

## 已确认的仓库问题

`data/aoi.db` 和12个旧附件/缩略图从2026年11月4日初始提交起仍被Git跟踪。`.gitignore` 的 `data/` 不影响已经跟踪的文件。仓库旧库的项目4条、产品3条、资源12条、图片6条，且没有账号表；启动新版会创建空账号表。这些数字只是识别线索，不是本机数据已恢复的证据。

2026年12月4日用户日志显示：更新因已跟踪的pyc冲突中止 → 执行 `git stash` → 再次 `git pull` 成功。默认stash会保存已跟踪数据库的修改，并将工作区还原为HEAD的旧库。因此这条链路高度符合“业务数据回到数周前、账号为空”的现象。新数据库可能仍在该电脑的stash对象中；云端无法读取本机stash。

之前“GitHub不保存业务数据库”的说法不适用于这个仓库：运行目录虽然在ignore规则里，初始提交里的文件仍被跟踪。

## 1. 先保全现场

停止网站及所有会写库的进程。将整个实际数据目录复制到工程外全新目录，包含上传文件、数据库、`aoi.db-wal`、`aoi.db-shm` 等现存文件。WAL可能包含尚未写入主库的新数据，不能只备份主库。

在确认副本完整前不要运行stash pop/drop/clear、reset --hard、clean、导入或覆盖数据库。不要删除wal/shm。保留本机 `.git`，stash依赖它。

## 2. 只读检查与单独导出stash

工具不导入网站app，不初始化、迁移或创建原库，不应用stash；只输出路径、记录数、时间和文件指纹。

已安装完整新版工具时可用：

```bat
python manage.py recover-data --repo F:\GithubDataBase --export-stashes F:\AOI_Stash_Recovery_20261204 --report F:\AOI_Recovery_Report_20261204.json
```

当前事故处理中建议单独下载 `aoi/cli/recover_data.py` 到临时目录运行，避免为获取工具再次更新整个工程。脚本只用Python标准库，可以直接执行：

```bat
python "%TEMP%\yueyi_recover_data.py" --repo F:\GithubDataBase --export-stashes F:\AOI_Stash_Recovery_20261204 --report F:\AOI_Recovery_Report_20261204.json
```

输出目录与报告必须不存在；工具拒绝覆盖旧结果。目录应位于工程之外。按stash原始提交标识分别保存数据库，原stash仍保留。JSON报告不包含账号名、密码、客户、业务正文或附件内容。

若stash不足，可进一步只读查找其他磁盘副本：

```bat
python "%TEMP%\yueyi_recover_data.py" --root F:\ --root D:\ --root "%USERPROFILE%" --report F:\AOI_Disk_Search_20261204.json
```

盘符不存在会记录在报告中。大型磁盘扫描可能较慢。工具不跟随目录链接，跳过Git、依赖目录和部分系统目录；不会自动检查MySQL或Windows历史版本。

## 3. 判断候选是否正确

对比账号、项目、产品、资源、图片、售后和模型测试数量，以及最晚写入时间。不是单纯选择文件最大的库。检查“复制期间文件稳定”；为false时，应停止写入后重新提取检查。

stash导出通常只有主数据库；默认stash不会收集被ignore的WAL及新附件。因此导出库可能少于最终现场数据，需要结合已保全的整个data目录。不得把旧库WAL直接套用到任意另一个数据库。

## 4. 验证后恢复

先在完整data副本中验证候选，保持附件相对路径，并使用同一运行环境。确认项目、产品、图片打开、最近录入、原管理员登录和数据库完整性后，再决定切换。不要直接stash pop，它也会应用旧源码并可能产生冲突。

如需保留运行数据在工程内，可在备份、确认恢复后对当前本机已跟踪的data文件设置skip-worktree作为临时措施；这不是备份，也不等于远程仓库已停止跟踪。长期建议将实际AOI_DATA放到工程外，例如F:\AOI_RuntimeData，所有启动/维护命令使用同一路径。

本次工具不会自动修改Git索引或删除仓库内旧库，避免下一次pull对其他电脑的数据产生删除影响。停止跟踪现存运行文件必须配合各部署电脑的保全与迁移，不应仅远程删除文件后让所有用户直接pull。


## 5. 已找到stash库：生成独立恢复副本

先核对候选数据库的账号、项目、资源数量和日期。在网站停止、完整data备份完成后使用新增的prepare命令：

```bat
python "%TEMP%\yueyi_recover_data.py" prepare --database "F:\AOI_Stash_Recovery_20261204\00_提交前缀\aoi.db" --source-data "F:\AOI_Recovery_before_restore_20261204\data" --output-data "F:\AOI_RuntimeData" --repo "F:\GithubDataBase" --expected-sha256 "报告中的主库SHA256"
```

路径与指纹以实际诊断报告为准。脚本仍只依赖Python标准库，可从Git对象单独提取，不需要先pull整个工程。

此命令：

1. 核对所选数据库的SHA256，不匹配时停止。
2. 拒绝覆盖已有目标目录；要求目标与工程、备份和导出库目录彼此独立。
3. 复制完整data备份，包括上传文件、私人资料、问答库及配置；仅不带入根目录旧aoi.db及其WAL/SHM/journal，其他模块同名数据库保留。
4. 放入已核对的stash主库；在新副本检查SQLite quick_check、外键，以及assets本地资料的存在性和已登记大小。
5. 输出recovery-verification.json。校验异常时保留副本及RECOVERY_INCOMPLETE.txt，不生成启动入口；不修改原库、附件备份或stash。
6. 通过后生成start-recovered.bat和recovery-ready.json，但不自动启动服务。账号ID和密码哈希原样保留。

该命令没有对文件内容逐一计算校验和，也未保证外部NAS、模型工程、所有模块内部引用已可访问；无本地相对路径的资源会单独列出。不要把检查通过等同于所有业务已经人工验收。

Windows上执行 `F:\AOI_RuntimeData\start-recovered.bat` 启动验证。该文件位于工程外，固定使用恢复目录作为AOI_DATA、SQLite以及生成工具时的Python解释器，网站源码仍来自原工程。保留原服务的HOST/PORT环境变量；没有HOST设置时网站默认本地监听。需要内网监听时按原部署方式设置HOST=0.0.0.0。

先用原密码登录，确认最近记录和图片/协议。成功后继续通过这个工程外启动文件运行；使用旧启动脚本却没有设置AOI_DATA，会再次读到工程内旧库。维护命令也应先 `set "AOI_DATA=F:\AOI_RuntimeData"`，避免重置到其他数据库。测试完成前保留旧data、完整备份和stash。
