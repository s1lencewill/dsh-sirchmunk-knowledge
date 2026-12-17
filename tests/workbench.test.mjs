import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const source=readFileSync(new URL('../ui/source-card.js',import.meta.url),'utf8');
function harness(){let exports,offset=0,refOffset=0;const states=[],refs=[],effects=[];const React={useSyncExternalStore:(_,get)=>get(),createElement:(type,props,...children)=>({type,props:props||{},children:children.flat(Infinity)}),useState:initial=>{const i=offset++;if(!(i in states))states[i]=initial;return [states[i],v=>{states[i]=typeof v==='function'?v(states[i]):v;}];},useRef:v=>(refs[refOffset++]??={current:v}),useEffect:(fn,deps)=>effects.push({fn,deps})};
 const code=source.replace('exports.apply = apply;','exports.readerSegments=readerSegments; exports.Workbench=Workbench; exports.createPanelStore=createPanelStore; exports.LibraryInventory=LibraryInventory; exports.TitleLeadRow=TitleLeadRow; exports.filterSources=filterSources; exports.sourcePreview=sourcePreview; exports.excerptKey=excerptKey; exports.PanelControls=PanelControls; exports.LibraryControls=LibraryControls; exports.PdfEnhancement=PdfEnhancement; exports.apply=apply;');
 new Function('window',code)({__ModuleLoader__:{load:spec=>exports=spec.factory(()=>React)}});
 function render(component,props){offset=0;refOffset=0;const root=component(props);const nodes=[];function walk(n){if(n&&typeof n==='object'){nodes.push(n);n.children?.forEach(walk);}}walk(root);return {root,nodes,text:JSON.stringify(root,(key,v)=>typeof v==='function'?undefined:v)};}
 return {exports,render,states,effects};}
