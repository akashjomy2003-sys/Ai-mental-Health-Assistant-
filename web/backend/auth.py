"""
Auth — JWT Authentication + bcrypt Password Hashing

Endpoints:
  POST /api/auth/register  → Create user (patient or clinician)
  POST /api/auth/login     → Returns JWT token
  GET  /api/auth/me        → Current user info (requires token)
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session as DBSession

from database import get_db, User

logger = logging.getLogger(__name__)

# ═══ Config ══════════════════════════════════════════════════════════════

JWT_SECRET = "miro-secret-key-change-in-production-2024"
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 24

security = HTTPBearer(auto_error=False)
router = APIRouter(prefix="/api/auth", tags=["auth"])


# ═══ Schemas ═════════════════════════════════════════════════════════════

class RegisterRequest(BaseModel):
    username: str
    email: str
    password: str
    role: str = "patient"  # "patient" or "clinician"
    full_name: str = ""

class LoginRequest(BaseModel):
    username: str
    password: str

class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    role: str
    full_name: str
    created_at: datetime

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# ═══ Password Utils ══════════════════════════════════════════════════════

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))


# ═══ JWT Utils ═══════════════════════════════════════════════════════════

def create_token(user_id: int, username: str, role: str) -> str:
    payload = {
        "sub": str(user_id),  # PyJWT v2 requires sub to be a string
        "username": username,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_HOURS),
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

def decode_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as e:
        logger.error(f"JWT Expired: {e}")
        return None
    except jwt.InvalidTokenError as e:
        logger.error(f"JWT InvalidToken: {e}")
        return None
    except Exception as e:
        logger.error(f"JWT decode unexpected error: {e}")
        return None


# ═══ Dependencies ════════════════════════════════════════════════════════

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: DBSession = Depends(get_db),
) -> User:
    """Dependency: extract and verify JWT token → return User."""
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    payload = decode_token(credentials.credentials)
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    return user

async def require_clinician(user: User = Depends(get_current_user)) -> User:
    """Dependency: require clinician role."""
    if user.role != "clinician":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Clinician access required")
    return user


# ═══ Routes ══════════════════════════════════════════════════════════════

@router.post("/register", response_model=TokenResponse)
async def register(req: RegisterRequest, db: DBSession = Depends(get_db)):
    """Register a new user."""
    # Validate role
    if req.role not in ("patient", "clinician"):
        raise HTTPException(400, "Role must be 'patient' or 'clinician'")

    # Check existing
    if db.query(User).filter(User.username == req.username).first():
        raise HTTPException(400, "Username already taken")
    if db.query(User).filter(User.email == req.email).first():
        raise HTTPException(400, "Email already registered")

    # Validate password
    if len(req.password) < 4:
        raise HTTPException(400, "Password must be at least 4 characters")

    # Create user
    user = User(
        username=req.username,
        email=req.email,
        password_hash=hash_password(req.password),
        role=req.role,
        full_name=req.full_name,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_token(user.id, user.username, user.role)
    logger.info(f"User registered: {user.username} ({user.role})")

    return TokenResponse(
        access_token=token,
        user=UserResponse(
            id=user.id, username=user.username, email=user.email,
            role=user.role, full_name=user.full_name, created_at=user.created_at,
        ),
    )


@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest, db: DBSession = Depends(get_db)):
    """Login with username + password."""
    user = db.query(User).filter(User.username == req.username).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(401, "Invalid username or password")

    token = create_token(user.id, user.username, user.role)
    logger.info(f"User logged in: {user.username}")

    return TokenResponse(
        access_token=token,
        user=UserResponse(
            id=user.id, username=user.username, email=user.email,
            role=user.role, full_name=user.full_name, created_at=user.created_at,
        ),
    )


@router.get("/me", response_model=UserResponse)
async def get_me(user: User = Depends(get_current_user)):
    """Get current authenticated user."""
    return UserResponse(
        id=user.id, username=user.username, email=user.email,
        role=user.role, full_name=user.full_name, created_at=user.created_at,
    )
