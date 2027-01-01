"use client"
import {useEffect,useState} from "react"
import {api,fa,num,go,date,states} from "./common"

type Part={id:string,state:string,offset:number,length:number,progress:number}
type Project={demo:boolean,purge_at:number|null,id:string,name:string,size:number,state:string,received:number,updated:number,
 total:number,cursor:number,target:number,left:number,cost:number,rate:number,short:number,rest:number,error:string,parts:Part[]}
const labels:Record<string,string>={upload:"ارسال ناتمام",pending:"در صف بررسی",scanning:"در حال اندازه‌گیری",quote:"بررسی هزینه",active:"در حال تبدیل",done:"آماده",invalid:"فایل نامعتبر",expired:"اصل فایل منقضی شد"}
const time=(n:number)=>{
 const s=Math.floor(n/1000)
 return fa([Math.floor(s/3600),Math.floor(s/60)%60,s%60].map(x=>String(x).padStart(2,"0")).join(":"))+(n%1000?"٫"+fa(String(n%1000).padStart(3,"0")):"")
}
export function Recent({items}:{items:Project[]}){
 return <>{items.map(p=><a className="row job" key={p.id} href={"#project/"+p.id}><div><bdi>{p.name}</bdi><small>{date(p.updated)} · {p.total?time(p.cursor)+" از "+time(p.total):num(Math.floor(p.received/p.size*100))+"٪"}</small></div><time>{p.error?"نیاز به بررسی":labels[p.state]}</time></a>)}</>
}
export async function upload(f:File,lang:string,progress:(n:number)=>void,resume?:Project){
 if(resume&&(f.size!==resume.size||f.name!==resume.name))throw Error("همان فایل قبلی را با نام و حجم یکسان انتخاب کنید.")
 const {id}=resume||await api("projects",{name:f.name,size:f.size,lang})
 let pos=resume?.received||0
 const path="/api/projects/"+id
 while(pos<f.size){
  const block=f.slice(pos,pos+4194304)
  const r=await fetch(path+"/chunk?offset="+pos,{method:"PUT",headers:{"X-Nevis":"1"},body:block}).catch(()=>null)
  if(r?.status===401)window.dispatchEvent(new Event("nav-expired"))
  if(!r?.ok)throw Error((await r?.json().catch(()=>null))?.detail||"ارسال متوقف شد. از داشبورد همان فایل را انتخاب کنید تا ادامه پیدا کند.")
  pos+=block.size
  progress(Math.floor(pos/f.size*100))
 }
 return id
}

