"use client"
import {useEffect,useState,useRef} from "react"
import {Moon,Sun,LogIn,CloudUpload,ShieldCheck,AudioLines,FileText,ArrowLeft,Clock3,Download,PenLine,Check,X,ChevronDown,LogOut,Plus,Languages,Music2,Music,Headphones,Menu} from "lucide-react"
import {api,fa,en,num,go,date,clock,states,Job,Profile} from "./common"
import {ProjectView,Recent,upload} from "./projects"
import Editor from "./editor"

function Artwork(){
 return <div className="art" aria-hidden>
 <svg viewBox="0 0 320 110" fill="none">
 <path d="M9 65Q80 79 74 48C68 28 39 53 82 65L123 68M196 61Q256 74 255 40C254 20 219 39 254 52Q285 63 309 44" stroke="currentColor" strokeDasharray="4 5" opacity=".5"/>
 <g transform="rotate(-10 153 61)"><rect x="121" y="17" width="68" height="83" rx="13" fill="#99e4d8"/></g>
 <path d="M140 10H177L199 32V82Q199 96 185 96H140Q126 96 126 82V24Q126 10 140 10Z" fill="var(--card)" stroke="currentColor" strokeWidth="2"/>
 <path d="M176 11V22Q176 33 187 33H198" fill="#ccfbf1" stroke="currentColor" strokeWidth="2"/>
 <g stroke="currentColor" strokeWidth="4" strokeLinecap="round">{[9,22,14,38,24,11,20,7].map((v,i)=><path key={i} d={'M'+(141+i*6)+' '+(59-v/2)+'v'+v}/>)}</g>
 <circle cx="104" cy="22" r="3" fill="#f6ae55"/><circle cx="232" cy="82" r="4" fill="#6dd9c7"/>
 </svg><Music2 className="note"/><Music className="note2"/></div>
}
function Brand(){return <a href="#home" className="brand">آوانویس</a>}
export default function Page(){
 const [route,R]=useState("home"),[dark,D]=useState(false),[menu,M]=useState(false)
 const [profile,P]=useState<Profile>(),[file,F]=useState<File>(),[error,E]=useState(""),[notice,N]=useState("")
 const [next,T]=useState("dashboard"),[busy,B]=useState(false),[lang,L]=useState("fa")
 const [progress,U]=useState(-1),[drag,G]=useState(false),[phone,H]=useState(""),[code,C]=useState("")
 const [choice,Q]=useState(""),[jobs,J]=useState<Job[]>(),picker=useRef<HTMLInputElement>(null)
 const [items,I]=useState([])
 const [page,id]=route.split("/")
 const user=profile?.user,plans:Profile["plans"]=profile?.plans||{}
 const quotes=profile?.quotes
 const refresh=()=>api("me").then(P)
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
 move();refresh().catch(fail)
 window.addEventListener("hashchange",move)
 return ()=>window.removeEventListener("hashchange",move)
 },[])
 useEffect(()=>{
 if(!profile)return
 if(["dashboard","editor","upload","project"].includes(page)&&!user&&location.hash==="#"+route){T(route);go("login")}
 },[route,profile])
 useEffect(()=>{
 if(!user||page!=="dashboard")return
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
 function select(f?:File){
 if(!f||busy)return
 E("")
 if(!f.size||f.size>34359738368||!/\.(wav|mp3|mp4|m4a|mov|aac|ogg|webm|flac|mkv)$/i.test(f.name)){
 E("یک فایل صوتی یا ویدیویی معتبر تا ۳۲ گیگابایت انتخاب کنید.");return
 }
 F(f);enter("upload")
 }
 async function act(fn:()=>Promise<void>){
 if(busy)return
 B(true);E("")
 try{await fn()}catch(e){fail(e)}finally{B(false);U(-1)}
 }
 const drop=<><input hidden type="file" ref={picker} accept=".mp3,.mp4,.m4a,.mov,.wav,.ogg,.flac,.webm,.mkv,.aac" onChange={e=>{select(e.target.files?.[0]);e.target.value=""}}/>
 <div className="dropframe"><div className={"drop "+(drag?"drag":"")} onDragOver={e=>{e.preventDefault();G(true)}} onDragLeave={()=>G(false)} onDrop={e=>{e.preventDefault();G(false);select(e.dataTransfer.files[0])}}>
 <Artwork/><h2>فایل صوتی یا ویدیویی را اینجا رها کنید</h2>
 <button className="primary" onClick={()=>picker.current?.click()}><CloudUpload/>انتخاب فایل</button>
 <div className="formats"><bdi>MP3، WAV، M4A، MP4</bdi><i/>تا ۳۲ گیگابایت و ۲۰۰ ساعت · ۱۰ دقیقه هدیهٔ شروع</div>
 </div></div>
 <p className="privacy"><ShieldCheck size={17}/>فایل‌ها روی سرور این نسخه پردازش می‌شوند. از فایل حساس استفاده نکنید.</p></>
 const pricing=<section className="wide center"><h2>تعرفه‌های ماهانه</h2><p>پرداخت آزمایشی است و هیچ مبلغی برداشت نمی‌شود.</p>
 <div className="prices">{Object.entries(plans).map(([key,[label,min,price]])=><article key={key} className={"card "+(key==="pro"?"special":"")}>
 <h3>{label}</h3><p>{num(min)} دقیقه {price?"تبدیل":"فقط برای شروع"}</p><strong>{quotes?.[key]?.offer?<><del className="block text-sm opacity-60">{num(price)}</del><span>{num(quotes[key].amount)} تومان</span><small className="block">{quotes[key].title}</small></>:price?num(price)+" تومان":"بدون هزینه"}</strong>
 <button className={key==="pro"?"primary":"outline"} disabled={!!user&&!price} onClick={()=>{
 if(!price)enter("dashboard")
 else if(page!=="pricing")go("pricing/"+key)
 else if(!user)enter("pricing/"+key)
 else Q(key)
 }}>{price?"انتخاب "+label:user?"طرح اولیه":"شروع رایگان"}</button></article>)}</div></section>
 const selected=choice||id,plan=Object.hasOwn(plans,selected)?plans[selected]:undefined
 const home=<><div className="hero center"><h1>تبدیل صدای فارسی <span>به متن</span></h1>
 <p>صدا یا ویدیو را بارگذاری کنید و متن قابل ویرایش و زیرنویس بگیرید.</p>
 {drop}</div>
 <section className="sample" id="sample"><div className="row"><h2><FileText/>نمونه خروجی</h2><small>متن نمونه برای نمایش قالب</small></div>
 <div className="card transcript">{["امروز می‌خواهیم درباره‌ی روش‌های بهتر یادداشت‌برداری صحبت کنیم.","وقتی به یک سخنرانی گوش می‌دهیم، لازم نیست همه‌چیز را بنویسیم.","کافی است ایده‌های اصلی را پیدا کنیم و برایشان مثال بزنیم."].map((v,i)=><div key={i}><time>{clock(i*5000)}</time>{v}</div>)}</div></section>
 <section id="steps" className="wide center"><h2>از صدا تا متن در سه قدم</h2>
 <div className="grid gap-5 md:grid-cols-3">{["فایل را انتخاب کنید","متن را با صدا مرور کنید","متن یا زیرنویس را بگیرید"].map((v,i)=><article className="card" key={i}><time>{fa("۰"+(i+1))}</time><h3>{v}</h3></article>)}</div>
 <div className="benefits">{[Languages,Headphones,Download].map((Icon,i)=><div key={i}><Icon/>{["فارسی و گفتار ترکیبی انگلیسی","پخش هماهنگ با هر بخش","خروجی TXT و SRT"][i]}</div>)}</div></section>
 {pricing}
 <section id="faq"><h2>سؤالات متداول</h2>{[["چطور فایل ویدیویی را به متن تبدیل کنم؟","فایل MP4 یا MOV را انتخاب کنید. اصل فایل تا تکمیل تبدیل یا ۷ روز بعد از آخرین فعالیت می‌ماند و برای پخش بخش‌ها صدا نگهداری می‌شود."],["دقیقه‌ها چطور محاسبه می‌شوند؟","مدت واقعی صدا بعد از تبدیل موفق از اعتبار کم می‌شود. اعتبار بخش ناموفق باقی می‌ماند."],["فایل من کجا ذخیره می‌شود؟","صدا و متن روی سرور اجراکنندهٔ برنامه ذخیره می‌شوند. از فایل حساس برای آزمایش استفاده نکنید."]].map(([q,a])=><details key={q}><summary>{q}<ChevronDown/></summary><p>{a}</p></details>)}</section></>
 return <div className={dark?"theme dark":"theme"}>
 <header><div className="shell row"><Brand/>
 <nav className={menu?"open":""} onClick={()=>M(false)}><a href="#steps">نحوه کار</a><a href="#sample">نمونه خروجی</a><a href="#pricing">تعرفه‌ها</a><a href="#faq">سؤالات متداول</a></nav>
 <div className="flex gap-2 items-center"><button aria-label="تغییر پوسته" onClick={()=>{D(!dark);localStorage.setItem("theme",dark?"light":"dark")}}>{dark?<Sun/>:<Moon/>}</button>
 <button className="outline" onClick={()=>enter("dashboard")}>{user?"داشبورد":"ورود / ثبت‌نام"}<LogIn size={18}/></button><button className="mobile" aria-expanded={menu} aria-label="فهرست" onClick={()=>M(!menu)}><Menu/></button></div>
 </div></header>
 <main>{error&&<div role="alert">{error}<button onClick={()=>profile?E(""):location.reload()}>{profile?"بستن":"تلاش مجدد"}</button></div>}
 {notice&&<p role="status">{notice}</p>}
 {!profile&&!error&&<p role="status">در حال دریافت اطلاعات…</p>}
 {page==="login"?<form className="card login" onSubmit={e=>{e.preventDefault();act(async()=>{await api("login",{phone,code});await refresh();C("");go(next)})}}>
 <h1>ورود به آوانویس</h1><p>ورود آزمایشی با شمارهٔ فرضی و کد ثابت ۱۲۳۴۵۶</p>
 <label>شماره موبایل<input required inputMode="numeric" dir="ltr" placeholder="۰۹۱۲۳۴۵۶۷۸۹" maxLength={11} value={fa(phone)} onChange={e=>H(en(e.target.value).replace(/\D/g,""))}/></label>
 <label>کد آزمایشی<input required dir="ltr" inputMode="numeric" maxLength={6} value={fa(code)} onChange={e=>C(en(e.target.value).replace(/\D/g,""))}/></label>
 <button className="primary" disabled={busy}>{busy?"کمی صبر کنید…":"ورود آزمایشی"}<ArrowLeft/></button></form>
 :page==="pricing"?<>{plan&&plan[2]>0?<div className="card checkout"><h2>پرداخت آزمایشی · {plan[0]}</h2>{quotes?.[selected]?.offer&&<p><del>{num(plan[2])} تومان</del> · تخفیف {quotes[selected].title} · {num(plan[2]-quotes[selected].amount)} تومان</p>}<p>{num(quotes?.[selected]?.amount??plan[2])} تومان برای {num(plan[1])} دقیقه در ۳۰ روز. اعتبار فعلی جایگزین می‌شود. پولی برداشت نمی‌شود.</p>
 <button className="primary" disabled={busy} onClick={()=>user?act(async()=>{
 const key=sessionStorage.getItem("pay"+selected)||crypto.randomUUID()
 sessionStorage.setItem("pay"+selected,key)
 const quote=quotes![selected]
 await api("demo-pay",{plan:selected,key,expected:quote.amount,minutes:quote.minutes,offer:quote.offer});sessionStorage.removeItem("pay"+selected);await refresh();Q("");history.replaceState(null,"","#pricing");R("pricing");N("پرداخت آزمایشی موفق بود. اعتبار در داشبورد به‌روز شد.")
 }):enter("pricing/"+selected)}>{user?"تأیید پرداخت آزمایشی":"ورود برای پرداخت آزمایشی"}</button>
 <button onClick={()=>{Q("");go("pricing")}}>انصراف</button></div>:pricing}</>
 :page==="dashboard"?user&&<section><div className="row"><h1>داشبورد</h1><button disabled={busy} onClick={()=>act(async()=>{await api("logout",{});J(undefined);F(undefined);P({...profile!,user:null});go("home")})}>خروج<LogOut/></button></div>
 <div className="card row wrap"><div><h3>اشتراک {plans[user.plan][0]}</h3><p>{num(Math.floor(user.left_ms/600)/100)} دقیقه باقی‌مانده · تا {date(user.expires)}</p><a href="#pricing">تغییر اشتراک</a></div>
 <a className="primary" href="#upload"><Plus/>فایل جدید</a></div>
 {user.left_ms<=120000&&<p role="status">{user.left_ms?"حداکثر ۲ دقیقه اعتبار دارید.":"اعتبار تبدیل تمام شده است."} <a href="#pricing">افزایش اعتبار</a></p>}
 {user.expires*1000-Date.now()<3*86400000&&user.left_ms>0&&<p role="status">اعتبار شما تا {date(user.expires)} معتبر است.</p>}
 <h2 className="mt-10">فایل‌های اخیر</h2><div className="card">{!jobs?"در حال دریافت…":!jobs.length&&!items.length?"هنوز فایلی ندارید. با «فایل جدید» شروع کنید.":<><Recent items={items}/>{jobs.map(j=><a className="row job" key={j.id} href={"#editor/"+j.id}><div><bdi>{j.name}</bdi><small>{date(j.created)} {j.duration?clock(j.duration):""}</small></div><time>{states[j.state]} {j.state==="running"?fa(j.progress)+"٪":""}</time></a>)}</>}</div></section>
 :page==="upload"?user&&<section className="center"><h1>بارگذاری فایل</h1>{!file?drop:<div className="card upload"><AudioLines/><h3><bdi>{file.name}</bdi></h3><p>{num(file.size/1048576)} مگابایت</p>
 <label>زبان گفتار<select value={lang} disabled={busy} onChange={e=>L(e.target.value)}><option value="fa">فارسی</option><option value="en-fa">فارسی و انگلیسی</option></select></label>
 <p>ارسال و بررسی مدت رایگان است. قبل از تبدیل، مبلغ را می‌بینید. تا پایان ارسال صفحه را باز نگه دارید.</p>
 {busy?<><progress value={progress} max="100"/><p role="status">بارگذاری {fa(progress)}٪</p></>:<><button className="primary" onClick={()=>act(async()=>{U(0);const k=await upload(file,lang,U);F(undefined);go("project/"+k)})}>ارسال و بررسی هزینه<ArrowLeft/></button><button onClick={()=>F(undefined)}><X/>تغییر فایل</button></>}</div>}</section>
 :page==="project"?user&&<ProjectView key={id} id={id}/>
 :page==="editor"?user&&<Editor key={id} id={id}/>:home}
 </main><footer className="row shell"><Brand/><a href="/admin/">مدیریت</a><small>نسخهٔ آزمایشی · فقط برای تست خصوصی</small><a href="#pricing">تعرفه‌ها</a></footer>
 </div>
}
