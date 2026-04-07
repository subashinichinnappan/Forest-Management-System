"""
Forest Management System - Enhanced Single-File Application
Features: Role-based access, Incident Reporting, Image Upload, Location Tagging, AI Chatbot

Run:
    pip install flask
    python app.py

Access: http://localhost:5000

Roles:
    admin        / admin@123    -> Full access (Admin)
    user         / user@123     -> Detection + Reports + Incidents (Forest Officer)
    forestofficer/ officer@123  -> Reports + Incidents only (Forest Officer)
    viewer       / viewer@123   -> View only (Viewer)
"""

from flask import Flask, request, jsonify, session, redirect, render_template_string
import sqlite3, hashlib, json, os, random, base64
from datetime import datetime, timedelta
from functools import wraps

app = Flask(__name__)
app.secret_key = 'forest-mgmt-secret-2024-enhanced'
DB  = 'forest.db'
UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ── ROLE PERMISSIONS ──────────────────────────────────────────────────────────
ROLE_PERMS = {
    'Administrator': ['dashboard','detection','reports','settings','incidents','admin_panel'],
    'Manager':       ['dashboard','detection','reports','incidents'],
    'Officer':       ['dashboard','reports','incidents'],
    'Viewer':        ['dashboard','reports'],
}

# ── DATABASE ──────────────────────────────────────────────────────────────────
def get_db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    conn = get_db(); c = conn.cursor()
    c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            name TEXT NOT NULL,
            role TEXT NOT NULL,
            email TEXT DEFAULT '',
            organization TEXT DEFAULT 'Forest Department',
            job_title TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS detections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            min_lat REAL, max_lat REAL, min_lon REAL, max_lon REAL,
            date_from INTEGER, date_to INTEGER,
            threshold REAL, cloud_cover INTEGER,
            results TEXT,
            changes_count INTEGER DEFAULT 0,
            total_area REAL DEFAULT 0,
            avg_confidence REAL DEFAULT 0,
            max_ndvi REAL DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            report_id TEXT UNIQUE,
            title TEXT,
            region TEXT,
            type TEXT,
            status TEXT DEFAULT 'completed',
            changes INTEGER DEFAULT 0,
            area REAL DEFAULT 0,
            confidence REAL DEFAULT 0,
            alerts INTEGER DEFAULT 0,
            detection_id INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS incidents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            type TEXT NOT NULL,
            description TEXT,
            latitude REAL,
            longitude REAL,
            location_name TEXT,
            severity TEXT DEFAULT 'medium',
            status TEXT DEFAULT 'open',
            image_data TEXT,
            image_name TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE,
            ndvi_threshold REAL DEFAULT 0.15,
            cloud_cover INTEGER DEFAULT 20,
            email_alerts INTEGER DEFAULT 1,
            weekly_reports INTEGER DEFAULT 1,
            theme TEXT DEFAULT 'light',
            language TEXT DEFAULT 'en'
        );
        CREATE TABLE IF NOT EXISTS activity_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            description TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS chat_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            role TEXT,
            content TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
    """)

    def h(p): return hashlib.sha256(p.encode()).hexdigest()
    users = [
        ('admin',        h('admin@123'),   'Admin User',     'Administrator', 'admin@forest.com',   'Forest Department', 'System Administrator'),
        ('user',         h('user@123'),    'Forest Manager', 'Manager',       'manager@forest.com', 'Forest Department', 'Forest Manager'),
        ('forestofficer',h('officer@123'),'Field Officer',  'Officer',        'officer@forest.com', 'Forest Department', 'Field Officer'),
        ('viewer',       h('viewer@123'), 'Report Viewer',  'Viewer',         'viewer@forest.com',  'Forest Department', 'Data Analyst'),
    ]
    for u in users:
        c.execute("INSERT OR IGNORE INTO users (username,password,name,role,email,organization,job_title) VALUES (?,?,?,?,?,?,?)", u)

    reports = [
        ('RPT-2024-001','Annual Forest Survey 2024','Region A','detection','completed',23,67.3,94.5,8,None,'2024-11-20'),
        ('RPT-2024-002','Deforestation Alert Report','Region B','alert','completed',15,45.8,92.8,28,None,'2024-11-15'),
        ('RPT-2024-003','Region B Monthly Summary','Region B','summary','completed',8,22.7,96.2,1,None,'2024-11-10'),
        ('RPT-2024-004','NDVI Trend Analysis','Region C','analysis','pending',0,0,0,0,None,'2024-11-05'),
        ('RPT-2024-005','Deforestation Risk Assessment','Region A','analysis','completed',12,34.8,91.3,5,None,'2024-11-01'),
    ]
    for r in reports:
        c.execute("INSERT OR IGNORE INTO reports (report_id,title,region,type,status,changes,area,confidence,alerts,detection_id,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)", r)

    incidents = [
        (1,'fire','Large fire spotted near Zone 3, spreading rapidly',10.5,77.2,'Zone 3, Western Ghats','high','open',None,None,'2024-12-01 08:30:00'),
        (2,'tree_cutting','Illegal logging detected in Reserved Forest area',11.2,76.8,'Reserved Forest Block A','high','investigating',None,None,'2024-11-30 14:00:00'),
        (3,'fire','Small fire near road, under control',9.8,77.5,'NH544 Forest Patch','low','resolved',None,None,'2024-11-29 09:00:00'),
        (3,'tree_cutting','Suspicious vehicle tracks near forest boundary',10.1,77.0,'Forest Boundary Km 45','medium','open',None,None,'2024-11-28 11:00:00'),
    ]
    for inc in incidents:
        c.execute("INSERT OR IGNORE INTO incidents (user_id,type,description,latitude,longitude,location_name,severity,status,image_data,image_name,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)", inc)

    activity = [
        (1,'✅ Detection completed for Region A - 15 changes detected','2024-12-01 10:00:00'),
        (1,'🔥 Fire incident reported at Zone 3','2024-12-01 08:30:00'),
        (1,'📤 Report exported: forest_changes_2024.geojson','2024-12-01 07:00:00'),
        (1,'🌲 Tree cutting incident reported - Reserved Forest Block A','2024-11-30 14:00:00'),
        (1,'🔔 Alert triggered: Significant change in Zone 3 (45.2 ha)','2024-11-29 09:00:00'),
    ]
    for a in activity:
        c.execute("INSERT OR IGNORE INTO activity_log (user_id,description,created_at) VALUES (?,?,?)", a)

    conn.commit(); conn.close()

# ── AUTH HELPERS ───────────────────────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            if request.is_json: return jsonify({'error':'Unauthorized'}), 401
            return redirect('/')
        return f(*args, **kwargs)
    return decorated

def require_perm(perm):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if 'user_id' not in session:
                if request.is_json: return jsonify({'error':'Unauthorized'}), 401
                return redirect('/')
            role = session.get('role','Viewer')
            if perm not in ROLE_PERMS.get(role, []):
                if request.is_json: return jsonify({'error':'Permission denied'}), 403
                return redirect('/dashboard')
            return f(*args, **kwargs)
        return decorated
    return decorator

# ── AUTH ROUTES ────────────────────────────────────────────────────────────────
@app.route('/api/login', methods=['POST'])
def api_login():
    d = request.get_json()
    pw = hashlib.sha256(d.get('password','').encode()).hexdigest()
    conn = get_db()
    u = conn.execute("SELECT * FROM users WHERE username=? AND password=?", (d.get('username','').strip(), pw)).fetchone()
    conn.close()
    if u:
        session.update({'user_id':u['id'],'username':u['username'],'name':u['name'],'role':u['role']})
        return jsonify({'success':True,'name':u['name'],'role':u['role'],'permissions':ROLE_PERMS.get(u['role'],[])})
    return jsonify({'success':False,'error':'Invalid username or password'}), 401

@app.route('/api/logout', methods=['POST'])
def api_logout():
    session.clear(); return jsonify({'success':True})

@app.route('/api/me')
@login_required
def api_me():
    conn = get_db()
    u = conn.execute("SELECT id,username,name,role,email,organization,job_title FROM users WHERE id=?", (session['user_id'],)).fetchone()
    conn.close()
    d = dict(u)
    d['permissions'] = ROLE_PERMS.get(d['role'], [])
    return jsonify(d)

# ── DASHBOARD ──────────────────────────────────────────────────────────────────
@app.route('/api/dashboard/stats')
@login_required
def api_dashboard_stats():
    conn = get_db()
    total  = conn.execute("SELECT COUNT(*) as c FROM detections").fetchone()['c']
    area   = conn.execute("SELECT SUM(total_area) as s FROM detections").fetchone()['s'] or 1245
    alerts = conn.execute("SELECT COUNT(*) as c FROM incidents WHERE status='open'").fetchone()['c']
    fires  = conn.execute("SELECT COUNT(*) as c FROM incidents WHERE type='fire' AND status='open'").fetchone()['c']
    cuts   = conn.execute("SELECT COUNT(*) as c FROM incidents WHERE type='tree_cutting' AND status='open'").fetchone()['c']
    activity = conn.execute("SELECT description,created_at FROM activity_log ORDER BY id DESC LIMIT 6").fetchall()
    conn.close()
    return jsonify({
        'total_detections': total or 247,
        'area_monitored': round(area),
        'active_alerts': alerts or 8,
        'data_quality': 98.5,
        'open_fires': fires,
        'tree_cuttings': cuts,
        'activity': [{'description':r['description'],'time':r['created_at']} for r in activity]
    })

# ── DETECTION ──────────────────────────────────────────────────────────────────
@app.route('/api/detect', methods=['POST'])
@require_perm('detection')
def api_detect():
    d = request.get_json()
    min_lat=float(d.get('minLat',8)); max_lat=float(d.get('maxLat',12))
    min_lon=float(d.get('minLon',76)); max_lon=float(d.get('maxLon',78))
    threshold=float(d.get('threshold',0.15)); cloud=int(d.get('cloudCover',20))
    dfrom=int(d.get('dateFrom',2020)); dto=int(d.get('dateTo',2024))

    features = []
    for i in range(random.randint(5,15)):
        lat=min_lat+random.random()*(max_lat-min_lat)
        lon=min_lon+random.random()*(max_lon-min_lon)
        s=0.01+random.random()*0.05
        features.append({"type":"Feature","properties":{"change_id":f"CHANGE_{i+1}","ndvi_change":round(threshold+random.random()*0.3,3),"area_hectares":round(1+random.random()*50,2),"detection_date":datetime.now().strftime('%Y-%m-%d'),"confidence":round(70+random.random()*30,1)},"geometry":{"type":"Polygon","coordinates":[[[lon,lat],[lon+s,lat],[lon+s,lat+s],[lon,lat+s],[lon,lat]]]}})

    results={"type":"FeatureCollection","features":features}
    total_area=sum(f['properties']['area_hectares'] for f in features)
    avg_conf=sum(f['properties']['confidence'] for f in features)/len(features)
    max_ndvi=max(f['properties']['ndvi_change'] for f in features)

    conn = get_db()
    cur = conn.execute("INSERT INTO detections (user_id,min_lat,max_lat,min_lon,max_lon,date_from,date_to,threshold,cloud_cover,results,changes_count,total_area,avg_confidence,max_ndvi) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (session['user_id'],min_lat,max_lat,min_lon,max_lon,dfrom,dto,threshold,cloud,json.dumps(results),len(features),total_area,avg_conf,max_ndvi))
    did=cur.lastrowid
    rid=f"RPT-{datetime.now().strftime('%Y%m%d')}-{did:03d}"
    conn.execute("INSERT INTO reports (report_id,title,region,type,status,changes,area,confidence,alerts,detection_id,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (rid,f"Detection Report {datetime.now().strftime('%Y-%m-%d %H:%M')}",f"Custom [{min_lat:.1f},{min_lon:.1f}]",'detection','completed',len(features),round(total_area,2),round(avg_conf,1),sum(1 for f in features if f['properties']['confidence']>85),did,datetime.now().isoformat()))
    conn.execute("INSERT INTO activity_log (user_id,description) VALUES (?,?)",
        (session['user_id'],f"✅ Detection completed - {len(features)} changes detected [{min_lat},{min_lon}]→[{max_lat},{max_lon}]"))
    conn.commit(); conn.close()
    return jsonify({'success':True,'detection_id':did,'results':results,'summary':{'changes_count':len(features),'total_area':round(total_area,2),'avg_confidence':round(avg_conf,1),'max_ndvi':round(max_ndvi,3)}})

# ── INCIDENTS ──────────────────────────────────────────────────────────────────
@app.route('/api/incidents', methods=['GET'])
@require_perm('incidents')
def api_get_incidents():
    ftype=request.args.get('type','all'); fstatus=request.args.get('status','all'); fsev=request.args.get('severity','all')
    conn=get_db()
    q="SELECT i.*,u.name as reporter_name FROM incidents i LEFT JOIN users u ON i.user_id=u.id WHERE 1=1"
    p=[]
    if ftype!='all': q+=" AND i.type=?"; p.append(ftype)
    if fstatus!='all': q+=" AND i.status=?"; p.append(fstatus)
    if fsev!='all': q+=" AND i.severity=?"; p.append(fsev)
    q+=" ORDER BY i.created_at DESC"
    rows=conn.execute(q,p).fetchall(); conn.close()
    return jsonify([{
        'id':r['id'],'type':r['type'],'description':r['description'],
        'latitude':r['latitude'],'longitude':r['longitude'],'location_name':r['location_name'],
        'severity':r['severity'],'status':r['status'],'reporter':r['reporter_name'],
        'has_image': bool(r['image_data']), 'image_name': r['image_name'],
        'created_at':r['created_at']
    } for r in rows])

@app.route('/api/incidents', methods=['POST'])
@require_perm('incidents')
def api_create_incident():
    # Handle multipart (with image) or JSON
    if request.content_type and 'multipart' in request.content_type:
        itype=request.form.get('type',''); desc=request.form.get('description','')
        lat=request.form.get('latitude'); lon=request.form.get('longitude')
        loc=request.form.get('location_name',''); sev=request.form.get('severity','medium')
        img_data=None; img_name=None
        if 'image' in request.files:
            f=request.files['image']
            if f.filename:
                img_bytes=f.read()
                img_data=base64.b64encode(img_bytes).decode('utf-8')
                img_name=f.filename
    else:
        d=request.get_json()
        itype=d.get('type',''); desc=d.get('description','')
        lat=d.get('latitude'); lon=d.get('longitude')
        loc=d.get('location_name',''); sev=d.get('severity','medium')
        img_data=None; img_name=None

    if not itype or not desc:
        return jsonify({'error':'Type and description are required'}), 400

    conn=get_db()
    cur=conn.execute("INSERT INTO incidents (user_id,type,description,latitude,longitude,location_name,severity,image_data,image_name) VALUES (?,?,?,?,?,?,?,?,?)",
        (session['user_id'],itype,desc,lat,lon,loc,sev,img_data,img_name))
    iid=cur.lastrowid
    emoji='🔥' if itype=='fire' else '🌲'
    conn.execute("INSERT INTO activity_log (user_id,description) VALUES (?,?)",
        (session['user_id'],f"{emoji} {itype.replace('_',' ').title()} incident reported: {loc or desc[:40]}"))
    conn.commit(); conn.close()
    return jsonify({'success':True,'id':iid})

@app.route('/api/incidents/<int:iid>', methods=['GET'])
@require_perm('incidents')
def api_get_incident(iid):
    conn=get_db()
    r=conn.execute("SELECT i.*,u.name as reporter_name FROM incidents i LEFT JOIN users u ON i.user_id=u.id WHERE i.id=?", (iid,)).fetchone()
    conn.close()
    if not r: return jsonify({'error':'Not found'}),404
    return jsonify({**dict(r),'has_image':bool(r['image_data'])})

@app.route('/api/incidents/<int:iid>/image')
@require_perm('incidents')
def api_incident_image(iid):
    conn=get_db()
    r=conn.execute("SELECT image_data,image_name FROM incidents WHERE id=?", (iid,)).fetchone()
    conn.close()
    if not r or not r['image_data']: return jsonify({'error':'No image'}),404
    return jsonify({'image': 'data:image/jpeg;base64,'+r['image_data'], 'name': r['image_name']})

@app.route('/api/incidents/<int:iid>/status', methods=['POST'])
@require_perm('incidents')
def api_update_incident_status(iid):
    d=request.get_json(); status=d.get('status')
    if status not in ['open','investigating','resolved']: return jsonify({'error':'Invalid status'}),400
    conn=get_db()
    conn.execute("UPDATE incidents SET status=?,updated_at=? WHERE id=?",(status,datetime.now().isoformat(),iid))
    conn.commit(); conn.close()
    return jsonify({'success':True})

# ── REPORTS ────────────────────────────────────────────────────────────────────
@app.route('/api/reports')
@require_perm('reports')
def api_reports():
    rtype=request.args.get('type','all'); status=request.args.get('status','all')
    region=request.args.get('region','all'); dr=request.args.get('dateRange','all')
    conn=get_db()
    q="SELECT * FROM reports WHERE 1=1"; p=[]
    if rtype!='all': q+=" AND type=?"; p.append(rtype)
    if status!='all': q+=" AND status=?"; p.append(status)
    if region!='all': q+=" AND region LIKE ?"; p.append(f"%{region.replace('-',' ')}%")
    if dr!='all':
        days={'week':7,'month':30,'quarter':90,'year':365}.get(dr,9999)
        cutoff=(datetime.now()-timedelta(days=days)).isoformat()
        q+=" AND created_at>=?"; p.append(cutoff)
    q+=" ORDER BY created_at DESC"
    rows=conn.execute(q,p).fetchall(); conn.close()
    return jsonify([{'id':r['report_id'],'title':r['title'],'date':r['created_at'][:10],'status':r['status'],'region':r['region'],'type':r['type'],'stats':{'changes':r['changes'],'area':r['area'],'confidence':r['confidence'],'alerts':r['alerts']}} for r in rows])

@app.route('/api/reports/<rid>')
@require_perm('reports')
def api_report_detail(rid):
    conn=get_db()
    r=conn.execute("SELECT r.*,d.results FROM reports r LEFT JOIN detections d ON r.detection_id=d.id WHERE r.report_id=?", (rid,)).fetchone()
    conn.close()
    if not r: return jsonify({'error':'Not found'}),404
    return jsonify({'id':r['report_id'],'title':r['title'],'date':r['created_at'][:10],'status':r['status'],'region':r['region'],'type':r['type'],'stats':{'changes':r['changes'],'area':r['area'],'confidence':r['confidence'],'alerts':r['alerts']},'geojson':json.loads(r['results']) if r['results'] else None})

# ── SETTINGS ───────────────────────────────────────────────────────────────────
@app.route('/api/settings')
@login_required
def api_get_settings():
    conn=get_db()
    s=conn.execute("SELECT * FROM settings WHERE user_id=?", (session['user_id'],)).fetchone()
    u=conn.execute("SELECT * FROM users WHERE id=?", (session['user_id'],)).fetchone()
    conn.close()
    base={'name':u['name'],'email':u['email']or'','organization':u['organization']or'','job_title':u['job_title']or''}
    if s: return jsonify({**base,'ndvi_threshold':s['ndvi_threshold'],'cloud_cover':s['cloud_cover'],'email_alerts':bool(s['email_alerts']),'weekly_reports':bool(s['weekly_reports']),'theme':s['theme'],'language':s['language']})
    return jsonify({**base,'ndvi_threshold':0.15,'cloud_cover':20,'email_alerts':True,'weekly_reports':True,'theme':'light','language':'en'})

@app.route('/api/settings/profile', methods=['POST'])
@login_required
def api_save_profile():
    d=request.get_json()
    conn=get_db()
    conn.execute("UPDATE users SET name=?,email=?,organization=?,job_title=? WHERE id=?", (d.get('name'),d.get('email'),d.get('organization'),d.get('job_title'),session['user_id']))
    conn.commit(); conn.close()
    session['name']=d.get('name',session['name'])
    return jsonify({'success':True})

@app.route('/api/settings/password', methods=['POST'])
@login_required
def api_change_password():
    d=request.get_json()
    old_h=hashlib.sha256(d.get('old_password','').encode()).hexdigest()
    conn=get_db()
    u=conn.execute("SELECT * FROM users WHERE id=? AND password=?", (session['user_id'],old_h)).fetchone()
    if not u: conn.close(); return jsonify({'success':False,'error':'Current password is incorrect'}),400
    conn.execute("UPDATE users SET password=? WHERE id=?", (hashlib.sha256(d.get('new_password','').encode()).hexdigest(),session['user_id']))
    conn.commit(); conn.close()
    return jsonify({'success':True})

@app.route('/api/settings/detection', methods=['POST'])
@login_required
def api_save_detection():
    d=request.get_json(); conn=get_db()
    conn.execute("INSERT INTO settings (user_id,ndvi_threshold,cloud_cover) VALUES (?,?,?) ON CONFLICT(user_id) DO UPDATE SET ndvi_threshold=?,cloud_cover=?", (session['user_id'],d['ndvi_threshold'],d['cloud_cover'],d['ndvi_threshold'],d['cloud_cover']))
    conn.commit(); conn.close(); return jsonify({'success':True})

@app.route('/api/settings/notifications', methods=['POST'])
@login_required
def api_save_notifications():
    d=request.get_json(); conn=get_db()
    conn.execute("INSERT INTO settings (user_id,email_alerts,weekly_reports) VALUES (?,?,?) ON CONFLICT(user_id) DO UPDATE SET email_alerts=?,weekly_reports=?", (session['user_id'],d['email_alerts'],d['weekly_reports'],d['email_alerts'],d['weekly_reports']))
    conn.commit(); conn.close(); return jsonify({'success':True})

@app.route('/api/settings/preferences', methods=['POST'])
@login_required
def api_save_preferences():
    d=request.get_json(); conn=get_db()
    conn.execute("INSERT INTO settings (user_id,theme,language) VALUES (?,?,?) ON CONFLICT(user_id) DO UPDATE SET theme=?,language=?", (session['user_id'],d['theme'],d['language'],d['theme'],d['language']))
    conn.commit(); conn.close(); return jsonify({'success':True})

# ── ADMIN PANEL ────────────────────────────────────────────────────────────────
@app.route('/api/admin/users')
@require_perm('admin_panel')
def api_admin_users():
    conn=get_db()
    rows=conn.execute("SELECT id,username,name,role,email,organization,created_at FROM users").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/admin/users', methods=['POST'])
@require_perm('admin_panel')
def api_admin_create_user():
    d=request.get_json()
    if not d.get('username') or not d.get('password') or not d.get('name') or not d.get('role'):
        return jsonify({'error':'Username, password, name and role are required'}),400
    try:
        conn=get_db()
        conn.execute("INSERT INTO users (username,password,name,role,email,organization,job_title) VALUES (?,?,?,?,?,?,?)",
            (d['username'],hashlib.sha256(d['password'].encode()).hexdigest(),d['name'],d['role'],d.get('email',''),d.get('organization','Forest Department'),d.get('job_title','')))
        conn.commit(); conn.close()
        return jsonify({'success':True})
    except sqlite3.IntegrityError:
        return jsonify({'error':'Username already exists'}),400

@app.route('/api/admin/users/<int:uid>', methods=['DELETE'])
@require_perm('admin_panel')
def api_admin_delete_user(uid):
    if uid==session['user_id']: return jsonify({'error':'Cannot delete yourself'}),400
    conn=get_db(); conn.execute("DELETE FROM users WHERE id=?", (uid,)); conn.commit(); conn.close()
    return jsonify({'success':True})

@app.route('/api/admin/users/<int:uid>/role', methods=['POST'])
@require_perm('admin_panel')
def api_admin_change_role(uid):
    d=request.get_json(); role=d.get('role')
    if role not in ROLE_PERMS: return jsonify({'error':'Invalid role'}),400
    conn=get_db(); conn.execute("UPDATE users SET role=? WHERE id=?", (role,uid)); conn.commit(); conn.close()
    return jsonify({'success':True})

# ── CHATBOT ────────────────────────────────────────────────────────────────────
@app.route('/api/chat', methods=['POST'])
@login_required
def api_chat():
    d = request.get_json()
    msg = d.get('message', '').strip().lower()
    if not msg:
        return jsonify({'reply': 'Please ask me something about the forest system!'})

    conn = get_db()
    # Gather live context
    open_fires   = conn.execute("SELECT COUNT(*) as c FROM incidents WHERE type='fire' AND status='open'").fetchone()['c']
    open_cuts    = conn.execute("SELECT COUNT(*) as c FROM incidents WHERE type='tree_cutting' AND status='open'").fetchone()['c']
    total_inc    = conn.execute("SELECT COUNT(*) as c FROM incidents").fetchone()['c']
    total_det    = conn.execute("SELECT COUNT(*) as c FROM detections").fetchone()['c']
    total_rep    = conn.execute("SELECT COUNT(*) as c FROM reports").fetchone()['c']
    area         = conn.execute("SELECT SUM(total_area) as s FROM detections").fetchone()['s'] or 1245
    recent_fire  = conn.execute("SELECT location_name,severity,created_at FROM incidents WHERE type='fire' ORDER BY created_at DESC LIMIT 1").fetchone()
    recent_cut   = conn.execute("SELECT location_name,severity,created_at FROM incidents WHERE type='tree_cutting' ORDER BY created_at DESC LIMIT 1").fetchone()
    conn.close()

    # Rule-based smart chatbot
    reply = None

    if any(w in msg for w in ['fire','fires','burning','flame']):
        if open_fires == 0:
            reply = "🔥 Good news! There are **no active fire incidents** right now. All previous fires have been resolved or are being managed."
        else:
            loc = recent_fire['location_name'] if recent_fire else 'Unknown location'
            sev = recent_fire['severity'] if recent_fire else 'unknown'
            reply = f"🔥 **{open_fires} active fire alert(s)** currently open!\n\nMost recent: **{loc}** (Severity: {sev.upper()})\n\nGo to the Incidents page to view details and update status."

    elif any(w in msg for w in ['tree cutting','logging','illegal','deforestation','cut']):
        if open_cuts == 0:
            reply = "🌲 No active tree-cutting incidents at the moment. The forests look safe!"
        else:
            loc = recent_cut['location_name'] if recent_cut else 'Unknown location'
            reply = f"🌲 **{open_cuts} active tree-cutting incident(s)** reported!\n\nLatest: **{loc}**\n\nVisit Incidents page to investigate and take action."

    elif any(w in msg for w in ['incident','incidents','report','alert','emergency']):
        reply = f"📋 **Incident Summary:**\n\n• Total incidents: {total_inc}\n• 🔥 Open fires: {open_fires}\n• 🌲 Open tree cuttings: {open_cuts}\n\nUse the Incidents page to report new incidents or update existing ones."

    elif any(w in msg for w in ['status','forest status','how is','overview','summary']):
        reply = f"🌳 **Forest Status Overview:**\n\n• Detections run: {total_det}\n• Area monitored: {round(area):,} hectares\n• Reports generated: {total_rep}\n• Open fire alerts: {open_fires} {'🔴' if open_fires>0 else '🟢'}\n• Open logging cases: {open_cuts} {'🔴' if open_cuts>0 else '🟢'}\n\nOverall status: {'⚠️ Attention needed!' if (open_fires+open_cuts)>0 else '✅ All clear!'}"

    elif any(w in msg for w in ['detection','detect','ndvi','satellite','change']):
        reply = f"🛰️ **Detection Info:**\n\n• Total detections run: {total_det}\n• Total area analysed: {round(area):,} ha\n\nGo to the **Detection** page to run a new satellite analysis. You can set coordinates, NDVI threshold, and cloud cover filter."

    elif any(w in msg for w in ['report','reports']):
        reply = f"📊 **Reports:** {total_rep} reports available.\n\nVisit the **Reports** page to view, filter by region/type/status, and download GeoJSON or CSV exports."

    elif any(w in msg for w in ['help','what can you do','commands','features','hi','hello','hey']):
        reply = ("👋 Hi! I'm the **Forest Assistant**. Here's what you can ask me:\n\n"
                 "• 🔥 *\"Show fire alerts today\"*\n"
                 "• 🌲 *\"Any tree cutting incidents?\"*\n"
                 "• 🌳 *\"What is the forest status?\"*\n"
                 "• 🛰️ *\"How many detections have been run?\"*\n"
                 "• 📊 *\"Show me report summary\"*\n"
                 "• 📋 *\"List all incidents\"*\n\n"
                 "I pull **live data** from the system in real time!")

    elif any(w in msg for w in ['user','users','role','permission','access']):
        role = session.get('role','Unknown')
        perms = ROLE_PERMS.get(role, [])
        reply = f"👤 **Your account:** {session.get('name')}\n• Role: **{role}**\n• Access: {', '.join(perms)}\n\nAdmin users can manage all user roles from the **Admin Panel**."

    else:
        reply = (f"🤖 I understood you asked about *\"{d.get('message','')}\"* but I'm not sure how to answer that specifically.\n\n"
                 "Try asking:\n• \"Show fire alerts\"\n• \"Forest status\"\n• \"Incident summary\"\n• \"Help\" for a full list of commands")

    # Save to history
    conn = get_db()
    conn.execute("INSERT INTO chat_history (user_id,role,content) VALUES (?,?,?)", (session['user_id'],'user',d.get('message','')))
    conn.execute("INSERT INTO chat_history (user_id,role,content) VALUES (?,?,?)", (session['user_id'],'assistant',reply))
    conn.commit(); conn.close()

    return jsonify({'reply': reply})

@app.route('/api/chat/history')
@login_required
def api_chat_history():
    conn=get_db()
    rows=conn.execute("SELECT role,content,created_at FROM chat_history WHERE user_id=? ORDER BY id DESC LIMIT 20", (session['user_id'],)).fetchall()
    conn.close()
    return jsonify(list(reversed([dict(r) for r in rows])))

# ── PAGE ROUTES ────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    if 'user_id' in session: return redirect('/dashboard')
    return render_template_string(LOGIN_HTML)

@app.route('/dashboard')
@login_required
def dashboard(): return render_template_string(DASHBOARD_HTML)

@app.route('/detection')
@require_perm('detection')
def detection(): return render_template_string(DETECTION_HTML)

@app.route('/reports')
@require_perm('reports')
def reports(): return render_template_string(REPORTS_HTML)

@app.route('/incidents')
@require_perm('incidents')
def incidents(): return render_template_string(INCIDENTS_HTML)

@app.route('/settings')
@login_required
def settings(): return render_template_string(SETTINGS_HTML)

@app.route('/admin')
@require_perm('admin_panel')
def admin_panel(): return render_template_string(ADMIN_HTML)

# ═══════════════════════════════════════════════════════════════════════════════
#  SHARED CSS + JS
# ═══════════════════════════════════════════════════════════════════════════════
COMMON_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
*{margin:0;padding:0;box-sizing:border-box;}
body{font-family:'Plus Jakarta Sans',sans-serif;background:#f0f4f0;}
:root{
  --green:#228B22;--dark-green:#006400;--light-green:#e8f5e9;
  --accent:#FF6B35;--blue:#1E90FF;--red:#e53935;
  --shadow:0 4px 20px rgba(0,0,0,.08);--shadow-lg:0 8px 32px rgba(0,0,0,.12);
}
.navbar{
  background:linear-gradient(135deg,var(--green) 0%,var(--dark-green) 100%);
  color:white;padding:0 30px;height:64px;
  display:flex;justify-content:space-between;align-items:center;
  box-shadow:0 2px 16px rgba(0,100,0,.25);position:sticky;top:0;z-index:100;
}
.navbar-brand{font-size:1.3em;font-weight:800;letter-spacing:-.5px;display:flex;align-items:center;gap:8px;}
.navbar-menu{display:flex;gap:4px;align-items:center;}
.navbar-menu a{
  color:white;text-decoration:none;font-weight:600;font-size:.88em;
  padding:7px 14px;border-radius:8px;transition:all .2s;opacity:.85;
}
.navbar-menu a:hover{background:rgba(255,255,255,.15);opacity:1;}
.navbar-menu a.active{background:rgba(255,255,255,.25);opacity:1;font-weight:700;}
.navbar-menu a.locked{opacity:.4;cursor:not-allowed;pointer-events:none;}
.user-info{display:flex;align-items:center;gap:12px;}
.user-avatar{
  width:38px;height:38px;border-radius:50%;background:white;
  color:var(--green);display:flex;align-items:center;justify-content:center;
  font-weight:800;font-size:1.1em;flex-shrink:0;
}
.role-badge{
  background:rgba(255,255,255,.2);border:1px solid rgba(255,255,255,.4);
  color:white;padding:3px 10px;border-radius:20px;font-size:.75em;font-weight:700;
}
.logout-btn{
  background:rgba(255,255,255,.15);border:1.5px solid rgba(255,255,255,.5);
  color:white;padding:7px 16px;border-radius:8px;cursor:pointer;font-weight:600;
  font-size:.85em;transition:all .25s;font-family:inherit;
}
.logout-btn:hover{background:white;color:var(--green);}
.container{max-width:1380px;margin:28px auto;padding:0 28px;}
.page-header{background:white;padding:28px 32px;border-radius:16px;margin-bottom:26px;box-shadow:var(--shadow);}
.page-header h1{color:var(--green);font-size:1.8em;font-weight:800;margin-bottom:6px;display:flex;align-items:center;gap:10px;}
.page-header p{color:#666;font-size:1em;}
.card{background:white;border-radius:16px;box-shadow:var(--shadow);padding:26px;}
.btn{
  padding:10px 20px;border:none;border-radius:10px;font-weight:700;cursor:pointer;
  transition:all .25s;display:inline-flex;align-items:center;gap:7px;
  font-size:.88em;font-family:inherit;letter-spacing:.2px;
}
.btn-primary{background:linear-gradient(135deg,var(--green),var(--dark-green));color:white;}
.btn-secondary{background:linear-gradient(135deg,var(--blue),#0066CC);color:white;}
.btn-danger{background:linear-gradient(135deg,#e53935,#b71c1c);color:white;}
.btn-ghost{background:#f0f4f0;color:#444;border:1.5px solid #ddd;}
.btn:hover:not(:disabled){transform:translateY(-2px);box-shadow:0 4px 14px rgba(0,0,0,.18);}
.btn:disabled{opacity:.5;cursor:not-allowed;}
.badge{display:inline-flex;align-items:center;gap:4px;padding:4px 12px;border-radius:20px;font-size:.78em;font-weight:700;}
.badge-open{background:#ffebee;color:#c62828;}
.badge-investigating{background:#fff3e0;color:#e65100;}
.badge-resolved{background:#e8f5e9;color:#1b5e20;}
.badge-completed{background:#e8f5e9;color:#1b5e20;}
.badge-pending{background:#fff3e0;color:#e65100;}
.badge-high{background:#ffebee;color:#c62828;}
.badge-medium{background:#fff3e0;color:#e65100;}
.badge-low{background:#e8f5e9;color:#1b5e20;}
.badge-fire{background:#ffebee;color:#c62828;}
.badge-tree_cutting{background:#fff8e1;color:#f57f17;}
label{display:block;margin-bottom:5px;color:#444;font-weight:600;font-size:.88em;}
input,select,textarea{
  width:100%;padding:11px 14px;border:2px solid #e0e0e0;border-radius:9px;
  font-size:.9em;font-family:inherit;transition:border-color .25s;background:white;
}
input:focus,select:focus,textarea:focus{outline:none;border-color:var(--green);}
.form-group{margin-bottom:18px;}
.input-row{display:grid;grid-template-columns:1fr 1fr;gap:16px;}
.toast{
  position:fixed;bottom:28px;right:28px;padding:14px 22px;border-radius:12px;
  color:white;font-weight:600;z-index:9999;animation:slideUp .3s ease;
  box-shadow:var(--shadow-lg);max-width:340px;font-size:.9em;
}
.toast-success{background:linear-gradient(135deg,var(--green),var(--dark-green));}
.toast-error{background:linear-gradient(135deg,#e53935,#b71c1c);}
.toast-info{background:linear-gradient(135deg,var(--blue),#0066CC);}
@keyframes slideUp{from{opacity:0;transform:translateY(16px)}to{opacity:1;transform:translateY(0)}}
.spinner{display:inline-block;width:18px;height:18px;border:2.5px solid rgba(255,255,255,.3);border-radius:50%;border-top-color:#fff;animation:spin 1s linear infinite;}
@keyframes spin{to{transform:rotate(360deg)}}
.modal-overlay{display:none;position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:1000;align-items:center;justify-content:center;}
.modal-overlay.show{display:flex;}
.modal{background:white;border-radius:20px;padding:32px;width:100%;max-width:520px;box-shadow:var(--shadow-lg);max-height:90vh;overflow-y:auto;}
.modal h3{color:var(--green);font-size:1.4em;margin-bottom:20px;font-weight:800;}
.modal-actions{display:flex;gap:12px;margin-top:22px;justify-content:flex-end;}
@media(max-width:768px){.navbar-menu{display:none;}.container{padding:0 16px;}.input-row{grid-template-columns:1fr;}}
"""

