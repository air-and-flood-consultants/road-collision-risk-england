// The demo page. DATA is written by scripts/make_map.py; map, tip and L come from scripts/page.py.
const $=i=>document.getElementById(i),esc=s=>String(s).replace(/[<&>"]/g,c=>({'<':'&lt;','&':'&amp;','>':'&gt;','"':'&quot;'}[c]));
const MORE='more than expected',FEWER='fewer than expected',THIN='too thin to judge';
// no green: "fewer" does not mean safe
const NONE='#9a5fc0',COLOUR={[MORE]:'#e2571a',[THIN]:'#747c87',[FEWER]:'#257de0'};
const num=x=>x<0.05?'under 0.1':x<9.95?x.toFixed(1):Math.round(x).toLocaleString('en-GB');
const long=m=>m<1000?m+' m':(m/1000).toFixed(1)+' km';

// the blend, as in model.py
function lgamma(x){const c=[76.18009172947146,-86.50532032941677,24.01409824083091,-1.231739572450155,0.001208650973866179,-0.000005395239384953];let y=x,t=x+5.5;t-=(x+0.5)*Math.log(t);let s=1.000000000190015;for(const k of c)s+=k/++y;return -t+Math.log(2.5066282746310005*s/x)}
function below(a,x){if(x<=0)return 0;const f=Math.exp(-x+a*Math.log(x)-lgamma(a));if(x<a+1){let p=a,s=1/a,d=s;for(let i=0;i<2000;i++){p++;d*=x/p;s+=d;if(d<s*1e-12)break}return s*f}
let b=x+1-a,c=1e300,d=1/b,h=d;for(let i=1;i<2000;i++){const n=-i*(i-a);b+=2;d=n*d+b;if(Math.abs(d)<1e-300)d=1e-300;c=b+n/c;if(Math.abs(c)<1e-300)c=1e-300;d=1/d;const e=d*c;h*=e;if(Math.abs(e-1)<1e-12)break}return 1-f*h}
function at(a,p){let lo=0,hi=Math.max(1,a);while(below(a,hi)<p)hi*=2;for(let i=0;i<70;i++){const m=(lo+hi)/2;below(a,m)<p?lo=m:hi=m}return(lo+hi)/2}
function blend(y,mu,k){const a=k+y,s=1/(k/mu+1);const over=1-below(a,mu/s);return{mid:a*s,lo:at(a,.1)*s,hi:at(a,.9)*s,over,verdict:over>=DATA.sure?MORE:over<=1-DATA.sure?FEWER:THIN}}
function needed(mu,k){for(let y=0;y<5000;y++)if(1-below(k+y,mu*(k/mu+1))>=DATA.sure)return y}

const S={},busy=$('state');
async function read(){
 const raw=Uint8Array.from(atob(DATA.bytes),c=>c.charCodeAt(0));
 const buf=new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer());
 let o=0;
 const take=(n,w)=>{const p=buf.subarray(o,o+n*w);o+=n*w;return p};
 const whole=n=>{const p=take(n,4),r=new Int32Array(n);for(let i=0;i<n;i++){const z=(p[i]|p[n+i]<<8|p[2*n+i]<<16|p[3*n+i]<<24)>>>0;r[i]=(z>>>1)^-(z&1)}return r};
 const sum=a=>{for(let i=1;i<a.length;i++)a[i]+=a[i-1];return a};
 const n=S.n=DATA.n;
 S.name=whole(n);S.number=whole(n);S.group=take(n,1);S.town=take(n,1);S.council=take(n,1);S.metres=whole(n);S.recorded=whole(n);S.serious=whole(n);S.traffic=whole(n);
 const q=take(n,2);S.expected=new Float64Array(n);for(let i=0;i<n;i++)S.expected[i]=Math.exp(((q[i]|q[n+i]<<8)-500)/50);
 S.spread=Float64Array.from(take(n,1),v=>Math.exp((v-100)/25));S.spreadHere=Float64Array.from(take(n,1),v=>Math.exp((v-100)/25));
 S.lines=take(n,1);const L=DATA.lines;S.points=whole(L);S.lat=sum(whole(DATA.points));S.lon=sum(whole(DATA.points));
 S.firstLine=new Int32Array(n+1);for(let i=0;i<n;i++)S.firstLine[i+1]=S.firstLine[i]+S.lines[i];
 S.firstPoint=new Int32Array(L+1);for(let i=0;i<L;i++)S.firstPoint[i+1]=S.firstPoint[i]+S.points[i];
 S.names=DATA.names.split('\n');S.b=new Array(n);S.cell=new Map();
 for(let i=0;i<n;i++){const p=S.firstPoint[S.firstLine[i]],k=Math.floor(S.lat[p]/2000)*10000+Math.floor(S.lon[p]/3000);(S.cell.get(k)||S.cell.set(k,[]).get(k)).push(i)}
}
const see=i=>S.b[i]||(S.b[i]=DATA.incomplete.includes(S.council[i])?{...blend(S.recorded[i],S.expected[i],S.spread[i]),verdict:null}:blend(S.recorded[i],S.expected[i],S.spread[i]));
// the same against roads in the same council: the expected number times what the council's whole record is of its own
const level=i=>DATA.councils[S.council[i]][1],H=new Map(),here=i=>{if(!H.has(i))H.set(i,blend(S.recorded[i],S.expected[i]*level(i),S.spreadHere[i]));return H.get(i)};
const label=i=>[S.names[S.number[i]],S.names[S.name[i]]].filter(Boolean).join(' ')||'road without a name';
const kind=i=>`${DATA.groups[S.group[i]]} ${S.town[i]?'in a built-up area':'in the country'}`;
const line=i=>{const out=[];for(let l=S.firstLine[i];l<S.firstLine[i+1];l++){const r=[];for(let p=S.firstPoint[l];p<S.firstPoint[l+1];p++)r.push([S.lat[p]/2e4,S.lon[p]/2e4]);out.push(r)}return out};
const mid=i=>{const l=line(i).sort((a,b)=>b.length-a.length)[0];return l[l.length>>1]};

const drawn=L.layerGroup().addTo(map),mark=L.layerGroup().addTo(map);
// the key names only the colours that are on the map
let opened;const seen=new Set();
const key=()=>document.querySelectorAll('#map + .legend span').forEach((e,k)=>{const v=[MORE,THIN,FEWER,null][k];e.style.display=k===0||seen.has(v)||v===opened?'':'none'});
function draw(){
 if(!S.n)return;drawn.clearLayers();
 const z=map.getZoom(),b=map.getBounds().pad(.05),all=$('show').value==='all',fine=z>=12;
 $('note').textContent=all&&fine?'Most stretches with no record and under one expected are not drawn, because there is too little to judge them by.':(all?'Zoom in to see the other stretches. From here only':'Only')+' stretches called more than expected are drawn. Staffordshire and Stoke-on-Trent have no verdict, so nothing is drawn there until you pick a road.';
 if(z<10)L.marker([52.86,-2.05],{interactive:false,icon:L.divIcon({className:'none',iconSize:[90,28],html:'Staffordshire:<br>no verdict'})}).addTo(drawn);
 seen.clear();
 for(let r=Math.floor(b.getSouth()*2e4/2000);r<=Math.floor(b.getNorth()*2e4/2000);r++)for(let c=Math.floor(b.getWest()*2e4/3000);c<=Math.floor(b.getEast()*2e4/3000);c++)for(const i of S.cell.get(r*10000+c)||[]){
  const v=see(i).verdict;if(!(v===MORE||all&&fine))continue;seen.add(v);
  const o={color:COLOUR[v]||NONE,weight:z>=14?6:z>=12?4:3,opacity:.85};
  const x=z>=10?L.polyline(line(i),o):L.circleMarker(mid(i),{radius:z>=8?2.5:1.4,stroke:false,fillColor:o.color,fillOpacity:.75});
  x.on('click',()=>open(i,false)).bindTooltip(()=>tip({Road:label(i),Recorded:S.recorded[i],'Expected on roads like it':num(S.expected[i])}));x.addTo(drawn)}
 key();
}
function open(i,go=true){
 const x=see(i),n=S.recorded[i],top=Math.max(x.hi,n,S.expected[i])*1.08,p=v=>(100*v/top).toFixed(1)+'%',c=DATA.councils[S.council[i]];
 opened=x.verdict;key();mark.clearLayers();L.polyline(line(i),{color:'#111',weight:12,opacity:.35}).addTo(mark);L.polyline(line(i),{color:COLOUR[x.verdict]||NONE,weight:6}).addTo(mark);
 if(go)map.fitBounds(L.latLngBounds(line(i).flat()).pad(.8),{maxZoom:16,animate:false});
 const say=x.verdict===MORE?'More than expected on roads like it':x.verdict===FEWER?'Fewer than expected on roads like it':x.verdict?'Too thin to judge':'No verdict: the police record here is incomplete';
 $('answer').innerHTML=`<h2 style="margin-top:0">${esc(label(i))}, ${esc(c[0])}</h2><p class="lede" style="margin-bottom:10px">${esc(kind(i))}, ${long(S.metres[i])}. Records of 2021 to 2025.</p><p style="margin:0 0 12px"><b style="color:${COLOUR[x.verdict]||NONE};font-size:20px">${say}</b></p>
<div class="three"><div><b>${n.toLocaleString('en-GB')}</b><span>recorded injury ${n===1?'collision':'collisions'}${n?`, ${S.serious[i]} fatal or serious`:''}</span></div><div><b>${num(S.expected[i])}</b><span>expected on roads like it</span></div>${x.verdict?`<div><b>${num(x.mid)}</b><span>blend of the two, long-run range ${num(x.lo)} to ${num(x.hi)}</span></div>`:''}</div>
${x.verdict?`<div class="scale" role="img" aria-label="Recorded ${n}, expected ${num(S.expected[i])}, blend ${num(x.mid)}, long-run range ${num(x.lo)} to ${num(x.hi)}"><i class="range" style="left:${p(x.lo)};width:${p(x.hi-x.lo)}"></i><i class="mid" style="left:${p(x.mid)}"></i><i class="exp" style="left:${p(S.expected[i])}"></i><i class="rec" style="left:${p(n)}"></i></div>
<div class="legend"><span><i style="background:#111;border-radius:50%"></i>recorded</span><span><i style="background:#8b929b;width:4px"></i>expected</span><span><i style="background:var(--s1)"></i>blend, with its long-run range</span></div>`:''}
<ul class="lede" style="margin:12px 0 0;padding-left:20px">${x.verdict?`<li>Against roads like it in ${esc(c[0])} only: ${num(S.expected[i]*level(i))} expected, ${here(i).verdict}.</li><li>It takes ${needed(S.expected[i],S.spread[i])} recorded in five years to say "more than expected" here, and ${needed(S.expected[i]*level(i),S.spreadHere[i])} against roads in the same council.</li><li>${esc(DATA.words.range)}</li>`:`<li>${esc(DATA.words.staffs)}</li>`}<li>${esc(DATA.words.record)}</li><li>${esc(S.traffic[i]?DATA.words.traffic.replace('{:,}',(Math.round(S.traffic[i]/10)*100).toLocaleString('en-GB')):DATA.words.no_traffic)}</li>${x.verdict?`<li>${esc(c[2])}</li>`:''}${S.metres[i]<100?`<li>${esc(DATA.words.short)}</li>`:''}<li>${esc(DATA.words.not_safe)}</li></ul>`;
}
function rows(list,caption){
 $('list').innerHTML=list.length?`<p class="lede" style="margin:0 0 8px">${caption}</p><div class="wrap"><table><thead><tr><th>Road</th><th>Kind</th><th>Length</th><th>Recorded</th><th>Expected</th><th>Blend</th><th>Long-run range</th><th>Against England</th><th>Same council</th></tr></thead><tbody>${list.map(i=>{const x=see(i);return`<tr data-i="${i}" tabindex="0"><td><a href="#map">${esc(label(i))}</a></td><td>${esc(kind(i))}</td><td>${long(S.metres[i])}</td><td>${S.recorded[i]}</td><td>${num(S.expected[i])}</td><td>${x.verdict?num(x.mid):''}</td><td>${x.verdict?num(x.lo)+' to '+num(x.hi):''}</td><td>${x.verdict||'no verdict'}</td><td>${x.verdict?here(i).verdict:'no verdict'}</td></tr>`}).join('')}</tbody></table></div>`:`<p class="lede">${caption}</p>`;
 $('list').querySelectorAll('tr[data-i]').forEach(r=>{r.onclick=e=>{e.preventDefault();open(+r.dataset.i);$('map').scrollIntoView({block:'start'})};r.onkeydown=e=>{if(e.key==='Enter')r.onclick(e)}});
}
const SHORTER={rd:'road',st:'street',ln:'lane',ave:'avenue',av:'avenue',cl:'close',dr:'drive',cres:'crescent',ct:'court',pl:'place',sq:'square',gdns:'gardens',hwy:'highway'};
const plain=s=>{const w=s.toLowerCase().replace(/[-\/]/g,' ').replace(/[^a-z0-9() ]/g,'').split(/\s+/).filter(Boolean);if(w.length>1&&SHORTER[w[w.length-1]])w[w.length-1]=SHORTER[w[w.length-1]];return w.join(' ')};
function council(move=true){
 const c=DATA.councils.findIndex(x=>x[0]===$('go').value),want=plain($('road').value);
 if($('go').value===''){if(want)$('list').innerHTML='<p class="lede">Choose the council first. Many roads share a name.</p>';else $('list').innerHTML='';return}
 const name=DATA.councils[c][0],all=[];for(let i=0;i<S.n;i++)if(S.council[i]===c)all.push(i);
 if(want){
  const hit=all.filter(i=>plain(S.names[S.number[i]])===want||plain(S.names[S.name[i]])===want||plain(label(i))===want).sort((a,b)=>S.recorded[b]-S.recorded[a]||a-b);
  rows(hit.slice(0,60),hit.length?`${hit.length} ${hit.length===1?'stretch':'stretches'} of ${esc($('road').value)} in ${esc(name)} with a record, with one or more expected, or with a verdict other than too thin${hit.length>60?', the first 60 here':''}. ${hit.length>1?'Roads in different places can share a name. ':''}Other stretches of it have no recorded injury collision in five years${DATA.incomplete.includes(c)?'':', and are too thin to judge'}.`:`Nothing was found by the name ${esc($('road').value)} in ${esc(name)}. This says nothing about the road. Check the spelling. Type the name or the number alone, without the village. If the road is on the border of two councils, try the other council too. This page leaves out most stretches with no recorded injury collision. The command line tool has them all.`);
  if(hit.length&&move)open(hit[0]);return}
 const more=i=>here(i).mid-S.expected[i]*level(i),over=DATA.incomplete.includes(c)?[]:all.filter(i=>here(i).verdict===MORE).sort((a,b)=>more(b)-more(a)||a-b);
 rows(over.slice(0,20),DATA.incomplete.includes(c)?esc(DATA.words.staffs):`${over.length.toLocaleString('en-GB')} of ${DATA.councils[c][3].toLocaleString('en-GB')} stretches in ${esc(name)} are called more than expected against roads like them in the same council. ${over.length>20?'The 20':'Those'} where the blend is furthest above that. This is a list of places to look at first, not of dangerous roads. Many may only be busy.`);
 if(move&&all.length){let a=90,b=-90,d=9,e=-9;for(const i of all){const p=S.firstPoint[S.firstLine[i]],y=S.lat[p]/2e4,x=S.lon[p]/2e4;a=Math.min(a,y);b=Math.max(b,y);d=Math.min(d,x);e=Math.max(e,x)}map.fitBounds([[a,d],[b,e]],{animate:false})}
}
read().then(()=>{busy.textContent='';map.on('moveend',draw);$('show').onchange=draw;$('go').onchange=()=>council();$('road').onchange=()=>council();$('find').onclick=()=>council();draw();if($('go').value!=='')council();document.body.dataset.ready='1'}).catch(e=>{busy.textContent='This browser could not open the data. A browser from 2023 or later is needed.';console.error(e)});
