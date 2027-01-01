"""Database operations shared by checkout, reporting and the operator console."""
import secrets,hashlib,hmac,shutil
import storage as s
from media import Problem

def init(d):
    if not s.POSTGRES:
        d.executescript("""
    CREATE TABLE IF NOT EXISTS tariffs(plan TEXT PRIMARY KEY, minutes INTEGER, price INTEGER);
    CREATE TABLE IF NOT EXISTS locked(owner TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS offers(id TEXT PRIMARY KEY,title TEXT,kind TEXT,value INTEGER,
      plan TEXT,starts INTEGER,ends INTEGER,cap INTEGER,per_user INTEGER,enabled INTEGER,personal INTEGER);
    CREATE TABLE IF NOT EXISTS recipients(offer TEXT,owner TEXT,PRIMARY KEY(offer,owner));
    CREATE TABLE IF NOT EXISTS sales(payment TEXT PRIMARY KEY,original INTEGER,offer TEXT);
    CREATE INDEX IF NOT EXISTS sale_offer ON sales(offer);
    CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,ts INTEGER,actor TEXT,action TEXT,owner TEXT,info TEXT);
    CREATE TABLE IF NOT EXISTS staff(role TEXT PRIMARY KEY,salt BLOB,verifier BLOB,challenge TEXT,deadline INTEGER,tries INTEGER);
    CREATE TABLE IF NOT EXISTS console(token TEXT PRIMARY KEY,role TEXT,expires INTEGER);
    CREATE INDEX IF NOT EXISTS payments_owner ON payments(owner,created);
    """)
    d.executemany("INSERT INTO tariffs VALUES(?,?,?) ON CONFLICT DO NOTHING",
                  [(k,v[1],v[2]) for k,v in s.PLANS.items()])

def event(d,actor,action,owner=None,info=""):
    d.execute("INSERT INTO events(ts,actor,action,owner,info) VALUES(?,?,?,?,?)",
              (s.now(),actor,action,owner,info))

def check(d,owner):
    if d.execute("SELECT 1 FROM locked WHERE owner=?",(owner,)).fetchone():
        raise Problem("حساب تعلیق شده است. با مدیر سامانه تماس بگیرید.")

def plans(d):
    return {k:[s.PLANS[k][0],m,p] for k,m,p in d.execute("SELECT plan,minutes,price FROM tariffs ORDER BY price")}

def quote(d,owner,plan):
    minutes,base=d.execute("SELECT minutes,price FROM tariffs WHERE plan=?",(plan,)).fetchone()
    best=dict(amount=base,original=base,offer=None,title="",minutes=minutes)
    if not base:return best
    t=s.now()
    rows=d.execute("""
      SELECT * FROM offers o WHERE enabled=1 AND starts<=? AND ends>? AND plan IN ('all',?)
      AND (personal=0 OR EXISTS(SELECT 1 FROM recipients WHERE offer=o.id AND owner=?))
      AND (cap=0 OR (SELECT COUNT(*) FROM sales WHERE offer=o.id)<cap)
      AND (per_user=0 OR (SELECT COUNT(*) FROM sales x JOIN payments p ON p.id=x.payment
           WHERE x.offer=o.id AND p.owner=?)<per_user)
      ORDER BY personal DESC, ends, id""",(t,t,plan,owner,owner))
    for item in rows:
        discount=item["value"]
        if item["kind"]=="percent":discount=base*discount//100
        amount=max(0,base-discount)
        if amount<best["amount"]:
            best.update(amount=amount,title=item["title"],offer=item["id"])
    return best

def purchase(owner,plan,key,expected=None):
    with s.db() as d:
        check(d,owner)
        old=d.execute("SELECT owner,plan,amount FROM payments WHERE id=?",(key,)).fetchone()
        if old:
            if tuple(old)[:2]!=(owner,plan):raise Problem("شناسه پرداخت تکراری است.")
            return old["amount"]
        q=quote(d,owner,plan)
        if expected is not None and expected!=(q["amount"],q["minutes"],q["offer"]):
            raise Problem("تعرفه یا تخفیف تغییر کرده است. صفحه را تازه و مبلغ را دوباره بررسی کنید.")
        d.execute("INSERT INTO payments(id,owner,plan,amount,created) VALUES(?,?,?,?,?)",(key,owner,plan,q["amount"],s.now()))
        d.execute("INSERT INTO sales VALUES(?,?,?)",(key,q["original"],q["offer"]))
        d.execute("UPDATE users SET plan=?,left_ms=?,expires=? WHERE id=?",
                  (plan,q["minutes"]*60000,s.now()+s.MONTH,owner))
        event(d,"user","خرید آزمایشی",owner,str(key))
        return q["amount"]

