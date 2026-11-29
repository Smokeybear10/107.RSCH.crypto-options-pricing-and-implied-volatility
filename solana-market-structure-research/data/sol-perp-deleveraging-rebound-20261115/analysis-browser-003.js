// analysis-browser-003.js — protocol 003 browser steps (download, checksum verification, export, minute candles).
// Ran in the built-in browser pane on Thomas's Mac (tab origin https://kalshi.com), public cross-origin GETs only,
// 2026-11-15 ~02:58-03:13Z. No analysis of outcomes happened in the browser; all statistics are in analysis_003.py.
// Section A: helpers and the resumable download job as defined (OI.start is copied verbatim from the page via toString()).
// Section B: export and minute-candle steps, transcribed from the console snippets that ran.

// ---- Section A ----
// window.__oi = OI; OI.base = 'https://data.binance.vision/data/futures/um/daily/metrics/SOLUSDT/SOLUSDT-metrics-';
// OI.days = every UTC date 2021-12-01 .. 2026-10-31 (1,796 days)
// OI.sha = sha256 hex of a string (UTF-8) or ArrayBuffer; OI.openDB/put/keys = IndexedDB 'oi_research_20261115', store 'days' (keyPath d)
// F.shaBuf = sha256 hex of an ArrayBuffer; F.unzip1 = single-member zip reader (see lead-2 analysis-browser-002.js, verbatim there)
// OI.start (download job)
async()=>{if(OI.job&&OI.job.running)return 'already running';const db=await OI.openDB();OI.db=db;const have=new Set(await OI.keys(db));const todo=OI.days.filter(d=>!have.has(d));OI.job={running:true,t0:Date.now(),todo:todo.length,done:0,missing:0,errors:[],haveAtStart:have.size};let idx=0;
 const one=async(d)=>{for(let a=0;a<4;a++){try{const zr=await fetch(OI.base+d+'.zip',{cache:'no-store'});if(zr.status===404){await OI.put(db,{d,status:404,fetchedAt:new Date().toISOString()});OI.job.missing++;return;}if(!zr.ok)throw new Error('zip '+zr.status);const buf=await zr.arrayBuffer();const lm=zr.headers.get('last-modified');const cr=await fetch(OI.base+d+'.zip.CHECKSUM',{cache:'no-store'});if(!cr.ok)throw new Error('ck '+cr.status);const ck=await cr.text();const sh=await F.shaBuf(buf);const ckOk=ck.trim().split(/\s+/)[0]===sh;const z=await F.unzip1(buf);const csvSha=await OI.sha(z.text);const L=z.text.split('\n').filter(x=>x);await OI.put(db,{d,status:200,zip:buf,zipBytes:buf.byteLength,zipSha:sh,ck,ckOk,lastModified:lm,csvName:z.name,csvSha,csvLen:z.text.length,rows:L.length-1,first:(L[1]||'').slice(0,19),last:(L[L.length-1]||'').slice(0,19),fetchedAt:new Date().toISOString()});OI.job.done++;return;}catch(e){if(a===3){OI.job.errors.push(d+': '+e.message);return;}await new Promise(r=>setTimeout(r,1500*(a+1)));}}};
 const worker=async()=>{while(idx<todo.length){const d=todo[idx++];await one(d);}};
 Promise.all([1,2,3,4,5,6].map(worker)).then(()=>{OI.job.running=false;OI.job.finished=Date.now();});return 'started '+todo.length+' of '+OI.days.length;}

// ---- Section B (transcribed) ----
// Export: read all IndexedDB records sorted by date; manifest = records without zip bytes, each with its byte offset;
// blob = uint32LE(manifest length) + uint32LE(total zip bytes) + manifest JSON (UTF-8) + concatenated zip bytes;
// blob sha256 02ed2d3cb12546cc523a0be238081ca91b7475ff3d04ededed60aa9c944b4481, 21,154,732 bytes;
// encoded 14 bits per character (U+4E00 + value, big-endian bit order) in 437,500-byte slices -> 49 chunks of 250,000 chars,
// each returned with header "OICHUNK i n bytes sha256(chunk text)" and reassembled/verified in Python (assemble step).
// Minute candles (descriptive check): for each of the 157 trades, GET
//   https://api.exchange.coinbase.com/products/SOL-USD/candles?granularity=60&start=<t>&end=<t+60s>
// for t = h+15min (entry) and t = h+12h15min (exit); keep the candle whose start equals t; record sha256 of each response.
