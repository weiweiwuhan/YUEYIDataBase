'use strict';
const maintenanceUI={epoch:0,owner:null,status:null,job:null};
function maintenanceCurrent(epoch,owner){return page==='maintenance'&&maintenanceUI.epoch===epoch&&S.auth?.role==='admin'&&String(S.auth.id)===owner}
function maintenanceBytes(n){return Number(n||0).toLocaleString('zh-CN')+' bytes'}
function maintenanceQuote(value){if(/["\r\n%`$!&|<>^]/.test(value))throw Error('路径含特殊字符，请按操作文档在服务器配置备份参数。');return '"'+value+'"'}
async function maintenancePage(){
 const owner=String(S.auth?.id??''),epoch=++maintenanceUI.epoch;
 if(owner!==maintenanceUI.owner){maintenanceUI.owner=owner;maintenanceUI.status=null;maintenanceUI.job=null}
 if(S.auth?.role!=='admin'){$('#content').innerHTML=title('MAINTENANCE','系统维护','管理员登录后查看运行目录和资料检查。');return}
 $('#content').innerHTML=title('MAINTENANCE','系统维护','确认当前运行数据，按需检查资料完整性并准备可核验的备份。')+`<section id="maintenance-status" class="panel" aria-live="polite">正在读取运行状态…</section><section class="panel maintenance-section"><h2>资料完整性巡检</h2><p>检查资料引用、文件大小、重复候选及未引用文件。检查在后台运行，不修改资料。</p><div class="toolbar"><label class="maintenance-check"><input id="maintenance-hashes" type="checkbox">同时校验已登记的SHA256（大文件较多时耗时增加）</label><button id="maintenance-inspect" class="primary">开始巡检</button><button id="maintenance-export" hidden>导出巡检报告</button></div><div id="maintenance-progress" role="status"></div><p id="maintenance-error" class="error" role="alert"></p><div id="maintenance-results"></div></section><section class="panel maintenance-section"><h2>完整数据备份</h2><div id="maintenance-backup">正在读取备份配置…</div></section>`;
 $('#maintenance-inspect').onclick=()=>maintenanceInspect(epoch,owner);
 $('#maintenance-export').onclick=()=>{if(maintenanceUI.job?.result)download('AOI-巡检报告.json',JSON.stringify(maintenanceUI.job.result,null,2),'application/json')};
 try{
  const status=await request('/api/maintenance/status');if(!maintenanceCurrent(epoch,owner))return;
  maintenanceUI.status=status;maintenanceRenderStatus(status);maintenanceRenderBackup(status);
  if(maintenanceUI.job){maintenanceRenderJob(maintenanceUI.job);if(['queued','running'].includes(maintenanceUI.job.state))await maintenancePoll(epoch,owner,maintenanceUI.job.id)}
 }catch(error){if(maintenanceCurrent(epoch,owner))$('#maintenance-status').textContent='状态读取失败：'+error.message}
}
function maintenanceRenderStatus(status){
 const c=status.counts||{},warning=status.data_inside_project;
 $('#maintenance-status').innerHTML=`<div class="panelhead"><h2>当前服务器运行数据</h2><span class="pill">${esc(status.engine)}</span></div><dl class="maintenance-paths"><dt>实际数据目录</dt><dd><code>${esc(status.data_root)}</code></dd><dt>业务数据库</dt><dd><code>${esc(status.database_path||'MySQL服务；数据库需独立备份')}</code></dd><dt>代码目录</dt><dd><code>${esc(status.project_root)}</code></dd></dl><p class="${warning?'error':'subtle'}">${warning?'当前数据路径位于代码目录层级内，请核对Git跟踪或容器挂载，并保全实际数据。':'当前数据位于工程外，代码和运行数据分开保存。'}</p>${status.legacy_database_tracked===true?'<p class="maintenance-warning">仓库仍跟踪历史data/aoi.db；.gitignore不能保护已跟踪文件。当前运行数据以此页实际目录为准。</p>':''}<div class="maintenance-metrics">${[['项目',c.projects],['产品',c.products],['检测工程',c.engineering_projects],['资源',c.assets],['账号',c.app_users]].map(([label,n])=>`<span>${label}<b>${esc(n??'—')}</b></span>`).join('')}</div><p class="subtle">磁盘剩余 ${esc(maintenanceBytes(status.disk_free_bytes))} · 状态时间 ${esc(status.checked_at)}。仅管理员可见。</p>`;
}
function maintenanceRenderBackup(status){
 if(!status.backup_supported){$('#maintenance-backup').textContent='当前为MySQL模式，需要同时备份MySQL服务及运行目录。SQLite完整备份命令不适用。';return}
 try{
  const sep=status.project_root.includes('\\')?'\\':'/',timestamp=new Date().toLocaleString('sv-SE',{timeZone:'Asia/Shanghai'}).replace(/[-: ]/g,'').slice(0,14);
  const output=status.suggested_backup_dir+sep+'AOI-'+timestamp+'.zip';
  const command='python '+maintenanceQuote(status.project_root+sep+'manage.py')+' backup-data --data-dir '+maintenanceQuote(status.data_root)+' --output '+maintenanceQuote(output)+' --server-stopped';
  const verify='python '+maintenanceQuote(status.project_root+sep+'manage.py')+' backup-data --verify '+maintenanceQuote(output);
  $('#maintenance-backup').innerHTML=`<p>先停止网站及其他写入进程，再在服务器执行。完整备份包含业务库、附件、账号哈希、私人资料及本地缓存；外部模型、NAS与Windows授权另行保全。</p><p>工具将SQLite库与WAL合并为副本，生成逐文件清单并校验；目标必须在代码和数据目录之外，已有文件不会覆盖。</p><label>生成备份<textarea id="maintenance-backup-command" rows="4" readonly></textarea></label><label>再次核验已有备份<textarea id="maintenance-verify-command" rows="3" readonly></textarea></label><p class="subtle">恢复到全新目录验证，通过AOI_DATA切换。保留原库与备份；完整操作见仓库docs/operations/BACKUP.md。</p>`;
  $('#maintenance-backup-command').value=command;$('#maintenance-verify-command').value=verify;
 }catch(error){$('#maintenance-backup').textContent=error.message}
}
async function maintenanceInspect(epoch,owner){
 $('#maintenance-error').textContent='';$('#maintenance-inspect').disabled=true;
 try{
  const job=await request('/api/maintenance/inspect',{verify_hashes:$('#maintenance-hashes').checked});
  if(!maintenanceCurrent(epoch,owner))return;maintenanceUI.job=job;maintenanceRenderJob(job);await maintenancePoll(epoch,owner,job.id);
 }catch(error){if(maintenanceCurrent(epoch,owner))$('#maintenance-error').textContent=error.message}
 finally{if(maintenanceCurrent(epoch,owner))$('#maintenance-inspect').disabled=false}
}
async function maintenancePoll(epoch,owner,id){
 while(maintenanceCurrent(epoch,owner)){
  const job=await request('/api/maintenance/job?id='+encodeURIComponent(id));
  if(!maintenanceCurrent(epoch,owner))return;maintenanceUI.job=job;maintenanceRenderJob(job);
  if(!['queued','running'].includes(job.state))return;
  await new Promise(resolve=>setTimeout(resolve,1000));
 }
}
function maintenanceRenderJob(job){
 $('#maintenance-inspect').disabled=['queued','running'].includes(job.state);
 $('#maintenance-progress').textContent=(job.percent??0)+'% · '+job.message;
 const r=job.result;if(!r)return;
 $('#maintenance-export').hidden=false;
 const labels={unregistered_path:'未登记本地路径',unsafe_path:'路径越界或格式异常',missing_file:'文件缺失',size_mismatch:'大小不一致',invalid_registered_hash:'登记指纹无效',hash_mismatch:'SHA256不一致',unreadable_file:'文件无法读取'};
 const checks=r.database_checks||{};
 $('#maintenance-results').innerHTML=`<p>${esc(r.scope)}</p><div class="maintenance-metrics">${Object.entries(r.issue_counts||{}).map(([kind,n])=>`<span>${esc(labels[kind]||kind)}<b>${esc(n)}</b></span>`).join('')||'<span>本地资料检查<b>未发现异常</b></span>'}</div><p>SQLite快速检查：${esc(checks.quick_check?.join('；')||'当前数据库不适用')}；外键异常：${esc(checks.foreign_key_issue_count??'未执行')}；内容指纹：${r.hashes_verified?'已请求校验已登记SHA256':'未请求'}</p><details><summary>资料问题 ${esc((r.issues||[]).length)} 条${r.issues_truncated?'（仅前100条）':''}</summary><div class="maintenance-scroll"><table><thead><tr><th>资源ID</th><th>资料名称</th><th>检查项</th></tr></thead><tbody>${(r.issues||[]).map(x=>`<tr><td>${esc(x.asset_id)}</td><td>${esc(x.file_name)}</td><td>${esc(labels[x.kind]||x.kind)}</td></tr>`).join('')}</tbody></table></div></details><details><summary>登记SHA256相同的重复候选 ${esc(r.duplicate_group_count)} 组</summary><ul>${(r.duplicate_groups||[]).map(x=>`<li>资源ID：${x.asset_ids.map(esc).join('、')} · 共${esc(x.asset_count)}条</li>`).join('')}</ul><p class="subtle">仅列前50组，每组最多50个ID；不代表视觉近似或可安全删除。</p></details><details><summary>未引用文件候选 ${esc(r.orphan_count)} 个</summary><ul>${(r.orphan_candidates||[]).map(x=>`<li><code>${esc(x)}</code></li>`).join('')}</ul><p class="subtle">仅列前50个。可能包含正在上传的文件，请完成上传后复查；系统不会自动删除。无法读取目录：${esc(r.unreadable_directory_count??0)}。</p></details>`;
}
