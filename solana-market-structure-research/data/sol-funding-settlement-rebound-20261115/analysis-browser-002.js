// analysis-browser-002.js — lead 2 (protocol 002) browser analysis, SOL funding-settlement rebound.
// Ran in the built-in browser pane on Thomas's Mac (tab origin https://kalshi.com, cross-origin public GETs only).
// Section A is copied verbatim from the saved browser state (browser-state-snapF-20261115T0215Z.json.gz, fn.*).
// Section B lists the event/trade construction statements as run in console snippets; those snippets were not
// saved as one file, so B is a faithful transcription of the logic, not a byte-exact copy. replay_002.py is the
// reproducible implementation and matches the browser results on every reported number.

// ---- Section A: verbatim function sources (window.__f.*) ----
F.mulberry32 = a=>()=>{a|=0;a=a+0x6D2B79F5|0;let t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296;};
F.op = (h)=>{const c=C.cb[h];return c?c[0]:null;};
F.rr = (a,b)=>{const x=F.op(a),y=F.op(b);return (x&&y)?y/x-1:null;};
F.mboot = (items,val,B=10000,seed=20261116)=>{const g=new Map();for(const it of items){const v=val(it);if(v==null)continue;const k=mon(it);let a=g.get(k);if(!a){a=[0,0];g.set(k,a);}a[0]+=v;a[1]++;}const ks=[...g.keys()].sort();const arr=ks.map(k=>g.get(k));const n=arr.length;const rnd=F.mulberry32(seed);const m=new Float64Array(B);for(let b=0;b<B;b++){let s=0,c=0;for(let i=0;i<n;i++){const x=arr[Math.floor(rnd()*n)];s+=x[0];c+=x[1];}m[b]=c?s/c:NaN;}const mm=Array.from(m).filter(Number.isFinite).sort((a,b)=>a-b);const q=p=>{const h=(mm.length-1)*p,lo=Math.floor(h),hi=Math.ceil(h);return mm[lo]+(mm[hi]-mm[lo])*(h-lo);};return {months:n,lo:q(0.025),hi:q(0.975)};};
F.mbootDiff = (A,valA,Bs,valB,B=10000,seed=20261116)=>{const g=new Map();const add=(it,v,slot)=>{if(v==null)return;const k=mon(it);let a=g.get(k);if(!a){a=[0,0,0,0];g.set(k,a);}a[slot]+=v;a[slot+1]++;};for(const it of A)add(it,valA(it),0);for(const it of Bs)add(it,valB(it),2);const ks=[...g.keys()].sort();const arr=ks.map(k=>g.get(k));const n=arr.length;const rnd=F.mulberry32(seed);const m=[];for(let b=0;b<B;b++){let sa=0,ca=0,sb=0,cb=0;for(let i=0;i<n;i++){const x=arr[Math.floor(rnd()*n)];sa+=x[0];ca+=x[1];sb+=x[2];cb+=x[3];}if(ca&&cb)m.push(sa/ca-sb/cb);}m.sort((a,b)=>a-b);const q=p=>{const h=(m.length-1)*p,lo=Math.floor(h),hi=Math.ceil(h);return m[lo]+(m[hi]-m[lo])*(h-lo);};return {months:n,draws:m.length,lo:q(0.025),hi:q(0.975)};};
F.shaBuf = async b=>{const h=await crypto.subtle.digest('SHA-256',b);return [...new Uint8Array(h)].map(x=>x.toString(16).padStart(2,'0')).join('');};
F.unzip1 = async(buf)=>{const dv=new DataView(buf);if(dv.getUint32(0,true)!==0x04034b50)throw new Error('not a zip');const flags=dv.getUint16(6,true),method=dv.getUint16(8,true);let csize=dv.getUint32(18,true);const nlen=dv.getUint16(26,true),xlen=dv.getUint16(28,true);const name=new TextDecoder().decode(new Uint8Array(buf,30,nlen));const start=30+nlen+xlen;
  if((flags&8)||csize===0){let i=buf.byteLength-22;while(i>=0&&dv.getUint32(i,true)!==0x06054b50)i--;const cd=dv.getUint32(i+16,true);csize=dv.getUint32(cd+20,true);}
  const data=new Uint8Array(buf,start,csize);if(method===0)return {name,text:new TextDecoder().decode(data)};const ds=new DecompressionStream('deflate-raw');const w=ds.writable.getWriter();w.write(data);w.close();return {name,text:await new Response(ds.readable).text()};};
F.gz = async(text)=>{const cs=new CompressionStream('gzip');const w=cs.writable.getWriter();w.write(new TextEncoder().encode(text));w.close();const buf=new Uint8Array(await new Response(cs.readable).arrayBuffer());let s='';for(let i=0;i<buf.length;i+=0x8000)s+=String.fromCharCode.apply(null,buf.subarray(i,i+0x8000));return btoa(s);};

// ---- Section B: construction logic (transcribed) ----
// records: one per CSV row in month order; T = Math.round(calc_time_ms/3.6e6)*3600; r = Number(rate string)
const ev=[];for(let i=1;i<recs.length;i++){const p=recs[i-1];const f=p.r*8/p.iv;ev.push({i,T:recs[i].T,ivT:recs[i].iv,fprev:f,fprevRaw:p.rs,prevT:p.T,prevIv:p.iv});}
for(let k=0;k<ev.length;k++){if(k<90){ev[k].rank=null;continue;}let lt=0,eq=0;for(let j=k-90;j<k;j++){if(ev[j].fprev<ev[k].fprev)lt++;else if(ev[j].fprev===ev[k].fprev)eq++;}ev[k].rank=(lt+0.5*eq)/90;}
// per event: rPost=F.rr(T,T+3600); rPre=F.rr(T-3600,T); q=F.rr(T-8*3600,T-3600); rLate=F.rr(T+3600,T+7200)
// qRank: walk back over earlier events with non-null q until 90 are collected; (lt+0.5*eq)/90; null if fewer than 90
// window: 2022-01-01T00:00Z <= T <= 2026-10-31T16:00Z; trades: rank!=null && fprev>0.0001 && rank>=0.9
// net = rPost - 0.001; bootstrap: F.mboot / F.mbootDiff grouped by UTC month 'YYYY-MM' of T
// minute check: open of the 1m candle at T+120 (entry) and T+3720 (exit); net = exit/entry - 1 - 0.001
