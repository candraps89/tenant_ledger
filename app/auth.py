from hashlib import sha256

from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer

from .database import database
from .repositories import accounts


def digest(key):
    # Hash the randomly generated API key so the database need only store its digest.
    return sha256(key.encode()).hexdigest()


def current_user(token=Depends(HTTPBearer()), db=Depends(database)):
    # Resolve identity, firm and permissions from the active key on each request.
    user = accounts.active_user(db, digest(token.credentials))
    # Give unknown and deactivated keys the same response.
    if not user:
        raise HTTPException(401, "Invalid API key")
    return dict(user)


def writer(user=Depends(current_user)):
    # Both advisors and admins can read financial data and record movements. Support can
    # only look up references and its own identity.
    if user["role"] == "support":
        raise HTTPException(403, "Financial access restricted")
    return user


def admin(user=Depends(current_user)):
    # Only admins may reverse entries or inspect the firm's audit history.
    if user["role"] != "admin":
        raise HTTPException(403, "Admin required")
    return user
