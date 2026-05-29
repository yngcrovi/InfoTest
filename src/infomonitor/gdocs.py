"""Создание Google-документа из выпуска.

Два режима авторизации (определяются по содержимому JSON в creds_path):
  • service_account  — годится ТОЛЬКО для Google Workspace + Shared Drive
                       (у обычного SA нет своей квоты Drive → ошибка storageQuota).
  • oauth user token — документ создаётся в ЛИЧНОМ Drive пользователя (его квота).
                       Получается один раз через authorize() (см. ниже).

Загружает HTML в Drive с конвертацией в Google Doc (таблицы сохраняются),
открывает по ссылке и возвращает webViewLink.

Зависимости: google-api-python-client google-auth google-auth-oauthlib
"""
from __future__ import annotations

import io
import json

SCOPES = ["https://www.googleapis.com/auth/drive.file"]


def authorize(client_secret_path: str, token_path: str) -> None:
    """РАЗОВАЯ интерактивная авторизация (запускать на машине с браузером).
    Открывает localhost-флоу, сохраняет refresh-token в token_path.
    Дальше runtime работает без браузера (только обновляет токен).
    """
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(client_secret_path, SCOPES)
    creds = flow.run_local_server(port=0, open_browser=False)
    with open(token_path, "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    print(f"Токен сохранён: {token_path}")


def _build_credentials(creds_path: str):
    """Строит креды из SA-ключа или из OAuth-токена (по содержимому файла)."""
    with open(creds_path, encoding="utf-8") as f:
        data = json.load(f)

    if data.get("type") == "service_account":
        from google.oauth2 import service_account

        return service_account.Credentials.from_service_account_file(
            creds_path, scopes=["https://www.googleapis.com/auth/drive"]
        )

    # иначе — OAuth user token (refresh token), обновляем без браузера
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = Credentials.from_authorized_user_file(creds_path, SCOPES)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        with open(creds_path, "w", encoding="utf-8") as f:
            f.write(creds.to_json())
    return creds


FOLDER_MIME = "application/vnd.google-apps.folder"


def _ensure_folder(drive, name: str, parent_id: str = "") -> str:
    """Find-or-create папки по имени в указанном родителе. Возвращает её id.
    При scope drive.file видит только им же созданные папки — поэтому
    идемпотентно между запусками (повторно созданные не плодятся)."""
    safe = name.replace("'", "\\'")
    q = (f"name = '{safe}' and mimeType = '{FOLDER_MIME}' and trashed = false")
    if parent_id:
        q += f" and '{parent_id}' in parents"
    res = drive.files().list(
        q=q, spaces="drive", fields="files(id, name)", pageSize=1
    ).execute()
    items = res.get("files", [])
    if items:
        return items[0]["id"]
    meta = {"name": name, "mimeType": FOLDER_MIME}
    if parent_id:
        meta["parents"] = [parent_id]
    folder = drive.files().create(body=meta, fields="id").execute()
    return folder["id"]


def _ensure_path(drive, names: list[str]) -> str:
    """Создаёт цепочку папок Инфоповоды/GEO/Месяц. Возвращает id последней."""
    parent = ""
    for name in names:
        parent = _ensure_folder(drive, name, parent)
    return parent


def create_sheet(
    creds_path: str,
    title: str,
    tabs: list,
    folder_path: list | None = None,
    share_anyone: bool = True,
) -> str:
    """Создаёт Google-таблицу с вкладками tabs=[(имя, строки)],
    кладёт её в дерево папок folder_path и открывает по ссылке.
    Возвращает ссылку (spreadsheetUrl)."""
    from googleapiclient.discovery import build

    creds = _build_credentials(creds_path)
    sheets = build("sheets", "v4", credentials=creds, cache_discovery=False)
    drive = build("drive", "v3", credentials=creds, cache_discovery=False)

    # 1) создаём таблицу с нужными вкладками
    body = {
        "properties": {"title": title},
        "sheets": [{"properties": {"title": name[:90]}} for name, _ in tabs],
    }
    ss = sheets.spreadsheets().create(
        body=body, fields="spreadsheetId,spreadsheetUrl"
    ).execute()
    sid = ss["spreadsheetId"]

    # 2) заполняем значения по вкладкам
    data = [{"range": f"'{name[:90]}'!A1", "values": rows} for name, rows in tabs]
    sheets.spreadsheets().values().batchUpdate(
        spreadsheetId=sid,
        body={"valueInputOption": "RAW", "data": data},
    ).execute()

    # 3) перекладываем в папку Инфоповоды/GEO/Месяц
    if folder_path:
        try:
            folder_id = _ensure_path(drive, folder_path)
            # идемпотентность: прежнюю версию за ту же дату (то же имя) — в корзину,
            # чтобы повторный прогон не плодил дубли
            safe_title = title.replace("'", "\\'")
            dup_q = (f"name = '{safe_title}' and '{folder_id}' in parents "
                     f"and trashed = false")
            for old in drive.files().list(
                q=dup_q, fields="files(id)"
            ).execute().get("files", []):
                if old["id"] != sid:
                    drive.files().update(fileId=old["id"], body={"trashed": True}).execute()
            # переносим новую таблицу в папку
            prev = drive.files().get(fileId=sid, fields="parents").execute()
            drive.files().update(
                fileId=sid, addParents=folder_id,
                removeParents=",".join(prev.get("parents", [])),
                fields="id, parents",
            ).execute()
        except Exception:  # noqa: BLE001 — папки не критичны, таблица уже есть
            pass

    # 4) доступ по ссылке (чтобы тимлид открыл без логина в твой аккаунт)
    if share_anyone:
        try:
            drive.permissions().create(
                fileId=sid, body={"type": "anyone", "role": "reader"}
            ).execute()
        except Exception:  # noqa: BLE001
            pass

    return ss.get("spreadsheetUrl", f"https://docs.google.com/spreadsheets/d/{sid}/edit")
