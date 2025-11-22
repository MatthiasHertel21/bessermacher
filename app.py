from flask import Flask, render_template, jsonify, send_from_directory, request, make_response, url_for, abort, flash, redirect, session
import requests
from functools import lru_cache
import os
import json
import hashlib, hmac, secrets
import datetime as dt
from threading import Lock
import random
from werkzeug.utils import secure_filename
import markdown as md
import bleach
from markupsafe import Markup

app = Flask(__name__)
app.secret_key = os.environ.get('APP_SECRET') or 'dev-insecure-change'
DATA_FILE = os.path.join(os.path.dirname(__file__), 'data', 'bessermacher.json')
REQ_FILE = os.path.join(os.path.dirname(__file__), 'data', 'requirements.json')
USERS_FILE = os.path.join(os.path.dirname(__file__), 'data', 'users.json')
DOCS_FILE = os.path.join(os.path.dirname(__file__), 'data', 'documents.json')
CONTACTS_FILE = os.path.join(os.path.dirname(__file__), 'data', 'contacts.json')
SOCIAL_FILE = os.path.join(os.path.dirname(__file__), 'data', 'social_links.json')
THEME_FILE = os.path.join(os.path.dirname(__file__), 'data', 'theme.json')
_data_lock = Lock()
ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg'}
PDF_EXTENSIONS = {'.pdf'}
CONTENT_FILE = os.path.join(os.path.dirname(__file__), 'data', 'content_blocks.json')

@app.route('/', methods=['GET','POST'])
def home():
    # Real login directly on homepage now
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''
        users_data = _read_users()
        users = users_data.get('users', [])
        for u in users:
            if u.get('username') == username and _verify_password(u.get('pw_hash',''), password):
                session['uid'] = u['id']
                # track last login timestamp
                try:
                    u['last_login_at'] = dt.datetime.utcnow().isoformat()
                    _write_users(users_data)
                except Exception:
                    pass
                return redirect(url_for('new_home'))
        return render_template('index.html', error='Ungültige Zugangsdaten'), 401
    if current_user():
        return redirect(url_for('new_home'))
    return render_template('index.html')

@app.route('/home')
def new_home():
    return render_template('home.html')

@app.route('/personen')
def personen_list():
    data = _read_data(); people = data.get('people', [])
    # zufällige Reihenfolge pro Seitenaufruf
    shuffled = people[:]  # copy
    random.shuffle(shuffled)
    return render_template('personen_list.html', people=shuffled)

@app.route('/personen/<slug>')
def personen_detail(slug):
    data = _read_data(); people = data.get('people', [])
    def _candidates(p):
        vals = []
        s = (p.get('slug') or '').strip()
        if s:
            vals.append(s)
            vals.append(_slugify(s))
        name = (p.get('name') or '').strip()
        if name:
            vals.append(_slugify(name))
        return [v for v in vals if v]
    person = None
    for p in people:
        if slug in _candidates(p):
            person = p; break
    if not person:
        abort(404)
    # Render bio markdown (store cached html later if needed)
    bio_src = (person.get('bio_md') or person.get('bio') or '').strip()
    bio_html = ''
    if bio_src:
        try:
            raw_html = md.markdown(bio_src, extensions=['extra', 'sane_lists', 'smarty'])
            allowed_tags = bleach.sanitizer.ALLOWED_TAGS.union({'p','br','hr','pre','code','blockquote','ul','ol','li','h1','h2','h3','h4','strong','em','a'})
            allowed_attrs = {**bleach.sanitizer.ALLOWED_ATTRIBUTES, 'a': ['href','title','rel','target']}
            bio_html = bleach.clean(raw_html, tags=allowed_tags, attributes=allowed_attrs)
        except Exception:
            bio_html = ''
    return render_template('personen_detail.html', person=person, bio_html=bio_html)

@app.route('/personen/dodekaeder')
@app.route('/personen/3d')
def personen_dodekaeder():
    # reuse existing page for now (template still named historic)
    return render_template('bessermacher_sachsen.html')

@app.route('/artikel')
def artikel_list():
    """Öffentliche Liste veröffentlichter (released) und freigegebener (public) Dokumente als Artikel."""
    docs = _read_documents().get('documents', [])
    public_docs = [d for d in docs if (d.get('public') is True) and (d.get('status') == 'released')]
    # sort nach veröffentlicht (published_at) oder created_at absteigend
    def _sort_key(d):
        return (d.get('published_at') or d.get('created_at') or '')
    public_docs = sorted(public_docs, key=_sort_key, reverse=True)
    return render_template('artikel_list.html', articles=public_docs)

@app.route('/kontakt', methods=['GET','POST'])
def kontakt():
    """Kontaktformular-Seite (früher fälschlich unter /artikel angezeigt)."""
    msg_sent = False
    error = None
    if request.method == 'POST':
        name = (request.form.get('name') or '').strip()
        email = (request.form.get('email') or '').strip()
        message = (request.form.get('message') or '').strip()
        hp = (request.form.get('website') or '').strip()  # Honeypot gegen Bots
        if hp:
            error = 'Spam Verdacht.'
        elif not name or not email or not message:
            error = 'Bitte alle Felder ausfüllen.'
        else:
            # Speichere Einreichung statt E-Mail zu senden
            contacts = _read_contacts(); lst = contacts.get('contacts', [])
            new_id = max([c.get('id',0) for c in lst] or [0]) + 1
            now = dt.datetime.utcnow().isoformat()
            rec = {
                'id': new_id,
                'name': name,
                'email': email,
                'message': message,
                'status': 'open',  # open | done
                'created_at': now,
                'updated_at': now,
                'done_at': None,
                'done_by': None,
                'comments': []
            }
            lst.append(rec)
            contacts['contacts'] = lst
            _write_contacts(contacts)
            msg_sent = True
    return render_template('kontakt.html', sent=msg_sent, error=error)

def _send_contact_mail(name: str, email: str, message: str) -> bool:
    """Sendet eine einfache Text-Mail über SMTP. Erwartet ENV Variablen:
    SMTP_HOST, SMTP_PORT (optional, default 587), SMTP_USER, SMTP_PASS, MAIL_FROM(optional), MAIL_TO(optional).
    Rückgabewert True bei Erfolg, sonst False.
    """
    import re, os, smtplib
    from email.message import EmailMessage
    # Basic email validation
    if not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
        return False
    host = os.environ.get('SMTP_HOST')
    if not host:
        return False
    try:
        port = int(os.environ.get('SMTP_PORT', '587'))
    except ValueError:
        port = 587
    user = os.environ.get('SMTP_USER')
    pwd = os.environ.get('SMTP_PASS')
    mail_from = os.environ.get('MAIL_FROM') or user or 'noreply@localhost'
    mail_to = os.environ.get('MAIL_TO') or user or mail_from
    try:
        msg = EmailMessage()
        msg['Subject'] = f"[Kontakt] {name}"
        msg['From'] = mail_from
        msg['To'] = mail_to
        msg['Reply-To'] = email
        body = f"Name: {name}\nEmail: {email}\n\nNachricht:\n{message}\n"
        msg.set_content(body)
        with smtplib.SMTP(host, port, timeout=10) as s:
            try:
                s.starttls()
            except Exception:
                pass
            if user and pwd:
                try:
                    s.login(user, pwd)
                except Exception:
                    return False
            s.send_message(msg)
        return True
    except Exception:
        return False

