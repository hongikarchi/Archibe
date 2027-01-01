"""Custom DRF throttle classes for ArchiTinder accounts app.

FULL-LOGIN-REDESIGN-1 (PR 1): GuestLoginThrottle limits guest-account creation
to 3 requests per minute per IP address (tighter than the codex baseline of
10/min, per user decision Q5).

AUTH-LOGIN-1: PasswordLoginThrottle + RegisterThrottle + LinkEmailThrottle
added for handle+password auth and OAuth email-linking endpoints.
"""

from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class GuestLoginThrottle(AnonRateThrottle):
    """3 guest-account creations per minute per IP.

    Codex used 10/min; user decision Q5 tightened to 3/min.
    Subclasses AnonRateThrottle because /auth/guest/ is AllowAny.
    scope is set so DEFAULT_THROTTLE_RATES can override if needed.
    """
    scope = 'guest_login'
    rate = '3/min'


class GuestPromoteThrottle(UserRateThrottle):
    """5 promote calls per minute per authenticated user.

    AnonRateThrottle is a no-op on IsAuthenticated endpoints (anon throttle
    skips authenticated callers), so UserRateThrottle is required here.
    Tighter than guest login because promote performs Google OAuth exchange.
    """
    scope = 'guest_promote'
    rate = '5/min'


class RegisterThrottle(AnonRateThrottle):
    """10 registrations per minute per IP.

    AllowAny endpoint — AnonRateThrottle keys on IP.
    Prevents bulk account creation / handle squatting.
    """
    scope = 'register'
    rate = '10/min'


class PasswordLoginThrottle(AnonRateThrottle):
    """10 password-login attempts per minute per IP — brute-force guard.

    AllowAny endpoint, so AnonRateThrottle (keyed on IP) is correct.
    UserRateThrottle would be a no-op before authentication succeeds.
    """
    scope = 'password_login'
    rate = '10/min'


class LinkEmailThrottle(UserRateThrottle):
    """5 link-email calls per minute per authenticated user.

    IsAuthenticated endpoint — must be UserRateThrottle; AnonRateThrottle
    is a no-op on authenticated endpoints (skips authenticated callers).
    Performs a Google OAuth exchange, so tight rate is appropriate.
    """
    scope = 'link_email'
    rate = '5/min'


class SetPasswordThrottle(UserRateThrottle):
    """5 set/change-password calls per minute per authenticated user.

    IsAuthenticated endpoint — UserRateThrottle keys on authenticated user,
    correct here (AnonRateThrottle is a no-op on authenticated endpoints).
    Tight rate because each call performs a current_password check —
    an unbounded rate allows brute-force against a stolen access token.
    """
    scope = 'set_password'
    rate = '5/min'


class AvatarUploadThrottle(UserRateThrottle):
    """10 avatar uploads per minute per authenticated user.

    IsAuthenticated endpoint — UserRateThrottle keys on authenticated user.
    Tight rate because each call invokes Pillow decode + R2/disk write.
    """
    scope = 'avatar_upload'
    rate = '10/min'


class CheckHandleThrottle(AnonRateThrottle):
    """20 check-handle lookups per minute per IP.

    LOGIN-ONBOARD-1: GET /auth/check-handle/ exposes username enumeration
    (caller can probe arbitrary IDs and learn which are taken). Tight
    anonymous throttle limits the enumeration surface without blocking
    legitimate real-time duplicate checks during signup.

    AnonRateThrottle keys on IP — correct here since the endpoint is
    AllowAny (unauthenticated callers probe during signup before they have
    a JWT).
    """
    scope = 'check_handle'
    rate = '20/min'


class GoogleLoginThrottle(AnonRateThrottle):
    """30 Google sign-ins per minute per IP.

    Many people can share one address (an office, a phone network), so the social
    sign-ins are looser than PasswordLoginThrottle. One scope per provider.
    """
    scope = 'google_login'
    rate = '30/min'


class KakaoLoginThrottle(AnonRateThrottle):
    """30 Kakao sign-ins per minute per IP (see GoogleLoginThrottle)."""
    scope = 'kakao_login'
    rate = '30/min'


class NaverLoginThrottle(AnonRateThrottle):
    """30 Naver sign-ins per minute per IP (see GoogleLoginThrottle)."""
    scope = 'naver_login'
    rate = '30/min'


class TokenRefreshThrottle(AnonRateThrottle):
    """120 token refreshes per minute per IP.

    An open app refreshes about once an hour (access token lifetime). The
    frontend keeps the person signed in on a 429 (api/core.ts).
    """
    scope = 'token_refresh'
    rate = '120/min'


class ProfileViewThrottle(AnonRateThrottle):
    """60 profile reads per minute per IP for callers without an account.

    GET /users/<id>/ is AllowAny (business-card QR page); this bounds walking the
    ids. Signed-in callers are not counted (AnonRateThrottle skips them).
    """
    scope = 'profile_view'
    rate = '60/min'


class AccountDeleteThrottle(UserRateThrottle):
    """5 account-deletion requests per hour per user.

    Each call may check the current password, so this also bounds guessing it with
    a stolen access token.
    """
    scope = 'account_delete'
    rate = '5/hour'
