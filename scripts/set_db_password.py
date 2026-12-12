import re
import sys
from getpass import getpass
from pathlib import Path
from urllib.parse import quote


def main():
    env_path = Path(sys.argv[1])
    lines = env_path.read_text(encoding="utf-8").splitlines()
    for index, line in enumerate(lines):
        if not line.lstrip().startswith("DATABASE_URL="):
            continue

        key, value = line.split("=", 1)
        value = value.strip()
        quote_char = value[0] if value[:1] in ("'", '"') and value[-1:] == value[:1] else ""
        url = value[1:-1] if quote_char else value
        match = re.fullmatch(r"(postgresql\+psycopg://[^:/@]+:)CHANGE_ME(@.+)", url)
        if not match:
            raise SystemExit("DATABASE_URL does not contain the expected password placeholder.")

        password = getpass("PostgreSQL password (input hidden): ")
        if not password:
            raise SystemExit("Password cannot be empty.")

        encoded = quote(password, safe="")
        updated_url = match.group(1) + encoded + match.group(2)
        lines[index] = key + "=" + (quote_char + updated_url + quote_char if quote_char else updated_url)
        env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("PostgreSQL password saved to root .env.")
        return

    raise SystemExit("DATABASE_URL was not found in root .env.")


if __name__ == "__main__":
    main()
