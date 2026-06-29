"""
Одноразовый скрипт: конвертирует login:pass.csv → accounts.csv.

Парсит старый формат (multiline cells) и создаёт чистый CSV
с колонками для hh.ru и Kuper CRM кредов.

Колонки hh_client_id, hh_client_secret, kuper_username, kuper_password
заполняются пустыми значениями — пользователь добавит вручную.
"""

import csv
import re
import sys


def parse_old_csv(path: str):
    """Парсит login:pass.csv → список dict(name, hh_login, hh_password)."""
    accounts = []
    with open(path, encoding="utf-8") as f:
        reader = csv.reader(f)
        for row in reader:
            if len(row) < 2:
                continue
            name_raw = row[0].strip()
            creds_raw = row[1].strip()

            # Убираем пометки типа "акаунт хх ..." из имени (оставляем только ФИО)
            name = re.split(r"\s+акк?\s*(?:аунт|аккаунт)?\s+хх\s+", name_raw, flags=re.IGNORECASE)[0]
            # Убираем "(команда ...)" для чистоты, но оставляем если хочется
            name = name.strip().rstrip(",").strip()

            login_match = re.search(r"login:\s*(.+)", creds_raw)
            pass_match = re.search(r"pass:\s*(.+)", creds_raw)

            if not login_match or not pass_match:
                print(f"WARN: не удалось распарсить креды для '{name_raw}'", file=sys.stderr)
                continue

            hh_login = login_match.group(1).strip()
            hh_password = pass_match.group(1).strip()

            accounts.append({
                "name": name,
                "hh_login": hh_login,
                "hh_password": hh_password,
            })
    return accounts


def write_new_csv(accounts, output_path: str):
    """Записывает accounts.csv с пустыми колонками для заполнения."""
    fieldnames = [
        "name",
        "hh_login",
        "hh_password",
        "hh_client_id",
        "hh_client_secret",
        "kuper_username",
        "kuper_password",
    ]
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for acc in accounts:
            writer.writerow({
                "name": acc["name"],
                "hh_login": acc["hh_login"],
                "hh_password": acc["hh_password"],
                "hh_client_id": "",
                "hh_client_secret": "",
                "kuper_username": "",
                "kuper_password": "",
            })


def main():
    old_path = "login:pass.csv"
    new_path = "accounts.csv"

    accounts = parse_old_csv(old_path)
    print(f"Распарсено {len(accounts)} аккаунтов из {old_path}")

    for i, acc in enumerate(accounts, 1):
        print(f"  {i}. {acc['name']} — {acc['hh_login']}")

    write_new_csv(accounts, new_path)
    print(f"\nСоздан {new_path}")
    print("Заполните колонки: hh_client_id, hh_client_secret, kuper_username, kuper_password")


if __name__ == "__main__":
    main()
