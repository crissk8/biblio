from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import httpx
import logging
from logging.handlers import RotatingFileHandler
import time
import os
from datetime import datetime
from typing import Dict, Any, Optional
import jwt
from dotenv import load_dotenv

# Cargar variables de entorno
load_dotenv()

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        RotatingFileHandler('gateway_service.log', maxBytes=10485760, backupCount=3),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="API Gateway - Sistema Biblioteca",
    description="Gateway principal para el sistema de biblioteca universitaria",
    version="2.0.0"
)

# Configurar CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5000", "http://frontend:5000", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configuración de servicios
SERVICES = {
    "autenticacion": {
        "url": f"http://{os.environ.get('AUTH_SERVICE_HOST', 'microservicio-autenticacion')}:{os.environ.get('AUTH_SERVICE_PORT', 8001)}",
        "health_endpoint": "/health",
        "timeout": 30
    },
    "catalogo": {
        "url": f"http://{os.environ.get('CATALOG_SERVICE_HOST', 'microservicio-catalogo')}:{os.environ.get('CATALOG_SERVICE_PORT', 8002)}",
        "health_endpoint": "/health",
        "timeout": 30
    },
    "prestamos": {
        "url": f"http://{os.environ.get('LOAN_SERVICE_HOST', 'microservicio-prestamos')}:{os.environ.get('LOAN_SERVICE_PORT', 8003)}",
        "health_endpoint": "/health",
        "timeout": 30
    },
    "reservas": {
        "url": f"http://{os.environ.get('RESERVATION_SERVICE_HOST', 'microservicio-reservas')}:{os.environ.get('RESERVATION_SERVICE_PORT', 8004)}",
        "health_endpoint": "/health",
        "timeout": 30
    }
}

# Configuración JWT para verificación
SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "clave_secreta_para_desarrollo")
ALGORITHM = "HS256"

# Cliente HTTP async
timeout_config = httpx.Timeout(timeout=30.0, connect=5.0)
client = httpx.AsyncClient(timeout=timeout_config)

# Middleware para logging y manejo de errores
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    request_id = str(int(start_time * 1000))
    
    # Log de request entrante
    logger.info(f"REQUEST [{request_id}] {request.method} {request.url.path} - Client: {request.client.host if request.client else 'Unknown'}")
    
    try:
        response = await call_next(request)
        process_time = (time.time() - start_time) * 1000
        
        # Log de response
        logger.info(f"RESPONSE [{request_id}] {request.method} {request.url.path} - Status: {response.status_code} - Time: {process_time:.2f}ms")
        
        # Agregar headers de respuesta
        response.headers["X-Process-Time"] = f"{process_time:.2f}ms"
        response.headers["X-Request-ID"] = request_id
        
        return response
        
    except Exception as e:
        process_time = (time.time() - start_time) * 1000
        logger.error(f"ERROR [{request_id}] {request.method} {request.url.path} - Error: {str(e)} - Time: {process_time:.2f}ms")
        
        return JSONResponse(
            status_code=500,
            content={
                "error": "Error interno del servidor",
                "detail": str(e),
                "request_id": request_id
            }
        )

# Funciones de utilidad
async def verify_token(token: str) -> Dict[str, Any]:
    """Verificar token JWT"""
    if not token:
        raise HTTPException(status_code=401, detail="Token no proporcionado")
    
    try:
        # Remover 'Bearer ' si está presente
        if token.startswith("Bearer "):
            token = token[7:]
        
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expirado")
    except jwt.JWTError as e:
        raise HTTPException(status_code=401, detail=f"Token inválido: {str(e)}")

async def get_current_user(request: Request) -> Optional[Dict[str, Any]]:
    """Obtener usuario actual desde el token"""
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return None
    
    try:
        payload = await verify_token(auth_header)
        return payload
    except HTTPException:
        return None

async def forward_request(
    service_name: str,
    path: str,
    request: Request,
    current_user: Optional[Dict[str, Any]] = None,
    require_auth: bool = False
):
    """Forward request al microservicio correspondiente"""
    
    # Verificar autenticación si es requerida
    if require_auth and not current_user:
        raise HTTPException(status_code=401, detail="Se requiere autenticación")
    
    service_config = SERVICES.get(service_name)
    if not service_config:
        raise HTTPException(status_code=502, detail=f"Servicio {service_name} no configurado")
    
    # Construir URL destino
    target_url = f"{service_config['url']}{path}"
    
    # Preparar headers
    headers = {}
    
    # Copiar headers relevantes
    for header in ["content-type", "authorization", "user-agent"]:
        if header in request.headers:
            headers[header] = request.headers[header]
    
    # Agregar información del usuario si está autenticado
    if current_user:
        headers["X-User-ID"] = str(current_user.get("sub", ""))
        headers["X-User-Role"] = current_user.get("role", "user")
    
    try:
        # Forward la request
        if request.method == "GET":
            response = await client.get(target_url, headers=headers, params=dict(request.query_params))
        elif request.method == "POST":
            body = await request.body()
            response = await client.post(target_url, headers=headers, content=body)
        elif request.method == "PUT":
            body = await request.body()
            response = await client.put(target_url, headers=headers, content=body)
        elif request.method == "DELETE":
            response = await client.delete(target_url, headers=headers)
        else:
            raise HTTPException(status_code=405, detail="Método no permitido")
        
        # Devolver respuesta del microservicio
        return JSONResponse(
            content=response.json(),
            status_code=response.status_code,
            headers=dict(response.headers)
        )
        
    except httpx.TimeoutException:
        logger.error(f"Timeout calling {service_name}: {target_url}")
        raise HTTPException(status_code=504, detail=f"El servicio {service_name} no responde")
    except httpx.ConnectError:
        logger.error(f"Connection error to {service_name}: {target_url}")
        raise HTTPException(status_code=502, detail=f"Error de conexión con {service_name}")
    except Exception as e:
        logger.error(f"Error calling {service_name}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error interno: {str(e)}")