const card={libraryId:'wiki',title:'方法说明',fileName:'note.md',sourceVersion:'v1',excerpt:'四点法的真实原文。\n<script>do not execute</script>',location:{startLine:4,endLine:7},status:{identity:'undetermined',locationVerified:true}};
const tree={groups:[{library:'wiki',documents:[{key:'doc1',title:card.title,cards:[card]}]}],failures:[],pending:0,budget:{used:2,max:6}};
const props={sessionId:'session-a',active:true,tree,value:{kind:'source',card},runtime:{store:{select(){}}}};
const button=(r,name)=>r.nodes.find(n=>n.type==='button'&&n.children.includes(name));
test('manual reading stays in the reader, remembers the last window and returns to the exact answer',async()=>{
 const h=harness(),store=h.exports.createPanelStore(),runtime={store},calls=[];
 const lead={title:'合成实验',readRef:'kref-abcdefgh'};
 const answer={kind:'source',card,answerCitation:{assistantMessageId:'earlier',number:12}};
 store.select(props.sessionId,answer);
 const old=globalThis.fetch;
 globalThis.fetch=async(url,opts)=>{
   const body=JSON.parse(opts.body);calls.push(body.reference);
   assert.equal(body.libraryAction,'readTitleLead');
   const last=calls.length===2;
   return {ok:true,json:async()=>({card:{...card,citationOrigin:'read',excerpt:last?'窗口二':'窗口一'},nextRef:last?null:'kref-next1234'})};
 };
 const show=()=>h.render(h.exports.Workbench,{...props,runtime,value:store.snapshot(props.sessionId)});
 const row=()=>h.render(h.exports.TitleLeadRow,{lead,sessionId:props.sessionId,active:true,openPanel:()=>store.select(props.sessionId,{kind:'manualLead',lead})});
 try{
   const start=button(row(),'读取此文');
   start.props.onClick({});start.props.onClick({});
   await new Promise(setImmediate);
   assert.ok(!row().nodes.some(n=>n.type==='blockquote'));
   assert.match(show().text,/窗口一/);
   assert.match(show().text,/未加入回答引用/);
   await button(show(),'读取下一段').props.onClick();
   assert.match(show().text,/窗口二/);
   button(show(),'‹ 返回引用 [12]').props.onClick();
   assert.deepEqual(store.snapshot(props.sessionId),answer);
   button(row(),'查看已读正文').props.onClick({});
   assert.match(show().text,/窗口二/);
   button(show(),'上一段').props.onClick();
   assert.match(show().text,/窗口一/);
   assert.deepEqual(calls,['kref-abcdefgh','kref-next1234']);
   const other=h.render(h.exports.TitleLeadRow,{lead,sessionId:'b',active:true,openPanel(){}});
   assert.ok(button(other,'读取此文'));
 }finally{globalThis.fetch=old;}
});
test('page labels skip PDF furniture without changing original text, and only verified pages can open',()=>{
 const h=harness(),source={...card,excerpt:'PDF page 1\nArticlepubs.acs.org\nLiteral statement. 🌡',originalPageRef:'kpg1.test.signed',
   location:{...card.location,pdfPage:1,pageSource:'page-map'}};
 assert.equal(h.exports.sourcePreview(source),'Literal statement. 🌡');
 assert.match(h.exports.sourcePreview({...source,location:card.location}),/^PDF page 1/);
 const view=c=>h.render(h.exports.Workbench,{...props,value:{kind:'source',card:c}});
 for(const c of [{...source,status:{}},{...source,originalPageRef:null},{...source,location:card.location}])assert.ok(!button(view(c),'原页'));
 let r=view(source);
 assert.equal(r.nodes.find(n=>n.type==='blockquote').children[0].children[0],source.excerpt);
 const scroll={scrollTop:185};
 r.nodes.find(n=>n.props.className==='kw-reader').props.onScroll({currentTarget:scroll});
 button(r,'原页').props.onClick();
 r=view(source);
 assert.equal(button(r,'原页').props['aria-pressed'],true);
 const node=r.nodes.find(n=>n.props.className==='kw-reader');
 node.props.ref.current=scroll;
 h.effects.at(-3).fn();
 assert.equal(scroll.scrollTop,0);
 button(r,'摘录').props.onClick();view(source);h.effects.at(-3).fn();
 assert.equal(scroll.scrollTop,185);
});
test('reader steps only between matched citations from this answer, in order of use',()=>{
 const h=harness(),store=h.exports.createPanelStore(),runtime={store};
 const a={assistantMessageId:'one',citations:[{number:9,card},{number:3,unmatched:true},{number:7,card:{...card,excerpt:'next'}}]};
 const b={assistantMessageId:'two',citations:[{number:7,card:{...card,excerpt:'other'}}]};
 store.select('session-a',{kind:'source',card,answerCitation:{number:9,assistantMessageId:'one'}});
 const view=()=>h.render(h.exports.Workbench,{...props,runtime,tree:{...tree,answers:[a,b]},value:store.snapshot('session-a')});
 button(view(),'[7] ›').props.onClick();
 assert.equal(store.snapshot('session-a').card.excerpt,'next');
 assert.equal(store.snapshot('session-a').answerCitation.assistantMessageId,'one');
 button(view(),'‹ [9]').props.onClick();
 assert.equal(store.snapshot('session-a').answerCitation.number,9);
});
test('changing tabs updates the return path even from a citation list with no selected excerpt',()=>{
 const h=harness(),store=h.exports.createPanelStore(),runtime={store};
 const set=value=>store.select(props.sessionId,value);
 const show=()=>h.render(h.exports.Workbench,{...props,runtime,value:store.snapshot(props.sessionId)});
 set({kind:'answer',assistantMessageId:'earlier'});
 button(show(),'会话资料').props.onClick();
 set({kind:'manualLead',lead:{title:'手动阅读',readRef:'kref-testabcd'}});
 button(show(),'‹ 返回来源').props.onClick();
 assert.equal(store.snapshot(props.sessionId).kind,'materials');
 button(show(),'回答引用').props.onClick();
 assert.deepEqual(store.snapshot(props.sessionId),{kind:'answer',assistantMessageId:'earlier'});
});
test('inventory filters honor the most recent job, full path and original version',()=>{
 const h=harness();
 const documents=['a/test.pdf','b/test.pdf','c/test.pdf','d/test.pdf'].map((name,id)=>({name,title:name,enhanceId:'doc'+id,searchable:true,id,reviewPages:id===1?[3]:[]}));
 const jobs=[{files:documents.map(({name},i)=>({name,currentOriginal:i!==2,state:i===1?'verification-failed':'succeeded',applied:i===3}))},{files:[{name:'a/test.pdf',state:'failed',currentOriginal:true}]}];
 const view=(filter='')=>h.render(h.exports.LibraryInventory,{inventory:{documents,jobs},filter});
 button(view(),'待入库 1').props.onClick();
 assert.match(view().text,/a\/test\.pdf/);assert.doesNotMatch(view().text,/b\/test\.pdf|c\/test\.pdf|d\/test\.pdf/);
 button(view(),'解析失败 1').props.onClick();
 assert.match(view().text,/b\/test\.pdf/);assert.doesNotMatch(view().text,/a\/test\.pdf/);
 assert.match(view('missing').text,/没有匹配的文档/);
 button(view(),'待复核 1').props.onClick();assert.match(view().text,/待复核页 3/);
});

