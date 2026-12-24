from fastapi import APIRouter
from fastapi import Depends
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import (
    AsyncSession,
)

from app.db.session.session import (
    get_db,
)
from app.schemas.auth.request import (
    RegisterRequest,
)
from app.schemas.auth.response import (
    UserResponse,
)
from app.services.auth.auth_service import (
    AuthService,
)
from app.schemas.auth.request import (
    LoginRequest,
)
from app.schemas.auth.response import (
    AuthResponse,
)
from app.schemas.auth.request import (
    RefreshRequest,
)
from app.schemas.auth.request import (
    LogoutRequest,
)
from app.schemas.auth.response import (
    MessageResponse,
)

from app.schemas.auth.request import (
    ForgotPasswordRequest,
    ResetPasswordRequest,
)
from app.services.auth.password_reset_service import (
    PasswordResetService,
)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=201,
)
async def register(
    request: RegisterRequest,
    session: AsyncSession = Depends(
        get_db
    ),
):
    service = AuthService(
        session
    )

    try:
        return await service.register(
            request
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )
    

@router.post(
    "/login",
    response_model=AuthResponse,
)
async def login(
    request: LoginRequest,
    session: AsyncSession = Depends(
        get_db
    ),
):
    service = AuthService(
        session
    )

    try:
        return await service.login(
            request
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=401,
            detail=str(exc),
        )
    
    
from fastapi.security import OAuth2PasswordRequestForm

@router.post("/login-swagger", response_model=AuthResponse)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    session: AsyncSession = Depends(get_db),
):
    service = AuthService(session)

    request = LoginRequest(
        email=form_data.username,
        password=form_data.password,
    )

    try:
        return await service.login(request)

    except ValueError as exc:
        raise HTTPException(
            status_code=401,
            detail=str(exc),
        )
    

@router.post(
    "/refresh",
    response_model=AuthResponse,
)
async def refresh(
    request: RefreshRequest,
    session: AsyncSession = Depends(
        get_db
    ),
):
    service = AuthService(
        session
    )

    try:
        return await service.refresh(
            request
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=401,
            detail=str(exc),
        )
    
    
@router.post(
    "/logout",
    response_model=MessageResponse,
)
async def logout(
    request: LogoutRequest,
    session: AsyncSession = Depends(
        get_db
    ),
):
    service = AuthService(
        session
    )

    try:
        await service.logout(
            request.refresh_token
        )

        return MessageResponse(
            message="Logged out"
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=401,
            detail=str(exc),
        )


@router.post(
    "/password/forgot",
    response_model=MessageResponse,
)
async def forgot_password(
    request: ForgotPasswordRequest,
    session: AsyncSession = Depends(
        get_db
    ),
):
    await PasswordResetService(
        session
    ).send_code(
        request.email
    )

    return MessageResponse(
        message="If the account exists, a code was sent"
    )


@router.post(
    "/password/reset",
    response_model=MessageResponse,
)
async def reset_password(
    request: ResetPasswordRequest,
    session: AsyncSession = Depends(
        get_db
    ),
):
    await PasswordResetService(
        session
    ).reset_password(
        request.email,
        request.code,
        request.new_password,
    )

    return MessageResponse(
        message="Password changed"
    )
