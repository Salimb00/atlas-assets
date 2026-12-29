"use strict";
const categories = ["Laptop","Desktop","Monitor","Mobile","Peripheral","Network","Other"];
const statuses = ["Available","Assigned","Maintenance","Retired"];
const colors = { Available:"#18866b",Assigned:"#2672b9",Maintenance:"#d38c37",Retired:"#8c9ca7" };
const icons = { Laptop:"▱",Desktop:"▣",Monitor:"▭",Mobile:"▯",Peripheral:"⌨",Network:"▦",Other:"◇" };
const $ = id => document.getElementById(id);
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const demo = Boolean(window.ATLAS_PREVIEW);
const previewKey = "atlas-assets-preview-v1";
const dateNow = () => new Date().toISOString();
let previewState;
let previewUser = null;
const demoCredentials = {
  "demo-admin": {username:"demo-admin",display_name:"Demo administrator",role:"admin",password:"AtlasDemoAdmin!2026"},
  "demo-viewer": {username:"demo-viewer",display_name:"Demo viewer",role:"viewer",password:"AtlasDemoViewer!2026"}
};
function resetPreviewData() {
  const timestamp = dateNow();
  const assets = window.ATLAS_SEED.map((asset,i) => ({...asset,id:i+1,created_at:timestamp,updated_at:timestamp}));
  previewState = { assets, nextId:assets.length+1, nextActivityId:assets.length+1, activity:assets.map(a=>({id:a.id,asset_id:a.id,asset_tag:a.tag,asset_name:a.name,action:"Created",detail:"Registered as "+a.status.toLowerCase()+".",actor:"System",created_at:timestamp})).reverse() };
  persistPreview();
}
function persistPreview() {
  try { localStorage.setItem(previewKey, JSON.stringify(previewState)); } catch (_) { /* file preview can work in memory */ }
}
function initPreview() {
  try { previewState=JSON.parse(localStorage.getItem(previewKey)); } catch (_) { previewState=null; }
  if (!previewState || !Array.isArray(previewState.assets) || !Array.isArray(previewState.activity)) resetPreviewData();
}
function previewRequest(path, options) {
  const method=options.method || "GET";
  if(path==="/api/config") return {demo:true};
  if(path==="/api/login" && method==="POST"){
    const account=demoCredentials[options.body.username];
    if(!account || account.password!==options.body.password) throw httpError("Invalid username or password.",401);
    const {password,...user}=account; previewUser=user;return user;
  }
  if(path==="/api/logout"){previewUser=null;return;}
  if(!previewUser) throw httpError("Sign in to continue.",401);
  if(path==="/api/me") return previewUser;
  if(method!=="GET"&&previewUser.role!=="admin") throw httpError("Administrator access is required.",403);
  if(path==="/api/assets" && method==="GET") return structuredClone(previewState.assets);
  if(path==="/api/activity") return structuredClone(previewState.activity);
  const id=Number(path.split("/").pop());
  const current=previewState.assets.find(a=>a.id===id);
  if (method==="DELETE") {
    if(!current) throw Error("Asset not found.");
    logPreview(current,"Deleted","Removed from inventory.");
    previewState.assets=previewState.assets.filter(a=>a.id!==id);
    persistPreview(); return;
  }
  const input={...options.body,tag:options.body.tag.toUpperCase()};
  if(input.status==="Assigned"&&!input.assignee) throw Error("An assigned asset must have an assignee.");
  if(input.status!=="Assigned"&&input.assignee) throw Error("Only assigned assets can have an assignee.");
  if(previewState.assets.some(a=>a.id!==id && (a.tag.toLowerCase()===input.tag.toLowerCase() || (input.serial && a.serial.toLowerCase()===input.serial.toLowerCase())))) throw Error("An asset with this tag or serial number already exists.");
  const now=dateNow();
  if(method==="POST") {
    const item={...input,id:previewState.nextId++,created_at:now,updated_at:now};
    previewState.assets.push(item);logPreview(item,"Created","Registered as "+item.status.toLowerCase()+".");persistPreview();return item;
  }
  if(method==="PUT") {
    if(!current) throw Error("Asset not found.");
    const changed=Object.keys(input).filter(k=>current[k]!==input[k]);
    if(!changed.length) return current;
    const item={...current,...input,updated_at:now};
    previewState.assets=previewState.assets.map(a=>a.id===id?item:a);
    logPreview(item,"Updated",changed.includes("status")?"Status changed from "+current.status+" to "+item.status+".":"Changed "+changed.map(f=>f.replaceAll("_"," ")).join(", ")+".");
    persistPreview();return item;
  }
  throw Error("Unsupported preview operation.");
}
function logPreview(asset,action,detail) {
  previewState.activity.unshift({id:previewState.nextActivityId++,asset_id:asset.id,asset_tag:asset.tag,asset_name:asset.name,action,detail,actor:previewUser?.username || "System",created_at:dateNow()});
}
function httpError(message,status){const error=Error(message);error.status=status;return error;}
async function request(path, options={}) {
  if(demo) return previewRequest(path, options);
  const response=await fetch(path,{method:options.method || "GET", headers:{"X-Atlas-Request":"1",...(options.body?{"Content-Type":"application/json"}:{})},body:options.body?JSON.stringify(options.body):undefined});
  if(!response.ok) {
    const json=await response.json().catch(()=>({detail:"Request failed."}));
    let detail=json.detail;
    if(Array.isArray(detail)) detail=detail.map(e=>e.msg.replace(/^Value error, /,"")).join(" ");
    throw httpError(detail || "Request failed.",response.status);
  }
  return response.status===204?undefined:response.json();
}
const state={ user:null, assets:[],activity:[],view:"overview",status:"",category:"",query:"",sort:"tag",direction:1,page:1,pageSize:8,editing:null };
let toastTimer;
function notify(message,error=false) {
  const toast=$("toast"); toast.textContent=message;toast.classList.toggle("error",error);toast.hidden=false;
  clearTimeout(toastTimer);toastTimer=setTimeout(()=>toast.hidden=true,4000);
}
function connectStatus(connected) {
  $("connection-text").textContent=connected?(demo?"Preview ready":"Database connected"):"Connection unavailable";
  document.querySelector(".connection").classList.toggle("offline",!connected);
}
async function refresh() {
  try { [state.assets,state.activity]=await Promise.all([request("/api/assets"),request("/api/activity")]); connectStatus(true);render(); }
  catch(e){if(e.status===401){showLogin("Your session has ended. Please sign in.");return;}connectStatus(false);notify("Could not load inventory. "+e.message,true);render();}
}
function setView(view) {
  if(!["overview","assets","activity"].includes(view)) view="overview";
  state.view=view;
  if(location.hash!=="#"+view) location.hash=view;
  const meta={
    overview:["Overview","Asset overview","Track hardware, assignments and the lifecycle of your IT equipment."],
    assets:["All assets","Asset inventory","Search, register and update your organization's equipment."],
    activity:["Activity log","Activity log","Review changes across your asset inventory."]
  }[view];
  $("breadcrumb").textContent=meta[0];$("page-title").textContent=meta[1];$("page-description").textContent=meta[2];
  $("overview-area").hidden=view!=="overview";$("inventory-area").hidden=view==="activity";$("activity-area").hidden=view!=="activity";
  $("export-button").hidden=view==="activity";
  $("add-button").hidden=state.user?.role!=="admin";
  document.querySelectorAll(".nav-item").forEach(el=>{el.classList.toggle("active",el.dataset.view===view);el.setAttribute("aria-current",el.dataset.view===view?"page":"false");});
  render();
}
function count(status) {return state.assets.filter(a=>a.status===status).length;}
function renderMetrics() {
  const total=state.assets.length;
  const metrics=[["Total assets",total,"All equipment","▦",""],["Assigned",count("Assigned"),"In active use","↗","Assigned"],["Available",count("Available"),"Ready to deploy","✓","Available"],["Maintenance",count("Maintenance"),"Needs attention","!","Maintenance"]];
  $("metrics").innerHTML=metrics.map(([label,value,detail,icon,status])=>'<button type="button" class="metric '+(state.status===status && !!status?"is-selected":"")+'" data-status="'+status+'"><div class="metric-top">'+label+'<span class="metric-icon '+status.toLowerCase()+'" aria-hidden="true">'+icon+'</span></div><div><span class="metric-value">'+value+'</span><span class="metric-detail">'+detail+'</span></div></button>').join("");
  $("distribution-description").textContent=total+" tracked assets by lifecycle status";
  $("distribution-bar").innerHTML=statuses.map(status=>'<span style="width:'+(total?count(status)/total*100:0)+'%;background:'+colors[status]+'" title="'+status+': '+count(status)+'"></span>').join("");
  $("distribution-legend").innerHTML=statuses.map(status=>'<span class="legend-item"><i style="background:'+colors[status]+'"></i>'+status+' <strong>'+count(status)+'</strong></span>').join("");
}
function filteredAssets() {
  const q=state.query.toLowerCase().trim();
  return state.assets.filter(a=>(!state.status||a.status===state.status)&&(!state.category||a.category===state.category)&&(!q||[a.name,a.tag,a.assignee,a.serial,a.location].some(v=>String(v||"").toLowerCase().includes(q))))
    .sort((a,b)=>a[state.sort].localeCompare(b[state.sort],undefined,{numeric:true})*state.direction||a.tag.localeCompare(b.tag));
}
function initials(name){return name.split(/\s+/).slice(0,2).map(s=>s[0]).join("").toUpperCase();}
function statusBadge(status){return '<span class="status '+esc(status.toLowerCase())+'"><i></i>'+esc(status)+'</span>';}
function renderInventory() {
  const filtered=filteredAssets(),maxPage=Math.max(1,Math.ceil(filtered.length/state.pageSize));state.page=Math.min(state.page,maxPage);
  const start=(state.page-1)*state.pageSize,items=filtered.slice(start,start+state.pageSize);
  $("inventory-count").textContent=filtered.length;$("nav-count").textContent=state.assets.length;
  $("asset-rows").innerHTML=items.map(a=>'<tr><td><div class="asset-cell"><span class="asset-icon '+esc(a.category.toLowerCase())+'" aria-hidden="true">'+(icons[a.category]||"◇")+'</span><div><button class="asset-name" data-edit="'+a.id+'" title="'+esc(a.name)+'">'+esc(a.name)+'</button><span class="asset-tag">'+esc(a.tag)+'</span></div></div></td><td>'+esc(a.category)+'</td><td>'+statusBadge(a.status)+'</td><td>'+(a.assignee?'<div class="person"><span class="person-avatar">'+esc(initials(a.assignee))+'</span>'+esc(a.assignee)+'</div>':'<span class="unassigned">—</span>')+'</td><td>'+esc(a.location)+'</td><td><button class="row-action" data-edit="'+a.id+'" aria-label="'+(state.user?.role==="admin"?"Edit ":"View ")+esc(a.name)+'">'+(state.user?.role==="admin"?"Edit":"View")+'</button></td></tr>').join("");
  $("empty-state").hidden=filtered.length!==0;
  $("page-info").textContent=filtered.length?"Showing "+(start+1)+"–"+(start+items.length)+" of "+filtered.length+" assets":"Showing 0 assets";
  $("page-number").textContent=state.page+" / "+maxPage;
  $("prev-page").disabled=state.page===1;$("next-page").disabled=state.page===maxPage;
  $("clear-filters").hidden=!(state.query||state.category||state.status);
  for(const field of ["tag","status"]){$("sort-"+field).textContent=state.sort===field?(state.direction===1?"↑":"↓"):"↕";}
}
function renderActivity() {
  const format=new Intl.DateTimeFormat("en-GB",{dateStyle:"medium",timeStyle:"short"});
  $("activity-list").innerHTML=state.activity.length?state.activity.map(a=>'<article class="activity-row"><span class="activity-icon '+esc(a.action.toLowerCase())+'" aria-hidden="true">'+({Created:"+",Updated:"↻",Deleted:"−"}[a.action]||"•")+'</span><div class="activity-content"><strong>'+esc(a.action)+' · '+esc(a.asset_name)+'</strong><p>'+esc(a.asset_tag)+' · '+esc(a.detail)+' · '+esc(a.actor || 'System')+'</p></div><time class="activity-date" datetime="'+esc(a.created_at)+'">'+esc(format.format(new Date(a.created_at)))+'</time></article>').join(""):'<p class="activity-empty">No activity yet. Changes will appear here.</p>';
}
function render(){renderMetrics();renderInventory();renderActivity();}
function filterByStatus(status){state.status=status;state.page=1;$("status-filter").value=status;render();}
function clearFilters(){state.query="";state.status="";state.category="";state.page=1;$("search").value="";$("status-filter").value="";$("category-filter").value="";render();}
const form=$("asset-form"),dialog=$("asset-dialog");
function updateAssignment(){const assigned=form.elements.status.value==="Assigned";form.elements.assignee.disabled=!assigned;form.elements.assignee.required=assigned;if(!assigned)form.elements.assignee.value="";}
function openForm(id=null) {
  if(!state.user)return;
  if(id===null && state.user.role!=="admin")return;
  state.editing=id;
  const readonly=state.user.role!=="admin";
  const asset=state.assets.find(a=>a.id===id);
  form.reset();$("form-error").hidden=true;
  $("dialog-title").textContent=readonly?"Asset details":asset?"Edit asset":"Add asset";
  $("dialog-description").textContent=readonly?"Read-only access to this asset.":asset?"Update "+asset.tag+" and its lifecycle details.":"Register equipment in your inventory.";
  $("delete-button").hidden=!asset||readonly;$("save-button").hidden=readonly;$("save-button").textContent=asset?"Save changes":"Save asset";
  $("cancel-button").textContent=readonly?"Close":"Cancel";
  for(const field of form.querySelectorAll("input,select,textarea")) field.disabled=readonly;
  form.elements.status.value="Available";form.elements.category.value="Laptop";
  if(asset) for(const key of ["tag","name","category","status","assignee","location","serial","purchase_date","notes"]) form.elements[key].value=asset[key]??"";
  if(!readonly) updateAssignment();dialog.showModal();(readonly?$("cancel-button"):form.elements.tag).focus();
}
function showFormError(error){$("form-error").textContent=error.message;$("form-error").hidden=false;}
async function saveAsset(event){
  event.preventDefault();if(state.user?.role!=="admin")return;$("form-error").hidden=true;
  const data={};
  for(const key of ["tag","name","category","status","assignee","location","serial","purchase_date","notes"])data[key]=form.elements[key].value.trim();
  data.purchase_date=data.purchase_date||null;
  $("save-button").disabled=true;$("delete-button").disabled=true;
  try {
    await request(state.editing?"/api/assets/"+state.editing:"/api/assets",{method:state.editing?"PUT":"POST",body:data});
    dialog.close();notify(state.editing?"Asset updated.":"Asset added to inventory.");clearFilters();await refresh();
  } catch(e){if(e.status===401)showLogin("Your session has ended. Please sign in.");else showFormError(e);}finally{$("save-button").disabled=false;$("delete-button").disabled=false;}
}
async function deleteAsset(){
  if(state.user?.role!=="admin")return;
  const item=state.assets.find(a=>a.id===state.editing);if(!item)return;
  if(!window.confirm("Delete "+item.tag+" ("+item.name+")? This removes the asset from inventory. Its activity history will be kept."))return;
  $("delete-button").disabled=true;$("save-button").disabled=true;
  try{await request("/api/assets/"+item.id,{method:"DELETE"});dialog.close();notify("Asset deleted.");await refresh();}catch(e){if(e.status===401)showLogin("Your session has ended. Please sign in.");else showFormError(e);}finally{$("delete-button").disabled=false;$("save-button").disabled=false;}
}
function exportCsv(){
  const rows=filteredAssets(),fields=["tag","name","category","status","assignee","location","serial","purchase_date","notes"];
  // Protect spreadsheet users from formulas contained in editable fields.
  const cell=value=>{let s=String(value??"");if(/^\s*[=+\-@]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"';};
  const csv=[fields.join(","),...rows.map(a=>fields.map(k=>cell(a[k])).join(","))].join("\r\n");
  const url=URL.createObjectURL(new Blob(["\ufeff"+csv],{type:"text/csv;charset=utf-8;"}));
  const link=document.createElement("a");link.href=url;link.download="atlas-assets.csv";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  notify("Exported "+rows.length+" asset"+(rows.length===1?"":"s")+".");
}
function showLogin(message=""){
  state.user=null;state.assets=[];state.activity=[];
  if(dialog.open)dialog.close();
  $("app-shell").hidden=true;$("login-page").hidden=false;
  $("login-error").textContent=message;$("login-error").hidden=!message;
  $("login-form").elements.password.value="";
}
async function showApp(user){
  state.user=user;$("login-page").hidden=true;$("app-shell").hidden=false;
  $("user-name").textContent=user.display_name;$("user-role").textContent=user.role;
  $("profile-avatar").textContent=initials(user.display_name);
  $("add-button").hidden=user.role!=="admin";
  clearFilters();setView(location.hash.slice(1)||"overview");await refresh();
}
async function signIn(event){
  event.preventDefault();
  const login=$("login-form");$("login-error").hidden=true;$("login-button").disabled=true;
  try {
    const user=await request("/api/login",{method:"POST",body:{username:login.elements.username.value.trim(),password:login.elements.password.value}});
    login.reset();await showApp(user);
  }catch(e){$("login-error").textContent=e.message;$("login-error").hidden=false;}
  finally{$("login-button").disabled=false;}
}
async function signOut(){
  try{await request("/api/logout",{method:"POST"});showLogin();}
  catch(e){notify("Could not sign out. "+e.message,true);}
}
async function initializeAuth(){
  try{
    const config=await request("/api/config");
    $("demo-login-options").hidden=!config.demo;
    if(config.demo){
      for(const id of ["demo-admin","demo-viewer"]){
        $(id).addEventListener("click",()=>{
          const login=$("login-form");login.elements.username.value=demoCredentials[id].username;login.elements.password.value=demoCredentials[id].password;login.requestSubmit();
        });
      }
    }
    const user=await request("/api/me");await showApp(user);
  }catch(e){showLogin(e.status===401?"":e.message);}
}
function setup(){
  if(demo){initPreview();$("preview-banner").hidden=false;$("mode-label").textContent="Offline preview";$("reset-preview").addEventListener("click",()=>{if(confirm("Reset all preview changes?")){resetPreviewData();clearFilters();refresh();notify("Preview reset.");}});}
  const options=values=>values.map(v=>'<option value="'+esc(v)+'">'+esc(v)+'</option>').join("");
  $("status-filter").insertAdjacentHTML("beforeend",options(statuses));$("category-filter").insertAdjacentHTML("beforeend",options(categories));
  form.elements.status.innerHTML=options(statuses);form.elements.category.innerHTML=options(categories);
  document.querySelectorAll(".nav-item").forEach(b=>b.addEventListener("click",()=>setView(b.dataset.view)));
  window.addEventListener("hashchange",()=>setView(location.hash.slice(1)));
  $("metrics").addEventListener("click",e=>{const b=e.target.closest("[data-status]");if(b)filterByStatus(b.dataset.status);});
  $("search").addEventListener("input",e=>{state.query=e.target.value;state.page=1;renderInventory();});
  $("status-filter").addEventListener("change",e=>filterByStatus(e.target.value));
  $("category-filter").addEventListener("change",e=>{state.category=e.target.value;state.page=1;renderInventory();});
  $("clear-filters").addEventListener("click",clearFilters);$("empty-clear").addEventListener("click",clearFilters);
  $("asset-rows").addEventListener("click",e=>{const b=e.target.closest("[data-edit]");if(b)openForm(Number(b.dataset.edit));});
  document.querySelectorAll("[data-sort]").forEach(b=>b.addEventListener("click",()=>{const sort=b.dataset.sort;state.direction=state.sort===sort?-state.direction:1;state.sort=sort;state.page=1;renderInventory();}));
  $("prev-page").addEventListener("click",()=>{state.page--;renderInventory();});$("next-page").addEventListener("click",()=>{state.page++;renderInventory();});
  $("add-button").addEventListener("click",()=>openForm());$("export-button").addEventListener("click",exportCsv);
  $("close-dialog").addEventListener("click",()=>dialog.close());$("cancel-button").addEventListener("click",()=>dialog.close());
  form.elements.status.addEventListener("change",updateAssignment);form.addEventListener("submit",saveAsset);$("delete-button").addEventListener("click",deleteAsset);
  $("login-form").addEventListener("submit",signIn);$("logout-button").addEventListener("click",signOut);
  initializeAuth();
}
setup();
