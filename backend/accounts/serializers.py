from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.hashers import check_password
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist, ValidationError as DjangoValidationError
from django.utils.text import slugify
from rest_framework import serializers
from rest_framework.exceptions import APIException, AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenObtainSerializer
from urllib.parse import urlparse
from . import email_change, mfa, stored_credentials
from .initial_password import generate_temporary_password, validate_replacement
from .jwt_utils import is_participant_link_session
from .login_limits import password_attempt
from .models import (
    ApiKey, AppSettings, FeatureFlag, OAuthProvider, SocialAccount, TotpDevice,
    User, UserRole, VatRate, WebAuthnCredential, oauth_url_has_verifier,
)
from zev.models import Zev


class UserSerializer(serializers.ModelSerializer):
    # UUID primary key of the default community, or null. Exposed read-write
    # so the frontend can persist the community a user lands on.
    preferred_zev = serializers.PrimaryKeyRelatedField(
        queryset=Zev.objects.all(),
        required=False,
        allow_null=True,
    )

    def update(self, instance, validated_data):
        try:
            for field, value in validated_data.items():
                setattr(instance, field, value)
            instance.save(update_fields=validated_data)
            return instance
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                exc.message_dict if hasattr(exc, "error_dict") else {"detail": exc.messages}
            ) from exc

    def validate_role(self, value):
        request = self.context.get("request")
        if not request or not self.instance:
            return value

        if request.user.pk == self.instance.pk:
            if self.instance.role == UserRole.ADMIN and value != UserRole.ADMIN:
                raise serializers.ValidationError("Admin users cannot change their own role.")
            if not request.user.is_admin and value != self.instance.role:
                raise serializers.ValidationError("You cannot change your own role.")

        if not request.user.is_admin and value != self.instance.role:
            raise serializers.ValidationError("Only admins can change user roles.")

        return value

    def validate_must_change_password(self, value):
        if self.instance and self.instance.must_change_password and not value:
            raise serializers.ValidationError("Set a new password to finish password setup.")
        return value

    def validate_is_active(self, value):
        """An admin cannot deactivate their own account.

        Deactivating revokes every session (``UserDetailView.perform_update``),
        so doing it to yourself through the admin console would sign you out
        mid-edit with no way back in except another administrator. There is
        no equivalent "last active admin" case beyond this one: reaching zero
        active admins any other way requires an *inactive* admin to act, which
        cannot happen.
        """
        request = self.context.get("request")
        if request and self.instance and not value and request.user.pk == self.instance.pk:
            raise serializers.ValidationError("You cannot deactivate your own account.")
        return value

    def validate_preferred_zev(self, value):
        """A default community must be one the account relates to.

        Managed, viewed or participated (current or past) — every community the
        switcher can list. Admins may set any community.
        """
        user = self.instance
        if value is None or user is None:
            return value
        from zev import access

        # Any community the account relates to may be its default (#761): the
        # community switcher lists managed, viewed and participated ones alike.
        if access.can_view(user, value) or value.pk in access.participant_zev_ids(user, include_ended=True):
            return value
        raise serializers.ValidationError(
            "You can only set a community you belong to as the default."
        )

    def validate_email(self, value):
        if value and email_change.address_in_use(value, excluding=self.instance):
            raise serializers.ValidationError(email_change.ADDRESS_IN_USE_MESSAGE)
        return value

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "first_name", "last_name",
            "role", "must_change_password", "is_active", "date_joined",
            "preferred_zev",
        ]
        read_only_fields = ["id", "date_joined"]


class SelfUserSerializer(UserSerializer):
    """What ``PATCH /auth/me/`` may change: first name, last name and default
    community.

    The rest of the account is not the person's to edit here — the email is the
    sign-in identifier and has its own verified flow, ``must_change_password``
    can only be cleared by a password change, and role/``is_active`` are an
    admin's. A payload that tries to *change* one of them is rejected with a 400
    naming it (silently ignoring it would hide an attempted privilege change);
    one that merely repeats the current value is accepted and ignored, so a
    client that sends the whole object back keeps working.
    """

    PROTECTED_FIELDS = ("username", "email", "role", "must_change_password", "is_active")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        errors = {}
        for name in self.PROTECTED_FIELDS:
            if name in self.initial_data and not self._same(self.initial_data[name], getattr(self.instance, name)):
                errors[name] = ["This cannot be changed here."]
        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    @staticmethod
    def _same(submitted, current) -> bool:
        return str(submitted).strip().lower() == str(current).strip().lower()

    class Meta(UserSerializer.Meta):
        read_only_fields = [
            name for name in UserSerializer.Meta.fields if name not in ("first_name", "last_name", "preferred_zev")
        ]


