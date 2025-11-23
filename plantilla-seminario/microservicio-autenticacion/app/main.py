from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from datetime import datetime
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()

class UserLogin(BaseModel):
    username: str
    password: str

@app.post("/login")
async def login(user_data: UserLogin):
    logger.info(f"Login attempt: {user_data.username}")
    
    # Credenciales hardcodeadas para prueba
    if user_data.username == "admin" and user_data.password == "admin123":
        return {
            "access_token": "fake_jwt_token_for_development",
            "token_type": "bearer",
            "user": {
                "id": 1,
                "username": "admin",
                "email": "admin@biblioteca.edu",
                "full_name": "Administrador",
                "role": "admin"
            }
        }
    elif user_data.username == "profesor1" and user_data.password == "prof123":
        return {
            "access_token": "fake_jwt_token_for_development",
            "token_type": "bearer", 
            "user": {
                "id": 2,
                "username": "profesor1",
                "email": "profesor1@universidad.edu",
                "full_name": "Juan Pérez",
                "role": "profesor"
            }
        }
    elif user_data.username == "estudiante1" and user_data.password == "est123":
        return {
            "access_token": "fake_jwt_token_for_development",
            "token_type": "bearer",
            "user": {
                "id": 3,
                "username": "estudiante1",
                "email": "estudiante1@universidad.edu",
                "full_name": "María García", 
                "role": "estudiante"
            }
        }
    else:
        raise HTTPException(status_code=401, detail="Credenciales incorrectas")

@app.get("/verify")
async def verify_token(token: str):
    # Simular verificación exitosa
    return {
        "valid": True,
        "user": {
            "id": 1,
            "username": "admin",
            "role": "admin"
        }
    }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "autenticacion", 
        "timestamp": datetime.now().isoformat()
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001, log_level="info")