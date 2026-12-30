'use strict'
const test=require('node:test')
const assert=require('node:assert/strict')
const P=require('../tools/research_lab/web/physics.js')
const C=P.Crystal
const near=(a,b,tol=1e-9)=>assert.ok(Number.isFinite(a)&&Math.abs(a-b)<=tol, a+' ≠ '+b)
const src={task:'t',name:'A',run:'r',refs:[7]}
const base={material:'X',model:'m',series:'a',method:'BoltzTraP',carrier:'n',direction:'xx',basis:'cart',T_K:'300',n_cm3:'1e19',
  kL_method:'CONV',S_uVK:'-200',sigma_Sm:'1e5',ke_closed_WmK:'2',kL_WmK:'1.2',evidence:'row1',status:'ok'}
const one=options=>P.transport([{...base,...options}],src)[0]
const scanRows=()=>[1,2,3].map((x,i)=>({scan:'grid',level:String(x),axis:'q',metric:'mu',unit:'cm2/Vs',model:'m',
  planned:'1|2|3',value:String([100,100.1,100.15][i]),T_K:'300',method:'IBTE',direction:'xx',n_cm3:'1e19',
  carrier:'n',fixed:'10',evidence:'r'+x,status:'ok'}))
const assess=rows=>P.assess(P.scans(rows,src)[0],'mu',.2)
test('unit conversions, open-circuit subtraction, PF and ZT',()=>{
  const a=one({})
  assert.deepEqual(a.reasons,[])
  near(a.values.ke,.8);near(a.values.total,2);near(a.values.PF,4);near(a.values.zt,.6)
  const b=one({n_cm3:'',n_m3:'1e25',sigma_Sm:'',sigma_Scm:'1000',S_uVK:'',S_VK:'-2d-4'})
  near(b.values.zt,.6)
  const c=one({sigma_Sm:'',sigma_over_tau:'1e19',tau_ps:'.01',tau_kind:'constant'})
  near(c.values.zt,.6);near(c.values.tau,10)
  assert.equal(P.optima([c])[0].tBoundary,true)
})
test('equivalent densities in m^-3 and cm^-3 cannot bypass duplicate checks or enter ZT rankings',()=>{
  const a={...base,n_cm3:'1e17'}
  const b={...base,n_cm3:'',n_m3:'1e23',evidence:'row2'}
  const rows=P.transport([a,b],src)
  assert.deepEqual(rows.map(r=>r.n),[1e17,1e17])
  assert.ok(rows.every(r=>r.reasons.some(s=>s.includes('同一工况'))&&r.values.zt===undefined))
  assert.deepEqual(P.optima(rows),[])
  const distinct=P.transport([a,{...b,n_m3:'1.0000000000000002e23'}],src)
  assert.notEqual(distinct[0].n,distinct[1].n)
  assert.equal(P.optima(distinct)[0].count,2)
})
test('explicit joins match equivalent density units including Fortran exponents',()=>{
  const a={...base,n_cm3:'1e17',join_id:'j',kL_WmK:''}
  const b={...base,n_cm3:'',join_id:'j',S_uVK:'',sigma_Sm:'',ke_closed_WmK:'',evidence:'row2'}
  for(const n_m3 of ['1D+23','.1d24','100000000000000000000000']){
    const rows=P.transport([a,{...b,n_m3}],src)
    assert.equal(rows.length,1)
    near(rows[0].values.zt,.6)
  }
  for(const n_m3 of ['-1e23','0','1e','1e2e3','1e999'])assert.throws(()=>one({n_cm3:'',n_m3}),/n_m3/)
})
test('guard nonphysical or inconsistent values and ambiguous units',()=>{
  for(const fields of [{ke_open_WmK:'1.0'},{ke_closed_WmK:'1.1'},{n_cm3:'-1e19'},{status:'unknown'},{basis:''},{method:''},
    {kL_method:'RTA'},{dim:'2'},{evidence:''},{direction:'xy'},{n_m3:'1e24'},{n_cm3:'0'},{sigma_Sm:'-1'},{tau_fs:'1'},
    {S_VK:'1'},{tau_ps:'1',tau_fs:'10',tau_kind:'constant'},{sigma_over_tau:'1e18',tau_fs:'5',tau_kind:'constant'},
    {sigma_over_tau:'1e19',tau_fs:'10',tau_kind:'mobility_inferred'},{T_C:'300'},{kL_WmK:'-1'},{type:'p'}]){
    const r=one(fields);assert.ok(r.reasons.length,JSON.stringify(fields));assert.equal(r.values.zt,undefined)
    assert.equal(P.optima([r]).length,0)
  }
  assert.throws(()=>one({sigma_Sm:'-Infinity'}));assert.throws(()=>one({T_K:'NaN'}))
})
test('carrier-specific DP time and mobility and per-state rate',()=>{
  const data=P.transport([{T_K:'300',mu_e_cm2Vs:'100',mu_h_cm2Vs:'90',tau_e_fs:'11',tau_h_fs:'8'}],src)
  assert.equal(data.length,2);near(data[0].values.mu,100);near(data[1].values.tau,8)
  assert.ok(data[0].reasons.length)
  near(one({state_id:'p0',rate_s_inv:'2e13'}).values.lifetime,50)
  assert.equal(one({rate_s_inv:'1e13'}).values.lifetime,undefined)
})
test('paired carrier data cannot duplicate a single transport row or overwrite the declared channel',()=>{
  const pair={tau_kind:'DP',tau_e_fs:'11',tau_h_ps:'.008'}
  assert.throws(()=>one(pair),/分通道/)
  assert.throws(()=>P.transport([{...pair,carrier:'p'}],src),/载流子/)
  assert.throws(()=>P.transport([{...pair,tau_fs:'11'}],src),/分通道/)
  const rows=P.transport([{...pair,T_K:'300',mu_e_cm2Vs:'100',mu_h_cm2Vs:'90'}],src)
  assert.deepEqual(rows.map(r=>[r.carrier,r.values.tau,r.values.mu]),[['n',11,100],['p',8,90]])
  assert.deepEqual(P.transport([{mu_h_cm2Vs:'90'}],src).map(r=>[r.carrier,r.values.mu]),[['p',90]])
  assert.ok(P.transport([{...pair,tau_e_ps:'.2'}],src)[0].reasons.some(x=>x.includes('冲突')))
  for(const fields of [{n_opt_cm3:'1e20'},{'n_cm-3':'-1e18',n_opt_cm3:'1e19'},{n_opt_cm3:'-1e19'}]) {
    const r=one(fields)
    assert.ok(r.reasons.length)
    assert.equal(r.values.zt,undefined)
  }
  near(one({'n_cm-3':'-1e19',n_opt_cm3:'1e19'}).values.zt,.6)
})
test('explicit join never borrows temperature, carrier, direction, concentration, method or tau definition',()=>{
  const a={...base,kL_WmK:'',join_id:'w',tau_kind:'constant'}
  const b={...base,S_uVK:'',sigma_Sm:'',ke_closed_WmK:'',join_id:'w',evidence:'b',tau_kind:'constant'}
  near(P.transport([a,b],src)[0].values.zt,.6)
  for(const diff of [{T_K:'600'},{direction:'zz'},{carrier:'p'},{n_cm3:'1e18'},{method:'DP'},{tau_kind:'transport'},
    {evidence:''},{model:'m2'},{basis:'primitive'},{sigma_Sm:'0'},{status:'unknown'},{series:'b'}]){
    const rows=P.transport([a,{...b,...diff}],src)
    assert.equal(rows.length,2);assert.ok(rows.every(r=>r.reasons.length&&r.values.zt===undefined))
  }
  assert.ok(P.transport([base,base],src).every(r=>r.values.zt===undefined))
})
const tensor={material:'X',model:'x',T_K:'300',basis:'cart',carrier:'electron',n_cm3:'1e19',source_label:'IBTE',block_status:'converged',
  block_fmt:'tensor',dim:'3',iteration:'3',run_idx:'1',solve_idx:'1',source_line:'20',block_idx:'3',evidence:'a',
  mu_avg_cm2Vs:'20',mu_xx:'10',mu_yy:'20',mu_zz:'30',mu_xy:'0',mu_xz:'0',mu_yz:'0'}
