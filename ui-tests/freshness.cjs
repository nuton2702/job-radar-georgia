const {chromium}=require('playwright');
const fs=require('fs');
const assert=require('node:assert/strict');
(async()=>{
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||undefined});
const page=await browser.newPage({hasTouch:true});
await page.route('**/*',r=>r.abort());
const errors=[];page.on('pageerror',e=>errors.push(String(e)));
// Use a controlled clock and synthetic rows; production deadlines must not affect test counts.
const now=Date.UTC(2026,11,7,8);
await page.clock.setFixedTime(new Date(now));
const day=86400000;
const row=(i,firstSeen)=>({id:'fixture-'+i,company:'Example employer',title:'Support fixture '+i,category:'Customer Support',work_format:'Office',employment_type:'Full-time',languages:'EN',salary:'Not specified',priority:'B',status:'needs_review',current_url:'https://example.com/jobs/'+i,first_seen_at:firstSeen===null?null:new Date(firstSeen).toISOString()});
const data={jobs:[now-3600000,now-2*day,now-10*day,null,now+day].map((seen,i)=>row(i,seen)),platforms:[],excluded:[],projects:[],update:{},config:{}};
data.jobs.push(
 {...row(5,now-3600000),id:'closed-fixture',status:'closed',title:'Closed fixture'},
 {...row(6,now-3600000),id:'archived-fixture',status:'archived',title:'Archived fixture'},
 {...row(7,now-3600000),id:'expired-fixture',status:'verified',last_verified_at:new Date(now-3600000).toISOString(),effective_deadline_at:new Date(now-1000).toISOString(),title:'Expired by deadline'}
);
let html=fs.readFileSync('dist/index.html','utf8').replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,'').replace(/<link\b[^>]*>/g,'');
await page.setContent(html);await page.addStyleTag({path:'dist/style.css'});
await page.evaluate(d=>window.RADAR_DATA=d,data);await page.addScriptTag({path:'dist/app.js'});
await page.locator('[data-new-jobs]').click();
await page.waitForFunction(()=>document.querySelector('#resultCount').textContent.includes(': 1 из'));
assert.equal(await page.locator('[data-filter="freshness"]').inputValue(),'1');
assert.equal(await page.locator('#sort').inputValue(),'newest');
await page.locator('#filterToggle').click();
await page.locator('[data-filter="freshness"]').selectOption('7');
assert.match(await page.locator('#resultCount').textContent(),/: 2 из/);
await page.locator('[data-filter="freshness"]').selectOption('30');
assert.match(await page.locator('#resultCount').textContent(),/: 3 из/);
assert.equal(await page.locator('tbody .jobtitle').first().textContent(),data.jobs[0].title);
await page.locator('#reset').click();
assert.match(await page.locator('#resultCount').textContent(),/: 5 из/);
for(const width of [320,375,390,430,768,1024,1440]){
 await page.setViewportSize({width,height:900});
 const overflow=await page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth,elements:[...document.querySelectorAll('body *')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).map(e=>({tag:e.tagName,cls:e.className,id:e.id,right:e.getBoundingClientRect().right})).slice(-15)}));
 assert(overflow.scroll<=width,`Overflow at ${width}: ${JSON.stringify(overflow)}`);
}
assert.equal(await page.locator('tbody .badge.new').count(),1);
for(const width of [320,390,1440]){
 await page.setViewportSize({width,height:900});
 const trigger=width>=768?page.locator('tbody .detail-button').first():page.locator('.cards [data-detail]').first();
 for(const side of ['left','right','top','bottom']){
  await trigger.click();
  assert(await page.locator('#detail').evaluate(e=>e.open));
  await page.locator('#detailBody h2').click();
  assert(await page.locator('#detail').evaluate(e=>e.open),'Inside click must not close');
  const r=await page.locator('#detail').boundingBox();
  const point={left:[r.x/2,r.y+r.height/2],right:[(r.x+r.width+width)/2,r.y+r.height/2],top:[width/2,r.y/2],bottom:[width/2,(r.y+r.height+900)/2]}[side];
  if(width<768)await page.touchscreen.tap(...point);else await page.mouse.click(...point);
  assert(!(await page.locator('#detail').evaluate(e=>e.open)),side+' backdrop did not close at '+width);
 }
}
for(const width of [390,1440]){
 await page.setViewportSize({width,height:900});
 await page.locator('[data-page="archive"]').click();
 await page.waitForFunction(()=>document.querySelector('#title').textContent==='Архив вакансий');
 assert.match(await page.locator('#resultCount').textContent(),/: 3 из 3/);
 assert.equal(await page.locator('tbody tr').count(),3);
 assert.equal(await page.locator('tbody').getByText('Closed fixture',{exact:true}).count(),1);
 assert.equal(await page.locator('tbody').getByText('Archived fixture',{exact:true}).count(),1);
 assert.equal(await page.locator('tbody').getByText('Expired by deadline',{exact:true}).count(),1);
 await page.locator('#reset').click();
 assert.match(await page.locator('#resultCount').textContent(),/: 3 из 3/);
 await page.locator('#archiveSwitch [data-page="jobs"]').click();
 await page.waitForFunction(()=>document.querySelector('#title').textContent==='Вакансии');
 assert.match(await page.locator('#resultCount').textContent(),/: 5 из 5/);
 assert.equal(await page.locator('tbody').getByText('Closed fixture',{exact:true}).count(),0);
 assert.equal(await page.locator('tbody').getByText('Archived fixture',{exact:true}).count(),0);
 assert.equal(await page.locator('tbody').getByText('Expired by deadline',{exact:true}).count(),0);
}
assert.deepEqual(errors,[]);
console.log('PASS: freshness ranges, unknown/future dates, newest sorting, overview shortcut, reset and seven viewport widths');
await browser.close();
})().catch(e=>{console.error(e);process.exit(1)});
