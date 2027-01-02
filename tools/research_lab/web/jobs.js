/* Read-only jobs. Local snapshots have no live endpoint. No persistent browser storage. */
;(() => {
  const labels = {queued:'排队中', running:'运行中', completed:'已结束', failed:'失败', cancelled:'已取消', unknown:'未知'}
  const colors = {running:'good', failed:'bad', queued:'warn', cancelled:'warn'}
  const marks = {'scf-marker':'SCF 收敛标记', 'ionic-marker':'离子停止标记', 'ibte-marker':'IBTE 局部声明',
    'check-error':'发现报错', unknown:'收敛待核'}
  const host = location.protocol === 'http:' && location.hostname === '127.0.0.1'
  const live = host && !!DB.liveJobs, cache = host && !!DB.localCache
  const local = DB.liveJobs?.scheduler === 'local'
  const queryText = local ? '立即读取本机作业' : '立即查询服务器'
  const stations = (DB.stations || []).map(s=>s.label+' · '+s.scheduler.toUpperCase()).join('，')
  const phases = {empty:'暂无后台记录', watching:'后台监控记录', stopped:'监控已停止',
    interrupted:'监控中断', stale:'后台记录过期', manual:'手动查询', once:'单次采集'}
  const cli = DB.privateFlow ? 'python tools/workbench_flow.py' : 'python tools/flow.py'
  const profile = DB.privateFlow ? '../pbs.local.json' : '../station.local.json'
  const feeds = {server:{}, local:{}}
  let source = live ? 'server' : 'local', busy = false, filter = '', term = '', site = ''
  let seconds = DB.liveJobs?.interval || 0
  let timer, controller, generation = 0
  const when = s => {
    if (!s) return '—'
    const iso = /^\d{4}-\d\d-\d\dT.*(?:Z|[+-]\d\d:\d\d)$/.test(s)
    return iso && Number.isFinite(Date.parse(s)) ?
      new Date(s).toLocaleString('zh-CN',{hour12:false,timeZoneName:'short'}) : String(s)
  }
  const field = v => esc(v === '' || v == null ? '—' : v)
  const known = (obj,key) => Object.hasOwn(obj,key) ? obj[key] : ''
  const visible = () => state.page === 'jobs' && $('#queue-table')
  function normalize(snapshot) {
    if (snapshot?.format === 'teflow/fleet-1') {
      if (!snapshot.sites || typeof snapshot.sites !== 'object' || Array.isArray(snapshot.sites))
        throw Error('监控记录缺少站点')
      const jobs = [], notes = [], sites = []
      for (const [label, s] of Object.entries(snapshot.sites)) {
        if (!s?.jobs || typeof s.jobs !== 'object' || Array.isArray(s.jobs)) throw Error('站点作业格式错误')
        const name = label + (s.scheduler ? ' · '+s.scheduler.toUpperCase() : '')
        sites.push([label,name])
        if (s.stale) notes.push(name+' 查询失败，请检查网络、SSH 和调度器。'+
          (s.checked?'上次成功查询 '+when(s.checked):'尚无成功记录。'))
        else for (const line of s.notes || []) notes.push(name+' · '+line)
        for (const job of Object.values(s.jobs)) {
          const x = job.log
          const log = x && Object.values(x).some(Boolean) ? {...x,tail:x.tail??[],errors:x.errors??[]} : null
          jobs.push({...job,site:label,checked:job.checked || s.checked,stale:!!s.stale,log})
        }
      }
      const all = Object.values(snapshot.sites)
      const events = Array.isArray(snapshot.events) ? snapshot.events.filter(e=>e?.site && e.event).slice(-6).reverse() : []
      return validate({format:'teflow/jobs-1', jobs, notes, sites, events, created:snapshot.sampled,
        phase:snapshot.phase, synthetic:snapshot.synthetic||all.some(s=>s.synthetic), failed:all.some(s=>s.stale)})
    }
    return {...validate(snapshot),sites:[],events:[]}
  }
  function validate(snapshot) {
    if (snapshot?.format !== 'teflow/jobs-1' || (snapshot.scheduler!=null && typeof snapshot.scheduler!=='string') ||
       !Array.isArray(snapshot.jobs) || snapshot.jobs.length > 10000 ||
       !Array.isArray(snapshot.notes) || !snapshot.jobs.every(j => typeof j?.id === 'string' &&
       typeof j.state==='string' &&
       Object.hasOwn(labels,j.state) && (!j.log || (Array.isArray(j.log.tail) && Array.isArray(j.log.errors))))) {
      throw Error('需要作业快照 teflow/jobs-1 或监控记录 teflow/fleet-1')
    }
    return snapshot
  }
  function outcome(j) {
    const x = j.log
    if (!x) return muted('未读取日志')
    if (x.errors.length) return tag('有报错','bad')
    return field(x.end_marker ? '有收尾标记' : '未见收尾') + '<br>' + muted(known(marks,x.convergence) || '待核')
  }
  function steps(x) {
    const p = x?.progress
    if (p && Number.isInteger(p.completed) && p.completed >= 0 && Number.isInteger(p.total) &&
        p.total > 0 && p.completed <= p.total) return '已完成 ' + p.completed + ' / ' + p.total
    return x?.last_step || '—'
  }
  function history(data) {
    if (!data?.events?.length) return ''
    const changes = {...labels, interrupted:'失联', restored:'恢复连接', unconfirmed:'出队待核实',
      'check-source':'需核查来源','source-ok':'来源恢复','exit-review':'需核查退出码','log-error':'日志报错'}
    return panel('最近变化',table(['时间','站点','作业 ID','观测结果'],data.events.map(e=>[
      field(when(e.at)),field(e.site),field(e.id),field(known(changes,e.event)||e.event)])))
  }
  function paint() {
    if (!visible()) return
    const {data,error,origin} = feeds[source]
    $('.te-queue').setAttribute('aria-busy',String(busy))
    $('#queue-events').innerHTML=history(data)
    const notice = $('#queue-notice')
    notice.innerHTML = (error ? tip(error + (data ? '。保留上次结果，数据可能已过期。' : ''), true) : '') +
      (data?.notes || []).map(s => tip(s,true)).join('') +
      (['interrupted','stale'].includes(data?.phase) ? tip('后台监控已中断或过期。请重新核实队列，不要据此重投。',true) : '')
    const stamp = data ? [data.synthetic?'合成示例':'',error?'上次记录':origin, data.scheduler?.toUpperCase(),
      data.phase && data.phase!=='manual' ? known(phases,data.phase) : '',when(data.created)].filter(Boolean).join(' · ') : ''
    $('#queue-stamp').textContent = busy ? '正在读取…' : data ? stamp :
      source==='server' ? '尚未查询' : '本地监控'
    for (const el of $$('[data-act="queueRefresh"],[data-act="queueFile"],[data-act="queueSource"]')) el.disabled=busy
    const download = $('[data-act="queueExport"]')
    if (download) download.disabled=busy||!data
    const search = $('#queue-search')
    search.hidden = !data
    const sites = data?.sites || []
    if (!sites.some(([key])=>site===key)) site=''
    $('#queue-site').innerHTML = sites.length>1 ? select('queue-location',[['','全部站点'],...sites],site,'站点') : ''
    bind('queue-location','change',v=>{site=v;paint()})
    const where = $('#queue-table')
    if (!data) {
      where.innerHTML = source==='server' ?
        empty(busy?'正在读取调度状态':local?'读取本机运行记录':'查看我的作业',
          busy?'请等待本轮读取完成。':'点击「'+queryText+'」查看作业状态、运行时长和可用的日志。') :
        (live ? empty('查看本地记录','可导入作业快照或后台监控记录。读取本地记录不会连接服务器。') :
          '<h3>连接本机查询服务</h3><p>将 config/pbs.example.json 或 slurm.example.json 复制到仓库外，填写站点配置。'+
          (DB.privateFlow?'请先生成 site-profile 并核对本站访问授权。':'远程连接只使用 SSH 别名。')+'</p>'+
          '<pre class="te-command">'+esc(cli+' serve --config '+profile+' --open')+'</pre>'+
          '<p>也可在有调度命令的环境中生成快照，再用上方按钮导入。</p>'+
          '<pre class="te-command">'+esc(cli+' snapshot --config '+profile+' ../current.jobs.json')+'</pre>')
      return
    }
    const rows = data.jobs.map((j,i)=>({j,i})).filter(({j})=>(!site || j.site===site) &&
      [j.site,j.name,j.id,j.workdir,j.stage,j.raw].join(' ').toLowerCase().includes(term.toLowerCase()))
    const items = rows.filter(({j})=>!filter || j.state===filter)
    const summary = Object.entries(labels).map(([k,v]) => {
      const n = rows.filter(({j})=>j.state===k).length
      return n || filter===k ? btn(v+' '+n,'queueState',k,'tiny'+(filter===k?' primary':'')) : ''
    }).join('')
    where.innerHTML = '<div class="flow">'+btn('全部 '+rows.length,'queueState','','tiny'+(!filter?' primary':''))+summary+'</div>'+
      (items.length ? table(['作业 ID / 名称','调度状态','阶段','用时','程序证据','已完成步骤 / 最近记录'],
        items.map(({j,i})=>[
          btn(j.id,'queueDetail',i,'link')+'<br>'+muted([j.site,j.name].filter(Boolean).join(' · ')),
          tag(labels[j.state],j.stale||error?'warn':known(colors,j.state))+'<br>'+
            muted(j.missing?'已出队 · 待核实':j.historical?'历史记录':j.stale||error?'上次记录':j.raw),
          field(j.stage || j.log?.engine),field(j.elapsed),outcome(j),
          '<span title="'+esc(steps(j.log))+'">'+esc(short(steps(j.log),38))+'</span>']), 'te-table') :
        empty(data.jobs.length?'没有匹配的作业':data.failed?'未取得有效记录':'当前没有作业记录',
          data.jobs.length?'可切换状态或清除搜索条件。':'缺少记录时请回查作业回执和历史记账。'))
  }
  function schedule() {
    clearTimeout(timer)
    if (visible() && !busy && seconds && (source==='server'?live:cache)) timer = setTimeout(refresh,seconds*1000)
  }
  async function refresh() {
    const remote = source==='server'
    if (!visible() || !(remote ? live : cache) || busy) return
    const gen = generation
    clearTimeout(timer)
    controller = new AbortController()
    busy = true
    paint()
    try {
      const response = await fetch(remote?'jobs':'cache',{method:'POST',headers:{'X-Workbench-Read':'jobs'},
        signal:controller.signal,cache:'no-store',redirect:'error',credentials:'omit'})
      if (!response.ok) throw Error([409,429].includes(response.status)?'请求过快，请稍后再试':
        remote?'查询失败，请核对网络、VPN 和站点配置':'未能读取本地监控缓存')
      const raw = await response.json(), data = normalize(raw)
      if (gen === generation) feeds[source] = {data,raw,origin:!remote?'本地缓存':data.failed?'查询异常':local?'本机作业':'队列返回'}
    } catch (err) {
      if (gen===generation) feeds[source].error=err.message
    } finally {
      if (gen===generation) {
        busy=false
        if (feeds[source].error || feeds[source].data?.failed) {
          seconds=0
          if ($('#queue-rate')) $('#queue-rate').value='0'
        }
        paint();schedule()
      }
    }
  }
  actions.queueRefresh = refresh
  actions.queueSource = id => {
    if (id===source || busy) return
    source=id; filter=term=site=''; seconds=0
    render()
  }
  actions.queueFile = () => $('#queue-file').click()
  actions.queueState = id => { filter=id;paint() }
  actions.queueExport = () => {
    const raw = feeds[source].raw
    if (raw) exportJSON('workbench.jobs',raw)
  }
  actions.queueDetail = id => {
    const {data,error,origin} = feeds[source]
    const j = data.jobs[+id], x = j.log
    show(j.id+' · '+(j.name||'未命名'),'<p>'+esc([origin,j.site,when(j.checked||data.created),j.stage||x?.engine||'阶段待核'].filter(Boolean).join(' · '))+'</p>'+
      (j.stale||error||j.missing||j.historical?tip('这是上次核实的记录，不能据此判定本轮计算已成功。',true):'')+
      table(['调度状态','退出码','程序证据','已完成步骤或最近记录'],[[field(labels[j.state]),field(j.exit_code),outcome(j),field(steps(x))]])+
      '<p>提交时间　'+field(when(j.submitted))+'</p><p>运行时长　'+field(j.elapsed)+'</p>'+
      '<p class="te-dir">工作目录　'+field(j.workdir)+'</p><p>资源　'+field(j.resources)+'</p>'+
      (x?.errors.length ? tip(x.errors.join(' · '),true) : '')+
      (x?.tail.length ? '<h3>日志末尾</h3><pre class="te-log">'+esc(x.tail.join('\n'))+'</pre>' :
        tip('未读取到日志。请在本地配置的 jobs 中为该作业指定 stage 和 log。'))+
      tip('末段只展示可见证据。请以完整的本轮输出核查数值收敛、参数适用性和文件完整性。'))
  }
  views.jobs = () => {
    const rates = [...new Set([0,15,30,60,120,300,seconds])].sort((a,b)=>a-b)
    const server = source==='server'
    const tools = server ? flow(btn('导出快照','queueExport','','','down'),btn(queryText,'queueRefresh','','primary','reset')) :
      flow(cache?btn('读取本地缓存','queueRefresh','','','reset'):'',btn('导入作业快照','queueFile','','primary','upload'))
    const tabs = live ? '<div class="subnav">'+tabbar('queueSource',[['server',local?'本机作业':'服务器队列'],['local','本地监控']],source)+'</div>' : ''
    const rate = server||cache ? select('queue-rate',rates.map(x=>[x,x ? x+' 秒' : '关闭']),seconds,server?'自动刷新':'重读缓存') : ''
    $('#content').innerHTML = header('作业查询',server?(stations||DB.liveJobs.scheduler.toUpperCase())+' · 只读查询本人作业':
      '读取本地快照与监控记录，不连接服务器',tools)+tabs+
      '<input type="file" id="queue-file" accept=".json" hidden>'+
      '<section class="panel te-queue"><div class="panel-title"><h3 id="queue-stamp" aria-live="polite"></h3>'+
      flow('<div id="queue-site"></div>',rate,'<input type="search" aria-label="搜索作业" id="queue-search" placeholder="搜索作业、阶段或目录" value="'+esc(term)+'">')+'</div>'+
      '<div id="queue-notice" role="status"></div><div id="queue-table"></div></section><div id="queue-events"></div>'+
      tip('点击作业 ID 查看阶段、资源、工作目录和日志。调度结束、程序退出、数值收敛和科学有效性需要分别核实。')
    bind('queue-search','input',v=>{term=v;paint()})
    bind('queue-rate','change',v=>{seconds=Number(v);schedule()})
    bind('queue-file','change',async(_,e)=>{
      const file=e.target.files[0]
      e.target.value=''
      if(!file)return
      clearTimeout(timer)
      seconds=0
      if ($('#queue-rate')) $('#queue-rate').value='0'
      const gen=generation
      try {
        if(file.size>32*1024*1024)throw Error('快照超过 32 MiB，请减少日志行数')
        const raw=JSON.parse((await file.text()).replace(/^\uFEFF/,''))
        if (generation!==gen) return
        feeds.local={data:normalize(raw),origin:'导入快照'}
        if (source==='local' && visible()) {filter=term=site='';$('#queue-search').value=''}
      } catch (err){if (generation===gen) feeds.local.error=err.message}
      paint()
    })
    if (!feeds.local.data && DB.jobSnapshot) {
      try {feeds.local={data:normalize(DB.jobSnapshot),origin:'随页快照'}} catch (err) {feeds.local.error=err.message}
    }
    disposePage = () => {generation++;clearTimeout(timer);controller?.abort();busy=false;seconds=0}
    paint()
    if (server && local && !DB.desktop && !feeds.server.data) refresh()
  }
})()
