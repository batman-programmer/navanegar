"use client"
import {useEffect,useState,useRef} from "react"
import {Moon,Sun,LogIn,CloudUpload,ShieldCheck,AudioLines,FileText,ArrowLeft,Clock3,Download,PenLine,Check,X,ChevronDown,LogOut,Plus,Languages,Music2,Music,Headphones,Menu} from "lucide-react"
import {api,fa,en,num,go,date,clock,states,Job,Profile} from "./common"
import {ProjectView,Recent,upload} from "./projects"
import Auth from "./auth"
import Editor from "./editor"

import {draft} from "./draft"

const authPages=["login","register","forgot","legacy","welcome"]
function replaceRoute(dest:string){
 history.replaceState(null,"","#"+dest)
 window.dispatchEvent(new Event("hashchange"))
}
function Artwork(){
 return <div className="soundmark" aria-hidden>{Array.from({length:39},(_,i)=><i key={i} style={{height:8+Math.round(Math.abs(Math.cos(i*1.72))*Math.sin(Math.PI*i/38)*58)}}/>)}<b><AudioLines/></b></div>
}
function Brand(){return <a href="#home" className="brand">نوانگار</a>}
export default function Page(){
 const [route,R]=useState("home"),[dark,D]=useState(false),[menu,M]=useState(false)
 const [profile,P]=useState<Profile>(),[file,F]=useState<File>(),[error,E]=useState(""),[notice,N]=useState("")
 const [next,T]=useState("dashboard"),[busy,B]=useState(false),[lang,L]=useState("fa")
 const [progress,U]=useState(-1),[drag,G]=useState(false)
 const [choice,Q]=useState(""),[jobs,J]=useState<Job[]>(),picker=useRef<HTMLInputElement>(null)
 const [volatile,V]=useState(false),[savingDraft,SD]=useState(false)
 const [items,I]=useState([])
 const [page,id]=route.split("/")
 const user=profile?.user,plans:Profile["plans"]=profile?.plans||{}
 const quotes=profile?.quotes
 const revision=useRef(0)
 async function refresh(){
 const seq=++revision.current
 const data:Profile=await api("me")
 if(seq===revision.current)P(data)
 return data
 }
 useEffect(()=>{
 function sync(){refresh().catch(fail)}
 function visible(){if(!document.hidden)sync()}
 function changed(e:StorageEvent){if(e.key==="nav-account")sync()}
 window.addEventListener("focus",sync)
 window.addEventListener("storage",changed)
 window.addEventListener("nav-expired",sync)
 document.addEventListener("visibilitychange",visible)
 return ()=>{
 window.removeEventListener("focus",sync)
 window.removeEventListener("storage",changed)
 window.removeEventListener("nav-expired",sync)
 document.removeEventListener("visibilitychange",visible)
 }
 },[])
 useEffect(()=>{
 J(undefined);I([])
 if(profile)localStorage.setItem("nav-account",crypto.randomUUID())
 },[user?.phone])
 useEffect(()=>{if(page==="pricing")refresh().catch(fail)},[route])
 function fail(e:unknown){E(e instanceof Error&&e.message!=="Failed to fetch"?e.message:"اتصال برقرار نشد. دوباره تلاش کنید.")}
 useEffect(()=>{
 D(localStorage.getItem("theme")==="dark")
 function move(){
 const p=location.hash.slice(1)||"home"
 R(p);M(false);E("");N("");Q("")
 if(["sample","steps","faq"].includes(p))setTimeout(()=>document.getElementById(p)?.scrollIntoView(),60)
 else window.scrollTo(0,0)
 }
 move()
 async function restore(){
 const f=await draft("read").catch(()=>undefined)
 if(f){F(f);T("upload")}
 const data=await refresh()
 if(location.hash==="#welcome"&&!data.user)replaceRoute("login")
 else if(f&&(!location.hash||location.hash==="#home"))go(data.user?"upload":"login")
 }
 restore().catch(fail)
 window.addEventListener("hashchange",move)
 return ()=>window.removeEventListener("hashchange",move)
 },[])
 useEffect(()=>{
 if(!profile)return
 if(user&&!user.phone.startsWith("google-")&&authPages.includes(page)&&location.hash==="#"+route){
 const dest=page==="welcome"?sessionStorage.getItem("login-next"):next
 sessionStorage.removeItem("login-next")
 replaceRoute(file?"upload":dest||"dashboard")
 return
 }
 if(["dashboard","editor","upload","project"].includes(page)&&!user&&location.hash==="#"+route){T(route);replaceRoute("login")}
 },[route,profile])
 useEffect(()=>{
 if(!user||user.phone.startsWith("google-")||page!=="dashboard")return
 let active=true,t:ReturnType<typeof setTimeout>
 async function poll(){
 try{
 const files:Job[]=await api("jobs"),projects=await api("projects")
 if(active){J(files);I(projects);await refresh();if(projects.some((x:Job)=>["pending","scanning","active"].includes(x.state))||files.some(j=>!["ready","failed"].includes(j.state)))t=setTimeout(poll,2000)
 }
 }catch(e){if(active)fail(e)}
 }
 poll();return()=>{active=false;clearTimeout(t)}
 },[page,user?.phone])
 function enter(dest:string){T(dest);go(user?dest:"login")}
 async function google(){
 sessionStorage.setItem("login-next",file?"upload":next)
 const {url}=await api("google/start",{})
 location.assign(url)
 }
 async function discard(){
 F(undefined);V(false);await draft("clear").catch(()=>{})
 }
 async function select(f?:File){
 if(!f||!profile||busy||savingDraft)return
 E("")
 if(!f.size||f.size>34359738368||!/\.(wav|mp3|mp4|m4a|mov|aac|ogg|webm|flac|mkv)$/i.test(f.name)){
 E("یک فایل صوتی یا ویدیویی معتبر تا ۳۲ گیگابایت انتخاب کنید.");return
 }
 F(f);V(false)
 if(!user){
 SD(true)
 try{await draft("clear").catch(()=>{});await draft("save",f)}
 catch{V(true)}
 finally{SD(false)}
 }
 enter("upload")
 }
 async function act(fn:()=>Promise<void>){
 if(busy)return
 B(true);E("")
 try{await fn()}catch(e){fail(e)}finally{B(false);U(-1)}
 }
 const drop=<><input hidden type="file" ref={picker} accept=".mp3,.mp4,.m4a,.mov,.wav,.ogg,.flac,.webm,.mkv,.aac" onChange={e=>{select(e.target.files?.[0]);e.target.value=""}}/>
 <div className="dropframe"><div className={"drop "+(drag?"drag":"")} onDragOver={e=>{e.preventDefault();G(true)}} onDragLeave={()=>G(false)} onDrop={e=>{e.preventDefault();G(false);select(e.dataTransfer.files[0])}}>
 <Artwork/><h2>صدا یا ویدیو را اینجا رها کنید</h2>
 <button className="primary" disabled={savingDraft||!profile} onClick={()=>picker.current?.click()}><CloudUpload/>{savingDraft?"در حال ذخیره…":"انتخاب فایل"}</button>
 <div className="formats"><bdi>MP3 · WAV · M4A · MP4 · MOV · FLAC</bdi></div>
 </div></div>
 <p className="privacy"><ShieldCheck size={17}/>صدا و متن حداکثر ۱۰ روز پس از تبدیل نگهداری می‌شوند.</p></>
 const pricing=<section className="wide center"><h2>تعرفه‌ها</h2>{profile&&<p>{profile.demo?"پرداخت آزمایشی است و هیچ مبلغی برداشت نمی‌شود.":"خرید آنلاین هنوز فعال نیست. می‌توانید از اعتبار فعلی‌تان استفاده کنید."}</p>}
 <div className="prices">{Object.entries(plans).map(([key,[label,min,price]])=><article key={key} className={"card "+(key==="pro"?"special":"")}>
 <h3>{label}</h3><p>{num(min)} دقیقه {price?"تبدیل":"فقط برای شروع"}</p><strong>{quotes?.[key]?.offer?<><del className="block text-sm opacity-60">{num(price)}</del><span>{num(quotes[key].amount)} تومان</span><small className="block">{quotes[key].title}</small></>:price?num(price)+" تومان":"بدون هزینه"}</strong>
 <button className={key==="pro"?"primary":"outline"} disabled={price>0?!profile?.demo:!!user} onClick={()=>{
 if(!price)enter("dashboard")
 else if(page!=="pricing")go("pricing/"+key)
 else if(!user)enter("pricing/"+key)
 else Q(key)
 }}>{price?(profile?.demo?"انتخاب "+label:"به‌زودی"):user?"طرح اولیه":"شروع رایگان"}</button></article>)}</div></section>
 const selected=choice||id,plan=Object.hasOwn(plans,selected)?plans[selected]:undefined
 const home=<><div className="intro shell">
 <div className="pitch">
 <div className="gift"><Clock3/>۱۰ دقیقه رایگان برای هر حساب جدید</div>
 <h1>صدای فارسی را<br/><em>به متن تبدیل کنید</em></h1>
 <p>از جلسه، مصاحبه یا کلاس خود متن زمان‌دار بگیرید. هم‌زمان با شنیدن صدا، متن را ویرایش کنید و زیرنویس بسازید.</p>
 <div className="highlights"><span><Check/>نمایش هزینه پیش از تبدیل</span><span><Check/>ادامهٔ فایل‌های طولانی</span></div>
 </div>
 <div className="center">{drop}</div></div>
 <section className="wide process" id="steps">
 <div className="stepgrid">{[CloudUpload,Headphones,Download].map((Icon,i)=><article key={i}>
 <Icon/><div><h3>{["۱. فایل را انتخاب کنید","۲. صدا و متن را مرور کنید","۳. خروجی بگیرید"][i]}</h3>
 <p>{["گفتار فارسی یا ترکیبی از فارسی و انگلیسی را انتخاب کنید. هزینه را ببینید و تبدیل را تأیید کنید.","روی زمان هر بخش بزنید تا همان قسمت پخش شود. ویرایش‌ها خودکار ذخیره می‌شوند.","همهٔ بخش‌ها را یکجا به شکل متن TXT یا زیرنویس SRT دانلود کنید."][i]}</p></div></article>)}</div></section>
 <section className="sample" id="sample"><div className="row"><h2><FileText/>نمونهٔ متن زمان‌دار</h2><small>بخشی از یک مصاحبهٔ فرضی</small></div>
 <div className="card transcript">{["اولین بار کی صدای شهر رو ضبط کردید؟","یک جمعه صبح، قبل از اینکه مغازه‌ها باز بشن.","فکر می‌کردم کوچه ساکته، ولی توی ضبط صدای نونوایی سر کوچه هم بود."].map((v,i)=><div key={i}><time>{clock(i*4000)}</time>{v}</div>)}</div></section>
 {pricing}
 <section id="faq"><h2>سؤال‌های متداول</h2>{[
 ["۱۰ دقیقهٔ رایگان چطور حساب می‌شود؟","هر حساب جدید یک‌بار ۱۰ دقیقه اعتبار برای ۳۰ روز اول می‌گیرد. می‌توانید این زمان را برای چند فایل مصرف کنید."],
 ["اگر فایل از اعتبارم طولانی‌تر باشد چه می‌شود؟","می‌توانید فقط به اندازهٔ اعتبارتان تبدیل کنید. مثلاً از یک ساعت صدا، ۱۰ دقیقهٔ اول را رایگان بگیرید و در صورت داشتن اعتبار، بعداً از همان نقطه ادامه دهید."],
 ["برای صداهای طولانی باید فایل را برش بزنم؟","خیر. فایل در بخش‌های حداکثر ۳۰ دقیقه‌ای پردازش می‌شود. سقف هر فایل ۲۰۰ ساعت و ۳۲ گیگابایت است و ارسال به فضای آزاد سرور بستگی دارد."],
 ["فایل و متن تا چه زمانی می‌مانند؟","اصل فایل بعد از تکمیل تبدیل حذف می‌شود. از اولین تبدیل موفق حداکثر ۱۰ روز برای دانلود متن و زیرنویس فرصت دارید. بعد از آن پروژه و صداهایش حذف می‌شوند. فایل‌های بدون تبدیل پس از ۷ روز بی‌فعالیتی پاک می‌شوند."]
 ].map(([q,a])=><details key={q}><summary>{q}<ChevronDown/></summary><p>{a}</p></details>)}</section></>
 return <div className={dark?"theme dark":"theme"}>
 <header><div className="shell row"><Brand/>
 <nav className={menu?"open":""} onClick={()=>M(false)}><a href="#steps">نحوهٔ کار</a><a href="#sample">نمونه خروجی</a><a href="#pricing">تعرفه‌ها</a><a href="#faq">سؤالات متداول</a></nav>
 <div className="flex gap-2 items-center"><button aria-label="تغییر پوسته" onClick={()=>{D(!dark);localStorage.setItem("theme",dark?"light":"dark")}}>{dark?<Sun/>:<Moon/>}</button>
 <button className="outline" onClick={()=>enter("dashboard")}>{user?"داشبورد":"ورود / ثبت‌نام"}<LogIn size={18}/></button><button className="mobile" aria-expanded={menu} aria-label="فهرست" onClick={()=>M(!menu)}><Menu/></button></div>
 </div></header>
 <main>{error&&<div role="alert">{error}<button onClick={()=>profile?E(""):location.reload()}>{profile?"بستن":"تلاش مجدد"}</button></div>}
 {notice&&<p role="status">{notice}</p>}
 {!profile&&!error&&<p role="status">در حال دریافت اطلاعات…</p>}
 {user?.phone.startsWith("google-")||(!user&&!!profile&&authPages.includes(page))?<Auth key={user?.phone||page} mode={user?.phone.startsWith("google-")?"google":page==="legacy"&&!profile?.legacy?"login":page} profile={profile} failed={id==="google-error"} google={volatile?undefined:google}
 done={async()=>{const data=await refresh();if(!data.user)throw Error("نشست ذخیره نشد. کوکی‌های سایت را فعال کنید.");replaceRoute(file?"upload":next)}} leave={async()=>{await api("logout",{});await refresh();go("login")}}>
 {file&&<div className="pending"><AudioLines/><bdi>{file.name}</bdi><small>{volatile?"فضای مرورگر کافی نیست. در همین صفحه با شماره وارد شوید.":"فایل در همین مرورگر محفوظ است. بعد از ورود، ارسال را تأیید کنید."}</small><button type="button" onClick={()=>{void discard();T("dashboard");go("home")}}>حذف انتخاب</button></div>}
 </Auth>
 :page==="pricing"?<>{profile?.demo&&plan&&plan[2]>0?<div className="card checkout"><h2>پرداخت آزمایشی · {plan[0]}</h2>{quotes?.[selected]?.offer&&<p><del>{num(plan[2])} تومان</del> · تخفیف {quotes[selected].title} · {num(plan[2]-quotes[selected].amount)} تومان</p>}<p>{num(quotes?.[selected]?.amount??plan[2])} تومان برای {num(plan[1])} دقیقه در ۳۰ روز. اعتبار فعلی جایگزین می‌شود. پولی برداشت نمی‌شود.</p>
 <button className="primary" disabled={busy} onClick={()=>user?act(async()=>{
 const key=sessionStorage.getItem("pay"+selected)||crypto.randomUUID()
 sessionStorage.setItem("pay"+selected,key)
 const quote=quotes![selected]
 await api("demo-pay",{plan:selected,key,expected:quote.amount,minutes:quote.minutes,offer:quote.offer});sessionStorage.removeItem("pay"+selected);await refresh();Q("");history.replaceState(null,"","#pricing");R("pricing");N("پرداخت آزمایشی موفق بود. اعتبار در داشبورد به‌روز شد.")
 }):enter("pricing/"+selected)}>{user?"تأیید پرداخت آزمایشی":"ورود برای پرداخت آزمایشی"}</button>
 <button onClick={()=>{Q("");go("pricing")}}>انصراف</button></div>:pricing}</>
 :page==="dashboard"?user&&<section><div className="row"><h1>داشبورد</h1><button disabled={busy} onClick={()=>act(async()=>{await api("logout",{});revision.current++;J(undefined);await discard();P({...profile!,user:null});go("home")})}>خروج<LogOut/></button></div>
 <div className="card row wrap"><div><h3>اشتراک {plans[user.plan][0]}</h3><p>{num(Math.floor(user.left_ms/600)/100)} دقیقه باقی‌مانده · تا {date(user.expires)}</p>{profile?.demo&&<a href="#pricing">تغییر اشتراک</a>}</div>
 <a className="primary" href="#upload"><Plus/>فایل جدید</a></div>
 {user.left_ms<=120000&&<p role="status">{user.left_ms?"حداکثر ۲ دقیقه اعتبار دارید.":"اعتبار تبدیل تمام شده است."} {profile?.demo&&<a href="#pricing">افزایش اعتبار</a>}</p>}
 {user.expires*1000-Date.now()<3*86400000&&user.left_ms>0&&<p role="status">اعتبار شما تا {date(user.expires)} معتبر است.</p>}
 <p>متن و صدا حداکثر ۱۰ روز پس از اولین تبدیل موفق حذف می‌شوند. خروجی را پیش از آن دانلود کنید.</p>
 <h2 className="mt-10">فایل‌های اخیر</h2><div className="card">{!jobs?"در حال دریافت…":!jobs.length&&!items.length?"هنوز فایلی ندارید. با «فایل جدید» شروع کنید.":<><Recent items={items}/>{jobs.map(j=><a className="row job" key={j.id} href={"#editor/"+j.id}><div><bdi>{j.name}</bdi><small>{date(j.created)} {j.duration?clock(j.duration):""}</small></div><time>{states[j.state]} {j.state==="running"?fa(j.progress)+"٪":""}</time></a>)}</>}</div></section>
 :page==="upload"?user&&<section className="center"><h1>بارگذاری فایل</h1>{!file?drop:<div className="card upload"><AudioLines/><h3><bdi>{file.name}</bdi></h3><p>{num(file.size/1048576)} مگابایت</p>
 <label>زبان گفتار<select value={lang} disabled={busy} onChange={e=>L(e.target.value)}><option value="fa">فارسی</option><option value="en-fa">فارسی و انگلیسی</option></select></label>
 <p>ارسال و بررسی مدت رایگان است. قبل از تبدیل، مبلغ را می‌بینید. تا پایان ارسال صفحه را باز نگه دارید.</p>
 {busy?<><progress value={progress} max="100"/><p role="status">بارگذاری {fa(progress)}٪</p></>:<><button className="primary" onClick={()=>act(async()=>{U(0);const k=await upload(file,lang,U);await discard();go("project/"+k)})}>ارسال و بررسی هزینه<ArrowLeft/></button><button onClick={()=>void discard()}><X/>تغییر فایل</button></>}</div>}</section>
 :page==="project"?user&&<ProjectView key={id} id={id}/>
 :page==="editor"?user&&<Editor key={id} id={id}/>:home}
 </main><footer className="row shell"><Brand/>{profile?.demo&&<><a href="/admin/">مدیریت</a><small>نسخهٔ آزمایشی · فایل حساس ارسال نکنید</small></>}<a href="#pricing">تعرفه‌ها</a></footer>
 </div>
}
