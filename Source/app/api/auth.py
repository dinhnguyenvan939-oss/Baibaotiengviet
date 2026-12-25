import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.user import User, LoginSession

auth = APIRouter(prefix='/auth')


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)


def password_hash(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return salt + ':' + digest


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get('papertrail_session', '')
    session = db.get(LoginSession, token_hash(token)) if token else None
    if not session or session.expires_at.replace(tzinfo=timezone.utc) <= datetime.now(timezone.utc):
        raise HTTPException(401, 'Vui lòng đăng nhập')
    user = db.get(User, session.user_id)
    if not user:
        raise HTTPException(401, 'Vui lòng đăng nhập')
    return user


def start_session(user: User, request: Request, response: Response, db: Session):
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(token_hash=token_hash(token), user_id=user.id,
                        expires_at=datetime.now(timezone.utc) + timedelta(days=7)))
    db.commit()
    response.set_cookie('papertrail_session', token, httponly=True, secure=request.url.scheme == 'https',
                        samesite='lax', max_age=604800, path='/')
    return {'email': user.email, 'role': user.role}


@auth.post('/register', status_code=201)
def register(data: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    email = data.email.strip().lower()
    if '@' not in email or ' ' in email:
        raise HTTPException(422, 'Email không hợp lệ')
    user = User(email=email, password_hash=password_hash(data.password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Email đã được đăng ký')
    return start_session(user, request, response, db)


@auth.post('/login')
def login(data: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.strip().lower()))
    if not user or not hmac.compare_digest(user.password_hash, password_hash(data.password, user.password_hash.split(':')[0])):
        raise HTTPException(401, 'Email hoặc mật khẩu không đúng')
    return start_session(user, request, response, db)


@auth.get('/me')
def me(user: User = Depends(current_user)):
    return {'email': user.email, 'role': user.role}


@auth.post('/logout')
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get('papertrail_session', '')
    session = db.get(LoginSession, token_hash(token)) if token else None
    if session:
        db.delete(session)
        db.commit()
    response.delete_cookie('papertrail_session', path='/')
    return {'ok': True}
