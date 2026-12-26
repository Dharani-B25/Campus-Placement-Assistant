const root=document.querySelector('#workspace');
const section=root.dataset.section;
const err=document.querySelector('#workspace-error');
const base='/api/workspace/';
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
const add=(parent,...nodes)=>{parent.append(...nodes);return parent};
function card(title){const c=el('section',undefined,'panel workspace-card');if(title)c.append(el('h2',title));root.append(c);return c}
function button(text,fn){const b=el('button',text,'primary');b.type='button';b.onclick=()=>perform(b,fn);return b}
function field(parent,label,type='text',value=''){const l=el('label',label),n=el('input');n.type=type;n.value=value;add(l,n);parent.append(l);return n}
function select(parent,label,items){const l=el('label',label),n=el('select');for(const [v,t] of items){const o=el('option',t);o.value=v;n.append(o)}add(l,n);parent.append(l);return n}
function json(data){return {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}}
async function api(path,opts){const r=await fetch(base+path,opts);let d;try{d=await r.json()}catch{throw Error('Request failed. Check your login and try again.')}if(!r.ok)throw Error(d.error||'Request failed ('+r.status+')');return d}
async function perform(b,fn){err.hidden=true;b.disabled=true;try{await fn()}catch(e){err.textContent=e.message;err.hidden=false;err.scrollIntoView({block:'nearest'})}finally{if(!b.dataset.locked)b.disabled=false}}
function list(parent,items){const ul=el('ul');for(const x of items)ul.append(el('li',String(x)));parent.append(ul)}
function detail(parent,obj){const pre=el('pre',JSON.stringify(obj,null,2),'data-detail');parent.append(pre)}
function meter(parent,value){if(value==null){parent.append(el('p','No listed skills to compare.','muted'));return}
 const track=el('div',undefined,'meter'),fill=el('span');fill.style.width=Math.max(0,Math.min(100,value))+'%';track.append(fill);add(parent,el('strong',value+'%'),track)}