# Health check del gateway
@app.get("/health")
async def health_check():
    """Health check del API Gateway"""
    health_status = {
        "status": "healthy",
        "service": "api-gateway",
        "timestamp": datetime.now().isoformat(),
        "version": "2.0.0"
    }
    
    # Verificar salud de los microservicios
    services_health = {}
    for service_name, config in SERVICES.items():
        try:
            health_url = f"{config['url']}{config['health_endpoint']}"
            response = await client.get(health_url, timeout=5.0)
            services_health[service_name] = {
                "status": "healthy" if response.status_code == 200 else "unhealthy",
                "response_time": response.elapsed.total_seconds() * 1000
            }
        except Exception as e:
            services_health[service_name] = {
                "status": "unreachable",
                "error": str(e)
            }
    
    health_status["services"] = services_health
    return health_status

# Rutas de autenticación
@app.api_route("/autenticacion/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def auth_proxy(path: str, request: Request):
    """Proxy para el servicio de autenticación"""
    # Las rutas de login no requieren autenticación
    require_auth = path not in ["login", "health", "register"]
    current_user = await get_current_user(request) if require_auth else None
    
    return await forward_request("autenticacion", f"/{path}", request, current_user, require_auth)

# Rutas de catálogo
@app.api_route("/catalogo/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def catalog_proxy(path: str, request: Request):
    """Proxy para el servicio de catálogo"""
    current_user = await get_current_user(request)
    return await forward_request("catalogo", f"/{path}", request, current_user, require_auth=True)

# Rutas de préstamos
@app.api_route("/prestamos/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def loans_proxy(path: str, request: Request):
    """Proxy para el servicio de préstamos"""
    current_user = await get_current_user(request)
    return await forward_request("prestamos", f"/{path}", request, current_user, require_auth=True)

# Rutas de reservas
@app.api_route("/reservas/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def reservations_proxy(path: str, request: Request):
    """Proxy para el servicio de reservas"""
    current_user = await get_current_user(request)
    return await forward_request("reservas", f"/{path}", request, current_user, require_auth=True)

# Ruta para obtener información del usuario actual
@app.get("/me")
async def get_current_user_info(current_user: Dict[str, Any] = Depends(get_current_user)):
    """Obtener información del usuario actual"""
    if not current_user:
        raise HTTPException(status_code=401, detail="No autenticado")
    
    return {
        "username": current_user.get("sub"),
        "role": current_user.get("role", "user"),
        "authenticated": True
    }

# Ruta para verificar permisos
@app.get("/check-permission/{permission}")
async def check_permission(permission: str, current_user: Dict[str, Any] = Depends(get_current_user)):
    """Verificar si el usuario tiene un permiso específico"""
    if not current_user:
        raise HTTPException(status_code=401, detail="No autenticado")
    
    user_role = current_user.get("role", "user")
    
    # Lógica simple de permisos (en producción usar sistema más robusto)
    permissions_map = {
        "admin": ["read", "write", "delete", "manage_users"],
        "profesor": ["read", "write"],
        "estudiante": ["read"]
    }
    
    has_permission = permission in permissions_map.get(user_role, [])
    
    return {
        "has_permission": has_permission,
        "role": user_role,
        "permission": permission
    }

# Manejo de errores global
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Manejar excepciones HTTP"""
    logger.warning(f"HTTPException: {exc.status_code} - {exc.detail} - Path: {request.url.path}")
    
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.detail,
            "path": str(request.url.path),
            "method": request.method
        }
    )

@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Manejar excepciones generales"""
    logger.error(f"Unhandled Exception: {str(exc)} - Path: {request.url.path}")
    
    return JSONResponse(
        status_code=500,
        content={
            "error": "Error interno del servidor",
            "detail": str(exc) if os.environ.get("ENVIRONMENT") == "development" else "Contacte al administrador",
            "path": str(request.url.path)
        }
    )

# Event handlers
@app.on_event("startup")
async def startup_event():
    """Evento al iniciar la aplicación"""
    logger.info("API Gateway iniciándose...")
    logger.info(f"Servicios configurados: {list(SERVICES.keys())}")

@app.on_event("shutdown")
async def shutdown_event():
    """Evento al cerrar la aplicación"""
    logger.info("API Gateway cerrándose...")
    await client.aclose()

# Ruta de fallback para paths no encontrados
@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def fallback_handler(path: str, request: Request):
    """Manejar rutas no encontradas"""
    logger.warning(f"Ruta no encontrada: {request.method} {request.url.path}")
    
    raise HTTPException(
        status_code=404,
        detail=f"Ruta no encontrada: {request.url.path}"
    )

if __name__ == "__main__":
    import uvicorn
    
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", 8000))
    
    logger.info(f"Iniciando API Gateway en {host}:{port}")
    
    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        reload=True if os.environ.get("ENVIRONMENT") == "development" else False,
        log_config=None
    )