def create(d,role,offer):
    ids=set(offer.users)
    if bool(ids)!=offer.personal:raise Problem("مخاطبان تخفیف را مشخص کنید.")
    if offer.kind=="percent" and offer.value>100:raise Problem("درصد باید بین ۱ تا ۱۰۰ باشد.")
    if not offer.title.strip() or offer.ends<=max(offer.starts,s.now()):
        raise Problem("عنوان یا زمان پایان معتبر نیست.")
    for owner in ids:
        if not d.execute("SELECT 1 FROM users WHERE id=?",(str(owner),)).fetchone():
            raise Problem("کاربر انتخاب‌شده وجود ندارد.")
    key=s.uid()
    d.execute("INSERT INTO offers(id,title,kind,value,plan,starts,ends,cap,per_user,enabled,personal) VALUES(?,?,?,?,?,?,?,?,?,1,?)",
              (key,offer.title.strip(),offer.kind,offer.value,offer.plan,offer.starts,offer.ends,
               offer.cap,offer.per_user,int(offer.personal)))
    d.executemany("INSERT INTO recipients VALUES(?,?)",[(key,str(i)) for i in ids])
    event(d,role,"ایجاد تخفیف",info=offer.title+" · "+key)
    return key

def manage(d,role,owner,action,value):
    u=d.execute("SELECT * FROM users WHERE id=?",(owner,)).fetchone()
    if not u:raise Problem("کاربر پیدا نشد.")
    if action=="block":
        d.execute("INSERT INTO locked VALUES(?) ON CONFLICT DO NOTHING",(owner,))
    if action in ("block","logout"):
        d.execute("DELETE FROM sessions WHERE owner=?",(owner,))
    if action=="unblock":
        d.execute("DELETE FROM locked WHERE owner=?",(owner,))
    if action in ("minutes","days","plan"):
        if u["expires"]<=s.now():
            d.execute("UPDATE users SET plan='free',left_ms=0,expires=? WHERE id=?",(s.now()+s.MONTH,owner))
        if action=="plan":
            if value not in s.PLANS:raise Problem("طرح نامعتبر است.")
            d.execute("UPDATE users SET plan=?,left_ms=?,expires=? WHERE id=?",
                      (value,plans(d)[value][1]*60000,s.now()+s.MONTH,owner))
        else:
            if not isinstance(value,int) or value==0 or abs(value)>(365 if action=="days" else 100000):
                raise Problem("مقدار تغییر اعتبار معتبر نیست.")
            if action=="minutes":
                if not d.execute("UPDATE users SET left_ms=left_ms+? WHERE id=? AND left_ms+?>=0",
                                 (value*60000,owner,value*60000)).rowcount:
                    raise Problem("موجودی کافی نیست.")
            elif value>0:
                d.execute("UPDATE users SET expires=expires+? WHERE id=?",(value*86400,owner))
            else:raise Problem("تعداد روز باید مثبت باشد.")
    label={"block":"تعلیق","unblock":"رفع تعلیق","logout":"بستن نشست‌ها","plan":"تغییر طرح",
           "minutes":"تغییر دقیقه","days":"تمدید روز"}[action]
    event(d,role,label,owner,str(value) if value else "")

def password_hash(password,salt):
    return hashlib.scrypt(password.encode(),salt=salt,n=32768,r=8,p=2,maxmem=67108864)

def issue(role="owner"):
    # This function is called by the local console only, never by an HTTP endpoint.
    code=secrets.token_hex(8)
    with s.db() as d:
        d.execute("INSERT INTO staff(role) VALUES(?) ON CONFLICT DO NOTHING",(role,))
        d.execute("UPDATE staff SET challenge=?,deadline=?,tries=0 WHERE role=?",
                  (s.digest(code),s.now()+120,role))
        event(d,role,"صدور کد از ترمینال")
    return code

def authenticate(role,password,code):
    with s.db() as d:
        row=d.execute("SELECT * FROM staff WHERE role=?",(role,)).fetchone()
        valid=row and row["challenge"] and row["deadline"]>s.now() and row["tries"]<5
        if valid and hmac.compare_digest(s.digest(code),row["challenge"]):
            salt=row["salt"] or secrets.token_bytes(16)
            hashed=password_hash(password,salt)
            if row["verifier"] is None or hmac.compare_digest(hashed,row["verifier"]):
                token=secrets.token_urlsafe(32)
                d.execute("UPDATE staff SET salt=?,verifier=?,challenge=NULL WHERE role=?",(salt,hashed,role))
                d.execute("DELETE FROM console WHERE expires<=? OR role=?",(s.now(),role))
                d.execute("INSERT INTO console VALUES(?,?,?)",(s.digest(token),role,s.now()+3600))
                event(d,role,"ورود به مدیریت")
                return token
        if row:d.execute("UPDATE staff SET tries=tries+1 WHERE role=?",(role,))
        event(d,role,"ورود ناموفق مدیر")
    return None