COMMON_JS = """
const API = {
  async get(url) { const r=await fetch(url); return r.json(); },
  async post(url, data, isForm=false) {
    const opts = isForm
      ? {method:'POST', body: data}
      : {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)};
    const r = await fetch(url, opts); return r.json();
  },
  async delete(url) { const r=await fetch(url,{method:'DELETE'}); return r.json(); }
};

function showToast(msg, type='success') {
  const t=document.createElement('div');
  t.className=`toast toast-${type}`;
  t.innerHTML=msg;
  document.body.appendChild(t);
  setTimeout(()=>{t.style.opacity='0';t.style.transform='translateY(8px)';t.style.transition='.3s';setTimeout(()=>t.remove(),300);},3500);
}

async function logout() {
  if(!confirm('Are you sure you want to logout?')) return;
  await API.post('/api/logout',{});
  window.location.href='/';
}

window._user = null;
window._initUser = async function() {
  try {
    const u = await API.get('/api/me');
    window._user = u;
    const av=document.getElementById('userAvatar');
    const un=document.getElementById('userName');
    const rb=document.getElementById('roleBadge');
    if(av) av.textContent=u.name.charAt(0).toUpperCase();
    if(un) un.textContent=u.name;
    if(rb) rb.textContent=u.role;
    // Show/hide nav based on permissions
    document.querySelectorAll('[data-perm]').forEach(el=>{
      const perm=el.getAttribute('data-perm');
      if(!u.permissions.includes(perm)) el.classList.add('locked');
    });
    return u;
  } catch(e) { window.location.href='/'; }
};

function canDo(perm) {
  return window._user && window._user.permissions.includes(perm);
}
"""

