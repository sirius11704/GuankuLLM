from datetime import datetime, timedelta
from jose import jwt
from app.core import security

# Test params
SECRET_KEY = security.SECRET_KEY
ALGORITHM = security.ALGORITHM
ACCESS_TOKEN_EXPIRE_MINUTES = security.ACCESS_TOKEN_EXPIRE_MINUTES

print(f"Config: Expire Minutes = {ACCESS_TOKEN_EXPIRE_MINUTES}")
print(f"Current UTC: {datetime.utcnow()}")

# Generate Token
expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
to_encode = {"sub": "test_user", "exp": expire}
token = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

print(f"Generated Token: {token}")

# Decode Token
try:
    payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    print(f"Decoded Payload: {payload}")
    print("Token validation SUCCESS")
except Exception as e:
    print(f"Token validation FAILED: {e}")

# Test Expired Token
expire_old = datetime.utcnow() - timedelta(minutes=1)
to_encode_old = {"sub": "test_user_old", "exp": expire_old}
token_old = jwt.encode(to_encode_old, SECRET_KEY, algorithm=ALGORITHM)
print(f"Generated Old Token: {token_old}")

try:
    payload = jwt.decode(token_old, SECRET_KEY, algorithms=[ALGORITHM])
    print(f"Decoded Old Payload: {payload}")
except Exception as e:
    print(f"Expected failure for old token: {e}")
