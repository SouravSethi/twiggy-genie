from typing import Annotated
from pydantic import model_validator
import os
from time import time
from typing import Literal
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from app.db import database, User

secret = os.environ["JWT_SECRET"]
if len(secret) < 32:
    raise RuntimeError("Generate a random JWT_SECRET of at least 32 characters")
hasher = PasswordHasher()
dummy = hasher.hash(uuid4().hex)
bearer = HTTPBearer(auto_error=False)


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    city: Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]
    diet: Literal["veg", "nonveg", "eggetarian", "jain"]
    allergens: list[
        Literal["peanut", "tree_nut", "dairy", "egg", "gluten", "shellfish", "soy"]
    ] = Field(default_factory=list, max_length=32)
    budget: int = Field(default=500, gt=0, le=1000000, strict=True)
    address: str = Field(default="", max_length=300)
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)

    @model_validator(mode="after")
    def coordinates(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Supply both coordinates")
        return self

    @field_validator("allergens", mode="before")
    @classmethod
    def normalize(cls, values):
        if not isinstance(values, list) or any(not isinstance(x, str) for x in values):
            raise ValueError("Expected a list of allergens")
        aliases = {
            "peanuts": "peanut",
            "tree_nuts": "tree_nut",
            "milk": "dairy",
            "eggs": "egg",
            "soya": "soy",
        }
        names = [v.strip().lower().replace(" ", "_") for v in values]
        return sorted({aliases.get(v, v) for v in names})


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: SecretStr = Field(min_length=10, max_length=128)


class Signup(Credentials):
    profile: Profile


class Token(BaseModel):
    token: str


def issue(user):
    now = int(time())
    return Token(
        token=jwt.encode(
            dict(sub=user.id, iat=now, exp=now + 86400, iss="twiggy", aud="twiggy-api"),
            secret,
            algorithm="HS256",
        )
    )


def current_user(auth=Depends(bearer), db=Depends(database)):
    denied = HTTPException(
        401, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"}
    )
    if not auth:
        raise denied
    try:
        payload = jwt.decode(
            auth.credentials,
            secret,
            algorithms=["HS256"],
            issuer="twiggy",
            audience="twiggy-api",
            options={"require": ["sub", "exp", "iat"]},
        )
    except jwt.InvalidTokenError:
        raise denied
    user = db.get(User, payload["sub"])
    if not user:
        raise denied
    return user


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cuisine: str = ""
    q: str = ""
    veg: bool = False
    max_price: int = Field(1000000, ge=0)
    min_rating: float = Field(0, ge=0, le=5)
    max_eta: int = Field(100000, ge=0)
    min_spice: int = Field(1, ge=1, le=5)
    exclude: list[
        Literal["peanut", "tree_nut", "dairy", "egg", "gluten", "shellfish", "soy"]
    ] = Field(default_factory=list)


class Add(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dish_id: str
    quantity: int = Field(1, ge=1, le=100, strict=True)


class Changes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantities: dict[str, Annotated[int, Field(ge=0, le=100, strict=True)]] = Field(
        min_length=1, max_length=100
    )


class Confirm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation_id: str = Field(min_length=1)
    second_confirmation_id: str | None = None