test('a retained search result opens its original context after replay and copies the correct range',async()=>{
 const {definitions}=await import('../lib/index.js');
 const presenter=definitions({}).find(tool=>tool.name==='knowledge_search').output;
 const original='温度🌡。\n命中。\n未测试更高值。';
 const chars=Array.from(original);
 const part=(a,b,startLine,endLine)=>({text:chars.slice(a,b).join(''),startChar:a,endChar:b,startLine,endLine});
 const location={startChar:5,endChar:8,startLine:2,endLine:2,pageSource:'page-map',pdfPage:2,pdfPageEnd:2};
 const hit=chars.slice(5,8).join('');
 const item={excerpt:hit,sourceCard:{...card,excerpt:hit,location},contextWindow:{source:'parent-verified',
   before:part(0,5,1,1),after:part(8,chars.length,2,3),stops:{before:'file-edge',after:'file-edge'},
   location:{startChar:0,endChar:chars.length,startLine:1,endLine:3,pageSource:'map-gap',pdfPage:null}}};
 const value={evidence:[item]};
 const model=presenter.render({},value)[0].text;
 for(const piece of [hit,'温度🌡','未测试更高值'])assert.equal(model.split(piece).length,2);
 const view=JSON.parse(model).evidence[0];
 assert.equal(view.contextBefore.text+view.excerpt+view.contextAfter.text,original);
 const [persisted]=JSON.parse(JSON.stringify(presenter.presentationMeta({},value))).sources;
 const harnessState=harness(),written=[];
 const previous=Object.getOwnPropertyDescriptor(globalThis,'navigator');
 Object.defineProperty(globalThis,'navigator',{configurable:true,value:{clipboard:{writeText:async s=>written.push(s)}}});
 try{
   const r=harnessState.render(harnessState.exports.Workbench,{...props,value:{kind:'source',card:persisted}});
   assert.ok(r.nodes.some(n=>n.props['data-knowledge-hit']===''));
   assert.equal(r.nodes.filter(n=>n.props.className==='kw-adjacent').length,2);
   await button(r,'复制摘录').props.onClick();
   await button(r,'复制含前后文的出处').props.onClick();
   assert.deepEqual(written,[hit,original+'\n\n方法说明 · L1–3']);
 }finally{if(previous)Object.defineProperty(globalThis,'navigator',previous);else delete globalThis.navigator;}
});
test('source filter and preview are literal local text, not generated conclusions',()=>{const h=harness();assert.equal(h.exports.filterSources(tree.groups,'四点法').length,1);assert.equal(h.exports.filterSources(tree.groups,'absent').length,0);assert.equal(h.exports.sourcePreview(card),'四点法的真实原文。 <script>do not execute</script>');});
test('narrow reader restores list scroll and keyboard focus without a request',()=>{
 const h=harness();
 let value={kind:'materials'},focused=0,readerFocused=0;
 const runtime={store:{select(id,selected){assert.equal(id,'session-a');value=selected;}}};
 const render=()=>h.render(h.exports.Workbench,{...props,value,runtime});
 const old=globalThis.fetch;globalThis.fetch=()=>{throw Error('No request allowed');};
 try{
  let r=render();
  const list=r.nodes.find(n=>n.props.className==='kw-sources kw-list-only');
  list.props.ref.current={scrollTop:135};
  assert.equal(list.props.hidden,false);
  assert.ok(!r.nodes.some(n=>n.props.className==='kw-reader'));
  r.nodes.find(n=>n.props.className==='kw-excerpt').props.onClick({currentTarget:{isConnected:true,focus:()=>focused++}});
  assert.equal(value.card,card);
  r=render();
  assert.equal(r.nodes.find(n=>n.props.className==='kw-sources').props.hidden,true);
  assert.ok(!r.nodes.some(n=>n.props.role==='separator'));
  r.nodes.find(n=>n.props.className==='kw-reader').props.ref.current={scrollTop:50,focus:()=>readerFocused++};
  h.effects.at(-3).fn();
  assert.equal(readerFocused,1);
  button(r,'返回列表').props.onClick();
  r=render();
  list.props.ref.current.scrollTop=0;
  h.effects.at(-1).fn();
  assert.equal(focused,1);
  assert.equal(list.props.ref.current.scrollTop,135);
  r.nodes.find(n=>n.type==='input').props.onChange({target:{value:'missing'}});
  assert.match(render().text,/没有匹配/);
 }finally{globalThis.fetch=old;}
});
test('wide reader leaves the list available and supports keyboard divider changes',()=>{
 const h=harness();
 let r=h.render(h.exports.Workbench,props);
 const split=r.nodes.find(n=>n.props.className==='kw-split');
 split.props.ref.current={clientWidth:720};
 h.effects.at(-4).fn();
 r=h.render(h.exports.Workbench,props);
 const divider=r.nodes.find(n=>n.props.role==='separator');
 divider.props.onKeyDown({key:'ArrowDown',preventDefault(){}});
 r=h.render(h.exports.Workbench,props);
 assert.equal(r.nodes.find(n=>n.props.role==='separator').props['aria-valuenow'],40);
 button(r,'展开阅读').props.onClick();
 r=h.render(h.exports.Workbench,props);
 assert.ok(button(r,'返回列表'));
 assert.equal(r.nodes.find(n=>n.props.className==='kw-sources').props.hidden,true);
});
test('numbered citations from the same PDF open their own excerpt and retain the answer on return',()=>{
 const h=harness();
 const first={...card,title:'A long synthetic paper title about an atmospheric process and its measured response across conditions',
  fileName:'paper.pdf',location:{startLine:4,endLine:7,pageSource:'page-map',pdfPage:2}};
 const second={...first,excerpt:'Literal evidence from the next page.',location:{startLine:8,endLine:9,pageSource:'page-map',pdfPage:3}};
 const answers=[{assistantMessageId:'a1',citations:[{number:7,card:first},{number:8,card:second}]}];
 let value={kind:'answer',assistantMessageId:'a1'};
 const runtime={store:{select(id,selected){assert.equal(id,'session-a');value=selected;}}};
 const render=()=>h.render(h.exports.Workbench,{...props,value,runtime,tree:{...tree,answers}});
 let r=render();
 const rows=r.nodes.filter(n=>n.props.className==='kw-citation');
 assert.deepEqual(rows.map(n=>n.children.find(x=>x?.type==='small').children[0]),['PDF 第 2 页','PDF 第 3 页']);
 assert.ok(!r.nodes.some(n=>n.props.className==='kw-reader'));
 rows[1].props.onClick();
 r=render();
 const quotation=r.nodes.find(n=>n.type==='blockquote');
 assert.equal(quotation.children[0].children[0],second.excerpt);
 assert.ok(!r.nodes.some(n=>n.type==='mark'));
 assert.equal(r.nodes.find(n=>n.props.role==='tablist').props.hidden,true);
 button(r,'‹ 本回答的 2 条引用').props.onClick();
 assert.deepEqual(value,{kind:'answer',assistantMessageId:'a1'});
});
test('hidden session cannot replace selected source; returned text stays inert',()=>{const h=harness();let calls=0;const p={...props,active:false,runtime:{store:{select(){calls++;}}}};const r=h.render(h.exports.Workbench,p);r.nodes.find(n=>n.props.className==='kw-excerpt').props.onClick();assert.equal(calls,0);assert.ok(!r.nodes.some(n=>n.props.dangerouslySetInnerHTML));assert.match(r.text,/<script>/);assert.ok(!r.nodes.some(n=>['iframe','img','script'].includes(n.type)));});
test('EOF and truncated statements remain distinct, neither offers automatic reading',()=>{const h=harness();let r=h.render(h.exports.Workbench,{...props,value:{kind:'source',card:{...card,truncationNotices:['EXCERPT_INCOMPLETE_AT_EOF']}}});assert.match(r.text,/已到文件末尾/);assert.doesNotMatch(r.text,/可能缺少条件或单位/);r=h.render(h.exports.Workbench,{...props,value:{kind:'source',card:{...card,truncationNotices:['EXCERPT_TRUNCATED']}}});assert.match(r.text,/可能缺少条件或单位/);assert.ok(!r.nodes.some(n=>n.type==='button'&&n.children.includes('继续读取')));});
test('settings are initially closed, Escape closes drawer and next-turn scope is explicit',()=>{const h=harness();let r=h.render(h.exports.PanelControls,{sessionId:'session-a',active:false});assert.ok(!r.nodes.some(n=>n.props.role==='dialog'));r.nodes.find(n=>n.props['aria-label']==='知识库设置').props.onClick();r=h.render(h.exports.PanelControls,{sessionId:'session-a',active:false});assert.match(r.text,/下一轮生效/);assert.match(r.text,/当前轮保持原上限/);r.nodes.find(n=>n.props.role==='dialog').props.onKeyDown({key:'Escape'});assert.ok(!h.render(h.exports.PanelControls,{sessionId:'session-a',active:false}).nodes.some(n=>n.props.role==='dialog'));});
test('new sources do not change selected card or reader effect dependency',()=>{const h=harness();const before=h.render(h.exports.Workbench,props);const dep=h.effects.at(-1).deps[0];const after=h.render(h.exports.Workbench,{...props,tree:{...tree,groups:[...tree.groups,{library:'other',documents:[{key:'new',title:'New',cards:[{...card,title:'New',fileName:'other.md'}]}]}]}});assert.equal(h.effects.at(-1).deps[0],dep);assert.equal(before.nodes.find(n=>n.props['aria-pressed']===true).children[0],after.nodes.find(n=>n.props['aria-pressed']===true).children[0]);});