test('EPW complete terminal tensor, separate principal values and per-channel validity',()=>{
  const full=P.transport([tensor],src)
  assert.equal(full.length,4)
  assert.ok(full.every(r=>!r.reasons.length))
  assert.equal(full[1].direction,'xx')
  const eig=P.transport([{...tensor,block_fmt:'eig'}],src)
  assert.equal(eig.length,4);assert.match(eig[1].direction,/主值/)
  assert.ok(eig.every(r=>r.reasons.length))
  for(const fields of [{block_idx:''},{solve_idx:'-1'},{run_idx:'?'},{source_line:'0'},{iteration:'-1'},
    {dim:''},{dim:'2'},{n_cm3:'-1e19'},{source_label:'SERTA'},{source_label:'EPW-SERTA'},
    {mu_xy:''},{mu_xz:'NaN'},{mu_yz:'Inf'},{mu_xx:'-1',mu_yy:'31'},{mu_yy:''},{mu_avg_cm2Vs:'100'},
    {direction:'xx'},{block_fmt:'eig',direction:'xx'},{block_status:'unknown'}]){
    const rs=P.transport([{...tensor,...fields}],src)
    assert.ok(rs.length&&rs.every(r=>r.reasons.length),JSON.stringify(fields))
  }
})
test('EPW latest run, solve, iteration and the full temperature set override row ordering',()=>{
  const b={...tensor,block_idx:'4',source_line:'90',carrier:'hole'}
  const n=rows=>P.transport(rows,src).filter(r=>!r.reasons.length).length
  assert.equal(n([tensor,b]),8)
  assert.equal(n([tensor,{...b,block_status:'unknown'}]),4)
  for(const fields of [{run_idx:'2'},{solve_idx:'2'},{iteration:'4'},{carrier:'electron'}]) {
    const next={...b,...fields,block_status:'unknown'}
    assert.equal(n([tensor,next]),0,JSON.stringify(fields))
    assert.equal(n([next,tensor]),0)
  }
  const old={...tensor,block_idx:'1',source_line:'10',iteration:'1',T_K:'500',block_status:'unknown'}
  assert.equal(n([old,tensor]),0)
  assert.equal(n([old,tensor,{...tensor,T_K:'500',source_line:'30'}]),8)
  assert.equal(n([{...old,solve_idx:'1'},{...tensor,solve_idx:'2'}]),4)
  assert.equal(n([tensor,{...tensor,source_line:'30',n_cm3:'2e19'}]),0)
  assert.equal(n([tensor,{...tensor,source_line:'30',T_K:'500',mu_yz:''}]),0)
  assert.equal(n([tensor,{...b,run_idx:'?'}]),0)
})
test('sample optima respect fixed channel and scan boundaries at the best temperature and density',()=>{
  const rows=[]
  for(const t of [300,500,700])for(const n of [1e18,1e19,1e20])rows.push({...base,T_K:String(t),n_cm3:String(n),ke_closed_WmK:'',ke_open_WmK:'1',sigma_Sm:(n===1e19&&t===500)?'5e5':'1e5'})
  const data=P.transport(rows,src)
  const result=P.optima(data)[0]
  assert.deepEqual([result.best.T,result.best.n,result.tBoundary,result.nBoundary],[500,1e19,false,false])
  assert.equal(P.optima(data.filter(x=>x.n!==1e19||x.T===500))[0].tBoundary,true)
  assert.equal(P.optima([...data,...data.map(x=>({...x,batch:2}))]).length,2)
})
test('strict CSV and scientific number inputs',()=>{
  assert.equal(P.csv('\uFEFFa,b\n# note\n1,"a,b""c"')[0].b,'a,b"c')
  for(const v of ['x,x\n1,2','__proto__,x\n1,2','x,y\n"a,b','a,b\n1,2,3'])assert.throws(()=>P.csv(v))
  assert.equal(P.number('1D+3'),1000)
  for(const v of ['','NaN','0x20','1e999',null,false])assert.throws(()=>P.number(v))
})
test('two small adjacent changes may still drift beyond tolerance',()=>{
  const r=scanRows()
  assert.equal(assess(r).stable,true)
  const d=P.assess(P.scans(r,src)[0],'mu',.11)
  assert.equal(d.stable,false);near(d.drift.abs,.15)
  assert.equal(P.assess(P.scans(r,src)[0],'mu',null).stable,null)
  assert.equal(P.assess(P.scans(r,src)[0],'mu',.2,'percent').stable,true)
  assert.equal(P.delta(1,0).percent,null)
  assert.equal(P.delta([9,-3],[10,2]).signed,-5)
  assert.equal(P.delta([2],[1,2]),null)
})
test('planned, missing, duplicate, failed, confounded and zero-denominator scan points',()=>{
  for(const change of [{fixed:'40'},{status:'failed'},{evidence:''},{value:''},{q:'3'},{planned:''},{cost_core_h:'-1'}]){
    const r=scanRows();Object.assign(r[1],change)
    assert.equal(assess(r).stable,null,JSON.stringify(change))
  }
  const r=scanRows()
  assert.equal(assess([...r,r[2]]).stable,null);assert.equal(assess([...r].reverse()).stable,null)
  assert.equal(assess(r.slice(1)).stable,null)
  r[0].value='0'
  assert.equal(P.assess(P.scans(r,src)[0],'mu',2,'percent').stable,null)
})
test('planned order and carrier identity are checked before sorting or grouping',()=>{
  for(const changes of [{planned:'3|2|1'},{planned:'1|2|2|3'},{carrier:'?'},{carrier:'unknown'},{carrier:''}]){
    const data=scanRows().map(r=>({...r,...changes}))
    assert.equal(assess(data).stable,null,JSON.stringify(changes))
  }
  assert.equal(assess(scanRows().map(r=>({...r,carrier:'hole'}))).stable,true)
})
test('different temperature and carrier slices cannot hide a missing cell',()=>{
  const n=scanRows(),p=scanRows().map(r=>({...r,T_K:'600',carrier:'p'})).slice(0,2)
  const sets=P.scans([...n,...p],src)
  assert.equal(sets.length,2)
  assert.deepEqual(sets.map(s=>P.assess(s,'mu',.2).stable),[true,null])
})
test('mass, deformation potential, elastic constant and Xi mobility by independent SI calculation',()=>{
  const samples=[-2,-1,0,1,2].map(i=>({...base,band:'1',strain:String(i*.01),volume_A3:'200',mstar_m0:'.5',
    edge_eV:String(.5+.04*i),total_eV:String(-5+50*(i*.01)**2)}))
  const model=P.fitSeries([...samples].reverse(),src)[0]
  near(model.outputs['E₁ (eV)'],4)
  const C=160.2176634/2
  near(model.outputs['C (GPa)'],C,1e-7)
  const e=1.602176634e-19,hbar=1.054571817e-34,k=1.380649e-23,m=9.1093837015e-31*.5
  const mu=2*Math.sqrt(2*Math.PI)*e*hbar**4*C*1e9/(3*(k*300)**1.5*(4*e)**2*m**2.5)*1e4
  near(model.outputs['μ (300 K, cm²/Vs)']/mu,1,2e-6)
  near(model.outputs['τ (fs)']/ (mu*1e-4*m/e*1e15),1,2e-6)
  const bands=samples.map(r=>({...r,k_invA:r.strain,energy_eV:String(5+7.61996*Number(r.strain)**2)}))
  near(P.fitSeries(bands,src)[0].outputs['m* / m₀'],.5)
  assert.throws(()=>P.fitSeries(bands.map(r=>({...r,carrier:'p'})),src))
  assert.throws(()=>P.fitSeries(bands.slice(2),src))
  assert.throws(()=>P.fitSeries(samples.map(r=>({...r,total_eV:String(-Number(r.total_eV))})),src))
})
test('real and imaginary quadratures and periodic q translations',()=>{
  const structure={labels:['X'],masses:[3],xyz:[[0,0,0]],cell:[[2,0,0],[0,2,0],[0,0,2]]}
  const model=C.scene(structure,[0,1,0,0,0,0],[.25,0,0],[4,1,1])
  assert.deepEqual(C.period(model.q),[4,1,1])
  for(const [i,d] of [0,-.2,0,.2].entries())near(C.disp(model.atoms[i],0,.2)[0],d)
  near(C.disp(model.atoms[0],Math.PI/2,.3)[0],-.3)
  const xyz=C.xyz(model,0,.2)
  assert.match(xyz,/^4\nLattice="8/);assert.match(xyz,/X 1\.8000000000 /)
  assert.throws(()=>C.xyz({...model,rep:[2,1,1]},0,.2))
  assert.throws(()=>C.scene(structure,[1,0,0,0,0,0],model.q,[30,30,30]))
})
test('mass normalization, signed modes and complex combinations',()=>{
  const s={labels:['Ag','S'],masses:[3,1]}
  const x=C.weights(s,[1,0,0,0,0,0,0,0,0,0,0,1])
  near(x.groups[0].m,75);near(x.groups[0].d,50)
  const a={f:-1,u:[1,0,0,0,0,0,0,0,0,0,0,0]},b={f:-1,u:[0,0,0,0,0,0,1,0,0,0,0,0]}
  const y=C.combine(s,[a,b],0,1,Math.PI/4,Math.PI/2)
  near(C.weights(s,y).groups[0].m,50);near(y[6],0);near(y[7],Math.sqrt(.75))
  assert.throws(()=>C.combine(s,[a,{...b,f:1}],0,1,.3))
})
