import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "npm:@supabase/supabase-js@2";

const cors = {
  "Access-Control-Allow-Origin": "https://gameclubir.github.io",
  "Vary": "Origin",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type, x-supabase-api-version",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { ...cors, "Content-Type": "application/json" } });
const SOURCES = [
  { name: "RozeGame", host: "rozegame.ir" },
  { name: "Tehran PC Service", host: "tehranpcservice.ir" },
  { name: "YasDL", host: "yasdl.com" },
  { name: "Par30Game", host: "par30game.ir" },
  { name: "VGDL", host: "vgdl.ir" },
];
const UA = "GAME-CLUB-MetadataBot/2.0 (+https://gameclubir.github.io)";
const timeout = () => AbortSignal.timeout(9000);

function plain(v: unknown): string {
  return String(v ?? "").replace(/<script[\s\S]*?<\/script>/gi, " ")
    .replace(/<style[\s\S]*?<\/style>/gi, " ").replace(/<[^>]*>/g, " ")
    .replace(/&nbsp;/gi, " ").replace(/&amp;/gi, "&").replace(/&quot;/gi, '"')
    .replace(/&#39;/gi, "'").replace(/&lt;/gi, "<").replace(/&gt;/gi, ">")
    .replace(/&#(\d+);/g, (_m, n) => String.fromCodePoint(Number(n)))
    .replace(/&#x([0-9a-f]+);/gi, (_m, n) => String.fromCodePoint(parseInt(n, 16)))
    .replace(/\s+/g, " ").trim();
}
function norm(v: unknown): string {
  let s = plain(v).toLowerCase().normalize("NFKC");
  // Common game-title aliases and Roman-numeral variants.
  s = s.replace(/\bdark\s+souls\s+ii\b/g, "dark souls 2")
    .replace(/\bcod\b/g, "call of duty")
    .replace(/\bmw\b/g, "modern warfare")
    .replace(/\bii\b/g, "2");
  return s.replace(/[^a-z0-9\u0600-\u06ff]+/g, " ").trim().replace(/\s+/g, " ");
}
function score(a: unknown, b: unknown): number {
  const x = norm(a), y = norm(b);
  if (!x || !y) return 0;
  if (x === y) return 1;
  if (x.includes(y) || y.includes(x)) return Math.min(x.length, y.length) / Math.max(x.length, y.length) * .96;
  const xs = new Set(x.split(" ")), ys = new Set(y.split(" "));
  return 2 * [...xs].filter(t => ys.has(t)).length / (xs.size + ys.size);
}
function getAttr(tag: string, key: string): string {
  const attrs = [...tag.matchAll(/([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/g)];
  const found = attrs.find(m => m[1].toLowerCase() === key.toLowerCase());
  return found ? String(found[2] ?? found[3] ?? "").replace(/&amp;/g, "&").replace(/&quot;/g, '"') : "";
}
function meta(html: string, key: string): string {
  for (const tag of html.match(/<meta\b[^>]*>/gi) ?? []) {
    if ((getAttr(tag, "property") || getAttr(tag, "name")).toLowerCase() === key.toLowerCase()) return getAttr(tag, "content");
  }
  return "";
}
function safeUrl(raw: string, base: string): string | null {
  try {
    const u = new URL(raw, base);
    return u.protocol === "https:" && !u.username && !u.password ? u.toString() : null;
  } catch { return null; }
}
function robotsAllows(body: string, path: string): boolean {
  const lines = body.split(/\r?\n/).map(x => x.split("#")[0].trim()).filter(Boolean);
  let agents: string[] = [], rules: string[] = [], groups: {a:string[];r:string[]}[] = [];
  for (const line of lines) {
    const i = line.indexOf(":"); if (i < 0) continue;
    const k = line.slice(0,i).trim().toLowerCase(), v = line.slice(i+1).trim();
    if (k === "user-agent") {
      if (rules.length) { groups.push({a:agents,r:rules}); agents=[]; rules=[]; }
      agents.push(v.toLowerCase());
    } else if (k === "disallow" && v) rules.push(v);
  }
  if (agents.length) groups.push({a:agents,r:rules});
  return !groups.filter(g => g.a.includes("*") || g.a.some(a => a.includes("game-club")))
    .some(g => g.r.some(rule => path.startsWith(rule.split("*")[0])));
}
type DownloadPart = { url:string; label:string; part:number|null };
type Partner = { name:string; url:string; title:string; description:string|null; cover:string|null; downloads:DownloadPart[] };
function extractDownloadParts(html:string, pageUrl:string):DownloadPart[] {
  const found = new Map<string,DownloadPart>();
  const allowedRoots = SOURCES.map(x=>x.host);
  for (const m of html.matchAll(/<a\b([^>]*)>([\s\S]*?)<\/a>/gi)) {
    const raw = getAttr(m[1],"href"); if (!raw) continue;
    const link = safeUrl(raw,pageUrl); if (!link) continue;
    let u:URL; try { u=new URL(link); } catch { continue; }
    const host=u.hostname.toLowerCase();
    if (!allowedRoots.some(root=>host===root||host.endsWith("."+root))) continue;
    const file=(u.pathname.split("/").pop()??"");
    if (!/\.(?:rar|7z|zip|001|part\d+\.rar)$/i.test(file)) continue;
    const match=file.match(/(?:\.part(\d+)\.rar|\.([0-9]{3})|\.([0-9]+))$/i);
    const part=match?Number(match[1]??match[2]??match[3]):null;
    const label=part!==null?("پارت "+part):("فایل "+(found.size+1));
    found.set(link,{url:link,label,part});
  }
  return [...found.values()].sort((a,b)=>(a.part??999999)-(b.part??999999));
}
async function partnerLookup(s: typeof SOURCES[number], game: string): Promise<Partner|null> {
  const base = "https://" + s.host, headers = {"User-Agent":UA,"Accept":"text/html,application/json"};
  let robots = "";
  try {
    const rr = await fetch(base+"/robots.txt",{headers,signal:AbortSignal.timeout(5000)});
    if ([401,403,429].includes(rr.status)) return null;
    if (rr.ok) robots = await rr.text();
  } catch { return null; }
  let candidate: {title:string;url:string}|null = null;
  const apiPath = "/wp-json/wp/v2/search";
  if (!robots || robotsAllows(robots,apiPath)) {
    try {
      const u = new URL(base+apiPath); u.searchParams.set("search",game); u.searchParams.set("per_page","8");
      const r = await fetch(u,{headers:{...headers,"Accept":"application/json"},signal:timeout()});
      if (r.ok) {
        const rows = await r.json();
        if (Array.isArray(rows)) {
          const ranked = rows.map((x:any)=>({title:plain(x.title),url:safeUrl(String(x.url??""),base)}))
            .filter((x:any)=>x.url).map((x:any)=>({...x,rank:score(game,x.title)}))
            .sort((a:any,b:any)=>b.rank-a.rank);
          if (ranked[0]?.rank >= .72) candidate = ranked[0];
        }
      }
    } catch { /* use public HTML search fallback */ }
  }
  if (!candidate) {
    if (robots && !robotsAllows(robots,"/")) return null;
    try {
      const r = await fetch(base+"/?s="+encodeURIComponent(game),{headers,signal:timeout()});
      if (!r.ok) return null;
      const html = await r.text();
      const ranked = [...html.matchAll(/<a\b([^>]*)>([\s\S]*?)<\/a>/gi)]
        .map(m=>({url:safeUrl(getAttr(m[1],"href"),base),title:plain(m[2])}))
        .filter(x=>x.url).map(x=>({...x,rank:score(game,x.title)}))
        .filter(x=>x.rank>=.72).sort((a,b)=>b.rank-a.rank);
      if (ranked[0]) candidate = {title:ranked[0].title,url:ranked[0].url!};
    } catch { return null; }
  }
  if (!candidate) return null;
  try {
    const r = await fetch(candidate.url,{headers,signal:timeout()});
    if (!r.ok) return null;
    const html = await r.text();
    const title = meta(html,"og:title") || plain(html.match(/<title[^>]*>([\s\S]*?)<\/title>/i)?.[1] ?? candidate.title);
    if (score(game,title)<.65) return null;
    const description = meta(html,"og:description") || meta(html,"description");
    return {name:s.name,url:candidate.url,title:title.slice(0,180),
      description:description?plain(description).slice(0,2500):null,
      cover:safeUrl(meta(html,"og:image"),candidate.url),downloads:extractDownloadParts(html,candidate.url)};
  } catch { return null; }
}
async function steamLookup(game: string) {
  try {
    const u = new URL("https://store.steampowered.com/api/storesearch/");
    u.searchParams.set("term",game); u.searchParams.set("l","english"); u.searchParams.set("cc","US");
    const r = await fetch(u,{headers:{"User-Agent":UA},signal:timeout()}); if(!r.ok)return null;
    const data = await r.json(), items = Array.isArray(data.items)?data.items:[];
    const ranked = items.map((x:any)=>({...x,rank:score(game,x.name)})).sort((a:any,b:any)=>b.rank-a.rank);
    const match = ranked.find((x:any)=>x.id && x.rank>=.82); if(!match)return null;
    const durl = new URL("https://store.steampowered.com/api/appdetails");
    durl.searchParams.set("appids",String(match.id)); durl.searchParams.set("l","english");
    const dr = await fetch(durl,{headers:{"User-Agent":UA},signal:timeout()}); if(!dr.ok)return null;
    const payload = await dr.json(), item = payload[String(match.id)];
    if(!item?.success || !item.data)return null;
    const d=item.data, yr=String(d.release_date?.date??"").match(/\b(19|20)\d{2}\b/);
    const genres=Array.isArray(d.genres)?d.genres.map((x:any)=>plain(x.description)).filter(Boolean):[];
    const maps:[RegExp,string][]=[[/action|shooter/i,"action"],[/adventure/i,"adventure"],[/racing/i,"racing"],[/sports/i,"sports"],[/horror/i,"horror"],[/simulation/i,"simulation"],[/strategy/i,"strategy"],[/role.?playing|rpg/i,"rpg"]];
    return {url:"https://store.steampowered.com/app/"+match.id+"/",
      cover:safeUrl(String(d.header_image??match.tiny_image??""),"https://store.steampowered.com"),
      portraitCover:"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/"+match.id+"/library_600x900.jpg",
      description:plain(d.short_description??"").slice(0,2500)||null,
      developer:Array.isArray(d.developers)?plain(d.developers[0]):null,
      release_year:yr?Number(yr[0]):null,genre:genres.join(", ")||null,
      categories:[...new Set(maps.filter(([re])=>re.test(genres.join(" "))).map(([,v])=>v))]};
  } catch { return null; }
}

Deno.serve(async (req:Request)=>{
  if(req.method==="OPTIONS")return new Response("ok",{headers:cors});
  if(req.method!=="POST")return json({error:"method_not_allowed"},405);
  const url=Deno.env.get("SUPABASE_URL"),key=Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if(!url||!key)return json({error:"server_not_configured"},503);
  const token=(req.headers.get("Authorization")??"").replace(/^Bearer\s+/i,"");
  if(!token)return json({error:"unauthorized"},401);
  const db=createClient(url,key,{auth:{persistSession:false}});
  const {data:auth,error:authErr}=await db.auth.getUser(token);
  if(authErr||!auth.user)return json({error:"unauthorized"},401);
  const {data:admin,error:adminErr}=await db.from("admin_users").select("user_id").eq("user_id",auth.user.id).maybeSingle();
  if(adminErr||!admin)return json({error:"not_authorized"},403);
  const body=await req.json().catch(()=>null), jobId=String(body?.job_id??"");
  if(!/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(jobId))return json({error:"invalid_job_id"},400);
  const {data:job,error:jobErr}=await db.from("game_ai_jobs").select("*").eq("id",jobId).maybeSingle();
  if(jobErr||!job)return json({error:"job_not_found"},404);
  const now=new Date(), updated=Date.parse(job.updated_at??job.created_at);
  if(job.status==="processing"&&Number.isFinite(updated)&&now.getTime()-updated<5*60*1000)return json({error:"job_already_processing"},409);
  const {data:claimed,error:claimErr}=await db.from("game_ai_jobs").update({status:"processing",error_message:null,updated_at:now.toISOString()}).eq("id",jobId).select("id").maybeSingle();
  if(claimErr||!claimed)return json({error:"job_claim_failed"},409);
  try{
    const game=plain(job.game_name).slice(0,120); if(!game)throw new Error("نام بازی معتبر نیست.");
    const results=await Promise.allSettled(SOURCES.map(s=>partnerLookup(s,game)));
    const partners=results.flatMap(x=>x.status==="fulfilled"&&x.value?[x.value]:[]);
    const steam=await steamLookup(game);
    if(!partners.length&&!steam)throw new Error("در منابع عمومی پنج سایت و فروشگاه رسمی Steam نتیجه منطبق پیدا نشد؛ چیزی منتشر نشد.");
    const best=(partners.find(p=>p.downloads.length)||partners[0]||null), title=game;
    const description=steam?.description||best?.description||null, cover=steam?.portraitCover||best?.cover||steam?.cover||null;
    const downloadParts=partners.flatMap(p=>p.downloads).filter((x,i,a)=>a.findIndex(y=>y.url===x.url)===i);
    const downloadUrl=downloadParts[0]?.url??null;
    const patch:Record<string,unknown>={developer:steam?.developer??undefined,release_year:steam?.release_year??undefined,
      genre:steam?.genre??undefined,categories:steam?.categories?.length?steam.categories:undefined,
      description:description??undefined,cover_url:cover??undefined,official_store_url:steam?.url??undefined,
      download_url:downloadUrl??undefined,download_parts:downloadParts.length?downloadParts.map(x=>({url:x.url,label:x.label})):undefined,platforms:["PC"]};
    const {data:existing,error:findErr}=await db.from("games").select("id,title,developer,release_year,genre,categories,description,cover_url,official_store_url,platforms").ilike("title",title).limit(1).maybeSingle();
    if(findErr)throw new Error("بررسی بازی تکراری ناموفق بود: "+findErr.message);
    let gameId:string, wasUpdated=false;
    if(existing){
      const safe:Record<string,unknown>={};
      for(const [k,v] of Object.entries(patch)){if(v===undefined)continue;const old=(existing as Record<string,unknown>)[k];
        if(old==null||(Array.isArray(old)&&old.length===0)||(typeof old==="string"&&!old.trim()))safe[k]=v;}
      const {error}=await db.from("games").update(safe).eq("id",existing.id);
      if(error)throw new Error("تکمیل اطلاعات بازی ناموفق بود: "+error.message);
      gameId=existing.id;wasUpdated=true;
    }else{
      const row={title,developer:steam?.developer??null,release_year:steam?.release_year??null,genre:steam?.genre??null,
        categories:steam?.categories??[],description,platforms:["PC"],cover_url:cover,gallery:[],
        official_store_url:steam?.url??null,download_url:downloadUrl,download_parts:downloadParts.map(x=>({url:x.url,label:x.label})),download_password:null,
        min_specs:null,rec_specs:null,is_active:true,is_featured:false,is_popular:false};
      const {data:inserted,error}=await db.from("games").insert(row).select("id").single();
      if(error)throw new Error("ثبت بازی در دیتابیس ناموفق بود: "+error.message);
      gameId=inserted.id;
    }
    const result={game_id:gameId,title,updated:wasUpdated,source_count:partners.length+(steam?1:0),
      partner_sources:partners.map(p=>({name:p.name,url:p.url,title:p.title})),
      official_store:steam?{name:"Steam",url:steam.url}:null,
      cover_status:cover?"found":"missing",metadata_status:description||steam?.developer||steam?.release_year?"partial_or_complete":"limited",
      download_status:downloadParts.length?"collected":"not_found",download_count:downloadParts.length,download_note:downloadParts.length?"لینک‌های مستقیم فایل از صفحه منبع پیدا و مرتب شدند.":"در صفحه منبع لینک مستقیم فایل پیدا نشد.",
      source_note:partners.length?"منابع عمومی بررسی شدند؛ منابع ناموفق نادیده گرفته شدند.":"اطلاعات از فروشگاه رسمی Steam دریافت شد."};
    const {error:updateErr}=await db.from("game_ai_jobs").update({status:"published",result,source_page_url:best?.url??steam?.url??null,error_message:null,updated_at:new Date().toISOString()}).eq("id",jobId);
    if(updateErr)throw new Error("اطلاعات بازی ذخیره شد اما وضعیت پردازش بروزرسانی نشد: "+updateErr.message);
    if(job.request_id)await db.from("game_requests").update({status:"done",approved_at:new Date().toISOString()}).eq("id",job.request_id);
    return json({ok:true,result});
  }catch(e){
    const message=e instanceof Error?e.message:"processing_failed";
    await db.from("game_ai_jobs").update({status:"failed",error_message:message.slice(0,1000),updated_at:new Date().toISOString()}).eq("id",jobId);
    return json({ok:false,error:message});
  }
});
