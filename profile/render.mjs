#!/usr/bin/env node
import { mkdir, readFile, writeFile, readdir, unlink } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import sharp from 'sharp';
import subsetFont from 'subset-font';
import * as SimpleIcons from 'simple-icons';
import config from './config.json' with { type: 'json' };

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const cardsDir = path.join(root, 'profile', 'cards');
const dataDir = path.join(root, 'profile', 'data');
const STATIC = process.env.STATIC === '1';
const themes = {
  light: { bg:'#FBF3EC', border:'#EAD3CC', ink:'#1E0B0C', sub:'#7A5E5A', steps:['#F1E2DD','#F7C6BF','#F08A80','#E1141A','#9A0B10'], accent:'#E1141A' },
  dark: { bg:'#140A0B', border:'#2E1A1C', ink:'#FBF3EC', sub:'#A98F8B', steps:['#24100F','#5A0D12','#9A1218','#E1141A','#FF5A5E'], accent:'#FF5A5E' }
};
const esc = (s='') => String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&apos;');
const clean = (s='') => String(s).replace(/[^\x20-\x7E]/g,' ').replace(/\s+/g,' ').trim();
const wrap = (label, body, w, h, t, extras='') => `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(label)}"><defs><style>${t.css}\n${extras}</style></defs><rect width="${w}" height="${h}" rx="8" fill="${t.c.bg}" stroke="${t.c.border}"/>${body}</svg>`;
const text = (x,y,s,size=16,color='ink',weight=400,extra='') => `<text x="${x}" y="${y}" fill="var(--${color})" font-size="${size}px" font-weight="${weight}" ${extra}>${esc(clean(s))}</text>`;
const square = (x,y,size,color,cls='sq',delay=0,rx=1) => `<rect class="${cls}" style="--d:${delay}s" x="${x}" y="${y}" width="${size}" height="${size}" rx="${rx}" fill="${color}"/>`;
const styleFor = async (characters, c) => {
  const fontPath = path.join(root,'node_modules','@fontsource','jetbrains-mono','files','jetbrains-mono-latin-400-normal.woff2');
  const source = await readFile(fontPath);
  const subset = await subsetFont(source, [...new Set(characters)].join(''), { targetFormat:'woff2' });
  const b64 = Buffer.from(subset).toString('base64');
  return { c, css:`@font-face{font-family:JB;src:url(data:font/woff2;base64,${b64}) format('woff2');font-weight:400;font-style:normal} :root{--bg:${c.bg};--border:${c.border};--ink:${c.ink};--sub:${c.sub};--accent:${c.accent};--sq0:${c.steps[0]};--sq1:${c.steps[1]};--sq2:${c.steps[2]};--sq3:${c.steps[3]};--sq4:${c.steps[4]}} text{font-family:JB,monospace;letter-spacing:-.3px}.sq{transform-box:fill-box;transform-origin:center;animation:pop 12s ease-in-out infinite;animation-delay:calc(var(--d) + 1s)}.draw{stroke-dasharray:700;stroke-dashoffset:700;animation:draw 12s ease-in-out infinite}.shine{animation:shine 12s ease-in-out infinite}.float{animation:float 12s ease-in-out infinite}@keyframes pop{0%,4%{opacity:0;transform:scale(.1)}14%,78%{opacity:1;transform:scale(1)}89%,100%{opacity:0;transform:scale(.2)}}@keyframes draw{0%,8%{stroke-dashoffset:700}23%,77%{stroke-dashoffset:0}90%,100%{stroke-dashoffset:700}}@keyframes shine{0%,15%{transform:translateX(-140%);opacity:0}25%,62%{opacity:.7}75%,100%{transform:translateX(140%);opacity:0}}@keyframes float{0%,100%{transform:translateY(0)}45%,65%{transform:translateY(-4px)}}${STATIC?'*{animation:none!important;opacity:1!important;transform:none!important;stroke-dashoffset:0!important}':''}@media(prefers-reduced-motion:reduce){*{animation:none!important;opacity:1!important;transform:none!important;stroke-dashoffset:0!important}}` };
};
const iconMap = new Map(Object.values(SimpleIcons).filter(i=>i?.slug && i?.path).map(i=>[i.slug,i]));
const iconPath = (slug) => iconMap.get(slug)?.path || '';
const iconSvg = (slug,x,y,size,color) => { const d=iconPath(slug); return d?`<svg x="${x}" y="${y}" width="${size}" height="${size}" viewBox="0 0 24 24"><path fill="${color}" d="${d}"/></svg>`:`<g transform="translate(${x} ${y})" fill="none" stroke="${color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="18" rx="3"/><path d="M5 8h14M7 12h4m-4 4h8"/></g>`; };
const readJson = async (f) => { try { return JSON.parse(await readFile(f,'utf8')); } catch { return null; } };
const live = await readJson(path.join(dataDir,'github.json'));
const sample = !live;
const metrics = live || config.sampleMetrics;
await mkdir(cardsDir,{recursive:true});
for (const old of await readdir(cardsDir)) if (old.endsWith('.svg')) await unlink(path.join(cardsDir,old));
const out = [];

