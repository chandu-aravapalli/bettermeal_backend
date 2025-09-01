#!/usr/bin/env python3
"""
Combined encryption utilities for BetterMeal token encryption.
Includes both the EncryptionService class and key generation functionality.
"""

import os
import base64
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from typing import Optional
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class EncryptionService:
    """Service for encrypting and decrypting sensitive data"""
    
    def __init__(self):
        self._fernet = None
        self._initialize_encryption()
    
    def _initialize_encryption(self):
        """Initialize the encryption service with Fernet cipher"""
        try:
            secret_key = os.getenv("ENCRYPTION_SECRET_KEY")
            salt = os.getenv("ENCRYPTION_SALT", "bettermeal_salt_2024")
            
            if not secret_key:
                secret_key = Fernet.generate_key().decode()
                logger.warning(
                    "ENCRYPTION_SECRET_KEY not found in environment. "
                    "Generated new key. Please add this to your .env file: "
                    f"ENCRYPTION_SECRET_KEY={secret_key}"
                )
            
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=salt.encode(),
                iterations=100000,
            )
            
            key = base64.urlsafe_b64encode(kdf.derive(secret_key.encode()))
            self._fernet = Fernet(key)
            
            logger.info("Encryption service initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize encryption service: {e}")
            raise
    
    def encrypt(self, data: str) -> Optional[str]:
        """Encrypt a string"""
        try:
            if not data:
                return data
            encrypted = self._fernet.encrypt(data.encode())
            return base64.b64encode(encrypted).decode()
        except Exception as e:
            logger.error(f"Encryption failed: {e}")
            return None
    
    def decrypt(self, encrypted_data: str) -> Optional[str]:
        """Decrypt an encrypted string"""
        try:
            if not encrypted_data:
                return encrypted_data
            encrypted_bytes = base64.b64decode(encrypted_data.encode())
            decrypted = self._fernet.decrypt(encrypted_bytes)
            return decrypted.decode()
        except Exception as e:
            logger.error(f"Decryption failed: {e}")
            return None
    
    def encrypt_dict(self, data: dict, fields_to_encrypt: list) -> dict:
        """Encrypt specific fields in a dictionary"""
        encrypted_data = data.copy()
        for field in fields_to_encrypt:
            if field in encrypted_data and encrypted_data[field]:
                encrypted_value = self.encrypt(encrypted_data[field])
                if encrypted_value:
                    encrypted_data[field] = encrypted_value
        return encrypted_data
    
    def decrypt_dict(self, data: dict, fields_to_decrypt: list) -> dict:
        """Decrypt specific fields in a dictionary"""
        decrypted_data = data.copy()
        for field in fields_to_decrypt:
            if field in decrypted_data and decrypted_data[field]:
                decrypted_value = self.decrypt(decrypted_data[field])
                if decrypted_value:
                    decrypted_data[field] = decrypted_value
        return decrypted_data


def generate_encryption_key():
    """Generate a secure encryption key for BetterMeal token encryption"""
    key = Fernet.generate_key()
    
    print("=" * 60)
    print("BETTERMEAL ENCRYPTION KEY GENERATOR")
    print("=" * 60)
    print()
    print("Generated secure encryption key:")
    print(f"ENCRYPTION_SECRET_KEY={key.decode()}")
    print()
    print("Add this line to your .env file:")
    print(f"ENCRYPTION_SECRET_KEY={key.decode()}")
    print()
    print("IMPORTANT SECURITY NOTES:")
    print("- Keep this key secure and never commit it to version control")
    print("- Use different keys for development, staging, and production")
    print("- If you lose this key, all encrypted tokens will be unrecoverable")
    print("- Consider using a password manager to store this key securely")
    print()
    print("=" * 60)
    
    return key.decode()


# Global encryption service instance
encryption_service = EncryptionService()


if __name__ == "__main__":
    # When run directly, generate a new encryption key
    generate_encryption_key() 