class AdminUserSerializer(UserSerializer):
    """The admin accounts list: the account plus where it belongs and which
    second factors it has.

    Kept apart from ``UserSerializer`` so ``/auth/me`` and impersonation, which
    reuse that one, do not pay for (or leak) the extra relations. Every added
    field is read-only and derived from prefetched data — see
    ``UserListCreateView.get_queryset`` — so the list stays a fixed number of
    queries however many accounts there are.
    """

    memberships = serializers.SerializerMethodField()
    mfa_methods = serializers.SerializerMethodField()
    mfa_compliance = serializers.SerializerMethodField()

    def get_memberships(self, user):
        """One entry per community the account relates to — its grant there and
        its participant rows — built from the stored relationships (#761), the
        same shape ``/auth/me`` returns (``zev.access.build_memberships``)."""
        from zev.access import build_memberships, role_holdings_by_account, team_grants_by_account

        # Avoid per-account grant and role queries.
        roles = self.context.get("_role_holdings")
        if roles is None:
            roles = self.context["_role_holdings"] = role_holdings_by_account()
        if "_team_grants" not in self.context:
            self.context["_team_grants"] = team_grants_by_account()
        grants = [*user.active_zev_grants, *self.context["_team_grants"].get(user.pk, ())]
        return build_memberships(grants, user.participations.all(), roles=roles.get(user.pk, ()))

    def get_mfa_methods(self, user):
        methods = []
        try:
            device = user.totp_device
        except ObjectDoesNotExist:
            device = None
        if device is not None and device.confirmed_at is not None:
            methods.append("totp")
        if user.webauthn_credentials.all():
            methods.append("passkey")
        return methods

    def get_mfa_compliance(self, user):
        """Where this account stands against ``AppSettings.mfa_required``,
        or ``None`` when the policy is off.

        ``AppSettings`` is loaded once per request (cached on ``self``, the one
        child serializer instance a ``many=True`` list reuses for every row —
        see ``test_query_count_does_not_grow_with_the_number_of_accounts``), not
        once per account.
        """
        if not hasattr(self, "_app_settings"):
            self._app_settings = AppSettings.load()
        return mfa.compliance_status(user, app_settings=self._app_settings, has_factor=bool(self.get_mfa_methods(user)))

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ["memberships", "mfa_methods", "mfa_compliance", "last_login"]
        # This serializer is list-only (UserListCreateView.get_serializer_class
        # never returns it for a write); read_only here is belt-and-braces.
        read_only_fields = UserSerializer.Meta.read_only_fields + ["last_login"]


class PasswordField(serializers.CharField):
    """Accept strings exactly as supplied, including leading and trailing spaces."""

    def __init__(self, **kwargs):
        super().__init__(write_only=True, trim_whitespace=False, style={"input_type": "password"}, **kwargs)

    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class UserCreateSerializer(serializers.ModelSerializer):
    """Admin: create an account (``POST /auth/users/``).

    ``password``/``password2`` are optional. The admin console's "New account"
    action never sends one: leaving both out makes ``create()`` generate a
    random temporary password, returned exactly once in the response
    (``UserListCreateView.create`` reads ``generated_password`` off this
    serializer) — mirroring how a passkey's recovery codes or a fresh API key
    are shown once and never stored in the clear. A caller that does supply a
    password (existing API consumers) keeps working unchanged. Either way the
    account is created with ``must_change_password=True``: nobody but the
    account holder should keep a password an admin picked or generated.
    """

    password = PasswordField(required=False)
    password2 = PasswordField(required=False)

    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "last_name", "password", "password2", "role"]

    def validate_email(self, value):
        if value and email_change.address_in_use(value):
            raise serializers.ValidationError(email_change.ADDRESS_IN_USE_MESSAGE)
        return value

    def validate(self, attrs):
        password = attrs.pop("password", None)
        password2 = attrs.pop("password2", None)
        if password or password2:
            if password != password2:
                raise serializers.ValidationError({"password": ["Passwords do not match."]})
            try:
                validate_password(password, user=User(**attrs))
            except DjangoValidationError as exc:
                raise serializers.ValidationError({"password": exc.messages}, code=exc.error_list[0].code) from None
            self.generated_password = None
        else:
            password = generate_temporary_password(**attrs)
            self.generated_password = password
        attrs["password"] = password
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(must_change_password=True, **validated_data)


