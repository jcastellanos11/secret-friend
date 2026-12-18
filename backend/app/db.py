import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, MetaData, create_engine

metadata = MetaData()


def database_engine():
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    url = os.getenv("DATABASE_URL") or URL.create(
        "postgresql+psycopg",
        username="postgres",
        password=os.environ["POSTGRES_PASSWORD"],
        host="127.0.0.1",
        port=5432,
        database="foundation",
    )
    return create_engine(url, hide_parameters=True)
