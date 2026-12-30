import {useState,ReactNode,FormEvent} from "react"
import {Eye,EyeOff,Check,Circle,LockKeyhole} from "lucide-react"
import {api,en,fa,go,Profile} from "./common"

type Ticket={ticket:string,dev:string[],preview:Record<string,string>}
type Props={mode:string,failed:boolean,profile?:Profile,children:ReactNode,google?:()=>Promise<void>,done:()=>Promise<void>,leave:()=>Promise<void>}
const titles:Record<string,string>={login:"ورود به نوانگار",register:"ساخت حساب",forgot:"بازیابی رمز عبور",google:"تکمیل حساب گوگل",legacy:"ورود آزمایشی"}
const example="نمونهٔ ساختار رمز: River!Mint7Lemon — این نمونه را استفاده نکنید."
export default function Auth({mode,profile,children,failed,google,done,leave}:Props){
 const [ticket,setTicket]=useState<Ticket>(),[channel,via]=useState("sms")
 const [busy,wait]=useState(false),[error,warn]=useState(""),[visible,show]=useState(false)
 const [v,set]=useState<Record<string,string>>({}),[success,reset]=useState(false)
 const reg=mode==="register",login=mode==="login",forgot=mode==="forgot",link=mode==="google",legacy=mode==="legacy"
 const create=reg||forgot&&!!ticket
 const password=v.password||""
 const rules:[string,boolean][]=[
 ["۱۲ تا ۱۲۸ نویسه",Array.from(password).length>=12&&Array.from(password).length<=128],
 ["حرف بزرگ انگلیسی (A)",/[A-Z]/.test(password)],["حرف کوچک انگلیسی (a)",/[a-z]/.test(password)],
 ["عدد (۷)",/\p{Nd}/u.test(password)],["نشانه مثل ! یا @",/[!-/:-@\[-\x60{-~]/.test(password)],
 ["بدون فاصله",!!password&&!/\s/.test(password)]]
 function field(name:string,title:string,auto:string,kind="text",optional=false){
 const digits=kind==="tel",secret=kind==="password",otp=auto==="one-time-code"
 return <div className="entry"><label htmlFor={"nv-"+name}>{title}</label>
 <div className="inputbox"><input id={"nv-"+name} name={name} dir={auto.includes("name")&&auto!=="username"?"auto":"ltr"} autoComplete={auto}
 type={secret&&visible?"text":kind} inputMode={digits?"numeric":undefined} required={!optional}
 readOnly={!!ticket&&["phone","email","first","last"].includes(name)}
 maxLength={digits?(otp?6:11):secret?128:254} value={digits?fa(v[name]||""):v[name]||""}
 onChange={e=>{set({...v,[name]:digits?en(e.target.value).replace(/\D/g,""):e.target.value});warn("")}}/>
 {secret&&name==="password"&&<button type="button" aria-label={visible?"پنهان کردن رمز":"نمایش رمز"} aria-pressed={visible} onClick={()=>show(!visible)}>{visible?<EyeOff/>:<Eye/>}</button>}</div></div>
 }
 async function run(action:()=>Promise<void>){
 if(busy)return
 wait(true);warn("")
 try{await action()}catch(e){warn(e instanceof Error&&e.message!=="Failed to fetch"?e.message:"ارتباط برقرار نشد. دوباره تلاش کنید.")}
 finally{wait(false)}
 }
 async function submit(e:FormEvent){
 e.preventDefault()
 await run(async()=>{
 if(login||legacy){
 if(legacy)await api("login",{phone:v.phone,code:v.code})
 else await api("auth/login",{identifier:en(v.identifier.trim()),password})
 await done();return
 }
 if(reg&&[v.first,v.last].some(x=>!x||x.trim().length<2))throw Error("نام و نام خانوادگی را کامل وارد کنید.")
 if(create){
 const missing=rules.filter(x=>!x[1]).map(x=>x[0])
 if(missing.length)throw Error("برای تکمیل رمز این موارد را رعایت کنید: "+missing.join("، ")+"٫ "+example)
 if(password!==v.confirm)throw Error("تکرار رمز یکسان نیست. هر دو رمز را بررسی کنید.")
 if(/password|qwerty|123456|navanegar|river!mint7lemon/i.test(en(password)))throw Error("از رمز نمونه، عبارت‌های رایج و اعداد پشت‌سرهم استفاده نکنید.")
 }
 if(!ticket){
 const t=await api("auth/start",{purpose:forgot?"recover":mode,channel,phone:v.phone||"",email:v.email?.trim()||""})
 setTicket(t);return
 }
 await api("auth/finish",{ticket:ticket.ticket,code:v.code,mailcode:v.mailcode||"",first:v.first||"",last:v.last||"",password,confirm:v.confirm||""})
 if(forgot){set({});reset(true)}else await done()
 })
 }
 if(success)return <div className="card login member"><h1>رمز عبور تغییر کرد</h1><p>از دستگاه‌های قبلی خارج شدید. با رمز تازه وارد شوید.</p><a className="primary" href="#login">بازگشت به ورود</a></div>
 return <form className="card login member" onSubmit={submit}>
 {(login||reg)&&<div className="auth-tabs"><a aria-current={login?"page":undefined} href="#login">ورود</a><a aria-current={reg?"page":undefined} href="#register">ثبت‌نام</a></div>}
 <h1>{titles[mode]}</h1>
 {reg&&<p>با ساخت حساب، ۱۰ دقیقه تبدیل رایگان دارید.</p>}
 {children}
 {failed&&<p role="alert">ورود با گوگل انجام نشد. دوباره تلاش کنید.</p>}
 {link&&<p>برای ادامه با حساب گوگل، شماره موبایل خود را تأیید کنید.</p>}
 {legacy&&<p>فقط برای حساب آزمایشی بدون رمز با کد ۱۲۳۴۵۶</p>}
 {forgot&&<><p>روش دریافت کد را انتخاب کنید. اگر ایمیل ثبت نکرده‌اید، پیامک را انتخاب کنید.</p>
 <div className="auth-tabs">{["sms","email"].map((x,i)=><button type="button" key={x} disabled={!!ticket} aria-pressed={channel===x} onClick={()=>{via(x);set({});warn("")}}>{i?"ایمیل":"پیامک"}</button>)}</div></>}
 {reg&&<div className="pair">{field("first","نام","given-name")}{field("last","نام خانوادگی","family-name")}</div>}
 {login?field("identifier","شماره موبایل یا ایمیل","username"):channel==="sms"&&field("phone","شماره موبایل","tel","tel")}
 {(reg||channel==="email")&&field("email",reg?"ایمیل (اختیاری)":"ایمیل ثبت‌شده","email","email",reg)}
 {ticket&&<div className="verification">
 <small>{forgot?"اگر اطلاعات با حسابی مطابقت داشته باشد، کد بازیابی صادر می‌شود.":"برای تأیید اطلاعات، کد را وارد کنید."} اعتبار کد ۲ دقیقه و حداکثر ۵ تلاش است.</small>
 {ticket.dev.length>0&&<small>حالت آزمایشی · {ticket.dev.map(x=>x==="sms"?"پیامک":"ایمیل").join(" و ")} واقعی ارسال نمی‌شود. {forgot?"کد را از صندوق توسعهٔ سرور بگیرید.":""}</small>}
 {Object.entries(ticket.preview).map(([k,x])=><strong key={k}>{k==="sms"?"پیامک":"ایمیل"} آزمایشی ‌ {fa(x)}</strong>)}
 {field("code",channel==="sms"?"کد پیامک":"کد ایمیل","one-time-code","tel")}
 {reg&&v.email?.trim()&&field("mailcode","کد ایمیل","one-time-code","tel")}
 <button type="button" onClick={()=>{setTicket(undefined);set({...v,code:"",mailcode:""});warn("")}}>ویرایش اطلاعات یا درخواست کد جدید</button>
 </div>}
 {legacy&&field("code","کد آزمایشی","one-time-code","tel")}
 {(login||create)&&field("password",forgot?"رمز عبور جدید":"رمز عبور",login?"current-password":"new-password","password")}
 {create&&<><div className="tips"><strong><LockKeyhole/> راهنمای انتخاب رمز</strong><ul>{rules.map(([text,ok])=><li key={text} className={ok?"met":""}>{ok?<Check aria-label="انجام شد"/>:<Circle aria-label="لازم"/>}{text}</li>)}</ul>
 <small>نام، موبایل، ابتدای ایمیل و عبارت‌های رایج مثل ۱۲۳۴۵۶ را در رمز نگذارید. {example}</small></div>
 {field("confirm","تأیید رمز عبور","new-password","password")}
 {v.confirm&&<small className={password===v.confirm?"met":"mismatch"}>{password===v.confirm?"هر دو رمز یکسان هستند.":"رمزها هنوز یکسان نیستند."}</small>}</>}
 {login&&<a href="#forgot">رمز عبور را فراموش کرده‌ام</a>}
 {error&&<div role="alert">{error}</div>}
 <button className="primary" disabled={busy||!profile}>{busy?"در حال بررسی…":login?"ورود با رمز عبور":legacy?"ورود آزمایشی":!ticket?"دریافت کد تأیید":reg?"تأیید و ساخت حساب":link?"تأیید موبایل":"ذخیره رمز جدید"}</button>
 {(login||reg)&&<><button type="button" className="outline google" disabled={!profile?.google||!google||busy} onClick={()=>google&&run(google)}><b aria-hidden>G</b>ادامه با گوگل</button>
 {profile&&!profile.google&&<small>ورود با گوگل هنوز فعال نشده است.</small>}</>}
 {login&&profile?.legacy&&<a href="#legacy">ورود به حساب آزمایشی قدیمی</a>}
 {!login&&!link&&<a href="#login">بازگشت به ورود</a>}
 {link&&<button type="button" onClick={()=>run(leave)}>خروج از حساب گوگل</button>}
 </form>
}
