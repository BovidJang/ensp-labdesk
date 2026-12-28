// Inlined only in the final offline page. All task strings are text, never HTML.
const deviceEvents=new Map(plan.nodes.map(n=>[n.name,[]]));
const owner=e=>'device' in e?e.device:e.target;
const changes=e=>e.kind==='topology'||e.kind==='config'||e.kind==='save';
const changeText=n=>`${n.changeCount} 条改动记录`;
const timeText=value=>{
  if(!value)return '';
  const date=new Date(value);
  return isNaN(date)?value:date.toLocaleString('zh-CN',{hour12:false});
};
function initReport(){
  document.body.classList.add('final');
  $('mode').textContent=report.status;
  $('mode').className=report.verified?'mode done':'mode live';
  const nav=document.querySelector('nav');
  nav.firstElementChild.textContent='报告总览';
  element(nav,'button','操作记录').dataset.tab='history';
  const legend=$('legend');legend.replaceChildren();
  for(const [key,title] of [['up','双 UP'],['down','有 DOWN'],['','未回读']]){
    element(legend,'span',null,'legend-dot '+key);element(legend,'span',title);
  }
  element(legend,'span',' · 蓝标为改动记录数');
  for(const e of report.events){
    deviceEvents.get(owner(e))?.push(e);
  }
  for(const n of plan.nodes)n.changeCount=deviceEvents.get(n.name).filter(changes).length;
  if(!plan.nodes.length)element($('canvas'),'div','当前工程没有设备。','alert');
  $('map').setAttribute('aria-label','实验拓扑，选择设备查看改动，选择链路查看端口和状态');
  $('annotated').title='显示型号、网段、接口地址、VLAN、协议和改动标记';
}
function portStatus(value){
  if(!value)return '';
  if(/down/i.test(value))return 'down';
  return /^up\S*\s*\/\s*up/i.test(value)?'up':'';
}
function changeBadge(g,n){
  if(!n.changeCount)return;
  const badge=svg(g,'g',{class:'badge',transform:`translate(${n.x+25} ${n.y-22})`});
  svg(badge,'circle',{r:n.changeCount>9?12:10});
  svg(badge,'text',{'text-anchor':'middle',y:4},n.changeCount>99?'99+':n.changeCount);
  svg(badge,'title',{},changeText(n));
}
function reportNodeLines(n,lines){
  const desc=[n.model,n.note,...(n.protocols||[])].filter(Boolean).join(' · ');
  if(desc)lines.push([desc,'note']);
  if(n.dhcp)lines.push(['DHCP','addr']);
  const physical=new Set();
  for(const l of plan.links)for(const side of ['left','right']){
    if(l[side]===n.name&&l[side+'Address'])physical.add(l[side+'Port'].toLowerCase());
  }
  const extra=n.addresses.filter(a=>!physical.has(a.split(' ')[0].toLowerCase()));
  for(const text of extra.slice(0,3))lines.push([text,'addr']);
  if(extra.length>3)lines.push([`另有 ${extra.length-3} 个地址 · 点击查看`,'addr']);
}
function drawTips(parent){
  for(const tip of plan.labels){
    const w=size(tip.text),x=tip.x*stretchX,y=tip.y*stretchY;
    const r=reserve([0,25,-25,50,-50].map(offset=>({x,y:y+offset,w,h:22})));
    svg(parent,'rect',{x:r.x,y:r.y,width:r.w,height:r.h,rx:3,fill:'#fff7d5',stroke:'#e9d799'});
    svg(parent,'text',{x:r.x+4,y:r.y+16},tip.text);
  }
}
function field(parent,label,value){
  if(value==null||value==='')return;
  element(parent,'span',label);element(parent,'b',value);
}
function resultRow(parent,text,status,pass='通过',fail='未通过',pending='待核对'){
  const row=element(parent,'div',null,'result');
  const label=element(row,'span',text);
  const [title,cls]=status===true?[pass,'good']:status===false?[fail,'bad']:[pending,'pending'];
  element(row,'span',title,'tag '+cls);
  return label;
}
function evidenceText(row){
  return [row.target,row.ping?'Ping '+row.ping:'',...Object.entries(row.expect||{}).map(([k,v])=>`${k} 包含 ${v}`)].filter(Boolean).join(' · ');
}
function checkTitle(key,row){
  if(key==='topology')return '拓扑静态检查';
  if(key==='reference')return '与确认方案比对';
  if(key.startsWith('manual:'))return '人工 · '+key.slice(7);
  if(row&&evidenceText(row))return evidenceText(row);
  const check=key.match(/^check:(\d+):(.+)$/);
  return check?`${check[2]} · 检查 ${check[1]}`:key;
}
function showResults(){
  const part=section('实验结果','check');
  const outcomes=Object.entries(report.outcomes);
  const passed=outcomes.filter(([,v])=>v===true).length;
  const metrics=element(part,'div',null,'metrics');
  for(const [value,label] of [[outcomes.length?`${passed}/${outcomes.length}`:'—','已通过检查'],[plan.nodes.filter(n=>n.changeCount).length,'有改动的设备'],[report.events.filter(changes).length,'改动记录']]){
    const metric=element(metrics,'div',null,'metric');element(metric,'b',value);element(metric,'span',label);
  }
  if(!report.verified)element(part,'p','验收未通过或尚未完成，本页仅记录当前进度。','alert');
  element(part,'p','导出时间 · '+timeText(report.generatedAt),'caption-small');
  element(part,'p','点击设备查看改动前后、配置命令和检查记录。点击链路核对两端的地址、VLAN 和状态。','caption-small');
  if(plan.nodes.some(n=>n.addressSource==='成功命令'||(!n.configuration&&Object.values(n.portVlans).some(Boolean)))){
    element(part,'p','部分标注来自成功命令，未回读确认。数据来源见设备与链路详情。','caption-small');
  }
  if(report.problems.length)list(section('问题与说明','hint'),report.problems);
  const checks=section('验收明细','check');
  const last=new Map();
  for(const event of report.events){
    if(event.historical)continue;
    if(event.kind==='invalidate'||event.kind==='config')last.clear();
    if(event.kind==='verify')for(const row of event.rows||[])last.set(row.key,row);
    if(event.kind==='probe'&&event.key)last.set(event.key,event);
  }
  if(!outcomes.length)element(checks,'p','暂无有效的验收结论。');
  for(const [key,value] of outcomes){
    const row=last.get(key);
    const title=resultRow(checks,checkTitle(key,row),row?.pending?null:value);
    if(row?.target&&nodes.has(row.target))jumpToDevice(title,row.target,2);
    if(row?.errorCode==='DEVICE_IO')element(checks,'p','设备未响应，未取得检查结果。','caption-small');
    if(row?.details){
      const d=row.details;
      const note=text=>element(checks,'p',text,'caption-small');
      for(const msg of [...(d.errors||[]),...(d.warnings||[])])note(msg);
      for(const [field,label] of [['missingDevices','缺少设备'],['extraDevices','额外设备']]){
        if(d[field]?.length)note(label+'：'+d[field].join('、'));
      }
      for(const c of d.changedDevices||[])note(`${c.name} · ${fields[c.field]||c.field}：方案 ${valueText(c.expected)}，实际 ${valueText(c.actual)}`);
      for(const [field,label] of [['missingLinks','缺少链路'],['extraLinks','额外链路']]){
        for(const l of d[field]||[])note(`${label}：${l.left} ${l.leftPort||l.leftInterface||''} — ${l.right} ${l.rightPort||l.rightInterface||''}`);
      }
    }
  }
  if(report.pings.length){
    const pings=section('最近连通检查','plan');
    for(const p of report.pings){
      const title=resultRow(pings,`${p.target} → ${p.ping}`,p.reachable,'可达','不可达','无结论');
      if(nodes.has(p.target))jumpToDevice(title,p.target,2);
    }
  }
}
function jumpToDevice(label,name,tabIndex){
  const text=label.textContent;label.replaceChildren();
  const button=element(label,'button',text,'jump');
  button.title='查看 '+name+' 的详情';
  button.onclick=()=>showDevice(nodes.get(name),tabIndex);
}
function deviceDirectory(){
  const input=element(inspector,'input',null,'search');
  input.type='search';input.placeholder='搜索设备、IP、VLAN 或协议';
  input.setAttribute('aria-label',input.placeholder);
  const rows=element(inspector,'div');
  function filter(){
    rows.replaceChildren();
    const query=input.value.trim().toLowerCase();
    for(const n of plan.nodes){
      const text=[n.name,n.model,n.note,n.ip,n.gateway,...n.addresses,...Object.values(n.portVlans),...(n.protocols||[])];
      if(text.join(' ').toLowerCase().includes(query))deviceRow(n,rows);
    }
    if(!rows.childElementCount)element(rows,'p','没有匹配的设备。','caption-small');
  }
  input.oninput=filter;filter();
}
function showEvidence(){
  const planned=[...(report.checks||[]).map(evidenceText),...(report.manual||[])];
  if(planned.length){
    const part=element(inspector,'details');element(part,'summary','查看原定验收条件');list(part,planned);
  }
  if(plan.labels.length)list(section('工程图注','paper'),plan.labels.map(l=>l.text));
  if(report.snapshots.length){
    const part=section('证据索引','paper');
    element(part,'p','原始文件保存在实验目录，不随网页嵌入。','caption-small');
    for(const snapshot of report.snapshots)list(part,Object.values(snapshot));
  }
}
const fields={name:'设备名',model:'型号',position:'坐标',ip:'IP 地址',mask:'掩码',gateway:'网关',dns1:'首选 DNS',dns2:'备用 DNS',dhcp:'DHCP'};
const eventNames={config:'下发配置',save:'单独保存',exec:'查看命令',probe:'设备检查',start:'启动设备',invalidate:'验收失效',verify:'批量验收'};
function valueText(v){return v==null?'无':typeof v==='boolean'?(v?'开启':'关闭'):String(v);}
function eventCard(parent,e,expanded=false){
  const card=element(parent,'details',null,'event');card.open=expanded;
  const heading=element(card,'summary',[e.target,e.action||eventNames[e.kind]||e.kind].filter(Boolean).join(' · '));
  element(heading,'time',[timeText(e.time),e.historical?'拓扑修改前':'',e.device&&e.device!==e.target?'现名 '+e.device:''].filter(Boolean).join(' · '));
  if(e.note)element(card,'p',e.note);
  if(e.kind==='topology')for(const item of e.fields){
    const line=element(card,'p',null,'diff');element(line,'strong',(fields[item.field]||item.field)+'　');
    if(item.before!=null){element(line,'span',valueText(item.before),'before');element(line,'span',' → ');}
    element(line,'span',valueText(item.after),'after');
  }
  if(e.kind==='config'||e.kind==='save'){
    const status={applied:'已下发，未请求保存',save_failed:'保存失败',save_unconfirmed:'未确认保存',rejected:'命令被拒绝',
      entry_failed:'进入视图失败',exit_unconfirmed:'未确认退出视图',timeout:'命令超时',unknown:'执行结果未知',error:'执行失败'};
    const failed=['save_failed','entry_failed','rejected','error'].includes(e.status);
    const state=status[e.status]||'未确认保存';
    resultRow(card,'配置状态',e.saved?true:failed?false:null,'已保存',state,state);
  }
  for(const cmd of e.commands||[]){
    const item=typeof cmd==='string'?{command:cmd}:cmd;
    const ok=item.ok??(item.status?item.status==='ok':null);
    const uncertain=!ok&&['timeout','unknown'].includes(item.status||e.status);
    resultRow(card,item.command,uncertain?null:ok,'成功','失败',uncertain?'未确认':'未记录').className='cmd';
    if(ok===false&&item.output)element(card,'pre',item.output);
  }
  if(e.skipped)element(card,'p',`另有 ${e.skipped} 条命令未取得执行结果。`,'caption-small');
  if(e.kind==='probe'){
    if(e.errorCode==='DEVICE_IO')element(card,'p','设备未响应，未取得检查结果。','alert');
    if(e.ping)resultRow(card,'Ping '+e.ping,e.errorCode?null:e.reachable,'可达','不可达','无结论');
    for(const key of e.checks||[]){
      if(e.expect?.[key])resultRow(card,key+' 包含 '+e.expect[key],e.matches?.[key],'符合','不符');
      else resultRow(card,'只读检查 · '+key,e.matches?.[key],'已读取','读取失败','未记录');
    }
  }
  if(e.kind==='verify')for(const row of e.rows||[])resultRow(card,checkTitle(row.key,row),row.pending?null:row.ok);
  if(e.kind==='invalidate')element(card,'p',({reload:'工程重新加载',config:'配置已变更',resume:'恢复任务'})[e.reason]||e.reason);
  if(e.kind==='start'){
    resultRow(card,'设备控制台',e.allReady,'全部就绪','未全部确认');
    for(const r of e.failures||[])element(card,'p',`${r.name} · ${r.reason}`);
    for(const r of e.restarts||[])element(card,'p',`${r.name} · ${r.action} · ${r.after}`);
  }
}
function showHistory(){
  const part=section(`操作记录 · ${report.events.length}`,'paper');
  element(part,'p','按时间倒序排列。展开查看当时的操作，历史结果不代表当前状态。','caption-small');
  for(const e of [...report.events].reverse())eventCard(part,e);
}
function showDeviceReport(n,data,zone,initialTab){
  field(data,'设备型号',n.model);field(data,'方案角色',n.note);field(data,'方案分区',zone);
  field(data,'终端地址',n.dhcp?'DHCP':address(n));if(!n.dhcp)field(data,'网关',n.gateway);
  const entries=deviceEvents.get(n.name);
  const edits=entries.filter(changes).reverse();
  const checks=entries.filter(e=>e.kind==='probe'||e.kind==='exec').reverse();
  const detail=element(inspector,'section');
  const tabs=element(detail,'div',null,'detail-tabs');
  const view=element(detail,'div');
  function switchTo(index){
    [...tabs.children].forEach((btn,i)=>btn.setAttribute('aria-pressed',i===index));
    view.replaceChildren();
    if(index===1){
      const props=element(view,'div',null,'data');props.style.marginTop='14px';
      field(props,'地址来源',n.addressSource);field(props,'路由协议',n.protocols?.join('、'));field(props,'Console',n.consolePort||'');field(props,'空闲接口',n.freeInterfaces?.toString());
      field(props,'设备坐标',`${n.x}, ${n.y}`);field(props,'地址掩码',n.mask);
      field(props,'DNS',[n.dns1,n.dns2].filter(Boolean).join(' / '));
      if(n.addresses.length){element(view,'h3','接口地址');list(view,n.addresses);}
      const ports=new Set([...Object.keys(n.portVlans).filter(k=>n.portVlans[k]),...Object.keys(n.portStates||{})]);
      if(ports.size){
        element(view,'h3','接口与 VLAN');
        element(view,'p','状态：物理 / 协议。VLAN 来源：'+(n.configuration?'配置回读':'成功命令')+'。','caption-small');
        for(const port of ports){
          const state=n.portStates?.[port], label=[port,n.portVlans[port]].filter(Boolean).join(' · ');
          resultRow(view,label,state?portStatus(state)==='up':null,state,state,'未回读');
        }
      }
      if(n.configuration){element(view,'h3','设备配置回读');element(view,'pre',n.configuration);}
      else if(n.consolePort)element(view,'p','本轮没有完整配置回读，请结合改动记录核对。','caption-small');
      return;
    }
    const items=index===0?edits:checks;
    if(!items.length)element(view,'p',index===0?'本轮没有记录到该设备的改动。':'本轮没有该设备的检查记录。','caption-small');
    items.forEach((e,i)=>eventCard(view,e,i===0||e.kind==='config'||(e.kind==='topology'&&e.action==='修改设备')));
  }
  [`改动 ${edits.length}`,'当前配置',`检查 ${checks.length}`].forEach((label,i)=>{element(tabs,'button',label).onclick=()=>switchTo(i);});
  switchTo(initialTab??(edits.length?0:1));
}
function linkEvidence(part,n,l,side){
  const state=l[side+'State'];
  const info=[state?'物理 / 协议：'+state:'接口状态未回读',
    l[side+'Address']||n.ip||n.dhcp?'地址来源：'+n.addressSource:'',
    n.gateway&&!n.dhcp?'网关：'+n.gateway:'',l[side+'Vlan']?(n.configuration?'VLAN 来自回读':'VLAN 来自命令记录'):''];
  element(part,'p',info.filter(Boolean).join(' · '),'caption-small');
}
