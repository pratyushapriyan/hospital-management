import os, secrets, hmac
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy import create_engine, String, Integer, ForeignKey, Date, Time, UniqueConstraint, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session
from sqlalchemy.exc import IntegrityError
from pwdlib import PasswordHash
load_dotenv()
engine=create_engine(os.environ['DATABASE_URL'],pool_pre_ping=True)
secret=os.environ['SESSION_SECRET']
if len(secret)<32: raise RuntimeError('SESSION_SECRET must be at least 32 characters')
app=FastAPI(title='Aarogya Hospital')
app.add_middleware(SessionMiddleware,secret_key=secret,https_only=os.getenv('SECURE_COOKIES','false').lower()=='true',same_site='lax',max_age=3600)
app.mount('/static',StaticFiles(directory='static'),name='static')
templates=Jinja2Templates(directory='templates')
passwords=PasswordHash.recommended()
class Base(DeclarativeBase): pass
class User(Base):
    __tablename__='users'
    id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(100))
    email:Mapped[str]=mapped_column(String(190),unique=True)
    password:Mapped[str]=mapped_column(String(255))
    role:Mapped[str]=mapped_column(String(20),default='patient')
class Department(Base):
    __tablename__='departments'
    id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(100),unique=True)
    description:Mapped[str]=mapped_column(String(500))
class Doctor(Base):
    __tablename__='doctors'
    id:Mapped[int]=mapped_column(primary_key=True)
    user_id:Mapped[int]=mapped_column(ForeignKey('users.id'),unique=True)
    department_id:Mapped[int]=mapped_column(ForeignKey('departments.id'))
    name:Mapped[str]=mapped_column(String(100))
    qualification:Mapped[str]=mapped_column(String(150))
    experience:Mapped[int]
    fee:Mapped[int]
class Facility(Base):
    __tablename__='facilities'
    id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(100),unique=True)
    description:Mapped[str]=mapped_column(String(500))
class Slot(Base):
    __tablename__='slots'
    __table_args__=(UniqueConstraint('doctor_id','day','start'),)
    id:Mapped[int]=mapped_column(primary_key=True)
    doctor_id:Mapped[int]=mapped_column(ForeignKey('doctors.id'))
    day:Mapped[date]=mapped_column(Date)
    start:Mapped[time]=mapped_column(Time)
class Appointment(Base):
    __tablename__='appointments'
    id:Mapped[int]=mapped_column(primary_key=True)
    patient_id:Mapped[int]=mapped_column(ForeignKey('users.id'))
    slot_id:Mapped[int]=mapped_column(ForeignKey('slots.id'))
    status:Mapped[str]=mapped_column(String(20),default='booked')
class Reservation(Base):
    __tablename__='reservations'
    slot_id:Mapped[int]=mapped_column(ForeignKey('slots.id'),primary_key=True)
    appointment_id:Mapped[int]=mapped_column(ForeignKey('appointments.id'),unique=True)
def now(): return datetime.now(ZoneInfo('Asia/Kolkata')).replace(tzinfo=None)
def future(s): return datetime.combine(s.day,s.start)>now()
def user(r,db): return db.get(User,r.session.get('uid')) if r.session.get('uid') else None
def require(r,db,*roles):
    u=user(r,db)
    if not u or u.role not in roles: raise HTTPException(403,'Access denied')
    return u
def csrf(r,token):
    if not hmac.compare_digest(r.session.get('csrf','!'),token): raise HTTPException(403,'Invalid form token')
def render(r,db,template,**kw):
    r.session.setdefault('csrf',secrets.token_urlsafe(32))
    return templates.TemplateResponse(request=r,name=template,context={'user':user(r,db),'csrf':r.session['csrf'],**kw})
def go(path): return RedirectResponse(path,status_code=303)
def allrows(db,model): return db.scalars(select(model)).all()
@app.get('/health')
def health():
    with Session(engine) as db: db.execute(select(1))
    return {'status':'ok'}
@app.get('/')
def home(r:Request):
    with Session(engine) as db: return render(r,db,'home.html',departments=allrows(db,Department),facilities=allrows(db,Facility))
