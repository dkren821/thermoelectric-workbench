/* All quantities use the units in the column name. The browser and Node tests run the same code. */
const Physics = (() => {
  'use strict'
  const finite = Number.isFinite
  const check = (ok, msg) => { if (!ok) throw Error(msg) }
  function number(x,field='读数') {
    const v=String(x??'').trim()
    check(/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[EeDd][+-]?\d+)?$/.test(v),field+' 缺少有效数字')
    const a=Number(v.replace(/[Dd]/,'e'))
    check(finite(a),field+' 超出数值范围')
    return a
  }
  function positive(x,key) {
    const a=number(x,key)
    check(a>0,key+' 必须为正数')
    return a
  }
  function csv(text) {
    const lines=text.replace(/^\uFEFF/,'').split(/\r\n?|\n/).filter(s=>s.trim()&&!s.trimStart().startsWith('#'))
    check(lines.length>1 && lines.length<=100001,'表格需要标题和 1 至 100000 条数据')
    const sep=lines[0].includes('\t')?'\t':','
    const parse=s=>{
      let cell='', quoted=false
      const cols=[]
      for (let i=0;i<s.length;i++) {
        if (s[i]==='"') {
          if (quoted && s[i+1]==='"') {cell+='"'; i++}
          else quoted=!quoted
        } else if (s[i]===sep&&!quoted) { cols.push(cell.trim()); cell='' }
        else cell+=s[i]
      }
      check(!quoted,'引号不完整，不支持跨行字段')
      cols.push(cell.trim())
      return cols
    }
    const keys=parse(lines.shift())
    check(keys.length>1&&new Set(keys).size===keys.length&&keys.every(k=>k&&!['__proto__','prototype','constructor'].includes(k)),'表头缺失或重复')
    return lines.map((s,i)=>{
      const cells=parse(s)
      check(cells.length===keys.length,'第 '+(i+2)+' 行列数不符')
      return Object.fromEntries(keys.map((k,j)=>[k,cells[j]]))
    })
  }
  function group(rows,key) {
    const groups=new Map()
    for (const r of rows) {
      const k=key(r)
      if (!groups.has(k)) groups.set(k,[])
      groups.get(k).push(r)
    }
    return groups
  }
  const scalar=v=>Array.isArray(v)?v.reduce((a,b)=>Math.abs(b)>Math.abs(a)?b:a,0):v
  const vector=v=>Array.isArray(v)?v:[v]
  function delta(a,b) {
    const x=vector(a),y=vector(b)
    if (!x.length||x.length!==y.length||![...x,...y].every(finite)) return null
    const signed=scalar(x.map((n,i)=>n-y[i]))
    const denom=Math.abs(scalar(y))
    return {signed,abs:Math.abs(signed),percent:denom===0?null:Math.abs(signed)/denom*100}
  }
  function assess(set,metric,tolerance,mode='abs') {
    const rows=[], flags=new Set(), base=set.points.find(p=>!p.joint)
    let last=null
    const validTol=finite(tolerance)&&tolerance>0
    if (!validTol) flags.add('尚未指定容差')
    if (set.partial) flags.add('固定条件或计划范围待核')
    for (const p of set.points) {
      const value=p.values[metric]
      const reasons=[]
      const mul=Object.keys({...base?.params,...p.params}).filter(k=>k!==set.axis &&
        JSON.stringify(base?.params[k])!==JSON.stringify(p.params[k]))
      if (p.why) reasons.push(p.why)
      if (mul.length) reasons.push('同时改变 '+mul.join('、'))
      if (p.joint) reasons.push('联合对照')
      if (!vector(value).length||!vector(value).every(finite)) reasons.push('缺有效读数')
      if (!p.joint && last && !(p.x>last.x)) reasons.push('档位重复或倒序')
      const d=last&&!reasons.length?delta(value,last.values[metric]):null
      if (last&&!d&&!reasons.length) reasons.push('分量不匹配')
      if (mode==='percent'&&d&&d.percent===null) reasons.push('前值为零，相对变化未定义')
      const diff=d?.[mode]
      rows.push({p,v:scalar(value),d,reason:reasons.join(' · '),
        pass:!set.partial&&!reasons.length&&validTol&&finite(diff)?diff<=tolerance:null})
      if (p.joint) continue
      if (reasons.length) flags.add('存在未核实或不可比档位')
      last=reasons.length?null:p
    }
    const usable=rows.filter(r=>!r.p.joint)
    if (usable.length<3) flags.add('不足三档')
    // Both successive changes and the end-to-end drift of the last three levels must be small.
    const drift=usable.length>=3?delta(usable.at(-1).p.values[metric],usable.at(-3).p.values[metric]):null
    const stable=flags.size?null:usable.slice(-2).every(r=>r.pass===true)&&finite(drift?.[mode])&&drift[mode]<=tolerance
    return {rows,flags:[...flags],drift,stable}
  }

  function scans(input, file) {
    const excluded=['scan','axis','level','metric','unit','value','T_K','carrier','method','direction','n_cm3','status','evidence','cost_core_h','planned','source']
    const conditions=['T_K','carrier','method','direction','n_cm3']
    const result=[]
    const main=group(input,r=>JSON.stringify([r.scan,r.axis,r.metric,r.unit]))
    for (const selection of main.values()) {
      const first=selection[0]
      check(first.scan&&first.axis&&first.metric&&first.unit,'缺少扫描名称、变量、物性或单位')
      check(!['__proto__','constructor','prototype'].includes(first.metric)&&!['__proto__','constructor','prototype',...excluded].includes(first.axis),'参数名与保留字段冲突')
      check(selection.every(r=>!r.T_K||positive(r.T_K,'T_K')>0),'温度无效')
      check(selection.every(r=>!r.n_cm3||positive(r.n_cm3,'n_cm3')>0),'浓度无效')
      const plans=selection.map(r=>r.planned?r.planned.split('|').map(v=>number(v,'计划档位')):[])
      const invalidPlan=plans.some(plan=>plan.some((x,i)=>i>0&&x<=plan[i-1]))
      const expected=new Set(plans.flat())
      const levels=[...new Set(selection.map(r=>number(r.level,'档位')))].sort((a,b)=>a-b)
      const missing=levels.filter(n=>expected.size&&!expected.has(n))
      const desired=[...new Set([...levels,...expected])].sort((a,b)=>a-b)
      const byCondition=group(selection,r=>JSON.stringify(conditions.map(k=>r[k]||'')))
      for (const data of byCondition.values()) {
        const c=data[0],condition=conditions.map(k=>c[k]).filter(Boolean).join(' · ')
        const key=first.metric
        const points=data.map((r,i)=>{
          const params=Object.fromEntries(Object.entries(r).filter(([k])=>!excluded.includes(k)))
          const x=number(r.level,'档位')
          const why=[]
          if (!['ok','converged','accepted'].includes(r.status)) why.push('求解或数据未通过')
          if (!r.evidence) why.push('缺来源')
          if (r[r.axis]&&number(r[r.axis],r.axis)!==x)why.push('档位与实际参数矛盾')
          if (r.carrier&&!carrier(r.carrier))why.push('载流子标识无效')
          if (/^(?:IBTE|EPW|SERTA)/i.test(r.method||'')&&conditions.some(k=>!r[k]))why.push('EPW 工况不全')
          if (r.cost_core_h&&number(r.cost_core_h)<0)why.push('核时为负')
          if (expected.size&&!expected.has(x)) why.push('计划外档位')
          if (!r.value) why.push('未计算')
          return {x,params:{...params,[r.axis]:x},id:r.evidence||'档 '+(i+1),run:file.run,
            refs:file.refs,why:why.join('、'),cost:r.cost_core_h?number(r.cost_core_h):null,
            values:r.value?{[key]:number(r.value,key)}:{}}
        })
        const present=new Set(points.map(p=>p.x))
        const disorder=points.some((p,i)=>i&&p.x<=points[i-1].x)
        for (const x of desired) if (!present.has(x)) {
          points.push({x,params:{[c.axis]:x},id:'缺档',values:{},why:'计划或同组缺档',refs:file.refs})
        }
        points.sort((a,b)=>a.x-b.x)
        const fixed=Object.keys(points[0].params).filter(k=>k!==first.axis)
        const partial=disorder||invalidPlan||!expected.size||!fixed.length||missing.length>0||!c.model||
          data.some(r=>!r.planned||r.planned!==first.planned||fixed.some(k=>!r[k]))
        result.push({task:file.task,run:file.run,name:[c.scan,c.axis,condition].filter(Boolean).join(' · '),
          axis:c.axis,xlabel:c.axis,metric:key,points,metrics:{[key]:[key,c.unit]},condition,scan:c.scan,
          partial,scope:'来源 '+file.name+'。核对表内给出的全部工况。未声明的温度和通道无法推断。'+
          (disorder||invalidPlan?'计划或实测档位倒序或重复，按档位展示，暂停评定。':'')})
      }
    }
    return result
  }

  const metrics={
    S:['Seebeck','μV/K'],sigma:['电导率','S/m'],sigma_tau:['电导率 / τ','S/(m·s)'],
    PF:['功率因子','mW/(m·K²)'],mu:['迁移率','cm²/(V·s)'],tau:['弛豫时间','fs'],
    ke:['开路电子热导','W/(m·K)'],closed:['闭路电子热导','W/(m·K)'],kl:['晶格热导','W/(m·K)'],
    total:['总热导','W/(m·K)'],zt:['ZT','1'],reported:['原表 ZT','1'],
    rate:['逐态散射率','s⁻¹'],lifetime:['逐态寿命','fs']
  }
  const aliases={
    S:['S_uVK','S_uV_per_K'],sigma:['sigma_Sm'],sigma_tau:['sigma_over_tau'],
    mu:['mu_cm2Vs','mu_avg_cm2Vs'],tau:['tau_fs','tau_avg_fs'],ke:['ke_open_WmK','keA_open_WmK','ke_A_open_WmK'],
    closed:['ke_closed_WmK','keA_closed_WmK'],kl:['kL_WmK'],rate:['rate_s_inv'],reported:['ZT','ZT_max']
  }
  const conditions=['material','model','carrier','direction','T','n']
  const meta={material:'材料',model:'结构与物理模型',carrier:'载流子',direction:'方向',T:'温度',n:'浓度',method:'方法',
    tau_kind:'τ 定义',kl_method:'κL 来源',scatter:'散射机制',case:'序列',basis:'坐标基准'}
  const carrierNames=new Map([['n','n'],['electron','n'],['elec','n'],['e','n'],['p','p'],['hole','p'],['h','p']])
  const carrier=x=>carrierNames.get(String(x||'').toLowerCase())||''
  const conversions={S_VK:['S',1e6],S_mVK:['S',1e3],tau_ps:['tau',1e3],tau_ns:['tau',1e6],
    sigma_Scm:['sigma',100],mu_m2Vs:['mu',1e4],rate_ps_inv:['rate',1e12]}
  const commonValues=[...Object.values(aliases).flat(),...Object.keys(conversions),'mu_xx','mu_yy','mu_zz','mu_xy','mu_xz','mu_yz']
  const pairedValues={
    n:{tau_e_fs:'tau_fs',tau_e_ps:'tau_ps',tau_e_ns:'tau_ns',mu_e_cm2Vs:'mu_cm2Vs'},
    p:{tau_h_fs:'tau_fs',tau_h_ps:'tau_ps',tau_h_ns:'tau_ns',mu_h_cm2Vs:'mu_cm2Vs'}
  }
  const pairedKeys=new Set(Object.values(pairedValues).flatMap(fields=>Object.keys(fields)))
  const recognized=new Set([...commonValues,'n_cm3','n_m3','n_cm-3','n_opt_cm3','tau_kind','kL_method','T_K'])
  function norm(r,file,i) {
    const values={},reasons=[]
    for (const [key,names] of Object.entries(aliases)) {
      const found=names.filter(k=>r[k]!==undefined&&r[k]!=='').map(k=>number(r[k],k))
      for(const [col,[kind,factor]] of Object.entries(conversions))
        if(kind===key&&r[col]!=null&&r[col]!=='')found.push(number(r[col],col)*factor)
      if (found.some(v=>Math.abs(v-found[0])>Math.abs(found[0])*1e-9)) reasons.push('同一物性有冲突值 '+key)
      if (found.length) values[key]=found[0]
    }
    for(const k of Object.keys(r))if(r[k]&&!recognized.has(k)&&/^(?:S|sigma|T|n|mu|tau|rate|ke|kL)(?:_|$)/.test(k))reasons.push('未知单位或表头 '+k)
    const T=r.T_K?positive(r.T_K,'T_K'):null
    // The legacy BoltzTraP column can be signed. Compare every explicit concentration in cm^-3.
    const densities=['n_cm3','n_cm-3','n_opt_cm3'].filter(k=>r[k]).map(k=>Math.abs(number(r[k],k)))
    if(r.n_m3){
      // Shift the original decimal exponent so exact grouping keys round only once (1e23 m^-3 = 1e17 cm^-3).
      positive(r.n_m3,'n_m3')
      const [mantissa,exponent='0']=String(r.n_m3).trim().split(/[EeDd]/)
      densities.push(positive(mantissa+'e'+(Number(exponent)-6),'n_m3'))
    }
    const n=densities[0]??null
    if(densities.some(v=>Math.abs(v-n)>Math.abs(n)*1e-10))reasons.push('浓度列或单位换算冲突')
    if(r.n_opt_cm3&&number(r.n_opt_cm3)<=0)reasons.push('峰值浓度须为正的浓度幅值')
    const kind=carrier(r.carrier||r.type)
    if(r.carrier&&r.type&&carrier(r.type)!==carrier(r.carrier))reasons.push('载流子类型冲突')
    if(r.source_label&&r.method&&r.source_label!==r.method)reasons.push('方法名称冲突')
    if(r.status&&r.block_status&&r.status!==r.block_status)reasons.push('收敛状态冲突')
    if(file.blocked||file.stale)reasons.push(file.blocked||'关联来源已变化')
    if(r.block_fmt&&!['eig','tensor'].includes(r.block_fmt))reasons.push('EPW 块类型未知')
    if(r.block_fmt&&(!r.source_label||!r.run_idx||!r.solve_idx||!r.source_line))reasons.push('EPW 缺求解批次或来源行')
    if(r.block_fmt&&r.block_status!=='converged')reasons.push('EPW 非已确认末块')
    if(r.block_fmt&&r.tau_avg_fs&&r.tau_kind!=='mobility_inferred')reasons.push('EPW 平均 τ 为迁移率反推值')
    if(r.block_fmt&&['S','sigma','sigma_tau','ke','closed','kl'].some(k=>finite(values[k])))reasons.push('EPW 原始块与汇总输运量请分表处理')
    if (r.n_cm3 && number(r.n_cm3)<=0) reasons.push('标准 n_cm3 须为正的浓度幅值')
    const method=r.method||r.source_label||(r.sigma_over_tau?'BoltzTraP':r.keA_open_WmK?'κe A':'')
    const status=r.block_status||r.status||'unknown'
    const dir=r.direction||(r.mu_avg_cm2Vs?'avg':'')
    if(r.block_fmt&&r.mu_avg_cm2Vs&&dir!=='avg'&&!r.detail_component)reasons.push('平均迁移率不能替代方向分量')
    const obj={T,n,material:r.material||'',model:r.model||'',method,carrier:kind,direction:dir,
      basis:r.basis||'',scatter:r.scattering||'',case:r.series||r.trace||file.name,task:file.task,
      tau_kind:r.tau_kind||'',kl_method:r.kL_method||'',status,join:r.join_id||'',point:r.state_id||'',
      source:r.evidence||'',file:file.name,row:i+1,refs:file.refs||[],run:file.run,values,reasons,
      solve:r.block_fmt?[r.run_idx,r.solve_idx,r.block_idx,r.iteration,r.source_line].join(' / '):''}
    if (r.dim&&r.dim!=='3') reasons.push('维度非三维')
    if (r.block_fmt && !r.block_status) reasons.push('EPW 缺末轮标志')
    if (r.block_fmt && r.block_fmt!=='tensor' && /^(xx|yy|zz)$/.test(dir)) reasons.push('EPW 主轴值不可标为晶轴分量')
    if (r.peak_at_edge==='1') reasons.push('原表峰值位于采样边界')
    if (Object.keys(values).length===0) reasons.push('没有已识别的单位列')
    return obj
  }
  function mismatches(a,b,fields) {
    return fields.filter(k=>!a[k]||!b[k]||a[k]!==b[k]).map(k=>meta[k]||k)
  }
  function evaluateTransport(obj) {
    const {values:v,reasons:r}=obj
    const missing=[...conditions,'method','basis'].filter(k=>!obj[k])
    if (missing.length) r.push('缺 '+missing.map(k=>meta[k]).join('、'))
    if (!obj.source) r.push('缺实测依据')
    if (!['accepted','converged','ok'].includes(obj.status)) r.push('未确认收敛')
    if(finite(v.rate)&&!obj.point)r.push('散射率缺少逐态标识')
    if((finite(v.sigma)&&finite(v.S)||finite(v.closed)||finite(v.sigma_tau))&&
      !/^(?:xx|yy|zz|a|b|c|x|y|z|scalar|isotropic)$/.test(obj.direction))r.push('未明确可独立处理的标量或对角方向')
    if (['tau','sigma_tau'].some(k=>finite(v[k]))&&!obj.tau_kind) r.push('缺 τ 定义')
    if (finite(v.kl)&&obj.kl_method!=='CONV') r.push('κL 需注明 CONV')
    for (const k of ['tau','sigma','sigma_tau','kl','rate','mu']) if (finite(v[k])&&v[k]<=0) r.push(k+' 须为正')
    if (finite(v.ke)&&v.ke<0) r.push('开路电子热导为负')
    for (const k of ['closed']) if (finite(v[k])&&v[k]<0) r.push('闭路热导为负')
    if (finite(v.rate)&&v.rate>0&&obj.point&&!r.length) v.lifetime=1e15/v.rate
    if (finite(v.sigma_tau)&&v.sigma_tau>0) {
      if (!['constant','transport','DP'].includes(obj.tau_kind)||!finite(v.tau)) r.push('σ/τ 缺可直接使用的输运 τ')
      else {
        const s=v.sigma_tau*v.tau*1e-15
        if (finite(v.sigma)&&Math.abs(s-v.sigma)>Math.max(1e-10,Math.abs(s)*1e-4)) r.push('σ 与 σ/τ × τ 不符')
        else if (!r.length) v.sigma=s
      }
    }
    if (finite(v.sigma)&&v.sigma>0&&finite(v.S)) {
      const pf=(v.S*1e-6)**2*v.sigma
      if (!r.length) v.PF=pf*1000
      if (finite(v.closed)&&obj.T) {
        const open=v.closed-pf*obj.T
        if (open<0) r.push('开路修正后为负')
        else if (finite(v.ke)&&Math.abs(open-v.ke)>Math.max(1e-6,Math.abs(open)*1e-4)) r.push('开闭路数值不自洽')
        else if (!r.length) v.ke=open
      }
    }
    if (!r.length&&finite(v.kl)&&finite(v.ke)) {
      v.total=v.kl+v.ke
      if (finite(v.PF)) v.zt=v.PF*1e-3*obj.T/v.total
    }
    if (Object.values(v).some(x=>!finite(x))) r.push('运算超出数值范围')
    if (r.length) {
      delete v.zt
      delete v.total
      delete v.PF
      delete v.lifetime
    }
    return obj
  }
  // Mirror the sequence fields in parse_epw_mobility.py. One native CSV represents one log.
  // Neither the physical order of CSV rows nor a new carrier can revive an older solve.
  function epwChecks(input) {
    const failures=new Map()
    const native=[]
    const validId=x=>/^[1-9]\d*$/.test(x)&&Number.isSafeInteger(+x)
    const reject=(i,reason)=>{
      if(!failures.has(i))failures.set(i,[])
      failures.get(i).push(reason)
    }
    let unordered=false
    input.forEach((r,i)=>{
      if(!['block_fmt','block_idx','block_status','solve_idx','run_idx'].some(k=>k in r))return
      const it=r.iteration||'0'
      const indices=[r.run_idx,r.solve_idx,r.block_idx,r.source_line]
      if(!indices.every(validId)||(it!=='0'&&!validId(it))||!carrier(r.carrier))unordered=true
      const obj={i,r,kind:carrier(r.carrier),run:+r.run_idx,solve:+r.solve_idx,step:+it,
        block:+r.block_idx,line:+r.source_line,T:number(r.T_K,'EPW T_K')}
      native.push(obj)
      if(r.block_fmt!=='tensor')reject(i,'EPW 主值或非张量块仅供诊断')
      if(r.dim!=='3'||!r.n_cm3||number(r.n_cm3)<=0)reject(i,'EPW 需三维正浓度幅值')
      if(!/^(?:EPW[-_ ]*)?IBTE$/i.test(r.source_label||'')||!obj.step)reject(i,'缺少明确的 IBTE 迭代或方法不符')
      if(r.join_id)reject(i,'EPW 原生表不可拼接其他物性')
      try{
        const d=['mu_xx','mu_yy','mu_zz'].map(k=>positive(r[k],k))
        const avg=positive(r.mu_avg_cm2Vs,'mu_avg_cm2Vs')
        for(const k of ['mu_xy','mu_xz','mu_yz'])number(r[k],k)
        if(Math.abs(d.reduce((s,v)=>s+v/3,0)-avg)>Math.max(1e-6,avg*1e-4))reject(i,'EPW 对角平均不一致')
      }catch(e){reject(i,'EPW 张量分量不完整或无效')}
    })
    if(!native.length)return failures
    native.sort((a,b)=>a.line-b.line)
    const last=native.at(-1)
    const current=p=>p.run===last.run&&p.solve===last.solve
    const expected=new Map(),latest=new Map()
    for(const [i,p] of native.entries()){
      const prev=native[i-1]
      if(prev&&(p.line===prev.line||p.block<prev.block||p.run<prev.run||
        (p.run===prev.run&&(p.solve<prev.solve||(p.solve===prev.solve&&p.step<prev.step)))||
        (p.block===prev.block&&(p.run!==prev.run||p.solve!==prev.solve||p.kind!==prev.kind||p.step!==prev.step))))unordered=true
      if(!current(p))continue
      if(!expected.has(p.kind))expected.set(p.kind,new Set())
      expected.get(p.kind).add(p.T)
      if(p.step===last.step)latest.set(p.kind,p.block)
    }
    if(unordered){
      for(const p of native)reject(p.i,'EPW 编号缺失或原始行序、块和求解批次矛盾')
      return failures
    }
    for(const block of group(native,p=>p.block).values()){
      const first=block[0]
      if(!current(first)||latest.get(first.kind)!==first.block){
        for(const p of block)reject(p.i,'EPW 历史块')
        continue
      }
      const incomplete=block.length!==expected.get(first.kind).size||block.some((p,j)=>
        p.r.block_status!=='converged'||failures.has(p.i)||p.T<=0||(j&&p.T<=block[j-1].T))
      if(incomplete)for(const p of block)reject(p.i,'EPW 末块未确认或温度、张量不完整')
    }
    return failures
  }
  function transport(input,file) {
    const rows=[]
    const failed=epwChecks(input)
    input.forEach((r,i)=>{
      const channels=Object.entries(pairedValues).filter(([,fields])=>Object.keys(fields).some(k=>r[k]))
      if (channels.length) {
        check(!r.block_fmt&&!failed.has(i)&&!commonValues.some(k=>r[k]),'第 '+(i+1)+' 条数据混合了分通道 μ、τ 和单套物性，请拆成每个载流子一行')
        check(['carrier','type'].every(k=>!r[k]||(channels.length===1&&carrier(r[k])===channels[0][0])),
          '第 '+(i+1)+' 条数据的载流子标签与分通道列矛盾')
        const meta=Object.fromEntries(Object.entries(r).filter(([k])=>!pairedKeys.has(k)))
        for (const [ch,fields] of channels) {
          const values=Object.fromEntries(Object.entries(fields).filter(([k])=>r[k]).map(([k,name])=>[name,r[k]]))
          rows.push(norm({...meta,...values,carrier:ch},file,i))
        }
        return
      }
      const row=norm({...r,detail_component:false},file,i)
      row.reasons.push(...(failed.get(i)||[]))
      rows.push(row)
      if (r.block_fmt) {
        for(const axis of ['xx','yy','zz']) {
          if (!r['mu_'+axis]) continue
          const tag=r.block_fmt==='eig'?'主值 '+axis[0]:axis
          const entry=norm({...r,direction:tag,detail_component:true,mu_avg_cm2Vs:r['mu_'+axis],tau_avg_fs:''},file,i)
          entry.reasons.push(...row.reasons.filter(reason=>!entry.reasons.includes(reason)))
          rows.push(entry)
        }
      }
    })
    const merged=[]
    for (const members of group(rows,r=>r.join||Symbol()).values()) {
      if (members.length===1) {merged.push(members[0]); continue}
      const first=members[0],reason=new Set()
      const values={}
      for (const row of members) {
        const diff=mismatches(first,row,[...conditions,'method','basis','case'])
        for(const k of ['tau_kind','scatter','kl_method','point']) {
          if (row[k]&&members.some(o=>o[k]&&o[k]!==row[k])) diff.push(meta[k]||k)
        }
        if (diff.length) reason.add('工况不一致或缺失 '+diff.join('、'))
        if (!row.source||!['ok','accepted','converged'].includes(row.status)||row.reasons.length) reason.add('合并行证据不足')
        for (const [k,x] of Object.entries(row.values)) {
          if (k in values && values[k]!==x) reason.add('合并读数冲突 '+k)
          values[k]=x
        }
      }
      if (reason.size) {
        for(const row of members){row.reasons.push(...reason);merged.push(row)}
      } else {
        const joined={...first,values,source:members.map(r=>r.source).join(' + ')}
        for (const k of ['tau_kind','scatter','kl_method','point']) joined[k]=members.find(r=>r[k])?.[k]||''
        merged.push(joined)
      }
    }
    // Duplicate keys must not let an earlier IBTE block or a repeated table win an optimization.
    const keys=[...conditions,'method','basis','scatter','case','point','tau_kind','kl_method']
    for(const same of group(merged,r=>JSON.stringify(keys.map(k=>r[k]))).values()) {
      const candidates=same.filter(r=>['accepted','converged','ok'].includes(r.status)&&!r.reasons.length)
      if (candidates.length>1) for(const r of candidates) r.reasons.push('同一工况多条记录，请核实来源')
    }
    return merged.map(evaluateTransport)
  }
  function optima(rows) {
    const eligible=rows.filter(r=>!r.reasons.length&&finite(r.values.zt))
    const keys=['task','run','batch','file','case','material','model','carrier','method','direction','basis','tau_kind','kl_method','scatter']
    return [...group(eligible,r=>JSON.stringify(keys.map(k=>r[k]))).values()].map(data=>{
      const best=data.reduce((a,b)=>b.values.zt>a.values.zt?b:a)
      const temperatures=new Set(data.filter(r=>r.n===best.n).map(r=>r.T)),densities=data.filter(r=>r.T===best.T).map(r=>r.n)
      const boundary=a=>a.length<3||!a.some(n=>n<0)||!a.some(n=>n>0)
      return {best, count:data.length, tBoundary:boundary([...temperatures].map(t=>t-best.T)),
        nBoundary:boundary(densities.map(n=>n-best.n))}
    })
  }

  function fit(x,y,order) {
    // Scaled least squares on a line or parabola. Report residuals in the input y unit.
    check(x.length===y.length&&x.length>=order+2&&new Set(x).size>=order+2,'有效档位不足')
    const scale=Math.max(...x.map(Math.abs))
    check(scale>0 && [1,2].includes(order),'拟合范围无效')
    const u=x.map(a=>a/scale),n=order+1
    const sum=xs=>xs.reduce((a,b)=>a+b,0)
    const array=fn=>Array.from({length:n},(_,i)=>fn(i))
    const a=array(i=>[...array(j=>sum(u.map(v=>v**(i+j)))),sum(u.map((v,k)=>v**i*y[k]))])
    for(let i=0;i<n;i++){
      let p=i
      for(let j=i+1;j<n;j++) if(Math.abs(a[j][i])>Math.abs(a[p][i])) p=j
      ;[a[i],a[p]]=[a[p],a[i]]
      check(Math.abs(a[i][i])>1e-12,'拟合病态，扩大采样范围')
      const d=a[i][i]
      a[i]=a[i].map(v=>v/d)
      for(let j=0;j<n;j++) if(j!==i){
        const ratio=a[j][i]
        a[j]=a[j].map((v,k)=>v-ratio*a[i][k])
      }
    }
    const coeff=array(i=>a[i][n]/scale**i)
    const fitted=x.map(v=>sum(coeff.map((c,i)=>c*v**i)))
    const mean=sum(y)/y.length
    const sse=sum(y.map((v,i)=>(v-fitted[i])**2)),sst=sum(y.map(v=>(v-mean)**2))
    check([...coeff,...fitted,sse,sst].every(finite),'拟合结果非有限')
    return {coeff,fitted,r2:sst>0?1-sse/sst:null,rmse:Math.sqrt(sse/y.length)}
  }
  function fitSeries(input,file) {
    const result=[]
    const mass='k_invA' in input[0]
    for(const rows of group(input,r=>JSON.stringify([r.material,r.model,r.series,r.direction,r.carrier,r.band,r.T_K])).values()){
      const r=rows[0],xkey=mass?'k_invA':'strain'
      check(rows.length<=5000&&r.model&&r.direction&&r.series&&r.material&&carrier(r.carrier),'拟合需要材料、模型、方向、序列和载流子')
      check(rows.every(x=>x.evidence&&['ok','accepted','converged'].includes(x.status)),'拟合数据缺少来源或状态')
      const sorted=[...rows].sort((a,b)=>number(a[xkey])-number(b[xkey]))
      const x=sorted.map(v=>number(v[xkey]))
      check(x[0]<0&&x.at(-1)>0&&x.includes(0)&&new Set(x).size===x.length,'拟合须提供零点及两侧不重复采样')
      const y=sorted.map(v=>number(v[mass?'energy_eV':'edge_eV']))
      const data=fit(x,y,mass?2:1), outputs={},notes=[]
      const plots=[{title:mass?'能带曲率':'带边形变势',x,y,fit:data,xlabel:mass?'k − k₀ (Å⁻¹)':'应变 (1)',ylabel:'能量 (eV)'}]
      if (mass) {
        check(r.band,'须提供同一条追踪能带的带号')
        const a=data.coeff[2]
        check(Math.abs(a)>1e-12&&Math.sign(a)===(carrier(r.carrier)==='p'?-1:1),'曲率接近零或与载流子不符')
        const center=-data.coeff[1]/(2*a)
        check(center>x[0]&&center<x.at(-1),'拟合极值落在窗口外')
        outputs['m* / m₀']=3.80998/Math.abs(a)
        outputs['极值偏移 (Å⁻¹)']=center
        notes.push('局部单带抛物线近似，核对简并、拟合窗口及能带追踪。')
      } else {
        check(x.every(z=>Math.abs(z)<1),'应变需要无量纲小数')
        outputs['E₁ (eV)']=data.coeff[1]
        const mean=x.reduce((a,b)=>a+b,0)/x.length
        const ss=x.reduce((a,b)=>a+(b-mean)**2,0)
        outputs['斜率标准误 (eV)']=data.rmse*Math.sqrt(x.length/(x.length-2)/ss)
        if(rows.some(o=>o.total_eV)){
          const volume=positive(r.volume_A3,'volume_A3')
          check(rows.every(z=>number(z.volume_A3)===volume),'参考体积不一致')
          const total=sorted.map(v=>number(v.total_eV)),elastic=fit(x,total,2)
          const C=2*elastic.coeff[2]/volume*160.2176634
          check(C>0,'应变能量曲率非正，暂停 DP 估算')
          outputs['C (GPa)']=C
          plots.push({title:'应变能',x,y:total,fit:elastic,xlabel:'应变 (1)',ylabel:'总能量 (eV)'})
          if(r.mstar_m0&&r.T_K){
            const m=positive(r.mstar_m0,'mstar_m0'),T=positive(r.T_K,'T_K')
            check(rows.every(z=>number(z.mstar_m0)===m)&&Math.abs(data.coeff[1])>1e-12,'质量不一致或形变势接近零')
            const mu=3.17501303e-4*C*1e9/(data.coeff[1]**2*m**2.5*T**1.5)
            outputs['μ ('+T+' K, cm²/Vs)']=mu
            outputs['τ (fs)']=mu*1e-4*m*9.1093837015e-31/1.602176634e-19*1e15
          }
        }
        notes.push('3D 单方向、统一能量参考和相同原胞。C 需单轴应变边界。μ 按 Xi 式 22 标量近似，不能代表多谷或全散射输运。')
      }
      check(Object.values(outputs).every(finite),'拟合导出量无效')
      result.push({name:[r.material,r.series,r.direction,r.carrier].join(' · '),task:file.task,run:file.run,refs:file.refs,plots,outputs,notes,
        evidence:sorted.map(r=>r.evidence)})
    }
    return result
  }
  return {csv,number,group,delta,scalar,assess,scans,transport,optima,metrics,mismatches,conditions,fit,fitSeries}
})()
if (typeof module!=='undefined') module.exports=Physics