export function ProjectView({id}:{id:string}){
 const [p,set]=useState<Project>(),[error,E]=useState(""),[busy,B]=useState(false),[percent,U]=useState(-1),[tick,T]=useState(0),[confirm,C]=useState(false)
 const path="projects/"+encodeURIComponent(id)
 useEffect(()=>{
  let live=true,t:ReturnType<typeof setTimeout>
  async function poll(){
   try{
    const x:Project=await api(path)
    if(!live)return
    set(x)
    if(["pending","scanning","active"].includes(x.state))t=setTimeout(poll,2300)
   }catch(e){if(live)E((e as Error).message)}
  }
  poll()
  return()=>{live=false;clearTimeout(t)}
 },[path,tick])
 async function act(fn:()=>Promise<void>){
  B(true);E("")
  try{await fn()}catch(e){E((e as Error).message)}
  finally{B(false);C(false);U(-1);T(n=>n+1)}
 }
 function start(full:boolean){
  if(p)void act(()=>api(path+"/start",{cursor:p.cursor,left:p.left,cost:full?p.cost:0,full}))
 }
 const current=p?.parts.find(a=>a.state!=="ready")
 const usable=p?Math.min(p.left,p.rest):0
 return <section><a href="#dashboard">بازگشت به داشبورد</a>
 {error&&<div role="alert">{error}<button onClick={()=>{E("");T(n=>n+1)}}>به‌روزرسانی</button></div>}
 {!p?!error&&"در حال دریافت…":<>
 <h1 className="break-all"><bdi>{p.name}</bdi></h1>
 <div className="card grid gap-4">
 {p.purge_at&&<p>پیش از {date(p.purge_at)} خروجی را بگیرید. متن و فایل‌های این پروژه در این تاریخ حذف می‌شوند.</p>}
 <h2 role="status">{labels[p.state]}</h2>
 {p.error&&<p role="alert">{p.error}</p>}
 {p.state==="upload"&&<>
 <progress max={100} value={percent>=0?percent:100*p.received/p.size}/>
 <label>برای ادامه، همان فایل قبلی را انتخاب کنید<input disabled={busy} type="file" onChange={e=>{
 const f=e.target.files?.[0];e.target.value=""
 if(f)void act(async()=>{await upload(f,"",U,p)})
 }}/></label>
 <button disabled={busy} onClick={()=>window.confirm("ارسال ناقص حذف شود؟")&&act(async()=>{await api(path+"/cancel",{});go("dashboard")})}>لغو ارسال</button></>}
 {["pending","scanning"].includes(p.state)&&<><progress/><p>مدت واقعی صدا پیش از محاسبهٔ هزینه بررسی می‌شود. برای فایل‌های طولانی می‌توانید بعداً از داشبورد برگردید. هنوز اعتباری مصرف نشده است.</p></>}
 {["invalid","expired"].includes(p.state)&&<a href="#upload">ارسال فایل جدید</a>}
 {!!p.total&&<div className="row wrap"><span>تبدیل‌شده از کل فایل</span><strong>{time(p.cursor)} از {time(p.total)}</strong></div>}
 {current&&<><progress max={p.target} value={p.cursor+current.length*current.progress/100}/><p>{states[current.state]} · بخش {num(p.parts.length)} · {fa(current.progress)}٪ · هدف {time(p.target)}</p><p>صفحه را می‌توانید ببندید. بخش‌های آماده در همین صفحه می‌مانند.</p></>}
 {p.state==="quote"&&<>
 <div className="row wrap"><span>اعتبار شما</span><strong>{time(p.left)}</strong></div>
 <div className="row wrap"><span>قابل تبدیل با اعتبار فعلی</span><strong>{time(usable)} · ۰ تومان</strong></div>
 <p>شروع از {time(p.cursor)} · تقسیم خودکار به بخش‌های حداکثر ۳۰ دقیقه‌ای. اعتبار هر بخش بعد از موفقیت کسر می‌شود.</p>
 {p.short>0?<><p role="status">{p.left?"اعتبار برای کل فایل کافی نیست.":"اعتبار شما تمام شده است."} کسری {time(p.short)} است. با انتخاب تبدیل محدود، بعداً می‌توانید از محل توقف ادامه دهید.</p>
 {!p.demo?<><small>شارژ آنلاین هنوز فعال نیست.</small>{usable>0&&<button disabled={busy} className="primary" onClick={()=>start(false)}>تبدیل تا {time(p.cursor+usable)} · ۰ تومان</button>}</>:<>
 <div className="row wrap"><span>هزینهٔ تکمیل کل فایل</span><strong>{num(p.cost)} تومان</strong></div>
 <small>شارژ تکمیلی آزمایشی بر اساس هر دقیقه {num(p.rate)} تومان، متناسب با زمان دقیق و با گرد کردن مبلغ به بالا. تخفیف اشتراک شامل این شارژ نمی‌شود.</small>
 {confirm?<><p>با تأیید، اعتبار کسری اضافه و تبدیل کامل شروع می‌شود. پول واقعی برداشت نمی‌شود.</p><button disabled={busy} className="primary" onClick={()=>start(true)}>تأیید پرداخت آزمایشی {num(p.cost)} تومان و تبدیل</button><button disabled={busy} onClick={()=>C(false)}>بازگشت</button></>:<>
 {usable>0&&<button disabled={busy} className="primary" onClick={()=>start(false)}>تبدیل تا {time(p.cursor+usable)} · ۰ تومان</button>}
 <button disabled={busy} className={usable?"outline":"primary"} onClick={()=>C(true)}>تکمیل با شارژ آزمایشی · {num(p.cost)} تومان</button>
 <a href="#pricing">مقایسهٔ اشتراک‌ها</a></>}</>}</>:<button className="primary" disabled={busy} onClick={()=>start(false)}>تبدیل باقی‌مانده · ۰ تومان</button>}
 <small>فایل بدون تبدیل پس از ۷ روز بی‌فعالیتی حذف می‌شود. از اولین تبدیل موفق حداکثر ۱۰ روز برای تکمیل و دانلود فرصت دارید.</small>
 </>}
 {p.cursor>0&&<><div className="row wrap">{["txt","srt"].map(f=><a className="outline" download key={f} href={"/api/"+path+"/download/"+f}>دانلود بخش‌های آماده · {f.toUpperCase()}</a>)}</div>
 {p.left<=120000&&<p>اعتبار باقی‌مانده {time(p.left)} است. {p.demo&&<a href="#pricing">افزایش اعتبار</a>}</p>}</>}
 </div>
 {p.cursor>0&&<><h2 className="mt-8">پخش و ویرایش</h2>{p.parts.filter(a=>a.state==="ready").map((a,i)=><a key={a.id} href={"#editor/"+a.id} className="row card wrap"><strong>بخش {num(i+1)}</strong><span>{time(a.offset)} تا {time(a.offset+a.length)}</span></a>)}</>}
 </>}</section>
}

