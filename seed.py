from main import *
Base.metadata.create_all(engine)
with Session(engine) as db:
    if db.scalar(select(User.id).limit(1)): raise SystemExit('Database already seeded')
    for key in ('ADMIN_PASSWORD','DOCTOR_PASSWORD'):
        if len(os.environ.get(key,''))<12 or os.environ[key].startswith('replace-'): raise SystemExit('Set strong '+key)
    db.add(User(name='Administrator',email='admin@example.test',password=passwords.hash(os.environ['ADMIN_PASSWORD']),role='admin'))
    for i,(dept,doc) in enumerate([('Cardiology','Arjun Sharma'),('Neurology','Rahul Das'),('Orthopedics','Vikram Singh'),('Dermatology','Ananya Roy'),('Pediatrics','Meera Rao'),('Gynecology','Priya Patel'),('General Medicine','Sneha Das'),('ENT','Kiran Kumar'),('Dentistry','Neha Singh'),('Ophthalmology','Ravi Rao'),('Gastroenterology','Amit Roy'),('Urology','Dev Patel')]):
        dep=Department(name=dept,description='Consultation and specialist care in '+dept); u=User(name='Dr. '+doc,email=f'doctor{i+1}@example.test',password=passwords.hash(os.environ['DOCTOR_PASSWORD']),role='doctor'); db.add_all([dep,u]); db.flush()
        d=Doctor(user_id=u.id,department_id=dep.id,name=u.name,qualification='MBBS, specialist (demo)',experience=8+i%7,fee=400+i*25); db.add(d); db.flush()
        for offset in range(1,31):
            day=now().date()+timedelta(days=offset)
            if day.weekday()==6 or (day.weekday()+i)%3==0: continue
            for hour in (9,10,11,14,15):
                for minute in (0,30): db.add(Slot(doctor_id=d.id,day=day,start=time(hour,minute)))
    for n in ['Emergency care','ICU','Diagnostic laboratory','MRI and CT','Pharmacy','Operation theatre','Ambulance']:
        db.add(Facility(name=n,description='Sample '+n+' facility information.'))
    db.commit()
print('Demo database initialized')
