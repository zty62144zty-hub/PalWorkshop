'use strict'
const hotLabels=['生命保护','无限耐力','临时负重上限','步行倍率']
let hotState
function hotDialog(state){
 hotState=state
 const options=Array.from({length:12},(_,i)=>'F'+(i+1))
 const bindings=hotLabels.map((label,i)=>`<label class="flex between"><b>${label}</b><select class="hotKey" aria-label="${label}按键">${options.map(k=>option(k,k,state.keys[i])).join('')}</select></label>`).join('')
 const speeds=['1.25','1.50','1.75','2.00'].map(k=>option(k,k+' 倍',state.speed)).join('')
 const status=state.installed?'已安装 · 运行状态请在游戏中确认':state.ready?'已检测到 UE4SS · 尚未安装':'未检测到已安装的 UE4SS'
 const note=state.ready?`<small>脚本目录　${html(state.target)}</small>`:'<p>请先为 Steam 版 1.1 系列启用与当前游戏匹配的 UE4SS 4。通过创意工坊安装时，在游戏的 Mod 管理里启用框架，重启游戏一次再退出，然后点「重新检测」。本工具不下载加载器，也不会自动启用游戏 Mod。</p>'
 $('#modal').innerHTML=`<div class="bar">${I('control',24)}<strong>单机热键 · 实验功能</strong></div>
 <div class="pad gap" id="hotkeys"><div class="flex between"><b class="ink">${status}</b>${btn('hotPanel','重新检测','tiny')}</div>
 ${note}<div class="job-grid">${bindings}</div>
 <div class="flex between"><b>Ctrl + End　撤销全部</b><select id="walkSpeed" aria-label="步行倍率">${speeds}</select></div>
 <div class="warn">仅供离线单机测试世界。请先备份，退出游戏再安装或移除。请勿带入联机房间或服务器。按一次切换，再按一次撤销。临时负重上限为 100 万。请在离开世界前按 Ctrl + End 确认还原。</div>
 <small>热键由游戏内脚本处理，桌面端只管理脚本。可在 UE4SS 日志中查找 PalWorkshopSolo。版本、接口或按键冲突可能使功能不可用，尚未实机验证。</small>
 <div class="flex end">${btn('cancel','关闭')}${state.installed?btn('hotRemove','移除扩展'):''}${btn('hotInstall',state.installed?'保存按键配置':'安装单机热键','mint',!state.ready)}</div>
 </div>`
 if(!$('#modal').open)$('#modal').showModal()
}
async function hotAction(op){
 if(op==='hotPanel'){
  if($('#modal').open)$('#modal').close()
  return hotDialog(await rpc('hotkeys'))
 }
 const remove=op==='hotRemove'
 const keys=[...document.querySelectorAll('.hotKey')].map(n=>n.value)
 if(!remove&&new Set(keys).size!==4){$('#hotkeys .ink').textContent='功能键不能重复，请重新选择';return}
 const payload={action:remove?'remove':'install',target:hotState.target,fingerprint:hotState.fingerprint,keys,speed:$('#walkSpeed').value}
 $('#modal').close()
 const name=remove?'移除':hotState.installed?'更新':'安装'
 dialog(name+'单机热键',`<div class="gap"><p>请确认游戏已完全退出。此操作只会${name}下方目录内的帕鲁工坊单机 Lua 扩展。</p><small>${html(hotState.target)}</small></div>`,name+'扩展',async()=>hotDialog(await rpc('hotkeys',payload)))
}