// Build a face mosaic from the avatar itself; each square is sampled by sharp.
let pixels;
try {
  const avatarFile=path.join(dataDir,'avatar.jpg');
  let input=avatarFile;
  try { await readFile(input); } catch { const res=await fetch(config.avatarUrl); if(!res.ok) throw Error('avatar unavailable'); await mkdir(dataDir,{recursive:true}); const b=Buffer.from(await res.arrayBuffer()); await writeFile(input,b); }
  const meta=await sharp(input).metadata();
  const crop=config.avatarCrop;
  const extract=crop?{left:Math.round(meta.width*crop.left),top:Math.round(meta.height*crop.top),width:Math.round(meta.width*crop.width),height:Math.round(meta.height*crop.height)}:undefined;
  const raw=await sharp(input).extract(extract).resize(40,40,{fit:'cover',position:'centre'}).removeAlpha().raw().toBuffer();
  pixels=[];
  for(let i=0;i<raw.length;i+=3){const [r,g,b]=raw.subarray(i,i+3);const lum=.2126*r+.7152*g+.0722*b;const sat=Math.max(r,g,b)-Math.min(r,g,b);let n=Math.max(0,Math.min(6,Math.round((lum-42)/31)));if(lum>212&&sat<35)n=-1;pixels.push(n);}
} catch { pixels=Array.from({length:1600},(_,i)=>((Math.floor(i/40)-13)**2/140+(i%40-20)**2/150<1)?(i%7):-1); }

