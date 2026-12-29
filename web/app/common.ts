export type Row={start:number,end:number,text:string}
export type Job={id:string,name:string,state:string,created:number,duration:number,progress:number,error:string,rows:Row[],version:number}
export type Profile={quotes:Record<string,{amount:number,title:string,offer:string|null,minutes:number}>,user:null|{phone:string,plan:string,left_ms:number,expires:number},plans:Record<string,[string,number,number]>}
export const fa=(v:string|number)=>String(v).replace(/\d/g,n=>"۰۱۲۳۴۵۶۷۸۹"[Number(n)])
export const en=(v:string)=>v.replace(/[۰-۹٠-٩]/g,n=>String(n.charCodeAt(0)%16))
export const num=(n:number)=>n.toLocaleString("fa-IR")
export const date=(t:number)=>new Date(t*1000).toLocaleDateString("fa-IR",{year:"numeric",month:"long",day:"numeric"})
export function clock(ms:number){
 const s=Math.floor(ms/1000)
 return fa([Math.floor(s/60),s%60].map(x=>String(x).padStart(2,"0")).join(":"))
}
export const states:Record<string,string>={upload:"در حال بارگذاری",queued:"در صف تبدیل",running:"در حال تبدیل",ready:"آماده",failed:"ناموفق"}
export function go(p:string){location.hash=p||"home"}
export async function api(path:string,body?:unknown,method="POST"){
 const r=await fetch("/api/"+path,body===undefined?{cache:"no-store"}:{method,headers:{"Content-Type":"application/json","X-Nevis":"1"},body:JSON.stringify(body)})
 if(r.status===401)go("login")
 const data=await r.json().catch(()=>null)
 if(!r.ok||!data)throw Error(typeof data?.detail==="string"?data.detail:"درخواست انجام نشد. ورودی و اتصال را بررسی کنید.")
 return data
}
export function send(file:File,lang:string,progress:(n:number)=>void){
 return new Promise<string>((resolve,reject)=>{
 const x=new XMLHttpRequest()
 x.open("POST","/api/jobs?lang="+lang)
 x.setRequestHeader("X-Name",encodeURIComponent(file.name))
 x.setRequestHeader("X-Nevis","1")
 x.responseType="json"
 x.upload.onprogress=e=>progress(Math.floor(100*e.loaded/file.size))
 x.timeout=190000
 x.onerror=x.ontimeout=()=>reject(Error("ارتباط قطع شد. دوباره تلاش کنید."))
 x.onload=()=>{
 if(x.status===401)go("login")
 if(x.status===200&&x.response?.id)resolve(x.response.id)
 else reject(Error(x.response?.detail||"ارسال نشد. فایل دیگری انتخاب کنید."))
 }
 x.send(file)
 })
}
