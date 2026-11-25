"""Make the admin password hash: python scripts/set_admin_password.py

The script asks for the password twice and prints its bcrypt hash (ФТ-22).
Put the printed line into .env on the server and restart the bot.
The password itself is not saved anywhere.
"""

import getpass
import sys

import bcrypt


def main() -> None:
    password = getpass.getpass("Новый пароль администратора: ")
    if password == "":
        print("Пароль не может быть пустым")
        sys.exit(1)

    repeat = getpass.getpass("Повторите пароль: ")
    if repeat != password:
        print("Пароли не совпадают")
        sys.exit(1)

    password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    print()
    print("Добавьте эту строку в .env и перезапустите бота:")
    # Single quotes: python-dotenv then leaves the "$" signs in the hash as they are.
    print(f"ADMIN_PASSWORD_HASH='{password_hash.decode('utf-8')}'")


if __name__ == "__main__":
    main()