@app.get('/doctors')
def doctors(r:Request,department:int=0,day:date|None=None):
    with Session(engine) as db:
        ds=allrows(db,Doctor); slots=[]
        if department: ds=[d for d in ds if d.department_id==department]
        if day:
            slots=[s for s in db.scalars(select(Slot).where(Slot.day==day).order_by(Slot.start)) if future(s) and not db.get(Reservation,s.id)]
            ds=[d for d in ds if any(s.doctor_id==d.id for s in slots)]
        return render(r,db,'doctors.html',doctors=ds,departments=allrows(db,Department),slots=slots,day=day,department=department,today=now().date())
@app.get('/auth/{mode}')
def auth(r:Request,mode:str):
    if mode not in ('login','register'): raise HTTPException(404)
    with Session(engine) as db: return render(r,db,'auth.html',mode=mode)
@app.post('/auth/{mode}')
def auth_post(r:Request,mode:str,email:str=Form(),password:str=Form(),name:str=Form(''),token:str=Form()):
    csrf(r,token); email=email.strip().lower()
    with Session(engine) as db:
        u=db.scalar(select(User).where(User.email==email))
        if mode=='register':
            if u or len(password)<12 or not name.strip() or '@' not in email or len(email)>190 or len(name)>100: raise HTTPException(400,'Invalid registration or email already used')
            u=User(name=name,email=email,password=passwords.hash(password),role='patient'); db.add(u)
            try: db.commit()
            except IntegrityError: raise HTTPException(409,'Email already used')
        elif mode=='login':
            if not u or not passwords.verify(password,u.password): raise HTTPException(401,'Invalid credentials')
        else: raise HTTPException(404)
        r.session.clear(); r.session['uid']=u.id
        return go('/dashboard')
@app.post('/logout')
def logout(r:Request,token:str=Form()):
    csrf(r,token); r.session.clear(); return go('/')
@app.post('/book')
def book(r:Request,slot_id:int=Form(),token:str=Form()):
    csrf(r,token)
    with Session(engine) as db:
        u=require(r,db,'patient'); s=db.get(Slot,slot_id)
        if not s or not future(s): raise HTTPException(400,'Slot unavailable')
        a=Appointment(patient_id=u.id,slot_id=s.id); db.add(a)
        try:
            db.flush(); db.add(Reservation(slot_id=s.id,appointment_id=a.id)); db.commit()
        except IntegrityError: raise HTTPException(409,'Slot already booked')
    return go('/dashboard')
@app.get('/dashboard')
def dashboard(r:Request):
    with Session(engine) as db:
        u=require(r,db,'patient','doctor','admin')
        q=select(Appointment,Slot,Doctor,User).join(Slot,Appointment.slot_id==Slot.id).join(Doctor,Slot.doctor_id==Doctor.id).join(User,Appointment.patient_id==User.id)
        if u.role=='patient': q=q.where(Appointment.patient_id==u.id)
        if u.role=='doctor': q=q.where(Doctor.user_id==u.id)
        return render(r,db,'dashboard.html',rows=db.execute(q.order_by(Slot.day,Slot.start)).all())
@app.post('/appointment/{aid}/cancel')
def cancel(r:Request,aid:int,token:str=Form()):
    csrf(r,token)
    with Session(engine) as db:
        u=require(r,db,'patient','admin'); a=db.scalar(select(Appointment).where(Appointment.id==aid).with_for_update())
        if not a or (u.role=='patient' and a.patient_id!=u.id): raise HTTPException(404)
        if a.status!='booked' or not future(db.get(Slot,a.slot_id)): raise HTTPException(400,'Cannot cancel')
        res=db.get(Reservation,a.slot_id)
        if res and res.appointment_id==a.id: db.delete(res)
        a.status='cancelled'; db.commit()
    return go('/dashboard')