let jobs=[];
function jobSelect(c){return select(c,'Target job',[['','Choose a job'],...jobs.map(j=>[j.id,j.company+' · '+j.role])])}
async function load(){
 root.replaceChildren();
 if(['resume','skills','learning'].includes(section))jobs=await api('jobs');
 const data=await api(section);
 if(section==='recommendations'){
  const prefs=card('Career interests'),interest=field(prefs,'Roles or areas of interest');
  interest.value=(await api('interests')).interests;
  prefs.append(button('Save interests',async()=>{await api('interests',json({interests:interest.value}));await load()}));
  for(const eligible of [true,false]){
   const c=card(eligible?'Eligible opportunities':'Not currently eligible');
   const rows=data.filter(x=>x.eligible===eligible);if(!rows.length)c.append(el('p','No matching opportunities.','muted'));
   for(const x of rows){const row=el('article',undefined,'result-row');add(row,el('h3',x.company+' · '+x.role),el('p',x.reason+' · '+x.requirements),el('p','Departments: '+(x.department||'All'),'muted'));meter(row,x.match);row.append(el('p','Skill match: '+(x.skill_match??'—')+' · Text similarity: '+x.text_similarity+'%','muted'));if(x.eligibility_gaps.length)row.append(el('p','Requirements to meet: '+x.eligibility_gaps.join(' · ')));if(x.missing.length)row.append(el('p','Skills to build: '+x.missing.join(', ')));c.append(row)}
  }
 }
 if(section==='resume'){
  const c=card('Analyze a resume'),job=jobSelect(c),file=field(c,'PDF or DOCX','file');file.accept='.pdf,.docx';
  c.append(button('Analyze resume',async()=>{if(!file.files.length)throw Error('Choose a resume first.');const f=new FormData();f.append('resume',file.files[0]);if(job.value)f.append('job_id',job.value);await api('resume',{method:'POST',body:f});await load()}));
  const h=card('Analysis history');if(!data.length)h.append(el('p','No analyses yet.','muted'));
  for(const x of data){const r=x.result,a=el('article',undefined,'result-row');add(a,el('h3',x.filename),el('small',x.created_at),el('p','Resume score (content checklist)'));meter(a,r.score);if(r.match!=null){a.append(el('p','Job skill compatibility'));meter(a,r.match)}add(a,el('p','Skills: '+(r.skills.join(', ')||'None detected')),el('p','Missing: '+(r.missing.join(', ')||'None listed')),el('h3','Suggestions'));list(a,r.suggestions);const details=el('details');details.append(el('summary','Extracted sections'));for(const [k,v] of Object.entries(r.section_details))add(details,el('h3',k),el('p',v.join(' · ')));a.append(details);add(a,el('h3','Suggested summary'),el('p',r.summary));list(a,r.formatting_notes);h.append(a)}
 }
 if(section==='skills'){
  const c=card('Compare skills with a role');
  const available=jobs.filter(j=>j.required_skills && j.required_skills.trim());
  const job=select(c,'Target job',available.map(j=>[j.id,j.company+' · '+j.role]));
  const note=el('p',available.length?'Choose a role and select Analyze gap.':'No jobs have required skills yet. Ask your placement officer to add skills to a job.','muted');
  note.setAttribute('role','status');c.append(note);
  const result=el('div',undefined,'gap-result');result.tabIndex=-1;result.hidden=true;
  function showGap(parent,r){
   parent.append(el('h3','Skill match'));
   meter(parent,r.match);
   for(const [label,values] of [['Already acquired',r.acquired],['Partially acquired',r.partial],['Missing skills',r.missing]]){
    parent.append(el('p',label+': '+(values.join(', ')||'None')));
   }
   if(r.roadmap.length){
    parent.append(el('h3','Suggested learning'));
    for(const t of r.roadmap){
     const link=el('a','Week '+t.week+' · '+t.skill);link.href=t.resource;link.target='_blank';link.rel='noopener noreferrer';
     parent.append(link,el('br'));
    }
   }
  }
  const analyze=el('button','Analyze gap','primary');analyze.type='button';analyze.disabled=!available.length;
  c.append(analyze,result);
  const h=card('Saved analyses');
  function showHistory(rows){
   h.replaceChildren(el('h2','Saved analyses'));
   if(!rows.length)h.append(el('p','Your saved analyses will appear here.','muted'));
   for(const x of rows){
    const row=el('article',undefined,'result-row');
    row.append(el('h3',jobs.find(j=>j.id===x.job_id)?.role||'Job'));
    showGap(row,x.result);h.append(row);
   }
  }
  showHistory(data);
  analyze.onclick=async()=>{
   if(!job.value){note.textContent='Choose a target job first.';return}
   analyze.disabled=true;note.textContent='Analyzing your profile and resume…';result.hidden=true;
   try{
    const r=await api('skills',json({job_id:job.value}));
    result.replaceChildren(el('h2','Analysis result'),el('p',available.find(j=>String(j.id)===job.value)?.role||''));
    showGap(result,r);result.hidden=false;
    note.textContent='Analysis saved successfully.';
    result.focus({preventScroll:true});result.scrollIntoView({behavior:'smooth',block:'nearest'});
    try{showHistory(await api('skills'))}catch{}
   }catch(e){note.textContent='Analysis could not be completed. '+e.message}
   finally{analyze.disabled=false}
  };
  const edit=card('Update a skill level'),skill=field(edit,'Skill name'),level=select(edit,'Level',[['acquired','Already acquired'],['partial','Partially acquired'],['missing','Missing']]);
  edit.append(button('Save level',async()=>{await api('skill-level',json({skill:skill.value,level:level.value}));note.textContent='Skill level saved. Run the analysis again to update your result.';result.hidden=true;skill.value=''}));
 }
 if(section==='learning'){
  const c=card('Create a learning plan'),job=jobSelect(c),level=select(c,'Learning level',[['beginner','Beginner'],['intermediate','Intermediate'],['advanced','Advanced']]);
  c.append(button('Generate weekly plan',async()=>{if(!job.value)throw Error('Choose a job.');await api('learning',json({job_id:job.value,level:level.value}));await load()}));
  const h=card('Your progress');meter(h,data.length?Math.round(100*data.filter(x=>x.completed).length/data.length):null);
  if(!data.length)h.append(el('p','Generate a plan to get started.','muted'));
  const next=data.find(x=>!x.completed);if(next)h.append(el('p','Next topic · '+next.task,'workspace-pill'));
  for(const x of data){const l=el('label',undefined,'check-row'),n=el('input');n.type='checkbox';n.checked=!!x.completed;add(l,n,el('span','Week '+x.week_number+' · '+x.task));n.onchange=async()=>{try{await fetch('/api/progress/'+x.id,json({completed:n.checked})).then(r=>{if(!r.ok)throw Error('Could not save progress.')});await load()}catch(e){n.checked=!n.checked;err.textContent=e.message;err.hidden=false}};h.append(l);if(x.resource){const a=el('a','Learning resource');a.href=x.resource;a.target='_blank';a.rel='noopener noreferrer';h.append(a)}}
 }
 if(section==='notifications'){
  const c=card('Preferences'),checks={};for(const k of ['opportunities','interviews','applications','learning']){const l=el('label',undefined,'check-row'),n=el('input');n.type='checkbox';n.checked=!!data.preferences[k];checks[k]=n;add(l,n,el('span',k));c.append(l)}
  c.append(button('Save preferences',async()=>{await api('notifications',json({preferences:Object.fromEntries(Object.entries(checks).map(([k,v])=>[k,v.checked]))}));await load()}));
  const h=card('Notification history');h.append(button('Mark all read',async()=>{await api('notifications',json({all:true}));await load()}));
  if(!data.items.length)h.append(el('p','No notifications.','muted'));
  for(const x of data.items){const a=el('article',undefined,'result-row');add(a,el('p',x.message),el('small',x.created_at+' · '+(x.read_at?'Read':'Unread')));if(!x.read_at)a.append(button('Mark read',async()=>{await api('notifications',json({id:x.id}));await load()}));h.append(a)}
 }
 if(section==='office-notifications'){
  const c=card('Publish a placement announcement'),message=field(c,'Announcement');
  message.maxLength=500;
  c.append(button('Publish to students',async()=>{if(!message.value.trim())throw Error('Enter an announcement.');if(!confirm('Publish this announcement to students who receive opportunity notifications?'))return;await api('office-notifications',json({message:message.value}));await load()}));
  const h=card('Published announcements');if(!data.length)h.append(el('p','No announcements published.','muted'));
  for(const x of data)h.append(add(el('article',undefined,'result-row'),el('p',x.message),el('small',x.created_at+' · '+x.recipients+' recipients')));
 }
 if(section==='coding')coding(data);
 if(section==='voice')voice(data);
 if(section==='analytics')analytics(data);
 if(section==='officer'){
  const c=card('Ask about placement records'),q=field(c,'Your question'),out=el('div');
  c.append(button('Search records',async()=>{const response=await fetch('/api/chat',json({message:q.value}));const r=await response.json();if(!response.ok)throw Error(r.error||'Query failed.');out.replaceChildren(el('h3',r.answer));detail(out,r.data)}),out);
  const help=card('Example questions');for(const t of (await api('officer')).help)help.append(button(t,async()=>{q.value=t;q.focus()}));
 }
}
function coding(data){
 const c=card('Practice editor'),q=select(c,'Question',data.questions.map(x=>[x.id,x.difficulty+' · '+x.title]));
 const description=el('p'),sample=el('pre',undefined,'data-detail');add(c,description,sample);
 const update=()=>{const v=data.questions.find(x=>x.id==q.value);if(v){description.textContent=v.description;sample.textContent='Sample input\n'+v.sample[0]+'Expected output\n'+v.sample[1]}};q.onchange=update;update();
 const lang=select(c,'Language',[['python','Python'],['java','Java'],['c','C']]);
 const l=el('label','Source code'),src=el('textarea');src.rows=12;src.spellcheck=false;add(l,src);c.append(l);
 const starters={python:'',java:'',c:''};lang.onchange=()=>{src.value=starters[lang.value]};
 const out=el('div');c.append(button('Run assessment',async()=>{const r=await api('coding',json({question_id:q.value,language:lang.value,source:src.value}));out.replaceChildren();detail(out,r);await history()}),out);
 const h=card('Submission history');async function history(){const d=await api('coding');h.replaceChildren(el('h2','Submission history'));renderHistory(d.history)}
 function renderHistory(rows){if(!rows.length)h.append(el('p','No evaluated submissions yet.','muted'));for(const r of rows)h.append(el('p',r.language+' · '+r.result.score+'% · '+r.created_at))}
 renderHistory(data.history);
}
function analytics(data){
 const f=card('Filter records'),filters=data.filters;
 const report=el('a','Download filtered CSV report','report-link');f.append(report);
 const dept=select(f,'Department',[['','All'],...filters.departments.map(x=>[x,x])]),year=select(f,'Graduation year',[['','All'],...filters.years.map(x=>[x,x])]),company=select(f,'Company',[['','All'],...filters.companies.map(x=>[x,x])]),status=select(f,'Placement status',[['','All'],['placed','Placed'],['seeking','Seeking']]);
 const out=el('div');root.append(out);
 function draw(d){out.replaceChildren();const stats=el('div',undefined,'stats');for(const [k,v] of [['Students',d.total],['Eligible',d.eligible],['Placed',d.placed],['Seeking',d.seeking],['Placement rate',d.rate==null?'—':d.rate+'%'],['Average LPA',d.average_lpa??'—'],['Highest LPA',d.highest_lpa??'—']])stats.append(add(el('div'),el('span',k),el('b',v)));out.append(stats);
  const charts=el('div',undefined,'chart-grid');out.append(charts);
  for(const [title,values] of [['Department placements',Object.fromEntries(Object.entries(d.departments).map(([k,v])=>[k,v.placed]))],['Company selections',d.companies],['Application status',d.statuses],['Skill distribution',d.skills],['Graduation year placements',Object.fromEntries(Object.entries(d.graduation_years).map(([k,v])=>[k,v.placed]))]]){
   const c=el('section',undefined,'panel workspace-card');c.append(el('h2',title));charts.append(c);const max=Math.max(1,...Object.values(values));
   if(!Object.keys(values).length)c.append(el('p','No records.','muted'));
   for(const [label,value] of Object.entries(values)){const row=el('div',undefined,'chart-row'),bar=el('span',undefined,'chart-bar');bar.style.width=(value/max*100)+'%';bar.title=label+': '+value;add(row,el('span',label),add(el('div',undefined,'chart-track'),bar),el('b',value));c.append(row)}
  }
 }
 function params(){return new URLSearchParams({department:dept.value,year:year.value,company:company.value,status:status.value})}
 async function refresh(){const p=params();report.href=base+'report?'+p;const r=await fetch(base+'analytics?'+p);if(!r.ok)throw Error('Could not load analytics.');draw(await r.json())}
 for(const n of [dept,year,company,status])n.onchange=()=>refresh().catch(e=>{err.textContent=e.message;err.hidden=false});
 report.href=base+'report?'+params();
 setInterval(()=>{if(!document.hidden)refresh().catch(()=>{})},30000);draw(data);
}
function voice(history){
 const c=card('Record a practice answer'),prompt=field(c,'Practice prompt','text','Tell me about a project you built.');
 c.append(el('p','Microphone access is requested when you start. Browser speech recognition may send audio to your browser provider. You can type a transcript if recognition is unavailable.','muted'));
 const transcript=el('textarea');transcript.rows=6;const label=el('label','Review or edit transcript');add(label,transcript);c.append(label);
 const player=el('audio');player.controls=true;player.hidden=true;c.append(player);
 const state=el('p','Ready to record.','muted');c.append(state);
 let recorder,stream,chunks=[],blob,duration=0,started,recognition,objectUrl;
 const start=button('Start recording',async()=>{
  if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)throw Error('Recording requires a supported browser on localhost or HTTPS.');
  stream=await navigator.mediaDevices.getUserMedia({audio:true});chunks=[];blob=null;
  try{recorder=new MediaRecorder(stream)}catch(e){stream.getTracks().forEach(t=>t.stop());throw e}
  recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
  recorder.onstop=()=>{duration=Math.max(0.1,(Date.now()-started)/1000);blob=new Blob(chunks,{type:recorder.mimeType||'audio/webm'});stream.getTracks().forEach(t=>t.stop());if(objectUrl)URL.revokeObjectURL(objectUrl);objectUrl=URL.createObjectURL(blob);player.src=objectUrl;player.hidden=false;state.textContent='Recording ready · '+duration.toFixed(1)+' seconds';delete start.dataset.locked;start.disabled=false;stop.disabled=true;save.disabled=false;recognition?.stop()};
  const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
  if(SR){recognition=new SR();recognition.lang='en-IN';recognition.continuous=true;recognition.onresult=e=>{let t='';for(let i=0;i<e.results.length;i++)if(e.results[i].isFinal)t+=e.results[i][0].transcript+' ';if(t)transcript.value=t.trim()};recognition.onerror=()=>{state.textContent='Speech recognition unavailable. Edit the transcript manually.'};try{recognition.start()}catch{}}
  started=Date.now();recorder.start();state.textContent='Recording…';start.dataset.locked='1';start.disabled=true;stop.disabled=false;save.disabled=true;transcript.value='';
 });
 const stop=button('Stop recording',async()=>{if(recorder?.state==='recording')recorder.stop()});stop.disabled=true;
 const save=button('Save and analyze',async()=>{
  if(!blob||!transcript.value.trim())throw Error('Record an answer and review its transcript first.');
  const f=new FormData();f.append('audio',blob,'recording.webm');f.append('duration',String(duration));f.append('transcript',transcript.value);f.append('prompt',prompt.value);
  const r=await api('voice',{method:'POST',body:f});out.replaceChildren();detail(out,r);await refresh();
 });save.disabled=true;c.append(start,stop,save);
 const out=el('div');c.append(out);
 const h=card('Practice history');
 function show(rows){h.replaceChildren(el('h2','Practice history'));if(!rows.length)h.append(el('p','No recordings yet.','muted'));
  for(const r of rows){const a=el('article',undefined,'result-row'),audio=el('audio');audio.controls=true;audio.src=base+'voice/'+r.id+'/audio';add(a,el('h3',r.prompt),el('small',r.created_at),audio,el('p',r.transcript));detail(a,r.result);h.append(a)}}
 async function refresh(){show(await api('voice'))}show(history);
}
load().catch(e=>{root.replaceChildren();err.textContent=e.message;err.hidden=false});
