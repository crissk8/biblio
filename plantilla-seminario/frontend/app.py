from flask import Flask, render_template, jsonify, request, redirect, url_for
from flask_cors import CORS
import requests
import os
from functools import wraps
import logging
from datetime import datetime, timedelta

# Configurar logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__, 
    static_folder='static',
    template_folder='templates'
)
app.secret_key = os.environ.get('SECRET_KEY', 'biblioteca_secret_key_2024_dev')

# Configurar CORS correctamente
CORS(app, 
     supports_credentials=True,
     origins=['http://localhost:5000', 'http://frontend:5000'],
     allow_headers=['Content-Type', 'Authorization'],
     methods=['GET', 'POST', 'PUT', 'DELETE'])

# Configuración
API_BASE = os.environ.get('API_BASE', 'http://api-gateway:8000')
REQUEST_TIMEOUT = 30  # segundos

# Decorador para verificar autenticación
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        token = request.cookies.get('token')
        
        if not token:
            logger.warning('Intento de acceso no autorizado - Sin token')
            return redirect(url_for('login'))
        
        # Verificar token con el servicio de autenticación
        try:
            verify_response = requests.get(
                f'{API_BASE}/autenticacion/verify',
                headers={'Authorization': f'Bearer {token}'},
                timeout=10
            )
            if verify_response.status_code != 200:
                logger.warning('Token inválido o expirado')
                return redirect(url_for('login'))
        except requests.RequestException as e:
            logger.error(f'Error verificando token: {e}')
            # En caso de error de conexión, permitir el acceso pero loguear
            pass
            
        return f(*args, **kwargs)
    return decorated_function

# Middleware para logging
@app.before_request
def log_request():
    if request.endpoint and request.endpoint != 'static':
        logger.info(f'{request.method} {request.path} - IP: {request.remote_addr}')

@app.after_request
def after_request(response):
    # Headers de seguridad básicos
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    return response

# Rutas de páginas
@app.route('/')
def index():
    return redirect(url_for('login'))

@app.route('/login')
def login():
    # Verificar si ya está autenticado
    token = request.cookies.get('token')
    if token:
        try:
            verify_response = requests.get(
                f'{API_BASE}/autenticacion/verify',
                headers={'Authorization': f'Bearer {token}'},
                timeout=5
            )
            if verify_response.status_code == 200:
                return redirect(url_for('dashboard'))
        except requests.RequestException:
            # Si hay error de conexión, mostrar login igualmente
            pass
            
    return render_template('login.html')

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html')

@app.route('/catalogo')
@login_required
def catalogo():
    return render_template('catalogo.html')

@app.route('/prestamos')
@login_required
def prestamos():
    return render_template('prestamos.html')

@app.route('/reservas')
@login_required
def reservas():
    return render_template('reservas.html')

# API endpoints
@app.route('/api/login', methods=['POST'])
def api_login():
    try:
        data = request.get_json()
        if not data or 'username' not in data or 'password' not in data:
            return jsonify({
                'success': False,
                'message': 'Datos de login incompletos'
            }), 400

        logger.info(f'Intento de login para usuario: {data["username"]}')
        
        response = requests.post(
            f'{API_BASE}/autenticacion/login', 
            json=data,
            timeout=REQUEST_TIMEOUT
        )
        
        if response.status_code == 200:
            login_data = response.json()
            
            # Crear respuesta y establecer cookies
            resp = jsonify({
                'success': True,
                'message': 'Login exitoso',
                'user': login_data.get('user', {})
            })
            
            # Establecer cookies de forma segura
            token = login_data.get('access_token')
            if token:
                resp.set_cookie(
                    'token', 
                    token,
                    httponly=True,
                    secure=False,  # Cambiar a True en producción
                    samesite='Lax',
                    path='/',
                    max_age=3600 * 24  # 24 horas
                )
                
                logger.info(f'Login exitoso para usuario: {data["username"]}')
            else:
                logger.error('No se recibió token en la respuesta')
                return jsonify({
                    'success': False,
                    'message': 'Error en la autenticación'
                }), 500
                
            return resp, 200
            
        else:
            error_data = response.json()
            logger.warning(f'Login fallido para usuario: {data["username"]} - {error_data}')
            return jsonify({
                'success': False,
                'message': error_data.get('detail', 'Credenciales incorrectas')
            }), response.status_code
            
    except requests.Timeout:
        logger.error('Timeout en servicio de autenticación')
        return jsonify({
            'success': False,
            'message': 'El servicio de autenticación no responde'
        }), 503
    except requests.RequestException as e:
        logger.error(f'Error de conexión con servicio de autenticación: {e}')
        return jsonify({
            'success': False,
            'message': 'Error de conexión con el servidor'
        }), 503
    except Exception as e:
        logger.error(f'Error inesperado en login: {e}')
        return jsonify({
            'success': False,
            'message': 'Error interno del servidor'
        }), 500