@app.get('/appointment/{aid}/reschedule')
def reschedule_page(r:Request,aid:int):
    with Session(engine) as db:
        u=require(r,db,'patient'); a=db.get(Appointment,aid)
        if not a or a.patient_id!=u.id or a.status!='booked': raise HTTPException(404)
        old=db.get(Slot,a.slot_id)
        slots=[s for s in db.scalars(select(Slot).where(Slot.doctor_id==old.doctor_id).order_by(Slot.day,Slot.start)) if future(s) and not db.get(Reservation,s.id)]
        return render(r,db,'reschedule.html',a=a,slots=slots)
@app.post('/appointment/{aid}/reschedule')
def reschedule(r:Request,aid:int,slot_id:int=Form(),token:str=Form()):
    csrf(r,token)
    with Session(engine) as db:
        u=require(r,db,'patient'); a=db.scalar(select(Appointment).where(Appointment.id==aid).with_for_update())
        if not a or a.patient_id!=u.id or a.status!='booked': raise HTTPException(404)
        old=db.get(Slot,a.slot_id); new=db.get(Slot,slot_id)
        if not new or not future(old) or not future(new) or new.doctor_id!=old.doctor_id: raise HTTPException(400,'Invalid slot')
        try:
            db.delete(db.get(Reservation,old.id)); db.flush(); a.slot_id=new.id; db.add(Reservation(slot_id=new.id,appointment_id=a.id)); db.commit()
        except IntegrityError: raise HTTPException(409,'Slot already booked')
    return go('/dashboard')
@app.get('/admin')
def admin(r:Request):
    with Session(engine) as db:
        require(r,db,'admin'); return render(r,db,'admin.html',departments=allrows(db,Department),doctors=allrows(db,Doctor),facilities=allrows(db,Facility),slots=db.scalars(select(Slot).where(Slot.day>=now().date()).order_by(Slot.day,Slot.start)).all())
@app.post('/admin/{kind}')
def admin_post(r:Request,kind:str,token:str=Form(),name:str=Form(''),description:str=Form(''),department_id:int=Form(0),doctor_id:int=Form(0),qualification:str=Form(''),experience:int=Form(0),fee:int=Form(0),email:str=Form(''),password:str=Form(''),day:date|None=Form(None),start:time|None=Form(None),end:time|None=Form(None),item_id:int=Form(0)):
    csrf(r,token)
    with Session(engine) as db:
        require(r,db,'admin')
        try:
            if kind in ('department','facility'):
                model=Department if kind=='department' else Facility
                obj=db.get(model,item_id) if item_id else model()
                if not obj or not name.strip(): raise HTTPException(400,'Invalid name')
                obj.name=name; obj.description=description; db.add(obj)
            elif kind=='doctor':
                if not db.get(Department,department_id) or fee<0 or experience<0 or not name.strip(): raise HTTPException(400,'Invalid doctor')
                d=db.get(Doctor,item_id) if item_id else None
                if item_id and not d: raise HTTPException(404)
                if not d:
                    if len(password)<12 or '@' not in email: raise HTTPException(400,'Strong password and email required')
                    u=User(name=name,email=email.lower(),password=passwords.hash(password),role='doctor'); db.add(u); db.flush(); d=Doctor(user_id=u.id)
                d.name=name; d.department_id=department_id; d.qualification=qualification; d.experience=experience; d.fee=fee; db.add(d)
            elif kind=='schedule':
                if not db.get(Doctor,doctor_id) or not day or not start or not end or start>=end or start.minute not in (0,30) or end.minute not in (0,30): raise HTTPException(400,'Use valid half-hour schedule')
                t=datetime.combine(day,start); stop=datetime.combine(day,end)
                if t<=now(): raise HTTPException(400,'Schedule must be future')
                while t+timedelta(minutes=30)<=stop:
                    db.add(Slot(doctor_id=doctor_id,day=day,start=t.time())); t+=timedelta(minutes=30)
            elif kind=='remove-slot':
                s=db.get(Slot,item_id)
                if not s or db.scalar(select(Appointment.id).where(Appointment.slot_id==item_id).limit(1)): raise HTTPException(400,'Cannot remove slot with appointment history')
                db.delete(s)
            else: raise HTTPException(404)
            db.commit()
        except IntegrityError: raise HTTPException(409,'Duplicate or conflicting record')
    return go('/admin')