class ChangePasswordSerializer(serializers.Serializer):
    old_password = PasswordField()
    new_password = PasswordField()

    def validate_old_password(self, value):
        user = self.context["request"].user
        # The caller holds the user lock. Do not upgrade the hash (and
        # invalidate reset links) on a rejected replacement.
        if not check_password(value, user.password):
            raise serializers.ValidationError("Old password is incorrect.")
        return value

    def save(self, **kwargs):
        user = self.context["request"].user
        password = self.validated_data["new_password"]
        # Report reuse first, including for older passwords that fail today's policy.
        validate_replacement(password, user, initial_only=True)
        try:
            validate_password(password, user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"new_password": exc.messages}) from exc
        user.set_password(password)
        user.password_from_participant_link = is_participant_link_session(self.context["request"].auth)
        user.must_change_password = False
        user.save(update_fields=["password", "password_from_participant_link", "must_change_password"])
        return user


class CustomTokenObtainPairSerializer(TokenObtainSerializer):
    """Validate credentials. The historical name preserves the OpenAPI component."""

    email = serializers.EmailField(required=False, allow_blank=True, write_only=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.attempted_identifier = None
        self.password_throttled = False
        # Accept email alone while retaining username sign-in.
        self.fields["password"] = PasswordField()
        self.fields[self.username_field].required = False
        self.fields[self.username_field].allow_blank = True

    def _invalid_credentials(self):
        return AuthenticationFailed({
            "code": "invalid_credentials",
            "detail": self.error_messages["no_active_account"],
        })

    def validate(self, attrs):
        email = (attrs.get("email") or "").strip()
        username = (attrs.get(self.username_field) or "").strip()
        self.attempted_identifier = email or username

        if not email and not username:
            self.fail("no_active_account")

        lookup = {"email__iexact": email} if email else {self.username_field: username}
        matches = list(User.objects.filter(**lookup).only("username", "session_version")[:2])
        account = matches[0] if len(matches) == 1 else None
        with password_attempt(account, email=email, username=username) as admitted:
            if account is None or not admitted:
                # Equal password work for a miss and a private cross-alias delay.
                self.password_throttled = not admitted
                User().set_password(attrs["password"])
                raise self._invalid_credentials()
            attrs[self.username_field] = account.username
            try:
                result = super().validate(attrs)
            except AuthenticationFailed as exc:
                if exc.get_codes() != "no_active_account":
                    raise
                raise self._invalid_credentials() from exc
            # Authentication rereads the username. Reject reassignment or
            # session revocation since we reserved this account's budget.
            if self.user.pk != account.pk or self.user.session_version != account.session_version:
                raise self._invalid_credentials()
            return result


class PublicAppSettingsSerializer(serializers.ModelSerializer):
    """Date formats for any signed-in account; the MFA policy is admin-only."""

    class Meta:
        model = AppSettings
        fields = [
            "date_format_short",
            "date_format_long",
            "date_time_format",
            "updated_at",
        ]
        read_only_fields = fields


class AppSettingsSerializer(serializers.ModelSerializer):
    """Admin read and write serializer for the global settings."""

    # What an empty ``analytics_min_participants_for_aggregate`` resolves to, and the lowest value
    # it may take, so the form can show both without knowing the environment.
    analytics_min_participants_default = serializers.SerializerMethodField()
    analytics_min_participants_floor = serializers.SerializerMethodField()

    class Meta:
        model = AppSettings
        fields = [
            "date_format_short",
            "date_format_long",
            "date_time_format",
            "mfa_required",
            "mfa_grace_period_days",
            "analytics_min_participants_for_aggregate",
            "analytics_min_participants_default",
            "analytics_min_participants_floor",
            "map_tile_url",
            "map_tile_attribution",
            *AppSettings.PRIVACY_NOTICE_FIELDS.values(),
            "updated_at",
        ]
        read_only_fields = ["updated_at"]

    def get_analytics_min_participants_default(self, obj) -> int:
        from analytics.policy import platform_default

        return platform_default()

    def get_analytics_min_participants_floor(self, obj) -> int:
        from analytics.policy import AGGREGATE_FLOOR

        return AGGREGATE_FLOOR

    def validate(self, attrs):
        if "map_tile_url" in attrs or "map_tile_attribution" in attrs:
            try:
                AppSettings.validate_map_tiles(
                    attrs.get("map_tile_url", getattr(self.instance, "map_tile_url", "")),
                    attrs.get("map_tile_attribution", getattr(self.instance, "map_tile_attribution", "")),
                )
            except DjangoValidationError as exc:
                raise serializers.ValidationError(exc.message_dict) from exc
        return attrs

    def validate_mfa_required(self, value):
        # The model's clean() is not run by a DRF serializer; share its rules
        # so an API write cannot save a policy the instance cannot honour.
        try:
            return AppSettings.validate_mfa_required(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc


class FeatureFlagSerializer(serializers.ModelSerializer):
    controlled_by_env = serializers.BooleanField(read_only=True)

    class Meta:
        model = FeatureFlag
        fields = ["id", "name", "description", "enabled", "follows_default", "controlled_by_env", "updated_at"]
        read_only_fields = ["id", "name", "description", "follows_default", "controlled_by_env", "updated_at"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # The flag reads as what it currently resolves to: its default until an admin chooses,
        # and the environment variable's value wherever one is set.
        data["enabled"] = instance.effective_enabled
        return data


class TotpDeviceSerializer(serializers.ModelSerializer):
    """Never exposes ``secret`` or ``secret_encrypted`` — the secret is
    returned separately, once, only from the enrolment-begin endpoint."""

    class Meta:
        model = TotpDevice
        fields = ["id", "confirmed_at", "created_at"]
        read_only_fields = fields


class WebAuthnCredentialSerializer(serializers.ModelSerializer):
    """A passkey as the account page lists it. ``credential_id`` and
    ``public_key`` are never exposed; only ``name`` is writable."""

    class Meta:
        model = WebAuthnCredential
        fields = ["id", "name", "aaguid", "transports", "created_at", "last_used_at"]
        read_only_fields = ["id", "aaguid", "transports", "created_at", "last_used_at"]


class StaticOAuthVerifier(APIException):
    status_code = 400
    default_code = "oauth_static_verifier"
    message = "Remove code_verifier from the token URL."
    default_detail = {"code": default_code, "detail": message, "token_url": [message]}


class OAuthProviderSerializer(serializers.ModelSerializer):
    """Admin CRUD serializer; ``client_secret`` is write-only and a blank
    value on update leaves the stored secret untouched."""

    # Use CharField to allow internal hostnames like "keycloak:8080" while
    # still enforcing a scheme/netloc via custom validators below.
    authorization_url = serializers.CharField(max_length=500)
    token_url = serializers.CharField(max_length=500)
    userinfo_url = serializers.CharField(max_length=500)
    redirect_url = serializers.CharField(max_length=500, required=False, allow_blank=True)
    client_secret = serializers.CharField(
        max_length=500,
        write_only=True,
        required=False,
        allow_blank=True,
        trim_whitespace=False,
    )
    has_client_secret = serializers.SerializerMethodField()

    def get_has_client_secret(self, obj) -> bool:
        return bool(obj.client_secret_encrypted)

    def update(self, instance, validated_data):
        # Authenticate destination changes under the new context. A supplied
        # replacement also lets an admin recover an unreadable old secret.
        replacement = validated_data.pop("client_secret", None)
        rebind = any(
            field in validated_data and validated_data[field] != getattr(instance, field)
            for field in ("name", "client_id", "token_url")
        )
        self.secret_rotated = False
        if replacement is not None or rebind:
            try:
                old = instance.client_secret
            except stored_credentials.CredentialError:
                if replacement is None:
                    raise
                old = None
            self.secret_rotated = replacement is not None and old != replacement
            # ModelSerializer sets attributes in order. Bind the secret last.
            validated_data["client_secret"] = replacement if replacement is not None else old
        return super().update(instance, validated_data)

    def validate_name(self, value):
        normalized = slugify((value or "").strip())
        if not normalized:
            raise serializers.ValidationError("Provider slug cannot be empty.")
        return normalized

    def _validate_endpoint_url(self, value: str, *, field: str, secure_required: bool = False) -> str:
        url = (value or "").strip()
        if "://" not in url:
            url = f"https://{url}"

        try:
            parsed = urlparse(url)
            host = parsed.hostname
            _ = parsed.port
        except ValueError as exc:
            raise serializers.ValidationError("Enter a valid URL (http:// or https://).") from exc
        if parsed.scheme not in {"http", "https"} or not host:
            raise serializers.ValidationError("Enter a valid URL (http:// or https://).")
        # The edit form re-sends every field; a stored plain-HTTP endpoint must not block unrelated edits.
        unchanged = self.instance is not None and url == getattr(self.instance, field)
        if secure_required and parsed.scheme != "https" and not settings.DEBUG and not unchanged:
            raise serializers.ValidationError("HTTPS is required for OAuth token and userinfo endpoints outside DEBUG.")
        return url

    def validate_authorization_url(self, value):
        return self._validate_endpoint_url(value, field="authorization_url")

    def validate_token_url(self, value):
        url = self._validate_endpoint_url(value, field="token_url", secure_required=True)
        if oauth_url_has_verifier(url):
            raise StaticOAuthVerifier()
        return url

    def validate_userinfo_url(self, value):
        return self._validate_endpoint_url(value, field="userinfo_url", secure_required=True)

    def validate_redirect_url(self, value):
        return self._validate_endpoint_url(value, field="redirect_url")

    def _build_default_redirect_url(self, provider_name: str) -> str:
        frontend_url = getattr(settings, "FRONTEND_URL", "http://localhost:5173").rstrip("/")
        return f"{frontend_url}/api/v1/auth/oauth/callback/{provider_name}/"

    def validate(self, attrs):
        attrs = super().validate(attrs)
        secret = (attrs.get("client_secret") or "").strip()
        if self.instance is None and not secret:
            raise serializers.ValidationError(
                {"client_secret": "A client secret is required when creating a provider."}
            )
        if self.instance is not None and not secret:
            attrs.pop("client_secret", None)

        provider_name = attrs.get("name") or getattr(self.instance, "name", "")
        redirect_url = attrs.get("redirect_url")

        if provider_name and (redirect_url == "" or (self.instance is None and redirect_url is None)):
            attrs["redirect_url"] = self._build_default_redirect_url(provider_name)

        return attrs

    def validate_display_name(self, value):
        text = (value or "").strip()
        if not text:
            raise serializers.ValidationError("Display name cannot be empty.")
        return text

    class Meta:
        model = OAuthProvider
        fields = [
            "id", "name", "display_name", "client_id", "client_secret",
            "has_client_secret",
            "authorization_url", "token_url", "userinfo_url", "redirect_url", "scope",
            "enabled", "require_mfa_claim", "trust_missing_email_verified", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class OAuthProviderPublicSerializer(serializers.ModelSerializer):
    """Public serializer — never exposes client_secret."""

    class Meta:
        model = OAuthProvider
        fields = ["id", "name", "display_name", "enabled"]


class SocialAccountSerializer(serializers.ModelSerializer):
    provider_name = serializers.CharField(source="provider.name", read_only=True)
    provider_display_name = serializers.CharField(source="provider.display_name", read_only=True)

    class Meta:
        model = SocialAccount
        fields = ["id", "provider_name", "provider_display_name", "uid", "created_at"]
        read_only_fields = ["id", "provider_name", "provider_display_name", "uid", "created_at"]


class VatRateSerializer(serializers.ModelSerializer):
    class Meta:
        model = VatRate
        fields = ["id", "rate", "valid_from", "valid_to", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class ApiKeySerializer(serializers.ModelSerializer):
    """A key as it appears in the list — never including the secret."""

    is_expired = serializers.BooleanField(read_only=True)

    class Meta:
        model = ApiKey
        fields = [
            "id", "name", "prefix", "read_only",
            "created_at", "expires_at", "last_used_at", "is_expired",
        ]
        read_only_fields = fields


class ApiKeyCreateSerializer(serializers.ModelSerializer):
    """Input for creating a key.

    ``expires_at`` is optional: left out, the key gets
    ``API_KEY_DEFAULT_EXPIRY_DAYS``. An expiry that has already passed is
    refused rather than silently accepted — a key that is dead on arrival is
    always a mistake, and the failure would otherwise look like a broken
    credential rather than a bad request.
    """

    class Meta:
        model = ApiKey
        fields = ["name", "read_only", "expires_at"]

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("A name is required so the key can be recognised later.")
        return value

    def validate_expires_at(self, value):
        from django.utils import timezone

        if value is not None and value <= timezone.now():
            raise serializers.ValidationError("Expiry must be in the future.")
        return value


class AdminApiKeySerializer(serializers.ModelSerializer):
    """A key as an admin sees it: the same fields plus who owns it.

    Deliberately never exposes ``hashed_key`` — there is no admin path to a
    key's secret.
    """

    username = serializers.CharField(source="user.username", read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_role = serializers.CharField(source="user.role", read_only=True)
    is_expired = serializers.BooleanField(read_only=True)
    is_revoked = serializers.BooleanField(read_only=True)

    class Meta:
        model = ApiKey
        fields = [
            "id", "name", "prefix", "read_only",
            "user", "username", "user_email", "user_role",
            "created_at", "expires_at", "last_used_at", "revoked_at",
            "is_expired", "is_revoked",
        ]
        read_only_fields = fields