test('code, math and table blocks scroll separately without losing characters or interpreting HTML',()=>{const h=harness();const input='intro\n```js\n<script>literal</script>\n```\n|value|unit|\n|3.0|M/atm|\n$$x=1$$\noutro';const parts=h.exports.readerSegments(input);assert.equal(parts.map(p=>p.text).join(''),input);assert.equal(parts.filter(p=>p.block).length,3);});

test('copy preserves the exact excerpt and separates provenance from document text',async()=>{
 const h=harness(),written=[],oldNavigator=Object.getOwnPropertyDescriptor(globalThis,'navigator');
 Object.defineProperty(globalThis,'navigator',{configurable:true,value:{clipboard:{writeText:async value=>written.push(value)}}});
 const oldFetch=globalThis.fetch;globalThis.fetch=()=>{throw Error('Clipboard must not dispatch a request');};
 try{
  const r=h.render(h.exports.Workbench,props);
  await button(r,'复制摘录').props.onClick();
  await button(r,'复制出处').props.onClick();
  assert.equal(written[0],card.excerpt);
  assert.match(written[1],/方法说明/);assert.doesNotMatch(written[1],/sourceVersion|v1/);
  assert.doesNotMatch(written[1],/<script>/);assert.doesNotMatch(written[1],/kref-|krh1\.|Bearer/);
 }finally{globalThis.fetch=oldFetch;if(oldNavigator)Object.defineProperty(globalThis,'navigator',oldNavigator);else delete globalThis.navigator;}
});