@app.route('/api/logout', methods=['POST'])
def api_logout():
    try:
        token = request.cookies.get('token')
        
        # Llamar al servicio de autenticación para logout
        if token:
            try:
                requests.post(
                    f'{API_BASE}/autenticacion/logout',
                    headers={'Authorization': f'Bearer {token}'},
                    timeout=5
                )
            except requests.RequestException:
                # Continuar incluso si el servicio de auth no responde
                pass
        
        # Crear respuesta y limpiar cookies
        resp = jsonify({
            'success': True,
            'message': 'Sesión cerrada exitosamente'
        })
        
        # Limpiar cookies de forma agresiva
        resp.set_cookie('token', '', expires=0, path='/')
        resp.set_cookie('session', '', expires=0, path='/')
        
        logger.info('Logout exitoso')
        return resp, 200
        
    except Exception as e:
        logger.error(f'Error en logout: {e}')
        # Forzar respuesta incluso con error
        resp = jsonify({'success': True, 'message': 'Sesión cerrada'})
        resp.set_cookie('token', '', expires=0, path='/')
        return resp, 200

@app.route('/api/check-auth')
def check_auth():
    token = request.cookies.get('token')
    if not token:
        return jsonify({'authenticated': False}), 200
    
    try:
        verify_response = requests.get(
            f'{API_BASE}/autenticacion/verify',
            headers={'Authorization': f'Bearer {token}'},
            timeout=5
        )
        if verify_response.status_code == 200:
            return jsonify({'authenticated': True}), 200
        else:
            return jsonify({'authenticated': False}), 200
    except requests.RequestException:
        return jsonify({'authenticated': False}), 200

# Endpoints de datos con manejo de errores mejorado
@app.route('/api/books')
@login_required
def get_books():
    try:
        token = request.cookies.get('token')
        headers = {'Authorization': f'Bearer {token}'} if token else {}
        
        response = requests.get(
            f'{API_BASE}/catalogo/libros', 
            headers=headers,
            timeout=REQUEST_TIMEOUT
        )
        
        if response.status_code == 200:
            return jsonify(response.json()), 200
        else:
            logger.error(f'Error obteniendo libros: {response.status_code}')
            return jsonify({
                'error': 'Error obteniendo catálogo de libros',
                'books': []
            }), response.status_code
            
    except requests.Timeout:
        logger.error('Timeout obteniendo libros')
        return jsonify({
            'error': 'Timeout obteniendo catálogo',
            'books': []
        }), 503
    except requests.RequestException as e:
        logger.error(f'Error de conexión obteniendo libros: {e}')
        return jsonify({
            'error': 'Error de conexión con el servicio',
            'books': []
        }), 503

@app.route('/api/loans')
@login_required
def get_loans():
    try:
        token = request.cookies.get('token')
        headers = {'Authorization': f'Bearer {token}'} if token else {}
        
        response = requests.get(
            f'{API_BASE}/prestamos/prestamos', 
            headers=headers,
            timeout=REQUEST_TIMEOUT
        )
        
        if response.status_code == 200:
            return jsonify(response.json()), 200
        else:
            return jsonify({
                'error': 'Error obteniendo préstamos',
                'loans': []
            }), response.status_code
            
    except requests.Timeout:
        return jsonify({
            'error': 'Timeout obteniendo préstamos',
            'loans': []
        }), 503
    except requests.RequestException as e:
        logger.error(f'Error obteniendo préstamos: {e}')
        return jsonify({
            'error': 'Error de conexión con el servicio',
            'loans': []
        }), 503

