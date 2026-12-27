from secrets import token_hex
from pathlib import Path

with Path(".env").open("x", encoding="utf8") as f:
    f.write(
        f"JWT_SECRET={token_hex(32)}\nPOSTGRES_PASSWORD={token_hex(24)}\nDATABASE_URL=sqlite:///local.db\n"
    )
print("Created .env for local development and Compose")
