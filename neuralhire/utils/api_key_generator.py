"""
NeuralHire — API Key Generator
Generates API keys and one-time interview tokens.
"""
import secrets
import string


def generate_api_key() -> str:
    """
    Generates a unique live API key.
    Format: nh_live_<32 random lowercase alphanumeric chars>
    Example: nh_live_a8f3c291e74b0d56fa2e813c6b9d3f9a
    """
    alphabet = string.ascii_lowercase + string.digits
    random_part = "".join(secrets.choice(alphabet) for _ in range(32))
    return f"nh_live_{random_part}"


def generate_test_api_key() -> str:
    """Generates a test (staging) API key."""
    alphabet = string.ascii_lowercase + string.digits
    random_part = "".join(secrets.choice(alphabet) for _ in range(32))
    return f"nh_test_{random_part}"


def generate_interview_token() -> str:
    """
    One-time URL-safe token for the candidate interview portal link.
    43 chars, URL-safe base64 (no padding chars).
    """
    return secrets.token_urlsafe(32)


def generate_password_reset_token() -> str:
    """Secure token for password reset flows."""
    return secrets.token_urlsafe(32)