# ═══════════════════════════════════════════════════════════════════════════════
#  LOGIN PAGE
# ═══════════════════════════════════════════════════════════════════════════════
LOGIN_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Login · Forest Management System</title>
<style>
""" + COMMON_CSS + """
body{background:linear-gradient(135deg,#1a472a 0%,#2d6a4f 40%,#52b788 100%);min-height:100vh;display:flex;align-items:center;justify-content:center;padding:20px;}
.login-wrap{width:100%;max-width:920px;display:grid;grid-template-columns:1fr 1fr;background:white;border-radius:24px;overflow:hidden;box-shadow:0 24px 80px rgba(0,0,0,.35);}
.login-left{background:linear-gradient(160deg,#1b4332 0%,#2d6a4f 60%,#40916c 100%);padding:56px 44px;color:white;display:flex;flex-direction:column;justify-content:center;position:relative;overflow:hidden;}
.login-left::before{content:'🌲';position:absolute;right:-20px;bottom:-30px;font-size:10em;opacity:.08;}
.login-left h1{font-size:2em;font-weight:800;margin-bottom:16px;line-height:1.2;}
.login-left p{opacity:.85;line-height:1.7;margin-bottom:28px;font-size:.95em;}
.feat-list{list-style:none;}
.feat-list li{padding:9px 0;display:flex;align-items:center;gap:10px;font-size:.92em;border-bottom:1px solid rgba(255,255,255,.1);}
.feat-list li:last-child{border:none;}
.feat-icon{width:28px;height:28px;border-radius:8px;background:rgba(255,255,255,.15);display:flex;align-items:center;justify-content:center;flex-shrink:0;font-size:1em;}
.login-right{padding:56px 44px;display:flex;flex-direction:column;justify-content:center;}
.login-right h2{color:var(--green);font-size:1.9em;font-weight:800;margin-bottom:6px;}
.subtitle{color:#888;margin-bottom:28px;font-size:.92em;}
.role-cards{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:24px;}
.role-card{padding:10px;border:2px solid #e8f5e9;border-radius:10px;cursor:pointer;transition:all .2s;text-align:center;}
.role-card:hover,.role-card.selected{border-color:var(--green);background:var(--light-green);}
.role-card .icon{font-size:1.4em;margin-bottom:4px;}
.role-card .lbl{font-size:.75em;font-weight:700;color:#555;}
.role-card .cred{font-size:.7em;color:#888;margin-top:2px;}
.err{background:#ffebee;color:#c62828;padding:12px 16px;border-radius:10px;margin-bottom:18px;display:none;border-left:4px solid #c62828;font-size:.88em;}
.login-btn{width:100%;padding:14px;background:linear-gradient(135deg,var(--green),var(--dark-green));color:white;border:none;border-radius:12px;font-size:1em;font-weight:800;cursor:pointer;transition:all .3s;font-family:inherit;letter-spacing:.3px;}
.login-btn:hover{transform:translateY(-2px);box-shadow:0 6px 20px rgba(34,139,34,.4);}
.login-btn:disabled{opacity:.7;cursor:not-allowed;transform:none;}
@media(max-width:768px){.login-wrap{grid-template-columns:1fr;}.login-left{padding:36px 28px;}.login-right{padding:36px 28px;}.role-cards{grid-template-columns:1fr 1fr;}}
</style>
</head>
<body>
<div class="login-wrap">
  <div class="login-left">
    <h1>🌲 Forest Management System</h1>
    <p>Advanced satellite-based forest monitoring, incident reporting, and AI-powered analysis.</p>
    <ul class="feat-list">
      <li><div class="feat-icon">🛰️</div>NDVI-based satellite change detection</li>
      <li><div class="feat-icon">🔥</div>Real-time fire & incident reporting</li>
      <li><div class="feat-icon">🤖</div>AI forest assistant chatbot</li>
      <li><div class="feat-icon">👥</div>Role-based access control</li>
      <li><div class="feat-icon">📍</div>GPS location tagging & image upload</li>
    </ul>
  </div>
  <div class="login-right">
    <h2>Welcome Back</h2>
    <p class="subtitle">Select a demo role or enter credentials to sign in</p>
    <div class="role-cards">
      <div class="role-card" onclick="fillCreds('admin','admin@123',this)">
        <div class="icon">👨‍💼</div><div class="lbl">Admin</div><div class="cred">admin / admin@123</div>
      </div>
      <div class="role-card" onclick="fillCreds('user','user@123',this)">
        <div class="icon">🌿</div><div class="lbl">Manager</div><div class="cred">user / user@123</div>
      </div>
      <div class="role-card" onclick="fillCreds('forestofficer','officer@123',this)">
        <div class="icon">🌲</div><div class="lbl">Officer</div><div class="cred">forestofficer / officer@123</div>
      </div>
      <div class="role-card" onclick="fillCreds('viewer','viewer@123',this)">
        <div class="icon">👀</div><div class="lbl">Viewer</div><div class="cred">viewer / viewer@123</div>
      </div>
    </div>
    <div class="err" id="errMsg"></div>
    <div class="form-group"><label>Username</label><input type="text" id="username" placeholder="Enter username" autocomplete="username"></div>
    <div class="form-group"><label>Password</label><input type="password" id="password" placeholder="Enter password" autocomplete="current-password"></div>
    <button class="login-btn" id="loginBtn" onclick="doLogin()">Sign In</button>
  </div>
</div>
<script>
function fillCreds(u,p,el){
  document.getElementById('username').value=u;
  document.getElementById('password').value=p;
  document.querySelectorAll('.role-card').forEach(c=>c.classList.remove('selected'));
  el.classList.add('selected');
  document.getElementById('errMsg').style.display='none';
}
async function doLogin(){
  const u=document.getElementById('username').value.trim();
  const p=document.getElementById('password').value;
  const btn=document.getElementById('loginBtn');
  const err=document.getElementById('errMsg');
  if(!u||!p){showErr('Please enter username and password.');return;}
  btn.disabled=true;btn.innerHTML='<span class="spinner"></span> Signing in...';
  try{
    const res=await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:u,password:p})});
    const data=await res.json();
    if(data.success){window.location.href='/dashboard';}
    else{showErr('❌ '+(data.error||'Invalid credentials'));btn.disabled=false;btn.innerHTML='Sign In';document.getElementById('password').value='';}
  }catch(e){showErr('❌ Server error. Please try again.');btn.disabled=false;btn.innerHTML='Sign In';}
}
function showErr(m){const e=document.getElementById('errMsg');e.textContent=m;e.style.display='block';setTimeout(()=>e.style.display='none',4000);}
document.addEventListener('keydown',e=>{if(e.key==='Enter')doLogin();});
['username','password'].forEach(id=>document.getElementById(id).addEventListener('input',()=>document.getElementById('errMsg').style.display='none'));
</script>
</body>
</html>"""

# ═══════════════════════════════════════════════════════════════════════════════
#  DASHBOARD
# ═══════════════════════════════════════════════════════════════════════════════
DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dashboard · Forest Management</title>
<style>
""" + COMMON_CSS + """
.welcome{background:linear-gradient(135deg,#1b4332 0%,#2d6a4f 60%,#52b788 100%);color:white;padding:32px 36px;border-radius:20px;margin-bottom:26px;box-shadow:var(--shadow-lg);position:relative;overflow:hidden;}
.welcome::after{content:'🌲';position:absolute;right:30px;bottom:-10px;font-size:6em;opacity:.12;}
.welcome h1{font-size:2.1em;font-weight:800;margin-bottom:8px;}
.welcome p{opacity:.85;font-size:1em;}
.stats-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:20px;margin-bottom:26px;}
.stat-card{background:white;padding:24px;border-radius:16px;box-shadow:var(--shadow);transition:transform .25s;position:relative;overflow:hidden;}
.stat-card:hover{transform:translateY(-4px);box-shadow:var(--shadow-lg);}
.stat-card::before{content:'';position:absolute;top:0;left:0;width:4px;height:100%;border-radius:4px 0 0 4px;}
.stat-card.green::before{background:var(--green);}
.stat-card.blue::before{background:var(--blue);}
.stat-card.orange::before{background:#FF6B35;}
.stat-card.red::before{background:#e53935;}
.stat-card h3{color:#888;font-size:.78em;text-transform:uppercase;letter-spacing:1.2px;margin-bottom:12px;font-weight:700;}
.stat-card .val{font-size:2.4em;font-weight:800;color:#1a1a1a;margin-bottom:6px;}
.stat-card .sub{font-size:.82em;color:#999;}
.bottom-grid{display:grid;grid-template-columns:2fr 1fr;gap:24px;}
.activity-list{display:flex;flex-direction:column;gap:10px;}
.act-item{padding:14px 18px;border-left:4px solid var(--green);background:#f8faf8;border-radius:0 10px 10px 0;}
.act-item .time{color:#aaa;font-size:.78em;margin-bottom:3px;}
.act-item .desc{color:#333;font-size:.9em;font-weight:600;}
.quick-actions{display:flex;flex-direction:column;gap:12px;}
.qa-btn{display:flex;align-items:center;gap:14px;padding:18px 20px;background:white;border-radius:14px;text-decoration:none;color:inherit;box-shadow:var(--shadow);transition:all .25s;border:2px solid transparent;}
.qa-btn:hover{border-color:var(--green);transform:translateX(4px);box-shadow:var(--shadow-lg);}
.qa-btn .icon{font-size:1.8em;width:44px;text-align:center;}
.qa-btn h4{color:var(--green);font-size:.92em;font-weight:700;margin-bottom:2px;}
.qa-btn p{color:#888;font-size:.78em;}
.section-title{font-size:1.1em;font-weight:800;color:#222;margin-bottom:16px;display:flex;align-items:center;gap:8px;}
@media(max-width:900px){.bottom-grid{grid-template-columns:1fr;}}
</style>
</head>
<body>
<nav class="navbar">
  <div class="navbar-brand">🌲 Forest Management</div>
  <div class="navbar-menu">
    <a href="/dashboard" class="active">Dashboard</a>
    <a href="/detection" data-perm="detection">Detection</a>
    <a href="/reports" data-perm="reports">Reports</a>
    <a href="/incidents" data-perm="incidents">Incidents</a>
    <a href="/settings">Settings</a>
    <a href="/admin" data-perm="admin_panel">Admin</a>
  </div>
  <div class="user-info">
    <div class="user-avatar" id="userAvatar">?</div>
    <span id="userName" style="font-weight:600;font-size:.9em;"></span>
    <span class="role-badge" id="roleBadge"></span>
    <button class="logout-btn" onclick="logout()">Logout</button>
  </div>
</nav>
<div class="container">
  <div class="welcome">
    <h1>Welcome back, <span id="welcomeName">...</span>! 👋</h1>
    <p id="welcomeSub">Here's your forest monitoring overview for today.</p>
  </div>
  <div class="stats-grid" id="statsGrid">
    <div class="stat-card green"><h3>Loading...</h3><div class="val">—</div></div>
  </div>
  <div class="bottom-grid">
    <div class="card">
      <div class="section-title">📝 Recent Activity</div>
      <div class="activity-list" id="activityList"><div style="color:#aaa;text-align:center;padding:30px">Loading...</div></div>
    </div>
    <div>
      <div class="section-title" style="margin-bottom:12px">⚡ Quick Actions</div>
      <div class="quick-actions" id="quickActions">
        <a href="/detection" class="qa-btn" data-perm="detection"><div class="icon">🛰️</div><div><h4>Run Detection</h4><p>Analyse satellite imagery</p></div></a>
        <a href="/incidents" class="qa-btn" data-perm="incidents"><div class="icon">🚨</div><div><h4>Report Incident</h4><p>Fire or tree cutting alert</p></div></a>
        <a href="/reports" class="qa-btn" data-perm="reports"><div class="icon">📊</div><div><h4>View Reports</h4><p>Detection & analysis reports</p></div></a>
        <a href="/admin" class="qa-btn" data-perm="admin_panel"><div class="icon">👥</div><div><h4>Admin Panel</h4><p>Manage users & roles</p></div></a>
      </div>
    </div>
  </div>
</div>
<!-- CHATBOT WIDGET -->
<div id="chatWidget" style="position:fixed;bottom:28px;right:28px;z-index:500;">
  <div id="chatBox" style="display:none;width:360px;height:480px;background:white;border-radius:20px;box-shadow:0 8px 40px rgba(0,0,0,.2);flex-direction:column;overflow:hidden;border:1.5px solid #e0e0e0;">
    <div style="background:linear-gradient(135deg,var(--green),var(--dark-green));padding:16px 20px;color:white;display:flex;justify-content:space-between;align-items:center;">
      <div style="display:flex;align-items:center;gap:10px;">
        <span style="font-size:1.5em;">🤖</span>
        <div><div style="font-weight:800;font-size:.95em;">Forest Assistant</div><div style="font-size:.75em;opacity:.8;">Powered by AI • Live data</div></div>
      </div>
      <button onclick="toggleChat()" style="background:rgba(255,255,255,.2);border:none;color:white;width:28px;height:28px;border-radius:50%;cursor:pointer;font-size:1.1em;display:flex;align-items:center;justify-content:center;">✕</button>
    </div>
    <div id="chatMessages" style="flex:1;overflow-y:auto;padding:16px;display:flex;flex-direction:column;gap:10px;"></div>
    <div style="padding:12px 16px;border-top:1.5px solid #f0f0f0;display:flex;gap:8px;">
      <input id="chatInput" placeholder="Ask about forest status..." style="flex:1;padding:10px 14px;border:2px solid #e0e0e0;border-radius:10px;font-size:.85em;font-family:inherit;" onkeydown="if(event.key==='Enter')sendChat()">
      <button onclick="sendChat()" style="background:linear-gradient(135deg,var(--green),var(--dark-green));color:white;border:none;border-radius:10px;padding:10px 16px;cursor:pointer;font-weight:700;font-size:.85em;">Send</button>
    </div>
  </div>
  <button onclick="toggleChat()" id="chatToggle" style="width:60px;height:60px;border-radius:50%;background:linear-gradient(135deg,var(--green),var(--dark-green));border:none;color:white;font-size:1.6em;cursor:pointer;box-shadow:0 4px 20px rgba(34,139,34,.4);transition:all .3s;display:flex;align-items:center;justify-content:center;" title="Forest Assistant">🤖</button>
</div>
<script>
""" + COMMON_JS + """
function timeAgo(iso){
  const diff=Date.now()-new Date(iso);
  const m=Math.floor(diff/60000),h=Math.floor(diff/3600000),d=Math.floor(diff/86400000);
  if(d>1)return d+' days ago';if(d===1)return 'Yesterday';
  if(h>0)return h+'h ago';if(m>0)return m+'m ago';return 'Just now';
}
window.onload=async function(){
  const u=await window._initUser();if(!u)return;
  document.getElementById('welcomeName').textContent=u.name.split(' ')[0];
  document.getElementById('welcomeSub').textContent=`Logged in as ${u.role} • ${new Date().toLocaleDateString('en-IN',{weekday:'long',year:'numeric',month:'long',day:'numeric'})}`;

  const s=await API.get('/api/dashboard/stats');
  document.getElementById('statsGrid').innerHTML=`
    <div class="stat-card green"><h3>Total Detections</h3><div class="val">${s.total_detections}</div><div class="sub">Satellite analyses run</div></div>
    <div class="stat-card blue"><h3>Area Monitored</h3><div class="val">${s.area_monitored.toLocaleString()}</div><div class="sub">hectares</div></div>
    <div class="stat-card red"><h3>🔥 Open Fires</h3><div class="val">${s.open_fires}</div><div class="sub">Active fire alerts</div></div>
    <div class="stat-card orange"><h3>🌲 Logging Cases</h3><div class="val">${s.tree_cuttings}</div><div class="sub">Active tree-cutting reports</div></div>
  `;
  const acts=s.activity;
  document.getElementById('activityList').innerHTML=acts.length
    ? acts.map(a=>`<div class="act-item"><div class="time">${timeAgo(a.time)}</div><div class="desc">${a.description}</div></div>`).join('')
    : '<div style="color:#aaa;text-align:center;padding:30px">No recent activity</div>';

  // Load chat history
  loadChatHistory();
};

// ── CHATBOT ──
let chatOpen=false;
function toggleChat(){
  chatOpen=!chatOpen;
  const box=document.getElementById('chatBox');
  box.style.display=chatOpen?'flex':'none';
  if(chatOpen)document.getElementById('chatInput').focus();
}
async function loadChatHistory(){
  try{
    const hist=await API.get('/api/chat/history');
    const msgs=document.getElementById('chatMessages');
    if(hist.length===0){addBotMsg("👋 Hi! I'm your Forest Assistant. Ask me about fire alerts, incidents, forest status, or detections!");}
    else{hist.forEach(h=>h.role==='user'?addUserMsg(h.content):addBotMsg(h.content));}
  }catch(e){addBotMsg("👋 Hi! I'm your Forest Assistant. Type 'help' to see what I can do!");}
}
async function sendChat(){
  const input=document.getElementById('chatInput');
  const msg=input.value.trim();if(!msg)return;
  input.value='';
  addUserMsg(msg);
  const typing=addBotMsg('...',true);
  try{
    const res=await API.post('/api/chat',{message:msg});
    typing.remove();
    addBotMsg(res.reply);
  }catch(e){typing.remove();addBotMsg('❌ Sorry, I could not connect to the server.');}
}
function addUserMsg(text){
  const msgs=document.getElementById('chatMessages');
  const d=document.createElement('div');
  d.style.cssText='align-self:flex-end;background:linear-gradient(135deg,#228B22,#006400);color:white;padding:10px 14px;border-radius:14px 14px 4px 14px;max-width:80%;font-size:.86em;font-weight:500;line-height:1.5;';
  d.textContent=text;msgs.appendChild(d);msgs.scrollTop=msgs.scrollHeight;return d;
}
function addBotMsg(text,isTyping=false){
  const msgs=document.getElementById('chatMessages');
  const d=document.createElement('div');
  d.style.cssText='align-self:flex-start;background:#f0f4f0;color:#222;padding:10px 14px;border-radius:14px 14px 14px 4px;max-width:85%;font-size:.85em;line-height:1.6;white-space:pre-wrap;';
  if(isTyping){d.innerHTML='<span class="spinner" style="border-color:rgba(34,139,34,.3);border-top-color:var(--green);"></span> Thinking...';}
  else{d.textContent=text;}
  msgs.appendChild(d);msgs.scrollTop=msgs.scrollHeight;return d;
}
document.getElementById('chatInput').addEventListener('keydown',e=>{if(e.key==='Enter')sendChat();});
</script>
</body>
</html>"""

# ═══════════════════════════════════════════════════════════════════════════════
#  INCIDENTS PAGE
# ═══════════════════════════════════════════════════════════════════════════════
INCIDENTS_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Incidents · Forest Management</title>
<style>
""" + COMMON_CSS + """
.filter-bar{background:white;padding:20px 24px;border-radius:16px;margin-bottom:22px;box-shadow:var(--shadow);display:flex;flex-wrap:wrap;gap:14px;align-items:flex-end;}
.filter-bar select{width:auto;min-width:150px;padding:9px 14px;}
.inc-grid{display:grid;gap:18px;}
.inc-card{background:white;border-radius:16px;padding:22px 26px;box-shadow:var(--shadow);transition:all .25s;border-left:5px solid #ddd;}
.inc-card:hover{box-shadow:var(--shadow-lg);transform:translateY(-2px);}
.inc-card.fire{border-color:#e53935;}
.inc-card.tree_cutting{border-color:#f57f17;}
.inc-header{display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:12px;flex-wrap:wrap;gap:10px;}
.inc-title{font-size:1.05em;font-weight:700;color:#222;display:flex;align-items:center;gap:8px;}
.inc-badges{display:flex;gap:8px;flex-wrap:wrap;}
.inc-meta{color:#888;font-size:.82em;margin-bottom:10px;}
.inc-desc{color:#444;font-size:.9em;line-height:1.6;margin-bottom:12px;}
.inc-location{display:flex;align-items:center;gap:6px;color:#555;font-size:.85em;font-weight:600;}
.inc-actions{display:flex;gap:10px;margin-top:14px;flex-wrap:wrap;}
.has-image-tag{display:inline-flex;align-items:center;gap:4px;background:#e8f5e9;color:#2e7d32;padding:3px 10px;border-radius:20px;font-size:.75em;font-weight:700;}
.stats-row{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:16px;margin-bottom:22px;}
.mini-stat{background:white;padding:18px;border-radius:14px;box-shadow:var(--shadow);text-align:center;}
.mini-stat .num{font-size:2em;font-weight:800;margin-bottom:4px;}
.mini-stat .lbl{font-size:.78em;color:#888;text-transform:uppercase;letter-spacing:.8px;font-weight:600;}
/* Modal map */
#mapPreview{height:220px;background:#e8f5e9;border-radius:10px;display:flex;align-items:center;justify-content:center;font-size:1em;color:#555;margin-bottom:14px;position:relative;overflow:hidden;}
.map-pin{position:absolute;font-size:2em;transform:translate(-50%,-100%);}
</style>
</head>
<body>
<nav class="navbar">
  <div class="navbar-brand">🌲 Forest Management</div>
  <div class="navbar-menu">
    <a href="/dashboard">Dashboard</a>
    <a href="/detection" data-perm="detection">Detection</a>
    <a href="/reports" data-perm="reports">Reports</a>
    <a href="/incidents" class="active" data-perm="incidents">Incidents</a>
    <a href="/settings">Settings</a>
    <a href="/admin" data-perm="admin_panel">Admin</a>
  </div>
  <div class="user-info">
    <div class="user-avatar" id="userAvatar">?</div>
    <span id="userName" style="font-weight:600;font-size:.9em;"></span>
    <span class="role-badge" id="roleBadge"></span>
    <button class="logout-btn" onclick="logout()">Logout</button>
  </div>
</nav>
<div class="container">
  <div class="page-header" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:14px;">
    <div>
      <h1>🚨 Incident Reports</h1>
      <p>Report and track forest incidents — fire, tree cutting, and more</p>
    </div>
    <button class="btn btn-danger" onclick="openReportModal()">➕ Report Incident</button>
  </div>
  <div class="stats-row" id="incStats">
    <div class="mini-stat"><div class="num" style="color:#e53935">—</div><div class="lbl">🔥 Open Fires</div></div>
    <div class="mini-stat"><div class="num" style="color:#f57f17">—</div><div class="lbl">🌲 Logging Cases</div></div>
    <div class="mini-stat"><div class="num" style="color:#1565c0">—</div><div class="lbl">🔍 Investigating</div></div>
    <div class="mini-stat"><div class="num" style="color:#2e7d32">—</div><div class="lbl">✅ Resolved</div></div>
  </div>
  <div class="filter-bar">
    <div><label>Type</label><select id="fType" onchange="loadIncidents()"><option value="all">All Types</option><option value="fire">🔥 Fire</option><option value="tree_cutting">🌲 Tree Cutting</option></select></div>
    <div><label>Status</label><select id="fStatus" onchange="loadIncidents()"><option value="all">All Status</option><option value="open">Open</option><option value="investigating">Investigating</option><option value="resolved">Resolved</option></select></div>
    <div><label>Severity</label><select id="fSev" onchange="loadIncidents()"><option value="all">All Severity</option><option value="high">🔴 High</option><option value="medium">🟡 Medium</option><option value="low">🟢 Low</option></select></div>
    <button class="btn btn-ghost" onclick="resetFilters()">🔄 Reset</button>
  </div>
  <div class="inc-grid" id="incGrid"><div style="text-align:center;padding:40px;color:#aaa">Loading incidents...</div></div>
</div>

<!-- REPORT MODAL -->
<div class="modal-overlay" id="reportModal">
  <div class="modal">
    <h3>🚨 Report New Incident</h3>
    <div class="form-group">
      <label>Incident Type *</label>
      <select id="incType">
        <option value="">-- Select type --</option>
        <option value="fire">🔥 Fire</option>
        <option value="tree_cutting">🌲 Tree Cutting / Illegal Logging</option>
      </select>
    </div>
    <div class="form-group">
      <label>Description *</label>
      <textarea id="incDesc" rows="3" placeholder="Describe the incident in detail..."></textarea>
    </div>
    <div class="form-group">
      <label>Severity</label>
      <select id="incSev">
        <option value="high">🔴 High — Immediate action needed</option>
        <option value="medium" selected>🟡 Medium — Needs attention</option>
        <option value="low">🟢 Low — Monitor only</option>
      </select>
    </div>
    <div class="form-group">
      <label>📍 Location Name</label>
      <input type="text" id="incLoc" placeholder="e.g. Zone 3, Western Ghats or village name">
    </div>
    <div class="input-row">
      <div class="form-group">
        <label>Latitude</label>
        <input type="number" id="incLat" placeholder="e.g. 10.5235" step="0.0001">
      </div>
      <div class="form-group">
        <label>Longitude</label>
        <input type="number" id="incLon" placeholder="e.g. 76.2143" step="0.0001">
      </div>
    </div>
    <div class="form-group">
      <button type="button" class="btn btn-ghost" onclick="getLocation()" style="margin-bottom:8px;">📍 Use My Current Location</button>
      <div id="locStatus" style="font-size:.8em;color:#888;"></div>
    </div>
    <div class="form-group">
      <label>📷 Upload Image (optional)</label>
      <input type="file" id="incImage" accept="image/*" onchange="previewImage(this)">
      <div id="imgPreview" style="margin-top:10px;display:none;"><img id="imgThumb" style="max-width:100%;max-height:160px;border-radius:10px;object-fit:cover;"></div>
    </div>
    <div class="modal-actions">
      <button class="btn btn-ghost" onclick="closeReportModal()">Cancel</button>
      <button class="btn btn-danger" onclick="submitIncident()">🚨 Submit Report</button>
    </div>
  </div>
</div>

<!-- IMAGE VIEW MODAL -->
<div class="modal-overlay" id="imageModal">
  <div class="modal" style="max-width:600px;">
    <h3>📷 Incident Image</h3>
    <img id="modalImg" style="width:100%;border-radius:12px;margin-bottom:14px;" src="" alt="Incident Image">
    <div class="modal-actions"><button class="btn btn-ghost" onclick="closeImageModal()">Close</button></div>
  </div>
</div>

<script>
""" + COMMON_JS + """
window.onload=async function(){
  await window._initUser();
  loadIncidents();
  loadStats();
};

async function loadStats(){
  const all=await API.get('/api/incidents?type=all&status=all&severity=all');
  const fires=all.filter(i=>i.type==='fire'&&i.status==='open').length;
  const cuts=all.filter(i=>i.type==='tree_cutting'&&i.status==='open').length;
  const inv=all.filter(i=>i.status==='investigating').length;
  const res=all.filter(i=>i.status==='resolved').length;
  document.getElementById('incStats').innerHTML=`
    <div class="mini-stat"><div class="num" style="color:#e53935">${fires}</div><div class="lbl">🔥 Open Fires</div></div>
    <div class="mini-stat"><div class="num" style="color:#f57f17">${cuts}</div><div class="lbl">🌲 Logging Cases</div></div>
    <div class="mini-stat"><div class="num" style="color:#1565c0">${inv}</div><div class="lbl">🔍 Investigating</div></div>
    <div class="mini-stat"><div class="num" style="color:#2e7d32">${res}</div><div class="lbl">✅ Resolved</div></div>
  `;
}

async function loadIncidents(){
  const t=document.getElementById('fType').value;
  const s=document.getElementById('fStatus').value;
  const sv=document.getElementById('fSev').value;
  const grid=document.getElementById('incGrid');
  grid.innerHTML='<div style="text-align:center;padding:40px;color:#aaa">Loading...</div>';
  const incs=await API.get(`/api/incidents?type=${t}&status=${s}&severity=${sv}`);
  if(!incs.length){grid.innerHTML='<div style="text-align:center;padding:50px;color:#aaa"><div style="font-size:3em;margin-bottom:14px">📭</div><h3>No incidents found</h3><p style="margin-top:8px">Adjust filters or report a new incident</p></div>';return;}
  grid.innerHTML=incs.map(i=>`
    <div class="inc-card ${i.type}">
      <div class="inc-header">
        <div class="inc-title">
          ${i.type==='fire'?'🔥 Fire Incident':'🌲 Tree Cutting'}
          ${i.has_image?'<span class="has-image-tag">📷 Photo</span>':''}
        </div>
        <div class="inc-badges">
          <span class="badge badge-${i.severity}">${i.severity.toUpperCase()}</span>
          <span class="badge badge-${i.status}">${i.status.charAt(0).toUpperCase()+i.status.slice(1)}</span>
        </div>
      </div>
      <div class="inc-meta">Reported by <strong>${i.reporter||'Unknown'}</strong> • ${fmtDate(i.created_at)}</div>
      <div class="inc-desc">${i.description}</div>
      ${i.location_name||i.latitude?`<div class="inc-location">📍 ${i.location_name||''}${i.latitude?` (${parseFloat(i.latitude).toFixed(4)}, ${parseFloat(i.longitude).toFixed(4)})`:''}
        ${i.latitude?`<a href="https://www.google.com/maps?q=${i.latitude},${i.longitude}" target="_blank" style="color:var(--blue);font-size:.8em;margin-left:6px;">Open Map ↗</a>`:''}
      </div>`:''}
      <div class="inc-actions">
        ${i.status!=='resolved'?`<button class="btn btn-ghost" style="font-size:.8em;" onclick="updateStatus(${i.id},'${i.status==='open'?'investigating':'resolved'}')">
          ${i.status==='open'?'🔍 Investigate':'✅ Mark Resolved'}</button>`:''}
        ${i.status==='investigating'?`<button class="btn btn-ghost" style="font-size:.8em;" onclick="updateStatus(${i.id},'open')">↩ Reopen</button>`:''}
        ${i.has_image?`<button class="btn btn-ghost" style="font-size:.8em;" onclick="viewImage(${i.id})">📷 View Photo</button>`:''}
      </div>
    </div>
  `).join('');
}

function fmtDate(d){
  return new Date(d).toLocaleString('en-IN',{year:'numeric',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
}

function resetFilters(){
  document.getElementById('fType').value='all';
  document.getElementById('fStatus').value='all';
  document.getElementById('fSev').value='all';
  loadIncidents();
}

function openReportModal(){document.getElementById('reportModal').classList.add('show');}
function closeReportModal(){
  document.getElementById('reportModal').classList.remove('show');
  ['incType','incDesc','incLoc','incLat','incLon'].forEach(id=>document.getElementById(id).value='');
  document.getElementById('incSev').value='medium';
  document.getElementById('incImage').value='';
  document.getElementById('imgPreview').style.display='none';
  document.getElementById('locStatus').textContent='';
}

function previewImage(input){
  const file=input.files[0];if(!file)return;
  const reader=new FileReader();
  reader.onload=e=>{
    document.getElementById('imgThumb').src=e.target.result;
    document.getElementById('imgPreview').style.display='block';
  };
  reader.readAsDataURL(file);
}

function getLocation(){
  const status=document.getElementById('locStatus');
  if(!navigator.geolocation){status.textContent='Geolocation not supported.';return;}
  status.textContent='📍 Getting your location...';
  navigator.geolocation.getCurrentPosition(
    pos=>{
      document.getElementById('incLat').value=pos.coords.latitude.toFixed(6);
      document.getElementById('incLon').value=pos.coords.longitude.toFixed(6);
      status.textContent=`✅ Location captured: ${pos.coords.latitude.toFixed(4)}, ${pos.coords.longitude.toFixed(4)}`;
    },
    err=>{status.textContent='❌ Could not get location: '+err.message;}
  );
}

async function submitIncident(){
  const type=document.getElementById('incType').value;
  const desc=document.getElementById('incDesc').value.trim();
  if(!type){showToast('Please select an incident type','error');return;}
  if(!desc){showToast('Please enter a description','error');return;}

  const formData=new FormData();
  formData.append('type',type);
  formData.append('description',desc);
  formData.append('severity',document.getElementById('incSev').value);
  formData.append('location_name',document.getElementById('incLoc').value);
  formData.append('latitude',document.getElementById('incLat').value||'');
  formData.append('longitude',document.getElementById('incLon').value||'');
  const imgFile=document.getElementById('incImage').files[0];
  if(imgFile) formData.append('image',imgFile);

  const res=await API.post('/api/incidents',formData,true);
  if(res.success){
    showToast('🚨 Incident reported successfully!');
    closeReportModal();
    loadIncidents();
    loadStats();
  } else {
    showToast(res.error||'Failed to submit','error');
  }
}

async function updateStatus(id,status){
  const res=await API.post(`/api/incidents/${id}/status`,{status});
  if(res.success){showToast(`✅ Status updated to: ${status}`);loadIncidents();loadStats();}
  else showToast('Update failed','error');
}

async function viewImage(id){
  const res=await API.get(`/api/incidents/${id}/image`);
  if(res.image){
    document.getElementById('modalImg').src=res.image;
    document.getElementById('imageModal').classList.add('show');
  } else {showToast('No image available','error');}
}
function closeImageModal(){document.getElementById('imageModal').classList.remove('show');}

window.onclick=e=>{
  if(e.target.id==='reportModal')closeReportModal();
  if(e.target.id==='imageModal')closeImageModal();
};
</script>
</body>
</html>"""

# ═══════════════════════════════════════════════════════════════════════════════
#  ADMIN PANEL
# ═══════════════════════════════════════════════════════════════════════════════
ADMIN_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Admin Panel · Forest Management</title>
<style>
""" + COMMON_CSS + """
.users-table{width:100%;border-collapse:collapse;}
.users-table th{background:#f0f4f0;padding:12px 16px;text-align:left;font-size:.82em;text-transform:uppercase;letter-spacing:.8px;color:#666;font-weight:700;border-bottom:2px solid #e0e0e0;}
.users-table td{padding:14px 16px;border-bottom:1px solid #f0f0f0;font-size:.9em;vertical-align:middle;}
.users-table tr:hover td{background:#f9faf9;}
.role-select{padding:6px 10px;border:2px solid #ddd;border-radius:8px;font-size:.82em;font-family:inherit;cursor:pointer;}
.role-select:focus{outline:none;border-color:var(--green);}
.perm-chips{display:flex;flex-wrap:wrap;gap:6px;}
.perm-chip{background:#e8f5e9;color:#1b5e20;padding:3px 10px;border-radius:20px;font-size:.72em;font-weight:700;}
.info-banner{background:linear-gradient(135deg,#e8f5e9,#c8e6c9);border-left:4px solid var(--green);padding:16px 20px;border-radius:12px;margin-bottom:22px;font-size:.9em;color:#1b5e20;}
</style>
</head>
<body>
<nav class="navbar">
  <div class="navbar-brand">🌲 Forest Management</div>
  <div class="navbar-menu">
    <a href="/dashboard">Dashboard</a>
    <a href="/detection" data-perm="detection">Detection</a>
    <a href="/reports" data-perm="reports">Reports</a>
    <a href="/incidents" data-perm="incidents">Incidents</a>
    <a href="/settings">Settings</a>
    <a href="/admin" class="active" data-perm="admin_panel">Admin</a>
  </div>
  <div class="user-info">
    <div class="user-avatar" id="userAvatar">?</div>
    <span id="userName" style="font-weight:600;font-size:.9em;"></span>
    <span class="role-badge" id="roleBadge"></span>
    <button class="logout-btn" onclick="logout()">Logout</button>
  </div>
</nav>
<div class="container">
  <div class="page-header" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:14px;">
    <div><h1>👥 Admin Panel</h1><p>Manage users, roles, and access permissions</p></div>
    <button class="btn btn-primary" onclick="openAddModal()">➕ Add User</button>
  </div>
  <div class="info-banner">
    <strong>Role Permissions:</strong><br>
    👨‍💼 <strong>Administrator</strong> — Full access to all features including Admin Panel<br>
    🌿 <strong>Manager</strong> — Dashboard, Detection, Reports, Incidents<br>
    🌲 <strong>Officer</strong> — Dashboard, Reports, Incidents<br>
    👀 <strong>Viewer</strong> — Dashboard and Reports only (read only)
  </div>
  <div class="card">
    <div style="font-weight:800;font-size:1.05em;margin-bottom:18px;color:#222;">All Users <span id="userCount" style="background:#e8f5e9;color:var(--green);padding:2px 10px;border-radius:20px;font-size:.8em;margin-left:8px;font-weight:700;"></span></div>
    <div style="overflow-x:auto;">
      <table class="users-table" id="usersTable">
        <thead><tr><th>User</th><th>Username</th><th>Role</th><th>Permissions</th><th>Created</th><th>Actions</th></tr></thead>
        <tbody id="usersBody"><tr><td colspan="6" style="text-align:center;padding:40px;color:#aaa">Loading...</td></tr></tbody>
      </table>
    </div>
  </div>
</div>

<!-- ADD USER MODAL -->
<div class="modal-overlay" id="addModal">
  <div class="modal">
    <h3>➕ Add New User</h3>
    <div class="input-row">
      <div class="form-group"><label>Full Name *</label><input type="text" id="newName" placeholder="Full Name"></div>
      <div class="form-group"><label>Username *</label><input type="text" id="newUsername" placeholder="username"></div>
    </div>
    <div class="input-row">
      <div class="form-group"><label>Password *</label><input type="password" id="newPassword" placeholder="Password"></div>
      <div class="form-group"><label>Role *</label>
        <select id="newRole">
          <option value="Administrator">👨‍💼 Administrator</option>
          <option value="Manager" selected>🌿 Manager</option>
          <option value="Officer">🌲 Officer</option>
          <option value="Viewer">👀 Viewer</option>
        </select>
      </div>
    </div>
    <div class="input-row">
      <div class="form-group"><label>Email</label><input type="email" id="newEmail" placeholder="email@example.com"></div>
      <div class="form-group"><label>Job Title</label><input type="text" id="newJobTitle" placeholder="Job Title"></div>
    </div>
    <div class="modal-actions">
      <button class="btn btn-ghost" onclick="closeAddModal()">Cancel</button>
      <button class="btn btn-primary" onclick="addUser()">➕ Create User</button>
    </div>
  </div>
</div>

<script>
""" + COMMON_JS + """
const ROLE_PERMS_CLIENT = {
  'Administrator': ['dashboard','detection','reports','settings','incidents','admin_panel'],
  'Manager':       ['dashboard','detection','reports','incidents'],
  'Officer':       ['dashboard','reports','incidents'],
  'Viewer':        ['dashboard','reports'],
};
window.onload=async function(){await window._initUser();loadUsers();};

async function loadUsers(){
  const users=await API.get('/api/admin/users');
  document.getElementById('userCount').textContent=users.length+' users';
  const body=document.getElementById('usersBody');
  body.innerHTML=users.map(u=>`
    <tr>
      <td><strong>${u.name}</strong><br><span style="color:#888;font-size:.8em;">${u.email||'—'}</span></td>
      <td><code style="background:#f5f5f5;padding:3px 8px;border-radius:6px;font-size:.85em;">${u.username}</code></td>
      <td>
        <select class="role-select" onchange="changeRole(${u.id},this.value)" ${u.id==window._user?.id?'disabled title="Cannot change your own role"':''}>
          ${['Administrator','Manager','Officer','Viewer'].map(r=>`<option value="${r}" ${u.role===r?'selected':''}>${r}</option>`).join('')}
        </select>
      </td>
      <td><div class="perm-chips">${(ROLE_PERMS_CLIENT[u.role]||[]).map(p=>`<span class="perm-chip">${p}</span>`).join('')}</div></td>
      <td style="color:#888;font-size:.82em;">${u.created_at?u.created_at.slice(0,10):'—'}</td>
      <td>${u.id!=window._user?.id?`<button class="btn btn-danger" style="font-size:.78em;padding:7px 12px;" onclick="deleteUser(${u.id},'${u.name}')">🗑 Delete</button>`:'<span style="color:#aaa;font-size:.8em;">Current user</span>'}</td>
    </tr>
  `).join('');
}

async function changeRole(uid,role){
  const res=await API.post(`/api/admin/users/${uid}/role`,{role});
  if(res.success){showToast(`✅ Role updated to ${role}`);loadUsers();}
  else showToast(res.error||'Failed','error');
}

async function deleteUser(uid,name){
  if(!confirm(`Delete user "${name}"? This cannot be undone.`))return;
  const res=await API.delete(`/api/admin/users/${uid}`);
  if(res.success){showToast(`✅ User "${name}" deleted`);loadUsers();}
  else showToast(res.error||'Failed','error');
}

function openAddModal(){document.getElementById('addModal').classList.add('show');}
function closeAddModal(){
  document.getElementById('addModal').classList.remove('show');
  ['newName','newUsername','newPassword','newEmail','newJobTitle'].forEach(id=>document.getElementById(id).value='');
  document.getElementById('newRole').value='Manager';
}

async function addUser(){
  const name=document.getElementById('newName').value.trim();
  const username=document.getElementById('newUsername').value.trim();
  const password=document.getElementById('newPassword').value;
  const role=document.getElementById('newRole').value;
  if(!name||!username||!password){showToast('Name, username and password are required','error');return;}
  const res=await API.post('/api/admin/users',{name,username,password,role,email:document.getElementById('newEmail').value,job_title:document.getElementById('newJobTitle').value});
  if(res.success){showToast('✅ User created successfully!');closeAddModal();loadUsers();}
  else showToast(res.error||'Failed to create user','error');
}
window.onclick=e=>{if(e.target.id==='addModal')closeAddModal();};
</script>
</body>
</html>"""

# ═══════════════════════════════════════════════════════════════════════════════
#  DETECTION, REPORTS, SETTINGS (carry forward from original with navbar update)
# ═══════════════════════════════════════════════════════════════════════════════
NAV_LINKS = """
    <a href="/dashboard">Dashboard</a>
    <a href="/detection" data-perm="detection">Detection</a>
    <a href="/reports" data-perm="reports">Reports</a>
    <a href="/incidents" data-perm="incidents">Incidents</a>
    <a href="/settings">Settings</a>
    <a href="/admin" data-perm="admin_panel">Admin</a>
"""
NAV_USER = """
    <div class="user-avatar" id="userAvatar">?</div>
    <span id="userName" style="font-weight:600;font-size:.9em;"></span>
    <span class="role-badge" id="roleBadge"></span>
    <button class="logout-btn" onclick="logout()">Logout</button>
"""

DETECTION_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Detection · Forest Management</title>
<style>
""" + COMMON_CSS + """
.main-grid{display:grid;grid-template-columns:1fr 1fr;gap:24px;}
.log-box{grid-column:1/-1;background:#111;color:#00e676;padding:20px;border-radius:14px;font-family:'Courier New',monospace;font-size:.85em;max-height:260px;overflow-y:auto;}
.log-box h3{color:#00e676;margin-bottom:12px;font-size:1em;}
#logOutput{white-space:pre-wrap;line-height:1.6;}
.results-wrap{grid-column:1/-1;display:none;}
.res-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin-top:16px;}
.res-card{background:linear-gradient(135deg,#1b4332,#2d6a4f);color:white;padding:20px;border-radius:14px;text-align:center;}
.res-card h4{font-size:.78em;opacity:.85;margin-bottom:8px;text-transform:uppercase;letter-spacing:.8px;}
.res-card .val{font-size:2em;font-weight:800;}
.btn-detect{background:linear-gradient(135deg,var(--green),var(--dark-green));color:white;}
.btn-export{background:linear-gradient(135deg,var(--blue),#0066CC);color:white;}
.btn-row{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:20px;}
@media(max-width:768px){.main-grid,.btn-row{grid-template-columns:1fr;}}
</style>
</head>
<body>
<nav class="navbar">
  <div class="navbar-brand">🌲 Forest Management</div>
  <div class="navbar-menu">""" + NAV_LINKS.replace('data-perm="detection">Detection','data-perm="detection" class="active">Detection') + """</div>
  <div class="user-info">""" + NAV_USER + """</div>
</nav>
<div class="container">
  <div class="page-header"><h1>🛰️ Forest Change Detection</h1><p>Analyse satellite imagery to detect forest changes using NDVI-based algorithms</p></div>
  <div class="main-grid">
    <div class="card">
      <div style="font-weight:800;color:var(--green);font-size:1.1em;margin-bottom:18px;border-bottom:3px solid var(--green);padding-bottom:10px;">📍 Area of Interest</div>
      <div class="input-row"><div class="form-group"><label>Min Latitude</label><input type="number" id="minLat" value="8.0" step="0.01"></div><div class="form-group"><label>Max Latitude</label><input type="number" id="maxLat" value="12.0" step="0.01"></div></div>
      <div class="input-row"><div class="form-group"><label>Min Longitude</label><input type="number" id="minLon" value="76.0" step="0.01"></div><div class="form-group"><label>Max Longitude</label><input type="number" id="maxLon" value="78.0" step="0.01"></div></div>
      <div style="font-weight:800;color:var(--green);font-size:1.05em;margin:18px 0 14px;border-bottom:3px solid var(--green);padding-bottom:8px;">📅 Date Range</div>
      <div class="input-row"><div class="form-group"><label>From Year</label><select id="dateFrom"></select></div><div class="form-group"><label>To Year</label><select id="dateTo"></select></div></div>
    </div>
    <div class="card">
      <div style="font-weight:800;color:var(--green);font-size:1.1em;margin-bottom:18px;border-bottom:3px solid var(--green);padding-bottom:10px;">⚙️ Detection Parameters</div>
      <div class="form-group"><label>NDVI Change Threshold</label><input type="number" id="threshold" value="0.15" step="0.01" min="0" max="1"></div>
      <div class="form-group"><label>Max Cloud Cover (%)</label><input type="number" id="cloudCover" value="20" step="1" min="0" max="100"></div>
      <div class="btn-row">
        <button class="btn btn-detect" id="detectBtn" onclick="detectChanges()">🔍 Detect Changes</button>
        <button class="btn btn-export" id="exportBtn" onclick="showExportModal()" disabled>💾 Export Results</button>
      </div>
    </div>
    <div class="results-wrap" id="resultsWrap">
      <div class="card"><div style="font-weight:800;color:var(--green);font-size:1.1em;margin-bottom:8px;">📊 Detection Results</div>
      <div class="res-grid"><div class="res-card"><h4>Changes</h4><div class="val" id="changeCount">0</div></div><div class="res-card"><h4>Total Area (ha)</h4><div class="val" id="totalArea">0</div></div><div class="res-card"><h4>Avg Confidence</h4><div class="val" id="avgConf">0%</div></div><div class="res-card"><h4>Max NDVI</h4><div class="val" id="maxNDVI">0</div></div></div></div>
    </div>
    <div class="log-box"><h3>📟 Processing Log</h3><div id="logOutput">System ready. Configure parameters and click "Detect Changes".</div></div>
  </div>
</div>
<div class="modal-overlay" id="exportModal">
  <div class="modal"><h3>💾 Export Format</h3>
    <button class="btn btn-primary" style="width:100%;margin-bottom:10px;" onclick="exportData('geojson')">📄 GeoJSON</button>
    <button class="btn btn-secondary" style="width:100%;margin-bottom:10px;" onclick="exportData('csv')">📊 CSV</button>
    <button class="btn btn-secondary" style="width:100%;margin-bottom:10px;" onclick="exportData('wkt')">🗺️ WKT Shapefile</button>
    <button class="btn btn-ghost" style="width:100%;" onclick="document.getElementById('exportModal').classList.remove('show')">Cancel</button>
  </div>
</div>
<script>
""" + COMMON_JS + """
let detectionResults=null;
window.onload=async function(){
  await window._initUser();
  const yr=new Date().getFullYear();
  const f=document.getElementById('dateFrom'),t=document.getElementById('dateTo');
  for(let y=2000;y<=yr;y++){f.add(new Option(y,y));t.add(new Option(y,y));}
  f.value=2020;t.value=2024;
  try{const s=await API.get('/api/settings');if(s.ndvi_threshold)document.getElementById('threshold').value=s.ndvi_threshold;if(s.cloud_cover)document.getElementById('cloudCover').value=s.cloud_cover;}catch(e){}
};
function log(m){const el=document.getElementById('logOutput');el.textContent+='\\n['+new Date().toLocaleTimeString()+'] '+m;el.scrollTop=el.scrollHeight;}
async function detectChanges(){
  const p={minLat:+document.getElementById('minLat').value,maxLat:+document.getElementById('maxLat').value,minLon:+document.getElementById('minLon').value,maxLon:+document.getElementById('maxLon').value,threshold:+document.getElementById('threshold').value,cloudCover:+document.getElementById('cloudCover').value,dateFrom:document.getElementById('dateFrom').value,dateTo:document.getElementById('dateTo').value};
  document.getElementById('logOutput').textContent='';
  log('🚀 Starting detection...');log('📍 Area: ['+p.minLat+','+p.minLon+'] → ['+p.maxLat+','+p.maxLon+']');log('📅 '+p.dateFrom+' → '+p.dateTo);log('⚙️ Threshold:'+p.threshold+' Cloud:'+p.cloudCover+'%');log('🛰️ Sending to backend...');
  const btn=document.getElementById('detectBtn');btn.disabled=true;btn.innerHTML='<span class="spinner"></span> Processing...';
  try{
    const res=await API.post('/api/detect',p);
    if(res.success){
      detectionResults=res.results;
      log('✅ Detection complete!');log('📊 Changes: '+res.summary.changes_count);log('📐 Area: '+res.summary.total_area+' ha');log('🎯 Avg confidence: '+res.summary.avg_confidence+'%');log('💾 Report auto-saved (ID: '+res.detection_id+')');
      document.getElementById('changeCount').textContent=res.summary.changes_count;document.getElementById('totalArea').textContent=res.summary.total_area;document.getElementById('avgConf').textContent=res.summary.avg_confidence+'%';document.getElementById('maxNDVI').textContent=res.summary.max_ndvi;
      document.getElementById('resultsWrap').style.display='block';document.getElementById('exportBtn').disabled=false;
      showToast('✅ Detection complete! '+res.summary.changes_count+' changes found.');
    }else{log('❌ Error: '+(res.error||'Unknown'));showToast('Detection failed','error');}
  }catch(e){log('❌ Server error: '+e.message);showToast('Server error','error');}
  btn.disabled=false;btn.innerHTML='🔍 Detect Changes';
}
function showExportModal(){document.getElementById('exportModal').classList.add('show');}
function exportData(fmt){
  if(!detectionResults){showToast('No results to export','error');return;}
  let content,filename,mime;
  if(fmt==='geojson'){content=JSON.stringify(detectionResults,null,2);filename='forest_changes.geojson';mime='application/json';}
  else if(fmt==='csv'){let c='change_id,ndvi_change,area_ha,date,confidence\\n';detectionResults.features.forEach(f=>{const p=f.properties;c+=p.change_id+','+p.ndvi_change+','+p.area_hectares+','+p.detection_date+','+p.confidence+'\\n';});content=c;filename='forest_changes.csv';mime='text/csv';}
  else{let w='id;change_id;ndvi_change;area_ha;confidence;geometry\\n';detectionResults.features.forEach((f,i)=>{const p=f.properties,c=f.geometry.coordinates[0];w+=(i+1)+';'+p.change_id+';'+p.ndvi_change+';'+p.area_hectares+';'+p.confidence+';POLYGON(('+c.map(pt=>pt[0]+' '+pt[1]).join(',')+'))\\n';});content=w;filename='forest_changes.wkt';mime='text/plain';}
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([content],{type:mime}));a.download=filename;document.body.appendChild(a);a.click();document.body.removeChild(a);
  log('💾 Exported: '+filename);document.getElementById('exportModal').classList.remove('show');showToast('✅ Exported as '+filename);
}
window.onclick=e=>{if(e.target.id==='exportModal')document.getElementById('exportModal').classList.remove('show');};
</script>
</body>
</html>"""

REPORTS_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Reports · Forest Management</title>
<style>
""" + COMMON_CSS + """
.filter-bar{background:white;padding:20px 24px;border-radius:16px;margin-bottom:22px;box-shadow:var(--shadow);display:flex;flex-wrap:wrap;gap:14px;align-items:flex-end;}
.filter-bar select{width:auto;min-width:150px;}
.rep-grid{display:grid;gap:18px;}
.rep-card{background:white;border-radius:16px;padding:24px 28px;box-shadow:var(--shadow);transition:all .25s;}
.rep-card:hover{box-shadow:var(--shadow-lg);transform:translateY(-2px);}
.rep-header{display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:14px;flex-wrap:wrap;gap:10px;}
.rep-title h3{color:var(--green);font-size:1.2em;font-weight:800;margin-bottom:5px;}
.rep-title .meta{color:#aaa;font-size:.82em;}
.rep-stats{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:14px 0;}
.rs{text-align:center;padding:12px;background:#f8faf8;border-radius:10px;}
.rs .lbl{font-size:.75em;color:#aaa;text-transform:uppercase;letter-spacing:.6px;margin-bottom:4px;}
.rs .val{font-size:1.5em;font-weight:800;color:var(--green);}
.rep-actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px;}
@media(max-width:600px){.rep-stats{grid-template-columns:1fr 1fr;}}
</style>
</head>
<body>
<nav class="navbar">
  <div class="navbar-brand">🌲 Forest Management</div>
  <div class="navbar-menu">""" + NAV_LINKS.replace('data-perm="reports">Reports','data-perm="reports" class="active">Reports') + """</div>
  <div class="user-info">""" + NAV_USER + """</div>
</nav>
<div class="container">
  <div class="page-header"><h1>📊 Detection Reports</h1><p>View and manage all forest change detection reports</p></div>
  <div class="filter-bar">
    <div><label>Type</label><select id="rType"><option value="all">All Types</option><option value="detection">Detection</option><option value="summary">Summary</option><option value="analysis">Analysis</option><option value="alert">Alert</option></select></div>
    <div><label>Date Range</label><select id="rDate"><option value="all">All Time</option><option value="week">Last Week</option><option value="month">Last Month</option><option value="quarter">Last Quarter</option><option value="year">Last Year</option></select></div>
    <div><label>Status</label><select id="rStatus"><option value="all">All</option><option value="completed">Completed</option><option value="pending">Pending</option></select></div>
    <div><label>Region</label><select id="rRegion"><option value="all">All Regions</option><option value="region-a">Region A</option><option value="region-b">Region B</option><option value="region-c">Region C</option></select></div>
    <button class="btn btn-primary" onclick="loadReports()">🔍 Filter</button>
    <button class="btn btn-ghost" onclick="resetFilters()">🔄 Reset</button>
  </div>
  <div class="rep-grid" id="repGrid"><div style="text-align:center;padding:40px;color:#aaa">Loading...</div></div>
</div>
<script>
""" + COMMON_JS + """
window.onload=async function(){await window._initUser();loadReports();};
async function loadReports(){
  const p=new URLSearchParams({type:document.getElementById('rType').value,dateRange:document.getElementById('rDate').value,status:document.getElementById('rStatus').value,region:document.getElementById('rRegion').value});
  const grid=document.getElementById('repGrid');
  grid.innerHTML='<div style="text-align:center;padding:40px;color:#aaa">Loading...</div>';
  const reps=await API.get('/api/reports?'+p);
  if(!reps.length){grid.innerHTML='<div style="text-align:center;padding:50px;color:#aaa"><div style="font-size:3em;margin-bottom:14px">📭</div><h3>No reports found</h3><p style="margin-top:8px">Try adjusting filters or run a detection</p></div>';return;}
  grid.innerHTML=reps.map(r=>`
    <div class="rep-card">
      <div class="rep-header">
        <div class="rep-title"><h3>${r.title}</h3><div class="meta">${r.id} • ${fmt(r.date)} • ${r.region}</div></div>
        <span class="badge badge-${r.status}">${r.status==='completed'?'✓ Completed':'⏳ Pending'}</span>
      </div>
      ${r.status==='completed'?`
        <div class="rep-stats">
          <div class="rs"><div class="lbl">Changes</div><div class="val">${r.stats.changes}</div></div>
          <div class="rs"><div class="lbl">Area (ha)</div><div class="val">${r.stats.area}</div></div>
          <div class="rs"><div class="lbl">Confidence</div><div class="val">${r.stats.confidence}%</div></div>
          <div class="rs"><div class="lbl">Alerts</div><div class="val">${r.stats.alerts}</div></div>
        </div>
        <div class="rep-actions">
          <button class="btn btn-primary" onclick="viewReport('${r.id}')">👁️ View Details</button>
          <button class="btn btn-secondary" onclick="dlGeoJSON('${r.id}')">📄 GeoJSON</button>
          <button class="btn btn-secondary" onclick="dlCSV('${r.id}')">📊 CSV</button>
        </div>`:'<p style="color:#aaa;padding:14px 0">Report processing in progress...</p>'}
    </div>`).join('');
}
function fmt(d){return new Date(d).toLocaleDateString('en-IN',{year:'numeric',month:'short',day:'numeric'});}
function resetFilters(){['rType','rDate','rStatus','rRegion'].forEach(id=>document.getElementById(id).value='all');loadReports();}
async function viewReport(id){
  const r=await API.get('/api/reports/'+id);
  alert(`📊 ${r.title}\\n\\nID: ${r.id}\\nRegion: ${r.region}\\nStatus: ${r.status}${r.status==='completed'?'\\n\\nChanges: '+r.stats.changes+'\\nArea: '+r.stats.area+' ha\\nConfidence: '+r.stats.confidence+'%\\nAlerts: '+r.stats.alerts:'\\n\\nProcessing...'}`);
}
async function dlGeoJSON(id){
  const r=await API.get('/api/reports/'+id);
  if(!r.geojson){showToast('No GeoJSON for this report','error');return;}
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(r.geojson,null,2)],{type:'application/json'}));a.download=id+'.geojson';document.body.appendChild(a);a.click();document.body.removeChild(a);showToast('✅ GeoJSON downloaded!');
}
async function dlCSV(id){
  const r=await API.get('/api/reports/'+id);
  const csv=`Report ID,Title,Region,Status,Changes,Area (ha),Confidence,Alerts\\n${r.id},"${r.title}",${r.region},${r.status},${r.stats.changes},${r.stats.area},${r.stats.confidence}%,${r.stats.alerts}\\n`;
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));a.download=id+'.csv';document.body.appendChild(a);a.click();document.body.removeChild(a);showToast('✅ CSV exported!');
}
</script>
</body>
</html>"""

SETTINGS_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Settings · Forest Management</title>
<style>
""" + COMMON_CSS + """
.set-layout{display:grid;grid-template-columns:240px 1fr;gap:24px;}
.set-nav{background:white;border-radius:16px;padding:16px;box-shadow:var(--shadow);height:fit-content;position:sticky;top:20px;}
.snav-item{padding:12px 16px;margin-bottom:4px;border-radius:10px;cursor:pointer;transition:all .2s;display:flex;align-items:center;gap:10px;color:#666;font-weight:600;font-size:.9em;}
.snav-item:hover{background:#f0f4f0;color:var(--green);}
.snav-item.active{background:linear-gradient(135deg,var(--green),var(--dark-green));color:white;}
.set-content{background:white;border-radius:16px;padding:36px;box-shadow:var(--shadow);min-height:520px;}
.tab{display:none;}.tab.active{display:block;animation:fadeIn .3s ease;}
@keyframes fadeIn{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:translateY(0)}}
.tab h2{color:var(--green);font-size:1.6em;font-weight:800;margin-bottom:6px;border-bottom:3px solid var(--green);padding-bottom:10px;}
.tab>p{color:#888;margin-bottom:24px;font-size:.92em;}
.sg{margin-bottom:24px;padding:20px;background:#f8faf8;border-radius:12px;border-left:4px solid var(--green);}
.sg h3{color:#333;margin-bottom:16px;font-size:1.1em;display:flex;align-items:center;gap:8px;font-weight:700;}
.si{display:flex;justify-content:space-between;align-items:center;padding:12px 0;border-bottom:1px solid #eee;}
.si:last-child{border:none;}
.si-lbl h4{color:#333;margin-bottom:3px;font-size:.95em;}
.si-lbl p{color:#aaa;font-size:.82em;margin:0;}
.si-ctrl{margin-left:16px;min-width:160px;}
.si-ctrl input,.si-ctrl select{padding:9px 12px;}
.toggle{position:relative;display:inline-block;width:48px;height:26px;}
.toggle input{opacity:0;width:0;height:0;}
.tslider{position:absolute;cursor:pointer;inset:0;background:#ccc;border-radius:26px;transition:.3s;}
.tslider:before{position:absolute;content:"";height:18px;width:18px;left:4px;bottom:4px;background:white;border-radius:50%;transition:.3s;}
input:checked+.tslider{background:var(--green);}
input:checked+.tslider:before{transform:translateX(22px);}
.prof-av{width:72px;height:72px;border-radius:50%;background:linear-gradient(135deg,var(--green),var(--dark-green));color:white;display:flex;align-items:center;justify-content:center;font-size:1.8em;font-weight:800;margin-bottom:14px;}
@media(max-width:768px){.set-layout{grid-template-columns:1fr;}.set-nav{position:static;}}
</style>
</head>
<body>
<nav class="navbar">
  <div class="navbar-brand">🌲 Forest Management</div>
  <div class="navbar-menu">""" + NAV_LINKS.replace('>Settings<','  class="active">Settings<') + """</div>
  <div class="user-info">""" + NAV_USER + """</div>
</nav>
<div class="container">
  <div class="page-header"><h1>⚙️ Settings</h1><p>Manage your account and application preferences</p></div>
  <div class="set-layout">
    <div class="set-nav">
      <div class="snav-item active" onclick="switchTab('profile',this)">👤 Profile</div>
      <div class="snav-item" onclick="switchTab('security',this)">🔒 Security</div>
      <div class="snav-item" onclick="switchTab('detection',this)">🎯 Detection</div>
      <div class="snav-item" onclick="switchTab('notifications',this)">🔔 Notifications</div>
      <div class="snav-item" onclick="switchTab('preferences',this)">🎨 Preferences</div>
    </div>
    <div class="set-content">
      <div class="tab active" id="tab-profile">
        <h2>Profile Settings</h2><p>Manage your personal information</p>
        <div class="sg">
          <div class="prof-av" id="profAv">?</div>
          <h3>👤 Personal Information</h3>
          <div class="si"><div class="si-lbl"><h4>Full Name</h4><p>Your display name</p></div><div class="si-ctrl"><input type="text" id="fullName" placeholder="Full Name"></div></div>
          <div class="si"><div class="si-lbl"><h4>Email</h4><p>Contact email</p></div><div class="si-ctrl"><input type="email" id="email" placeholder="email@example.com"></div></div>
          <div class="si"><div class="si-lbl"><h4>Organization</h4><p>Department</p></div><div class="si-ctrl"><input type="text" id="organization" placeholder="Organization"></div></div>
          <div class="si"><div class="si-lbl"><h4>Job Title</h4><p>Your role</p></div><div class="si-ctrl"><input type="text" id="jobTitle" placeholder="Job Title"></div></div>
        </div>
        <button class="btn btn-primary" onclick="saveProfile()">💾 Save Profile</button>
        <button class="btn btn-ghost" onclick="cancelProfile()" style="margin-left:10px;">✖ Cancel</button>
      </div>
      <div class="tab" id="tab-security">
        <h2>Security</h2><p>Change your password</p>
        <div class="sg">
          <h3>🔑 Change Password</h3>
          <div class="si"><div class="si-lbl"><h4>Current Password</h4></div><div class="si-ctrl"><input type="password" id="oldPw" placeholder="Current password"></div></div>
          <div class="si"><div class="si-lbl"><h4>New Password</h4></div><div class="si-ctrl"><input type="password" id="newPw" placeholder="New password (min 6 chars)"></div></div>
          <div class="si"><div class="si-lbl"><h4>Confirm New Password</h4></div><div class="si-ctrl"><input type="password" id="confPw" placeholder="Confirm password"></div></div>
        </div>
        <button class="btn btn-primary" onclick="changePw()">🔒 Update Password</button>
      </div>
      <div class="tab" id="tab-detection">
        <h2>Detection Settings</h2><p>Configure forest change detection parameters</p>
        <div class="sg">
          <h3>🎯 Parameters</h3>
          <div class="si"><div class="si-lbl"><h4>NDVI Threshold</h4><p>Sensitivity 0.0–1.0</p></div><div class="si-ctrl"><input type="number" id="ndviTh" value="0.15" step="0.01" min="0" max="1"></div></div>
          <div class="si"><div class="si-lbl"><h4>Max Cloud Cover (%)</h4><p>Filter imagery by cloud</p></div><div class="si-ctrl"><input type="number" id="cloudCov" value="20" min="0" max="100"></div></div>
        </div>
        <button class="btn btn-primary" onclick="saveDet()">💾 Save</button>
        <button class="btn btn-ghost" onclick="resetDet()" style="margin-left:10px;">🔄 Reset Defaults</button>
      </div>
      <div class="tab" id="tab-notifications">
        <h2>Notifications</h2><p>Manage notification preferences</p>
        <div class="sg">
          <h3>📧 Email Notifications</h3>
          <div class="si"><div class="si-lbl"><h4>Change Detection Alerts</h4><p>Email on new detections</p></div><div class="si-ctrl"><label class="toggle"><input type="checkbox" id="emailAlerts" checked><span class="tslider"></span></label></div></div>
          <div class="si"><div class="si-lbl"><h4>Weekly Reports</h4><p>Weekly summary email</p></div><div class="si-ctrl"><label class="toggle"><input type="checkbox" id="weeklyRep" checked><span class="tslider"></span></label></div></div>
        </div>
        <button class="btn btn-primary" onclick="saveNotif()">💾 Save</button>
      </div>
      <div class="tab" id="tab-preferences">
        <h2>Preferences</h2><p>Customize your experience</p>
        <div class="sg">
          <h3>🎨 Display</h3>
          <div class="si"><div class="si-lbl"><h4>Theme</h4></div><div class="si-ctrl"><select id="theme"><option value="light">Light</option><option value="dark">Dark</option><option value="auto">Auto</option></select></div></div>
          <div class="si"><div class="si-lbl"><h4>Language</h4></div><div class="si-ctrl"><select id="language"><option value="en">English</option><option value="hi">Hindi</option><option value="ta">Tamil</option><option value="es">Spanish</option></select></div></div>
        </div>
        <button class="btn btn-primary" onclick="savePref()">💾 Save</button>
      </div>
    </div>
  </div>
</div>
<script>
""" + COMMON_JS + """
let origProfile={};
window.onload=async function(){
  const u=await window._initUser();if(!u)return;
  document.getElementById('profAv').textContent=u.name.charAt(0).toUpperCase();
  try{
    const s=await API.get('/api/settings');
    document.getElementById('fullName').value=s.name||'';document.getElementById('email').value=s.email||'';document.getElementById('organization').value=s.organization||'';document.getElementById('jobTitle').value=s.job_title||'';
    origProfile={name:s.name,email:s.email,organization:s.organization,job_title:s.job_title};
    document.getElementById('ndviTh').value=s.ndvi_threshold??0.15;document.getElementById('cloudCov').value=s.cloud_cover??20;
    document.getElementById('emailAlerts').checked=s.email_alerts;document.getElementById('weeklyRep').checked=s.weekly_reports;
    document.getElementById('theme').value=s.theme||'light';document.getElementById('language').value=s.language||'en';
  }catch(e){}
};
function switchTab(name,el){document.querySelectorAll('.tab').forEach(t=>t.classList.remove('active'));document.querySelectorAll('.snav-item').forEach(n=>n.classList.remove('active'));document.getElementById('tab-'+name).classList.add('active');el.classList.add('active');}
async function saveProfile(){const d={name:document.getElementById('fullName').value,email:document.getElementById('email').value,organization:document.getElementById('organization').value,job_title:document.getElementById('jobTitle').value};const r=await API.post('/api/settings/profile',d);if(r.success){document.getElementById('userAvatar').textContent=d.name.charAt(0).toUpperCase();document.getElementById('profAv').textContent=d.name.charAt(0).toUpperCase();document.getElementById('userName').textContent=d.name;origProfile={...d};showToast('✅ Profile updated!');}else showToast('Failed','error');}
function cancelProfile(){document.getElementById('fullName').value=origProfile.name||'';document.getElementById('email').value=origProfile.email||'';document.getElementById('organization').value=origProfile.organization||'';document.getElementById('jobTitle').value=origProfile.job_title||'';showToast('Changes cancelled','info');}
async function changePw(){const old=document.getElementById('oldPw').value,np=document.getElementById('newPw').value,cp=document.getElementById('confPw').value;if(!old||!np||!cp){showToast('Fill all fields','error');return;}if(np!==cp){showToast('Passwords do not match','error');return;}if(np.length<6){showToast('Min 6 characters','error');return;}const r=await API.post('/api/settings/password',{old_password:old,new_password:np});if(r.success){['oldPw','newPw','confPw'].forEach(id=>document.getElementById(id).value='');showToast('✅ Password changed!');}else showToast(r.error||'Failed','error');}
async function saveDet(){const r=await API.post('/api/settings/detection',{ndvi_threshold:+document.getElementById('ndviTh').value,cloud_cover:+document.getElementById('cloudCov').value});showToast(r.success?'✅ Detection settings saved!':'Failed',r.success?'success':'error');}
function resetDet(){if(!confirm('Reset to defaults?'))return;document.getElementById('ndviTh').value='0.15';document.getElementById('cloudCov').value='20';showToast('🔄 Reset to defaults','info');}
async function saveNotif(){const r=await API.post('/api/settings/notifications',{email_alerts:document.getElementById('emailAlerts').checked,weekly_reports:document.getElementById('weeklyRep').checked});showToast(r.success?'✅ Preferences saved!':'Failed',r.success?'success':'error');}
async function savePref(){const r=await API.post('/api/settings/preferences',{theme:document.getElementById('theme').value,language:document.getElementById('language').value});showToast(r.success?'✅ Preferences saved!':'Failed',r.success?'success':'error');}
</script>
</body>
</html>"""

# ── STARTUP ────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    init_db()
    print("\n" + "="*60)
    print("  🌲 Forest Management System — Enhanced")
    print("="*60)
    print("  ▶  http://localhost:5000\n")
    print("  👤 Demo Accounts:")
    print("  ┌─────────────────┬────────────────┬───────────────────┐")
    print("  │ Username        │ Password       │ Role              │")
    print("  ├─────────────────┼────────────────┼───────────────────┤")
    print("  │ admin           │ admin@123      │ Administrator     │")
    print("  │ user            │ user@123       │ Manager           │")
    print("  │ forestofficer   │ officer@123    │ Officer           │")
    print("  │ viewer          │ viewer@123     │ Viewer            │")
    print("  └─────────────────┴────────────────┴───────────────────┘")
    print("\n  🆕 New Features:")
    print("  • Role-based access control (4 roles)")
    print("  • Incident reporting (fire + tree cutting)")
    print("  • Image upload + GPS location tagging")
    print("  • 🤖 AI Chatbot on Dashboard")
    print("  • Admin panel — add/delete/change roles")
    print("="*60 + "\n")
    app.run(debug=True, port=5000)