@app.route('/sitemap.xml')
def sitemap():
    pages = []
    lastmod = dt.datetime.utcnow().date().isoformat()
    # static routes
    static_routes = ['home','personen_list','artikel_list','kontakt','impressum','datenschutz','personen_dodekaeder']
    for r in static_routes:
        try:
            loc = url_for(r, _external=True)
            pages.append({'loc': loc, 'lastmod': lastmod})
        except Exception:
            pass
    # people
    data = _read_data(); people = data.get('people', [])
    for p in people:
        slug = p.get('slug') or _slugify(p.get('name',''))
        loc = url_for('personen_detail', slug=slug, _external=True)
        pages.append({'loc': loc, 'lastmod': lastmod})
    xml = ['<?xml version="1.0" encoding="UTF-8"?>','<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for pg in pages:
        xml.append(f"  <url><loc>{pg['loc']}</loc><lastmod>{pg['lastmod']}</lastmod></url>")
    xml.append('</urlset>')
    resp = make_response('\n'.join(xml))
    resp.headers['Content-Type'] = 'application/xml'
    return resp

@app.route('/robots.txt')
def robots():
    lines = [
        'User-agent: *',
        'Disallow:',
        f'Sitemap: {url_for("sitemap", _external=True)}'
    ]
    return make_response('\n'.join(lines))

@app.route('/logo')
def logo():
    """Endpoint für das Bessermacher Logo als SVG (Sachsen Design)"""
    return '''<?xml version="1.0" encoding="UTF-8"?>
<svg viewBox="0 0 200 200" xmlns="http://www.w3.org/2000/svg">
    <!-- Äußerer Ring (Sachsen-Grün) -->
    <circle cx="100" cy="100" r="90" fill="none" stroke="#1e8d2c" stroke-width="8"/>
    
    <!-- Innerer Kreis (Hintergrund) -->
    <circle cx="100" cy="100" r="75" fill="#ffffff" stroke="#1e8d2c" stroke-width="2"/>
    
    <!-- Stilisiertes Zahnrad/Stern (angelehnt an Sachsen-Wappen) -->
    <g transform="translate(100,100)" fill="#1e8d2c">
        <!-- Zentrale Sterne/Zacken -->
        <path d="M0,-50 L10,-30 L30,-35 L15,-15 L25,5 L0,-10 L-25,5 L-15,-15 L-30,-35 L-10,-30 Z"/>
        <path d="M0,50 L-10,30 L-30,35 L-15,15 L-25,-5 L0,10 L25,-5 L15,15 L30,35 L10,30 Z"/>
        <path d="M-50,0 L-30,-10 L-35,-30 L-15,-15 L5,-25 L-10,0 L5,25 L-15,15 L-35,30 L-30,10 Z"/>
        <path d="M50,0 L30,10 L35,30 L15,15 L-5,25 L10,0 L-5,-25 L15,-15 L35,-30 L30,-10 Z"/>
    </g>
    
    <!-- Zentraler Kreis -->
    <circle cx="100" cy="100" r="20" fill="#FFD700" stroke="#1e8d2c" stroke-width="2"/>
    
    <!-- Aufwärtspfeil im Zentrum -->
    <path d="M100,85 L92,95 L96,95 L96,115 L104,115 L104,95 L108,95 Z" fill="#1e8d2c"/>
    
    <!-- Schriftzug Rahmen -->
    <rect x="30" y="160" width="140" height="30" rx="15" fill="rgba(255,255,255,0.95)" stroke="#1e8d2c" stroke-width="1"/>
    
    <!-- Schriftzug -->
    <text x="100" y="180" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="18" font-weight="700" fill="#1e8d2c">
        Bessermacher
    </text>
</svg>''', 200, {'Content-Type': 'image/svg+xml'}

@app.route('/api/status')
def status():
    return jsonify({
        'status': 'coming_soon',
        'app': 'die-bessermacher-sachsen',
        'version': '1.0.0-beta',
        'port': 5019,
        'region': 'Sachsen',
        'domain': 'bessermacher-sachsen.de',
        'message': 'Es geht besser. Auch in Sachsen.',
        'stage': 'coming_soon_page'
    })

@app.route('/spike_ikosaeder')
def spike_ikosaeder():
    """Seite mit einem interaktiven 3D-Dodekaeder"""
    return render_template('spike_ikosaeder.html')

@app.route('/spike_dodekaeder')
def spike_dodekaeder():
    """Seite mit einem interaktiven 3D-Dodekaeder (vereinfachte Version)"""
    return render_template('spike_dodekaeder.html')

@app.route('/spike_dodekaeder_images')
def spike_dodekaeder_images():
    """Neue Spike-Seite: Dodekaeder mit Bild-Texturen und Suchfeld"""
    return render_template('spike_dodekaeder_images.html')

@app.route('/bessermacher-sachsen')
def page_bessermacher_sachsen():
    return render_template('bessermacher_sachsen.html')

@app.route('/bessermacher-editor')
def page_bessermacher_editor():
    if not has_permission('personenliste'):
        return redirect(url_for('login', next=request.path))
    return render_template('bessermacher_editor.html')

@app.route('/impressum')
def impressum():
    """Impressum Seite (Redaktion kann Inhalte inline bearbeiten)."""
    return render_template('impressum.html')

@app.route('/datenschutz')
def datenschutz():
    """Datenschutz Seite (Redaktion kann Inhalte inline bearbeiten)."""
    return render_template('datenschutz.html')

# ===== Documents (Dokumentablage) =====
def _read_documents():
    if not os.path.exists(DOCS_FILE):
        return { 'documents': [] }
    with _data_lock:
        with open(DOCS_FILE, 'r', encoding='utf-8') as f:
            try:
                return json.load(f)
            except Exception:
                return { 'documents': [] }

def _write_documents(data):
    os.makedirs(os.path.dirname(DOCS_FILE), exist_ok=True)
    with _data_lock:
        with open(DOCS_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

# ===== Contacts (Kontakt-Einreichungen) =====
def _read_contacts():
    if not os.path.exists(CONTACTS_FILE):
        return { 'contacts': [] }
    with _data_lock:
        try:
            with open(CONTACTS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return { 'contacts': [] }

def _write_contacts(data):
    os.makedirs(os.path.dirname(CONTACTS_FILE), exist_ok=True)
    with _data_lock:
        with open(CONTACTS_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

# ===== Social Media Links (Footer) =====
def _read_social_links():
    default = {'links': {'twitter': '', 'telegram': '', 'facebook': '', 'instagram': '', 'tiktok': '', 'youtube': '', 'email': ''}}
    if not os.path.exists(SOCIAL_FILE):
        return default
    with _data_lock:
        try:
            with open(SOCIAL_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if not isinstance(data, dict) or 'links' not in data:
                    return default
                return data
        except Exception:
            return default

def _write_social_links(data):
    os.makedirs(os.path.dirname(SOCIAL_FILE), exist_ok=True)
    with _data_lock:
        with open(SOCIAL_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

def _read_theme():
    if not os.path.exists(THEME_FILE):
        return { 'theme': {} }
    with _data_lock:
        try:
            with open(THEME_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return { 'theme': {} }

def _write_theme(data):
    os.makedirs(os.path.dirname(THEME_FILE), exist_ok=True)
    with _data_lock:
        with open(THEME_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

@app.route('/api/social_links', methods=['GET','PUT'])
def api_social_links():
    if request.method == 'GET':
        return jsonify(_read_social_links())
    # PUT
    if not has_permission('redaktion'):
        return jsonify({'error':'unauthorized'}), 401
    payload = request.get_json(silent=True) or {}
    data = _read_social_links(); links = data.get('links', {})
    allowed = ['twitter','telegram','facebook','instagram','tiktok','youtube','email']
    for key in allowed:
        if key in payload:
            val = str(payload.get(key) or '').strip()
            links[key] = val
    data['links'] = links
    _write_social_links(data)
    return jsonify({'ok': True, 'links': links})

@app.route('/api/theme', methods=['GET','PUT'])
def api_theme():
    if request.method == 'GET':
        return jsonify(_read_theme())
    require_permission('redaktion')
    u = current_user() or {}
    if (u.get('username') or '').lower() != 'mhe':
        return jsonify({'error':'forbidden'}), 403
    payload = request.get_json(silent=True) or {}
    data = _read_theme(); theme = data.get('theme', {})
    # sanitize: accept only hex color strings like #RRGGBB or #RGB
    import re
    def valid(c):
        if not isinstance(c, str): return False
        return re.fullmatch(r'#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})', c.strip()) is not None
    for key in ['primary','primary_dark','accent']:
        val = payload.get(key)
        if isinstance(val, str) and valid(val):
            theme[key] = val.strip()
        elif val == '':
            theme.pop(key, None)
    data['theme'] = theme
    _write_theme(data)
    return jsonify({'ok': True, 'theme': theme})

@app.route('/dokumente')
def documents_page():
    # Require explicit permission for viewing/manage page
    if not has_permission('documents'):
        return redirect(url_for('login', next=request.path))
    return render_template('documents.html')

def _read_data():
    if not os.path.exists(DATA_FILE):
        return { 'people': [] }
    with _data_lock:
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)

def _write_data(data):
    os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
    with _data_lock:
        with open(DATA_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

# ===== User Management & Permissions =====
USER_LOCK = _data_lock

def _read_users():
    if not os.path.exists(USERS_FILE):
        return { 'users': [] }
    with USER_LOCK:
        with open(USERS_FILE, 'r', encoding='utf-8') as f:
            try:
                return json.load(f)
            except Exception:
                return { 'users': [] }

def _write_users(data):
    os.makedirs(os.path.dirname(USERS_FILE), exist_ok=True)
    with USER_LOCK:
        with open(USERS_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

def _hash_password(pw: str, iterations: int = 150_000):
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac('sha256', pw.encode('utf-8'), salt.encode('utf-8'), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${dk.hex()}"

def _verify_password(stored: str, provided: str) -> bool:
    try:
        algo, iters, salt, hexdigest = stored.split('$', 3)
        if algo != 'pbkdf2_sha256':
            return False
        iters_i = int(iters)
        dk = hashlib.pbkdf2_hmac('sha256', provided.encode('utf-8'), salt.encode('utf-8'), iters_i)
        return hmac.compare_digest(dk.hex(), hexdigest)
    except Exception:
        return False

def _bootstrap_users():
    data = _read_users()
    if data.get('users'):
        return
    # Create initial admin user
    username = os.environ.get('INITIAL_ADMIN_USER') or 'admin'
    password = os.environ.get('INITIAL_ADMIN_PASSWORD') or 'changeme'
    now = dt.datetime.utcnow().isoformat()
    user = {
        'id': 1,
        'username': username,
        'pw_hash': _hash_password(password),
        'permissions': ['anforderungen','users'],
        'created_at': now,
        'updated_at': now
    }
    data['users'] = [user]
    _write_users(data)

_bootstrap_users()

def current_user():
    uid = session.get('uid')
    if not uid:
        return None
    data = _read_users()
    for u in data.get('users', []):
        if u.get('id') == uid:
            return u
    return None

def has_permission(perm: str):
    u = current_user()
    return bool(u and perm in (u.get('permissions') or []))

def require_permission(perm: str):
    if not has_permission(perm):
        abort(401)

@app.context_processor
def inject_user_perms():
    return {
        'current_user': current_user(),
        'can_anforderungen': has_permission('anforderungen'),
    'can_users': has_permission('users'),
    'can_personenliste': has_permission('personenliste'),
    'can_documents': has_permission('documents'),
    'can_redaktion': has_permission('redaktion'),
    'can_kontakte': has_permission('kontakte')
    }

@app.context_processor
def inject_social_links():
    try:
        data = _read_social_links()
        return { 'social_links': data.get('links', {}) }
    except Exception:
        return { 'social_links': {} }

@app.context_processor
def inject_theme():
    try:
        data = _read_theme()
        return { 'theme': data.get('theme', {}) }
    except Exception:
        return { 'theme': {} }

@app.template_filter('de_date')
def de_date(value: str):
    """Formatiert ISO-Datetime/Date-String zu '3. Oktober 2025'."""
    if not value:
        return ''
    try:
        # Unterstütze Datums- und DateTime-Strings
        s = value
        if 'T' in s:
            s = s.split('T', 1)[0]
        y, m, d = s.split('-')
        months = ['Januar','Februar','März','April','Mai','Juni','Juli','August','September','Oktober','November','Dezember']
        mi = int(m)
        di = int(d)
        return f"{di}. {months[mi-1]} {y}"
    except Exception:
        # Fallback: original kürzen
        return (value.replace('T',' ')[:10])

@app.template_filter('de_ago')
def de_ago(value: str):
    """Gibt relativen Zeitabstand in Deutsch zurück: vor X Minuten/Stunden/Tagen/Wochen.
    Erwartet ISO-String (UTC/naiv)."""
    if not value:
        return '—'
    try:
        s = value.strip()
        # Unterstütze 'Z' (UTC) Suffix
        if s.endswith('Z'):
            s = s[:-1] + '+00:00'
        t = dt.datetime.fromisoformat(s)
        # Normalisiere auf naive UTC
        if t.tzinfo is not None:
            t = t.astimezone(dt.timezone.utc).replace(tzinfo=None)
        now = dt.datetime.utcnow()
        delta = now - t
        secs = int(delta.total_seconds())
        if secs < 0:
            secs = 0
        mins = secs // 60
        hrs = secs // 3600
        days = secs // 86400
        weeks = days // 7
        def unit(n, singular, plural):
            return singular if n == 1 else plural
        if mins < 60:
            n = mins if mins > 0 else 1
            return f"vor {n} {unit(n,'Minute','Minuten')}"
        if hrs < 24:
            n = hrs if hrs > 0 else 1
            return f"vor {n} {unit(n,'Stunde','Stunden')}"
        if days < 7:
            n = days if days > 0 else 1
            return f"vor {n} {unit(n,'Tag','Tagen')}"
        n = weeks if weeks > 0 else 1
        return f"vor {n} {unit(n,'Woche','Wochen')}"
    except Exception:
        # Fallback: Rohwert verkürzt
        return (value.replace('T',' ')[:19])

@app.route('/login', methods=['GET','POST'])
def login():
    # Dedicated login page (also supported on '/')
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        password = (request.form.get('password') or '')
        users_data = _read_users()
        users = users_data.get('users', [])
        for u in users:
            if u.get('username') == username and _verify_password(u.get('pw_hash',''), password):
                session['uid'] = u['id']
                # track last login timestamp
                try:
                    u['last_login_at'] = dt.datetime.utcnow().isoformat()
                    _write_users(users_data)
                except Exception:
                    pass
                # redirect to ?next or home
                next_url = request.args.get('next') or request.form.get('next') or ''
                if next_url.startswith('/'):
                    return redirect(next_url)
                return redirect(url_for('new_home'))
        # invalid credentials
        return render_template('admin_login.html', error='Ungültige Zugangsdaten', next=(request.args.get('next') or '')), 401
    # GET
    return render_template('admin_login.html', next=(request.args.get('next') or ''))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('new_home'))
@app.route('/users', methods=['GET','POST'])
def users_page():
    require_permission('users')
    msg = None; err = None
    if request.method == 'POST':
        action = request.form.get('action') or 'create'
        data = _read_users(); users = data.get('users', [])
        if action == 'create':
            uname = (request.form.get('username') or '').strip()
            pw = (request.form.get('password') or '')
            perms = request.form.getlist('permissions')
            if not uname or not pw:
                err = 'Username und Passwort erforderlich'
            elif any(u.get('username') == uname for u in users):
                err = 'Benutzername bereits vergeben'
            else:
                new_id = max([u.get('id',0) for u in users] or [0]) + 1
                now = dt.datetime.utcnow().isoformat()
                users.append({'id': new_id,'username':uname,'pw_hash':_hash_password(pw),'permissions':perms,'created_at':now,'updated_at':now})
                data['users'] = users; _write_users(data); msg='Benutzer angelegt'
        elif action == 'update':
            uid = int(request.form.get('id') or '0')
            pw_new = (request.form.get('password') or '').strip()
            perms = request.form.getlist('permissions')
            updated = False
            for u in users:
                if u.get('id') == uid:
                    if perms:
                        u['permissions'] = perms; updated=True
                    if pw_new:
                        u['pw_hash'] = _hash_password(pw_new); updated=True
                    if updated:
                        u['updated_at'] = dt.datetime.utcnow().isoformat()
                        _write_users(data); msg='Benutzer aktualisiert'
                    break
        elif action == 'delete':
            uid = int(request.form.get('id') or '0')
            me = current_user()
            if me and me.get('id') == uid:
                err = 'Eigenes Konto nicht löschen'
            else:
                new_users = [u for u in users if u.get('id') != uid]
                if len(new_users) != len(users):
                    data['users'] = new_users; _write_users(data); msg='Benutzer gelöscht'
        return redirect(url_for('users_page'))
    users = _read_users().get('users', [])
    # sort alphabetically by username (case-insensitive)
    users = sorted(users, key=lambda u: (u.get('username') or '').lower())
    return render_template('users.html', users=users, msg=msg, err=err)

# ===== Requirements (Mini Anforderungsmanagement) =====
def _read_requirements():
    if not os.path.exists(REQ_FILE):
        return { 'requirements': [] }
    with _data_lock:
        with open(REQ_FILE, 'r', encoding='utf-8') as f:
            try:
                return json.load(f)
            except Exception:
                return { 'requirements': [] }

def _write_requirements(data):
    os.makedirs(os.path.dirname(REQ_FILE), exist_ok=True)
    with _data_lock:
        with open(REQ_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

@app.route('/anforderungen')
def anforderungen_page():
    if not has_permission('anforderungen'):
        return redirect(url_for('login', next=request.path))
    return render_template('anforderungen.html')

@app.route('/api/requirements', methods=['GET'])
def api_requirements_list():
    require_permission('anforderungen')
    data = _read_requirements()
    return jsonify(data)

@app.route('/api/requirements', methods=['POST'])
def api_requirements_create():
    require_permission('anforderungen')
    payload = request.get_json(silent=True) or {}
    title = (payload.get('title') or '').strip()
    if not title:
        return jsonify({'error':'missing title'}), 400
    desc = (payload.get('description') or '').strip()
    # Themenbereich / topic (optional)
    allowed_topics = {'webseite','inhalte','kommunikation','weiteres'}
    topic = (payload.get('topic') or '').strip().lower()
    topic = topic if topic in allowed_topics else ''
    user = current_user() or {}
    req_data = _read_requirements()
    reqs = req_data.get('requirements', [])
    new_id = max([r.get('id',0) for r in reqs] or [0]) + 1
    now = dt.datetime.utcnow().isoformat()
    rec = {
        'id': new_id,
        'title': title,
        'description': desc,
        'status': 'open',
        'topic': topic,
        'created_at': now,
        'updated_at': now,
        'updated_by': user.get('username') or 'admin',
        'comments': []
    }
    reqs.append(rec)
    req_data['requirements'] = reqs
    _write_requirements(req_data)
    return jsonify({'ok': True, 'id': new_id, 'record': rec})

@app.route('/api/requirements/<int:rid>', methods=['PUT'])
def api_requirements_update(rid: int):
    require_permission('anforderungen')
    payload = request.get_json(silent=True) or {}
    user = current_user() or {}
    req_data = _read_requirements(); reqs = req_data.get('requirements', [])
    for r in reqs:
        if r.get('id') == rid:
            changed=False
            if 'title' in payload:
                r['title'] = (payload.get('title') or '').strip(); changed=True
            if 'description' in payload:
                r['description'] = (payload.get('description') or '').strip(); changed=True
            if 'status' in payload:
                st = (payload.get('status') or '').strip().lower()
                if st in {'open','in_progress','done','rejected'}:
                    r['status'] = st; changed=True
            if 'topic' in payload:
                allowed_topics = {'webseite','inhalte','kommunikation','weiteres'}
                tp = (payload.get('topic') or '').strip().lower()
                r['topic'] = tp if tp in allowed_topics else ''
                changed=True
            if changed:
                r['updated_at'] = dt.datetime.utcnow().isoformat()
                r['updated_by'] = user.get('username') or 'admin'
            _write_requirements(req_data)
            return jsonify({'ok': True, 'record': r})
    return jsonify({'error':'not_found'}), 404

@app.route('/api/requirements/<int:rid>', methods=['DELETE'])
def api_requirements_delete(rid:int):
    require_permission('anforderungen')
    req_data = _read_requirements(); reqs = req_data.get('requirements', [])
    new_list = [r for r in reqs if r.get('id') != rid]
    if len(new_list) == len(reqs):
        return jsonify({'error':'not_found'}), 404
    req_data['requirements'] = new_list
    _write_requirements(req_data)
    return jsonify({'ok': True})

@app.route('/api/requirements/<int:rid>/comments', methods=['POST'])
def api_requirements_add_comment(rid:int):
    require_permission('anforderungen')
    payload = request.get_json(silent=True) or {}
    text = (payload.get('text') or '').strip()
    if not text:
        return jsonify({'error':'missing text'}), 400
    author = (payload.get('author') or '').strip() or 'admin'
    user = current_user() or {}
    req_data = _read_requirements(); reqs = req_data.get('requirements', [])
    for r in reqs:
        if r.get('id') == rid:
            comments = r.get('comments') or []
            cid = max([c.get('id',0) for c in comments] or [0]) + 1
            com = {'id': cid, 'text': text, 'author': author, 'created_at': dt.datetime.utcnow().isoformat()}
            comments.append(com)
            r['comments'] = comments
            r['updated_at'] = dt.datetime.utcnow().isoformat()
            r['updated_by'] = user.get('username') or 'admin'
            _write_requirements(req_data)
            return jsonify({'ok': True, 'comment': com})
    return jsonify({'error':'not_found'}), 404

@app.route('/api/requirements/<int:rid>/comments/<int:cid>', methods=['DELETE'])
def api_requirements_delete_comment(rid:int, cid:int):
    require_permission('anforderungen')
    user = current_user() or {}
    req_data = _read_requirements(); reqs = req_data.get('requirements', [])
    for r in reqs:
        if r.get('id') == rid:
            old = r.get('comments') or []
            newc = [c for c in old if c.get('id') != cid]
            if len(newc) == len(old):
                return jsonify({'error':'not_found'}), 404
            r['comments'] = newc
            r['updated_at'] = dt.datetime.utcnow().isoformat()
            r['updated_by'] = user.get('username') or 'admin'
            _write_requirements(req_data)
            return jsonify({'ok': True})
    return jsonify({'error':'not_found'}), 404

@app.route('/api/documents', methods=['GET'])
def api_documents_list():
    if not current_user():
        return jsonify({'error':'unauthorized'}), 401
    return jsonify(_read_documents())

@app.route('/api/documents', methods=['POST'])
def api_documents_create():
    if not current_user():
        return jsonify({'error':'unauthorized'}), 401
    payload = request.get_json(silent=True) or {}
    can_set_public = has_permission('documents') and has_permission('redaktion')
    title = (payload.get('title') or '').strip()
    if not title:
        return jsonify({'error':'missing title'}), 400
    docs_data = _read_documents(); docs = docs_data.get('documents', [])
    new_id = max([d.get('id',0) for d in docs] or [0]) + 1
    now = dt.datetime.utcnow().isoformat()
    # sanitize type
    _t = (payload.get('type') or 'file').strip().lower()
    if _t not in ('file','link'):
        _t = 'file'
    rec = {
        'id': new_id,
        'title': title,
        'authors': (payload.get('authors') or '').strip(),
        'group': (payload.get('group') or '').strip(),
        'teaser': (payload.get('teaser') or '').strip(),
        'image': (payload.get('image') or '').strip(),
        'type': _t,
        'created_at': now,
        'published_at': None,
        'status': (payload.get('status') or 'draft'),  # draft | released | withdrawn
        'public': bool(payload.get('public')) if can_set_public else False,
        'file_path': (payload.get('file_path') or '').strip(),
        'comments': []
    }
    if rec['status'] == 'released' and not rec['published_at']:
        rec['published_at'] = now
    docs.append(rec)
    docs_data['documents'] = docs
    _write_documents(docs_data)
    return jsonify({'ok': True, 'id': new_id, 'record': rec})

@app.route('/api/documents/<int:did>', methods=['PUT'])
def api_documents_update(did: int):
    if not current_user():
        return jsonify({'error':'unauthorized'}), 401
    payload = request.get_json(silent=True) or {}
    can_set_public = has_permission('documents') and has_permission('redaktion')
    docs_data = _read_documents(); docs = docs_data.get('documents', [])
    for d in docs:
        if d.get('id') == did:
            prev_status = d.get('status')
            for field in ['title','authors','group','file_path','teaser','image']:
                if field in payload:
                    d[field] = (payload.get(field) or '').strip()
            if 'type' in payload:
                _t = (payload.get('type') or '').strip().lower()
                if _t in ('file','link'):
                    d['type'] = _t
            if 'public' in payload:
                if not can_set_public:
                    return jsonify({'error':'forbidden','field':'public'}), 403
                d['public'] = bool(payload.get('public'))
            if 'status' in payload:
                st = (payload.get('status') or '').strip()
                if st in {'draft','released','withdrawn'}:
                    d['status'] = st
            # timestamps
            if d.get('status') == 'released' and (not d.get('published_at')):
                d['published_at'] = dt.datetime.utcnow().isoformat()
            if d.get('status') != 'released':
                d['published_at'] = None
            d['updated_at'] = dt.datetime.utcnow().isoformat()
            _write_documents(docs_data)
            return jsonify({'ok': True, 'record': d})
    return jsonify({'error':'not_found'}), 404

@app.route('/api/documents/<int:did>', methods=['DELETE'])
def api_documents_delete(did: int):
    if not current_user():
        return jsonify({'error':'unauthorized'}), 401
    docs_data = _read_documents(); docs = docs_data.get('documents', [])
    new_list = [d for d in docs if d.get('id') != did]
    if len(new_list) == len(docs):
        return jsonify({'error':'not_found'}), 404
    docs_data['documents'] = new_list
    _write_documents(docs_data)
    return jsonify({'ok': True})

@app.route('/api/upload/image', methods=['POST'])
def api_upload_image():
    """Generischer Bild-Upload für Redaktionsbilder/Dokument-Teaser. Speichert unter /static/image.
    Akzeptiert üblich: file | image | upload. Antwort: { ok, path }.
    """
    if not current_user():
        return jsonify({'error':'unauthorized'}), 401
    f = None
    for key in ('file','image','upload','photo','picture'):
        if key in request.files:
            f = request.files[key]
            break
    if f is None:
        raw = request.get_data(cache=False)
        fname = request.headers.get('X-Filename') or request.args.get('filename') or ''
        if not raw or not fname:
            return jsonify({'error': 'missing file'}), 400
        filename = secure_filename(fname)
        base, ext = os.path.splitext(filename)
        if not _allowed_ext(filename):
            mt = (request.headers.get('Content-Type') or '').lower()
            mt_map = {
                'image/jpeg': '.jpg','image/jpg': '.jpg','image/pjpeg': '.jpg','image/jfif': '.jpg',
                'image/png': '.png','image/x-png': '.png','image/gif': '.gif','image/webp': '.webp',
                'image/svg+xml': '.svg','image/svg': '.svg'
            }
            guessed = mt_map.get(mt)
            if guessed and guessed in ALLOWED_EXTENSIONS:
                ext = guessed; filename = secure_filename(base or 'upload') + ext
            else:
                if mt.startswith('image/') and not any(sub in mt for sub in ('heic','heif')):
                    ext = '.jpg'; filename = secure_filename(base or 'upload') + ext
                else:
                    return jsonify({'error': 'unsupported type', 'detail': mt or 'unknown mimetype'}), 400
        out_dir = os.path.join(os.path.dirname(__file__), 'static', 'image')
        os.makedirs(out_dir, exist_ok=True)
        counter = 0
        out_name = filename
        while os.path.exists(os.path.join(out_dir, out_name)):
            counter += 1
            out_name = f"{base}_{counter}{ext}"
        out_path = os.path.join(out_dir, out_name)
        with open(out_path, 'wb') as fp:
            fp.write(raw)
        url_path = f"/static/image/{out_name}"
        return jsonify({'ok': True, 'path': url_path})
    # Some clients drop filename in multipart; use provided form field or header when possible
    orig_img_name = (f.filename or '').strip() or (request.form.get('filename') or '').strip() or (request.headers.get('X-Filename') or '').strip()
    if orig_img_name == '':
        return jsonify({'error': 'empty filename'}), 400
    filename = secure_filename(orig_img_name)
    base, ext = os.path.splitext(filename)
    if not _allowed_ext(filename):
        mt = (f.mimetype or '').lower()
        mt_map = {
            'image/jpeg': '.jpg','image/jpg': '.jpg','image/pjpeg': '.jpg','image/jfif': '.jpg',
            'image/png': '.png','image/x-png': '.png','image/gif': '.gif','image/webp': '.webp',
            'image/svg+xml': '.svg','image/svg': '.svg'
        }
        guessed = mt_map.get(mt)
        if guessed and guessed in ALLOWED_EXTENSIONS:
            ext = guessed; filename = secure_filename(base or 'upload') + ext
        else:
            if mt.startswith('image/'):
                if any(sub in mt for sub in ('heic','heif')):
                    return jsonify({'error': 'unsupported type', 'detail': mt}), 400
                ext = '.jpg'; filename = secure_filename(base or 'upload') + ext
            else:
                return jsonify({'error': 'unsupported type', 'detail': mt or 'unknown mimetype'}), 400
    out_dir = os.path.join(os.path.dirname(__file__), 'static', 'image')
    os.makedirs(out_dir, exist_ok=True)
    counter = 0
    out_name = filename
    while os.path.exists(os.path.join(out_dir, out_name)):
        counter += 1
        out_name = f"{base}_{counter}{ext}"
    out_path = os.path.join(out_dir, out_name)
    f.save(out_path)
    url_path = f"/static/image/{out_name}"
    return jsonify({'ok': True, 'path': url_path})

@app.route('/api/documents/<int:did>/comments', methods=['POST'])
def api_documents_add_comment(did: int):
    if not current_user():
        return jsonify({'error':'unauthorized'}), 401
    payload = request.get_json(silent=True) or {}
    text = (payload.get('text') or '').strip()
    if not text:
        return jsonify({'error':'missing text'}), 400
    user = current_user() or {}
    author = user.get('username') or 'user'
    docs_data = _read_documents(); docs = docs_data.get('documents', [])
    for d in docs:
        if d.get('id') == did:
            if d.get('status') != 'draft':
                return jsonify({'error':'comments_disabled'}), 400
            comments = d.get('comments') or []
            cid = max([c.get('id',0) for c in comments] or [0]) + 1
            com = {'id': cid, 'text': text, 'author': author, 'created_at': dt.datetime.utcnow().isoformat()}
            comments.append(com)
            d['comments'] = comments
            d['updated_at'] = dt.datetime.utcnow().isoformat()
            _write_documents(docs_data)
            return jsonify({'ok': True, 'comment': com})
    return jsonify({'error':'not_found'}), 404

@app.route('/api/documents/<int:did>/comments/<int:cid>', methods=['DELETE'])
def api_documents_delete_comment(did: int, cid: int):
    if not current_user():
        return jsonify({'error':'unauthorized'}), 401
    docs_data = _read_documents(); docs = docs_data.get('documents', [])
    for d in docs:
        if d.get('id') == did:
            old = d.get('comments') or []
            newc = [c for c in old if c.get('id') != cid]
            if len(newc) == len(old):
                return jsonify({'error':'not_found'}), 404
            d['comments'] = newc
            d['updated_at'] = dt.datetime.utcnow().isoformat()
            _write_documents(docs_data)
            return jsonify({'ok': True})
    return jsonify({'error':'not_found'}), 404

@app.route('/api/bessermacher', methods=['GET'])
def api_bessermacher_list():
    return jsonify(_read_data())

@app.route('/api/bessermacher', methods=['POST','PUT'])
def api_bessermacher_upsert():
    payload = request.get_json(force=True, silent=True) or {}
    if not payload.get('name'):
        return jsonify({'error':'missing name'}), 400
    data = _read_data()
    people = data.get('people', [])
    if request.method == 'POST' or not payload.get('id'):
        new_id = max([p.get('id',0) for p in people] or [0]) + 1
        payload['id'] = new_id
        people.append(payload)
    else:
        pid = int(payload['id'])
        for i,p in enumerate(people):
            if p.get('id') == pid:
                people[i] = payload
                break
        else:
            people.append(payload)
    data['people'] = people
    _write_data(data)
    return jsonify({'ok': True, 'id': payload['id']})

@app.route('/api/bessermacher/<int:pid>', methods=['DELETE'])
def api_bessermacher_delete(pid: int):
    data = _read_data()
    people = [p for p in data.get('people', []) if p.get('id') != pid]
    data['people'] = people
    _write_data(data)
    return jsonify({'ok': True})

def _allowed_ext(filename: str):
    ext = os.path.splitext(filename)[1].lower()
    return ext in ALLOWED_EXTENSIONS

def _allowed_pdf(filename: str):
    ext = os.path.splitext(filename)[1].lower()
    return ext in PDF_EXTENSIONS

@app.route('/api/bessermacher/upload', methods=['POST'])
def api_bessermacher_upload():
    # Accept common field names
    f = (request.files.get('file') or request.files.get('image') or
         request.files.get('upload') or request.files.get('photo') or request.files.get('picture'))
    if f is None:
        # Fallback: accept raw body with X-Filename or ?filename
        raw = request.get_data(cache=False)
        fname = request.headers.get('X-Filename') or request.args.get('filename') or ''
        if not raw or not fname:
            return jsonify({'error': 'missing file'}), 400
        filename = secure_filename(fname)
        base, ext = os.path.splitext(filename)
        # Guess extension if needed from Content-Type
        if not _allowed_ext(filename):
            mt = (request.headers.get('Content-Type') or '').lower()
            mt_map = {
                'image/jpeg': '.jpg', 'image/jpg': '.jpg', 'image/pjpeg': '.jpg', 'image/jfif': '.jpg',
                'image/png': '.png', 'image/x-png': '.png', 'image/gif': '.gif', 'image/webp': '.webp',
                'image/svg+xml': '.svg', 'image/svg': '.svg'
            }
            guessed = mt_map.get(mt)
            if guessed and guessed in ALLOWED_EXTENSIONS:
                ext = guessed
                filename = secure_filename(base or 'upload') + ext
            else:
                # If it's any image/* (except HEIC/HEIF), default to .jpg
                if mt.startswith('image/') and not any(sub in mt for sub in ('heic','heif')):
                    ext = '.jpg'
                    filename = secure_filename(base or 'upload') + ext
                # If Content-Type is empty or octet-stream but filename has a valid extension, trust it
                elif mt in ('', 'application/octet-stream') and _allowed_ext(fname):
                    ext = os.path.splitext(fname)[1].lower()
                    base = os.path.splitext(secure_filename(base or 'upload'))[0]
                    filename = base + ext
                else:
                    return jsonify({'error': 'unsupported type', 'detail': mt or 'unknown mimetype'}), 400
        out_dir = os.path.join(os.path.dirname(__file__), 'static', 'people')
        os.makedirs(out_dir, exist_ok=True)
        counter = 0
        out_name = filename
        while os.path.exists(os.path.join(out_dir, out_name)):
            counter += 1
            out_name = f"{base}_{counter}{ext}"
        out_path = os.path.join(out_dir, out_name)
        with open(out_path, 'wb') as fp:
            fp.write(raw)
        url_path = f"/static/people/{out_name}"
        return jsonify({'ok': True, 'path': url_path})
    if f.filename == '':
        return jsonify({'error': 'empty filename'}), 400
    filename = secure_filename(f.filename)
    base, ext = os.path.splitext(filename)
    if not _allowed_ext(filename):
        # try infer from mimetype
        mt = (f.mimetype or '').lower()
        mt_map = {
            'image/jpeg': '.jpg', 'image/jpg': '.jpg', 'image/pjpeg': '.jpg', 'image/jfif': '.jpg',
            'image/png': '.png', 'image/x-png': '.png', 'image/gif': '.gif', 'image/webp': '.webp',
            'image/svg+xml': '.svg', 'image/svg': '.svg'
        }
        guessed = mt_map.get(mt)
        if guessed and guessed in ALLOWED_EXTENSIONS:
            ext = guessed
            filename = secure_filename(base or 'upload') + ext
        else:
            # If it's any image/* other than HEIC/HEIF, default to .jpg
            if mt.startswith('image/'):
                if any(sub in mt for sub in ('heic', 'heif')):
                    return jsonify({'error': 'unsupported type', 'detail': mt}), 400
                ext = '.jpg'
                filename = secure_filename(base or 'upload') + ext
            else:
                return jsonify({'error': 'unsupported type', 'detail': mt or 'unknown mimetype'}), 400
    # ensure uniqueness
    out_dir = os.path.join(os.path.dirname(__file__), 'static', 'people')
    os.makedirs(out_dir, exist_ok=True)
    counter = 0
    out_name = filename
    while os.path.exists(os.path.join(out_dir, out_name)):
        counter += 1
        out_name = f"{base}_{counter}{ext}"
    out_path = os.path.join(out_dir, out_name)
    f.save(out_path)
    url_path = f"/static/people/{out_name}"
    return jsonify({'ok': True, 'path': url_path})

@app.route('/api/documents/upload', methods=['POST'])
def api_documents_upload():
    if not current_user():
        return jsonify({'error':'unauthorized'}), 401
    try:
        # Accept any single file key from request.files
        f = None
        for key in ('file','upload','document','pdf'):
            if key in request.files:
                f = request.files[key]
                break
        if f is None and request.files:
            # Fallback: take first arbitrary key
            f = next(iter(request.files.values()))
        MAX_SIZE = 15 * 1024 * 1024
        if f:
            if f.filename == '' and not f.content_length:
                return jsonify({'error':'empty file'}), 400
            if f.content_length and f.content_length > MAX_SIZE:
                return jsonify({'error':'too_large','detail':'>15MB'}), 413
            # Preserve original filename (sanitized); avoid renaming unless needed
            # Some proxies/browsers may drop the filename on multipart; in that case use explicit form field 'filename' if provided.
            orig_name = (f.filename or '').strip()
            if not orig_name:
                try:
                    orig_name = (request.form.get('filename') or '').strip()
                except Exception:
                    orig_name = ''
            safe_name = secure_filename(orig_name) or secure_filename(f.filename) or 'upload'
            base, ext = os.path.splitext(safe_name)
            if not ext:
                # try infer from mimetype
                mt = (f.mimetype or '').lower()
                mt_map = {
                    'application/pdf': '.pdf',
                    'image/jpeg': '.jpg', 'image/jpg': '.jpg', 'image/pjpeg': '.jpg', 'image/jfif': '.jpg',
                    'image/png': '.png', 'image/x-png': '.png', 'image/gif': '.gif', 'image/webp': '.webp'
                }
                if mt in mt_map:
                    ext = mt_map[mt]
                elif mt.startswith('image/'):
                    # Unknown image subtype -> default to .jpg
                    ext = '.jpg'
                else:
                    # As a last resort, treat as PDF
                    ext = '.pdf'
            # normalize whitelist to pdf or common image types
            allowed = {'.pdf','.jpg','.jpeg','.png','.gif','.webp'}
            ext = ext.lower()
            if ext == '.jpeg': ext = '.jpg'
            if ext not in allowed:
                return jsonify({'error':'unsupported type','detail': ext}), 400
            filename = base + ext
            out_dir = os.path.join(os.path.dirname(__file__), 'static', 'docs')
            os.makedirs(out_dir, exist_ok=True)
            # Read the entire file (<= 15MB) to ensure content-based de-duplication
            data = f.read()
            if not data:
                return jsonify({'error':'empty file'}), 400
            if len(data) > MAX_SIZE:
                return jsonify({'error':'too_large','detail':'>15MB'}), 413
            digest = hashlib.sha256(data).hexdigest()
            def same_content(path: str) -> bool:
                try:
                    if os.path.getsize(path) != len(data):
                        return False
                    import hashlib as _hl
                    h = _hl.sha256()
                    with open(path, 'rb') as r:
                        for chunk in iter(lambda: r.read(8192), b''):
                            h.update(chunk)
                    return h.hexdigest() == digest
                except Exception:
                    return False
            # Prefer original name if free or identical content exists
            out_name = filename
            full = os.path.join(out_dir, out_name)
            if os.path.exists(full):
                if same_content(full):
                    # Reuse existing file with exact original name
                    try:
                        app.logger.info(f"[upload multipart] name={f.filename!r} mime={(f.mimetype or '').lower()} -> reused=/static/docs/{out_name}")
                    except Exception:
                        pass
                    return jsonify({'ok': True, 'path': f"/static/docs/{out_name}"})
                # find next available suffix
                counter = 1
                while True:
                    cand = f"{base}_{counter}{ext}"
                    full_c = os.path.join(out_dir, cand)
                    if not os.path.exists(full_c):
                        out_name = cand; full = full_c; break
                    # If exists and content same, reuse
                    if same_content(full_c):
                        out_name = cand; full = full_c; break
                    counter += 1
            # Write data to chosen path
            with open(full, 'wb') as w:
                w.write(data)
            try:
                app.logger.info(f"[upload multipart] name={f.filename!r} mime={(f.mimetype or '').lower()} -> saved=/static/docs/{out_name}")
            except Exception:
                pass
            return jsonify({'ok': True, 'path': f"/static/docs/{out_name}"})
        # Raw body fallback
        raw = request.get_data(cache=False)
        if not raw:
            return jsonify({'error':'missing file','detail':'no multipart and no raw body','content_type':request.headers.get('Content-Type')}), 400
        if len(raw) > MAX_SIZE:
            return jsonify({'error':'too_large','detail':'>15MB'}), 413
        # If the raw body is actually a multipart/form-data (proxy stripped parsing), try to parse it
        ct = (request.headers.get('Content-Type') or '').lower()
        part_bytes = None
        part_filename = None
        # If Content-Type lacks boundary, try to infer it from the body prefix
        if ct.startswith('multipart/form-data') and 'boundary=' not in ct:
            # boundary line usually starts at beginning: --<token>\r\n
            try:
                if raw.startswith(b'--'):
                    first_eol = raw.find(b'\r\n')
                    if first_eol == -1:
                        first_eol = raw.find(b'\n')
                    if first_eol != -1:
                        first_line = raw[2:first_eol]  # skip initial '--'
                        # Compose a synthetic Content-Type header with boundary
                        ct = f"multipart/form-data; boundary={first_line.decode('ascii','ignore')}".lower()
            except Exception:
                pass
        if ct.startswith('multipart/form-data') and 'boundary=' in ct:
            try:
                import re
                m = re.search(r'boundary=([^;]+)', ct)
                boundary = m.group(1).strip().strip('"') if m else ''
                if boundary:
                    bnd = ('--' + boundary).encode('ascii', 'ignore')
                    idx = raw.find(bnd)
                    while idx != -1 and part_bytes is None:
                        # move to headers start after boundary line
                        hdr_start = idx + len(bnd)
                        if raw[hdr_start:hdr_start+2] == b'\r\n': hdr_start += 2
                        elif raw[hdr_start:hdr_start+1] == b'\n': hdr_start += 1
                        # find header terminator
                        hdr_end = raw.find(b'\r\n\r\n', hdr_start)
                        sep_len = 4
                        if hdr_end == -1:
                            hdr_end = raw.find(b'\n\n', hdr_start)
                            sep_len = 2 if hdr_end != -1 else sep_len
                        if hdr_end == -1:
                            break
                        head_txt = raw[hdr_start:hdr_end].decode('latin1', 'ignore')
                        # find next boundary
                        content_start = hdr_end + sep_len
                        next_b = raw.find(b'\r\n' + bnd, content_start)
                        if next_b == -1:
                            next_b = raw.find(b'\n' + bnd, content_start)
                        if next_b == -1:
                            next_b = raw.find(bnd + b'--', content_start)
                        if next_b == -1:
                            next_b = len(raw)
                        if 'content-disposition' in head_txt.lower():
                            if ('name="file"' in head_txt.lower()) or ('filename=' in head_txt.lower()):
                                mfn = re.search(r'filename="([^"]+)"', head_txt)
                                if mfn:
                                    part_filename = mfn.group(1)
                                body = raw[content_start:next_b]
                                body = body.rstrip(b'\r\n')
                                part_bytes = body
                                break
                        idx = raw.find(bnd, next_b)
                    # Fallback: slice between first header terminator and next boundary marker
                    if part_bytes is None:
                        start = raw.find(b"\r\n\r\n")
                        if start != -1:
                            start += 4
                            next_b = raw.find(b"\r\n--" + boundary.encode('ascii', 'ignore'), start)
                            if next_b != -1:
                                part_bytes = raw[start:next_b]
                        if part_bytes is None:
                            start = raw.find(b"\n\n")
                            if start != -1:
                                start += 2
                                next_b = raw.find(b"\n--" + boundary.encode('ascii', 'ignore'), start)
                                if next_b != -1:
                                    part_bytes = raw[start:next_b]
                    # As last resort, use email parser to handle multipart boundaries robustly
                    if part_bytes is None:
                        try:
                            from email import message_from_bytes
                            synthetic = ("Content-Type: "+(request.headers.get('Content-Type') or '')+"\r\n\r\n").encode('latin1', 'ignore') + raw
                            msg = message_from_bytes(synthetic)
                            for part in msg.walk():
                                cd = (part.get('Content-Disposition') or '')
                                if not cd:
                                    continue
                                cd_low = cd.lower()
                                if 'form-data' in cd_low and (('name="file"' in cd_low) or part.get_filename()):
                                    part_filename = part.get_filename() or part_filename
                                    payload = part.get_payload(decode=True)
                                    if payload:
                                        part_bytes = payload
                                        break
                        except Exception:
                            pass
                # Last ditch: scan for file magic and trim envelope (JPEG/PDF/PNG/GIF)
                if part_bytes is None:
                    soi = raw.find(b'\xff\xd8\xff')  # JPEG SOI
                    if soi != -1:
                        eoi = raw.rfind(b'\xff\xd9')
                        if eoi != -1 and eoi > soi:
                            part_bytes = raw[soi:eoi+2]
                            if not part_filename:
                                part_filename = 'upload.jpg'
                    if part_bytes is None and raw[:5] == b'%PDF-':
                        # crude PDF trim: up to %%EOF
                        eof = raw.rfind(b'%%EOF')
                        if eof != -1:
                            part_bytes = raw[:eof+5]
                            if not part_filename:
                                part_filename = 'upload.pdf'
            except Exception:
                part_bytes = None
        if part_bytes is not None:
            raw = part_bytes
        # Guard: reject only if we still obviously have an envelope and no part_bytes extracted
        if (raw.startswith(b'------WebKitForm') or (raw.startswith(b'--') and (b'Content-Disposition:' in raw[:200]))):
            try:
                app.logger.warning("[upload raw] detected multipart envelope; attempting to proceed may corrupt file")
            except Exception:
                pass
            return jsonify({'error':'bad_multipart','detail':'multipart body not parsed by proxy; please retry'}), 400
        # Try to preserve original name from parsed multipart headers, X-Filename or ?filename
        fname = (part_filename or request.headers.get('X-Filename') or request.args.get('filename') or 'upload')
        fname = secure_filename(fname)
        base, ext = os.path.splitext(fname)
        if not ext:
            # sniff basic types
            if raw[:5] == b'%PDF-': ext = '.pdf'
            elif raw[:3] == b'\xff\xd8\xff': ext = '.jpg'
            elif raw[:8] == b'\x89PNG\r\n\x1a\n': ext = '.png'
            elif raw[:4] == b'GIF8': ext = '.gif'
            else: ext = '.jpg'
        out_dir = os.path.join(os.path.dirname(__file__), 'static', 'docs')
        os.makedirs(out_dir, exist_ok=True)
        # Content-based de-duplication for raw path as well
        import hashlib as _hl
        digest = _hl.sha256(raw).hexdigest()
        def same_content(path: str) -> bool:
            try:
                if os.path.getsize(path) != len(raw):
                    return False
                h = _hl.sha256()
                with open(path, 'rb') as r:
                    for chunk in iter(lambda: r.read(8192), b''):
                        h.update(chunk)
                return h.hexdigest() == digest
            except Exception:
                return False
        out_name = f"{base}{ext}"
        full_path = os.path.join(out_dir, out_name)
        if os.path.exists(full_path):
            if same_content(full_path):
                try:
                    app.logger.info(f"[upload raw] fname={fname!r} size={len(raw)} ext={ext} -> reused=/static/docs/{out_name}")
                except Exception:
                    pass
                return jsonify({'ok': True, 'path': f"/static/docs/{out_name}"})
            counter=1
            while True:
                cand = f"{base}_{counter}{ext}"
                full_c = os.path.join(out_dir, cand)
                if not os.path.exists(full_c):
                    out_name = cand; full_path = full_c; break
                if same_content(full_c):
                    out_name = cand; full_path = full_c; break
                counter += 1
        with open(full_path, 'wb') as h:
            h.write(raw)
        try:
            app.logger.info(f"[upload raw] fname={fname!r} size={len(raw)} ext={ext} -> saved=/static/docs/{out_name}")
        except Exception:
            pass
        return jsonify({'ok': True, 'path': f"/static/docs/{out_name}"})
    except Exception as e:
        return jsonify({'error':'server_error','detail':str(e)}), 500

SESSION = requests.Session()
SESSION.headers.update({
    'User-Agent': 'Bessermacher/1.0 (+https://bessermacher-sachsen.de; contact@bessermacher-sachsen.de)'
})

def wikipedia_pageimages(query: str, limit: int = 12, lang: str = 'de'):
    url = f'https://{lang}.wikipedia.org/w/api.php'
    params = {
        'action': 'query',
        'generator': 'search',
        'gsrsearch': query,
        'gsrlimit': max(12, limit),
        'prop': 'pageimages',
        'piprop': 'thumbnail|name|original',
        'pithumbsize': 640,
        'format': 'json'
    }
    r = SESSION.get(url, params=params, timeout=10)
    r.raise_for_status()
    data = r.json()
    pages = data.get('query', {}).get('pages', {})
    urls = []
    for p in pages.values():
        thumb = p.get('thumbnail', {})
        original = p.get('original', {})
        u = thumb.get('source') or original.get('source')
        if u:
            urls.append(u)
        if len(urls) >= limit:
            break
    return urls

@lru_cache(maxsize=64)
def wikimedia_search(query: str, limit: int = 12):
    """Search Wikimedia Commons for file pages and return image URLs (thumbs)."""
    url = 'https://commons.wikimedia.org/w/api.php'
    # First attempt: generator=search restricted to File namespace (6)
    params_gen = {
        'action': 'query',
        'generator': 'search',
        'gsrsearch': query,
        'gsrlimit': max(12, limit),
        'gsrnamespace': 6,  # File namespace
        'prop': 'imageinfo',
        'iiprop': 'url|mime|size',
        'iiurlwidth': 640,
        'redirects': 1,
        'format': 'json',
        'origin': '*'
    }
    r = SESSION.get(url, params=params_gen, timeout=10)
    r.raise_for_status()
    data = r.json()
    pages = data.get('query', {}).get('pages', {})
    urls: list[str] = []
    for page in pages.values():
        ii = page.get('imageinfo')
        if not ii:
            continue
        item = ii[0]
        u = item.get('thumburl') or item.get('url')
        if u:
            urls.append(u)
        if len(urls) >= limit:
            break
    if urls:
        return urls
    # Fallback: two-step search using list=search in namespace 6 then fetch imageinfo by pageids
    params_list = {
        'action': 'query',
        'list': 'search',
        'srsearch': query,
        'srnamespace': 6,
        'srlimit': max(12, limit),
        'format': 'json',
        'origin': '*'
    }
    r2 = SESSION.get(url, params=params_list, timeout=10)
    r2.raise_for_status()
    data2 = r2.json()
    search_hits = data2.get('query', {}).get('search', [])
    if not search_hits:
        return []
    pageids = '|'.join(str(hit['pageid']) for hit in search_hits)
    params_info = {
        'action': 'query',
        'pageids': pageids,
        'prop': 'imageinfo',
        'iiprop': 'url|mime|size',
        'iiurlwidth': 640,
        'format': 'json',
        'origin': '*'
    }
    r3 = SESSION.get(url, params=params_info, timeout=10)
    r3.raise_for_status()
    data3 = r3.json()
    pages3 = data3.get('query', {}).get('pages', {})
    urls = []
    for page in pages3.values():
        ii = page.get('imageinfo')
        if not ii:
            continue
        item = ii[0]
        u = item.get('thumburl') or item.get('url')
        if u:
            urls.append(u)
        if len(urls) >= limit:
            break
    if urls:
        return urls
    # Final fallback: Wikipedia pageimages (de -> en)
    urls = wikipedia_pageimages(query, limit, 'de')
    if urls:
        return urls
    return wikipedia_pageimages(query, limit, 'en')

def brave_image_search(query: str, limit: int = 12):
    """Search images via Brave Search API (if configured). Returns list of image URLs.
    Docs: https://api.search.brave.com/app/documentation/web-search/images
    Requires env BRAVE_API_KEY.
    """
    api_key = os.getenv('BRAVE_API_KEY')
    if not api_key:
        return []
    url = 'https://api.search.brave.com/res/v1/images/search'
    params = {
        'q': query,
        'count': min(20, max(1, limit)),
        'safeSearch': 'strict'
    }
    headers = {
        'X-Subscription-Token': api_key,
        'User-Agent': SESSION.headers['User-Agent']
    }
    r = requests.get(url, params=params, headers=headers, timeout=10)
    if r.status_code != 200:
        return []
    data = r.json()
    items = data.get('results') or data.get('items') or []
    out = []
    for it in items:
        u = it.get('thumbnail') or it.get('url') or it.get('image') or it.get('source')
        if u:
            out.append(u)
        if len(out) >= limit:
            break
    return out

def google_image_search(query: str, limit: int = 12):
    """Search images via Google Custom Search API (Programmable Search). Returns image URLs.
    Requires env GOOGLE_CSE_ID and GOOGLE_API_KEY.
    """
    api_key = os.getenv('GOOGLE_API_KEY')
    cse_id = os.getenv('GOOGLE_CSE_ID')
    if not api_key or not cse_id:
        return []
    url = 'https://www.googleapis.com/customsearch/v1'
    params = {
        'key': api_key,
        'cx': cse_id,
        'searchType': 'image',
        'q': query,
        'num': min(10, max(1, limit)),
        'safe': 'active'
    }
    r = requests.get(url, params=params, timeout=10)
    if r.status_code != 200:
        return []
    data = r.json()
    items = data.get('items') or []
    out = []
    for it in items:
        u = it.get('link') or it.get('image', {}).get('thumbnailLink')
        if u:
            out.append(u)
        if len(out) >= limit:
            break
    return out

@app.route('/api/image_search')
def api_image_search():
    query = request.args.get('q', '').strip()
    limit = int(request.args.get('limit', '12'))
    engine = request.args.get('engine', 'wikimedia').strip().lower()
    if not query:
        return jsonify({'error': 'missing query q'}), 400
    try:
        urls = []
        # Try requested engine first
        if engine == 'brave':
            urls = brave_image_search(query, limit)
        elif engine == 'google':
            urls = google_image_search(query, limit)
        elif engine == 'wikipedia':
            urls = wikipedia_pageimages(query, limit)
        # Fall back chain
        if not urls:
            urls = wikimedia_search(query, limit)
        if not urls:
            return jsonify({'images': []})
        return jsonify({'images': urls})
    except requests.RequestException as e:
        return jsonify({'error': 'search_failed', 'detail': str(e)}), 502

@app.route('/api/faces/<int:face_id>')
def get_face_data(face_id):
    """API endpoint für Gesichtsdaten"""
    # Placeholder-Daten für die 12 Gesichter
    face_data = {
    1: {"image": "/static/image/logos_trans.png", "text": "Gesicht 1\nZentrale"},
    2: {"image": "/static/image/logos_trans.png", "text": "Gesicht 2\nInnovation Hub"},
    3: {"image": "/static/image/logos_trans.png", "text": "Gesicht 3\nKreativität"},
    4: {"image": "/static/image/logos_trans.png", "text": "Gesicht 4\nTechnologie"},
    5: {"image": "/static/image/logos_trans.png", "text": "Gesicht 5\nNachhaltigkeit"},
    6: {"image": "/static/image/logos_trans.png", "text": "Gesicht 6\nGemeinschaft"},
    7: {"image": "/static/image/logos_trans.png", "text": "Gesicht 7\nBildung"},
    8: {"image": "/static/image/logos_trans.png", "text": "Gesicht 8\nKultur"},
    9: {"image": "/static/image/logos_trans.png", "text": "Gesicht 9\nWirtschaft"},
    10: {"image": "/static/image/logos_trans.png", "text": "Gesicht 10\nForschung"},
    11: {"image": "/static/image/logos_trans.png", "text": "Gesicht 11\nEntwicklung"},
    12: {"image": "/static/image/logos_trans.png", "text": "Gesicht 12\nZukunft"}
    }
    
    if face_id not in face_data:
        return jsonify({"error": "Face not found"}), 404
    
    return jsonify(face_data[face_id])

@app.route('/favicon.ico')
def favicon():
    """Favicon für die Anwendung"""
    return send_from_directory('static', 'bessermacher-icon.svg', mimetype='image/svg+xml')

@app.route('/static/<path:filename>')
def static_files(filename):
    """Static file serving with explicit MIME types for common formats.
    This avoids browsers blocking rendering due to X-Content-Type-Options: nosniff
    when mimetype guessing returns application/octet-stream.
    """
    ext = os.path.splitext(filename)[1].lower()
    mime_map = {
        '.svg': 'image/svg+xml',
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.png': 'image/png',
        '.gif': 'image/gif',
        '.webp': 'image/webp',
        '.pdf': 'application/pdf',
        '.css': 'text/css; charset=utf-8',
        '.js': 'application/javascript; charset=utf-8'
    }
    mt = mime_map.get(ext)
    if mt:
        return send_from_directory('static', filename, mimetype=mt)
    return send_from_directory('static', filename)

@app.route('/health')
def health():
    return jsonify({
        'status': 'healthy',
        'phase': 'development',
        'coming_soon': True
    })

def _slugify(val: str):
    import re, unicodedata as ud
    s = (val or '').strip().lower()
    # German transliteration first
    repl = {
        'ä':'ae','ö':'oe','ü':'ue','ß':'ss',
        'Ä':'ae','Ö':'oe','Ü':'ue'
    }
    s = ''.join(repl.get(ch, ch) for ch in s)
    # Strip accents from other letters
    s = ud.normalize('NFKD', s)
    s = s.encode('ascii', 'ignore').decode('ascii')
    # Keep alnum and dashes
    s = re.sub(r'[^a-z0-9\-]+', '-', s)
    s = re.sub(r'-+', '-', s).strip('-')
    return s or 'person'

@app.template_filter('slugify')
def jinja_slugify(value: str):
    return _slugify(value)

# ===== Contacts Admin Views & API =====
@app.route('/kontakte')
def kontakte_page():
    if not has_permission('kontakte'):
        return redirect(url_for('login', next=request.path))
    return render_template('contacts.html')

@app.route('/api/contacts', methods=['GET'])
def api_contacts_list():
    require_permission('kontakte')
    return jsonify(_read_contacts())

@app.route('/api/contacts/<int:cid>', methods=['PUT'])
def api_contacts_update(cid: int):
    require_permission('kontakte')
    payload = request.get_json(silent=True) or {}
    data = _read_contacts(); lst = data.get('contacts', [])
    user = current_user() or {}
    for c in lst:
        if c.get('id') == cid:
            changed = False
            if 'status' in payload:
                st = (payload.get('status') or '').strip()
                if st in {'open','done'}:
                    c['status'] = st; changed=True
                    if st == 'done':
                        c['done_at'] = dt.datetime.utcnow().isoformat()
                        c['done_by'] = user.get('username') or 'user'
                    else:
                        c['done_at'] = None; c['done_by'] = None
            c['updated_at'] = dt.datetime.utcnow().isoformat()
            if changed:
                _write_contacts(data)
            return jsonify({'ok': True, 'record': c})
    return jsonify({'error':'not_found'}), 404

@app.route('/api/contacts/<int:cid>', methods=['DELETE'])
def api_contacts_delete(cid: int):
    require_permission('kontakte')
    data = _read_contacts(); lst = data.get('contacts', [])
    new_list = [c for c in lst if c.get('id') != cid]
    if len(new_list) == len(lst):
        return jsonify({'error':'not_found'}), 404
    data['contacts'] = new_list; _write_contacts(data)
    return jsonify({'ok': True})

@app.route('/api/contacts/<int:cid>/comments', methods=['POST'])
def api_contacts_add_comment(cid: int):
    require_permission('kontakte')
    payload = request.get_json(silent=True) or {}
    text = (payload.get('text') or '').strip()
    if not text:
        return jsonify({'error':'missing text'}), 400
    data = _read_contacts(); lst = data.get('contacts', [])
    user = current_user() or {}
    for c in lst:
        if c.get('id') == cid:
            comments = c.get('comments') or []
            com_id = max([x.get('id',0) for x in comments] or [0]) + 1
            com = { 'id': com_id, 'text': text, 'author': user.get('username') or 'user', 'created_at': dt.datetime.utcnow().isoformat() }
            comments.append(com)
            c['comments'] = comments
            c['updated_at'] = dt.datetime.utcnow().isoformat()
            _write_contacts(data)
            return jsonify({'ok': True, 'comment': com})
    return jsonify({'error':'not_found'}), 404

# ===== Inline Content Blocks (Redaktion) =====
_CONTENT_LOCK = _data_lock

def _read_content_blocks():
    if not os.path.exists(CONTENT_FILE):
        return { 'blocks': {} }
    with _CONTENT_LOCK:
        try:
            with open(CONTENT_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return { 'blocks': {} }

def _write_content_blocks(data):
    os.makedirs(os.path.dirname(CONTENT_FILE), exist_ok=True)
    with _CONTENT_LOCK:
        with open(CONTENT_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

ALLOWED_CONTENT_TAGS = bleach.sanitizer.ALLOWED_TAGS.union({
    'p','br','strong','em','a','ul','ol','li','h1','h2','h3','blockquote','img'
})
ALLOWED_CONTENT_ATTRS = {
    **bleach.sanitizer.ALLOWED_ATTRIBUTES,
    'a': ['href','title','target','rel'],
    'img': ['src','alt','title']
}

def _sanitize_content(html: str) -> str:
    if not html:
        return ''
    cleaned = bleach.clean(html, tags=ALLOWED_CONTENT_TAGS, attributes=ALLOWED_CONTENT_ATTRS, strip=True)
    # Ergänze rel noopener für externe Links mit target=_blank
    try:
        from bs4 import BeautifulSoup  # optional dependency
        soup = BeautifulSoup(cleaned, 'html.parser')
        for a in soup.find_all('a'):
            tgt = a.get('target') or ''
            if tgt == '_blank':
                rel = (a.get('rel') or '')
                needed = {'noopener','noreferrer'}
                existing = set(rel.split()) if rel else set()
                a['rel'] = ' '.join(sorted(existing.union(needed)))
        for img in soup.find_all('img'):
            src = img.get('src') or ''
            if not src.startswith('/static/'):
                img.decompose()
        cleaned = str(soup)
    except Exception:
        # Wenn bs4 fehlt oder Parsing scheitert, belasse bereinigtes HTML
        pass
    return cleaned

@app.template_global()
def content_block(key: str, default_html: str = ''):
    """Render sanitized stored block or default. Returns Markup (safe)."""
    data = _read_content_blocks(); blocks = data.get('blocks', {})
    rec = blocks.get(key)
    html = (rec.get('html') if rec else '') or default_html or ''
    # We assume stored content already sanitized, but sanitize default path
    if not rec:
        html = _sanitize_content(html)
    return Markup(html)

@app.template_global()
def content_block_meta(key: str):
    data = _read_content_blocks(); blocks = data.get('blocks', {})
    rec = blocks.get(key)
    if not rec:
        return None
    return rec

@app.route('/api/content/<path:key>', methods=['GET','PUT'])
def api_content_block(key: str):
    if not has_permission('redaktion'):
        return jsonify({'error':'unauthorized'}), 401
    key = key.strip().replace('..','_')[:120]
    if not key:
        return jsonify({'error':'invalid_key'}), 400
    store = _read_content_blocks(); blocks = store.get('blocks', {})
    if request.method == 'GET':
        rec = blocks.get(key) or {'html':'','updated_at':None,'updated_by':None}
        return jsonify({'key': key, **rec})
    # PUT
    payload = request.get_json(silent=True) or {}
    raw_html = payload.get('html') or ''
    if len(raw_html) > 10000:
        return jsonify({'error':'too_large','limit':10000}), 400
    cleaned = _sanitize_content(raw_html)
    user = current_user() or {}
    rec = {
        'html': cleaned,
        'updated_at': dt.datetime.utcnow().isoformat(),
        'updated_by': user.get('username') or 'user'
    }
    blocks[key] = rec
    store['blocks'] = blocks
    _write_content_blocks(store)
    return jsonify({'ok': True, 'key': key, **rec})

# ===== Maintenance Utilities (restricted) =====
@app.route('/api/admin/cleanup_docs', methods=['POST'])
def api_admin_cleanup_docs():
    if not current_user():
        return jsonify({'error':'unauthorized'}), 401
    # Only allow users with 'documents' permission to cleanup
    if not has_permission('documents'):
        return jsonify({'error':'forbidden'}), 403
    payload = request.get_json(silent=True) or {}
    names = payload.get('names') or []
    if not isinstance(names, list) or not names:
        return jsonify({'error':'missing names'}), 400
    base_dir = os.path.join(os.path.dirname(__file__), 'static', 'docs')
    removed = []
    for n in names:
        try:
            safe = os.path.basename(n)
            p = os.path.join(base_dir, safe)
            if os.path.isfile(p):
                os.remove(p)
                removed.append(safe)
        except Exception:
            pass
    return jsonify({'ok': True, 'removed': removed})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5019, debug=True, use_reloader=True, use_debugger=True)
