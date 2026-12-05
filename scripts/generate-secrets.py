"""Generador de secretos criptográficos para producción (Beta).

Uso:
    python scripts/generate-secrets.py
"""

from __future__ import annotations

import secrets


def main() -> None:
    vault_key = secrets.token_hex(32)
    primary_api_key = f"pp_live_{secrets.token_urlsafe(24)}"
    secondary_api_key = f"pp_live_{secrets.token_urlsafe(24)}"

    print("# Copia estas variables en .env.prod o en tu panel (Railway / Render / Vercel)")
    print(f"PP_VAULT_ENCRYPTION_KEY={vault_key}")
    print(f"PP_API_KEYS={primary_api_key},{secondary_api_key}")
    print(f"PRIVACY_PROXY_API_KEY={primary_api_key}")


if __name__ == "__main__":
    main()

