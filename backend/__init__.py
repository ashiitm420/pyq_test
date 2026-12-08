import os, secrets, gzip, re
from pathlib import Path
from flask import Flask, jsonify, request, session, send_from_directory, abort
from sqlalchemy import text
from flask_limiter import Limiter
from .client_ip import visitor_key
from werkzeug.exceptions import HTTPException
from sqlalchemy.exc import IntegrityError,SQLAlchemyError
from sqlalchemy.orm.exc import StaleDataError
from .models import db

MERMAID_ORIGIN='https://cdn.jsdelivr.net'
SOLUTION_VISUAL_FILE=re.compile(r'/api/papers/\d+/solution-visual-files/[a-f0-9]{64}\.json\.gz')
SOLUTION_VISUAL_INDEX=re.compile(r'/api/papers/\d+/solution-visuals')

# Coarse anti-flood limit per browser; sensitive endpoints add per-IP limits
# (see client_ip.py) because a client can discard its cookie.
limiter = Limiter(key_func=visitor_key, default_limits=['1200 per minute'])

@limiter.request_filter
def skip_public_asset_limit():
    from .static_sessions import public_asset
    return public_asset(request.path)

def create_app(config=None):
    from .database_config import database_url,engine_options
    from dotenv import load_dotenv
    load_dotenv()
    root = Path(__file__).resolve().parent.parent
    app = Flask(__name__, static_folder=None, instance_path=str(root / 'instance'))
    from .static_sessions import AssetSessionInterface
    app.session_interface=AssetSessionInterface()
    Path(app.instance_path).mkdir(exist_ok=True)
    supplied=config or {}
    secret = os.getenv('SECRET_KEY')
    if not secret and not (config or {}).get('TESTING'):
        raise RuntimeError('Set SECRET_KEY to a random value (see README).')
    configured_uri=supplied.get('SQLALCHEMY_DATABASE_URI')
    production_env=os.getenv('RENDER','').lower()=='true' or os.getenv('FLASK_ENV','').lower()=='production' or os.getenv('APP_ENV','').lower()=='production'
    if not (os.getenv('DATABASE_URL','').strip() or configured_uri) and production_env:
        raise RuntimeError('DATABASE_URL is required on Render; refusing an implicit SQLite production fallback.')
    default_upload_dir='/data/uploads' if production_env else str(root/'uploads')
    app.config.update(SECRET_KEY=secret or secrets.token_hex(32),
        SQLALCHEMY_DATABASE_URI=database_url(os.getenv('DATABASE_URL'),'sqlite:///' + str(root/'instance/app.db')),
        SQLALCHEMY_TRACK_MODIFICATIONS=False, SQLALCHEMY_SESSION_OPTIONS={'expire_on_commit':False}, MAX_CONTENT_LENGTH=110*1024*1024,
        UPLOAD_DIR=os.getenv('UPLOAD_DIR', default_upload_dir),
        MAX_UPLOAD_SIZE=int(os.getenv('MAX_UPLOAD_SIZE', 110*1024*1024)),
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=os.getenv('COOKIE_SECURE','false').lower()=='true',
        ADMIN_SUBDOMAIN_ENABLED=os.getenv('BROWSE_ADS_ADMIN_SUBDOMAIN_ENABLED','false').lower()=='true',
        ADMIN_REDIRECT_ENABLED=os.getenv('BROWSE_ADS_ADMIN_REDIRECT_ENABLED','false').lower()=='true',
        ADSTERRA_BROWSE_ENABLED=os.getenv('ADSTERRA_BROWSE_ENABLED','false').lower()=='true',
        PERMANENT_SESSION_LIFETIME=86400,
        RATELIMIT_STORAGE_URI=os.getenv('RATELIMIT_STORAGE_URI','memory://'),
        LLM_PROVIDER=os.getenv('LLM_PROVIDER','none'), LLM_API_KEY=os.getenv('LLM_API_KEY',''),
        LLM_MODEL=os.getenv('LLM_MODEL',''), LLM_BASE_URL=os.getenv('LLM_BASE_URL',''),
        OCR_ENABLED=os.getenv('OCR_ENABLED','true').lower()=='true',
        CATALOG_AUTO_PROCESS=os.getenv('CATALOG_AUTO_PROCESS','false').lower()=='true',
        GOOGLE_OAUTH_CLIENT_ID=os.getenv('GOOGLE_OAUTH_CLIENT_ID',''),
        GOOGLE_OAUTH_CLIENT_SECRET=os.getenv('GOOGLE_OAUTH_CLIENT_SECRET',''),
        GOOGLE_OAUTH_REDIRECT_URI=os.getenv('GOOGLE_OAUTH_REDIRECT_URI',''))
    legacy_bucket=os.getenv('R2_BUCKET_NAME','')
    storage_backend=os.getenv('STORAGE_BACKEND','local').lower()
    image_delivery=os.getenv('IMAGE_DELIVERY','').strip().lower()
    # Existing Render services can keep an old/missing proxy variable even after
    # render.yaml changes. In production R2, prefer private direct signed delivery
    # so tiny question images never traverse Flask unless their direct URL fails.
    if production_env and storage_backend=='r2' and image_delivery in ('','proxy'):
        image_delivery='signed'
    elif not image_delivery:
        image_delivery='proxy'
    app.config.update(STORAGE_BACKEND=storage_backend,R2_ENDPOINT_URL=os.getenv('R2_ENDPOINT_URL',''),R2_ACCESS_KEY_ID=os.getenv('R2_ACCESS_KEY_ID',''),R2_SECRET_ACCESS_KEY=os.getenv('R2_SECRET_ACCESS_KEY',''),R2_BUCKET_NAME=legacy_bucket,R2_PDF_BUCKET_NAME=os.getenv('R2_PDF_BUCKET_NAME',''),R2_IMAGE_BUCKET_NAME=os.getenv('R2_IMAGE_BUCKET_NAME',''),R2_PREFIX=os.getenv('R2_PREFIX','pyq'))
    app.config.update(CONTENT_CACHE_URL=os.getenv('REDIS_URL',''), CACHE_NAMESPACE=os.getenv('CACHE_NAMESPACE','pyq:content:v1'), CONTENT_CACHE_TTL=int(os.getenv('CONTENT_CACHE_TTL','86400')), LOCAL_CONTENT_CACHE_MAX=int(os.getenv('LOCAL_CONTENT_CACHE_MAX','256')), IMAGE_DELIVERY=image_delivery, IMAGE_CDN_BASE_URL=os.getenv('IMAGE_CDN_BASE_URL',''), IMAGE_CDN_MANIFEST=os.getenv('IMAGE_CDN_MANIFEST',''), SOLUTION_VISUALS_DIRECT=os.getenv('SOLUTION_VISUALS_DIRECT','1').strip())
    app.config.update(ANALYTICS_ENABLED=os.getenv('ANALYTICS_ENABLED','true').lower()=='true',
                      ANALYTICS_EXCLUDE_TRAFFIC=os.getenv('ANALYTICS_EXCLUDE_TRAFFIC','false').lower()=='true')
    app.config.update(LOCAL_CONTENT_CACHE_BYTES=int(os.getenv('LOCAL_CONTENT_CACHE_BYTES',32*1024*1024)),
                      ANALYTICS_BACKGROUND_WRITES=int(os.getenv('ANALYTICS_BACKGROUND_WRITES','1')),
                      MEMORY_LOG_INTERVAL_SECONDS=int(os.getenv('MEMORY_LOG_INTERVAL_SECONDS','60')))
    app.config['EXAM_START_CONCURRENCY']=int(os.getenv('EXAM_START_CONCURRENCY','2'))
    app.config['CUSTOM_EXAM_BETA_ENABLED']=os.getenv('CUSTOM_EXAM_BETA_ENABLED','false').lower()=='true'
    if config: app.config.update(config)
    app.config.setdefault('RAZORPAY_KEY_ID',os.getenv('RAZORPAY_KEY_ID',''))
    app.config.setdefault('RAZORPAY_KEY_SECRET',os.getenv('RAZORPAY_KEY_SECRET',''))
    from . import content_cache
    from .storage import configure_delivery
    configure_delivery(app)
    # Browsers may read solution-diagram files straight from R2 (signed GET),
    # which needs the R2 API origin in connect-src. Same origin as images.
    from urllib.parse import urlsplit
    endpoint=urlsplit(app.config.get('R2_ENDPOINT_URL','') or '')
    if app.config.get('STORAGE_BACKEND','local')=='r2' and endpoint.scheme=='https' and (endpoint.hostname or '').endswith('.r2.cloudflarestorage.com'):
        app.extensions['visual_origin']='https://'+endpoint.netloc
    if app.config['STORAGE_BACKEND'] not in ('local','r2'):raise ValueError('STORAGE_BACKEND must be local or r2')
    if production_env:
        from sqlalchemy.engine import make_url
        if make_url(app.config['SQLALCHEMY_DATABASE_URI']).get_backend_name()!='postgresql':
            raise RuntimeError('Production requires PostgreSQL; SQLite fallback is disabled.')
        if app.config['STORAGE_BACKEND']!='r2':
            raise RuntimeError('Production requires private R2 storage; local fallback is disabled.')
    if production_env and app.config['STORAGE_BACKEND']=='r2':
        required_r2=('R2_ENDPOINT_URL','R2_ACCESS_KEY_ID','R2_SECRET_ACCESS_KEY','R2_PDF_BUCKET_NAME','R2_IMAGE_BUCKET_NAME')
        if any(not app.config.get(key) for key in required_r2):
            raise RuntimeError('R2 production configuration requires the endpoint, credential pair, and separate PDF/image bucket names.')
    app.config.setdefault('SQLALCHEMY_ENGINE_OPTIONS',engine_options(app.config['SQLALCHEMY_DATABASE_URI']))
    upload_path=Path(app.config['UPLOAD_DIR'])
    app.config['UPLOAD_DIR']=str((root/upload_path).resolve() if not upload_path.is_absolute() else upload_path)
    Path(app.config['UPLOAD_DIR']).mkdir(parents=True, exist_ok=True)
    db.init_app(app); limiter.init_app(app)
    # Flask-Migrate pulls in Alembic (~1.5 s of imports). Gunicorn web workers
    # never run `flask db`, so skip it there; CLI, scripts and tests keep it.
    import sys
    if 'gunicorn' not in sys.modules:
        from flask_migrate import Migrate
        Migrate(app, db)
    from .analytics import install as install_analytics
    install_analytics(app)
    from .performance import install
    install(app, db)
    from .admin_host import install as install_admin_host, is_admin_host
    from . import browse_ads
    install_admin_host(app)
    @app.before_request
    def csrf():
        if request.path.startswith('/api/') and request.method in ('POST','PUT','PATCH','DELETE'):
            expected=session.get('csrf','')
            if not expected or not secrets.compare_digest(expected,request.headers.get('X-CSRF-Token','')):
                return jsonify(error='Refresh the page and try again.', code='CSRF'),403
    @app.after_request
    def security(response):
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='same-origin'
        response.headers['X-Frame-Options']='SAMEORIGIN'
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; frame-src 'self' https://tcsion.com https://www.tcsion.com; object-src 'none'; base-uri 'self'"
        # SPA navigation does not reload response headers. Permit the payment
        # provider on SPA shells, but load its SDK only on an explicit click.
        if request.endpoint=='frontend' and response.mimetype=='text/html' and not is_admin_host(app, request):
            policy=response.headers['Content-Security-Policy']
            # Mermaid (solution diagrams) is imported from jsDelivr only when a
            # student opens a diagram, so Render serves none of its ~240 KB.
            policy=policy.replace("script-src 'self'", "script-src 'self' https://checkout.razorpay.com https://checkout-static-next.razorpay.com https://checkout-static.razorpay.com https://api.razorpay.com "+MERMAID_ORIGIN)
            policy=policy.replace("frame-src 'self'", "frame-src 'self' https://api.razorpay.com https://checkout.razorpay.com")
            policy=policy.replace("connect-src 'self'", "connect-src 'self' https://api.razorpay.com https://checkout.razorpay.com"+(' '+app.extensions['visual_origin'] if app.extensions.get('visual_origin') else ''))
            response.headers['Content-Security-Policy']=policy
        if getattr(response,'browse_ads_allowed',False):
            response.headers['Content-Security-Policy']=browse_ads.content_security_policy(response.headers['Content-Security-Policy'])
            response.headers['Referrer-Policy']='strict-origin-when-cross-origin'
        # Keep third-party ad permissions off every other route, including the SPA.
        if request.path.startswith('/study/papers/') and response.status_code==200 and not is_admin_host(app, request):
            from flask import g
            if getattr(g,'study_ads_allowed',False):
                response.headers['Content-Security-Policy']=response.headers['Content-Security-Policy'].replace("script-src 'self'", "script-src 'self' https://pagead2.googlesyndication.com https://fundingchoicesmessages.google.com").replace("frame-src 'self'", "frame-src 'self' https://googleads.g.doubleclick.net https://tpc.googlesyndication.com https://fundingchoicesmessages.google.com").replace("connect-src 'self'", "connect-src 'self' https://pagead2.googlesyndication.com https://googleads.g.doubleclick.net").replace("img-src 'self' data: blob:", "img-src 'self' data: blob: https://pagead2.googlesyndication.com https://googleads.g.doubleclick.net")
        if app.extensions.get('image_origin'):
            response.headers['Content-Security-Policy']=response.headers['Content-Security-Policy'].replace("img-src 'self' data: blob:","img-src 'self' data: blob: "+app.extensions['image_origin'])
        if request.path.startswith('/api/') and not request.path.startswith('/api/images/') and not SOLUTION_VISUAL_FILE.fullmatch(request.path) and not (SOLUTION_VISUAL_INDEX.fullmatch(request.path) and response.status_code==200): response.headers['Cache-Control']='no-store'
        if request.path in ('/api/home','/api/session','/api/study-featured'):
            response.headers['X-Robots-Tag']='noindex'
        # Compress shared public content only; session/CSRF and answer APIs are excluded.
        shared=request.path in ('/api/home','/api/stats','/api/catalog','/api/metadata','/api/courses','/api/papers','/api/demo-papers','/api/feedback') or bool(re.fullmatch(r'/api/papers/\d+/questions|/api/attempts/\d+(?:/(?:questions|review|submit))?',request.path)) or (request.path=='/api/attempts' and request.method=='POST' and response.status_code==201)
        if shared:
            response.vary.add('Accept-Encoding')
            if ((request.method in ('GET','POST') and response.status_code in (200,201))) and request.accept_encodings['gzip']>0 and not response.headers.get('Content-Encoding') and not response.direct_passthrough:
                data=response.get_data()
                if len(data)>1024:
                    compressed=gzip.compress(data,compresslevel=1,mtime=0)
                    if len(compressed)<len(data):response.set_data(compressed);response.headers['Content-Encoding']='gzip'
        return response
    @app.get('/healthz')
    def healthz():
        try:
            with db.engine.connect() as connection:
                connection.execute(text('SELECT 1'))
            return jsonify(status='ok'),200
        except Exception:
            return jsonify(status='unavailable'),503
    from .storage import StorageError
    @app.errorhandler(StorageError)
    def storage_error(e):
        app.logger.warning('Asset delivery failed: %s',str(e))
        return jsonify(error='Source asset is temporarily unavailable. Please retry.'),503
    @app.errorhandler(SQLAlchemyError)
    def database_error(e):
        db.session.rollback()
        app.logger.error('Database request failed (%s)',type(e).__name__)
        return jsonify(error='Database is temporarily unavailable. Please retry.'),503
    @app.errorhandler(HTTPException)
    def http_error(e):
        if e.code==404 and not request.path.startswith('/api/'):
            from flask import render_template
            return render_template('not_found.html'),404
        return jsonify(error=e.description),e.code
    @app.errorhandler(IntegrityError)
    def conflict(e):
        db.session.rollback(); return jsonify(error='This record already exists or conflicts with related data.'),409
    @app.errorhandler(StaleDataError)
    def stale(e):
        db.session.rollback(); return jsonify(error='Attempt changed in another request. Reload and retry.'),409
    @app.errorhandler(ValueError)
    def invalid(e):
        db.session.rollback(); return jsonify(error=str(e)),400
    from .ai_solutions import bp as ai_solutions
    app.register_blueprint(ai_solutions)
    from .solution_visuals import bp as solution_visuals
    app.register_blueprint(solution_visuals)
    from .content_quality import quality
    app.register_blueprint(quality)
    from .study_pages import study
    app.register_blueprint(study)
    from .site_pages import site, metadata, paper_summary
    app.register_blueprint(site)
    from .about_api import about
    app.register_blueprint(about)
    from .api import api
    app.register_blueprint(api)
    from .support import support
    app.register_blueprint(support)
    try:
        from .exam_api import exams
        app.register_blueprint(exams)
    except ModuleNotFoundError as e:
        if e.name!='backend.exam_api': raise
    try:
        from .admin_api import admin
        app.register_blueprint(admin)
        from .coverage import coverage
        app.register_blueprint(coverage)
    except ModuleNotFoundError as e:
        if e.name!='backend.admin_api': raise
    @app.route('/', defaults={'path':''})
    @app.route('/<path:path>')
    def frontend(path):
        if path.startswith('api/'): return jsonify(error='Not found'),404
        # Built by Vite (Docker build or `npm run build`); not committed to git.
        dist=Path(app.config.get('FRONTEND_DIST') or root/'frontend/dist')
        if path and (dist/path).is_file() and (dist/path).resolve().is_relative_to(dist):
            response=send_from_directory(dist,path)
            if path=='manifest.webmanifest':
                response.mimetype='application/manifest+json'
                response.headers['Cache-Control']='public, max-age=86400'
            elif path in ('favicon.svg','icon-192.png','icon-512.png','favicon-peacock.svg','icon-peacock-192.png','icon-peacock-512.png'):
                response.headers['Cache-Control']='public, max-age=86400'
            elif path=='sw.js':
                response.headers['Cache-Control']='no-cache'
            elif re.fullmatch(r'assets/[^/]+-[A-Za-z0-9_-]{8,}\.(js|css|woff2?|ttf)',path):
                response.headers['Cache-Control']='public, max-age=31536000, immutable'
            return response
        if path and not re.fullmatch(r'(?:custom-exam|about|feedback|bookmarks|progress|history|dashboard|mistakes|login|admin(?:/login)?|(?:course|paper|attempt|result)/[0-9]+|exam/[^/]+)',path):
            abort(404)
        if not (dist/'index.html').exists(): return jsonify(message='Build frontend with npm run build'),503
        from flask import render_template
        from markupsafe import escape
        html=(dist/'index.html').read_text()
        canonical_path = None
        title = fallback = None
        if path.startswith('paper/'):
            raw_id = path.split('/')[1].lstrip('0')
            if not raw_id or len(raw_id) > 10 or int(raw_id) > 2_147_483_647:
                abort(404)
            paper_id = int(raw_id)
            paper = paper_summary(paper_id)
            if not paper:
                abort(404)
            if paper['study_id']:
                canonical_path = f"/study/papers/{paper['study_id']}"
            title = ' · '.join(filter(None, (paper['course'], paper['exam'], paper['term'], paper['session'])))
            fallback = render_template('public_shell_summary.html', title=title, paper=paper, study_path=canonical_path)
        if fallback:
            html = html.replace('<div id="app"></div>', f'<div id="app">{fallback}</div>', 1)
            html = re.sub(r'<title>.*?</title>', lambda _: f'<title>{escape(title)} | MauryaHub PYQ</title>', html, count=1)
        meta=metadata(canonical_path);tags='<link rel="canonical" href="'+str(escape(meta['canonical_url']))+'">'
        ads_enabled=(app.config['ADSTERRA_BROWSE_ENABLED'] and app.config['ADMIN_SUBDOMAIN_ENABLED']
                     and app.config['ADMIN_REDIRECT_ENABLED'] and request.host.lower()=='www.mauryahub.in')
        ads_allowed=ads_enabled and browse_ads.BROWSE_ROUTE.fullmatch(path) is not None
        if ads_allowed:
            html=html.replace('</body>', browse_ads.MARKUP+'</body>', 1)
        if ads_enabled:
            tags+='<meta name="mauryahub-browse-ads" content="'+('active' if ads_allowed else 'available')+'">'
        if app.extensions.get('image_origin'):tags+='<link rel="preconnect" href="'+str(escape(app.extensions['image_origin']))+'" crossorigin>'
        for name,key in [('google-site-verification','site_verification'),('google-adsense-account','adsense_account')]:
            if meta[key]:tags+='<meta name="'+name+'" content="'+str(escape(meta[key]))+'">'
        response=app.response_class(html.replace('</head>',tags+'</head>',1),mimetype='text/html');response.headers['Cache-Control']='no-cache'
        response.browse_ads_allowed=ads_allowed
        if path.startswith(('admin','custom-exam','attempt/','result/','login','progress','bookmarks','history','dashboard','mistakes')):
            response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        return response
    from .cli import register_cli
    register_cli(app)
    # Public content is warmed once per Gunicorn worker in gunicorn.conf.py
    # (post_worker_init). A second warm-up here also ran during `flask db
    # upgrade` and competed for the same 0.1 vCPU at boot.
    return app