test('checking cloud configuration shows progress and confirms even an unchanged result',async()=>{
 const h=harness(),oldFetch=globalThis.fetch,requests=[];
 const probe={available:true,tokenConfigured:true,adapterVersion:'fixture'};
 let resolveManual;
 globalThis.fetch=async(url,options)=>{
  const body=JSON.parse(options.body);requests.push(body);
  if(body.libraryAction==='pdfFiles')return {ok:true,json:async()=>({pdfs:[]})};
  if(body.libraryAction==='providerStatus')return {ok:true,json:async()=>({jobs:[]})};
  assert.equal(body.libraryAction,'providerProbe');
  if(requests.filter(r=>r.libraryAction==='providerProbe').length>1)await new Promise(resolve=>{resolveManual=resolve;});
  return {ok:true,json:async()=>probe};
 };
 const props={sessionId:'session-a',libraryId:'A'};
 const render=()=>h.render(h.exports.PdfEnhancement,props),cleanup=[];
 try{
  render();for(const {fn} of h.effects)cleanup.push(fn());
  await new Promise(setImmediate);
  const click=button(render(),'检查配置').props.onClick;
  const manual=click();await click();
  let view=render();
  assert.equal(button(view,'检查中…').props.disabled,true);
  assert.match(view.text,/正在读取本机 MinerU 配置/);
  assert.equal(requests.filter(r=>r.libraryAction==='providerProbe').length,2);
  resolveManual();await manual;
  view=render();
  assert.equal(button(view,'检查配置').props.disabled,false);
  const status=view.nodes.find(node=>node.props.className==='kw-pdf-check').children[1];
  assert.equal(status.props.role,'status');
  assert.match(status.children[0],/检查完成 .*Token 已配置。有效性将在实际请求中确认。/);
  assert.deepEqual(requests.filter(r=>r.libraryAction==='providerProbe'),Array.from({length:2},()=>({
    libraryAction:'providerProbe',libraryId:'A',providerId:'mineru-cloud',
  })));
 }finally{for(const fn of cleanup)fn?.();globalThis.fetch=oldFetch;}
});

