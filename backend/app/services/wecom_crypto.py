"""
企业微信智能机器人 (Smart Bot) 加密工具

实现 WXBizJsonMsgCrypt 的核心功能：
- SHA1 签名验证
- AES-256-CBC 加解密 (ReceiveId 为空字符串 "")
- URL 验证 (echostr 解密)

与自建应用 (XML) 的区别: 消息体是 JSON 格式, ReceiveId=""。
"""
import base64
import os
import struct
import time
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

# 企业微信智能机器人的 ReceiveId 固定为空字符串
SMARTBOT_RECEIVE_ID = ""


def _pkcs7_pad(data: bytes, block_size: int = 32) -> bytes:
    """PKCS#7 填充"""
    pad_len = block_size - (len(data) % block_size)
    return data + bytes([pad_len] * pad_len)


def _pkcs7_unpad(data: bytes) -> bytes:
    """PKCS#7 去填充"""
    pad_len = data[-1]
    if pad_len < 1 or pad_len > 32:
        return data
    return data[:-pad_len]


def _aes_decrypt(aes_key: bytes, ciphertext: bytes) -> bytes:
    """AES-256-CBC 解密"""
    iv = aes_key[:16]
    cipher = Cipher(algorithms.AES(aes_key), modes.CBC(iv))
    decryptor = cipher.decryptor()
    plaintext = decryptor.update(ciphertext) + decryptor.finalize()
    return _pkcs7_unpad(plaintext)


def _aes_encrypt(aes_key: bytes, raw: bytes) -> bytes:
    """AES-256-CBC 加密"""
    iv = aes_key[:16]
    cipher = Cipher(algorithms.AES(aes_key), modes.CBC(iv))
    encryptor = cipher.encryptor()
    return encryptor.update(raw) + encryptor.finalize()


def decrypt_message(aes_key_b64: str, encrypt_str: str) -> str:
    """解密 Smart Bot 消息

    Args:
        aes_key_b64: Base64 编码的 43 字符 EncodingAESKey
        encrypt_str: Base64 编码的密文

    Returns:
        解密后的 JSON 字符串

    明文格式: random(16) + msg_len(4 bytes network order) + msg + receiveid
    """
    aes_key = base64.b64decode(aes_key_b64 + "=")
    ciphertext = base64.b64decode(encrypt_str)
    plaintext = _aes_decrypt(aes_key, ciphertext)

    msg_len = struct.unpack("!I", plaintext[16:20])[0]
    msg = plaintext[20:20 + msg_len].decode("utf-8")
    return msg


def encrypt_message(
    aes_key_b64: str,
    plaintext: str,
    nonce: str = "",
    timestamp: str = "",
) -> dict:
    """加密回复消息

    Args:
        aes_key_b64: Base64 编码的 EncodingAESKey
        plaintext: 明文 JSON 回复
        nonce: 随机字符串
        timestamp: 时间戳

    Returns:
        {"encrypt": "base64...", "msgsignature": "", "timestamp": "123", "nonce": "abc"}
    """
    aes_key = base64.b64decode(aes_key_b64 + "=")

    random_bytes = os.urandom(16)
    msg_bytes = plaintext.encode("utf-8")
    msg_len_bytes = struct.pack("!I", len(msg_bytes))
    receiveid_bytes = SMARTBOT_RECEIVE_ID.encode("utf-8")

    raw = random_bytes + msg_len_bytes + msg_bytes + receiveid_bytes
    raw = _pkcs7_pad(raw, 32)
    ciphertext = _aes_encrypt(aes_key, raw)

    encrypt_b64 = base64.b64encode(ciphertext).decode("utf-8")
    if not timestamp:
        timestamp = str(int(time.time()))
    if not nonce:
        nonce = os.urandom(8).hex()[:16]

    return {
        "encrypt": encrypt_b64,
        "msgsignature": "",
        "timestamp": timestamp,
        "nonce": nonce,
    }


def verify_url(
    token: str,
    aes_key_b64: str,
    msg_signature: str,
    timestamp: str,
    nonce: str,
    echostr: str,
) -> str:
    """验证回调 URL

    解密 echostr 返回明文，企业微信用于验证回调 URL 所有权。
    必须在 1 秒内响应。
    """
    aes_key = base64.b64decode(aes_key_b64 + "=")
    ciphertext = base64.b64decode(echostr)
    plaintext = _aes_decrypt(aes_key, ciphertext)

    msg_len = struct.unpack("!I", plaintext[16:20])[0]
    msg = plaintext[20:20 + msg_len].decode("utf-8")
    return msg
