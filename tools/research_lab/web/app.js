'use strict'
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)]
const DB=JSON.parse($('#data').textContent)
$('#data').remove()
const icons={
 home:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 runs:'M4 4h16v16H4z M4 9h16 M9 9v11 M12 13h5 M12 16h5',
 diff:'M4 5h12l-3-3 M16 5l-3 3 M20 19H8l3 3 M8 19l3-3 M5 11v8 M19 5v8',
 chart:'M3 3v18h18 M6 15l4-5 4 3 6-9',
 wave:'M2 12h4l3-9 5 18 3-9h5',
 atom:'M21 8c0 4-10 11-15 11S2 13 7 8s14-7 14 0z M3 8c0 4 10 11 15 11s4-6-1-11S3 1 3 8z M11 12a1 1 0 1 0 2 0a1 1 0 1 0-2 0',
 folder:'M3 5h6l2 2h10v13H3z M3 11h18',
 stack:'M12 3 2 8l10 5 10-5z M2 12l10 5 10-5 M2 16l10 5 10-5',
 cpu:'M5 5h14v14H5z M9 9h6v6H9z M9 2v3 M15 2v3 M9 19v3 M15 19v3 M2 9h3 M2 15h3 M19 9h3 M19 15h3',
 arrow:'M5 12h14 M13 6l6 6-6 6',right:'m9 6 6 6-6 6',open:'M14 3h7v7 M21 3 10 14 M9 5H4v15h15v-5',
 cross:'m6 6 12 12 M6 18 18 6',copy:'M8 8h12v13H8z M4 16V3h12',
 upload:'M4 15v5h16v-5 M12 16V3 M7 8l5-5 5 5',down:'M4 15v5h16v-5 M12 3v13 M7 11l5 5 5-5',
 info:'M12 16v-4 M12 8h.01 M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0',
 alert:'M12 3 2 20h20z M12 9v4 M12 16h.01',clock:'M12 7v5l3 2 M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6',menu:'M3 6h18 M3 12h18 M3 18h18',
 pause:'M8 5v14 M16 5v14',play:'M6 4v16l14-8z',reset:'M4 11a8 8 0 1 1 2 6 M4 4v7h7',
 check:'m4 12 5 5 11-11',pin:'M5 10a7 7 0 1 1 14 0q0 4-7 11Q5 14 5 10 M10 10a2 2 0 1 1 4 0 2 2 0 0 1-4 0',
 graph:'M2 17h5v5H2z M17 17h5v5h-5z M9 2h6v5H9z M12 7v5 M4.5 17v-5h15v5',
 monitor:'M3 4h18v13H3z M12 17v4 M7 21h10 M6 11h3l2-4 3 7 2-3h2'
}
const icon=(name,size=17)=>'<svg width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+(icons[name]||icons.info)+'"/></svg>'
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;',"'":'&#39;'}[c]))
const short=(s,n=46)=>String(s??'').length>n?String(s).slice(0,n-1)+'…':String(s??'')
const fmt=(n,p=5)=>!Number.isFinite(n)?'—':Number(n.toPrecision(p)).toString()
const time=s=>!s?'未知':s.slice(5,16).replace('T',' ')
const count=n=>Number(n).toLocaleString('zh-CN')
const bytes=n=>n>=1073741824?fmt(n/1073741824,4)+' GiB':n>=1048576?fmt(n/1048576,4)+' MiB':n>=1024?fmt(n/1024,3)+' KiB':n+' B'
const tag=(s,t='')=>'<span class="tag '+t+'">'+esc(s)+'</span>'
const muted=s=>'<span class="muted">'+esc(s)+'</span>'
const btn=(title,act,id='',cls='',ico='')=>'<button type="button" class="btn '+cls+'" data-act="'+act+'" data-id="'+esc(id)+'">'+(ico?icon(ico):'')+esc(title)+'</button>'
const opts=(list,selected)=>list.map(([k,v])=>'<option value="'+esc(k)+'"'+(String(k)===String(selected)?' selected':'')+'>'+esc(v)+'</option>').join('')
const select=(id,items,selected,label='',cls='')=>'<label class="control '+cls+'">'+(label?'<span>'+esc(label)+'</span>':'')+'<select aria-label="'+esc(label||id)+'" id="'+id+'">'+opts(items,selected)+'</select></label>'
const tip=(s,warn=false)=>'<div class="tip'+(warn?' caution':'')+'">'+icon(warn?'alert':'info')+'<span>'+esc(s)+'</span></div>'
const empty=(title,msg='',buttons='')=>'<section class="empty">'+icon('stack',34)+'<h3>'+esc(title)+'</h3><p>'+esc(msg)+'</p>'+buttons+'</section>'
const panel=(title,body,right='',cls='')=>'<section class="panel '+cls+'"><div class="panel-title"><h3>'+esc(title)+'</h3>'+right+'</div>'+body+'</section>'
const table=(heads,rows,cls='')=>'<div class="grid-scroll '+cls+'"><table><thead><tr>'+heads.map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+(v??'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
const tabbar=(id,items,current)=>'<div class="tabs">'+items.map(([value,name])=>btn(name,id,value,String(current)===String(value)?'active':'')).join('')+'</div>'
const flow=(...parts)=>'<div class="flow">'+parts.join('')+'</div>'
const metric=(name,value,note,ico='stack')=>'<div class="metric"><div>'+icon(ico,16)+esc(name)+'</div><strong>'+esc(value)+'</strong><small>'+esc(note)+'</small></div>'
const metrics=(...items)=>'<div class="metrics">'+items.join('')+'</div>'
const actions={}, views={}, state={page:'home',task:'',tables:[],fits:[],logs:[],demo:false}
const routes=[
 ['home','项目总览','home'],['workflow','计算流程','graph'],['jobs','作业查询','monitor'],['runs','计算记录','runs'],['diff','参数对比','diff'],['monitor','历史作业','monitor'],
 ['modes','声子振动','atom'],['charts','科研图谱','chart'],['scans','收敛分析','wave'],['transport','输运分析','stack'],
 ['cost','资源与故障','cpu'],['sources','证据索引','folder']
]
const scope=r=>!state.task||!r.task||r.task===state.task
const tasks=()=>DB.tasks.filter(t=>!state.task||t.key===state.task)
const taskOf=k=>DB.tasks.find(t=>t.key===k)
const nameOf=k=>taskOf(k)?.name||(DB.publicDemo?'合成演示':'本地导入')
const shortRun=r=>r?.key.replace(/^steps\//,'').replace('/try-',' · #')||'未关联'
const getRuns=()=>tasks().flatMap(t=>t.runs)
const getJobs=()=>tasks().flatMap(t=>t.jobs.map(j=>({...j,task:t.key})))
const fileName=i=>DB.files[i]?.path.split('/').pop()||'未定位'
const bind=(id,event,fn)=>{const el=document.getElementById(id);if(el)el.addEventListener(event,e=>fn(e.target.value,e))}
function toast(text) {
  $('#toast').textContent=text;$('#toast').classList.add('on')
  clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('#toast').classList.remove('on'),3800)
}
function show(title,html){
  $('#dialog-body').innerHTML='<div class="modal-top"><h2>'+esc(title)+'</h2><button aria-label="关闭" data-act="close">'+icon('cross',22)+'</button></div><div class="modal-content">'+html+'</div>'
  if (!$('#dialog').open) $('#dialog').showModal()
  $('#dialog').scrollTop=0
}
function closeDialog(){ $('#dialog').close() }
function download(name,data,type='text/plain;charset=utf-8'){
  const url=URL.createObjectURL(data instanceof Blob?data:new Blob([data],{type}))
  const a=document.createElement('a')
  a.href=url;a.download=name.replace(/[\\/:*?"<>|\x00-\x1f]/g,'_');document.body.append(a)
  a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000)
}
const exportJSON=(name,obj)=>download(name+'.json',JSON.stringify(obj,null,2),'application/json')
function exportCSV(name,rows){
  const cell=x=>{
    let s=String(x??'')
    if(typeof x==='string'&&/^\s*[=+@-]/.test(s))s="'"+s
    return '"'+s.replaceAll('"','""')+'"'
  }
  download(name+'.csv','\uFEFF'+rows.map(row=>row.map(cell).join(',')).join('\r\n'),'text/csv;charset=utf-8')
}
function localURI(i) {
  const root=DB.roots.filter(r=>r.from<=i).at(-1)
  return root?root.uri+DB.files[i].path.split('/').map(encodeURIComponent).join('/'):''
}
function source(i,label='',cls='link'){
  if(i==null||!DB.files[i])return muted('未定位')
  return btn(label||fileName(i),'source',i,cls)
}
const runBtn=(r,label='',cls='link')=>r?btn(label||shortRun(r),'run',r.index,cls):muted('未关联')
function refs(ids){
  return '<div class="pills">'+[...new Set((ids||[]).filter(i=>i!=null))].map(i=>source(i,'','chip')).join('')+'</div>'
}
function provenance(task,run,ids) {
  const r=taskOf(task)?.runs.find(x=>x.key===run)
  return {version:DB.format,build:DB.build,created:DB.created,task,run,
    scientific_release:false,stale:!!r?.stale,analysis_block:r?.analysis_block,parameters:r?.params,links:r?.links,
    sources:[...new Set([...(ids||[]),...(r?.refs||[])])].filter(i=>i!=null).map(i=>DB.files[i]),
    manifests:r?.checks?.map(c=>({path:c.path,expected:c.sha256,check:c.check,actual:DB.files[c.source]?.sha256}))}
}
function lineage(item){
  const r=taskOf(item.task)?.runs.find(x=>x.key===item.run)
  return (r?.analysis_block?tip(r.analysis_block+'，图表仅供回查。',true):'')+
    '<div class="lineage">'+icon('graph')+muted(nameOf(item.task))+(r?runBtn(r):'')+refs(item.refs)+'</div>'
}
function defaultIndex(list,id){
  const indices=list.map((x,i)=>scope(x)?i:-1).filter(i=>i>=0)
  return indices.includes(id)?id:indices[0]
}
function header(title,sub,tools='') {
  return '<div class="page-title"><div><h1>'+esc(title)+'</h1><p>'+esc(sub)+'</p></div>'+tools+'</div>'
}
function renderNav(){
  const group=i=>({home:'工作空间',modes:'数据分析',cost:'追踪与核查'})[routes[i][0]]
  $('#rail').innerHTML='<div class="brand"><div class="logo">'+icon('atom',30)+'</div><div>热电研究台<small>THERMO LAB</small></div></div>'+
    '<nav>'+routes.map(([key,title,ico],i)=>(group(i)?'<h6>'+group(i)+'</h6>':'')+
    '<button data-act="go" data-id="'+key+'" class="'+(key===state.page?'chosen':'')+'">'+icon(ico,19)+title+'</button>').join('')+
    '</nav><div class="rail-footer"><b><i class="dot"></i> '+(DB.desktop?'Desktop V3 · '+esc(DB.desktop):DB.liveJobs?'本机只读服务':'本地离线')+'</b><span>'+(DB.liveJobs?'只读查询 · 已配置站点':'只读快照 · 无站点连接')+'</span></div>'
  $('#topbar').innerHTML='<button aria-label="导航" id="nav-open" data-act="menu">'+icon('menu',20)+'</button>'+
    select('scope',[['','全部任务'],...DB.tasks.map(t=>[t.key,t.material+' / '+t.name])],state.task,'','scope')+
    '<span class="crumb">'+icon('right',13)+routes.find(r=>r[0]===state.page)[1]+'</span>'+
    '<span class="spacer"></span><span class="timestamp" title="网页生成时间">'+icon('clock',15)+(DB.syntheticReplay?'合成回放 · ':DB.liveJobs?'只读服务 · ':'')+esc(time(DB.created))+' 快照</span>'+
    btn('使用说明','help','','quiet','info')+btn('导入数据','import','','primary','upload')
  bind('scope','change',v=>{
    state.task=v;state.a=state.b=state.modeIndex=state.q=state.branch=state.filterRun=state.chart=undefined
    Object.assign(motion,{secondary:null,selected:[],rep:[1,1,1],compare:null})
    state.pageNo=0
    render()
  })
}
let disposePage
function render(){
  disposePage?.();disposePage=null
  rendered.clear()
  document.body.classList.remove('menu-on')
  if(!Object.hasOwn(views,state.page))state.page='home'
  renderNav()
  try{ views[state.page]() }
  catch(err){ console.error(err); $('#content').innerHTML=empty('当前数据无法展示',err.message,btn('返回总览','go','home')) }
}
function go(page){
  closeDialog()
  const changed=state.page!==page
  state.page=page
  if(location.hash.slice(1)!==page)history.replaceState(null,'','#'+page)
  render()
  if(changed) window.scrollTo(0,0)
}
Object.assign(actions,{go,close:closeDialog,menu(){document.body.classList.toggle('menu-on')},
  async copy(id){
    try{await navigator.clipboard.writeText(decodeURIComponent(localURI(+id)).replace(/^file:\/\/\//,''));toast('路径已复制')}
    catch{toast('浏览器未允许复制，可选中路径手动复制')}
  },
  help(){
    show('工作台使用说明','<h3>本地快照</h3><p>用 --root 或 --data 显式指定并重新读取本机资料。刷新浏览器仍显示本次快照。计算记录来自本地文件。作业查询页可导入快照，或在主动开启本机服务后只读刷新队列。</p>'+
      '<h3>从一次尝试开始</h3><p>在“计算记录”中打开 RUN、参数、来源清单与关联记录。选择两次尝试对比参数卡、输入与回显。点击图下来源可以核对原始文件。</p>'+
      '<h3>分析与导出</h3><p>在“声子振动”中拖动旋转、滚轮缩放，选 q 点和模式。科研图谱支持 SVG、PNG 和带来源的 JSON。数据导入仅保留在本页内存，可下载模板。关闭页面即清除临时导入。</p>'+
      '<h3>使用边界</h3><p>读数、阈值筛查和故障关键词均用于诊断。独立复核与科学验收查原记录。快照含本地路径与科研数据，请留在本机。</p>'+
      '<p>构建摘要 <code>'+esc(DB.build)+'</code></p>'+btn('查看读取提示（'+DB.issues.length+'）','issues'))
  },
  issues(){show('读取提示',DB.issues.length?table(['相对路径','原因'],DB.issues.map(x=>[esc(x.path),esc(x.reason)])):tip('本次未记录格式警告。文件缺失和来源未定位请另查各尝试的清单。'))}
})
function startLab(){
  DB.runs=DB.tasks.flatMap(t=>t.runs.map(r=>Object.assign(r,{task:t.key})))
  DB.runs.forEach((r,i)=>r.index=i)
  DB.modes.forEach(m=>{if(m.copyOf!==undefined)m.points.forEach((p,i)=>p.modes=DB.modes[m.copyOf].points[i].modes)})
  DB.tables.forEach(f=>{try{loadTabular({...f,refs:[f.source]})}catch(e){DB.issues.push({path:f.name,reason:e.message})}})
  document.addEventListener('click',event=>{
    const el=event.target.closest('[data-act]')
    if(!el) return
    const handler=actions[el.dataset.act]
    if(handler)Promise.resolve().then(()=>handler(el.dataset.id,el,event)).catch(e=>toast(e.message||'当前操作未完成'))
  })
  $('#dialog').addEventListener('click',e=>{if(e.target===$('#dialog'))closeDialog()})
  window.addEventListener('hashchange',()=>go(location.hash.slice(1)||'home'))
  $('#files').addEventListener('change',importFiles)
  if(Object.hasOwn(views,location.hash.slice(1)))state.page=location.hash.slice(1)
  document.addEventListener('pointerdown',e=>{if(!e.target.closest('#rail,#nav-open'))document.body.classList.remove('menu-on')})
  document.addEventListener('keydown',e=>{if(e.key==='Escape')document.body.classList.remove('menu-on')})
  render()
}
