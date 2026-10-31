from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str
    captcha_id: str = Field(min_length=1, max_length=100)
    captcha_answer: str = Field(min_length=1, max_length=10)


class ChangePasswordRequest(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)
    captcha_id: str = Field(min_length=1, max_length=100)
    captcha_answer: str = Field(min_length=1, max_length=10)


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = 'bearer'


class UserMe(BaseModel):
    id: int
    username: str
    name: str
    role: str
    permissions: list[str]