test('provider checks ignore old responses and show actionable errors, timeouts and retries',async()=>{
 const h=harness(),oldFetch=globalThis.fetch;
 let closedCloud,cloudSignal,cloudCalls=0,localCalls=0;
 const probe={available:true,tokenConfigured:true,adapterVersion:'fixture'};
 globalThis.fetch=async(url,options)=>{
  const body=JSON.parse(options.body);
  if(body.libraryAction==='pdfFiles')return {ok:true,json:async()=>({pdfs:[]})};
  if(body.libraryAction==='providerStatus')return {ok:true,json:async()=>({jobs:[]})};
  assert.equal(body.libraryAction,'providerProbe');
  if(body.providerId==='mineru-cloud'){
   if(++cloudCalls===2){cloudSignal=options.signal;await new Promise(resolve=>{closedCloud=resolve;});}
   return {ok:true,json:async()=>probe};
  }
  assert.equal(body.providerId,'local-mineru');
  switch(++localCalls){
   case 1:return {ok:true,json:async()=>({available:false,code:'MINERU_LOCAL_MODEL_UNAVAILABLE'})};
   case 2:return {ok:false,json:async()=>({code:'BUILD_MISMATCH'})};
   case 3:throw new DOMException('synthetic timeout','TimeoutError');
   default:return {ok:true,json:async()=>({available:true,adapterVersion:'fixture',destination:'127.0.0.1',inference:'local-reported'})};
  }
 };
 const props={sessionId:'session-a',libraryId:'A'};
 const render=()=>h.render(h.exports.PdfEnhancement,props),cleanup=[];
 try{
  render();for(const {fn} of h.effects)cleanup.push(fn());
  await new Promise(setImmediate);
  const cloud=button(render(),'检查配置').props.onClick();
  render().nodes.find(node=>node.type==='label'&&node.children.includes('本地 MinerU')).children[0].props.onChange();
  assert.equal(cloudSignal.aborted,true);
  cleanup.at(-1)();render();cleanup.push(h.effects.at(-1).fn());
  await new Promise(setImmediate);
  closedCloud();await cloud;
  assert.match(render().text,/服务尚未提供选定档位/);
  assert.doesNotMatch(render().text,/Token 已配置/);
  await button(render(),'检查可用性').props.onClick();
  assert.match(render().text,/检查失败 · 组件版本不一致/);
  await button(render(),'检查可用性').props.onClick();
  assert.match(render().text,/检查失败 · 检查超时/);
  await button(render(),'检查可用性').props.onClick();
  assert.match(render().text,/检查完成 .*当前解析方式可用/);
 }finally{for(const fn of cleanup)fn?.();globalThis.fetch=oldFetch;}
});