@app.route('/api/reservations')
@login_required
def get_reservations():
    try:
        token = request.cookies.get('token')
        headers = {'Authorization': f'Bearer {token}'} if token else {}
        
        response = requests.get(
            f'{API_BASE}/reservas/reservas', 
            headers=headers,
            timeout=REQUEST_TIMEOUT
        )
        
        if response.status_code == 200:
            return jsonify(response.json()), 200
        else:
            return jsonify({
                'error': 'Error obteniendo reservas',
                'reservations': []
            }), response.status_code
            
    except requests.Timeout:
        return jsonify({
            'error': 'Timeout obteniendo reservas',
            'reservations': []
        }), 503
    except requests.RequestException as e:
        logger.error(f'Error obteniendo reservas: {e}')
        return jsonify({
            'error': 'Error de conexión con el servicio',
            'reservations': []
        }), 503

# Endpoints para operaciones
@app.route('/api/loans', methods=['POST'])
@login_required
def create_loan():
    try:
        token = request.cookies.get('token')
        headers = {'Authorization': f'Bearer {token}'} if token else {}
        
        data = request.get_json()
        response = requests.post(
            f'{API_BASE}/prestamos/prestamos', 
            json=data, 
            headers=headers,
            timeout=REQUEST_TIMEOUT
        )
        return jsonify(response.json()), response.status_code
        
    except requests.Timeout:
        return jsonify({'error': 'Timeout creando préstamo'}), 503
    except requests.RequestException as e:
        logger.error(f'Error creando préstamo: {e}')
        return jsonify({'error': 'Error de conexión'}), 503

@app.route('/api/loans/<loan_id>/return', methods=['POST'])
@login_required
def return_loan(loan_id):
    try:
        token = request.cookies.get('token')
        headers = {'Authorization': f'Bearer {token}'} if token else {}
        
        response = requests.post(
            f'{API_BASE}/prestamos/prestamos/{loan_id}/devolver',
            headers=headers,
            timeout=REQUEST_TIMEOUT
        )
        return jsonify(response.json()), response.status_code
        
    except requests.Timeout:
        return jsonify({'error': 'Timeout devolviendo préstamo'}), 503
    except requests.RequestException as e:
        logger.error(f'Error devolviendo préstamo: {e}')
        return jsonify({'error': 'Error de conexión'}), 503

@app.route('/api/reservations', methods=['POST'])
@login_required
def create_reservation():
    try:
        token = request.cookies.get('token')
        headers = {'Authorization': f'Bearer {token}'} if token else {}
        
        data = request.get_json()
        response = requests.post(
            f'{API_BASE}/reservas/reservas', 
            json=data, 
            headers=headers,
            timeout=REQUEST_TIMEOUT
        )
        return jsonify(response.json()), response.status_code
        
    except requests.Timeout:
        return jsonify({'error': 'Timeout creando reserva'}), 503
    except requests.RequestException as e:
        logger.error(f'Error creando reserva: {e}')
        return jsonify({'error': 'Error de conexión'}), 503

@app.route('/api/reservations/<reservation_id>/cancel', methods=['POST'])
@login_required
def cancel_reservation(reservation_id):
    try:
        token = request.cookies.get('token')
        headers = {'Authorization': f'Bearer {token}'} if token else {}
        
        response = requests.post(
            f'{API_BASE}/reservas/reservas/{reservation_id}/cancelar',
            headers=headers,
            timeout=REQUEST_TIMEOUT
        )
        return jsonify(response.json()), response.status_code
        
    except requests.Timeout:
        return jsonify({'error': 'Timeout cancelando reserva'}), 503
    except requests.RequestException as e:
        logger.error(f'Error cancelando reserva: {e}')
        return jsonify({'error': 'Error de conexión'}), 503

# Health check mejorado
@app.route('/health')
def health():
    status = {
        'status': 'healthy',
        'service': 'frontend',
        'timestamp': datetime.now().isoformat(),
        'version': '2.0.0'
    }
    
    # Verificar conectividad con API Gateway
    try:
        gateway_response = requests.get(f'{API_BASE}/health', timeout=5)
        status['gateway'] = 'connected' if gateway_response.status_code == 200 else 'disconnected'
    except requests.RequestException:
        status['gateway'] = 'disconnected'
    
    return jsonify(status)

# Manejo de errores global
@app.errorhandler(404)
def not_found(error):
    return jsonify({'error': 'Endpoint no encontrado'}), 404

@app.errorhandler(500)
def internal_error(error):
    logger.error(f'Error interno del servidor: {error}')
    return jsonify({'error': 'Error interno del servidor'}), 500

if __name__ == '__main__':
    debug = os.environ.get('FLASK_DEBUG', 'False').lower() == 'true'
    app.run(host='0.0.0.0', port=5000, debug=debug)