for (const [theme,c] of Object.entries(themes)) {
  const save=async (name,label,body,w,h,_chars,extra='')=>{ const visible=body.replace(/<[^>]+>/g,' ').replaceAll('&amp;','&').replaceAll('&lt;','<').replaceAll('&gt;','>').replaceAll('&quot;','"').replaceAll('&apos;',"'");const t=await styleFor(visible,c);const palette={bg:c.bg,border:c.border,ink:c.ink,sub:c.sub,accent:c.accent,sq0:c.steps[0],sq1:c.steps[1],sq2:c.steps[2],sq3:c.steps[3],sq4:c.steps[4]};const resolve=(s)=>s.replace(/var\(--(bg|border|ink|sub|accent|sq[0-4])\)/g,(_,k)=>palette[k]);const svg=wrap(label,resolve(body),w,h,t,resolve(extra));await writeFile(path.join(cardsDir,`${name}-${theme}.svg`),svg);out.push({name,theme,label}); };
  const sampleTag = (x,y) => sample?text(x,y,'SAMPLE DATA',10,'sub',400):'';

  // 1. Header card: avatar mosaic and pixel lettering.
  let body=`<rect x="26" y="26" width="392" height="368" rx="7" fill="none" stroke="var(--border)"/><circle cx="222" cy="210" r="171" fill="none" stroke="var(--accent)" stroke-width="2" stroke-dasharray="3 8"/>`;
  for(let i=0;i<1600;i++){const n=pixels[i];const x=30+(i%40)*9.45,y=30+Math.floor(i/40)*9.1;if(n>=0)body+=square(x,y,7.1,c.steps[Math.min(4,Math.floor(n/1.5))],'sq',((i%40+Math.floor(i/40))*0.008).toFixed(3),1.2);}
  body+=`<circle cx="222" cy="210" r="174" fill="none" stroke="var(--accent)" stroke-width="2" class="draw"/>`;
  const glyphs={M:['10001','11011','10101','10101','10001','10001','10001'],O:['01110','10001','10001','10001','10001','10001','01110'],H:['10001','10001','10001','11111','10001','10001','10001'],A:['01110','10001','10001','11111','10001','10001','10001'],E:['11111','10000','10000','11110','10000','10000','11111'],D:['11110','10001','10001','10001','10001','10001','11110']};
  const name=clean(config.headerName).slice(0,8).toUpperCase();let gx=492;
  for(const ch of name){const grid=glyphs[ch]||glyphs.O;for(let yy=0;yy<7;yy++)for(let xx=0;xx<5;xx++){const on=grid[yy][xx]==='1';body+=square(gx+xx*13,138+yy*13,9,on?'var(--accent)':'var(--sq0)','sq',((gx-492+xx+yy)*.012).toFixed(3),1);}gx+=76;}
  body+=`<path d="M480 254H1220" stroke="var(--border)"/>`;
  body+=text(480,62,'GITHUB / PROFILE',13,'sub')+text(480,240,config.role,20,'ink')+text(480,278,config.location||'LOCATION — ADD IN profile/config.json',14,'sub')+text(480,330,`@${config.username}`,14,'sub')+text(480,378,'BUILD IN PUBLIC  /  SQUARE BY SQUARE',12,'accent');
  body+=`<rect x="0" y="0" width="1280" height="420" rx="8" fill="url(#sweep)" class="shine"/>`;
  await save('01-header',`${config.headerName} GitHub profile header`,body,1280,420,`${name}${config.role}${config.location}${config.username}GITHUBPROFILEBUILDINPUBLICLOCATIONADD`,'<linearGradient id="sweep"><stop stop-color="white" stop-opacity="0"/><stop offset=".5" stop-color="white" stop-opacity=".12"/><stop offset="1" stop-color="white" stop-opacity="0"/></linearGradient>');

  // 2. About as a git log graph.
  const lines=config.about||[];body=`<text x="28" y="40" fill="var(--sub)" font-size="13">$ git log --graph --oneline</text><path class="draw" d="M42 68V330" fill="none" stroke="var(--accent)" stroke-width="2"/>`;
  lines.forEach((item,i)=>{const y=94+i*66;const hash=Buffer.from(item.message).toString('hex').slice(0,7);body+=square(35,y-6,14,'var(--accent)','sq',i*.16,2)+text(68,y,hash,12,'sub')+text(142,y,`${item.message}${i===0?' (HEAD -> main)':''}`,14,'ink')+text(1090,y,item.date,11,'sub');});
  await save('02-about','Commit-style about timeline',body,1280,370,`${lines.map(x=>x.message+x.date).join('')}git log graph oneline HEAD main`);

  // 3. Stack, square tiles with logo data inline.
  const stack=config.stack.slice(0,16);body=`<text x="28" y="42" fill="var(--ink)" font-size="20">03 / STACK</text><text x="1110" y="42" fill="var(--sub)" font-size="11">TOOLS I USE</text>`;
  stack.forEach((it,i)=>{const col=i%8,row=Math.floor(i/8),x=28+col*153,y=64+row*116;body+=`<rect x="${x}" y="${y}" width="140" height="98" rx="5" fill="none" stroke="var(--border)" class="sq" style="--d:${i*.09}s"/>`+iconSvg(it.icon,x+55,y+15,30,'var(--accent)')+text(x+14,y+72,it.name,12,'ink')+text(x+14,y+89,String(i+1).padStart(2,'0'),9,'sub');});
  await save('03-stack','Square technology stack',body,1280,310,`${stack.map(x=>x.name).join('')}STACKTOOLSIUSE`);

  // 4. Stats towers.
  const stats=[['COMMITS',metrics.commits||metrics.contributions||0],['PULL REQUESTS',metrics.pullRequests||0],['ISSUES',metrics.issues||0],['STARS',metrics.stars||0],['REPOS',metrics.repos||0]];body=text(26,38,'04 / ACTIVITY',18)+sampleTag(510,37);
  stats.forEach(([label,value],i)=>{const x=31+i*119,h=Math.min(155,22+Math.log10(Number(value)+1)*36),y=247-h;const blocks=Math.max(1,Math.round(h/15));body+=text(x,76,String(value),18,'ink')+text(x,98,label,9,'sub');for(let b=0;b<blocks;b++)body+=square(x,245-(b+1)*14,99/10, c.steps[Math.min(4,Math.floor(b/Math.max(1,blocks/5)))],'sq',(i*.11+b*.035).toFixed(3),1);body+=`<path d="M${x-4} 251h96" stroke="var(--border)"/>`;});
  await save('04-stats','GitHub activity statistics',body,630,285,`${stats.map(x=>x.join(' ')).join('')}ACTIVITY SAMPLE DATA`);

  // 5. Language grid with exact rounded allocation.
  const languageSample=!live||!Object.keys(live.languages||{}).length;const languageMap=languageSample?config.sampleMetrics.languages:(metrics.languages||{});const allLanguages=Object.entries(languageMap).sort((a,b)=>b[1]-a[1]);const entries=allLanguages.slice(0,4);const otherBytes=allLanguages.slice(4).reduce((n,x)=>n+Number(x[1]),0);if(otherBytes)entries.push(['Other',otherBytes]);const sum=allLanguages.reduce((n,x)=>n+Number(x[1]),0)||1;const rawPercents=entries.map(x=>Number(x[1])*100/sum);let counts=rawPercents.map(Math.floor);for(let n=counts.reduce((a,b)=>a+b,0),i=0;n<100&&counts.length;n++,i++)counts[i%counts.length]++;
  const langCells=entries.flatMap((x,i)=>Array(counts[i]).fill(i));body=text(26,38,'05 / LANGUAGES',18)+(languageSample?text(510,37,'SAMPLE DATA',10,'sub'):sampleTag(510,37));
  for(let i=0;i<100;i++){const col=i%10,row=Math.floor(i/10);body+=square(28+col*19,60+row*19,14,c.steps[langCells[i]%5],'sq',(i*.008).toFixed(3),1);}
  entries.forEach((e,i)=>body+=square(250,74+i*36,12,c.steps[i%5],'',0,2)+text(273,85+i*36,e[0],12,'ink')+text(545,85+i*36,`${counts[i]}%`,11,'sub'));
  await save('05-languages','Language share square grid',body,630,270,`${entries.map(x=>x[0]).join('')}LANGUAGES SAMPLE DATA`);

  // 6. Contribution calendar and streak figures.
  const totalDays=371;const days=live?.contributionDays||[];const today=new Date();const sampleDays=Array.from({length:totalDays},(_,i)=>{const d=new Date(today);d.setUTCDate(d.getUTCDate()-(totalDays-1-i));return {date:d.toISOString().slice(0,10),contributionCount:(((i*19+Math.floor(i/7)*7)%23===0)?((i*13)%7+1):(((i*7)%11===0)?1:0))};});for(let i=totalDays-5;i<totalDays;i++)sampleDays[i].contributionCount=1;
  const calendar=sample?sampleDays:days.slice(-totalDays);const values=Array.from({length:totalDays},(_,i)=>Number(calendar[i]?.contributionCount||0));
  let streak=0,currentEnd=-1,currentStart=-1,longest=0,longestStart=-1,longestEnd=-1,run=0,runStart=-1;
  for(let i=0;i<totalDays;i++){if(values[i]){if(!run)runStart=i;run++;if(run>longest){longest=run;longestStart=runStart;longestEnd=i;}}else run=0;}
  let end=totalDays-1;const dToday=new Date().toISOString().slice(0,10);if(calendar[end]?.date!==dToday&&values[end]===0)end--;
  if(end>=0&&values[end]){currentEnd=end;while(end>=0&&values[end]){streak++;end--;}currentStart=end+1;}
  const range=(a,b)=>a<0?'No date data':`${calendar[a]?.date||'—'} → ${calendar[b]?.date||'—'}`;
  const max=Math.max(1,...values);body=text(28,38,'06 / CONTRIBUTION STREAK',18)+sampleTag(1050,38);
  for(let i=0;i<totalDays;i++){const col=Math.floor(i/7),row=i%7,n=values[i]?Math.min(4,Math.ceil(values[i]/max*4)):0;body+=square(28+col*16.1,65+row*16.3,11.5,c.steps[n],'sq',(col*.008+row*.004).toFixed(3),1);}
  body+=text(1000,104,`${metrics.contributions||0}`,27,'ink')+text(1000,127,'TOTAL CONTRIBUTIONS',9,'sub')+text(1000,165,`${streak} DAYS`,21,'accent')+text(1000,181,'CURRENT STREAK',9,'sub')+text(1000,198,range(currentStart,currentEnd),9,'sub')+text(1000,246,`${longest} DAYS`,21,'ink')+text(1000,262,'LONGEST STREAK',9,'sub')+text(1000,279,range(longestStart,longestEnd),9,'sub')+text(1000,325,'Year calendar · exact dates from GitHub',10,'sub');
  const monthSeen=new Set();calendar.forEach((day,i)=>{if(!day?.date)return;const month=day.date.slice(0,7);if(!monthSeen.has(month)){monthSeen.add(month);const label=new Date(`${month}-01T00:00:00Z`).toLocaleString('en',{month:'short',timeZone:'UTC'}).toUpperCase();body+=text(28+Math.floor(i/7)*16.1,200,label,8,'sub');}});
  await save('06-streak','Annual GitHub contribution graph and streak metrics',body,1280,350,`CONTRIBUTION STREAK TOTAL CONTRIBUTIONS CURRENT STREAK LONGEST STREAK YEAR CALENDAR SAMPLE DATA`);

  // 7. Project cards.
  body=text(28,39,'07 / SELECTED WORK',18)+text(1060,39,'FOUR REPOSITORIES',10,'sub');
  await save('07-projects-heading','Selected GitHub work',body,1280,66,'SELECTED WORK FOUR REPOSITORIES');
  const p=config.projects[0];body=`<rect x="16" y="14" width="598" height="144" rx="6" fill="none" stroke="var(--border)"/>`+text(34,48,p.name,17,'ink')+text(520,45,'PUBLIC',9,'accent')+text(34,79,p.description,11,'sub')+square(34,105,8,'var(--accent)','',0,4)+text(49,114,p.language,10,'ink');(p.tags||[]).slice(0,3).forEach((tag,j)=>body+=`<rect x="${34+j*150}" y="126" width="136" height="22" rx="3" fill="var(--sq0)"/>`+text(44+j*150,141,tag,9,'sub'));
  await save('07-project-1',`${p.name} project card`,body,630,172,`${p.name}${p.description}${p.language}${p.tags.join('')}PUBLIC`);
  for(let i=1;i<config.projects.length;i++){const q=config.projects[i];body=`<rect x="16" y="14" width="598" height="144" rx="6" fill="none" stroke="var(--border)"/>`+text(34,48,q.name,17,'ink')+text(520,45,'PUBLIC',9,'accent')+text(34,79,q.description,11,'sub')+square(34,105,8,'var(--accent)','',0,4)+text(49,114,q.language,10,'ink');(q.tags||[]).slice(0,3).forEach((tag,j)=>body+=`<rect x="${34+j*150}" y="126" width="136" height="22" rx="3" fill="var(--sq0)"/>`+text(44+j*150,141,tag,9,'sub'));await save(`07-project-${i+1}`,`${q.name} project card`,body,630,172,`${q.name}${q.description}${q.language}${q.tags.join('')}PUBLIC`);}

  // 8. Link buttons.
  const linkItems=[['instagram','instagram','Instagram'],['github','github','GitHub'],['linkedin','linkedin','LinkedIn'],['email','gmail','Email']];
  for(const [key,slug,label] of linkItems){body=`<rect x="12" y="12" width="268" height="66" rx="5" fill="none" stroke="var(--border)"/>`+iconSvg(slug,28,31,26,'var(--accent)')+text(66,44,label.toUpperCase(),11,'ink')+text(66,61,config.links[key]?'OPEN LINK':'ADD LINK IN CONFIG',8,'sub');await save(`08-link-${key}`,`${label} profile link`,body,292,90,`${label} ${config.links[key]||'ADD LINK IN CONFIG'}`);}

  // 9. Terminal footer.
  body=text(30,37,'$ git push origin main',13,'ink')+text(920,37,'Everything up-to-date',13,'accent');for(let i=0;i<42;i++)body+=square(31+i*28.8,57,19,i<30?c.steps[Math.min(4,Math.floor(i/6))]:'var(--sq0)','sq',(i*.025).toFixed(3),1);
  await save('09-footer','Terminal footer status',body,1280,88,`git push origin main Everything up-to-date`);
}

