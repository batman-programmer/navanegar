import "@fontsource-variable/vazirmatn"
import "./style.css"
export const metadata={title:"آوانویس | تبدیل صدای فارسی به متن",description:"صدا و ویدیو را به متن زمان‌دار فارسی تبدیل، ویرایش و دانلود کنید."}
export default function Layout({children}:{children:React.ReactNode}){
 return <html lang="fa" dir="rtl"><body>{children}</body></html>
}