test('published cached PDF results show completion and need no new task',async()=>{
 const h=harness(),oldFetch=globalThis.fetch,actions=[];
 const file={id:'pdf-a',name:'fixture.pdf',bytes:300,enhancementApplied:true},row={name:file.name,applied:true,state:'succeeded',reusedResult:true,taskId:'fixture-task'};
 const pendingFile={id:'pdf-b',name:'pending.pdf',bytes:300};
 const job={jobId:'kpjob-fixture',providerId:'mineru-cloud',ready:true,running:false,files:[row]};
 const pending={...job,jobId:'kpjob-pending',files:[{...row,name:pendingFile.name,applied:false,reusedResult:false,currentOriginal:true}]};
 const replies={providerProbe:{available:true,adapterVersion:'fixture',tokenConfigured:true,capabilities:{text:'supported',pages:'supported',images:'unknown',regions:'unknown'}},pdfFiles:{pdfs:[file,pendingFile]},
   providerStatus:{jobs:[job,pending]},providerPlan:{planId:'kpplan-fixture',providerId:'mineru-cloud',
     files:[{...file,action:'cached',pages:1,applied:true}],uploadCount:0,startAvailable:true},providerCancel:{}};
 globalThis.fetch=async(url,options)=>{const {libraryAction}=JSON.parse(options.body);actions.push(libraryAction);
   assert.ok(Object.hasOwn(replies,libraryAction),libraryAction);return {ok:true,json:async()=>replies[libraryAction]};};
 const props={sessionId:'session-a',libraryId:'A'};
 const render=()=>h.render(h.exports.PdfEnhancement,props);
 const cleanup=[];
 try{
  render();for(const {fn} of h.effects)cleanup.push(fn());
  await new Promise(resolve=>setImmediate(resolve));
  let view=render();
  assert.match(view.text,/1\/1 份已入库/);
  assert.match(view.text,/本批全部复用已有结果，未上传 PDF/);
  assert.match(view.text,/解析完成 · 待入库/);
  assert.equal(view.nodes.filter(n=>n.type==='button'&&n.children.includes('查看结果并入库')).length,1);
  assert.doesNotMatch(view.text,/解析器 未确认/);
  const requestsBeforeSelection=actions.length;
  const select=(index,checked)=>render().nodes.filter(n=>n.type==='input'&&n.props.type==='checkbox').slice(-2)[index].props.onChange({target:{checked}});
  select(0,true);select(1,true);
  view=render();assert.match(view.text,/1 份已入库，遇到相同结果会跳过/);assert.match(view.text,/1 份已解析、待入库/);
  assert.equal(actions.length,requestsBeforeSelection);
  select(1,false);
  await button(render(),'查看处理清单').props.onClick();
  view=render();assert.match(view.text,/无需上传或再次入库/);assert.equal(button(view,'确认开始处理'),undefined);
  button(view,'完成').props.onClick();assert.deepEqual(actions.slice(-2),['providerPlan','providerCancel']);
 }finally{for(const fn of cleanup)fn?.();globalThis.fetch=oldFetch;}
});

