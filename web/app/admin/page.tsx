"use client"
import {useEffect,useState,useRef} from "react"
import {LayoutDashboard,Users,TicketPercent,Wallet,AudioLines,History,Settings,LogOut,RefreshCw,Download,ArrowLeft,ShieldCheck,Sun,Moon,Check,Search,X} from "lucide-react"
import {num,en,fa,states} from "../common"
import "./panel.css"

const sections=[
 ["overview","نمای کلی",LayoutDashboard],["users","کاربران",Users],["offers","تخفیف‌ها",TicketPercent],
 ["sales","فروش",Wallet],["jobs","پردازش‌ها",AudioLines],["plans","تعرفه‌ها",Settings],["logs","رویدادها",History]
] as const
const labels:Record<string,string>={extra:"شارژ تکمیلی",owner:"مدیر",viewer:"گزارش‌خوان",user:"کاربر",all:"همهٔ طرح‌ها",basic:"پایه",pro:"حرفه‌ای",org:"سازمانی",free:"رایگان",blocked:"تعلیق",active:"فعال",...states}
const filters:Record<string,string[]>={users:["active","blocked","basic","pro","org"],jobs:Object.keys(states),sales:["basic","pro","org"],logs:["owner","viewer","user"]}
const titles:Record<string,string[]>={users:["شماره","اشتراک","تا تاریخ","دقیقه مانده","فایل","خرید آزمایشی","آخرین ورود","وضعیت"],sales:["زمان","شماره","طرح","قیمت اصلی","تخفیف","پرداخت آزمایشی","شناسه"],offers:["عنوان","مخاطب","طرح","تخفیف","از","تا","مصرف / سقف","سهم هر نفر","تخفیف مصرف‌شده","وضعیت"],jobs:["زمان","کاربر","مدل","وضعیت","مدت (دقیقه)","نتیجه","شناسه"],logs:["زمان","عامل","رویداد","شماره","جزئیات"]}
const stamp=(t:number,short=false)=>t?new Date(t*1000).toLocaleString("fa-IR",{timeZone:"Asia/Tehran",dateStyle:"short",...(!short?{timeStyle:"short" as const}:{})}):"—"
const money=(n:number)=>num(n)+" تومان"
const minute=(n:number)=>num(Math.round(n/600)/100)
const cmd="docker compose exec api python admin.py"
type Item=Record<string,any>
type Data={items:Item[],days:{day:number,n:number,net:number,discount:number}[],role:string,today:number,start:number,now:number,stats:Record<string,number>,plans:Record<string,[string,number,number]>,more:boolean}
async function request(path:string,body?:object){
 const res=await fetch("/api/admin/"+path,{cache:"no-store",...(body?{method:"POST",headers:{"X-Nevis":"1","Content-Type":"application/json"},body:JSON.stringify(body)}:{})})
 if(res.status===401)throw Error("auth")
 const data=await res.json().catch(()=>({}))
 if(!res.ok)throw Error(typeof data.detail==="string"?data.detail:"مقادیر فرم یا اتصال را بررسی کنید.")
 return data
}
function csv(rows:string[][]){
 const contents=rows.map(row=>row.map(cell=>'"'+String(cell).replace(/^[\s]*[=+@-]/,"'$&").replace(/"/g,'""')+'"').join(",")).join("\r\n")
 const a=document.createElement("a")
 a.href=URL.createObjectURL(new Blob(["\ufeff"+contents],{type:"text/csv;charset=utf-8"}))
 a.download="navanegar.csv";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
export default function Admin(){
 const [tab,T]=useState("overview"),[data,D]=useState<Data>(),[login,L]=useState(false),[busy,B]=useState(false)
 const [q,Q]=useState(""),[status,S]=useState(""),[offset,O]=useState(0),[days,Y]=useState(30)
 const [error,E]=useState(""),[msg,M]=useState(""),[picked,P]=useState<Record<string,string>>({})
 const [role,R]=useState("owner"),[dark,H]=useState(false),[personal,A]=useState(false)
 const [modal,F]=useState<Item>(),dialog=useRef<HTMLDialogElement>(null),seq=useRef(0)
 const page=tab==="overview"?"sales":tab==="plans"?"logs":tab
 const owner=data?.role==="owner",count=Object.keys(picked).length
 const args=new URLSearchParams({page,days:String(days),offset:String(offset),q:en(q),status})
 function fail(e:unknown){
  if(e instanceof Error&&e.message==="auth"){L(true);D(undefined);F(undefined);P({});Q("");M("");T("overview");O(0);S("");return}
  E(e instanceof Error&&e.message!=="Failed to fetch"?e.message:"ارتباط قطع شد. دوباره تلاش کنید.")
 }
 async function load(){
  const n=++seq.current
  try{const d=await request("data?"+args);if(n===seq.current){D(d);E("");L(false)}}catch(e){if(n===seq.current)fail(e)}
 }
 useEffect(()=>{if(login)return;const id=setTimeout(load,220);return()=>{clearTimeout(id);seq.current++}},[tab,days,offset,status,q,login])
 useEffect(()=>{if(!login&&!modal){const t=setInterval(load,30000);return()=>clearInterval(t)}},[tab,days,offset,status,q,login,modal])
 useEffect(()=>{if(modal)dialog.current?.showModal();else dialog.current?.close()},[modal])
 function change(t:string){if(t!==tab)D(undefined);T(t);S("");Q("");O(0);M("");E("");F(undefined)}
 async function submit(path:string,body:object,success:string){
  if(busy)return
  B(true);E("");M("")
  try{
   await request(path,body)
   if(path==="logout"){fail(Error("auth"));return}
   if(path==="login"){L(false);await load();return}
   if(path==="offers"){P({});if(tab!=="offers"||q||offset){change("offers");M(success);return}}
   F(undefined);M(success);await load()
  }catch(e){fail(e)}finally{B(false)}
 }
 const stats=data?.stats,series=data?.days||[]
 const net=series.reduce((a,b)=>a+b.net,0),saved=series.reduce((a,b)=>a+b.discount,0),sales=series.reduce((a,b)=>a+b.n,0)
 const peak=Math.max(1,...series.map(v=>v.net))
 const textRow=(i:Item):string[]=>{
  if(tab==="users")return [fa(i.phone),labels[i.plan],i.expires<=data!.now?"پایان دوره":stamp(i.expires,true),minute(i.left_ms),num(i.files),money(i.total),stamp(i.last_seen),i.blocked?"تعلیق":"فعال"]
  if(page==="sales")return [stamp(i.created),fa(i.phone),labels[i.plan],money(i.original),i.title?i.title+" · "+money(i.original-i.amount):"—",money(i.amount),i.id]
  if(tab==="jobs")return [stamp(i.created),fa(i.phone),i.lang==="fa"?"فارسی":"ترکیبی",states[i.state],minute(i.duration||0),i.error||num(i.progress)+"٪",i.id]
  if(tab==="offers")return [i.title,i.personal?fa(i.phones||"—"):"همه",labels[i.plan],i.kind==="percent"?num(i.value)+"٪":money(i.value),stamp(i.starts),stamp(i.ends),num(i.used)+" / "+(i.cap?num(i.cap):"∞"),i.per_user?num(i.per_user):"∞",money(i.saved),!i.enabled?"متوقف":i.ends<=data!.now?"پایان‌یافته":i.starts>data!.now?"آینده":i.cap&&i.used>=i.cap?"تکمیل":"فعال"]
  return [stamp(i.ts),labels[i.actor],i.action,i.phone?fa(i.phone):"—",i.info||"—"]
 }
 const [action,J]=useState("minutes")
 function offer(targeted:boolean){A(targeted);F({type:"offer"});E("")}
 const [kind,K]=useState("percent")
 function saveForm(e:React.FormEvent<HTMLFormElement>){
  e.preventDefault()
  const form=new FormData(e.currentTarget),v=(k:string)=>String(form.get(k)||""),n=(k:string)=>Number(en(v(k)))
  if(login)return submit("login",{role,password:v("password"),code:v("code").trim().toLowerCase()},"")
  if(modal?.type==="offer"){
   const starts=v("start")?Math.floor(Date.parse(v("start")+":00+03:30")/1000):Math.floor(Date.now()/1000)
   if(personal&&!count){E("اول در بخش کاربران، افراد را انتخاب کنید.");return}
   return submit("offers",{title:v("title"),personal,users:personal?Object.keys(picked):[],kind,value:n("value"),starts,ends:starts+n("length")*86400,cap:n("cap"),per_user:n("limit"),plan:v("plan")},"تخفیف ثبت شد.")
  }
  if(modal?.type==="plan")return submit("plans/"+modal.id,{price:n("price"),minutes:n("minutes")},"تعرفه تغییر کرد.")
  if(modal?.type==="toggle")return submit("offers/"+modal.id,{enabled:!modal.enabled},"وضعیت تخفیف تغییر کرد.")
  return submit("users/"+modal?.id,{action,value:action==="plan"?v("plan"):n(action==="days"?"daysAmount":"value")},"تغییر حساب ثبت شد.")
 }
 const options=["basic","pro","org"].map(p=><option key={p} value={p}>{labels[p]}</option>)
 const warning=error&&<div role="alert">{error}</div>
 const numField=(name:string,label:string,start:number,min:number,max:number)=><label key={name}>{label}<input required type="number" step={1} name={name} defaultValue={start} min={min} max={max}/></label>
 return <div className={"theme office "+(dark?"dark":"")}>
 {login?<main className="gate"><form className="card" onSubmit={saveForm}>
 <ShieldCheck/><h1>مدیریت نوانگار</h1><p>ورود مدیر از حساب کاربران جداست.</p>
 <label>سطح دسترسی<select value={role} onChange={e=>R(e.target.value)}><option value="owner">مدیر</option><option value="viewer">گزارش‌خوان</option></select></label>
 <label>رمز مدیریت<input type="password" dir="ltr" name="password" required minLength={12} maxLength={128} autoComplete="current-password"/></label>
 <label>کد یک‌بارمصرف ترمینال<input dir="ltr" name="code" autoComplete="one-time-code" required maxLength={16} pattern="[0-9a-fA-F]{16}"/></label>
 <p>در اولین ورود یک رمز حداقل ۱۲ نویسه‌ای انتخاب کنید. برای هر ورود دستور زیر را در ترمینال پروژه اجرا کنید. کد دو دقیقه اعتبار دارد.</p>
 <code dir="ltr">{cmd}{role==="viewer"?" viewer":""}</code>
 {warning}<button disabled={busy} className="primary">ورود به مدیریت<ArrowLeft/></button><a href="/">بازگشت به سایت</a>
 </form></main>:!data?<main className="gate">{error?<><p>{error}</p><button onClick={load}>تلاش مجدد</button></>:"در حال بررسی دسترسی…"}</main>:
 <div className="desk">
 <aside><div className="wordmark"><AudioLines/>نوانگار</div>
 <div className="rail">{sections.map(([key,name,Icon])=><button key={key} aria-current={tab===key?"page":undefined} onClick={()=>change(key)}><Icon/>{name}</button>)}</div>
 <div className="sideEnd"><a href="/">بازگشت به سایت <ArrowLeft/></a><button onClick={()=>submit("logout",{},"")}><LogOut/>خروج امن</button></div></aside>
 <main className="content">
 <div className="row wrap"><div><small>مدیریت / {labels[data.role]}</small><h1>{sections.find(s=>s[0]===tab)?.[1]}</h1></div>
 <div className="bar"><button aria-label="تغییر پوسته" onClick={()=>H(!dark)}>{dark?<Sun/>:<Moon/>}</button><button aria-label="تازه‌سازی" onClick={load}><RefreshCw/></button>
 {!["users","offers","plans"].includes(tab)&&<select aria-label="بازه گزارش" value={days} onChange={e=>{Y(+e.target.value);O(0)}}>{[1,7,30,90,365].map(n=><option key={n} value={n}>{n===1?"امروز":num(n)+" روز اخیر"}</option>)}</select>}
 </div></div>
 <div className="row wrap hint"><span>آخرین دریافت {stamp(data.now)} · تهران</span><span className="badge">پرداخت آزمایشی</span></div>
 {!modal&&warning}{msg&&<p role="status"><Check/>{msg}</p>}
 {tab==="overview"&&stats&&<>
 <div className="tiles">{[
 ["درآمد واقعی","—","درگاه فعال نیست"],["فروش آزمایشی",money(net),num(sales)+" خرید در بازه"],["کل کاربران",num(stats.users),num(stats.paid)+" اشتراک غیررایگان"],["زمان تبدیل",minute(stats.duration)+" دقیقه",num(stats.ready)+" فایل موفق در بازه"]
 ].map(([label,val,desc])=><div className="card" key={label}><small>{label}</small><strong>{val}</strong><small>{desc}</small></div>)}</div>
 <div className="split"><div className="card"><h3>فروش روزانهٔ آزمایشی</h3><small>جمع قبل از تخفیف {money(net+saved)} · تخفیف {money(saved)}</small>
 {sales?<><div className="chart" dir="ltr">{Array.from({length:days},(_,k)=>{
 const day=data.today-days+1+k,v=series.find(x=>x.day===day)
 return <div key={day} title={stamp(day*86400,true)+" · "+money(v?.net||0)} style={{height:Math.max(1,(v?.net||0)*100/peak)+"%"}}/>
 })}</div><div className="row"><small>امروز</small><small>{stamp(data.start,true)}</small></div></>:<p className="empty">هنوز خریدی در این بازه ثبت نشده است.</p>}</div>
 <div className="card"><h3>وضعیت سامانه</h3>{[["فایل در صف یا پردازش",stats.pending],["ناموفق در بازه",stats.failed],["حساب معلق",stats.blocked],["کاربر با نشست معتبر",stats.online],["فضای آزاد دیسک (گیگابایت)",stats.free_gb]].map(([k,v])=><div className="row metric" key={k}>{k}<b>{num(+v)}</b></div>)}</div></div>
 <div className="row"><h3>آخرین خریدها</h3><button onClick={()=>change("sales")}>همهٔ خریدها <ArrowLeft/></button></div>
 </>}
 {tab==="sales"&&<div className="card row wrap"><strong>فروش آزمایشی بازه {money(net)}</strong><span>تخفیف {money(saved)}</span><small>درآمد واقعی قابل محاسبه نیست.</small></div>}
 {tab==="plans"?<div className="tiles">{Object.entries(data.plans).map(([id,[name,minutes,price]])=><div className="card" key={id}><h3>{name}</h3><strong>{money(price)}</strong><p>{num(minutes)} دقیقه در ۳۰ روز</p>{owner&&price>0&&<button className="outline" onClick={()=>F({id,name,minutes,price,type:"plan"})}>ویرایش تعرفه</button>}</div>)}</div>:<>
 {tab!=="overview"&&<div className="bar filters">
 <label><Search/><input placeholder={tab==="offers"?"عنوان یا شماره":"شماره یا شناسه"} value={q} aria-label="جست‌وجو" onChange={e=>{Q(e.target.value);O(0)}}/></label>
 {filters[tab]&&<select value={status} aria-label="فیلتر" onChange={e=>{S(e.target.value);O(0)}}><option value="">همه</option>{filters[tab].map(k=><option key={k} value={k}>{labels[k]}</option>)}</select>}
 {owner&&tab==="offers"&&<button className="primary" onClick={()=>offer(false)}>تخفیف جدید</button>}
 {owner&&tab==="users"&&count>0&&<><button className="primary" onClick={()=>offer(true)}>تخفیف برای {num(count)} نفر</button><button onClick={()=>P({})}>لغو انتخاب</button></>}
 <button disabled={!data.items.length} onClick={()=>csv([titles[page],...data.items.map(textRow)])}><Download/>خروجی این صفحه</button></div>}
 {tab==="users"&&owner&&<p>برای تخفیف شخصی یا گروهی، یک یا چند کاربر را انتخاب کنید.</p>}
 {tab==="offers"&&<p>بیشترین تخفیف معتبر خودکار اعمال می‌شود. تخفیف‌ها با هم جمع نمی‌شوند. برای انتخاب افراد به بخش کاربران بروید.</p>}
 {tab==="jobs"&&<p>متن، صدا و نام فایل در این گزارش نمایش داده نمی‌شود.</p>}
 <div className="sheet" tabIndex={0}><table><thead><tr>{owner&&tab==="users"&&<th>انتخاب</th>}{titles[page].map(k=><th key={k}>{k}</th>)}{owner&&["users","offers"].includes(tab)&&<th>مدیریت</th>}</tr></thead>
 <tbody>{data.items.slice(0,tab==="overview"?5:50).map(i=><tr key={i.id||i.seq}>
 {owner&&tab==="users"&&<td><input aria-label={"انتخاب "+i.phone} type="checkbox" checked={!!picked[i.id]} onChange={e=>{const copy={...picked};if(e.target.checked)copy[i.id]=i.phone;else delete copy[i.id];P(copy)}}/></td>}
 {textRow(i).map((v,k)=><td key={k}><bdi>{v}</bdi></td>)}
 {owner&&tab==="users"&&<td><button onClick={()=>{J("minutes");F({...i,type:"user"})}}>مدیریت</button></td>}
 {owner&&tab==="offers"&&<td><button onClick={()=>F({...i,type:"toggle"})}>{i.enabled?"توقف":"فعال‌سازی"}</button></td>}
 </tr>)}</tbody></table>{!data.items.length&&<p className="empty">موردی پیدا نشد.</p>}</div>
 {tab!=="overview"&&<div className="row pager"><button disabled={!offset} onClick={()=>O(offset-50)}>قبلی</button><small>صفحهٔ {num(1+offset/50)}</small><button disabled={!data.more} onClick={()=>O(offset+50)}>بعدی</button></div>}
 </>}
 </main>
 <dialog ref={dialog} onCancel={()=>{F(undefined);E("")}}>{modal&&<form key={modal.type} onSubmit={saveForm}><div className="row"><h3>{modal.type==="offer"?"ساخت تخفیف":modal.type==="plan"?modal.name:modal.type==="user"?fa(modal.phone):modal.title}</h3><button type="button" aria-label="بستن" onClick={()=>{F(undefined);E("")}}><X/></button></div>
 {modal.type==="offer"?<>
 <label>عنوان قابل نمایش به خریدار<input name="title" required maxLength={60}/></label>
 <label>مخاطبان<select value={personal?"some":"all"} onChange={e=>A(e.target.value==="some")}><option value="all">همهٔ کاربران</option><option value="some">کاربران منتخب ({num(count)})</option></select></label>
 {personal&&<p>{count?Object.values(picked).map(fa).join("، "):"ابتدا در بخش کاربران افراد را انتخاب کنید."}</p>}
 <div className="pair"><label>طرح<select name="plan"><option value="all">تمام طرح‌های پولی</option>{options}</select></label>
 <label>نوع تخفیف<select value={kind} onChange={e=>K(e.target.value)}><option value="percent">درصدی</option><option value="fixed">مبلغ ثابت</option></select></label></div>
 <div className="pair">{numField("value",kind==="percent"?"درصد":"تومان",10,1,kind==="percent"?100:1e9)}{numField("length","مدت (روز)",7,1,365)}</div>
 <label>شروع به وقت تهران (میلادی، خالی یعنی اکنون)<input name="start" type="datetime-local"/></label>
 <div className="pair">{numField("cap","سقف کل",0,0,1e7)}{numField("limit","سهم هر نفر",1,0,1e5)}</div><small>صفر یعنی بدون محدودیت مصرف.</small>
 </>:modal.type==="user"?<>
 <label>اقدام<select value={action} onChange={e=>J(e.target.value)}><option value="minutes">افزایش یا کاهش دقیقه</option><option value="days">تمدید اعتبار</option><option value="plan">جایگزینی اشتراک و اعتبار</option><option value="logout">خروج از همهٔ دستگاه‌ها</option><option value={modal.blocked?"unblock":"block"}>{modal.blocked?"رفع تعلیق":"تعلیق و خروج"}</option></select></label>
 {action==="minutes"?numField("value","تغییر دقیقه (منفی برای کاهش)",10,-100000,100000):action==="days"?numField("daysAmount","تعداد روز",7,1,365):action==="plan"?<label>طرح جدید<select name="plan"><option value="free">رایگان</option>{options}</select></label>:null}
 <p>این تغییر در رویدادهای مدیریت ثبت می‌شود.</p>
 </>:modal.type==="plan"?<>{numField("minutes","دقیقه",modal.minutes,1,100000)}{numField("price","قیمت به تومان",modal.price,1,1e9)}<p>این تغییر فقط روی خریدهای بعدی اثر دارد.</p></>:<p>{modal.enabled?"این تخفیف متوقف شود؟":"این تخفیف با تاریخ و محدودیت قبلی فعال شود؟"}</p>}
 {warning}<button className="primary" disabled={busy}>{busy?"در حال ثبت…":"تأیید و ثبت"}</button></form>}</dialog>
 </div>}</div>
}
