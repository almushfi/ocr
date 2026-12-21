const $ = (id) => document.getElementById(id);
const query = new URLSearchParams(location.search);
const app = { annotation:null, regions:[], selected:-1, undo:[], redo:[], mode:'select', drag:null, pages:[], pageIndex:0, imageUrl:null };

function auth(){ return {Authorization:`Bearer ${$('api-key').value}`,'X-SERA-User-ID':$('user-id').value}; }
async function request(url, options={}){
  const response=await fetch(url,{...options,headers:{...auth(),...(options.headers||{})}});
  if(!response.ok){const body=await response.json().catch(()=>({}));const error=new Error(body.detail?.message||body.error?.message||`Request failed (${response.status})`);error.status=response.status;throw error;}
  return response;
}
function message(value){$('status').textContent=value;}
function snapshot(){return structuredClone(app.regions);}
function checkpoint(){app.undo.push(snapshot());if(app.undo.length>50)app.undo.shift();app.redo=[];}
function restore(value){app.regions=structuredClone(value);app.selected=-1;renderRegions();}

async function load(){
  const resultId=query.get('result_id');
  if(!resultId){message('Open the studio from an OCR result or use the review queue.');return;}
  try{await setAnnotation(await (await request(`/api/v1/ocr-results/${encodeURIComponent(resultId)}/annotation`)).json());}
  catch(error){if(error.status===404){app.annotation=null;$('empty-state').hidden=false;$('editor').hidden=true;message('No annotation exists for this OCR result.');}else message(error.message);}
}
async function setAnnotation(annotation){
  app.annotation=annotation;app.regions=structuredClone(annotation.current_revision?.regions||[]);app.undo=[];app.redo=[];app.selected=-1;
  $('empty-state').hidden=true;$('editor').hidden=false;$('state').textContent=`${annotation.state} · version ${annotation.version} · ${annotation.purpose}`;
  await loadPreview();renderRegions();renderHistory();await loadDocumentPages();message('Annotation loaded.');
}
async function loadPreview(){
  const response=await request(`/api/v1/documents/${app.annotation.document_id}/pages/${app.annotation.page_number}/preview`);
  const blob=await response.blob();if(app.imageUrl)URL.revokeObjectURL(app.imageUrl);app.imageUrl=URL.createObjectURL(blob);
  const image=$('page-image');image.src=app.imageUrl;await image.decode();image.width=app.annotation.page_width;image.height=app.annotation.page_height;
  const svg=$('annotation-overlay');svg.setAttribute('viewBox',`0 0 ${app.annotation.page_width} ${app.annotation.page_height}`);
  $('page-label').textContent=`Page ${app.annotation.page_number}`;
}
async function loadDocumentPages(){
  app.pages=await (await request(`/api/v1/documents/${app.annotation.document_id}/annotations`)).json();
  app.pages=app.pages.filter(item=>item.state!=='SUPERSEDED').sort((a,b)=>a.page_number-b.page_number);app.pageIndex=Math.max(0,app.pages.findIndex(item=>item.id===app.annotation.id));
  $('previous-page').disabled=app.pageIndex<=0;$('next-page').disabled=app.pageIndex>=app.pages.length-1;
}
function renderRegions(){
  const list=$('region-list');list.replaceChildren();const svg=$('annotation-overlay');svg.replaceChildren();
  app.regions.forEach((region,index)=>{
    const polygon=document.createElementNS('http://www.w3.org/2000/svg','polygon');polygon.setAttribute('points',region.polygon.map(point=>point.join(',')).join(' '));
    if(region.source_confidence!=null&&region.source_confidence<0.8)polygon.classList.add('low');if(index===app.selected)polygon.classList.add('selected');polygon.addEventListener('click',event=>{event.stopPropagation();select(index);});svg.append(polygon);
    const item=document.createElement('li');const button=document.createElement('button');button.type='button';button.textContent=`${index+1}. ${region.transcription||`[${region.status}]`}${region.source_confidence==null?'':` · ${region.source_confidence.toFixed(3)}`}`;if(index===app.selected)button.classList.add('selected');button.addEventListener('click',()=>select(index));item.append(button);list.append(item);
  });
  fillEditor();
}
function select(index){app.selected=index;renderRegions();}
function bounds(polygon){const xs=polygon.map(p=>p[0]),ys=polygon.map(p=>p[1]);return{x:Math.min(...xs),y:Math.min(...ys),width:Math.max(...xs)-Math.min(...xs),height:Math.max(...ys)-Math.min(...ys)};}
function fillEditor(){
  const disabled=app.selected<0;$('region-editor').disabled=disabled;if(disabled)return;const region=app.regions[app.selected],box=bounds(region.polygon);
  $('transcription').value=region.transcription;$('region-status').value=region.status;for(const [id,value] of [['box-x',box.x],['box-y',box.y],['box-width',box.width],['box-height',box.height]])$(id).value=Math.round(value*100)/100;
}
function applyEditor(){
  if(app.selected<0)return;const x=Number($('box-x').value),y=Number($('box-y').value),w=Number($('box-width').value),h=Number($('box-height').value);
  if(!Number.isFinite(x+y+w+h)||w<=0||h<=0||x<0||y<0||x+w>app.annotation.page_width||y+h>app.annotation.page_height){message('Region must stay inside the page.');return;}
  checkpoint();Object.assign(app.regions[app.selected],{transcription:$('transcription').value,status:$('region-status').value,polygon:[[x,y],[x+w,y],[x+w,y+h],[x,y+h]]});renderRegions();message('Unsaved region updated.');
}
function deleteRegion(){if(app.selected<0)return;checkpoint();app.regions.splice(app.selected,1);app.selected=-1;renderRegions();}
function point(event){const rect=$('annotation-overlay').getBoundingClientRect();return[(event.clientX-rect.left)*app.annotation.page_width/rect.width,(event.clientY-rect.top)*app.annotation.page_height/rect.height];}
function pointerDown(event){if(app.mode!=='create'||!app.annotation)return;event.preventDefault();app.drag=point(event);}
function pointerUp(event){if(!app.drag)return;const end=point(event),x=Math.min(app.drag[0],end[0]),y=Math.min(app.drag[1],end[1]),w=Math.abs(end[0]-app.drag[0]),h=Math.abs(end[1]-app.drag[1]);app.drag=null;if(w<2||h<2)return;checkpoint();app.regions.push({source_region_id:null,polygon:[[x,y],[x+w,y],[x+w,y+h],[x,y+h]],transcription:'',status:'ILLEGIBLE',source_confidence:null});app.selected=app.regions.length-1;app.mode='select';renderRegions();}
async function createAnnotation(){try{const resultId=query.get('result_id');await setAnnotation(await (await request('/api/v1/annotations',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({source_result_id:resultId,purpose:'OCR_TRANSCRIPTION'})})).json());}catch(error){message(error.message);}}
async function save(){try{const body={expected_version:app.annotation.version,regions:app.regions.map(({source_confidence,crop_url,crop_sha256,id,sequence,...region})=>region),note:null};await setAnnotation(await (await request(`/api/v1/annotations/${app.annotation.id}`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).json());message('Revision saved.');}catch(error){message(error.message);}}
async function transition(action, body={}){try{await setAnnotation(await (await request(`/api/v1/annotations/${app.annotation.id}/${action}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({expected_version:app.annotation.version,...body})})).json());message(`Annotation ${action}d.`);}catch(error){message(error.message);}}
async function reviewQueue(){try{const items=await (await request('/api/v1/annotations/review-queue')).json();if(!items.length){message('Review queue is empty.');return;}await setAnnotation(items[0]);history.replaceState(null,'',`/annotation-studio?annotation_id=${items[0].id}`);message(`${items.length} submitted annotation(s); showing the oldest.`);}catch(error){message(error.message);}}
function renderHistory(){const root=$('history');root.replaceChildren();for(const revision of app.annotation.revision_history){const p=document.createElement('p');p.textContent=`Revision ${revision.revision_number} · ${revision.created_at} · ${revision.author_id}${revision.note?` · ${revision.note}`:''}`;root.append(p);}for(const review of app.annotation.reviews){const p=document.createElement('p');p.textContent=`${review.decision} · ${review.created_at} · ${review.reviewer_id}${review.reason?` · ${review.reason}`:''}`;root.append(p);}}

$('load').addEventListener('click',async()=>{if(query.get('annotation_id')){try{await setAnnotation(await (await request(`/api/v1/annotations/${query.get('annotation_id')}`)).json());}catch(error){message(error.message);}}else load();});
$('create-annotation').addEventListener('click',createAnnotation);$('mode-select').addEventListener('click',()=>app.mode='select');$('mode-create').addEventListener('click',()=>app.mode='create');
$('annotation-overlay').addEventListener('pointerdown',pointerDown);$('annotation-overlay').addEventListener('pointerup',pointerUp);$('apply-region').addEventListener('click',applyEditor);$('delete-region').addEventListener('click',deleteRegion);
$('undo').addEventListener('click',()=>{if(!app.undo.length)return;app.redo.push(snapshot());restore(app.undo.pop());});$('redo').addEventListener('click',()=>{if(!app.redo.length)return;app.undo.push(snapshot());restore(app.redo.pop());});
$('save').addEventListener('click',save);$('submit').addEventListener('click',()=>transition('submit'));$('approve').addEventListener('click',()=>transition('approve'));$('reject').addEventListener('click',()=>transition('reject',{reason:$('review-reason').value}));$('review-queue').addEventListener('click',reviewQueue);
$('zoom').addEventListener('input',()=>{$('stage').style.transform=`scale(${$('zoom').value/100})`;});
$('previous-page').addEventListener('click',()=>{if(app.pageIndex>0)setAnnotation(app.pages[app.pageIndex-1]);});$('next-page').addEventListener('click',()=>{if(app.pageIndex<app.pages.length-1)setAnnotation(app.pages[app.pageIndex+1]);});