test('an enhanced PDF publish keeps its receipt when refreshing the library list fails',async()=>{
 const h=harness(),oldFetch=globalThis.fetch,actions=[],projections=[];
 let published=false,refreshFailed=true;
 globalThis.fetch=async(url,options)=>{
  const {libraryAction}=JSON.parse(options.body);actions.push(libraryAction);
  if(libraryAction==='publish')return published?{ok:true,json:async()=>({code:'LIBRARY_PUBLISHED',libraryId:'A',documents:2,enhancedFiles:['fixture.pdf']})}:
    {ok:false,json:async()=>({code:'SOURCE_CHANGED'})};
  if(refreshFailed)throw Error('synthetic list error');
  return {ok:true,json:async()=>({libraries:[{id:'A',documents:2}]})};
 };
 const props={sessionId:'session-a',state:{selectedLibraryId:'A',libraries:[{id:'A',name:'测试库',updateAvailable:true}]},onProjection:v=>projections.push(v)};
 const render=()=>h.render(h.exports.LibraryControls,props);
 try{
  button(render(),'增强解析 PDF').props.onClick();
  render().nodes.find(n=>n.type===h.exports.PdfEnhancement).props.onPreview({previewId:'fixture',name:'测试库',documents:2,
    diff:{added:[],changed:[],removed:[]},quality:[],problems:[],excluded:[],canPublish:true,enhancedFiles:['fixture.pdf']});
  let view=render();assert.equal(button(view,'确认入库').props.disabled,true);
  view.nodes.find(n=>n.type==='input'&&n.props.type==='checkbox').props.onChange({target:{checked:true}});
  await button(render(),'确认入库').props.onClick();
  view=render();assert.ok(button(view,'确认入库'));assert.doesNotMatch(view.text,/增强结果已入库/);
  published=true;await button(view,'确认入库').props.onClick();
  view=render();assert.match(view.text,/增强结果已入库/);assert.match(view.text,/1 份 PDF 的增强结果已写入「测试库」/);
  assert.match(view.text,/fixture\.pdf/);assert.match(view.text,/知识库列表暂未刷新/);assert.equal(button(view,'确认入库'),undefined);
  refreshFailed=false;await button(view,'刷新列表').props.onClick();
  view=render();assert.match(view.text,/增强结果已入库/);assert.doesNotMatch(view.text,/知识库列表暂未刷新/);
  assert.equal(projections.length,1);assert.deepEqual(actions,['publish','publish','refresh','refresh']);
  button(view,'返回解析任务').props.onClick();assert.ok(render().nodes.some(n=>n.type===h.exports.PdfEnhancement));
 }finally{globalThis.fetch=oldFetch;}
});

test('duplicate enhancement preview has no publish action and a concurrent publish reports no change',async()=>{
 const h=harness(),oldFetch=globalThis.fetch,actions=[];
 globalThis.fetch=async(url,options)=>{
  const {libraryAction}=JSON.parse(options.body);actions.push(libraryAction);
  const value=libraryAction==='publish'?{code:'LIBRARY_ENHANCEMENTS_UNCHANGED',libraryId:'A',enhancedFiles:[],alreadyEnhancedFiles:['fixture.pdf']}:
    libraryAction==='refresh'?{libraries:[{id:'A'}]}:{code:'PREVIEW_CANCELLED'};
  return {ok:true,json:async()=>value};
 };
 const props={sessionId:'session-a',state:{selectedLibraryId:'A',libraries:[{id:'A',name:'测试库',updateAvailable:true}]},onProjection() {}};
 const render=()=>h.render(h.exports.LibraryControls,props);
 const preview={previewId:'fixture',name:'测试库',documents:2,diff:{added:[],changed:[],removed:[]},quality:[],problems:[],excluded:[],canPublish:true};
 const open=value=>{
  button(render(),'增强解析 PDF').props.onClick();
  render().nodes.find(n=>n.type===h.exports.PdfEnhancement).props.onPreview({...preview,...value});
 };
 try{
  open({enhancedFiles:[],alreadyEnhancedFiles:['fixture.pdf'],unchangedEnhancements:true});
  let view=render();assert.match(view.text,/无需再次入库/);assert.match(view.text,/fixture\.pdf/);
  assert.equal(button(view,'确认入库'),undefined);assert.equal(button(view,'建立并校验知识库'),undefined);
  await button(view,'完成').props.onClick();assert.deepEqual(actions,['cancel']);
  open({enhancedFiles:['fixture.pdf'],alreadyEnhancedFiles:[]});
  render().nodes.find(n=>n.type==='input'&&n.props.type==='checkbox').props.onChange({target:{checked:true}});
  await button(render(),'确认入库').props.onClick();
  view=render();assert.match(view.text,/无需再次入库/);assert.match(view.text,/fixture\.pdf/);
  assert.doesNotMatch(view.text,/增强结果已入库|已写入/);
  assert.deepEqual(actions,['cancel','publish','refresh']);
 }finally{globalThis.fetch=oldFetch;}
});
