// Run with node --test collect.test.cjs. No live APIs are used.
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const load = eval(fs.readFileSync(path.join(__dirname, '../collect.js'), 'utf8'));
const collect = (date, api) => load(date, api, {readLocalChats:true});
const day = '2021-02-05';
const start = Date.parse('2021-02-04T16:00:00Z')/1000;
const end = start+86400;
const chat = (id, fields={}) => ({
  id, kind:'codex', hostId:'local', archived:false, cwd:'C:/test',
  createdAt:start-86400, updatedAt:end+1, ...fields
});
const msg = (id,createdAt,text=id) => ({id,createdAt,type:'userMessage',content:[{type:'text',text}]});
const turn = (id,startedAt,completedAt,items,nextItemCursor) =>
  ({id,startedAt,completedAt,items,nextItemCursor});
const page = (turns,nextCursor) => ({thread:chat('A'),turns,page:{order:'newest_first',nextCursor}});
const mock = (list,read) => ({
  mcp__codex_app__list_threads: async a => ({structuredContent:list(a)}),
  mcp__codex_app__read_thread: async a => ({content:[{text:JSON.stringify(read(a))}]})
});

test('no API calls without opt-in and valid past date', async () => {
  let calls = 0;
  const api = mock(() => {calls++; return {threads:[]}}, () => {calls++});
  await assert.rejects(load(day,api));
  await assert.rejects(collect('2021-02-31',api));
  await assert.rejects(collect('9999-01-01',api));
  assert.equal(calls,0);
});

test('unknown timestamps or source: report a gap, do not read the chat', async () => {
  let reads = 0;
  const result = await collect(day,mock(() => ({
    threads:[chat('A',{createdAt:null}),chat('B',{kind:null})]
  }),()=>{reads++}));
  assert.equal(reads,0);
  assert.equal(result.issues.length,2);
});

test('Shanghai day, old chat with new turns, all three cursor levels, dedup, local only', async () => {
  const calls=[];
  const api=mock(a=>{
    assert.equal(a.archived,false);
    return a.cursor ? {threads:[chat('A')]} : {
      threads:[chat('archived',{archived:true}),chat('remote',{hostId:'remote'}),
        chat('old',{updatedAt:start-1}),chat('after',{createdAt:end})],nextCursor:'more'
    };
  }, a=>{
    calls.push([a.threadId,a.itemCursor||a.cursor||'initial']);
    assert.equal(a.includeOutputs,false);
    if(a.itemCursor) return {items:[msg('last',(end-1)*1000,'token=placeholder'),msg('after',end)]};
    if(a.cursor) return page([
      turn('early',start-1,start,[msg('before',start-1),msg('first','2021-02-04T16:00:00Z')])
    ]);
    return page([turn('late',end-1,end,[
      msg('after',end),msg('last',end-1),msg('env',end-1,'<environment_context>'),
      {type:'agentMessage',text:'ignore'}
    ],'items')],'turns');
  });
  const result=await collect(day,api);
  assert.deepEqual(result.issues,[]);
  assert.deepEqual(calls,[['A','initial'],['A','items'],['A','turns']]);
  assert.deepEqual(result.rows.map(r=>[r.id,r.text]),[['last','[已隐去]'],['first','first']]);
});

test('a chat archived between pages must leave no collected rows', async () => {
  const result=await collect(day,mock(()=>({threads:[chat('A')]}),a=>
    a.cursor ? {...page([]),thread:chat('A',{isArchived:true})} :
      page([turn('t',start,start,[msg('x',start)])],'next')));
  assert.deepEqual(result.rows,[]);
});

test('unavailable chat, uncertain cross-day append, and repeated cursor are incomplete', async () => {
  const result=await collect(day,mock(()=>({threads:[chat('A'),chat('B')]}),a=>{
    if(a.threadId==='B') throw Error('offline');
    return page([turn('t',start-1,start,[msg('before'),msg('unknown')])],'loop');
  }));
  assert.deepEqual(result.rows,[]);
  assert.ok(result.issues.length>=3);
});
