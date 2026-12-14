"""機密一律放 macOS 鑰匙圈（服務名 shorts-pilot）。這裡的函式不印出內容。"""
import keyring

SERVICE = "shorts-pilot"


def get(name):
    return keyring.get_password(SERVICE, name)


def put(name, value):
    keyring.set_password(SERVICE, name, value)


def has(name):
    return get(name) is not None
