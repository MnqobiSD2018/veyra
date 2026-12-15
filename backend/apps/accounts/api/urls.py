from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

auth_urls = [
    path("config/", views.AuthConfigView.as_view(), name="auth-config"),
    path("me/", views.MeView.as_view(), name="auth-me"),
    path("register/", views.RegisterView.as_view(), name="auth-register"),
    path("login/", views.LoginView.as_view(), name="auth-login"),
    path("logout/", views.LogoutView.as_view(), name="auth-logout"),
    path("google/", views.GoogleLoginView.as_view(), name="auth-google"),
    path("password/change/", views.PasswordChangeView.as_view(), name="auth-password-change"),
    path("password/reset/", views.PasswordResetRequestView.as_view(), name="auth-password-reset"),
    path("password/reset/confirm/", views.PasswordResetConfirmView.as_view(), name="auth-password-reset-confirm"),
    path("email/verify/", views.EmailVerifyView.as_view(), name="auth-email-verify"),
    path("email/verify/resend/", views.EmailVerifyResendView.as_view(), name="auth-email-verify-resend"),
]

router = SimpleRouter()
router.register("addresses", views.AddressViewSet, basename="address")
account_urls = router.urls
