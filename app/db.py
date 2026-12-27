import os
from dotenv import load_dotenv
from sqlalchemy import (
    Column,
    ForeignKey,
    Integer,
    Float,
    String,
    Boolean,
    JSON,
    create_engine,
)
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()
url = os.environ["DATABASE_URL"]
if url.startswith(("postgres://", "postgresql://")):
    url = "postgresql+psycopg://" + url.split("://", 1)[1]
engine = create_engine(url, pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)
Base = declarative_base()


def database():
    with Session() as session:
        yield session


class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True)
    email = Column(String, unique=True)
    password_hash = Column(String)
    city = Column(String, nullable=False)
    address = Column(String, nullable=False)
    lat = Column(Float)
    lng = Column(Float)
    diet = Column(String, nullable=False)
    allergens = Column(JSON, nullable=False)
    budget = Column(Integer, nullable=False)


class Restaurant(Base):
    __tablename__ = "restaurants"
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    city = Column(String, index=True, nullable=False)
    cuisine = Column(String, nullable=False)
    description = Column(String, nullable=False)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    rating = Column(Float, nullable=False)
    open_hours = Column(String, nullable=False)
    is_open = Column(Boolean, nullable=False)
    price_band = Column(Integer, nullable=False)


class Dish(Base):
    __tablename__ = "dishes"
    id = Column(String, primary_key=True)
    restaurant_id = Column(
        String, ForeignKey("restaurants.id"), index=True, nullable=False
    )
    name = Column(String, nullable=False)
    veg_type = Column(String, nullable=False)
    jain_friendly = Column(Boolean, nullable=False)
    spice_level = Column(Integer, nullable=False)
    allergens = Column(JSON, nullable=False)
    price = Column(Integer, nullable=False)
    prep_minutes = Column(Integer, nullable=False)
    rating = Column(Float, nullable=False)


class Cart(Base):
    __tablename__ = "carts"
    user_id = Column(String, ForeignKey("users.id"), primary_key=True)
    items = Column(JSON, nullable=False)
    confirmation = Column(String, unique=True)
    expires = Column(Integer)
    snapshot = Column(JSON)
    challenge = Column(String)
    invite_digest = Column(String(64), unique=True, index=True)
    invite_until = Column(Integer)


class Order(Base):
    __tablename__ = "orders"
    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    receipt = Column(JSON, nullable=False)
    placed = Column(Integer, nullable=False)
    cancelled = Column(Boolean, nullable=False)
