const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const root = path.join(__dirname, "..");
const code = fs.readFileSync(path.join(root,"app/static/app.js"),"utf8");
const seed = JSON.parse(fs.readFileSync(path.join(root,"app/seed.json"),"utf8"));

function setup() {
  const values = new Map();
  const context = vm.createContext({
    window:{ATLAS_PREVIEW:true,ATLAS_SEED:seed},
    localStorage:{setItem:(k,v)=>values.set(k,v),getItem:k=>values.get(k)},
    document:{getElementById:()=>({})},
    structuredClone,
  });
  vm.runInContext(code.replace(/setup\(\);\s*$/,""),context);
  vm.runInContext("initPreview();previewRequest('/api/login',{method:'POST',body:{username:'demo-admin',password:'AtlasDemoAdmin!2026'}})",context);
  return {run:source=>vm.runInContext(source,context),values};
}

test("preview seeds all twelve records and audit events",()=>{
  const {run}=setup();
  assert.equal(run("previewRequest('/api/assets',{}).length"),12);
  assert.equal(run("previewRequest('/api/activity',{}).length"),12);
});

test("preview lifecycle creates, assigns, deletes and records history",()=>{
  const {run}=setup();
  const newAsset=run(`previewRequest('/api/assets',{method:'POST',body:{tag:'it-test',name:'Test Laptop',category:'Laptop',status:'Available',assignee:'',location:'Aarhus',serial:'SER1',notes:'',purchase_date:null}})`);
  assert.equal(newAsset.tag,"IT-TEST");
  assert.equal(run("previewState.assets.length"),13);
  run(`previewRequest('/api/assets/${newAsset.id}',{method:'PUT',body:{...previewState.assets.find(a=>a.id===${newAsset.id}),status:'Assigned',assignee:'Tester'}})`);
  assert.equal(run("previewState.assets.find(a=>a.tag==='IT-TEST').assignee"),"Tester");
  run(`previewRequest('/api/assets/${newAsset.id}',{method:'DELETE'})`);
  assert.equal(run("previewState.assets.length"),12);
  assert.equal(run("previewState.activity[0].action"),"Deleted");
});

test("preview rejects invalid assignment and duplicate tag",()=>{
  const {run}=setup();
  assert.throws(()=>run("previewRequest('/api/assets',{method:'POST',body:{tag:'IT-NEW',status:'Assigned',assignee:''}})"),/assignee/);
  assert.throws(()=>run("previewRequest('/api/assets',{method:'POST',body:{tag:'it-1001',status:'Available',assignee:'',serial:''}})"),/already exists/);
});

test("inventory filtering, status and case insensitive search",()=>{
  const {run}=setup();
  run("state.assets=previewRequest('/api/assets',{});state.status='Available'");
  assert.equal(run("filteredAssets().length"),4);
  run("state.status='';state.query='macbook'");
  assert.equal(run("filteredAssets().length"),1);
  run("state.query='';state.category='Monitor'");
  assert.equal(run("filteredAssets().length"),2);
});

test("HTML escapes editable text",()=>{
  const {run}=setup();
  assert.equal(run("esc('<img src=x onerror=alert(1)>')"),"&lt;img src=x onerror=alert(1)&gt;");
});

test("persisted preview reloads and reset restores original data",()=>{
  const {run,values}=setup();
  run("previewRequest('/api/assets/1',{method:'DELETE'})");
  assert.equal(JSON.parse(values.get("atlas-assets-preview-v1")).assets.length,11);
  run("initPreview()");
  assert.equal(run("previewState.assets.length"),11);
  run("resetPreviewData()");
  assert.equal(run("previewState.assets.length"),12);
});

test("preview viewer cannot mutate records",()=>{
  const {run}=setup();
  run("previewRequest('/api/logout',{method:'POST'});previewRequest('/api/login',{method:'POST',body:{username:'demo-viewer',password:'AtlasDemoViewer!2026'}})");
  assert.equal(run("previewRequest('/api/assets',{}).length"),12);
  assert.throws(()=>run("previewRequest('/api/assets/1',{method:'DELETE'})"),/Administrator/);
  run("previewRequest('/api/logout',{method:'POST'})");
  assert.throws(()=>run("previewRequest('/api/assets',{})"),/Sign in/);
});