/* QE XML DISPLACEMENT and matdyn flvec are physical displacement patterns. */
const Crystal=(()=>{
  const add=(a,b)=>a.map((v,i)=>v+b[i])
  const sub=(a,b)=>a.map((v,i)=>v-b[i])
  const mul=(a,x)=>a.map(v=>v*x)
  const dot=(a,b)=>a.reduce((sum,x,i)=>sum+x*b[i],0)
  const norm=a=>Math.hypot(...a)
  const cellVector=(cell,n)=>cell.reduce((a,b,i)=>add(a,mul(b,n[i])),[0,0,0])
  const atomSq=(u,i)=>dot(u.slice(6*i,6*i+6),u.slice(6*i,6*i+6))
  function weights(s,u){
    const atoms=s.labels.map((name,i)=>{
      const d=atomSq(u,i)
      return {name,d,m:d*s.masses[i]}
    })
    const groups=[...Physics.group(atoms,r=>r.name)].map(([name,rows])=>({name,count:rows.length,
      d:rows.reduce((v,r)=>v+r.d,0),m:rows.reduce((v,r)=>v+r.m,0)}))
    for(const k of ['d','m']){
      const total=groups.reduce((v,r)=>v+r[k],0)
      if(!(total>0))throw Error('无有效位移')
      for(const a of [...atoms,...groups])a[k]*=100/total
    }
    return {atoms,groups}
  }
  function combine(s,modes,index,second,angle=0,phase=0){
    const a=modes[index],b=modes[second]
    if(second==null||second===index)return a.u
    if(!b||Math.abs(a.f-b.f)>1e-4||Math.sign(a.f)!==Math.sign(b.f))throw Error('只开放同符号且相差不超过 0.0001 THz 的模式试混')
    const normalize=u=>{
      const m2=s.masses.reduce((v,x,i)=>v+x*atomSq(u,i),0)
      return mul(u,1/Math.sqrt(m2))
    }
    const x=normalize(a.u),y=normalize(b.u)
    const u=x.map((v,i)=>v*Math.cos(angle)+(y[i]*Math.cos(phase)+(i%2?y[i-1]:-y[i+1])*Math.sin(phase))*Math.sin(angle))
    const length=norm(u)
    if(!(length>1e-9))throw Error('振型相消，请改用另一组系数')
    return mul(u,1/length)
  }
  function period(q){
    return q.map(v=>{
      for(let i=1;i<=48;i++)if(Math.abs(i*v-Math.round(i*v))<1e-6)return i
      return null
    })
  }
  function scene(s,u,q,rep){
    const count=rep.reduce((a,b)=>a*b,1)*s.labels.length
    if(rep.length!==3||!rep.every(x=>Number.isInteger(x)&&x>=1)||count>1728)throw Error('超胞最多显示 1728 个原子')
    const atoms=[],bounds=[],cell=s.cell.map((r,i)=>mul(r,rep[i]))
    const scale=Math.max(...s.labels.map((_,i)=>Math.sqrt(atomSq(u,i))))
    if(!(scale>0))throw Error('振动幅值无效')
    for(let x=0;x<rep[0];x++)for(let y=0;y<rep[1];y++)for(let z=0;z<rep[2];z++){
      const R=[x,y,z],t=cellVector(s.cell,R),offset=2*Math.PI*dot(q,R)
      for(const [i,name] of s.labels.entries()){
        const re=[0,2,4].map(k=>u[6*i+k]/scale),im=[1,3,5].map(k=>u[6*i+k]/scale)
        atoms.push({name,i,R,offset,xyz:add(s.xyz[i],t),re,im})
      }
    }
    for(let b=0;b<8;b++)bounds.push(cellVector(cell,[1&b,(b>>1)&1,(b>>2)&1]))
    const center=mul(bounds[7],.5),radius=Math.max(...[...bounds,...atoms.map(a=>a.xyz)].map(v=>norm(sub(v,center))))
    return {atoms,bounds,cell,center,radius,rep,q}
  }
  function disp(atom,phase,amp){
    const phi=atom.offset+phase
    return atom.re.map((r,k)=>amp*(r*Math.cos(phi)-atom.im[k]*Math.sin(phi)))
  }
  function xyz(model,phase,amp,remark=''){
    if(model.rep.some((n,i)=>Math.abs(n*model.q[i]-Math.round(n*model.q[i]))>1e-6))throw Error('当前超胞与 q 不相容，先切换相容超胞')
    if(!Number.isFinite(amp)||Math.abs(amp)>.8||!Number.isFinite(phase))throw Error('候选位移参数无效')
    const coords=model.atoms.map(a=>disp(a,phase,amp))
    if(!coords.some(u=>norm(u)>1e-8))throw Error('当前相位位移为零，调整相位后再导出')
    if(model.atoms.some(a=>!/^[A-Z][a-z]?$/.test(a.name)))throw Error('物种含自定义标签，请先核对元素')
    const fmt=v=>v.map(n=>n.toFixed(10)).join(' ')
    const info='Lattice="'+fmt(model.cell.flat())+'" Properties=species:S:1:pos:R:3 pbc="T T T" diagnostic=T q="'+fmt(model.q)+'" phase_rad='+phase.toFixed(8)+' amp_A='+amp+' '+remark
    return [model.atoms.length,info,...model.atoms.map((a,i)=>a.name+' '+fmt(add(a.xyz,coords[i])))].join('\n')+'\n'
  }
  return {add,sub,mul,dot,norm,cellVector,weights,combine,period,scene,disp,xyz}
})()
if(typeof module!=='undefined')module.exports.Crystal=Crystal