const picture=(name,alt,width='100%')=>`<picture><source media="(prefers-color-scheme: dark)" srcset="profile/cards/${name}-dark.svg"><img src="profile/cards/${name}-light.svg" width="${width}" alt="${esc(alt)}"></picture>`;
const linked=(url,content)=>url?`<a href="${esc(url)}">${content}</a>`:content;
const pair=(a,b)=>`<div align="center">${picture(a,`${a} profile card`,'49%')} ${picture(b,`${b} profile card`,'49%')}</div>`;
const projectPair=(i)=>`<div align="center">${linked(config.projects[i].url,picture(`07-project-${i+1}`,`${config.projects[i].name} project card`,'49%'))} ${linked(config.projects[i+1].url,picture(`07-project-${i+2}`,`${config.projects[i+1].name} project card`,'49%'))}</div>`;
const linkButtons=`<div align="center">${[['instagram','Instagram'],['github','GitHub'],['linkedin','LinkedIn'],['email','Email']].map(([key,label])=>linked(config.links[key],picture(`08-link-${key}`,`${label} link button`,'23%')).replace(/\n/g,'')).join(' ')}</div>`;
const readme=`<!-- Generated from profile/config.json by profile/render.mjs -->\n<p align="center">\n${picture('01-header',`${config.headerName} GitHub profile`)}\n</p>\n\n<p align="center">\n${picture('02-about','Commit-style about timeline')}\n</p>\n\n<p align="center">\n${picture('03-stack','Technology stack')}\n</p>\n\n${pair('04-stats','05-languages')}\n\n<p align="center">\n${picture('06-streak','Annual contribution graph and streaks')}\n</p>\n\n<p align="center">\n${picture('07-projects-heading','Selected work heading card')}\n</p>\n\n${projectPair(0)}\n\n${projectPair(2)}\n\n${linkButtons}\n\n<p align="center">\n${picture('09-footer','Terminal status footer')}\n</p>\n`;
await writeFile(path.join(root,'README.md'),readme);
console.log(`Rendered ${out.length} SVG cards for light and dark themes.`);