def rows(d,sql,args=()):
    return [dict(r) for r in d.execute(sql,args)]

def report(d,days):
    t=s.now()
    today=(t+12600)//86400
    start=(today-days+1)*86400-12600
    amounts=rows(d,"""SELECT (p.created+12600)/86400 AS day,COUNT(*) AS n,SUM(amount) AS net,
         SUM(COALESCE(original,amount)-amount) AS discount FROM payments p LEFT JOIN sales x ON x.payment=p.id
         WHERE created>=? GROUP BY day""",(start,))
    stats=dict(d.execute("""SELECT count(*) AS files,coalesce(sum(duration),0) AS duration,
           count(*) FILTER(WHERE state='failed') AS failed,count(*) FILTER(WHERE state='ready') AS ready
           FROM jobs WHERE created>=?""",(start,)).fetchone())
    stats.update(dict(d.execute("""SELECT count(*) AS users,count(*) FILTER(WHERE plan!='free' AND expires>?) AS paid,
      (SELECT count(*) FROM locked) AS blocked,(SELECT count(*) FROM jobs WHERE state IN ('queued','upload','running')) AS pending,
      (SELECT count(DISTINCT owner) FROM sessions WHERE expires>?) AS online FROM users""",(t,t)).fetchone()))
    stats["free_gb"]=round(shutil.disk_usage(s.ROOT).free/2**30,1)
    return dict(stats=stats,days=amounts,plans=plans(d),today=today,start=start,now=t)

phones = "string_agg(u.phone, ',')" if s.POSTGRES else "group_concat(u.phone)"
QUERIES={
"users":"""SELECT u.id,u.phone,CASE WHEN u.expires<=:now THEN 'free' ELSE u.plan END plan,
 CASE WHEN u.expires<=:now THEN 0 ELSE u.left_ms END left_ms,u.expires,l.owner IS NOT NULL blocked,
 (SELECT count(*) FROM jobs WHERE owner=u.id) files,(SELECT COALESCE(sum(amount),0) FROM payments WHERE owner=u.id) total,
 (SELECT max(ts) FROM events WHERE owner=u.id AND action='ورود کاربر') last_seen
 FROM users u LEFT JOIN locked l ON l.owner=u.id WHERE phone LIKE :q AND
 (:status='' OR (:status='blocked' AND l.owner IS NOT NULL) OR (:status='active' AND l.owner IS NULL)
 OR (u.plan=:status AND expires>:now)) ORDER BY u.rowid DESC""",
"sales":"""SELECT p.id,p.created,u.phone,p.plan,coalesce(x.original,p.amount) original,p.amount,o.title
 FROM payments p JOIN users u ON u.id=p.owner LEFT JOIN sales x ON p.id=x.payment LEFT JOIN offers o ON o.id=x.offer
 WHERE p.created>=:start AND (phone LIKE :q OR p.id LIKE :q OR o.title LIKE :q) AND (:status='' OR p.plan=:status)
 ORDER BY p.created DESC,p.rowid DESC""",
"jobs":"""SELECT j.id,u.phone,j.state,j.progress,j.duration,j.error,j.lang,j.created FROM jobs j JOIN users u ON u.id=j.owner
 WHERE (j.created>=:start OR j.state IN ('running','queued','upload')) AND (phone LIKE :q OR j.id LIKE :q)
 AND (:status='' OR j.state=:status) ORDER BY j.created DESC,j.rowid DESC""",
"logs":"""SELECT e.seq,e.ts,e.actor,e.action,u.phone,e.info FROM events e LEFT JOIN users u ON u.id=e.owner
 WHERE e.ts>=:start AND (phone LIKE :q OR e.action LIKE :q OR e.info LIKE :q)
 AND (:status='' OR actor=:status) ORDER BY seq DESC""",
"offers":f"""SELECT o.*,(SELECT {phones} FROM recipients r JOIN users u ON u.id=r.owner WHERE r.offer=o.id) phones,
 (SELECT count(*) FROM sales WHERE offer=o.id) used,
 (SELECT COALESCE(sum(x.original-p.amount),0) FROM sales x JOIN payments p ON x.payment=p.id WHERE x.offer=o.id) saved
 FROM offers o WHERE title LIKE :q OR EXISTS(SELECT 1 FROM recipients r JOIN users u ON r.owner=u.id WHERE r.offer=o.id AND u.phone LIKE :q)
 ORDER BY o.rowid DESC"""
}
